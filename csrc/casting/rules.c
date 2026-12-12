#include "rules.h"

typedef struct {
    const char *name;
    CastingRules mask;
} CastingRuleEntry;

static const CastingRuleEntry g_rule_table[] = {
#define CASTING_RULE_ENTRY(name) {#name, {CASTING_BIT_LO(CASTING_BIT_##name), CASTING_BIT_HI(CASTING_BIT_##name)}},
    CASTING_RULE_LIST(CASTING_RULE_ENTRY)
#undef CASTING_RULE_ENTRY
};

static const CastingRuleEntry g_preset_table[] = {
    {"NONE", {CASTING_RULES_NONE_LO, CASTING_RULES_NONE_HI}},
    {"BASIC", {CASTING_RULES_BASIC_LO, CASTING_RULES_BASIC_HI}},
    {"EXTENDED", {CASTING_RULES_EXTENDED_LO, CASTING_RULES_EXTENDED_HI}},
    {"UNSAFE", {CASTING_RULES_UNSAFE_LO, CASTING_RULES_UNSAFE_HI}},
    {"ALL", {CASTING_RULES_ALL_LO, CASTING_RULES_ALL_HI}},
};

static PyObject *g_rule_type = NULL;

static PyObject *
rules_to_pylong(CastingRules rules)
{
    if (rules.hi == 0ULL) {
        return PyLong_FromUnsignedLongLong(rules.lo);
    }
    PyObject *hi_obj = PyLong_FromUnsignedLongLong(rules.hi);
    if (hi_obj == NULL) {
        return NULL;
    }
    PyObject *shift = PyLong_FromLong(64);
    if (shift == NULL) {
        Py_DECREF(hi_obj);
        return NULL;
    }
    PyObject *shifted = PyNumber_Lshift(hi_obj, shift);
    Py_DECREF(hi_obj);
    Py_DECREF(shift);
    if (shifted == NULL) {
        return NULL;
    }
    if (rules.lo == 0ULL) {
        return shifted;
    }
    PyObject *lo_obj = PyLong_FromUnsignedLongLong(rules.lo);
    if (lo_obj == NULL) {
        Py_DECREF(shifted);
        return NULL;
    }
    PyObject *res = PyNumber_Or(shifted, lo_obj);
    Py_DECREF(shifted);
    Py_DECREF(lo_obj);
    return res;
}

static int
pylong_to_rules(PyObject *obj, CastingRules *out)
{
    unsigned long long lo = PyLong_AsUnsignedLongLong(obj);
    if (lo != (unsigned long long)-1 || !PyErr_Occurred()) {
        out->lo = (uint64_t)lo;
        out->hi = 0ULL;
        return 0;
    }
    if (!PyErr_ExceptionMatches(PyExc_OverflowError)) {
        return -1;
    }
    PyErr_Clear();

    PyObject *zero = PyLong_FromLong(0);
    if (zero == NULL) {
        return -1;
    }
    int is_neg = PyObject_RichCompareBool(obj, zero, Py_LT);
    Py_DECREF(zero);
    if (is_neg < 0) {
        return -1;
    }
    if (is_neg) {
        PyErr_SetString(PyExc_ValueError, "Invalid rules bitmask: out of range");
        return -1;
    }

    PyObject *shift = PyLong_FromLong(64);
    if (shift == NULL) {
        return -1;
    }
    PyObject *hi_obj = PyNumber_Rshift(obj, shift);
    Py_DECREF(shift);
    if (hi_obj == NULL) {
        return -1;
    }
    unsigned long long hi = PyLong_AsUnsignedLongLong(hi_obj);
    Py_DECREF(hi_obj);
    if (hi == (unsigned long long)-1 && PyErr_Occurred()) {
        if (PyErr_ExceptionMatches(PyExc_OverflowError)) {
            PyErr_Clear();
            PyErr_SetString(PyExc_ValueError, "Invalid rules bitmask: out of range");
        }
        return -1;
    }

    PyObject *lo_mask = PyLong_FromUnsignedLongLong(~0ULL);
    if (lo_mask == NULL) {
        return -1;
    }
    PyObject *lo_obj = PyNumber_And(obj, lo_mask);
    Py_DECREF(lo_mask);
    if (lo_obj == NULL) {
        return -1;
    }
    lo = PyLong_AsUnsignedLongLong(lo_obj);
    Py_DECREF(lo_obj);
    if (lo == (unsigned long long)-1 && PyErr_Occurred()) {
        return -1;
    }

    out->lo = (uint64_t)lo;
    out->hi = (uint64_t)hi;
    return 0;
}

