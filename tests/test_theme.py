"""Theme roles: the jc theme loads, resolves text colours by contrast, and passes theme_check."""
import dataclasses
import json
import re
import subprocess
import sys
from pathlib import Path
from types import MappingProxyType

import pytest

ROLE_NAMES = (
    "structure highlight secondary ghost link caution negative accent extra "
    "wash_good wash_caution wash_bad wash_worst text inverse panel rule light muted good bad"
).split()
REPO = Path(__file__).resolve().parent.parent
JC_JSON = REPO / "skills" / "ultimate-consulting-deck" / "assets" / "themes" / "jc.json"
BAD_COLOURS = ("#0D2B4", "#ABC", "navy", 123, None, "#0D2B431", "0D2B43", "#GGGGGG", "#0d2b4g")
CONTRAST_ROWS = (
    ("inverse", "structure", 7.0), ("structure", "highlight", 4.5), ("inverse", "secondary", 4.5),
    ("structure", "ghost", 7.0), ("text", "wash_good", 7.0), ("text", "wash_caution", 7.0),
    ("text", "wash_bad", 7.0), ("text", "wash_worst", 7.0), ("structure", "caution", 4.5),
    ("text", "page", 7.0), ("structure", "page", 7.0), ("secondary", "page", 4.5), ("bad", "page", 4.5),
    ("muted", "page", 4.0), ("text", "inverse", 7.0), ("text", "panel", 7.0), ("structure", "panel", 7.0),
    ("structure", "wash_good", 4.5), ("structure", "wash_caution", 4.5), ("structure", "wash_bad", 4.5),
    ("structure", "wash_worst", 4.5),
)
PAGE = "#FFFFFF"  # no theme can change it


@pytest.fixture
def theme_mod():
    def load():
        from ucd.draw import theme
        return theme
    return load


@pytest.fixture
def check_mod():
    def load():
        import theme_check
        return theme_check
    return load


def _jc_dict():
    return json.loads(JC_JSON.read_text(encoding="utf-8"))


def _with_role(role, value):
    data = _jc_dict()
    data["roles"][role] = value
    return data


def _greys():
    return ["#%02X%02X%02X" % (v, v, v) for v in range(256)]


def _shift(hex_colour, channel, step):
    rgb = [int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)]
    rgb[channel] = min(255, max(0, rgb[channel] + step))
    return "#%02X%02X%02X" % tuple(rgb)


def _straddle(measure, candidates, floor):
    """The candidates measuring closest below and closest at-or-above floor, so the probes pin it."""
    scored = [(measure(c), c) for c in candidates]
    below = max((s for s in scored if s[0] < floor), default=None)
    above = min((s for s in scored if s[0] >= floor), default=None)
    assert below and above, "no candidates on both sides of %s" % floor
    return below[1], above[1]


def _one_channel_moves(centre):
    return sorted({_shift(centre, channel, step) for channel in (0, 1, 2) for step in range(-255, 256) if step})


def _bad_contents():
    """Theme file contents that load_theme must refuse and check_theme must report."""
    no_bad = _jc_dict()
    del no_bad["roles"]["bad"]
    no_font, no_name = _jc_dict(), _jc_dict()
    del no_font["font"], no_name["name"]
    return {
        "missing_role": no_bad,
        "unknown_role": _with_role("hightlight", "#1AB3E7"),
        "roles_not_object": dict(_jc_dict(), roles=[]),
        "no_roles": {"name": "no_roles", "font": "Arial"},
        "top_level_array": [],
        "no_font": no_font,
        "null_font": dict(_jc_dict(), font=None),
        "empty_font": dict(_jc_dict(), font=" "),
        "number_font": dict(_jc_dict(), font=5),
        "no_name": no_name,
        "null_name": dict(_jc_dict(), name=None),
        "path_name": dict(_jc_dict(), name="../x"),
    }


