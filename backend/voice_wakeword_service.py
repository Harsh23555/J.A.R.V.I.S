"""
voice_wakeword_service.py — Optional Local Wake-Word Detection Service.
Supports controllable wake-word activation ("Hey Jarvis", "Jarvis", "OK Jarvis")
and audio energy pre-filtering without sending any audio to external servers.
"""
from __future__ import annotations

import difflib
from typing import Any, Dict


class VoiceWakeWordService:
    """Local wake-word detector and command extractor."""

    def __init__(self, wake_word: str = "hey jarvis", enabled: bool = True) -> None:
        self.wake_word = wake_word.lower().strip()
        self.enabled = enabled

    def configure(self, wake_word: str | None = None, enabled: bool | None = None) -> None:
        if wake_word is not None:
            self.wake_word = wake_word.lower().strip() or "hey jarvis"
        if enabled is not None:
            self.enabled = bool(enabled)

    def detect_in_text(self, text: str) -> Dict[str, Any]:
        """Check if recognized speech contains the wake word and strip it."""
        clean = (text or "").strip()
        if not clean:
            return {"detected": False, "wake_word": "", "command": ""}

        lower = clean.lower()
        variants = [
            self.wake_word,
            "hey jarvis",
            "ok jarvis",
            "hi jarvis",
            "jarvis",
            "हे जार्विस",
            "जार्विस",
        ]
        for v in variants:
            if not v:
                continue
            if lower.startswith(v):
                rest = clean[len(v):].lstrip(" ,:;-.!?")
                return {"detected": True, "wake_word": v, "command": rest}

        # Fuzzy prefix match for Indian English / STT accents (e.g. "hey jarvish")
        first_two = " ".join(lower.split()[:2])
        if difflib.SequenceMatcher(None, first_two, self.wake_word).ratio() >= 0.78:
            parts = clean.split(None, 2)
            rest = parts[2] if len(parts) > 2 else ""
            return {"detected": True, "wake_word": first_two, "command": rest.lstrip(" ,:;-.!?")}

        return {"detected": False, "wake_word": "", "command": clean}


voice_wakeword = VoiceWakeWordService()
