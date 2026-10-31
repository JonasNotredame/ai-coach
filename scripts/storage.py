"""Versioned, locked private files. No coaching or network operations."""
import fcntl
import hashlib
import json
import os
import tempfile
import uuid
from contextlib import contextmanager

from config import DataError, data_dir, utc_now


def revision(content):
    return hashlib.sha256(content).hexdigest() if content is not None else "missing"


def read_bytes(name):
    path = data_dir() / name
    if path.is_symlink():
        raise DataError("Private files cannot be symlinks.")
    return path.read_bytes() if path.exists() else None


def read_json(name, default):
    content = read_bytes(name)
    if content is None:
        return default, "missing"
    try:
        return json.loads(content), revision(content)
    except (ValueError, UnicodeDecodeError):
        raise DataError(f"Invalid private {name}; no changes made.") from None


@contextmanager
def locked():
    root = data_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root / ".lock", os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def atomic_write(path, content):
    fd, temporary = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def save(name, content, base_sha, reason):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
        raise DataError("A concise change reason (1-1000 characters) is required.")
    with locked():
        before = read_bytes(name)
        if revision(before) != base_sha:
            raise DataError("File changed since it was read; reload before saving.")
        if content == before:
            return {"changed": False, "base_sha": base_sha}
        try:
            previous_text = before.decode("utf-8") if before is not None else None
        except UnicodeDecodeError:
            raise DataError("Private file is not UTF-8; preserve and repair it before editing.") from None
        folder = data_dir() / "versions" / name
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        version = uuid.uuid4().hex
        snapshot = {
            "saved_at": utc_now(), "reason": reason, "existed": before is not None,
            "content": previous_text,
            "base_sha": revision(before),
        }
        atomic_write(folder / f"{version}.json", json.dumps(snapshot).encode())
        if content is None:
            (data_dir() / name).unlink(missing_ok=True)
        else:
            atomic_write(data_dir() / name, content)
        return {"changed": True, "previous_version": version, "base_sha": revision(content)}


def versions(name):
    folder = data_dir() / "versions" / name
    if not folder.exists():
        return []
    result = []
    for path in sorted(folder.glob("*.json")):
        try:
            item = json.loads(path.read_text())
            result.append({"version": path.stem, "saved_at": item["saved_at"], "reason": item["reason"]})
        except (ValueError, KeyError):
            raise DataError("Invalid version archive; no changes made.") from None
    return sorted(result, key=lambda item: item["saved_at"])


def restore(name, version, base_sha, reason):
    if len(version) != 32 or any(c not in "0123456789abcdef" for c in version):
        raise DataError("Invalid version identifier.")
    path = data_dir() / "versions" / name / f"{version}.json"
    if not path.exists():
        raise DataError("Version not found.")
    try:
        item = json.loads(path.read_text())
        content = item["content"].encode() if item["existed"] else None
    except (ValueError, KeyError, AttributeError):
        raise DataError("Invalid version archive.") from None
    return save(name, content, base_sha, reason)
