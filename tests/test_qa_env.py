"""qa_render.py renders a deck to one PNG per slide and a contact sheet with LibreOffice and pdftoppm, and says so in
its last stdout line; without soffice, or without pdftoppm, it exits 3 and writes no images; a PDF with more or fewer
pages than the deck has slides fails; a run past its timeout, or one stopped from outside, stops LibreOffice and every
process it started, and leaves nothing behind. check_env.py reports the Python, the packages, the bundled pypdf, the
optional tools and the output folder as one JSON line, and never imports or runs pip. Neither script writes into the
skill folder."""
import ast
import errno
import importlib.util
import json
import os
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "ultimate-consulting-deck"
QA_RENDER = SKILL / "scripts" / "qa_render.py"
CHECK_ENV = SKILL / "scripts" / "check_env.py"
VENDOR_LOCK = REPO / "tools" / "vendor.lock"
SLIDE_EMU = (12192000, 6858000)
DPI = 80
ENV_KEYS = {"python", "ok", "packages", "vendored_pypdf", "soffice", "pdftoppm", "output_dir", "skill_dir_writable"}
PACKAGES = {"pptx": "python-pptx", "PIL": "pillow", "xlsxwriter": "XlsxWriter", "lxml": "lxml"}
BLOCKED_RUN = (  # runs a script with the named modules missing, broken so that their import fails with an error of
    # another kind, or hollow as an uninstall that leaves the package's folder behind makes them
    "import runpy, sys, types\n"
    "how, names = sys.argv[1].split(':')\n"
    "names = names.split(',')\n"
    "class Broken:\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name in names:\n"
    "            raise AttributeError('half ' + chr(0x2013) + ' installed')\n"
    "if how == 'broken':\n"
    "    sys.meta_path.insert(0, Broken())\n"
    "else:\n"
    "    sys.modules.update({name: types.ModuleType(name) if how == 'hollow' else None for name in names})\n"
    "sys.argv = sys.argv[2:]\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
)
OLD_PYTHON_RUN = (  # runs check_env.py's main as on a Python older than the one it needs
    "import runpy, sys\n"
    "main = runpy.run_path(sys.argv[1])['main']\n"
    "assert main.__globals__['MIN_PYTHON'] == (3, 10)\n"
    "main.__globals__['MIN_PYTHON'] = (99, 1)\n"
    "sys.exit(main([]))\n"
)
INSTALLERS = ("pip", "ensurepip", "setuptools", "distutils", "_distutils_hack")
PROCESS_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile")
SPY_RUN = (  # runs a script while recording every import of an installer and every process it starts
    "import json, runpy, sys\n"
    "INSTALLERS = %r\n"
    "PROCESS_EVENTS = %r\n"
    "tried, started = [], []\n"
    "class Spy:\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name.split('.')[0] in INSTALLERS:\n"
    "            tried.append(name)\n"
    "        return None\n"
    "sys.meta_path.insert(0, Spy())\n"
    "sys.addaudithook(lambda event, args: started.append(event + ' ' + repr(args)) if event in PROCESS_EVENTS "
    "else None)\n"
    "sys.argv = sys.argv[1:]\n"
    "before = set(sys.modules)\n"
    "try:\n"
    "    runpy.run_path(sys.argv[0], run_name='__main__')\n"
    "finally:\n"
    "    loaded = sorted(name for name in set(sys.modules) - before if name.split('.')[0] in INSTALLERS)\n"
    "    print(json.dumps({'tried': tried, 'started': started, 'loaded': loaded}), file=sys.stderr)\n"
) % (INSTALLERS, PROCESS_EVENTS)
LAUNCHED_WORKER = (  # what soffice.bin is to the Linux launcher: a child that keeps writing into the profile for 20 s
    "import sys, time\n"
    "from pathlib import Path\n"
    "from urllib.parse import unquote, urlparse\n"
    "user = Path(unquote(urlparse(sys.argv[2].split('=', 1)[1]).path)) / 'user'\n"
    "end, k = time.monotonic() + 20, 0\n"
    "while time.monotonic() < end:\n"
    "    try:\n"
    "        user.mkdir(parents=True, exist_ok=True)\n"
    "        (user / ('f%d' % k)).write_bytes(b'x')\n"
    "    except OSError:\n"
    "        pass\n"
    "    k += 1\n"
    "    time.sleep(0.005)\n"
)


