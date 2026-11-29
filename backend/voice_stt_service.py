"""
voice_stt_service.py — Local Offline Speech-to-Text Service using Faster-Whisper.
Handles WAV/WebM/OGG audio bytes or files, VAD background-noise filtering,
natural English & Indian English accents, and auto/manual language selection.
"""
from __future__ import annotations

import asyncio
import logging
import tempfile

logger = logging.getLogger("jarvis.stt")
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

try:
    from faster_whisper import WhisperModel  # type: ignore
    FASTER_WHISPER_AVAILABLE = True
except ImportError:
    WhisperModel = None  # type: ignore
    FASTER_WHISPER_AVAILABLE = False

try:
    import onnxruntime as _ort  # type: ignore  # noqa: F401
    SILERO_VAD_AVAILABLE = True
except ImportError:
    SILERO_VAD_AVAILABLE = False


class VoiceSTTService:
    """Manages local Faster-Whisper model loading and offline transcription."""

    def __init__(self, model_size: str = "base") -> None:
        self.model_size = model_size
        self._model: Any = None
        self._load_error: str = ""

    def is_available(self) -> bool:
        return FASTER_WHISPER_AVAILABLE

    def _ensure_model(self) -> Any:
        if not FASTER_WHISPER_AVAILABLE or WhisperModel is None:
            raise RuntimeError("faster-whisper is not installed.")
        if self._model is None:
            self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        return self._model

    async def transcribe_file(
        self,
        audio_path: str,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Transcribe an audio file offline using Faster-Whisper."""
        if not FASTER_WHISPER_AVAILABLE:
            return {
                "ok": False,
                "error": "faster-whisper is not installed.",
                "text": "",
            }

        lang_arg = None if (not language or language.lower() == "auto") else language.lower()
        loop = asyncio.get_event_loop()

        def _decode_audio_16k(path: str) -> Any:
            p = Path(path)
            if p.suffix.lower() == ".wav":
                with wave.open(path, "rb") as wf:
                    sr = wf.getframerate()
                    ch = wf.getnchannels()
                    raw = wf.readframes(wf.getnframes())
                arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                if ch > 1:
                    arr = arr.reshape(-1, ch).mean(axis=1)
                if sr != 16000 and len(arr) > 0:
                    new_len = int(len(arr) * 16000 / sr)
                    arr = np.interp(
                        np.linspace(0, len(arr) - 1, new_len),
                        np.arange(len(arr)),
                        arr,
                    ).astype(np.float32)
                return arr

            import av  # type: ignore

            container = av.open(path)
            resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=16000)
            chunks = []
            for frame in container.decode(audio=0):
                for out_frame in resampler.resample(frame):
                    chunks.append(out_frame.to_ndarray().reshape(-1))
            container.close()
            if not chunks:
                return np.zeros(0, dtype=np.float32)
            return np.concatenate(chunks).astype(np.float32)

        def _run() -> Dict[str, Any]:
            model = self._ensure_model()
            audio_input = _decode_audio_16k(audio_path)
            if len(audio_input) < 1600:
                return {
                    "ok": False,
                    "empty": True,
                    "text": "",
                    "language": lang_arg or "en",
                    "error": "Audio too short or silent.",
                }
            rms = float(np.sqrt(np.mean(audio_input ** 2)))
            if rms < 0.002:
                return {
                    "ok": False,
                    "empty": True,
                    "text": "",
                    "language": lang_arg or "en",
                    "error": "No speech detected (silence).",
                }
            transcribe_kwargs: Dict[str, Any] = {
                "language": lang_arg,
                "beam_size": 5,
                "initial_prompt": "Hey Jarvis. Open Chrome, Google, WhatsApp, Notepad. Search files.",
            }
            if SILERO_VAD_AVAILABLE:
                transcribe_kwargs["vad_filter"] = True
                transcribe_kwargs["vad_parameters"] = {"min_silence_duration_ms": 400}
            segments, info = model.transcribe(audio_input, **transcribe_kwargs)
            text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
            if not text:
                return {
                    "ok": False,
                    "empty": True,
                    "text": "",
                    "language": getattr(info, "language", lang_arg or "en"),
                    "error": "No speech detected (empty or background noise only).",
                }
            return {
                "ok": True,
                "empty": False,
                "text": text,
                "language": getattr(info, "language", lang_arg or "en"),
                "language_probability": round(float(getattr(info, "language_probability", 1.0)), 2),
                "engine": "faster-whisper",
            }

        try:
            return await loop.run_in_executor(None, _run)
        except Exception as exc:
            self._load_error = str(exc)
            logger.exception("Faster-Whisper STT failed: %s", exc)
            return {"ok": False, "text": "", "error": f"STT failed: {exc}"}

    async def transcribe_bytes(
        self,
        audio_bytes: bytes,
        suffix: str = ".webm",
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist temporary audio bytes and transcribe offline."""
        if not audio_bytes or len(audio_bytes) < 200:
            return {"ok": False, "empty": True, "text": "", "error": "Audio recording too short or empty."}

        tmp = Path(tempfile.gettempdir()) / f"jarvis_stt_{uuid.uuid4().hex[:10]}{suffix}"
        try:
            tmp.write_bytes(audio_bytes)
            return await self.transcribe_file(str(tmp), language=language)
        finally:
            tmp.unlink(missing_ok=True)


voice_stt = VoiceSTTService()
