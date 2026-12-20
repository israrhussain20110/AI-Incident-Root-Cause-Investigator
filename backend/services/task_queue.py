"""
Async background task queue with status tracking.
Uses asyncio for simplicity — production would upgrade to Celery/ARQ.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Coroutine
import traceback

import structlog

logger = structlog.get_logger()


class TaskStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskInfo:
    __slots__ = ("id", "status", "created_at", "started_at", "completed_at",
                 "result", "error", "progress")

    def __init__(self, task_id: str) -> None:
        self.id = task_id
        self.status = TaskStatus.QUEUED
        self.created_at = datetime.now(timezone.utc)
        self.started_at: datetime | None = None
        self.completed_at: datetime | None = None
        self.result: dict | None = None
        self.error: str | None = None
        self.progress: str | None = None

    def to_dict(self) -> dict:
        return {
            "task_id": self.id,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "result": self.result,
            "error": self.error,
            "progress": self.progress,
        }


class TaskQueue:
    """In-process async task queue with status tracking."""

    def __init__(self) -> None:
        self._tasks: dict[str, TaskInfo] = {}
        self._running_tasks: set[asyncio.Task] = set()
        self._max_history = 200

    def submit(
        self,
        coro_func: Callable[..., Coroutine[Any, Any, dict]],
        *args: Any,
    ) -> str:
        """Submit an async function for background execution. Returns task_id."""
        task_id = str(uuid.uuid4())
        info = TaskInfo(task_id)
        self._tasks[task_id] = info
        task = asyncio.create_task(self._execute(info, coro_func, *args))
        self._running_tasks.add(task)
        task.add_done_callback(self._running_tasks.discard)
        self._prune_history()
        return task_id

    async def _execute(
        self,
        info: TaskInfo,
        coro_func: Callable[..., Coroutine[Any, Any, dict]],
        *args: Any,
    ) -> None:
        info.status = TaskStatus.PROCESSING
        info.started_at = datetime.now(timezone.utc)
        try:
            result = await coro_func(*args)
            info.status = TaskStatus.COMPLETED
            info.result = result
            logger.info("task_completed", task_id=info.id)
        except Exception as exc:
            info.status = TaskStatus.FAILED
            info.error = str(exc)
            logger.error("task_failed", task_id=info.id, error=str(exc), trace=traceback.format_exc())
        finally:
            info.completed_at = datetime.now(timezone.utc)

    def get_status(self, task_id: str) -> TaskInfo | None:
        return self._tasks.get(task_id)

    def _prune_history(self) -> None:
        if len(self._tasks) > self._max_history:
            completed = [
                k for k, v in self._tasks.items()
                if v.status in (TaskStatus.COMPLETED, TaskStatus.FAILED)
            ]
            for k in completed[: len(completed) // 2]:
                del self._tasks[k]


# Global singleton
task_queue = TaskQueue()
