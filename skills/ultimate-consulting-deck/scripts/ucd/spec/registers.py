"""What a slide shows of the deck's registers. Stdlib only, so the checks, the compiler, the components and the source
workbook read one account of it.

A body shows register entries in two ways. An options, risks or levers list of a body holds ids, and the slide shows
each entry's name. A body of a register kind lists nothing and draws every row of its register: REGISTER_KINDS says
which register, and REGISTER_FIELDS which fields of a row, so a number in a field the slide does not draw earns that
slide no note, no label and no row in the workbook. drawn_rows also adds the words a kind writes itself, which its
component takes from here.
"""
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

REGISTER_LISTS = ("options", "risks", "levers")  # body lists of register ids, shown as the entries' names
# body kinds that list nothing and draw every row of a register, by the register they draw
REGISTER_KINDS: Mapping[str, str] = MappingProxyType({"risk_table": "risks", "residual_table": "risks",
                                                      "mitigation_levers": "levers"})
# the fields of a row each of those kinds draws; an item of a lever's items shows its name and desc, and the ids in
# its addresses as chips
REGISTER_FIELDS: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "risk_table": ("name", "evidence", "inherent"),
    "residual_table": ("name", "further_actions", "residual", "note"),
    "mitigation_levers": ("name", "items"),
})
RATINGS = ("Low", "Medium", "Medium-High", "High")  # the register's rating words, lowest first
NO_ACTION = "No further action"
RISE = "Up from %s before action"


def _entries(value: Any) -> list[Any]:
    return list(value) if isinstance(value, (list, tuple)) else []


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def lever_head(lever: Mapping) -> str:
    """The header of a lever's column: its name and the count of its measures."""
    return "%s (%d)" % (_text(lever.get("name")), len(_entries(lever.get("items"))))


def risk_actions(risk: Mapping) -> list[str]:
    """The further actions a residual table lists for a risk, blank ones left out."""
    return [action for action in _entries(risk.get("further_actions")) if _text(action).strip()]


def risk_rises(risk: Mapping) -> bool:
    """True for a risk rated higher after action than before."""
    before, after = risk.get("inherent"), risk.get("residual")
    return before in RATINGS and after in RATINGS and RATINGS.index(after) > RATINGS.index(before)


def risk_note(risk: Mapping) -> str:
    """The note a residual table shows for a risk: the register's, after the rise when the rating rises."""
    note = _text(risk.get("note")).strip()
    if not risk_rises(risk):
        return note
    rise = RISE % risk["inherent"]
    return "%s: %s" % (rise, note) if note else rise


def _as_drawn(kind: str, row: Mapping) -> dict[str, Any]:
    """The fields of row the kind draws, with the words the kind adds and every {token} as written."""
    drawn = {field: row[field] for field in REGISTER_FIELDS[kind] if field in row}
    if kind == "mitigation_levers":
        return dict(drawn, name=lever_head(row))
    if kind == "residual_table":
        return dict(drawn, further_actions=risk_actions(row) or [NO_ACTION], note=risk_note(row))
    return drawn


def drawn_rows(registers: Any, kind: Any) -> list[dict[str, Any]]:
    """The rows a body of a register kind draws, in register order, as the slide shows them; none for another kind."""
    if kind not in REGISTER_KINDS or not isinstance(registers, Mapping):
        return []
    return [_as_drawn(kind, row) for row in _entries(registers.get(REGISTER_KINDS[kind])) if isinstance(row, Mapping)]


def shown_entries(registers: Any, body: Mapping) -> list[dict[str, Any]]:
    """What a body shows of the registers: the rows its kind draws, and the name of each entry whose id an options,
    risks or levers list of the body holds."""
    found = drawn_rows(registers, body.get("kind"))
    for register in REGISTER_LISTS if isinstance(registers, Mapping) else ():
        ids = _entries(body.get(register))
        found += [{"name": entry.get("name")} for entry in _entries(registers.get(register))
                  if isinstance(entry, Mapping) and entry.get("id") in ids]
    return found
