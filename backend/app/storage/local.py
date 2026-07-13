import os
import shutil
from pathlib import Path
from uuid import uuid4


class LocalReceiptStorage:
    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        destination = (self.root / key).resolve()
        if self.root not in destination.parents:
            raise ValueError("Invalid storage path")
        return destination

    def save_temp(self, source: Path, extension: str) -> str:
        key = f"{uuid4().hex}{extension}"
        destination = self._path(key)
        try:
            os.replace(source, destination)
        except OSError:
            # Docker Compose mounts /tmp as tmpfs and uploads on a volume — different devices.
            shutil.copy2(source, destination)
            source.unlink(missing_ok=True)
        return key

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def resolve(self, key: str) -> Path:
        path = self._path(key)
        if not path.is_file():
            raise FileNotFoundError("Stored receipt not found")
        return path
