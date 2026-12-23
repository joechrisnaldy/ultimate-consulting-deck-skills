"""Write a hash-locked requirements file from a pins file and saved PyPI JSON metadata.

usage: python3 -I tools/make_lock.py <pins.json> <meta_dir> <out> <YYYY-MM-DD today>

<pins.json> maps each PyPI name to an exact version. <meta_dir> holds <name>.json,
saved from https://pypi.org/pypi/<name>/json. A pin is refused when it is younger than
MIN_AGE_DAYS on <today>, yanked, has no wheels, has a Requires-Python that excludes a
target Python, or has neither a py3-none-any wheel nor macOS wheels for every target
on this Mac's architecture. Every wheel's sha256 goes into <out>, so the file also
installs on other platforms. Reads local files only; never touches the network.
"""
import argparse
import datetime as dt
import json
import platform
import re
import sys
from pathlib import Path

MIN_AGE_DAYS = 14
TARGETS = ((3, 10), (3, 13))
SPEC_RE = re.compile(r"^(~=|===|==|!=|<=|>=|<|>)\s*([0-9][0-9.]*)(\.\*)?$")


def _version(text: str) -> tuple:
    return tuple(int(part) for part in text.split("."))


def _clause_admits(clause: str, target: tuple) -> bool:
    match = SPEC_RE.match(clause.strip())
    if not match:
        raise ValueError(f"unsupported Requires-Python clause: {clause!r}")
    op, raw, wildcard = match.groups()
    want = _version(raw)
    if wildcard and op not in ("==", "!="):
        raise ValueError(f"wildcard needs == or !=: {clause!r}")
    if wildcard:
        head = target[: len(want)]
        return head == want if op == "==" else head != want
    have = target + (0,) * max(0, len(want) - len(target))
    want = want + (0,) * max(0, len(have) - len(want))
    if op == "~=":
        return have >= want and have[: len(want) - 1] == want[:-1]
    return {"==": have == want, "===": have == want, "!=": have != want, "<=": have <= want,
            ">=": have >= want, "<": have < want, ">": have > want}[op]


def requires_python_admits(spec: str | None, target: tuple) -> bool:
    """True when a Requires-Python string admits the Python version `target`."""
    if not spec:
        return True
    return all(_clause_admits(clause, target) for clause in spec.split(",") if clause.strip())


def _wheel_tags(filename: str) -> tuple[set, set, set]:
    parts = filename[: -len(".whl")].split("-")
    return set(parts[-3].split(".")), set(parts[-2].split(".")), set(parts[-1].split("."))


def is_pure(filename: str) -> bool:
    py, abi, plat = _wheel_tags(filename)
    return "py3" in py and "none" in abi and "any" in plat


def fits_mac(filename: str, target: tuple, arch: str) -> bool:
    """True when a wheel installs on CPython `target` under macOS on `arch`."""
    py, abi, plat = _wheel_tags(filename)
    if not any(p.startswith("macosx_") and (p.endswith("_" + arch) or p.endswith("_universal2")) for p in plat):
        return False
    tag = f"cp{target[0]}{target[1]}"
    if tag in py and tag in abi:
        return True
    floors = [p for p in py if re.fullmatch(r"cp3\d+", p)]
    if "abi3" in abi and any(int(p[3:]) <= target[1] for p in floors):
        return True
    return "none" in abi and "py3" in py


def _uploaded(file: dict) -> dt.date:
    return dt.date.fromisoformat(file["upload_time"][:10])


def _release_problems(name: str, version: str, files: list, today: dt.date) -> list:
    pin = f"{name}=={version}"
    age = (today - min(_uploaded(f) for f in files)).days
    problems = [f"{pin}: only {age} days old"] if age < MIN_AGE_DAYS else []
    problems += [f"{pin}: yanked"] if any(f.get("yanked") for f in files) else []
    locked = [f for f in files if f["packagetype"] == "bdist_wheel" and (today - _uploaded(f)).days >= MIN_AGE_DAYS]
    specs = sorted({f.get("requires_python") or "" for f in locked})
    return problems + [f"{pin}: Requires-Python {spec!r} excludes {t[0]}.{t[1]}"
                       for spec in specs for t in TARGETS if not requires_python_admits(spec, t)]


