"""File safety and source provenance shared by annotation and scan previews."""
import hashlib
import os
from pathlib import Path


def sha256(path):
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def manifest_path(path, base):
    path = path.resolve()
    try:
        return Path(os.path.relpath(path, base.resolve())).as_posix()
    except ValueError:  # Different Windows drives.
        return path.as_posix()


def resolve(path, repo):
    return path if path.is_absolute() else repo / path


def check_write_path(path):
    # Check lexical components before resolving, including link/../dest.
    path = path.absolute()
    for part in (path, *path.parents):
        if part.is_symlink() or getattr(part, "is_junction", lambda: False)():
            raise SystemExit(f"write path contains symlink or junction: {part}")
        if part != path and part.exists() and not part.is_dir():
            raise SystemExit(f"write parent is not a directory: {part}")


def input_file(path):
    path = Path(path).absolute()
    check_write_path(path)
    if not path.is_file():
        raise SystemExit(f"missing/nonregular input: {path}")
    return path


def check_scan_output(directory, source):
    check_write_path(directory)
    if source.resolve().is_relative_to(directory.resolve()):
        raise SystemExit("output directory contains a protected input")


def protected_directories(values, repo):
    if any(not path for path in values):
        raise SystemExit("--protect-dir requires a nonempty directory path")
    return [resolve(Path(path), repo).resolve() for path in values]


def check_protected_directories(files, directories, protected):
    for directory in protected:
        if any(path.resolve().is_relative_to(directory) for path in (*files, *directories)) or any(
                directory.is_relative_to(path.resolve()) for path in directories):
            raise SystemExit(f"destination overlaps protected directory: {directory}")
