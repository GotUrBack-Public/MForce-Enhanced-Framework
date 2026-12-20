"""Bounded, symlink-safe local file discovery and limited reads."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass
import os
from pathlib import Path
import stat
from typing import BinaryIO

DEFAULT_SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv"})
DEFAULT_MAX_FILES = 1000
DEFAULT_MAX_BYTES = 1024 * 1024
DEFAULT_MAX_ENTRIES = 100_000


@dataclass
class WalkStats:
    """Counters filled in while :func:`walk` runs; safe to put in a JSON report."""

    files: int = 0
    directories: int = 0
    skipped_large: int = 0
    skipped_symlinks: int = 0
    skipped_special: int = 0
    skipped_dirs: int = 0
    unreadable: int = 0
    truncated: bool = False

    def as_dict(self) -> dict[str, int | bool]:
        return asdict(self)


@dataclass(frozen=True)
class WalkEntry:
    """A regular file found by :func:`walk`; ``relative`` uses ``/`` separators."""

    path: Path
    relative: str
    size: int


def _check_limit(name: str, value: int, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")


def walk(root: str | os.PathLike[str], max_files: int = DEFAULT_MAX_FILES,
         max_bytes_per_file: int = DEFAULT_MAX_BYTES,
         skip_dirs: frozenset[str] | set[str] = DEFAULT_SKIP_DIRS,
         stats: WalkStats | None = None,
         max_entries: int = DEFAULT_MAX_ENTRIES) -> Iterator[WalkEntry]:
    """Yield regular files below ``root`` in sorted, deterministic order.

    Symlinks are never followed (files or directories) and are counted in
    ``stats.skipped_symlinks``. Files larger than ``max_bytes_per_file`` are
    counted in ``skipped_large``; FIFOs, sockets and devices in
    ``skipped_special``. Directory names in ``skip_dirs`` are pruned at any depth.
    Once ``max_files`` files were yielded and another one is found, or more than
    ``max_entries`` directory entries were examined, the walk stops and sets
    ``stats.truncated``. A root that is a regular file is yielded on its own.
    Raises ``ValueError`` for a missing, symlinked, special or unreadable root.
    """
    _check_limit("max_files", max_files, 1)
    _check_limit("max_bytes_per_file", max_bytes_per_file, 0)
    _check_limit("max_entries", max_entries, 1)
    stats = WalkStats() if stats is None else stats
    base = Path(root)
    try:
        info = base.lstat()
    except FileNotFoundError:
        raise ValueError(f"target does not exist: {base}") from None
    except OSError as exc:
        raise ValueError(f"target cannot be inspected: {base}: {exc.strerror}") from None
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"target must not be a symlink: {base}")
    if stat.S_ISREG(info.st_mode):
        if info.st_size > max_bytes_per_file:
            stats.skipped_large += 1
            return
        stats.files += 1
        yield WalkEntry(base, base.name, info.st_size)
        return
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"target must be a regular file or directory: {base}")
    try:
        with os.scandir(base):
            pass
    except OSError as exc:
        raise ValueError(f"target directory is not readable: {base}: {exc.strerror}") from None

    seen = {(info.st_dev, info.st_ino)}
    pending: list[tuple[Path, str]] = [(base, "")]
    examined = 0
    while pending:
        directory, prefix = pending.pop()
        stats.directories += 1
        try:
            with os.scandir(directory) as iterator:
                entries = sorted(iterator, key=lambda item: item.name)
        except OSError:
            stats.unreadable += 1
            continue
        subdirs: list[tuple[Path, str]] = []
        for entry in entries:
            examined += 1
            if examined > max_entries:
                stats.truncated = True
                return
            relative = prefix + entry.name
            try:
                entry_info = entry.stat(follow_symlinks=False)
            except OSError:
                stats.unreadable += 1
                continue
            mode = entry_info.st_mode
            if stat.S_ISLNK(mode):
                stats.skipped_symlinks += 1
            elif stat.S_ISDIR(mode):
                key = (entry_info.st_dev, entry_info.st_ino)
                if entry.name in skip_dirs or key in seen:
                    stats.skipped_dirs += 1
                else:
                    seen.add(key)
                    subdirs.append((Path(entry.path), relative + "/"))
            elif not stat.S_ISREG(mode):
                stats.skipped_special += 1
            elif entry_info.st_size > max_bytes_per_file:
                stats.skipped_large += 1
            elif stats.files >= max_files:
                stats.truncated = True
                return
            else:
                stats.files += 1
                yield WalkEntry(Path(entry.path), relative, entry_info.st_size)
        pending.extend(reversed(subdirs))


def collect(root: str | os.PathLike[str], max_files: int = DEFAULT_MAX_FILES,
            max_bytes_per_file: int = DEFAULT_MAX_BYTES,
            skip_dirs: frozenset[str] | set[str] = DEFAULT_SKIP_DIRS,
            max_entries: int = DEFAULT_MAX_ENTRIES) -> tuple[list[WalkEntry], WalkStats]:
    """Run :func:`walk` to completion and return ``(entries, stats)``."""
    stats = WalkStats()
    entries = list(walk(root, max_files, max_bytes_per_file, skip_dirs, stats, max_entries))
    return entries, stats


def open_regular_file(path: str | os.PathLike[str]) -> BinaryIO:
    """Open ``path`` for binary reading without following a final symlink.

    ``O_NONBLOCK`` keeps a FIFO from hanging the tool; anything that is not a
    regular file after opening is rejected with ``ValueError``.
    """
    flags = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
             | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0))
    if not hasattr(os, "O_NOFOLLOW") and Path(path).is_symlink():
        raise ValueError(f"refusing to read a symlink: {path}")
    try:
        descriptor = os.open(path, flags)
    except OSError:
        if Path(path).is_symlink():
            raise ValueError(f"refusing to read a symlink: {path}") from None
        raise
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError(f"not a regular file: {path}")
        if hasattr(os, "set_blocking"):
            os.set_blocking(descriptor, True)
        return os.fdopen(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


def read_bytes_limited(path: str | os.PathLike[str], max_bytes: int) -> bytes:
    """Return at most ``max_bytes`` bytes from the start of a regular file."""
    _check_limit("max_bytes", max_bytes, 0)
    with open_regular_file(path) as handle:
        return handle.read(max_bytes)


def read_text_limited(path: str | os.PathLike[str], max_bytes: int) -> str:
    """Return up to ``max_bytes`` bytes of a regular file decoded as UTF-8.

    Invalid or truncated UTF-8 sequences become U+FFFD instead of raising.
    """
    return read_bytes_limited(path, max_bytes).decode("utf-8", errors="replace")
