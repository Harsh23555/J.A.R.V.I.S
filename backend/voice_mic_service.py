"""
voice_mic_service.py — Local Microphone Recording & Audio Device Service.
Uses sounddevice for direct Windows microphone capture, device enumeration,
RMS energy measurement, and permission/device error handling.
"""
from __future__ import annotations

import io
import wave
from typing import Any, Dict, List

import numpy as np

try:
    import sounddevice as sd  # type: ignore
    SOUNDDEVICE_AVAILABLE = True
except ImportError:
    sd = None  # type: ignore
    SOUNDDEVICE_AVAILABLE = False


class VoiceMicService:
    """Manages Windows microphone status, device listing, and recording."""

    def __init__(self) -> None:
        self.status: str = "idle"  # idle | recording | error
        self.last_error: str = ""

    def list_devices(self) -> Dict[str, List[Dict[str, Any]]]:
        inputs: List[Dict[str, Any]] = []
        outputs: List[Dict[str, Any]] = []
        if not SOUNDDEVICE_AVAILABLE or sd is None:
            return {
                "inputs": [{"index": 0, "name": "System Default Microphone", "sample_rate": 16000}],
                "outputs": [{"index": 0, "name": "System Default Speakers", "sample_rate": 44100}],
            }
        try:
            for idx, dev in enumerate(sd.query_devices()):
                item = {"index": idx, "name": dev["name"], "sample_rate": dev["default_samplerate"]}
                if dev["max_input_channels"] > 0:
                    inputs.append(item)
                if dev["max_output_channels"] > 0:
                    outputs.append(item)
        except Exception as exc:
            self.last_error = str(exc)
        return {"inputs": inputs, "outputs": outputs}

    def record_wav_bytes(self, duration_sec: float = 4.0, sample_rate: int = 16000) -> Dict[str, Any]:
        """Record a short WAV clip from the default Windows microphone."""
        if not SOUNDDEVICE_AVAILABLE or sd is None:
            self.status = "error"
            self.last_error = "sounddevice is not installed."
            return {"ok": False, "error": self.last_error}

        self.status = "recording"
        self.last_error = ""
        try:
            frames = int(duration_sec * sample_rate)
            audio = sd.rec(frames, samplerate=sample_rate, channels=1, dtype="int16")
            sd.wait()
            self.status = "idle"

            rms = float(np.sqrt(np.mean(audio.astype(np.float32) ** 2)))
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(audio.tobytes())

            return {
                "ok": True,
                "wav_bytes": buf.getvalue(),
                "rms_level": round(rms, 2),
                "duration_sec": duration_sec,
            }
        except Exception as exc:
            self.status = "error"
            self.last_error = f"Microphone recording failed: {exc}"
            return {"ok": False, "error": self.last_error}


voice_mic = VoiceMicService()
