"""Vendor pypdf into the skill: pick a release, download its pure wheel, check it, unpack it, write the lock.

usage: python3 -I -B tools/vendor_pypdf.py --today YYYY-MM-DD --download-dir DIR --dry-run
       python3 -I -B tools/vendor_pypdf.py --today YYYY-MM-DD --download-dir DIR --expect-url URL --expect-sha256 HEX

The dry run needs a new or empty DIR outside the repo. It reads https://pypi.org/pypi/pypdf/json once, saves it
as DIR/pypdf.json, and picks the newest final release whose py3-none-any wheel is not yanked, was uploaded at
least MIN_AGE_DAYS before --today (UTC dates), and lists a Requires-Python that admits 3.10. It prints that
release, its upload date, the wheel's file name, size, sha256, Requires-Python and full URL, and the exact command
for the real run (with an absolute cd). It downloads nothing else. --today may not be later than the system date.

The real run takes the same DIR, which must hold only pypdf.json, and reads that file instead of fetching the
JSON again. It refuses unless the pick's URL and sha256 are the approved --expect-url and --expect-sha256.
Then it downloads the one wheel, checks its size and sha256, and reads its METADATA. It refuses unless
the name and version are the pick's, Requires-Python is listed and admits 3.10, the licence is BSD-3-Clause, the
only required dependency is typing_extensions, and the wheel holds no compiled file (only .py, .pyi and py.typed
under pypdf/, none with binary magic). It refuses unsafe, duplicate or colliding member names, symbolic links,
and members outside pypdf/ and its own dist-info.

It writes pypdf/ and the dist-info licence, unchanged, into skills/ultimate-consulting-deck/scripts/_vendor/
(the licence as _vendor/LICENSE). It builds them in a staging folder beside _vendor, hashes them there, creates
tools/vendor.lock (JSON, never overwriting one), then renames the staging folder to _vendor in one step. scripts/
and tools/ must exist, _vendor must be absent or empty, and no folder from the repo down to _vendor or tools/ may
be a symbolic link. A failure removes the staging folder and the lock it created, so it leaves nothing behind, and
the wheel is saved into DIR only after it is in place, so a retry can use the same DIR.

The lock's tree hash is the sha256 of the UTF-8 lines "<path relative to _vendor, / separated>\\t<file sha256>\\n",
sorted by path, for every file under _vendor outside __pycache__ folders. Exit 0 on success, 1 on a refusal,
2 on a usage error. Stdlib only; macOS or Linux (the time limit uses SIGALRM); starts no process; follows no
redirect.
"""
import sys

sys.dont_write_bytecode = True  # importing make_lock must not write tools/__pycache__

import argparse  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import http.client  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import tempfile  # noqa: E402
import unicodedata  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402
import zipfile  # noqa: E402
import zlib  # noqa: E402
from email.parser import HeaderParser  # noqa: E402
from pathlib import Path, PurePosixPath  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_lock import requires_python_admits  # noqa: E402

