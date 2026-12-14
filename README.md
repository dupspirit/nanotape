[![Python Versions](https://img.shields.io/pypi/pyversions/nanotape.svg)](https://pypi.org/project/nanotape/)
[![Typing](https://img.shields.io/pypi/types/nanotape)](https://pypi.org/project/nanotape/)
[![PyPI Version](https://img.shields.io/pypi/v/nanotape.svg)](https://pypi.org/project/nanotape/)
[![Release](https://github.com/dupspirit/nanotape/actions/workflows/release.yml/badge.svg)](https://github.com/dupspirit/nanotape/actions/workflows/release.yml)

`nanotape` is a lightweight Python toolkit that helps data fit as it flows between pipelines.

## Installation

Requires Python 3.10+.

```bash
pip install nanotape
```

To build from source (requires a C compiler):

```bash
pip install .
```

For an editable development install (includes `pytest`):

```bash
pip install -e ".[dev]"
```

## Modules

### nanotape.casting

`casting` is a lightweight data validation and casting module. It validates and converts values against native Python type annotations and `dataclass` definitions, keeping `validate` and `cast` strictly aligned so that validation always reflects exact castability.

`casting` uses an explicit, composable coercion rule system (`Rule`). Each conversion is an `IntFlag` bit that can be combined with bitwise operators or selected from built-in presets (`NONE`, `BASIC`, `EXTENDED`, `UNSAFE`, `ALL`), and `Caster` stores compiled rules immutably in C for fast, predictable reuse.

For the full API reference and details, see [docs/casting.md](docs/casting.md).

**Highlights**

- **Fast & lightweight**: Compiles annotations once into cached C specs.
- **Native Python**: Works directly with standard types, annotations, and `dataclass`.
- **Explicit rules**: Composable `Rule` bitflags with bitmask checks in C.
- **Strict alignment**: `validate` and `cast` always agree under the same `rules`.
- **Copy-on-change**: Returns matching values unchanged; allocates only when a value, type, or key set changes.

#### Quick Start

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

#### Value Constraints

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

## Development

After building from source (`pip install -e ".[dev]"`), run the test suite with:

```bash
pytest -v
```
