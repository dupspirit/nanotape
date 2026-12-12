"""Tests for record / structural types: dataclass, TypedDict, NamedTuple."""

from __future__ import annotations

from collections import namedtuple
from dataclasses import InitVar, dataclass, field
import sys
from types import MappingProxyType
from typing import Any, ClassVar, NamedTuple, TypedDict

import pytest

from nanotape.casting import Rule, ValidationError, cast, validate


@dataclass
class Point:
    x: int
    y: int = 0


@dataclass
class KwPoint:
    x: int
    y: int = field(kw_only=True)


@dataclass
class Node:
    value: int
    children: list[Node] = field(default_factory=list)


@dataclass
class Pair:
    a: int
    b: str = "x"


@dataclass
class UserDC:
    name: str
    age: int


class UserTD(TypedDict):
    name: str
    age: int


class _TreeBase(TypedDict):
    value: int


class TreeTD(_TreeBase, total=False):
    child: TreeTD


if sys.version_info >= (3, 11):
    from typing import NotRequired, Required

    class PartialTD(TypedDict, total=False):
        name: Required[str]
        age: int
        nick: NotRequired[str]


class Coord(NamedTuple):
    x: int
    y: int = 0


class NTNode(NamedTuple):
    value: int
    next: NTNode | None = None


LegacyPair = namedtuple("LegacyPair", ["a", "b"], defaults=[10])


def test_dataclass_mapping_and_instance():
    # Strict mode requires an actual dataclass instance (dict/Mapping require Rule.MAP_TO_DATACLASS)
    assert validate({"x": 1, "y": 2}, Point) is False
    assert validate({"x": 1, "y": 2}, Point, Rule.BASIC) is True
    assert validate({"x": 1}, Point, Rule.BASIC) is True
    assert validate({"y": 2}, Point, Rule.BASIC) is False
    assert validate({"x": "1"}, Point) is False
    assert validate({"x": "1"}, Point, Rule.BASIC) is True

    assert cast({"x": 1, "y": 2}, Point) == Point(1, 2)
    assert cast({"x": 5}, Point) == Point(5, 0)
    assert cast({"x": "5", "y": "6"}, Point) == Point(5, 6)

    # Non-dict Mapping
    assert validate(MappingProxyType({"x": 1, "y": 2}), Point) is False
    assert validate(MappingProxyType({"x": 1, "y": 2}), Point, Rule.BASIC) is True
    assert validate(MappingProxyType({"x": "1"}), Point, Rule.BASIC) is True
    assert cast(MappingProxyType({"x": 3, "y": 4}), Point) == Point(3, 4)

    with pytest.raises(ValidationError):
        cast({"x": 1, "y": 2}, Point, Rule.NONE)
    with pytest.raises(ValidationError):
        cast(MappingProxyType({"x": 3, "y": 4}), Point, Rule.NONE)
    with pytest.raises(ValidationError):
        cast({"y": 2}, Point)

    # Valid instance returned directly; dirty instance coerced when rules allow
    p = Point(1, 2)
    assert validate(p, Point) is True
    assert cast(p, Point, Rule.NONE) is p
    dirty = Point("1", "2")  # type: ignore[arg-type]
    assert validate(dirty, Point) is False
    assert validate(dirty, Point, Rule.BASIC) is True
    assert cast(dirty, Point) == Point(1, 2)
    with pytest.raises(ValidationError):
        cast(dirty, Point, Rule.NONE)


