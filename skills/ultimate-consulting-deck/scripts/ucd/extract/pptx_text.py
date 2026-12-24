"""The text of a PPTX slide's shapes, written so that each number reads as the slide shows it.

A raised footnote mark is moved from the number it stands behind to the end of its line: "48 thousand a day (note 1)".
A table gives one line per row, its cells set apart by " | ". A native chart gives its title and its axis titles, then
one line per series, such as "Revenue: 2024 = 44.1; 2025 = 48.5"; the values are in percent, and the dates written out,
where the chart shows them so. A currency code glued to its number gets a space. with_points turns a deck that writes
12,5 and 1.850 into one that writes 12.5 and 1,850, as everything after this expects.
"""
import datetime
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from ucd.extract.old_deck import BEHIND
from ucd.spec.numbers import format_value

DIAGRAM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
DATA_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}dm"  # SmartArt's link to its text
MAIN = "http://schemas.openxmlformats.org/drawingml/2006/main"
CELLS = " | "
PIES = ("pieChart", "doughnutChart")
HAND_LABEL = "Label: "  # one typed into the chart by hand, in place of a value
VALUE = " = "  # between a chart's category and its value
# strftime would follow the computer's language
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
LINE_BREAK = "\v"  # what python-pptx gives for one inside a paragraph

# a raised run that is a footnote mark: numbers, single letters or signs, in brackets or not, but no word such as "rd"
_ONE_MARK = r"(?:[0-9]+|[a-z]|[*\u2020\u2021\u00a7#]+)"
_MARK = re.compile(r"[(\[]?" + _ONE_MARK + r"(?:[,; ]+" + _ONE_MARK + r")*[)\]]?")
_RAISED = re.compile(r"[0-9.]*[1-9][0-9.]*%?")  # a run's baseline: how far it stands above the line, never below it
# what stands before a power: a length before a raised 2 or 3, or 10 before any
_POWER = re.compile(r"(?<![0-9.,])10|(?:.*[^A-Za-z])?(?:[kcm]?m|ft|in|yd|mi)")
_CURRENCY = re.compile("[$\u20ac\u00a3\u00a5]")
_GLUED_CODE = re.compile(r"(?<![A-Za-z])(USD|EUR|GBP|JPY|CNY|RMB|KRW|INR|IDR|CAD|AUD|SGD|HKD|CHF|R[ps])(?=[0-9])")

# with_points: a number with a decimal comma, one with a decimal point or groups set off by commas, and what follows the
# first when it is surely no list such as 1,2
_COMMA = re.compile(r"(?<![0-9.,])[0-9]+(?:\.[0-9]{3})*,[0-9]{1,2}(?![0-9,]|\.[0-9])")
_POINT = re.compile(r"(?<![0-9.,])(?:[0-9]+(?:,[0-9]{3})*\.[0-9]{1,2}(?![0-9.])"
                    r"|[0-9]{1,3}(?:,[0-9]{3})+(?![0-9,]))")
_SURE = re.compile(r"\s?(?:[%\u20ac$\u00a3]|(?:EUR|Euro|Mio|Mrd|Mill|Md)\b)")
_GROUPS = re.compile(r"(?<![0-9.,])[0-9]{1,3}(?: [0-9]{3})+(?![0-9])")
_NUMBER = re.compile(r"(?<![0-9.,])([0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)(,[0-9]+(?![0-9,]))?(?![0-9])")
COMMAS = ("this deck writes its numbers with a decimal comma; the text gives them with a point, so 12,5 reads as 12.5 "
          "and 1.850 or 1 850 as 1,850")
MIXED = ("some numbers in this deck have a decimal comma, such as %s, and more have a point; the text keeps both, so "
         "check each number with a comma against its slide, since it reads as two")


# text


def _marked(text: str, marks: list[str]) -> str:
    return "%s (note %s)" % (text.rstrip(), ", ".join(marks)) if marks and text.strip() else text


