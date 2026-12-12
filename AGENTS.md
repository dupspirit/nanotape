# Agent Guidelines

- **Keep it robust and straightforward**: Favor simple, direct implementations. Avoid unnecessary abstraction or over-design.
- **CPython `abi3` only**: Target the Python Limited API (`Py_LIMITED_API`) exclusively to keep cross-platform and cross-version maintenance simple.
- **Maintain Python 3.10+ compatibility**: Both `src/` and `tests/` must run on Python 3.10 (the `abi3` wheel test target). Avoid Python 3.11+ APIs or guard them with `sys.version_info` / `pytest.mark.skipif`.
- **Modular structure over OOP**: Organize code into clear, focused modules with well-defined responsibilities rather than heavy class hierarchies. Maintain a clean project structure strictly.
- **Keep `validate` and `cast` aligned**: `validate(obj, typ, rules)` must return `True` if and only if `cast(obj, typ, rules)` succeeds (with defaults `Rule.NONE` and `Rule.BASIC`, respectively), and `caster.validate(obj, typ)` must return `True` if and only if `caster.cast(obj, typ)` succeeds. Never diverge acceptance rules between `validate` and `cast`.
- **Single source of truth for rules**: Define all `Rule` flags and presets in `csrc/casting/rules.h` (`CASTING_RULE_LIST` / `CASTING_RULES_*`) and export them via `_RULE_DEFS`—never duplicate rule definitions in Python. Keep numeric bit values internal.
- **Preserve core rule invariants**: `bool` is never accepted by `INT_TO_*` or `NUMERIC_TO_*` (always opt-in via `BOOL_TO_*`), and `ITER_TO_*` excludes `str`, `bytes`, `bytearray`, and `Mapping`.
- **Keep public surface in sync**: Update `src/nanotape/casting/__init__.pyi`, `docs/casting.md` (and `README.md` if top-level docs change), and tests whenever changing the C API or `Rule` set, and rebuild before running `pytest`.


