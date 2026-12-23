#!/usr/bin/env python3
"""Build the parity scenes with one engine adapter and write the geometry of every shape to JSON.

    python -I -B tools/parity_snapshot.py <module_dir> <adapter.py> <out.json>

The adapter is a file that defines build(calls, module_dir), which returns a Presentation, and
palette(module_dir), which maps each colour it draws with ("RRGGBB") to a theme role name. The scenes
come from tests/parity/scenes.py. Output: {scene name: [slide rows, ...]}, where a slide's rows are
[kind, x, y, w, h, text, fill, line]: kind is the shape type, with the autoshape type after a colon;
the four numbers are inches rounded to 2 places. fill and line are a role name, a "#RRGGBB" colour the
palette lacks, "scheme:<name>" for a theme colour, "inherit" when the shape's style supplies it, the
fill type's name when it is not solid, or null for none. line then gains "/<dash style>" when dashed,
":flipH" and ":flipV" when the shape is flipped, and ">type" and "<type" for an arrow head at its end
and at its start. A chart's row gains a ninth field: one [series name, point fills, point labels] list per
series in plot order. A point's fill follows the same rules as a shape's (its own, else the series', else
"inherit" from the chart style), and each label is the text of that data label.
"""
import sys

sys.dont_write_bytecode = True  # nothing may be written next to the engine that gets imported

import argparse
import importlib.util
import json
from pathlib import Path

from lxml import etree
from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL, MSO_THEME_COLOR
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

PARITY_DIR = Path(__file__).resolve().parents[1] / "tests" / "parity"
EMU_PER_INCH = 914400


def load_file(path, name):
    """Import a Python file by path under the given module name."""
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError("cannot load %s" % (path,))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _inches(emu):
    return round((emu or 0) / EMU_PER_INCH, 2)


def _role(color, palette):
    if color.type == MSO_COLOR_TYPE.SCHEME:
        return "scheme:" + color.theme_color.name
    key = str(color.rgb).upper()
    return palette.get(key, "#" + key)


def _paint(shape, fill, palette):
    """Role of a solid fill; otherwise what supplies the paint, or None when nothing is painted."""
    if fill.type == MSO_FILL.SOLID:
        return _role(fill.fore_color, palette)
    if fill.type is None:
        return "inherit" if shape._element.find(qn("p:style")) is not None else None
    return None if fill.type == MSO_FILL.BACKGROUND else fill.type.name


def _fill(shape, palette):
    fill = getattr(shape, "fill", None)
    return None if fill is None else _paint(shape, fill, palette)


def _line(shape, palette):
    line = getattr(shape, "line", None)
    if line is None:
        return None
    value = _paint(shape, line.fill, palette)
    if value is None or line.fill.type != MSO_FILL.SOLID:
        return value
    if line.dash_style is not None:
        value += "/" + line.dash_style.name
    sppr = shape._element.find(qn("p:spPr"))
    xfrm = sppr.find(qn("a:xfrm")) if sppr is not None else None
    for flip in ("flipH", "flipV"):
        if xfrm is not None and xfrm.get(flip) in ("1", "true"):
            value += ":" + flip
    ln = sppr.find(qn("a:ln")) if sppr is not None else None
    for tag, mark in (("a:tailEnd", ">"), ("a:headEnd", "<")):
        end = ln.find(qn(tag)) if ln is not None else None
        if end is not None and end.get("type", "none") != "none":
            value += mark + end.get("type")
    return value


def _kind(shape):
    if shape.shape_type is None:
        return "NONE"
    if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
        return "AUTO_SHAPE:" + shape.auto_shape_type.name
    return shape.shape_type.name


_FILL_TAGS = {"gradFill": "GRADIENT", "pattFill": "PATTERNED", "blipFill": "PICTURE", "grpFill": "GROUP"}


def _xml_fill(sppr, palette):
    """(found, value) for the fill an spPr element holds, valued by the rules of _paint."""
    for child in sppr.iterchildren() if sppr is not None else ():
        tag = etree.QName(child).localname
        if tag == "noFill":
            return True, None
        if tag in _FILL_TAGS:
            return True, _FILL_TAGS[tag]
        if tag == "solidFill":
            for colour in child:
                name = etree.QName(colour).localname
                if name == "schemeClr":
                    return True, "scheme:" + MSO_THEME_COLOR.from_xml(colour.get("val")).name
                if name == "srgbClr":
                    key = colour.get("val").upper()
                    return True, palette.get(key, "#" + key)
            return True, "SOLID"
    return False, None


def _point_fills(series, palette):
    """Fill of every point of a chart series, read from the XML so that reading adds nothing to the chart.
    A point's own fill wins, then the series' fill; with neither, the chart style supplies it ("inherit")."""
    found, own = _xml_fill(series._element.find(qn("c:spPr")), palette)
    fills = [own if found else "inherit"] * len(series.values)
    for point in series._element.xpath("c:dPt"):
        idx = int(point.xpath("c:idx/@val")[0])
        found, value = _xml_fill(point.find(qn("c:spPr")), palette)
        if idx < len(fills) and found:
            fills[idx] = value
    return fills


def _point_labels(series):
    """Text of every point's data label; a point without custom text gives an empty string."""
    labels = [""] * len(series.values)
    for label in series._element.xpath("c:dLbls/c:dLbl"):
        idx = int(label.xpath("c:idx/@val")[0])
        if idx < len(labels):
            labels[idx] = "".join(label.xpath("c:tx//a:t/text()"))
    return labels


def _chart_series(chart, palette):
    return [[series.name, _point_fills(series, palette), _point_labels(series)]
            for plot in chart.plots for series in plot.series]


def shape_rows(prs, palette=None):
    """One list per slide, one [kind, x, y, w, h, text, fill, line] row per shape in drawing order;
    a chart's row has the series list as a ninth field."""
    palette = {str(k).upper(): v for k, v in (palette or {}).items()}
    slides = []
    for slide in prs.slides:
        rows = []
        for shape in slide.shapes:
            text = shape.text_frame.text if shape.has_text_frame else ""
            row = [_kind(shape), _inches(shape.left), _inches(shape.top), _inches(shape.width),
                   _inches(shape.height), text, _fill(shape, palette), _line(shape, palette)]
            if getattr(shape, "has_chart", False) and shape.has_chart:
                row.append(_chart_series(shape.chart, palette))
            rows.append(row)
        slides.append(rows)
    return slides


def snapshot(adapter_path, module_dir):
    """Build every scene with the adapter and return {scene name: slide rows}."""
    scenes = load_file(PARITY_DIR / "scenes.py", "parity_scenes").SCENES
    adapter = load_file(adapter_path, "parity_adapter")
    palette = adapter.palette(module_dir)
    return {name: shape_rows(adapter.build(calls, module_dir), palette) for name, calls in scenes.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write the shape geometry of every parity scene to JSON.")
    parser.add_argument("module_dir", type=Path, help="folder that holds the engine module")
    parser.add_argument("adapter", type=Path,
                        help="adapter file that defines build(calls, module_dir) and palette(module_dir)")
    parser.add_argument("out", type=Path, help="JSON file to write")
    args = parser.parse_args(argv)
    if not args.adapter.is_file():
        print("adapter not found: %s" % args.adapter, file=sys.stderr)
        return 2
    data = snapshot(args.adapter, args.module_dir)
    args.out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "scenes": len(data), "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