def _is_mark(text: str, piece: str) -> bool:
    """Whether a raised piece after text is a footnote mark, and no power as in 200 m2."""
    if not _MARK.fullmatch(piece.strip()):
        return False
    word = text.split()[-1] if text.split() else ""
    power = _POWER.fullmatch(word) and piece.strip().isdigit() and not _CURRENCY.search(word)
    return not (power and (word == "10" or piece.strip() in ("2", "3")))


def frame_lines(frame: Any) -> list[str]:
    """The lines of a text frame: one for each paragraph and each line break in it."""
    lines = []
    for paragraph in frame.paragraphs:
        text, marks = "", []
        for child in paragraph._p.content_children:
            piece, style = child.text, child.find("{%s}rPr" % MAIN)
            if piece == LINE_BREAK:
                lines.append(_marked(text, marks))
                text, marks = "", []
            elif style is None or not _RAISED.fullmatch(style.get("baseline", "")) or not _is_mark(text, piece):
                text += piece
            elif text.strip():
                marks.append(piece.strip(" ()[]"))
            else:  # the footnote itself
                text = "(note %s) " % piece.strip(" ()[]")
        lines.append(_marked(text, marks))
    return [_GLUED_CODE.sub(r"\1 ", part) for line in lines for part in line.splitlines()]


def table_lines(table: Any) -> list[str]:
    """One line per row. A cell's own line breaks become spaces, and a bar in it a slash, so the cells stay apart."""
    return [CELLS.join(" ".join(frame_lines(cell.text_frame)).replace("|", "/") for cell in row.cells)
            for row in table.rows]


def smartart_lines(shape: Any) -> list[str] | None:
    """The text of each point of a SmartArt drawing, one line per paragraph, or None when the shape is none."""
    from pptx.oxml import parse_xml
    link = next(shape._element.iter("{%s}relIds" % DIAGRAM), None)
    if link is None:
        return None
    try:
        data = parse_xml(shape.part.related_part(link.get(DATA_REL)).blob)
    except Exception:  # noqa: BLE001 - a damaged part costs only its own shape
        return None
    lines = ["".join(run.text or "" for run in paragraph.iter("{%s}t" % MAIN))
             for text in data.iter("{%s}t" % DIAGRAM) for paragraph in text.iter("{%s}p" % MAIN)]
    return [line for line in lines if line.strip()]


# charts


def _plain(text: str) -> str:
    """A name in a chart without what separates the parts of the chart's line."""
    return text.replace(";", ",").replace(VALUE, " is ").strip()


def _code(text: str | None) -> str:
    """A number format without what it only writes as it stands, as the sign in 0"%", or leaves room for, as in _%."""
    return re.sub(r'"[^"]*"|\[[^\]]*\]|[\\_*].', "", text or "")


def _in_percent(plot: Any, series: Any) -> bool:
    """Whether the chart shows the series' values, such as 0.58, in percent: by the format of its data labels when they
    show the value alone in one of their own, else by the format of the values."""
    on = "[not(@val) or @val='1' or @val='true']"
    shown = "./c:dLbls[c:showVal%s and not(c:showPercent%s)]/c:numFmt[@sourceLinked='0']" % (on, on)
    own = [found.get("formatCode") for part in (series._element, plot._element) for found in part.xpath(shown)]
    held = own[:1] or [found.text for found in series._element.xpath("./c:val//c:formatCode")]
    return any("%" in _code(code) for code in held)


def _share_places(plot: Any, series: Any) -> int | None:
    """The decimals of the shares a pie shows in place of its values, or None when it shows the values."""
    if plot._element.tag.rpartition("}")[2] not in PIES:  # any other chart ignores the mark
        return None
    for part in (series._element, plot._element):
        shown = {name: any(flag.get("val", "1") in ("1", "true") for flag in part.xpath("./c:dLbls/c:%s" % name))
                 for name in ("showPercent", "showVal")}
        if any(shown.values()):
            code = next((found.get("formatCode") or "" for found in part.xpath("./c:dLbls/c:numFmt")), "")
            places = re.search(r"\.(0+)", code)
            return (len(places.group(1)) if places else 0) if shown["showPercent"] and not shown["showVal"] else None
    return None