def test_dataclass_sequence_iter_and_recursive():
    # Sequence only allowed with Rule.SEQ_TO_DATACLASS, and never for str/bytes
    assert validate([1, 2], Point) is False
    assert validate([1, 2], Point, Rule.BASIC) is True
    assert validate((1,), Point, Rule.BASIC) is True
    assert validate(["1", "2"], Point, Rule.BASIC) is True
    assert validate([1, 2, 3], Point, Rule.BASIC) is False
    assert validate("12", Point, Rule.BASIC) is False

    assert cast([1, 2], Point) == Point(1, 2)
    assert cast(("7",), Point) == Point(7, 0)
    with pytest.raises(ValidationError):
        cast([1, 2], Point, Rule.NONE)
    with pytest.raises(ValidationError):
        cast([1, 2, 3], Point)
    with pytest.raises(ValidationError):
        cast("12", Point)

    # Individual dataclass rules + ITER_TO_DATACLASS exclusions
    assert cast({"a": 1}, Pair, Rule.MAP_TO_DATACLASS) == Pair(1, "x")
    assert cast([1, "y"], Pair, Rule.SEQ_TO_DATACLASS) == Pair(1, "y")
    assert cast((x for x in (1, "y")), Pair, Rule.ITER_TO_DATACLASS) == Pair(1, "y")
    with pytest.raises(ValidationError):
        cast((x for x in (1, "y", "extra")), Pair, Rule.ITER_TO_DATACLASS)
    for bad in ("ab", b"ab", {"a": 1}):
        with pytest.raises(ValidationError):
            cast(bad, Pair, Rule.ITER_TO_DATACLASS)

    # Required kw_only field cannot be satisfied by a positional sequence
    assert validate([1], KwPoint, Rule.BASIC) is False
    assert validate({"x": 1, "y": 2}, KwPoint) is False
    assert validate({"x": 1, "y": 2}, KwPoint, Rule.BASIC) is True
    assert validate(KwPoint(1, y=2), KwPoint) is True
    with pytest.raises(ValidationError):
        cast([1], KwPoint)

    # Recursive dataclass + fresh default_factory per instance
    tree = {"value": 1, "children": [{"value": 2}, {"value": "3", "children": []}]}
    assert validate(tree, Node) is False
    assert validate(tree, Node, Rule.BASIC) is True
    assert validate(Node(1, [Node(2)]), Node) is True

    a = cast({"value": 1, "children": [{"value": "2"}]}, Node)
    b = cast({"value": 10}, Node)
    assert a == Node(1, [Node(2, [])])
    assert b == Node(10, [])
    assert a.children is not b.children


def test_typeddict(assert_aligned):
    # Strict mode
    assert_aligned({"name": "Alice", "age": 30}, UserTD, Rule.NONE, True)
    assert_aligned({"name": "Alice", "age": "30"}, UserTD, Rule.NONE, False)
    assert_aligned({"name": "Alice"}, UserTD, Rule.NONE, False)
    assert_aligned({"name": "Alice", "age": 30, "extra": 99}, UserTD, Rule.NONE, False)
    assert_aligned(MappingProxyType({"name": "Alice", "age": 30}), UserTD, Rule.NONE, False)

    # Basic mode: coerces field values, accepts Mapping, rejects extra keys by default
    assert cast({"name": "Alice", "age": "30"}, UserTD) == {
        "name": "Alice",
        "age": 30,
    }
    assert_aligned({"name": "Alice", "age": "30", "extra": 99}, UserTD, Rule.BASIC, False)
    assert cast(
        {"name": "Alice", "age": "30", "extra": 99},
        UserTD,
        Rule.BASIC | Rule.IGNORE_EXTRA_KEYS,
    ) == {"name": "Alice", "age": 30}
    assert cast(MappingProxyType({"name": "Bob", "age": "25"}), UserTD) == {
        "name": "Bob",
        "age": 25,
    }

    # ITER_TO_DICT (in EXTENDED)
    assert cast([("name", "Eve"), ("age", "20")], UserTD, Rule.EXTENDED) == {
        "name": "Eve",
        "age": 20,
    }
    assert_aligned([("name", "Eve"), ("age", "20")], UserTD, Rule.BASIC, False)

    # Recursive TypedDict (with total=False subclass for optional child)
    tree = {"value": "1", "child": {"value": "2"}}
    assert cast(tree, TreeTD) == {"value": 1, "child": {"value": 2}}
    assert validate({"value": 1, "child": {"value": 2}}, TreeTD) is True
    assert validate({"value": 1}, TreeTD) is True
    assert_aligned({}, TreeTD, Rule.NONE, False)

    # Error path reporting
    with pytest.raises(ValidationError, match=r"At \['age'\]:"):
        cast({"name": "Alice", "age": "bad"}, UserTD)
    with pytest.raises(ValidationError, match=r"Missing required key 'name'"):
        cast({"age": 30}, UserTD)


