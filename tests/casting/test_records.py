"""Tests for record / structural types: dataclass, TypedDict, NamedTuple."""

from __future__ import annotations

from collections import namedtuple
from dataclasses import InitVar, dataclass, field
from enum import Enum
import sys
from types import MappingProxyType
from typing import Annotated, Any, ClassVar, Literal, NamedTuple, TypedDict

import pytest

from nanotape.casting import Gt, MaxLen, Predicate, Rule, ValidationError, cast, validate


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


class _NullableValEnum(Enum):
    EMPTY = None
    ACTIVE = "active"


def _pred_boom(_v: Any) -> bool:
    raise RuntimeError("pred-boom")


@dataclass
class _BadNoneDefault:
    id: int
    score: int = None  # type: ignore[assignment]


def test_none_to_default_dataclass_and_namedtuple(assert_aligned):
    @dataclass
    class User:
        id: int
        privileges: list[str] = field(default_factory=list)
        role: str = field(default="member", kw_only=True)

    @dataclass
    class Row:
        a: int
        b: int = 10
        c: int = 20

    @dataclass
    class NullableFields:
        opt: list[str] | None = field(default_factory=list)
        anything: Any = "default"
        lit_none: Literal[None, "a"] = "a"
        lit_str: Literal["a", "b"] = "a"

    @dataclass
    class ConstrainedFields:
        tags: Annotated[list[str], MaxLen(5)] = field(default_factory=list)
        non_null_any: Annotated[Any, Predicate(lambda v: v is not None)] = "fallback"

    @dataclass
    class PrecedenceDC:
        label: str = "guest"
        enabled: bool = True

    @dataclass
    class EnumFieldDC:
        status: _NullableValEnum = _NullableValEnum.ACTIVE

    class RowNT(NamedTuple):
        a: int
        b: int = 10
        c: int = 20

    class OptionalTD(TypedDict, total=False):
        id: int
        privileges: list[str]

    basic_ntd = Rule.BASIC | Rule.NONE_TO_DEFAULT
    ext_ntd = Rule.EXTENDED | Rule.NONE_TO_DEFAULT

    # Off in NONE, BASIC, EXTENDED, UNSAFE; on with NONE_TO_DEFAULT and ALL
    for off_rules in (Rule.NONE, Rule.BASIC, Rule.EXTENDED, Rule.UNSAFE):
        assert_aligned({"id": 1, "privileges": None}, User, off_rules, False)
        assert_aligned([1, None], Row, off_rules, False)
        assert_aligned(User(1, None), User, off_rules, False)  # type: ignore[arg-type]
        assert_aligned(Coord(1, None), Coord, off_rules, False)  # type: ignore[arg-type]

    # Mapping inputs (dict & MappingProxyType) + kw_only + fresh default_factory per call
    u1 = cast({"id": "1", "privileges": None, "role": None}, User, basic_ntd)
    u2 = cast(MappingProxyType({"id": 2, "privileges": None}), User, basic_ntd)
    assert u1 == User(1, [], role="member")
    assert u2 == User(2, [], role="member")
    assert u1.privileges is not u2.privileges
    assert validate(u1, User) is True
    assert_aligned({"id": 1, "privileges": None, "role": None}, User, basic_ntd, True)
    assert_aligned({"id": 1, "privileges": None}, User, Rule.ALL, True)

    # Sequence & iterable inputs including middle positional None and arity checks
    assert cast([1, None, 3], Row, basic_ntd) == Row(1, 10, 3)
    assert cast((1, None), Row, basic_ntd) == Row(1, 10, 20)
    assert cast((x for x in (1, None, 3)), Row, ext_ntd) == Row(1, 10, 3)
    assert_aligned([1, None, 3, 4], Row, basic_ntd, False)
    assert_aligned((x for x in (1, None, 3, 4)), Row, ext_ntd, False)

    # NamedTuple: mapping, sequence, iterable, and dirty/clean instances
    assert cast({"a": "1", "b": None}, RowNT, basic_ntd) == RowNT(1, 10, 20)
    assert cast(MappingProxyType({"a": 1, "b": None, "c": None}), RowNT, basic_ntd) == RowNT(
        1, 10, 20
    )
    assert cast([1, None, 3], RowNT, basic_ntd) == RowNT(1, 10, 3)
    assert cast((1, None), RowNT, basic_ntd) == RowNT(1, 10, 20)
    assert cast((x for x in (1, None, 3)), RowNT, ext_ntd) == RowNT(1, 10, 3)
    assert_aligned([1, None, 3, 4], RowNT, basic_ntd, False)
    assert cast(Coord(1, None), Coord, Rule.NONE_TO_DEFAULT) == Coord(1, 0)  # type: ignore[arg-type]
    assert_aligned(Coord(1, None), Coord, Rule.NONE_TO_DEFAULT, True)  # type: ignore[arg-type]
    clean_coord = Coord(1, 2)
    assert cast(clean_coord, Coord, Rule.NONE_TO_DEFAULT) is clean_coord

    # Dirty dataclass instance works with NONE_TO_DEFAULT alone; clean instance preserves identity
    dirty_user = User(1, None, role=None)  # type: ignore[arg-type]
    fixed_user = cast(dirty_user, User, Rule.NONE_TO_DEFAULT)
    assert fixed_user == User(1, [], role="member")
    assert validate(fixed_user, User) is True
    assert cast(fixed_user, User, Rule.NONE_TO_DEFAULT) is fixed_user
    assert_aligned(dirty_user, User, Rule.NONE_TO_DEFAULT, True)

    # Fields that strictly accept None preserve None; non-nullable Literal omits None
    nf = cast(
        {"opt": None, "anything": None, "lit_none": None, "lit_str": None},
        NullableFields,
        basic_ntd,
    )
    assert nf == NullableFields(opt=None, anything=None, lit_none=None, lit_str="a")

    # Untyped collections.namedtuple fields default to Any (accepts None), so None is preserved
    assert cast([1, None], LegacyPair, basic_ntd) == LegacyPair(1, None)
    assert cast(LegacyPair(1, None), LegacyPair, Rule.NONE_TO_DEFAULT) == LegacyPair(1, None)

    # Annotated constraints: rejected None omits to default; predicate exceptions propagate
    assert cast({"tags": None, "non_null_any": None}, ConstrainedFields, basic_ntd) == (
        ConstrainedFields([], "fallback")
    )

    @dataclass
    class ExplodingPredDC:
        x: Annotated[Any, Predicate(_pred_boom)] = "ok"

    with pytest.raises(RuntimeError, match="pred-boom"):
        cast({"x": None}, ExplodingPredDC, basic_ntd)

    # Required fields without defaults fail with type mismatch (not missing required field)
    assert_aligned({"id": None}, User, basic_ntd, False)
    with pytest.raises(ValidationError, match=r"At id: Expected int, got NoneType"):
        cast({"id": None}, User, basic_ntd)
    assert_aligned([None], Row, basic_ntd, False)
    assert_aligned(User(None, []), User, Rule.NONE_TO_DEFAULT, False)  # type: ignore[arg-type]

    # Precedence: NONE_TO_DEFAULT beats ANY_TO_STR, ANY_TO_BOOL, and VALUE_TO_ENUM
    assert cast({"label": None, "enabled": None}, PrecedenceDC, Rule.ALL) == PrecedenceDC(
        label="guest", enabled=True
    )
    assert cast(
        {"label": None, "enabled": None},
        PrecedenceDC,
        Rule.BASIC | Rule.UNSAFE | Rule.NONE_TO_DEFAULT,
    ) == PrecedenceDC(label="guest", enabled=True)
    assert cast({"status": None}, EnumFieldDC, basic_ntd) == EnumFieldDC(_NullableValEnum.ACTIVE)

    # Extra keys still rejected first when IGNORE_EXTRA_KEYS is off (even if value is None)
    with pytest.raises(ValidationError, match=r"Unexpected key 'extra'"):
        cast({"id": 1, "extra": None}, User, basic_ntd)
    assert cast(
        {"id": 1, "privileges": None, "extra": None},
        User,
        basic_ntd | Rule.IGNORE_EXTRA_KEYS,
    ) == User(1, [], role="member")

    # No multi-hop chaining from EMPTY_STR_TO_NONE or ENUM_TO_VALUE
    assert_aligned(
        {"id": 1, "privileges": ""},
        User,
        basic_ntd | Rule.EMPTY_STR_TO_NONE,
        False,
    )
    assert_aligned(
        {"a": 1, "b": _NullableValEnum.EMPTY},
        Row,
        basic_ntd,
        False,
    )

    # TypedDict is unaffected by NONE_TO_DEFAULT
    assert_aligned({"id": 1, "privileges": None}, OptionalTD, basic_ntd, False)
    assert_aligned({"id": 1, "privileges": None}, OptionalTD, Rule.ALL, False)


