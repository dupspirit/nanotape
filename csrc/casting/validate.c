#include "validate.h"

#include "cast.h"
#include "constraints.h"

static int validate_strict(PyObject *obj, const CastingSpec *spec);

static int
validate_list(PyObject *obj, const CastingSpec *spec)
{
    if (!PyList_Check(obj)) {
        return 0;
    }
    const CastingSpec *item_spec = spec->data.list.item;
    if (item_spec->kind == SPEC_ANY) {
        return 1;
    }
    Py_ssize_t n = PyList_Size(obj);
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = PyList_GetItem(obj, i);
        if (item == NULL) {
            return -1;
        }
        Py_INCREF(item);
        int ok = validate_strict(item, item_spec);
        Py_DECREF(item);
        if (ok <= 0) {
            return ok;
        }
    }
    return 1;
}

static int
validate_tuple_var(PyObject *obj, const CastingSpec *spec)
{
    if (!PyTuple_Check(obj)) {
        return 0;
    }
    const CastingSpec *item_spec = spec->data.tuple_var.item;
    if (item_spec->kind == SPEC_ANY) {
        return 1;
    }
    Py_ssize_t n = PyTuple_Size(obj);
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = PyTuple_GetItem(obj, i);
        if (item == NULL) {
            return -1;
        }
        int ok = validate_strict(item, item_spec);
        if (ok <= 0) {
            return ok;
        }
    }
    return 1;
}

static int
validate_tuple_fixed(PyObject *obj, const CastingSpec *spec)
{
    if (!PyTuple_Check(obj)) {
        return 0;
    }
    Py_ssize_t count = spec->data.tuple_fixed.count;
    if (PyTuple_Size(obj) != count) {
        return 0;
    }
    CastingSpec **items = spec->data.tuple_fixed.items;
    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *item = PyTuple_GetItem(obj, i);
        if (item == NULL) {
            return -1;
        }
        int ok = validate_strict(item, items[i]);
        if (ok <= 0) {
            return ok;
        }
    }
    return 1;
}

static int
validate_set_like(PyObject *obj, const CastingSpec *item_spec, int is_frozen)
{
    int exact = is_frozen ? PyFrozenSet_Check(obj) : PySet_Check(obj);
    if (!exact) {
        return 0;
    }
    if (item_spec->kind == SPEC_ANY) {
        return 1;
    }

    PyObject *iter = PyObject_GetIter(obj);
    if (iter == NULL) {
        return -1;
    }
    PyObject *item = NULL;
    while ((item = PyIter_Next(iter)) != NULL) {
        int ok = validate_strict(item, item_spec);
        Py_DECREF(item);
        if (ok <= 0) {
            Py_DECREF(iter);
            return ok;
        }
    }
    Py_DECREF(iter);
    if (PyErr_Occurred()) {
        return -1;
    }
    return 1;
}

static int
validate_dict(PyObject *obj, const CastingSpec *spec)
{
    if (!PyDict_Check(obj)) {
        return 0;
    }
    const CastingSpec *key_spec = spec->data.dict.key;
    const CastingSpec *val_spec = spec->data.dict.value;
    if (key_spec->kind == SPEC_ANY && val_spec->kind == SPEC_ANY) {
        return 1;
    }

    PyObject *k = NULL;
    PyObject *v = NULL;
    Py_ssize_t pos = 0;
    while (PyDict_Next(obj, &pos, &k, &v)) {
        Py_INCREF(k);
        Py_INCREF(v);
        int ok = validate_strict(k, key_spec);
        if (ok > 0) {
            ok = validate_strict(v, val_spec);
        }
        Py_DECREF(k);
        Py_DECREF(v);
        if (ok <= 0) {
            return ok;
        }
    }
    return 1;
}

static int
validate_union(PyObject *obj, const CastingSpec *spec)
{
    Py_ssize_t count = spec->data.union_.count;
    CastingSpec **items = spec->data.union_.items;
    for (Py_ssize_t i = 0; i < count; i++) {
        int ok = validate_strict(obj, items[i]);
        if (ok != 0) {
            return ok;
        }
    }
    return 0;
}

