"""Body components: one per body kind, each adapting its body to the drawing functions (see components.base).

Each kind ships one example body at examples/<kind>.json.
"""
from ucd.components import (band, chevrons, column_bar, four_columns, icon_rows, issue_tree, mitigation_levers,
                            options_matrix, picture, plan_grid, residual_table, risk_shift, risk_table, slope, stack_items, stat_rows,
                            table, venn, waterfall, what_changed)
from ucd.components.base import Component

REGISTRY: tuple[Component, ...] = tuple(sorted((
    band.COMPONENT, chevrons.COMPONENT, column_bar.COMPONENT, four_columns.COMPONENT, icon_rows.COMPONENT,
    issue_tree.COMPONENT, mitigation_levers.COMPONENT, options_matrix.COMPONENT, picture.COMPONENT,
    plan_grid.COMPONENT, residual_table.COMPONENT, risk_shift.COMPONENT, risk_table.COMPONENT, slope.COMPONENT,
    stack_items.COMPONENT, stat_rows.COMPONENT, table.COMPONENT, venn.COMPONENT, waterfall.COMPONENT,
    what_changed.COMPONENT), key=lambda c: c.kind))


def by_kind(kind: str) -> Component:
    """The component drawing kind; a kind with no component is a KeyError naming the kinds there are."""
    found = next((c for c in REGISTRY if c.kind == kind), None)
    if found is None:
        raise KeyError("no component draws the body kind %r; the kinds are %s"
                       % (kind, ", ".join(c.kind for c in REGISTRY)))
    return found