META_URL = "https://pypi.org/pypi/pypdf/json"
META_FILE = "pypdf.json"
FILES_HOST = "files.pythonhosted.org"
MIN_AGE_DAYS = 14
TARGET = (3, 10)
LICENCE = "BSD-3-Clause"
ALLOWED_DEPENDENCIES = frozenset({"typing-extensions"})
MAX_META_BYTES = 32 * 1024 * 1024
MAX_WHEEL_BYTES = 16 * 1024 * 1024
MAX_UNPACKED_BYTES = 64 * 1024 * 1024
FETCH_DEADLINE_SECONDS = 300
CHUNK = 64 * 1024
VERSION = r"[0-9]+(?:\.[0-9]+)*"
WHEEL_NAME = re.compile(rf"pypdf-({VERSION})-py3-none-any\.whl")
DIST_INFO = re.compile(rf"pypdf-({VERSION})\.dist-info/.+")
TEXT_MEMBER = re.compile(r"pypdf/(?:[^/]+/)*(?:[^/]+\.pyi?|py\.typed)")
COMPILED_NAME = re.compile(r"\.(?:so|dylib|dll|pyd|pyc|pyo|exe|node|a|lib|o)(?:\.|$)", re.I)
BINARY_MAGIC = (b"\x7fELF", b"MZ", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe",
                b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\x00asm")
EXTRA_ONLY = re.compile(r"\s*extra\s*==\s*([\"'])[A-Za-z0-9._-]+\1\s*")
SELF_IMPORT = re.compile(r"^[ \t]*(?:from[ \t]+pypdf[ \t.]|import[ \t]+pypdf\b)", re.M)
SHA256 = re.compile(r"[0-9a-f]{64}")
REPO = Path(__file__).resolve().parents[1]
VENDOR = REPO / "skills" / "ultimate-consulting-deck" / "scripts" / "_vendor"
LOCK = REPO / "tools" / "vendor.lock"
TREE_RULE = ("sha256 of the UTF-8 lines '<path relative to _vendor, / separated>\\t<file sha256>\\n', "
             "sorted by path, for every file under _vendor outside __pycache__ folders")
UNZIP_ERRORS = (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError)


class Refused(Exception):
    """A check failed; the message says which and why."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        raise Refused(f"{req.full_url} answered {code} with a redirect to {newurl}; redirects are not followed")


def _out_of_time(signum, frame) -> None:  # noqa: ANN001
    raise Refused(f"a download took more than {FETCH_DEADLINE_SECONDS} seconds")


def _fetch(url: str, limit: int) -> bytes:
    """GET url without following redirects; refuse a body over limit bytes or a fetch over the time limit."""
    previous = signal.signal(signal.SIGALRM, _out_of_time)
    signal.alarm(FETCH_DEADLINE_SECONDS)  # covers connect, headers and body, however slowly they drip
    try:
        body = bytearray()
        with urllib.request.build_opener(_NoRedirect).open(url, timeout=60) as response:
            while chunk := response.read(CHUNK):
                body += chunk
                if len(body) > limit:
                    raise Refused(f"{url} is larger than {limit} bytes")
        return bytes(body)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _version_key(version: str) -> tuple:
    return tuple(int(part) for part in version.split("."))


def _upload_date(entry: dict) -> dt.date:
    stamp = dt.datetime.fromisoformat(entry["upload_time_iso_8601"].replace("Z", "+00:00"))
    return (stamp.astimezone(dt.timezone.utc) if stamp.tzinfo else stamp).date()


def _admits(requires_python: object) -> bool:
    """A listed Requires-Python that admits 3.10; a missing or empty one does not count."""
    return isinstance(requires_python, str) and bool(requires_python.strip()) and requires_python_admits(
        requires_python, TARGET)


def _candidate(version: str, entry: object, newest_allowed: dt.date) -> bool:
    """Whether one file entry of the JSON is an eligible py3-none-any wheel of this version."""
    if not isinstance(entry, dict) or entry.get("packagetype") != "bdist_wheel" or entry.get("yanked"):
        return False
    name = entry.get("filename")
    match = WHEEL_NAME.fullmatch(name) if isinstance(name, str) else None
    if match is None or match.group(1) != version:
        return False
    try:  # an entry whose date or Requires-Python cannot be read is not eligible
        if not isinstance(entry.get("upload_time_iso_8601"), str) or _upload_date(entry) > newest_allowed:
            return False
        return _admits(entry.get("requires_python"))
    except ValueError:
        return False


def _check_url(url: object, filename: str) -> None:
    clean = isinstance(url, str) and not any(c.isspace() or not c.isprintable() or c in "?#" for c in url)
    parts = urllib.parse.urlsplit(url) if clean else None  # no query or fragment can survive `clean`
    if not (parts and urllib.parse.urlunsplit(parts) == url and parts.scheme == "https"
            and parts.netloc == FILES_HOST and "%" not in parts.path and ".." not in parts.path.split("/")
            and parts.path.rsplit("/", 1)[-1] == filename):
        raise Refused(f"the wheel's URL {url!r} is not https://{FILES_HOST}/.../{filename}")


def pick_wheel(meta: object, today: dt.date) -> dict:
    """The newest final release whose py3-none-any wheel is eligible (_candidate); refuse an odd JSON shape."""
    releases = meta.get("releases") if isinstance(meta, dict) else None
    if not isinstance(releases, dict) or not releases:
        raise Refused("the PyPI JSON has no releases table; the API may have changed")
    newest_allowed = today - dt.timedelta(days=MIN_AGE_DAYS)
    picks = []
    for version, files in releases.items():
        if isinstance(version, str) and re.fullmatch(VERSION, version) and isinstance(files, list):
            picks += [(_version_key(version), version, e) for e in files if _candidate(version, e, newest_allowed)]
    if not picks:
        raise Refused(f"no final pypdf release has a py3-none-any wheel uploaded on or before {newest_allowed} "
                      "whose Requires-Python admits 3.10")
    _, version, entry = max(picks, key=lambda pick: pick[0])
    _check_url(entry.get("url"), entry["filename"])
    digests, size = entry.get("digests"), entry.get("size")
    sha256 = digests.get("sha256") if isinstance(digests, dict) else None
    if not (isinstance(sha256, str) and SHA256.fullmatch(sha256) and isinstance(size, int) and size > 0):
        raise Refused(f"the JSON entry for {entry['filename']} has no usable sha256 or size")
    return {"version": version, "filename": entry["filename"], "size": size, "url": entry["url"],
            "sha256": sha256, "uploaded": _upload_date(entry).isoformat(),
            "requires_python": entry["requires_python"]}


def _required_dependencies(metadata) -> set:  # noqa: ANN001
    """Requires-Dist names whose marker is not exactly one extra == "name" clause; refuse a direct URL."""
    names = set()
    for requirement in metadata.get_all("Requires-Dist") or []:
        spec, _, marker = requirement.partition(";")
        if marker and EXTRA_ONLY.fullmatch(marker):
            continue
        name = re.match(r"\s*([A-Za-z0-9._-]+)", spec)
        if name is None or "@" in spec:
            raise Refused(f"cannot accept the Requires-Dist line {requirement!r}")
        names.add(re.sub(r"[-_.]+", "-", name.group(1)).lower())
    return names


def _check_name(name: str, version: str, seen: dict) -> None:
    """Refuse an unsafe, odd or colliding member name; seen maps folded names to names."""
    path = PurePosixPath(name)
    if (name.startswith("/") or "\\" in name or "//" in name or ".." in path.parts or "." in name.split("/")
            or any(unicodedata.category(c).startswith("C") for c in name) or "__pycache__" in path.parts):
        raise Refused(f"the wheel holds an unsafe member name: {name!r}")
    dist_info = DIST_INFO.fullmatch(name)
    if not (name.startswith("pypdf/") or (dist_info and dist_info.group(1) == version)):
        raise Refused(f"the wheel holds a member outside pypdf/ and pypdf-{version}.dist-info/: {name!r}")
    folded = unicodedata.normalize("NFC", name).casefold().rstrip("/")
    if folded in seen:
        raise Refused(f"the wheel holds {name!r} and {seen[folded]!r}, which name the same file on macOS")
    seen[folded] = name


def _check_members(wheel: zipfile.ZipFile, version: str) -> int:
    """Refuse unsafe members and compiled files; return the number of compiled files found (always 0)."""
    seen, total, files = {}, 0, []
    for info in wheel.infolist():
        _check_name(info.filename, version, seen)
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise Refused(f"the wheel holds a symbolic link: {info.filename!r}")
        if COMPILED_NAME.search(info.filename):
            raise Refused(f"the wheel holds a compiled file: {info.filename!r}")
        if not info.is_dir():
            files.append(info.filename.casefold())
        total += info.file_size
    if total > MAX_UNPACKED_BYTES:
        raise Refused(f"the wheel unpacks to {total} bytes, more than {MAX_UNPACKED_BYTES}")
    folders = {f.rsplit("/", 1)[0] for f in files if "/" in f}
    clash = sorted(set(files) & {"/".join(d.split("/")[:i]) for d in folders for i in range(1, d.count("/") + 2)})
    if clash:
        raise Refused(f"the wheel holds {clash[0]!r} both as a file and as a folder")
    for name in wheel.namelist():
        if name.startswith("pypdf/") and not name.endswith("/"):
            if not TEXT_MEMBER.fullmatch(name) or wheel.read(name)[:4].startswith(BINARY_MAGIC):
                raise Refused(f"the wheel holds a file that is not Python source under pypdf/: {name!r}")
    return 0


def _dist_info_members(wheel: zipfile.ZipFile, version: str, pattern: str) -> list[str]:
    prefix = re.escape(f"pypdf-{version}.dist-info/")
    return [m for m in wheel.namelist() if re.fullmatch(prefix + pattern, m)]


def _dist_info(wheel: zipfile.ZipFile, version: str, name: str):  # noqa: ANN201
    found = _dist_info_members(wheel, version, re.escape(name))
    if len(found) != 1:
        raise Refused(f"the wheel holds {len(found)} pypdf-{version}.dist-info/{name} files, not 1")
    return HeaderParser().parsestr(wheel.read(found[0]).decode("utf-8"))


def check_wheel(data: bytes, pick: dict) -> tuple[zipfile.ZipFile, dict]:
    """Open the wheel after checking its size, sha256, members, METADATA and WHEEL; return it and the facts."""
    got = hashlib.sha256(data).hexdigest()
    if len(data) != pick["size"] or got != pick["sha256"]:
        raise Refused(f"the wheel is {len(data)} bytes with sha256 {got}, but PyPI lists "
                      f"{pick['size']} bytes with sha256 {pick['sha256']}")
    version = pick["version"]
    wheel = zipfile.ZipFile(io.BytesIO(data))
    compiled = _check_members(wheel, version)
    metadata, wheel_info = _dist_info(wheel, version, "METADATA"), _dist_info(wheel, version, "WHEEL")
    if (metadata.get("Name") or "").lower() != "pypdf" or metadata.get("Version") != version:
        raise Refused(f"METADATA names {metadata.get('Name')!r} {metadata.get('Version')!r}, not pypdf {version}")
    requires_python = metadata.get("Requires-Python")
    if not _admits(requires_python):
        raise Refused(f"Requires-Python {requires_python!r} is missing or does not admit 3.10")
    licence = metadata.get("License-Expression") or metadata.get("License")
    if licence != LICENCE:
        raise Refused(f"the licence is {licence!r}, not {LICENCE}")
    dependencies = _required_dependencies(metadata)
    if not dependencies <= ALLOWED_DEPENDENCIES:
        raise Refused(f"the required dependencies are {sorted(dependencies)}, more than typing_extensions")
    if wheel_info.get("Root-Is-Purelib", "").strip().lower() != "true" or wheel_info.get_all("Tag") != [
            "py3-none-any"]:
        raise Refused("the WHEEL file does not say a pure py3-none-any wheel")
    facts = {"requires_python": requires_python, "licence": licence,
             "required_dependencies": sorted(dependencies), "compiled_files": compiled}
    return wheel, facts


def _targets(wheel: zipfile.ZipFile, version: str) -> dict[str, bytes]:
    """Every file to write, relative to _vendor, read (and CRC-checked) before anything is written."""
    licences = _dist_info_members(wheel, version, r"(?:licenses/)?LICEN[CS]E(?:\.txt|\.md)?")
    if len(licences) != 1:
        raise Refused(f"the wheel holds {len(licences)} licence files in its dist-info, not 1")
    members = [m for m in wheel.namelist() if m.startswith("pypdf/") and not m.endswith("/")]
    targets = {m: wheel.read(m) for m in members}
    targets["LICENSE"] = wheel.read(licences[0])
    return targets


def tree_hash(vendor: Path) -> str:
    """The lock's tree hash (TREE_RULE); refuse a symbolic link anywhere under vendor."""
    lines = []
    for path in vendor.rglob("*"):
        relative = path.relative_to(vendor)
        if path.is_symlink():
            raise Refused(f"{path} is a symbolic link; the tree hash covers real files only")
        if path.is_file() and "__pycache__" not in relative.parts:
            lines.append(f"{relative.as_posix()}\t{hashlib.sha256(path.read_bytes()).hexdigest()}\n")
    return hashlib.sha256("".join(sorted(lines)).encode("utf-8")).hexdigest()


def _check_destinations() -> None:
    """Refuse a symbolic link from the repo down to _vendor or tools/, a non-empty _vendor, or an existing lock."""
    for target in (VENDOR, LOCK.parent):
        here = REPO
        for part in target.relative_to(REPO).parts:
            here = here / part
            if here.is_symlink():
                raise Refused(f"{here} is a symbolic link; refusing to write through it")
    for folder in (VENDOR.parent, LOCK.parent):
        if not folder.is_dir():
            raise Refused(f"{folder} is not a folder in the repo")
    if VENDOR.exists() and (not VENDOR.is_dir() or any(VENDOR.iterdir())):
        raise Refused(f"{VENDOR} is not empty; remove it first to vendor again")
    if LOCK.exists() or LOCK.is_symlink():
        raise Refused(f"{LOCK} already exists; remove it first to vendor again")


def _create_exclusive(path: Path, text: str) -> None:
    """Write a new file; refuse (FileExistsError) if one is there, and remove it again if the write fails."""
    handle = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644), "w", encoding="utf-8")
    try:
        with handle:
            handle.write(text)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def install(wheel: zipfile.ZipFile, pick: dict, facts: dict) -> dict:
    """Build _vendor in a staging folder, create the lock, rename the folder into place; return the lock."""
    targets = _targets(wheel, pick["version"])
    staging, lock_made = Path(tempfile.mkdtemp(prefix=".vendor-staging-", dir=VENDOR.parent)), False
    try:
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(staging, 0o777 & ~mask)  # mkdtemp's 0700 would otherwise become _vendor's mode
        for relative, data in sorted(targets.items()):
            (staging / relative).parent.mkdir(parents=True, exist_ok=True)
            (staging / relative).write_bytes(data)
        lock = {"project": "pypdf", "version": pick["version"], "wheel": pick["filename"],
                "source": pick["url"], "uploaded": pick["uploaded"], "wheel_sha256": pick["sha256"], **facts,
                "files": len(targets), "tree_sha256": tree_hash(staging), "tree_rule": TREE_RULE}
        _create_exclusive(LOCK, json.dumps(lock, indent=2) + "\n")
        lock_made = True
        os.rename(staging, VENDOR)  # one step; fails if _vendor gained content meanwhile
    except BaseException:
        if lock_made:
            LOCK.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return lock