@pytest.mark.skipif(
    sys.version_info < (3, 11),
    reason="typing.Required and typing.NotRequired require Python 3.11+",
)
def test_typeddict_required_not_required(assert_aligned):
    # total=False + Required / NotRequired
    assert_aligned({"name": "Alice"}, PartialTD, Rule.NONE, True)
    assert_aligned({}, PartialTD, Rule.NONE, False)
    assert cast({"name": "Alice", "age": "40"}, PartialTD) == {
        "name": "Alice",
        "age": 40,
    }
    assert_aligned({"name": "Alice", "nick": 123}, PartialTD, Rule.NONE, False)


def test_typeddict_typing_extensions_fallback(monkeypatch, assert_aligned):
    import types as _types
    from typing import Generic, TypeVar

    T = TypeVar("T")

    class FakeRequired(Generic[T]):
        pass

    class FakeNotRequired(Generic[T]):
        pass

    class FakeTD(dict):
        __annotations__ = {
            "req": FakeRequired[int],
            "opt": FakeNotRequired[str],
        }
        __required_keys__ = frozenset({"req"})
        __optional_keys__ = frozenset({"opt"})

    fake_te = _types.ModuleType("typing_extensions")
    fake_te.Required = FakeRequired  # type: ignore[attr-defined]
    fake_te.NotRequired = FakeNotRequired  # type: ignore[attr-defined]
    fake_te.is_typeddict = lambda tp: tp is FakeTD  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "typing_extensions", fake_te)

    assert cast({"req": "7"}, FakeTD) == {"req": 7}
    assert cast({"req": "7", "opt": "ok"}, FakeTD) == {"req": 7, "opt": "ok"}
    assert_aligned({}, FakeTD, Rule.BASIC, False)
    assert_aligned({"req": 7, "opt": 123}, FakeTD, Rule.NONE, False)


def test_namedtuple(assert_aligned):
    c = Coord(1, 2)
    # Strict mode: exact instance with valid fields
    assert_aligned(c, Coord, Rule.NONE, True)
    assert cast(c, Coord, Rule.NONE) is c
    assert_aligned(Coord("1", 2), Coord, Rule.NONE, False)
    assert_aligned((1, 2), Coord, Rule.NONE, False)
    assert_aligned({"x": 1, "y": 2}, Coord, Rule.NONE, False)

    # Existing instance with coercible field rebuilds instance
    assert cast(Coord("1", "2"), Coord) == Coord(1, 2)

    # SEQ_TO_NAMEDTUPLE (in BASIC)
    assert cast([1, "2"], Coord) == Coord(1, 2)
    assert cast(("3",), Coord) == Coord(3, 0)
    assert_aligned((1, 2, 3), Coord, Rule.BASIC, False)
    assert_aligned((), Coord, Rule.BASIC, False)

    # MAP_TO_NAMEDTUPLE (in BASIC)
    assert cast({"x": "5"}, Coord) == Coord(5, 0)
    assert cast(MappingProxyType({"x": "5", "y": "6"}), Coord) == Coord(5, 6)
    assert_aligned({"y": 6}, Coord, Rule.BASIC, False)

    # ITER_TO_NAMEDTUPLE (in EXTENDED) + exclusions
    assert cast((str(i) for i in (7, 8)), Coord, Rule.EXTENDED) == Coord(7, 8)
    assert_aligned((i for i in (7, 8)), Coord, Rule.BASIC, False)
    for bad in ("12", b"12", bytearray(b"12"), {"x": 1}):
        with pytest.raises(ValidationError):
            cast(bad, Coord, Rule.ITER_TO_NAMEDTUPLE)

    # collections.namedtuple (untyped fields default to Any)
    assert cast([1], LegacyPair) == LegacyPair(1, 10)
    assert validate(LegacyPair("a", "b"), LegacyPair) is True

    # Recursive NamedTuple
    node = cast({"value": "1", "next": ["2"]}, NTNode)
    assert node == NTNode(1, NTNode(2, None))
    assert validate(node, NTNode) is True

    # Error path reporting
    with pytest.raises(ValidationError, match=r"At y:"):
        cast({"x": 1, "y": "bad"}, Coord)


