"""
system_monitor.py — Live Windows System Monitoring & Telemetry for JARVIS.
Tracks CPU, RAM, GPU/VRAM/temp, Disk usage & I/O, Network speed, Battery status,
running processes, startup applications, uptime, hardware info, alerts, and history.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import time
from collections import deque
from typing import Any

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore

from windows_control import list_open_windows

HISTORY_LEN = 60
_history: deque[dict[str, Any]] = deque(maxlen=HISTORY_LEN)
_last_net = {"ts": time.time(), "sent": 0, "recv": 0}
_last_disk = {"ts": time.time(), "read": 0, "write": 0}


def _gpu_metrics() -> list[dict[str, Any]]:
    gpus: list[dict[str, Any]] = []
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=2.5,
            )
            for line in out.strip().splitlines():
                p = [x.strip() for x in line.split(",")]
                if len(p) >= 5:
                    used = float(p[3])
                    total = float(p[4])
                    gpus.append({
                        "name": p[0],
                        "usage_pct": float(p[1]),
                        "temp_c": float(p[2]),
                        "vram_used_mb": used,
                        "vram_total_mb": total,
                        "vram_pct": round((used / total) * 100, 1) if total > 0 else 0.0,
                    })
        except Exception:
            pass
    return gpus


def get_system_snapshot() -> dict[str, Any]:
    global _last_net, _last_disk
    now = time.time()

    if not psutil:
        return _snapshot_powershell_fallback(now)

    cpu_pct = psutil.cpu_percent(interval=None)
    cpu_per_core = psutil.cpu_percent(interval=None, percpu=True)
    try:
        cpu_freq = psutil.cpu_freq()
    except Exception:
        cpu_freq = None
    vm = psutil.virtual_memory()
    try:
        swap = psutil.swap_memory()
    except Exception:
        swap = type("SwapFallback", (), {"total": 0, "used": 0, "percent": 0.0})()

    # Disk usage + I/O speed
    disks = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
            disks.append({
                "device": part.device,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "total_gb": round(usage.total / (1024 ** 3), 2),
                "used_gb": round(usage.used / (1024 ** 3), 2),
                "free_gb": round(usage.free / (1024 ** 3), 2),
                "percent": usage.percent,
            })
        except Exception:
            continue

    try:
        dio = psutil.disk_io_counters()
    except Exception:
        dio = None
    dt_d = max(now - _last_disk["ts"], 0.1)
    disk_read_mbps = round(((dio.read_bytes - _last_disk["read"]) / (1024 ** 2)) / dt_d, 2) if dio and _last_disk["read"] else 0.0
    disk_write_mbps = round(((dio.write_bytes - _last_disk["write"]) / (1024 ** 2)) / dt_d, 2) if dio and _last_disk["write"] else 0.0
    if dio:
        _last_disk = {"ts": now, "read": dio.read_bytes, "write": dio.write_bytes}

    # Network usage + speed
    try:
        nio = psutil.net_io_counters()
    except Exception:
        nio = None
    dt_n = max(now - _last_net["ts"], 0.1)
    net_up_kbps = round(((nio.bytes_sent - _last_net["sent"]) / 1024) / dt_n, 1) if nio and _last_net["sent"] else 0.0
    net_down_kbps = round(((nio.bytes_recv - _last_net["recv"]) / 1024) / dt_n, 1) if nio and _last_net["recv"] else 0.0
    if nio:
        _last_net = {"ts": now, "sent": nio.bytes_sent, "recv": nio.bytes_recv}

    # Battery
    try:
        bat = psutil.sensors_battery()
    except Exception:
        bat = None
    battery = (
        {
            "present": True,
            "percent": round(bat.percent, 1),
            "plugged_in": bat.power_plugged,
            "secs_left": bat.secsleft,
        }
        if bat
        else {"present": False}
    )

    gpus = _gpu_metrics()
    uptime_s = int(now - psutil.boot_time())

    # Alerts
    alerts: list[dict[str, str]] = []
    if cpu_pct > 85:
        alerts.append({"level": "warning", "message": f"High CPU usage: {cpu_pct}%"})
    if vm.percent > 88:
        alerts.append({"level": "warning", "message": f"High RAM usage: {vm.percent}%"})
    for g in gpus:
        if g["temp_c"] > 82:
            alerts.append({"level": "critical", "message": f"High GPU temperature ({g['name']}): {g['temp_c']}°C"})

    point = {
        "ts": now,
        "cpu_pct": cpu_pct,
        "ram_pct": vm.percent,
        "gpu_pct": gpus[0]["usage_pct"] if gpus else 0.0,
        "net_down_kbps": max(0.0, net_down_kbps),
        "net_up_kbps": max(0.0, net_up_kbps),
    }
    _history.append(point)

    return {
        "ok": True,
        "timestamp": now,
        "uptime_seconds": uptime_s,
        "hardware": {
            "os": f"{platform.system()} {platform.release()} ({platform.version()})",
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_cores_logical": psutil.cpu_count(logical=True),
            "cpu_cores_physical": psutil.cpu_count(logical=False),
        },
        "cpu": {
            "percent": cpu_pct,
            "per_core": cpu_per_core,
            "freq_mhz": round(cpu_freq.current, 0) if cpu_freq else 0,
        },
        "ram": {
            "total_gb": round(vm.total / (1024 ** 3), 2),
            "used_gb": round(vm.used / (1024 ** 3), 2),
            "available_gb": round(vm.available / (1024 ** 3), 2),
            "percent": vm.percent,
            "swap_percent": swap.percent,
        },
        "gpus": gpus,
        "disks": disks,
        "disk_activity": {"read_mbps": max(0.0, disk_read_mbps), "write_mbps": max(0.0, disk_write_mbps)},
        "network": {
            "upload_kbps": max(0.0, net_up_kbps),
            "download_kbps": max(0.0, net_down_kbps),
            "total_sent_gb": round(nio.bytes_sent / (1024 ** 3), 2) if nio else 0.0,
            "total_recv_gb": round(nio.bytes_recv / (1024 ** 3), 2) if nio else 0.0,
        },
        "battery": battery,
        "alerts": alerts,
        "history": list(_history),
    }


def _snapshot_powershell_fallback(now: float) -> dict[str, Any]:
    """Pure Windows PowerShell/CIM fallback when psutil is not installed."""
    cpu_pct = 0.0
    ram_total_gb = 0.0
    ram_avail_gb = 0.0
    ram_pct = 0.0
    ps = (
        "$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average; "
        "$os = Get-CimInstance Win32_OperatingSystem; "
        "Write-Output ($cpu.ToString() + '|' + $os.TotalVisibleMemorySize + '|' + $os.FreePhysicalMemory)"
    )
    try:
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=4).strip()
        parts = out.split("|")
        if len(parts) >= 3:
            cpu_pct = round(float(parts[0] or 0), 1)
            ram_total_gb = round(float(parts[1]) / (1024 ** 2), 2)
            ram_avail_gb = round(float(parts[2]) / (1024 ** 2), 2)
            ram_pct = round(((ram_total_gb - ram_avail_gb) / ram_total_gb) * 100, 1) if ram_total_gb > 0 else 0.0
    except Exception:
        pass

    point = {"ts": now, "cpu_pct": cpu_pct, "ram_pct": ram_pct, "gpu_pct": 0.0, "net_down_kbps": 0.0, "net_up_kbps": 0.0}
    _history.append(point)
    return {
        "ok": True,
        "timestamp": now,
        "uptime_seconds": 0,
        "hardware": {"os": f"{platform.system()} {platform.release()}", "cpu_cores_logical": os.cpu_count() or 1},
        "cpu": {"percent": cpu_pct, "per_core": [], "freq_mhz": 0},
        "ram": {"total_gb": ram_total_gb, "used_gb": round(ram_total_gb - ram_avail_gb, 2), "available_gb": ram_avail_gb, "percent": ram_pct},
        "gpus": _gpu_metrics(),
        "disks": [],
        "disk_activity": {"read_mbps": 0.0, "write_mbps": 0.0},
        "network": {"upload_kbps": 0.0, "download_kbps": 0.0, "total_sent_gb": 0.0, "total_recv_gb": 0.0},
        "battery": {"present": False},
        "alerts": [],
        "history": list(_history),
    }


def list_top_processes(limit: int = 25, sort_by: str = "memory") -> list[dict[str, Any]]:
    if not psutil:
        ps = f"Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First {int(limit)} Id,ProcessName,WorkingSet64 | ForEach-Object {{ Write-Output ($_.Id.ToString() + '|' + $_.ProcessName + '|' + [math]::Round($_.WorkingSet64/1MB,1)) }}"
        try:
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=4)
            res = []
            for ln in out.splitlines():
                p = ln.split("|")
                if len(p) >= 3:
                    res.append({"pid": int(p[0]), "name": p[1], "cpu_percent": 0.0, "memory_percent": float(p[2]), "status": "running"})
            return res
        except Exception:
            return []
    procs: list[dict[str, Any]] = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status"]):
        try:
            info = p.info
            procs.append({
                "pid": info["pid"],
                "name": info["name"] or "unknown",
                "cpu_percent": round(info.get("cpu_percent") or 0.0, 1),
                "memory_percent": round(info.get("memory_percent") or 0.0, 2),
                "status": info.get("status", ""),
            })
        except Exception:
            continue
    key = "cpu_percent" if sort_by == "cpu" else "memory_percent"
    procs.sort(key=lambda x: x[key], reverse=True)
    return procs[:limit]


def list_startup_apps() -> list[dict[str, str]]:
    """Read Windows Run registry keys for startup applications."""
    apps: list[dict[str, str]] = []
    ps = (
        "Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run' -ErrorAction SilentlyContinue | "
        "ForEach-Object { $_.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | "
        "ForEach-Object { Write-Output ($_.Name + '|' + $_.Value) } }"
    )
    try:
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=3)
        for line in out.strip().splitlines():
            if "|" in line:
                name, cmd = line.split("|", 1)
                apps.append({"name": name.strip(), "command": cmd.strip(), "scope": "CurrentUser"})
    except Exception:
        pass
    return apps


def get_running_apps() -> list[dict[str, Any]]:
    return list_open_windows()
