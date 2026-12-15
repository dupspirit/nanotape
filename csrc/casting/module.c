/* CPython abi3 module entrypoint for casting._core. */
#include <Python.h>

#include "cast.h"
#include "caster.h"
#include "rules.h"
#include "spec.h"
#include "validate.h"

static PyMethodDef casting_methods[] = {
    {"validate", (PyCFunction)casting_py_validate, METH_VARARGS | METH_KEYWORDS,
     "validate(obj, typ, rules=Rule.NONE)\n--\n\n"
     "Return True if obj matches typ using the given coercion rules.\n\n"
     "Defaults to Rule.NONE (exact types only)."},
    {"cast", (PyCFunction)casting_py_cast, METH_VARARGS | METH_KEYWORDS,
     "cast(obj, typ, rules=Rule.BASIC, *, default=...)\n--\n\n"
     "Cast obj to typ using the given coercion rules.\n\n"
     "Raises ValidationError on mismatch unless default is provided."},
    {"set_compiler", casting_py_set_compiler, METH_O,
     "Register the Python spec compiler callable."},
    {"set_rule_type", casting_py_set_rule_type, METH_O,
     "Register the Python Rule IntFlag type."},
    {"spec_primitive", casting_py_spec_primitive, METH_O,
     "Create a primitive Spec."},
    {"spec_list", casting_py_spec_list, METH_O,
     "Create a list Spec."},
    {"spec_tuple_var", casting_py_spec_tuple_var, METH_O,
     "Create a variadic tuple Spec."},
    {"spec_tuple_fixed", casting_py_spec_tuple_fixed, METH_O,
     "Create a fixed-length tuple Spec."},
    {"spec_set", casting_py_spec_set, METH_O,
     "Create a set Spec."},
    {"spec_frozenset", casting_py_spec_frozenset, METH_O,
     "Create a frozenset Spec."},
    {"spec_dict", casting_py_spec_dict, METH_VARARGS,
     "Create a dict Spec."},
    {"spec_union", casting_py_spec_union, METH_O,
     "Create a union Spec."},
    {"spec_dataclass_new", casting_py_spec_dataclass_new, METH_O,
     "Allocate an empty dataclass Spec."},
    {"spec_dataclass_set_fields", casting_py_spec_dataclass_set_fields, METH_VARARGS,
     "Populate fields on a dataclass Spec."},
    {"spec_literal", casting_py_spec_literal, METH_O,
     "Create a Literal Spec."},
    {"spec_enum", casting_py_spec_enum, METH_VARARGS,
     "Create an Enum Spec."},
    {"spec_typeddict_new", casting_py_spec_typeddict_new, METH_O,
     "Allocate an empty TypedDict Spec."},
    {"spec_typeddict_set_fields", casting_py_spec_typeddict_set_fields, METH_VARARGS,
     "Populate fields on a TypedDict Spec."},
    {"spec_namedtuple_new", casting_py_spec_namedtuple_new, METH_O,
     "Allocate an empty NamedTuple Spec."},
    {"spec_namedtuple_set_fields", casting_py_spec_namedtuple_set_fields, METH_VARARGS,
     "Populate fields on a NamedTuple Spec."},
    {"spec_stdlib", casting_py_spec_stdlib, METH_VARARGS,
     "Create a stdlib primitive Spec."},
    {"spec_constrained", casting_py_spec_constrained, METH_VARARGS,
     "Create a constrained Spec."},
    {"spec_instance", casting_py_spec_instance, METH_O,
     "Create a strict instance Spec."},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef casting_module = {
    PyModuleDef_HEAD_INIT,
    .m_name = "nanotape.casting._core",
    .m_doc = "C core for nanotape.casting.",
    .m_size = -1,
    .m_methods = casting_methods,
};

PyMODINIT_FUNC
PyInit__core(void)
{
    PyObject *module = PyModule_Create(&casting_module);
    if (module == NULL) {
        return NULL;
    }
    if (casting_spec_init(module) < 0 ||
        casting_rules_init(module) < 0 ||
        casting_caster_init(module) < 0 ||
        casting_cast_init() < 0) {
        Py_DECREF(module);
        return NULL;
    }
    return module;
}
