"""What is at a path, where the scripts may write, what a build may replace, and where a program they run may come
from. Stdlib only."""
from __future__ import annotations  # check_env.py loads this file on a Python too old to evaluate `str | None`

import errno
import hashlib
import itertools
import os
import shutil
import stat
from collections.abc import Iterable
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
WINDOWS = os.name == "nt"
WRITTEN = "written-%s.txt"  # in a spec's cache folder: the SHA-256 of every file its builds wrote, one to a line
KEPT = "%s.kept-%d%s"  # the name a file takes when a build must not replace it
NOTHING_THERE = (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP)
NOTHING_THERE_WINDOWS = (21, 123, 1921)  # a drive that is not ready, a name no file can have, a link to itself


def _mode(path: Path) -> int:
    """The mode of what path leads to, or 0 when nothing is there. A path the system refuses to look at, such as one in
    a locked folder, is an OSError on every Python. From 3.14 on, Path.exists, is_file and is_dir say False for it, so
    a file that is there would count as missing."""
    try:
        return os.stat(path).st_mode
    except ValueError:  # a name with a NUL in it
        return 0
    except OSError as exc:
        if exc.errno in NOTHING_THERE or getattr(exc, "winerror", None) in NOTHING_THERE_WINDOWS:
            return 0
        raise


def exists(path: Path) -> bool:
    return _mode(path) != 0


def is_file(path: Path) -> bool:
    return stat.S_ISREG(_mode(path))


def is_dir(path: Path) -> bool:
    return stat.S_ISDIR(_mode(path))


def in_skill_folder(folder: Path) -> bool:
    """Whether folder is the skill folder or lies inside it, as the disk sees it: where a disk ignores case, as on
    macOS, a path in another case names the same folder. os.path.realpath follows links as Path.resolve does, but takes
    one that leads back to itself on every Python."""
    real = Path(os.path.realpath(folder))
    return any(os.path.exists(place) and os.path.samefile(place, SKILL_ROOT) for place in (real, *real.parents))


def find_program(name: str) -> str | None:
    """The program name on PATH, or None. On Windows shutil.which looks in the current folder first, where a program
    may have come with the user's files, so there the folders of PATH are searched one by one and that one is left
    out, however PATH names it."""
    if not WINDOWS:
        return shutil.which(name)
    for folder in os.get_exec_path():
        place = os.path.join(folder, name + ".exe")
        if os.path.isabs(folder) and os.path.isfile(place) and not os.path.samefile(folder, os.curdir):
            return place
    return None


def _digest(path: Path) -> str | None:
    """The SHA-256 of the file's bytes, or None when it cannot be read or is no plain file: a named pipe never ends."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    except OSError:
        return None


def _record(cache: Path) -> Path:
    """The record of what the builds of this spec wrote. The cache folder's own path is in its name, so the record that
    comes along with a copied spec folder does not make the first deck's files the copy's own. Its case is folded,
    since a disk may take a path in another case for the same folder."""
    return cache / (WRITTEN % hashlib.sha256(os.fsencode(os.path.realpath(cache).casefold())).hexdigest()[:16])


def record_written(cache: Path, files: Iterable[Path]) -> None:
    """Note in the cache folder that a build of its spec wrote these files."""
    cache.mkdir(parents=True, exist_ok=True)
    with open(_record(cache), "a", encoding="ascii") as record:
        record.writelines("%s\n" % _digest(path) for path in files)


def kept_name(target: Path, cache: Path) -> Path | None:
    """None when a build may replace the file at target, as a build of the same spec wrote it and nobody changed it
    since. Any other file is the user's, and this is the free name beside it that it can move to, or the name of a
    file with the same content that was kept before, which is no link, since that may lead back to target."""
    digest = _digest(target)
    try:
        written = _record(cache).read_text(encoding="ascii").split()
    except (OSError, ValueError):
        written = []
    if digest is not None and digest in written:
        return None
    for number in itertools.count(1):
        place = target.with_name(KEPT % (target.stem, number, target.suffix))
        if not os.path.lexists(place) or (digest is not None and not place.is_symlink() and _digest(place) == digest):
            return place