static int
parse_single_rule_int(PyObject *obj, CastingRules *out)
{
    if (obj == Py_True || obj == Py_False) {
        PyErr_SetString(PyExc_TypeError,
                        "rules must be a Rule, int bitmask, or iterable of Rules, not bool");
        return -1;
    }
    if (!PyLong_Check(obj)) {
        PyObject *type_name = PyObject_GetAttrString((PyObject *)Py_TYPE(obj), "__name__");
        if (type_name != NULL) {
            PyErr_Format(PyExc_TypeError,
                         "rule flag must be a Rule or int, got %S", type_name);
            Py_DECREF(type_name);
        } else {
            PyErr_Clear();
            PyErr_SetString(PyExc_TypeError, "rule flag must be a Rule or int");
        }
        return -1;
    }
    CastingRules val = CASTING_RULES_NONE;
    if (pylong_to_rules(obj, &val) < 0) {
        return -1;
    }
    if (!casting_rules_is_none(casting_rules_andnot(val, CASTING_RULES_VALID))) {
        if (val.hi != 0ULL) {
            PyErr_Format(PyExc_ValueError,
                         "Unknown rule bit(s) in mask: 0x%llx%016llx",
                         (unsigned long long)val.hi,
                         (unsigned long long)val.lo);
        } else {
            PyErr_Format(PyExc_ValueError,
                         "Unknown rule bit(s) in mask: 0x%llx",
                         (unsigned long long)val.lo);
        }
        return -1;
    }
    *out = val;
    return 0;
}

int
casting_parse_rules(PyObject *obj, CastingRules *out)
{
    if (obj == Py_True || obj == Py_False) {
        PyErr_SetString(PyExc_TypeError,
                        "rules must be a Rule, int bitmask, or iterable of Rules, not bool");
        return -1;
    }
    if (PyLong_Check(obj)) {
        return parse_single_rule_int(obj, out);
    }
    if (PyUnicode_Check(obj) || PyBytes_Check(obj) || PyByteArray_Check(obj)) {
        PyErr_SetString(PyExc_TypeError,
                        "rules must be a Rule, int bitmask, or iterable of Rules");
        return -1;
    }

    PyObject *iter = PyObject_GetIter(obj);
    if (iter == NULL) {
        if (PyErr_ExceptionMatches(PyExc_TypeError)) {
            PyErr_Clear();
            PyErr_SetString(PyExc_TypeError,
                            "rules must be a Rule, int bitmask, or iterable of Rules");
        }
        return -1;
    }

    CastingRules combined = CASTING_RULES_NONE;
    PyObject *item = NULL;
    while ((item = PyIter_Next(iter)) != NULL) {
        CastingRules flag = CASTING_RULES_NONE;
        int rc = parse_single_rule_int(item, &flag);
        Py_DECREF(item);
        if (rc < 0) {
            Py_DECREF(iter);
            return -1;
        }
        combined = casting_rules_or(combined, flag);
    }
    Py_DECREF(iter);
    if (PyErr_Occurred()) {
        return -1;
    }

    *out = combined;
    return 0;
}

PyObject *
casting_rules_to_py(CastingRules rules)
{
    PyObject *raw = rules_to_pylong(rules);
    if (raw == NULL) {
        return NULL;
    }
    if (g_rule_type == NULL) {
        return raw;
    }
    PyObject *wrapped = PyObject_CallFunctionObjArgs(g_rule_type, raw, NULL);
    Py_DECREF(raw);
    return wrapped;
}

PyObject *
casting_rules_to_names(CastingRules rules)
{
    Py_ssize_t count = 0;
    for (Py_ssize_t i = 0; i < CASTING_RULE_COUNT; i++) {
        if (casting_rules_any(rules, g_rule_table[i].mask)) {
            count++;
        }
    }

    PyObject *tuple = PyTuple_New(count);
    if (tuple == NULL) {
        return NULL;
    }

    Py_ssize_t idx = 0;
    for (Py_ssize_t i = 0; i < CASTING_RULE_COUNT; i++) {
        if (casting_rules_any(rules, g_rule_table[i].mask)) {
            PyObject *name = PyUnicode_FromString(g_rule_table[i].name);
            if (name == NULL) {
                Py_DECREF(tuple);
                return NULL;
            }
            PyTuple_SetItem(tuple, idx++, name);
        }
    }
    return tuple;
}

