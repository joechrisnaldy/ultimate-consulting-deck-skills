"""extract.py: the text, images and inventory of each input, read in a time-limited child process, with the vendored
pypdf for PDFs and nothing written inside the skill folder."""
import base64
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import types
import zipfile
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "ultimate-consulting-deck"
EXTRACT_PY = SKILL / "scripts" / "extract.py"
VENDOR = SKILL / "scripts" / "_vendor"
LOCK = REPO / "tools" / "vendor.lock"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "extract"
EXPORT_ADVICE = "export it as PDF, TXT or CSV and run extract again"
LOCKED = ("this PDF is locked or uses a format the bundled reader cannot open; ask the user for an unlocked copy or "
          "the text")
DAMAGED = "page %d is damaged and its text may be incomplete or wrong"
INVENTORY_KEYS = {"id", "file", "kind", "pages", "text_path", "images", "tool", "warnings"}
MAY_LOCK = getattr(os, "geteuid", lambda: 0)() != 0  # root, and Windows, read a folder whatever its mode says
IMAGE = "/Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8"


def _run(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", *map(str, args)], cwd=REPO, capture_output=True, text=True,
                          timeout=300)


def _extract(files: list, work: Path, *options: str, script: Path = EXTRACT_PY) -> subprocess.CompletedProcess:
    return _run(script, *files, "--work", work, *options)


def _refused(*args) -> str:
    """Run extract.py with args, which it must refuse as a usage or input error: exit 2, no traceback, and a last
    stdout line that is the JSON summary with ok false. Returns the summary's error."""
    run = _run(EXTRACT_PY, *args)
    assert run.returncode == 2, (run.returncode, run.stderr)
    assert "Traceback" not in run.stderr, run.stderr
    summary = _last_json(run.stdout)
    assert summary["ok"] is False and summary["inventory"] is None, summary
    return summary["error"]


def _inventory(work: Path) -> list:
    entries = json.loads((work / "inventory.json").read_text(encoding="utf-8"))["inputs"]
    assert all(set(entry) == INVENTORY_KEYS for entry in entries), entries
    return entries


def _last_json(stdout: str) -> dict:
    lines = stdout.splitlines()
    assert lines, "no stdout"
    return json.loads(lines[-1])


def _files(folder: Path) -> list:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def _stream(data: bytes, entries: str = "") -> bytes:
    return b"<< /Length %d %s >>\nstream\n%s\nendstream" % (len(data), entries.encode("ascii"), data)


def _says(text: str) -> bytes:
    return b"BT /F1 12 Tf 72 700 Td (%s) Tj ET\n" % text.encode("ascii")


def _write_pdf(path: Path, contents: list, xobjects: tuple = (), font: str = "") -> Path:
    """Write a PDF with one page per content stream. All its pages share one /Resources, as LibreOffice writes them,
    which names the font F1, with the entries of font, and the xobjects, Im0 on, whose object numbers start at 5."""
    pages = range(5 + len(xobjects), 5 + len(xobjects) + 2 * len(contents), 2)
    named = " ".join("/Im%d %d 0 R" % (k, k + 5) for k in range(len(xobjects)))
    kids = " ".join("%d 0 R" % number for number in pages)
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               ("<< /Type /Pages /Count %d /Kids [%s] >>" % (len(contents), kids)).encode("ascii"),
               ("<< /Font << /F1 4 0 R >> /XObject << %s >> >>" % named).encode("ascii"),
               ("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica %s >>" % font).encode("ascii"), *xobjects]
    for number, content in zip(pages, contents):
        objects += [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources 3 0 R /Contents %d 0 R >>"
                    % (number + 1), content]
    body, offsets = b"%PDF-1.7\n", []
    for number, item in enumerate(objects, 1):
        offsets.append(len(body))
        body += b"%d 0 obj\n%s\nendobj\n" % (number, item)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    path.write_bytes(body + b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n"
                     b"%%%%EOF\n" % (len(objects) + 1, table, len(objects) + 1, len(body)))
    return path


def _stub_pdftoppm(folder: Path, monkeypatch, line: str) -> None:
    """Put a pdftoppm that runs one line of shell first on PATH, so that no result depends on the machine's own."""
    folder.mkdir()
    (folder / "pdftoppm").write_text("#!/bin/sh\n%s\n" % line, encoding="ascii")
    (folder / "pdftoppm").chmod(0o755)
    monkeypatch.setenv("PATH", str(folder), prepend=os.pathsep)


def _check_pictures_are_saved_once(folder: Path) -> None:
    """Page 1 draws the red picture through a form that names no pictures, so the page's names hold in it. Page 2 draws
    it again, the green one twice, the blue one through a form that names it, and a grey one written into its content.
    Every page's resources name all of them, and a black one that no page draws."""
    from PIL import Image
    from ucd.extract.pdf import read_pdf
    solid = [_stream(bytes(colour) * 4, IMAGE) for colour in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0))]
    form = _stream(b"/Blue Do", "/Type /XObject /Subtype /Form /BBox [0 0 9 9] "
                                "/Resources << /XObject << /Blue 7 0 R >> >>")
    bare = _stream(b"/Im0 Do", "/Type /XObject /Subtype /Form /BBox [0 0 9 9]")
    grey = b"BI /W 2 /H 2 /CS /RGB /BPC 8 ID " + b"\x80" * 12 + b"\nEI\n"
    source = _write_pdf(folder / "pictures.pdf", [
        _stream(_says("one") + b"/Im5 Do\n"),
        _stream(_says("two") + b"/Im0 Do /Im1 Do /Im1 Do /Im4 Do\n" + grey)], (*solid, form, bare))
    result = read_pdf(source, folder)
    assert (result["text"].split(), result["warnings"]) == (["one", "two"], [])
    colours = [Image.open(folder / name).convert("RGB").getpixel((0, 0)) for name in result["images"]]
    assert list(zip(result["images"], colours)) == [
        ("p1-img1.png", (255, 0, 0)), ("p2-img1.png", (0, 255, 0)), ("p2-img2.png", (0, 0, 255)),
        ("p2-img3.png", (128, 128, 128))]
    assert _files(folder) == ["p1-img1.png", "p2-img1.png", "p2-img2.png", "p2-img3.png", "pictures.pdf"]


