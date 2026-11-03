"""`?` -> :pN translation over every literal SQL string in the backend.

The AST scan only sees string literals; SQL assembled with f-strings or `+` is
covered by DataApiConnection's strict runtime placeholder count instead.
"""
import ast
from pathlib import Path

import pytest

from app.db_dataapi import DataApiConnection, PlaceholderMismatch, to_named

APP = Path(__file__).resolve().parents[1] / "app"


def literal_sql():
    found = []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "execute"
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.append((f"{path.relative_to(APP)}:{node.lineno}", node.args[0].value))
    return found


INVENTORY = literal_sql()


def test_inventory_is_not_empty():
    assert len(INVENTORY) > 100


@pytest.mark.parametrize("where,sql", INVENTORY, ids=[w for w, _ in INVENTORY])
def test_every_literal_query_translates(where, sql):
    count = sql.count("?")  # no repository SQL has a literal '?' (local Postgres path already replaces them all)
    named, params = to_named(sql, list(range(count)))
    assert "?" not in named and list(params) == [f"p{i}" for i in range(count)]
    assert "::" not in named


def test_literals_comments_and_identifiers_are_untouched():
    sql = "SELECT '?', \"a?b\", x -- why?\nFROM t /* ? */ WHERE a=? AND b='it''s ?' AND c=?"
    named, params = to_named(sql, ["A", "C"])
    assert named == "SELECT '?', \"a?b\", x -- why?\nFROM t /* ? */ WHERE a=:p0 AND b='it''s ?' AND c=:p1"
    assert params == {"p0": "A", "p1": "C"}


def test_jsonb_casts_become_cast_expressions():
    named, _ = to_named("SELECT 1 FROM records WHERE data::jsonb->>'status'=? AND x::text='a::b'", ["OPEN"])
    assert named == "SELECT 1 FROM records WHERE CAST(data AS jsonb)->>'status'=:p0 AND CAST(x AS text)='a::b'"


@pytest.mark.parametrize("sql,params", [
    ("SELECT ? , ?", ["one"]), ("SELECT ?", []), ("SELECT 1", [1]), ("SELECT 'x", []),
    ("SELECT 1 /* open", []), ("SELECT ?", {"p0": 1}),
])
def test_count_mismatch_fails_closed_before_sending(sql, params):
    class Never:
        def execute(self, *args):
            raise AssertionError("must not reach the Data API")
    with pytest.raises(PlaceholderMismatch):
        DataApiConnection(Never()).execute(sql, params)


def test_connection_counts_calls_and_forwards_named_parameters():
    seen = []

    class Tx:
        def execute(self, sql, params):
            seen.append((sql, params))
            return "result"
    conn = DataApiConnection(Tx())
    assert conn.postgres is True
    assert conn.execute("SELECT data FROM records WHERE kind=? AND id=?", ("user", "u1")) == "result"
    assert seen == [("SELECT data FROM records WHERE kind=:p0 AND id=:p1", {"p0": "user", "p1": "u1"})]
    assert conn.calls == 1
