"""
voice_tts_service.py — Local Offline Text-to-Speech Service using Piper TTS
with Windows SAPI5 fallback. Cleans markdown/code before speaking, supports
mute/unmute, speed, volume, voice selection, and immediate interruption.
"""
from __future__ import annotations

import asyncio
import base64
import io
import logging
import os

logger = logging.getLogger("jarvis.tts")
import re
import shutil
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

try:
    from piper.voice import PiperVoice  # type: ignore
    PIPER_PY_AVAILABLE = True
except ImportError:
    PiperVoice = None  # type: ignore
    PIPER_PY_AVAILABLE = False

PIPER_MODELS_DIR = Path(os.getenv("JARVIS_PIPER_DIR", Path.home() / ".jarvis" / "piper"))
PIPER_VOICES_DIR = Path.home() / ".jarvis" / "voices"
DEFAULT_PIPER_MODEL = "en_US-ryan-medium.onnx"


def _find_piper_exe() -> Optional[str]:
    """Locate standalone piper.exe binary in ~/.jarvis/piper or PATH."""
    candidates = [
        PIPER_MODELS_DIR / "bin" / "piper" / "piper.exe",
        PIPER_MODELS_DIR / "bin" / "piper.exe",
        PIPER_MODELS_DIR / "piper.exe",
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return shutil.which("piper")


PIPER_EXE_PATH = _find_piper_exe()
PIPER_AVAILABLE = PIPER_PY_AVAILABLE or (PIPER_EXE_PATH is not None)


def clean_text_for_speech(text: str) -> str:
    """Strip markdown, code blocks, URLs, and technical symbols for natural speech."""
    t = text or ""
    t = re.sub(r"```[\s\S]*?```", " code snippet omitted. ", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", t)
    t = re.sub(r"https?://\S+", " link ", t)
    t = re.sub(r"^#{1,6}\s+", "", t, flags=re.MULTILINE)
    t = re.sub(r"[*_~|>]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


class VoiceTTSService:
    """Manages local Piper TTS (primary) and Windows SAPI5 (fallback)."""

    def __init__(self) -> None:
        global PIPER_MODELS_DIR
        try:
            PIPER_MODELS_DIR.mkdir(parents=True, exist_ok=True)
        except OSError:
            PIPER_MODELS_DIR = Path(tempfile.gettempdir()) / "jarvis_piper"
            PIPER_MODELS_DIR.mkdir(parents=True, exist_ok=True)
        self._piper_cache: Dict[str, Any] = {}
        self.is_speaking: bool = False
        self._current_proc: Optional[subprocess.Popen[Any]] = None

    def list_piper_models(self) -> List[Dict[str, str]]:
        models: List[Dict[str, str]] = []
        seen: set[str] = set()
        male_hints = ("ryan", "joe", "alan", "alan", "danny", "bryce", "john", "norman", "kusal", "sam", "lessac")
        search_dirs = [PIPER_MODELS_DIR]
        if PIPER_VOICES_DIR.exists():
            search_dirs.extend(sorted(PIPER_VOICES_DIR.glob("*piper*")))
        for d in search_dirs:
            if not d.is_dir():
                continue
            for p in sorted(d.glob("*.onnx")):
                if p.stem in seen:
                    continue
                seen.add(p.stem)
                stem_lower = p.stem.lower()
                gender = "male" if any(h in stem_lower for h in male_hints) else "female"
                models.append({
                    "name": p.stem,
                    "path": str(p),
                    "engine": "piper",
                    "gender": gender,
                    "label": f"{p.stem} ({gender.capitalize()})",
                })
        models.sort(key=lambda m: (0 if m["gender"] == "male" else 1, m["name"]))
        return models

    def is_piper_ready(self) -> bool:
        return (PIPER_PY_AVAILABLE or PIPER_EXE_PATH is not None) and len(self.list_piper_models()) > 0

    def _choose_piper_model_path(self, voice_name: str = "") -> Optional[str]:
        models = self.list_piper_models()
        if not models:
            return None
        chosen = next((m for m in models if m["name"] == voice_name), models[0])
        return chosen["path"]

    def _get_piper_voice(self, voice_name: str = "") -> Optional[Any]:
        if not PIPER_PY_AVAILABLE or PiperVoice is None:
            return None
        path = self._choose_piper_model_path(voice_name)
        if not path:
            return None
        if path not in self._piper_cache:
            self._piper_cache[path] = PiperVoice.load(path)
        return self._piper_cache[path]

    def stop(self) -> Dict[str, Any]:
        """Immediately interrupt active local TTS playback."""
        self.is_speaking = False
        if self._current_proc and self._current_proc.poll() is None:
            try:
                self._current_proc.terminate()
            except Exception:
                pass
            self._current_proc = None
        return {"ok": True, "stopped": True}

    def _scale_wav_volume(self, wav_bytes: bytes, volume: int) -> bytes:
        if volume >= 99:
            return wav_bytes
        scale = max(0.0, min(1.0, volume / 100.0))
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                params = wf.getparams()
                frames = wf.readframes(params.nframes)
            arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) * scale
            scaled = np.clip(arr, -32768, 32767).astype(np.int16).tobytes()
            out = io.BytesIO()
            with wave.open(out, "wb") as wf_out:
                wf_out.setparams(params)
                wf_out.writeframes(scaled)
            return out.getvalue()
        except Exception:
            return wav_bytes

    async def synthesize_wav_base64(
        self,
        text: str,
        voice_name: str = "",
        rate: int = 185,
        volume: int = 100,
        muted: bool = False,
    ) -> Optional[str]:
        """Synthesize natural speech to base64 WAV using Piper (or SAPI5 fallback)."""
        if muted:
            return None
        clean = clean_text_for_speech(text)
        if not clean:
            return None

        # 1. Try Piper TTS if an ONNX voice model is installed locally
        if self.is_piper_ready():
            length_scale = max(0.5, min(2.0, 185.0 / max(rate, 80)))
            if PIPER_PY_AVAILABLE:
                loop = asyncio.get_event_loop()

                def _run_piper() -> Optional[str]:
                    pv = self._get_piper_voice(voice_name)
                    if pv is None:
                        return None
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as wf:
                        pv.synthesize(clean, wf, length_scale=length_scale)
                    raw_wav = self._scale_wav_volume(buf.getvalue(), volume)
                    return base64.b64encode(raw_wav).decode("ascii")

                try:
                    res = await loop.run_in_executor(None, _run_piper)
                    if res:
                        return res
                except Exception as exc:
                    logger.warning("Piper Python TTS failed, trying piper.exe/SAPI5: %s", exc)

            if PIPER_EXE_PATH:
                model_path = self._choose_piper_model_path(voice_name)
                if model_path:
                    tmp_piper_wav = Path(tempfile.gettempdir()) / f"jarvis_piper_{uuid.uuid4().hex[:8]}.wav"
                    try:
                        proc = await asyncio.create_subprocess_exec(
                            PIPER_EXE_PATH,
                            "--model", model_path,
                            "--length_scale", f"{length_scale:.2f}",
                            "--output_file", str(tmp_piper_wav),
                            stdin=asyncio.subprocess.PIPE,
                            stdout=asyncio.subprocess.DEVNULL,
                            stderr=asyncio.subprocess.PIPE,
                            cwd=str(Path(model_path).parent),
                        )
                        _, stderr_bytes = await asyncio.wait_for(
                            proc.communicate(input=clean.encode("utf-8")),
                            timeout=20.0,
                        )
                        if proc.returncode == 0 and tmp_piper_wav.exists() and tmp_piper_wav.stat().st_size > 44:
                            raw_wav = self._scale_wav_volume(tmp_piper_wav.read_bytes(), volume)
                            tmp_piper_wav.unlink(missing_ok=True)
                            return base64.b64encode(raw_wav).decode("ascii")
                        logger.warning(
                            "piper.exe exited with code %s: %s",
                            proc.returncode,
                            stderr_bytes.decode(errors="ignore")[:300],
                        )
                    except Exception as exc:
                        logger.warning("piper.exe TTS failed, falling back to SAPI5: %s", exc)
                    finally:
                        tmp_piper_wav.unlink(missing_ok=True)

        # 2. Fallback to offline Windows SAPI5 WAV synthesis
        tmp_wav = Path(tempfile.gettempdir()) / f"jarvis_tts_{uuid.uuid4().hex[:8]}.wav"
        sapi_rate = max(-10, min(10, int((rate - 180) / 15)))
        escaped = clean.replace("'", "''")
        voice_select = (
            f"$s.SelectVoice('{voice_name.replace(chr(39), chr(39)*2)}'); "
            if voice_name and not voice_name.endswith(".onnx")
            else ""
        )
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"{voice_select}"
            f"$s.Rate = {sapi_rate}; "
            f"$s.Volume = {max(0, min(100, volume))}; "
            f"$s.SetOutputToWaveFile('{tmp_wav}'); "
            f"$s.Speak('{escaped}'); "
            "$s.Dispose();"
        )
        try:
            proc = await asyncio.create_subprocess_exec(
                "powershell", "-NoProfile", "-Command", ps,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=20.0)
            if proc.returncode != 0:
                logger.warning("SAPI5 TTS exited with code %s: %s", proc.returncode, stderr_bytes.decode(errors="ignore")[:300])
            if tmp_wav.exists():
                b64 = base64.b64encode(tmp_wav.read_bytes()).decode("ascii")
                tmp_wav.unlink(missing_ok=True)
                return b64
        except Exception as exc:
            logger.exception("SAPI5 TTS synthesis failed: %s", exc)
            tmp_wav.unlink(missing_ok=True)
        return None


voice_tts = VoiceTTSService()
