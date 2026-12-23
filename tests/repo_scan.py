"""File and import scans shared by the repo-wide rule tests (tests only; never shipped)."""
import ast
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "ultimate-consulting-deck"
SCRIPTS = SKILL / "scripts"
SKIPPED_DIRS = ("skills/ultimate-consulting-deck/scripts/_vendor/", "licenses/")
SKIPPED_FILES = frozenset({
    "skills/ultimate-consulting-deck/assets/fonts/LICENSE",
    "skills/ultimate-consulting-deck/assets/icons/LICENSE",
})
BINARY_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".pdf", ".pptx", ".xlsx", ".ttf", ".gz", ".zip"})
DYNAMIC_IMPORTERS = frozenset({"__import__", "import_module"})
PROCESS_MODULES = frozenset({"subprocess", "pty", "multiprocessing"})
OS_PROCESS_ATTRS = frozenset({"system", "popen", "fork", "forkpty", "startfile"})
OS_PROCESS_PREFIXES = ("spawn", "exec", "posix_spawn")
ANY_OWNER_PROCESS_ATTRS = frozenset({
    "ProcessPoolExecutor", "create_subprocess_exec", "create_subprocess_shell", "subprocess_exec", "subprocess_shell",
})


def shipped_python() -> list[Path]:
    """Every .py file under the skill's scripts folder, except scripts/_vendor/."""
    if not SCRIPTS.is_dir():
        return []
    return sorted(p for p in SCRIPTS.rglob("*.py") if p.relative_to(SCRIPTS).parts[0] != "_vendor")


def repo_text_files() -> list[Path]:
    """Tracked and untracked, not ignored, text files of the repo, minus licences and binaries."""
    listing = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"],
        cwd=REPO, capture_output=True, check=True, timeout=60,
    ).stdout.decode("utf-8")
    keep = []
    for rel in sorted(set(filter(None, listing.split("\0")))):
        path = REPO / rel
        if not path.is_file() or rel in SKIPPED_FILES or rel.startswith(SKIPPED_DIRS):
            continue
        if path.suffix.lower() not in BINARY_SUFFIXES:
            keep.append(path)
    return keep


def parse(path: Path) -> ast.Module:
    """Parse a source file from bytes, so a UTF-8 BOM or an encoding line is honoured."""
    return ast.parse(Path(path).read_bytes(), filename=str(path))


def _package_of(path: Path) -> list[str]:
    try:
        rel = path.resolve().relative_to(SCRIPTS)
    except ValueError:
        return []
    return list(rel.parent.parts)


def _resolve_from(node: ast.ImportFrom, package: list[str]) -> str:
    if not node.level:
        return node.module or ""
    if not package or node.level > len(package) + 1:
        return "." * node.level + (node.module or "")
    base = package[: len(package) - node.level + 1]
    return ".".join(base + ([node.module] if node.module else []))


def _dynamic_import(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Call) or not node.args:
        return None
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    first = node.args[0]
    if name in DYNAMIC_IMPORTERS and isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def imports_of(path: Path) -> set[str]:
    """Dotted names a file imports. `from a import b` gives both `a` and `a.b`.

    Relative imports inside the skill's scripts folder resolve to absolute names, and
    `__import__("x")` or `importlib.import_module("x")` with a literal name count as importing x.
    """
    package = _package_of(Path(path))
    names = set()
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = _resolve_from(node, package)
            names.add(module)
            names.update(f"{module}.{alias.name}" if module else alias.name for alias in node.names)
        elif dynamic := _dynamic_import(node):
            names.add(dynamic)
    return names


def module_aliases(tree: ast.Module, package: list[str] | None = None) -> dict[str, str]:
    """Local name -> dotted name it is bound to by an import. `os` is always known as os."""
    aliases = {"os": "os"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                aliases[local] = alias.name if alias.asname else local
        elif isinstance(node, ast.ImportFrom):
            module = _resolve_from(node, package or [])
            for alias in node.names:
                aliases[alias.asname or alias.name] = f"{module}.{alias.name}" if module else alias.name
    return aliases


def resolve(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """Dotted name of a Name or Attribute chain whose root is an imported name, else None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name) or node.id not in aliases:
        return None
    return ".".join([aliases[node.id]] + parts[::-1])


def used_names(path: Path) -> set[str]:
    """imports_of(path) plus the dotted name of every attribute chain rooted at an import,
    so `import datetime as dt; dt.UTC` gives `datetime.UTC`.
    """
    tree = parse(path)
    aliases = module_aliases(tree, _package_of(Path(path)))
    chains = {resolve(n, aliases) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    return imports_of(path) | {c for c in chains if c}


def _starts_process(name: str) -> bool:
    parts = name.split(".")
    if parts[0] in PROCESS_MODULES or parts[-1] in ANY_OWNER_PROCESS_ATTRS:
        return True
    return parts[0] == "os" and len(parts) > 1 and (
        parts[1] in OS_PROCESS_ATTRS or parts[1].startswith(OS_PROCESS_PREFIXES))


def calls_subprocess(path: Path) -> bool:
    """True when a file can start a process: subprocess, pty or multiprocessing; a process pool;
    an os process function, also through an alias or a stored reference; or an asyncio
    subprocess call on any object.
    """
    if any(_starts_process(name) for name in used_names(path)):
        return True
    return any(isinstance(n, ast.Attribute) and n.attr in ANY_OWNER_PROCESS_ATTRS for n in ast.walk(parse(path)))
