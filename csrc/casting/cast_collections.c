#include "cast_internal.h"

static PyObject *
cast_list_from_iter(PyObject *iter, const CastingSpec *item_spec,
                    CastingRules rules, CastingError *err)
{
    PyObject *out = PyList_New(0);
    if (out == NULL) {
        return NULL;
    }

    PyObject *item = NULL;
    Py_ssize_t idx = 0;
    while ((item = PyIter_Next(iter)) != NULL) {
        PyObject *casted = casting_cast_spec(item, item_spec, rules, err);
        Py_DECREF(item);
        if (casted == NULL) {
            casting_err_push_index(err, idx);
            Py_DECREF(out);
            return NULL;
        }
        if (PyList_Append(out, casted) < 0) {
            Py_DECREF(casted);
            Py_DECREF(out);
            return NULL;
        }
        Py_DECREF(casted);
        idx++;
    }
    if (PyErr_Occurred()) {
        Py_DECREF(out);
        return NULL;
    }
    return out;
}

PyObject *
casting_cast_list(PyObject *obj, const CastingSpec *spec, CastingRules rules, CastingError *err)
{
    const CastingSpec *item_spec = spec->data.list.item;

    int is_list = PyList_Check(obj);
    int is_tuple = !is_list && PyTuple_Check(obj) &&
                   casting_rules_any(rules, casting_rules_or(CASTING_R_TUPLE_TO_LIST,
                                                         CASTING_R_ITER_TO_LIST));
    if (is_list || is_tuple) {
        if (is_list && item_spec->kind == SPEC_ANY) {
            Py_INCREF(obj);
            return obj;
        }
        Py_ssize_t n = is_list ? PyList_Size(obj) : PyTuple_Size(obj);
        PyObject *out = is_list ? NULL : PyList_New(n);
        if (!is_list && out == NULL) {
            return NULL;
        }
        for (Py_ssize_t i = 0; i < n; i++) {
            PyObject *item = is_list ? PyList_GetItem(obj, i)
                                     : PyTuple_GetItem(obj, i);
            if (item == NULL) {
                Py_XDECREF(out);
                return NULL;
            }
            Py_INCREF(item);
            PyObject *casted = casting_cast_spec(item, item_spec, rules, err);
            if (casted == NULL) {
                Py_DECREF(item);
                casting_err_push_index(err, i);
                Py_XDECREF(out);
                return NULL;
            }
            if (out == NULL) {
                if (casted == item) {
                    Py_DECREF(casted);
                    Py_DECREF(item);
                    continue;
                }
                out = PyList_New(n);
                if (out == NULL) {
                    Py_DECREF(casted);
                    Py_DECREF(item);
                    return NULL;
                }
                for (Py_ssize_t j = 0; j < i; j++) {
                    PyObject *prev = PyList_GetItem(obj, j);
                    if (prev == NULL) {
                        Py_DECREF(casted);
                        Py_DECREF(item);
                        Py_DECREF(out);
                        return NULL;
                    }
                    Py_INCREF(prev);
                    PyList_SetItem(out, j, prev);
                }
            }
            Py_DECREF(item);
            /* PyList_SetItem steals reference to casted. */
            PyList_SetItem(out, i, casted);
        }
        if (out == NULL) {
            Py_INCREF(obj);
            return obj;
        }
        return out;
    }

    PyObject *iter = NULL;
    if (PyAnySet_Check(obj) &&
        casting_rules_any(rules, casting_rules_or(CASTING_R_SET_TO_LIST,
                                              CASTING_R_ITER_TO_LIST))) {
        iter = PyObject_GetIter(obj);
    } else if (PyUnicode_Check(obj) && casting_rules_any(rules, CASTING_R_STR_TO_LIST)) {
        iter = PyObject_GetIter(obj);
    } else if (casting_rules_any(rules, CASTING_R_ITER_TO_LIST)) {
        iter = casting_get_generic_iter(obj);
    }

    if (iter == NULL) {
        if (PyErr_Occurred()) {
            return NULL;
        }
        casting_err_set_type(err, "list", obj);
        return NULL;
    }

    PyObject *out = cast_list_from_iter(iter, item_spec, rules, err);
    Py_DECREF(iter);
    return out;
}

