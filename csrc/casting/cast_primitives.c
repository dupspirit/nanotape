#include "cast_internal.h"

#include <math.h>

PyObject *
casting_cast_bool(PyObject *obj, CastingRules rules, CastingError *err)
{
    if (casting_is_bool(obj)) {
        Py_INCREF(obj);
        return obj;
    }
    if (casting_rules_any(rules, CASTING_R_INT_TO_BOOL) && PyLong_Check(obj)) {
        int overflow = 0;
        long v = PyLong_AsLongAndOverflow(obj, &overflow);
        if (v == -1 && PyErr_Occurred()) {
            return NULL;
        }
        if (!overflow && (v == 0 || v == 1)) {
            return PyBool_FromLong(v);
        }
    }
    if (casting_rules_any(rules, CASTING_R_STR_TO_BOOL) && PyUnicode_Check(obj)) {
        Py_ssize_t len = 0;
        const char *s = PyUnicode_AsUTF8AndSize(obj, &len);
        if (s == NULL) {
            if (!PyErr_ExceptionMatches(PyExc_UnicodeEncodeError)) {
                return NULL;
            }
            PyErr_Clear();
        } else {
            PyObject *stripped = NULL;
            while (len > 0 && (*s == ' ' || *s == '\t' || *s == '\n' ||
                               *s == '\r' || *s == '\v' || *s == '\f')) {
                s++;
                len--;
            }
            while (len > 0 && (s[len - 1] == ' ' || s[len - 1] == '\t' ||
                               s[len - 1] == '\n' || s[len - 1] == '\r' ||
                               s[len - 1] == '\v' || s[len - 1] == '\f')) {
                len--;
            }
            /* Fall back to str.strip() for non-ASCII / control Unicode whitespace. */
            if (len > 0 && (((unsigned char)s[0] >= 0x80 || (unsigned char)s[0] < 0x20) ||
                            ((unsigned char)s[len - 1] >= 0x80 || (unsigned char)s[len - 1] < 0x20))) {
                stripped = PyObject_CallMethod(obj, "strip", NULL);
                if (stripped == NULL) {
                    return NULL;
                }
                s = PyUnicode_AsUTF8AndSize(stripped, &len);
                if (s == NULL) {
                    Py_DECREF(stripped);
                    if (!PyErr_ExceptionMatches(PyExc_UnicodeEncodeError)) {
                        return NULL;
                    }
                    PyErr_Clear();
                }
            }
            if (s != NULL) {
                int matched = -1;
                if ((len == 1 && s[0] == '1') ||
                    (len == 4 &&
                     (s[0] == 't' || s[0] == 'T') &&
                     (s[1] == 'r' || s[1] == 'R') &&
                     (s[2] == 'u' || s[2] == 'U') &&
                     (s[3] == 'e' || s[3] == 'E'))) {
                    matched = 1;
                } else if ((len == 1 && s[0] == '0') ||
                           (len == 5 &&
                            (s[0] == 'f' || s[0] == 'F') &&
                            (s[1] == 'a' || s[1] == 'A') &&
                            (s[2] == 'l' || s[2] == 'L') &&
                            (s[3] == 's' || s[3] == 'S') &&
                            (s[4] == 'e' || s[4] == 'E'))) {
                    matched = 0;
                }
                Py_XDECREF(stripped);
                if (matched >= 0) {
                    return PyBool_FromLong(matched);
                }
            }
        }
    }
    if (casting_rules_any(rules, CASTING_R_ANY_TO_BOOL)) {
        int truth = PyObject_IsTrue(obj);
        if (truth < 0) {
            return NULL;
        }
        return PyBool_FromLong(truth);
    }
    casting_err_set_type(err, "bool", obj);
    return NULL;
}

