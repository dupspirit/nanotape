"""Tests for Caster: construction, immutability, repr, alignment, equality, and hashing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Literal, NamedTuple, Protocol, TypedDict
from uuid import UUID

import pytest

from nanotape.casting import Caster, Rule, ValidationError, validate


@dataclass
class Point:
    x: int
    y: int = 0


@dataclass
class Pair:
    a: int
    b: str = "x"


class UserTD(TypedDict):
    name: str
    age: int


class Coord(NamedTuple):
    x: int
    y: int = 0


class Color(Enum):
    RED = "red"


class _FakeUpload:
    def __init__(self, filename: str) -> None:
        self.filename = filename


class _NonRuntimeProto(Protocol):
    def close(self) -> None: ...


def test_caster_basics_and_default():
    basic = Caster()
    assert basic.rules == Rule.BASIC
    assert repr(basic) == "Caster(Rule.BASIC)"
    assert basic.validate("42", int) is True
    assert basic.cast(["1", "2"], Point) == Point(1, 2)

    strict_caster = Caster(Rule.NONE)
    assert strict_caster.rules == Rule.NONE
    assert repr(strict_caster) == "Caster(Rule.NONE)"
    assert strict_caster.rule_names == ()
    assert strict_caster.validate("42", int) is False
    with pytest.raises(ValidationError):
        strict_caster.cast("42", int)

    # default support on Caster.cast
    assert basic.cast("nope", int, default=-1) == -1
    assert basic.cast("nope", int, default=None) is None
    assert strict_caster.cast("42", int, default=None) is None
    with pytest.raises(TypeError):
        basic.cast(1, Sequence[int], default=None)
    with pytest.raises(TypeError):
        basic.cast(42, int, default="0")  # type: ignore[call-overload]
    with pytest.raises(TypeError):
        basic.cast("nope", int, default=True)

    # Caster.cast and Caster.validate do not accept a rules override
    with pytest.raises(TypeError):
        basic.cast("42", int, Rule.NONE)  # type: ignore[misc]
    with pytest.raises(TypeError):
        basic.validate("42", int, Rule.NONE)  # type: ignore[misc]


def test_caster_immutability_and_repr():
    c = Caster((Rule.STR_TO_INT, Rule.STR_TO_FLOAT))
    assert c.rules == (Rule.STR_TO_INT | Rule.STR_TO_FLOAT)
    assert isinstance(c.rules, Rule)
    assert c.rule_names == ("STR_TO_INT", "STR_TO_FLOAT")
    assert repr(c) == "Caster(Rule.STR_TO_INT | Rule.STR_TO_FLOAT)"

    # Compact preset decomposition in Caster.__repr__
    assert repr(Caster(Rule.NONE)) == "Caster(Rule.NONE)"
    assert repr(Caster(Rule.ALL)) == "Caster(Rule.ALL)"
    assert (
        repr(Caster(Rule.ALL | Rule.TIMESTAMP_LOCAL_TIME))
        == "Caster(Rule.ALL | Rule.TIMESTAMP_LOCAL_TIME)"
    )
    assert (
        repr(Caster(Rule.BASIC | Rule.FLOAT_TO_INT_TRUNC))
        == "Caster(Rule.BASIC | Rule.FLOAT_TO_INT_TRUNC)"
    )
    assert (
        repr(Caster(Rule.BASIC | Rule.EMPTY_STR_TO_NONE))
        == "Caster(Rule.BASIC | Rule.EMPTY_STR_TO_NONE)"
    )
    assert (
        repr(Caster(Rule.EXTENDED | Rule.FLOAT_TO_INT_TRUNC))
        == "Caster(Rule.EXTENDED | Rule.FLOAT_TO_INT_TRUNC)"
    )
    assert repr(Caster(Rule.BASIC | Rule.UNSAFE)) == "Caster(Rule.BASIC | Rule.UNSAFE)"
    assert (
        repr(Caster(Rule.UNSAFE | Rule.STR_TO_INT))
        == "Caster(Rule.UNSAFE | Rule.STR_TO_INT)"
    )

    # Truly immutable at C level
    with pytest.raises(AttributeError):
        c.rules = Rule.ALL  # type: ignore[misc]
    with pytest.raises(AttributeError):
        c.rule_names = ()  # type: ignore[misc]
    with pytest.raises(AttributeError):
        c.extra = 123  # type: ignore[attr-defined]


def test_caster_alignment():
    # Alignment invariant: validate(obj, typ) == (cast(obj, typ) succeeds)
    samples = [
        ("42", int),
        (3.5, int),
        (True, int),
        (True, str),
        (b"hi", str),
        ((1, 2), list[int]),
        ("abc", list[str]),
        ({"a": 1}, Pair),
        ([1, "y"], Pair),
        (Pair(1, "y"), Pair),
    ]
    for preset in (Rule.NONE, Rule.BASIC, Rule.EXTENDED, Rule.UNSAFE, Rule.ALL):
        caster = Caster(preset)
        for obj, typ in samples:
            ok = caster.validate(obj, typ)
            assert validate(obj, typ, preset) is ok
            try:
                caster.cast(obj, typ)
                succeeded = True
            except ValidationError:
                succeeded = False
            assert ok is succeeded, f"Mismatch for {preset!r}, {obj!r} -> {typ!r}"

    # Default validate(obj, typ) aligns with Rule.NONE
    for obj, typ in samples:
        assert validate(obj, typ) is Caster(Rule.NONE).validate(obj, typ)


def test_caster_equality_and_hashing():
    a = Caster(Rule.BASIC)
    b = Caster(Rule.BASIC)
    c = Caster(Rule.EXTENDED)
    d = Caster((Rule.STR_TO_INT, Rule.STR_TO_FLOAT))
    e = Caster(Rule.STR_TO_INT | Rule.STR_TO_FLOAT)

    assert a == b
    assert not (a != b)
    assert a != c
    assert not (a == c)
    assert d == e
    assert hash(a) == hash(b)
    assert hash(d) == hash(e)
    assert len({a, b, c, d, e}) == 3
    assert {a: "basic"}[b] == "basic"

    # Non-Caster comparison and ordering
    assert (a == Rule.BASIC) is False
    assert (a != Rule.BASIC) is True
    with pytest.raises(TypeError):
        _ = a < c  # type: ignore[operator]


def test_caster_construction_and_signature():
    c_kw = Caster(rules=Rule.EXTENDED)
    assert c_kw.rules == Rule.EXTENDED

    c_gen = Caster(r for r in (Rule.STR_TO_INT, Rule.STR_TO_FLOAT))
    assert c_gen.rules == (Rule.STR_TO_INT | Rule.STR_TO_FLOAT)

    c_empty = Caster(())
    assert c_empty.rules == Rule.NONE
    assert Caster(0).rules == Rule.NONE

    # Caster cannot be subclassed (no Py_TPFLAGS_BASETYPE)
    with pytest.raises(TypeError):

        class SubCaster(Caster):  # type: ignore[misc]
            pass

    for bad_rules in (
        True,
        "basic",
        b"basic",
        -1,
        1 << 127,
        1 << 128,
        [Rule.STR_TO_INT, True],
        [Rule.STR_TO_INT, "x"],
    ):
        with pytest.raises((TypeError, ValueError)):
            Caster(bad_rules)  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        Caster(Rule.BASIC, Rule.NONE)  # type: ignore[misc]
    with pytest.raises(TypeError):
        Caster(unknown=Rule.BASIC)  # type: ignore[call-arg]

    # Caster.validate / Caster.cast signature and unsupported typ handling
    basic = Caster()
    assert basic.validate(obj="42", typ=int) is True
    assert basic.cast(obj="bad", typ=int, default=0) == 0

    with pytest.raises(TypeError):
        basic.cast("bad", int, 0)  # type: ignore[misc]
    with pytest.raises(TypeError):
        basic.validate("42")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        basic.cast("42")  # type: ignore[call-arg]
    for bad_typ in (Sequence[int], _NonRuntimeProto, callable):
        with pytest.raises(TypeError):
            basic.validate(1, bad_typ)
        with pytest.raises(TypeError):
            basic.cast(1, bad_typ)
        with pytest.raises(TypeError):
            basic.cast(1, bad_typ, default=None)


def test_caster_high_bits_and_repr_decomposition():
    # Rules stored in the upper 64-bit word (bit >= 64)
    hi_only = Caster(Rule.STR_TO_TIMEDELTA)
    assert hi_only.rules == Rule.STR_TO_TIMEDELTA
    assert isinstance(hi_only.rules, Rule)
    assert hi_only.rule_names == ("STR_TO_TIMEDELTA",)
    assert repr(hi_only) == "Caster(Rule.STR_TO_TIMEDELTA)"

    mixed = Caster(Rule.STR_TO_INT | Rule.STR_TO_TIMEDELTA)
    assert mixed.rules == (Rule.STR_TO_INT | Rule.STR_TO_TIMEDELTA)
    assert mixed.rule_names == ("STR_TO_INT", "STR_TO_TIMEDELTA")
    assert repr(mixed) == "Caster(Rule.STR_TO_INT | Rule.STR_TO_TIMEDELTA)"

    # Same lo bits with different hi bits must compare unequal and hash distinctly
    lo_only = Caster(Rule.STR_TO_INT)
    none_caster = Caster(Rule.NONE)
    assert lo_only != mixed
    assert none_caster != hi_only
    assert len({none_caster, hi_only, lo_only, mixed}) == 4

    # All ordering operators raise TypeError
    with pytest.raises(TypeError):
        _ = lo_only <= mixed  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = lo_only > mixed  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = lo_only >= mixed  # type: ignore[operator]

    # Greedy preset decomposition in __repr__: EXTENDED -> BASIC -> UNSAFE -> individual bits
    assert repr(Caster(Rule.EXTENDED | Rule.UNSAFE)) == "Caster(Rule.EXTENDED | Rule.UNSAFE)"
    assert (
        repr(Caster(Rule.EXTENDED | Rule.IGNORE_EXTRA_KEYS))
        == "Caster(Rule.EXTENDED | Rule.IGNORE_EXTRA_KEYS)"
    )
    assert (
        repr(Caster(Rule.BASIC | Rule.BOOL_TO_INT))
        == "Caster(Rule.BASIC | Rule.BOOL_TO_INT)"
    )
    assert (
        repr(Caster(Rule.BASIC | Rule.IGNORE_EXTRA_KEYS))
        == "Caster(Rule.BASIC | Rule.IGNORE_EXTRA_KEYS)"
    )
    assert (
        repr(Caster(Rule.BASIC | Rule.NONE_TO_DEFAULT))
        == "Caster(Rule.BASIC | Rule.NONE_TO_DEFAULT)"
    )
    assert (
        repr(Caster(Rule.EXTENDED | Rule.NONE_TO_DEFAULT))
        == "Caster(Rule.EXTENDED | Rule.NONE_TO_DEFAULT)"
    )
    assert Caster(Rule.NONE_TO_DEFAULT).rule_names == ("NONE_TO_DEFAULT",)
    assert (
        repr(Caster((Rule.STR_TO_TIMEDELTA, Rule.INT_TO_BOOL)))
        == "Caster(Rule.INT_TO_BOOL | Rule.STR_TO_TIMEDELTA)"
    )

    partial_ext = Caster(Rule.EXTENDED & ~Rule.TIMESTAMP_TO_DATETIME)
    assert repr(partial_ext).startswith("Caster(Rule.BASIC | ")
    assert "TIMESTAMP_TO_DATETIME" not in partial_ext.rule_names

    partial_basic = Caster(Rule.BASIC & ~Rule.STR_TO_INT)
    assert "Rule.BASIC" not in repr(partial_basic)
    assert "STR_TO_INT" not in partial_basic.rule_names


def test_caster_alignment_extended_and_exceptions():
    samples = [
        (frozenset({1, "2"}), set[int]),
        ({1, "2"}, frozenset[int]),
        ((("a", "1"),), dict[str, int]),
        ({"name": "Alice", "age": "30", "extra": 1}, UserTD),
        ({"x": "1", "y": "2", "extra": 3}, Coord),
        ({"x": "1", "y": None}, Coord),
        ({"a": 1, "b": None}, Pair),
        (Pair(1, None), Pair),  # type: ignore[arg-type]
        ("RED", Color),
        ("red", Color),
        (1, Literal[1]),
        (True, Literal[1]),
        ("12.5", Decimal),
        (0.1, Decimal),
        ("12345678-1234-5678-1234-567812345678", UUID),
        ("/tmp/x", Path),
        (date(2026, 12, 4), datetime),
        (datetime(2026, 12, 4, 15, 30), date),
        (datetime(2026, 12, 4, 15, 30), time),
        ("PT30S", timedelta),
        (True, int | bool),
        ("", None),
        ("", int | None),
        (_FakeUpload("a.txt"), _FakeUpload),
        ("a.txt", _FakeUpload),
        ([_FakeUpload("a.txt")], list[_FakeUpload]),
    ]
    rule_sets = (
        Rule.NONE,
        Rule.BASIC,
        Rule.EXTENDED,
        Rule.UNSAFE,
        Rule.BASIC | Rule.IGNORE_EXTRA_KEYS,
        Rule.BASIC | Rule.NONE_TO_DEFAULT,
        Rule.EXTENDED | Rule.UNSAFE,
        Rule.ALL,
    )
    for rules in rule_sets:
        caster = Caster(rules)
        for obj, typ in samples:
            ok = caster.validate(obj, typ)
            assert validate(obj, typ, rules) is ok
            try:
                caster.cast(obj, typ)
                succeeded = True
            except ValidationError:
                succeeded = False
            assert ok is succeeded, f"Mismatch for {rules!r}, {obj!r} -> {typ!r}"

    # Unexpected Python exceptions propagate through Caster.validate and Caster.cast
    class BrokenBool:
        def __bool__(self) -> bool:
            raise RuntimeError("caster-boom")

    any_bool_caster = Caster(Rule.ANY_TO_BOOL)
    with pytest.raises(RuntimeError, match="caster-boom"):
        any_bool_caster.validate(BrokenBool(), bool)
    with pytest.raises(RuntimeError, match="caster-boom"):
        any_bool_caster.cast(BrokenBool(), bool)
    with pytest.raises(RuntimeError, match="caster-boom"):
        any_bool_caster.cast(BrokenBool(), bool, default=False)