def test_ignore_extra_keys_rule_and_precedence(assert_aligned):
    # Extra keys rejected in NONE, BASIC, and EXTENDED for TypedDict, dataclass, and NamedTuple
    for typ, payload in (
        (UserTD, {"name": "Alice", "age": 30, "extra": 1}),
        (UserDC, {"name": "Alice", "age": 30, "extra": 1}),
        (Coord, {"x": 1, "y": 2, "extra": 3}),
    ):
        assert_aligned(payload, typ, Rule.BASIC, False)
        assert_aligned(MappingProxyType(payload), typ, Rule.BASIC, False)
        assert_aligned(payload, typ, Rule.EXTENDED, False)
        assert_aligned(MappingProxyType(payload), typ, Rule.EXTENDED, False)
        assert_aligned(payload, typ, Rule.BASIC | Rule.IGNORE_EXTRA_KEYS, True)
        assert_aligned(payload, typ, Rule.EXTENDED | Rule.IGNORE_EXTRA_KEYS, True)
        assert_aligned(MappingProxyType(payload), typ, Rule.EXTENDED | Rule.IGNORE_EXTRA_KEYS, True)
        assert_aligned(payload, typ, Rule.ALL, True)

    assert cast(
        {"name": "Alice", "age": "30", "extra": 1}, UserDC, Rule.EXTENDED | Rule.IGNORE_EXTRA_KEYS
    ) == UserDC("Alice", 30)
    assert cast({"x": "1", "extra": 9}, Coord, Rule.EXTENDED | Rule.IGNORE_EXTRA_KEYS) == Coord(
        1, 0
    )
    assert cast(
        [("name", "Eve"), ("age", "20"), ("extra", 1)],
        UserTD,
        Rule.EXTENDED | Rule.IGNORE_EXTRA_KEYS,
    ) == {
        "name": "Eve",
        "age": 20,
    }
    assert_aligned(
        [("name", "Eve"), ("age", "20"), ("extra", 1)],
        UserTD,
        Rule.BASIC | Rule.ITER_TO_DICT,
        False,
    )

    # First precedence: extra key error fires before field value errors or missing required keys
    for typ, bad_payload in (
        (UserTD, {"age": "not-an-int", "extra": 1}),
        (UserDC, {"age": "not-an-int", "extra": 1}),
        (Coord, {"y": "not-an-int", "extra": 1}),
    ):
        with pytest.raises(ValidationError, match=r"Unexpected key 'extra'"):
            cast(bad_payload, typ, Rule.BASIC)
        with pytest.raises(ValidationError, match=r"Unexpected key 'extra'"):
            cast(MappingProxyType(bad_payload), typ, Rule.BASIC)


class _NestedInnerTD(TypedDict):
    x: int
    tags: list[str]


class _NestedOuterTD(TypedDict):
    inner: _NestedInnerTD
    label: str


class _PairOfPairsTD(TypedDict):
    first: tuple[str, int]
    second: tuple[str, int]