def _dates(labels: list[str], chart: Any) -> list[str]:
    """The labels of a date axis, which the file holds as day numbers: as months when each has its own, else in full."""
    old = chart._chartSpace.xpath("./c:date1904[not(@val) or @val='1' or @val='true']")
    start = datetime.date(1904, 1, 1) if old else datetime.date(1899, 12, 30)
    days = [start + datetime.timedelta(days=int(float(label))) for label in labels]
    if len({(day.year, day.month) for day in days}) == len(days) and len({day.day for day in days}) == 1:
        return ["%s %d" % (MONTHS[day.month - 1], day.year) for day in days]
    return [day.isoformat() for day in days]


def _categories(plot: Any, chart: Any) -> list[str]:
    labels = [_plain(" ".join(levels)) for levels in plot.categories.flattened_labels]
    codes = [_code(code.text) for code in plot._element.xpath("./c:ser[1]/c:cat/c:numRef//c:formatCode")]
    if not labels or not codes:
        return labels
    if re.search("[dmy]", codes[0], re.I):
        return _dates(labels, chart)
    return ["%.15g" % float(label) if label else label for label in labels]


def _series_lines(plot: Any, series: Any, labels: list[str]) -> list[str]:
    """The series' line, and the line of the values behind it where the chart shows only the share of each."""
    def line(form: Callable[[float], str]) -> str:
        pairs = [label + VALUE + form(value) for label, value in zip(labels, series.values, strict=True)
                 if value is not None]
        return "%s: %s" % (_plain(series.name), "; ".join(pairs))
    places, total = _share_places(plot, series), sum(abs(value or 0) for value in series.values)
    held = line(lambda value: "%.12g%%" % (value * 100) if _in_percent(plot, series) else "%.15g" % value)
    if places is None or not total:
        return [held]
    return [line(lambda value: format_value(abs(value) * 100 / total, "%", places)), BEHIND + held]


def _texts(found: Iterable[Any]) -> list[str]:
    texts = ("".join(run.text or "" for run in part.iter("{%s}t" % MAIN)) for part in found)
    return [text for text in texts if text.strip()]


def chart_lines(chart: Any) -> list[str]:
    """The chart's title and its axis titles, then one line per series: its name, then each category and its value; and
    each label that was typed in by hand.
    Raises ValueError for a plot python-pptx does not open, such as a 3-D one, and for a series whose values do not pair
    up with categories, such as a scatter's."""
    lines = frame_lines(chart.chart_title.text_frame) if chart.has_title and chart.chart_title.has_text_frame else []
    lines += ["Axis: %s" % text for text in _texts(chart._chartSpace.xpath("//c:plotArea/*/c:title"))]
    for plot in chart.plots:
        labels = _categories(plot, chart)
        for series in plot.series:
            lines += _series_lines(plot, series, labels)
    return lines + [HAND_LABEL + text for text in _texts(chart._chartSpace.xpath("//c:dLbl/c:tx/c:rich"))]


# decimal commas


def _pointed(line: str) -> str:
    joined = _GROUPS.sub(lambda found: found.group().replace(" ", "."), line)
    return _NUMBER.sub(lambda found: found.group(1).replace(".", ",") + (found.group(2) or "").replace(",", "."),
                       joined)


def with_points(texts: Iterable[Iterable[str]]) -> tuple[Mapping[str, str], str | None]:
    """The lines, by themselves, that a deck with decimal commas needs written otherwise, and the warning that goes with
    them. A chart's line of values is left alone, since the file holds those as numbers."""
    plain = {line: line.replace("\u00a0", " ").replace("\u202f", " ")
             for text in texts for line in text if VALUE not in line}
    commas = [(found.group(), bool(_SURE.match(line, found.end())))
              for line in plain.values() for found in _COMMA.finditer(line)]
    points = sum(len(_POINT.findall(line)) for line in plain.values())
    sure = [number for number, is_sure in commas if is_sure]
    if len(commas) > points and (sure or len(commas) > 2):
        return {line: _pointed(spaced) for line, spaced in plain.items()}, COMMAS
    return {}, MIXED % sure[0] if sure else None
