"""
voice_engine.py — Offline Voice Assistant Engine for JARVIS (Windows 10/11).
Provides offline TTS (pyttsx3 / Windows SAPI5), offline STT (faster-whisper / vosk
when installed, plus browser Web Speech fallback), wake word config ("Hey Jarvis"),
audio device enumeration, voice/speed/pitch controls, and mic monitoring.
"""
from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import tempfile
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

from voice_mic_service import voice_mic, SOUNDDEVICE_AVAILABLE
from voice_stt_service import voice_stt, FASTER_WHISPER_AVAILABLE
from voice_tts_service import voice_tts, PIPER_AVAILABLE
from voice_wakeword_service import voice_wakeword

CONFIG_PATH = Path(__file__).parent / "jarvis_voice_config.json"


@dataclass
class VoiceConfig:
    wake_word: str = "hey jarvis"
    wake_word_enabled: bool = True
    continuous_mode: bool = False
    allow_interruption: bool = True
    noise_suppression: bool = True
    stt_engine: str = "auto"  # auto | faster-whisper | vosk | browser
    stt_language: str = "auto"  # auto | en | hi
    tts_engine: str = "piper"  # piper | sapi5 | browser
    spoken_responses: bool = True
    muted: bool = False
    voice_name: str = ""
    rate: int = 185  # words per minute
    pitch: int = 0   # -10 to +10 (SAPI XML)
    volume: int = 100
    input_device: str = "default"
    output_device: str = "default"