def _script(folder: Path, body: str, name: str = "soffice") -> str:
    """An executable shell script standing in for a tool; soffice gets the PDF's folder as $6 and the deck as $7."""
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / name
    script.write_text("#!/bin/sh\n%s\n" % body, encoding="utf-8")
    script.chmod(0o755)
    return str(script)


def _launcher(folder: Path, marker: str) -> str:
    """A stand-in for soffice as Linux installs it: a script that starts the worker, named by marker, with the
    -env:UserInstallation argument it was given, and waits for it."""
    return _script(folder, "%s -I -c %s %s \"$2\" &\nwait" % (
        shlex.quote(sys.executable), shlex.quote(LAUNCHED_WORKER), shlex.quote(marker)))


def _converter(folder: Path, count: int) -> str:
    """A stand-in for soffice that names its PDF after the file it is given, as soffice does. The PDF has count pages,
    page k plain grey of level 20 * k, with a white bottom right corner."""
    from PIL import Image
    size = tuple(round(side / 914400 * DPI) for side in SLIDE_EMU)
    pages = [Image.new("L", size, 20 * k) for k in range(1, count + 1)]
    for page in pages:
        page.paste(255, (size[0] * 3 // 4, size[1] * 3 // 4, *size))
    folder.mkdir(parents=True, exist_ok=True)
    pages[0].save(folder / "pages.pdf", save_all=True, append_images=pages[1:], resolution=DPI)
    return _script(folder, "mkdir -p \"$6\"\ncp %s \"$6/$(basename \"${7%%.*}\").pdf\""
                   % shlex.quote(str(folder / "pages.pdf")))


def _running() -> str:
    """The command line of every process there is."""
    ps = subprocess.run(["ps", "-A", "-ww", "-o", "command="], capture_output=True, text=True, timeout=60)
    assert ps.returncode == 0 and ps.stdout.strip()
    return ps.stdout


def _grey(image, across: float, down: float) -> int:
    """The grey level of the pixel at these shares of the image's width and height."""
    return image.convert("L").getpixel((int(image.width * across), int(image.height * down)))


def _fresh_skill(tmp_path: Path) -> Path:
    """A copy of the skill folder without __pycache__, so a run that writes into it shows in its listing."""
    skill = tmp_path / "skill"
    shutil.copytree(SKILL, skill, ignore=shutil.ignore_patterns("__pycache__"))
    return skill


def _listing(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def _soffice() -> str:
    """The real soffice, found as the tools find it; the test is skipped where LibreOffice is not installed."""
    from soffice import find_soffice
    found = find_soffice()
    if found is None:
        pytest.skip("no LibreOffice")
    return found


def _deck(path: Path, count: int) -> Path:
    """A 16:9 deck of count slides, each with its number in large type."""
    from pptx import Presentation
    from pptx.util import Emu, Inches, Pt
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(SLIDE_EMU[0]), Emu(SLIDE_EMU[1])
    for k in range(1, count + 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        frame = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(10), Inches(3)).text_frame
        frame.text = "Slide %d" % k
        frame.paragraphs[0].runs[0].font.size = Pt(80)
    prs.save(str(path))
    return path


def _qa_render(monkeypatch):
    """qa_render.py loaded in this process, so a test can replace its find_soffice or find_pdftoppm; the sys.path entry
    and the dont_write_bytecode flag it sets are put back after the test."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = importlib.util.spec_from_file_location("qa_render_under_test", QA_RENDER)
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    return module


def _last_json(text: str) -> dict:
    lines = text.splitlines()
    assert lines, "no stdout"
    return json.loads(lines[-1])


def _env_run(*args: str, env: dict | None = None, wrapper: str | None = None) -> subprocess.CompletedProcess:
    run_env = {key: value for key, value in os.environ.items() if key != "OUTPUT_DIR"}
    run_env.update(env or {})
    head = [sys.executable, "-I"] + (["-c", wrapper] if wrapper else [])
    return subprocess.run(head + list(args), cwd=REPO, env=run_env, capture_output=True, text=True, timeout=120)


def test_qa_render_produces_one_png_per_slide(tmp_path, monkeypatch, capsys):
    from PIL import Image
    if shutil.which("pdftoppm") is None:
        pytest.skip("no pdftoppm")
    # by default the images go to the deck's folder, which is a link's own folder and not that of the deck it points to
    qa = _qa_render(monkeypatch)
    assert qa.DEFAULT_TIMEOUT == 180 and qa.COLUMNS == 4
    monkeypatch.setattr(qa, "find_soffice", lambda: _converter(tmp_path / "stand-in", 11))
    folder = tmp_path / "case"
    kept = {"qa/s-01-annotated.png", "qa/s-curve.png", "qa/s-1.png", "qa/notes.txt"}  # not names a run gives its pages
    (folder / "qa" / "s-dir.png").mkdir(parents=True)
    for name in kept | {"qa/s-07.png", "qa/s-12.png", "qa/s-100.png"}:
        (folder / name).write_bytes(b"old")
    (folder / "harbour.DRAFT.pptx").symlink_to(_deck(tmp_path / "harbour.v2.pptx", 11))
    # a contact sheet that is there is replaced, never written into: one that cannot be written, then a link to a
    # picture of the user's own
    picture = tmp_path / "picture.png"
    picture.write_bytes(b"the user's own")
    (folder / "contact_sheet.png").write_bytes(b"old")
    (folder / "contact_sheet.png").chmod(0o444)
    assert qa.main([str(folder / "harbour.DRAFT.pptx")]) == 0, capsys.readouterr().err
    assert (folder / "contact_sheet.png").read_bytes()[:4] == b"\x89PNG"
    (folder / "contact_sheet.png").unlink()
    (folder / "contact_sheet.png").symlink_to(picture)
    capsys.readouterr()
    assert qa.main([str(folder / "harbour.DRAFT.pptx")]) == 0
    assert picture.read_bytes() == b"the user's own" and not (folder / "contact_sheet.png").is_symlink()
    summary = _last_json(capsys.readouterr().out)
    pages = [folder / "qa" / ("s-%02d.png" % k) for k in range(1, 12)]
    assert summary["images"] == [str(page) for page in pages] and summary["slides"] == summary["pages"] == 11
    assert summary["contact_sheet"] == str(folder / "contact_sheet.png")
    assert set(_listing(folder)) == {"harbour.DRAFT.pptx", "contact_sheet.png", "qa", "qa/s-dir.png", *kept,
                                     *("qa/" + page.name for page in pages)}
    # page k of the PDF is s-k and the k-th cell of the contact sheet, whole and large enough to read
    with Image.open(folder / "contact_sheet.png") as sheet:
        width, height = (sheet.width - 5 * qa.GAP) // 4, (sheet.height - 4 * qa.GAP) // 3
        assert width >= 400
        for k, page in enumerate(pages, start=1):
            left = qa.GAP + (k - 1) % 4 * (width + qa.GAP)
            top = qa.GAP + (k - 1) // 4 * (height + qa.GAP)
            with Image.open(page) as image:
                for shown in (image, sheet.crop((left, top, left + width, top + height))):
                    found = [_grey(shown, *spot) for spot in ((0.5, 0.5), (0.7, 0.9), (0.95, 0.95))]
                    assert all(abs(a - b) <= 6 for a, b in zip(found, (20 * k, 20 * k, 255))), (k, found)
    # with the real LibreOffice, from a temporary folder whose name holds a space and through a link with a long name
    _soffice()
    deck = tmp_path / ("a" * 249 + ".pptx")
    deck.symlink_to(_deck(tmp_path / "deck.pptx", 5))
    out = tmp_path / "render"
    stale = out / "qa" / "s-09.png"  # an earlier run's page, which this deck does not have
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"old")
    spaced = tmp_path / "tmp dir"
    spaced.mkdir()
    skill = _fresh_skill(tmp_path)
    before = _listing(skill)
    script = skill / "scripts" / "qa_render.py"
    run = subprocess.run([sys.executable, "-I", str(script), str(deck), "--out", str(out), "--timeout", "180"],
                         cwd=REPO, capture_output=True, text=True, timeout=300,
                         env={**os.environ, "TMPDIR": str(spaced)})
    summary = _last_json(run.stdout)
    assert run.returncode == 0, run.stderr
    assert list(spaced.iterdir()) == []
    helped = subprocess.run([sys.executable, "-I", str(script), "--help"], cwd=REPO, capture_output=True, text=True,
                            timeout=60)
    assert helped.returncode == 0 and helped.stdout.startswith("usage: qa_render.py"), helped.stdout
    assert _listing(skill) == before  # nothing, not even bytecode, is written into the skill folder
    assert summary["visual_check"] == "drawn, not yet looked at" and summary["ok"] is True, summary
    assert summary["slides"] == summary["pages"] == 5
    pages = sorted((out / "qa").iterdir())
    assert [p.name for p in pages] == ["s-%02d.png" % k for k in range(1, 6)]
    assert summary["images"] == [str(p) for p in pages] and summary["contact_sheet"] == str(out / "contact_sheet.png")
    width, height = round(SLIDE_EMU[0] / 914400 * DPI), round(SLIDE_EMU[1] / 914400 * DPI)
    for page in pages:
        with Image.open(page) as image:
            assert image.format == "PNG"
            assert abs(image.width - width) <= 2 and abs(image.height - height) <= 2, (page.name, image.size)
            low, high = image.convert("L").getextrema()
            assert high - low > 100, page.name  # the slide's text is drawn, not a blank page
    # the contact sheet lays the pages out in 4 columns, here 2 rows
    with Image.open(pages[0]) as first:
        cell = qa.thumbnail_size(first.size)
    with Image.open(out / "contact_sheet.png") as sheet:
        assert sheet.size == (4 * cell[0] + 5 * qa.GAP, 2 * cell[1] + 3 * qa.GAP)
        assert cell[0] < width


def test_qa_render_exit_3_without_soffice(tmp_path, monkeypatch, capsys):
    from soffice import KNOWN_PATHS
    deck = _deck(tmp_path / "deck.pptx", 2)
    qa = _qa_render(monkeypatch)
    assert qa.KNOWN_SOFFICE == KNOWN_PATHS
    # soffice is the first that can be run of the one on PATH, the one $SOFFICE names and the known install paths; a
    # path that names nothing, or that the system refuses to look at, is passed over
    on_path, named, known = (_script(tmp_path / name, ":") for name in ("bin", "own", "installed"))
    locked = Path(_script(tmp_path / "locked", ":")).parent
    locked.chmod(0o000)
    empty = tmp_path / "empty"
    empty.mkdir()
    with monkeypatch.context() as patched:
        for paths, own, install, expected in (
                (Path(on_path).parent, named, known, on_path), (empty, named, known, named),
                (empty, None, known, known), (empty, str(empty / "soffice"), known, known),
                (empty, str(empty), known, known), (empty, str(locked / "soffice"), known, known),
                (empty, None, str(empty / "soffice"), None)):
            patched.setenv("PATH", str(paths))
            patched.setenv("SOFFICE", own or "")
            patched.setattr(qa, "KNOWN_SOFFICE", (install,))
            if own != str(locked / "soffice") or not os.access(own, os.X_OK):  # root may look into any folder
                assert qa.find_soffice() == expected, (paths, own, install)
    locked.chmod(0o755)
    monkeypatch.setattr(qa, "find_soffice", lambda: None)
    out = tmp_path / "render"
    assert qa.main([str(deck), "--out", str(out)]) == 3
    summary = _last_json(capsys.readouterr().out)
    assert summary["visual_check"] == "skipped: no LibreOffice" and summary["ok"] is False
    assert summary["images"] == [] and summary["contact_sheet"] is None
    assert not out.exists()


def test_qa_render_exit_3_without_pdftoppm(tmp_path, monkeypatch, capsys):
    deck = _deck(tmp_path / "deck.pptx", 5)
    qa = _qa_render(monkeypatch)
    out = tmp_path / "render"
    # the PDF is made and its page count checked against the slides, with pdftoppm and without it
    for pages in (2, 5, 6):
        monkeypatch.setattr(qa, "find_soffice", lambda: _converter(tmp_path / ("p%d" % pages), pages))
        for pdftoppm in (None, _script(tmp_path / "tools", "exit 1", "pdftoppm")):
            if pages == 5 and pdftoppm:
                continue  # the count is right, so the pages would be drawn
            monkeypatch.setattr(qa, "find_pdftoppm", lambda: pdftoppm)
            code = qa.main([str(deck), "--out", str(out)])
            summary = _last_json(capsys.readouterr().out)
            assert summary["ok"] is False and summary["slides"] == 5, summary
            assert summary["images"] == [] and summary["contact_sheet"] is None
            assert not out.exists()
            if pages == 5:
                assert code == 3 and summary["pages"] == 5, summary
                assert summary["visual_check"] == "skipped: no pdftoppm"
                continue
            assert code == 1, summary
            assert summary["visual_check"] == "failed: the PDF has %d pages for the deck's 5 slides" % pages


def test_the_copy_that_is_drawn_shows_hidden_slides(tmp_path, monkeypatch):
    from pptx import Presentation
    qa = _qa_render(monkeypatch)
    deck, copy = _deck(tmp_path / "deck.pptx", 3), tmp_path / "copy.pptx"
    qa._copy_with_every_slide(deck, copy)
    assert copy.read_bytes() == deck.read_bytes()  # nothing is hidden, so nothing is written anew
    hiding = Presentation(str(deck))
    for slide, value in zip(hiding.slides, ("0", "1", "false")):
        slide._element.set("show", value)
    hiding.save(str(deck))
    before = deck.read_bytes()
    qa._copy_with_every_slide(deck, copy)
    assert [slide._element.get("show") for slide in Presentation(str(copy)).slides] == [None, "1", None]
    assert deck.read_bytes() == before


def test_qa_render_times_out_cleanly(tmp_path, monkeypatch, capsys):
    from soffice import find_soffice
    deck = _deck(tmp_path / "deck.pptx", 3)
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    qa = _qa_render(monkeypatch)
    out = tmp_path / "render"
    if find_soffice():
        assert qa.main([str(deck), "--out", str(out), "--timeout", "0.01"]) == 1
        captured = capsys.readouterr()
        summary = _last_json(captured.out)
        assert summary["ok"] is False and summary["visual_check"].startswith("failed: "), summary
        assert "timed out" in summary["visual_check"] and "Traceback" not in captured.err
        assert summary["images"] == [] and summary["contact_sheet"] is None
        assert not out.exists()
        assert list(scratch.iterdir()) == []  # the temporary profile and PDF folder are gone
        running = _running()
        assert str(scratch) not in running and str(scratch.resolve()) not in running  # no LibreOffice left running
    # soffice on Linux is a launcher whose child does the work: a timeout stops that child too, before the temporary
    # folder is removed, so nothing is left running or on disk and the summary is the only stdout line
    marker = "ucd-qa-worker-" + uuid.uuid4().hex
    launcher = _launcher(tmp_path / "launcher", marker)
    monkeypatch.setattr(qa, "find_soffice", lambda: launcher)
    assert qa.main([str(deck), "--out", str(out), "--timeout", "1"]) == 1
    captured = capsys.readouterr()
    assert len(captured.out.splitlines()) == 1, captured.out
    summary = json.loads(captured.out)
    assert summary["ok"] is False and "timed out" in summary["visual_check"], summary
    assert not out.exists()
    assert list(scratch.iterdir()) == []
    assert marker not in _running()  # the launcher's child was stopped with it
    # macOS answers a signal to a group whose processes have all ended but are not yet reaped with EPERM, not ESRCH;
    # here every signal that reaches the group is answered so: the summary still says the run timed out
    zombie_marker = "ucd-qa-worker-" + uuid.uuid4().hex
    zombie_launcher = _launcher(tmp_path / "zombie", zombie_marker)
    real_killpg = os.killpg
    sent = []

    def ended_killpg(group, sig):
        sent.append(sig)
        real_killpg(group, sig)  # ProcessLookupError once every process of the group is reaped
        raise PermissionError(errno.EPERM, os.strerror(errno.EPERM))

    with monkeypatch.context() as patched:
        patched.setattr(qa, "find_soffice", lambda: zombie_launcher)
        patched.setattr(os, "killpg", ended_killpg)
        code = qa.main([str(deck), "--out", str(out), "--timeout", "1"])
    captured = capsys.readouterr()
    assert len(captured.out.splitlines()) == 1, captured.out
    summary = json.loads(captured.out)
    assert code == 1 and summary["ok"] is False and "timed out" in summary["visual_check"], summary
    assert "Traceback" not in captured.err
    assert signal.SIGKILL in sent and 0 in sent, sent  # the group was stopped, then watched until it was gone
    assert not out.exists()
    assert list(scratch.iterdir()) == []
    assert zombie_marker not in _running()
    # every tool shares the one timeout, so one whose turn comes after it is never started
    with pytest.raises(qa._Failed, match="timed out"):
        qa._run([_script(tmp_path / "late", "touch %s" % shlex.quote(str(tmp_path / "started")))], "a tool",
                time.monotonic() - 1, 60)
    assert not (tmp_path / "started").exists()
    # Ctrl-C, and a signal that stops the run from outside, reach qa_render.py and not the tool's own process group:
    # the run stops the tool and its child, and removes the temporary folder, before it ends
    real_communicate = subprocess.Popen.communicate
    calls = []

    def interrupted(self, *args, **kwargs):
        calls.append(self)
        if len(calls) == 1:
            raise KeyboardInterrupt
        return real_communicate(self, *args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(subprocess.Popen, "communicate", interrupted)
        with pytest.raises(KeyboardInterrupt):
            qa.main([str(deck), "--out", str(out)])
    assert list(scratch.iterdir()) == [] and marker not in _running()
    env = {**os.environ, "PATH": "%s:%s" % (tmp_path / "launcher", os.environ["PATH"]), "TMPDIR": str(scratch)}
    for number in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(number) == signal.SIG_IGN:
            continue  # the test run was started to ignore it, as nohup does, and a run it starts ignores it too
        run = subprocess.Popen([sys.executable, "-I", str(QA_RENDER), str(deck), "--out", str(out)], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        end = time.monotonic() + 60
        while not list(scratch.glob("*/profile/user")) and time.monotonic() < end:
            time.sleep(0.05)
        assert marker in _running()  # the tool's child is at work
        run.send_signal(number)
        said = run.communicate(timeout=60)
        assert run.returncode == 128 + number and said == ("", ""), (number, run.returncode, said)
        assert marker not in _running(), number
        assert list(scratch.iterdir()) == [] and not out.exists(), number
    # a run started to ignore the signal that a closed terminal sends, as nohup starts it, goes on to its end
    begun, go = tmp_path / "begun", tmp_path / "go"
    _script(tmp_path / "slow", "touch %s\nwhile [ ! -e %s ]; do sleep 0.05; done\nexec %s \"$@\"" % tuple(
        shlex.quote(str(path)) for path in (begun, go, _converter(tmp_path / "three", 3))))
    run = subprocess.Popen(["/bin/sh", "-c", "trap '' HUP; exec \"$@\"", "sh", sys.executable, "-I", str(QA_RENDER),
                            str(deck), "--out", str(out)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**env, "PATH": "%s:%s" % (tmp_path / "slow", os.environ["PATH"])})
    end = time.monotonic() + 60
    while not begun.exists() and time.monotonic() < end:
        time.sleep(0.05)
    run.send_signal(signal.SIGHUP)
    go.touch()
    said = run.communicate(timeout=60)
    assert _last_json(said[0])["pages"] == 3 and run.returncode in (0, 3), said  # 3 where there is no pdftoppm
    _assert_failures_end_with_the_summary(qa, deck, tmp_path / "bad", monkeypatch, capsys)


def _assert_failures_end_with_the_summary(qa, deck: Path, work: Path, monkeypatch, capsys) -> None:
    """A usage or input error exits 2 and a failed run exits 1, each with the JSON summary as the only stdout line, and
    neither writes an image."""
    from pptx import Presentation
    good, dash = _converter(work / "good", 3), chr(0x2013)
    (work / "out" / "contact_sheet.png").mkdir(parents=True)
    old = work / "out" / "qa" / "s-01.png"
    old.parent.mkdir()
    old.write_bytes(b"old")
    (work / "notes.pptx").write_text("not a deck", encoding="utf-8")
    Presentation().save(str(work / "empty.pptx"))
    (work / "locked").mkdir()
    (work / "locked").chmod(0o555)
    new = work / "new"
    cases = [  # the arguments, the soffice there is, the exit code, and what the error says
        ([deck, "--timeout", "0"], good, 2, "--timeout"),
        ([deck, "--timeout", "-5"], good, 2, "--timeout"),
        ([deck, "--timeout", "nan"], good, 2, "--timeout"),
        ([deck, "--timeout", "inf"], good, 2, "--timeout"),
        ([deck, "--timeout", "abc"], good, 2, "--timeout"),  # argparse's own error, which also prints the usage
        ([work / "notes.pptx"], good, 2, "cannot open the deck"),
        ([work / "empty.pptx"], good, 2, "no slides"),
        ([work / ("gone %s.pptx" % dash)], good, 2, "gone -.pptx"),
        ([work / ("n" * 300 + ".pptx")], good, 2, "cannot look at"),
        ([deck, "--out", work / ("n" * 300)], good, 2, "cannot look at"),
        ([deck, "--out", deck], good, 2, "--out must be a folder"),
        ([deck, "--out", work / "out"], good, 1,  # a folder has the contact sheet's name
         "cannot write the images: %s: " % (work / "out" / "contact_sheet.png")),
        ([deck, "--out", new], _script(work / "one", "echo no space left >&2\nexit 1"), 1, "no space left"),
        ([deck, "--out", new], _script(work / "two", ":"), 1, "wrote no PDF"),
        ([deck, "--out", new], _script(work / "three", "mkdir -p \"$6\"\necho x > \"$6/deck.pdf\""), 1, "PDF"),
    ]
    if not os.access(work / "locked", os.W_OK):  # root may write anywhere
        cases.append(([deck, "--out", work / "locked"], good, 1, "cannot write the images"))
    for args, soffice, expected, said in cases:
        monkeypatch.setattr(qa, "find_soffice", lambda: soffice)
        code = qa.main([str(arg) for arg in args])
        captured = capsys.readouterr()
        assert code == expected and len(captured.out.splitlines()) == 1, (args, code, captured.out)
        summary = json.loads(captured.out)
        assert summary["ok"] is False and summary["visual_check"].startswith("failed: "), (args, summary)
        assert said in summary["error"] and summary["images"] == [], (args, summary)
        assert "Traceback" not in captured.err and dash not in captured.err
        assert dash not in summary["visual_check"] + summary["error"], (args, summary)
        assert captured.err.startswith("usage: qa_render.py") is ("abc" in args), captured.err
    # pdftoppm, which gets the start of the pages' names as $5, draws too few pages, or pages Pillow cannot read
    monkeypatch.setattr(qa, "find_soffice", lambda: good)
    for name, count, said in (("few", 2, "drew 2 pages for the deck's 3 slides"), ("bad", 3, "contact sheet")):
        pdftoppm = _script(work / name, "for k in %s; do echo x > \"$5-$k.png\"; done" % " ".join("123"[:count]))
        with monkeypatch.context() as patched:
            patched.setattr(qa, "find_pdftoppm", lambda: pdftoppm)
            assert qa.main([str(deck), "--out", str(new)]) == 1
        assert said in json.loads(capsys.readouterr().out)["error"], said
    # a python-pptx that does not import is not put down to the deck
    with monkeypatch.context() as patched:
        patched.setitem(sys.modules, "pptx", None)
        assert qa.main([str(deck)]) == 2
    summary = json.loads(capsys.readouterr().out)
    assert "pptx does not import" in summary["error"] and "check_env.py" in summary["error"], summary
    (work / "locked").chmod(0o755)
    assert old.read_bytes() == b"old" and _listing(work / "out") == ["contact_sheet.png", "qa", "qa/s-01.png"]
    assert not new.exists() and list((work / "locked").iterdir()) == []


def test_check_env_json_shape(tmp_path):
    from importlib.metadata import version

    from soffice import find_soffice
    skill = _fresh_skill(tmp_path)
    before = _listing(skill)
    script = str(skill / "scripts" / "check_env.py")
    run = _env_run(script)
    assert run.returncode == 0, run.stderr
    assert len(run.stdout.splitlines()) == 1, run.stdout
    found = _last_json(run.stdout)
    assert set(found) == ENV_KEYS
    assert found["python"] == platform.python_version() and found["ok"] is True
    assert run.stderr == ""  # nothing is wrong, so nothing is said
    versions = {name: version(dist) for name, dist in PACKAGES.items()}
    pypdf = json.loads(VENDOR_LOCK.read_text(encoding="utf-8"))["version"]
    assert found["packages"] == versions and found["vendored_pypdf"] == pypdf
    assert found["soffice"] == find_soffice() and found["pdftoppm"] == shutil.which("pdftoppm")
    assert found["output_dir"] is None and found["skill_dir_writable"] is os.access(skill, os.W_OK)
    out = tmp_path / "decks"
    skill.chmod(0o555)
    found = _last_json(_env_run(script, env={"OUTPUT_DIR": str(out)}).stdout)
    assert found["output_dir"] == str(out) and found["skill_dir_writable"] is os.access(skill, os.W_OK)
    skill.chmod(0o755)
    # a package whose working part cannot be imported, or a bundled pypdf that does not load, is reported with the
    # reason, never a crash and never a version. python-pptx needs lxml and Pillow, so it goes with either
    for how, unusable in (("hollow:pptx,xlsxwriter", ["pptx", "xlsxwriter"]), ("broken:lxml", ["pptx", "lxml"]),
                          ("missing:PIL.Image,lxml.etree", ["pptx", "PIL", "lxml"]),
                          ("missing:pypdf", []), ("broken:pypdf", [])):
        blocked = _env_run(how, script, wrapper=BLOCKED_RUN)
        assert blocked.returncode == 1, (how, blocked.stderr)
        found = _last_json(blocked.stdout)
        assert set(found) == ENV_KEYS and found["ok"] is False
        assert found["packages"] == {**versions, **dict.fromkeys(unusable)}, how
        assert found["vendored_pypdf"] == (pypdf if unusable else None), how
        said = blocked.stderr.splitlines()
        if unusable:
            assert [line.split(" (")[0] for line in said] == [
                "check_env.py: the package %s does not import" % name for name in unusable], said
            assert all("Error: " in line for line in said), said
            assert how != "broken:lxml" or "half - installed" in blocked.stderr, said  # the reason, with no dash
        else:
            assert said == ["check_env.py: the bundled pypdf in scripts/_vendor does not load"], said
    # so is a Python that is too old. On 3.7 to 3.9 a `str | None` annotation fails when its function is defined, so
    # check_env.py and qa_render.py, which it imports, leave their annotations unevaluated, and use no later syntax
    for path in (CHECK_ENV, QA_RENDER):
        future = [alias.name for node in ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 7)).body
                  if isinstance(node, ast.ImportFrom) and node.module == "__future__" for alias in node.names]
        assert "annotations" in future, path.name
    old = _env_run(script, wrapper=OLD_PYTHON_RUN)
    assert old.returncode == 1, old.stderr
    found = _last_json(old.stdout)
    assert set(found) == ENV_KEYS and found["ok"] is False
    assert None not in found["packages"].values() and found["vendored_pypdf"], found
    assert old.stderr.splitlines() == ["check_env.py: the skill needs Python 99.1 to 3.14, and this is Python %s"
                                       % platform.python_version()], old.stderr
    helped = _env_run(script, "--help")
    assert helped.returncode == 0 and helped.stdout.startswith("usage: check_env.py"), helped.stdout
    # a usage error exits 2, still with the JSON summary as the last stdout line
    bogus = _env_run(script, "--bogus")
    assert bogus.returncode == 2, bogus.stderr
    assert bogus.stderr.startswith("usage: check_env.py"), bogus.stderr
    failed = _last_json(bogus.stdout)
    assert failed["ok"] is False and "--bogus" in failed["error"], failed
    assert _listing(skill) == before  # nothing, not even bytecode, is written into the skill folder


def test_check_env_never_imports_pip():
    from repo_scan import imports_of
    assert not [name for name in imports_of(CHECK_ENV) if name.split(".")[0] in INSTALLERS]
    # where setuptools is installed, as on Python 3.10, Python itself loads _distutils_hack before any script runs
    for already in ("", "import sys, types\nsys.modules['_distutils_hack'] = types.ModuleType('_distutils_hack')\n"):
        run = _env_run(str(CHECK_ENV), wrapper=already + SPY_RUN)
        assert run.returncode == 0, run.stderr
        assert set(_last_json(run.stdout)) == ENV_KEYS
        spied = json.loads(run.stderr.splitlines()[-1])
        assert spied == {"tried": [], "started": [], "loaded": []}, spied