def _check_fixture_tool_carries_pictures(folder: Path, monkeypatch, capsys) -> None:
    """LibreOffice leaves a picture that the page only links to out of the PDF, so the copy it is given holds it."""
    import make_fixture_pdf
    converted = []

    def convert(command: list, **options) -> subprocess.CompletedProcess:
        converted.append(Path(command[-1]).read_text(encoding="utf-8"))
        (Path(command[command.index("--outdir") + 1]) / "case.pdf").write_bytes(b"%PDF")
        return subprocess.CompletedProcess(command, 0, "", "")

    page = '<h1>Fares</h1><img alt="a > b" src="exhibit%203.png" width=60><img src="data:image/gif;base64,AA==">'
    (folder / "case.html").write_text(page, encoding="utf-8")
    out = folder / "case.pdf"
    with monkeypatch.context() as patch:
        patch.setattr(make_fixture_pdf, "find_soffice", lambda: "soffice")
        patch.setattr(subprocess, "run", convert)
        assert make_fixture_pdf.main([str(folder / "case.html"), str(out)]) == 1
        assert "exhibit 3.png" in capsys.readouterr().err and not converted and not out.exists()
        (folder / "exhibit 3.png").write_bytes(b"the picture")
        assert make_fixture_pdf.main([str(folder / "case.html"), str(out)]) == 0
    assert converted == ['<base href="%s/"><h1>Fares</h1><img alt="a &gt; b" src="data:image/png;base64,%s" width="60">'
                         '<img src="data:image/gif;base64,AA==">' % (
                             folder.resolve().as_uri(), base64.b64encode(b"the picture").decode("ascii"))]
    assert (folder / "case.html").read_text(encoding="utf-8") == page and out.read_bytes() == b"%PDF"


def test_extracts_text_from_fixture_pdf(tmp_path, monkeypatch, capsys):
    from ucd.extract.run import run_all
    _stub_pdftoppm(tmp_path / "bin", monkeypatch, 'printf 1 > "$5-1.png"; printf 2 > "$5-2.png"')
    # the kind comes from the name the user gave, in any letter case, and not from the file a link points at. The
    # name is a label in the inventory, which holds no dash
    (tmp_path / "3f9a0c").write_bytes((FIXTURES / "case.pdf").read_bytes())
    source = tmp_path / ("Case " + chr(0x2013) + " A.PDF")
    source.symlink_to(tmp_path / "3f9a0c")
    work = tmp_path / "work"
    run = _extract([source], work)
    assert run.returncode == 0, run.stderr
    [entry] = _inventory(work)
    assert (entry["id"], entry["kind"], entry["pages"], entry["warnings"]) == ("in-1", "pdf", 2, [])
    assert entry["file"] == str(tmp_path / "Case - A.PDF")
    assert entry["text_path"] == "inputs/in-1.txt"
    assert entry["images"] == ["media/in-1-page-1.png", "media/in-1-page-2.png"] and "pdftoppm" in entry["tool"]
    text = (work / entry["text_path"]).read_text(encoding="utf-8")
    assert "$18.9 million" in text
    lines = text.splitlines()
    assert len(lines) > 1
    # page 1 ends and page 2 begins on lines of their own
    assert lines[lines.index("most diesel ferries built before 2020. Leased ferries built after 2020 would") - 1] == (
        "draft limits would bar the old pair even after a refit, and they would also bar")
    assert chr(0x2013) not in text and chr(0x2014) not in text
    assert _last_json(run.stdout)["inputs"] == 1
    # a run leaves the files its inventory names and nothing else, also when a later input under the same id has none
    assert _files(work) == ["inputs", "inputs/in-1.txt", "inventory.json", "media", *entry["images"]]
    # that input's kind is what follows the last dot of its name, which can hold a dash too
    memo = tmp_path / ("memo v1.2 " + chr(0x2013) + " final " + chr(0x2014))
    memo.write_bytes(b"PK\x03\x04 not a real document")
    run_all([memo], work, 60)
    assert _files(work) == ["inputs", "inventory.json", "media"]
    assert _inventory(work)[0]["kind"] == "2 - final -"
    pictures, page = tmp_path / "pictures", tmp_path / "page"
    pictures.mkdir()
    page.mkdir()
    _check_pictures_are_saved_once(pictures)
    _check_fixture_tool_carries_pictures(page, monkeypatch, capsys)
    # a figure grouped with no-break spaces is one number in in-N.txt: each line goes through join_grouped as well
    # as normalise, which alone would leave three numbers; and through normalise as well as join_grouped, which alone
    # would leave the en and em dash of the second line. A soft hyphen before a line break joins the word.
    nbsp = chr(0xA0)
    notes = tmp_path / "notes.txt"
    notes.write_text("fleet cost 48" + nbsp + "500" + nbsp + "000 in all\n"
                     "Fleet plan 2025" + chr(0x2013) + "2030 " + chr(0x2014) + " hyphen" + chr(0xAD) + "\nation\n",
                     encoding="utf-8")
    second = tmp_path / "second"
    run = _extract([notes], second)
    assert run.returncode == 0, run.stderr
    [entry] = _inventory(second)
    assert entry["kind"] == "txt" and entry["text_path"] == "inputs/in-1.txt"
    written = (second / "inputs" / "in-1.txt").read_text(encoding="utf-8")
    assert written == "fleet cost 48500000 in all\nFleet plan 2025-2030 - hyphenation", repr(written)
    assert chr(0x2013) not in written and chr(0x2014) not in written and chr(0xAD) not in written, repr(written)


