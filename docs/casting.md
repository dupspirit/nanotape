## Introduction

`casting` is a lightweight data validation and casting module. It validates and converts values against native Python type annotations and `dataclass` definitions, keeping `validate` and `cast` strictly aligned so that validation always reflects exact castability.

`casting` uses an explicit, composable coercion rule system (`Rule`). Each conversion is an `IntFlag` bit that can be combined with bitwise operators or selected from built-in presets (`NONE`, `BASIC`, `EXTENDED`, `UNSAFE`, `ALL`), and `Caster` stores compiled rules immutably in C for fast, predictable reuse.

**Highlights**

- **Fast & lightweight**: Compiles annotations once into cached C specs.
- **Native Python**: Works directly with standard types, annotations, and `dataclass`.
- **Explicit rules**: Composable `Rule` bitflags with bitmask checks in C.
- **Strict alignment**: `validate` and `cast` always agree under the same `rules`.
- **Copy-on-change**: Returns matching values unchanged; allocates only when a value, type, or key set changes.

### Quick Start

```python
from dataclasses import dataclass, field
from nanotape.casting import Caster, Rule, ValidationError, cast, validate


@dataclass
class User:
    name: str
    age: int
    tags: list[str] = field(default_factory=list)


# validate uses Rule.NONE by default (exact types required)
validate(User("Alice", 30), User)                              # True
validate({"name": "Alice", "age": 30}, User)                   # False
validate({"name": "Alice", "age": "30"}, User, Rule.BASIC)     # True

# cast uses Rule.BASIC by default (safe, predictable coercions)
user = cast({"name": "Alice", "age": "30"}, User)
# User(name='Alice', age=30, tags=[])

user = cast(["Bob", "25", ("dev",)], User)
# User(name='Bob', age=25, tags=['dev'])

# Strict casting with Rule.NONE (or custom rule combinations)
cast(42, int, Rule.NONE)                 # 42
cast(3.7, int, Rule.FLOAT_TO_INT_TRUNC)  # 3

# Caster with pre-configured rules
strict_caster = Caster(Rule.NONE)
strict_caster.validate(User("Alice", 30), User)  # True
strict_caster.cast(User("Alice", 30), User)      # User(name='Alice', age=30, tags=[])

# Invalid input raises ValidationError (subclass of ValueError)
try:
    cast({"name": "Alice", "age": "not-an-int"}, User)
except ValidationError as exc:
    print(exc)
```

### Value Constraints

Per-field or reusable value constraints can be attached with `typing.Annotated` without changing coercion `Rule` flags. Constraints are checked in C after type validation or coercion, and unknown metadata in `Annotated` is ignored.

```python
from dataclasses import dataclass, field
from typing import Annotated
from nanotape.casting import Ge, Le, MaxLen, MinLen, Pattern, Predicate, cast, validate

NonBlankStr = Annotated[str, Predicate(str.strip)]
Tag = Annotated[str, MinLen(2), MaxLen(20), Pattern(r"^[a-z0-9-]+$")]


@dataclass
class User:
    name: NonBlankStr
    age: Annotated[int, Ge(0), Le(150)]
    tags: Annotated[list[Tag], MaxLen(10)] = field(default_factory=list)


# Coercion runs first ("30" -> 30, tuple -> list), then constraints are checked
user = cast({"name": "Alice", "age": "30", "tags": ("dev",)}, User)
# User(name='Alice', age=30, tags=['dev'])

validate(user, User)                                              # True
cast({"name": "   ", "age": 30}, User)                            # raises ValidationError (Predicate)
cast({"name": "Alice", "age": -1}, User)                          # raises ValidationError (Ge)
cast({"name": "Alice", "age": 30, "tags": ["Bad Tag!"]}, User)    # raises ValidationError (Pattern)
```

## API Reference

### `validate(obj, typ, rules=Rule.NONE) -> bool`

Return `True` if `obj` matches `typ` under the specified coercion rules.

**Parameters**

- `obj` (`object`): Input object to check.
- `typ` (`type | Any`): Type, typing annotation, or `dataclass` (e.g., `int`, `list[str]`, `int | None`, `User`).
- `rules` (`Rule | Iterable[Rule]`, default `Rule.NONE`): Bitflag mask or iterable of `Rule` flags controlling allowed coercions. Defaults to `Rule.NONE` (exact-type matching).

