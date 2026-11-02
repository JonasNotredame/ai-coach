#!/usr/bin/env python3
"""Export reviewed public skill files without Git history or private data."""
import argparse
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = (
    "README.md", "SKILL.md", "CONTRIBUTING.md", "requirements.txt",
    ".env.example", "profile.example.yaml",
    "docs/design.md", "docs/migration.md", "docs/watch-data.md",
    "docs/opencode-openrouter.md",
    "evals/evals.json",
    "references/cycling.md", "references/data.md", "references/glossary.md",
    "references/onboarding.md", "references/planning.md",
    "references/recovery.md", "references/strength.md",
    "references/coaching.md", "references/notes.md", "references/nutrition.md",
    "scripts/config.py", "scripts/context.py", "scripts/intervals.py",
    "scripts/migrate.py", "scripts/notes.py",
    "scripts/package.py", "scripts/plan.py", "scripts/private.py",
    "scripts/storage.py", "scripts/validate_workout.py",
    "tests/test_data_tools.py", "tests/test_package.py", "tests/test_notes.py",
)


def package(output, root=ROOT):
    root = Path(root).resolve()
    output = Path(output).expanduser().absolute()
    if output.suffix != ".zip":
        raise ValueError("The distribution output must be a .zip file.")
    if any(path.is_symlink() for path in (output, *output.parents)):
        raise ValueError("The output path cannot contain symlinks.")
    output = output.resolve()
    if output == root or root in output.parents:
        raise ValueError("Write the distribution outside the skill/repository.")
    if not output.parent.is_dir():
        raise ValueError("Create the external output directory first.")
    contents = {}
    for name in FILES:
        path = root / name
        if any(part.is_symlink() for part in (path, *path.parents)) or not path.is_file():
            raise ValueError("A required public package input is missing or a symlink.")
        contents[name] = path.read_bytes()
    manifest = {
        "format": 1, "skill": "ai-coach", "git_history_included": False,
        "license": "No general redistribution license selected; access by owner permission.",
        "files": {name: hashlib.sha256(content).hexdigest()
                  for name, content in contents.items()},
    }
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            with zipfile.ZipFile(handle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for name, content in contents.items():
                    info = zipfile.ZipInfo("ai-coach/" + name)
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, content)
                archive.writestr("ai-coach/MANIFEST.json", json.dumps(manifest, indent=2) + "\n")
    except Exception:
        output.unlink()
        raise
    return {"output": str(output), "public_files": len(contents),
            "git_history_included": False, "private_data_included": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(package(args.output)))
    except (OSError, ValueError, zipfile.BadZipFile):
        print(json.dumps({"error": "Package creation failed: use a new .zip path outside the repository, with all public inputs present and no symlinks."}), file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
