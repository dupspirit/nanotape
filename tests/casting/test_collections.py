"""Tests for collection types: list, tuple, set, frozenset, dict."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Mapping
from types import MappingProxyType
from typing import Optional, Tuple

import pytest

from nanotape.casting import Rule, ValidationError, cast, validate


def test_lists_and_dicts():
    assert validate([1, 2, 3], list) is True
    assert validate([1, 2, 3], list[int]) is True
    assert validate([1, "2"], list[int]) is False
    assert validate([1, "2"], list[int], Rule.BASIC) is True
    assert validate((1, 2), list[int]) is False
    assert validate((1, 2), list[int], Rule.BASIC) is True

    raw = [1, 2, 3]
    out = cast(raw, list[int])
    assert out == [1, 2, 3]
    assert out is raw

    assert cast([1, "2", 3], list[int]) == [1, 2, 3]
    assert cast(("1", "2"), list[int]) == [1, 2]

    assert validate({"a": 1}, dict) is True
    assert validate({"a": [1, None]}, dict[str, list[Optional[int]]]) is True
    assert validate({"a": [1, "x"]}, dict[str, list[Optional[int]]]) is False
    assert validate({"a": [1, "2"]}, dict[str, list[int | None]], Rule.BASIC) is True
    assert cast({b"1": ["10", None]}, dict[str, list[Optional[int]]]) == {
        "1": [10, None]
    }

    with pytest.raises(ValidationError):
        cast({"a": "bad"}, dict[str, int])


def test_tuples():
    # bare & variadic tuple
    assert validate((1, "a"), tuple) is True
    assert validate((1, "a"), Tuple) is True
    assert validate([1, "a"], tuple) is False
    assert validate([1, "a"], tuple, Rule.BASIC) is True
    assert validate("ab", tuple, Rule.BASIC) is False
    assert validate((1, 2), tuple[int, ...]) is True
    assert validate((1, "2"), tuple[int, ...]) is False
    assert validate([1, "2"], tuple[int, ...], Rule.BASIC) is True

    assert cast((1, "a"), tuple, Rule.NONE) == (1, "a")
    assert cast([1, "a"], Tuple) == (1, "a")
    assert cast(["1", "2"], tuple[int, ...]) == (1, 2)

    # fixed-length & empty tuple
    assert validate((1, "a"), tuple[int, str]) is True
    assert validate((1,), tuple[int, str]) is False
    assert validate((1, "a", 3), tuple[int, str]) is False
    assert validate(["1", b"2"], tuple[int, str], Rule.BASIC) is True
    assert validate((), tuple[()]) is True
    assert validate((), Tuple[()]) is True
    assert validate([], tuple[()], Rule.BASIC) is True
    assert validate((1,), tuple[()]) is False

    assert cast(["1", b"2"], tuple[int, str]) == (1, "2")
    assert cast([], tuple[()]) == ()
    assert cast((), Tuple[()], Rule.NONE) == ()

    with pytest.raises(ValidationError):
        cast([1, 2], tuple[int, ...], Rule.NONE)
    with pytest.raises(ValidationError):
        cast((1,), tuple[int, str], Rule.NONE)
    with pytest.raises(ValidationError):
        cast("ab", tuple[str, ...])


def test_sets_and_frozensets():
    # set
    assert validate({1, 2}, set) is True
    assert validate(frozenset({1, 2}), set) is False
    assert validate([1, 2], set) is False
    assert validate(frozenset({1, 2}), set, Rule.BASIC) is True
    assert validate([1, "2"], set[int], Rule.BASIC) is True
    assert validate("abc", set[str], Rule.BASIC) is False
    assert validate([[1]], set, Rule.BASIC) is False
    assert validate([[1]], set[list[int]], Rule.BASIC) is False
    assert validate([], set[list[int]], Rule.BASIC) is True
    assert validate([[1, 2]], set[tuple[int, ...]], Rule.BASIC) is True

    s = cast(["1", "2", "1"], set[int])
    assert s == {1, 2} and type(s) is set
    assert cast(frozenset({1, 2}), set[int]) == {1, 2}
    assert cast([[1, 2]], set[tuple[int, ...]]) == {(1, 2)}
    with pytest.raises(ValidationError):
        cast([1, 2], set[int], Rule.NONE)
    with pytest.raises(ValidationError):
        cast([[1]], set)
    with pytest.raises(ValidationError):
        cast([[1]], set[list[int]])

    # frozenset
    assert validate(frozenset({1, 2}), frozenset) is True
    assert validate({1, 2}, frozenset) is False
    assert validate({1, "2"}, frozenset[int], Rule.BASIC) is True
    assert validate(("1", "2"), frozenset[int], Rule.BASIC) is True
    assert validate("abc", frozenset[str], Rule.BASIC) is False
    assert validate([[1]], frozenset, Rule.BASIC) is False

    fs = cast(["1", "2"], frozenset[int])
    assert fs == frozenset({1, 2}) and type(fs) is frozenset
    assert cast({1, 2}, frozenset[int]) == frozenset({1, 2})
    with pytest.raises(ValidationError):
        cast({1, 2}, frozenset[int], Rule.NONE)
    with pytest.raises(ValidationError):
        cast([[1]], frozenset)


def test_collection_rules_and_iter_exclusions():
    # list
    assert cast((1, 2), list[int], Rule.TUPLE_TO_LIST) == [1, 2]
    assert sorted(cast({1, 2}, list[int], Rule.SET_TO_LIST)) == [1, 2]
    assert cast((x for x in range(3)), list[int], Rule.ITER_TO_LIST) == [0, 1, 2]
    assert cast("abc", list[str], Rule.STR_TO_LIST) == ["a", "b", "c"]
    # ITER_TO_* must exclude str, bytes, bytearray, Mapping
    for bad in ("abc", b"abc", bytearray(b"abc"), {"a": 1}, MappingProxyType({"a": 1})):
        with pytest.raises(ValidationError):
            cast(bad, list, Rule.ITER_TO_LIST)

    # tuple (var & fixed)
    assert cast([1, 2], tuple[int, ...], Rule.LIST_TO_TUPLE) == (1, 2)
    assert sorted(cast({1, 2}, tuple[int, ...], Rule.SET_TO_TUPLE)) == [1, 2]
    assert cast((x for x in range(2)), tuple[int, int], Rule.ITER_TO_TUPLE) == (0, 1)
    with pytest.raises(ValidationError):
        cast((x for x in range(3)), tuple[int, int], Rule.ITER_TO_TUPLE)
    with pytest.raises(ValidationError):
        cast((x for x in range(1)), tuple[int, int], Rule.ITER_TO_TUPLE)
    assert cast("ab", tuple[str, str], Rule.STR_TO_TUPLE) == ("a", "b")
    for bad in ("ab", b"ab", {"a": 1}):
        with pytest.raises(ValidationError):
            cast(bad, tuple, Rule.ITER_TO_TUPLE)

    # set / frozenset
    assert cast(frozenset({1, 2}), set[int], Rule.FROZENSET_TO_SET) == {1, 2}
    assert cast({1, 2}, frozenset[int], Rule.SET_TO_FROZENSET) == frozenset({1, 2})
    with pytest.raises(ValidationError):
        cast({1, 2}, frozenset[int], Rule.FROZENSET_TO_SET)
    with pytest.raises(ValidationError):
        cast(frozenset({1, 2}), set[int], Rule.SET_TO_FROZENSET)
    assert cast([1, 2], set[int], Rule.SEQ_TO_SET) == {1, 2}
    assert cast((1, 2), frozenset[int], Rule.SEQ_TO_SET) == frozenset({1, 2})
    assert cast(range(3), set[int], Rule.ITER_TO_SET) == {0, 1, 2}
    assert cast("aba", set[str], Rule.STR_TO_SET) == {"a", "b"}
    for bad in ("ab", b"ab", {"a": 1}):
        with pytest.raises(ValidationError):
            cast(bad, set, Rule.ITER_TO_SET)

    # dict
    od = OrderedDict([("a", 1), ("b", 2)])
    assert cast(od, dict[str, int], Rule.MAP_TO_DICT) == {"a": 1, "b": 2}
    assert cast(MappingProxyType({"a": 1}), dict[str, int], Rule.MAP_TO_DICT) == {"a": 1}
    assert cast([("a", 1), ["b", 2]], dict[str, int], Rule.ITER_TO_DICT) == {"a": 1, "b": 2}
    # Rejects 2-char strings inside iterable (no dict(["ab"]) footgun)
    with pytest.raises(ValidationError):
        cast(["ab"], dict[str, str], Rule.ITER_TO_DICT)
    for bad in ("ab", b"ab", MappingProxyType({"a": 1})):
        with pytest.raises(ValidationError):
            cast(bad, dict, Rule.ITER_TO_DICT)


class _CustomIterable:
    def __init__(self, items):
        self._items = items

    def __iter__(self):
        return iter(self._items)


class _CustomMapping(Mapping):
    def __init__(self, data):
        self._data = data

    def __getitem__(self, key):
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)


class _BrokenItemsMapping(_CustomMapping):
    def __init__(self, bad_items):
        super().__init__({})
        self._bad_items = bad_items

    def items(self):
        return self._bad_items


class _IterRaisesOnStart:
    def __iter__(self):
        raise RuntimeError("iter start boom")


class _IterReturnsNonIterator:
    def __iter__(self):
        return 123


def _boom_after(items):
    yield from items
    raise RuntimeError("iter next boom")


def test_list_copy_on_change_and_error_paths(assert_aligned):
    # Bare list (SPEC_ANY) and empty/unchanged typed lists preserve identity
    bare = [1, "a", None]
    assert cast(bare, list, Rule.NONE) is bare
    assert cast(bare, list, Rule.BASIC) is bare

    empty: list[int] = []
    assert cast(empty, list[int], Rule.NONE) is empty
    assert cast(empty, list[int], Rule.BASIC) is empty

    unchanged = [1, 2, 3]
    assert cast(unchanged, list[int], Rule.BASIC) is unchanged

    # Lazy copy-on-change: only last item changes vs first item changes
    last_changed = [1, 2, "3"]
    out_last = cast(last_changed, list[int], Rule.STR_TO_INT)
    assert out_last == [1, 2, 3]
    assert out_last is not last_changed
    assert last_changed == [1, 2, "3"]

    first_changed = ["1", 2, 3]
    out_first = cast(first_changed, list[int], Rule.STR_TO_INT)
    assert out_first == [1, 2, 3]
    assert out_first is not first_changed
    assert first_changed == ["1", 2, 3]

    # Failure before out allocation vs after out allocation
    with pytest.raises(ValidationError, match=r"At \[2\]: Expected int"):
        cast([1, 2, "bad"], list[int], Rule.STR_TO_INT)
    assert_aligned([1, 2, "bad"], list[int], Rule.STR_TO_INT, False)

    after_alloc = ["1", 2, "bad"]
    with pytest.raises(ValidationError, match=r"At \[2\]: Expected int"):
        cast(after_alloc, list[int], Rule.STR_TO_INT)
    assert after_alloc == ["1", 2, "bad"]
    assert_aligned(after_alloc, list[int], Rule.STR_TO_INT, False)


def test_list_rule_isolation_and_iterators(assert_aligned):
    # Empty inputs across rules
    assert cast((), list[int], Rule.TUPLE_TO_LIST) == []
    assert cast((), list[int], Rule.ITER_TO_LIST) == []
    assert_aligned((), list[int], Rule.SET_TO_LIST, False)
    assert_aligned((), list[int], Rule.STR_TO_LIST, False)

    assert cast(set(), list[int], Rule.SET_TO_LIST) == []
    assert cast(frozenset(), list[int], Rule.SET_TO_LIST) == []
    assert cast(set(), list[int], Rule.ITER_TO_LIST) == []
    assert_aligned(set(), list[int], Rule.TUPLE_TO_LIST, False)
    assert_aligned(set(), list[int], Rule.STR_TO_LIST, False)

    assert cast("", list[str], Rule.STR_TO_LIST) == []
    assert_aligned("", list[str], Rule.TUPLE_TO_LIST, False)
    assert_aligned("", list[str], Rule.SET_TO_LIST, False)
    assert_aligned("", list[str], Rule.ITER_TO_LIST, False)

    # dict.keys() and custom __iter__
    keys = {"a": 1, "b": 2}.keys()
    assert cast(keys, list[str], Rule.ITER_TO_LIST) == ["a", "b"]
    assert_aligned(keys, list[str], Rule.TUPLE_TO_LIST | Rule.SET_TO_LIST | Rule.STR_TO_LIST, False)

    custom = _CustomIterable(["1", "2"])
    assert cast(custom, list[int], Rule.ITER_TO_LIST | Rule.STR_TO_INT) == [1, 2]
    assert_aligned(custom, list[int], Rule.TUPLE_TO_LIST | Rule.SET_TO_LIST | Rule.STR_TO_LIST, False)

    # Custom Mapping is excluded by ITER_TO_LIST
    assert_aligned(_CustomMapping({"a": 1}), list, Rule.ITER_TO_LIST, False)
    assert_aligned(123, list, Rule.ITER_TO_LIST, False)
    assert_aligned(_IterReturnsNonIterator(), list, Rule.ITER_TO_LIST, False)

    # Iterator element error path
    with pytest.raises(ValidationError, match=r"At \[1\]: Expected int"):
        cast((x for x in ["1", "bad"]), list[int], Rule.ITER_TO_LIST | Rule.STR_TO_INT)

    # Exception propagation from custom iterator (__iter__ and __next__)
    with pytest.raises(RuntimeError, match="iter start boom"):
        cast(_IterRaisesOnStart(), list[int], Rule.ITER_TO_LIST)
    with pytest.raises(RuntimeError, match="iter start boom"):
        validate(_IterRaisesOnStart(), list[int], Rule.ITER_TO_LIST)

    with pytest.raises(RuntimeError, match="iter next boom"):
        cast(_boom_after([1, 2]), list[int], Rule.ITER_TO_LIST)
    with pytest.raises(RuntimeError, match="iter next boom"):
        validate(_boom_after([1, 2]), list[int], Rule.ITER_TO_LIST)


def test_tuple_empty(assert_aligned):
    empty_t = ()
    assert cast(empty_t, tuple[()], Rule.NONE) is empty_t
    assert cast(empty_t, tuple[()], Rule.BASIC) is empty_t

    assert cast([], tuple[()], Rule.LIST_TO_TUPLE) == ()
    assert cast([], tuple[()], Rule.ITER_TO_TUPLE) == ()
    assert_aligned([], tuple[()], Rule.SET_TO_TUPLE | Rule.STR_TO_TUPLE, False)

    assert cast(set(), tuple[()], Rule.SET_TO_TUPLE) == ()
    assert cast(frozenset(), tuple[()], Rule.SET_TO_TUPLE) == ()
    assert cast(set(), tuple[()], Rule.ITER_TO_TUPLE) == ()
    assert_aligned(set(), tuple[()], Rule.LIST_TO_TUPLE | Rule.STR_TO_TUPLE, False)

    assert cast((x for x in ()), tuple[()], Rule.ITER_TO_TUPLE) == ()
    assert cast("", tuple[()], Rule.STR_TO_TUPLE) == ()
    assert_aligned("", tuple[()], Rule.ITER_TO_TUPLE, False)

    # Non-empty rejections
    with pytest.raises(ValidationError, match="Expected tuple of length 0, got length 1"):
        cast((1,), tuple[()], Rule.NONE)
    with pytest.raises(ValidationError, match="Expected tuple of length 0, got length 1"):
        cast([1], tuple[()], Rule.LIST_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 0, got more items"):
        cast({1}, tuple[()], Rule.SET_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 0, got more items"):
        cast((x for x in [1]), tuple[()], Rule.ITER_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 0, got more items"):
        cast("a", tuple[()], Rule.STR_TO_TUPLE)

    assert_aligned({1}, tuple[()], Rule.SET_TO_TUPLE, False)
    assert_aligned("a", tuple[()], Rule.STR_TO_TUPLE, False)


def test_tuple_variadic_copy_on_change_and_rules(assert_aligned):
    bare = (1, "a")
    assert cast(bare, tuple, Rule.NONE) is bare
    assert cast(bare, tuple, Rule.BASIC) is bare

    unchanged = (1, 2, 3)
    assert cast(unchanged, tuple[int, ...], Rule.BASIC) is unchanged
    assert cast((), tuple[int, ...], Rule.BASIC) == ()

    # Lazy copy-on-change: last item vs first item
    last_changed = (1, 2, "3")
    out_last = cast(last_changed, tuple[int, ...], Rule.STR_TO_INT)
    assert out_last == (1, 2, 3) and out_last is not last_changed

    first_changed = ("1", 2, 3)
    out_first = cast(first_changed, tuple[int, ...], Rule.STR_TO_INT)
    assert out_first == (1, 2, 3) and out_first is not first_changed

    # Failure before out allocation vs after out allocation
    with pytest.raises(ValidationError, match=r"At \[2\]: Expected int"):
        cast((1, 2, "bad"), tuple[int, ...], Rule.STR_TO_INT)
    with pytest.raises(ValidationError, match=r"At \[2\]: Expected int"):
        cast(("1", 2, "bad"), tuple[int, ...], Rule.STR_TO_INT)

    # Rule isolation
    assert cast([1, 2], tuple[int, ...], Rule.LIST_TO_TUPLE) == (1, 2)
    assert cast([1, 2], tuple[int, ...], Rule.ITER_TO_TUPLE) == (1, 2)
    assert_aligned([1, 2], tuple[int, ...], Rule.SET_TO_TUPLE | Rule.STR_TO_TUPLE, False)

    assert cast({1}, tuple[int, ...], Rule.SET_TO_TUPLE) == (1,)
    assert cast(frozenset({1}), tuple[int, ...], Rule.SET_TO_TUPLE) == (1,)
    assert_aligned({1}, tuple[int, ...], Rule.LIST_TO_TUPLE | Rule.STR_TO_TUPLE, False)

    assert cast("ab", tuple[str, ...], Rule.STR_TO_TUPLE) == ("a", "b")
    assert_aligned("ab", tuple[str, ...], Rule.LIST_TO_TUPLE | Rule.SET_TO_TUPLE | Rule.ITER_TO_TUPLE, False)

    assert cast({"a": 1, "b": 2}.keys(), tuple[str, ...], Rule.ITER_TO_TUPLE) == ("a", "b")
    assert_aligned(_CustomMapping({"a": 1}), tuple, Rule.ITER_TO_TUPLE, False)

    with pytest.raises(RuntimeError, match="iter next boom"):
        cast(_boom_after([1]), tuple[int, ...], Rule.ITER_TO_TUPLE)


def test_tuple_fixed_copy_on_change_and_errors(assert_aligned):
    unchanged = (1, "x")
    assert cast(unchanged, tuple[int, str], Rule.BASIC) is unchanged

    # Lazy copy-on-change when only second element changes
    second_changed = (1, b"x")
    out = cast(second_changed, tuple[int, str], Rule.BYTES_TO_STR)
    assert out == (1, "x") and out is not second_changed

    # Error after first element succeeds (before and after out allocation)
    with pytest.raises(ValidationError, match=r"At \[1\]: Expected int"):
        cast((1, "bad"), tuple[int, int], Rule.STR_TO_INT)
    with pytest.raises(ValidationError, match=r"At \[1\]: Expected int"):
        cast(("1", "bad"), tuple[int, int], Rule.STR_TO_INT)
    assert_aligned((1, "bad"), tuple[int, int], Rule.STR_TO_INT, False)
    assert_aligned(("1", "bad"), tuple[int, int], Rule.STR_TO_INT, False)

    # Single-item set/frozenset -> tuple[int] under SET_TO_TUPLE
    assert cast({1}, tuple[int], Rule.SET_TO_TUPLE) == (1,)
    assert cast(frozenset({1}), tuple[int], Rule.SET_TO_TUPLE) == (1,)
    assert_aligned({1}, tuple[int], Rule.LIST_TO_TUPLE | Rule.STR_TO_TUPLE, False)

    # str -> fixed tuple under STR_TO_TUPLE
    assert cast("ab", tuple[str, str], Rule.STR_TO_TUPLE) == ("a", "b")
    assert_aligned("ab", tuple[str, str], Rule.ITER_TO_TUPLE, False)

    # Length mismatch messages for tuple, list, generator, set, str
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got length 1"):
        cast((1,), tuple[int, str], Rule.NONE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got length 3"):
        cast((1, "a", 3), tuple[int, str], Rule.NONE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got length 1"):
        cast([1], tuple[int, str], Rule.LIST_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got length 3"):
        cast([1, "a", 3], tuple[int, str], Rule.LIST_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got length 1"):
        cast((x for x in [1]), tuple[int, str], Rule.ITER_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got more items"):
        cast((x for x in [1, "a", 3]), tuple[int, str], Rule.ITER_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got length 0"):
        cast(set(), tuple[int, int], Rule.SET_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got more items"):
        cast({1, 2, 3}, tuple[int, int], Rule.SET_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got length 1"):
        cast("a", tuple[str, str], Rule.STR_TO_TUPLE)
    with pytest.raises(ValidationError, match="Expected tuple of length 2, got more items"):
        cast("abc", tuple[str, str], Rule.STR_TO_TUPLE)

    # Iterator element error path & exception propagation (mid-iteration and extra check)
    with pytest.raises(ValidationError, match=r"At \[1\]: Expected int"):
        cast((x for x in [1, "bad"]), tuple[int, int], Rule.ITER_TO_TUPLE | Rule.STR_TO_INT)
    with pytest.raises(RuntimeError, match="iter next boom"):
        cast(_boom_after([1]), tuple[int, int], Rule.ITER_TO_TUPLE)
    with pytest.raises(RuntimeError, match="iter next boom"):
        cast(_boom_after([1, 2]), tuple[int, int], Rule.ITER_TO_TUPLE)


def test_set_and_frozenset_copy_on_change_and_rules(assert_aligned):
    # Identity on bare, empty, and unchanged set/frozenset
    s_bare = {1, "a"}
    assert cast(s_bare, set, Rule.NONE) is s_bare
    assert cast(s_bare, set, Rule.BASIC) is s_bare

    s_empty: set[int] = set()
    assert cast(s_empty, set[int], Rule.BASIC) is s_empty

    s_same = {1, 2}
    assert cast(s_same, set[int], Rule.BASIC) is s_same

    fs_bare = frozenset({1, "a"})
    assert cast(fs_bare, frozenset, Rule.NONE) is fs_bare
    assert cast(fs_bare, frozenset, Rule.BASIC) is fs_bare

    fs_empty: frozenset[int] = frozenset()
    assert cast(fs_empty, frozenset[int], Rule.BASIC) is fs_empty

    fs_same = frozenset({1, 2})
    assert cast(fs_same, frozenset[int], Rule.BASIC) is fs_same

    # New allocation on coerced elements
    s_coerced = {"1", 2}
    out_s = cast(s_coerced, set[int], Rule.STR_TO_INT)
    assert out_s == {1, 2} and type(out_s) is set and out_s is not s_coerced

    fs_coerced = frozenset({"1", 2})
    out_fs = cast(fs_coerced, frozenset[int], Rule.STR_TO_INT)
    assert out_fs == frozenset({1, 2}) and type(out_fs) is frozenset and out_fs is not fs_coerced

    # Rule isolation: FROZENSET_TO_SET, SET_TO_FROZENSET, SEQ_TO_SET, ITER_TO_SET, STR_TO_SET
    assert cast(frozenset({1}), set[int], Rule.FROZENSET_TO_SET) == {1}
    assert_aligned(frozenset({1}), set[int], Rule.SET_TO_FROZENSET | Rule.SEQ_TO_SET | Rule.STR_TO_SET, False)
    assert cast(frozenset({1}), set[int], Rule.ITER_TO_SET) == {1}

    assert cast({1}, frozenset[int], Rule.SET_TO_FROZENSET) == frozenset({1})
    assert_aligned({1}, frozenset[int], Rule.FROZENSET_TO_SET | Rule.SEQ_TO_SET | Rule.STR_TO_SET, False)
    assert cast({1}, frozenset[int], Rule.ITER_TO_SET) == frozenset({1})

    assert cast([1, 2], set[int], Rule.SEQ_TO_SET) == {1, 2}
    assert cast((1, 2), frozenset[int], Rule.SEQ_TO_SET) == frozenset({1, 2})
    assert_aligned([1, 2], set[int], Rule.FROZENSET_TO_SET | Rule.SET_TO_FROZENSET | Rule.STR_TO_SET, False)

    assert cast({"a": 1, "b": 2}.keys(), set[str], Rule.ITER_TO_SET) == {"a", "b"}
    assert cast(_CustomIterable([1, 2]), frozenset[int], Rule.ITER_TO_SET) == frozenset({1, 2})
    assert_aligned(range(2), set[int], Rule.SEQ_TO_SET | Rule.STR_TO_SET, False)

    assert cast("", set[str], Rule.STR_TO_SET) == set()
    assert cast("aba", frozenset[str], Rule.STR_TO_SET) == frozenset({"a", "b"})
    assert_aligned("ab", set[str], Rule.SEQ_TO_SET | Rule.ITER_TO_SET, False)
    assert_aligned("ab", frozenset[str], Rule.SEQ_TO_SET | Rule.ITER_TO_SET, False)
    assert_aligned(_CustomMapping({"a": 1}), set, Rule.ITER_TO_SET, False)

    # Error path and iterator exception propagation
    with pytest.raises(ValidationError, match=r"At <item>: Expected int"):
        cast({"bad"}, set[int], Rule.STR_TO_INT)
    with pytest.raises(RuntimeError, match="iter next boom"):
        cast(_boom_after([1]), set[int], Rule.ITER_TO_SET)
    with pytest.raises(RuntimeError, match="iter next boom"):
        cast(_boom_after([1]), frozenset[int], Rule.ITER_TO_SET)


def test_set_and_frozenset_unhashable_coercion(assert_aligned):
    # Coercion produces an unhashable list inside set/frozenset
    with pytest.raises(ValidationError, match=r"At <item>: Expected hashable item, got list"):
        cast({"ab"}, set[list[str]], Rule.STR_TO_LIST)
    assert_aligned({"ab"}, set[list[str]], Rule.STR_TO_LIST, False)

    with pytest.raises(ValidationError, match=r"At <item>: Expected hashable item, got list"):
        cast(["ab"], set[list[str]], Rule.SEQ_TO_SET | Rule.STR_TO_LIST)
    assert_aligned(["ab"], set[list[str]], Rule.SEQ_TO_SET | Rule.STR_TO_LIST, False)

    with pytest.raises(ValidationError, match=r"At <item>: Expected hashable item, got list"):
        cast(["ab"], frozenset[list[str]], Rule.SEQ_TO_SET | Rule.STR_TO_LIST)
    assert_aligned(["ab"], frozenset[list[str]], Rule.SEQ_TO_SET | Rule.STR_TO_LIST, False)

    with pytest.raises(ValidationError, match=r"At <item>: Expected hashable item, got list"):
        cast([[1]], frozenset[list[int]], Rule.SEQ_TO_SET)
    assert_aligned([[1]], frozenset[list[int]], Rule.SEQ_TO_SET, False)


def test_dict_copy_on_change_and_subclasses(assert_aligned):
    # Bare dict, empty dict, unchanged dict preserve identity
    bare = {"a": 1, 2: "b"}
    assert cast(bare, dict, Rule.NONE) is bare
    assert cast(bare, dict, Rule.BASIC) is bare

    empty: dict[str, int] = {}
    assert cast(empty, dict[str, int], Rule.BASIC) is empty

    unchanged = {"a": 1, "b": 2}
    assert cast(unchanged, dict[str, int], Rule.BASIC) is unchanged

    # Key-only change
    key_only = {b"a": 1, "b": 2}
    out_k = cast(key_only, dict[str, int], Rule.BYTES_TO_STR)
    assert out_k == {"a": 1, "b": 2} and out_k is not key_only and type(out_k) is dict
    assert key_only == {b"a": 1, "b": 2}

    # Value-only change
    val_only = {"a": 1, "b": "2"}
    out_v = cast(val_only, dict[str, int], Rule.STR_TO_INT)
    assert out_v == {"a": 1, "b": 2} and out_v is not val_only and type(out_v) is dict
    assert val_only == {"a": 1, "b": "2"}

    # OrderedDict is a dict subclass: unchanged preserves identity, coerced allocates plain dict
    od_same = OrderedDict([("a", 1), ("b", 2)])
    assert cast(od_same, dict[str, int], Rule.NONE) is od_same
    assert cast(od_same, dict[str, int], Rule.MAP_TO_DICT) is od_same

    od_changed = OrderedDict([("a", "1"), ("b", 2)])
    out_od = cast(od_changed, dict[str, int], Rule.STR_TO_INT)
    assert out_od == {"a": 1, "b": 2}
    assert type(out_od) is dict
    assert out_od is not od_changed

    # Non-dict MappingProxyType requires MAP_TO_DICT and always produces plain dict
    proxy = MappingProxyType({"a": 1})
    assert_aligned(proxy, dict[str, int], Rule.NONE, False)
    out_proxy = cast(proxy, dict[str, int], Rule.MAP_TO_DICT)
    assert out_proxy == {"a": 1} and type(out_proxy) is dict


def test_dict_custom_mapping_iter_and_error_paths(assert_aligned):
    # Custom collections.abc.Mapping subclass
    cm = _CustomMapping({"a": "1", "b": 2})
    assert_aligned(cm, dict[str, int], Rule.NONE, False)
    assert_aligned(cm, dict[str, int], Rule.ITER_TO_DICT | Rule.STR_TO_INT, False)
    out_cm = cast(cm, dict[str, int], Rule.MAP_TO_DICT | Rule.STR_TO_INT)
    assert out_cm == {"a": 1, "b": 2} and type(out_cm) is dict

    # Broken Mapping.items() yielding non-pairs
    for bad_items in (["not-a-pair"], [(1,)], [(1, 2, 3)], [["a", 1]]):
        broken = _BrokenItemsMapping(bad_items)
        with pytest.raises(ValidationError, match="Expected key-value pair"):
            cast(broken, dict[str, int], Rule.MAP_TO_DICT)
        assert_aligned(broken, dict[str, int], Rule.MAP_TO_DICT, False)

    # Key vs value error paths across dict, MAP_TO_DICT, and ITER_TO_DICT
    with pytest.raises(ValidationError, match=r"At \[key 'bad'\]: Expected int"):
        cast({"bad": 1}, dict[int, int], Rule.STR_TO_INT)
    with pytest.raises(ValidationError, match=r"At \['a'\]: Expected int"):
        cast({"a": "bad"}, dict[str, int], Rule.STR_TO_INT)

    with pytest.raises(ValidationError, match=r"At \[key 'bad'\]: Expected int"):
        cast(_CustomMapping({"bad": 1}), dict[int, int], Rule.MAP_TO_DICT | Rule.STR_TO_INT)
    with pytest.raises(ValidationError, match=r"At \['a'\]: Expected int"):
        cast(_CustomMapping({"a": "bad"}), dict[str, int], Rule.MAP_TO_DICT | Rule.STR_TO_INT)

    with pytest.raises(ValidationError, match=r"At \[key 'bad'\]: Expected int"):
        cast([("bad", 1)], dict[int, int], Rule.ITER_TO_DICT | Rule.STR_TO_INT)
    with pytest.raises(ValidationError, match=r"At \['a'\]: Expected int"):
        cast([("a", "bad")], dict[str, int], Rule.ITER_TO_DICT | Rule.STR_TO_INT)

    # ITER_TO_DICT bad pair lengths and non-pair elements
    for bad_pairs in ([(1,)], [(1, 2, 3)], [[1]], [[1, 2, 3]], ["ab"], [123]):
        with pytest.raises(ValidationError, match=r"At \[0\]: Expected 2-element tuple or list"):
            cast(bad_pairs, dict, Rule.ITER_TO_DICT)
        assert_aligned(bad_pairs, dict, Rule.ITER_TO_DICT, False)

    # ITER_TO_DICT accepts dict.items() and propagates iterator exceptions
    assert cast({"a": "1", "b": "2"}.items(), dict[str, int], Rule.ITER_TO_DICT | Rule.STR_TO_INT) == {
        "a": 1,
        "b": 2,
    }
    with pytest.raises(RuntimeError, match="iter next boom"):
        cast(_boom_after([("a", 1)]), dict[str, int], Rule.ITER_TO_DICT)

    # Duplicate keys after coercion (last-wins)
    assert cast({"1": "a", 1: "b"}, dict[int, str], Rule.STR_TO_INT) == {1: "b"}
    assert cast({1: "a", "1": "b"}, dict[int, str], Rule.STR_TO_INT) == {1: "b"}
    assert cast(
        [("1", "a"), (1, "b")],
        dict[int, str],
        Rule.ITER_TO_DICT | Rule.STR_TO_INT,
    ) == {1: "b"}

    # Unhashable cast key across dict, MAP_TO_DICT, and ITER_TO_DICT
    with pytest.raises(ValidationError, match=r"At \[key 'ab'\]: Expected hashable key, got list"):
        cast({"ab": 1}, dict[list[str], int], Rule.STR_TO_LIST)
    assert_aligned({"ab": 1}, dict[list[str], int], Rule.STR_TO_LIST, False)

    with pytest.raises(ValidationError, match=r"At \[key 'ab'\]: Expected hashable key, got list"):
        cast(
            MappingProxyType({"ab": 1}),
            dict[list[str], int],
            Rule.MAP_TO_DICT | Rule.STR_TO_LIST,
        )
    assert_aligned(
        MappingProxyType({"ab": 1}),
        dict[list[str], int],
        Rule.MAP_TO_DICT | Rule.STR_TO_LIST,
        False,
    )

    with pytest.raises(ValidationError, match=r"At \[key 'ab'\]: Expected hashable key, got list"):
        cast([("ab", 1)], dict[list[str], int], Rule.ITER_TO_DICT | Rule.STR_TO_LIST)
    assert_aligned([("ab", 1)], dict[list[str], int], Rule.ITER_TO_DICT | Rule.STR_TO_LIST, False)

