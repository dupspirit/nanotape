#include "cast_internal.h"
#include "validate.h"

#include <stddef.h>

PyObject *
casting_cast_union(PyObject *obj, const CastingSpec *spec, CastingRules rules, CastingError *err)
{
    Py_ssize_t count = spec->data.union_.count;
    CastingSpec **items = spec->data.union_.items;

    /* Pass 1: try exact match (Rule.NONE) first without allocating. */
    for (Py_ssize_t i = 0; i < count; i++) {
        int ok = casting_validate_spec(obj, items[i], CASTING_RULES_NONE);
        if (ok < 0) {
            return NULL;
        }
        if (ok) {
            Py_INCREF(obj);
            return obj;
        }
    }

    /* Pass 2: if coercion rules are enabled, try declared order with rules. */
    if (!casting_rules_is_none(rules)) {
        for (Py_ssize_t i = 0; i < count; i++) {
            PyObject *res = casting_cast_spec(obj, items[i], rules, NULL);
            if (res != NULL) {
                return res;
            }
            if (PyErr_Occurred()) {
                return NULL;
            }
        }
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

/* Both field structs start with PyObject *name, enabling a single extra-key checker. */
typedef char casting_assert_field_name_offset[
    (offsetof(CastingField, name) == 0 && offsetof(CastingTypedDictField, name) == 0) ? 1 : -1
];

static int
key_in_fields(PyObject *key, const void *fields, size_t stride, Py_ssize_t count)
{
    const char *base = (const char *)fields;
    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *name = *(PyObject * const *)(base + (size_t)i * stride);
        int eq = PyObject_RichCompareBool(key, name, Py_EQ);
        if (eq != 0) {
            return eq;
        }
    }
    return 0;
}

/* Returns 1 if no extra keys, 0 if extra key found (error set), -1 on Python exception. */
static int
check_extra_keys(PyObject *mapping, int is_dict,
                 const void *fields, size_t stride, Py_ssize_t count,
                 CastingError *err)
{
    if (is_dict) {
        PyObject *k = NULL;
        PyObject *v = NULL;
        Py_ssize_t pos = 0;
        while (PyDict_Next(mapping, &pos, &k, &v)) {
            Py_INCREF(k);
            int found = key_in_fields(k, fields, stride, count);
            if (found < 0) {
                Py_DECREF(k);
                return -1;
            }
            if (!found) {
                casting_err_set_msg(err, "Unexpected key %R", k);
                Py_DECREF(k);
                return 0;
            }
            Py_DECREF(k);
        }
        return 1;
    }

    PyObject *keys = PyMapping_Keys(mapping);
    if (keys == NULL) {
        return -1;
    }
    PyObject *iter = PyObject_GetIter(keys);
    Py_DECREF(keys);
    if (iter == NULL) {
        return -1;
    }
    PyObject *k = NULL;
    while ((k = PyIter_Next(iter)) != NULL) {
        int found = key_in_fields(k, fields, stride, count);
        if (found <= 0) {
            if (found == 0) {
                casting_err_set_msg(err, "Unexpected key %R", k);
            }
            Py_DECREF(k);
            Py_DECREF(iter);
            return found;
        }
        Py_DECREF(k);
    }
    Py_DECREF(iter);
    if (PyErr_Occurred()) {
        return -1;
    }
    return 1;
}

/* Lookup key in a dict or generic Mapping.
 * Returns 1 with new ref in *out_val, 0 if missing, -1 on Python exception. */
static int
mapping_get_item(PyObject *mapping, int is_dict, PyObject *key, PyObject **out_val)
{
    if (is_dict) {
        PyObject *item = PyDict_GetItemWithError(mapping, key);
        if (item == NULL) {
            return PyErr_Occurred() ? -1 : 0;
        }
        Py_INCREF(item);
        *out_val = item;
        return 1;
    }
    PyObject *item = PyObject_GetItem(mapping, key);
    if (item == NULL) {
        if (PyErr_ExceptionMatches(PyExc_KeyError)) {
            PyErr_Clear();
            return 0;
        }
        return -1;
    }
    *out_val = item;
    return 1;
}

/* Returns 1 if item is None and should be omitted for the field's default,
 * 0 otherwise, -1 on Python exception. */
static int
should_omit_none_field(PyObject *item, const CastingField *field, CastingRules rules)
{
    if (item != Py_None || !field->has_default ||
        !casting_rules_any(rules, CASTING_R_NONE_TO_DEFAULT)) {
        return 0;
    }
    int accepts_none = casting_validate_spec(Py_None, field->spec, CASTING_RULES_NONE);
    if (accepts_none < 0) {
        return -1;
    }
    return !accepts_none;
}

static void
prefix_default_err(CastingError *err, PyObject *cls)
{
    if (err == NULL || !err->failed) {
        return;
    }
    PyObject *cls_name = PyObject_GetAttrString(cls, "__name__");
    if (cls_name == NULL) {
        PyErr_Clear();
        casting_err_prefix_detail(err, "Invalid default on record: ");
        return;
    }
    casting_err_prefix_detail(err, "Invalid default on %S: ", cls_name);
    Py_DECREF(cls_name);
}

/* Validate any fields omitted from kwargs on the constructed record strictly
 * under Rule.NONE so defaulted values always satisfy their field specs.
 * Returns 1 if valid, 0 if invalid (error set), -1 on Python exception. */
static int
validate_omitted_fields(PyObject *cls, PyObject *res, int is_namedtuple, PyObject *kwargs,
                        const CastingField *fields, Py_ssize_t count,
                        CastingError *err)
{
    if (is_namedtuple && (!PyTuple_Check(res) || PyTuple_Size(res) != count)) {
        casting_err_set_msg(err, "Constructed NamedTuple has unexpected shape");
        return 0;
    }

    for (Py_ssize_t i = 0; i < count; i++) {
        int in_kwargs = PyDict_Contains(kwargs, fields[i].name);
        if (in_kwargs < 0) {
            return -1;
        }
        if (in_kwargs) {
            continue;
        }

        PyObject *val = NULL;
        if (is_namedtuple) {
            val = PyTuple_GetItem(res, i);
            if (val == NULL) {
                return -1;
            }
            Py_INCREF(val);
        } else {
            val = PyObject_GetAttr(res, fields[i].name);
            if (val == NULL) {
                if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
                    PyErr_Clear();
                    casting_err_set_msg(err, "Missing field %R", fields[i].name);
                    prefix_default_err(err, cls);
                    casting_err_push_field(err, fields[i].name);
                    return 0;
                }
                return -1;
            }
        }

        int ok = casting_validate_spec(val, fields[i].spec, CASTING_RULES_NONE);
        if (ok < 0) {
            Py_DECREF(val);
            return -1;
        }
        if (ok == 0) {
            if (err != NULL) {
                PyObject *tmp = casting_cast_spec(val, fields[i].spec, CASTING_RULES_NONE, err);
                if (tmp != NULL) {
                    Py_DECREF(tmp);
                    casting_err_set_spec(err, fields[i].spec, val);
                } else if (PyErr_Occurred()) {
                    Py_DECREF(val);
                    return -1;
                }
                prefix_default_err(err, cls);
                casting_err_push_field(err, fields[i].name);
            }
            Py_DECREF(val);
            return 0;
        }
        Py_DECREF(val);
    }
    return 1;
}

