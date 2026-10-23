import json
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from .exceptions import StorageError

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def default_db_dir() -> Path:
    """Return the data directory, allowing tests to point it somewhere else."""
    configured = os.environ.get("FACTWISE_DB_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    return PROJECT_ROOT / "db"


def default_out_dir() -> Path:
    """Return the report directory, allowing tests to point it somewhere else."""
    configured = os.environ.get("FACTWISE_OUT_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    return PROJECT_ROOT / "out"


# A lock per file keeps read-modify-write operations safe inside one process.
# Multiple processes would still need a real database or an OS-level file lock.
_LOCKS: dict[Path, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _LOCKS.get(path)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[path] = lock
        return lock


class JsonCollection:
    """A tiny JSON-file collection with atomic writes."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self._lock = _lock_for(self.path)

    def all(self) -> list[dict]:
        with self._lock:
            return [dict(record) for record in self._read()]

    def find_by_id(self, record_id: str) -> dict | None:
        return self.find_one(lambda record: record.get("id") == record_id)

    def find_one(self, predicate: Callable[[dict], bool]) -> dict | None:
        with self._lock:
            for record in self._read():
                if predicate(record):
                    return dict(record)
        return None

    @contextmanager
    def transaction(self) -> Iterator[list[dict]]:
        """Read, mutate, and write a collection while holding its lock.

        If the block raises, nothing is written.
        """
        with self._lock:
            records = self._read()
            yield records
            self._write(records)

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []

        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError(f"could not read {self.path.name}: {exc}") from exc

        if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
            raise StorageError(f"{self.path.name} must contain a JSON list of objects")

        return data

    def _write(self, records: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")

        try:
            payload = json.dumps(records, indent=2, ensure_ascii=False) + "\n"
            temp_path.write_text(payload, encoding="utf-8")
            os.replace(temp_path, self.path)
        except OSError as exc:
            raise StorageError(f"could not write {self.path.name}: {exc}") from exc
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
