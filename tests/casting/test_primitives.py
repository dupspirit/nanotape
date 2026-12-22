"""Tests for built-in primitive types: None, Any, bool, int, float, complex, str, bytes, bytearray."""

from __future__ import annotations

from decimal import Decimal
import math
import sys
from typing import Any
from uuid import UUID

import pytest

from nanotape.casting import Caster, Rule, ValidationError, cast, validate


def test_primitives_strict():
    assert validate(None, None) is True
    assert validate(None, type(None)) is True
    assert validate(0, None) is False
    assert cast(None, None, Rule.NONE) is None

    assert validate(True, bool) is True
    assert validate(False, bool) is True
    assert validate(1, bool) is False
    assert validate("true", bool) is False
    assert cast(True, bool, Rule.NONE) is True

    assert validate(42, int) is True
    assert validate(True, int) is False
    assert validate(3.0, int) is False
    assert validate("42", int) is False
    assert cast(42, int, Rule.NONE) == 42

    assert validate(3.14, float) is True
    assert validate(3, float) is False
    assert validate("3.14", float) is False
    assert cast(3.14, float, Rule.NONE) == 3.14

    assert validate("hello", str) is True
    assert validate(123, str) is False
    assert validate(None, str) is False
    assert cast("hi", str, Rule.NONE) == "hi"

    sentinel = object()
    assert validate(sentinel, Any) is True
    assert validate(None, Any) is True
    assert cast(sentinel, Any, Rule.NONE) is sentinel

    assert issubclass(ValidationError, ValueError)
    with pytest.raises(ValidationError):
        cast("123", int, Rule.NONE)
    with pytest.raises(ValidationError):
        cast(True, int, Rule.NONE)
    with pytest.raises(ValidationError):
        cast(1, float, Rule.NONE)
    with pytest.raises(ValidationError):
        cast(1, bool, Rule.NONE)


def test_primitives_basic():
    # Rule.BASIC is the default for cast
    assert validate("123", int, Rule.BASIC) is True
    assert validate("abc", int, Rule.BASIC) is False
    assert validate(True, int, Rule.BASIC) is False
    assert validate(3.0, int, Rule.BASIC) is True
    assert validate(3.5, int, Rule.BASIC) is False
    assert validate(float("inf"), int, Rule.BASIC) is False
    assert validate(float("nan"), int, Rule.BASIC) is False
    assert cast("123", int) == 123
    assert cast("123", int, Rule.BASIC) == 123
    assert cast(4.0, int) == 4
    with pytest.raises(ValidationError):
        cast(True, int)
    with pytest.raises(ValidationError):
        cast(4.5, int)
    with pytest.raises(ValidationError):
        cast("abc", int)

    assert validate(1, bool, Rule.BASIC) is True
    assert validate(0, bool, Rule.BASIC) is True
    assert validate(2, bool, Rule.BASIC) is False
    assert validate("true", bool, Rule.BASIC) is True
    assert validate("FALSE", bool, Rule.BASIC) is True
    assert validate("yes", bool, Rule.BASIC) is False
    assert cast(1, bool) is True
    assert cast(0, bool) is False
    assert cast(" True ", bool) is True
    assert cast("false", bool) is False
    assert cast("\u00a0true\u3000", bool) is True
    assert cast("\vfalse\f", bool) is False
    assert validate("\u20031\u00a0", bool, Rule.STR_TO_BOOL) is True
    with pytest.raises(ValidationError):
        cast(2, bool)

    assert validate(42, float, Rule.BASIC) is True
    assert validate("3.14", float, Rule.BASIC) is True
    assert validate("nope", float, Rule.BASIC) is False
    assert validate(True, float, Rule.BASIC) is False
    assert cast(42, float) == 42.0
    assert cast("3.5", float) == 3.5
    with pytest.raises(ValidationError):
        cast(True, float)

    assert validate(123, str, Rule.BASIC) is False
    assert validate(3.5, str, Rule.BASIC) is False
    assert validate(b"hello", str, Rule.BASIC) is True
    assert validate(bytearray(b"caf\xc3\xa9"), str, Rule.BASIC) is True
    assert validate(b"\xff\xfe", str, Rule.BASIC) is False
    assert validate(bytearray(b"\xff"), str, Rule.BASIC) is False
    assert validate(b"hello", str) is False
    assert validate(bytearray(b"hello"), str) is False
    assert validate(None, str, Rule.BASIC) is False
    assert validate([1, 2], str, Rule.BASIC) is False
    assert cast(b"hello", str) == "hello"
    assert cast(bytearray(b"caf\xc3\xa9"), str) == "café"
    with pytest.raises(ValidationError):
        cast(123, str)
    with pytest.raises(ValidationError):
        cast(b"\xff\xfe", str)
    with pytest.raises(ValidationError):
        cast(bytearray(b"\xff"), str)
    with pytest.raises(ValidationError):
        cast(b"hello", str, Rule.NONE)
    with pytest.raises(ValidationError):
        cast(None, str)