**Returns**

- `bool`: `True` if `obj` is valid for `typ`, otherwise `False`.

**Raises**

- `TypeError`: If `typ` is not a supported type or `rules` has an invalid type.
- `ValueError`: If `rules` contains unknown or out-of-range bits.

### `cast(obj, typ, rules=Rule.BASIC, *, default=...) -> T`

Cast `obj` to `typ` using the specified coercion rules, constructing containers and `dataclass` instances as needed.

**Parameters**

- `obj` (`object`): Input object to cast.
- `typ` (`type[T] | Any`): Type, typing annotation, or `dataclass` (e.g., `int`, `list[str]`, `int | None`, `User`).
- `rules` (`Rule | Iterable[Rule]`, default `Rule.BASIC`): Bitflag mask or iterable of `Rule` flags controlling allowed coercions. Pass `Rule.NONE` (or `()`) for exact-type matching.
- `default` (`T | None`, optional, keyword-only): Fallback object to return instead of raising `ValidationError` when casting fails. Must be `None` or strictly match `typ` (`Rule.NONE`); validated eagerly on every call.

**Returns**

- `T` (or `T | None` when `default=None`): The validated or coerced instance of `typ`, following **copy-on-change** semantics.

**Raises**

- `ValidationError`: If `obj` cannot be cast to `typ` and `default` is not provided.
- `TypeError`: If `typ` is not a supported type, `rules` has an invalid type, or `default` is neither `None` nor an exact match for `typ`.
- `ValueError`: If `rules` contains unknown or out-of-range bits.

### `Caster(rules=Rule.BASIC)`

Immutable C-level validator and caster with pre-configured coercion rules.

**Parameters**

- `rules` (`Rule | Iterable[Rule]`, default `Rule.BASIC`): Coercion rules compiled into the `Caster` instance (cannot be mutated after construction).

**Properties**

- `rules` (`Rule`, read-only): The `Rule` bitmask configured on this instance. Numeric bit values are internal and may change across versions—use `Rule.*` flags in code and `rule_names` for persistence.
- `rule_names` (`tuple[str, ...]`, read-only): Names of all enabled rules on this instance.

**Methods**

- `validate(obj, typ) -> bool`: Check whether `obj` matches `typ` under `self.rules`; returns `True` if and only if `self.cast(obj, typ)` succeeds.
- `cast(obj, typ, *, default=...) -> T`: Cast `obj` to `typ` under `self.rules`. `default`, if provided, must be `None` or strictly match `typ` (`Rule.NONE`, validated eagerly; returns `T | None` when `default=None`).

### `ValidationError`

Subclass of `ValueError` raised by `cast()` and `Caster.cast()` when validation or coercion fails and no `default` is provided.

## Supported Types

`nanotape.casting` supports native Python types, type annotations, and arbitrary runtime classes:

- **Special**: `Any` / `object` (accepts any object unchanged), `None` / `NoneType` (accepts `None`, or `""` with `EMPTY_STR_TO_NONE`), `Annotated[T, ...]` (supports [value constraints](#value-constraints); ignores unknown metadata), `NewType` (unwraps to supertype), `Literal[...]` (exact type and value match).
- **Primitives**: `bool`, `int`, `float`, `complex`, `str`, `bytes`, `bytearray`.
- **Stdlib Primitives**: `decimal.Decimal`, `uuid.UUID`, `pathlib.Path` / `PurePath`, `datetime.datetime`, `datetime.date`, `datetime.time`, `datetime.timedelta`.
- **Collections**: `list` / `list[T]`, `tuple` / `tuple[T, ...]` / `tuple[T1, T2]` / `tuple[()]`, `set` / `set[T]`, `frozenset` / `frozenset[T]`, `dict` / `dict[K, V]`.
- **Composite**:
  - `Union` / `Optional` / `|`: Runs an exact `Rule.NONE` pass across all branches first, then falls back to declared order with active rules.
  - `Enum`: Including `IntEnum`, `StrEnum`, `Flag`, `IntFlag`.
  - `TypedDict`: Including `total=False`, `Required` / `NotRequired`, and recursive definitions.
  - `NamedTuple`: Both `typing.NamedTuple` and `collections.namedtuple`, including defaults and recursive definitions. Omitted/defaulted fields are validated strictly (`Rule.NONE`) after construction.
  - `dataclass`: Including defaults, `kw_only` fields, and recursive definitions. Omitted/defaulted fields are validated strictly (`Rule.NONE`) after construction.
- **Arbitrary Classes**: Any other runtime class (e.g., third-party classes such as `fastapi.UploadFile`, stdlib classes like `io.BytesIO` or `re.Pattern`, custom classes, subclasses of built-in primitives/collections, ABCs, or `@runtime_checkable` `Protocol`s). Always validated and cast in strict mode via `isinstance(obj, cls)` with zero-copy pass-through regardless of active `Rule` flags (no coercion, no automatic construction, and no `ENUM_TO_VALUE` unwrapping). Non-type objects, unsupported subscripted generics (e.g., `Sequence[int]`, `Callable[[int], int]`), `typing.Generic`, and non-`@runtime_checkable` `Protocol`s raise `TypeError`.

## Value Constraints

| Constraint                                    | Behavior                                                                                  |
| --------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `MinLen(n)` / `MaxLen(n)`                 | Require `len(x) >= n` / `len(x) <= n` (`n >= 0`)                                    |
| `Gt(v)` / `Ge(v)` / `Lt(v)` / `Le(v)` | Require `x > v` / `x >= v` / `x < v` / `x <= v` (rejects `NaN`)                 |
| `Pattern(regex)`                            | Require `re.search(regex, x)` to match (`str`, `bytes`, or compiled `re.Pattern`) |
| `Predicate(func)`                           | Require `bool(func(x))` to be `True`                                                  |

Duck-typed `annotated-types` metadata objects (`min_length`, `max_length`, `gt`, `ge`, `lt`, `le`, `func`) are also supported.

## Coercion Rules

All coercion flags are members of `Rule` (`IntFlag`, e.g., `Rule.STR_TO_INT`) and can be combined with bitwise operators or chosen from the built-in presets below.

### Rule Presets

- **`NONE`** (`0`): Exact types only.
- **`BASIC`**: Safe, predictable coercions (all `BASIC` rules in the tables below).
- **`EXTENDED`**: `BASIC` plus all `EXTENDED` rules in the tables below.
- **`UNSAFE`**: Standalone category mask of all `UNSAFE` rules in the tables below (does not include `BASIC` or `EXTENDED`).
- **`ALL`**: `EXTENDED | UNSAFE | IGNORE_EXTRA_KEYS | NONE_TO_DEFAULT` (all defined coercion rules and permissive policy flags; excludes behavioral mode flags such as `TIMESTAMP_LOCAL_TIME`).

### Rule Invariants

- **`bool` vs `int`**: Because `bool` subclasses `int` in Python, `INT_TO_*` and `NUMERIC_TO_*` rules explicitly exclude `bool`. Coercing `bool` is always opt-in via `BOOL_TO_*`.
- **`ITER_TO_*` exclusions**: `ITER_TO_*` rules accept generic iterables (generators, `range`, views, etc.) **excluding `str`, `bytes`, `bytearray`, and `Mapping`**, preventing accidental string splitting or dict key iteration.

### Rule Table

The **Preset** column indicates which preset introduces each rule. `BASIC` is a subset of `EXTENDED`, while `UNSAFE` is standalone; `ALL` includes every rule.

#### Special Types

| Rule                  | Preset     | Behavior                                                             |
| --------------------- | ---------- | -------------------------------------------------------------------- |
| `EMPTY_STR_TO_NONE` | `UNSAFE` | Empty `str` `""` (length 0; rejects whitespace-only) → `None` |

#### Booleans & Numbers

| Rule                     | Preset       | Behavior                                                                                                    |
| ------------------------ | ------------ | ----------------------------------------------------------------------------------------------------------- |
| `INT_TO_BOOL`          | `BASIC`    | `int` (non-`bool`) `0`/`1` → `False`/`True`                                                    |
| `STR_TO_BOOL`          | `BASIC`    | Trimmed ASCII case-insensitive `"true"`/`"1"` → `True`, `"false"`/`"0"` → `False`             |
| `ANY_TO_BOOL`          | `UNSAFE`   | Any object via `bool(obj)`                                                                                |
| `BOOL_TO_INT`          | `EXTENDED` | `True` → `1`, `False` → `0`                                                                       |
| `FLOAT_TO_INT_EXACT`   | `BASIC`    | Finite whole `float` (`3.0` → `3`; rejects `3.5`, `nan`, `inf`)                                |
| `FLOAT_TO_INT_TRUNC`   | `UNSAFE`   | Any finite `float` truncated toward zero (`3.7` → `3`; rejects `nan`, `inf`)                     |
| `DECIMAL_TO_INT_EXACT` | `BASIC`    | Finite whole `Decimal` (`Decimal("3.0")` → `3`; rejects `3.5`, `NaN`, `Infinity`)              |
| `DECIMAL_TO_INT_TRUNC` | `UNSAFE`   | Any finite `Decimal` truncated toward zero (`Decimal("-3.7")` → `-3`; rejects `NaN`, `Infinity`) |
| `STR_TO_INT`           | `BASIC`    | Base-10 integer string via `int(s)` (trimmed)                                                             |
| `INT_TO_FLOAT`         | `BASIC`    | `int` (non-`bool`) → `float` (rejects overflow)                                                      |
| `BOOL_TO_FLOAT`        | `EXTENDED` | `bool` → `1.0` / `0.0`                                                                               |
| `DECIMAL_TO_FLOAT`     | `EXTENDED` | Finite `Decimal` → `float` (rejects `NaN`, `Infinity`, and overflow)                               |
| `STR_TO_FLOAT`         | `BASIC`    | Float string via `float(s)` (trimmed; accepts `"nan"`/`"inf"`)                                        |
| `NUMERIC_TO_COMPLEX`   | `BASIC`    | `int` (non-`bool`), `float`, or finite `Decimal` → `complex(x, 0.0)`                             |
| `BOOL_TO_COMPLEX`      | `EXTENDED` | `bool` → `1+0j` / `0+0j`                                                                             |
| `STR_TO_COMPLEX`       | `BASIC`    | Complex string via `complex(s)` (trimmed)                                                                 |

#### Strings & Binary

| Rule                        | Preset       | Behavior                                                                  |
| --------------------------- | ------------ | ------------------------------------------------------------------------- |
| `NUMERIC_TO_STR`          | `EXTENDED` | `int` (non-`bool`), `float`, `complex`, `Decimal` → `str(x)` |
| `BOOL_TO_STR`             | `EXTENDED` | `bool` → `"True"` / `"False"`                                      |
| `BYTES_TO_STR`            | `BASIC`    | `bytes` / `bytearray` → strict UTF-8 decode                          |
| `UUID_TO_STR`             | `BASIC`    | `UUID` → `str(x)`                                                    |
| `PATH_TO_STR`             | `BASIC`    | `PurePath` / `Path` → `str(x)`                                     |
| `DATETIME_TO_STR`         | `BASIC`    | `datetime` → `x.isoformat()`                                         |
| `DATE_TO_STR`             | `BASIC`    | `date` (non-`datetime`) → `x.isoformat()`                          |
| `TIME_TO_STR`             | `BASIC`    | `time` → `x.isoformat()`                                             |
| `ANY_TO_STR`              | `UNSAFE`   | Any object via `str(obj)`                                               |
| `BYTEARRAY_TO_BYTES`      | `BASIC`    | `bytearray` → `bytes`                                                |
| `MEMORYVIEW_TO_BYTES`     | `BASIC`    | `memoryview` → `bytes` (rejects released views)                      |
| `STR_TO_BYTES`            | `BASIC`    | `str` → UTF-8 encode                                                   |
| `UUID_TO_BYTES`           | `BASIC`    | `UUID` → `x.bytes` (16-byte `bytes`)                               |
| `BYTES_TO_BYTEARRAY`      | `BASIC`    | `bytes` → `bytearray`                                                |
| `MEMORYVIEW_TO_BYTEARRAY` | `BASIC`    | `memoryview` → `bytearray` (rejects released views)                  |
| `STR_TO_BYTEARRAY`        | `BASIC`    | `str` → UTF-8 encode                                                   |

#### Collections

| Rule                   | Preset       | Behavior                                                                                                       |
| ---------------------- | ------------ | -------------------------------------------------------------------------------------------------------------- |
| `TUPLE_TO_LIST`      | `BASIC`    | `tuple` → `list`                                                                                          |
| `SET_TO_LIST`        | `EXTENDED` | `set` / `frozenset` → `list`                                                                            |
| `ITER_TO_LIST`       | `EXTENDED` | Any iterable (excl. `str`, `bytes`, `bytearray`, `Mapping`) → `list`                                |
| `STR_TO_LIST`        | `UNSAFE`   | `str` → `list(s)` (1-char strings)                                                                        |
| `LIST_TO_TUPLE`      | `BASIC`    | `list` → `tuple`                                                                                          |
| `SET_TO_TUPLE`       | `EXTENDED` | `set` / `frozenset` → `tuple`                                                                           |
| `ITER_TO_TUPLE`      | `EXTENDED` | Any iterable (excl. `str`, `bytes`, `bytearray`, `Mapping`) → `tuple`                               |
| `STR_TO_TUPLE`       | `UNSAFE`   | `str` → `tuple(s)` (1-char strings)                                                                       |
| `SET_TO_FROZENSET`   | `BASIC`    | `set` → `frozenset`                                                                                       |
| `FROZENSET_TO_SET`   | `BASIC`    | `frozenset` → `set`                                                                                       |
| `SEQ_TO_SET`         | `BASIC`    | `list` or `tuple` → `set` / `frozenset`                                                               |
| `ITER_TO_SET`        | `EXTENDED` | Any iterable (excl. `str`, `bytes`, `bytearray`, `Mapping`) → `set` / `frozenset`                 |
| `STR_TO_SET`         | `UNSAFE`   | `str` → `set(s)` / `frozenset(s)`                                                                       |
| `MAP_TO_DICT`        | `BASIC`    | Any `collections.abc.Mapping` → `dict`                                                                    |
| `ITER_TO_DICT`       | `EXTENDED` | Iterable of 2-item `tuple`/`list` pairs (excl. `str`, `bytes`, `bytearray`, `Mapping`) → `dict` |
| `DATACLASS_TO_DICT`  | `EXTENDED` | `dataclass` instance → `dict` / `TypedDict` (field extraction; nested casting is type-directed)         |
| `NAMEDTUPLE_TO_DICT` | `EXTENDED` | `NamedTuple` instance → `dict` / `TypedDict` (field extraction; nested casting is type-directed)        |

#### Composite Types

| Rule                   | Preset       | Behavior                                                                                                                                          |
| ---------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `MAP_TO_DATACLASS`   | `BASIC`    | `dict` or `Mapping` → dataclass (keyword fields)                                                                                             |
| `SEQ_TO_DATACLASS`   | `BASIC`    | `list` or `tuple` → dataclass (positional non-`kw_only` fields)                                                                            |
| `ITER_TO_DATACLASS`  | `EXTENDED` | Any iterable (excl. `str`, `bytes`, `bytearray`, `Mapping`) → dataclass (positional non-`kw_only` fields)                              |
| `VALUE_TO_ENUM`      | `BASIC`    | Member value via `EnumCls(obj)` (for typed enums like `IntEnum`/`StrEnum`, coerces `obj` through the mixin type under active rules first) |
| `NAME_TO_ENUM`       | `EXTENDED` | Member name string via `EnumCls[name]`                                                                                                          |
| `ENUM_TO_VALUE`      | `BASIC`    | `Enum` member → unwrap `x.value` and cast to target type under active rules (does not apply to arbitrary non-native classes)                 |
| `MAP_TO_NAMEDTUPLE`  | `BASIC`    | `dict` or `Mapping` → NamedTuple (keyword fields)                                                                                            |
| `SEQ_TO_NAMEDTUPLE`  | `BASIC`    | `list` or `tuple` → NamedTuple (positional fields)                                                                                           |
| `ITER_TO_NAMEDTUPLE` | `EXTENDED` | Any iterable (excl. `str`, `bytes`, `bytearray`, `Mapping`) → NamedTuple (positional fields)                                             |

#### Standard Library Types

| Rule                      | Preset       | Behavior                                                                                                                                 |
| ------------------------- | ------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `INT_TO_DECIMAL`        | `BASIC`    | `int` (non-`bool`) → `Decimal(x)`                                                                                                 |
| `STR_TO_DECIMAL`        | `BASIC`    | Trimmed `str` → `Decimal(s)` (accepts `"NaN"`/`"Infinity"`)                                                                     |
| `FLOAT_TO_DECIMAL`      | `EXTENDED` | Finite `float` → `Decimal(str(x))`                                                                                                  |
| `BOOL_TO_DECIMAL`       | `EXTENDED` | `bool` → `Decimal(1)` / `Decimal(0)`                                                                                              |
| `STR_TO_UUID`           | `BASIC`    | Trimmed `str` → `UUID(s)`                                                                                                           |
| `BYTES_TO_UUID`         | `BASIC`    | 16-byte `bytes` / `bytearray` → `UUID(bytes=...)`                                                                                 |
| `INT_TO_UUID`           | `EXTENDED` | 128-bit non-negative `int` (non-`bool`) → `UUID(int=x)`                                                                           |
| `STR_TO_PATH`           | `BASIC`    | `str` → `Path(s)`                                                                                                                   |
| `BYTES_TO_PATH`         | `BASIC`    | `bytes` / `bytearray` → strict UTF-8 decode → `Path(s)`                                                                          |
| `STR_TO_DATETIME`       | `BASIC`    | Trimmed ISO-8601 `str` → `datetime.fromisoformat(s)`                                                                                |
| `DATE_TO_DATETIME`      | `EXTENDED` | `date` (non-`datetime`) → naive `datetime(y, m, d)`                                                                               |
| `TIMESTAMP_TO_DATETIME` | `EXTENDED` | Finite `int` / `float` (non-`bool`) → UTC-aware `datetime` (or local-aware via `.astimezone()` with `TIMESTAMP_LOCAL_TIME`) |
| `DATETIME_TO_TIMESTAMP` | `EXTENDED` | `datetime` → Unix epoch seconds `float` (naive treated as UTC, or local time with `TIMESTAMP_LOCAL_TIME`)                         |
| `STR_TO_DATE`           | `BASIC`    | Trimmed ISO-8601 `str` → `date.fromisoformat(s)`                                                                                    |
| `DATETIME_TO_DATE`      | `UNSAFE`   | `datetime` → `x.date()` (drops time & tz)                                                                                           |
| `STR_TO_TIME`           | `BASIC`    | Trimmed ISO-8601 `str` → `time.fromisoformat(s)`                                                                                    |
| `DATETIME_TO_TIME`      | `UNSAFE`   | `datetime` → `x.time()` (drops date & tz)                                                                                           |
| `NUMERIC_TO_TIMEDELTA`  | `BASIC`    | Finite `int`, `float`, or `Decimal` (non-`bool`) seconds → `timedelta(seconds=x)`                                             |
| `STR_TO_TIMEDELTA`      | `BASIC`    | Trimmed ISO-8601 duration (excl. `Y`/`M`) or finite numeric seconds `str` → `timedelta`                                         |
| `TIMEDELTA_TO_FLOAT`    | `EXTENDED` | `timedelta` → `x.total_seconds()` (`float`)                                                                                       |

#### Policy Flags

| Flag                     | Applies To                                                      | Behavior                                                                                                                                                                                                                                   |
| ------------------------ | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `IGNORE_EXTRA_KEYS`    | **TypedDict / dataclass / NamedTuple**                    | Ignore unknown keys in mapping inputs (otherwise rejected first before field validation); included in `ALL`                                                                                                                              |
| `NONE_TO_DEFAULT`      | **dataclass / NamedTuple**                                | Treat `None` as omitted (falling back to the field default) when the field has a default and does not strictly accept `None` (`Rule.NONE`); applies to mappings, sequences, iterables, and existing instances; omitted/defaulted values are validated strictly (`Rule.NONE`) after construction; included in `ALL` |
| `TIMESTAMP_LOCAL_TIME` | **`TIMESTAMP_TO_DATETIME` / `DATETIME_TO_TIMESTAMP`** | Convert timestamps to local-aware `datetime` (`utc_dt.astimezone()`) and treat naive `datetime` as local time (aware `datetime` unchanged); **not** included in `ALL`. OS/range errors are reported as `ValidationError` |

### Rule Precedence

Exact type matches always succeed before any coercion rule is consulted (and `Union` / `Optional` runs a full `Rule.NONE` pass across all branches before attempting coercions). When multiple enabled rules apply to the same input type, the C implementation evaluates them in the following order:

#### `bool`

Specific rules parse `0`/`1` and `"true"`/`"false"`/`"1"`/`"0"` semantically (e.g., `"false"` → `False`, not `bool("false") == True`). Unmatched values (e.g., `2`, `"yes"`) fall through to `ANY_TO_BOOL`.

1. `INT_TO_BOOL` / `STR_TO_BOOL`
2. `ANY_TO_BOOL`

#### `str`

Specific rules (`BYTES_TO_STR`, `DATETIME_TO_STR`, `DATE_TO_STR`, `TIME_TO_STR`, `PATH_TO_STR`, `UUID_TO_STR`, `ENUM_TO_VALUE`) run before `ANY_TO_STR`. For example, `bytes`/`bytearray` decode via strict UTF-8 (invalid UTF-8 raises `ValidationError` and does **not** fall through to `ANY_TO_STR`), `datetime`/`date`/`time` format via `.isoformat()` rather than `str()`, and `Enum` unwraps `.value` rather than calling `str(member)`.

1. `ENUM_TO_VALUE` (for non-`str` `Enum` members)
2. `BYTES_TO_STR` / `PATH_TO_STR` / `UUID_TO_STR` / `DATETIME_TO_STR` / `DATE_TO_STR` / `TIME_TO_STR` / `NUMERIC_TO_STR` / `BOOL_TO_STR`
3. `ANY_TO_STR`

#### `int`

Truncation is a strict superset of exact whole-number conversion, so enabling both truncates any finite `float` or `Decimal` toward zero (`3.7` → `3`).

1. `FLOAT_TO_INT_TRUNC` / `DECIMAL_TO_INT_TRUNC`
2. `FLOAT_TO_INT_EXACT` / `DECIMAL_TO_INT_EXACT`

#### `Enum`

Value lookup runs before name lookup. For typed enums with a value mixin (such as `IntEnum`, `StrEnum`, `IntFlag`), `obj` is coerced through the mixin type under the active rules before `EnumCls(...)` lookup. If value coercion or lookup fails, `str` inputs fall through to `NAME_TO_ENUM`.

1. `VALUE_TO_ENUM`
2. `NAME_TO_ENUM`

#### `dict` / `TypedDict`

Mapping, `dataclass`, and `NamedTuple` conversions run before generic iterable-of-pairs conversion so that a `NamedTuple` (which subclasses `tuple`) is converted by its field names rather than treated as an iterable of pairs.

1. `MAP_TO_DICT`
2. `DATACLASS_TO_DICT`
3. `NAMEDTUPLE_TO_DICT`
4. `ITER_TO_DICT`

#### `dataclass` / `NamedTuple` (`NONE_TO_DEFAULT`)

`NONE_TO_DEFAULT` checks strict `Rule.NONE` acceptance of `None` before attempting coercions, so on defaulted fields it takes precedence over fallback coercions such as `ANY_TO_STR`, `ANY_TO_BOOL`, and `VALUE_TO_ENUM` (e.g., under `Rule.ALL`, `label: str = "guest"` receives `"guest"` rather than `"None"`). Unknown keys are still rejected first when `IGNORE_EXTRA_KEYS` is off, required fields with `None` fail as type mismatches rather than missing fields, and only literal `None` triggers omission (no chaining from `EMPTY_STR_TO_NONE` or `ENUM_TO_VALUE`). Any omitted/defaulted field value on the constructed record is validated strictly under `Rule.NONE` after `__init__` / `__post_init__`.

#### `Union` / `Optional`

Because exact matches always run first across all branches, `str | None` (and `None | str`) matches `""` as `str` rather than coercing it to `None` under `EMPTY_STR_TO_NONE` (use `Annotated[str, MinLen(1)] | None` to reject `""` on the `str` branch). In the coercion pass, branches are tried in declared order, so rules that accept `""` (such as `STR_TO_PATH`, `STR_TO_BYTES`, `STR_TO_BYTEARRAY`, `ANY_TO_BOOL`, or `STR_TO_LIST`) match before a later `None` branch (e.g., `Path | None` produces `Path(".")` under `Rule.BASIC | Rule.EMPTY_STR_TO_NONE`, whereas `None | Path` produces `None`).