def _write_exhibits(path: Path) -> None:
    """Write a deck whose exhibits are not text boxes. Slide 1: a text box two groups deep, a table, a column chart
    with two series, a gap and a value of eight digits, a connector and speaker notes. Slides 2 to 5 each hold one thing
    that is not read, beside a text box: a picture, a shape for newer versions only, a 3-D chart and a scatter chart."""
    from PIL import Image
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData, XyChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.util import Inches
    box = (Inches(1), Inches(1), Inches(4), Inches(2))
    deck = Presentation()
    slides = [deck.slides.add_slide(deck.slide_layouts[6]) for _ in range(5)]
    nested = slides[0].shapes.add_group_shape().shapes.add_group_shape().shapes.add_textbox(*box)
    nested.name, nested.text_frame.text = "Nested", "Fuel cost is $7.5 million"
    table = slides[0].shapes.add_table(1, 2, *box)
    table.name = "Costs"
    table.table.cell(0, 0).text, table.table.cell(0, 1).text = "48.5", "44.1"
    years = CategoryChartData()
    years.categories = ["2024", "2025"]
    years.add_series("Revenue", (44.1, 48.5))
    years.add_series("Grant", (None, 48523417))
    chart = slides[0].shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, *box, years)
    chart.name, chart.chart.has_title = "Exhibit 1", True
    chart.chart.chart_title.text_frame.text = "Harbour Line, $ million"
    slides[0].shapes.add_connector(MSO_CONNECTOR.STRAIGHT, *box)
    slides[0].notes_slide.notes_text_frame.text = "Lease costs $3.2 million"
    for number, slide in enumerate(slides[1:], 2):
        beside = slide.shapes.add_textbox(*box)
        beside.name, beside.text_frame.text = "Title", "Slide %d" % number
    picture = path.with_name("picture.png")
    Image.new("RGB", (4, 3)).save(picture)
    slides[1].shapes.add_picture(str(picture), *box)
    newer = slides[2].shapes.add_textbox(*box).element
    wrapper = newer.makeelement("{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent", {})
    newer.addprevious(wrapper)
    wrapper.append(newer)
    solid = slides[3].shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, *box, years).chart.plots[0]
    solid._element.tag = solid._element.tag.replace("barChart", "bar3DChart")
    points = XyChartData()
    points.add_series("Fares").add_data_point(4, 3.2)
    slides[4].shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, *box, points)
    deck.save(str(path))


def test_pptx_input_has_slide_locators(tmp_path, monkeypatch):
    work = tmp_path / "work"
    run = _extract([FIXTURES / "deck.pptx"], work)
    assert run.returncode == 0, run.stderr
    [entry] = _inventory(work)
    assert (entry["kind"], entry["pages"], entry["text_path"], entry["warnings"]) == (
        "pptx", 2, "inputs/in-1.txt", [])
    lines = (work / "inputs" / "in-1.txt").read_text(encoding="utf-8").splitlines()
    after = {line: lines[k + 1:k + 3] for k, line in enumerate(lines) if line.startswith("[s")}
    assert after["[s1/Revenue]"][0] == "Revenue was $48.5 million and operating cost was $44.1 million."
    assert after["[s1/Traffic]"] == ["3.2 million passengers", "6 ferries on 4 routes"]
    assert after["[s2/Lease]"][0] == "Leasing two diesel ferries costs $3.2 million per year."
    assert lines.index("[s1/Revenue]") < lines.index("[s2/Title]") < lines.index("[s2/Lease]")
    # grouped shapes, tables, native charts and notes are read too; whatever is not read gives its slide a warning, so
    # an empty list of warnings means the text is complete
    from ucd.extract import pptx_in
    from ucd.extract.pptx_in import read_pptx
    from ucd.extract.run import clean_text
    _write_exhibits(tmp_path / "exhibits.pptx")
    result = read_pptx(tmp_path / "exhibits.pptx", tmp_path)
    assert clean_text(result["text"]).splitlines() == [
        "[s1/Nested]", "Fuel cost is $7.5 million", "[s1/Costs]", "48.5 44.1", "[s1/Exhibit 1]",
        "Harbour Line, $ million", "Revenue: 2024 = 44.1; 2025 = 48.5", "Grant: 2025 = 48523417", "[s1/notes]",
        "Lease costs $3.2 million", "[s2/Title]", "Slide 2", "[s3/Title]", "Slide 3", "[s4/Title]", "Slide 4",
        "[s5/Title]", "Slide 5"]
    assert result["images"] == ["s02-1.png"] and result["warnings"][0].startswith("slide 2 holds a picture, saved in media/")
    assert [warning[:len("slide 3 holds something")] for warning in result["warnings"][1:]] == [
        "slide %d holds something" % number for number in (3, 4, 5)], result["warnings"]
    # a small file can unpack to far more than the memory there is, so a deck that is too large unpacked is never opened
    size = sum(part.file_size for part in zipfile.ZipFile(tmp_path / "exhibits.pptx").infolist())
    monkeypatch.setattr(pptx_in, "MAX_UNPACKED", size)
    assert read_pptx(tmp_path / "exhibits.pptx", tmp_path) == result
    monkeypatch.setattr(pptx_in, "MAX_UNPACKED", size - 1)
    refused = read_pptx(tmp_path / "exhibits.pptx", tmp_path)
    assert refused["text"] is None and refused["pages"] is None
    [warning] = refused["warnings"]
    assert "too large to open" in warning and "PDF" in warning


