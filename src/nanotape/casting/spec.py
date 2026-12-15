"""Compile Python type annotations into flat C Spec objects."""

from __future__ import annotations

import dataclasses
import enum
import sys
import types
import typing
from typing import (
    Annotated,
    Any,
    Literal,
    NewType,
    Tuple,
    Union,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
)

from nanotape.casting import _core
from nanotape.casting.constraints import extract_constraints

_SPEC_ANY = _core.spec_primitive(_core.SPEC_ANY)
_SPEC_NONE = _core.spec_primitive(_core.SPEC_NONE)
_SPEC_BOOL = _core.spec_primitive(_core.SPEC_BOOL)
_SPEC_INT = _core.spec_primitive(_core.SPEC_INT)
_SPEC_FLOAT = _core.spec_primitive(_core.SPEC_FLOAT)
_SPEC_STR = _core.spec_primitive(_core.SPEC_STR)
_SPEC_BYTES = _core.spec_primitive(_core.SPEC_BYTES)
_SPEC_BYTEARRAY = _core.spec_primitive(_core.SPEC_BYTEARRAY)
_SPEC_COMPLEX = _core.spec_primitive(_core.SPEC_COMPLEX)

_PRIMITIVES: dict[Any, Any] = {
    Any: _SPEC_ANY,
    object: _SPEC_ANY,
    None: _SPEC_NONE,
    types.NoneType: _SPEC_NONE,
    bool: _SPEC_BOOL,
    int: _SPEC_INT,
    float: _SPEC_FLOAT,
    str: _SPEC_STR,
    bytes: _SPEC_BYTES,
    bytearray: _SPEC_BYTEARRAY,
    complex: _SPEC_COMPLEX,
}

_REQUIRED = getattr(typing, "Required", None)
_NOT_REQUIRED = getattr(typing, "NotRequired", None)


def _is_namedtuple_type(typ: Any) -> bool:
    if not (isinstance(typ, type) and issubclass(typ, tuple)):
        return False
    fields = getattr(typ, "_fields", None)
    return isinstance(fields, tuple) and all(isinstance(f, str) for f in fields)


def _is_supported_instance_type(typ: Any) -> bool:
    if not isinstance(typ, type):
        return False
    if typ is typing.Generic:
        return False
    if getattr(typ, "_is_protocol", False) and not getattr(typ, "_is_runtime_protocol", False):
        return False
    return True


def _wrap_constrained(
    inner_spec: _core.Spec, metadata: list[Any], inner_type: Any
) -> _core.Spec:
    extracted = extract_constraints(metadata, inner_type)
    if extracted is None:
        return inner_spec
    min_len, max_len, gt, ge, lt, le, patterns, predicates = extracted
    return _core.spec_constrained(
        inner_spec, min_len, max_len, gt, ge, lt, le, patterns, predicates
    )


def _compile_dataclass(typ: type, compiling: dict[type, _core.Spec]) -> _core.Spec:
    if typ in compiling:
        return compiling[typ]

    spec = _core.spec_dataclass_new(typ)
    compiling[typ] = spec
    try:
        hints = get_type_hints(typ, include_extras=True)
        field_entries = []
        for field in dataclasses.fields(typ):
            if not field.init:
                continue
            field_type = hints.get(field.name, Any)
            field_spec = compile_spec(field_type, compiling)
            has_default = (
                field.default is not dataclasses.MISSING
                or field.default_factory is not dataclasses.MISSING
            )
            field_entries.append((field.name, field_spec, has_default, field.kw_only))
        _core.spec_dataclass_set_fields(spec, tuple(field_entries))
    finally:
        compiling.pop(typ, None)
    return spec


def _is_typeddict(typ: Any) -> bool:
    if is_typeddict(typ):
        return True
    te = sys.modules.get("typing_extensions")
    if te is not None:
        te_is_td = getattr(te, "is_typeddict", None)
        if te_is_td is not None and te_is_td(typ):
            return True
    return False