def _vendor(pick: dict, download_dir: Path) -> None:
    _check_destinations()
    data = _fetch(pick["url"], MAX_WHEEL_BYTES)
    wheel, facts = check_wheel(data, pick)
    sources = [wheel.read(m).decode("utf-8", "replace") for m in wheel.namelist() if m.startswith("pypdf/")
               and m.endswith(".py")]
    _check_destinations()
    lock = install(wheel, pick, facts)
    (download_dir / pick["filename"]).write_bytes(data)
    print(f"size and sha256 match PyPI: {len(data)} bytes, {pick['sha256']}")
    print(f"Requires-Python {facts['requires_python']!r}; licence {facts['licence']}; "
          f"required dependencies {facts['required_dependencies']}; compiled files {facts['compiled_files']}")
    print(f"wrote {lock['files']} files under {VENDOR} and {LOCK}; tree sha256 {lock['tree_sha256']}")
    print(f"absolute self-imports (import pypdf / from pypdf) in the vendored .py files: "
          f"{sum(len(SELF_IMPORT.findall(text)) for text in sources)}")


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Vendor pypdf's pure wheel into the skill.")
    parser.add_argument("--today", required=True, type=dt.date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--download-dir", required=True, type=Path, help="a folder outside the repo")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="read the PyPI JSON, pick, print; nothing else")
    mode.add_argument("--expect-url", help="the wheel URL that was approved")
    parser.add_argument("--expect-sha256", help="the wheel sha256 that was approved (with --expect-url)")
    return parser.parse_args(argv)


def _is_repo(folder: Path) -> bool:
    """Whether folder or an existing folder above it is the repo, by identity (a case-insensitive disk)."""
    repo = os.stat(REPO)
    for here in (folder, *folder.parents):
        if here.exists():
            found = os.stat(here)
            if (found.st_dev, found.st_ino) == (repo.st_dev, repo.st_ino):
                return True
    return False


def _usage_problem(args: argparse.Namespace) -> str | None:
    if args.today > dt.date.today():
        return f"--today {args.today} is later than the system date; it would weaken the {MIN_AGE_DAYS}-day rule"
    if bool(args.expect_url) != bool(args.expect_sha256) or (args.expect_sha256 and not SHA256.fullmatch(
            args.expect_sha256)):
        return "the real run needs --expect-url URL and --expect-sha256 HEX (64 lower-case hex digits) together"
    try:
        if os.path.lexists(args.download_dir) and not args.download_dir.exists():
            return f"{args.download_dir} is a broken or looping symbolic link"
        folder = args.download_dir.resolve()
        if _is_repo(folder):
            return f"{args.download_dir} is inside the repo; give a folder outside it"
        if folder.exists() and not folder.is_dir():
            return f"{args.download_dir} is not a folder"
        held = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
    except (OSError, RuntimeError) as exc:
        return f"cannot use {args.download_dir}: {exc}"
    if args.dry_run and held:
        return f"{args.download_dir} is not empty; the dry run needs a new or empty folder"
    if not args.dry_run and held != [META_FILE]:
        return f"{args.download_dir} must hold only the dry run's {META_FILE}; run the dry run into it first"
    return None


def _report_pick(pick: dict, source: str, meta_size: int, today: dt.date) -> None:
    print(f"read {source} ({meta_size} bytes)")
    print(f"picked pypdf {pick['version']}, wheel uploaded {pick['uploaded']} "
          f"(newest at least {MIN_AGE_DAYS} days before {today}), Requires-Python {pick['requires_python']!r}")
    print(f"wheel {pick['filename']}, {pick['size']} bytes, sha256 {pick['sha256']}")
    print(f"from {pick['url']}")


def main(argv: list[str]) -> int:
    args = _parse(argv)
    problem = _usage_problem(args)
    if problem:
        print(f"vendor_pypdf: {problem}", file=sys.stderr)
        return 2
    saved = args.download_dir / META_FILE
    try:
        if args.dry_run:
            args.download_dir.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(_fetch(META_URL, MAX_META_BYTES))
        meta_bytes = saved.read_bytes()
        pick = pick_wheel(json.loads(meta_bytes), args.today)
        _report_pick(pick, META_URL if args.dry_run else str(saved), len(meta_bytes), args.today)
        if args.dry_run:
            print("dry run: nothing else downloaded. The real run, after approval:")
            print(f"cd {shlex.quote(str(REPO))} && python3 -I -B tools/vendor_pypdf.py --today {args.today} "
                  f"--download-dir {shlex.quote(str(args.download_dir.resolve()))} "
                  f"--expect-url {shlex.quote(pick['url'])} --expect-sha256 {pick['sha256']}")
            return 0
        if (args.expect_url, args.expect_sha256) != (pick["url"], pick["sha256"]):
            raise Refused(f"the pick {pick['url']} {pick['sha256']} is not the approved "
                          f"{args.expect_url} {args.expect_sha256}")
        _vendor(pick, args.download_dir)
    except (Refused, OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException,
            *UNZIP_ERRORS) as exc:
        print(f"vendor_pypdf: refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