class VoiceEngine:
    """Manages offline TTS, STT, audio devices, and voice configuration."""

    def __init__(self) -> None:
        self.config = self._load_config()
        self.is_speaking = False
        self._current_tts_proc: Optional[subprocess.Popen[Any]] = None
        self.command_history: list[str] = []

    def detect_wake_word(self, text: str) -> dict[str, Any]:
        """Check if text starts with the configured wake word and strip it."""
        clean = text.strip()
        wake = self.config.wake_word.lower().strip()
        lower = clean.lower()
        variants = [wake, "jarvis", "हे जार्विस", "जार्विस"]
        for v in variants:
            if v and lower.startswith(v):
                rest = clean[len(v):].lstrip(" ,:;-")
                return {"detected": True, "wake_word": v, "command": rest}
        return {"detected": False, "wake_word": "", "command": clean}

    def normalize_voice_command(self, text: str) -> str:
        """Normalize common Hindi/Hinglish voice phrases into canonical English commands."""
        t = text.strip()
        replacements = {
            "क्रोम खोलो": "open chrome",
            "व्हाट्सएप खोलो": "open whatsapp",
            "नोटपैड खोलो": "open notepad",
            "यूट्यूब खोलो": "open youtube",
            "वॉल्यूम बढ़ाओ": "increase volume",
            "आवाज़ बढ़ाओ": "increase volume",
            "वॉल्यूम कम करो": "decrease volume",
            "आवाज़ कम करो": "decrease volume",
            "स्क्रीनशॉट लो": "take a screenshot",
            "कंप्यूटर लॉक करो": "lock computer",
            "गूगल पर खोजो": "search google for",
            "खोजो": "search google for",
            "निफ्टी का विश्लेषण करो": "analyse nifty 50",
            "शेयर बाजार की खबरें": "search today's stock market news",
            "ट्रेडिंगव्यू खोलो": "open tradingview",
        }
        for hi, en in replacements.items():
            if hi in t:
                t = t.replace(hi, en)
        self.command_history.append(t)
        self.command_history = self.command_history[-50:]
        return t

    def _load_config(self) -> VoiceConfig:
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                return VoiceConfig(**{
                    k: v for k, v in data.items() if k in VoiceConfig.__dataclass_fields__
                })
            except Exception:
                pass
        return VoiceConfig()

    def save_config(self) -> None:
        CONFIG_PATH.write_text(json.dumps(asdict(self.config), indent=2), encoding="utf-8")

    def update_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        for k, v in updates.items():
            if hasattr(self.config, k):
                setattr(self.config, k, v)
        voice_wakeword.configure(
            wake_word=self.config.wake_word,
            enabled=self.config.wake_word_enabled,
        )
        self.save_config()
        return asdict(self.config)

    def get_capabilities(self) -> dict[str, Any]:
        has_pyttsx3 = self._has_module("pyttsx3")
        has_vosk = self._has_module("vosk")
        return {
            "config": asdict(self.config),
            "engines": {
                "tts_piper": PIPER_AVAILABLE,
                "tts_piper_ready": voice_tts.is_piper_ready(),
                "tts_sapi5": True,
                "tts_pyttsx3": has_pyttsx3,
                "stt_faster_whisper": FASTER_WHISPER_AVAILABLE,
                "stt_vosk": has_vosk,
                "stt_browser_fallback": True,
                "audio_io_sounddevice": SOUNDDEVICE_AVAILABLE,
            },
            "piper_models": voice_tts.list_piper_models(),
            "voices": self.list_windows_voices(),
            "audio_devices": voice_mic.list_devices(),
        }

    def _has_module(self, name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    def list_windows_voices(self) -> list[dict[str, str]]:
        """List installed Windows SAPI5 voices via PowerShell."""
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.GetInstalledVoices() | ForEach-Object { "
            "$v = $_.VoiceInfo; Write-Output ($v.Name + '|' + $v.Culture + '|' + $v.Gender) }"
        )
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", ps],
                text=True,
                timeout=4,
            )
            voices = []
            for line in out.strip().splitlines():
                parts = line.split("|")
                if len(parts) >= 3:
                    voices.append({"name": parts[0], "culture": parts[1], "gender": parts[2]})
            return voices
        except Exception:
            return [{"name": "Windows Default SAPI5", "culture": "en-US", "gender": "Neutral"}]

    def list_audio_devices(self) -> dict[str, list[dict[str, Any]]]:
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        try:
            import sounddevice as sd  # type: ignore

            for idx, dev in enumerate(sd.query_devices()):
                item = {"index": idx, "name": dev["name"], "sample_rate": dev["default_samplerate"]}
                if dev["max_input_channels"] > 0:
                    inputs.append(item)
                if dev["max_output_channels"] > 0:
                    outputs.append(item)
        except Exception:
            inputs = [{"index": 0, "name": "System Default Microphone", "sample_rate": 16000}]
            outputs = [{"index": 0, "name": "System Default Speakers", "sample_rate": 44100}]
        return {"inputs": inputs, "outputs": outputs}

    def stop_speaking(self) -> dict[str, Any]:
        """Interrupt active TTS playback immediately."""
        self.is_speaking = False
        voice_tts.stop()
        if self._current_tts_proc and self._current_tts_proc.poll() is None:
            try:
                self._current_tts_proc.terminate()
            except Exception:
                pass
            self._current_tts_proc = None
        return {"ok": True, "stopped": True}

    async def synthesize_wav_base64(self, text: str) -> Optional[str]:
        """Generate offline WAV audio using Piper TTS (primary) or Windows SAPI5 (fallback)."""
        if self.config.muted or not self.config.spoken_responses:
            return None
        return await voice_tts.synthesize_wav_base64(
            text,
            voice_name=self.config.voice_name,
            rate=self.config.rate,
            volume=self.config.volume,
            muted=self.config.muted,
        )

    async def speak_local(self, text: str) -> dict[str, Any]:
        """Speak using Piper TTS (returns base64 WAV + plays locally via SAPI5 if needed)."""
        if self.config.allow_interruption:
            self.stop_speaking()
        clean = text.strip()
        if not clean:
            return {"ok": False, "error": "Empty text"}
        if voice_tts.is_piper_ready():
            b64 = await self.synthesize_wav_base64(clean)
            if b64:
                return {"ok": True, "speaking": True, "engine": "piper", "audio_base64": b64}
        sapi_rate = max(-10, min(10, int((self.config.rate - 180) / 15)))
        escaped = clean.replace("'", "''")
        voice_select = (
            f"$s.SelectVoice('{self.config.voice_name.replace(chr(39), chr(39)*2)}'); "
            if self.config.voice_name
            else ""
        )
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"{voice_select}"
            f"$s.Rate = {sapi_rate}; "
            f"$s.Volume = {max(0, min(100, self.config.volume))}; "
            f"$s.Speak('{escaped}');"
        )
        self.is_speaking = True
        try:
            self._current_tts_proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", ps],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return {"ok": True, "speaking": True}
        except Exception as exc:
            self.is_speaking = False
            return {"ok": False, "error": str(exc)}

    async def transcribe_audio_file(self, audio_path: str) -> dict[str, Any]:
        """Offline speech-to-text using faster-whisper if installed."""
        try:
            from faster_whisper import WhisperModel  # type: ignore

            model = WhisperModel("base", device="cpu", compute_type="int8")
            segments, info = model.transcribe(audio_path, language=self.config.stt_language)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return {"ok": True, "text": text, "language": info.language}
        except ImportError:
            return {
                "ok": False,
                "error": "faster-whisper not installed; using browser Web Speech API fallback.",
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


voice_engine = VoiceEngine()
