#include "error.h"

#include <stdarg.h>
#include <string.h>

#define CASTING_OBJ_REPR_MAX 80
#define CASTING_KEY_REPR_MAX 40
#define CASTING_SPEC_FORMAT_MAX_DEPTH 4

void
casting_err_clear(CastingError *err)
{
    if (err == NULL) {
        return;
    }
    Py_CLEAR(err->expected_obj);
    Py_CLEAR(err->message);
    Py_CLEAR(err->obj);
    for (Py_ssize_t i = 0; i < err->depth; i++) {
        Py_XDECREF(err->steps[i].obj);
    }
    if (err->steps != err->inline_steps) {
        PyMem_Free(err->steps);
    }
    err->steps = err->inline_steps;
    err->depth = 0;
    err->capacity = CASTING_ERROR_INLINE_CAP;
    err->expected = NULL;
    err->failed = 0;
}

static PyObject *
format_obj_repr(PyObject *obj, Py_ssize_t max_len)
{
    PyObject *r = PyObject_Repr(obj);
    if (r == NULL) {
        PyErr_Clear();
        PyObject *type_name = PyObject_GetAttrString(
            (PyObject *)Py_TYPE(obj), "__name__");
        if (type_name != NULL) {
            PyObject *fallback = PyUnicode_FromFormat("<unprintable %U>", type_name);
            Py_DECREF(type_name);
            return fallback;
        }
        PyErr_Clear();
        return PyUnicode_FromString("<unprintable>");
    }

    Py_ssize_t len = PyUnicode_GetLength(r);
    if (len < 0) {
        Py_DECREF(r);
        return NULL;
    }
    if (len > max_len) {
        PyObject *prefix = PyUnicode_Substring(r, 0, max_len - 3);
        Py_DECREF(r);
        if (prefix == NULL) {
            return NULL;
        }
        PyObject *truncated = PyUnicode_FromFormat("%U...", prefix);
        Py_DECREF(prefix);
        return truncated;
    }
    return r;
}