static PyObject *
call_and_validate_record(PyObject *cls, PyObject *kwargs, int is_namedtuple,
                         int has_omitted, const CastingField *fields,
                         Py_ssize_t count, CastingError *err)
{
    PyObject *res = casting_call_kwargs(cls, kwargs);
    if (res == NULL) {
        return NULL;
    }
    if (has_omitted) {
        int ok = validate_omitted_fields(cls, res, is_namedtuple, kwargs, fields, count, err);
        if (ok <= 0) {
            Py_DECREF(res);
            return NULL;
        }
    }
    return res;
}

static PyObject *
cast_record_from_container(PyObject *obj, PyObject *cls,
                           const CastingField *fields, Py_ssize_t count,
                           const CastingSpec *spec, CastingRules rules,
                           CastingRules map_rule, CastingRules seq_rule,
                           CastingRules iter_rule, CastingError *err)
{
    int is_namedtuple = (spec->kind == SPEC_NAMEDTUPLE);

    if (casting_rules_any(rules, map_rule)) {
        int is_dict = PyDict_Check(obj);
        int is_mapping = is_dict;
        if (!is_dict) {
            is_mapping = PyObject_IsInstance(obj, CastingMappingABC);
            if (is_mapping < 0) {
                return NULL;
            }
        }
        if (is_mapping) {
            if (!casting_rules_any(rules, CASTING_R_IGNORE_EXTRA_KEYS)) {
                int ok = check_extra_keys(obj, is_dict, fields, sizeof(*fields), count, err);
                if (ok <= 0) {
                    return NULL;
                }
            }
            PyObject *kwargs = PyDict_New();
            if (kwargs == NULL) {
                return NULL;
            }
            int has_omitted = 0;
            for (Py_ssize_t i = 0; i < count; i++) {
                PyObject *item = NULL;
                int found = mapping_get_item(obj, is_dict, fields[i].name, &item);
                if (found < 0) {
                    Py_DECREF(kwargs);
                    return NULL;
                }
                if (found == 0) {
                    if (!fields[i].has_default) {
                        Py_DECREF(kwargs);
                        casting_err_set_msg(err,
                                          "Missing required field %R", fields[i].name);
                        return NULL;
                    }
                    has_omitted = 1;
                    continue;
                }
                int omit = should_omit_none_field(item, &fields[i], rules);
                if (omit < 0) {
                    Py_DECREF(item);
                    Py_DECREF(kwargs);
                    return NULL;
                }
                if (omit) {
                    Py_DECREF(item);
                    has_omitted = 1;
                    continue;
                }
                PyObject *casted = casting_cast_spec(item, fields[i].spec, rules, err);
                Py_DECREF(item);
                if (casted == NULL) {
                    casting_err_push_field(err, fields[i].name);
                    Py_DECREF(kwargs);
                    return NULL;
                }
                if (PyDict_SetItem(kwargs, fields[i].name, casted) < 0) {
                    Py_DECREF(casted);
                    Py_DECREF(kwargs);
                    return NULL;
                }
                Py_DECREF(casted);
            }
            PyObject *res = call_and_validate_record(
                cls, kwargs, is_namedtuple, has_omitted, fields, count, err);
            Py_DECREF(kwargs);
            return res;
        }
    }

    if (casting_rules_any(rules, casting_rules_or(seq_rule, iter_rule)) &&
        (PyList_Check(obj) || PyTuple_Check(obj))) {
        int is_list = PyList_Check(obj);
        Py_ssize_t seq_len = is_list ? PyList_Size(obj) : PyTuple_Size(obj);
        PyObject *kwargs = PyDict_New();
        if (kwargs == NULL) {
            return NULL;
        }
        int has_omitted = 0;
        Py_ssize_t pos_idx = 0;
        for (Py_ssize_t i = 0; i < count; i++) {
            if (fields[i].kw_only) {
                if (!fields[i].has_default) {
                    Py_DECREF(kwargs);
                    casting_err_set_msg(
                        err, "Missing required keyword-only field %R", fields[i].name);
                    return NULL;
                }
                has_omitted = 1;
                continue;
            }
            if (pos_idx < seq_len) {
                PyObject *item = is_list ? PyList_GetItem(obj, pos_idx)
                                         : PyTuple_GetItem(obj, pos_idx);
                if (item == NULL) {
                    Py_DECREF(kwargs);
                    return NULL;
                }
                Py_INCREF(item);
                int omit = should_omit_none_field(item, &fields[i], rules);
                if (omit < 0) {
                    Py_DECREF(item);
                    Py_DECREF(kwargs);
                    return NULL;
                }
                if (omit) {
                    Py_DECREF(item);
                    pos_idx++;
                    has_omitted = 1;
                    continue;
                }
                PyObject *casted = casting_cast_spec(item, fields[i].spec, rules, err);
                Py_DECREF(item);
                if (casted == NULL) {
                    casting_err_push_field(err, fields[i].name);
                    Py_DECREF(kwargs);
                    return NULL;
                }
                if (PyDict_SetItem(kwargs, fields[i].name, casted) < 0) {
                    Py_DECREF(casted);
                    Py_DECREF(kwargs);
                    return NULL;
                }
                Py_DECREF(casted);
                pos_idx++;
            } else if (!fields[i].has_default) {
                Py_DECREF(kwargs);
                casting_err_set_msg(err, "Missing required field %R", fields[i].name);
                return NULL;
            } else {
                has_omitted = 1;
            }
        }
        if (pos_idx < seq_len) {
            Py_DECREF(kwargs);
            casting_err_set_msg(
                err, "Too many positional items: got %zd, expected at most %zd",
                seq_len, pos_idx);
            return NULL;
        }
        PyObject *res = call_and_validate_record(
            cls, kwargs, is_namedtuple, has_omitted, fields, count, err);
        Py_DECREF(kwargs);
        return res;
    }

    if (casting_rules_any(rules, iter_rule)) {
        PyObject *iter = casting_get_generic_iter(obj);
        if (iter == NULL) {
            if (PyErr_Occurred()) {
                return NULL;
            }
            casting_err_set_spec(err, spec, obj);
            return NULL;
        }
        PyObject *kwargs = PyDict_New();
        if (kwargs == NULL) {
            Py_DECREF(iter);
            return NULL;
        }
        int exhausted = 0;
        int has_omitted = 0;
        Py_ssize_t pos_count = 0;
        for (Py_ssize_t i = 0; i < count; i++) {
            if (fields[i].kw_only) {
                if (!fields[i].has_default) {
                    Py_DECREF(kwargs);
                    Py_DECREF(iter);
                    casting_err_set_msg(
                        err, "Missing required keyword-only field %R", fields[i].name);
                    return NULL;
                }
                has_omitted = 1;
                continue;
            }
            PyObject *item = exhausted ? NULL : PyIter_Next(iter);
            if (item == NULL) {
                if (PyErr_Occurred()) {
                    Py_DECREF(kwargs);
                    Py_DECREF(iter);
                    return NULL;
                }
                exhausted = 1;
                if (!fields[i].has_default) {
                    Py_DECREF(kwargs);
                    Py_DECREF(iter);
                    casting_err_set_msg(err, "Missing required field %R", fields[i].name);
                    return NULL;
                }
                has_omitted = 1;
                continue;
            }
            int omit = should_omit_none_field(item, &fields[i], rules);
            if (omit < 0) {
                Py_DECREF(item);
                Py_DECREF(kwargs);
                Py_DECREF(iter);
                return NULL;
            }
            if (omit) {
                Py_DECREF(item);
                pos_count++;
                has_omitted = 1;
                continue;
            }
            PyObject *casted = casting_cast_spec(item, fields[i].spec, rules, err);
            Py_DECREF(item);
            if (casted == NULL) {
                casting_err_push_field(err, fields[i].name);
                Py_DECREF(kwargs);
                Py_DECREF(iter);
                return NULL;
            }
            if (PyDict_SetItem(kwargs, fields[i].name, casted) < 0) {
                Py_DECREF(casted);
                Py_DECREF(kwargs);
                Py_DECREF(iter);
                return NULL;
            }
            Py_DECREF(casted);
            pos_count++;
        }
        if (!exhausted) {
            PyObject *extra = PyIter_Next(iter);
            if (extra != NULL) {
                Py_DECREF(extra);
                Py_DECREF(kwargs);
                Py_DECREF(iter);
                casting_err_set_msg(
                    err, "Too many positional items: expected at most %zd", pos_count);
                return NULL;
            }
            if (PyErr_Occurred()) {
                Py_DECREF(kwargs);
                Py_DECREF(iter);
                return NULL;
            }
        }
        Py_DECREF(iter);
        PyObject *res = call_and_validate_record(
            cls, kwargs, is_namedtuple, has_omitted, fields, count, err);
        Py_DECREF(kwargs);
        return res;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_dataclass(PyObject *obj, const CastingSpec *spec,
               CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.dataclass.cls;
    const CastingField *fields = spec->data.dataclass.fields;
    Py_ssize_t count = spec->data.dataclass.count;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        PyObject *kwargs = PyDict_New();
        if (kwargs == NULL) {
            return NULL;
        }
        int changed = 0;
        int has_omitted = 0;
        for (Py_ssize_t i = 0; i < count; i++) {
            PyObject *attr = PyObject_GetAttr(obj, fields[i].name);
            if (attr == NULL) {
                Py_DECREF(kwargs);
                if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
                    PyErr_Clear();
                    casting_err_set_msg(err, "Missing field %R", fields[i].name);
                }
                return NULL;
            }
            int omit = should_omit_none_field(attr, &fields[i], rules);
            if (omit < 0) {
                Py_DECREF(attr);
                Py_DECREF(kwargs);
                return NULL;
            }
            if (omit) {
                Py_DECREF(attr);
                changed = 1;
                has_omitted = 1;
                continue;
            }
            PyObject *casted = casting_cast_spec(attr, fields[i].spec, rules, err);
            if (casted == NULL) {
                casting_err_push_field(err, fields[i].name);
                Py_DECREF(attr);
                Py_DECREF(kwargs);
                return NULL;
            }
            if (casted != attr) {
                changed = 1;
            }
            Py_DECREF(attr);
            if (PyDict_SetItem(kwargs, fields[i].name, casted) < 0) {
                Py_DECREF(casted);
                Py_DECREF(kwargs);
                return NULL;
            }
            Py_DECREF(casted);
        }
        if (!changed) {
            Py_DECREF(kwargs);
            Py_INCREF(obj);
            return obj;
        }
        PyObject *res = call_and_validate_record(
            cls, kwargs, 0, has_omitted, fields, count, err);
        Py_DECREF(kwargs);
        return res;
    }

    return cast_record_from_container(
        obj, cls, fields, count, spec, rules,
        CASTING_R_MAP_TO_DATACLASS, CASTING_R_SEQ_TO_DATACLASS,
        CASTING_R_ITER_TO_DATACLASS, err);
}

