"""Value constraints for typing.Annotated."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import re
import types
from typing import Any, NewType, get_origin


def _validate_length_bound(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{name} must be >= 0, got {value}")


@dataclass(frozen=True, slots=True)
class MinLen:
    """Require len(value) >= min_length."""

    min_length: int

    def __post_init__(self) -> None:
        _validate_length_bound(self.min_length, "min_length")


@dataclass(frozen=True, slots=True)
class MaxLen:
    """Require len(value) <= max_length."""

    max_length: int

    def __post_init__(self) -> None:
        _validate_length_bound(self.max_length, "max_length")


@dataclass(frozen=True, slots=True)
class Gt:
    """Require value > gt."""

    gt: Any


@dataclass(frozen=True, slots=True)
class Ge:
    """Require value >= ge."""

    ge: Any


@dataclass(frozen=True, slots=True)
class Lt:
    """Require value < lt."""

    lt: Any


@dataclass(frozen=True, slots=True)
class Le:
    """Require value <= le."""

    le: Any


@dataclass(frozen=True, slots=True)
class Pattern:
    """Require re.search(pattern, value) to match."""

    pattern: str | bytes | re.Pattern[Any]

    def __post_init__(self) -> None:
        if isinstance(self.pattern, re.Pattern):
            return
        if not isinstance(self.pattern, (str, bytes)):
            raise TypeError(
                f"pattern must be str, bytes, or re.Pattern, got {type(self.pattern).__name__}"
            )
        compiled = re.compile(self.pattern)
        object.__setattr__(self, "pattern", compiled)


@dataclass(frozen=True, slots=True)
class Predicate:
    """Require bool(func(value)) to be True."""

    func: Callable[[Any], Any]

    def __post_init__(self) -> None:
        if not callable(self.func):
            raise TypeError(f"func must be callable, got {type(self.func).__name__}")


_UNSIZED_TYPES = (int, float, bool, complex, types.NoneType)
_NON_PATTERN_TYPES = (int, float, bool, complex, types.NoneType, list, tuple, set, frozenset, dict)


def _unwrap_newtype(typ: Any) -> Any:
    while isinstance(typ, NewType):
        typ = typ.__supertype__
    return typ


def _merge_bound(current: Any, candidate: Any, keep_max: bool) -> Any:
    if current is None:
        return candidate
    try:
        if keep_max:
            return candidate if candidate > current else current
        return candidate if candidate < current else current
    except TypeError:
        return candidate


def _extract_single_pattern(raw: Any) -> tuple[Callable[[Any], Any], Any]:
    if isinstance(raw, re.Pattern):
        return (raw.search, raw.pattern)
    if isinstance(raw, (str, bytes)):
        compiled = re.compile(raw)
        return (compiled.search, compiled.pattern)
    raise TypeError(
        f"pattern must be str, bytes, or re.Pattern, got {type(raw).__name__}"
    )


def extract_constraints(
    metadata: Sequence[Any], inner_type: Any
) -> tuple[
    int,
    int,
    Any,
    Any,
    Any,
    Any,
    tuple[tuple[Callable[[Any], Any], Any], ...],
    tuple[Callable[[Any], Any], ...],
] | None:
    """Extract and validate constraints from Annotated metadata.

    Supports nanotape.casting constraint classes and duck-typed annotated-types objects.
    Unknown metadata objects are ignored.
    Returns None if no recognized constraints are present.
    """
    min_len = -1
    max_len = -1
    gt: Any = None
    ge: Any = None
    lt: Any = None
    le: Any = None
    patterns: list[tuple[Callable[[Any], Any], Any]] = []
    predicates: list[Callable[[Any], Any]] = []
    found = False

    for meta in metadata:
        if isinstance(meta, MinLen):
            found = True
            min_len = max(min_len, meta.min_length)
            continue
        if isinstance(meta, MaxLen):
            found = True
            max_len = meta.max_length if max_len < 0 else min(max_len, meta.max_length)
            continue
        if isinstance(meta, Gt):
            found = True
            gt = _merge_bound(gt, meta.gt, keep_max=True)
            continue
        if isinstance(meta, Ge):
            found = True
            ge = _merge_bound(ge, meta.ge, keep_max=True)
            continue
        if isinstance(meta, Lt):
            found = True
            lt = _merge_bound(lt, meta.lt, keep_max=False)
            continue
        if isinstance(meta, Le):
            found = True
            le = _merge_bound(le, meta.le, keep_max=False)
            continue
        if isinstance(meta, Pattern):
            found = True
            patterns.append(_extract_single_pattern(meta.pattern))
            continue
        if isinstance(meta, Predicate):
            found = True
            predicates.append(meta.func)
            continue

        # Duck-type annotated-types compatible objects (Len, MinLen, MaxLen,
        # Gt, Ge, Lt, Le, Interval, Predicate, etc.).
        meta_min = getattr(meta, "min_length", None)
        meta_max = getattr(meta, "max_length", None)
        meta_gt = getattr(meta, "gt", None)
        meta_ge = getattr(meta, "ge", None)
        meta_lt = getattr(meta, "lt", None)
        meta_le = getattr(meta, "le", None)
        meta_pattern = getattr(meta, "pattern", None)
        meta_func = getattr(meta, "func", None)

        if meta_min is not None:
            _validate_length_bound(meta_min, "min_length")
            found = True
            min_len = max(min_len, meta_min)
        if meta_max is not None:
            _validate_length_bound(meta_max, "max_length")
            found = True
            max_len = meta_max if max_len < 0 else min(max_len, meta_max)
        if meta_gt is not None:
            found = True
            gt = _merge_bound(gt, meta_gt, keep_max=True)
        if meta_ge is not None:
            found = True
            ge = _merge_bound(ge, meta_ge, keep_max=True)
        if meta_lt is not None:
            found = True
            lt = _merge_bound(lt, meta_lt, keep_max=False)
        if meta_le is not None:
            found = True
            le = _merge_bound(le, meta_le, keep_max=False)
        if meta_pattern is not None and not isinstance(meta, (type, re.Pattern)):
            found = True
            patterns.append(_extract_single_pattern(meta_pattern))
        if meta_func is not None and callable(meta_func) and not callable(meta):
            found = True
            predicates.append(meta_func)

    if not found:
        return None

    if min_len >= 0 and max_len >= 0 and min_len > max_len:
        raise ValueError(f"min_length ({min_len}) cannot exceed max_length ({max_len})")

    base_type = _unwrap_newtype(inner_type)
    base_origin = get_origin(base_type)
    check_type = base_origin if base_origin is not None else base_type

    if (min_len >= 0 or max_len >= 0) and (
        check_type is None or check_type in _UNSIZED_TYPES
    ):
        raise TypeError(f"Length constraint is not supported for type {inner_type!r}")

    if patterns and (check_type is None or check_type in _NON_PATTERN_TYPES):
        raise TypeError(f"Pattern constraint is not supported for type {inner_type!r}")

    return (
        min_len,
        max_len,
        gt,
        ge,
        lt,
        le,
        tuple(patterns),
        tuple(predicates),
    )
