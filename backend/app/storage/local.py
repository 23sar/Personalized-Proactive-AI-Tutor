"""Storage backend abstraction with a local filesystem implementation (S3/MinIO-swappable)."""

from abc import ABC, abstractmethod
from pathlib import Path
import re
from uuid import uuid4

from app.config import settings


class StorageBackend(ABC):
    """Abstract binary/media storage contract."""

    @abstractmethod
    def save_bytes(self, folder: str, filename: str, data: bytes) -> str:
        """Persist bytes and return an opaque storage key."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Load stored bytes by storage key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Remove a stored object if it exists."""

    @abstractmethod
    def resolve_local_path(self, storage_key: str) -> Path | None:
        """Return a local filesystem path when backed by local disk."""


class LocalStorageBackend(StorageBackend):
    """Stores PDFs, page snapshots, and voice samples under `./storage/`."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or settings.storage_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _sanitize_name(filename: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name)
        return cleaned or "file.bin"

    def save_bytes(self, folder: str, filename: str, data: bytes) -> str:
        safe_folder = re.sub(r"[^A-Za-z0-9_-]+", "_", folder).strip("_") or "misc"
        safe_name = self._sanitize_name(filename)
        key = f"{safe_folder}/{uuid4().hex[:12]}_{safe_name}"
        target = self.root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def read_bytes(self, storage_key: str) -> bytes:
        target = self.resolve_local_path(storage_key)
        if target is None or not target.exists():
            raise FileNotFoundError(f"Storage object not found: {storage_key}")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self.resolve_local_path(storage_key)
        if target is not None and target.exists():
            target.unlink()

    def resolve_local_path(self, storage_key: str) -> Path | None:
        candidate = (self.root / storage_key).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise ValueError("Invalid storage key path traversal attempt")
        return candidate


storage = LocalStorageBackend()