static PyObject *
format_spec_name(const CastingSpec *spec, int depth)
{
    if (depth > CASTING_SPEC_FORMAT_MAX_DEPTH) {
        return PyUnicode_FromString("...");
    }

    switch (spec->kind) {
        case SPEC_ANY:
            return PyUnicode_FromString("Any");
        case SPEC_NONE:
            return PyUnicode_FromString("None");
        case SPEC_BOOL:
            return PyUnicode_FromString("bool");
        case SPEC_INT:
            return PyUnicode_FromString("int");
        case SPEC_FLOAT:
            return PyUnicode_FromString("float");
        case SPEC_STR:
            return PyUnicode_FromString("str");
        case SPEC_BYTES:
            return PyUnicode_FromString("bytes");
        case SPEC_BYTEARRAY:
            return PyUnicode_FromString("bytearray");
        case SPEC_COMPLEX:
            return PyUnicode_FromString("complex");
        case SPEC_LIST: {
            if (spec->data.list.item->kind == SPEC_ANY) {
                return PyUnicode_FromString("list");
            }
            PyObject *inner = format_spec_name(spec->data.list.item, depth + 1);
            if (inner == NULL) {
                return NULL;
            }
            PyObject *res = PyUnicode_FromFormat("list[%U]", inner);
            Py_DECREF(inner);
            return res;
        }
        case SPEC_TUPLE_VAR: {
            if (spec->data.tuple_var.item->kind == SPEC_ANY) {
                return PyUnicode_FromString("tuple");
            }
            PyObject *inner = format_spec_name(spec->data.tuple_var.item, depth + 1);
            if (inner == NULL) {
                return NULL;
            }
            PyObject *res = PyUnicode_FromFormat("tuple[%U, ...]", inner);
            Py_DECREF(inner);
            return res;
        }
        case SPEC_TUPLE_FIXED: {
            Py_ssize_t count = spec->data.tuple_fixed.count;
            if (count == 0) {
                return PyUnicode_FromString("tuple[()]");
            }
            PyObject *parts = PyList_New(count);
            if (parts == NULL) {
                return NULL;
            }
            for (Py_ssize_t i = 0; i < count; i++) {
                PyObject *p = format_spec_name(spec->data.tuple_fixed.items[i], depth + 1);
                if (p == NULL) {
                    Py_DECREF(parts);
                    return NULL;
                }
                PyList_SetItem(parts, i, p);
            }
            PyObject *sep = PyUnicode_FromString(", ");
            if (sep == NULL) {
                Py_DECREF(parts);
                return NULL;
            }
            PyObject *joined = PyUnicode_Join(sep, parts);
            Py_DECREF(sep);
            Py_DECREF(parts);
            if (joined == NULL) {
                return NULL;
            }
            PyObject *res = PyUnicode_FromFormat("tuple[%U]", joined);
            Py_DECREF(joined);
            return res;
        }
        case SPEC_SET: {
            if (spec->data.set.item->kind == SPEC_ANY) {
                return PyUnicode_FromString("set");
            }
            PyObject *inner = format_spec_name(spec->data.set.item, depth + 1);
            if (inner == NULL) {
                return NULL;
            }
            PyObject *res = PyUnicode_FromFormat("set[%U]", inner);
            Py_DECREF(inner);
            return res;
        }
        case SPEC_FROZENSET: {
            if (spec->data.frozenset.item->kind == SPEC_ANY) {
                return PyUnicode_FromString("frozenset");
            }
            PyObject *inner = format_spec_name(spec->data.frozenset.item, depth + 1);
            if (inner == NULL) {
                return NULL;
            }
            PyObject *res = PyUnicode_FromFormat("frozenset[%U]", inner);
            Py_DECREF(inner);
            return res;
        }
        case SPEC_DICT: {
            if (spec->data.dict.key->kind == SPEC_ANY &&
                spec->data.dict.value->kind == SPEC_ANY) {
                return PyUnicode_FromString("dict");
            }
            PyObject *k = format_spec_name(spec->data.dict.key, depth + 1);
            if (k == NULL) {
                return NULL;
            }
            PyObject *v = format_spec_name(spec->data.dict.value, depth + 1);
            if (v == NULL) {
                Py_DECREF(k);
                return NULL;
            }
            PyObject *res = PyUnicode_FromFormat("dict[%U, %U]", k, v);
            Py_DECREF(k);
            Py_DECREF(v);
            return res;
        }
        case SPEC_UNION: {
            Py_ssize_t count = spec->data.union_.count;
            PyObject *parts = PyList_New(count);
            if (parts == NULL) {
                return NULL;
            }
            for (Py_ssize_t i = 0; i < count; i++) {
                PyObject *p = format_spec_name(spec->data.union_.items[i], depth + 1);
                if (p == NULL) {
                    Py_DECREF(parts);
                    return NULL;
                }
                PyList_SetItem(parts, i, p);
            }
            PyObject *sep = PyUnicode_FromString(" | ");
            if (sep == NULL) {
                Py_DECREF(parts);
                return NULL;
            }
            PyObject *joined = PyUnicode_Join(sep, parts);
            Py_DECREF(sep);
            Py_DECREF(parts);
            return joined;
        }
        case SPEC_DATACLASS: {
            PyObject *name = PyObject_GetAttrString(spec->data.dataclass.cls, "__name__");
            if (name != NULL) {
                return name;
            }
            PyErr_Clear();
            return PyUnicode_FromString("dataclass");
        }
        case SPEC_LITERAL: {
            Py_ssize_t count = spec->data.literal.count;
            PyObject *parts = PyList_New(count);
            if (parts == NULL) {
                return NULL;
            }
            for (Py_ssize_t i = 0; i < count; i++) {
                PyObject *p = format_obj_repr(
                    spec->data.literal.values[i], CASTING_KEY_REPR_MAX);
                if (p == NULL) {
                    Py_DECREF(parts);
                    return NULL;
                }
                PyList_SetItem(parts, i, p);
            }
            PyObject *sep = PyUnicode_FromString(", ");
            if (sep == NULL) {
                Py_DECREF(parts);
                return NULL;
            }
            PyObject *joined = PyUnicode_Join(sep, parts);
            Py_DECREF(sep);
            Py_DECREF(parts);
            if (joined == NULL) {
                return NULL;
            }
            PyObject *res = PyUnicode_FromFormat("Literal[%U]", joined);
            Py_DECREF(joined);
            return res;
        }
        case SPEC_ENUM: {
            PyObject *name = PyObject_GetAttrString(spec->data.enum_.cls, "__name__");
            if (name != NULL) {
                return name;
            }
            PyErr_Clear();
            return PyUnicode_FromString("Enum");
        }
        case SPEC_TYPEDDICT: {
            PyObject *name = PyObject_GetAttrString(spec->data.typeddict.cls, "__name__");
            if (name != NULL) {
                return name;
            }
            PyErr_Clear();
            return PyUnicode_FromString("TypedDict");
        }
        case SPEC_NAMEDTUPLE: {
            PyObject *name = PyObject_GetAttrString(spec->data.namedtuple.cls, "__name__");
            if (name != NULL) {
                return name;
            }
            PyErr_Clear();
            return PyUnicode_FromString("NamedTuple");
        }
        case SPEC_DECIMAL:
        case SPEC_UUID:
        case SPEC_PATH:
        case SPEC_DATETIME:
        case SPEC_DATE:
        case SPEC_TIME:
        case SPEC_TIMEDELTA: {
            PyObject *name = PyObject_GetAttrString(spec->data.stdlib.cls, "__name__");
            if (name != NULL) {
                return name;
            }
            PyErr_Clear();
            return PyUnicode_FromString("value");
        }
        case SPEC_CONSTRAINED:
            return format_spec_name(spec->data.constrained.inner, depth + 1);
        case SPEC_INSTANCE: {
            PyObject *name = PyObject_GetAttrString(spec->data.instance.cls, "__name__");
            if (name != NULL) {
                return name;
            }
            PyErr_Clear();
            return PyUnicode_FromString("value");
        }
    }
    return PyUnicode_FromString("value");
}

