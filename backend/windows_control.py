"""
windows_control.py — Windows 10/11 Application & Desktop Automation Facade.
Provides backward-compatible interface delegating to the modular automation package
(application_detection, application_launcher, window_manager, keyboard_controller,
mouse_controller, windows_ui_automation, screenshot_manager, clipboard_manager,
file_manager, system_controller, browser_automation, office_automation,
command_executor, automation_permissions, automation_logging).
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import automation

logger = logging.getLogger("jarvis.windows_control")

# Re-export emergency controls
trigger_emergency_stop = automation.trigger_emergency_stop
reset_emergency_stop = automation.reset_emergency_stop
cancel_automation = automation.cancel_automation
is_emergency_stop_active = automation.is_emergency_stop_active

# Window management
get_active_window = automation.get_active_window
list_open_windows = automation.list_open_windows
manage_window = automation.manage_window
bring_window_to_front = automation.bring_window_to_front
find_windows_by_title = automation.find_windows_by_title

# Application discovery & lifecycle
list_installed_apps = automation.list_installed_apps
get_running_apps = automation.get_running_applications
get_running_applications = automation.get_running_applications
launch_application = automation.launch_application
close_application = automation.close_application
restart_application = automation.restart_application

# System & hardware controls
set_volume = automation.set_volume
set_brightness = automation.set_brightness
open_windows_setting = automation.open_settings
power_action = automation.power_action


def send_windows_notification(title: str, message: str) -> dict[str, Any]:
    """Send a native Windows toast notification."""
    import subprocess
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
        "$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
        f"$template.GetElementsByTagName('text')[0].AppendChild($template.CreateTextNode('{title.replace(chr(39), '')}')) > $null; "
        f"$template.GetElementsByTagName('text')[1].AppendChild($template.CreateTextNode('{message.replace(chr(39), '')}')) > $null; "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('JARVIS').Show($toast);"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "title": title}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# Clipboard & selection
get_clipboard = automation.get_clipboard_text
set_clipboard = automation.set_clipboard_text
copy_selected_text = automation.copy_selected_text
paste_text = automation.paste_text
read_currently_selected_file = automation.read_currently_selected_file

# Screen capture & vision
capture_screen = automation.capture_screen
capture_active_window = automation.capture_active_window
analyze_screen = automation.analyze_screen
get_latest_screenshot = automation.get_latest_screenshot

# Input automation
def mouse_action(action: str, x: Optional[int] = None, y: Optional[int] = None, button: str = "left") -> dict[str, Any]:
    act = action.lower().strip()
    if act == "move" and x is not None and y is not None:
        return automation.move_to(x, y)
    elif act == "click":
        return automation.click(x, y, button=button)
    elif act == "double_click":
        return automation.double_click(x, y)
    elif act == "right_click":
        return automation.right_click(x, y)
    elif act == "scroll":
        return automation.scroll()
    return {"ok": False, "error": f"Unknown mouse action '{action}'"}


def keyboard_action(action: str, text: str = "", keys: Optional[list[str]] = None) -> dict[str, Any]:
    act = action.lower().strip()
    if act == "type" and text:
        return automation.type_text(text)
    elif act == "press" and text:
        return automation.press_key(text)
    elif act == "hotkey" and keys:
        return automation.press_shortcut("+".join(keys))
    return {"ok": False, "error": f"Unknown keyboard action '{action}'"}


type_into_window = automation.type_text
keyboard_shortcut = automation.press_shortcut

# File automation
open_folder = automation.open_folder
create_folder = automation.create_folder
rename_file = automation.rename_file
delete_file_or_folder = automation.delete_file_or_folder
search_files_on_computer = automation.search_files_on_computer

# Browser automation
open_browser = automation.open_browser
search_google = automation.search_google
open_website = automation.open_website
fill_browser_form = automation.fill_browser_form

# Office automation
create_word_document = automation.create_word_document
write_report_in_word = automation.write_report_in_word
create_excel_spreadsheet = automation.create_excel_spreadsheet
analyze_excel_data = automation.analyze_excel_data

# Command & developer execution
run_powershell = automation.run_powershell
run_cmd = automation.run_cmd
run_flutter_app = automation.run_flutter_app
check_project_errors = automation.check_project_errors
open_project_in_ide = automation.open_project_in_ide

# UI Automation
get_window_ui_elements = automation.get_window_ui_elements
read_accessible_text = automation.read_accessible_text
click_button_by_name = automation.click_button_by_name
handle_active_dialog = automation.handle_active_dialog
save_current_document = automation.save_current_document

# Engine status & logs
get_automation_status = automation.automation_engine.get_status
get_recent_logs = automation.get_recent_logs
clear_logs = automation.clear_logs
