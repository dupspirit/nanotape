#include "cast_internal.h"
#include "constraints.h"
#include "validate.h"

#include <math.h>

PyObject *casting_str_decimal_mod = NULL;
PyObject *casting_str_Decimal_cls = NULL;
PyObject *casting_str_uuid_mod = NULL;
PyObject *casting_str_UUID_cls = NULL;
PyObject *casting_str_datetime_mod = NULL;
PyObject *casting_str_datetime_cls = NULL;
PyObject *casting_str_date_cls = NULL;
PyObject *casting_str_time_cls = NULL;
PyObject *casting_str_timedelta_cls = NULL;
PyObject *casting_str_pathlib_mod = NULL;
PyObject *casting_str_PurePath_cls = NULL;
PyObject *casting_str_enum_mod = NULL;
PyObject *casting_str_Enum_cls = NULL;

static PyObject *casting_str_dataclasses_mod = NULL;
static PyObject *casting_str_fields = NULL;
static PyObject *casting_str_dataclass_fields = NULL;
static PyObject *casting_str_name = NULL;
static PyObject *casting_str_nt_fields = NULL;
static PyObject *casting_str_value = NULL;
static PyObject *casting_utc_epoch = NULL;
static PyObject *casting_naive_epoch = NULL;

int
casting_cast_init(void)
{
    casting_str_decimal_mod = PyUnicode_InternFromString("decimal");
    casting_str_Decimal_cls = PyUnicode_InternFromString("Decimal");
    casting_str_uuid_mod = PyUnicode_InternFromString("uuid");
    casting_str_UUID_cls = PyUnicode_InternFromString("UUID");
    casting_str_datetime_mod = PyUnicode_InternFromString("datetime");
    casting_str_datetime_cls = PyUnicode_InternFromString("datetime");
    casting_str_date_cls = PyUnicode_InternFromString("date");
    casting_str_time_cls = PyUnicode_InternFromString("time");
    casting_str_timedelta_cls = PyUnicode_InternFromString("timedelta");
    casting_str_pathlib_mod = PyUnicode_InternFromString("pathlib");
    casting_str_PurePath_cls = PyUnicode_InternFromString("PurePath");
    casting_str_enum_mod = PyUnicode_InternFromString("enum");
    casting_str_Enum_cls = PyUnicode_InternFromString("Enum");
    casting_str_dataclasses_mod = PyUnicode_InternFromString("dataclasses");
    casting_str_fields = PyUnicode_InternFromString("fields");
    casting_str_dataclass_fields = PyUnicode_InternFromString("__dataclass_fields__");
    casting_str_name = PyUnicode_InternFromString("name");
    casting_str_nt_fields = PyUnicode_InternFromString("_fields");
    casting_str_value = PyUnicode_InternFromString("value");
    if (casting_str_decimal_mod == NULL || casting_str_Decimal_cls == NULL ||
        casting_str_uuid_mod == NULL || casting_str_UUID_cls == NULL ||
        casting_str_datetime_mod == NULL || casting_str_datetime_cls == NULL ||
        casting_str_date_cls == NULL || casting_str_time_cls == NULL ||
        casting_str_timedelta_cls == NULL || casting_str_pathlib_mod == NULL ||
        casting_str_PurePath_cls == NULL || casting_str_enum_mod == NULL ||
        casting_str_Enum_cls == NULL || casting_str_dataclasses_mod == NULL ||
        casting_str_fields == NULL || casting_str_dataclass_fields == NULL ||
        casting_str_name == NULL || casting_str_nt_fields == NULL ||
        casting_str_value == NULL) {
        Py_CLEAR(casting_str_decimal_mod);
        Py_CLEAR(casting_str_Decimal_cls);
        Py_CLEAR(casting_str_uuid_mod);
        Py_CLEAR(casting_str_UUID_cls);
        Py_CLEAR(casting_str_datetime_mod);
        Py_CLEAR(casting_str_datetime_cls);
        Py_CLEAR(casting_str_date_cls);
        Py_CLEAR(casting_str_time_cls);
        Py_CLEAR(casting_str_timedelta_cls);
        Py_CLEAR(casting_str_pathlib_mod);
        Py_CLEAR(casting_str_PurePath_cls);
        Py_CLEAR(casting_str_enum_mod);
        Py_CLEAR(casting_str_Enum_cls);
        Py_CLEAR(casting_str_dataclasses_mod);
        Py_CLEAR(casting_str_fields);
        Py_CLEAR(casting_str_dataclass_fields);
        Py_CLEAR(casting_str_name);
        Py_CLEAR(casting_str_nt_fields);
        Py_CLEAR(casting_str_value);
        return -1;
    }
    return 0;
}

