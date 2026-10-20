import asyncio
from datetime import datetime, time

import pytest

from services import database_backup_service


def test_database_backup_time_parser_accepts_hhmm_and_hh_colon_mm():
    assert database_backup_service._parse_schedule_time("2330") == time(23, 30)
    assert database_backup_service._parse_schedule_time("23:30") == time(23, 30)


def test_database_backup_uses_external_dir_in_container(monkeypatch, tmp_path):
    external_dir = tmp_path / "external"
    monkeypatch.setattr(database_backup_service, "DATABASE_BACKUP_EXTERNAL_DIR", external_dir)
    monkeypatch.setattr(database_backup_service, "is_running_in_container", lambda: True)

    assert database_backup_service.backup_output_dir() == external_dir


def test_database_backup_uses_local_app_dir_outside_container(monkeypatch, tmp_path):
    local_dir = tmp_path / "local"
    monkeypatch.setattr(database_backup_service, "DATABASE_BACKUP_LOCAL_DIR", local_dir)
    monkeypatch.setattr(database_backup_service, "is_running_in_container", lambda: False)

    assert database_backup_service.backup_output_dir() == local_dir


def test_database_backup_once_creates_backup_and_done_marker(monkeypatch, tmp_path):
    backup_date = datetime(2026, 7, 27).date()
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/postgres")
    monkeypatch.setattr(database_backup_service, "DATABASE_BACKUP_LOCAL_DIR", tmp_path)
    monkeypatch.setattr(database_backup_service, "is_running_in_container", lambda: False)
    monkeypatch.setattr(database_backup_service.shutil, "which", lambda _name: "/usr/bin/pg_dump")

    def fake_run(command, check, capture_output, text):
        output_path = command[command.index("--file") + 1]
        with open(output_path, "wb") as output_file:
            output_file.write(b"backup")

    monkeypatch.setattr(database_backup_service.subprocess, "run", fake_run)

    first_result = database_backup_service.create_database_backup_once(backup_date)
    second_result = database_backup_service.create_database_backup_once(backup_date)

    assert first_result is not None
    assert first_result.backup_path.exists()
    assert first_result.size_bytes == 6
    assert second_result is None
    assert (tmp_path / "quimba_database_2026-07-27.done").exists()


def test_database_backup_service_runs_at_scheduled_time(monkeypatch):
    current_time = datetime(2026, 7, 27, 23, 29)
    backup_dates = []
    sleep_seconds = []

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return current_time

    async def sleep_without_waiting(seconds):
        nonlocal current_time
        sleep_seconds.append(seconds)
        current_time = datetime(2026, 7, 27, 23, 30)

    def backup_once(backup_date):
        backup_dates.append(backup_date)
        raise asyncio.CancelledError()

    def setting_value(parameter, default):
        assert parameter == database_backup_service.DATABASE_BACKUP_TIME_PARAMETER
        assert default == database_backup_service.DEFAULT_DATABASE_BACKUP_TIME
        return "23:30"

    monkeypatch.setattr(database_backup_service, "_conf_setting_value", setting_value)
    monkeypatch.setattr(database_backup_service, "datetime", FixedDateTime)
    monkeypatch.setattr(database_backup_service.asyncio, "sleep", sleep_without_waiting)
    monkeypatch.setattr(database_backup_service, "create_database_backup_once", backup_once)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(database_backup_service.run_database_backup_service())

    assert sleep_seconds == [60]
    assert backup_dates == [current_time.date()]