PyObject *
casting_cast_tuple_var(PyObject *obj, const CastingSpec *spec, CastingRules rules, CastingError *err)
{
    const CastingSpec *item_spec = spec->data.tuple_var.item;

    int is_tuple = PyTuple_Check(obj);
    int is_list = !is_tuple && PyList_Check(obj) &&
                  casting_rules_any(rules, casting_rules_or(CASTING_R_LIST_TO_TUPLE,
                                                        CASTING_R_ITER_TO_TUPLE));
    if (is_tuple || is_list) {
        if (is_tuple && item_spec->kind == SPEC_ANY) {
            Py_INCREF(obj);
            return obj;
        }
        Py_ssize_t n = is_tuple ? PyTuple_Size(obj) : PyList_Size(obj);
        PyObject *out = is_tuple ? NULL : PyTuple_New(n);
        if (!is_tuple && out == NULL) {
            return NULL;
        }
        for (Py_ssize_t i = 0; i < n; i++) {
            PyObject *item = is_tuple ? PyTuple_GetItem(obj, i)
                                      : PyList_GetItem(obj, i);
            if (item == NULL) {
                Py_XDECREF(out);
                return NULL;
            }
            Py_INCREF(item);
            PyObject *casted = casting_cast_spec(item, item_spec, rules, err);
            if (casted == NULL) {
                Py_DECREF(item);
                casting_err_push_index(err, i);
                Py_XDECREF(out);
                return NULL;
            }
            if (out == NULL) {
                if (casted == item) {
                    Py_DECREF(casted);
                    Py_DECREF(item);
                    continue;
                }
                out = PyTuple_New(n);
                if (out == NULL) {
                    Py_DECREF(casted);
                    Py_DECREF(item);
                    return NULL;
                }
                for (Py_ssize_t j = 0; j < i; j++) {
                    PyObject *prev = PyTuple_GetItem(obj, j);
                    if (prev == NULL) {
                        Py_DECREF(casted);
                        Py_DECREF(item);
                        Py_DECREF(out);
                        return NULL;
                    }
                    Py_INCREF(prev);
                    PyTuple_SetItem(out, j, prev);
                }
            }
            Py_DECREF(item);
            /* PyTuple_SetItem steals reference to casted. */
            PyTuple_SetItem(out, i, casted);
        }
        if (out == NULL) {
            Py_INCREF(obj);
            return obj;
        }
        return out;
    }

    PyObject *iter = NULL;
    if (PyAnySet_Check(obj) &&
        casting_rules_any(rules, casting_rules_or(CASTING_R_SET_TO_TUPLE,
                                              CASTING_R_ITER_TO_TUPLE))) {
        iter = PyObject_GetIter(obj);
    } else if (PyUnicode_Check(obj) && casting_rules_any(rules, CASTING_R_STR_TO_TUPLE)) {
        iter = PyObject_GetIter(obj);
    } else if (casting_rules_any(rules, CASTING_R_ITER_TO_TUPLE)) {
        iter = casting_get_generic_iter(obj);
    }

    if (iter == NULL) {
        if (PyErr_Occurred()) {
            return NULL;
        }
        casting_err_set_type(err, "tuple", obj);
        return NULL;
    }

    PyObject *tmp = cast_list_from_iter(iter, item_spec, rules, err);
    Py_DECREF(iter);
    if (tmp == NULL) {
        return NULL;
    }
    PyObject *out = PyList_AsTuple(tmp);
    Py_DECREF(tmp);
    return out;
}

