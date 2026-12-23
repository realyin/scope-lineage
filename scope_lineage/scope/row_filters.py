"""Which rows a condition keeps, as a small tree a reader can test one column value against.

``query_facts`` lists every comparison it sees, which says nothing about how they combine:
``x = 'a' OR y = 1`` keeps more than ``x = 'a'``. A reader that asks "does this query keep the
rows where ``x`` is ``b``" needs the logic too. A tree is one of

- ``{"op": "and" | "or", "args": [tree, ...]}`` and ``{"op": "not", "args": [tree]}``;
- ``{"op": "=" | "in" | "like" | "is_null", "ref": ref, "values": [text, ...]}``: one column
  against literals, the only leaves with a known answer;
- ``{"op": "opaque", "refs": [ref, ...]}``: anything else (a function, a range, a subquery,
  another column), with the columns it reads, so the reader knows what it cannot tell. An
  equality whose other side reads no column of this query (``x = (SELECT MAX(...) ...)``) also
  carries ``single``: the ref that has one value in every row kept, whichever it is.

``applies_to`` limits a tree to one table alias: the ON of a LEFT JOIN drops no row of the
left side. ``refs`` are ``query_facts`` column references, by the id of their node.
"""

from __future__ import annotations

from typing import Optional

from sqlglot import exp

__all__ = ["aggregate_filters", "literal_text", "scope_filters"]


def literal_text(node: Optional[exp.Expression]) -> Optional[str]:
    """A string or number literal's text (a leading minus kept), else None."""
    if isinstance(node, exp.Literal):
        return str(node.this)
    if isinstance(node, exp.Neg) and isinstance(node.this, exp.Literal) and not node.this.is_string:
        return f"-{node.this.this}"
    return None


def scope_filters(select: exp.Select, refs: dict) -> list[dict]:
    """The WHERE's tree, then one for each JOIN ON, each with ``applies_to`` (an alias, or
    None for every source of the scope) and ``except`` (the alias it does not limit)."""
    found = []
    where = select.args.get("where")
    if where is not None:
        found.append({"applies_to": None, "except": None, "tree": _tree(where.this, refs)})
    for join in select.args.get("joins") or []:
        condition = join.args.get("on")
        side, kind = (join.side or "").upper(), (join.kind or "").upper()
        if condition is None or side == "FULL":
            continue
        alias = join.this.alias_or_name
        tree = _tree(condition, refs)
        if kind == "ANTI":
            tree = _opaque(condition, refs)  # keeps the rows that do NOT meet it
        found.append({
            "applies_to": alias if side == "LEFT" and kind not in ("SEMI", "ANTI") else None,
            "except": alias if side == "RIGHT" else None,
            "tree": tree,
        })
    return found


def aggregate_filters(node: exp.Expression, refs: dict) -> list[dict]:
    """The trees of the conditions an aggregate is written with: ``FILTER (WHERE ...)``, and
    the CASE or IF it adds up when one side of it adds nothing."""
    trees = []
    if isinstance(node.parent, exp.Filter):
        trees.append(_tree(node.parent.expression.this, refs))
    body = node.this
    while isinstance(body, exp.Paren):
        body = body.this
    branch = _single_branch(body, refs)
    if branch is not None:
        condition, kept, otherwise = branch
        if _adds_nothing(otherwise):
            return [*trees, condition]
        if _adds_nothing(kept):
            return [*trees, {"op": "not", "args": [condition]}]
    conditions = [n.this for n in node.find_all(exp.If)]
    return trees + [_opaque(condition, refs) for condition in conditions]


def _single_branch(body, refs: dict) -> Optional[tuple]:
    """``(condition's tree, then, else)`` of an IF, or of a CASE with one WHEN."""
    if isinstance(body, exp.If):
        return _tree(body.this, refs), body.args.get("true"), body.args.get("false")
    if isinstance(body, exp.Case) and len(body.args.get("ifs") or []) == 1:
        when = body.args["ifs"][0]
        condition = _tree(when.this, refs) if body.this is None else (
            _equality(body.this, when.this, refs)
            or {"op": "opaque", "refs": [*_refs_in(body.this, refs), *_refs_in(when.this, refs)]})
        return condition, when.args.get("true"), body.args.get("default")
    return None


def _adds_nothing(node: Optional[exp.Expression]) -> bool:
    if node is None or isinstance(node, exp.Null):
        return True
    text = literal_text(node)
    try:
        return text is not None and float(text) == 0
    except ValueError:
        return False


def _tree(node: exp.Expression, refs: dict) -> dict:
    if isinstance(node, exp.Paren):
        return _tree(node.this, refs)
    if isinstance(node, (exp.And, exp.Or)):
        op = "and" if isinstance(node, exp.And) else "or"
        return {"op": op, "args": [_tree(node.left, refs), _tree(node.right, refs)]}
    if isinstance(node, exp.Not):
        return {"op": "not", "args": [_tree(node.this, refs)]}
    if isinstance(node, exp.EQ):
        return _equality(node.this, node.expression, refs) or _opaque(node, refs)
    if isinstance(node, exp.NullSafeEQ):
        # true or false for a NULL too, unlike "=": only the single value is certain
        return _single_value(node.this, node.expression, refs) or _opaque(node, refs)
    leaf = _leaf(node, refs)
    if leaf is not None:
        # newer sqlglot marks NOT LIKE on the Like itself; older wraps it in a Not
        return {"op": "not", "args": [leaf]} if node.args.get("negate") else leaf
    if isinstance(node, exp.NEQ):
        equal = _against_literal(node.this, node.expression, refs)
        if equal is not None:
            return {"op": "not", "args": [equal]}
    return _opaque(node, refs)


def _leaf(node: exp.Expression, refs: dict) -> Optional[dict]:
    if isinstance(node, exp.Like):
        ref, pattern = refs.get(id(node.this)), literal_text(node.expression)
        return {"op": "like", "ref": ref, "values": [pattern]} if ref and pattern is not None else None
    if isinstance(node, exp.Is) and isinstance(node.expression, exp.Null):
        ref = refs.get(id(node.this))
        return {"op": "is_null", "ref": ref, "values": []} if ref else None
    if isinstance(node, exp.In) and not node.args.get("query"):
        ref, values = refs.get(id(node.this)), [literal_text(item) for item in node.expressions]
        if ref and values and None not in values:
            return {"op": "in", "ref": ref, "values": values}
    return None


def _equality(left: exp.Expression, right: exp.Expression, refs: dict) -> Optional[dict]:
    """``=`` against a literal, or an opaque tree that says which column has a single value."""
    return _against_literal(left, right, refs) or _single_value(left, right, refs)


def _single_value(left: exp.Expression, right: exp.Expression, refs: dict) -> Optional[dict]:
    for column, other in ((left, right), (right, left)):
        if id(column) in refs and not _refs_in(other, refs):
            return {"op": "opaque", "refs": [refs[id(column)]], "single": refs[id(column)]}
    return None


def _against_literal(left: exp.Expression, right: exp.Expression, refs: dict) -> Optional[dict]:
    for column, other in ((left, right), (right, left)):
        ref, value = refs.get(id(column)), literal_text(other)
        if ref and value is not None:
            return {"op": "=", "ref": ref, "values": [value]}
    return None


def _opaque(node: exp.Expression, refs: dict) -> dict:
    return {"op": "opaque", "refs": _refs_in(node, refs)}


def _refs_in(node: exp.Expression, refs: dict) -> list[dict]:
    return [refs[id(c)] for c in node.find_all(exp.Column) if id(c) in refs]