def test_bytes_bytearray_and_memoryview():
    # bytes
    assert validate(b"hi", bytes) is True
    assert validate(bytearray(b"hi"), bytes) is False
    assert validate("hi", bytes) is False
    assert validate(bytearray(b"hi"), bytes, Rule.BASIC) is True
    assert validate("café", bytes, Rule.BASIC) is True
    assert validate("\ud800", bytes, Rule.BASIC) is False
    assert validate(3, bytes, Rule.BASIC) is False
    assert cast(b"hi", bytes, Rule.NONE) == b"hi"
    assert cast(bytearray(b"hi"), bytes) == b"hi"
    assert cast("café", bytes) == "café".encode("utf-8")
    with pytest.raises(ValidationError):
        cast("hi", bytes, Rule.NONE)
    with pytest.raises(ValidationError):
        cast("\ud800", bytes)
    with pytest.raises(ValidationError):
        cast(3, bytes)

    # bytearray
    assert validate(bytearray(b"hi"), bytearray) is True
    assert validate(b"hi", bytearray) is False
    assert validate("hi", bytearray) is False
    assert validate(b"hi", bytearray, Rule.BASIC) is True
    assert validate("café", bytearray, Rule.BASIC) is True
    assert validate("\ud800", bytearray, Rule.BASIC) is False
    assert validate(3, bytearray, Rule.BASIC) is False
    assert cast(bytearray(b"hi"), bytearray, Rule.NONE) == bytearray(b"hi")
    res_ba = cast(b"hi", bytearray)
    assert res_ba == bytearray(b"hi") and type(res_ba) is bytearray
    assert cast("café", bytearray) == bytearray("café".encode("utf-8"))
    with pytest.raises(ValidationError):
        cast(b"hi", bytearray, Rule.NONE)
    with pytest.raises(ValidationError):
        cast("\ud800", bytearray)
    with pytest.raises(ValidationError):
        cast(3, bytearray)

    # memoryview -> bytes / bytearray
    mv = memoryview(b"hello")
    assert cast(mv, bytes, Rule.MEMORYVIEW_TO_BYTES) == b"hello"
    assert cast(mv, bytearray, Rule.MEMORYVIEW_TO_BYTEARRAY) == bytearray(b"hello")
    assert Caster(Rule.MEMORYVIEW_TO_BYTES).validate(mv, bytes) is True
    assert Caster(Rule.MEMORYVIEW_TO_BYTEARRAY).validate(mv, bytearray) is True
    with pytest.raises(ValidationError):
        cast(mv, bytes, Rule.NONE)
    with pytest.raises(ValidationError):
        cast(mv, bytearray, Rule.NONE)

    # Released memoryview rejected cleanly
    mv.release()
    with pytest.raises(ValidationError):
        cast(mv, bytes, Rule.MEMORYVIEW_TO_BYTES)
    with pytest.raises(ValidationError):
        cast(mv, bytearray, Rule.MEMORYVIEW_TO_BYTEARRAY)


def test_complex():
    assert validate(1 + 2j, complex) is True
    assert validate(1.5, complex) is False
    assert validate(1, complex) is False
    assert validate("1+2j", complex) is False
    assert validate(1.5, complex, Rule.BASIC) is True
    assert validate(42, complex, Rule.BASIC) is True
    assert validate(True, complex, Rule.BASIC) is False
    assert validate("1+2j", complex, Rule.BASIC) is True
    assert validate("not-complex", complex, Rule.BASIC) is False
    assert validate(10**400, complex, Rule.BASIC) is False

    assert cast(1 + 2j, complex, Rule.NONE) == 1 + 2j
    assert cast(42, complex) == 42 + 0j
    assert cast(3.5, complex) == 3.5 + 0j
    assert cast("1-2j", complex) == 1 - 2j
    with pytest.raises(ValidationError):
        cast(42, complex, Rule.NONE)
    with pytest.raises(ValidationError):
        cast(True, complex)
    with pytest.raises(ValidationError):
        cast("bad", complex)
    with pytest.raises(ValidationError):
        cast(10**400, complex)