PyObject *
casting_cast_tuple_fixed(PyObject *obj, const CastingSpec *spec,
                 CastingRules rules, CastingError *err)
{
    Py_ssize_t count = spec->data.tuple_fixed.count;
    CastingSpec **items = spec->data.tuple_fixed.items;

    int is_tuple = PyTuple_Check(obj);
    int is_list = !is_tuple && PyList_Check(obj) &&
                  casting_rules_any(rules, casting_rules_or(CASTING_R_LIST_TO_TUPLE,
                                                        CASTING_R_ITER_TO_TUPLE));
    if (is_tuple || is_list) {
        Py_ssize_t n = is_tuple ? PyTuple_Size(obj) : PyList_Size(obj);
        if (n != count) {
            casting_err_set_msg(err,
                              "Expected tuple of length %zd, got length %zd", count, n);
            return NULL;
        }
        if (is_tuple && count == 0) {
            Py_INCREF(obj);
            return obj;
        }
        PyObject *out = is_tuple ? NULL : PyTuple_New(count);
        if (!is_tuple && out == NULL) {
            return NULL;
        }
        for (Py_ssize_t i = 0; i < count; i++) {
            PyObject *item = is_tuple ? PyTuple_GetItem(obj, i)
                                      : PyList_GetItem(obj, i);
            if (item == NULL) {
                Py_XDECREF(out);
                return NULL;
            }
            Py_INCREF(item);
            PyObject *casted = casting_cast_spec(item, items[i], rules, err);
            if (casted == NULL) {
                Py_DECREF(item);
                casting_err_push_index(err, i);
                Py_XDECREF(out);
                return NULL;
            }
            if (out == NULL) {
                if (casted == item) {
                    Py_DECREF(casted);
                    Py_DECREF(item);
                    continue;
                }
                out = PyTuple_New(count);
                if (out == NULL) {
                    Py_DECREF(casted);
                    Py_DECREF(item);
                    return NULL;
                }
                for (Py_ssize_t j = 0; j < i; j++) {
                    PyObject *prev = PyTuple_GetItem(obj, j);
                    if (prev == NULL) {
                        Py_DECREF(casted);
                        Py_DECREF(item);
                        Py_DECREF(out);
                        return NULL;
                    }
                    Py_INCREF(prev);
                    PyTuple_SetItem(out, j, prev);
                }
            }
            Py_DECREF(item);
            /* PyTuple_SetItem steals reference to casted. */
            PyTuple_SetItem(out, i, casted);
        }
        if (out == NULL) {
            Py_INCREF(obj);
            return obj;
        }
        return out;
    }

    PyObject *iter = NULL;
    if (PyAnySet_Check(obj) &&
        casting_rules_any(rules, casting_rules_or(CASTING_R_SET_TO_TUPLE,
                                              CASTING_R_ITER_TO_TUPLE))) {
        iter = PyObject_GetIter(obj);
    } else if (PyUnicode_Check(obj) && casting_rules_any(rules, CASTING_R_STR_TO_TUPLE)) {
        iter = PyObject_GetIter(obj);
    } else if (casting_rules_any(rules, CASTING_R_ITER_TO_TUPLE)) {
        iter = casting_get_generic_iter(obj);
    }

    if (iter == NULL) {
        if (PyErr_Occurred()) {
            return NULL;
        }
        casting_err_set_type(err, "tuple", obj);
        return NULL;
    }

    PyObject *out = PyTuple_New(count);
    if (out == NULL) {
        Py_DECREF(iter);
        return NULL;
    }

    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *item = PyIter_Next(iter);
        if (item == NULL) {
            Py_DECREF(iter);
            Py_DECREF(out);
            if (PyErr_Occurred()) {
                return NULL;
            }
            casting_err_set_msg(err,
                              "Expected tuple of length %zd, got length %zd", count, i);
            return NULL;
        }
        PyObject *casted = casting_cast_spec(item, items[i], rules, err);
        Py_DECREF(item);
        if (casted == NULL) {
            casting_err_push_index(err, i);
            Py_DECREF(iter);
            Py_DECREF(out);
            return NULL;
        }
        PyTuple_SetItem(out, i, casted);
    }

    PyObject *extra = PyIter_Next(iter);
    Py_DECREF(iter);
    if (extra != NULL) {
        Py_DECREF(extra);
        Py_DECREF(out);
        casting_err_set_msg(err,
                          "Expected tuple of length %zd, got more items", count);
        return NULL;
    }
    if (PyErr_Occurred()) {
        Py_DECREF(out);
        return NULL;
    }
    return out;
}

