"""Build warnings: problems found while drawing, collected for the final report."""
from dataclasses import dataclass

KINDS = ("fit", "title_lines", "word_too_wide", "missing_glyph")


@dataclass(frozen=True)
class BuildWarning:
    kind: str
    slide_no: int
    label: str
    text: str
    cut_pct: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError("warning kind %r is not one of %s" % (self.kind, ", ".join(KINDS)))


class Report:
    """Warnings in the order they were found; they are only ever appended."""

    def __init__(self) -> None:
        self._items: list = []

    def add(self, w: BuildWarning) -> None:
        self._items.append(w)

    @property
    def warnings(self) -> tuple[BuildWarning, ...]:
        return tuple(self._items)
