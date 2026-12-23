"""Find LibreOffice's soffice binary for tools and tests (shipped code keeps its own copy)."""
import os
import shutil
from pathlib import Path

KNOWN_PATHS = (
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
)


def _runnable(candidate: str | None) -> str | None:
    if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
        return candidate
    return None


def find_soffice() -> str | None:
    """Return the first runnable soffice from PATH, $SOFFICE, then the known install paths."""
    for candidate in (shutil.which("soffice"), os.environ.get("SOFFICE"), *KNOWN_PATHS):
        found = _runnable(candidate)
        if found:
            return found
    return None


if __name__ == "__main__":
    print(find_soffice() or "soffice not found")