PyObject *
casting_cast_literal(PyObject *obj, const CastingSpec *spec, CastingError *err)
{
    int ok = casting_literal_matches(obj, spec);
    if (ok < 0) {
        return NULL;
    }
    if (ok) {
        Py_INCREF(obj);
        return obj;
    }
    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_enum(PyObject *obj, const CastingSpec *spec, CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.enum_.cls;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        Py_INCREF(obj);
        return obj;
    }

    if (casting_rules_any(rules, CASTING_R_VALUE_TO_ENUM)) {
        PyObject *lookup = obj;
        PyObject *coerced = NULL;
        if (spec->data.enum_.value_spec != NULL) {
            coerced = casting_cast_spec(
                obj, spec->data.enum_.value_spec, rules, NULL);
            if (coerced == NULL) {
                if (PyErr_Occurred()) {
                    return NULL;
                }
                lookup = NULL;
            } else {
                lookup = coerced;
            }
        }
        if (lookup != NULL) {
            PyObject *res = PyObject_CallFunctionObjArgs(cls, lookup, NULL);
            Py_XDECREF(coerced);
            if (res != NULL) {
                return res;
            }
            if (PyErr_ExceptionMatches(PyExc_ValueError) ||
                PyErr_ExceptionMatches(PyExc_TypeError)) {
                PyErr_Clear();
            } else {
                return NULL;
            }
        }
    }

    if (casting_rules_any(rules, CASTING_R_NAME_TO_ENUM) && PyUnicode_Check(obj)) {
        PyObject *res = PyObject_GetItem(cls, obj);
        if (res != NULL) {
            return res;
        }
        if (PyErr_ExceptionMatches(PyExc_KeyError)) {
            PyErr_Clear();
        } else {
            return NULL;
        }
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

static PyObject *
cast_typeddict_from_mapping(PyObject *mapping, int is_dict, const CastingSpec *spec,
                            CastingRules rules, CastingError *err, int allow_reuse)
{
    const CastingTypedDictField *fields = spec->data.typeddict.fields;
    Py_ssize_t count = spec->data.typeddict.count;

    if (!casting_rules_any(rules, CASTING_R_IGNORE_EXTRA_KEYS)) {
        int ok = check_extra_keys(mapping, is_dict, fields, sizeof(*fields), count, err);
        if (ok <= 0) {
            return NULL;
        }
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }
    int changed = 0;
    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *item = NULL;
        int found = mapping_get_item(mapping, is_dict, fields[i].name, &item);
        if (found < 0) {
            Py_DECREF(out);
            return NULL;
        }
        if (found == 0) {
            if (fields[i].required) {
                Py_DECREF(out);
                casting_err_set_msg(err, "Missing required key %R", fields[i].name);
                return NULL;
            }
            continue;
        }
        PyObject *casted = casting_cast_spec(item, fields[i].spec, rules, err);
        if (casted == NULL) {
            Py_DECREF(item);
            casting_err_push_key(err, fields[i].name);
            Py_DECREF(out);
            return NULL;
        }
        if (casted != item) {
            changed = 1;
        }
        Py_DECREF(item);
        if (PyDict_SetItem(out, fields[i].name, casted) < 0) {
            Py_DECREF(casted);
            Py_DECREF(out);
            return NULL;
        }
        Py_DECREF(casted);
    }
    if (allow_reuse && is_dict && !changed && PyDict_Size(mapping) == PyDict_Size(out)) {
        Py_DECREF(out);
        Py_INCREF(mapping);
        return mapping;
    }
    return out;
}

PyObject *
casting_cast_typeddict(PyObject *obj, const CastingSpec *spec,
               CastingRules rules, CastingError *err)
{
    if (PyDict_Check(obj)) {
        return cast_typeddict_from_mapping(obj, 1, spec, rules, err, 1);
    }

    if (casting_rules_any(rules, CASTING_R_MAP_TO_DICT)) {
        int is_mapping = PyObject_IsInstance(obj, CastingMappingABC);
        if (is_mapping < 0) {
            return NULL;
        }
        if (is_mapping) {
            return cast_typeddict_from_mapping(obj, 0, spec, rules, err, 0);
        }
    }

    PyObject *record = NULL;
    int rec_rc = casting_extract_record_dict(obj, rules, err, &record);
    if (rec_rc < 0) {
        return NULL;
    }
    if (rec_rc > 0) {
        PyObject *out = cast_typeddict_from_mapping(record, 1, spec, rules, err, 0);
        Py_DECREF(record);
        return out;
    }

    if (casting_rules_any(rules, CASTING_R_ITER_TO_DICT)) {
        PyObject *iter = casting_get_generic_iter(obj);
        if (iter == NULL) {
            if (PyErr_Occurred()) {
                return NULL;
            }
            casting_err_set_spec(err, spec, obj);
            return NULL;
        }
        PyObject *tmp = PyDict_New();
        if (tmp == NULL) {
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
                Py_DECREF(tmp);
                return NULL;
            }
            Py_INCREF(k);
            Py_INCREF(v);
            if (PyDict_SetItem(tmp, k, v) < 0) {
                int is_unhashable = PyErr_ExceptionMatches(PyExc_TypeError);
                if (is_unhashable) {
                    PyErr_Clear();
                    casting_err_set_type(err, "hashable key", k);
                    casting_err_push_dict_key(err, k);
                }
                Py_DECREF(k);
                Py_DECREF(v);
                Py_DECREF(pair);
                Py_DECREF(iter);
                Py_DECREF(tmp);
                return NULL;
            }
            Py_DECREF(k);
            Py_DECREF(v);
            Py_DECREF(pair);
            idx++;
        }
        Py_DECREF(iter);
        if (PyErr_Occurred()) {
            Py_DECREF(tmp);
            return NULL;
        }
        PyObject *out = cast_typeddict_from_mapping(tmp, 1, spec, rules, err, 0);
        Py_DECREF(tmp);
        return out;
    }

    casting_err_set_spec(err, spec, obj);
    return NULL;
}

