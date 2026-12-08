"""Non-blocking PySide6 QThreadPool worker bridge for asyncio coroutines with clean shutdown."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from app.core.logging_setup import redact_secrets

logger = logging.getLogger("hanamedia.workers")


class WorkerSignals(QObject):
    """Qt signals marshaled safely back to the GUI main thread."""

    finished = Signal(object)
    error = Signal(str)
    done = Signal()


class CoroutineWorker(QRunnable):
    """Executes an async coroutine factory inside an isolated event loop on a QThreadPool worker."""

    def __init__(self, coro_factory: Callable[[], Coroutine[Any, Any, Any]]) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._coro_factory = coro_factory
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            result = asyncio.run(self._coro_factory())
            self.signals.finished.emit(result)
        except Exception as exc:  # noqa: BLE001
            msg = redact_secrets(str(exc)) or type(exc).__name__
            logger.debug("Worker coroutine failed: %s", msg)
            self.signals.error.emit(msg)
        finally:
            self.signals.done.emit()


class AsyncTaskRunner(QObject):
    """Tracked QThreadPool runner preventing GC of active signals and ensuring clean shutdown on app exit."""

    def __init__(self, max_threads: int = 8, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(max(2, max_threads))
        self._active_signals: set[WorkerSignals] = set()

    def submit(
        self,
        coro_factory: Callable[[], Coroutine[Any, Any, Any]],
        *,
        on_success: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        worker = CoroutineWorker(coro_factory)
        signals = worker.signals
        self._active_signals.add(signals)

        if on_success:
            signals.finished.connect(on_success)
        if on_error:
            signals.error.connect(on_error)

        def _cleanup() -> None:
            self._active_signals.discard(signals)
            if on_done:
                on_done()

        signals.done.connect(_cleanup)
        self._pool.start(worker)

    def wait_for_shutdown(self, timeout_ms: int = 5000) -> bool:
        self._pool.clear()
        return self._pool.waitForDone(timeout_ms)
