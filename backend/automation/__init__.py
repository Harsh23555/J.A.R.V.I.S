"""
automation package — Modular Windows Application Control & Automation Engine.
"""
from .engine import WindowsAutomationEngine, automation_engine
from .application_detection import (
    find_known_app_target,
    get_running_applications,
    is_application_running,
    list_installed_apps,
)
from .application_launcher import (
    close_application,
    launch_application,
    restart_application,
)
from .window_manager import (
    bring_window_to_front,
    find_windows_by_title,
    get_active_window,
    list_open_windows,
    manage_window,
    wait_for_window,
)
from .keyboard_controller import (
    press_key,
    press_shortcut,
    type_text,
)
from .mouse_controller import (
    click,
    double_click,
    drag_to,
    get_position,
    move_to,
    right_click,
    scroll,
)
from .windows_ui_automation import (
    click_button_by_name,
    get_window_ui_elements,
    handle_active_dialog,
    read_accessible_text,
    save_current_document,
)
from .screenshot_manager import (
    analyze_screen,
    capture_active_window,
    capture_screen,
    get_latest_screenshot,
)
from .clipboard_manager import (
    copy_selected_text,
    get_clipboard_text,
    paste_text,
    read_currently_selected_file,
    set_clipboard_text,
)
from .file_manager import (
    create_folder,
    delete_file_or_folder,
    open_folder,
    rename_file,
    search_files_on_computer,
)
from .system_controller import (
    lock_workstation,
    open_settings,
    power_action,
    set_brightness,
    set_volume,
)
from .browser_automation import (
    fill_browser_form,
    open_browser,
    open_website,
    search_google,
)
from .office_automation import (
    analyze_excel_data,
    create_excel_spreadsheet,
    create_word_document,
    write_report_in_word,
)
from .command_executor import (
    check_project_errors,
    find_flutter_project,
    open_project_in_ide,
    run_cmd,
    run_flutter_app,
    run_powershell,
)
from .automation_permissions import (
    cancel_automation,
    check_command_safety,
    check_form_safety,
    check_permission,
    is_emergency_stop_active,
    request_confirmation,
    reset_emergency_stop,
    resolve_confirmation,
    trigger_emergency_stop,
)
from .automation_logging import (
    clear_logs,
    get_last_action,
    get_recent_logs,
    log_action,
)

__all__ = [
    "WindowsAutomationEngine",
    "automation_engine",
    "application_detection",
    "application_launcher",
    "window_manager",
    "keyboard_controller",
    "mouse_controller",
    "windows_ui_automation",
    "screenshot_manager",
    "clipboard_manager",
    "file_manager",
    "system_controller",
    "browser_automation",
    "office_automation",
    "command_executor",
    "automation_permissions",
    "automation_logging",
]
