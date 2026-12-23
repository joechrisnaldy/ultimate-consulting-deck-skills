"""Files a spec names by a path from its own folder. Such a path may come from someone else's spec, so nothing outside
the folder is ever opened. Stdlib only."""
from pathlib import Path, PureWindowsPath

PICTURE_STARTS = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")  # the first bytes of a PNG and of a JPEG file


def stays_inside(name: str) -> bool:
    """Whether a path, read from the spec folder, names a place in it. The text alone decides, by the rules of
    Windows, which cover every system's: only looking at a path such as //server/share would already open it."""
    path = PureWindowsPath(name)
    return not path.anchor and ".." not in path.parts


def picture_problem(root: Path, name: str) -> str | None:
    """Why the picture a spec at root names cannot be drawn, or None when it is a PNG or JPEG file in the folder. A
    link that leads out of the folder leaves it too."""
    if not name.strip() or not stays_inside(name):
        return "leaves the spec folder"
    path = root / name
    try:
        if not path.resolve().is_relative_to(root.resolve()):
            return "leaves the spec folder"
        if not path.is_file():
            return "is not there"
        with path.open("rb") as file:
            start = file.read(max(map(len, PICTURE_STARTS)))
    except ValueError:  # a NUL or a lone surrogate, which no file name holds
        return "is not there"
    except OSError as exc:
        return "cannot be read (%s)" % (exc.strerror or type(exc).__name__)
    return None if start.startswith(PICTURE_STARTS) else "is no PNG or JPEG file"