PyObject *
casting_cast_set_like(PyObject *obj, const CastingSpec *item_spec, int is_frozen,
              CastingRules rules, CastingError *err)
{
    const char *expected = is_frozen ? "frozenset" : "set";
    int exact = is_frozen ? PyFrozenSet_Check(obj) : PySet_Check(obj);
    if (exact && (item_spec->kind == SPEC_ANY || PySet_Size(obj) == 0)) {
        Py_INCREF(obj);
        return obj;
    }

    PyObject *iter = NULL;
    if (exact) {
        iter = PyObject_GetIter(obj);
    } else if (PyAnySet_Check(obj) &&
               casting_rules_any(rules, casting_rules_or(
                   is_frozen ? CASTING_R_SET_TO_FROZENSET : CASTING_R_FROZENSET_TO_SET,
                   CASTING_R_ITER_TO_SET))) {
        iter = PyObject_GetIter(obj);
    } else if ((PyList_Check(obj) || PyTuple_Check(obj)) &&
               casting_rules_any(rules, casting_rules_or(CASTING_R_SEQ_TO_SET,
                                                     CASTING_R_ITER_TO_SET))) {
        iter = PyObject_GetIter(obj);
    } else if (PyUnicode_Check(obj) && casting_rules_any(rules, CASTING_R_STR_TO_SET)) {
        iter = PyObject_GetIter(obj);
    } else if (casting_rules_any(rules, CASTING_R_ITER_TO_SET)) {
        iter = casting_get_generic_iter(obj);
    }

    if (iter == NULL) {
        if (PyErr_Occurred()) {
            return NULL;
        }
        casting_err_set_type(err, expected, obj);
        return NULL;
    }

    PyObject *tmp = PySet_New(NULL);
    if (tmp == NULL) {
        Py_DECREF(iter);
        return NULL;
    }

    int changed = !exact;
    PyObject *item = NULL;
    while ((item = PyIter_Next(iter)) != NULL) {
        PyObject *casted = casting_cast_spec(item, item_spec, rules, err);
        if (casted == NULL) {
            Py_DECREF(item);
            casting_err_push_set_item(err);
            Py_DECREF(iter);
            Py_DECREF(tmp);
            return NULL;
        }
        if (casted != item) {
            changed = 1;
        }
        Py_DECREF(item);
        if (PySet_Add(tmp, casted) < 0) {
            int is_unhashable = PyErr_ExceptionMatches(PyExc_TypeError);
            Py_DECREF(iter);
            Py_DECREF(tmp);
            if (is_unhashable) {
                PyErr_Clear();
                casting_err_set_type(err, "hashable item", casted);
                casting_err_push_set_item(err);
            }
            Py_DECREF(casted);
            return NULL;
        }
        Py_DECREF(casted);
    }
    Py_DECREF(iter);
    if (PyErr_Occurred()) {
        Py_DECREF(tmp);
        return NULL;
    }

    if (!changed) {
        Py_DECREF(tmp);
        Py_INCREF(obj);
        return obj;
    }

    if (is_frozen) {
        PyObject *frozen = PyFrozenSet_New(tmp);
        Py_DECREF(tmp);
        return frozen;
    }
    return tmp;
}

static PyObject *
cast_dict_entry(PyObject *out, PyObject *k, PyObject *v,
                const CastingSpec *key_spec, const CastingSpec *val_spec,
                CastingRules rules, CastingError *err, int *changed)
{
    PyObject *cast_k = casting_cast_spec(k, key_spec, rules, err);
    if (cast_k == NULL) {
        casting_err_push_dict_key(err, k);
        return NULL;
    }
    PyObject *cast_v = casting_cast_spec(v, val_spec, rules, err);
    if (cast_v == NULL) {
        casting_err_push_key(err, k);
        Py_DECREF(cast_k);
        return NULL;
    }
    if (changed != NULL && (cast_k != k || cast_v != v)) {
        *changed = 1;
    }
    int rc = PyDict_SetItem(out, cast_k, cast_v);
    if (rc < 0) {
        int is_unhashable = PyErr_ExceptionMatches(PyExc_TypeError);
        if (is_unhashable) {
            PyErr_Clear();
            casting_err_set_type(err, "hashable key", cast_k);
            casting_err_push_dict_key(err, k);
        }
        Py_DECREF(cast_k);
        Py_DECREF(cast_v);
        return NULL;
    }
    Py_DECREF(cast_k);
    Py_DECREF(cast_v);
    return out;
}

