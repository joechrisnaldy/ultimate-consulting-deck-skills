"""Link audit on the saved deck: no link reaches into the reader's machine or network, or runs a script (K-01).

Every external relationship of a slide and of its notes is read, hyperlinks and linked files alike, and a target
that starts with one of REFUSED, after surrounding spaces and in any case, fails.
"""
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pptx import Presentation

from ucd.audit.layout import Page, pages
from ucd.checks.core import Finding
from ucd.compile.compiler import BuildResult
from ucd.spec.load import Spec

REFUSED = ("file:", "javascript:", "smb:", "\\\\")
FIX = "Link to a web page over https, or remove the link."


def _targets(part: Any) -> Iterator[str]:
    for rel in part.rels.values():
        if rel.is_external:
            yield rel.target_ref


def _page(page: Page) -> Iterator[Finding]:
    parts = [page.slide.part] + ([page.slide.notes_slide.part] if page.slide.has_notes_slide else [])
    for target in (target for part in parts for target in _targets(part)):
        if target.strip().lower().startswith(REFUSED):
            yield Finding(rule="K-01", level="fail", slide=page.name, pointer=page.pointer,
                          message="the slide links to '%s', which opens a file, a network share or a script on the "
                          "reader's machine" % target, fix=FIX)


def audit(pptx: Path, spec: Spec, result: BuildResult) -> tuple[Finding, ...]:
    return tuple(finding for page in pages(Presentation(str(pptx)), spec, result) for finding in _page(page))
