"""
engine.py — Central Windows Application Automation Engine for JARVIS.
Orchestrates all 14 specialized automation submodules, enforces safety permissions,
maintains active status, logs actions, and provides high-level APIs for Voice and UI.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from . import (
    application_detection,
    application_launcher,
    automation_logging,
    automation_permissions,
    browser_automation,
    clipboard_manager,
    command_executor,
    file_manager,
    keyboard_controller,
    mouse_controller,
    office_automation,
    screenshot_manager,
    system_controller,
    window_manager,
    windows_ui_automation,
)

logger = logging.getLogger("jarvis.automation.engine")


class WindowsAutomationEngine:
    """The central unified Windows Application Automation Engine for JARVIS."""

    def __init__(self) -> None:
        self.status: str = "idle"  # idle | running | emergency_stopped | cancelled
        self.last_command: str = ""
        self.last_status: str = "ready"
        self.last_result: dict[str, Any] = {}

    # ── State & Emergency Controls ────────────────────────────────────────────

    def get_status(self) -> dict[str, Any]:
        """Return live telemetry of the automation engine, active window, and running apps."""
        active_win = window_manager.get_active_window()
        is_stopped = automation_permissions.is_emergency_stop_active()
        status_str = "emergency_stopped" if is_stopped else self.status

        last_action = automation_logging.get_last_action()

        return {
            "ok": True,
            "status": status_str,
            "emergency_stop": is_stopped,
            "last_command": self.last_command or last_action.get("details") or "",
            "last_status": self.last_status,
            "active_window": active_win.get("title", ""),
            "active_hwnd": active_win.get("hwnd", 0),
            "active_pid": active_win.get("pid", 0),
            "timestamp": time.time(),
        }

    def emergency_stop(self) -> dict[str, Any]:
        """Trigger instant emergency stop across all automation operations."""
        self.status = "emergency_stopped"
        self.last_status = "emergency_stopped"
        res = automation_permissions.trigger_emergency_stop()
        automation_logging.log_action("emergency_stop", status="triggered", details="Emergency stop activated by user")
        return res

    def reset_emergency_stop(self) -> dict[str, Any]:
        """Clear emergency stop and resume engine readiness."""
        self.status = "idle"
        self.last_status = "ready"
        res = automation_permissions.reset_emergency_stop()
        automation_logging.log_action("reset_emergency_stop", status="success", details="Emergency stop reset")
        return res

    def cancel_current_automation(self) -> dict[str, Any]:
        """Cancel the active automation workflow."""
        self.status = "cancelled"
        self.last_status = "cancelled"
        res = automation_permissions.cancel_automation("current")
        automation_logging.log_action("cancel_automation", status="cancelled", details="Current automation cancelled")
        return res

    # ── Action Dispatcher with Verification & Logging ─────────────────────────

    def execute_action(
        self,
        action_name: str,
        handler: Callable[[], dict[str, Any]],
        app_name: str = "",
        target: str = "",
        details: str = "",
    ) -> dict[str, Any]:
        """Execute an automation action safely, measuring latency, verifying, and logging."""
        if automation_permissions.is_emergency_stop_active():
            return {
                "ok": False,
                "error": "Emergency stop is active. Reset emergency stop before executing actions.",
                "emergency_stop": True,
            }

        t0 = time.time()
        self.status = "running"
        self.last_command = details or action_name

        try:
            res = handler()
            duration_ms = int((time.time() - t0) * 1000)
            ok = bool(res.get("ok", False))
            status_val = "success" if ok else "failed"

            # Check if action required confirmation
            if res.get("requires_confirmation"):
                status_val = "awaiting_confirmation"

            self.last_status = status_val
            self.last_result = res
            self.status = "idle"

            automation_logging.log_action(
                action_type=action_name,
                application_name=app_name,
                target=target,
                details=details or str(res),
                status=status_val,
                duration_ms=duration_ms,
                error=res.get("error", ""),
            )
            return res
        except Exception as exc:
            duration_ms = int((time.time() - t0) * 1000)
            self.status = "idle"
            self.last_status = "error"
            logger.exception("Error executing automation action %s: %s", action_name, exc)
            automation_logging.log_action(
                action_type=action_name,
                application_name=app_name,
                target=target,
                details=details,
                status="failed",
                duration_ms=duration_ms,
                error=str(exc),
            )
            return {"ok": False, "error": str(exc), "duration_ms": duration_ms}

    # ── High-Level Convenience Facade ─────────────────────────────────────────

    def launch_app(self, name: str, args: Optional[list[str] | str] = None) -> dict[str, Any]:
        return self.execute_action(
            "launch_application",
            lambda: application_launcher.launch_application(name, args=args),
            app_name=name,
            details=f"Launch application '{name}'",
        )

    def close_app(self, name: str, confirmed: bool = False) -> dict[str, Any]:
        return self.execute_action(
            "close_application",
            lambda: application_launcher.close_application(name, confirmed=confirmed),
            app_name=name,
            details=f"Close application '{name}'",
        )

    def manage_win(self, title_query: str, action: str) -> dict[str, Any]:
        return self.execute_action(
            f"window_{action}",
            lambda: window_manager.manage_window(title_query, action),
            target=title_query,
            details=f"Window {action}: '{title_query}'",
        )

    def type_into_win(self, text: str, target_window: str = "", press_enter: bool = False) -> dict[str, Any]:
        return self.execute_action(
            "type_text",
            lambda: keyboard_controller.type_text(text, target_window=target_window, press_enter=press_enter),
            target=target_window,
            details=f"Type {len(text)} characters into '{target_window or 'active window'}'",
        )

    def press_key_shortcut(self, shortcut: str, target_window: str = "") -> dict[str, Any]:
        return self.execute_action(
            "press_shortcut",
            lambda: keyboard_controller.press_shortcut(shortcut, target_window=target_window),
            target=target_window,
            details=f"Shortcut '{shortcut}' in '{target_window or 'active window'}'",
        )

    def take_screenshot(self) -> dict[str, Any]:
        return self.execute_action(
            "capture_screen",
            lambda: screenshot_manager.capture_screen(),
            details="Capture full desktop screenshot",
        )

    def read_selected(self) -> dict[str, Any]:
        return self.execute_action(
            "read_selected",
            lambda: clipboard_manager.read_currently_selected_file(),
            details="Read currently selected file or text",
        )


# Global singleton instance
automation_engine = WindowsAutomationEngine()
