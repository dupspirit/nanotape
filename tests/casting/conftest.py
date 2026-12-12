"""Shared test helpers for nanotape.casting."""

from __future__ import annotations

import pytest

from nanotape.casting import Caster, Rule, ValidationError, cast, validate


def _assert_aligned(obj, typ, rules, expected_ok):
    caster = Caster(rules)
    assert caster.validate(obj, typ) is expected_ok
    assert validate(obj, typ, rules) is expected_ok
    if rules == Rule.NONE:
        assert validate(obj, typ) is expected_ok
    if expected_ok:
        cast(obj, typ, rules)
        caster.cast(obj, typ)
    else:
        with pytest.raises(ValidationError):
            cast(obj, typ, rules)
        with pytest.raises(ValidationError):
            caster.cast(obj, typ)


@pytest.fixture
def assert_aligned():
    return _assert_aligned