def test_dataclass_to_dict_and_typeddict(assert_aligned):
    @dataclass
    class Inner:
        x: int
        tags: list[str]

    @dataclass
    class Outer:
        inner: Inner
        label: str

    @dataclass(frozen=True, slots=True)
    class Slotted:
        a: int
        b: str
        c: int = field(init=False, default=99)
        kind: ClassVar[str] = "slotted"
        seed: InitVar[int] = 0

    @dataclass
    class UnsetInitFalse:
        a: int
        computed: int = field(init=False)

    @dataclass
    class EmptyDC:
        pass

    tags = ["a", "b"]
    inner = Inner(1, tags)
    outer = Outer(inner, "root")

    # Requires DATACLASS_TO_DICT (in EXTENDED, not BASIC/NONE)
    assert_aligned(inner, dict, Rule.NONE, False)
    assert_aligned(inner, dict, Rule.BASIC, False)
    assert_aligned(inner, dict, Rule.DATACLASS_TO_DICT, True)
    assert_aligned(inner, dict, Rule.EXTENDED, True)

    # Option A: plain dict / dict[str, Any] does not recurse into Any values or deepcopy
    shallow = cast(outer, dict, Rule.DATACLASS_TO_DICT)
    assert shallow == {"inner": inner, "label": "root"}
    assert shallow["inner"] is inner

    inner_dict = cast(inner, dict[str, Any], Rule.DATACLASS_TO_DICT)
    assert inner_dict == {"x": 1, "tags": tags}
    assert inner_dict["tags"] is tags

    # Typed targets drive nested conversion and value coercion
    nested_dict = cast(
        Outer(Inner("2", ("x",)), "root"),  # type: ignore[arg-type]
        dict[str, Any],
        Rule.DATACLASS_TO_DICT,
    )
    assert isinstance(nested_dict["inner"], Inner)

    nested_td = cast(outer, _NestedOuterTD, Rule.DATACLASS_TO_DICT)
    assert nested_td == {"inner": {"x": 1, "tags": ["a", "b"]}, "label": "root"}
    assert nested_td["inner"]["tags"] is tags

    assert cast(Point(1, 2), dict[str, int], Rule.DATACLASS_TO_DICT) == {"x": 1, "y": 2}
    assert cast(Point("1", "2"), dict[str, int], Rule.EXTENDED) == {"x": 1, "y": 2}  # type: ignore[arg-type]
    assert cast(EmptyDC(), dict, Rule.DATACLASS_TO_DICT) == {}

    # slots=True, init=False included, ClassVar & InitVar excluded
    assert cast(Slotted(1, "hi", seed=7), dict, Rule.DATACLASS_TO_DICT) == {
        "a": 1,
        "b": "hi",
        "c": 99,
    }

    # Unset init=False field fails cleanly with ValidationError (aligned with validate)
    unset = UnsetInitFalse(1)
    assert_aligned(unset, dict, Rule.DATACLASS_TO_DICT, False)
    with pytest.raises(ValidationError, match=r"Missing field 'computed'"):
        cast(unset, dict, Rule.DATACLASS_TO_DICT)

    # Dataclass class (not instance) is rejected; key type mismatches and TypedDict extra keys
    assert_aligned(Point, dict, Rule.DATACLASS_TO_DICT, False)
    assert_aligned(Point(1, 2), dict[int, int], Rule.DATACLASS_TO_DICT, False)
    with pytest.raises(ValidationError, match=r"At \['y'\]: Expected int"):
        cast(Point(1, "bad"), dict[str, int], Rule.DATACLASS_TO_DICT)  # type: ignore[arg-type]

    assert_aligned(UserDC("Alice", 30), UserTD, Rule.BASIC, False)
    assert cast(UserDC("Alice", 30), UserTD, Rule.DATACLASS_TO_DICT) == {
        "name": "Alice",
        "age": 30,
    }
    assert_aligned(Slotted(1, "hi"), UserTD, Rule.DATACLASS_TO_DICT, False)

    @dataclass
    class ExtraUserDC:
        name: str
        age: int
        extra: int = 0

    assert_aligned(ExtraUserDC("Alice", 30, 1), UserTD, Rule.DATACLASS_TO_DICT, False)
    assert cast(
        ExtraUserDC("Alice", 30, 1),
        UserTD,
        Rule.DATACLASS_TO_DICT | Rule.IGNORE_EXTRA_KEYS,
    ) == {"name": "Alice", "age": 30}