static inline int
is_known_builtin_exact(PyObject *obj)
{
    return obj == Py_None ||
           casting_is_bool(obj) ||
           PyUnicode_CheckExact(obj) ||
           PyLong_CheckExact(obj) ||
           PyFloat_CheckExact(obj) ||
           PyComplex_CheckExact(obj) ||
           PyBytes_CheckExact(obj) ||
           PyByteArray_CheckExact(obj) ||
           PyList_CheckExact(obj) ||
           PyTuple_CheckExact(obj) ||
           PyDict_CheckExact(obj) ||
           PySet_CheckExact(obj) ||
           PyFrozenSet_CheckExact(obj);
}

int
casting_is_stdlib_instance(PyObject *obj, PyObject *mod_key, PyObject *cls_key)
{
    if (is_known_builtin_exact(obj)) {
        return 0;
    }
    PyObject *mod = PyImport_GetModule(mod_key);
    if (mod == NULL) {
        return PyErr_Occurred() ? -1 : 0;
    }
    PyObject *cls = PyObject_GetAttr(mod, cls_key);
    Py_DECREF(mod);
    if (cls == NULL) {
        if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
            PyErr_Clear();
            return 0;
        }
        return -1;
    }
    int is_inst = PyObject_IsInstance(obj, cls);
    Py_DECREF(cls);
    return is_inst;
}

int
casting_decimal_is_finite(PyObject *obj)
{
    PyObject *fin = PyObject_CallMethod(obj, "is_finite", NULL);
    if (fin == NULL) {
        return -1;
    }
    int res = PyObject_IsTrue(fin);
    Py_DECREF(fin);
    return res;
}

/*
 * Convert a Decimal instance to a finite Python float.
 * Returns a new float reference on success, or NULL with no exception set
 * if non-finite or overflowing to inf (exception set only on unexpected error).
 */
PyObject *
casting_decimal_to_finite_float(PyObject *obj)
{
    int fin = casting_decimal_is_finite(obj);
    if (fin <= 0) {
        return NULL;
    }
    PyObject *converted = PyNumber_Float(obj);
    if (converted == NULL) {
        if (PyErr_ExceptionMatches(PyExc_OverflowError)) {
            PyErr_Clear();
        }
        return NULL;
    }
    double d = PyFloat_AsDouble(converted);
    if (d == -1.0 && PyErr_Occurred()) {
        Py_DECREF(converted);
        return NULL;
    }
    if (!isfinite(d)) {
        Py_DECREF(converted);
        return NULL;
    }
    return converted;
}

static int
ensure_datetime_epochs(void)
{
    if (casting_utc_epoch != NULL && casting_naive_epoch != NULL) {
        return 0;
    }
    PyObject *mod = PyImport_GetModule(casting_str_datetime_mod);
    if (mod == NULL) {
        if (!PyErr_Occurred()) {
            mod = PyImport_Import(casting_str_datetime_mod);
        }
        if (mod == NULL) {
            return -1;
        }
    }
    PyObject *dt_cls = PyObject_GetAttr(mod, casting_str_datetime_cls);
    PyObject *tz_cls = PyObject_GetAttrString(mod, "timezone");
    Py_DECREF(mod);
    if (dt_cls == NULL || tz_cls == NULL) {
        Py_XDECREF(dt_cls);
        Py_XDECREF(tz_cls);
        return -1;
    }
    PyObject *utc = PyObject_GetAttrString(tz_cls, "utc");
    Py_DECREF(tz_cls);
    if (utc == NULL) {
        Py_DECREF(dt_cls);
        return -1;
    }
    PyObject *naive = PyObject_CallFunction(dt_cls, "iii", 1970, 1, 1);
    PyObject *aware = PyObject_CallFunction(dt_cls, "iiiiiiiO", 1970, 1, 1, 0, 0, 0, 0, utc);
    Py_DECREF(dt_cls);
    Py_DECREF(utc);
    if (naive == NULL || aware == NULL) {
        Py_XDECREF(naive);
        Py_XDECREF(aware);
        return -1;
    }
    casting_naive_epoch = naive;
    casting_utc_epoch = aware;
    return 0;
}