def _compile_typeddict(typ: type, compiling: dict[type, _core.Spec]) -> _core.Spec:
    if typ in compiling:
        return compiling[typ]

    spec = _core.spec_typeddict_new(typ)
    compiling[typ] = spec
    try:
        # include_extras=True preserves Required/NotRequired even under PEP 563.
        hints = get_type_hints(typ, include_extras=True)
        required_keys = getattr(typ, "__required_keys__", frozenset())
        optional_keys = getattr(typ, "__optional_keys__", frozenset())
        all_keys = list(hints.keys())
        for key in required_keys | optional_keys:
            if key not in hints:
                all_keys.append(key)

        te = sys.modules.get("typing_extensions")
        te_required = getattr(te, "Required", None) if te is not None else None
        te_not_required = getattr(te, "NotRequired", None) if te is not None else None

        field_entries = []
        for key in all_keys:
            field_type = hints.get(key, Any)
            is_required = key in required_keys
            ann_meta: list[Any] = []
            while True:
                origin = get_origin(field_type)
                if (_REQUIRED is not None and origin is _REQUIRED) or (
                    te_required is not None and origin is te_required
                ):
                    is_required = True
                    req_args = get_args(field_type)
                    field_type = req_args[0] if req_args else Any
                elif (_NOT_REQUIRED is not None and origin is _NOT_REQUIRED) or (
                    te_not_required is not None and origin is te_not_required
                ):
                    is_required = False
                    req_args = get_args(field_type)
                    field_type = req_args[0] if req_args else Any
                elif origin is Annotated:
                    ann_args = get_args(field_type)
                    if ann_args:
                        ann_meta = list(ann_args[1:]) + ann_meta
                        field_type = ann_args[0]
                    else:
                        field_type = Any
                else:
                    break
            field_spec = compile_spec(field_type, compiling)
            if ann_meta:
                field_spec = _wrap_constrained(field_spec, ann_meta, field_type)
            field_entries.append((key, field_spec, is_required))
        _core.spec_typeddict_set_fields(spec, tuple(field_entries))
    finally:
        compiling.pop(typ, None)
    return spec


def _compile_namedtuple(typ: type, compiling: dict[type, _core.Spec]) -> _core.Spec:
    if typ in compiling:
        return compiling[typ]

    spec = _core.spec_namedtuple_new(typ)
    compiling[typ] = spec
    try:
        hints = get_type_hints(typ, include_extras=True)
        defaults = getattr(typ, "_field_defaults", {})
        field_entries = []
        for name in typ._fields:
            field_type = hints.get(name, Any)
            field_spec = compile_spec(field_type, compiling)
            field_entries.append((name, field_spec, name in defaults))
        _core.spec_namedtuple_set_fields(spec, tuple(field_entries))
    finally:
        compiling.pop(typ, None)
    return spec


def _compile_stdlib(typ: type) -> _core.Spec | None:
    mod = sys.modules.get("decimal")
    if mod is not None and issubclass(typ, mod.Decimal):
        return _core.spec_stdlib(_core.SPEC_DECIMAL, typ)

    mod = sys.modules.get("uuid")
    if mod is not None and issubclass(typ, mod.UUID):
        return _core.spec_stdlib(_core.SPEC_UUID, typ)

    mod = sys.modules.get("pathlib")
    if mod is not None and issubclass(typ, mod.PurePath):
        return _core.spec_stdlib(_core.SPEC_PATH, typ)

    mod = sys.modules.get("datetime")
    if mod is not None:
        if issubclass(typ, mod.datetime):
            epoch = mod.datetime(1970, 1, 1, tzinfo=mod.timezone.utc)
            return _core.spec_stdlib(_core.SPEC_DATETIME, typ, mod.date, (epoch, mod.timedelta))
        if issubclass(typ, mod.date):
            return _core.spec_stdlib(_core.SPEC_DATE, typ, mod.datetime)
        if issubclass(typ, mod.time):
            return _core.spec_stdlib(_core.SPEC_TIME, typ, mod.datetime)
        if issubclass(typ, mod.timedelta):
            return _core.spec_stdlib(_core.SPEC_TIMEDELTA, typ)

    return None


