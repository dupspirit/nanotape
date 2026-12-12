#include "constraints.h"

static int
check_bound(PyObject *val, PyObject *bound, int op, const char *op_str, CastingError *err)
{
    int cmp = PyObject_RichCompareBool(val, bound, op);
    if (cmp < 0) {
        if (PyErr_ExceptionMatches(PyExc_TypeError)) {
            PyErr_Clear();
            casting_err_set_msg(err, "Value %R is not comparable with %s %R", val, op_str, bound);
            return 0;
        }
        if (PyErr_ExceptionMatches(PyExc_ArithmeticError)) {
            /* e.g. decimal.InvalidOperation when ordering Decimal('NaN'). */
            PyErr_Clear();
            casting_err_set_msg(err, "Value %R must be %s %R", val, op_str, bound);
            return 0;
        }
        return -1;
    }
    if (cmp == 0) {
        casting_err_set_msg(err, "Value %R must be %s %R", val, op_str, bound);
        return 0;
    }
    return 1;
}

int
casting_check_constraints(PyObject *val, const CastingSpec *spec, CastingError *err)
{
    const CastingConstrained *c = &spec->data.constrained;

    if (c->min_len >= 0 || c->max_len >= 0) {
        Py_ssize_t len = PyObject_Length(val);
        if (len < 0) {
            if (PyErr_ExceptionMatches(PyExc_TypeError)) {
                PyErr_Clear();
                casting_err_set_msg(err, "Value %R has no length", val);
                return 0;
            }
            return -1;
        }
        if (c->min_len >= 0 && len < c->min_len) {
            casting_err_set_msg(
                err, "Length %zd is less than minimum %zd", len, c->min_len);
            return 0;
        }
        if (c->max_len >= 0 && len > c->max_len) {
            casting_err_set_msg(
                err, "Length %zd is greater than maximum %zd", len, c->max_len);
            return 0;
        }
    }

    if (c->gt != NULL) {
        int ok = check_bound(val, c->gt, Py_GT, ">", err);
        if (ok <= 0) {
            return ok;
        }
    }
    if (c->ge != NULL) {
        int ok = check_bound(val, c->ge, Py_GE, ">=", err);
        if (ok <= 0) {
            return ok;
        }
    }
    if (c->lt != NULL) {
        int ok = check_bound(val, c->lt, Py_LT, "<", err);
        if (ok <= 0) {
            return ok;
        }
    }
    if (c->le != NULL) {
        int ok = check_bound(val, c->le, Py_LE, "<=", err);
        if (ok <= 0) {
            return ok;
        }
    }

    for (Py_ssize_t i = 0; i < c->pattern_count; i++) {
        PyObject *match = PyObject_CallFunctionObjArgs(c->patterns[i].fn, val, NULL);
        if (match == NULL) {
            if (PyErr_ExceptionMatches(PyExc_TypeError)) {
                PyErr_Clear();
                casting_err_set_msg(
                    err, "Value %R does not match pattern %R", val, c->patterns[i].src);
                return 0;
            }
            return -1;
        }
        int matched = (match != Py_None);
        Py_DECREF(match);
        if (!matched) {
            casting_err_set_msg(
                err, "Value %R does not match pattern %R", val, c->patterns[i].src);
            return 0;
        }
    }

    for (Py_ssize_t i = 0; i < c->pred_count; i++) {
        PyObject *res = PyObject_CallFunctionObjArgs(c->predicates[i], val, NULL);
        if (res == NULL) {
            return -1;
        }
        int ok = PyObject_IsTrue(res);
        Py_DECREF(res);
        if (ok < 0) {
            return -1;
        }
        if (ok == 0) {
            casting_err_set_msg(err, "Value %R failed predicate constraint", val);
            return 0;
        }
    }

    return 1;
}