void
casting_err_set_local_time_exc(CastingError *err, const char *action, PyObject *obj)
{
    PyObject *etype = NULL;
    PyObject *eval = NULL;
    PyObject *etb = NULL;
    PyErr_Fetch(&etype, &eval, &etb);
    if (err != NULL) {
        PyErr_NormalizeException(&etype, &eval, &etb);
        PyObject *type_name = (etype != NULL) ? PyObject_GetAttrString(etype, "__name__") : NULL;
        if (type_name == NULL) {
            PyErr_Clear();
        }
        if (type_name != NULL && eval != NULL) {
            casting_err_set_msg(err, "%s %R (%S: %S)", action, obj, type_name, eval);
        } else if (eval != NULL) {
            casting_err_set_msg(err, "%s %R (%S)", action, obj, eval);
        } else {
            casting_err_set_msg(err, "%s %R", action, obj);
        }
        Py_XDECREF(type_name);
    }
    Py_XDECREF(etype);
    Py_XDECREF(eval);
    Py_XDECREF(etb);
}

/*
 * Convert a datetime instance to Unix epoch seconds (float).
 * Aware datetimes always use their tzinfo offset via UTC epoch subtraction.
 * Naive datetimes are treated as UTC by default, or as local time via
 * obj.timestamp() when TIMESTAMP_LOCAL_TIME is set.
 * Uses epoch subtraction for UTC/aware so pre-1970 timestamps work portably on Windows.
 */
PyObject *
casting_datetime_to_timestamp(PyObject *obj, CastingRules rules, CastingError *err)
{
    PyObject *utcoff = PyObject_CallMethod(obj, "utcoffset", NULL);
    if (utcoff == NULL) {
        return NULL;
    }
    int is_naive = (utcoff == Py_None);
    Py_DECREF(utcoff);

    if (is_naive && casting_rules_any(rules, CASTING_R_TIMESTAMP_LOCAL_TIME)) {
        PyObject *res = PyObject_CallMethod(obj, "timestamp", NULL);
        if (res == NULL &&
            (PyErr_ExceptionMatches(PyExc_OSError) ||
             PyErr_ExceptionMatches(PyExc_OverflowError) ||
             PyErr_ExceptionMatches(PyExc_ValueError))) {
            casting_err_set_local_time_exc(
                err, "Cannot convert naive datetime to local timestamp", obj);
        }
        return res;
    }

    if (ensure_datetime_epochs() < 0) {
        return NULL;
    }
    PyObject *epoch = is_naive ? casting_naive_epoch : casting_utc_epoch;

    PyObject *delta = PyNumber_Subtract(obj, epoch);
    if (delta == NULL) {
        return NULL;
    }
    PyObject *res = PyObject_CallMethod(delta, "total_seconds", NULL);
    Py_DECREF(delta);
    return res;
}

PyObject *
casting_call_kwargs(PyObject *cls, PyObject *kwargs)
{
    PyObject *empty_args = PyTuple_New(0);
    if (empty_args == NULL) {
        return NULL;
    }
    PyObject *instance = PyObject_Call(cls, empty_args, kwargs);
    Py_DECREF(empty_args);
    return instance;
}

/*
 * Returns an iterator for generic iterables (excluding str, bytes, bytearray,
 * dict, and Mapping). Returns NULL with no exception set if excluded or not
 * iterable; returns NULL with an exception set on unexpected Python errors.
 */
PyObject *
casting_get_generic_iter(PyObject *obj)
{
    if (PyUnicode_Check(obj) || PyBytes_Check(obj) ||
        PyByteArray_Check(obj) || PyDict_Check(obj)) {
        return NULL;
    }
    if (!PyList_Check(obj) && !PyTuple_Check(obj) && !PyAnySet_Check(obj)) {
        int is_mapping = PyObject_IsInstance(obj, CastingMappingABC);
        if (is_mapping < 0) {
            return NULL;
        }
        if (is_mapping) {
            return NULL;
        }
    }

    PyObject *iter = PyObject_GetIter(obj);
    if (iter == NULL && PyErr_ExceptionMatches(PyExc_TypeError)) {
        PyErr_Clear();
    }
    return iter;
}

