/**
 * audio.ts — Offline-first Voice I/O:
 * - Local MediaRecorder capture -> Faster-Whisper STT (/api/voice/transcribe)
 * - Web Speech API fallback + wake-word detection
 * - Real-time microphone RMS level monitoring for visualizer
 * - Piper / SAPI5 WAV playback with mute & interruption support
 */

export type TranscriptCallback = (text: string, isFinal: boolean) => void;

export interface HandsFreeCallbacks {
  onLevel?: (level: number) => void;
  onStateChange?: (state: "idle" | "listening" | "thinking" | "speaking" | "error", detail?: string) => void;
  onResult?: (out: any) => void;
}

export class AudioManager {
  private recognition: any;
  private isListening = false;
  private currentAudio: HTMLAudioElement | null = null;
  private mediaRecorder: MediaRecorder | null = null;
  private mediaStream: MediaStream | null = null;
  private audioChunks: Blob[] = [];
  private analyserCtx: AudioContext | null = null;
  private levelRaf = 0;

  // Local hands-free VAD loop state
  private handsFreeActive = false;
  private handsFreeBusy = false;
  private hfStream: MediaStream | null = null;
  private hfCtx: AudioContext | null = null;
  private hfTimer: number | null = null;
  private hfRecorder: MediaRecorder | null = null;
  private hfChunks: Blob[] = [];
  private hfCallbacks: HandsFreeCallbacks | null = null;
  private hfSessionId = "default";

  public continuousMode = false;
  public wakeWord = "hey jarvis";
  public wakeWordEnabled = false;
  public spokenResponses = true;
  public muted = false;
  public isSpeaking = false;
  public inputDeviceId = "default";
  public volume = 100;
  public vadThreshold = 0.018;

  constructor(private onTranscript: TranscriptCallback) {
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      return;
    }

    this.recognition = new SpeechRecognition();
    this.recognition.continuous = false;
    this.recognition.interimResults = true;
    this.recognition.lang = "en-US";