void
casting_err_set_type(CastingError *err, const char *expected, PyObject *obj)
{
    if (err == NULL) {
        return;
    }
    err->failed = 1;
    err->expected = expected;
    Py_CLEAR(err->expected_obj);
    Py_CLEAR(err->message);
    Py_XINCREF(obj);
    Py_XDECREF(err->obj);
    err->obj = obj;
}

void
casting_err_set_spec(CastingError *err, const CastingSpec *spec, PyObject *obj)
{
    if (err == NULL) {
        return;
    }
    err->failed = 1;
    err->expected = NULL;
    Py_CLEAR(err->message);
    Py_XINCREF(obj);
    Py_XDECREF(err->obj);
    err->obj = obj;

    PyObject *name = format_spec_name(spec, 0);
    if (name == NULL) {
        PyErr_Clear();
        err->expected = "value";
        Py_CLEAR(err->expected_obj);
        return;
    }
    Py_XDECREF(err->expected_obj);
    err->expected_obj = name;
}

void
casting_err_set_msg(CastingError *err, const char *fmt, ...)
{
    if (err == NULL) {
        return;
    }
    err->failed = 1;
    err->expected = NULL;
    Py_CLEAR(err->expected_obj);
    Py_CLEAR(err->obj);

    va_list args;
    va_start(args, fmt);
    PyObject *msg = PyUnicode_FromFormatV(fmt, args);
    va_end(args);

    if (msg == NULL) {
        PyErr_Clear();
    }
    Py_XDECREF(err->message);
    err->message = msg;
}

static void
push_step(CastingError *err, CastingPathKind kind, Py_ssize_t index, PyObject *obj)
{
    if (err == NULL || !err->failed) {
        return;
    }
    if (err->depth == err->capacity) {
        Py_ssize_t new_cap = err->capacity * 2;
        CastingPathStep *new_steps = NULL;
        if (err->steps == err->inline_steps) {
            new_steps = PyMem_Malloc((size_t)new_cap * sizeof(CastingPathStep));
            if (new_steps == NULL) {
                return;
            }
            memcpy(new_steps, err->inline_steps,
                   (size_t)err->depth * sizeof(CastingPathStep));
        } else {
            new_steps = PyMem_Realloc(
                err->steps, (size_t)new_cap * sizeof(CastingPathStep));
            if (new_steps == NULL) {
                return;
            }
        }
        err->steps = new_steps;
        err->capacity = new_cap;
    }
    Py_XINCREF(obj);
    err->steps[err->depth].kind = kind;
    err->steps[err->depth].index = index;
    err->steps[err->depth].obj = obj;
    err->depth++;
}

void
casting_err_push_index(CastingError *err, Py_ssize_t index)
{
    push_step(err, CASTING_PATH_INDEX, index, NULL);
}

void
casting_err_push_key(CastingError *err, PyObject *key)
{
    push_step(err, CASTING_PATH_KEY, 0, key);
}

void
casting_err_push_dict_key(CastingError *err, PyObject *key)
{
    push_step(err, CASTING_PATH_DICT_KEY, 0, key);
}

void
casting_err_push_field(CastingError *err, PyObject *field_name)
{
    push_step(err, CASTING_PATH_FIELD, 0, field_name);
}

void
casting_err_push_set_item(CastingError *err)
{
    push_step(err, CASTING_PATH_SET_ITEM, 0, NULL);
}

