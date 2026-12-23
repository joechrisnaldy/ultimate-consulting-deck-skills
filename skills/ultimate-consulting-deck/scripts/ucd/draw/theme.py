"""Theme roles: every colour in the skill is looked up by role name, never by hex."""
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pptx.dml.color import RGBColor

ROLES: tuple[str, ...] = (
    "structure", "highlight", "secondary", "ghost", "link", "caution", "negative", "accent",
    "extra", "wash_good", "wash_caution", "wash_bad", "wash_worst", "text", "inverse",
    "panel", "rule", "light", "muted", "good", "bad",
)

TEXT_CONTRAST_FLOOR = 4.5
_HEX_COLOUR = re.compile(r"#[0-9A-Fa-f]{6}")
_THEME_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
_THEMES_DIR = Path(__file__).resolve().parents[3] / "assets" / "themes"


class ThemeError(ValueError):
    """A theme name or file is invalid, a role is missing, unknown or not #RRGGBB, or a lookup names no role."""


def is_hex_colour(value: object) -> bool:
    """True only for a string of the form #RRGGBB."""
    return isinstance(value, str) and _HEX_COLOUR.fullmatch(value) is not None


def role_problems(roles: Mapping) -> list[str]:
    """Missing roles, unknown roles and values that are not #RRGGBB; empty when the roles are usable."""
    problems = []
    missing = [r for r in ROLES if r not in roles]
    unknown = sorted(str(r) for r in roles if r not in ROLES)
    if missing:
        problems.append("theme is missing roles: " + ", ".join(missing))
    if unknown:
        problems.append("theme has unknown roles: " + ", ".join(unknown))
    problems += ["%s is %r, not a #RRGGBB colour" % (r, roles[r])
                 for r in ROLES if r in roles and not is_hex_colour(roles[r])]
    return problems


def theme_problems(data: object) -> list[str]:
    """Everything wrong with a theme file's content; load_theme and check_theme both start here."""
    roles = data.get("roles") if isinstance(data, Mapping) else None
    if not isinstance(roles, Mapping):
        return ["theme has no roles object"]
    problems = role_problems(roles)
    name, font = data.get("name"), data.get("font")
    if not (isinstance(name, str) and _THEME_NAME.fullmatch(name)):
        problems.append("name is %r, not lowercase letters, digits, _ or -" % (name,))
    if not (isinstance(font, str) and font.strip()):
        problems.append("font is %r, not a font name" % (font,))
    return problems


def _channel(value: int) -> float:
    v = value / 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    r, g, b = (_channel(int(h[i:i + 2], 16)) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a_hex: str, b_hex: str) -> float:
    """WCAG 2 contrast ratio between two hex colours."""
    light, dark = sorted((_luminance(a_hex), _luminance(b_hex)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@dataclass(frozen=True)
class Theme:
    name: str
    roles: Mapping[str, str]
    font: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "roles", MappingProxyType(dict(self.roles)))

    def hex(self, role: str) -> str:
        try:
            return self.roles[role]
        except (KeyError, TypeError):
            raise ThemeError("unknown theme role %r in theme %r" % (role, self.name)) from None

    def rgb(self, role: str) -> "RGBColor":
        from pptx.dml.color import RGBColor
        return RGBColor.from_string(self.hex(role).lstrip("#").upper())

    def text_on(self, fill_role: str) -> str:
        """Role name for text drawn on a fill: inverse when it reads, otherwise structure."""
        if contrast(self.hex("inverse"), self.hex(fill_role)) >= TEXT_CONTRAST_FLOOR:
            return "inverse"
        return "structure"


def load_theme(name: str, themes_dir: Path | None = None) -> Theme:
    """Read <themes_dir>/<name>.json; the name comes from a spec, so it may not leave the folder."""
    if not isinstance(name, str) or not _THEME_NAME.fullmatch(name):
        raise ThemeError("theme name must be lowercase letters, digits, _ or -, got %r" % (name,))
    path = Path(themes_dir or _THEMES_DIR) / (name + ".json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise ThemeError("cannot read theme %r at %s: %s" % (name, path, exc)) from exc
    problems = theme_problems(data)
    if not problems and data["name"] != name:
        problems.append("name is %r but the file is %s.json" % (data["name"], name))
    if problems:
        raise ThemeError("theme %r: %s" % (name, "; ".join(problems)))
    return Theme(name=name, roles=data["roles"], font=data["font"])
