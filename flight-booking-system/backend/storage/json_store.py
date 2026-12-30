import json
import os
import shutil
import tempfile
import threading
from typing import Any


class JsonStore:
    """
    Thread-safe JSON persistence layer with atomic file replacement and .bak backups.
    Uses a per-file reentrant lock to prevent concurrent write corruption.
    """

    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self._locks: dict[str, threading.RLock] = {}
        self._global_lock = threading.Lock()

    def get_lock(self, collection: str) -> threading.RLock:
        with self._global_lock:
            if collection not in self._locks:
                self._locks[collection] = threading.RLock()
            return self._locks[collection]

    def _path(self, collection: str) -> str:
        safe_name = os.path.basename(collection)
        return os.path.join(self.data_dir, f"{safe_name}.json")

    def read(self, collection: str, default: Any = None) -> Any:
        lock = self.get_lock(collection)
        path = self._path(collection)
        with lock:
            if not os.path.exists(path):
                return [] if default is None else default
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)

    def write(self, collection: str, data: Any) -> None:
        lock = self.get_lock(collection)
        path = self._path(collection)
        with lock:
            if os.path.exists(path):
                shutil.copy2(path, f"{path}.bak")

            fd, tmp_path = tempfile.mkstemp(dir=self.data_dir, prefix=f".{collection}_", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                    json.dump(data, tmp_file, indent=2, ensure_ascii=False)
                os.replace(tmp_path, path)
            except Exception:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                raise
