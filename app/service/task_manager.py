"""Persistent training task manager backed by SQLAlchemy + bounded worker pool.

替代原先的进程内内存字典 + FastAPI BackgroundTasks：
- 任务状态持久化到 `training_tasks` 表，重启不丢失；
- 使用独立有界线程池执行任务，避免占用 Web 请求生命周期；
- 每个任务绑定 `threading.Event` 与 `Future`，支持真实取消（排队中直接取消，运行中阶段检查中止）。
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
import threading
from typing import Any, Callable, Dict, List, Optional
import uuid

from app.data.models import TrainingTask
from app.data.mysql_client import get_mysql_client


class TaskCancelledError(Exception):
    """Raised when a running training task observes cancellation."""


def _serialize_task(task: TrainingTask) -> Dict[str, Any]:
    return {
        "task_id": task.task_id,
        "task_type": task.task_type,
        "status": task.status,
        "progress": float(task.progress or 0.0),
        "params": task.params,
        "output_path": task.output_path,
        "model_path": task.model_path,
        "stats": task.stats,
        "error": task.error,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }


class TrainingTaskManager:
    """Thread-safe persistent training task manager."""

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="healthflow-train",
        )
        self._lock = threading.Lock()
        self._cancel_events: Dict[str, threading.Event] = {}
        self._futures: Dict[str, Future] = {}

    def _ensure_tables(self) -> None:
        client = get_mysql_client()
        if not client._tables_initialized:
            client.create_tables()

    def create_task(self, task_type: str, params: Dict[str, Any]) -> Dict[str, Any]:
        self._ensure_tables()
        task_id = str(uuid.uuid4())
        now = datetime.now()
        with get_mysql_client().get_session() as db:
            row = TrainingTask(
                task_id=task_id,
                task_type=task_type,
                status="QUEUED",
                progress=0.0,
                params=params,
                created_at=now,
                updated_at=now,
            )
            db.add(row)
            db.flush()
            data = _serialize_task(row)
        with self._lock:
            self._cancel_events[task_id] = threading.Event()
        return data

    def update_status(
        self,
        task_id: str,
        status: str,
        progress: float = 0.0,
        *,
        output_path: Optional[str] = None,
        model_path: Optional[str] = None,
        stats: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        allow_overwrite_cancelled: bool = False,
    ) -> Optional[Dict[str, Any]]:
        self._ensure_tables()
        with get_mysql_client().get_session() as db:
            row = db.query(TrainingTask).filter(TrainingTask.task_id == task_id).first()
            if row is None:
                return None
            if row.status == "CANCELLED" and not allow_overwrite_cancelled:
                return _serialize_task(row)
            row.status = status
            row.progress = float(progress)
            row.updated_at = datetime.now()
            if output_path is not None:
                row.output_path = output_path
            if model_path is not None:
                row.model_path = model_path
            if stats is not None:
                row.stats = stats
            if error is not None:
                row.error = error
            db.flush()
            return _serialize_task(row)

    def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        self._ensure_tables()
        with get_mysql_client().get_session() as db:
            row = db.query(TrainingTask).filter(TrainingTask.task_id == task_id).first()
            return _serialize_task(row) if row is not None else None

    def list_tasks(self, limit: int = 100) -> List[Dict[str, Any]]:
        self._ensure_tables()
        with get_mysql_client().get_session() as db:
            rows = (
                db.query(TrainingTask)
                .order_by(TrainingTask.created_at.desc())
                .limit(limit)
                .all()
            )
            return [_serialize_task(r) for r in rows]

    def is_cancelled(self, task_id: str) -> bool:
        with self._lock:
            event = self._cancel_events.get(task_id)
            if event is not None and event.is_set():
                return True
        task = self.get_task(task_id)
        return bool(task and task.get("status") == "CANCELLED")

    def check_cancelled(self, task_id: str) -> None:
        if self.is_cancelled(task_id):
            raise TaskCancelledError(f"Task {task_id} was cancelled")

    def submit(
        self,
        task_id: str,
        worker_fn: Callable[[str], None],
    ) -> Future:
        def _runner() -> None:
            try:
                self.check_cancelled(task_id)
                worker_fn(task_id)
            except TaskCancelledError:
                self.update_status(
                    task_id,
                    "CANCELLED",
                    self._current_progress(task_id),
                    allow_overwrite_cancelled=True,
                )
            finally:
                with self._lock:
                    self._futures.pop(task_id, None)
                    self._cancel_events.pop(task_id, None)

        future = self._executor.submit(_runner)
        with self._lock:
            self._futures[task_id] = future
        return future

    def _current_progress(self, task_id: str) -> float:
        task = self.get_task(task_id)
        return float(task["progress"]) if task else 0.0

    def cancel_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        task = self.get_task(task_id)
        if task is None:
            return None
        if task["status"] in {"COMPLETED", "FAILED"}:
            return task

        with self._lock:
            event = self._cancel_events.get(task_id)
            if event is not None:
                event.set()
            future = self._futures.get(task_id)
            if future is not None:
                future.cancel()

        return self.update_status(
            task_id,
            "CANCELLED",
            task["progress"],
            allow_overwrite_cancelled=True,
        )


_task_manager: Optional[TrainingTaskManager] = None


def get_training_task_manager() -> TrainingTaskManager:
    global _task_manager
    if _task_manager is None:
        _task_manager = TrainingTaskManager()
    return _task_manager