static int
extract_dataclass_dict(PyObject *obj, CastingError *err, PyObject **out_dict)
{
    if (is_known_builtin_exact(obj) || PyType_Check(obj)) {
        return 0;
    }

    PyObject *dc_fields = PyObject_GetAttr((PyObject *)Py_TYPE(obj),
                                           casting_str_dataclass_fields);
    if (dc_fields == NULL) {
        if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
            PyErr_Clear();
            return 0;
        }
        return -1;
    }
    int is_dict = PyDict_Check(dc_fields);
    Py_DECREF(dc_fields);
    if (!is_dict) {
        return 0;
    }

    PyObject *mod = PyImport_GetModule(casting_str_dataclasses_mod);
    if (mod == NULL) {
        return PyErr_Occurred() ? -1 : 0;
    }
    PyObject *fields = PyObject_CallMethodObjArgs(mod, casting_str_fields, obj, NULL);
    Py_DECREF(mod);
    if (fields == NULL) {
        return -1;
    }
    if (!PyTuple_Check(fields)) {
        Py_DECREF(fields);
        return 0;
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        Py_DECREF(fields);
        return -1;
    }

    Py_ssize_t n = PyTuple_Size(fields);
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *f = PyTuple_GetItem(fields, i);
        if (f == NULL) {
            Py_DECREF(fields);
            Py_DECREF(out);
            return -1;
        }
        PyObject *name = PyObject_GetAttr(f, casting_str_name);
        if (name == NULL) {
            Py_DECREF(fields);
            Py_DECREF(out);
            return -1;
        }
        PyObject *val = PyObject_GetAttr(obj, name);
        if (val == NULL) {
            if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
                PyErr_Clear();
                casting_err_set_msg(err, "Missing field %R", name);
            }
            Py_DECREF(name);
            Py_DECREF(fields);
            Py_DECREF(out);
            return -1;
        }
        int rc = PyDict_SetItem(out, name, val);
        Py_DECREF(name);
        Py_DECREF(val);
        if (rc < 0) {
            Py_DECREF(fields);
            Py_DECREF(out);
            return -1;
        }
    }

    Py_DECREF(fields);
    *out_dict = out;
    return 1;
}

static int
extract_namedtuple_dict(PyObject *obj, PyObject **out_dict)
{
    if (!PyTuple_Check(obj) || PyTuple_CheckExact(obj)) {
        return 0;
    }

    PyObject *fields = PyObject_GetAttr((PyObject *)Py_TYPE(obj),
                                        casting_str_nt_fields);
    if (fields == NULL) {
        if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
            PyErr_Clear();
            return 0;
        }
        return -1;
    }

    Py_ssize_t n = PyTuple_Size(obj);
    if (!PyTuple_Check(fields) || PyTuple_Size(fields) != n) {
        Py_DECREF(fields);
        return 0;
    }

    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *fname = PyTuple_GetItem(fields, i);
        if (fname == NULL || !PyUnicode_Check(fname)) {
            Py_DECREF(fields);
            return fname == NULL ? -1 : 0;
        }
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        Py_DECREF(fields);
        return -1;
    }

    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *fname = PyTuple_GetItem(fields, i);
        PyObject *val = PyTuple_GetItem(obj, i);
        if (fname == NULL || val == NULL || PyDict_SetItem(out, fname, val) < 0) {
            Py_DECREF(fields);
            Py_DECREF(out);
            return -1;
        }
    }

    Py_DECREF(fields);
    *out_dict = out;
    return 1;
}

int
casting_extract_record_dict(PyObject *obj, CastingRules rules,
                          CastingError *err, PyObject **out_dict)
{
    *out_dict = NULL;
    if (casting_rules_any(rules, CASTING_R_DATACLASS_TO_DICT)) {
        int rc = extract_dataclass_dict(obj, err, out_dict);
        if (rc != 0) {
            return rc;
        }
    }
    if (casting_rules_any(rules, CASTING_R_NAMEDTUPLE_TO_DICT)) {
        int rc = extract_namedtuple_dict(obj, out_dict);
        if (rc != 0) {
            return rc;
        }
    }
    return 0;
}

