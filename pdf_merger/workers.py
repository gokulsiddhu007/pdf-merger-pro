"""Background worker pool with thread-safe queue delivery to the Tk main thread."""

from __future__ import annotations

import queue
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Generic, TypeVar

T = TypeVar("T")


class UiEventQueue(Generic[T]):
    """Lightweight unbounded queue drained on the Tk main loop via ``after()``."""

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple[str, T]] = queue.Queue()

    def post(self, kind: str, payload: T) -> None:
        self._queue.put((kind, payload))

    def drain(self, handler: Callable[[str, T], None], max_items: int = 32) -> int:
        processed = 0
        while processed < max_items:
            try:
                kind, payload = self._queue.get_nowait()
            except queue.Empty:
                break
            handler(kind, payload)
            processed += 1
        return processed


class BackgroundTasks:
    """Manages bounded thumbnail inspection workers and cancellable merge threads."""

    def __init__(self, max_workers: int = 3) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pdf-worker")
        self._closed = False

    def submit(self, fn: Callable, *args, **kwargs) -> None:
        if self._closed:
            return
        try:
            self._executor.submit(fn, *args, **kwargs)
        except RuntimeError:
            pass

    def start_thread(self, target: Callable, *, name: str = "pdf-merge") -> threading.Thread:
        thread = threading.Thread(target=target, name=name, daemon=True)
        thread.start()
        return thread

    def shutdown(self) -> None:
        self._closed = True
        self._executor.shutdown(wait=False, cancel_futures=True)
