# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""Embedded chart workbooks that keep every cell as text."""
from contextlib import contextmanager

import pptx.chart.xlsx as _chart_xlsx

_TEXT_ONLY = {"strings_to_formulas": False, "strings_to_urls": False}


@contextmanager
def text_only_chart_workbooks():
    """While active, python-pptx builds each chart's embedded workbook so that a category or series name
    such as '=SUM(A1)' or 'https://x' is stored as text, never as a formula or a link.
    The library's own workbook class is put back on exit, also when the block raises."""
    original = _chart_xlsx.Workbook

    class _TextOnlyWorkbook(original):
        def __init__(self, filename=None, options=None):
            super().__init__(filename, {**(options or {}), **_TEXT_ONLY})

    _chart_xlsx.Workbook = _TextOnlyWorkbook
    try:
        yield
    finally:
        _chart_xlsx.Workbook = original