def test_individual_primitive_rules():
    # bool rules
    assert cast(1, bool, Rule.INT_TO_BOOL) is True
    assert cast("true", bool, Rule.STR_TO_BOOL) is True
    assert cast("nonempty", bool, Rule.ANY_TO_BOOL) is True
    assert cast([], bool, Rule.ANY_TO_BOOL) is False
    # Specific beats fallback: "false" stays False when both STR_TO_BOOL and ANY_TO_BOOL are set
    assert cast("false", bool, Rule.STR_TO_BOOL | Rule.ANY_TO_BOOL) is False
    with pytest.raises(ValidationError):
        cast("true", bool, Rule.INT_TO_BOOL)

    # int rules
    assert cast(True, int, Rule.BOOL_TO_INT) == 1
    assert cast(3.0, int, Rule.FLOAT_TO_INT_EXACT) == 3
    with pytest.raises(ValidationError):
        cast(3.7, int, Rule.FLOAT_TO_INT_EXACT)
    assert cast(3.7, int, Rule.FLOAT_TO_INT_TRUNC) == 3
    assert cast(-3.7, int, Rule.FLOAT_TO_INT_TRUNC) == -3
    with pytest.raises(ValidationError):
        cast(float("inf"), int, Rule.FLOAT_TO_INT_TRUNC)
    with pytest.raises(ValidationError):
        cast(float("nan"), int, Rule.FLOAT_TO_INT_TRUNC)
    assert cast(" 42 ", int, Rule.STR_TO_INT) == 42

    # float & complex bool separation
    assert cast(3, float, Rule.INT_TO_FLOAT) == 3.0
    with pytest.raises(ValidationError):
        cast(True, float, Rule.INT_TO_FLOAT)
    assert cast(True, float, Rule.BOOL_TO_FLOAT) == 1.0
    assert cast("2.5", float, Rule.STR_TO_FLOAT) == 2.5

    assert cast(3, complex, Rule.NUMERIC_TO_COMPLEX) == 3 + 0j
    with pytest.raises(ValidationError):
        cast(True, complex, Rule.NUMERIC_TO_COMPLEX)
    assert cast(True, complex, Rule.BOOL_TO_COMPLEX) == 1 + 0j
    assert cast("1+2j", complex, Rule.STR_TO_COMPLEX) == 1 + 2j

    # str rules + bool separation + specific-beats-fallback
    assert cast(1 + 2j, str, Rule.NUMERIC_TO_STR) == "(1+2j)"
    with pytest.raises(ValidationError):
        cast(True, str, Rule.NUMERIC_TO_STR)
    assert cast(True, str, Rule.BOOL_TO_STR) == "True"
    assert cast(b"ok", str, Rule.BYTES_TO_STR) == "ok"
    assert cast([1, 2], str, Rule.ANY_TO_STR) == "[1, 2]"
    # BYTES_TO_STR beats ANY_TO_STR
    assert cast(b"ok", str, Rule.BYTES_TO_STR | Rule.ANY_TO_STR) == "ok"
    with pytest.raises(ValidationError):
        cast(b"\xff", str, Rule.BYTES_TO_STR | Rule.ANY_TO_STR)

    # bytes / bytearray rules
    assert cast(bytearray(b"a"), bytes, Rule.BYTEARRAY_TO_BYTES) == b"a"
    assert cast("a", bytes, Rule.STR_TO_BYTES) == b"a"
    assert cast(b"a", bytearray, Rule.BYTES_TO_BYTEARRAY) == bytearray(b"a")
    assert cast("a", bytearray, Rule.STR_TO_BYTEARRAY) == bytearray(b"a")


