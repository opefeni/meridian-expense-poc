import hashlib
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import Settings

ALLOWED = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}
CHUNK_SIZE = 64 * 1024
MAX_IMAGE_PIXELS = 40_000_000
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class ValidatedUpload:
    temp_path: Path
    original_filename: str
    extension: str
    mime_type: str
    sha256: str
    size_bytes: int

    def cleanup(self) -> None:
        self.temp_path.unlink(missing_ok=True)


def _safe_filename(raw: str | None) -> str:
    filename = unicodedata.normalize("NFKC", Path(raw or "").name).strip()
    if not filename or _CONTROL_CHARS.search(filename) or len(filename) > 255:
        raise HTTPException(status_code=400, detail="Receipt filename is invalid")
    return filename


def _validate_structure(path: Path, extension: str) -> None:
    if extension in {".jpg", ".jpeg", ".png"}:
        try:
            with Image.open(path) as image:
                width, height = image.size
                if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                    raise HTTPException(status_code=422, detail="Receipt image dimensions are not supported")
                expected = "JPEG" if extension in {".jpg", ".jpeg"} else "PNG"
                if image.format != expected:
                    raise HTTPException(
                        status_code=415,
                        detail="Receipt content does not match its file type",
                    )
                image.verify()
        except HTTPException:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(status_code=415, detail="Receipt image is malformed") from exc
        return
    try:
        reader = PdfReader(str(path), strict=True)
        if reader.is_encrypted:
            raise HTTPException(status_code=422, detail="Encrypted PDFs are not supported")
        _ = len(reader.pages)
    except HTTPException:
        raise
    except (PdfReadError, OSError, ValueError) as exc:
        raise HTTPException(status_code=415, detail="Receipt PDF is malformed") from exc


async def validate_receipt(file: UploadFile, settings: Settings) -> ValidatedUpload:
    filename = _safe_filename(file.filename)
    extension = Path(filename).suffix.lower()
    expected_mime = ALLOWED.get(extension)
    if expected_mime is None:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, and PDF receipts are supported")
    if file.content_type != expected_mime:
        raise HTTPException(status_code=415, detail="Receipt MIME type does not match its extension")

    digest = hashlib.sha256()
    size = 0
    temp = tempfile.NamedTemporaryFile(prefix="receipt-", suffix=extension, delete=False)
    temp_path = Path(temp.name)
    try:
        while chunk := await file.read(CHUNK_SIZE):
            size += len(chunk)
            if size > settings.max_upload_bytes:
                raise HTTPException(status_code=413, detail="Receipt exceeds the 10 MB limit")
            digest.update(chunk)
            temp.write(chunk)
        temp.close()
        if size == 0:
            raise HTTPException(status_code=400, detail="Receipt is empty")
        _validate_structure(temp_path, extension)
        return ValidatedUpload(temp_path, filename, extension, expected_mime, digest.hexdigest(), size)
    except Exception:
        temp.close()
        temp_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
