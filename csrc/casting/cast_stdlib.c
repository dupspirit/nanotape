#include "cast_internal.h"

#include <math.h>
#include <string.h>

static PyObject *
call_single_kwarg(PyObject *cls, const char *kw_name, PyObject *arg)
{
    PyObject *kwargs = PyDict_New();
    if (kwargs == NULL) {
        return NULL;
    }
    if (PyDict_SetItemString(kwargs, kw_name, arg) < 0) {
        Py_DECREF(kwargs);
        return NULL;
    }
    PyObject *res = casting_call_kwargs(cls, kwargs);
    Py_DECREF(kwargs);
    return res;
}

PyObject *
casting_cast_decimal(PyObject *obj, const CastingSpec *spec,
             CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.stdlib.cls;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_BOOL_TO_DECIMAL) && casting_is_bool(obj)) {
        PyObject *iv = PyLong_FromLong(obj == Py_True ? 1 : 0);
        if (iv == NULL) {
            return NULL;
        }
        PyObject *res = PyObject_CallFunctionObjArgs(cls, iv, NULL);
        Py_DECREF(iv);
        return res;
    }

    if (casting_rules_any(rules, CASTING_R_INT_TO_DECIMAL) &&
        PyLong_Check(obj) && !casting_is_bool(obj)) {
        return PyObject_CallFunctionObjArgs(cls, obj, NULL);
    }

    if (casting_rules_any(rules, CASTING_R_FLOAT_TO_DECIMAL) && PyFloat_Check(obj)) {
        double d = PyFloat_AsDouble(obj);
        if (d == -1.0 && PyErr_Occurred()) {
            return NULL;
        }
        if (!isfinite(d)) {
            casting_err_set_spec(err, spec, obj);
            return NULL;
        }
        PyObject *s = PyObject_Str(obj);
        if (s == NULL) {
            return NULL;
        }
        PyObject *res = PyObject_CallFunctionObjArgs(cls, s, NULL);
        Py_DECREF(s);
        if (res == NULL &&
            (PyErr_ExceptionMatches(PyExc_ArithmeticError) ||
             PyErr_ExceptionMatches(PyExc_ValueError))) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    if (casting_rules_any(rules, CASTING_R_STR_TO_DECIMAL) && PyUnicode_Check(obj)) {
        PyObject *stripped = PyObject_CallMethod(obj, "strip", NULL);
        if (stripped == NULL) {
            return NULL;
        }
        PyObject *res = PyObject_CallFunctionObjArgs(cls, stripped, NULL);
        Py_DECREF(stripped);
        if (res == NULL &&
            (PyErr_ExceptionMatches(PyExc_ArithmeticError) ||
             PyErr_ExceptionMatches(PyExc_ValueError))) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_uuid(PyObject *obj, const CastingSpec *spec,
          CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.stdlib.cls;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_STR_TO_UUID) && PyUnicode_Check(obj)) {
        PyObject *stripped = PyObject_CallMethod(obj, "strip", NULL);
        if (stripped == NULL) {
            return NULL;
        }
        PyObject *res = PyObject_CallFunctionObjArgs(cls, stripped, NULL);
        Py_DECREF(stripped);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    if (casting_rules_any(rules, CASTING_R_BYTES_TO_UUID) &&
        (PyBytes_Check(obj) || PyByteArray_Check(obj))) {
        PyObject *b = PyBytes_Check(obj) ? (Py_INCREF(obj), obj)
                                           : PyBytes_FromObject(obj);
        if (b == NULL) {
            return NULL;
        }
        if (PyBytes_Size(b) != 16) {
            Py_DECREF(b);
            casting_err_set_spec(err, spec, obj);
            return NULL;
        }
        PyObject *res = call_single_kwarg(cls, "bytes", b);
        Py_DECREF(b);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    if (casting_rules_any(rules, CASTING_R_INT_TO_UUID) &&
        PyLong_Check(obj) && !casting_is_bool(obj)) {
        PyObject *res = call_single_kwarg(cls, "int", obj);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_path(PyObject *obj, const CastingSpec *spec,
          CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.stdlib.cls;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_STR_TO_PATH) && PyUnicode_Check(obj)) {
        PyObject *res = PyObject_CallFunctionObjArgs(cls, obj, NULL);
        if (res == NULL &&
            (PyErr_ExceptionMatches(PyExc_ValueError) ||
             PyErr_ExceptionMatches(PyExc_TypeError))) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    if (casting_rules_any(rules, CASTING_R_BYTES_TO_PATH) &&
        (PyBytes_Check(obj) || PyByteArray_Check(obj))) {
        PyObject *decoded = NULL;
        if (PyBytes_Check(obj)) {
            char *buf = NULL;
            Py_ssize_t len = 0;
            if (PyBytes_AsStringAndSize(obj, &buf, &len) < 0) {
                return NULL;
            }
            decoded = PyUnicode_DecodeUTF8(buf, len, "strict");
        } else {
            const char *buf = PyByteArray_AsString(obj);
            Py_ssize_t len = PyByteArray_Size(obj);
            decoded = PyUnicode_DecodeUTF8(buf, len, "strict");
        }
        if (decoded == NULL) {
            if (PyErr_ExceptionMatches(PyExc_UnicodeDecodeError)) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
                return NULL;
            }
            return NULL;
        }
        PyObject *res = PyObject_CallFunctionObjArgs(cls, decoded, NULL);
        Py_DECREF(decoded);
        if (res == NULL &&
            (PyErr_ExceptionMatches(PyExc_ValueError) ||
             PyErr_ExceptionMatches(PyExc_TypeError))) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_datetime(PyObject *obj, const CastingSpec *spec,
              CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.stdlib.cls;
    PyObject *date_cls = spec->data.stdlib.aux1;
    PyObject *aux2 = spec->data.stdlib.aux2;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_STR_TO_DATETIME) && PyUnicode_Check(obj)) {
        PyObject *stripped = PyObject_CallMethod(obj, "strip", NULL);
        if (stripped == NULL) {
            return NULL;
        }
        PyObject *res = PyObject_CallMethod(cls, "fromisoformat", "O", stripped);
        Py_DECREF(stripped);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    if (casting_rules_any(rules, CASTING_R_DATE_TO_DATETIME)) {
        int is_date = PyObject_IsInstance(obj, date_cls);
        if (is_date < 0) {
            return NULL;
        }
        if (is_date) {
            int is_dt = casting_is_stdlib_instance(
                obj, casting_str_datetime_mod, casting_str_datetime_cls);
            if (is_dt < 0) {
                return NULL;
            }
            if (!is_dt) {
                PyObject *year = PyObject_GetAttrString(obj, "year");
                PyObject *month = PyObject_GetAttrString(obj, "month");
                PyObject *day = PyObject_GetAttrString(obj, "day");
                if (year == NULL || month == NULL || day == NULL) {
                    Py_XDECREF(year);
                    Py_XDECREF(month);
                    Py_XDECREF(day);
                    return NULL;
                }
                PyObject *res = PyObject_CallFunctionObjArgs(cls, year, month, day, NULL);
                Py_DECREF(year);
                Py_DECREF(month);
                Py_DECREF(day);
                return res;
            }
        }
    }

    if (casting_rules_any(rules, CASTING_R_TIMESTAMP_TO_DATETIME) &&
        ((PyLong_Check(obj) && !casting_is_bool(obj)) || PyFloat_Check(obj))) {
        if (PyFloat_Check(obj)) {
            double d = PyFloat_AsDouble(obj);
            if (d == -1.0 && PyErr_Occurred()) {
                return NULL;
            }
            if (!isfinite(d)) {
                casting_err_set_spec(err, spec, obj);
                return NULL;
            }
        }
        /* Use UTC epoch + timedelta instead of datetime.fromtimestamp so negative
           timestamps work portably on Windows (CRT rejects pre-1970 values). */
        PyObject *epoch = PyTuple_GetItem(aux2, 0);
        PyObject *timedelta_cls = PyTuple_GetItem(aux2, 1);
        PyObject *td = call_single_kwarg(timedelta_cls, "seconds", obj);
        if (td == NULL) {
            if (PyErr_ExceptionMatches(PyExc_OverflowError) ||
                PyErr_ExceptionMatches(PyExc_ValueError)) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
            }
            return NULL;
        }
        PyObject *res = PyNumber_Add(epoch, td);
        Py_DECREF(td);
        if (res == NULL) {
            if (PyErr_ExceptionMatches(PyExc_OverflowError) ||
                PyErr_ExceptionMatches(PyExc_ValueError)) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
            }
            return NULL;
        }
        if (casting_rules_any(rules, CASTING_R_TIMESTAMP_LOCAL_TIME)) {
            PyObject *local_res = PyObject_CallMethod(res, "astimezone", NULL);
            Py_DECREF(res);
            if (local_res == NULL) {
                if (PyErr_ExceptionMatches(PyExc_OSError) ||
                    PyErr_ExceptionMatches(PyExc_OverflowError) ||
                    PyErr_ExceptionMatches(PyExc_ValueError)) {
                    casting_err_set_local_time_exc(
                        err, "Cannot convert timestamp to local time", obj);
                }
                return NULL;
            }
            res = local_res;
        }
        int ok = PyObject_IsInstance(res, cls);
        if (ok < 0) {
            Py_DECREF(res);
            return NULL;
        }
        if (ok) {
            return res;
        }
        PyObject *year = PyObject_GetAttrString(res, "year");
        PyObject *month = PyObject_GetAttrString(res, "month");
        PyObject *day = PyObject_GetAttrString(res, "day");
        PyObject *hour = PyObject_GetAttrString(res, "hour");
        PyObject *minute = PyObject_GetAttrString(res, "minute");
        PyObject *second = PyObject_GetAttrString(res, "second");
        PyObject *microsecond = PyObject_GetAttrString(res, "microsecond");
        PyObject *tzinfo = PyObject_GetAttrString(res, "tzinfo");
        PyObject *fold = PyObject_GetAttrString(res, "fold");
        Py_DECREF(res);
        if (year == NULL || month == NULL || day == NULL || hour == NULL ||
            minute == NULL || second == NULL || microsecond == NULL ||
            tzinfo == NULL || fold == NULL) {
            Py_XDECREF(year);
            Py_XDECREF(month);
            Py_XDECREF(day);
            Py_XDECREF(hour);
            Py_XDECREF(minute);
            Py_XDECREF(second);
            Py_XDECREF(microsecond);
            Py_XDECREF(tzinfo);
            Py_XDECREF(fold);
            return NULL;
        }
        PyObject *sub = PyObject_CallFunctionObjArgs(
            cls, year, month, day, hour, minute, second, microsecond, tzinfo, NULL);
        Py_DECREF(year);
        Py_DECREF(month);
        Py_DECREF(day);
        Py_DECREF(hour);
        Py_DECREF(minute);
        Py_DECREF(second);
        Py_DECREF(microsecond);
        Py_DECREF(tzinfo);
        if (sub == NULL) {
            Py_DECREF(fold);
            return NULL;
        }
        int has_fold = PyObject_IsTrue(fold);
        if (has_fold < 0) {
            Py_DECREF(fold);
            Py_DECREF(sub);
            return NULL;
        }
        if (has_fold) {
            PyObject *replace_meth = PyObject_GetAttrString(sub, "replace");
            Py_DECREF(sub);
            if (replace_meth == NULL) {
                Py_DECREF(fold);
                return NULL;
            }
            sub = call_single_kwarg(replace_meth, "fold", fold);
            Py_DECREF(replace_meth);
        }
        Py_DECREF(fold);
        return sub;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_date(PyObject *obj, const CastingSpec *spec,
          CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.stdlib.cls;
    PyObject *datetime_cls = spec->data.stdlib.aux1;

    int is_dt = PyObject_IsInstance(obj, datetime_cls);
    if (is_dt < 0) {
        return NULL;
    }
    if (is_dt) {
        if (casting_rules_any(rules, CASTING_R_DATETIME_TO_DATE)) {
            PyObject *res = PyObject_CallMethod(obj, "date", NULL);
            if (res == NULL) {
                return NULL;
            }
            int ok = PyObject_IsInstance(res, cls);
            if (ok < 0) {
                Py_DECREF(res);
                return NULL;
            }
            if (ok) {
                return res;
            }
            PyObject *year = PyObject_GetAttrString(res, "year");
            PyObject *month = PyObject_GetAttrString(res, "month");
            PyObject *day = PyObject_GetAttrString(res, "day");
            Py_DECREF(res);
            if (year == NULL || month == NULL || day == NULL) {
                Py_XDECREF(year);
                Py_XDECREF(month);
                Py_XDECREF(day);
                return NULL;
            }
            PyObject *sub = PyObject_CallFunctionObjArgs(cls, year, month, day, NULL);
            Py_DECREF(year);
            Py_DECREF(month);
            Py_DECREF(day);
            return sub;
        }
        casting_err_set_spec(err, spec, obj);
        return NULL;
    }

    int is_date = PyObject_IsInstance(obj, cls);
    if (is_date < 0) {
        return NULL;
    }
    if (is_date) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_STR_TO_DATE) && PyUnicode_Check(obj)) {
        PyObject *stripped = PyObject_CallMethod(obj, "strip", NULL);
        if (stripped == NULL) {
            return NULL;
        }
        PyObject *res = PyObject_CallMethod(cls, "fromisoformat", "O", stripped);
        Py_DECREF(stripped);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_time(PyObject *obj, const CastingSpec *spec,
          CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.stdlib.cls;
    PyObject *datetime_cls = spec->data.stdlib.aux1;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_DATETIME_TO_TIME)) {
        int is_dt = PyObject_IsInstance(obj, datetime_cls);
        if (is_dt < 0) {
            return NULL;
        }
        if (is_dt) {
            PyObject *res = PyObject_CallMethod(obj, "time", NULL);
            if (res == NULL) {
                return NULL;
            }
            int ok = PyObject_IsInstance(res, cls);
            if (ok < 0) {
                Py_DECREF(res);
                return NULL;
            }
            if (ok) {
                return res;
            }
            PyObject *hour = PyObject_GetAttrString(res, "hour");
            PyObject *minute = PyObject_GetAttrString(res, "minute");
            PyObject *second = PyObject_GetAttrString(res, "second");
            PyObject *microsecond = PyObject_GetAttrString(res, "microsecond");
            PyObject *fold = PyObject_GetAttrString(res, "fold");
            Py_DECREF(res);
            if (hour == NULL || minute == NULL || second == NULL ||
                microsecond == NULL || fold == NULL) {
                Py_XDECREF(hour);
                Py_XDECREF(minute);
                Py_XDECREF(second);
                Py_XDECREF(microsecond);
                Py_XDECREF(fold);
                return NULL;
            }
            PyObject *args = PyTuple_Pack(4, hour, minute, second, microsecond);
            Py_DECREF(hour);
            Py_DECREF(minute);
            Py_DECREF(second);
            Py_DECREF(microsecond);
            if (args == NULL) {
                Py_DECREF(fold);
                return NULL;
            }
            PyObject *kwargs = PyDict_New();
            if (kwargs == NULL) {
                Py_DECREF(args);
                Py_DECREF(fold);
                return NULL;
            }
            if (PyDict_SetItemString(kwargs, "fold", fold) < 0) {
                Py_DECREF(args);
                Py_DECREF(kwargs);
                Py_DECREF(fold);
                return NULL;
            }
            Py_DECREF(fold);
            PyObject *sub = PyObject_Call(cls, args, kwargs);
            Py_DECREF(args);
            Py_DECREF(kwargs);
            return sub;
        }
    }

    if (casting_rules_any(rules, CASTING_R_STR_TO_TIME) && PyUnicode_Check(obj)) {
        PyObject *stripped = PyObject_CallMethod(obj, "strip", NULL);
        if (stripped == NULL) {
            return NULL;
        }
        PyObject *res = PyObject_CallMethod(cls, "fromisoformat", "O", stripped);
        Py_DECREF(stripped);
        if (res == NULL && PyErr_ExceptionMatches(PyExc_ValueError)) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

static int
set_kwarg_double(PyObject *kwargs, const char *name, double val)
{
    PyObject *obj = PyFloat_FromDouble(val);
    if (obj == NULL) {
        return -1;
    }
    int rc = PyDict_SetItemString(kwargs, name, obj);
    Py_DECREF(obj);
    return rc;
}

/*
 * Parse an ISO-8601 duration (e.g. "P2DT3H4M5.5S", "-PT10S", "P1W") into
 * timedelta kwargs. Calendar units (Y/M before T) are rejected.
 * Returns 1 on valid duration, 0 on invalid format, -1 on unexpected error.
 */
static int
parse_iso8601_duration(const char *s, Py_ssize_t len,
                       double *out_weeks, double *out_days,
                       double *out_hours, double *out_minutes,
                       double *out_seconds)
{
    const char *p = s;
    const char *end = s + len;
    double sign = 1.0;

    if (p < end && (*p == '+' || *p == '-')) {
        if (*p == '-') {
            sign = -1.0;
        }
        p++;
    }
    if (p >= end || (*p != 'P' && *p != 'p')) {
        return 0;
    }
    p++;

    double weeks = 0.0, days = 0.0, hours = 0.0, minutes = 0.0, seconds = 0.0;
    int in_time = 0;
    int last_order = 0;
    int has_component = 0;

    while (p < end) {
        if (*p == 'T' || *p == 't') {
            if (in_time) {
                return 0;
            }
            in_time = 1;
            p++;
            if (p >= end) {
                return 0;
            }
            continue;
        }
        if (*p < '0' || *p > '9') {
            return 0;
        }
        double val = 0.0;
        while (p < end && *p >= '0' && *p <= '9') {
            val = val * 10.0 + (double)(*p - '0');
            p++;
        }
        if (p < end && (*p == '.' || *p == ',')) {
            p++;
            if (p >= end || *p < '0' || *p > '9') {
                return 0;
            }
            double scale = 0.1;
            while (p < end && *p >= '0' && *p <= '9') {
                val += (double)(*p - '0') * scale;
                scale *= 0.1;
                p++;
            }
        }
        if (!isfinite(val) || p >= end) {
            return 0;
        }

        char unit = *p++;
        int order = 0;
        if (!in_time) {
            if (unit == 'W' || unit == 'w') {
                order = 1;
                weeks = sign * val;
            } else if (unit == 'D' || unit == 'd') {
                order = 2;
                days = sign * val;
            } else {
                return 0;
            }
        } else {
            if (unit == 'H' || unit == 'h') {
                order = 3;
                hours = sign * val;
            } else if (unit == 'M' || unit == 'm') {
                order = 4;
                minutes = sign * val;
            } else if (unit == 'S' || unit == 's') {
                order = 5;
                seconds = sign * val;
            } else {
                return 0;
            }
        }
        if (order <= last_order) {
            return 0;
        }
        last_order = order;
        has_component = 1;
    }

    if (!has_component) {
        return 0;
    }
    *out_weeks = weeks;
    *out_days = days;
    *out_hours = hours;
    *out_minutes = minutes;
    *out_seconds = seconds;
    return 1;
}

PyObject *
casting_cast_timedelta(PyObject *obj, const CastingSpec *spec,
               CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.stdlib.cls;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_STR_TO_TIMEDELTA) && PyUnicode_Check(obj)) {
        PyObject *stripped = PyObject_CallMethod(obj, "strip", NULL);
        if (stripped == NULL) {
            return NULL;
        }
        Py_ssize_t len = 0;
        const char *s = PyUnicode_AsUTF8AndSize(stripped, &len);
        if (s == NULL) {
            Py_DECREF(stripped);
            if (PyErr_ExceptionMatches(PyExc_UnicodeEncodeError)) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
            }
            return NULL;
        }
        if (len == 0) {
            Py_DECREF(stripped);
            casting_err_set_spec(err, spec, obj);
            return NULL;
        }

        const char *first = (s[0] == '+' || s[0] == '-') ? (s + 1) : s;
        if (first < s + len && (*first == 'P' || *first == 'p')) {
            double weeks = 0.0, days = 0.0, hours = 0.0, minutes = 0.0, seconds = 0.0;
            int ok = parse_iso8601_duration(
                s, len, &weeks, &days, &hours, &minutes, &seconds);
            Py_DECREF(stripped);
            if (!ok) {
                casting_err_set_spec(err, spec, obj);
                return NULL;
            }
            PyObject *kwargs = PyDict_New();
            if (kwargs == NULL) {
                return NULL;
            }
            if (set_kwarg_double(kwargs, "weeks", weeks) < 0 ||
                set_kwarg_double(kwargs, "days", days) < 0 ||
                set_kwarg_double(kwargs, "hours", hours) < 0 ||
                set_kwarg_double(kwargs, "minutes", minutes) < 0 ||
                set_kwarg_double(kwargs, "seconds", seconds) < 0) {
                Py_DECREF(kwargs);
                return NULL;
            }
            PyObject *res = casting_call_kwargs(cls, kwargs);
            Py_DECREF(kwargs);
            if (res == NULL &&
                (PyErr_ExceptionMatches(PyExc_OverflowError) ||
                 PyErr_ExceptionMatches(PyExc_ValueError))) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
            }
            return res;
        }

        PyObject *num = PyFloat_FromString(stripped);
        Py_DECREF(stripped);
        if (num == NULL) {
            if (PyErr_ExceptionMatches(PyExc_ValueError)) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
            }
            return NULL;
        }
        double d = PyFloat_AsDouble(num);
        if (d == -1.0 && PyErr_Occurred()) {
            Py_DECREF(num);
            return NULL;
        }
        if (!isfinite(d)) {
            Py_DECREF(num);
            casting_err_set_spec(err, spec, obj);
            return NULL;
        }
        PyObject *res = call_single_kwarg(cls, "seconds", num);
        Py_DECREF(num);
        if (res == NULL &&
            (PyErr_ExceptionMatches(PyExc_OverflowError) ||
             PyErr_ExceptionMatches(PyExc_ValueError))) {
            PyErr_Clear();
            casting_err_set_spec(err, spec, obj);
        }
        return res;
    }

    if (casting_rules_any(rules, CASTING_R_NUMERIC_TO_TIMEDELTA)) {
        if ((PyLong_Check(obj) && !casting_is_bool(obj)) || PyFloat_Check(obj)) {
            if (PyFloat_Check(obj)) {
                double d = PyFloat_AsDouble(obj);
                if (d == -1.0 && PyErr_Occurred()) {
                    return NULL;
                }
                if (!isfinite(d)) {
                    casting_err_set_spec(err, spec, obj);
                    return NULL;
                }
            }
            PyObject *res = call_single_kwarg(cls, "seconds", obj);
            if (res == NULL &&
                (PyErr_ExceptionMatches(PyExc_OverflowError) ||
                 PyErr_ExceptionMatches(PyExc_ValueError))) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
            }
            return res;
        }
        int is_dec = casting_is_stdlib_instance(obj, casting_str_decimal_mod, casting_str_Decimal_cls);
        if (is_dec < 0) {
            return NULL;
        }
        if (is_dec) {
            PyObject *converted = casting_decimal_to_finite_float(obj);
            if (converted == NULL) {
                if (!PyErr_Occurred()) {
                    casting_err_set_spec(err, spec, obj);
                }
                return NULL;
            }
            PyObject *res = call_single_kwarg(cls, "seconds", converted);
            Py_DECREF(converted);
            if (res == NULL &&
                (PyErr_ExceptionMatches(PyExc_OverflowError) ||
                 PyErr_ExceptionMatches(PyExc_ValueError))) {
                PyErr_Clear();
                casting_err_set_spec(err, spec, obj);
            }
            return res;
        }
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}