def test_record_omitted_default_strict_validation(assert_aligned):
    @dataclass
    class BadStrDefault:
        id: int
        score: int = "42"  # type: ignore[assignment]

    @dataclass
    class BadFactoryDefault:
        id: int
        tags: list[str] = field(default_factory=lambda: None)  # type: ignore[assignment,return-value]

    @dataclass
    class BadKwOnlyDefault:
        id: int
        score: int = field(default=None, kw_only=True)  # type: ignore[assignment]

    @dataclass
    class BadConstraintDefault:
        id: int
        count: Annotated[int, Gt(0)] = 0

    @dataclass
    class BadListDefault:
        id: int
        tags: list[str] = field(default_factory=lambda: [123])  # type: ignore[list-item]

    @dataclass
    class OuterBad:
        inner: _BadNoneDefault

    @dataclass
    class ComputedSentinel:
        id: int
        slug: str = None  # type: ignore[assignment]

        def __post_init__(self) -> None:
            if self.slug is None:
                self.slug = f"user-{self.id}"

    @dataclass
    class DeletingPostInit:
        id: int
        score: int = field(default_factory=lambda: 1)

        def __post_init__(self) -> None:
            del self.score

    class BadNT(NamedTuple):
        id: int
        score: int = None  # type: ignore[assignment]

    basic_ntd = Rule.BASIC | Rule.NONE_TO_DEFAULT
    ext_ntd = Rule.EXTENDED | Rule.NONE_TO_DEFAULT

    # Mistyped None default rejected consistently on omission, NONE_TO_DEFAULT, and dirty instance
    for payload, rules in (
        ({"id": 1}, Rule.BASIC),
        ({"id": 1}, basic_ntd),
        ({"id": 1, "score": None}, basic_ntd),
        ([1], Rule.BASIC),
        ([1, None], basic_ntd),
        ((1,), Rule.BASIC),
        ((1, None), basic_ntd),
        (_BadNoneDefault(1, None), Rule.NONE_TO_DEFAULT),  # type: ignore[arg-type]
    ):
        assert_aligned(payload, _BadNoneDefault, rules, False)
        with pytest.raises(
            ValidationError,
            match=r"At score: Invalid default on _BadNoneDefault: Expected int, got NoneType",
        ):
            cast(payload, _BadNoneDefault, rules)

    assert_aligned((x for x in (1,)), _BadNoneDefault, Rule.EXTENDED, False)
    assert_aligned((x for x in (1, None)), _BadNoneDefault, ext_ntd, False)

    # Valid explicit values on classes with mistyped defaults still succeed
    valid_bad = _BadNoneDefault(1, 99)
    assert_aligned(valid_bad, _BadNoneDefault, Rule.NONE, True)
    assert cast(valid_bad, _BadNoneDefault, Rule.NONE_TO_DEFAULT) is valid_bad
    assert cast({"id": "1", "score": "99"}, _BadNoneDefault, basic_ntd) == valid_bad

    # Mistyped coercible str default is NOT coerced; rejected strictly under Rule.NONE
    assert_aligned({"id": 1}, BadStrDefault, Rule.BASIC, False)
    assert_aligned({"id": 1, "score": None}, BadStrDefault, basic_ntd, False)
    with pytest.raises(
        ValidationError,
        match=r"At score: Invalid default on BadStrDefault: Expected int, got str",
    ):
        cast({"id": 1}, BadStrDefault)

    # Mistyped default_factory, kw_only default, nested default container, and constraint default
    assert_aligned({"id": 1}, BadFactoryDefault, Rule.BASIC, False)
    assert_aligned({"id": 1, "tags": None}, BadFactoryDefault, basic_ntd, False)
    assert_aligned([1], BadKwOnlyDefault, Rule.BASIC, False)
    assert_aligned({"id": 1}, BadKwOnlyDefault, Rule.BASIC, False)
    assert_aligned({"id": 1, "score": None}, BadKwOnlyDefault, basic_ntd, False)
    assert_aligned({"id": 1}, BadListDefault, Rule.BASIC, False)
    with pytest.raises(
        ValidationError,
        match=r"At tags\[0\]: Invalid default on BadListDefault: Expected str, got int \(123\)",
    ):
        cast({"id": 1}, BadListDefault)
    assert_aligned({"id": 1}, BadConstraintDefault, Rule.BASIC, False)
    assert_aligned({"id": 1, "count": None}, BadConstraintDefault, basic_ntd, False)
    with pytest.raises(
        ValidationError,
        match=r"At count: Invalid default on BadConstraintDefault: Value 0 must be > 0",
    ):
        cast({"id": 1, "count": None}, BadConstraintDefault, basic_ntd)

    # Nested error path formatting
    with pytest.raises(
        ValidationError,
        match=r"At inner\.score: Invalid default on _BadNoneDefault: Expected int, got NoneType",
    ):
        cast({"inner": {"id": 1}}, OuterBad)

    # NamedTuple with mistyped default
    for payload, rules in (
        ({"id": 1}, Rule.BASIC),
        ({"id": 1, "score": None}, basic_ntd),
        ([1], Rule.BASIC),
        ([1, None], basic_ntd),
        (BadNT(1, None), Rule.NONE_TO_DEFAULT),  # type: ignore[arg-type]
    ):
        assert_aligned(payload, BadNT, rules, False)
        with pytest.raises(
            ValidationError,
            match=r"At score: Invalid default on BadNT: Expected int, got NoneType",
        ):
            cast(payload, BadNT, rules)
    assert cast({"id": 1, "score": 5}, BadNT) == BadNT(1, 5)

    # __post_init__ sentinel resolving None -> valid str succeeds and converges
    for payload, rules in (
        ({"id": 1}, Rule.BASIC),
        ({"id": 1, "slug": None}, basic_ntd),
        ([1], Rule.BASIC),
        ([1, None], basic_ntd),
        (ComputedSentinel(1, None), Rule.NONE_TO_DEFAULT),  # type: ignore[arg-type]
    ):
        assert_aligned(payload, ComputedSentinel, rules, True)
        res = cast(payload, ComputedSentinel, rules)
        assert res == ComputedSentinel(1, "user-1")
        assert validate(res, ComputedSentinel) is True
        assert cast(res, ComputedSentinel, Rule.NONE_TO_DEFAULT) is res

    # __post_init__ deleting an omitted init field fails cleanly with structural default error
    assert_aligned({"id": 1}, DeletingPostInit, Rule.BASIC, False)
    with pytest.raises(
        ValidationError,
        match=r"At score: Invalid default on DeletingPostInit: Missing field 'score'",
    ):
        cast({"id": 1}, DeletingPostInit)