PyObject *
casting_cast_int(PyObject *obj, CastingRules rules, CastingError *err)
{
    if (PyLong_Check(obj)) {
        if (!casting_is_bool(obj)) {
            Py_INCREF(obj);
            return obj;
        }
        if (casting_rules_any(rules, CASTING_R_BOOL_TO_INT)) {
            return PyLong_FromLong(obj == Py_True ? 1 : 0);
        }
        casting_err_set_type(err, "int", obj);
        return NULL;
    }
    if (PyFloat_Check(obj) &&
        casting_rules_any(rules, casting_rules_or(CASTING_R_FLOAT_TO_INT_EXACT,
                                              CASTING_R_FLOAT_TO_INT_TRUNC))) {
        double d = PyFloat_AsDouble(obj);
        if (d == -1.0 && PyErr_Occurred()) {
            return NULL;
        }
        if (isfinite(d) &&
            (casting_rules_any(rules, CASTING_R_FLOAT_TO_INT_TRUNC) || trunc(d) == d)) {
            return PyNumber_Long(obj);
        }
        casting_err_set_type(err, "int", obj);
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_STR_TO_INT) && PyUnicode_Check(obj)) {
        PyObject *parsed = PyNumber_Long(obj);
        if (parsed != NULL) {
            return parsed;
        }
        if (PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_type(err, "int", obj);
            return NULL;
        }
        return NULL;
    }
    if (casting_rules_any(rules, casting_rules_or(CASTING_R_DECIMAL_TO_INT_EXACT,
                                              CASTING_R_DECIMAL_TO_INT_TRUNC))) {
        int is_dec = casting_is_stdlib_instance(obj, casting_str_decimal_mod, casting_str_Decimal_cls);
        if (is_dec < 0) {
            return NULL;
        }
        if (is_dec) {
            int fin = casting_decimal_is_finite(obj);
            if (fin < 0) {
                return NULL;
            }
            if (!fin) {
                casting_err_set_type(err, "int", obj);
                return NULL;
            }
            PyObject *iv = PyNumber_Long(obj);
            if (iv == NULL) {
                return NULL;
            }
            if (casting_rules_any(rules, CASTING_R_DECIMAL_TO_INT_TRUNC)) {
                return iv;
            }
            int eq = PyObject_RichCompareBool(obj, iv, Py_EQ);
            if (eq == 1) {
                return iv;
            }
            Py_DECREF(iv);
            if (eq < 0) {
                return NULL;
            }
            casting_err_set_type(err, "int", obj);
            return NULL;
        }
    }
    casting_err_set_type(err, "int", obj);
    return NULL;
}

PyObject *
casting_cast_float(PyObject *obj, CastingRules rules, CastingError *err)
{
    if (PyFloat_Check(obj)) {
        Py_INCREF(obj);
        return obj;
    }
    if (casting_is_bool(obj)) {
        if (casting_rules_any(rules, CASTING_R_BOOL_TO_FLOAT)) {
            return PyFloat_FromDouble(obj == Py_True ? 1.0 : 0.0);
        }
        casting_err_set_type(err, "float", obj);
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_INT_TO_FLOAT) && PyLong_Check(obj)) {
        PyObject *converted = PyNumber_Float(obj);
        if (converted != NULL) {
            return converted;
        }
        if (PyErr_ExceptionMatches(PyExc_OverflowError)) {
            PyErr_Clear();
            casting_err_set_type(err, "float", obj);
            return NULL;
        }
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_STR_TO_FLOAT) && PyUnicode_Check(obj)) {
        PyObject *parsed = PyFloat_FromString(obj);
        if (parsed != NULL) {
            return parsed;
        }
        if (PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_type(err, "float", obj);
            return NULL;
        }
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_DECIMAL_TO_FLOAT)) {
        int is_dec = casting_is_stdlib_instance(obj, casting_str_decimal_mod, casting_str_Decimal_cls);
        if (is_dec < 0) {
            return NULL;
        }
        if (is_dec) {
            PyObject *converted = casting_decimal_to_finite_float(obj);
            if (converted != NULL) {
                return converted;
            }
            if (!PyErr_Occurred()) {
                casting_err_set_type(err, "float", obj);
            }
            return NULL;
        }
    }
    if (casting_rules_any(rules, CASTING_R_TIMEDELTA_TO_FLOAT)) {
        int is_td = casting_is_stdlib_instance(
            obj, casting_str_datetime_mod, casting_str_timedelta_cls);
        if (is_td < 0) {
            return NULL;
        }
        if (is_td) {
            return PyObject_CallMethod(obj, "total_seconds", NULL);
        }
    }
    if (casting_rules_any(rules, CASTING_R_DATETIME_TO_TIMESTAMP)) {
        int is_dt = casting_is_stdlib_instance(
            obj, casting_str_datetime_mod, casting_str_datetime_cls);
        if (is_dt < 0) {
            return NULL;
        }
        if (is_dt) {
            return casting_datetime_to_timestamp(obj, rules, err);
        }
    }
    casting_err_set_type(err, "float", obj);
    return NULL;
}