static int
validate_dataclass(PyObject *obj, const CastingSpec *spec)
{
    PyObject *cls = spec->data.dataclass.cls;
    const CastingField *fields = spec->data.dataclass.fields;
    Py_ssize_t count = spec->data.dataclass.count;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst < 0) {
        return -1;
    }
    if (is_inst) {
        for (Py_ssize_t i = 0; i < count; i++) {
            PyObject *attr = PyObject_GetAttr(obj, fields[i].name);
            if (attr == NULL) {
                if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
                    PyErr_Clear();
                    return 0;
                }
                return -1;
            }
            int ok = validate_strict(attr, fields[i].spec);
            Py_DECREF(attr);
            if (ok <= 0) {
                return ok;
            }
        }
        return 1;
    }

    return 0;
}

int
casting_literal_matches(PyObject *obj, const CastingSpec *spec)
{
    Py_ssize_t count = spec->data.literal.count;
    PyObject **values = spec->data.literal.values;
    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *choice = values[i];
        if (Py_TYPE(obj) != Py_TYPE(choice)) {
            continue;
        }
        if (obj == choice) {
            return 1;
        }
        int eq = PyObject_RichCompareBool(obj, choice, Py_EQ);
        if (eq != 0) {
            return eq;
        }
    }
    return 0;
}

static int
validate_typeddict(PyObject *obj, const CastingSpec *spec)
{
    if (!PyDict_Check(obj)) {
        return 0;
    }
    const CastingTypedDictField *fields = spec->data.typeddict.fields;
    Py_ssize_t count = spec->data.typeddict.count;

    /* First precedence: reject unexpected keys in strict mode (IGNORE_EXTRA_KEYS off). */
    PyObject *k = NULL;
    PyObject *v = NULL;
    Py_ssize_t pos = 0;
    while (PyDict_Next(obj, &pos, &k, &v)) {
        Py_INCREF(k);
        int found = 0;
        for (Py_ssize_t i = 0; i < count; i++) {
            int eq = PyObject_RichCompareBool(k, fields[i].name, Py_EQ);
            if (eq < 0) {
                Py_DECREF(k);
                return -1;
            }
            if (eq) {
                found = 1;
                break;
            }
        }
        Py_DECREF(k);
        if (!found) {
            return 0;
        }
    }

    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *item = PyDict_GetItemWithError(obj, fields[i].name);
        if (item == NULL) {
            if (PyErr_Occurred()) {
                return -1;
            }
            if (fields[i].required) {
                return 0;
            }
            continue;
        }
        Py_INCREF(item);
        int ok = validate_strict(item, fields[i].spec);
        Py_DECREF(item);
        if (ok <= 0) {
            return ok;
        }
    }
    return 1;
}

static int
validate_namedtuple(PyObject *obj, const CastingSpec *spec)
{
    PyObject *cls = spec->data.namedtuple.cls;
    const CastingField *fields = spec->data.namedtuple.fields;
    Py_ssize_t count = spec->data.namedtuple.count;

    int is_inst = PyObject_IsInstance(obj, cls);
    if (is_inst <= 0) {
        return is_inst;
    }
    if (!PyTuple_Check(obj) || PyTuple_Size(obj) != count) {
        return 0;
    }
    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *item = PyTuple_GetItem(obj, i);
        if (item == NULL) {
            return -1;
        }
        int ok = validate_strict(item, fields[i].spec);
        if (ok <= 0) {
            return ok;
        }
    }
    return 1;
}