PyObject *
casting_cast_dict(PyObject *obj, const CastingSpec *spec, CastingRules rules, CastingError *err)
{
    const CastingSpec *key_spec = spec->data.dict.key;
    const CastingSpec *val_spec = spec->data.dict.value;

    if (PyDict_Check(obj)) {
        if ((key_spec->kind == SPEC_ANY && val_spec->kind == SPEC_ANY) ||
            PyDict_Size(obj) == 0) {
            Py_INCREF(obj);
            return obj;
        }
        PyObject *out = PyDict_New();
        if (out == NULL) {
            return NULL;
        }
        int changed = 0;
        PyObject *k = NULL;
        PyObject *v = NULL;
        Py_ssize_t pos = 0;
        while (PyDict_Next(obj, &pos, &k, &v)) {
            Py_INCREF(k);
            Py_INCREF(v);
            PyObject *ok = cast_dict_entry(
                out, k, v, key_spec, val_spec, rules, err, &changed);
            Py_DECREF(k);
            Py_DECREF(v);
            if (ok == NULL) {
                Py_DECREF(out);
                return NULL;
            }
        }
        if (!changed) {
            Py_DECREF(out);
            Py_INCREF(obj);
            return obj;
        }
        return out;
    }

    if (casting_rules_any(rules, CASTING_R_MAP_TO_DICT)) {
        int is_mapping = PyObject_IsInstance(obj, CastingMappingABC);
        if (is_mapping < 0) {
            return NULL;
        }
        if (is_mapping) {
            PyObject *items = PyMapping_Items(obj);
            if (items == NULL) {
                return NULL;
            }
            PyObject *iter = PyObject_GetIter(items);
            Py_DECREF(items);
            if (iter == NULL) {
                return NULL;
            }
            PyObject *out = PyDict_New();
            if (out == NULL) {
                Py_DECREF(iter);
                return NULL;
            }
            PyObject *pair = NULL;
            while ((pair = PyIter_Next(iter)) != NULL) {
                if (!PyTuple_Check(pair) || PyTuple_Size(pair) != 2) {
                    casting_err_set_type(err, "key-value pair", pair);
                    Py_DECREF(pair);
                    Py_DECREF(iter);
                    Py_DECREF(out);
                    return NULL;
                }
                PyObject *k = PyTuple_GetItem(pair, 0);
                PyObject *v = PyTuple_GetItem(pair, 1);
                PyObject *ok = cast_dict_entry(
                    out, k, v, key_spec, val_spec, rules, err, NULL);
                Py_DECREF(pair);
                if (ok == NULL) {
                    Py_DECREF(iter);
                    Py_DECREF(out);
                    return NULL;
                }
            }
            Py_DECREF(iter);
            if (PyErr_Occurred()) {
                Py_DECREF(out);
                return NULL;
            }
            return out;
        }
    }

    PyObject *record = NULL;
    int rec_rc = casting_extract_record_dict(obj, rules, err, &record);
    if (rec_rc < 0) {
        return NULL;
    }
    if (rec_rc > 0) {
        if ((key_spec->kind == SPEC_ANY && val_spec->kind == SPEC_ANY) ||
            PyDict_Size(record) == 0) {
            return record;
        }
        PyObject *out = PyDict_New();
        if (out == NULL) {
            Py_DECREF(record);
            return NULL;
        }
        PyObject *k = NULL;
        PyObject *v = NULL;
        Py_ssize_t pos = 0;
        while (PyDict_Next(record, &pos, &k, &v)) {
            Py_INCREF(k);
            Py_INCREF(v);
            PyObject *ok = cast_dict_entry(
                out, k, v, key_spec, val_spec, rules, err, NULL);
            Py_DECREF(k);
            Py_DECREF(v);
            if (ok == NULL) {
                Py_DECREF(record);
                Py_DECREF(out);
                return NULL;
            }
        }
        Py_DECREF(record);
        return out;
    }

    if (casting_rules_any(rules, CASTING_R_ITER_TO_DICT)) {
        PyObject *iter = casting_get_generic_iter(obj);
        if (iter == NULL) {
            if (PyErr_Occurred()) {
                return NULL;
            }
            casting_err_set_type(err, "dict", obj);
            return NULL;
        }
        PyObject *out = PyDict_New();
        if (out == NULL) {
            Py_DECREF(iter);
            return NULL;
        }
        PyObject *pair = NULL;
        Py_ssize_t idx = 0;
        while ((pair = PyIter_Next(iter)) != NULL) {
            PyObject *k = NULL;
            PyObject *v = NULL;
            if (PyTuple_Check(pair) && PyTuple_Size(pair) == 2) {
                k = PyTuple_GetItem(pair, 0);
                v = PyTuple_GetItem(pair, 1);
            } else if (PyList_Check(pair) && PyList_Size(pair) == 2) {
                k = PyList_GetItem(pair, 0);
                v = PyList_GetItem(pair, 1);
            } else {
                casting_err_set_type(err, "2-element tuple or list", pair);
                casting_err_push_index(err, idx);
                Py_DECREF(pair);
                Py_DECREF(iter);
                Py_DECREF(out);
                return NULL;
            }
            Py_INCREF(k);
            Py_INCREF(v);
            PyObject *ok = cast_dict_entry(
                out, k, v, key_spec, val_spec, rules, err, NULL);
            Py_DECREF(k);
            Py_DECREF(v);
            Py_DECREF(pair);
            if (ok == NULL) {
                Py_DECREF(iter);
                Py_DECREF(out);
                return NULL;
            }
            idx++;
        }
        Py_DECREF(iter);
        if (PyErr_Occurred()) {
            Py_DECREF(out);
            return NULL;
        }
        return out;
    }

    casting_err_set_type(err, "dict", obj);
    return NULL;
}
