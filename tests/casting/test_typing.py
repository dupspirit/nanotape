"""Tests for typing constructs and Enum: Union, Optional, Annotated, NewType, Literal, Enum."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum, Flag, IntEnum, IntFlag
from types import MappingProxyType
from typing import (
    Annotated,
    Any,
    Dict,
    FrozenSet,
    List,
    Literal,
    NewType,
    Optional,
    Set,
    Tuple,
    Union,
)

import pytest

from nanotape.casting import Rule, ValidationError, cast, validate

UserId = NewType("UserId", int)
AdminId = NewType("AdminId", UserId)


@dataclass
class Point:
    x: int
    y: int


NumUnion = NewType("NumUnion", int | float)
IntOrStr = NewType("IntOrStr", int | str)
IntList = NewType("IntList", list[int])
PointAlias = NewType("PointAlias", Point)


class Color(Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"


class Status(IntEnum):
    OK = 200
    NOT_FOUND = 404


class Overlap(Enum):
    A = "B"
    B = "A"


class Perm(Flag):
    READ = 1
    WRITE = 2


class IntPerm(IntFlag):
    READ = 1
    WRITE = 2


class StrColor(str, Enum):
    RED = "red"
    BLUE = "blue"


class CustomMixin:
    def tag(self) -> str:
        return "custom"


class CustomMixinEnum(CustomMixin, Enum):
    ALPHA = "alpha"
    BETA = "beta"


class BadEq(Enum):
    A = 1
    B = 2

    def __eq__(self, other: object) -> bool:
        raise RuntimeError("eq boom")

    __hash__ = Enum.__hash__


class BrokenMissingEnum(Enum):
    OK = "ok"

    @classmethod
    def _missing_(cls, value: object) -> object:
        raise RuntimeError("missing boom")


class MyInt(int):
    pass


def test_unions(assert_aligned):
    assert_aligned("hi", Union[int, str], Rule.NONE, True)
    assert_aligned(3.14, int | str, Rule.NONE, False)
    assert_aligned(3.0, int | str, Rule.BASIC, True)

    assert_aligned(None, Optional[int], Rule.NONE, True)
    assert_aligned(1, Optional[int], Rule.NONE, True)
    assert_aligned("1", Optional[int], Rule.NONE, False)
    assert cast("1", Optional[int]) == 1
    assert cast(None, Optional[int]) is None
    assert cast(3.0, int | None) == 3

    with pytest.raises(ValidationError, match=r"Expected int \| str, got float"):
        cast(3.14, int | str, Rule.BASIC)


def test_union_exact_pass_precedence():
    # Exact pass runs first in unions, even when coercion rules could match an earlier branch.
    res_int = cast(42, str | int, Rule.ALL)
    assert res_int == 42 and type(res_int) is int

    res_str = cast("42", int | str, Rule.ALL)
    assert res_str == "42" and type(res_str) is str

    # bool vs int: exact pass keeps bool in int | bool and int in bool | int.
    res_bool = cast(True, int | bool, Rule.ALL)
    assert res_bool is True and type(res_bool) is bool

    res_one = cast(1, bool | int, Rule.ALL)
    assert res_one == 1 and type(res_one) is int

    # datetime vs date: exact pass keeps datetime in date | datetime and date in datetime | date.
    dt = datetime(2024, 1, 2, 3, 4, 5)
    assert cast(dt, date | datetime, Rule.ALL) is dt
    d = date(2024, 1, 2)
    assert cast(d, datetime | date, Rule.ALL) is d

    # Exact container match preserves object identity rather than coercing into an earlier branch.
    nums = [1, 2, 3]
    assert cast(nums, list[str] | list[int], Rule.ALL) is nums

    # object (SPEC_ANY) matches in exact pass before coercion runs on earlier branches.
    assert cast("42", int | object, Rule.BASIC) == "42"


def test_union_coercion_order_and_nesting(assert_aligned):
    # Coercion pass follows declared branch order (must not collide in spec cache).
    r1 = cast("42", int | float, Rule.BASIC)
    assert r1 == 42 and type(r1) is int

    r2 = cast("42", float | int, Rule.BASIC)
    assert r2 == 42.0 and type(r2) is float

    r3 = cast("42", Union[int, float], Rule.BASIC)
    assert r3 == 42 and type(r3) is int
    r4 = cast("42", Union[float, int], Rule.BASIC)
    assert r4 == 42.0 and type(r4) is float

    # Branch order is preserved when unions are nested inside GenericAlias.
    l1 = cast(["42"], list[int | float], Rule.BASIC)
    assert l1 == [42] and type(l1[0]) is int
    l2 = cast(["42"], list[float | int], Rule.BASIC)
    assert l2 == [42.0] and type(l2[0]) is float

    d1 = cast({"k": "42"}, dict[str, int | float], Rule.BASIC)
    assert d1 == {"k": 42} and type(d1["k"]) is int
    d2 = cast({"k": "42"}, dict[str, float | int], Rule.BASIC)
    assert d2 == {"k": 42.0} and type(d2["k"]) is float

    # Nested unions via NewType (not flattened by Python's typing machinery).
    assert_aligned(1, NumUnion | str, Rule.NONE, True)
    assert_aligned(1.5, NumUnion | str, Rule.NONE, True)
    assert_aligned("hi", NumUnion | str, Rule.NONE, True)
    assert_aligned(b"hi", NumUnion | str, Rule.NONE, False)

    # Exact match on outer branch beats coercion into nested inner union.
    assert cast(3.5, IntOrStr | float, Rule.ALL) == 3.5
    assert type(cast(3.5, IntOrStr | float, Rule.ALL)) is float

    # Coercion descends into nested union in declared order.
    nested_int = cast("42", NumUnion | list[int], Rule.BASIC)
    assert nested_int == 42 and type(nested_int) is int
    nested_float = cast("3.5", NumUnion | list[int], Rule.BASIC)
    assert nested_float == 3.5 and type(nested_float) is float


def test_union_exception_propagation():
    # Pass 1 exception propagates without falling through to later branches (even Any).
    with pytest.raises(RuntimeError, match="eq boom"):
        validate(BadEq.B, Literal[BadEq.A] | Any, Rule.NONE)
    with pytest.raises(RuntimeError, match="eq boom"):
        cast(BadEq.B, Literal[BadEq.A] | Any, Rule.BASIC)

    # Pass 2 exception propagates without falling through to later coercible branches.
    with pytest.raises(RuntimeError, match="missing boom"):
        validate("42", BrokenMissingEnum | int, Rule.BASIC)
    with pytest.raises(RuntimeError, match="missing boom"):
        cast("42", BrokenMissingEnum | int, Rule.BASIC)


def test_annotated_and_newtype(assert_aligned):
    # Annotated unwraps metadata, including nested Annotated.
    assert_aligned(42, Annotated[int, "meta"], Rule.NONE, True)
    assert_aligned("42", Annotated[int, "meta"], Rule.NONE, False)
    assert cast("42", Annotated[Annotated[int, "inner"], "outer"]) == 42

    InnerAnn = NewType("InnerAnn", Annotated[int, "m1"])
    assert cast("42", Annotated[InnerAnn, "m2"]) == 42
    assert cast(["1", "2"], list[Annotated[int, "id"]]) == [1, 2]

    # Unhashable metadata bypasses spec cache in casting_resolve_spec; repeated calls stay valid.
    unhashable_ann = Annotated[int, {"min": 0}]
    unhashable_list = list[Annotated[int, ["tag"]]]
    for _ in range(3):
        assert_aligned(42, unhashable_ann, Rule.NONE, True)
        assert_aligned("42", unhashable_ann, Rule.NONE, False)
        assert cast("42", unhashable_ann) == 42
        assert cast(("1", "2"), unhashable_list) == [1, 2]

    # NewType unwraps transitively and over Union, collections, and dataclass.
    assert_aligned(7, UserId, Rule.NONE, True)
    assert_aligned("7", UserId, Rule.NONE, False)
    assert cast("7", UserId) == 7
    assert cast("9", AdminId) == 9
    assert cast(("1", "2"), list[Annotated[AdminId, "nested"]]) == [1, 2]

    assert cast("3.5", NumUnion) == 3.5
    assert cast(("1", "2"), IntList) == [1, 2]
    assert_aligned([1, 2], IntList, Rule.NONE, True)
    assert cast({"x": "1", "y": "2"}, PointAlias) == Point(1, 2)
    assert_aligned(Point(1, 2), PointAlias, Rule.NONE, True)


def test_object_primitive(assert_aligned):
    sentinel = object()
    for val in (None, 42, "hi", sentinel):
        assert_aligned(val, object, Rule.NONE, True)
        assert_aligned(val, object, Rule.ALL, True)
        assert cast(val, object, Rule.NONE) is val
        assert cast(val, object, Rule.ALL) is val

    items = [1, "a", sentinel]
    assert cast(items, list[object], Rule.NONE) is items
    mapping = {"k": sentinel}
    assert cast(mapping, dict[str, object], Rule.NONE) is mapping


def test_typing_collection_aliases(assert_aligned):
    # Bare typing aliases accept any element types and respect container coercion rules.
    assert_aligned([1, "a"], List, Rule.NONE, True)
    assert_aligned((1, "a"), List, Rule.NONE, False)
    assert cast((1, "a"), List, Rule.BASIC) == [1, "a"]

    assert_aligned({"a": 1, 2: "b"}, Dict, Rule.NONE, True)
    assert_aligned(MappingProxyType({"a": 1}), Dict, Rule.NONE, False)
    assert cast(MappingProxyType({"a": 1}), Dict, Rule.BASIC) == {"a": 1}

    assert_aligned({1, "a"}, Set, Rule.NONE, True)
    assert_aligned([1, "a"], Set, Rule.NONE, False)
    assert cast([1, "a"], Set, Rule.BASIC) == {1, "a"}

    assert_aligned(frozenset({1, "a"}), FrozenSet, Rule.NONE, True)
    assert_aligned({1, "a"}, FrozenSet, Rule.NONE, False)
    assert cast({1, "a"}, FrozenSet, Rule.BASIC) == frozenset({1, "a"})

    assert_aligned((1, "a"), Tuple, Rule.NONE, True)
    assert_aligned([1, "a"], Tuple, Rule.NONE, False)
    assert cast([1, "a"], Tuple, Rule.BASIC) == (1, "a")

    # Parameterized typing aliases enforce and coerce inner element types.
    assert cast(("1", "2"), List[int], Rule.BASIC) == [1, 2]
    assert cast(MappingProxyType({"a": "1"}), Dict[str, int], Rule.BASIC) == {"a": 1}
    assert cast(["1", "2"], Set[int], Rule.BASIC) == {1, 2}
    assert cast(["1", "2"], FrozenSet[int], Rule.BASIC) == frozenset({1, 2})
    assert cast(["1", "2"], Tuple[int, ...], Rule.BASIC) == (1, 2)
    assert cast(["1", b"hi"], Tuple[int, str], Rule.BASIC) == (1, "hi")
    assert_aligned((), Tuple[()], Rule.NONE, True)
    assert_aligned((1,), Tuple[()], Rule.BASIC, False)


def test_literal(assert_aligned):
    T = Literal[1, "a", True, None, Color.RED]

    for ok in (1, "a", True, None, Color.RED):
        assert_aligned(ok, T, Rule.NONE, True)
        assert_aligned(ok, T, Rule.BASIC, True)
        assert cast(ok, T) == ok

    # Strict type identity: bool vs int, int vs float, int subclass, bytes vs str/bytearray, Enum vs raw value.
    assert validate(True, Literal[1]) is False
    assert validate(1, Literal[True]) is False
    assert validate(0, Literal[False]) is False
    assert validate(False, Literal[0]) is False
    assert validate(1.0, Literal[1]) is False
    assert validate(200, Literal[Status.OK]) is False
    assert validate(Status.OK, Literal[200]) is False
    assert validate("red", Literal[Color.RED]) is False

    assert_aligned(b"ok", Literal[b"ok"], Rule.NONE, True)
    assert_aligned("ok", Literal[b"ok"], Rule.ALL, False)
    assert_aligned(bytearray(b"ok"), Literal[b"ok"], Rule.ALL, False)
    assert_aligned(MyInt(1), Literal[1], Rule.NONE, False)
    assert_aligned(MyInt(1), Literal[1], Rule.ALL, False)

    # Literal does not coerce even under Rule.BASIC.
    assert_aligned("1", Literal[1], Rule.BASIC, False)
    assert_aligned(True, Literal[1], Rule.BASIC, False)

    # Error message mentions Literal[...] and truncates long literal values.
    with pytest.raises(ValidationError, match=r"Literal\[1, 'a'\]"):
        cast(2, Literal[1, "a"])

    long_val = "x" * 60
    with pytest.raises(ValidationError) as exc_info:
        cast("other", Literal[long_val])
    msg = str(exc_info.value)
    assert "Literal['" in msg
    assert "...]" in msg
    assert long_val not in msg

    # __eq__ exception propagates out of casting_literal_matches (identity match short-circuits).
    assert_aligned(BadEq.A, Literal[BadEq.A], Rule.NONE, True)
    with pytest.raises(RuntimeError, match="eq boom"):
        validate(BadEq.B, Literal[BadEq.A])
    with pytest.raises(RuntimeError, match="eq boom"):
        cast(BadEq.B, Literal[BadEq.A])

    # Inside Union
    assert cast("x", Literal["x"] | int) == "x"
    assert cast("42", Literal["x"] | int) == 42


def test_enum(assert_aligned):
    # Strict mode: exact enum member only
    assert_aligned(Color.RED, Color, Rule.NONE, True)
    assert_aligned("red", Color, Rule.NONE, False)
    assert_aligned("RED", Color, Rule.NONE, False)
    assert_aligned(Status.OK, Status, Rule.NONE, True)
    assert_aligned(200, Status, Rule.NONE, False)

    # VALUE_TO_ENUM (in BASIC)
    assert cast("red", Color) is Color.RED
    assert cast(200, Status) is Status.OK
    assert cast(1, Perm) is Perm.READ
    assert_aligned("RED", Color, Rule.BASIC, False)
    assert_aligned("unknown", Color, Rule.BASIC, False)

    # Typed Enum value coercion via mixin spec under VALUE_TO_ENUM
    assert cast("200", Status, Rule.VALUE_TO_ENUM | Rule.STR_TO_INT) is Status.OK
    assert cast(200.0, Status, Rule.VALUE_TO_ENUM | Rule.FLOAT_TO_INT_EXACT) is Status.OK
    assert_aligned("200", Status, Rule.VALUE_TO_ENUM, False)

    # bool vs int invariant preserved on IntEnum
    class Bit(IntEnum):
        OFF = 0
        ON = 1

    assert_aligned(True, Bit, Rule.VALUE_TO_ENUM, False)
    assert cast(True, Bit, Rule.VALUE_TO_ENUM | Rule.BOOL_TO_INT) is Bit.ON

    # NAME_TO_ENUM (in EXTENDED)
    assert cast("RED", Color, Rule.NAME_TO_ENUM) is Color.RED
    assert cast("OK", Status, Rule.EXTENDED) is Status.OK
    assert_aligned("red", Color, Rule.NAME_TO_ENUM, False)
    assert_aligned(123, Color, Rule.NAME_TO_ENUM, False)

    # Precedence: VALUE_TO_ENUM runs before NAME_TO_ENUM
    assert cast("A", Overlap, Rule.VALUE_TO_ENUM | Rule.NAME_TO_ENUM) is Overlap.B
    assert cast("RED", Color, Rule.EXTENDED) is Color.RED

    # Non-compilable mixin before value base should still detect int mixin
    class TagMixin:
        pass

    class TaggedIntEnum(TagMixin, int, Enum):
        ONE = 1
        TWO = 2

    assert cast("1", TaggedIntEnum, Rule.VALUE_TO_ENUM | Rule.STR_TO_INT) is TaggedIntEnum.ONE
    assert_aligned("1", TaggedIntEnum, Rule.VALUE_TO_ENUM | Rule.STR_TO_INT, True)

    # default= validation
    assert cast("nope", Color, default=Color.BLUE) is Color.BLUE
    with pytest.raises(TypeError):
        cast("nope", Color, default="blue")


def test_enum_mixins_flags_and_fallthrough(assert_aligned):
    # Custom (str, Enum) mixin on Python 3.10+ coerces via str value_spec
    assert_aligned(StrColor.RED, StrColor, Rule.NONE, True)
    assert_aligned("red", StrColor, Rule.NONE, False)
    assert cast(b"red", StrColor, Rule.VALUE_TO_ENUM | Rule.BYTES_TO_STR) is StrColor.RED
    assert_aligned(b"red", StrColor, Rule.VALUE_TO_ENUM, False)

    # Flag and IntFlag combined integer values
    assert cast(3, Perm, Rule.VALUE_TO_ENUM) == (Perm.READ | Perm.WRITE)
    assert_aligned(Perm.READ | Perm.WRITE, Perm, Rule.NONE, True)
    assert cast(3, IntPerm, Rule.VALUE_TO_ENUM) == (IntPerm.READ | IntPerm.WRITE)
    assert cast("3", IntPerm, Rule.VALUE_TO_ENUM | Rule.STR_TO_INT) == (
        IntPerm.READ | IntPerm.WRITE
    )
    assert_aligned(True, IntPerm, Rule.VALUE_TO_ENUM, False)
    assert cast(True, IntPerm, Rule.VALUE_TO_ENUM | Rule.BOOL_TO_INT) is IntPerm.READ

    # Uncompilable mixin (CustomMixin, Enum) has value_spec=None: raw value works, no coercion
    assert_aligned(CustomMixinEnum.ALPHA, CustomMixinEnum, Rule.NONE, True)
    assert cast("alpha", CustomMixinEnum, Rule.VALUE_TO_ENUM) is CustomMixinEnum.ALPHA
    assert_aligned(b"alpha", CustomMixinEnum, Rule.VALUE_TO_ENUM | Rule.BYTES_TO_STR, False)
    assert cast("ALPHA", CustomMixinEnum, Rule.NAME_TO_ENUM) is CustomMixinEnum.ALPHA

    # VALUE_TO_ENUM failing value coercion falls through to NAME_TO_ENUM
    assert cast("OK", Status, Rule.VALUE_TO_ENUM | Rule.NAME_TO_ENUM | Rule.STR_TO_INT) is Status.OK

    # VALUE_TO_ENUM succeeding coercion/pass-through but failing lookup falls through to NAME_TO_ENUM
    assert cast("RED", StrColor, Rule.VALUE_TO_ENUM | Rule.NAME_TO_ENUM) is StrColor.RED
    assert cast("RED", Color, Rule.VALUE_TO_ENUM | Rule.NAME_TO_ENUM) is Color.RED

    # _missing_ raising RuntimeError propagates out of casting_cast_enum without falling through
    with pytest.raises(RuntimeError, match="missing boom"):
        validate("OK", BrokenMissingEnum, Rule.VALUE_TO_ENUM | Rule.NAME_TO_ENUM)
    with pytest.raises(RuntimeError, match="missing boom"):
        cast("OK", BrokenMissingEnum, Rule.VALUE_TO_ENUM | Rule.NAME_TO_ENUM)


@pytest.mark.skipif(sys.version_info < (3, 11), reason="StrEnum requires Python 3.11+")
def test_strenum(assert_aligned):
    from enum import StrEnum

    class Theme(StrEnum):
        LIGHT = "light"
        DARK = "dark"

    assert_aligned(Theme.LIGHT, Theme, Rule.NONE, True)
    assert_aligned("light", Theme, Rule.NONE, False)
    assert cast("light", Theme, Rule.VALUE_TO_ENUM) is Theme.LIGHT
    assert cast(b"dark", Theme, Rule.VALUE_TO_ENUM | Rule.BYTES_TO_STR) is Theme.DARK
    assert_aligned(b"dark", Theme, Rule.VALUE_TO_ENUM, False)
    assert cast("DARK", Theme, Rule.VALUE_TO_ENUM | Rule.NAME_TO_ENUM) is Theme.DARK


def test_enum_to_value(assert_aligned):
    from nanotape.casting import MinLen

    class NumStr(Enum):
        FORTY_TWO = "42"
        ZERO = 0
        PAIR = (1, 2)

    class NestedEnum(Enum):
        INNER = Color.RED

    # Plain Enum -> underlying value type (BASIC)
    assert_aligned(Color.RED, str, Rule.NONE, False)
    assert_aligned(Color.RED, str, Rule.ENUM_TO_VALUE, True)
    assert cast(Color.RED, str) == "red"
    assert cast(NumStr.ZERO, int) == 0
    assert cast(NumStr.PAIR, tuple[int, int]) == (1, 2)

    # Precedence: ENUM_TO_VALUE beats ANY_TO_STR and ANY_TO_BOOL under Rule.ALL
    assert cast(Color.RED, str, Rule.ALL) == "red"
    assert cast(NumStr.ZERO, bool, Rule.ALL) is False

    # Chained coercion on unwrapped value
    assert cast(NumStr.FORTY_TWO, int, Rule.ENUM_TO_VALUE | Rule.STR_TO_INT) == 42
    assert_aligned(NumStr.FORTY_TWO, int, Rule.ENUM_TO_VALUE, False)

    # Literal, Annotated constraints, and Union
    assert cast(Color.RED, Literal["red"]) == "red"
    assert_aligned(Color.RED, Literal["red"], Rule.NONE, False)
    assert cast(Color.RED, Literal[Color.RED]) is Color.RED
    assert cast(Color.RED, Annotated[str, MinLen(3)]) == "red"
    assert_aligned(Color.RED, Annotated[str, MinLen(5)], Rule.BASIC, False)
    assert cast(Color.RED, Color | str) is Color.RED
    assert cast(Color.RED, str | Color) is Color.RED
    assert cast(Color.RED, int | str) == "red"

    # Typed Enum subclasses preserve identity on exact match; unwrap when coercing to other types
    assert cast(Status.OK, int, Rule.BASIC) is Status.OK
    assert cast(Status.OK, float, Rule.ENUM_TO_VALUE | Rule.INT_TO_FLOAT) == 200.0
    assert cast(StrColor.RED, str, Rule.BASIC) is StrColor.RED

    # Single-level unwrap: nested Enum does not recurse indefinitely
    assert cast(NestedEnum.INNER, Color) is Color.RED
    assert_aligned(NestedEnum.INNER, str, Rule.ENUM_TO_VALUE, False)