def _check_refusals(folder: Path, notes: Path, monkeypatch, capsys) -> None:
    """Each command is refused with exit 2 and the JSON summary line, and changes no file: a path the system will not
    examine, a folder as an input, a work folder that is blank or cannot be written, and an input that lies in the
    folders a run rewrites, also through a link or, where the system allows it, in another letter case."""
    import extract
    kept, locked, closed, new = folder / "kept", folder / "locked", folder / "closed", folder / "new"
    for place in (kept / "inputs", kept / "media", locked, closed):
        place.mkdir(parents=True)
    pasted, page = kept / "inputs" / "in-1.txt", kept / "media" / "page.txt"
    for path in (pasted, page, locked / "case.txt"):
        path.write_text("the only copy", encoding="utf-8")
    # an inventory.json this script did not write is not its to replace, and one it did write is no input of the run
    stock, used, broken = folder / "stock", folder / "used", folder / "broken"
    for place, content in ((stock, '{"warehouse": "my stock list"}'), (used, '{"inputs": []}'), (broken, '{"inputs"')):
        place.mkdir()
        (place / "inventory.json").write_text(content, encoding="utf-8")
    held = {place: (place / "inventory.json").read_bytes() for place in (stock, used, broken)}
    link, outward = folder / "link.txt", kept / "inputs" / "in-2.txt"
    link.symlink_to(pasted)
    outward.symlink_to(notes)
    before = _files(kept)
    commands = [
        ([folder / ("x" * 300), "--work", new], "cannot examine"), ([notes, "--work", "x" * 300], "cannot examine"),
        ([folder, "--work", new], "no such file"), ([folder / ("a" + chr(0x2013)), "--work", new], "no such file"),
        ([notes, "--work", ""], "--work needs"),
        ([notes, "--work", " "], "--work needs"), ([pasted, "--work", kept], "own inputs/"),
        ([notes, pasted, "--work", kept], "own inputs/"), ([link, "--work", kept], "own inputs/"),
        ([outward, "--work", kept], "own inputs/"), ([page, "--work", kept], "own media/"),
        ([notes, "--work", stock], "not one this script wrote"), ([notes, "--work", broken], "not one this script"),
        ([used / "inventory.json", "--work", used], "which this run rewrites")]
    if (folder / "KEPT").exists():
        commands += [([folder / "KEPT" / "inputs" / "in-1.txt", "--work", kept], "own inputs/")]
    if MAY_LOCK:
        commands += [([locked / "case.txt", "--work", new], "cannot examine"),
                     ([notes, "--work", locked / "w"], "cannot examine"),
                     ([notes, "--work", closed / "w"], "cannot write")]
    assert not extract._inside(kept / "inputs" / ".." / "case.txt", kept / "inputs")  # it only passes through
    monkeypatch.chdir(folder)
    locked.chmod(0)
    closed.chmod(0o555)
    try:
        for command, message in commands:
            assert extract.main([str(part) for part in command]) == 2, command
            shown = capsys.readouterr()
            summary = _last_json(shown.out)
            assert summary["ok"] is False and message in summary["error"], (command, summary)
            assert message in shown.err and chr(0x2013) not in shown.err, (command, shown.err)
    finally:
        locked.chmod(0o755)
        closed.chmod(0o755)
    assert _files(kept) == before and pasted.read_text(encoding="utf-8") == "the only copy"
    assert {place: (place / "inventory.json").read_bytes() for place in held} == held
    assert not new.exists() and not (folder / "inputs").exists()


