"""Tests for stdlib primitives: Decimal, UUID, Path, datetime, date, time, timedelta."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
import time as _time
from uuid import UUID

import pytest

from nanotape.casting import Caster, Rule, ValidationError, cast, validate


class MyDecimal(Decimal):
    pass


class MyUUID(UUID):
    pass


class MyPath(type(Path())):
    pass


class MyDatetime(datetime):
    pass


class MyDate(date):
    pass


class MyTime(time):
    pass


class MyTimedelta(timedelta):
    pass


def test_decimal(assert_aligned):
    d = Decimal("12.34")
    assert_aligned(d, Decimal, Rule.NONE, True)
    assert cast(d, Decimal, Rule.NONE) is d
    assert_aligned(12, Decimal, Rule.NONE, False)
    assert_aligned("12.34", Decimal, Rule.NONE, False)

    # BASIC: int (non-bool, including negative and large) and trimmed str
    assert cast(42, Decimal) == Decimal(42)
    assert cast(-42, Decimal) == Decimal(-42)
    assert cast(10**40, Decimal) == Decimal(10**40)
    assert cast(-(10**40), Decimal) == Decimal(-(10**40))
    assert cast("  3.14  ", Decimal) == Decimal("3.14")
    assert_aligned(True, Decimal, Rule.BASIC, False)
    assert_aligned(0.1, Decimal, Rule.BASIC, False)
    assert_aligned("not-a-decimal", Decimal, Rule.BASIC, False)
    assert_aligned("", Decimal, Rule.BASIC, False)

    # Special Decimal string values under STR_TO_DECIMAL
    nan_val = cast("NaN", Decimal, Rule.STR_TO_DECIMAL)
    assert nan_val.is_qnan()
    snan_val = cast("sNaN", Decimal, Rule.STR_TO_DECIMAL)
    assert snan_val.is_snan()
    pos_inf = cast("Infinity", Decimal, Rule.STR_TO_DECIMAL)
    assert pos_inf.is_infinite() and not pos_inf.is_signed()
    neg_inf = cast("-Infinity", Decimal, Rule.STR_TO_DECIMAL)
    assert neg_inf.is_infinite() and neg_inf.is_signed()
    for special in ("NaN", "sNaN", "Infinity", "-Infinity"):
        assert_aligned(special, Decimal, Rule.STR_TO_DECIMAL, True)

    # EXTENDED: finite float via Decimal(str(x)) and bool
    assert cast(0.1, Decimal, Rule.FLOAT_TO_DECIMAL) == Decimal("0.1")
    assert cast(0.1, Decimal, Rule.EXTENDED) == Decimal("0.1")
    assert_aligned(float("nan"), Decimal, Rule.EXTENDED, False)
    assert_aligned(float("inf"), Decimal, Rule.EXTENDED, False)
    assert_aligned(float("-inf"), Decimal, Rule.EXTENDED, False)

    assert cast(True, Decimal, Rule.BOOL_TO_DECIMAL) == Decimal(1)
    assert cast(False, Decimal, Rule.BOOL_TO_DECIMAL) == Decimal(0)
    assert_aligned(True, Decimal, Rule.INT_TO_DECIMAL, False)


def test_decimal_outbound_rules(assert_aligned):
    # DECIMAL_TO_INT_EXACT (positive, negative, large)
    assert cast(Decimal("3.0"), int, Rule.DECIMAL_TO_INT_EXACT) == 3
    assert cast(Decimal("-3.0"), int, Rule.DECIMAL_TO_INT_EXACT) == -3
    assert cast(Decimal("-0.0"), int, Rule.DECIMAL_TO_INT_EXACT) == 0
    assert cast(Decimal("1e30"), int, Rule.DECIMAL_TO_INT_EXACT) == 10**30
    assert cast(Decimal("-1e30"), int, Rule.DECIMAL_TO_INT_EXACT) == -(10**30)
    for bad in (
        Decimal("3.5"),
        Decimal("-3.5"),
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ):
        assert_aligned(bad, int, Rule.DECIMAL_TO_INT_EXACT, False)

    # DECIMAL_TO_INT_TRUNC + precedence over EXACT
    assert cast(Decimal("3.7"), int, Rule.DECIMAL_TO_INT_TRUNC) == 3
    assert cast(Decimal("-3.7"), int, Rule.DECIMAL_TO_INT_TRUNC) == -3
    assert cast(
        Decimal("3.7"),
        int,
        Rule.DECIMAL_TO_INT_EXACT | Rule.DECIMAL_TO_INT_TRUNC,
    ) == 3
    assert cast(
        Decimal("-3.7"),
        int,
        Rule.DECIMAL_TO_INT_EXACT | Rule.DECIMAL_TO_INT_TRUNC,
    ) == -3
    for bad in (Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity")):
        assert_aligned(bad, int, Rule.DECIMAL_TO_INT_TRUNC, False)

    # DECIMAL_TO_FLOAT
    assert cast(Decimal("2.5"), float, Rule.DECIMAL_TO_FLOAT) == 2.5
    assert cast(Decimal("-2.5"), float, Rule.DECIMAL_TO_FLOAT) == -2.5
    assert cast(Decimal("-0"), float, Rule.DECIMAL_TO_FLOAT) == 0.0
    for bad in (
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        Decimal("1e400"),
        Decimal("-1e400"),
    ):
        assert_aligned(bad, float, Rule.DECIMAL_TO_FLOAT, False)

    # NUMERIC_TO_STR includes Decimal
    assert cast(Decimal("12.30"), str, Rule.NUMERIC_TO_STR) == "12.30"
    assert Caster(Rule.NUMERIC_TO_STR).validate(Decimal("12.30"), str) is True

    # NUMERIC_TO_COMPLEX & NUMERIC_TO_TIMEDELTA accept finite Decimal
    assert cast(Decimal("2.5"), complex, Rule.NUMERIC_TO_COMPLEX) == 2.5 + 0j
    assert cast(Decimal("1.5"), timedelta, Rule.NUMERIC_TO_TIMEDELTA) == timedelta(seconds=1.5)
    for bad in (Decimal("NaN"), Decimal("Infinity"), Decimal("1e400")):
        with pytest.raises(ValidationError):
            cast(bad, complex, Rule.NUMERIC_TO_COMPLEX)
        with pytest.raises(ValidationError):
            cast(bad, timedelta, Rule.NUMERIC_TO_TIMEDELTA)


def test_uuid(assert_aligned):
    raw_str = "12345678-1234-5678-1234-567812345678"
    u = UUID(raw_str)

    assert_aligned(u, UUID, Rule.NONE, True)
    assert cast(u, UUID, Rule.NONE) is u
    assert_aligned(raw_str, UUID, Rule.NONE, False)

    # BASIC: str formats (trimmed, uppercase, braced, URN, no-hyphen) and 16-byte bytes/bytearray
    for valid_str in (
        f" {raw_str} ",
        raw_str.upper(),
        f"{{{raw_str}}}",
        f"urn:uuid:{raw_str}",
        raw_str.replace("-", ""),
    ):
        assert cast(valid_str, UUID) == u
        assert_aligned(valid_str, UUID, Rule.STR_TO_UUID, True)

    assert cast(u.bytes, UUID) == u
    assert cast(bytearray(u.bytes), UUID) == u
    assert_aligned("not-a-uuid", UUID, Rule.BASIC, False)
    assert_aligned(b"too-short", UUID, Rule.BASIC, False)
    assert_aligned(b"\x00" * 15, UUID, Rule.BYTES_TO_UUID, False)
    assert_aligned(b"\x00" * 17, UUID, Rule.BYTES_TO_UUID, False)
    assert_aligned(bytearray(15), UUID, Rule.BYTES_TO_UUID, False)
    assert_aligned(bytearray(17), UUID, Rule.BYTES_TO_UUID, False)
    assert_aligned(memoryview(u.bytes), UUID, Rule.ALL, False)
    assert_aligned(u.int, UUID, Rule.BASIC, False)

    # EXTENDED: 128-bit non-negative int (excluding bool)
    assert cast(u.int, UUID, Rule.INT_TO_UUID) == u
    assert cast(0, UUID, Rule.EXTENDED) == UUID(int=0)
    max_uuid_int = (1 << 128) - 1
    assert cast(max_uuid_int, UUID, Rule.INT_TO_UUID) == UUID(int=max_uuid_int)
    assert_aligned(-1, UUID, Rule.EXTENDED, False)
    assert_aligned(1 << 128, UUID, Rule.EXTENDED, False)
    assert_aligned(True, UUID, Rule.EXTENDED, False)
    assert_aligned(True, UUID, Rule.ALL, False)
    assert_aligned(False, UUID, Rule.ALL, False)

    # UUID_TO_STR
    assert cast(u, str, Rule.UUID_TO_STR) == raw_str
    with pytest.raises(ValidationError):
        cast(u, str, Rule.NONE)
    assert Caster(Rule.UUID_TO_STR).validate(u, str) is True

    # UUID_TO_BYTES (BASIC)
    assert cast(u, bytes) == u.bytes
    assert cast(u, bytes, Rule.UUID_TO_BYTES) == u.bytes
    assert_aligned(u, bytes, Rule.NONE, False)
    assert_aligned(u, bytes, Rule.UUID_TO_BYTES, True)
    assert_aligned(u, bytes, Rule.BASIC, True)


def test_path(assert_aligned):
    p = Path("/tmp/demo.txt")
    pp = PurePosixPath("/tmp/demo.txt")
    pw = PureWindowsPath(r"C:\Users\demo.txt")

    assert_aligned(p, Path, Rule.NONE, True)
    assert cast(p, Path, Rule.NONE) is p
    assert_aligned("/tmp/demo.txt", Path, Rule.NONE, False)
    assert_aligned(pp, Path, Rule.NONE, False)
    assert_aligned(p, PurePath, Rule.NONE, True)
    assert_aligned(pp, PurePosixPath, Rule.NONE, True)
    assert_aligned(pw, PureWindowsPath, Rule.NONE, True)
    assert_aligned(pw, PurePath, Rule.NONE, True)
    assert_aligned(pp, PureWindowsPath, Rule.ALL, False)
    assert_aligned(pw, PurePosixPath, Rule.ALL, False)

    # BASIC: str -> Path / PurePath subclass (empty, relative, Windows)
    assert cast("/tmp/demo.txt", Path) == p
    assert cast("", Path) == Path("")
    assert cast("relative/path.txt", Path) == Path("relative/path.txt")
    assert cast("/tmp/demo.txt", PurePosixPath) == pp
    assert cast(r"C:\Users\demo.txt", PureWindowsPath) == pw
    assert_aligned(123, Path, Rule.BASIC, False)

    # BASIC: BYTES_TO_PATH (bytes / bytearray, strict UTF-8)
    assert cast(b"/tmp/demo.txt", Path) == p
    assert cast(bytearray(b"/tmp/demo.txt"), Path, Rule.BYTES_TO_PATH) == p
    assert cast(b"/tmp/demo.txt", PurePosixPath, Rule.BYTES_TO_PATH) == pp
    assert_aligned(b"/tmp/demo.txt", Path, Rule.NONE, False)
    assert_aligned(b"/tmp/demo.txt", Path, Rule.STR_TO_PATH, False)
    assert_aligned(b"\xff\xfe", Path, Rule.BYTES_TO_PATH, False)
    assert_aligned(bytearray(b"\xff"), Path, Rule.ALL, False)

    # BASIC: PATH_TO_STR (Path, PurePath subclasses, custom subclass)
    assert cast(p, str) == str(p)
    assert cast(pp, str, Rule.PATH_TO_STR) == "/tmp/demo.txt"
    assert cast(pw, str, Rule.PATH_TO_STR) == r"C:\Users\demo.txt"
    assert cast(MyPath("/tmp/sub.txt"), str, Rule.PATH_TO_STR) == str(Path("/tmp/sub.txt"))
    assert_aligned(p, str, Rule.NONE, False)
    assert_aligned(p, str, Rule.PATH_TO_STR, True)


def test_datetime(assert_aligned):
    dt = datetime(2026, 12, 4, 15, 30, 0)
    d = date(2026, 12, 4)

    assert_aligned(dt, datetime, Rule.NONE, True)
    assert cast(dt, datetime, Rule.NONE) is dt
    assert_aligned("2026-12-04T15:30:00", datetime, Rule.NONE, False)
    assert_aligned(d, datetime, Rule.NONE, False)

    # BASIC: ISO-8601 str (space separator, tz-aware Python 3.10-safe offsets)
    assert cast(" 2026-12-04T15:30:00 ", datetime) == dt
    assert cast("2026-12-04 15:30:00", datetime) == dt
    assert cast("2026-12-04T15:30:00+00:00", datetime) == datetime(
        2026, 12, 4, 15, 30, 0, tzinfo=timezone.utc
    )
    offset_neg = timezone(timedelta(hours=-5, minutes=-30))
    assert cast("2026-12-04T15:30:00-05:30", datetime) == datetime(
        2026, 12, 4, 15, 30, 0, tzinfo=offset_neg
    )
    assert_aligned("not-a-dt", datetime, Rule.BASIC, False)
    assert_aligned(d, datetime, Rule.BASIC, False)
    assert_aligned(0, datetime, Rule.BASIC, False)

    # EXTENDED: date (and date subclass) -> midnight datetime; datetime preserves identity
    assert cast(d, datetime, Rule.DATE_TO_DATETIME) == datetime(2026, 12, 4, 0, 0)
    sub_d = MyDate(2026, 12, 4)
    res_from_sub = cast(sub_d, datetime, Rule.DATE_TO_DATETIME)
    assert type(res_from_sub) is datetime
    assert res_from_sub == datetime(2026, 12, 4, 0, 0)
    assert cast(dt, datetime, Rule.DATE_TO_DATETIME) is dt

    # EXTENDED: timestamp -> UTC datetime (including negative timestamps; Decimal rejected)
    assert cast(0, datetime, Rule.TIMESTAMP_TO_DATETIME) == datetime(
        1970, 1, 1, 0, 0, tzinfo=timezone.utc
    )
    assert cast(1.5, datetime, Rule.EXTENDED) == datetime(
        1970, 1, 1, 0, 0, 1, 500000, tzinfo=timezone.utc
    )
    assert cast(-86400, datetime, Rule.TIMESTAMP_TO_DATETIME) == datetime(
        1969, 12, 31, 0, 0, tzinfo=timezone.utc
    )
    assert cast(-0.5, datetime, Rule.TIMESTAMP_TO_DATETIME) == datetime(
        1969, 12, 31, 23, 59, 59, 500000, tzinfo=timezone.utc
    )
    assert_aligned(Decimal("100.5"), datetime, Rule.TIMESTAMP_TO_DATETIME, False)
    assert_aligned(Decimal("100.5"), datetime, Rule.ALL, False)
    assert_aligned(True, datetime, Rule.EXTENDED, False)
    assert_aligned(float("nan"), datetime, Rule.EXTENDED, False)
    assert_aligned(float("inf"), datetime, Rule.EXTENDED, False)
    assert_aligned(10**20, datetime, Rule.EXTENDED, False)

    # BASIC: DATETIME_TO_STR (isoformat, beats ANY_TO_STR under Rule.ALL)
    dt_utc = datetime(2026, 12, 4, 15, 30, 0, tzinfo=timezone.utc)
    assert cast(dt, str) == "2026-12-04T15:30:00"
    assert cast(dt_utc, str, Rule.DATETIME_TO_STR) == "2026-12-04T15:30:00+00:00"
    assert cast(dt, str, Rule.ALL) == "2026-12-04T15:30:00"
    assert_aligned(dt, str, Rule.NONE, False)
    assert_aligned(dt, str, Rule.DATE_TO_STR, False)

    # EXTENDED: DATETIME_TO_TIMESTAMP (aware uses offset, naive treated as UTC, pre-1970 works)
    assert_aligned(dt, float, Rule.BASIC, False)
    assert cast(datetime(1970, 1, 1, 0, 0, tzinfo=timezone.utc), float, Rule.DATETIME_TO_TIMESTAMP) == 0.0
    assert cast(datetime(1970, 1, 1, 0, 0), float, Rule.DATETIME_TO_TIMESTAMP) == 0.0
    assert cast(datetime(1970, 1, 1, 2, 0, tzinfo=timezone(timedelta(hours=2))), float, Rule.EXTENDED) == 0.0
    assert cast(datetime(1969, 12, 31, 0, 0, tzinfo=timezone.utc), float, Rule.DATETIME_TO_TIMESTAMP) == -86400.0
    assert cast(datetime(1969, 12, 31, 0, 0), float, Rule.DATETIME_TO_TIMESTAMP) == -86400.0
    assert cast(datetime(1970, 1, 1, 0, 0, 1, 500000), float, Rule.DATETIME_TO_TIMESTAMP) == 1.5
    assert_aligned(d, float, Rule.DATETIME_TO_TIMESTAMP, False)


def test_timestamp_local_time(assert_aligned):
    ts_rules = Rule.TIMESTAMP_TO_DATETIME | Rule.TIMESTAMP_LOCAL_TIME
    dt_rules = Rule.DATETIME_TO_TIMESTAMP | Rule.TIMESTAMP_LOCAL_TIME

    # Policy flag alone does not enable coercion
    assert_aligned(0, datetime, Rule.TIMESTAMP_LOCAL_TIME, False)
    assert_aligned(datetime(2026, 12, 4, 15, 30), float, Rule.TIMESTAMP_LOCAL_TIME, False)

    # Rule.ALL excludes TIMESTAMP_LOCAL_TIME and stays UTC
    all_dt = cast(0, datetime, Rule.ALL)
    assert all_dt == datetime(1970, 1, 1, 0, 0, tzinfo=timezone.utc)
    assert all_dt.tzinfo == timezone.utc
    assert cast(datetime(1970, 1, 1, 0, 0), float, Rule.ALL) == 0.0

    # TIMESTAMP_TO_DATETIME with TIMESTAMP_LOCAL_TIME returns local-aware datetime
    expected_local = datetime(1970, 1, 1, 0, 0, tzinfo=timezone.utc).astimezone()
    res = cast(0, datetime, ts_rules)
    assert res == expected_local
    assert res.tzinfo is not None
    assert res.utcoffset() == expected_local.utcoffset()
    assert_aligned(0, datetime, ts_rules, True)

    # Subclass reconstruction preserves subclass type and local tzinfo
    sub_res = cast(0, MyDatetime, ts_rules)
    assert type(sub_res) is MyDatetime
    assert sub_res == expected_local
    assert sub_res.utcoffset() == expected_local.utcoffset()

    # DATETIME_TO_TIMESTAMP with TIMESTAMP_LOCAL_TIME: naive uses local time, aware unchanged
    naive_dt = datetime(2026, 6, 15, 12, 30, 0)
    assert cast(naive_dt, float, dt_rules) == naive_dt.timestamp()
    assert_aligned(naive_dt, float, dt_rules, True)

    aware_dt = datetime(1970, 1, 1, 2, 0, tzinfo=timezone(timedelta(hours=2)))
    assert cast(aware_dt, float, dt_rules) == 0.0

    # System-level OSError from .timestamp() is converted to ValidationError with detail
    class FailingTimestampDatetime(datetime):
        def timestamp(self) -> float:
            raise OSError("simulated localtime failure")

    bad_naive = FailingTimestampDatetime(2026, 6, 15, 12, 0, 0)
    assert_aligned(bad_naive, float, dt_rules, False)
    with pytest.raises(ValidationError, match=r"OSError.*simulated localtime failure"):
        cast(bad_naive, float, dt_rules)

    # Exercise explicit non-UTC timezone on POSIX (CI runners often default to UTC)
    if hasattr(_time, "tzset"):
        old_tz = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "UTC-8"
            _time.tzset()

            local_dt = cast(0, datetime, ts_rules)
            assert local_dt.utcoffset() == timedelta(hours=8)
            assert (local_dt.year, local_dt.month, local_dt.day, local_dt.hour) == (1970, 1, 1, 8)
            assert cast(0, datetime, Rule.TIMESTAMP_TO_DATETIME).utcoffset() == timedelta(0)

            assert cast(datetime(1970, 1, 1, 8, 0), float, dt_rules) == 0.0
            assert cast(datetime(1970, 1, 1, 8, 0), float, Rule.DATETIME_TO_TIMESTAMP) == 28800.0
            assert cast(aware_dt, float, dt_rules) == 0.0

            # 9999-12-31 23:00:00 UTC is valid in UTC, but overflows datetime.max in UTC+8
            near_max_ts = (
                datetime(9999, 12, 31, 23, 0, tzinfo=timezone.utc)
                - datetime(1970, 1, 1, tzinfo=timezone.utc)
            ).total_seconds()
            assert_aligned(near_max_ts, datetime, Rule.TIMESTAMP_TO_DATETIME, True)
            assert_aligned(near_max_ts, datetime, ts_rules, False)
            with pytest.raises(ValidationError, match=r"OverflowError"):
                cast(near_max_ts, datetime, ts_rules)
        finally:
            if old_tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old_tz
            _time.tzset()


def test_date(assert_aligned):
    d = date(2026, 12, 4)
    dt = datetime(2026, 12, 4, 15, 30, 0)
    sub_dt = MyDatetime(2026, 12, 4, 15, 30, 0)

    # Critical invariant: datetime (and datetime subclass) is NOT accepted as date in NONE/BASIC/EXTENDED
    assert_aligned(d, date, Rule.NONE, True)
    assert cast(d, date, Rule.NONE) is d
    assert_aligned(dt, date, Rule.NONE, False)
    assert_aligned(dt, date, Rule.BASIC, False)
    assert_aligned(sub_dt, date, Rule.NONE, False)
    assert_aligned(sub_dt, date, Rule.EXTENDED, False)

    # BASIC: ISO-8601 str
    assert cast(" 2026-12-04 ", date) == d
    assert_aligned("not-a-date", date, Rule.BASIC, False)
    assert_aligned("2026-02-30", date, Rule.BASIC, False)
    assert_aligned("2026-12-04T15:30:00", date, Rule.BASIC, False)

    # UNSAFE: DATETIME_TO_DATE (drops time & tz, including datetime subclass)
    assert_aligned(dt, date, Rule.EXTENDED, False)
    assert cast(dt, date, Rule.DATETIME_TO_DATE) == d
    assert cast(dt, date, Rule.UNSAFE) == d
    assert cast(sub_dt, date, Rule.DATETIME_TO_DATE) == d
    assert_aligned(sub_dt, date, Rule.DATETIME_TO_DATE, True)

    # BASIC: DATE_TO_STR (isoformat; excludes datetime)
    assert cast(d, str) == "2026-12-04"
    assert cast(MyDate(2026, 12, 4), str, Rule.DATE_TO_STR) == "2026-12-04"
    assert_aligned(d, str, Rule.NONE, False)
    assert_aligned(dt, str, Rule.DATE_TO_STR, False)
    assert_aligned(sub_dt, str, Rule.DATE_TO_STR, False)


def test_time(assert_aligned):
    t = time(15, 30, 45)
    dt = datetime(2026, 12, 4, 15, 30, 45)
    assert_aligned(t, time, Rule.NONE, True)
    assert cast(t, time, Rule.NONE) is t
    assert_aligned("15:30:45", time, Rule.NONE, False)

    assert cast(" 15:30:45 ", time) == t
    assert cast("15:30:45.123456+02:00", time) == time(
        15, 30, 45, 123456, tzinfo=timezone(timedelta(hours=2))
    )
    assert_aligned("99:99:99", time, Rule.BASIC, False)
    assert_aligned("", time, Rule.BASIC, False)

    # UNSAFE: DATETIME_TO_TIME (drops date & tz)
    assert_aligned(dt, time, Rule.EXTENDED, False)
    assert cast(dt, time, Rule.UNSAFE) == t

    dt_utc = datetime(2025, 5, 1, 14, 30, 15, tzinfo=timezone.utc)
    t_utc = cast(dt_utc, time, Rule.DATETIME_TO_TIME)
    assert t_utc == time(14, 30, 15)
    assert t_utc.tzinfo is None
    with pytest.raises(ValidationError):
        cast(dt_utc, time, Rule.NONE)
    assert Caster(Rule.DATETIME_TO_TIME).validate(dt_utc, time) is True

    # BASIC: TIME_TO_STR (isoformat)
    t_aware = time(15, 30, 45, tzinfo=timezone.utc)
    assert cast(t, str) == "15:30:45"
    assert cast(t_aware, str, Rule.TIME_TO_STR) == "15:30:45+00:00"
    assert cast(t, str, Rule.ALL) == "15:30:45"
    assert_aligned(t, str, Rule.NONE, False)


def test_timedelta(assert_aligned):
    td = timedelta(seconds=90)
    assert_aligned(td, timedelta, Rule.NONE, True)
    assert cast(td, timedelta, Rule.NONE) is td
    assert_aligned(90, timedelta, Rule.NONE, False)

    # BASIC: int / float / Decimal seconds (including negative, excluding bool and non-finite/overflow)
    assert cast(90, timedelta) == td
    assert cast(-90, timedelta) == timedelta(seconds=-90)
    assert cast(1.5, timedelta) == timedelta(seconds=1.5)
    assert cast(-1.5, timedelta) == timedelta(seconds=-1.5)
    assert cast(Decimal("-1.5"), timedelta, Rule.NUMERIC_TO_TIMEDELTA) == timedelta(seconds=-1.5)
    assert_aligned(Decimal("1e20"), timedelta, Rule.NUMERIC_TO_TIMEDELTA, False)
    assert_aligned(True, timedelta, Rule.BASIC, False)
    assert_aligned(True, timedelta, Rule.ALL, False)
    assert_aligned(float("nan"), timedelta, Rule.BASIC, False)
    assert_aligned(float("inf"), timedelta, Rule.BASIC, False)
    assert_aligned(10**20, timedelta, Rule.BASIC, False)

    # STR_TO_TIMEDELTA: ISO-8601 durations + numeric seconds strings
    assert cast("PT1H30M", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(
        hours=1, minutes=30
    )
    assert cast("+PT1H", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(hours=1)
    assert cast("p1dt2h3m4s", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(
        days=1, hours=2, minutes=3, seconds=4
    )
    assert cast("P1W2D", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(weeks=1, days=2)
    assert cast("P3D", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(days=3)
    assert cast("PT0.5H", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(minutes=30)
    assert cast("  P2DT3H4M5.5S  ", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(
        days=2, hours=3, minutes=4, seconds=5.5
    )
    assert cast("-PT10S", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(seconds=-10)
    assert cast("P1W", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(weeks=1)
    assert cast("pt2,5s", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(seconds=2.5)
    assert cast("30", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(seconds=30)
    assert cast("+10", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(seconds=10)
    assert cast(" -1.5 ", timedelta, Rule.STR_TO_TIMEDELTA) == timedelta(seconds=-1.5)
    assert Caster(Rule.STR_TO_TIMEDELTA).validate("PT5M", timedelta) is True

    for bad in (
        "",
        "   ",
        "P",
        "PT",
        "-P",
        "P1Y",
        "P1M",
        "P2D1W",
        "P1D1D",
        "PT1HT2M",
        "PT10",
        "PT1,S",
        "PT1DT",
        "P1DT",
        "PX",
        "PT1D",
        "P" + "9" * 400 + "D",
        "P9999999999D",
        "PT1M1H",
        "PT1S1S",
        "PT1.S",
        "nan",
        "inf",
        "-inf",
        "1e400",
        "1e20",
        "not-a-duration",
        "\ud800",
    ):
        assert_aligned(bad, timedelta, Rule.STR_TO_TIMEDELTA, False)

    # EXTENDED: TIMEDELTA_TO_FLOAT (total_seconds)
    assert_aligned(td, float, Rule.BASIC, False)
    assert cast(td, float, Rule.TIMEDELTA_TO_FLOAT) == 90.0
    assert cast(timedelta(seconds=-1.5), float, Rule.EXTENDED) == -1.5
    assert cast(MyTimedelta(minutes=2), float, Rule.TIMEDELTA_TO_FLOAT) == 120.0
    assert_aligned(td, float, Rule.TIMEDELTA_TO_FLOAT, True)


def test_stdlib_subclass_targets(assert_aligned):
    # MyDecimal
    sub_dec = MyDecimal("1.5")
    assert_aligned(sub_dec, MyDecimal, Rule.NONE, True)
    assert cast(sub_dec, MyDecimal, Rule.NONE) is sub_dec
    assert_aligned(Decimal("1.5"), MyDecimal, Rule.NONE, False)
    assert_aligned(Decimal("1.5"), MyDecimal, Rule.ALL, False)
    for src, rule, expected in (
        (42, Rule.INT_TO_DECIMAL, MyDecimal(42)),
        ("3.14", Rule.STR_TO_DECIMAL, MyDecimal("3.14")),
        (0.5, Rule.FLOAT_TO_DECIMAL, MyDecimal("0.5")),
        (True, Rule.BOOL_TO_DECIMAL, MyDecimal(1)),
    ):
        res = cast(src, MyDecimal, rule)
        assert type(res) is MyDecimal
        assert res == expected
        assert_aligned(src, MyDecimal, rule, True)

    # MyUUID
    raw_u = "12345678-1234-5678-1234-567812345678"
    base_u = UUID(raw_u)
    sub_u = MyUUID(raw_u)
    assert_aligned(sub_u, MyUUID, Rule.NONE, True)
    assert cast(sub_u, MyUUID, Rule.NONE) is sub_u
    assert_aligned(base_u, MyUUID, Rule.NONE, False)
    assert_aligned(base_u, MyUUID, Rule.ALL, False)
    for src, rule in (
        (raw_u, Rule.STR_TO_UUID),
        (base_u.bytes, Rule.BYTES_TO_UUID),
        (bytearray(base_u.bytes), Rule.BYTES_TO_UUID),
        (base_u.int, Rule.INT_TO_UUID),
    ):
        res = cast(src, MyUUID, rule)
        assert type(res) is MyUUID
        assert res == sub_u
        assert_aligned(src, MyUUID, rule, True)

    # MyPath and PureWindowsPath
    base_p = Path("/tmp/demo.txt")
    sub_p = MyPath("/tmp/demo.txt")
    assert_aligned(sub_p, MyPath, Rule.NONE, True)
    assert cast(sub_p, MyPath, Rule.NONE) is sub_p
    assert_aligned(base_p, MyPath, Rule.NONE, False)
    assert_aligned(base_p, MyPath, Rule.ALL, False)
    res_p = cast("/tmp/demo.txt", MyPath, Rule.STR_TO_PATH)
    assert type(res_p) is MyPath
    assert res_p == sub_p

    res_win = cast(r"C:\demo.txt", PureWindowsPath, Rule.STR_TO_PATH)
    assert type(res_win) is PureWindowsPath
    assert res_win == PureWindowsPath(r"C:\demo.txt")

    # MyDatetime
    base_dt = datetime(2026, 12, 4, 15, 30, 0)
    sub_dt = MyDatetime(2026, 12, 4, 15, 30, 0)
    assert_aligned(sub_dt, MyDatetime, Rule.NONE, True)
    assert cast(sub_dt, MyDatetime, Rule.NONE) is sub_dt
    assert_aligned(base_dt, MyDatetime, Rule.NONE, False)
    # Critical: base datetime must NOT be silently truncated via DATE_TO_DATETIME
    assert_aligned(base_dt, MyDatetime, Rule.DATE_TO_DATETIME, False)
    assert_aligned(base_dt, MyDatetime, Rule.ALL, False)
    for src, rule, expected in (
        ("2026-12-04T15:30:00", Rule.STR_TO_DATETIME, sub_dt),
        (date(2026, 12, 4), Rule.DATE_TO_DATETIME, MyDatetime(2026, 12, 4, 0, 0)),
        (MyDate(2026, 12, 4), Rule.DATE_TO_DATETIME, MyDatetime(2026, 12, 4, 0, 0)),
        (0, Rule.TIMESTAMP_TO_DATETIME, MyDatetime(1970, 1, 1, 0, 0, tzinfo=timezone.utc)),
        (-86400, Rule.TIMESTAMP_TO_DATETIME, MyDatetime(1969, 12, 31, 0, 0, tzinfo=timezone.utc)),
    ):
        res = cast(src, MyDatetime, rule)
        assert type(res) is MyDatetime
        assert res == expected
        assert_aligned(src, MyDatetime, rule, True)

    # MyDate
    base_d = date(2026, 12, 4)
    sub_d = MyDate(2026, 12, 4)
    assert_aligned(sub_d, MyDate, Rule.NONE, True)
    assert cast(sub_d, MyDate, Rule.NONE) is sub_d
    assert_aligned(base_d, MyDate, Rule.NONE, False)
    assert_aligned(base_d, MyDate, Rule.ALL, False)
    dt_utc = datetime(2025, 5, 1, 14, 30, 15, tzinfo=timezone.utc)
    for src, rule, expected in (
        ("2026-12-04", Rule.STR_TO_DATE, sub_d),
        (dt_utc, Rule.DATETIME_TO_DATE, MyDate(2025, 5, 1)),
    ):
        res = cast(src, MyDate, rule)
        assert type(res) is MyDate
        assert res == expected
        assert_aligned(src, MyDate, rule, True)

    # MyTime
    base_t = time(15, 30, 45)
    sub_t = MyTime(15, 30, 45)
    assert_aligned(sub_t, MyTime, Rule.NONE, True)
    assert cast(sub_t, MyTime, Rule.NONE) is sub_t
    assert_aligned(base_t, MyTime, Rule.NONE, False)
    assert_aligned(base_t, MyTime, Rule.ALL, False)
    res_t_str = cast("15:30:45", MyTime, Rule.STR_TO_TIME)
    assert type(res_t_str) is MyTime
    assert res_t_str == sub_t

    dt_fold = datetime(2025, 11, 2, 1, 30, 15, 123456, fold=1, tzinfo=timezone.utc)
    res_t_dt = cast(dt_fold, MyTime, Rule.DATETIME_TO_TIME)
    assert type(res_t_dt) is MyTime
    assert res_t_dt == MyTime(1, 30, 15, 123456, fold=1)
    assert res_t_dt.fold == 1
    assert res_t_dt.tzinfo is None
    assert_aligned(dt_fold, MyTime, Rule.DATETIME_TO_TIME, True)

    # MyTimedelta
    base_td = timedelta(seconds=90)
    sub_td = MyTimedelta(seconds=90)
    assert_aligned(sub_td, MyTimedelta, Rule.NONE, True)
    assert cast(sub_td, MyTimedelta, Rule.NONE) is sub_td
    assert_aligned(base_td, MyTimedelta, Rule.NONE, False)
    assert_aligned(base_td, MyTimedelta, Rule.ALL, False)
    for src, rule, expected in (
        (90, Rule.NUMERIC_TO_TIMEDELTA, sub_td),
        (1.5, Rule.NUMERIC_TO_TIMEDELTA, MyTimedelta(seconds=1.5)),
        (Decimal("1.5"), Rule.NUMERIC_TO_TIMEDELTA, MyTimedelta(seconds=1.5)),
        ("PT1M30S", Rule.STR_TO_TIMEDELTA, sub_td),
        ("90", Rule.STR_TO_TIMEDELTA, sub_td),
    ):
        res = cast(src, MyTimedelta, rule)
        assert type(res) is MyTimedelta
        assert res == expected
        assert_aligned(src, MyTimedelta, rule, True)


def test_stdlib_in_dataclass():
    @dataclass
    class Event:
        id: UUID
        amount: Decimal
        log_path: Path
        when: datetime
        day: date
        duration: timedelta

    raw = {
        "id": "12345678-1234-5678-1234-567812345678",
        "amount": "19.99",
        "log_path": "/var/log/app.log",
        "when": "2026-12-04T15:30:00",
        "day": "2026-12-04",
        "duration": 30,
    }
    ev = cast(raw, Event)
    assert ev == Event(
        id=UUID("12345678-1234-5678-1234-567812345678"),
        amount=Decimal("19.99"),
        log_path=Path("/var/log/app.log"),
        when=datetime(2026, 12, 4, 15, 30, 0),
        day=date(2026, 12, 4),
        duration=timedelta(seconds=30),
    )
    assert validate(ev, Event) is True