def test_bool_edge_cases_and_precedence(assert_aligned):
    class MyInt(int):
        pass

    # INT_TO_BOOL: 0/1 (including int subclasses), reject -1/2/overflow ints
    assert cast(MyInt(0), bool, Rule.INT_TO_BOOL) is False
    assert cast(MyInt(1), bool, Rule.INT_TO_BOOL) is True
    for bad_int in (-1, 2, MyInt(2), 10**30, -(10**30)):
        assert_aligned(bad_int, bool, Rule.INT_TO_BOOL, False)
        assert cast(bad_int, bool, Rule.INT_TO_BOOL | Rule.ANY_TO_BOOL) is bool(bad_int)

    # STR_TO_BOOL: ASCII whitespace, Unicode/control .strip() fallback, and near-misses
    for truthy in ("\t\n\r\v\ftrue ", "tRuE", "1", "\x1ctrue\x1d", "\u00a01\u3000"):
        assert cast(truthy, bool, Rule.STR_TO_BOOL) is True
    for falsy in ("\v\fFALSE\r\n", "fAlSe", "0", "\x1efalse\x1f", "\u20030\u00a0"):
        assert cast(falsy, bool, Rule.STR_TO_BOOL) is False

    for bad_str in (
        "",
        "   ",
        "\t\n\r\v\f",
        "\u00a0",
        "01",
        "00",
        "truee",
        "fals",
        "t",
        "f",
        "\x00true",
        "true\x00",
        "\ud800",
        "\ud800true",
    ):
        assert_aligned(bad_str, bool, Rule.STR_TO_BOOL, False)

    # Fallthrough from STR_TO_BOOL to ANY_TO_BOOL: whitespace-only "   " becomes True via bool()
    assert cast("   ", bool, Rule.STR_TO_BOOL | Rule.ANY_TO_BOOL) is True
    assert cast("", bool, Rule.STR_TO_BOOL | Rule.ANY_TO_BOOL) is False
    assert cast("yes", bool, Rule.STR_TO_BOOL | Rule.ANY_TO_BOOL) is True
    assert cast("\ud800", bool, Rule.STR_TO_BOOL | Rule.ANY_TO_BOOL) is True
    assert cast("0", bool, Rule.STR_TO_BOOL | Rule.ANY_TO_BOOL) is False

    # ANY_TO_BOOL custom __bool__ / __len__ and exception propagation
    class TruthyLen:
        def __len__(self) -> int:
            return 2

    class FalsyLen:
        def __len__(self) -> int:
            return 0

    class BrokenBool:
        def __bool__(self) -> bool:
            raise RuntimeError("bool-boom")

    assert cast(TruthyLen(), bool, Rule.ANY_TO_BOOL) is True
    assert cast(FalsyLen(), bool, Rule.ANY_TO_BOOL) is False
    with pytest.raises(RuntimeError, match="bool-boom"):
        validate(BrokenBool(), bool, Rule.ANY_TO_BOOL)
    with pytest.raises(RuntimeError, match="bool-boom"):
        cast(BrokenBool(), bool, Rule.ANY_TO_BOOL)