def test_unsupported_kind_warns_with_export_advice(tmp_path, monkeypatch, capsys):
    memo, sheet, notes = tmp_path / "memo.docx", tmp_path / "model.xlsx", tmp_path / "notes.txt"
    table, broken = tmp_path / "table.csv", tmp_path / ("broken " + chr(0x2013) + " 2.pptx")
    memo.write_bytes(b"PK\x03\x04 not a real document")
    sheet.write_bytes(b"PK\x03\x04 not a real workbook")
    notes.write_bytes(b"\xef\xbb\xbfFares rose by 4 percent.\n")
    table.write_bytes(b"Year,Revenue\n2025,48.5\n")
    broken.write_bytes(b"not a deck")
    work = tmp_path / "work"
    run = _extract([memo, sheet, notes, broken, table], work)
    assert run.returncode == 0, run.stderr  # warnings alone exit 0
    entries = _inventory(work)
    assert [(e["id"], e["kind"]) for e in entries] == [
        ("in-1", "docx"), ("in-2", "xlsx"), ("in-3", "txt"), ("in-4", "pptx"), ("in-5", "csv")]
    for entry in entries[:2]:
        assert entry["text_path"] is None and entry["images"] == []
        assert len(entry["warnings"]) == 1 and EXPORT_ADVICE in entry["warnings"][0], entry
    assert not (work / "inputs" / "in-1.txt").exists() and not (work / "inputs" / "in-2.txt").exists()
    assert entries[2]["warnings"] == []
    assert (work / "inputs" / "in-3.txt").read_text(encoding="utf-8") == "Fares rose by 4 percent."  # BOM stripped
    assert run.stderr.count(EXPORT_ADVICE) == 2
    # a file that stops its reader costs only itself, and the files after it are read. Its warning quotes the reader's
    # message, which names the file, and the inventory holds no dash
    [warning] = entries[3]["warnings"]
    assert entries[3]["text_path"] is None and "without a result" in warning and "broken - 2.pptx" in warning, warning
    assert _last_json(run.stdout) == {"ok": True, "inputs": 5, "with_text": 2, "warnings": 3,
                                      "inventory": str(work / "inventory.json")}
    # every text kind is read, in any letter case, and text in another encoding is refused, never guessed at
    from ucd.extract import pdf
    from ucd.extract.run import main
    left = tmp_path / "left"
    for name, data, text in (("NOTES.MD", b"Fares", "Fares"), ("old.csv", "Cost;\u20ac48".encode("cp1252"), None),
                             ("wide.txt", "Fares".encode("utf-16-le"), None)):
        shutil.rmtree(left, ignore_errors=True)
        left.mkdir()
        (tmp_path / name).write_bytes(data)
        assert main(["--one", str(tmp_path / name), str(left)]) == 0
        result = json.loads((left / "result.json").read_text(encoding="utf-8"))
        assert result["has_text"] == (text is not None), (name, result)
        assert ["not UTF-8 text" in warning for warning in result["warnings"]] == [True] * (text is None), name
        assert text is None or (left / "text.txt").read_text(encoding="utf-8") == text, name
    # half of a character pair, which a PDF font can give, cannot be written as UTF-8 and costs only itself
    with monkeypatch.context() as patch:
        patch.setattr(pdf, "read_pdf", lambda *args: {"text": "Fleet " + chr(0xD835) + " cost 12", "warnings": []})
        assert main(["--one", str(FIXTURES / "case.pdf"), str(left)]) == 0
    assert (left / "text.txt").read_text(encoding="utf-8") == "Fleet ? cost 12"
    # check.py indexes the text of each input that names a text_path: inputs with no text, and a text_path that
    # cannot be opened (a NUL or a lone surrogate in it), are left out of the index rather than crashing it. So is one
    # that leaves the spec folder, by the rules of any system, and one that names a pipe, which would never end
    from ucd.extract.text import ExtractIndex
    from ucd.spec.load import load_spec
    inputs = [{"id": e["id"], "text_path": e["text_path"]} for e in entries] + [
        {"id": "in-6", "text_path": "inputs/in-6" + chr(0) + ".txt"},
        {"id": "in-7", "text_path": "inputs/in-7" + chr(0xD800) + ".txt"},
        {"id": "in-8", "text_path": str(notes)}, {"id": "in-9", "text_path": "../notes.txt"},
        {"id": "in-10", "text_path": "inputs/../../notes.txt"}, {"id": "in-11", "text_path": "pipe.txt"},
        {"id": "in-12", "text_path": "\\\\server\\share\\notes.txt"}, {"id": "in-13", "text_path": "C:notes.txt"}]
    for odd in ("\\\\server\\share\\notes.txt", "C:notes.txt"):  # names a file may have here
        (work / odd).write_text("Fares rose", encoding="utf-8")
    os.mkfifo(work / "pipe.txt")
    (work / "deck.json").write_text(json.dumps({"inputs": inputs}), encoding="utf-8")
    index = ExtractIndex.for_spec(load_spec(work / "deck.json"))
    assert dict(index.texts) == {"in-3": "Fares rose by 4 percent.", "in-5": "Year,Revenue\n2025,48.5"}
    # a missing input, or no --work, is a usage or input error: exit 2 and the JSON summary line, nothing written
    elsewhere = tmp_path / "elsewhere"
    missing = tmp_path / "missing.pdf"
    assert _refused(missing, notes, "--work", elsewhere) == "extract.py: no such file: %s" % missing
    assert "--work" in _refused(notes)
    assert not elsewhere.exists()
    refusals = tmp_path / "refusals"
    refusals.mkdir()
    _check_refusals(refusals, notes, monkeypatch, capsys)


def _check_damage_costs_one_page(folder: Path, monkeypatch) -> None:
    """The second of three pages is damaged or has no text: the others keep theirs, and a warning names page 2."""
    from ucd.extract.pdf import read_pdf
    from ucd.extract.run import run_all
    cut = _says("lost") + b"BT (never closed"
    form = _stream(cut, "/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources 3 0 R")
    scan = _stream(b"/Im0 Do")
    unread, damaged = "the text of page 2 could not be read", DAMAGED % 2
    for case, second, xobject, warning in (
            ("a stray operator", _stream(_says("lost") + b"]] >> foo"), form, unread),
            ("a string cut short", _stream(cut), form, unread),
            ("a stream that does not unpack", _stream(b"not packed", "/Filter /FlateDecode"), form, damaged),
            ("a form cut short", _stream(b"/Im0 Do"), form, damaged),
            ("a scanned page", scan, _stream(b"\x80" * 12, IMAGE), "no text was found on these pages: 2;")):
        source = _write_pdf(folder / "damaged.pdf", [_stream(_says("first")), second, _stream(_says("third"))],
                            (xobject,))
        result = read_pdf(source, folder)
        assert result["pages"] == 3 and {"first", "third"} <= set(result["text"].split()), (case, result)
        assert result["warnings"] and result["warnings"][0].startswith(warning), (case, result["warnings"])
        assert all("page 2" in text or "pages: 2" in text for text in result["warnings"]), (case, result["warnings"])
        blank = [text for text in result["warnings"] if text.startswith("no text was found")]
        assert len(blank) == (case == "a scanned page"), (case, blank)  # a page in no other warning
    # a page packed in a way that needs a package the bundle leaves out refuses the whole file, as a password does
    brotli = _write_pdf(folder / "brotli.pdf", [_stream(_says("first")), _stream(b"packed", "/Filter /BrotliDecode")])
    result = read_pdf(brotli, folder)
    assert (result["text"], result["warnings"]) == (None, [LOCKED])
    # a drawing operator with no name before it costs none of the page's pictures
    stray = _stream(_says("kept") + b"[1 2] Do /Im0 Do")
    result = read_pdf(_write_pdf(folder / "stray.pdf", [stray], (_stream(b"\x80" * 12, IMAGE),)), folder)
    assert result["text"].split() == ["kept"] and result["images"] == ["p1-img1.png"], result
    assert [warning[:len(DAMAGED % 1)] for warning in result["warnings"]] == [DAMAGED % 1], result["warnings"]
    # a picture that cannot be decoded costs the page no text: a JBIG2 image needs a program the bundle leaves out
    jbig2 = _stream(b"0", IMAGE.replace("RGB", "Gray").replace("8", "1") + " /Filter /JBIG2Decode")
    result = read_pdf(_write_pdf(folder / "jbig2.pdf", [_stream(_says("kept") + b"/Im0 Do")], (jbig2,)), folder)
    assert result["text"].split() == ["kept"], result
    assert result["warnings"] == ["image 1 on page 1 could not be read (DependencyError)"]
    # a file that is all scanned pages has one warning of its own
    monkeypatch.setenv("PATH", "")  # with no pdftoppm
    work = folder / "work"
    run_all([_write_pdf(folder / "scan.pdf", [scan], (_stream(b"\x80" * 12, IMAGE),))], work, 60)
    [entry] = _inventory(work)
    assert (entry["text_path"], entry["images"]) == (None, ["media/in-1-p1-img1.png"])
    assert len(entry["warnings"]) == 1 and "no text was found in this file" in entry["warnings"][0], entry