PyObject *
casting_cast_spec(PyObject *obj, const CastingSpec *spec,
                    CastingRules rules, CastingError *err)
{
    if (Py_EnterRecursiveCall(" while casting obj")) {
        return NULL;
    }

    if (casting_rules_any(rules, CASTING_R_ENUM_TO_VALUE) &&
        spec->kind != SPEC_ANY &&
        spec->kind != SPEC_UNION &&
        spec->kind != SPEC_CONSTRAINED &&
        spec->kind != SPEC_INSTANCE) {
        int is_enum = casting_is_stdlib_instance(obj, casting_str_enum_mod, casting_str_Enum_cls);
        if (is_enum < 0) {
            Py_LeaveRecursiveCall();
            return NULL;
        }
        if (is_enum) {
            int exact = casting_validate_spec(obj, spec, CASTING_RULES_NONE);
            if (exact < 0) {
                Py_LeaveRecursiveCall();
                return NULL;
            }
            if (!exact) {
                PyObject *val = PyObject_GetAttr(obj, casting_str_value);
                if (val == NULL) {
                    Py_LeaveRecursiveCall();
                    return NULL;
                }
                CastingRules next_rules = casting_rules_andnot(rules, CASTING_R_ENUM_TO_VALUE);
                PyObject *res = casting_cast_spec(val, spec, next_rules, err);
                Py_DECREF(val);
                Py_LeaveRecursiveCall();
                return res;
            }
        }
    }

    PyObject *result = NULL;
    switch (spec->kind) {
        case SPEC_ANY:
            Py_INCREF(obj);
            result = obj;
            break;
        case SPEC_NONE:
            if (obj == Py_None) {
                Py_INCREF(Py_None);
                result = Py_None;
            } else if (casting_rules_any(rules, CASTING_R_EMPTY_STR_TO_NONE) &&
                       PyUnicode_Check(obj)) {
                Py_ssize_t len = PyUnicode_GetLength(obj);
                if (len < 0) {
                    result = NULL;
                } else if (len == 0) {
                    Py_INCREF(Py_None);
                    result = Py_None;
                } else {
                    casting_err_set_type(err, "None", obj);
                }
            } else {
                casting_err_set_type(err, "None", obj);
            }
            break;
        case SPEC_BOOL:
            result = casting_cast_bool(obj, rules, err);
            break;
        case SPEC_INT:
            result = casting_cast_int(obj, rules, err);
            break;
        case SPEC_FLOAT:
            result = casting_cast_float(obj, rules, err);
            break;
        case SPEC_STR:
            result = casting_cast_str(obj, rules, err);
            break;
        case SPEC_BYTES:
            result = casting_cast_bytes(obj, rules, err);
            break;
        case SPEC_BYTEARRAY:
            result = casting_cast_bytearray(obj, rules, err);
            break;
        case SPEC_COMPLEX:
            result = casting_cast_complex(obj, rules, err);
            break;
        case SPEC_LIST:
            result = casting_cast_list(obj, spec, rules, err);
            break;
        case SPEC_TUPLE_VAR:
            result = casting_cast_tuple_var(obj, spec, rules, err);
            break;
        case SPEC_TUPLE_FIXED:
            result = casting_cast_tuple_fixed(obj, spec, rules, err);
            break;
        case SPEC_SET:
            result = casting_cast_set_like(obj, spec->data.set.item, 0, rules, err);
            break;
        case SPEC_FROZENSET:
            result = casting_cast_set_like(obj, spec->data.frozenset.item, 1, rules, err);
            break;
        case SPEC_DICT:
            result = casting_cast_dict(obj, spec, rules, err);
            break;
        case SPEC_UNION:
            result = casting_cast_union(obj, spec, rules, err);
            break;
        case SPEC_DATACLASS:
            result = casting_cast_dataclass(obj, spec, rules, err);
            break;
        case SPEC_LITERAL:
            result = casting_cast_literal(obj, spec, err);
            break;
        case SPEC_ENUM:
            result = casting_cast_enum(obj, spec, rules, err);
            break;
        case SPEC_TYPEDDICT:
            result = casting_cast_typeddict(obj, spec, rules, err);
            break;
        case SPEC_NAMEDTUPLE:
            result = casting_cast_namedtuple(obj, spec, rules, err);
            break;
        case SPEC_DECIMAL:
            result = casting_cast_decimal(obj, spec, rules, err);
            break;
        case SPEC_UUID:
            result = casting_cast_uuid(obj, spec, rules, err);
            break;
        case SPEC_PATH:
            result = casting_cast_path(obj, spec, rules, err);
            break;
        case SPEC_DATETIME:
            result = casting_cast_datetime(obj, spec, rules, err);
            break;
        case SPEC_DATE:
            result = casting_cast_date(obj, spec, rules, err);
            break;
        case SPEC_TIME:
            result = casting_cast_time(obj, spec, rules, err);
            break;
        case SPEC_TIMEDELTA:
            result = casting_cast_timedelta(obj, spec, rules, err);
            break;
        case SPEC_CONSTRAINED: {
            PyObject *val = casting_cast_spec(obj, spec->data.constrained.inner, rules, err);
            if (val != NULL) {
                int ok = casting_check_constraints(val, spec, err);
                if (ok == 1) {
                    result = val;
                } else {
                    Py_DECREF(val);
                    result = NULL;
                }
            }
            break;
        }
        case SPEC_INSTANCE: {
            int is_inst = PyObject_IsInstance(obj, spec->data.instance.cls);
            if (is_inst > 0) {
                Py_INCREF(obj);
                result = obj;
            } else if (is_inst == 0) {
                casting_err_set_spec(err, spec, obj);
            }
            break;
        }
    }

    Py_LeaveRecursiveCall();
    return result;
}

