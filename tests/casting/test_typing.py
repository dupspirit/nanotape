"""Tests for typing constructs and Enum: Union, Optional, Annotated, NewType, Literal, Enum."""

from __future__ import annotations

import abc
from collections.abc import Callable, Sequence
import io
import re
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
    Generic,
    List,
    Literal,
    NamedTuple,
    NewType,
    Optional,
    Protocol,
    Set,
    Tuple,
    TypedDict,
    TypeVar,
    Union,
    runtime_checkable,
)

import pytest

from nanotape.casting import Caster, Predicate, Rule, ValidationError, cast, validate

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


def test_empty_str_to_none_unions_and_composites(assert_aligned):
    from decimal import Decimal
    from pathlib import Path
    from uuid import UUID

    from nanotape.casting import MinLen

    basic_empty = Rule.BASIC | Rule.EMPTY_STR_TO_NONE

    # Legacy workflow case: int | None / Optional[int] / None | int
    for opt_int in (int | None, None | int, Optional[int]):
        assert_aligned("", opt_int, Rule.NONE, False)
        assert_aligned("", opt_int, Rule.BASIC, False)
        assert_aligned("", opt_int, Rule.EMPTY_STR_TO_NONE, True)
        assert_aligned("", opt_int, basic_empty, True)
        assert cast("", opt_int, Rule.EMPTY_STR_TO_NONE) is None
        assert cast("", opt_int, basic_empty) is None
        assert cast("42", opt_int, basic_empty) == 42
        assert_aligned("42", opt_int, Rule.EMPTY_STR_TO_NONE, False)
        assert_aligned("   ", opt_int, basic_empty, False)

    # default= validation stays strict under Rule.NONE
    with pytest.raises(TypeError):
        cast("bad", int | None, basic_empty, default="")

    # Other common optional types under BASIC | EMPTY_STR_TO_NONE
    for opt_typ in (
        float | None,
        bool | None,
        Decimal | None,
        UUID | None,
        date | None,
        datetime | None,
    ):
        assert_aligned("", opt_typ, basic_empty, True)
        assert cast("", opt_typ, basic_empty) is None

    # Exact match wins in str | None and None | str; MinLen(1) opts into None fallback
    for opt_str in (str | None, None | str):
        assert cast("", opt_str, basic_empty) == ""
        assert cast("", opt_str, Rule.ALL) == ""
    NonEmptyStr = Annotated[str, MinLen(1)]
    assert cast("", NonEmptyStr | None, basic_empty) is None
    assert cast("hi", NonEmptyStr | None, basic_empty) == "hi"
    assert_aligned("", NonEmptyStr | None, Rule.BASIC, False)

    # Declared-order precedence when another rule accepts ""
    assert cast("", Path | None, basic_empty) == Path(".")
    assert cast("", None | Path, basic_empty) is None
    assert cast("", Path | None, Rule.EMPTY_STR_TO_NONE) is None

    assert cast("", bytes | None, basic_empty) == b""
    assert cast("", None | bytes, basic_empty) is None
    assert cast("", bytes | None, Rule.EMPTY_STR_TO_NONE) is None

    assert cast("", bool | None, Rule.BASIC | Rule.UNSAFE) is False
    assert cast("", bool | None, basic_empty) is None

    # Literal[None] stays exact-match only
    assert_aligned("", Literal[None], Rule.EMPTY_STR_TO_NONE, False)
    assert_aligned("", Literal[None], Rule.ALL, False)

    # ENUM_TO_VALUE chains with EMPTY_STR_TO_NONE
    class EmptyValEnum(Enum):
        EMPTY = ""

    assert_aligned(EmptyValEnum.EMPTY, None, Rule.EMPTY_STR_TO_NONE, False)
    assert_aligned(EmptyValEnum.EMPTY, None, Rule.ENUM_TO_VALUE | Rule.EMPTY_STR_TO_NONE, True)
    assert cast(EmptyValEnum.EMPTY, None, Rule.ENUM_TO_VALUE | Rule.EMPTY_STR_TO_NONE) is None

    # Containers and records (including copy-on-change semantics)
    @dataclass
    class Profile:
        age: int | None = None

    class ProfileTD(TypedDict):
        age: int | None

    class ProfileNT(NamedTuple):
        age: int | None = None

    nums_with_empty = [1, ""]
    assert cast(nums_with_empty, list[int | None], basic_empty) == [1, None]
    nums_exact = [1, None]
    assert cast(nums_exact, list[int | None], basic_empty) is nums_exact

    assert cast({"age": ""}, Profile, basic_empty) == Profile(age=None)
    p_exact = Profile(age=None)
    assert cast(p_exact, Profile, basic_empty) is p_exact
    assert cast(Profile(age=""), Profile, basic_empty) == Profile(age=None)  # type: ignore[arg-type]

    td_in: dict[str, Any] = {"age": ""}
    td_out = cast(td_in, ProfileTD, basic_empty)
    assert td_out == {"age": None} and td_out is not td_in
    td_exact: dict[str, Any] = {"age": None}
    assert cast(td_exact, ProfileTD, basic_empty) is td_exact

    assert cast([""], ProfileNT, basic_empty) == ProfileNT(age=None)
    assert cast({"age": ""}, ProfileNT, basic_empty) == ProfileNT(age=None)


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


