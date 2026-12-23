# Derived from hire-your-mck, (c) 2026 Brian Lee, MIT licence (see LICENSE).
"""calc string -> live Excel formula (B-08). Stdlib only, so check.py and the renderer share one id substitution,
one grammar and one evaluator: check.py computes the value of exactly the formula the workbook gets, on the computed
values of the points it names, as the workbook does."""
import ast
import math
import operator
import re
from collections import deque
from collections.abc import Mapping
from graphlib import TopologicalSorter
from typing import Any

OPS = {"−": "-", "×": "*", "÷": "/"}
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
_TOKEN = re.compile(r"C[0-9]+|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?|[-+*/()]")
_NUMBER = re.compile(r"(?<![\w.])(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")
_HINT = "(only data point ids, numbers and + - * /; spaces around '-')"
MAX_CALC_CHARS = 500  # refused before parsing: about 6000 unary minus signs make CPython's parser raise MemoryError


def _normalize(calc):
    for a, b in OPS.items():
        calc = calc.replace(a, b)
    return calc


def _names(ids):
    alt = "|".join(re.escape(i) for i in sorted(ids, key=len, reverse=True))
    return re.compile(rf"(?<![\w.])(?:{alt})(?![\w-])")


def ids_in(calc, ids):
    """The data point ids a calc names, matched exactly as excel_formula replaces them."""
    return list(dict.fromkeys(_names(ids).findall(_normalize(calc)))) if ids else []


def typed_numbers(calc, ids):
    """The numbers written in a calc itself, as they are typed, leaving out the digits of the ids it names."""
    text = _normalize(calc)
    return _NUMBER.findall(_names(ids).sub(" ", text) if ids else text)


def added_ids(calc, ids):
    """The ids that stand in one sum or difference of a calc, as one tuple per sum: 'a + b - c * 2' gives (a, b). A
    term that is multiplied or divided is left out, since it may turn one unit into another. No sums, and no error, for
    a calc that is not a formula."""
    refs = {i: f"C{k}" for k, i in enumerate(ids, 1)}
    try:
        tree = ast.parse(excel_formula(calc, refs)[1:], mode="eval")
    except ValueError:
        return []
    names = {ref: i for i, ref in refs.items()}
    inner = {id(side) for node in ast.walk(tree) if _is_sum(node) for side in (node.left, node.right)}
    sums = [_terms(node, names) for node in ast.walk(tree) if _is_sum(node) and id(node) not in inner]
    return [terms for terms in sums if len(terms) > 1]


def _is_sum(node):
    return isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub))


def _terms(node, names):
    """The ids a sum adds or subtracts as they are, once each, in order."""
    if _is_sum(node):
        return tuple(dict.fromkeys(_terms(node.left, names) + _terms(node.right, names)))
    return (names[node.id],) if isinstance(node, ast.Name) else ()


def _shape(node, refs):
    """Raise unless the tree is + - * /, unary minus, plain numbers and the given cell refs."""
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        _shape(node.left, refs)
        _shape(node.right, refs)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        _shape(node.operand, refs)
    elif not ((isinstance(node, ast.Constant) and type(node.value) in (int, float))
              or (isinstance(node, ast.Name) and node.id in refs)):
        raise ValueError(f"cannot use '{ast.unparse(node)}' {_HINT}")


def _value(node, by_ref):
    """Value of a tree _shape accepted; by_ref maps each cell ref to (data point id, value)."""
    if isinstance(node, ast.BinOp):
        return _BIN[type(node.op)](_value(node.left, by_ref), _value(node.right, by_ref))
    if isinstance(node, ast.UnaryOp):
        return -_value(node.operand, by_ref)
    if isinstance(node, ast.Constant):
        return node.value
    i, v = by_ref[node.id]
    if type(v) not in (int, float):
        raise ValueError(f"{i} has no numeric value")
    return v