PyObject *
casting_cast_complex(PyObject *obj, CastingRules rules, CastingError *err)
{
    if (PyComplex_Check(obj)) {
        Py_INCREF(obj);
        return obj;
    }
    if (casting_is_bool(obj)) {
        if (casting_rules_any(rules, CASTING_R_BOOL_TO_COMPLEX)) {
            return PyComplex_FromDoubles(obj == Py_True ? 1.0 : 0.0, 0.0);
        }
        casting_err_set_type(err, "complex", obj);
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_STR_TO_COMPLEX) && PyUnicode_Check(obj)) {
        PyObject *parsed = PyObject_CallFunctionObjArgs(
            (PyObject *)&PyComplex_Type, obj, NULL
        );
        if (parsed != NULL) {
            return parsed;
        }
        if (PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_type(err, "complex", obj);
            return NULL;
        }
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_NUMERIC_TO_COMPLEX)) {
        if (PyFloat_Check(obj)) {
            double d = PyFloat_AsDouble(obj);
            if (d == -1.0 && PyErr_Occurred()) {
                return NULL;
            }
            return PyComplex_FromDoubles(d, 0.0);
        }
        if (PyLong_Check(obj)) {
            PyObject *converted = PyNumber_Float(obj);
            if (converted == NULL) {
                if (PyErr_ExceptionMatches(PyExc_OverflowError)) {
                    PyErr_Clear();
                    casting_err_set_type(err, "complex", obj);
                }
                return NULL;
            }
            double d = PyFloat_AsDouble(converted);
            Py_DECREF(converted);
            if (d == -1.0 && PyErr_Occurred()) {
                return NULL;
            }
            return PyComplex_FromDoubles(d, 0.0);
        }
        int is_dec = casting_is_stdlib_instance(obj, casting_str_decimal_mod, casting_str_Decimal_cls);
        if (is_dec < 0) {
            return NULL;
        }
        if (is_dec) {
            PyObject *converted = casting_decimal_to_finite_float(obj);
            if (converted == NULL) {
                if (!PyErr_Occurred()) {
                    casting_err_set_type(err, "complex", obj);
                }
                return NULL;
            }
            double d = PyFloat_AsDouble(converted);
            Py_DECREF(converted);
            if (d == -1.0 && PyErr_Occurred()) {
                return NULL;
            }
            return PyComplex_FromDoubles(d, 0.0);
        }
    }
    casting_err_set_type(err, "complex", obj);
    return NULL;
}

PyObject *
casting_cast_str(PyObject *obj, CastingRules rules, CastingError *err)
{
    if (PyUnicode_Check(obj)) {
        Py_INCREF(obj);
        return obj;
    }
    /* Specific beats fallback: decode bytes/bytearray as UTF-8 when BYTES_TO_STR is set. */
    if (casting_rules_any(rules, CASTING_R_BYTES_TO_STR)) {
        if (PyBytes_Check(obj)) {
            char *buf = NULL;
            Py_ssize_t len = 0;
            if (PyBytes_AsStringAndSize(obj, &buf, &len) < 0) {
                return NULL;
            }
            PyObject *decoded = PyUnicode_DecodeUTF8(buf, len, "strict");
            if (decoded != NULL) {
                return decoded;
            }
            if (PyErr_ExceptionMatches(PyExc_UnicodeDecodeError)) {
                PyErr_Clear();
                casting_err_set_type(err, "str", obj);
                return NULL;
            }
            return NULL;
        }
        if (PyByteArray_Check(obj)) {
            const char *buf = PyByteArray_AsString(obj);
            Py_ssize_t len = PyByteArray_Size(obj);
            PyObject *decoded = PyUnicode_DecodeUTF8(buf, len, "strict");
            if (decoded != NULL) {
                return decoded;
            }
            if (PyErr_ExceptionMatches(PyExc_UnicodeDecodeError)) {
                PyErr_Clear();
                casting_err_set_type(err, "str", obj);
                return NULL;
            }
            return NULL;
        }
    }
    if (casting_is_bool(obj)) {
        if (casting_rules_any(rules, casting_rules_or(CASTING_R_BOOL_TO_STR, CASTING_R_ANY_TO_STR))) {
            return PyObject_Str(obj);
        }
        casting_err_set_type(err, "str", obj);
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_NUMERIC_TO_STR)) {
        if (PyLong_Check(obj) || PyFloat_Check(obj) || PyComplex_Check(obj)) {
            return PyObject_Str(obj);
        }
        int is_dec = casting_is_stdlib_instance(obj, casting_str_decimal_mod, casting_str_Decimal_cls);
        if (is_dec < 0) {
            return NULL;
        }
        if (is_dec) {
            return PyObject_Str(obj);
        }
    }
    if (casting_rules_any(rules, CASTING_R_UUID_TO_STR)) {
        int is_uuid = casting_is_stdlib_instance(obj, casting_str_uuid_mod, casting_str_UUID_cls);
        if (is_uuid < 0) {
            return NULL;
        }
        if (is_uuid) {
            return PyObject_Str(obj);
        }
    }
    if (casting_rules_any(rules, CASTING_R_PATH_TO_STR)) {
        int is_path = casting_is_stdlib_instance(obj, casting_str_pathlib_mod, casting_str_PurePath_cls);
        if (is_path < 0) {
            return NULL;
        }
        if (is_path) {
            return PyObject_Str(obj);
        }
    }
    if (casting_rules_any(rules, casting_rules_or(CASTING_R_DATETIME_TO_STR, CASTING_R_DATE_TO_STR))) {
        int is_dt = casting_is_stdlib_instance(
            obj, casting_str_datetime_mod, casting_str_datetime_cls);
        if (is_dt < 0) {
            return NULL;
        }
        if (is_dt) {
            if (casting_rules_any(rules, CASTING_R_DATETIME_TO_STR)) {
                return PyObject_CallMethod(obj, "isoformat", NULL);
            }
        } else if (casting_rules_any(rules, CASTING_R_DATE_TO_STR)) {
            int is_date = casting_is_stdlib_instance(
                obj, casting_str_datetime_mod, casting_str_date_cls);
            if (is_date < 0) {
                return NULL;
            }
            if (is_date) {
                return PyObject_CallMethod(obj, "isoformat", NULL);
            }
        }
    }
    if (casting_rules_any(rules, CASTING_R_TIME_TO_STR)) {
        int is_time = casting_is_stdlib_instance(
            obj, casting_str_datetime_mod, casting_str_time_cls);
        if (is_time < 0) {
            return NULL;
        }
        if (is_time) {
            return PyObject_CallMethod(obj, "isoformat", NULL);
        }
    }
    if (casting_rules_any(rules, CASTING_R_ANY_TO_STR)) {
        return PyObject_Str(obj);
    }
    casting_err_set_type(err, "str", obj);
    return NULL;
}