    this.recognition.onresult = (e: any) => {
      // Feedback prevention: ignore mic results while Jarvis is speaking
      if (this.isSpeaking) return;
      let interim = "";
      let final_ = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) final_ += t;
        else interim += t;
      }
      if (interim) this.onTranscript(interim, false);
      if (final_) {
        const cleaned = final_.trim();
        if (this.wakeWordEnabled && cleaned.toLowerCase().startsWith(this.wakeWord)) {
          const cmd = cleaned.slice(this.wakeWord.length).replace(/^[,:\s]+/, "").trim();
          this.onTranscript(cmd || cleaned, true);
        } else {
          this.onTranscript(cleaned, true);
        }
      }
    };

    this.recognition.onend = () => {
      this.isListening = false;
      if (this.continuousMode && !this.isSpeaking) {
        setTimeout(() => this.startListening(), 400);
      }
    };

    this.recognition.onerror = () => {
      this.isListening = false;
    };
  }

  setLanguage(lang: string): void {
    if (this.recognition) {
      const map: Record<string, string> = {
        auto: "en-IN",
        en: "en-US",
        hi: "hi-IN",
        "en-US": "en-US",
        "en-IN": "en-IN",
        "hi-IN": "hi-IN",
      };
      this.recognition.lang = map[lang] || lang || "en-US";
    }
  }

  async listBrowserInputDevices(): Promise<Array<{ deviceId: string; label: string }>> {
    if (!navigator.mediaDevices?.enumerateDevices) return [];
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      return devices
        .filter((d) => d.kind === "audioinput")
        .map((d, i) => ({ deviceId: d.deviceId, label: d.label || `Microphone ${i + 1}` }));
    } catch {
      return [];
    }
  }

  private async _getMicStream(): Promise<MediaStream> {
    const baseAudio: MediaTrackConstraints = {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    };
    if (this.inputDeviceId && this.inputDeviceId !== "default") {
      try {
        return await navigator.mediaDevices.getUserMedia({
          audio: { ...baseAudio, deviceId: { exact: this.inputDeviceId } },
        });
      } catch {
        // Fallback to default device if saved device was disconnected
      }
    }
    return navigator.mediaDevices.getUserMedia({ audio: baseAudio });
  }

  async testMicrophone(): Promise<{ ok: boolean; level?: number; error?: string }> {
    try {
      const stream = await this._getMicStream();
      const ctx = new AudioContext();
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      src.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);
      await new Promise((r) => setTimeout(r, 250));
      analyser.getByteFrequencyData(data);
      const avg = data.reduce((a, b) => a + b, 0) / Math.max(1, data.length);
      stream.getTracks().forEach((t) => t.stop());
      await ctx.close();
      return { ok: true, level: Math.round(avg) };
    } catch (err: any) {
      return { ok: false, error: err?.message || "Microphone permission denied or unavailable" };
    }
  }

  /** Start real microphone recording for local Faster-Whisper STT (Push-to-Talk). */
  async startRecording(onLevel?: (level: number) => void): Promise<{ ok: boolean; error?: string }> {
    if (this.isSpeaking) {
      this.stopAudio();
      fetch("/api/voice/interrupt", { method: "POST" }).catch(() => {});
    }
    try {
      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      this.audioChunks = [];
      const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";
      this.mediaRecorder = new MediaRecorder(this.mediaStream, { mimeType: mime });
      this.mediaRecorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) this.audioChunks.push(ev.data);
      };
      this.mediaRecorder.start(100);
      this.isListening = true;

      if (onLevel) {
        this.analyserCtx = new AudioContext();
        const src = this.analyserCtx.createMediaStreamSource(this.mediaStream);
        const analyser = this.analyserCtx.createAnalyser();
        analyser.fftSize = 256;
        src.connect(analyser);
        const buf = new Uint8Array(analyser.frequencyBinCount);
        const tick = () => {
          if (!this.isListening) return;
          analyser.getByteFrequencyData(buf);
          const avg = buf.reduce((a, b) => a + b, 0) / Math.max(1, buf.length);
          onLevel(Math.min(100, Math.round(avg * 1.4)));
          this.levelRaf = requestAnimationFrame(tick);
        };
        tick();
      }
      return { ok: true };
    } catch (err: any) {
      this.isListening = false;
      return { ok: false, error: err?.message || "Microphone access denied or unavailable." };
    }
  }

  /** Stop recording and transcribe locally via Faster-Whisper (/api/voice/transcribe). */
  async stopRecordingAndTranscribe(sessionId: string, pushToTalk = true): Promise<any> {
    this.isListening = false;
    if (this.levelRaf) cancelAnimationFrame(this.levelRaf);
    if (this.analyserCtx) {
      await this.analyserCtx.close().catch(() => {});
      this.analyserCtx = null;
    }

    const recorder = this.mediaRecorder;
    const stream = this.mediaStream;
    this.mediaRecorder = null;
    this.mediaStream = null;

    if (!recorder) return { ok: false, error: "Not recording." };

    const blob: Blob = await new Promise((resolve) => {
      recorder.onstop = () => {
        resolve(new Blob(this.audioChunks, { type: recorder.mimeType || "audio/webm" }));
      };
      if (recorder.state !== "inactive") recorder.stop();
      else resolve(new Blob(this.audioChunks, { type: recorder.mimeType || "audio/webm" }));
    });
    stream?.getTracks().forEach((t) => t.stop());

    const fd = new FormData();
    fd.append("file", blob, "ptt.webm");
    const res = await fetch(
      `/api/voice/transcribe?session_id=${encodeURIComponent(sessionId)}&push_to_talk=${pushToTalk}`,
      { method: "POST", body: fd }
    );
    if (!res.ok) {
      const errText = await res.text().catch(() => res.statusText);
      return { ok: false, error: `Transcription HTTP ${res.status}: ${errText.slice(0, 200)}` };
    }
    return res.json();
  }

  startListening(): void {
    if (this.isListening || !this.recognition || this.isSpeaking) return;
    this.isListening = true;
    try {
      this.recognition.start();
    } catch {
      this.isListening = false;
    }
  }

  stopListening(): void {
    if (!this.isListening || !this.recognition) return;
    this.isListening = false;
    try {
      this.recognition.stop();
    } catch {}
  }

  get listening(): boolean {
    return this.isListening || this.handsFreeActive;
  }

  get handsFree(): boolean {
    return this.handsFreeActive;
  }

  /**
   * Local hands-free VAD loop:
   * Continuously monitors microphone energy, records speech utterances,
   * transcribes locally via Faster-Whisper (/api/voice/transcribe),
   * plays Piper TTS, and automatically resumes listening.
   */
  async startHandsFree(sessionId: string, callbacks: HandsFreeCallbacks): Promise<{ ok: boolean; error?: string }> {
    if (this.handsFreeActive) return { ok: true };
    this.hfSessionId = sessionId;
    this.hfCallbacks = callbacks;
    try {
      this.hfStream = await this._getMicStream();
    } catch (err: any) {
      const msg = err?.name === "NotAllowedError"
        ? "Microphone permission denied. Please allow microphone access in your browser/Windows settings."
        : err?.message || "Microphone access denied or unavailable.";
      return { ok: false, error: msg };
    }

    this.handsFreeActive = true;
    this.handsFreeBusy = false;
    this.isListening = true;
    callbacks.onStateChange?.("listening");

    this.hfCtx = new AudioContext();
    const src = this.hfCtx.createMediaStreamSource(this.hfStream);
    const analyser = this.hfCtx.createAnalyser();
    analyser.fftSize = 512;
    src.connect(analyser);
    const timeBuf = new Float32Array(analyser.fftSize);

    const SPEECH_RMS_THRESHOLD = this.vadThreshold;
    const SILENCE_TIMEOUT_MS = 1100;
    const MIN_SPEECH_MS = 350;
    const MAX_UTTERANCE_MS = 15000;

    let speechStartAt = 0;
    let lastSpeechAt = 0;
    let recordingUtterance = false;

    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";

    const finalizeUtterance = () => {
      if (!recordingUtterance || !this.hfRecorder) return;
      recordingUtterance = false;
      const rec = this.hfRecorder;
      this.hfRecorder = null;
      this.handsFreeBusy = true;
      callbacks.onStateChange?.("thinking");

      rec.onstop = async () => {
        const blob = new Blob(this.hfChunks, { type: rec.mimeType || "audio/webm" });
        this.hfChunks = [];
        if (blob.size < 400) {
          this.handsFreeBusy = false;
          if (this.handsFreeActive) callbacks.onStateChange?.("listening");
          return;
        }
        try {
          const fd = new FormData();
          fd.append("file", blob, "handsfree.webm");
          const pttFlag = !this.wakeWordEnabled;
          const res = await fetch(
            `/api/voice/transcribe?session_id=${encodeURIComponent(this.hfSessionId)}&push_to_talk=${pttFlag}`,
            { method: "POST", body: fd }
          );
          if (!res.ok) {
            const errText = await res.text().catch(() => res.statusText);
            callbacks.onStateChange?.("error", `STT HTTP ${res.status}: ${errText.slice(0, 120)}`);
            this.handsFreeBusy = false;
            return;
          }
          const out = await res.json();
          callbacks.onResult?.(out);
        } catch (err: any) {
          callbacks.onStateChange?.("error", err?.message || "Hands-free transcription failed");
          this.handsFreeBusy = false;
        }
      };

      if (rec.state !== "inactive") rec.stop();
    };

    this.hfTimer = window.setInterval(() => {
      if (!this.handsFreeActive) return;
      if (this.isSpeaking || this.handsFreeBusy) {
        callbacks.onLevel?.(0);
        return;
      }

      analyser.getFloatTimeDomainData(timeBuf);
      let sumSq = 0;
      for (let i = 0; i < timeBuf.length; i++) sumSq += timeBuf[i] * timeBuf[i];
      const rms = Math.sqrt(sumSq / timeBuf.length);
      callbacks.onLevel?.(Math.min(100, Math.round(rms * 500)));

      const now = performance.now();
      if (rms >= SPEECH_RMS_THRESHOLD) {
        lastSpeechAt = now;
        if (!recordingUtterance && this.hfStream) {
          recordingUtterance = true;
          speechStartAt = now;
          this.hfChunks = [];
          this.hfRecorder = new MediaRecorder(this.hfStream, { mimeType: mime });
          this.hfRecorder.ondataavailable = (ev) => {
            if (ev.data && ev.data.size > 0) this.hfChunks.push(ev.data);
          };
          this.hfRecorder.start(100);
        }
      } else if (recordingUtterance) {
        const elapsed = now - speechStartAt;
        const silentFor = now - lastSpeechAt;
        if (silentFor >= SILENCE_TIMEOUT_MS || elapsed >= MAX_UTTERANCE_MS) {
          if (elapsed >= MIN_SPEECH_MS) {
            finalizeUtterance();
          } else {
            recordingUtterance = false;
            if (this.hfRecorder && this.hfRecorder.state !== "inactive") {
              this.hfRecorder.onstop = null;
              this.hfRecorder.stop();
            }
            this.hfRecorder = null;
            this.hfChunks = [];
          }
        }
      }
    }, 60);

    return { ok: true };
  }

  /** Resume hands-free listening after TTS playback completes. */
  resumeHandsFreeAfterSpeech(): void {
    this.handsFreeBusy = false;
    if (this.handsFreeActive && this.continuousMode) {
      this.hfCallbacks?.onStateChange?.("listening");
    } else if (!this.handsFreeActive) {
      this.hfCallbacks?.onStateChange?.("idle");
    }
  }

  stopHandsFree(): void {
    this.handsFreeActive = false;
    this.handsFreeBusy = false;
    this.isListening = false;
    if (this.hfTimer !== null) {
      clearInterval(this.hfTimer);
      this.hfTimer = null;
    }
    if (this.hfRecorder && this.hfRecorder.state !== "inactive") {
      this.hfRecorder.onstop = null;
      this.hfRecorder.stop();
    }
    this.hfRecorder = null;
    this.hfChunks = [];
    if (this.hfCtx) {
      this.hfCtx.close().catch(() => {});
      this.hfCtx = null;
    }
    this.hfStream?.getTracks().forEach((t) => t.stop());
    this.hfStream = null;
  }

  /** Play base64 WAV from offline Piper / SAPI5, with feedback prevention */
  async playAudio(base64wav: string, onEnd?: () => void): Promise<void> {
    if (this.muted || !this.spokenResponses) {
      onEnd?.();
      return;
    }
    this.stopAudio();
    this.stopListening();
    this.isSpeaking = true;
    const audio = new Audio(`data:audio/wav;base64,${base64wav}`);
    audio.volume = Math.max(0, Math.min(1, this.volume / 100));
    this.currentAudio = audio;
    audio.onended = () => {
      this.currentAudio = null;
      this.isSpeaking = false;
      onEnd?.();
      if (this.handsFreeActive) {
        setTimeout(() => this.resumeHandsFreeAfterSpeech(), 350);
      } else if (this.continuousMode) {
        setTimeout(() => this.startListening(), 450);
      }
    };
    audio.onerror = (ev) => {
      console.error("Audio playback error:", ev);
      this.currentAudio = null;
      this.isSpeaking = false;
      onEnd?.();
      if (this.handsFreeActive) {
        setTimeout(() => this.resumeHandsFreeAfterSpeech(), 350);
      }
    };
    await audio.play().catch((err) => {
      console.warn("Audio play() blocked or failed:", err);
      this.currentAudio = null;
      this.isSpeaking = false;
      onEnd?.();
      if (this.handsFreeActive) {
        setTimeout(() => this.resumeHandsFreeAfterSpeech(), 350);
      }
    });
  }

  speakFallback(text: string, onEnd?: () => void): void {
    if (this.muted || !this.spokenResponses || !("speechSynthesis" in window)) {
      onEnd?.();
      return;
    }
    window.speechSynthesis.cancel();
    this.isSpeaking = true;
    const utter = new SpeechSynthesisUtterance(text);
    utter.rate = 1.05;
    utter.onend = () => {
      this.isSpeaking = false;
      onEnd?.();
    };
    window.speechSynthesis.speak(utter);
  }

  stopAudio(): void {
    this.isSpeaking = false;
    if (this.currentAudio) {
      this.currentAudio.pause();
      this.currentAudio = null;
    }
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }
}