def excel_formula(calc, cell_of):
    """'(us1 - pl1) * 100' -> '=(C5-C4)*100'. Ids are replaced in one pass, longest first, so a replaced
    cell ref is never matched again. The result holds only those cell refs, ASCII numbers and + - * / ( )."""
    if len(calc) > MAX_CALC_CHARS:
        raise ValueError(f"the calc is {len(calc)} characters long, but a calc may have at most {MAX_CALC_CHARS} "
                         "characters; split it into derived data points that build on each other")
    f, n = _normalize(calc), 0
    if cell_of:
        f, n = _names(cell_of).subn(lambda m: cell_of[m.group(0)], f)
    body, refs, pos, k = re.sub(r"\s+", "", f), set(cell_of.values()), 0, 0
    while pos < len(body):
        m = _TOKEN.match(body, pos)
        if not m or (m.group(0).startswith("C") and m.group(0) not in refs):
            raise ValueError(f"calc {calc!r}: cannot use {body[pos:pos + 20]!r} {_HINT}")
        k += m.group(0).startswith("C")
        pos = m.end()
    if k != n:  # every cell ref must come from a data point id, never be written into the calc
        raise ValueError(f"calc {calc!r} holds a cell reference that is not a data point id {_HINT}")
    try:
        _shape(ast.parse(f.strip(), mode="eval").body, refs)
    except (SyntaxError, RecursionError) as ex:
        raise ValueError(f"calc {calc!r} is not a formula ({type(ex).__name__}) {_HINT}") from None
    return "=" + body


def calc_value(calc, values):
    """What the workbook's formula computes: ids replaced exactly as in the workbook, then evaluated."""
    refs = {i: f"C{k}" for k, i in enumerate(values, 1)}
    body = excel_formula(calc, refs)[1:]
    return _value(ast.parse(body, mode="eval").body, {refs[i]: (i, v) for i, v in values.items()})


def _named(points: Mapping[str, Mapping]) -> dict[str, list[str]]:
    """The data points each calc names, by the id of the point that holds the calc."""
    calcs = {dp_id: point.get("calc") for dp_id, point in points.items()}
    return {dp_id: ids_in(calc, points) for dp_id, calc in calcs.items() if isinstance(calc, str) and calc.strip()}


def _loop(start: str, named: Mapping[str, list[str]]) -> tuple[str, ...]:
    """The shortest way from start back to it through the points the calcs name, start first; empty when none."""
    ways, seen = deque([(start,)]), {start}
    while ways:
        way = ways.popleft()
        for dp_id in named.get(way[-1], ()):
            if dp_id == start:
                return way
            if dp_id not in seen:
                seen.add(dp_id)
                ways.append(way + (dp_id,))
    return ()


def calc_loops(points: Mapping[str, Mapping]) -> dict[str, tuple[str, ...]]:
    """{id: the points of its loop, itself first} for each point whose calc leads back to the point itself through the
    calcs of the points it names. As formulas they would be circular references, so none has a value."""
    named = _named(points)
    loops = {dp_id: _loop(dp_id, named) for dp_id in named}
    return {dp_id: loop for dp_id, loop in loops.items() if loop}


def _worked_out(calc: str, values: Mapping[str, Any], stored: Any) -> Any:
    """What calc gives on values, or stored when it cannot be evaluated or gives no finite number."""
    try:
        got = calc_value(calc, values)
        return got if math.isfinite(got) else stored
    except (ValueError, ArithmeticError):  # an integer too large for a float raises OverflowError
        return stored


def computed_values(points: Mapping[str, Mapping]) -> dict[str, Any]:
    """Each data point's value as the workbook's formulas give it: a calc on the computed values of the points it
    names, not on the rounded values they are stored with. A point with no calc, or whose calc is in a loop or gives
    no number, keeps its stored value."""
    values = {dp_id: point.get("value") for dp_id, point in points.items()}
    loops = calc_loops(points)
    named = {dp_id: inputs for dp_id, inputs in _named(points).items() if dp_id not in loops}
    for dp_id in TopologicalSorter(named).static_order():  # inputs first; no loop is left to raise a CycleError
        if dp_id in named:
            inputs = {i: values[i] for i in named[dp_id]}
            values[dp_id] = _worked_out(points[dp_id]["calc"], inputs, values[dp_id])
    return values