static int
validate_strict(PyObject *obj, const CastingSpec *spec)
{
    if (Py_EnterRecursiveCall(" while validating obj")) {
        return -1;
    }

    int result = 0;
    switch (spec->kind) {
        case SPEC_ANY:
            result = 1;
            break;
        case SPEC_NONE:
            result = (obj == Py_None);
            break;
        case SPEC_BOOL:
            result = casting_is_bool(obj);
            break;
        case SPEC_INT:
            result = PyLong_Check(obj) && !casting_is_bool(obj);
            break;
        case SPEC_FLOAT:
            result = PyFloat_Check(obj);
            break;
        case SPEC_STR:
            result = PyUnicode_Check(obj);
            break;
        case SPEC_BYTES:
            result = PyBytes_Check(obj);
            break;
        case SPEC_BYTEARRAY:
            result = PyByteArray_Check(obj);
            break;
        case SPEC_COMPLEX:
            result = PyComplex_Check(obj);
            break;
        case SPEC_LIST:
            result = validate_list(obj, spec);
            break;
        case SPEC_TUPLE_VAR:
            result = validate_tuple_var(obj, spec);
            break;
        case SPEC_TUPLE_FIXED:
            result = validate_tuple_fixed(obj, spec);
            break;
        case SPEC_SET:
            result = validate_set_like(obj, spec->data.set.item, 0);
            break;
        case SPEC_FROZENSET:
            result = validate_set_like(obj, spec->data.frozenset.item, 1);
            break;
        case SPEC_DICT:
            result = validate_dict(obj, spec);
            break;
        case SPEC_UNION:
            result = validate_union(obj, spec);
            break;
        case SPEC_DATACLASS:
            result = validate_dataclass(obj, spec);
            break;
        case SPEC_LITERAL:
            result = casting_literal_matches(obj, spec);
            break;
        case SPEC_ENUM:
            result = PyObject_IsInstance(obj, spec->data.enum_.cls);
            break;
        case SPEC_TYPEDDICT:
            result = validate_typeddict(obj, spec);
            break;
        case SPEC_NAMEDTUPLE:
            result = validate_namedtuple(obj, spec);
            break;
        case SPEC_DECIMAL:
        case SPEC_UUID:
        case SPEC_PATH:
        case SPEC_DATETIME:
        case SPEC_TIME:
        case SPEC_TIMEDELTA:
            result = PyObject_IsInstance(obj, spec->data.stdlib.cls);
            break;
        case SPEC_DATE: {
            int is_date = PyObject_IsInstance(obj, spec->data.stdlib.cls);
            if (is_date <= 0) {
                result = is_date;
            } else {
                int is_dt = PyObject_IsInstance(obj, spec->data.stdlib.aux1);
                result = (is_dt < 0) ? -1 : !is_dt;
            }
            break;
        }
        case SPEC_CONSTRAINED: {
            int inner_ok = validate_strict(obj, spec->data.constrained.inner);
            if (inner_ok <= 0) {
                result = inner_ok;
            } else {
                result = casting_check_constraints(obj, spec, NULL);
            }
            break;
        }
        case SPEC_INSTANCE:
            result = PyObject_IsInstance(obj, spec->data.instance.cls);
            break;
    }

    Py_LeaveRecursiveCall();
    return result;
}

int
casting_validate_spec(PyObject *obj, const CastingSpec *spec, CastingRules rules)
{
    if (casting_rules_is_none(rules)) {
        return validate_strict(obj, spec);
    }

    PyObject *casted = casting_cast_spec(obj, spec, rules, NULL);
    if (casted != NULL) {
        Py_DECREF(casted);
        return 1;
    }
    if (PyErr_Occurred()) {
        return -1;
    }
    return 0;
}

PyObject *
casting_py_validate(PyObject *self, PyObject *args, PyObject *kwargs)
{
    (void)self;
    static char *kwlist[] = {"obj", "typ", "rules", NULL};
    PyObject *obj = NULL;
    PyObject *typ = NULL;
    PyObject *rules_obj = NULL;

    if (!PyArg_ParseTupleAndKeywords(
            args, kwargs, "OO|O:validate", kwlist, &obj, &typ, &rules_obj)) {
        return NULL;
    }

    CastingRules rules = CASTING_RULES_NONE;
    if (rules_obj != NULL) {
        if (casting_parse_rules(rules_obj, &rules) < 0) {
            return NULL;
        }
    }

    CastingSpec *spec = casting_resolve_spec(typ);
    if (spec == NULL) {
        return NULL;
    }

    int ok = casting_validate_spec(obj, spec, rules);
    Py_DECREF(spec);
    if (ok < 0) {
        return NULL;
    }
    return PyBool_FromLong(ok);
}
