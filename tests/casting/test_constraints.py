"""Tests for Annotated value constraints."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
import functools
import re
import sys
from typing import Annotated, Any, NamedTuple, NewType, TypedDict
from uuid import UUID

import pytest

from nanotape.casting import (
    Caster,
    Ge,
    Gt,
    Le,
    Lt,
    MaxLen,
    MinLen,
    Pattern,
    Predicate,
    Rule,
    ValidationError,
    cast,
    validate,
)


def _assert_aligned(obj: object, typ: object, rules: Rule, expected: bool) -> None:
    assert validate(obj, typ, rules) is expected
    caster = Caster(rules)
    assert caster.validate(obj, typ) is expected
    if expected:
        cast(obj, typ, rules)
        caster.cast(obj, typ)
    else:
        with pytest.raises(ValidationError):
            cast(obj, typ, rules)
        with pytest.raises(ValidationError):
            caster.cast(obj, typ)


def test_min_max_len_str_and_collections() -> None:
    NonEmptyStr = Annotated[str, MinLen(1)]
    BoundedStr = Annotated[str, MinLen(2), MaxLen(4)]
    NonEmptyList = Annotated[list[int], MinLen(1), MaxLen(3)]
    NonEmptyDict = Annotated[dict[str, int], MinLen(1)]

    _assert_aligned("", NonEmptyStr, Rule.NONE, False)
    _assert_aligned("a", NonEmptyStr, Rule.NONE, True)
    _assert_aligned(b"", NonEmptyStr, Rule.BASIC, False)
    _assert_aligned(b"ok", NonEmptyStr, Rule.BASIC, True)
    assert cast(b"ok", NonEmptyStr, Rule.BASIC) == "ok"

    _assert_aligned("a", BoundedStr, Rule.NONE, False)
    _assert_aligned("ab", BoundedStr, Rule.NONE, True)
    _assert_aligned("abcd", BoundedStr, Rule.NONE, True)
    _assert_aligned("abcde", BoundedStr, Rule.NONE, False)

    _assert_aligned([], NonEmptyList, Rule.NONE, False)
    _assert_aligned([1, 2], NonEmptyList, Rule.NONE, True)
    _assert_aligned([1, 2, 3, 4], NonEmptyList, Rule.NONE, False)
    assert cast((1, "2"), NonEmptyList, Rule.BASIC) == [1, 2]

    _assert_aligned({}, NonEmptyDict, Rule.NONE, False)
    _assert_aligned({"a": 1}, NonEmptyDict, Rule.NONE, True)


def test_numeric_and_ordered_bounds() -> None:
    PosInt = Annotated[int, Gt(0)]
    UnitFloat = Annotated[float, Ge(0.0), Le(1.0)]
    OpenRange = Annotated[int, Gt(0), Lt(10)]
    PosDecimal = Annotated[Decimal, Gt(Decimal("0"))]
    RecentDate = Annotated[date, Ge(date(2020, 1, 1))]
    PosDelta = Annotated[timedelta, Gt(timedelta(0))]

    _assert_aligned(0, PosInt, Rule.NONE, False)
    _assert_aligned(-1, PosInt, Rule.NONE, False)
    _assert_aligned(1, PosInt, Rule.NONE, True)
    _assert_aligned("0", PosInt, Rule.BASIC, False)
    _assert_aligned("5", PosInt, Rule.BASIC, True)
    assert cast("5", PosInt, Rule.BASIC) == 5

    _assert_aligned(0.0, UnitFloat, Rule.NONE, True)
    _assert_aligned(1.0, UnitFloat, Rule.NONE, True)
    _assert_aligned(-0.1, UnitFloat, Rule.NONE, False)
    _assert_aligned(1.1, UnitFloat, Rule.NONE, False)
    _assert_aligned(float("nan"), UnitFloat, Rule.NONE, False)

    _assert_aligned(0, OpenRange, Rule.NONE, False)
    _assert_aligned(1, OpenRange, Rule.NONE, True)
    _assert_aligned(9, OpenRange, Rule.NONE, True)
    _assert_aligned(10, OpenRange, Rule.NONE, False)

    _assert_aligned(Decimal("0"), PosDecimal, Rule.NONE, False)
    _assert_aligned(Decimal("0.01"), PosDecimal, Rule.NONE, True)
    _assert_aligned(Decimal("NaN"), PosDecimal, Rule.NONE, False)

    _assert_aligned(date(2019, 12, 31), RecentDate, Rule.NONE, False)
    _assert_aligned(date(2020, 1, 1), RecentDate, Rule.NONE, True)

    _assert_aligned(timedelta(0), PosDelta, Rule.NONE, False)
    _assert_aligned(timedelta(seconds=1), PosDelta, Rule.NONE, True)


def test_pattern_constraint() -> None:
    Slug = Annotated[str, Pattern(r"^[a-z0-9-]+$")]
    CaseInsensitive = Annotated[str, Pattern(re.compile(r"^abc$", re.IGNORECASE))]
    BytesPat = Annotated[bytes, Pattern(rb"^[a-z]+$")]
    MultiPat = Annotated[str, Pattern(r"^[a-z]+$"), Pattern(r"foo")]

    _assert_aligned("hello-123", Slug, Rule.NONE, True)
    _assert_aligned("Hello!", Slug, Rule.NONE, False)
    _assert_aligned("", Slug, Rule.NONE, False)

    _assert_aligned("ABC", CaseInsensitive, Rule.NONE, True)
    _assert_aligned("abcd", CaseInsensitive, Rule.NONE, False)

    _assert_aligned(b"abc", BytesPat, Rule.NONE, True)
    _assert_aligned(b"123", BytesPat, Rule.NONE, False)

    _assert_aligned("myfoobar", MultiPat, Rule.NONE, True)
    _assert_aligned("mybar", MultiPat, Rule.NONE, False)


def test_predicate_constraint() -> None:
    NonBlank = Annotated[str, Predicate(str.strip)]
    EvenPos = Annotated[int, Gt(0), Predicate(lambda x: x % 2 == 0)]

    _assert_aligned("", NonBlank, Rule.NONE, False)
    _assert_aligned("   \t\n", NonBlank, Rule.NONE, False)
    _assert_aligned(" ok ", NonBlank, Rule.NONE, True)

    _assert_aligned(2, EvenPos, Rule.NONE, True)
    _assert_aligned(3, EvenPos, Rule.NONE, False)
    _assert_aligned(0, EvenPos, Rule.NONE, False)

    def boom(_x: object) -> bool:
        raise RuntimeError("predicate exploded")

    with pytest.raises(RuntimeError, match="predicate exploded"):
        validate("x", Annotated[str, Predicate(boom)])
    with pytest.raises(RuntimeError, match="predicate exploded"):
        cast("x", Annotated[str, Predicate(boom)])


def test_nested_annotated_and_newtype_flattening() -> None:
    NonEmpty = Annotated[str, MinLen(1)]
    ShortNonEmpty = Annotated[NonEmpty, MaxLen(5)]
    _assert_aligned("", ShortNonEmpty, Rule.NONE, False)
    _assert_aligned("abc", ShortNonEmpty, Rule.NONE, True)
    _assert_aligned("abcdef", ShortNonEmpty, Rule.NONE, False)

    TighterInt = Annotated[Annotated[int, Gt(0)], Gt(5)]
    _assert_aligned(5, TighterInt, Rule.NONE, False)
    _assert_aligned(6, TighterInt, Rule.NONE, True)

    EntityName = NewType("EntityName", Annotated[str, MinLen(1)])
    _assert_aligned("", EntityName, Rule.NONE, False)
    _assert_aligned("user", EntityName, Rule.NONE, True)


def test_dataclass_typeddict_namedtuple_union_and_default() -> None:
    NonEmptyStr = Annotated[str, MinLen(1)]

    @dataclass
    class DataEventUpsert:
        entityName: NonEmptyStr
        entityId: UUID | None = None

    uid = UUID("12345678-1234-5678-1234-567812345678")
    res = cast({"entityName": "order", "entityId": str(uid)}, DataEventUpsert)
    assert res == DataEventUpsert(entityName="order", entityId=uid)

    _assert_aligned({"entityName": ""}, DataEventUpsert, Rule.BASIC, False)
    with pytest.raises(ValidationError, match="entityName"):
        cast({"entityName": ""}, DataEventUpsert)

    class Payload(TypedDict):
        name: NonEmptyStr
        count: Annotated[int, Ge(1)]

    _assert_aligned({"name": "ok", "count": 1}, Payload, Rule.NONE, True)
    _assert_aligned({"name": "", "count": 1}, Payload, Rule.NONE, False)
    _assert_aligned({"name": "ok", "count": 0}, Payload, Rule.NONE, False)

    class Point(NamedTuple):
        x: Annotated[int, Ge(0)]
        y: Annotated[int, Ge(0)]

    _assert_aligned(Point(0, 1), Point, Rule.NONE, True)
    _assert_aligned(Point(-1, 1), Point, Rule.NONE, False)
    _assert_aligned((-1, 1), Point, Rule.BASIC, False)

    OptNonEmpty = NonEmptyStr | None
    _assert_aligned(None, OptNonEmpty, Rule.NONE, True)
    _assert_aligned("ok", OptNonEmpty, Rule.NONE, True)
    _assert_aligned("", OptNonEmpty, Rule.NONE, False)

    assert cast("", NonEmptyStr, default="fallback") == "fallback"
    assert cast("", NonEmptyStr, default=None) is None
    with pytest.raises(TypeError):
        cast("ok", NonEmptyStr, default="")


@pytest.mark.skipif(sys.version_info < (3, 11), reason="Required/NotRequired added in 3.11")
def test_typeddict_required_with_annotated() -> None:
    from typing import NotRequired, Required

    NonEmptyStr = Annotated[str, MinLen(1)]

    class Item(TypedDict, total=False):
        req: Required[NonEmptyStr]
        opt: NotRequired[NonEmptyStr]
        outer: Annotated[Required[str], MinLen(1)]

    _assert_aligned({"req": "a", "outer": "b"}, Item, Rule.NONE, True)
    _assert_aligned({"req": "", "outer": "b"}, Item, Rule.NONE, False)
    _assert_aligned({"req": "a", "outer": ""}, Item, Rule.NONE, False)
    _assert_aligned({"req": "a", "outer": "b", "opt": ""}, Item, Rule.NONE, False)


def test_copy_on_change_preserved() -> None:
    items = ["a", "b"]
    res = cast(items, Annotated[list[str], MinLen(1)], Rule.BASIC)
    assert res is items


def test_duck_typed_constraints_and_unknown_metadata_ignored() -> None:
    @dataclass(frozen=True)
    class DuckLen:
        min_length: int
        max_length: int

    @dataclass(frozen=True)
    class DuckInterval:
        gt: int
        lt: int

    @dataclass(frozen=True)
    class DuckPred:
        func: object

    T1 = Annotated[str, "some doc", 42, DuckLen(1, 3)]
    _assert_aligned("", T1, Rule.NONE, False)
    _assert_aligned("ab", T1, Rule.NONE, True)
    _assert_aligned("abcd", T1, Rule.NONE, False)

    T2 = Annotated[int, DuckInterval(0, 5)]
    _assert_aligned(0, T2, Rule.NONE, False)
    _assert_aligned(3, T2, Rule.NONE, True)
    _assert_aligned(5, T2, Rule.NONE, False)

    T3 = Annotated[str, DuckPred(str.isupper)]
    _assert_aligned("ABC", T3, Rule.NONE, True)
    _assert_aligned("abc", T3, Rule.NONE, False)

    # functools.partial and raw re.Pattern are NOT treated as constraints
    Ign = Annotated[str, functools.partial(int, base=10), re.compile(r"^never$")]
    _assert_aligned("anything", Ign, Rule.NONE, True)


def test_invalid_constraint_definitions_raise_eagerly() -> None:
    with pytest.raises(ValueError):
        MinLen(-1)
    with pytest.raises(TypeError):
        MinLen(True)
    with pytest.raises(TypeError):
        MaxLen(1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Pattern(123)  # type: ignore[arg-type]
    with pytest.raises(re.error):
        Pattern("[unclosed")
    with pytest.raises(TypeError):
        Predicate(123)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        validate("abc", Annotated[str, MinLen(5), MaxLen(2)])
    with pytest.raises(TypeError):
        validate(1, Annotated[int, MinLen(1)])
    with pytest.raises(TypeError):
        validate(1, Annotated[int, Pattern(r"\d+")])


def test_length_bounds_edge_cases_and_errors() -> None:
    ZeroMin = Annotated[str, MinLen(0)]
    ZeroMax = Annotated[str, MaxLen(0)]
    MaxOnly = Annotated[str, MaxLen(3)]
    ExactLen = Annotated[str, MinLen(2), MaxLen(2)]

    _assert_aligned("", ZeroMin, Rule.NONE, True)
    _assert_aligned("a", ZeroMin, Rule.NONE, True)

    _assert_aligned("", ZeroMax, Rule.NONE, True)
    _assert_aligned("a", ZeroMax, Rule.NONE, False)
    with pytest.raises(ValidationError, match="Length 1 is greater than maximum 0"):
        cast("a", ZeroMax, Rule.NONE)

    _assert_aligned("", MaxOnly, Rule.NONE, True)
    _assert_aligned("abc", MaxOnly, Rule.NONE, True)
    _assert_aligned("abcd", MaxOnly, Rule.NONE, False)
    with pytest.raises(ValidationError, match="Length 4 is greater than maximum 3"):
        cast("abcd", MaxOnly, Rule.NONE)

    _assert_aligned("a", ExactLen, Rule.NONE, False)
    with pytest.raises(ValidationError, match="Length 1 is less than minimum 2"):
        cast("a", ExactLen, Rule.NONE)
    _assert_aligned("ab", ExactLen, Rule.NONE, True)
    _assert_aligned("abc", ExactLen, Rule.NONE, False)
    with pytest.raises(ValidationError, match="Length 3 is greater than maximum 2"):
        cast("abc", ExactLen, Rule.NONE)

    # Other sized container / binary types
    _assert_aligned(b"ab", Annotated[bytes, MinLen(2), MaxLen(2)], Rule.NONE, True)
    _assert_aligned(b"a", Annotated[bytes, MinLen(2)], Rule.NONE, False)
    _assert_aligned(bytearray(b"ab"), Annotated[bytearray, MinLen(1), MaxLen(2)], Rule.NONE, True)
    _assert_aligned(bytearray(b"abc"), Annotated[bytearray, MaxLen(2)], Rule.NONE, False)
    _assert_aligned((1, 2), Annotated[tuple[int, ...], MinLen(2)], Rule.NONE, True)
    _assert_aligned((1,), Annotated[tuple[int, ...], MinLen(2)], Rule.NONE, False)
    _assert_aligned({1, 2}, Annotated[set[int], MinLen(1), MaxLen(2)], Rule.NONE, True)
    _assert_aligned({1, 2, 3}, Annotated[set[int], MaxLen(2)], Rule.NONE, False)
    _assert_aligned(frozenset({1}), Annotated[frozenset[int], MinLen(1)], Rule.NONE, True)
    _assert_aligned(frozenset(), Annotated[frozenset[int], MinLen(1)], Rule.NONE, False)

    # Runtime unsized object: PyObject_Length raises TypeError -> ValidationError / False
    AnyMinLen = Annotated[Any, MinLen(1)]
    AnyMaxLen = Annotated[Any, MaxLen(5)]
    _assert_aligned(42, AnyMinLen, Rule.NONE, False)
    _assert_aligned(None, AnyMaxLen, Rule.NONE, False)
    _assert_aligned(42, Annotated[int | str, MinLen(1)], Rule.NONE, False)
    with pytest.raises(ValidationError, match="has no length"):
        cast(42, AnyMinLen, Rule.NONE)
    with pytest.raises(ValidationError, match="has no length"):
        cast(None, AnyMaxLen, Rule.NONE)

    # Runtime __len__ raising non-TypeError propagates directly
    class ExplodingLen:
        def __len__(self) -> int:
            raise RuntimeError("len exploded")

    class NegativeLen:
        def __len__(self) -> int:
            return -1

    caster = Caster(Rule.NONE)
    for bad_obj, exc_type in ((ExplodingLen(), RuntimeError), (NegativeLen(), ValueError)):
        with pytest.raises(exc_type) as exc_info:
            validate(bad_obj, AnyMinLen, Rule.NONE)
        assert not isinstance(exc_info.value, ValidationError)
        with pytest.raises(exc_type) as exc_info:
            cast(bad_obj, AnyMinLen, Rule.NONE)
        assert not isinstance(exc_info.value, ValidationError)
        with pytest.raises(exc_type) as exc_info:
            caster.validate(bad_obj, AnyMaxLen)
        assert not isinstance(exc_info.value, ValidationError)
        with pytest.raises(exc_type) as exc_info:
            caster.cast(bad_obj, AnyMaxLen)
        assert not isinstance(exc_info.value, ValidationError)


def test_bound_error_messages_and_special_cases() -> None:
    # Error messages for each bound operator
    bound_cases: list[tuple[object, object, str]] = [
        (0, Annotated[int, Gt(0)], "must be > 0"),
        (-1, Annotated[int, Ge(0)], "must be >= 0"),
        (10, Annotated[int, Lt(10)], "must be < 10"),
        (11, Annotated[int, Le(10)], "must be <= 10"),
    ]
    for val, typ, msg in bound_cases:
        _assert_aligned(val, typ, Rule.NONE, False)
        with pytest.raises(ValidationError, match=re.escape(msg)):
            cast(val, typ, Rule.NONE)

    # NaN rejected across all four bound operators (float -> cmp==0, Decimal -> ArithmeticError)
    for op_cls, op_str in ((Gt, ">"), (Ge, ">="), (Lt, "<"), (Le, "<=")):
        float_typ = Annotated[float, op_cls(0.0)]
        dec_typ = Annotated[Decimal, op_cls(Decimal("0"))]
        _assert_aligned(float("nan"), float_typ, Rule.NONE, False)
        with pytest.raises(ValidationError, match=re.escape(f"must be {op_str} 0.0")):
            cast(float("nan"), float_typ, Rule.NONE)
        _assert_aligned(Decimal("NaN"), dec_typ, Rule.NONE, False)
        with pytest.raises(ValidationError, match=re.escape(f"must be {op_str} Decimal('0')")):
            cast(Decimal("NaN"), dec_typ, Rule.NONE)

    # Any ArithmeticError from rich comparison is converted to ValidationError / False
    class ArithErrVal:
        def __gt__(self, _other: object) -> bool:
            raise ZeroDivisionError("arith failure")

    _assert_aligned(ArithErrVal(), Annotated[Any, Gt(0)], Rule.NONE, False)
    with pytest.raises(ValidationError, match=re.escape("must be > 0")):
        cast(ArithErrVal(), Annotated[Any, Gt(0)], Rule.NONE)

    # Incomparable value/bound (TypeError) -> ValidationError / False
    incomparable_cases: list[tuple[object, object, str]] = [
        ("abc", Annotated[Any, Gt(0)], "not comparable with > 0"),
        (1 + 2j, Annotated[complex, Ge(0)], "not comparable with >= 0"),
        (5, Annotated[int, Lt("z")], "not comparable with < 'z'"),
        (5, Annotated[int, Le("z")], "not comparable with <= 'z'"),
    ]
    for val, typ, msg in incomparable_cases:
        _assert_aligned(val, typ, Rule.NONE, False)
        with pytest.raises(ValidationError, match=re.escape(msg)):
            cast(val, typ, Rule.NONE)

    # Non-TypeError / non-ArithmeticError exception from rich comparison propagates
    class ExplodingCmp:
        def __gt__(self, _other: object) -> bool:
            raise RuntimeError("gt exploded")

        def __ge__(self, _other: object) -> bool:
            raise RuntimeError("ge exploded")

        def __lt__(self, _other: object) -> bool:
            raise RuntimeError("lt exploded")

        def __le__(self, _other: object) -> bool:
            raise RuntimeError("le exploded")

    caster = Caster(Rule.NONE)
    for constraint, expected_msg in (
        (Gt(0), "gt exploded"),
        (Ge(0), "ge exploded"),
        (Lt(0), "lt exploded"),
        (Le(0), "le exploded"),
    ):
        typ = Annotated[Any, constraint]
        with pytest.raises(RuntimeError, match=expected_msg):
            validate(ExplodingCmp(), typ, Rule.NONE)
        with pytest.raises(RuntimeError, match=expected_msg):
            cast(ExplodingCmp(), typ, Rule.NONE)
        with pytest.raises(RuntimeError, match=expected_msg):
            caster.validate(ExplodingCmp(), typ)
        with pytest.raises(RuntimeError, match=expected_msg):
            caster.cast(ExplodingCmp(), typ)

    # Combining Gt + Ge and Lt + Le on the same type
    CombinedBounds = Annotated[int, Gt(0), Ge(5), Lt(10), Le(8)]
    _assert_aligned(0, CombinedBounds, Rule.NONE, False)
    _assert_aligned(4, CombinedBounds, Rule.NONE, False)
    _assert_aligned(5, CombinedBounds, Rule.NONE, True)
    _assert_aligned(8, CombinedBounds, Rule.NONE, True)
    _assert_aligned(9, CombinedBounds, Rule.NONE, False)
    _assert_aligned(10, CombinedBounds, Rule.NONE, False)


def test_pattern_edge_cases_and_errors() -> None:
    # re.search matches substrings unless anchored
    SubPat = Annotated[str, Pattern(r"foo")]
    _assert_aligned("xxfooyy", SubPat, Rule.NONE, True)
    _assert_aligned("bar", SubPat, Rule.NONE, False)
    with pytest.raises(ValidationError, match="does not match pattern"):
        cast("bar", SubPat, Rule.NONE)

    # bytearray with bytes pattern
    ByteArrayPat = Annotated[bytearray, Pattern(rb"^[a-z]+$")]
    _assert_aligned(bytearray(b"abc"), ByteArrayPat, Rule.NONE, True)
    _assert_aligned(bytearray(b"123"), ByteArrayPat, Rule.NONE, False)

    # Runtime TypeError in pattern.search -> ValidationError / False
    mismatch_cases: list[tuple[object, object]] = [
        (b"abc", Annotated[bytes, Pattern(r"^abc$")]),
        ("abc", Annotated[str, Pattern(rb"^abc$")]),
        (b"abc", Annotated[Any, Pattern(r"^abc$")]),
        ("abc", Annotated[Any, Pattern(rb"^abc$")]),
        (123, Annotated[Any, Pattern(r"^\d+$")]),
        (None, Annotated[Any, Pattern(r"^None$")]),
    ]
    for val, typ in mismatch_cases:
        _assert_aligned(val, typ, Rule.NONE, False)
        with pytest.raises(ValidationError, match="does not match pattern"):
            cast(val, typ, Rule.NONE)

    # Multiple patterns report the specific failing pattern
    MultiPat = Annotated[str, Pattern(r"^[a-z]+$"), Pattern(r"foo")]
    with pytest.raises(ValidationError, match=re.escape("'^[a-z]+$'")):
        cast("123foo", MultiPat, Rule.NONE)
    with pytest.raises(ValidationError, match=re.escape("'foo'")):
        cast("bar", MultiPat, Rule.NONE)


def test_predicate_edge_cases_and_errors() -> None:
    # Truthy and falsy non-bool return values
    for truthy in (1, "yes", [1]):
        _assert_aligned("x", Annotated[str, Predicate(lambda _v, r=truthy: r)], Rule.NONE, True)
    for falsy in (0, "", [], None):
        typ = Annotated[str, Predicate(lambda _v, r=falsy: r)]
        _assert_aligned("x", typ, Rule.NONE, False)
        with pytest.raises(ValidationError, match="failed predicate constraint"):
            cast("x", typ, Rule.NONE)

    # Multiple predicates run in order and short-circuit on failure
    calls: list[str] = []

    def p1(x: int) -> bool:
        calls.append("p1")
        return x > 0

    def p2(x: int) -> bool:
        calls.append("p2")
        return x % 2 == 0

    MultiPred = Annotated[int, Predicate(p1), Predicate(p2)]
    calls.clear()
    assert validate(-1, MultiPred, Rule.NONE) is False
    assert calls == ["p1"]

    calls.clear()
    assert validate(3, MultiPred, Rule.NONE) is False
    assert calls == ["p1", "p2"]

    calls.clear()
    assert validate(4, MultiPred, Rule.NONE) is True
    assert calls == ["p1", "p2"]

    # Predicate raising TypeError propagates (not swallowed like len/bound/pattern)
    def raise_type_error(_x: object) -> bool:
        raise TypeError("predicate type error")

    TypeErrPred = Annotated[str, Predicate(raise_type_error)]
    caster = Caster(Rule.NONE)
    with pytest.raises(TypeError, match="predicate type error"):
        validate("x", TypeErrPred, Rule.NONE)
    with pytest.raises(TypeError, match="predicate type error"):
        cast("x", TypeErrPred, Rule.NONE)
    with pytest.raises(TypeError, match="predicate type error"):
        caster.validate("x", TypeErrPred)
    with pytest.raises(TypeError, match="predicate type error"):
        caster.cast("x", TypeErrPred)

    # Predicate returning an object whose __bool__ raises propagates
    class ExplodingBool:
        def __bool__(self) -> bool:
            raise RuntimeError("bool exploded")

    BadBoolPred = Annotated[str, Predicate(lambda _x: ExplodingBool())]
    with pytest.raises(RuntimeError, match="bool exploded"):
        validate("x", BadBoolPred, Rule.NONE)
    with pytest.raises(RuntimeError, match="bool exploded"):
        cast("x", BadBoolPred, Rule.NONE)
    with pytest.raises(RuntimeError, match="bool exploded"):
        caster.validate("x", BadBoolPred)
    with pytest.raises(RuntimeError, match="bool exploded"):
        caster.cast("x", BadBoolPred)


def test_constraint_evaluation_order_and_short_circuiting() -> None:
    calls: list[object] = []

    def record(x: object) -> bool:
        calls.append(x)
        return True

    # Inner type failure skips constraints entirely
    IntWithPred = Annotated[int, Predicate(record)]
    calls.clear()
    _assert_aligned("not-an-int", IntWithPred, Rule.BASIC, False)
    assert calls == []

    # Constraints receive the coerced value
    calls.clear()
    assert cast(" 42 ", Annotated[int, Gt(10), Predicate(record)], Rule.BASIC) == 42
    assert calls == [42]
    assert type(calls[0]) is int

    # Order: length -> bounds -> pattern -> predicate
    FullStr = Annotated[
        str,
        MinLen(2),
        MaxLen(5),
        Ge("b"),
        Le("y"),
        Pattern(r"^[a-z]+$"),
        Predicate(record),
    ]

    # Fails length -> predicate not called
    calls.clear()
    _assert_aligned("a", FullStr, Rule.NONE, False)
    assert calls == []

    # Passes length, fails bound -> predicate not called
    calls.clear()
    _assert_aligned("aa", FullStr, Rule.NONE, False)
    assert calls == []

    # Passes length & bound, fails pattern -> predicate not called
    calls.clear()
    _assert_aligned("b1", FullStr, Rule.NONE, False)
    assert calls == []

    # Passes length, bound, pattern -> predicate called
    calls.clear()
    assert validate("bc", FullStr, Rule.NONE) is True
    assert calls == ["bc"]
    assert cast("bc", FullStr, Rule.NONE) == "bc"

