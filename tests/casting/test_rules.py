"""Tests for Rule bitflags, presets, composition, and rules parameter validation."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import TypedDict

import pytest

from nanotape.casting import Caster, Rule, ValidationError, cast, validate
from nanotape.casting._core import _RULE_DEFS


def test_rule_composition_and_presets():
    # Iterable of flags and bitwise operations
    assert cast("42", int, (Rule.STR_TO_INT,)) == 42
    assert cast("42", int, [Rule.STR_TO_INT, Rule.STR_TO_FLOAT]) == 42
    assert cast(42, int, ()) == 42
    with pytest.raises(ValidationError):
        cast("42", int, ())

    # Removing a flag from BASIC
    no_str_int = Rule.BASIC & ~Rule.STR_TO_INT
    assert cast(3.0, int, no_str_int) == 3
    with pytest.raises(ValidationError):
        cast("42", int, no_str_int)

    # Preset boundaries
    assert not (Rule.BOOL_TO_INT & Rule.BASIC)
    assert (Rule.BOOL_TO_INT & Rule.EXTENDED) == Rule.BOOL_TO_INT
    assert not (Rule.NUMERIC_TO_STR & Rule.BASIC)
    assert (Rule.NUMERIC_TO_STR & Rule.EXTENDED) == Rule.NUMERIC_TO_STR
    assert not (Rule.DATACLASS_TO_DICT & Rule.BASIC)
    assert (Rule.DATACLASS_TO_DICT & Rule.EXTENDED) == Rule.DATACLASS_TO_DICT
    assert not (Rule.NAMEDTUPLE_TO_DICT & Rule.BASIC)
    assert (Rule.NAMEDTUPLE_TO_DICT & Rule.EXTENDED) == Rule.NAMEDTUPLE_TO_DICT
    assert not (Rule.IGNORE_EXTRA_KEYS & Rule.EXTENDED)
    assert not (Rule.IGNORE_EXTRA_KEYS & Rule.UNSAFE)
    assert (Rule.IGNORE_EXTRA_KEYS & Rule.ALL) == Rule.IGNORE_EXTRA_KEYS
    assert not (Rule.NONE_TO_DEFAULT & Rule.BASIC)
    assert not (Rule.NONE_TO_DEFAULT & Rule.EXTENDED)
    assert not (Rule.NONE_TO_DEFAULT & Rule.UNSAFE)
    assert (Rule.NONE_TO_DEFAULT & Rule.ALL) == Rule.NONE_TO_DEFAULT
    assert not (Rule.TIMESTAMP_LOCAL_TIME & Rule.EXTENDED)
    assert not (Rule.TIMESTAMP_LOCAL_TIME & Rule.UNSAFE)
    assert not (Rule.TIMESTAMP_LOCAL_TIME & Rule.ALL)
    assert not (Rule.DATETIME_TO_DATE & Rule.EXTENDED)
    assert (Rule.DATETIME_TO_DATE & Rule.UNSAFE) == Rule.DATETIME_TO_DATE
    assert not (Rule.DATETIME_TO_TIME & Rule.EXTENDED)
    assert (Rule.DATETIME_TO_TIME & Rule.UNSAFE) == Rule.DATETIME_TO_TIME
    assert not (Rule.EMPTY_STR_TO_NONE & Rule.BASIC)
    assert not (Rule.EMPTY_STR_TO_NONE & Rule.EXTENDED)
    assert (Rule.EMPTY_STR_TO_NONE & Rule.UNSAFE) == Rule.EMPTY_STR_TO_NONE
    assert (Rule.EMPTY_STR_TO_NONE & Rule.ALL) == Rule.EMPTY_STR_TO_NONE
    for r in (
        Rule.PATH_TO_STR,
        Rule.DATETIME_TO_STR,
        Rule.DATE_TO_STR,
        Rule.TIME_TO_STR,
        Rule.ENUM_TO_VALUE,
        Rule.UUID_TO_BYTES,
        Rule.BYTES_TO_PATH,
    ):
        assert (r & Rule.BASIC) == r
        assert (r & Rule.EXTENDED) == r
        assert (r & Rule.UNSAFE) == 0
    for r in (Rule.TIMEDELTA_TO_FLOAT, Rule.DATETIME_TO_TIMESTAMP):
        assert not (r & Rule.BASIC)
        assert (r & Rule.EXTENDED) == r
        assert (r & Rule.UNSAFE) == 0
    assert Rule.ALL == (
        Rule.EXTENDED | Rule.UNSAFE | Rule.IGNORE_EXTRA_KEYS | Rule.NONE_TO_DEFAULT
    )


def test_rules_parameter_validation():
    # validate defaults to Rule.NONE; accepts positional or keyword rules, iterables, and custom flags
    assert validate("1", int) is False
    assert validate("1", int, Rule.NONE) is False
    assert validate("1", int, rules=Rule.STR_TO_INT) is True
    assert validate(3.7, int, Rule.BASIC) is False
    assert validate(3.7, int, [Rule.FLOAT_TO_INT_TRUNC]) is True
    assert validate("1", int, ()) is False

    # Removed strict parameter and invalid rules values are rejected
    with pytest.raises(TypeError):
        validate("1", int, strict=False)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        validate("1", int, True)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        validate("1", int, "basic")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        validate("1", int, -1)
    with pytest.raises(ValueError):
        validate("1", int, 1 << 127)

    # Invalid rules inputs on cast
    with pytest.raises(TypeError):
        cast(1, int, True)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        cast(1, int, "STR_TO_INT")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        cast(1, int, -1)
    valid_mask = Rule.ALL | Rule.TIMESTAMP_LOCAL_TIME
    with pytest.raises(ValueError, match="Unknown rule bit"):
        cast(1, int, 1 << valid_mask.bit_length())
    with pytest.raises(ValueError, match="Unknown rule bit"):
        cast(1, int, 1 << 127)
    with pytest.raises(ValueError, match="out of range"):
        cast(1, int, 1 << 128)


def test_rule_presets_and_single_source_integrity():
    presets = {"NONE", "BASIC", "EXTENDED", "UNSAFE", "ALL"}
    assert set(Rule.__members__) == set(_RULE_DEFS)

    combined = 0
    for name, val in _RULE_DEFS.items():
        assert getattr(Rule, name) == val
        if name in presets:
            continue
        assert val > 0 and (val & (val - 1)) == 0, f"{name} is not a single bit"
        assert (combined & val) == 0, f"{name} overlaps another rule bit"
        combined |= val

    assert Rule.NONE == 0
    assert combined == (Rule.ALL | Rule.TIMESTAMP_LOCAL_TIME)
    assert combined.bit_length() <= 128
    assert (Rule.EXTENDED & Rule.BASIC) == Rule.BASIC
    assert Rule.EXTENDED > Rule.BASIC
    assert (Rule.UNSAFE & Rule.EXTENDED) == 0
    assert (Rule.UNSAFE & Rule.IGNORE_EXTRA_KEYS) == 0
    assert (Rule.EXTENDED & Rule.IGNORE_EXTRA_KEYS) == 0
    assert (Rule.UNSAFE & Rule.NONE_TO_DEFAULT) == 0
    assert (Rule.EXTENDED & Rule.NONE_TO_DEFAULT) == 0
    assert (Rule.ALL & Rule.TIMESTAMP_LOCAL_TIME) == 0
    assert Rule.ALL == (
        Rule.EXTENDED | Rule.UNSAFE | Rule.IGNORE_EXTRA_KEYS | Rule.NONE_TO_DEFAULT
    )

    # Upper 64-bit word (hi) rules belong to the expected presets
    for basic_hi in (Rule.STR_TO_TIME, Rule.NUMERIC_TO_TIMEDELTA, Rule.STR_TO_TIMEDELTA):
        assert (Rule.BASIC & basic_hi) == basic_hi
        assert (Rule.EXTENDED & basic_hi) == basic_hi
        assert (Rule.UNSAFE & basic_hi) == 0
    for unsafe_hi in (Rule.DATETIME_TO_DATE, Rule.DATETIME_TO_TIME, Rule.EMPTY_STR_TO_NONE):
        assert (Rule.EXTENDED & unsafe_hi) == 0
        assert (Rule.UNSAFE & unsafe_hi) == unsafe_hi
        assert (Rule.ALL & unsafe_hi) == unsafe_hi

    # IntFlag bitwise operations work as expected
    toggled = Rule.BASIC ^ Rule.STR_TO_INT
    assert not (toggled & Rule.STR_TO_INT)
    assert (toggled | Rule.STR_TO_INT) == Rule.BASIC


def test_rules_128bit_boundary_and_roundtrip():
    class RuleInt(int):
        pass

    # Exercise rules_to_pylong / pylong_to_rules for lo-only, hi-only, and mixed masks
    for mask in (
        Rule.NONE,
        Rule.INT_TO_BOOL,
        Rule.STR_TO_TIME,
        Rule.STR_TO_TIMEDELTA,
        Rule.INT_TO_BOOL | Rule.STR_TO_TIMEDELTA,
        Rule.BASIC,
        Rule.ALL,
    ):
        assert Caster(mask).rules == mask
        assert Caster(int(mask)).rules == mask
        assert Caster(RuleInt(mask)).rules == mask

    # Raw ints and int subclasses work directly with validate and cast
    assert validate("15:30:00", time, int(Rule.STR_TO_TIME)) is True
    assert cast("15:30:00", time, RuleInt(Rule.STR_TO_TIME)) == time(15, 30, 0)
    assert cast("PT5S", timedelta, int(Rule.STR_TO_TIMEDELTA)) == timedelta(seconds=5)
    dt = datetime(2026, 12, 4, 15, 30, 0)
    assert cast(dt, date, int(Rule.DATETIME_TO_DATE)) == date(2026, 12, 4)
    assert cast(dt, time, int(Rule.DATETIME_TO_TIME)) == time(15, 30, 0)
    assert cast("", None, int(Rule.EMPTY_STR_TO_NONE)) is None
    assert Caster(int(Rule.NONE_TO_DEFAULT)).rules == Rule.NONE_TO_DEFAULT
    assert cast(42, int, 0) == 42

    # Out-of-range and unknown high bits
    for bad_oob in (-1, -(1 << 100), 1 << 128, 1 << 200):
        with pytest.raises(ValueError, match="out of range"):
            validate(1, int, bad_oob)
        with pytest.raises(ValueError, match="out of range"):
            cast(1, int, bad_oob)

    valid_mask = Rule.ALL | Rule.TIMESTAMP_LOCAL_TIME
    unknown_mixed = (1 << 127) | int(Rule.STR_TO_INT)
    with pytest.raises(ValueError, match=r"Unknown rule bit\(s\) in mask: 0x"):
        cast(1, int, unknown_mixed)
    with pytest.raises(ValueError, match="Unknown rule bit"):
        validate(1, int, 1 << valid_mask.bit_length())


def test_rules_iterable_parsing_and_errors():
    class CustomIter:
        def __init__(self, items):
            self._items = items

        def __iter__(self):
            return iter(self._items)

    # Various valid iterables, duplicates, combined masks, and raw ints
    assert cast("42", int, {Rule.STR_TO_INT, Rule.STR_TO_FLOAT}) == 42
    assert cast("42", int, frozenset({Rule.STR_TO_INT})) == 42
    assert cast("42", int, (r for r in (Rule.STR_TO_INT, Rule.STR_TO_INT))) == 42
    assert validate("42", int, (r for r in ())) is False
    assert validate("42", int, CustomIter([int(Rule.STR_TO_INT)])) is True
    assert validate("42", int, {Rule.STR_TO_INT: 1}) is True
    class PairTD(TypedDict):
        x: int

    assert cast({"x": "1", "extra": 2}, PairTD, [Rule.BASIC, Rule.IGNORE_EXTRA_KEYS]) == {"x": 1}
    assert cast("PT10S", timedelta, [int(Rule.STR_TO_INT), int(Rule.STR_TO_TIMEDELTA)]) == timedelta(
        seconds=10
    )

    # Rejected types (bool, str, bytes, bytearray, non-iterables)
    for bad_type in (False, b"STR_TO_INT", bytearray(b"STR_TO_INT"), 1.5, None, object()):
        with pytest.raises(TypeError):
            validate(1, int, bad_type)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            cast(1, int, bad_type)  # type: ignore[arg-type]

    # Invalid elements inside iterables
    for bad_elem in (True, False, "STR_TO_INT", None, 1.5):
        with pytest.raises(TypeError):
            validate("42", int, [Rule.STR_TO_INT, bad_elem])  # type: ignore[list-item]
        with pytest.raises(TypeError):
            cast("42", int, [Rule.STR_TO_INT, bad_elem])  # type: ignore[list-item]

    for bad_int_elem in (-1, 1 << 127, 1 << 128):
        with pytest.raises(ValueError):
            validate("42", int, [Rule.STR_TO_INT, bad_int_elem])
        with pytest.raises(ValueError):
            cast("42", int, [Rule.STR_TO_INT, bad_int_elem])

    # Exceptions raised during iteration propagate instead of becoming TypeError
    def failing_gen():
        yield Rule.STR_TO_INT
        raise RuntimeError("iter-boom")

    class FailingIterable:
        def __iter__(self):
            raise RuntimeError("start-boom")

    with pytest.raises(RuntimeError, match="iter-boom"):
        validate("42", int, failing_gen())
    with pytest.raises(RuntimeError, match="iter-boom"):
        cast("42", int, failing_gen())
    with pytest.raises(RuntimeError, match="start-boom"):
        validate("42", int, FailingIterable())
    with pytest.raises(RuntimeError, match="start-boom"):
        cast("42", int, FailingIterable())
