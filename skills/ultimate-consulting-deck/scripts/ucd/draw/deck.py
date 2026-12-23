"""The deck being built: presentation, theme, footer text, image cache and build report."""
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

from ucd.draw.report import Report
from ucd.draw.theme import Theme

BLANK_LAYOUT = 6


class Deck:
    def __init__(self, theme: Theme, footer: str, cache_dir: Path, report: Report) -> None:
        self.theme = theme
        self.footer = footer
        self.cache_dir = Path(cache_dir)
        self.report = report
        self.prs = Presentation()
        self.prs.slide_width = Emu(12192000)
        self.prs.slide_height = Emu(6858000)
        self._blank = self.prs.slide_layouts[BLANK_LAYOUT]

    def new_slide(self):
        return self.prs.slides.add_slide(self._blank)

    def idx(self) -> int:
        """Number of the slide most recently added."""
        return len(self.prs.slides._sldIdLst)
