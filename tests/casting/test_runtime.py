"""Tests for runtime safety: spec cache, GC, recursion protection, mutation, concurrency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, make_dataclass
import datetime as dt
from decimal import Decimal
import enum
import gc
from pathlib import Path
from typing import Annotated, Literal, NamedTuple, Optional, TypedDict
from uuid import UUID
import weakref

import pytest

from nanotape.casting import Caster, Rule, ValidationError, cast, validate
from nanotape.casting.spec import compile_spec


# ---------------------------------------------------------------------------
# Spec cache & lifecycle
# ---------------------------------------------------------------------------


def test_spec_cache_eviction_above_max():
    # Exceeding CASTING_SPEC_CACHE_MAX (4096) clears the cache cleanly and releases
    # previously cached types without breaking subsequent lookups.
    Sentinel = make_dataclass("CacheEvictSentinel", [("x", int)])
    assert validate(Sentinel(1), Sentinel) is True
    ref = weakref.ref(Sentinel)
    del Sentinel

    for i in range(4200):
        typ = Literal[i]
        assert validate(i, typ) is True

    gc.collect()
    assert ref() is None

    # Earlier and new types continue to work after cache clear.
    assert cast(0, Literal[0]) == 0
    assert validate(4200, Literal[4200]) is True
    assert validate(4201, Literal[4200]) is False


def test_unhashable_type_annotation_repeated_calls():
    unhashable_int = Annotated[int, {"k": 1}]
    unhashable_list = list[Annotated[int, {"k": 1}]]
    caster = Caster(Rule.BASIC)

    for i in range(10):
        assert validate(i, unhashable_int) is True
        assert validate(str(i), unhashable_int) is False
        assert validate(str(i), unhashable_int, Rule.BASIC) is True
        assert cast(str(i), unhashable_int) == i
        assert caster.validate(str(i), unhashable_int) is True
        assert caster.cast(str(i), unhashable_int) == i
        assert cast([str(i), i + 1], unhashable_list) == [i, i + 1]

    with pytest.raises(ValidationError):
        cast("not-an-int", unhashable_int)


def test_recursive_spec_gc_collectible():
    @dataclass
    class LocalNode:
        value: int
        # Use PEP 604 union so Python 3.10's typing._tp_cache does not retain LocalNode.
        child: LocalNode | None = None

    globals()["LocalNode"] = LocalNode
    try:
        spec = compile_spec(LocalNode)
        ref = weakref.ref(LocalNode)
        del spec, LocalNode
    finally:
        globals().pop("LocalNode", None)

    gc.collect()
    assert ref() is None


def test_mutually_recursive_dataclasses_gc_collectible():
    @dataclass
    class MutualA:
        b: MutualB | None = None

    @dataclass
    class MutualB:
        a: MutualA | None = None

    globals()["MutualA"] = MutualA
    globals()["MutualB"] = MutualB
    try:
        spec = compile_spec(MutualA)
        ref_a = weakref.ref(MutualA)
        ref_b = weakref.ref(MutualB)
        del spec, MutualA, MutualB
    finally:
        globals().pop("MutualA", None)
        globals().pop("MutualB", None)

    gc.collect()
    assert ref_a() is None
    assert ref_b() is None


def test_recursive_typeddict_gc_collectible():
    class LocalTreeTD(TypedDict):
        value: int
        children: list[LocalTreeTD]

    globals()["LocalTreeTD"] = LocalTreeTD
    try:
        spec = compile_spec(LocalTreeTD)
        ref = weakref.ref(LocalTreeTD)
        del spec, LocalTreeTD
    finally:
        globals().pop("LocalTreeTD", None)

    gc.collect()
    assert ref() is None


def test_recursive_namedtuple_gc_collectible():
    class LocalRecNT(NamedTuple):
        value: int
        child: LocalRecNT | None = None

    globals()["LocalRecNT"] = LocalRecNT
    try:
        spec = compile_spec(LocalRecNT)
        ref = weakref.ref(LocalRecNT)
        del spec, LocalRecNT
    finally:
        globals().pop("LocalRecNT", None)

    gc.collect()
    assert ref() is None


def test_arbitrary_class_unhashable_metaclass_and_gc():
    class UnhashableMeta(type):
        __hash__ = None  # type: ignore[assignment]

    class UnhashableClass(metaclass=UnhashableMeta):
        pass

    obj = UnhashableClass()
    caster = Caster(Rule.BASIC)
    for _ in range(5):
        assert validate(obj, UnhashableClass) is True
        assert validate(1, UnhashableClass) is False
        assert cast(obj, UnhashableClass) is obj
        assert caster.validate(obj, UnhashableClass) is True
        assert caster.cast(obj, UnhashableClass) is obj

    class LocalCustom:
        pass

    spec = compile_spec(LocalCustom)
    ref = weakref.ref(LocalCustom)
    del spec, LocalCustom
    gc.collect()
    assert ref() is None


# ---------------------------------------------------------------------------
# Recursion depth protection (Py_EnterRecursiveCall)
# ---------------------------------------------------------------------------


@dataclass
class _TreeNode:
    value: int
    children: list[_TreeNode] = field(default_factory=list)


class _TreeTD(TypedDict):
    value: int
    children: list[_TreeTD]


def test_cyclic_typeddict_raises_recursion_error():
    d: dict = {"value": 1}
    d["children"] = [d]

    for rules in (Rule.NONE, Rule.BASIC):
        with pytest.raises(RecursionError):
            validate(d, _TreeTD, rules)
        with pytest.raises(RecursionError):
            cast(d, _TreeTD, rules)

    # default must not swallow RecursionError
    with pytest.raises(RecursionError):
        cast(d, _TreeTD, Rule.BASIC, default=None)


def test_cyclic_dataclass_dict_and_instance_raise_recursion_error():
    d: dict = {"value": 1}
    d["children"] = [d]

    # Under Rule.NONE, a dict is not a _TreeNode instance (no recursion).
    assert validate(d, _TreeNode, Rule.NONE) is False
    with pytest.raises(ValidationError):
        cast(d, _TreeNode, Rule.NONE)

    # Under Rule.BASIC, dict->dataclass recurses and raises RecursionError cleanly.
    with pytest.raises(RecursionError):
        validate(d, _TreeNode, Rule.BASIC)
    with pytest.raises(RecursionError):
        cast(d, _TreeNode, Rule.BASIC)
    with pytest.raises(RecursionError):
        cast(d, _TreeNode, Rule.BASIC, default=None)

    # Cyclic _TreeNode instance raises RecursionError under both Rule.NONE and Rule.BASIC.
    node = _TreeNode(1, [])
    node.children.append(node)

    for rules in (Rule.NONE, Rule.BASIC):
        with pytest.raises(RecursionError):
            validate(node, _TreeNode, rules)
        with pytest.raises(RecursionError):
            cast(node, _TreeNode, rules)

    with pytest.raises(RecursionError):
        cast(node, _TreeNode, Rule.BASIC, default=None)
    with pytest.raises(RecursionError):
        cast("bad", _TreeNode, Rule.BASIC, default=node)


# ---------------------------------------------------------------------------
# Container mutation safety
# ---------------------------------------------------------------------------


def test_list_mutation_during_validate_none():
    raw: list = []

    @dataclass
    class MutatingBox:
        x: int = 1

    class ClearingBox(MutatingBox):
        def __init__(self) -> None:
            pass

        @property
        def x(self) -> int:
            raw.clear()
            return 1

    raw.extend([ClearingBox(), MutatingBox(2)])
    with pytest.raises(IndexError):
        validate(raw, list[MutatingBox], Rule.NONE)


def test_container_mutation_during_cast_is_safe():
    # Mutating the input list while casting an element must not crash (borrowed-ref safety).
    raw: list = []

    class Mutator:
        def __bool__(self) -> bool:
            raw.clear()
            return True

    raw.extend([Mutator(), 1])
    with pytest.raises(IndexError):
        cast(raw, list[bool], Rule.ANY_TO_BOOL)


def test_list_mutation_during_cast_after_partial_population():
    # Case 1: out is allocated at index 0, then raw is cleared at index 1.
    raw1: list = []

    class Mutator1:
        def __bool__(self) -> bool:
            raw1.clear()
            return True

    raw1.extend([1, Mutator1(), 2])
    with pytest.raises(IndexError):
        cast(raw1, list[bool], Rule.ANY_TO_BOOL)

    # Case 2: index 0 is unchanged (out stays NULL), then raw is cleared at index 1
    # right before the copy-on-change backfill loop reads index 0.
    raw2: list = []

    class Mutator2:
        def __bool__(self) -> bool:
            raw2.clear()
            return True

    raw2.extend([True, Mutator2(), 1])
    with pytest.raises(IndexError):
        cast(raw2, list[bool], Rule.ANY_TO_BOOL)


def test_list_to_tuple_mutation_during_cast():
    for target in (tuple[bool, ...], tuple[bool, bool, bool]):
        raw: list = []

        class Mutator:
            def __bool__(self) -> bool:
                raw.clear()
                return True

        raw.extend([1, Mutator(), 2])
        with pytest.raises(IndexError):
            cast(raw, target, Rule.LIST_TO_TUPLE | Rule.ANY_TO_BOOL)


def test_dict_mutation_during_validate_and_cast():
    # Cast: PyDict_Next holds strong refs to k and v during cast_dict_entry.
    d_cast: dict = {}

    class DictMutator:
        def __bool__(self) -> bool:
            d_cast.clear()
            return True

    d_cast["a"] = DictMutator()
    d_cast["b"] = 1
    res = cast(d_cast, dict[str, bool], Rule.ANY_TO_BOOL)
    assert res == {"a": True}

    # Validate (Rule.NONE): PyDict_Next holds strong refs to k and v during validate_strict.
    d_val: dict = {}

    @dataclass
    class ValBox:
        x: int = 1

    class ClearingValBox(ValBox):
        def __init__(self) -> None:
            pass

        @property
        def x(self) -> int:
            d_val.clear()
            return 1

    d_val["a"] = ClearingValBox()
    d_val["b"] = ValBox(2)
    assert validate(d_val, dict[str, ValBox], Rule.NONE) is True


def test_typeddict_iter_to_dict_pair_mutation_is_safe():
    class SimpleTD(TypedDict):
        a: int

    pair: list = []

    class ClearingKey(str):
        def __hash__(self) -> int:
            pair.clear()
            return super().__hash__()

    pair.extend([ClearingKey("a"), 42])
    assert cast([pair], SimpleTD, Rule.ITER_TO_DICT) == {"a": 42}


# ---------------------------------------------------------------------------
# Concurrency
# ---------------------------------------------------------------------------


def test_concurrent_recursive_spec_compilation():
    @dataclass
    class RecNode:
        value: int
        next: Optional["RecNode"] = None

    # Expose RecNode in module globals for get_type_hints resolution on Python 3.10+
    globals()["RecNode"] = RecNode
    try:
        def worker(i: int) -> RecNode:
            return cast({"value": str(i), "next": {"value": str(i + 1)}}, RecNode)

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(worker, range(32)))

        for i, res in enumerate(results):
            assert res == RecNode(i, RecNode(i + 1))
    finally:
        globals().pop("RecNode", None)


class _Color(enum.IntEnum):
    RED = 1
    GREEN = 2
    BLUE = 3


class _PointNT(NamedTuple):
    x: int
    y: int


class _MetaTD(TypedDict):
    tag: str
    score: Decimal


@dataclass
class _Record:
    id: UUID
    color: _Color
    point: _PointNT
    meta: _MetaTD
    payload: int | str
    path: Path
    created: dt.datetime
    day: dt.date
    at: dt.time
    ttl: dt.timedelta


def test_concurrent_validate_cast_and_caster_across_types():
    basic_caster = Caster(Rule.BASIC)
    strict_caster = Caster(Rule.NONE)
    uid_str = "12345678-1234-5678-1234-567812345678"

    def worker(i: int) -> _Record:
        raw = {
            "id": uid_str,
            "color": str((i % 3) + 1),
            "point": [str(i), str(i + 1)],
            "meta": {"tag": f"t{i}", "score": f"{i}.5"},
            "payload": i if i % 2 == 0 else f"s{i}",
            "path": f"/tmp/item_{i}",
            "created": "2026-01-02T03:04:05",
            "day": "2026-01-02",
            "at": "03:04:05",
            "ttl": str(i + 10),
        }
        assert validate(raw, _Record, Rule.NONE) is False
        assert validate(raw, _Record, Rule.BASIC) is True
        assert basic_caster.validate(raw, _Record) is True
        assert strict_caster.validate(raw, _Record) is False

        rec = basic_caster.cast(raw, _Record)
        assert validate(rec, _Record, Rule.NONE) is True
        assert strict_caster.validate(rec, _Record) is True
        assert strict_caster.cast(rec, _Record) is rec
        assert cast(raw, _Record) == rec
        return rec

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(64)))

    for i, rec in enumerate(results):
        assert rec == _Record(
            id=UUID(uid_str),
            color=_Color((i % 3) + 1),
            point=_PointNT(i, i + 1),
            meta={"tag": f"t{i}", "score": Decimal(f"{i}.5")},
            payload=i if i % 2 == 0 else f"s{i}",
            path=Path(f"/tmp/item_{i}"),
            created=dt.datetime(2026, 1, 2, 3, 4, 5),
            day=dt.date(2026, 1, 2),
            at=dt.time(3, 4, 5),
            ttl=dt.timedelta(seconds=i + 10),
        )

