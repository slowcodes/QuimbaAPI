from collections import deque
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from dtos.auth import UserDTO
from security.dependencies import get_current_active_user


log_router = APIRouter(prefix="/api/logs", tags=["Logs"])

LOG_FILE = Path(__file__).resolve().parents[1] / "app.log"


@log_router.get("/")
def read_logs(
    lines: int = Query(200, ge=1, le=5000),
    *,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
):
    if not LOG_FILE.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Log file not found",
        )

    try:
        with LOG_FILE.open("r", encoding="utf-8", errors="replace") as file:
            log_lines = list(deque(file, maxlen=lines))
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to read log file: {exc}",
        )

    return {
        "data": [line.rstrip("\n") for line in log_lines],
        "total": len(log_lines),
        "file": LOG_FILE.name,
    }