def _check_a_failed_checksum_is_reported(folder: Path) -> None:
    """One bit of a figure is changed in a page's content, then in its font's character map. The stream still unpacks,
    but not to its checksum: pypdf reads the wrong figure and logs nothing. An undamaged page stays without a warning,
    also one whose content has a second filter, and a page whose fonts cannot be listed is still read."""
    from ucd.extract.pdf import read_pdf
    # level 0 stores the bytes as they are, so a figure can be found in the packed stream
    packed, font_map = zlib.compress(_says("cost 48"), 0), zlib.compress(b"1 beginbfchar\n<38> <0038>\nendbfchar\n", 0)
    wrong, wrong_map = packed.replace(b"cost 48", b"cost 49"), font_map.replace(b"<0038>", b"<0039>")
    flate, two_filters = "/Filter /FlateDecode", "/Filter [/ASCIIHexDecode /FlateDecode]"
    source = folder / "checksum.pdf"
    for case, content, mapped, text, damaged in (
            ("undamaged", _stream(packed, flate), font_map, "cost 48", False),
            ("content", _stream(wrong, flate), font_map, "cost 49", True),
            ("content with its filter in a list", _stream(wrong, "/Filter [/FlateDecode]"), font_map, "cost 49", True),
            ("content in a list of streams", b"[6 0 R]", font_map, "cost 49", True),
            ("character map", _stream(packed, flate), wrong_map, "cost 49", True),
            ("undamaged, two filters", _stream(packed.hex().encode("ascii") + b">", two_filters), font_map, "cost 48",
             False)):
        _write_pdf(source, [content], (_stream(mapped, flate), _stream(wrong, flate)), "/ToUnicode 5 0 R")
        result = read_pdf(source, folder)
        assert result["text"].strip() == text, (case, result)
        assert [warning[:len(DAMAGED % 1)] for warning in result["warnings"]] == [DAMAGED % 1] * damaged, (case, result)
    fonts = b"/Font << /F1 4 0 R >>"
    source.write_bytes(_write_pdf(source, [_stream(_says("cost 48"))]).read_bytes().replace(
        fonts, b"/Font null".ljust(len(fonts))))
    result = read_pdf(source, folder)
    assert result["text"].strip() and result["warnings"] == [], result


def test_locked_pdf_warns_plainly(tmp_path, monkeypatch):
    import repo_scan
    from ucd.extract import pdf
    pypdf = pdf.load_pypdf()
    assert Path(pypdf.__file__).resolve().is_relative_to((VENDOR / "pypdf").resolve())
    # load_pypdf is the only shipped code that imports pypdf: a direct import anywhere else would, under python -I,
    # take an installed pypdf ahead of the bundled one
    importers = [path.relative_to(REPO).as_posix() for path in repo_scan.shipped_python()
                 if any(name == "pypdf" or name.startswith("pypdf.") for name in repo_scan.imports_of(path))]
    assert importers == ["skills/ultimate-consulting-deck/scripts/ucd/extract/pdf.py"], importers
    # pypdf starts the jbig2dec it finds on PATH, with no timeout, to decode a JBIG2 image; load_pypdf switches that
    # off. The binary is set first, because on a machine with no jbig2dec pypdf's default is already None.
    with pypdf.apply_configuration(jbig2dec_binary="jbig2dec"):
        pdf.load_pypdf()
        assert pypdf.get_configuration().jbig2dec_binary is None
    # the bundled copy goes ahead of any other on sys.path, so one that is installed never stands in for it
    with monkeypatch.context() as patch:
        patch.setattr(sys, "path", [str(tmp_path / "site-packages")])
        pdf.load_pypdf()
        assert sys.path == [str(VENDOR), str(tmp_path / "site-packages")]
    # A pypdf from outside the bundle is refused before anything is asked of it: the configuration call comes after
    # the path check, so even a module without overwrite_configuration gives the plain ImportError
    foreign = types.ModuleType("pypdf")
    foreign.__file__ = str(tmp_path / "site-packages" / "pypdf" / "__init__.py")
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "pypdf", foreign)
        with pytest.raises(ImportError, match="not from the bundled copy"):
            pdf.load_pypdf()
    # pypdf opens a PDF with a password and refuses it only when its pages are asked for
    protected = pypdf.PdfWriter(clone_from=str(FIXTURES / "case.pdf"))
    protected.encrypt("secret", algorithm="RC4-128")
    protected.write(str(tmp_path / "protected.pdf"))
    result = pdf.read_pdf(tmp_path / "protected.pdf", tmp_path)
    assert (result["text"], result["pages"], result["warnings"]) == (None, None, [LOCKED])
    damage = tmp_path / "damage"
    damage.mkdir()
    _check_damage_costs_one_page(damage, monkeypatch)
    _check_a_failed_checksum_is_reported(damage)
    for error in (pypdf.errors.DependencyError, pypdf.errors.FileNotDecryptedError):
        def locked(*args, error=error, **kwargs):
            raise error("stub: cannot open")

        monkeypatch.setattr(pypdf, "PdfReader", locked)
        out = tmp_path / error.__name__
        out.mkdir()
        result = pdf.read_pdf(FIXTURES / "case.pdf", out)
        assert result["warnings"] == [LOCKED], error.__name__
        assert result["text"] is None and result["images"] == [], error.__name__
        assert _files(out) == [], error.__name__