def test_jc_theme_has_every_role(theme_mod):
    theme = theme_mod()
    jc = theme.load_theme("jc")
    assert tuple(theme.ROLES) == tuple(ROLE_NAMES)
    assert set(jc.roles) == set(ROLE_NAMES)
    assert (jc.name, jc.font) == ("jc", "Arial")


@pytest.mark.parametrize("path", sorted(path for path in JC_JSON.parent.iterdir() if path.name != ".DS_Store"),
                         ids=lambda path: path.name)
def test_every_theme_passes_theme_check(theme_mod, check_mod, path):
    theme_mod().load_theme(path.stem)
    assert path.suffix == ".json" and check_mod().check_theme(json.loads(path.read_text(encoding="utf-8"))) == []


def test_theme_check_runs_on_a_file(tmp_path):
    def run(*paths):
        done = subprocess.run([sys.executable, "-I", str(REPO / "tools" / "theme_check.py"), *map(str, paths)],
                              cwd=tmp_path, capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout.splitlines(), done.stderr

    pale, broken, copied = tmp_path / "pale.json", tmp_path / "broken.json", tmp_path / "copied.json"
    pale.write_text(json.dumps(dict(_with_role("structure", "#7F7F7F"), name="pale")), encoding="utf-8")
    broken.write_text("{", encoding="utf-8")
    assert run(JC_JSON) == (0, ["%s: ok" % JC_JSON], "")
    code, told, _ = run(JC_JSON, pale)
    assert code == 1 and told[0].endswith("jc.json: ok")
    assert "pale.json: structure on highlight contrast" in "".join(told)
    copied.write_text(JC_JSON.read_text(encoding="utf-8"), encoding="utf-8")
    assert run(copied)[:2] == (1, ["%s: name is 'jc' but the file is copied.json" % copied])
    code, told, errors = run(broken)
    assert code == 1 and "broken.json: cannot be read" in told[0] and "Traceback" not in errors
    assert run()[0] == 2


def test_text_on_highlight_is_structure(theme_mod):
    assert theme_mod().load_theme("jc").text_on("highlight") == "structure"


def test_text_on_structure_is_inverse(theme_mod):
    assert theme_mod().load_theme("jc").text_on("structure") == "inverse"


def test_unknown_role_raises_theme_error(theme_mod):
    theme = theme_mod()
    jc = theme.load_theme("jc")
    for role in ("not_a_role", ["structure"], None):
        with pytest.raises(theme.ThemeError):
            jc.rgb(role)


def test_check_theme_flags_low_contrast(check_mod):
    data = _jc_dict()
    data["roles"]["highlight"] = "#22A3DF"
    data["roles"]["structure"] = "#7F7F7F"
    problems = check_mod().check_theme(data)
    assert any("structure on highlight" in p for p in problems)


def test_check_theme_flags_text_that_cannot_be_seen(check_mod):
    """Text on the white page and on a panel, and every pair of colours that a component says it uses."""
    check = check_mod().check_theme
    for role, colour, told in (("text", "#FFFFFF", "text on page"), ("muted", "#E8E8E8", "muted on page"),
                               ("structure", "#FFFFFF", "structure on page"), ("panel", "#000000", "text on panel")):
        assert any(told in problem for problem in check(_with_role(role, colour))), told
    from ucd.components import REGISTRY
    checked = {frozenset(pair[:2]) for pair in check_mod().CONTRAST_FLOORS}
    used = {frozenset(pair) for kind in REGISTRY for pair in kind.text_on_fill}
    assert len(used) > 9 and used <= checked, used - checked


def test_check_theme_flags_malformed_colour(check_mod):
    check = check_mod().check_theme
    missed = [bad for bad in BAD_COLOURS
              if not any("accent" in p and "#RRGGBB" in p for p in check(_with_role("accent", bad)))]
    missed += [role for role in ROLE_NAMES
               if not any(p.startswith(role + " is ") and "#RRGGBB" in p for p in check(_with_role(role, "navy")))]
    lower = _jc_dict()
    lower["roles"] = {role: value.lower() for role, value in lower["roles"].items()}
    assert missed == []
    assert check(lower) == []


def test_load_theme_rejects_malformed_colour(theme_mod, tmp_path):
    theme = theme_mod()
    missed = []
    for bad in BAD_COLOURS:
        (tmp_path / "broken.json").write_text(json.dumps(_with_role("accent", bad)), encoding="utf-8")
        try:
            theme.load_theme("broken", themes_dir=tmp_path)
            missed.append(bad)
        except theme.ThemeError as error:
            if "accent" not in str(error):
                missed.append(bad)
    assert missed == []


def test_load_theme_rejects_bad_theme_files(theme_mod, tmp_path):
    theme = theme_mod()
    themes = tmp_path / "themes"
    (themes / "sub").mkdir(parents=True)
    (themes / "a").mkdir()

    def write(path, data):
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    for stem, data in _bad_contents().items():
        named = isinstance(data, dict) and data.get("name") == "jc"
        write(themes / (stem + ".json"), dict(data, name=stem) if named else data)
    write(themes / "not_json.json", "{")
    write(themes / "deep.json", "[" * 100000)
    write(themes / "copied.json", _jc_dict())
    rejected_files = list(_bad_contents()) + ["not_json", "deep", "copied", "no_such_theme"]
    # every bad name below has a valid theme where it would resolve, so only the name rule refuses it
    for stem in ("Upper", "_draft", "", "a/b"):
        write(themes / (stem + ".json"), dict(_jc_dict(), name=stem))
    write(tmp_path / "outside.json", _jc_dict())
    bad_names = ["Upper", "_draft", "", "a/b", "../outside", "sub/../../outside", "jc\n", 5, None]
    write(themes / "georgia.json", dict(_jc_dict(), name="georgia", font="Georgia"))
    good = theme.load_theme("georgia", themes_dir=themes)
    assert (good.name, good.font) == ("georgia", "Georgia")
    accepted, wrong_reason = [], []
    for name in rejected_files + bad_names:
        try:
            theme.load_theme(name, themes_dir=themes)
            accepted.append(name)
        except theme.ThemeError as error:
            if name in bad_names and "theme name must be" not in str(error):
                wrong_reason.append(name)
    assert accepted == []
    assert wrong_reason == []


def test_check_theme_and_load_theme_agree(check_mod):
    check = check_mod().check_theme
    passed = [stem for stem, data in _bad_contents().items() if not check(data)]
    assert passed == []
    assert check(dict(_jc_dict(), roles=MappingProxyType(_jc_dict()["roles"]))) == []


def test_theme_roles_are_read_only(theme_mod):
    theme = theme_mod()
    jc = theme.load_theme("jc")
    source = dict(jc.roles)
    built = theme.Theme(name="probe", roles=source, font="Arial")
    for t in (jc, built):
        with pytest.raises(TypeError):
            t.roles["structure"] = "#FFFFFF"
        for field, value in (("roles", {}), ("font", "x"), ("name", "x")):
            with pytest.raises(dataclasses.FrozenInstanceError):
                setattr(t, field, value)
    source["structure"] = "#FFFFFF"
    assert (jc.hex("structure"), built.hex("structure")) == ("#0D2B43", "#0D2B43")


def test_rgb_returns_the_role_colour(theme_mod):
    from pptx.dml.color import RGBColor
    colour = theme_mod().load_theme("jc").rgb("highlight")
    assert isinstance(colour, RGBColor)
    assert str(colour) == "1AB3E7"


def test_text_on_switches_at_4_5(theme_mod):
    theme = theme_mod()
    jc = theme.load_theme("jc")
    just_above = theme.Theme(name="probe", roles=dict(jc.roles, panel="#767676"), font="Arial")
    just_below = theme.Theme(name="probe", roles=dict(jc.roles, panel="#777777"), font="Arial")
    assert just_above.text_on("panel") == "inverse"
    assert just_below.text_on("panel") == "structure"


def test_check_theme_flags_unknown_role(check_mod):
    check = check_mod().check_theme
    assert any("hightlight" in p for p in check(_with_role("hightlight", "#1AB3E7")))
    missed = []
    for role in ROLE_NAMES:
        data = _jc_dict()
        del data["roles"][role]
        if not any(p.startswith("theme is missing roles") and role in p.split(": ")[1].split(", ")
                   for p in check(data)):
            missed.append(role)
    assert missed == []
    for data in ({"name": "x", "font": "Arial"}, dict(_jc_dict(), roles=[]), [], None):
        assert any("roles" in p for p in check(data)), data


def _shown_values(problems):
    return [float(m.group(1)) for p in problems for m in [re.search(r"(?:contrast|dE) ([0-9.]+)", p)] if m]


def test_check_theme_pins_each_contrast_floor(theme_mod, check_mod, monkeypatch):
    contrast, check = theme_mod().contrast, check_mod().check_theme
    jc = _jc_dict()["roles"]
    wrong = []
    for fg, bg, floor in CONTRAST_ROWS:
        moved, kept = (fg, PAGE) if bg == "page" else (bg, jc[fg])
        candidates = _greys() + _one_channel_moves(jc[moved])
        below, above = _straddle(lambda g: contrast(kept, g), candidates, floor)
        prefix = "%s on %s contrast" % (fg, bg)
        if not any(p.startswith(prefix) for p in check(_with_role(moved, below))):
            wrong.append((prefix, "not flagged at", below))
        if any(p.startswith(prefix) for p in check(_with_role(moved, above))):
            wrong.append((prefix, "flagged at", above))
    assert wrong == []
    tc = check_mod()
    monkeypatch.setattr(tc, "contrast", lambda a, b: 4.4999)
    shown = _shown_values(tc.check_theme(_jc_dict()))
    assert shown and all(v < 4.5 for v in shown), shown


def test_check_theme_pins_highlight_distance(check_mod):
    tc = check_mod()
    highlight = _jc_dict()["roles"]["highlight"]
    near, far = _straddle(lambda c: tc.de2000(highlight, c), _one_channel_moves(highlight), 20.0)
    wrong = []
    for other in ("good", "bad", "caution"):
        def flagged(value):
            return any(p.startswith("highlight is only dE") and "from %s," % other in p
                       for p in tc.check_theme(_with_role(other, value)))
        if not flagged(near) or flagged(far):
            wrong.append(other)
    assert wrong == []


def test_colour_metrics_match_reference_values(theme_mod, check_mod):
    """Reference values, one pair per branch."""
    contrast, de2000 = theme_mod().contrast, check_mod().de2000
    contrasts = {("#FFFFFF", "#000000"): 21.0, ("#767676", "#FFFFFF"): 4.542224,
                 ("#FFFFFF", "#608060"): 4.417395, ("#000000", "#050505"): 1.030353}
    distances = {("#000000", "#FFFFFF"): 100.000001, ("#1AB3E7", "#00B050"): 44.922777,
                 ("#FEE5E4", "#FAD3D3"): 5.500145, ("#0B1828", "#051C2C"): 3.629707,
                 ("#361EFE", "#2222F6"): 1.606504, ("#BF2998", "#E63C63"): 19.331532,
                 ("#F6D3E1", "#FAD3D3"): 5.439735, ("#050505", "#000000"): 0.789358}
    wrong = [(pair, contrast(*pair)) for pair, want in contrasts.items()
             if contrast(*pair) != pytest.approx(want, abs=1e-6)]
    wrong += [(pair, de2000(*pair)) for pair, want in distances.items()
              if de2000(*pair) != pytest.approx(want, abs=1e-6)]
    assert wrong == []