static PyObject *
format_path(const CastingError *err)
{
    if (err->depth == 0) {
        return NULL;
    }
    PyObject *parts = PyList_New(err->depth);
    if (parts == NULL) {
        return NULL;
    }
    for (Py_ssize_t i = 0; i < err->depth; i++) {
        const CastingPathStep *step = &err->steps[err->depth - 1 - i];
        PyObject *seg = NULL;
        switch (step->kind) {
            case CASTING_PATH_INDEX:
                seg = PyUnicode_FromFormat("[%zd]", step->index);
                break;
            case CASTING_PATH_KEY: {
                PyObject *k = format_obj_repr(step->obj, CASTING_KEY_REPR_MAX);
                if (k != NULL) {
                    seg = PyUnicode_FromFormat("[%U]", k);
                    Py_DECREF(k);
                }
                break;
            }
            case CASTING_PATH_DICT_KEY: {
                PyObject *k = format_obj_repr(step->obj, CASTING_KEY_REPR_MAX);
                if (k != NULL) {
                    seg = PyUnicode_FromFormat("[key %U]", k);
                    Py_DECREF(k);
                }
                break;
            }
            case CASTING_PATH_FIELD:
                if (i == 0) {
                    seg = PyUnicode_FromFormat("%U", step->obj);
                } else {
                    seg = PyUnicode_FromFormat(".%U", step->obj);
                }
                break;
            case CASTING_PATH_SET_ITEM:
                seg = PyUnicode_FromString("<item>");
                break;
        }
        if (seg == NULL) {
            Py_DECREF(parts);
            return NULL;
        }
        PyList_SetItem(parts, i, seg);
    }

    PyObject *empty = PyUnicode_FromString("");
    if (empty == NULL) {
        Py_DECREF(parts);
        return NULL;
    }
    PyObject *path = PyUnicode_Join(empty, parts);
    Py_DECREF(empty);
    Py_DECREF(parts);
    return path;
}

static PyObject *
format_detail(const CastingError *err)
{
    if (err->message != NULL) {
        Py_INCREF(err->message);
        return err->message;
    }

    PyObject *expected = NULL;
    if (err->expected_obj != NULL) {
        Py_INCREF(err->expected_obj);
        expected = err->expected_obj;
    } else if (err->expected != NULL) {
        expected = PyUnicode_FromString(err->expected);
    } else {
        expected = PyUnicode_FromString("value");
    }
    if (expected == NULL) {
        return NULL;
    }

    if (err->obj == NULL) {
        PyObject *res = PyUnicode_FromFormat("Expected %U", expected);
        Py_DECREF(expected);
        return res;
    }

    PyObject *type_name = PyObject_GetAttrString(
        (PyObject *)Py_TYPE(err->obj), "__name__");
    if (type_name == NULL) {
        PyErr_Clear();
        type_name = PyUnicode_FromString("object");
        if (type_name == NULL) {
            Py_DECREF(expected);
            return NULL;
        }
    }

    PyObject *obj_repr = format_obj_repr(err->obj, CASTING_OBJ_REPR_MAX);
    if (obj_repr == NULL) {
        PyErr_Clear();
        PyObject *res = PyUnicode_FromFormat("Expected %U, got %U", expected, type_name);
        Py_DECREF(expected);
        Py_DECREF(type_name);
        return res;
    }

    PyObject *res = PyUnicode_FromFormat(
        "Expected %U, got %U (%U)", expected, type_name, obj_repr);
    Py_DECREF(expected);
    Py_DECREF(type_name);
    Py_DECREF(obj_repr);
    return res;
}

void
casting_err_prefix_detail(CastingError *err, const char *fmt, ...)
{
    if (err == NULL || !err->failed) {
        return;
    }
    PyObject *detail = format_detail(err);
    if (detail == NULL) {
        PyErr_Clear();
        return;
    }

    va_list args;
    va_start(args, fmt);
    PyObject *prefix = PyUnicode_FromFormatV(fmt, args);
    va_end(args);
    if (prefix == NULL) {
        PyErr_Clear();
        Py_DECREF(detail);
        return;
    }

    PyObject *combined = PyUnicode_FromFormat("%U%U", prefix, detail);
    Py_DECREF(prefix);
    Py_DECREF(detail);
    if (combined == NULL) {
        PyErr_Clear();
        return;
    }

    err->expected = NULL;
    Py_CLEAR(err->expected_obj);
    Py_CLEAR(err->obj);
    Py_XDECREF(err->message);
    err->message = combined;
}

void
casting_err_raise(CastingError *err)
{
    if (err == NULL || !err->failed) {
        PyErr_SetString(CastingValidationError, "Validation failed");
        return;
    }

    PyObject *detail = format_detail(err);
    if (detail == NULL) {
        PyErr_Clear();
        PyErr_SetString(CastingValidationError, "Validation failed");
        return;
    }

    if (err->depth == 0) {
        PyErr_SetObject(CastingValidationError, detail);
        Py_DECREF(detail);
        return;
    }

    PyObject *path = format_path(err);
    if (path == NULL) {
        PyErr_Clear();
        PyErr_SetObject(CastingValidationError, detail);
        Py_DECREF(detail);
        return;
    }

    PyObject *full = PyUnicode_FromFormat("At %U: %U", path, detail);
    Py_DECREF(path);
    Py_DECREF(detail);
    if (full == NULL) {
        PyErr_Clear();
        PyErr_SetString(CastingValidationError, "Validation failed");
        return;
    }

    PyErr_SetObject(CastingValidationError, full);
    Py_DECREF(full);
}