PyObject *
casting_cast_with_default(PyObject *obj, const CastingSpec *spec,
                        CastingRules rules, PyObject *default_val)
{
    if (default_val != NULL && default_val != Py_None) {
        int ok = casting_validate_spec(default_val, spec, CASTING_RULES_NONE);
        if (ok < 0) {
            return NULL;
        }
        if (!ok) {
            PyObject *type_name = PyObject_GetAttrString(
                (PyObject *)Py_TYPE(default_val), "__name__");
            if (type_name != NULL) {
                PyErr_Format(
                    PyExc_TypeError,
                    "default must be None or match typ strictly, got %S",
                    type_name);
                Py_DECREF(type_name);
            } else {
                PyErr_Clear();
                PyErr_SetString(
                    PyExc_TypeError,
                    "default must be None or match typ strictly");
            }
            return NULL;
        }
    }

    if (default_val != NULL) {
        PyObject *result = casting_cast_spec(obj, spec, rules, NULL);
        if (result == NULL && !PyErr_Occurred()) {
            Py_INCREF(default_val);
            return default_val;
        }
        return result;
    }

    CastingError err;
    casting_err_init(&err);
    PyObject *result = casting_cast_spec(obj, spec, rules, &err);
    if (result == NULL) {
        if (!PyErr_Occurred()) {
            casting_err_raise(&err);
        }
        casting_err_clear(&err);
    }
    return result;
}

PyObject *
casting_py_cast(PyObject *self, PyObject *args, PyObject *kwargs)
{
    (void)self;
    static char *kwlist[] = {"obj", "typ", "rules", "default", NULL};
    PyObject *obj = NULL;
    PyObject *typ = NULL;
    PyObject *rules_obj = NULL;
    PyObject *default_val = NULL;

    if (!PyArg_ParseTupleAndKeywords(
            args, kwargs, "OO|O$O:cast", kwlist,
            &obj, &typ, &rules_obj, &default_val)) {
        return NULL;
    }

    CastingRules rules = CASTING_RULES_BASIC;
    if (rules_obj != NULL) {
        if (casting_parse_rules(rules_obj, &rules) < 0) {
            return NULL;
        }
    }

    CastingSpec *spec = casting_resolve_spec(typ);
    if (spec == NULL) {
        return NULL;
    }

    PyObject *result = casting_cast_with_default(obj, spec, rules, default_val);
    Py_DECREF(spec);
    return result;
}