PyObject *
casting_cast_bytes(PyObject *obj, CastingRules rules, CastingError *err)
{
    if (PyBytes_Check(obj)) {
        Py_INCREF(obj);
        return obj;
    }
    if (casting_rules_any(rules, CASTING_R_BYTEARRAY_TO_BYTES) && PyByteArray_Check(obj)) {
        const char *buf = PyByteArray_AsString(obj);
        Py_ssize_t len = PyByteArray_Size(obj);
        return PyBytes_FromStringAndSize(buf, len);
    }
    if (casting_rules_any(rules, CASTING_R_MEMORYVIEW_TO_BYTES) && PyMemoryView_Check(obj)) {
        PyObject *res = PyObject_CallFunctionObjArgs((PyObject *)&PyBytes_Type, obj, NULL);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_type(err, "bytes", obj);
        }
        return res;
    }
    if (casting_rules_any(rules, CASTING_R_STR_TO_BYTES) && PyUnicode_Check(obj)) {
        PyObject *encoded = PyUnicode_AsUTF8String(obj);
        if (encoded != NULL) {
            return encoded;
        }
        if (PyErr_ExceptionMatches(PyExc_UnicodeEncodeError)) {
            PyErr_Clear();
            casting_err_set_type(err, "bytes", obj);
            return NULL;
        }
        return NULL;
    }
    if (casting_rules_any(rules, CASTING_R_UUID_TO_BYTES)) {
        int is_uuid = casting_is_stdlib_instance(obj, casting_str_uuid_mod, casting_str_UUID_cls);
        if (is_uuid < 0) {
            return NULL;
        }
        if (is_uuid) {
            return PyObject_GetAttrString(obj, "bytes");
        }
    }
    casting_err_set_type(err, "bytes", obj);
    return NULL;
}

PyObject *
casting_cast_bytearray(PyObject *obj, CastingRules rules, CastingError *err)
{
    if (PyByteArray_Check(obj)) {
        Py_INCREF(obj);
        return obj;
    }
    if (casting_rules_any(rules, CASTING_R_BYTES_TO_BYTEARRAY) && PyBytes_Check(obj)) {
        char *buf = NULL;
        Py_ssize_t len = 0;
        if (PyBytes_AsStringAndSize(obj, &buf, &len) < 0) {
            return NULL;
        }
        return PyByteArray_FromStringAndSize(buf, len);
    }
    if (casting_rules_any(rules, CASTING_R_MEMORYVIEW_TO_BYTEARRAY) && PyMemoryView_Check(obj)) {
        PyObject *res = PyObject_CallFunctionObjArgs(
            (PyObject *)&PyByteArray_Type, obj, NULL);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_type(err, "bytearray", obj);
        }
        return res;
    }
    if (casting_rules_any(rules, CASTING_R_STR_TO_BYTEARRAY) && PyUnicode_Check(obj)) {
        PyObject *encoded = PyUnicode_AsUTF8String(obj);
        if (encoded == NULL) {
            if (PyErr_ExceptionMatches(PyExc_UnicodeEncodeError)) {
                PyErr_Clear();
                casting_err_set_type(err, "bytearray", obj);
            }
            return NULL;
        }
        char *buf = NULL;
        Py_ssize_t len = 0;
        if (PyBytes_AsStringAndSize(encoded, &buf, &len) < 0) {
            Py_DECREF(encoded);
            return NULL;
        }
        PyObject *res = PyByteArray_FromStringAndSize(buf, len);
        Py_DECREF(encoded);
        return res;
    }
    casting_err_set_type(err, "bytearray", obj);
    return NULL;
}
