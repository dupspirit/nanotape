"""Tests for public API contracts: defaults, kwargs, unsupported targets, error paths, copy-on-change."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from enum import Enum
from pathlib import Path
import re
from typing import Any, Generic, Literal, NamedTuple, Protocol, TypedDict, TypeVar
from uuid import UUID

import pytest

from nanotape import casting
from nanotape.casting import Rule, ValidationError, cast, validate


@dataclass
class Point:
    x: int
    y: int = 0


@dataclass
class Node:
    value: int
    children: list[Node] = field(default_factory=list)


class UserTD(TypedDict):
    name: str
    age: int


class OptTD(TypedDict, total=False):
    a: int
    b: str


class Coord(NamedTuple):
    x: int
    y: int = 0


class Color(Enum):
    RED = "red"


class _NonRuntimeProtocol(Protocol):
    def read(self) -> bytes: ...


class _CustomToken:
    pass


def test_cast_default():
    assert cast("abc", int, default=0) == 0
    assert cast("abc", int, Rule.BASIC, default=None) is None
    assert cast(42, int, default=0) == 42
    assert cast("42", int, Rule.BASIC, default=0) == 42
    assert cast(None, str, default="fallback") == "fallback"
    assert cast({"y": 2}, Point, default=None) is None
    assert cast({"y": 2}, Point, default=Point(0, 0)) == Point(0, 0)
    assert cast("bad", list[int], default=[1, 2]) == [1, 2]
    assert cast(object(), int | str, default="ok") == "ok"

    # default must be keyword-only
    with pytest.raises(TypeError):
        cast("abc", int, Rule.BASIC, 0)  # type: ignore[misc]

    # Invalid typ still raises TypeError even when default is provided
    with pytest.raises(TypeError):
        cast(1, Sequence[int], default=None)

    # default is eagerly and strictly validated (must be None or exact typ)
    with pytest.raises(TypeError):
        cast(42, int, default="0")  # type: ignore[call-overload]
    with pytest.raises(TypeError):
        cast("abc", int, default="0")  # type: ignore[call-overload]
    with pytest.raises(TypeError):
        cast(42, int, default=True)
    with pytest.raises(TypeError):
        cast([1], list[int], default=(1,))
    with pytest.raises(TypeError):
        cast([1], list[int], default=["1"])
    with pytest.raises(TypeError):
        cast(Point(1, 2), Point, default={"x": 0, "y": 0})  # type: ignore[call-overload]


def test_obj_typ_keyword_arguments():
    assert validate(obj=42, typ=int) is True
    assert validate(obj="42", typ=int, rules=Rule.BASIC) is True
    assert cast(obj="42", typ=int) == 42
    assert cast(obj="bad", typ=int, default=0) == 0

    caster = casting.Caster(Rule.BASIC)
    assert caster.validate(obj="42", typ=int) is True
    assert caster.cast(obj="42", typ=int) == 42
    assert caster.cast(obj="bad", typ=int, default=0) == 0

    with pytest.raises(TypeError):
        validate(value=42, target=int)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        cast(value="42", target=int)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        caster.validate(value="42", target=int)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        caster.cast(value="42", target=int)  # type: ignore[call-arg]


def test_unsupported_target():
    for bad_typ in (callable, object(), Sequence[int], _NonRuntimeProtocol, Generic):
        with pytest.raises(TypeError):
            validate(1, bad_typ)
        with pytest.raises(TypeError):
            cast(1, bad_typ)


def test_error_messages_and_paths():
    # Root mismatch includes value repr
    with pytest.raises(ValidationError, match=r"^Expected int, got str \('abc'\)$"):
        cast("abc", int)

    # Sequence index tracking (list, variadic tuple, fixed tuple, iterable)
    with pytest.raises(
        ValidationError, match=r"^At \[2\]: Expected int, got str \('bad'\)$"
    ):
        cast([1, "2", "bad"], list[int])

    with pytest.raises(
        ValidationError, match=r"^At \[1\]: Expected int, got str \('x'\)$"
    ):
        cast((1, "x"), tuple[int, ...])

    with pytest.raises(
        ValidationError, match=r"^At \[1\]: Expected str, got list \(\[\]\)$"
    ):
        cast((1, []), tuple[int, str])

    with pytest.raises(
        ValidationError,
        match=r"^At \[0\]: Expected tuple of length 2, got length 3$",
    ):
        cast([(1, 2, 3)], list[tuple[int, int]])

    with pytest.raises(
        ValidationError, match=r"^At \[1\]: Expected int, got str \('bad'\)$"
    ):
        cast((x for x in [1, "bad"]), list[int], Rule.EXTENDED)

    # Mapping value vs key failure
    with pytest.raises(
        ValidationError, match=r"^At \['b'\]: Expected int, got str \('bad'\)$"
    ):
        cast({"a": 1, "b": "bad"}, dict[str, int])

    with pytest.raises(
        ValidationError,
        match=r"^At \[key 'bad'\]: Expected int, got str \('bad'\)$",
    ):
        cast({"bad": "v"}, dict[int, str])

    # Set item failure
    with pytest.raises(
        ValidationError, match=r"^At <item>: Expected int, got str \('x'\)$"
    ):
        cast({"x"}, set[int])

    # Dataclass field, nested path, positional sequence, missing field, wrong root type
    with pytest.raises(
        ValidationError,
        match=r"^At children\[0\]\.children\[1\]\.value: Expected int, got str \('bad'\)$",
    ):
        cast(
            {"value": 1, "children": [{"value": 2, "children": [{"value": 3}, {"value": "bad"}]}]},
            Node,
        )

    with pytest.raises(
        ValidationError, match=r"^At \[1\]: Missing required field 'x'$"
    ):
        cast([{"x": 1}, {"y": 2}], list[Point])

    with pytest.raises(
        ValidationError, match=r"^At y: Expected int, got str \('bad'\)$"
    ):
        cast([1, "bad"], Point)

    with pytest.raises(
        ValidationError, match=r"^Expected Point, got int \(123\)$"
    ):
        cast(123, Point)

    # Union formats member types
    with pytest.raises(
        ValidationError,
        match=r"^At \[0\]: Expected int \| None, got str \('abc'\)$",
    ):
        cast(["abc"], list[int | None])

    # Long value repr is truncated
    long_str = "a" * 200
    with pytest.raises(ValidationError) as exc_info:
        cast(long_str, int)
    msg = str(exc_info.value)
    assert msg.startswith("Expected int, got str ('aaaa")
    assert msg.endswith("...)")
    assert len(msg) < 120

    # Broken __repr__ falls back safely
    class BrokenRepr:
        def __repr__(self) -> str:
            raise RuntimeError("boom")

    with pytest.raises(
        ValidationError,
        match=r"^Expected int, got BrokenRepr \(<unprintable BrokenRepr>\)$",
    ):
        cast(BrokenRepr(), int)

    # Deep nesting (> inline capacity of 16) expands path buffer cleanly
    nested: dict = {"value": "bad"}
    for _ in range(20):
        nested = {"value": 1, "children": [nested]}
    with pytest.raises(ValidationError) as exc_info:
        cast(nested, Node)
    expected_path = ".".join(["children[0]"] * 20) + ".value"
    assert str(exc_info.value) == f"At {expected_path}: Expected int, got str ('bad')"


def test_copy_on_change_across_rules():
    class TD(TypedDict):
        a: int
        b: list[str]

    @dataclass
    class Box:
        items: list[int]
        meta: dict[str, int]
        init_count: int = field(default=0, init=False)

        def __post_init__(self) -> None:
            self.init_count += 1

    for rules in (Rule.NONE, Rule.BASIC):
        lst = [1, 2, 3]
        assert cast(lst, list[int], rules) is lst
        assert cast(lst, list, rules) is lst

        tup = (1, 2)
        assert cast(tup, tuple[int, ...], rules) is tup
        assert cast(tup, tuple[int, int], rules) is tup
        assert cast((), tuple[()], rules) is ()

        s = {1, 2}
        assert cast(s, set[int], rules) is s
        fs = frozenset({1, 2})
        assert cast(fs, frozenset[int], rules) is fs

        d = {"a": 1, "b": 2}
        assert cast(d, dict[str, int], rules) is d
        assert cast(d, dict, rules) is d

        td = {"a": 1, "b": ["x"]}
        assert cast(td, TD, rules) is td

        box = Box([1, 2], {"k": 3})
        out_box = cast(box, Box, rules)
        assert out_box is box
        assert box.init_count == 1

        # Union exact pass preserves identity
        assert cast(lst, list[str] | list[int], rules) is lst

    # Coercion allocates a new container / record
    raw_list = [1, "2"]
    cast_list = cast(raw_list, list[int], Rule.BASIC)
    assert cast_list == [1, 2] and cast_list is not raw_list

    raw_dict = {"a": "1"}
    cast_dict = cast(raw_dict, dict[str, int], Rule.BASIC)
    assert cast_dict == {"a": 1} and cast_dict is not raw_dict

    # TypedDict with IGNORE_EXTRA_KEYS must return a new dict when extra keys are dropped
    raw_td = {"a": 1, "b": ["x"], "extra": 99}
    cast_td = cast(raw_td, TD, Rule.BASIC | Rule.IGNORE_EXTRA_KEYS)
    assert cast_td == {"a": 1, "b": ["x"]}
    assert cast_td is not raw_td


def test_cast_default_strict_and_exceptions():
    # Strict default validation rejects subclass / structural mismatches even when obj succeeds
    dt = datetime(2026, 12, 4, 15, 30, 0)
    d = date(2026, 12, 4)
    assert cast("2026-12-04", date, default=d) == d
    with pytest.raises(TypeError):
        cast(d, date, default=dt)

    with pytest.raises(TypeError):
        cast({"name": "Alice", "age": 30}, UserTD, default={"name": "Alice"})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        cast(
            {"name": "Alice", "age": "bad"},
            UserTD,
            default={"name": "Alice", "age": 0, "extra": 1},  # type: ignore[arg-type]
        )

    assert cast("bad", Coord, default=Coord(0, 0)) == Coord(0, 0)
    with pytest.raises(TypeError):
        cast(Coord(1, 2), Coord, default=(0, 0))  # type: ignore[arg-type]

    assert cast("bad", Literal["a", "b"], default="a") == "a"
    with pytest.raises(TypeError):
        cast("a", Literal["a", "b"], default="c")
    with pytest.raises(TypeError):
        cast(1, Literal[1], default=True)

    assert cast(1, None, default=None) is None
    with pytest.raises(TypeError):
        cast(None, None, default=0)

    assert cast(1, tuple[()], default=()) == ()
    with pytest.raises(TypeError):
        cast((), tuple[()], default=(1,))

    assert cast(123, Any, default="x") == 123
    assert cast("42", int, Rule.NONE, default=-1) == -1

    # Unexpected Python errors propagate rather than returning default or ValidationError
    class BrokenBool:
        def __bool__(self) -> bool:
            raise RuntimeError("boom-bool")

    class BrokenStr:
        def __str__(self) -> str:
            raise RuntimeError("boom-str")

    class BrokenMapping(Mapping):
        def __getitem__(self, key: str) -> Any:
            raise RuntimeError("boom-map")

        def __iter__(self):
            return iter(("x",))

        def __len__(self) -> int:
            return 1

    with pytest.raises(RuntimeError, match="boom-bool"):
        validate(BrokenBool(), bool, Rule.ANY_TO_BOOL)
    with pytest.raises(RuntimeError, match="boom-bool"):
        cast(BrokenBool(), bool, Rule.ANY_TO_BOOL, default=False)
    with pytest.raises(RuntimeError, match="boom-str"):
        validate(BrokenStr(), str, Rule.ANY_TO_STR)
    with pytest.raises(RuntimeError, match="boom-str"):
        cast(BrokenStr(), str, Rule.ANY_TO_STR, default="")
    with pytest.raises(RuntimeError, match="boom-map"):
        cast(BrokenMapping(), Point, Rule.BASIC | Rule.IGNORE_EXTRA_KEYS, default=None)

    @dataclass
    class BrokenDefault(Point):
        @property
        def x(self) -> int:  # type: ignore[override]
            raise RuntimeError("boom-default")

        @x.setter
        def x(self, value: int) -> None:
            pass

    with pytest.raises(RuntimeError, match="boom-default"):
        cast(Point(1, 2), Point, default=BrokenDefault(1, 2))


def test_api_signature_and_unsupported_targets():
    with pytest.raises(TypeError):
        validate()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        validate(1)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        validate(1, int, Rule.NONE, 0)  # type: ignore[misc]
    with pytest.raises(TypeError):
        cast()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        cast(1)  # type: ignore[call-arg]

    T = TypeVar("T")
    for bad_typ in (
        callable,
        object(),
        T,
        Generic,
        Protocol,
        _NonRuntimeProtocol,
        Sequence[int],
        Callable[[int], int],
        list[Sequence[int]],
        dict[str, _NonRuntimeProtocol],
        int | _NonRuntimeProtocol,
    ):
        with pytest.raises(TypeError):
            validate(1, bad_typ)
        with pytest.raises(TypeError):
            cast(1, bad_typ)
        with pytest.raises(TypeError):
            cast(1, bad_typ, default=None)


def test_error_spec_names_and_paths():
    # Direct type mismatches for primitives, collections, composites, and stdlib types
    expected_specs = [
        (bool, "bool", "x"),
        (float, "float", "x"),
        (complex, "complex", "x"),
        (bytes, "bytes", 1),
        (bytearray, "bytearray", 1),
        (list, "list", 1),
        (list[int], "list", 1),
        (tuple, "tuple", 1),
        (tuple[int, ...], "tuple", 1),
        (set, "set", 1),
        (set[int], "set", 1),
        (frozenset, "frozenset", 1),
        (frozenset[int], "frozenset", 1),
        (dict, "dict", 1),
        (dict[str, int], "dict", 1),
        (Color, "Color", 1),
        (UserTD, "UserTD", 1),
        (Coord, "Coord", 1),
        (Decimal, "Decimal", "x"),
        (UUID, "UUID", "x"),
        (Path, "Path", 1),
        (datetime, "datetime", "x"),
        (date, "date", "x"),
        (time, "time", "x"),
        (timedelta, "timedelta", "x"),
        (_CustomToken, "_CustomToken", "x"),
    ]
    for typ, label, bad in expected_specs:
        with pytest.raises(ValidationError, match=rf"^Expected {re.escape(label)}, got "):
            cast(bad, typ)

    # format_spec_name in Union formats bare vs parameterized containers and nested types
    sentinel = object()
    union_specs = [
        (bool | float | complex, "bool | float | complex"),
        (bytes | bytearray, "bytes | bytearray"),
        (list | None, "list | None"),
        (list[int] | None, "list[int] | None"),
        (tuple | None, "tuple | None"),
        (tuple[int, ...] | None, "tuple[int, ...] | None"),
        (tuple[()] | None, "tuple[()] | None"),
        (tuple[Any, int] | None, "tuple[Any, int] | None"),
        (set | None, "set | None"),
        (set[int] | None, "set[int] | None"),
        (frozenset | None, "frozenset | None"),
        (frozenset[int] | None, "frozenset[int] | None"),
        (dict | None, "dict | None"),
        (dict[str, int] | None, "dict[str, int] | None"),
        (Color | Literal[1, "a"], "Color | Literal[1, 'a']"),
        (UserTD | Coord, "UserTD | Coord"),
        (Decimal | UUID | Path, "Decimal | UUID | Path"),
        (datetime | date | time | timedelta, "datetime | date | time | timedelta"),
        (_CustomToken | None, "_CustomToken | None"),
    ]
    for typ, label in union_specs:
        with pytest.raises(ValidationError, match=rf"^Expected {re.escape(label)}, got "):
            cast(sentinel, typ)

    # Spec nesting depth > CASTING_SPEC_FORMAT_MAX_DEPTH (4) truncates inner type to '...'
    deep_union = list[list[list[list[int]]]] | None
    with pytest.raises(
        ValidationError,
        match=r"^Expected list\[list\[list\[list\[\.\.\.\]\]\]\] \| None, got int \(1\)$",
    ):
        cast(1, deep_union)

    # Mixed path combinations: [0].y, ['k'].y, meta['k'], <item>[1]
    @dataclass
    class Bag:
        meta: dict[str, int]

    with pytest.raises(ValidationError, match=r"^At \[0\]\.y: Expected int, got str \('bad'\)$"):
        cast([{"x": 1, "y": "bad"}], list[Point])
    with pytest.raises(ValidationError, match=r"^At \['k'\]\.y: Expected int, got str \('bad'\)$"):
        cast({"k": {"x": 1, "y": "bad"}}, dict[str, Point])
    with pytest.raises(ValidationError, match=r"^At meta\['k'\]: Expected int, got str \('bad'\)$"):
        cast({"meta": {"k": "bad"}}, Bag)
    with pytest.raises(ValidationError, match=r"^At <item>\[1\]: Expected int, got str \('bad'\)$"):
        cast({(1, "bad")}, set[tuple[int, int]])

    # Unhashable coerced item / key messages
    with pytest.raises(
        ValidationError,
        match=r"^At <item>: Expected hashable item, got list \(\['a', 'b'\]\)$",
    ):
        cast(["ab"], set[list[str]], Rule.SEQ_TO_SET | Rule.STR_TO_LIST)
    with pytest.raises(
        ValidationError,
        match=r"^At \[key 'ab'\]: Expected hashable key, got list \(\['a', 'b'\]\)$",
    ):
        cast({"ab": 1}, dict[list[str], int], Rule.STR_TO_LIST)

    # Long key repr truncation (> CASTING_KEY_REPR_MAX = 40)
    long_key = "k" * 60
    with pytest.raises(ValidationError) as exc_info:
        cast({long_key: "bad"}, dict[str, int])
    msg = str(exc_info.value)
    assert msg.startswith("At ['kkkk")
    assert "...]: Expected int, got str ('bad')" in msg

    # Broken key __repr__ in both value-failure and key-failure paths
    class BadKey:
        def __repr__(self) -> str:
            raise RuntimeError("boom-key")

    with pytest.raises(
        ValidationError,
        match=r"^At \[<unprintable BadKey>\]: Expected int, got str \('bad'\)$",
    ):
        cast({BadKey(): "bad"}, dict[Any, int])
    with pytest.raises(
        ValidationError,
        match=r"^At \[key <unprintable BadKey>\]: Expected int, got BadKey \(<unprintable BadKey>\)$",
    ):
        cast({BadKey(): 1}, dict[int, int])

    # Deep nesting (> 32 steps) triggers both inline->malloc and malloc->realloc path growth
    nested: dict[str, Any] = {"value": "bad"}
    for _ in range(40):
        nested = {"value": 1, "children": [nested]}
    with pytest.raises(ValidationError) as exc_info:
        cast(nested, Node)
    expected_path = ".".join(["children[0]"] * 40) + ".value"
    assert str(exc_info.value) == f"At {expected_path}: Expected int, got str ('bad')"


def test_strict_dataclass_and_copy_on_change_extended():
    # Deleted dataclass attribute fails strict validate and raises ValidationError on cast
    p = Point(1, 2)
    del p.x
    assert validate(p, Point) is False
    with pytest.raises(ValidationError, match=r"^Missing field 'x'$"):
        cast(p, Point, Rule.NONE)

    # Non-AttributeError property exception propagates in both strict validate and cast
    @dataclass
    class PropDC:
        x: int

        @property
        def x(self) -> int:  # type: ignore[override]
            raise RuntimeError("prop-boom")

        @x.setter
        def x(self, value: int) -> None:
            pass

    prop_obj = PropDC(1)
    with pytest.raises(RuntimeError, match="prop-boom"):
        validate(prop_obj, PropDC)
    with pytest.raises(RuntimeError, match="prop-boom"):
        cast(prop_obj, PropDC, Rule.NONE)

    @dataclass
    class Box:
        items: list[int]
        init_count: int = field(default=0, init=False)

        def __post_init__(self) -> None:
            self.init_count += 1

    dirty_box = Box(["1", "2"])  # type: ignore[list-item]
    rebuilt_box = cast(dirty_box, Box, Rule.BASIC)
    assert rebuilt_box is not dirty_box
    assert rebuilt_box.items == [1, 2]
    assert rebuilt_box.init_count == 1

    # NamedTuple, optional TypedDict, nested dict/list, and set/frozenset copy-on-change
    coord = Coord(1, 2)
    assert cast(coord, Coord, Rule.NONE) is coord
    assert cast(coord, Coord, Rule.BASIC) is coord
    coerced_coord = cast(Coord("1", 2), Coord, Rule.BASIC)  # type: ignore[arg-type]
    assert coerced_coord == coord and coerced_coord is not coord

    opt_td = {"a": 1}
    assert cast(opt_td, OptTD, Rule.NONE) is opt_td
    assert cast(opt_td, OptTD, Rule.BASIC) is opt_td

    inner_ok = [1, 2]
    inner_dirty = [3, "4"]
    outer_ok = {"a": inner_ok}
    assert cast(outer_ok, dict[str, list[int]], Rule.BASIC) is outer_ok
    outer_mixed = {"a": inner_ok, "b": inner_dirty}
    outer_out = cast(outer_mixed, dict[str, list[int]], Rule.BASIC)
    assert outer_out is not outer_mixed
    assert outer_out["a"] is inner_ok
    assert outer_out["b"] == [3, 4] and outer_out["b"] is not inner_dirty

    set_tuples = {(1, 2), (3, 4)}
    assert cast(set_tuples, set[tuple[int, ...]], Rule.BASIC) is set_tuples
    set_mixed = {(1, 2), (3, "4")}
    set_out = cast(set_mixed, set[tuple[int, ...]], Rule.BASIC)
    assert set_out == {(1, 2), (3, 4)} and set_out is not set_mixed

    fset_tuples = frozenset({(1, 2)})
    assert cast(fset_tuples, frozenset[tuple[int, ...]], Rule.BASIC) is fset_tuples

    # Exact primitives and stdlib objects return the same object reference
    exact_samples: list[tuple[Any, Any]] = [
        ("hi", str),
        (b"hi", bytes),
        (bytearray(b"hi"), bytearray),
        (42, int),
        (3.5, float),
        (1 + 2j, complex),
        (Decimal("1.5"), Decimal),
        (UUID("12345678-1234-5678-1234-567812345678"), UUID),
        (Path("/tmp/x"), Path),
        (datetime(2026, 12, 4, 15, 30, 0, tzinfo=timezone.utc), datetime),
        (date(2026, 12, 4), date),
        (time(15, 30, 0), time),
        (timedelta(seconds=5), timedelta),
        (Color.RED, Color),
    ]
    for obj, typ in exact_samples:
        assert cast(obj, typ, Rule.NONE) is obj
        assert cast(obj, typ, Rule.BASIC) is obj