class FakeUploadFile:
    def __init__(self, filename: str, size: int = 0) -> None:
        self.filename = filename
        self.size = size


class ExtendedUploadFile(FakeUploadFile):
    pass


@dataclass
class UploadForm:
    user_id: int
    file: FakeUploadFile


class UploadTD(TypedDict):
    user_id: int
    file: FakeUploadFile


class UploadNT(NamedTuple):
    user_id: int
    file: FakeUploadFile


def test_arbitrary_classes(assert_aligned):
    class MyList(list):
        pass

    class BaseReader(abc.ABC):
        @abc.abstractmethod
        def read_all(self) -> bytes: ...

    class MemReader(BaseReader):
        def read_all(self) -> bytes:
            return b"data"

    @runtime_checkable
    class ReadableProto(Protocol):
        def read(self) -> bytes: ...

    class StaticProto(Protocol):
        def read(self) -> bytes: ...

    T = TypeVar("T")

    class Box(Generic[T]):
        def __init__(self, item: T) -> None:
            self.item = item

    upload = FakeUploadFile("photo.png", size=128)
    sub_upload = ExtendedUploadFile("doc.pdf", size=256)
    buf = io.BytesIO(b"hello")
    reader = MemReader()
    pat = re.compile(r"\d+")
    rng = range(5)

    # Strict isinstance matching and zero-copy pass-through across all rule presets
    for rules in (Rule.NONE, Rule.BASIC, Rule.EXTENDED, Rule.UNSAFE, Rule.ALL):
        assert_aligned(upload, FakeUploadFile, rules, True)
        assert_aligned(sub_upload, FakeUploadFile, rules, True)
        assert_aligned("photo.png", FakeUploadFile, rules, False)
        assert_aligned({"filename": "photo.png"}, FakeUploadFile, rules, False)
        assert_aligned(None, FakeUploadFile, rules, False)
        assert cast(upload, FakeUploadFile, rules) is upload
        assert cast(sub_upload, FakeUploadFile, rules) is sub_upload
        assert Caster(rules).cast(upload, FakeUploadFile) is upload

        # Stdlib non-primitive classes, ABCs, and @runtime_checkable Protocol
        assert_aligned(buf, io.BytesIO, rules, True)
        assert_aligned(buf, io.IOBase, rules, True)
        assert_aligned(b"hello", io.BytesIO, rules, False)
        assert_aligned(rng, range, rules, True)
        assert_aligned([0, 1], range, rules, False)
        assert_aligned(pat, re.Pattern, rules, True)
        assert_aligned(reader, BaseReader, rules, True)
        assert_aligned(buf, ReadableProto, rules, True)
        assert_aligned("not-readable", ReadableProto, rules, False)
        assert_aligned(Box(1), Box, rules, True)
        assert_aligned(1, Box, rules, False)

    # Subclasses of built-in primitives/collections remain strict (no coercion)
    my_int = MyInt(7)
    my_list = MyList([1, 2])
    for rules in (Rule.NONE, Rule.BASIC, Rule.ALL):
        assert_aligned(my_int, MyInt, rules, True)
        assert_aligned(7, MyInt, rules, False)
        assert_aligned("7", MyInt, rules, False)
        assert cast(my_int, MyInt, rules) is my_int

        assert_aligned(my_list, MyList, rules, True)
        assert_aligned([1, 2], MyList, rules, False)
        assert_aligned((1, 2), MyList, rules, False)
        assert cast(my_list, MyList, rules) is my_list

    # Composition: containers, Union exact-pass precedence, records, NewType, Annotated
    files = [upload, sub_upload]
    assert cast(files, list[FakeUploadFile], Rule.BASIC) is files
    assert cast((upload,), list[FakeUploadFile], Rule.BASIC) == [upload]
    assert_aligned([upload, "bad"], list[FakeUploadFile], Rule.ALL, False)

    mapping = {"avatar": upload}
    assert cast(mapping, dict[str, FakeUploadFile], Rule.BASIC) is mapping

    assert cast(upload, FakeUploadFile | None, Rule.BASIC) is upload
    assert cast(None, FakeUploadFile | None, Rule.BASIC) is None
    # Exact-pass beats ANY_TO_STR in str | FakeUploadFile under Rule.ALL
    assert cast(upload, str | FakeUploadFile, Rule.ALL) is upload

    caster = Caster(Rule.BASIC)
    form = caster.cast({"user_id": "42", "file": upload}, UploadForm)
    assert form == UploadForm(user_id=42, file=upload)
    assert form.file is upload
    assert caster.cast(form, UploadForm) is form

    td_out = caster.cast({"user_id": "42", "file": upload}, UploadTD)
    assert td_out == {"user_id": 42, "file": upload}
    assert td_out["file"] is upload

    nt_out = caster.cast(["42", upload], UploadNT)
    assert nt_out == UploadNT(user_id=42, file=upload)
    assert nt_out.file is upload

    AvatarFile = NewType("AvatarFile", FakeUploadFile)
    assert cast(upload, AvatarFile, Rule.BASIC) is upload
    assert_aligned("bad", AvatarFile, Rule.BASIC, False)

    SmallUpload = Annotated[FakeUploadFile, Predicate(lambda f: f.size <= 200)]
    assert_aligned(upload, SmallUpload, Rule.NONE, True)
    assert_aligned(upload, SmallUpload, Rule.BASIC, True)
    assert_aligned(sub_upload, SmallUpload, Rule.BASIC, False)

    # default= validation
    fallback = FakeUploadFile("default.bin")
    assert cast("bad", FakeUploadFile, default=fallback) is fallback
    assert cast("bad", FakeUploadFile, default=None) is None
    assert caster.cast("bad", FakeUploadFile, default=fallback) is fallback
    with pytest.raises(TypeError):
        cast(upload, FakeUploadFile, default="not-a-file")  # type: ignore[call-overload]

    # Rule.ENUM_TO_VALUE does not unwrap Enum members into arbitrary class targets
    class UploadPreset(Enum):
        SAMPLE = upload

    for rules in (Rule.NONE, Rule.ENUM_TO_VALUE, Rule.BASIC, Rule.ALL):
        assert_aligned(UploadPreset.SAMPLE, FakeUploadFile, rules, False)
        assert_aligned(UploadPreset.SAMPLE, SmallUpload, rules, False)
        assert_aligned(UploadPreset.SAMPLE, FakeUploadFile | None, rules, False)

    # Error messages and nested paths
    with pytest.raises(ValidationError, match=r"^Expected FakeUploadFile, got str \('x'\)$"):
        cast("x", FakeUploadFile)
    with pytest.raises(
        ValidationError, match=r"^At \[1\]: Expected FakeUploadFile, got str \('x'\)$"
    ):
        cast([upload, "x"], list[FakeUploadFile])
    with pytest.raises(
        ValidationError, match=r"^At file: Expected FakeUploadFile, got str \('x'\)$"
    ):
        cast({"user_id": 1, "file": "x"}, UploadForm)
    with pytest.raises(
        ValidationError, match=r"^Expected FakeUploadFile \| None, got int \(1\)$"
    ):
        cast(1, FakeUploadFile | None)

    # Non-runtime-checkable Protocol, Generic, subscripted custom generics still raise TypeError
    for bad_typ in (
        StaticProto,
        Protocol,
        Generic,
        Box[int],
        Sequence[int],
        Callable[[int], str],
        T,
    ):
        with pytest.raises(TypeError):
            validate(upload, bad_typ)
        with pytest.raises(TypeError):
            cast(upload, bad_typ)
        with pytest.raises(TypeError):
            caster.validate(upload, bad_typ)
        with pytest.raises(TypeError):
            caster.cast(upload, bad_typ)

    # Broken __instancecheck__ propagates instead of returning False / ValidationError / default
    class BrokenMeta(type):
        def __instancecheck__(cls, instance: object) -> bool:
            raise RuntimeError("instancecheck-boom")

    class BrokenClass(metaclass=BrokenMeta):
        pass

    for rules in (Rule.NONE, Rule.BASIC):
        with pytest.raises(RuntimeError, match="instancecheck-boom"):
            validate(1, BrokenClass, rules)
        with pytest.raises(RuntimeError, match="instancecheck-boom"):
            cast(1, BrokenClass, rules)
        with pytest.raises(RuntimeError, match="instancecheck-boom"):
            cast(1, BrokenClass, rules, default=None)
        with pytest.raises(RuntimeError, match="instancecheck-boom"):
            Caster(rules).validate(1, BrokenClass)
        with pytest.raises(RuntimeError, match="instancecheck-boom"):
            Caster(rules).cast(1, BrokenClass)

