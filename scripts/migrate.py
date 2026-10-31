#!/usr/bin/env python3
"""Archive/import private files; source cleanup is explicit and copy-verified."""
import argparse
import json
import os
import uuid
from pathlib import Path

from config import DataError, SKILL_ROOT, data_dir, run_cli, utc_now
from storage import atomic_write, locked, read_bytes

FILES = (".env", "profile.yaml", "plan.json")


def migrate(source, acknowledge=False, dry_run=False, clean_source=False):
    source = Path(source).resolve()
    if source == data_dir():
        raise DataError("Migration source and private destination must differ.")
    contents = {}
    for name in FILES:
        path = source / name
        if path.is_symlink():
            raise DataError("Migration sources cannot be symlinks.")
        if path.exists():
            contents[name] = path.read_bytes()
    if not contents:
        raise DataError("No legacy private files found; nothing migrated.")
    with locked():
        statuses = {}
        for name, content in contents.items():
            previous = read_bytes(name)
            statuses[name] = "copy" if previous is None else ("identical" if previous == content else "conflict")
        consent_path = data_dir() / "consent.json"
        if consent_path.is_symlink():
            raise DataError("Consent file cannot be a symlink.")
        consent_status = "preserved" if consent_path.exists() else ("record" if acknowledge else "not_acknowledged")
        if dry_run:
            return {"dry_run": True, "files": statuses, "consent": consent_status,
                    "sources_retained": True, "cleanup_requested": clean_source,
                    "conflicts": [n for n, s in statuses.items() if s == "conflict"]}
        # A byte-for-byte import archive also retains conflicting source copies.
        import_id = uuid.uuid4().hex
        archive = data_dir() / "imports" / import_id
        archive.mkdir(mode=0o700, parents=True, exist_ok=False)
        for name, content in contents.items():
            atomic_write(archive / name, content)
        for name, content in contents.items():
            if statuses[name] == "copy":
                # Exclusive creation protects against non-cooperating external writers too.
                try:
                    fd = os.open(data_dir() / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                except FileExistsError:
                    statuses[name] = "conflict"
                    continue
                with os.fdopen(fd, "wb") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
        if acknowledge and consent_status == "record":
            value = {"scope": "training-wellness-to-serving-ai", "acknowledged_at": utc_now(),
                     "source": "User-approved redesign and migration"}
            try:
                fd = os.open(consent_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                consent_status = "preserved"
            else:
                with os.fdopen(fd, "w") as handle:
                    json.dump(value, handle)
        conflicts = [n for n, s in statuses.items() if s == "conflict"]
        removed = []
        if clean_source and not conflicts:
            for name, content in contents.items():
                if read_bytes(name) != content or (archive / name).read_bytes() != content:
                    raise DataError("Private copy verification failed; source files retained.")
                if (source / name).read_bytes() != content:
                    raise DataError("Source changed during migration; cleanup stopped.")
            for name, content in contents.items():
                if (source / name).read_bytes() != content:
                    raise DataError("Source changed during cleanup; remaining files retained.")
                (source / name).unlink()
                removed.append(name)
        return {"files": statuses, "import_archive": f"imports/{import_id}",
                "sources_retained": not removed, "removed_sources": removed,
                "conflicts": conflicts, "consent": consent_status,
                "profile_requires_confirmation": True,
                "plan_conversion": "none; bytes and legacy meaning preserved"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(SKILL_ROOT))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--clean-source", action="store_true",
                        help="Explicitly remove source files only after exact-copy/archive verification.")
    parser.add_argument("--acknowledge-ai-sharing", action="store_true",
                        help="Only after explicit training/wellness sharing consent.")
    args = parser.parse_args()
    result = migrate(args.source, args.acknowledge_ai_sharing, args.dry_run, args.clean_source)
    if result["conflicts"]:
        print(json.dumps(result))
        raise SystemExit(1)
    return result


if __name__ == "__main__":
    run_cli(main)
