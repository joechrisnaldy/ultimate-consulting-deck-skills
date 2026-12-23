"""Repo-wide rules: Python 3.10, no dashes, colours by role, no network, subprocess allowlist."""
import ast
import io
import os
import re
import shutil
import subprocess
import sys
import tokenize
from pathlib import Path

NETWORK_MODULES = ("socket", "urllib.request", "http", "ssl", "ftplib", "smtplib")
SUBPROCESS_ALLOWLIST = (
    "skills/ultimate-consulting-deck/scripts/qa_render.py",
    "skills/ultimate-consulting-deck/scripts/check_env.py",
    "skills/ultimate-consulting-deck/scripts/ucd/extract/run.py",
)
HEX_COLOUR = re.compile(r"(?<![0-9A-Za-z])#?[0-9A-Fa-f]{6}(?![0-9A-Za-z])")
HEX_INT = re.compile(r"0[xX][0-9A-Fa-f]{6}")
DASHES = ("\u2013".encode("utf-8"), "\u2014".encode("utf-8"))
# In files other than .py, a dash also arrives written as an HTML entity or a JSON escape. Each
# pattern is built from parts so this file does not hold it; .py files may name a dash as an escape.
DASH_SPELLINGS = re.compile("|".join((
    "&" + "[nm]dash;",
    "&#" + "821[12];",
    "&#[xX]" + "0*201[34];",
    re.escape(chr(92)) + "u201[34]",
)), re.IGNORECASE)
NEWER_THAN_3_10 = {  # stdlib names added after Python 3.10 that a port is likely to reach for
    "datetime": ("UTC",),
    "typing": ("Self", "LiteralString", "Never", "assert_never", "assert_type", "reveal_type", "Required",
               "NotRequired", "dataclass_transform", "TypeVarTuple", "Unpack", "override", "TypeAliasType",
               "ReadOnly", "TypeIs", "get_overloads", "clear_overloads"),
    "enum": ("StrEnum", "ReprEnum", "EnumCheck", "FlagBoundary", "verify", "member", "nonmember",
             "global_enum", "show_flag_values"),
    "itertools": ("batched",),
    "contextlib": ("chdir",),
    "hashlib": ("file_digest",),
    "operator": ("call",),
    "asyncio": ("TaskGroup", "Runner", "Barrier", "timeout", "timeout_at"),
    "math": ("cbrt", "exp2", "sumprod"),
}
BANNED_QUALIFIED = frozenset(f"{m}.{n}" for m, names in NEWER_THAN_3_10.items() for n in names)
BANNED_MODULES = ("tomllib",)
BANNED_NAMES = frozenset({"ExceptionGroup", "BaseExceptionGroup"})
BANNED_ATTRS = frozenset({"add_note"})
COMPILE_ALL = (
    "import sys\n"
    "if sys.version_info[:2] != (3, 10):\n"
    "    print('not Python 3.10:', sys.version)\n"
    "    sys.exit(3)\n"
    "bad = 0\n"
    "for p in sys.argv[1:]:\n"
    "    try:\n"
    "        compile(open(p, 'rb').read(), p, 'exec', dont_inherit=True)\n"
    "    except SyntaxError as e:\n"
    "        bad += 1\n"
    "        print(p, e.lineno, e.msg)\n"
    "sys.exit(1 if bad else 0)\n"
)


def _scan():
    import repo_scan
    return repo_scan


def _shipped() -> list[Path]:
    files = _scan().shipped_python()
    assert files, "no shipped Python file was scanned"
    return files


def _rel(path: Path) -> str:
    return path.relative_to(_scan().REPO).as_posix()


def _python_310() -> str:
    if sys.version_info[:2] == (3, 10):
        return sys.executable
    candidates = (os.environ.get("UCD_PY310"), shutil.which("python3.10"))
    found = next((c for c in candidates if c and Path(c).is_file()), None)
    assert found, "no Python 3.10 interpreter found; set UCD_PY310 to one"
    return found