PyObject *
casting_rules_format_repr(CastingRules rules)
{
    Py_ssize_t num_presets = (Py_ssize_t)(sizeof(g_preset_table) / sizeof(g_preset_table[0]));
    for (Py_ssize_t i = 0; i < num_presets; i++) {
        if (casting_rules_eq(rules, g_preset_table[i].mask)) {
            return PyUnicode_FromFormat("Rule.%s", g_preset_table[i].name);
        }
    }

    PyObject *parts = PyList_New(0);
    if (parts == NULL) {
        return NULL;
    }

    /* Greedily factor out additive presets (largest first) before individual bits. */
    static const CastingRuleEntry decompose_presets[] = {
        {"ALL", {CASTING_RULES_ALL_LO, CASTING_RULES_ALL_HI}},
        {"EXTENDED", {CASTING_RULES_EXTENDED_LO, CASTING_RULES_EXTENDED_HI}},
        {"BASIC", {CASTING_RULES_BASIC_LO, CASTING_RULES_BASIC_HI}},
        {"UNSAFE", {CASTING_RULES_UNSAFE_LO, CASTING_RULES_UNSAFE_HI}},
    };
    CastingRules remaining = rules;
    Py_ssize_t num_decomp = (Py_ssize_t)(sizeof(decompose_presets) / sizeof(decompose_presets[0]));
    for (Py_ssize_t i = 0; i < num_decomp; i++) {
        CastingRules mask = decompose_presets[i].mask;
        if (casting_rules_has_all(remaining, mask)) {
            PyObject *part = PyUnicode_FromFormat("Rule.%s", decompose_presets[i].name);
            if (part == NULL) {
                Py_DECREF(parts);
                return NULL;
            }
            if (PyList_Append(parts, part) < 0) {
                Py_DECREF(part);
                Py_DECREF(parts);
                return NULL;
            }
            Py_DECREF(part);
            remaining = casting_rules_andnot(remaining, mask);
        }
    }

    for (Py_ssize_t i = 0; i < CASTING_RULE_COUNT; i++) {
        if (casting_rules_any(remaining, g_rule_table[i].mask)) {
            PyObject *part = PyUnicode_FromFormat("Rule.%s", g_rule_table[i].name);
            if (part == NULL) {
                Py_DECREF(parts);
                return NULL;
            }
            if (PyList_Append(parts, part) < 0) {
                Py_DECREF(part);
                Py_DECREF(parts);
                return NULL;
            }
            Py_DECREF(part);
        }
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

PyObject *
casting_py_set_rule_type(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyCallable_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "rule_type must be callable");
        return NULL;
    }
    Py_XINCREF(arg);
    Py_XDECREF(g_rule_type);
    g_rule_type = arg;
    Py_RETURN_NONE;
}

int
casting_rules_init(PyObject *module)
{
    PyObject *defs = PyDict_New();
    if (defs == NULL) {
        return -1;
    }

    for (Py_ssize_t i = 0; i < CASTING_RULE_COUNT; i++) {
        PyObject *val = rules_to_pylong(g_rule_table[i].mask);
        if (val == NULL) {
            Py_DECREF(defs);
            return -1;
        }
        if (PyDict_SetItemString(defs, g_rule_table[i].name, val) < 0) {
            Py_DECREF(val);
            Py_DECREF(defs);
            return -1;
        }
        Py_DECREF(val);
    }

    Py_ssize_t num_presets = (Py_ssize_t)(sizeof(g_preset_table) / sizeof(g_preset_table[0]));
    for (Py_ssize_t i = 0; i < num_presets; i++) {
        PyObject *val = rules_to_pylong(g_preset_table[i].mask);
        if (val == NULL) {
            Py_DECREF(defs);
            return -1;
        }
        if (PyDict_SetItemString(defs, g_preset_table[i].name, val) < 0) {
            Py_DECREF(val);
            Py_DECREF(defs);
            return -1;
        }
        Py_DECREF(val);
    }

    if (PyModule_AddObject(module, "_RULE_DEFS", defs) < 0) {
        Py_DECREF(defs);
        return -1;
    }
    return 0;
}