def test_namedtuple_to_dict_and_typeddict(assert_aligned):
    class InnerNT(NamedTuple):
        x: int
        tags: list[str]

    class OuterNT(NamedTuple):
        inner: InnerNT
        label: str

    class EmptyNT(NamedTuple):
        pass

    class PairOfPairs(NamedTuple):
        first: tuple[str, int]
        second: tuple[str, int]

    class FakeTuple(tuple):
        _fields = ("only_one",)

    class BadFieldsTuple(tuple):
        _fields = ("a", 123)

    tags = ["dev"]
    inner = InnerNT(1, tags)
    outer = OuterNT(inner, "top")

    # Requires NAMEDTUPLE_TO_DICT (in EXTENDED, not BASIC/NONE)
    assert_aligned(inner, dict, Rule.NONE, False)
    assert_aligned(inner, dict, Rule.BASIC, False)
    assert_aligned(inner, dict, Rule.NAMEDTUPLE_TO_DICT, True)
    assert_aligned(inner, dict, Rule.EXTENDED, True)

    # Option A: plain dict / Any stays shallow and reuses references
    shallow = cast(outer, dict, Rule.NAMEDTUPLE_TO_DICT)
    assert shallow == {"inner": inner, "label": "top"}
    assert shallow["inner"] is inner

    inner_dict = cast(inner, dict, Rule.NAMEDTUPLE_TO_DICT)
    assert inner_dict == {"x": 1, "tags": tags}
    assert inner_dict["tags"] is tags

    # Typed target drives nested NamedTuple -> dict conversion
    nested_td = cast(outer, _NestedOuterTD, Rule.NAMEDTUPLE_TO_DICT)
    assert nested_td == {"inner": {"x": 1, "tags": ["dev"]}, "label": "top"}
    assert nested_td["inner"]["tags"] is tags

    assert cast(Coord(1, 2), dict[str, int], Rule.NAMEDTUPLE_TO_DICT) == {"x": 1, "y": 2}
    assert cast(LegacyPair(1, 2), dict[str, int], Rule.NAMEDTUPLE_TO_DICT) == {"a": 1, "b": 2}
    assert cast(EmptyNT(), dict, Rule.NAMEDTUPLE_TO_DICT) == {}

    # Precedence: NAMEDTUPLE_TO_DICT wins over ITER_TO_DICT on 2-field NamedTuple of 2-tuples
    pop = PairOfPairs(("k1", 1), ("k2", 2))
    assert cast(pop, dict, Rule.EXTENDED) == {"first": ("k1", 1), "second": ("k2", 2)}
    assert cast(pop, dict, Rule.ITER_TO_DICT) == {"k1": 1, "k2": 2}
    assert cast(pop, _PairOfPairsTD, Rule.EXTENDED) == {"first": ("k1", 1), "second": ("k2", 2)}

    # Rejects NamedTuple class, plain tuple, and invalid tuple subclasses
    assert_aligned(Coord, dict, Rule.NAMEDTUPLE_TO_DICT, False)
    assert_aligned((1, 2), dict, Rule.NAMEDTUPLE_TO_DICT, False)
    assert_aligned(FakeTuple((1, 2)), dict, Rule.NAMEDTUPLE_TO_DICT, False)
    assert_aligned(BadFieldsTuple((1, 2)), dict, Rule.NAMEDTUPLE_TO_DICT, False)

    # Key/value errors and IGNORE_EXTRA_KEYS with TypedDict
    assert_aligned(Coord(1, 2), dict[int, int], Rule.NAMEDTUPLE_TO_DICT, False)
    with pytest.raises(ValidationError, match=r"At \['y'\]: Expected int"):
        cast(Coord(1, "bad"), dict[str, int], Rule.NAMEDTUPLE_TO_DICT)  # type: ignore[arg-type]

    class ExtraUserNT(NamedTuple):
        name: str
        age: int
        extra: int = 0

    assert_aligned(ExtraUserNT("Bob", 25, 1), UserTD, Rule.NAMEDTUPLE_TO_DICT, False)
    assert cast(
        ExtraUserNT("Bob", 25, 1),
        UserTD,
        Rule.NAMEDTUPLE_TO_DICT | Rule.IGNORE_EXTRA_KEYS,
    ) == {"name": "Bob", "age": 25}

