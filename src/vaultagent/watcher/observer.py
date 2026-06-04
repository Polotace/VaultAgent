import asyncio
import time as _time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class _VaultHandler(FileSystemEventHandler):
    def __init__(self, queue: asyncio.Queue):
        self._queue = queue

    def on_created(self, event):
        if not event.is_directory:
            self._enqueue(event.src_path, "created")

    def on_modified(self, event):
        if not event.is_directory:
            self._enqueue(event.src_path, "modified")

    def on_deleted(self, event):
        if not event.is_directory:
            self._enqueue(event.src_path, "deleted")

    def _enqueue(self, path: str, action: str):
        if path.endswith(".md"):
            try:
                self._queue.put_nowait({
                    "path": path,
                    "action": action,
                    "ts": _time.time(),
                })
            except asyncio.QueueFull:
                pass


def start_watcher(vault_path: str, queue: asyncio.Queue) -> Observer:
    observer = Observer()
    handler = _VaultHandler(queue)
    observer.schedule(handler, vault_path, recursive=True)
    observer.start()
    return observer


def stop_watcher(observer: Observer):
    observer.stop()
    observer.join()
