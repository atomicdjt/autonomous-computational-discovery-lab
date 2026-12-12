"""Canonical JSON and atomic, bounded publication helpers."""
import hashlib
import json
import os
import re
import uuid
from pathlib import Path, PurePosixPath
from typing import Any


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def safe_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value) or value in {".", ".."}:
        raise ValueError("Identifier must contain 1-80 letters, digits, underscore, dash or dot; no path separators.")
    return value


def safe_relative_path(value: str) -> str:
    value = value.replace("\\", "/")
    path = PurePosixPath(value)
    if not value or path.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")) or ":" in value or "\x00" in value:
        raise ValueError(f"Unsafe relative artifact path: {value!r}")
    return str(path)


def atomic_write(path: Path, content: str | bytes, *, overwrite: bool = False) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        if path.read_bytes() == (content.encode("utf-8") if isinstance(content, str) else content):
            return
        raise FileExistsError(f"Refusing to overwrite immutable artifact: {path}")
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    data = content.encode("utf-8") if isinstance(content, str) else content
    try:
        with temporary.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if overwrite:
            os.replace(temporary, path)
        else:
            # A hard link gives atomic no-clobber publication on NTFS/POSIX.
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path: Path, max_bytes: int = 16 * 1024 * 1024) -> Any:
    if path.stat().st_size > max_bytes:
        raise ValueError("JSON exceeds allowed size")
    return json.loads(path.read_text(encoding="utf-8"))