def _newer_than_3_10(path: Path) -> list[str]:
    """Stdlib names Python 3.10 lacks, also through a module alias."""
    names = _scan().used_names(path)
    hits = sorted(n for n in names if n in BANNED_QUALIFIED or n.split(".")[0] in BANNED_MODULES)
    for node in ast.walk(_scan().parse(path)):
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            hits.append(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in BANNED_ATTRS:
            hits.append("." + node.attr)
    return [f"{_rel(path)}: {h}" for h in hits]


def _literal_arg(node: ast.Call) -> bool:
    values = list(node.args) + [k.value for k in node.keywords]
    return any(isinstance(v, ast.Constant) for v in values)


def _is_rgbcolor_call(node: ast.AST, aliases: dict) -> bool:
    """A call to RGBColor or one of its methods, also under an import alias."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    target = _scan().resolve(func, aliases) or (func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", ""))
    parts = target.split(".")
    owner = func.value if isinstance(func, ast.Attribute) else None
    return parts[-1] == "RGBColor" or "RGBColor" in parts[:-1] or (isinstance(owner, ast.Name) and owner.id == "RGBColor")


def _hex_findings(path: Path) -> list[int]:
    """Lines with a hex colour string, an RGBColor built from literals, or a 6-digit hex int."""
    lines = []
    tree = _scan().parse(path)
    aliases = _scan().module_aliases(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and HEX_COLOUR.search(node.value):
            lines.append(node.lineno)
        elif _is_rgbcolor_call(node, aliases) and _literal_arg(node):
            lines.append(node.lineno)
    tokens = tokenize.tokenize(io.BytesIO(path.read_bytes()).readline)
    lines += [t.start[0] for t in tokens if t.type == tokenize.NUMBER and HEX_INT.fullmatch(t.string)]
    return lines


def test_shipped_python_parses_as_3_10():
    files = _shipped()
    for path in files:
        ast.parse(path.read_bytes(), filename=str(path), feature_version=(3, 10))
    run = subprocess.run([_python_310(), "-I", "-c", COMPILE_ALL, *map(str, files)],
                         capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout + run.stderr
    assert [hit for path in files for hit in _newer_than_3_10(path)] == []


def test_no_en_or_em_dash_in_repo():
    files = _scan().repo_text_files()
    assert files, "no repo text file was scanned"
    offenders = [_rel(p) for p in files if any(d in p.read_bytes() for d in DASHES)]
    offenders += [_rel(p) for p in files if p.suffix != ".py"
                  and DASH_SPELLINGS.search(p.read_bytes().decode("utf-8", "replace"))]
    assert offenders == []


def test_no_hex_colour_outside_theme_files():
    offenders = [f"{_rel(path)}:{line}" for path in _shipped() for line in _hex_findings(path)]
    assert offenders == []


def test_no_network_imports_in_shipped_code():
    offenders = []
    for path in _shipped():
        bad = {n for n in _scan().imports_of(path)
               if any(n == m or n.startswith(m + ".") for m in NETWORK_MODULES)}
        offenders += [f"{_rel(path)}: {name}" for name in sorted(bad)]
    assert offenders == []


def test_subprocess_only_in_allowlist():
    files = _shipped()
    offenders = [_rel(p) for p in files if _rel(p) not in SUBPROCESS_ALLOWLIST and _scan().calls_subprocess(p)]
    assert offenders == []


def test_repo_text_files_skips_ignored_pyc():
    scan = _scan()
    probe = scan.REPO / "tests" / "__pycache__" / "scan_probe.pyc"
    untracked = scan.REPO / "tests" / "scan_probe_untracked.txt"
    probe.parent.mkdir(exist_ok=True)
    try:
        probe.write_bytes("\u2013".encode("utf-8"))
        untracked.write_text("probe\n", encoding="utf-8")
        files = scan.repo_text_files()
        assert files, "no repo text file was scanned"
        assert probe not in files
        assert untracked in files
    finally:
        probe.unlink(missing_ok=True)
        untracked.unlink(missing_ok=True)
