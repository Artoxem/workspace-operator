"""Autostart task XML generation (no OS task is registered in tests)."""

from workspace_operator.autostart import build_watch_arguments, build_windows_task_xml


def test_watch_arguments_include_retry_log_and_config():
    args = build_watch_arguments(
        "http://127.0.0.1:18765",
        config_path="D:/work/config.yaml",
        log_file="D:/work/watch.log",
        wait_for_server=120,
    )
    assert "-m workspace_operator" in args
    assert "--config" in args and "config.yaml" in args
    assert "approvals watch" in args
    assert "--url http://127.0.0.1:18765" in args
    assert "--wait-for-server 120" in args
    assert "--log-file" in args and "watch.log" in args


def test_windows_task_xml_points_at_pythonw_and_watcher():
    xml = build_windows_task_xml(
        "C:/Python/pythonw.exe",
        "http://127.0.0.1:18765",
        config_path="D:/work/config.yaml",
        log_file="D:/work/watch.log",
        working_directory="D:/work",
        user_id="ATROXEM/artox",
    )
    assert "<LogonTrigger>" in xml
    assert "pythonw.exe" in xml
    assert "approvals watch" in xml
    assert "wait-for-server" in xml
    assert "InteractiveToken" in xml
    assert "RestartOnFailure" in xml
    assert "IgnoreNew" in xml

