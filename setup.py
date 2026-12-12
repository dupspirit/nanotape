from setuptools import Extension, setup

ext_modules = [
    Extension(
        name="nanotape.casting._core",
        sources=[
            "csrc/casting/module.c",
            "csrc/casting/spec.c",
            "csrc/casting/constraints.c",
            "csrc/casting/rules.c",
            "csrc/casting/error.c",
            "csrc/casting/validate.c",
            "csrc/casting/cast.c",
            "csrc/casting/cast_primitives.c",
            "csrc/casting/cast_collections.c",
            "csrc/casting/cast_composite.c",
            "csrc/casting/cast_stdlib.c",
            "csrc/casting/caster.c",
        ],
        include_dirs=["csrc/casting"],
        define_macros=[("Py_LIMITED_API", "0x030A0000")],
        py_limited_api=True,
    )
]

setup(
    ext_modules=ext_modules,
    options={"bdist_wheel": {"py_limited_api": "cp310"}},
)