def check_pin(name: str, version: str, meta: dict, today: dt.date, arch: str) -> tuple[list, list, dict, list]:
    """Return (problems, report lines, largest candidate size per target, wheels to lock) for one pin.

    Only wheels at least MIN_AGE_DAYS old are locked, so a wheel added late to an old
    release is left out. A target's candidates are its macOS wheels when any exist,
    since an installer prefers them, and otherwise the py3-none-any wheel.
    """
    files = meta["releases"].get(version) or []
    if not files:
        return [f"{name}=={version}: no files on PyPI"], [], {}, []
    problems = _release_problems(name, version, files, today)
    wheels = [f for f in files if f["packagetype"] == "bdist_wheel" and (today - _uploaded(f)).days >= MIN_AGE_DAYS]
    young = [f["filename"] for f in files if f["packagetype"] == "bdist_wheel" and f not in wheels]
    pure = [w for w in wheels if is_pure(w["filename"])]
    candidates = {t: [w for w in wheels if fits_mac(w["filename"], t, arch)] or pure for t in TARGETS}
    if not all(candidates.values()):
        problems.append(f"{name}=={version}: no py3-none-any wheel and no macOS {arch} wheel for every target")
    lines = [f"{name}=={version} ({(today - min(_uploaded(f) for f in files)).days} d)"]
    lines += [f"    {t[0]}.{t[1]}: {w['filename']}  {w['size']:,} bytes" for t in TARGETS for w in candidates[t]]
    lines += [f"    left out, younger than {MIN_AGE_DAYS} d: {n}" for n in young]
    largest = {t: max((w["size"] for w in candidates[t]), default=0) for t in TARGETS}
    return problems, lines, largest, wheels


def lock_entry(name: str, version: str, wheels: list) -> str:
    hashes = sorted({w["digests"]["sha256"] for w in wheels})
    return f"{name}=={version} \\\n" + " \\\n".join(f"    --hash=sha256:{h}" for h in hashes)


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a hash-locked requirements file from pins and saved PyPI metadata.")
    parser.add_argument("pins", type=Path)
    parser.add_argument("meta_dir", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("today", type=dt.date.fromisoformat)
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        print(f"make_lock: input error: {error}", file=sys.stderr)
        return 2


def run(args: argparse.Namespace) -> int:
    pins = json.loads(args.pins.read_text(encoding="utf-8"))
    if not isinstance(pins, dict) or not pins or not all(isinstance(k, str) and isinstance(v, str) for k, v in pins.items()):
        raise ValueError(f"{args.pins} must map at least one package name to a version string")
    arch = platform.machine()
    problems, entries, totals = [], [], {t: 0 for t in TARGETS}
    for name, version in pins.items():
        meta = json.loads((args.meta_dir / f"{name}.json").read_text(encoding="utf-8"))
        pin_problems, lines, largest, wheels = check_pin(name, version, meta, args.today, arch)
        problems += pin_problems
        totals = {t: totals[t] + largest.get(t, 0) for t in TARGETS}
        print("\n".join(lines))
        if not pin_problems:
            entries.append(lock_entry(name, version, wheels))
    print("download per venv, at most: " + ", ".join(f"Python {t[0]}.{t[1]} {totals[t]:,} bytes" for t in TARGETS))
    if problems:
        print("REFUSED:\n" + "\n".join(problems), file=sys.stderr)
        return 1
    header = (f"# Exact pins from {args.pins.name} with every wheel's sha256, generated {args.today} "
              "from PyPI metadata by tools/make_lock.py.\n"
              "# Install: <python> -I -m pip install --require-hashes --only-binary=:all: -r <this file>\n")
    args.out.write_text(header + "\n".join(entries) + "\n", encoding="utf-8")
    print(f"WROTE {args.out} ({len(entries)} pins)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