def test_int_float_complex_boundaries(assert_aligned):
    class MyInt(int):
        pass

    # int: subclass identity, strict bool exclusion, float/str boundaries
    sub = MyInt(7)
    assert cast(sub, int, Rule.NONE) is sub
    assert_aligned(True, int, Rule.ALL & ~Rule.BOOL_TO_INT, False)
    assert_aligned(False, int, Rule.FLOAT_TO_INT_TRUNC | Rule.ANY_TO_BOOL, False)

    assert cast(-0.0, int, Rule.FLOAT_TO_INT_EXACT) == 0
    assert cast(-3.0, int, Rule.FLOAT_TO_INT_EXACT) == -3
    assert cast(1e20, int, Rule.FLOAT_TO_INT_EXACT) == int(1e20)
    assert cast(-1e20, int, Rule.FLOAT_TO_INT_EXACT) == int(-1e20)
    assert_aligned(0.5, int, Rule.FLOAT_TO_INT_EXACT, False)
    assert cast(0.5, int, Rule.FLOAT_TO_INT_TRUNC) == 0
    assert cast(-0.5, int, Rule.FLOAT_TO_INT_TRUNC) == 0
    assert cast(1e-10, int, Rule.FLOAT_TO_INT_TRUNC) == 0
    assert cast(-3.7, int, Rule.FLOAT_TO_INT_EXACT | Rule.FLOAT_TO_INT_TRUNC) == -3
    for bad_f in (float("inf"), float("-inf"), float("nan")):
        assert_aligned(bad_f, int, Rule.ALL, False)

    assert cast("+42", int, Rule.STR_TO_INT) == 42
    assert cast("\t \n-123\r\v\f", int, Rule.STR_TO_INT) == -123
    assert cast("1_000", int, Rule.STR_TO_INT) == 1000
    assert cast("\u0661\u0662", int, Rule.STR_TO_INT) == 12
    assert cast("9" * 100, int, Rule.STR_TO_INT) == 10**100 - 1
    for bad_int_in in ("", "   ", "0x10", "3.0", "12a", "\x00", "1\x002", b"42", bytearray(b"42")):
        assert_aligned(bad_int_in, int, Rule.ALL, False)
    if hasattr(sys, "get_int_max_str_digits"):
        too_many_digits = "1" * (sys.get_int_max_str_digits() + 1)
        assert_aligned(too_many_digits, int, Rule.STR_TO_INT, False)

    # float: special float identities, int overflow, str & bool boundaries
    for special in (0.0, -0.0, float("inf"), float("-inf"), float("nan")):
        res = cast(special, float, Rule.NONE)
        assert res is special
        assert validate(special, float) is True
    assert_aligned(True, float, Rule.ALL & ~Rule.BOOL_TO_FLOAT, False)
    assert cast(False, float, Rule.BOOL_TO_FLOAT) == 0.0
    assert cast(-42, float, Rule.INT_TO_FLOAT) == -42.0
    assert_aligned(10**400, float, Rule.INT_TO_FLOAT, False)
    assert_aligned(-(10**400), float, Rule.INT_TO_FLOAT, False)
    assert cast(" \t-1e-5\n ", float, Rule.STR_TO_FLOAT) == -1e-5
    assert cast("1_2.3_4", float, Rule.STR_TO_FLOAT) == 12.34
    assert math.isinf(cast("+inf", float, Rule.STR_TO_FLOAT))
    assert math.isnan(cast("nan", float, Rule.STR_TO_FLOAT))
    for bad_flt_in in ("", "   ", "1+2j", b"3.14"):
        assert_aligned(bad_flt_in, float, Rule.ALL, False)

    # complex: special values, numeric overflows, str & bool boundaries
    c_special = complex(float("nan"), float("inf"))
    assert cast(c_special, complex, Rule.NONE) is c_special
    assert_aligned(True, complex, Rule.ALL & ~Rule.BOOL_TO_COMPLEX, False)
    assert cast(False, complex, Rule.BOOL_TO_COMPLEX) == 0j
    assert cast(-42, complex, Rule.NUMERIC_TO_COMPLEX) == -42 + 0j
    assert math.isinf(cast(float("inf"), complex, Rule.NUMERIC_TO_COMPLEX).real)
    assert math.isnan(cast(float("nan"), complex, Rule.NUMERIC_TO_COMPLEX).real)
    assert_aligned(-(10**400), complex, Rule.NUMERIC_TO_COMPLEX, False)
    assert cast("(3-4j)", complex, Rule.STR_TO_COMPLEX) == 3 - 4j
    assert cast(" 42 ", complex, Rule.STR_TO_COMPLEX) == 42 + 0j
    assert math.isnan(cast("nanj", complex, Rule.STR_TO_COMPLEX).imag)
    for bad_cmp_in in ("", "   ", "1 + 2j", b"1+2j"):
        assert_aligned(bad_cmp_in, complex, Rule.ALL, False)


