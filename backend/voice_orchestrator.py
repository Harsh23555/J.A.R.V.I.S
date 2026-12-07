"""
voice_orchestrator.py — Conversational Voice Loop & Feedback-Prevention Orchestrator.
Coordinates STT -> Wake-Word -> Brain (Ollama qwen2.5:3b + Safe Tools) -> Piper/SAPI5 TTS,
supporting Push-to-Talk, continuous conversation mode, interruption, and echo suppression.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Awaitable, Callable, Dict, Optional

logger = logging.getLogger("jarvis.voice_orchestrator")

from brain import brain
from memory import add_message, get_recent_messages
from voice_engine import voice_engine
from voice_logs import log_voice_command
from voice_stt_service import voice_stt
from voice_tts_service import voice_tts
from voice_wakeword_service import voice_wakeword


class VoiceOrchestrator:
    """Orchestrates end-to-end offline voice interaction and state transitions."""

    def __init__(self) -> None:
        self.state: str = "idle"  # idle | listening | processing | speaking | error
        self.mic_suppressed_until: float = 0.0

    def is_mic_suppressed(self) -> bool:
        """Prevent microphone feedback while Jarvis is speaking + 400ms echo tail."""
        return voice_tts.is_speaking or voice_engine.is_speaking or (time.monotonic() < self.mic_suppressed_until)

    def mark_speaking_started(self) -> None:
        self.state = "speaking"
        voice_tts.is_speaking = True
        voice_engine.is_speaking = True

    def mark_speaking_finished(self) -> None:
        voice_tts.is_speaking = False
        voice_engine.is_speaking = False
        self.mic_suppressed_until = time.monotonic() + 0.4
        self.state = "idle"

    def interrupt(self) -> Dict[str, Any]:
        """Interrupt active speech immediately and reset speaking suppression."""
        res = voice_engine.stop_speaking()
        self.mic_suppressed_until = 0.0
        self.state = "idle"
        return res

    async def process_audio_bytes(
        self,
        audio_bytes: bytes,
        session_id: str = "default",
        suffix: str = ".webm",
        push_to_talk: bool = True,
        emit: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        """Transcribe audio locally via Faster-Whisper, run Brain + Ollama, and synthesize TTS."""
        if not push_to_talk and self.is_mic_suppressed():
            return {"ok": False, "suppressed": True, "error": "Microphone suppressed while Jarvis is speaking."}

        if emit:
            await emit({"type": "state_change", "state": "thinking"})
        self.state = "processing"

        stt_res = await voice_stt.transcribe_bytes(
            audio_bytes,
            suffix=suffix,
            language=voice_engine.config.stt_language,
        )
        if not stt_res.get("ok"):
            logger.warning("STT failed or empty: %s", stt_res.get("error"))
            self.state = "idle" if stt_res.get("empty") else "error"
            if emit:
                if not stt_res.get("empty"):
                    await emit({"type": "error", "error": stt_res.get("error", "STT failed")})
                await emit({"type": "state_change", "state": "idle"})
            return stt_res

        raw_text = stt_res["text"]
        effective_text = raw_text

        # Wake-word gating (only when wake_word_enabled and not Push-to-Talk)
        if not push_to_talk and voice_engine.config.wake_word_enabled:
            ww = voice_wakeword.detect_in_text(raw_text)
            if not ww["detected"]:
                self.state = "idle"
                if emit:
                    await emit({"type": "state_change", "state": "idle"})
                return {"ok": False, "wake_word_missed": True, "text": raw_text}
            if not ww["command"]:
                ack = "Yes? I'm listening."
                audio_b64 = None
                if voice_engine.config.spoken_responses and not voice_engine.config.muted:
                    try:
                        audio_b64 = await voice_engine.synthesize_wav_base64(ack)
                    except Exception:
                        pass
                self.mark_speaking_finished()
                return {
                    "ok": True,
                    "wake_only": True,
                    "recognized_text": raw_text,
                    "effective_text": raw_text,
                    "response": ack,
                    "audio_base64": audio_b64,
                    "steps": [],
                }
            effective_text = ww["command"]

        effective_text = voice_engine.normalize_voice_command(effective_text)

        if emit:
            await emit({"type": "transcript", "role": "user", "text": effective_text})

        history = get_recent_messages(limit=8, session_id=session_id)
        add_message("user", effective_text, session_id=session_id)

        try:
            result = await brain.execute_goal(
                effective_text,
                context_messages=history,
                emit=emit,
                source="voice",
            )
        except Exception as exc:
            logger.exception("Voice brain execution failed: %s", exc)
            self.state = "error"
            if emit:
                await emit({"type": "error", "error": f"AI processing failed: {exc}"})
                await emit({"type": "state_change", "state": "idle"})
            return {"ok": False, "error": f"AI processing failed: {exc}", "recognized_text": raw_text}

        reply = result["response"]
        add_message("assistant", reply, session_id=session_id)

        for st in result.get("steps") or []:
            log_voice_command(
                command_received=raw_text,
                recognized_text=effective_text,
                intent=st.get("title", ""),
                selected_tool=st.get("tool", ""),
                action=json.dumps(st.get("args", {}), default=str),
                status=st.get("status", "unknown"),
                error=st.get("error") or "",
                verification_result=json.dumps(st.get("result", {}), default=str)[:200],
            )

        audio_b64 = None
        if voice_engine.config.spoken_responses and not voice_engine.config.muted:
            try:
                audio_b64 = await voice_engine.synthesize_wav_base64(reply)
                if not audio_b64:
                    logger.warning("TTS synthesis returned empty audio for voice response.")
            except Exception as tts_exc:
                logger.exception("TTS synthesis failed: %s", tts_exc)
        self.mark_speaking_finished()

        return {
            "ok": True,
            "recognized_text": raw_text,
            "effective_text": effective_text,
            "language": stt_res.get("language", "en"),
            "response": reply,
            "steps": result.get("steps", []),
            "task_id": result.get("task_id"),
            "audio_base64": audio_b64,
        }


voice_orchestrator = VoiceOrchestrator()
