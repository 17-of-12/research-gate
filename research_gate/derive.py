"""Evaluate a measurement's derivation over its receipt, without a trust fall.

A registry that can execute arbitrary Python is a registry that can lie about arithmetic
while looking auditable. This module evaluates expressions from an allow-listed AST:

    numbers, strings, bools, None
    dotted attribute access and indexing on the receipt object      raw.a.b / raw["a"][0]
    + - * / // % **            unary - +                  comparisons and and/or/not
    len, sum, min, max, abs, round, sorted, float, int, str  (and nothing else)

Anything else -- a call to an unknown name, an attribute starting with "_", a comprehension,
a lambda, an import, an f-string -- raises DerivationError and the measurement fails. The
check is structural, so it does not depend on the registry author's intentions.

Why not simply compare the stored value to the receipt field it names? Because many
published numbers are *derived* (a mean of per-seed values, a ratio, a percentage of a
denominator), and the derivation is the part a transcription error corrupts. Evaluating it
is what makes the check a measurement rather than a lookup.
"""
from __future__ import annotations

import ast
import operator as op
from typing import Any


class DerivationError(Exception):
    """The expression is not allowed, or does not evaluate. Always a FAILED, never a pass."""


class _Bag:
    """Dotted/indexed access over plain dicts and sequences."""
    __slots__ = ("_v",)

    def __init__(self, value: Any):
        self._v = value

    def __getattr__(self, key: str) -> Any:
        if key.startswith("_"):
            raise DerivationError(f"attribute {key!r} is not permitted")
        v = self._v
        if isinstance(v, dict):
            if key in v:
                return _Bag(v[key])
            raise DerivationError(f"no field {key!r} in receipt block "
                                  f"(has {sorted(v)[:8]}{'...' if len(v) > 8 else ''})")
        raise DerivationError(f"cannot take .{key} of {type(v).__name__}")

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, str) and key.startswith("_"):
            raise DerivationError(f"field {key!r} is not permitted")
        try:
            return _Bag(self._v[key])
        except (KeyError, IndexError, TypeError) as exc:
            raise DerivationError(f"index {key!r}: {exc}") from exc

    def __len__(self) -> int:
        return len(self._v)

    def __iter__(self):
        return iter(_Bag(v) for v in self._v)

    def unwrap(self) -> Any:
        return self._v


def _bounded_pow(a, b):
    """Exponentiation with a ceiling. A registry is data, so a registry expression that
    takes minutes is a denial of service on the gate itself -- `9**9**9` never returns, and
    the run then produces no status at all, which is the one outcome worse than FAILED."""
    if isinstance(b, (int, float)) and abs(b) > 64:
        raise DerivationError(f"exponent {b!r} is out of range; a derivation is arithmetic on "
                              f"evidence, not a computation")
    value = op.pow(a, b)
    if isinstance(value, int) and value.bit_length() > 4096:
        raise DerivationError("intermediate integer is too large; a derivation is arithmetic "
                              "on evidence, not a computation")
    return value


_BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: _bounded_pow}
_CMP = {ast.Eq: op.eq, ast.NotEq: op.ne, ast.Lt: op.lt, ast.LtE: op.le,
        ast.Gt: op.gt, ast.GtE: op.ge, ast.In: lambda a, b: a in b,
        ast.NotIn: lambda a, b: a not in b}
_UNARY = {ast.USub: op.neg, ast.UAdd: op.pos, ast.Not: op.not_}

_ALLOWED_FUNCS = {
    "len": lambda x: len(x.unwrap() if isinstance(x, _Bag) else x),
    "sum": lambda x: sum(v.unwrap() if isinstance(v, _Bag) else v for v in
                         (x.unwrap() if isinstance(x, _Bag) else x)),
    "min": lambda *a: min(v.unwrap() if isinstance(v, _Bag) else v for v in
                          (a[0].unwrap() if len(a) == 1 and isinstance(a[0], _Bag) else a)),
    "max": lambda *a: max(v.unwrap() if isinstance(v, _Bag) else v for v in
                          (a[0].unwrap() if len(a) == 1 and isinstance(a[0], _Bag) else a)),
    "abs": abs, "round": round,
    "sorted": lambda x: sorted(x.unwrap() if isinstance(x, _Bag) else x),
    "float": float, "int": int, "str": str,
}


def _eval(node: ast.AST) -> Any:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in ("raw", "receipt"):
            return _SCOPE[node.id]
        raise DerivationError(f"unknown name {node.id!r}")
    if isinstance(node, ast.Attribute):
        base = _eval(node.value)
        if node.attr.startswith("_"):
            raise DerivationError(f"attribute {node.attr!r} is not permitted")
        if isinstance(base, _Bag):
            return getattr(base, node.attr)
        raise DerivationError(f"cannot take .{node.attr} of {type(base).__name__}")
    if isinstance(node, ast.Subscript):
        base = _eval(node.value)
        if not isinstance(base, _Bag):
            raise DerivationError("subscript of a non-receipt value")
        return base[_eval(node.slice)]
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        return _BIN[type(node.op)](_unwrap(_eval(node.left)), _unwrap(_eval(node.right)))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_unwrap(_eval(node.operand)))
    if isinstance(node, ast.BoolOp):
        vals = [_unwrap(_eval(v)) for v in node.values]
        return all(vals) if isinstance(node.op, ast.And) else any(vals)
    if isinstance(node, ast.Compare):
        left = _unwrap(_eval(node.left))
        for operation, comparator in zip(node.ops, node.comparators):
            right = _unwrap(_eval(comparator))
            if type(operation) not in _CMP:
                raise DerivationError(f"comparison {type(operation).__name__} not permitted")
            if not _CMP[type(operation)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCS:
            name = getattr(node.func, "id", type(node.func).__name__)
            raise DerivationError(f"call to {name!r} is not permitted")
        if node.keywords:
            raise DerivationError("keyword arguments are not permitted")
        return _ALLOWED_FUNCS[node.func.id](*[_eval(a) for a in node.args])
    if isinstance(node, (ast.Tuple, ast.List)):
        return [_unwrap(_eval(e)) for e in node.elts]
    raise DerivationError(f"expression element {type(node).__name__} is not permitted")


def _unwrap(v: Any) -> Any:
    return v.unwrap() if isinstance(v, _Bag) else v


_SCOPE: dict[str, Any] = {}


def evaluate(expression: str, receipt: Any) -> Any:
    """Evaluate `expression` over `receipt`. Raises DerivationError on anything odd."""
    if not isinstance(expression, str) or not expression.strip():
        raise DerivationError("empty derivation")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise DerivationError(f"not an expression: {exc.msg}") from exc
    _SCOPE.clear()
    _SCOPE["raw"] = _Bag(receipt if isinstance(receipt, dict) else {})
    _SCOPE["receipt"] = _Bag(receipt if isinstance(receipt, dict) else {})
    try:
        return _unwrap(_eval(tree))
    finally:
        _SCOPE.clear()