PyObject *
casting_cast_namedtuple(PyObject *obj, const CastingSpec *spec,
                CastingRules rules, CastingError *err)
{
    PyObject *cls = spec->data.namedtuple.cls;
    const CastingField *fields = spec->data.namedtuple.fields;
    Py_ssize_t count = spec->data.namedtuple.count;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return NULL;
    }
    if (is_inst) {
        if (!PyTuple_Check(obj) || PyTuple_Size(obj) != count) {
            casting_err_set_spec(err, spec, obj);
            return NULL;
        }
        PyObject *kwargs = PyDict_New();
        if (kwargs == NULL) {
            return NULL;
        }
        int changed = 0;
        int has_omitted = 0;
        for (Py_ssize_t i = 0; i < count; i++) {
            PyObject *item = PyTuple_GetItem(obj, i);
            if (item == NULL) {
                Py_DECREF(kwargs);
                return NULL;
            }
            int omit = should_omit_none_field(item, &fields[i], rules);
            if (omit < 0) {
                Py_DECREF(kwargs);
                return NULL;
            }
            if (omit) {
                changed = 1;
                has_omitted = 1;
                continue;
            }
            PyObject *casted = casting_cast_spec(item, fields[i].spec, rules, err);
            if (casted == NULL) {
                casting_err_push_field(err, fields[i].name);
                Py_DECREF(kwargs);
                return NULL;
            }
            if (casted != item) {
                changed = 1;
            }
            if (PyDict_SetItem(kwargs, fields[i].name, casted) < 0) {
                Py_DECREF(casted);
                Py_DECREF(kwargs);
                return NULL;
            }
            Py_DECREF(casted);
        }
        if (!changed) {
            Py_DECREF(kwargs);
            Py_INCREF(obj);
            return obj;
        }
        PyObject *res = call_and_validate_record(
            cls, kwargs, 1, has_omitted, fields, count, err);
        Py_DECREF(kwargs);
        return res;
    }

    return cast_record_from_container(
        obj, cls, fields, count, spec, rules,
        CASTING_R_MAP_TO_NAMEDTUPLE, CASTING_R_SEQ_TO_NAMEDTUPLE,
        CASTING_R_ITER_TO_NAMEDTUPLE, err);
}
