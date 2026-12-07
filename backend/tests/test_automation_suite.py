"""
test_automation_suite.py — Automated verification of the Windows Application Control Module.
Tests all 14 automation submodules, Brain heuristic planning for all voice commands,
and FastAPI endpoint contracts.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Add backend to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

import automation
from brain import brain
from main import (
    _register_brain_tools,
    api_win_active_window,
    api_win_clear_logs,
    api_win_emergency_stop,
    api_win_list,
    api_win_logs,
    api_win_reset_emergency_stop,
    api_win_running_apps,
    api_win_status,
)

# Ensure brain tools are registered
_register_brain_tools()


def test_automation_submodules():
    print("Testing 14 Automation Submodules...", flush=True)
    results = {}

    # 1. automation_logging
    print("  -> testing logging", flush=True)
    log_entry = automation.log_action("test_action", "TestApp", details="Testing logger")
    recent = automation.get_recent_logs(limit=5)
    results["logging"] = bool(log_entry.get("id")) and len(recent) > 0

    # 2. automation_permissions
    print("  -> testing permissions", flush=True)
    safety_check = automation.check_command_safety("dir")
    destr_check = automation.check_command_safety("del /f /s C:\\*")
    estop_res = automation.trigger_emergency_stop()
    is_stopped = automation.is_emergency_stop_active()
    reset_res = automation.reset_emergency_stop()
    results["permissions"] = (
        safety_check["safe"]
        and not destr_check["safe"]
        and is_stopped
        and not automation.is_emergency_stop_active()
    )

    # 3. application_detection
    print("  -> testing app_detection", flush=True)
    installed = automation.list_installed_apps(query="notepad")
    running = automation.get_running_applications()
    results["app_detection"] = len(installed) > 0 and isinstance(running, list)

    # 4. window_manager
    print("  -> testing window_manager", flush=True)
    active_win = automation.get_active_window()
    wins = automation.list_open_windows()
    results["window_manager"] = active_win.get("ok") is not None and isinstance(wins, list)

    # 5. keyboard_controller
    print("  -> testing keyboard", flush=True)
    shortcuts_ok = "copy" in automation.keyboard_controller.KEY_MAPPINGS
    results["keyboard"] = shortcuts_ok

    # 6. mouse_controller
    print("  -> testing mouse", flush=True)
    pos = automation.get_position()
    results["mouse"] = "x" in pos and "y" in pos

    # 7. windows_ui_automation
    print("  -> testing ui_automation", flush=True)
    dialog_check = automation.handle_active_dialog("detect")
    results["ui_automation"] = dialog_check.get("ok") is True

    # 8. screenshot_manager
    print("  -> testing screenshot", flush=True)
    shot = automation.capture_screen()
    results["screenshot"] = shot.get("ok") is True and len(shot.get("image_base64", "")) > 100

    # 9. clipboard_manager
    print("  -> testing clipboard", flush=True)
    automation.set_clipboard_text("JARVIS_TEST_CLIPBOARD_123")
    clip_txt = automation.get_clipboard_text()
    results["clipboard"] = "JARVIS_TEST_CLIPBOARD_123" in clip_txt.get("text", "")

    # 10. file_manager
    print("  -> testing file_manager", flush=True)
    test_fold = backend_dir / "jarvis_test_folder"
    create_fold_res = automation.create_folder(str(test_fold))
    results["file_manager"] = create_fold_res.get("ok") is True
    try:
        if test_fold.exists():
            test_fold.rmdir()
    except Exception:
        pass

    # 11. system_controller
    print("  -> testing system", flush=True)
    vol_res = automation.set_volume("up")
    results["system"] = vol_res.get("ok") is True

    # 12. browser_automation
    print("  -> testing browser", flush=True)
    form_safe = automation.check_form_safety({"card_number": "4111222233334444"})
    results["browser"] = not form_safe["safe"]

    # 13. office_automation
    print("  -> testing office", flush=True)
    test_docx = backend_dir / "test_doc.docx"
    doc_res = automation.create_word_document(
        title="Test Word Document",
        sections=[{"heading": "Intro", "paragraphs": ["This is a test paragraph."]}],
        output_path=str(test_docx),
        open_in_word=False,
    )
    test_xlsx = backend_dir / "test_sheet.xlsx"
    sheet_res = automation.create_excel_spreadsheet(
        title="Test Excel Spreadsheet",
        headers=["Item", "Cost"],
        rows=[["Alpha", 100], ["Beta", 200]],
        formulas={"B": "=SUM(B2:B3)"},
        output_path=str(test_xlsx),
        open_in_excel=False,
    )
    results["office"] = doc_res.get("ok") is True and sheet_res.get("ok") is True
    try:
        if test_docx.exists():
            test_docx.unlink()
        if test_xlsx.exists():
            test_xlsx.unlink()
    except Exception:
        pass

    # 14. command_executor
    print("  -> testing command_executor", flush=True)
    ps_res = automation.run_powershell("Write-Output 'JARVIS_OK'")
    results["command_executor"] = ps_res.get("ok") is True and "JARVIS_OK" in ps_res.get("stdout", "")

    # Engine status
    print("  -> testing engine", flush=True)
    eng_status = automation.automation_engine.get_status()
    results["engine"] = eng_status.get("ok") is True

    for mod, passed in results.items():
        status_label = "PASS" if passed else "FAIL"
        print(f"  [{status_label}] {mod}", flush=True)

    all_passed = all(results.values())
    print(f"Submodules Test: {'ALL PASSED' if all_passed else 'SOME FAILED'}\n", flush=True)
    return all_passed


def test_voice_commands_heuristic_plan():
    print("Testing Natural Voice Commands Heuristic Planning...", flush=True)
    commands = [
        ("Open Word.", "win_launch_app"),
        ("Open Antigravity.", "win_launch_app"),
        ("Open my Flutter project.", "win_open_flutter"),
        ("Write a report in Word.", "win_word_report"),
        ("Create an Excel spreadsheet.", "win_excel_create"),
        ("Open Chrome and search Google.", "browser_search_google"),
        ("Find a file on my computer.", "win_find_file"),
        ("Open a folder.", "win_open_folder"),
        ("Take a screenshot.", "win_screenshot"),
        ("Switch between applications.", "win_manage_window"),
        ("Minimize or maximize a window.", "win_manage_window"),
        ("Close an application.", "win_close_app"),
        ("Copy and paste text.", "win_copy"),
        ("Rename a file.", "win_rename_file"),
        ("Create a folder.", "win_create_folder"),
        ("Open PowerShell.", "win_launch_app"),
        ("Run my Flutter application.", "win_flutter_run"),
        ("Check my project errors.", "win_flutter_errors"),
        ("Read the currently selected file.", "win_read_selected_file"),
        ("Explain what is displayed on my screen.", "win_analyze_screen"),
        ("Fill in a form.", "win_browser_form"),
        ("Prepare a WhatsApp message.", "whatsapp_open_chat"),
        ("Increase or decrease volume.", "win_volume"),
        ("Lock Windows.", "win_power"),
    ]

    all_ok = True
    for cmd, expected_tool in commands:
        steps = brain._heuristic_plan(cmd, source="voice")
        tools = [s.tool for s in steps]
        passed = expected_tool in tools
        if not passed:
            all_ok = False
        status_label = "PASS" if passed else "FAIL"
        print(f"  [{status_label}] '{cmd}' -> planned tools: {tools}", flush=True)

    print(f"Voice Commands Planning: {'ALL PASSED' if all_ok else 'SOME FAILED'}\n", flush=True)
    return all_ok


def test_fastapi_endpoints():
    print("Testing FastAPI Windows Application Control Routes...", flush=True)

    tests = [
        ("api_win_status", api_win_status),
        ("api_win_running_apps", api_win_running_apps),
        ("api_win_list", api_win_list),
        ("api_win_logs", api_win_logs),
        ("api_win_active_window", api_win_active_window),
        ("api_win_emergency_stop", api_win_emergency_stop),
        ("api_win_reset_emergency_stop", api_win_reset_emergency_stop),
    ]

    all_ok = True
    for name, fn in tests:
        try:
            res = fn()
            passed = res is not None
            if not passed:
                all_ok = False
            status_label = "PASS" if passed else "FAIL"
            print(f"  [{status_label}] {name}", flush=True)
        except Exception as exc:
            all_ok = False
            print(f"  [FAIL] {name}: {exc}", flush=True)

    print(f"FastAPI Routes Test: {'ALL PASSED' if all_ok else 'SOME FAILED'}\n", flush=True)
    return all_ok


if __name__ == "__main__":
    sub_ok = test_automation_submodules()
    voice_ok = test_voice_commands_heuristic_plan()
    api_ok = test_fastapi_endpoints()

    if sub_ok and voice_ok and api_ok:
        print("==================================================", flush=True)
        print("ALL AUTOMATION & VOICE TESTS PASSED SUCCESSFULLY!", flush=True)
        print("==================================================", flush=True)
        sys.exit(0)
    else:
        print("ERROR: Some tests failed.", flush=True)
        sys.exit(1)
