"""Install the approval-watcher helper as a per-user autostart task."""

from __future__ import annotations

import os
import shutil
import subprocess  # nosec B404
import sys
import tempfile
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape  # nosec B406 - escaping output, not parsing XML

TASK_NAME = "Workspace Operator approvals watch"
WINDOWS_NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"


def _schtasks() -> str:
    return shutil.which("schtasks") or "schtasks"


def _default_user_id() -> str:
    user = os.environ.get("USERNAME") or ""
    domain = os.environ.get("USERDOMAIN") or ""
    return f"{domain}\\{user}" if domain and user else user


def build_watch_arguments(url: str, config_path: Optional[str] = None, log_file: Optional[str] = None,
                          wait_for_server: int = 300) -> str:
    args = ["-m", "workspace_operator"]
    if config_path:
        args.extend(["--config", str(config_path)])
    args.extend(["approvals", "watch", "--url", url, "--wait-for-server", str(int(wait_for_server))])
    if log_file:
        args.extend(["--log-file", str(log_file)])
    return subprocess.list2cmdline(args)


def build_windows_task_xml(
    python_exe: str,
    url: str,
    *,
    config_path: Optional[str] = None,
    log_file: Optional[str] = None,
    working_directory: Optional[str] = None,
    user_id: Optional[str] = None,
    wait_for_server: int = 300,
) -> str:
    """Return a Task Scheduler XML document for the watcher (pure, testable)."""
    arguments = build_watch_arguments(url, config_path, log_file, wait_for_server)
    working = working_directory or str(Path(python_exe).parent)
    user = user_id or _default_user_id()
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="{WINDOWS_NS}">
  <RegistrationInfo>
    <Description>Opens Workspace Operator approval requests in the default browser and keeps the helper heartbeat fresh</Description>
    <URI>\\{escape(TASK_NAME)}</URI>
  </RegistrationInfo>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
    </Principal>
  </Principals>
  <Settings>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Hidden>true</Hidden>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <RestartOnFailure>
      <Count>999</Count>
      <Interval>PT1M</Interval>
    </RestartOnFailure>
    <IdleSettings>
      <Duration>PT10M</Duration>
      <WaitTimeout>PT1H</WaitTimeout>
      <StopOnIdleEnd>true</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <UseUnifiedSchedulingEngine>true</UseUnifiedSchedulingEngine>
  </Settings>
  <Triggers>
    <LogonTrigger>
      <UserId>{escape(user)}</UserId>
    </LogonTrigger>
  </Triggers>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(python_exe)}</Command>
      <Arguments>{escape(arguments)}</Arguments>
      <WorkingDirectory>{escape(working)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _pythonw(python_exe: Optional[str] = None) -> Path:
    candidate = Path(python_exe) if python_exe else Path(sys.executable)
    if candidate.name.lower() == "python.exe":
        windowed = candidate.with_name("pythonw.exe")
        if windowed.exists():
            return windowed
    return candidate


def install_autostart(
    *,
    url: str,
    log_file: str,
    config_path: Optional[str] = None,
    python_exe: Optional[str] = None,
    task_name: str = TASK_NAME,
) -> str:
    if os.name != "nt":
        raise RuntimeError(
            "Automatic watcher installation is currently supported on Windows. "
            "On Linux/macOS run `workspace-operator approvals watch --wait-for-server 300 "
            "--log-file <path>` from a systemd user unit or launchd agent."
        )
    exe = _pythonw(python_exe)
    working = str(Path(config_path).parent) if config_path else str(Path.cwd())
    xml = build_windows_task_xml(
        str(exe),
        url,
        config_path=config_path,
        log_file=log_file,
        working_directory=working,
    )
    log_path = Path(log_file).expanduser()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False, encoding="utf-16") as handle:
        handle.write(xml)
        xml_path = handle.name
    try:
        result = subprocess.run(  # noqa: S603  # nosec B603 B607
            [_schtasks(), "/Create", "/TN", task_name, "/XML", xml_path, "/F"],
            capture_output=True, text=True, check=False,
        )
    finally:
        try:
            Path(xml_path).unlink()
        except OSError:
            pass
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"Could not register the Windows scheduled task: {detail}")
    # Start it now so approvals work without waiting for the next logon.
    subprocess.run(  # noqa: S603  # nosec B603 B607
        [_schtasks(), "/Run", "/TN", task_name],
        capture_output=True, text=True, check=False,
    )
    return (
        f"Installed Windows task '{task_name}' (runs at logon and restarts on failure).\n"
        f"Watcher log: {log_path}\n"
        f"Approval page: {url}/approvals"
    )


def uninstall_autostart(*, task_name: str = TASK_NAME) -> str:
    if os.name != "nt":
        raise RuntimeError("Remove the systemd/launchd unit manually on this platform.")
    result = subprocess.run(  # noqa: S603  # nosec B603 B607
        [_schtasks(), "/Delete", "/TN", task_name, "/F"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"Could not remove the Windows scheduled task: {detail}")
    return f"Removed Windows task '{task_name}'."


__all__ = [
    "TASK_NAME",
    "build_watch_arguments",
    "build_windows_task_xml",
    "install_autostart",
    "uninstall_autostart",
]