def test_str_bytes_bytearray_edge_cases(assert_aligned):
    class MyStr(str):
        pass

    # str: exact surrogate & subclass, empty bytes/bytearray, memoryview rejection, precedence
    s_sub = MyStr("abc")
    assert cast(s_sub, str, Rule.NONE) is s_sub
    assert cast("\ud800", str, Rule.NONE) == "\ud800"
    assert cast(b"", str, Rule.BYTES_TO_STR) == ""
    assert cast(bytearray(b""), str, Rule.BYTES_TO_STR) == ""
    assert_aligned(memoryview(b"hi"), str, Rule.BASIC, False)

    # ANY_TO_STR without BYTES_TO_STR falls back to str(bytes)
    assert cast(b"ok", str, Rule.ANY_TO_STR) == "b'ok'"
    assert cast(True, str, Rule.ANY_TO_STR) == "True"
    assert cast(False, str, Rule.BOOL_TO_STR) == "False"
    # BYTES_TO_STR beats ANY_TO_STR even on invalid UTF-8 bytearray
    assert_aligned(bytearray(b"\xff"), str, Rule.BYTES_TO_STR | Rule.ANY_TO_STR, False)

    # NUMERIC_TO_STR covers int, float, complex, Decimal
    for num in (-7, float("inf"), 1 - 2j, Decimal("NaN")):
        assert cast(num, str, Rule.NUMERIC_TO_STR) == str(num)
    assert cast(UUID("12345678-1234-5678-1234-567812345678"), str, Rule.UUID_TO_STR) == (
        "12345678-1234-5678-1234-567812345678"
    )

    class BrokenStr:
        def __str__(self) -> str:
            raise RuntimeError("str-boom")

    with pytest.raises(RuntimeError, match="str-boom"):
        validate(BrokenStr(), str, Rule.ANY_TO_STR)
    with pytest.raises(RuntimeError, match="str-boom"):
        cast(BrokenStr(), str, Rule.ANY_TO_STR)

    # bytes / bytearray: exact identity, memoryview slices/casts, rule isolation, non-sequence rejections
    raw_b = b"abc"
    raw_ba = bytearray(b"abc")
    assert cast(raw_b, bytes, Rule.NONE) is raw_b
    assert cast(raw_ba, bytearray, Rule.NONE) is raw_ba
    assert cast("", bytes, Rule.STR_TO_BYTES) == b""
    assert cast("", bytearray, Rule.STR_TO_BYTEARRAY) == bytearray()

    sliced_mv = memoryview(b"abcdef")[1:4]
    int_mv = memoryview(b"\x01\x02\x03\x04").cast("I")
    assert cast(sliced_mv, bytes, Rule.MEMORYVIEW_TO_BYTES) == b"bcd"
    assert cast(sliced_mv, bytearray, Rule.MEMORYVIEW_TO_BYTEARRAY) == bytearray(b"bcd")
    assert cast(int_mv, bytes, Rule.MEMORYVIEW_TO_BYTES) == b"\x01\x02\x03\x04"
    assert cast(int_mv, bytearray, Rule.MEMORYVIEW_TO_BYTEARRAY) == bytearray(b"\x01\x02\x03\x04")
    assert cast(memoryview(b""), bytes, Rule.MEMORYVIEW_TO_BYTES) == b""

    assert_aligned(memoryview(b"a"), bytes, Rule.BYTEARRAY_TO_BYTES | Rule.STR_TO_BYTES, False)
    assert_aligned(
        memoryview(b"a"), bytearray, Rule.BYTES_TO_BYTEARRAY | Rule.STR_TO_BYTEARRAY, False
    )
    assert_aligned(bytearray(b"a"), bytes, Rule.MEMORYVIEW_TO_BYTES, False)
    assert_aligned(b"a", bytearray, Rule.MEMORYVIEW_TO_BYTEARRAY, False)

    for bad_bin in (3, True, [1, 2], (1, 2)):
        assert_aligned(bad_bin, bytes, Rule.ALL, False)
        assert_aligned(bad_bin, bytearray, Rule.ALL, False)


def test_empty_str_to_none(assert_aligned):
    class MyStr(str):
        pass

    # Strict / BASIC / EXTENDED reject "" for None / NoneType
    for rules in (Rule.NONE, Rule.BASIC, Rule.EXTENDED):
        assert_aligned("", None, rules, False)
        assert_aligned("", type(None), rules, False)
        assert_aligned(None, None, rules, True)

    # EMPTY_STR_TO_NONE, UNSAFE, and ALL accept "" (and empty str subclasses) -> None
    for rules in (Rule.EMPTY_STR_TO_NONE, Rule.UNSAFE, Rule.ALL):
        assert_aligned("", None, rules, True)
        assert_aligned("", type(None), rules, True)
        assert_aligned(MyStr(""), None, rules, True)
        assert cast("", None, rules) is None
        assert cast("", type(None), rules) is None
        assert cast(MyStr(""), None, rules) is None

    # Whitespace-only, non-empty strings, and other empty/falsy values are rejected
    for bad in (
        " ",
        "   ",
        "\t\n",
        "\u00a0",
        MyStr(" "),
        "none",
        "None",
        "null",
        "0",
        b"",
        bytearray(),
        [],
        (),
        {},
        set(),
        0,
        False,
    ):
        assert_aligned(bad, None, Rule.EMPTY_STR_TO_NONE, False)
        assert_aligned(bad, None, Rule.ALL, False)

    with pytest.raises(ValidationError, match=r"^Expected None, got str \(' '\)$"):
        cast(" ", None, Rule.EMPTY_STR_TO_NONE)
    with pytest.raises(ValidationError, match=r"^Expected None, got str \(''\)$"):
        cast("", None, Rule.BASIC)