def _check_text_outlives_the_pictures(folder: Path, monkeypatch) -> None:
    """A child that is stopped, or that crashes, while it reads the pictures has left the text of every page, so only
    the pictures are lost. More time is the advice only where time ran out."""
    from ucd.extract import pdf, run

    class Stopped(BaseException):
        """What the child meets when it is ended."""

    def stop(*args) -> None:
        raise Stopped

    commands = []

    def end_early(argv: list, **options) -> subprocess.CompletedProcess:
        commands.append(argv)
        with pytest.raises(Stopped):
            run.main(argv[3:])
        if len(commands) == 1:
            raise subprocess.TimeoutExpired(argv, options["timeout"])
        return subprocess.CompletedProcess(argv, -11, "", "")  # what a crash in the picture library gives

    for advice, other in (("larger --timeout", "exit"), ("exit -11", "--timeout")):
        with monkeypatch.context() as patch:
            patch.setenv("PATH", "")  # with no pdftoppm
            patch.setattr(pdf, "_save_images", stop)
            patch.setattr(subprocess, "run", end_early)
            run.run_all([FIXTURES / "case.pdf"], folder, 60)
        [entry] = _inventory(folder)
        assert (entry["pages"], entry["text_path"], entry["images"]) == (2, "inputs/in-1.txt", [])
        text = (folder / "inputs" / "in-1.txt").read_text(encoding="utf-8")
        assert "$18.9 million" in text and "$30.0 million" in text and "The decision" in text
        [warning] = entry["warnings"]
        assert "picture" in warning and advice in warning and other not in warning, warning
    # the child that reads an untrusted file is isolated from PYTHONPATH and the folder it starts in
    assert [command[:2] for command in commands] == [[sys.executable, "-I"]] * 2


def _check_programs_are_never_taken_from_the_work_folder(folder: Path, monkeypatch) -> None:
    """Windows looks in the current folder before PATH, and a program there may have come with the user's files."""
    from ucd import places
    from ucd.extract import run
    ours, theirs = folder / "programs", folder / "case-files"
    for place in (ours, theirs):
        place.mkdir()
        (place / "pdftoppm.exe").touch()
    empty = folder / "empty"
    empty.mkdir()
    with monkeypatch.context() as patch:
        patch.chdir(theirs)
        patch.setattr(places, "WINDOWS", True)
        for path, found in (([ours], str(ours / "pdftoppm.exe")), ([theirs, empty, ours], str(ours / "pdftoppm.exe")),
                            (["", ".", "../case-files", ours], str(ours / "pdftoppm.exe")), ([theirs], None)):
            patch.setenv("PATH", os.pathsep.join(map(str, path)))
            assert places.find_program("pdftoppm") == found, path
        patch.setattr(run.subprocess, "run", None)  # nothing is started when only the work folder holds one
        assert run._page_pictures(FIXTURES / "case.pdf", folder, time.monotonic() + 60) == ([], [])


def _check_page_pictures(folder: Path, monkeypatch) -> None:
    """A pdftoppm that fails, or that runs past the time left, costs the whole-page pictures and gives a warning."""
    from ucd.extract.run import _page_pictures
    for line, seconds, message in (("exit 3", 60, "exit 3"), ("exec sleep 5", 0.2, "past the time limit"),
                                   ("exit 0", -1, "past the time limit")):
        out = folder / ("%s %g" % (line, seconds))
        out.mkdir(parents=True)
        _stub_pdftoppm(out / "bin", monkeypatch, line)
        started = time.monotonic()
        pictures, [warning] = _page_pictures(FIXTURES / "case.pdf", out, started + seconds)
        assert pictures == [] and message in warning, (line, warning)
        assert time.monotonic() - started < 4, line


