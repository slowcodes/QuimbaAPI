import asyncio
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATABASE_BACKUP_TIME_PARAMETER = "Automatic_database_backup_time"
DEFAULT_DATABASE_BACKUP_TIME = "21:59"
DATABASE_BACKUP_EXTERNAL_DIR = Path(os.getenv("DATABASE_BACKUP_EXTERNAL_DIR", "/app/backups"))
DATABASE_BACKUP_LOCAL_DIR = Path(os.getenv("DATABASE_BACKUP_LOCAL_DIR", str(PROJECT_ROOT / "backups" / "database")))
DATABASE_BACKUP_PREFIX = os.getenv("DATABASE_BACKUP_PREFIX", "quimba_database")


@dataclass
class DatabaseBackupResult:
    backup_date: date
    backup_path: Path
    size_bytes: int


def is_running_in_container() -> bool:
    env_value = os.getenv("RUNNING_IN_CONTAINER") or os.getenv("DOCKER_CONTAINER")
    if env_value and env_value.lower() in {"1", "true", "yes"}:
        return True
    return Path("/.dockerenv").exists()


def backup_output_dir() -> Path:
    if is_running_in_container():
        return DATABASE_BACKUP_EXTERNAL_DIR
    return DATABASE_BACKUP_LOCAL_DIR


def _parse_schedule_time(value: str) -> time:
    normalized = value.strip()
    if ":" in normalized:
        hour, minute = normalized.split(":", maxsplit=1)
    elif len(normalized) == 4 and normalized.isdigit():
        hour, minute = normalized[:2], normalized[2:]
    else:
        raise ValueError("DATABASE_BACKUP_TIME must be in HH:MM or HHMM format")
    return time(hour=int(hour), minute=int(minute))


def _next_run_at(now: datetime, schedule_time: time) -> datetime:
    run_at = datetime.combine(now.date(), schedule_time, tzinfo=now.tzinfo)
    if run_at <= now:
        run_at += timedelta(days=1)
    return run_at


def _conf_setting_value(parameter: str, default: str) -> str:
    from db import SessionLocal
    from repos.conf_setting_repository import ConfSettingRepository

    db = SessionLocal()
    try:
        setting = ConfSettingRepository(db).get_by_parameter(parameter)
        if setting and setting.param_value:
            return setting.param_value
        return default
    except Exception:
        logger.exception("Failed to load conf_setting parameter=%s", parameter)
        return default
    finally:
        db.close()


def _database_url() -> str:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not set")
    return database_url


def _ensure_pg_dump_available() -> None:
    if shutil.which("pg_dump") is None:
        raise RuntimeError("pg_dump is not installed or not available on PATH")


def create_database_backup(backup_date: Optional[date] = None) -> DatabaseBackupResult:
    _ensure_pg_dump_available()
    database_url = _database_url()
    backup_date = backup_date or date.today()
    output_dir = backup_output_dir()
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    backup_path = output_dir / f"{DATABASE_BACKUP_PREFIX}_{backup_date.isoformat()}_{timestamp}.dump"
    temp_path = backup_path.with_suffix(".dump.tmp")

    try:
        subprocess.run(
            ["pg_dump", "--format=custom", "--no-owner", "--no-privileges", "--file", str(temp_path), database_url],
            check=True,
            capture_output=True,
            text=True,
        )
        temp_path.replace(backup_path)
    except subprocess.CalledProcessError as exc:
        temp_path.unlink(missing_ok=True)
        stderr = (exc.stderr or "").strip()
        raise RuntimeError(f"pg_dump failed: {stderr}") from exc
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise

    return DatabaseBackupResult(
        backup_date=backup_date,
        backup_path=backup_path,
        size_bytes=backup_path.stat().st_size,
    )


def create_database_backup_once(backup_date: date) -> Optional[DatabaseBackupResult]:
    output_dir = backup_output_dir()
    output_dir.mkdir(parents=True, exist_ok=True)

    done_path = output_dir / f"{DATABASE_BACKUP_PREFIX}_{backup_date.isoformat()}.done"
    lock_path = output_dir / f"{DATABASE_BACKUP_PREFIX}_{backup_date.isoformat()}.lock"
    if done_path.exists():
        logger.info("Database backup already completed for %s", backup_date)
        return None

    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        logger.info("Database backup already running for %s", backup_date)
        return None

    try:
        with os.fdopen(fd, "w") as lock_file:
            lock_file.write(datetime.now().astimezone().isoformat())

        result = create_database_backup(backup_date)
        done_path.write_text(f"{datetime.now().astimezone().isoformat()} {result.backup_path.name}\n")
        return result
    except Exception:
        done_path.unlink(missing_ok=True)
        raise
    finally:
        lock_path.unlink(missing_ok=True)


async def run_database_backup_service() -> None:
    while True:
        schedule_time = _parse_schedule_time(
            _conf_setting_value(DATABASE_BACKUP_TIME_PARAMETER, DEFAULT_DATABASE_BACKUP_TIME)
        )
        logger.info("Database backup service scheduled for %s", schedule_time.strftime("%H:%M"))
        now = datetime.now().astimezone()
        run_at = _next_run_at(now, schedule_time)
        await asyncio.sleep((run_at - now).total_seconds())

        backup_date = run_at.date()
        try:
            result = await asyncio.to_thread(create_database_backup_once, backup_date)
            if result is not None:
                logger.info(
                    "Database backup completed: date=%s path=%s size_bytes=%s",
                    result.backup_date,
                    result.backup_path,
                    result.size_bytes,
                )
        except Exception:
            logger.exception("Database backup service failed")
