import hashlib
import stat
import zipfile
from pathlib import Path

from fastapi import HTTPException, UploadFile

CHUNK_SIZE = 1024 * 1024
ALLOWED_FILES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
OOXML_MAIN_TYPES = {
    ".docx": b"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    ".xlsx": b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
}


def safe_original_name(value: str | None) -> tuple[str, str]:
    name = (value or "").replace("\\", "/").split("/")[-1].strip()
    if not name or len(name) > 255 or any(ord(char) < 32 for char in name):
        raise HTTPException(400, "A safe original file name is required")
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_FILES:
        raise HTTPException(400, "Only PDF, JPEG, PNG, DOCX, and XLSX files are supported")
    return name, suffix


def _inside(root: Path, target: Path) -> bool:
    return target == root or root in target.parents


def controlled_path(storage_root: str, storage_key: str, *, create_parent: bool = False) -> Path:
    configured_root = Path(storage_root)
    if configured_root.is_symlink():
        raise HTTPException(409, "Material storage path is invalid")
    configured_root.mkdir(parents=True, exist_ok=True)
    root = configured_root.resolve()
    relative = Path(storage_key)
    if relative.is_absolute() or ".." in relative.parts or "\\" in storage_key:
        raise HTTPException(409, "Material storage path is invalid")
    current = root
    for part in relative.parts[:-1]:
        current = current / part
        if current.exists():
            if current.is_symlink() or not current.is_dir():
                raise HTTPException(409, "Material storage path is invalid")
        elif create_parent:
            current.mkdir()
        else:
            raise HTTPException(409, "Material storage path is invalid")
        if current.is_symlink() or not _inside(root, current.resolve()):
            raise HTTPException(409, "Material storage path is invalid")
    target = current / relative.name
    if not _inside(root, current.resolve()) or target.is_symlink():
        raise HTTPException(409, "Material storage path is invalid")
    if create_parent and target.exists():
        raise HTTPException(409, "Material storage target already exists")
    if not create_parent:
        resolved = target.resolve()
        if not _inside(root, resolved) or target.is_symlink() or not target.is_file():
            raise HTTPException(409, "Material content is unavailable")
        return resolved
    return target


async def stream_upload(upload: UploadFile, destination: Path, maximum: int) -> tuple[int, str]:
    size = 0
    digest = hashlib.sha256()
    try:
        with destination.open("xb") as output:
            while chunk := await upload.read(CHUNK_SIZE):
                size += len(chunk)
                if size > maximum:
                    raise HTTPException(413, f"File exceeds maximum size of {maximum} bytes")
                digest.update(chunk)
                output.write(chunk)
        if size == 0:
            raise HTTPException(400, "Empty files are not accepted")
        return size, digest.hexdigest()
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def _validate_ooxml(path: Path, suffix: str) -> None:
    try:
        with zipfile.ZipFile(path) as package:
            entries = package.infolist()
            if len(entries) > 2048:
                raise ValueError("too many package entries")
            total = 0
            names = set()
            for entry in entries:
                parts = Path(entry.filename).parts
                file_type = (entry.external_attr >> 16) & 0o170000
                if (Path(entry.filename).is_absolute() or ".." in parts or "\\" in entry.filename or
                        entry.flag_bits & 0x1 or file_type in {stat.S_IFLNK, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFIFO}):
                    raise ValueError("unsafe package entry")
                if entry.is_dir():
                    continue
                names.add(entry.filename)
                total += entry.file_size
                if entry.file_size > 100 * 1024 * 1024 or total > 200 * 1024 * 1024:
                    raise ValueError("package expands beyond safety limit")
                if entry.compress_size == 0 and entry.file_size > 0:
                    raise ValueError("invalid compression size")
                if entry.file_size > 1024 * 1024 and entry.file_size / max(entry.compress_size, 1) > 200:
                    raise ValueError("unsafe compression ratio")
            required = "word/document.xml" if suffix == ".docx" else "xl/workbook.xml"
            if "[Content_Types].xml" not in names or required not in names:
                raise ValueError("wrong OOXML package type")
            info = package.getinfo("[Content_Types].xml")
            if info.file_size > 1024 * 1024:
                raise ValueError("content types document is too large")
            if OOXML_MAIN_TYPES[suffix] not in package.read(info):
                raise ValueError("wrong OOXML main content type")
    except (OSError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise HTTPException(400, f"Invalid {suffix[1:].upper()} file structure") from exc


def validate_file(path: Path, suffix: str) -> str:
    if suffix in {".docx", ".xlsx"}:
        _validate_ooxml(path, suffix)
        return ALLOWED_FILES[suffix]
    with path.open("rb") as stream:
        head = stream.read(16)
        stream.seek(max(path.stat().st_size - 64, 0))
        tail = stream.read(64)
    if suffix == ".png" and head.startswith(b"\xff\xd8\xff"):
        raise HTTPException(400, '文件名为 PNG，但实际内容是 JPEG 图片。请用图片软件“另存为” PNG 或 JPEG 后重新上传。')
    if suffix in {".jpg", ".jpeg"} and head.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(400, '文件名为 JPEG，但实际内容是 PNG 图片。请用图片软件“另存为” PNG 或 JPEG 后重新上传。')
    if suffix == ".pdf" and (not head.startswith(b"%PDF-") or b"%%EOF" not in tail):
        raise HTTPException(400, "Invalid PDF file structure")
    if suffix in {".jpg", ".jpeg"} and (not head.startswith(b"\xff\xd8\xff") or not tail.endswith(b"\xff\xd9")):
        raise HTTPException(400, 'JPEG 图片内容不完整或结束标记异常，请用图片软件重新另存为后上传。')
    png_end = b"\x00\x00\x00\x00IEND\xaeB`\x82"
    if suffix == ".png" and (not head.startswith(b"\x89PNG\r\n\x1a\n") or not tail.endswith(png_end)):
        raise HTTPException(400, 'PNG 图片内容不完整或结构异常，请用图片软件重新另存为后上传。')
    return ALLOWED_FILES[suffix]


def cleanup_file(path: Path) -> None:
    path.unlink(missing_ok=True)
    try:
        path.parent.rmdir()
    except OSError:
        pass