# runs extract.py as a program, but with a reader that notes its process id and then never ends by itself
STUCK = """import functools, runpy, sys
script, scripts, note, *rest = sys.argv[1:]
sys.path.insert(0, scripts)
from ucd.extract import run
child = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)"
run.run_all = functools.partial(run.run_all, child_argv=[sys.executable, "-c", child, note])
sys.argv = [script, *rest]
runpy.run_path(script, run_name="__main__")
"""


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _check_a_stopped_run_leaves_nothing(folder: Path, *signals: int, unheard: bool = False) -> None:
    """A run stopped by SIGTERM, as by a tool's time limit, or by the signal a closed terminal sends, stops its reader,
    removes its staging folder and says so once. A second signal right after the first changes none of that, and nor
    does an output that is closed (unheard), as a closed terminal's is."""
    folder.mkdir()
    (folder / "notes.txt").write_text("fleet cost 48", encoding="utf-8")
    note, work = folder / "pid", folder / "work"
    parent = subprocess.Popen([sys.executable, "-I", "-c", STUCK, str(EXTRACT_PY), str(EXTRACT_PY.parent), str(note),
                               str(folder / "notes.txt"), "--work", str(work)],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    until = time.monotonic() + 30
    while time.monotonic() < until and not (note.exists() and note.read_text(encoding="utf-8")):
        time.sleep(0.01)
    reader = int(note.read_text(encoding="utf-8"))
    if unheard:
        parent.stdout.close()
    for number in signals:
        parent.send_signal(number)
        time.sleep(0.0005)
    told = None if unheard else parent.communicate(timeout=60)[0]
    parent.wait(timeout=60)
    left = _alive(reader)
    if left:
        os.kill(reader, signal.SIGKILL)  # so that a failure leaves no process behind
    assert not left and parent.returncode == 128 + signals[0], (signals, left, parent.returncode)
    assert _files(work) == ["inputs", "media"], (signals, _files(work))
    if unheard:
        return
    assert len(told.splitlines()) == 1, (signals, told)
    summary = _last_json(told)
    assert summary["ok"] is False and summary["error"] == "extract.py was stopped before it finished"


def test_timeout_kills_child(tmp_path, monkeypatch):
    from ucd.extract.run import run_all
    notes = tmp_path / "notes.txt"
    notes.write_text("fleet cost 48\n", encoding="utf-8")
    work = tmp_path / "work"
    children = []

    class Child(subprocess.Popen):
        def __init__(self, *args, **options) -> None:
            super().__init__(*args, **options)
            children.append(self)

    started = time.monotonic()
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "Popen", Child)
        run_all([notes], work, 0.01, child_argv=[sys.executable, "-c", "import time; time.sleep(5)"])
    assert time.monotonic() - started < 4  # the 5 s child was not waited for
    [child] = children
    ended = child.poll()
    child.kill()  # so that a failure leaves no process behind
    assert ended is not None  # it was killed, not left running
    [entry] = _inventory(work)
    assert entry["text_path"] is None and entry["images"] == []
    assert len(entry["warnings"]) == 1, entry
    assert "took longer than" in entry["warnings"][0] and "--timeout" in entry["warnings"][0], entry
    assert not (work / "inputs" / "in-1.txt").exists()
    # extract.py takes a --timeout above 0 and at most a day, which the child process can always be given; any other
    # value is a usage error with the JSON summary line, never a traceback from subprocess
    unused = tmp_path / "unused"
    for value in ("0", "nan", "inf", "86401", "3000000"):
        assert "--timeout" in _refused(notes, "--work", unused, "--timeout", value), value
    assert not unused.exists()
    run = _extract([notes], tmp_path / "longest", "--timeout", "86400")
    assert run.returncode == 0, run.stderr
    assert _last_json(run.stdout)["with_text"] == 1
    # the limit given is the one used, for every file and not only the first
    short = tmp_path / "short"
    assert _extract([notes, notes], short, "--timeout", "0.001").returncode == 0
    assert ["longer than 0.001 s" in "".join(entry["warnings"]) for entry in _inventory(short)] == [True, True]
    _check_text_outlives_the_pictures(tmp_path / "cut", monkeypatch)
    _check_page_pictures(tmp_path / "pages", monkeypatch)
    programs = tmp_path / "windows"
    programs.mkdir()
    _check_programs_are_never_taken_from_the_work_folder(programs, monkeypatch)
    _check_a_stopped_run_leaves_nothing(tmp_path / "stopped", signal.SIGTERM)
    _check_a_stopped_run_leaves_nothing(tmp_path / "twice", signal.SIGTERM, signal.SIGTERM)
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:  # a run started by one that ignores it ignores it too
        _check_a_stopped_run_leaves_nothing(tmp_path / "closed", signal.SIGHUP)
        _check_a_stopped_run_leaves_nothing(tmp_path / "unheard", signal.SIGHUP, unheard=True)


def test_never_writes_into_skill_folder(tmp_path, monkeypatch):
    from ucd.extract.run import run_all
    skill = tmp_path / "skill"
    shutil.copytree(SKILL, skill, ignore=shutil.ignore_patterns("__pycache__"))
    before = _files(skill)
    work = tmp_path / "work"
    run = _extract([FIXTURES / "case.pdf", FIXTURES / "deck.pptx"], work, script=skill / "scripts" / "extract.py")
    assert run.returncode == 0, run.stderr
    assert [(e["kind"], e["text_path"]) for e in _inventory(work)] == [
        ("pdf", "inputs/in-1.txt"), ("pptx", "inputs/in-2.txt")]
    assert _files(skill) == before
    assert not list(skill.rglob("__pycache__"))
    # nor beside the input, which may lie in a folder that cannot be written
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "case.txt").write_text("fleet cost 48", encoding="utf-8")
    inputs.chmod(0o555)
    try:
        run_all([inputs / "case.txt"], tmp_path / "second", 60)
    finally:
        inputs.chmod(0o755)
    assert [entry["warnings"] for entry in _inventory(tmp_path / "second")] == [[]]
    # an input is read before the text an earlier run left under its id is cleared, even when it is that text
    kept = tmp_path / "second" / "inputs" / "in-1.txt"
    run_all([kept], tmp_path / "second", 60)
    assert kept.read_text(encoding="utf-8") == "fleet cost 48"
    # a name that starts with a hyphen is never taken for an option of the child
    monkeypatch.chdir(inputs)
    Path("-case.txt").write_text("fleet cost 48", encoding="utf-8")
    run_all(["-case.txt"], Path("-work"), 60)
    assert [entry["warnings"] for entry in _inventory(inputs / "-work")] == [[]]


def test_vendored_pypdf_matches_lock_hash():
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    lines = []
    for path in VENDOR.rglob("*"):
        relative = path.relative_to(VENDOR)
        assert not path.is_symlink(), relative
        if path.is_file() and "__pycache__" not in relative.parts:
            lines.append("%s\t%s\n" % (relative.as_posix(), hashlib.sha256(path.read_bytes()).hexdigest()))
    assert len(lines) == lock["files"]
    assert (VENDOR / "LICENSE").is_file() and (VENDOR / "pypdf" / "__init__.py").is_file()
    assert hashlib.sha256("".join(sorted(lines)).encode("utf-8")).hexdigest() == lock["tree_sha256"]