def compile_spec(
    typ: Any,
    _compiling: dict[type, _core.Spec] | None = None,
    *,
    _allow_instance: bool = True,
) -> _core.Spec:
    """Resolve a Python type annotation into a compiled C Spec."""
    if isinstance(typ, _core.Spec):
        return typ

    if isinstance(typ, NewType):
        return compile_spec(typ.__supertype__, _compiling, _allow_instance=_allow_instance)

    try:
        if typ in _PRIMITIVES:
            return _PRIMITIVES[typ]
    except TypeError:
        pass

    if typ is list:
        return _core.spec_list(_SPEC_ANY)

    if typ is tuple:
        return _core.spec_tuple_var(_SPEC_ANY)

    if typ is set:
        return _core.spec_set(_SPEC_ANY)

    if typ is frozenset:
        return _core.spec_frozenset(_SPEC_ANY)

    if typ is dict:
        return _core.spec_dict(_SPEC_ANY, _SPEC_ANY)

    if dataclasses.is_dataclass(typ) and isinstance(typ, type):
        if _compiling is None:
            _compiling = {}
        return _compile_dataclass(typ, _compiling)

    if isinstance(typ, type) and issubclass(typ, enum.Enum):
        value_spec = None
        for base in typ.__mro__[1:]:
            if base is object or issubclass(base, enum.Enum):
                continue
            try:
                value_spec = compile_spec(base, _compiling, _allow_instance=False)
            except TypeError:
                continue
            break
        return _core.spec_enum(typ, value_spec)

    if _is_typeddict(typ):
        if _compiling is None:
            _compiling = {}
        return _compile_typeddict(typ, _compiling)

    if _is_namedtuple_type(typ):
        if _compiling is None:
            _compiling = {}
        return _compile_namedtuple(typ, _compiling)

    if isinstance(typ, type):
        stdlib_spec = _compile_stdlib(typ)
        if stdlib_spec is not None:
            return stdlib_spec

    origin = get_origin(typ)
    args = get_args(typ)

    if origin is Annotated:
        if not args:
            raise TypeError(f"Unsupported type: {typ!r}")
        inner_type = args[0]
        metadata = list(args[1:])
        while get_origin(inner_type) is Annotated:
            inner_args = get_args(inner_type)
            if not inner_args:
                raise TypeError(f"Unsupported type: {typ!r}")
            metadata = list(inner_args[1:]) + metadata
            inner_type = inner_args[0]
        inner_spec = compile_spec(inner_type, _compiling)
        return _wrap_constrained(inner_spec, metadata, inner_type)

    if origin is Literal:
        if not args:
            raise TypeError(f"Unsupported type: {typ!r}")
        return _core.spec_literal(args)

    if origin is list:
        item_spec = compile_spec(args[0], _compiling) if args else _SPEC_ANY
        return _core.spec_list(item_spec)

    if origin is tuple:
        if typ is Tuple:
            return _core.spec_tuple_var(_SPEC_ANY)
        # Python 3.10 returns ((),) for tuple[()]; 3.11+ returns ().
        if not args or args == ((),):
            return _core.spec_tuple_fixed(())
        if len(args) == 2 and args[1] is Ellipsis:
            return _core.spec_tuple_var(compile_spec(args[0], _compiling))
        return _core.spec_tuple_fixed(
            tuple(compile_spec(arg, _compiling) for arg in args)
        )

    if origin is set:
        item_spec = compile_spec(args[0], _compiling) if args else _SPEC_ANY
        return _core.spec_set(item_spec)

    if origin is frozenset:
        item_spec = compile_spec(args[0], _compiling) if args else _SPEC_ANY
        return _core.spec_frozenset(item_spec)

    if origin is dict:
        if len(args) == 2:
            return _core.spec_dict(
                compile_spec(args[0], _compiling),
                compile_spec(args[1], _compiling),
            )
        return _core.spec_dict(_SPEC_ANY, _SPEC_ANY)

    if origin is Union or origin is types.UnionType:
        return _core.spec_union(tuple(compile_spec(arg, _compiling) for arg in args))

    if _allow_instance and _is_supported_instance_type(typ):
        return _core.spec_instance(typ)

    raise TypeError(f"Unsupported type: {typ!r}")
