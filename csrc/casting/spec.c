#include "spec.h"

#define CASTING_SPEC_CACHE_MAX 4096

PyObject *CastingSpec_Type = NULL;
PyObject *CastingValidationError = NULL;
PyObject *CastingMappingABC = NULL;

static PyObject *g_spec_cache = NULL;
static PyObject *g_spec_compiler = NULL;
static PyObject *g_str_args = NULL;

static int
spec_traverse(PyObject *obj, visitproc visit, void *arg)
{
    CastingSpec *self = (CastingSpec *)obj;
    Py_VISIT(Py_TYPE(obj));
    switch (self->kind) {
        case SPEC_LIST:
            Py_VISIT(self->data.list.item);
            break;
        case SPEC_TUPLE_VAR:
            Py_VISIT(self->data.tuple_var.item);
            break;
        case SPEC_TUPLE_FIXED:
            if (self->data.tuple_fixed.items != NULL) {
                for (Py_ssize_t i = 0; i < self->data.tuple_fixed.count; i++) {
                    Py_VISIT(self->data.tuple_fixed.items[i]);
                }
            }
            break;
        case SPEC_SET:
            Py_VISIT(self->data.set.item);
            break;
        case SPEC_FROZENSET:
            Py_VISIT(self->data.frozenset.item);
            break;
        case SPEC_DICT:
            Py_VISIT(self->data.dict.key);
            Py_VISIT(self->data.dict.value);
            break;
        case SPEC_UNION:
            if (self->data.union_.items != NULL) {
                for (Py_ssize_t i = 0; i < self->data.union_.count; i++) {
                    Py_VISIT(self->data.union_.items[i]);
                }
            }
            break;
        case SPEC_DATACLASS:
            Py_VISIT(self->data.dataclass.cls);
            if (self->data.dataclass.fields != NULL) {
                for (Py_ssize_t i = 0; i < self->data.dataclass.count; i++) {
                    Py_VISIT(self->data.dataclass.fields[i].name);
                    Py_VISIT(self->data.dataclass.fields[i].spec);
                }
            }
            break;
        case SPEC_LITERAL:
            if (self->data.literal.values != NULL) {
                for (Py_ssize_t i = 0; i < self->data.literal.count; i++) {
                    Py_VISIT(self->data.literal.values[i]);
                }
            }
            break;
        case SPEC_ENUM:
            Py_VISIT(self->data.enum_.cls);
            Py_VISIT(self->data.enum_.value_spec);
            break;
        case SPEC_TYPEDDICT:
            Py_VISIT(self->data.typeddict.cls);
            if (self->data.typeddict.fields != NULL) {
                for (Py_ssize_t i = 0; i < self->data.typeddict.count; i++) {
                    Py_VISIT(self->data.typeddict.fields[i].name);
                    Py_VISIT(self->data.typeddict.fields[i].spec);
                }
            }
            break;
        case SPEC_NAMEDTUPLE:
            Py_VISIT(self->data.namedtuple.cls);
            if (self->data.namedtuple.fields != NULL) {
                for (Py_ssize_t i = 0; i < self->data.namedtuple.count; i++) {
                    Py_VISIT(self->data.namedtuple.fields[i].name);
                    Py_VISIT(self->data.namedtuple.fields[i].spec);
                }
            }
            break;
        case SPEC_DECIMAL:
        case SPEC_UUID:
        case SPEC_PATH:
        case SPEC_DATETIME:
        case SPEC_DATE:
        case SPEC_TIME:
        case SPEC_TIMEDELTA:
            Py_VISIT(self->data.stdlib.cls);
            Py_VISIT(self->data.stdlib.aux1);
            Py_VISIT(self->data.stdlib.aux2);
            break;
        case SPEC_CONSTRAINED:
            Py_VISIT(self->data.constrained.inner);
            Py_VISIT(self->data.constrained.gt);
            Py_VISIT(self->data.constrained.ge);
            Py_VISIT(self->data.constrained.lt);
            Py_VISIT(self->data.constrained.le);
            if (self->data.constrained.patterns != NULL) {
                for (Py_ssize_t i = 0; i < self->data.constrained.pattern_count; i++) {
                    Py_VISIT(self->data.constrained.patterns[i].fn);
                    Py_VISIT(self->data.constrained.patterns[i].src);
                }
            }
            if (self->data.constrained.predicates != NULL) {
                for (Py_ssize_t i = 0; i < self->data.constrained.pred_count; i++) {
                    Py_VISIT(self->data.constrained.predicates[i]);
                }
            }
            break;
        case SPEC_INSTANCE:
            Py_VISIT(self->data.instance.cls);
            break;
        default:
            break;
    }
    return 0;
}

static int
spec_clear(PyObject *obj)
{
    CastingSpec *self = (CastingSpec *)obj;
    switch (self->kind) {
        case SPEC_LIST:
            Py_CLEAR(self->data.list.item);
            break;
        case SPEC_TUPLE_VAR:
            Py_CLEAR(self->data.tuple_var.item);
            break;
        case SPEC_TUPLE_FIXED:
            if (self->data.tuple_fixed.items != NULL) {
                for (Py_ssize_t i = 0; i < self->data.tuple_fixed.count; i++) {
                    Py_CLEAR(self->data.tuple_fixed.items[i]);
                }
            }
            break;
        case SPEC_SET:
            Py_CLEAR(self->data.set.item);
            break;
        case SPEC_FROZENSET:
            Py_CLEAR(self->data.frozenset.item);
            break;
        case SPEC_DICT:
            Py_CLEAR(self->data.dict.key);
            Py_CLEAR(self->data.dict.value);
            break;
        case SPEC_UNION:
            if (self->data.union_.items != NULL) {
                for (Py_ssize_t i = 0; i < self->data.union_.count; i++) {
                    Py_CLEAR(self->data.union_.items[i]);
                }
            }
            break;
        case SPEC_DATACLASS:
            Py_CLEAR(self->data.dataclass.cls);
            if (self->data.dataclass.fields != NULL) {
                for (Py_ssize_t i = 0; i < self->data.dataclass.count; i++) {
                    Py_CLEAR(self->data.dataclass.fields[i].name);
                    Py_CLEAR(self->data.dataclass.fields[i].spec);
                }
            }
            break;
        case SPEC_LITERAL:
            if (self->data.literal.values != NULL) {
                for (Py_ssize_t i = 0; i < self->data.literal.count; i++) {
                    Py_CLEAR(self->data.literal.values[i]);
                }
            }
            break;
        case SPEC_ENUM:
            Py_CLEAR(self->data.enum_.cls);
            Py_CLEAR(self->data.enum_.value_spec);
            break;
        case SPEC_TYPEDDICT:
            Py_CLEAR(self->data.typeddict.cls);
            if (self->data.typeddict.fields != NULL) {
                for (Py_ssize_t i = 0; i < self->data.typeddict.count; i++) {
                    Py_CLEAR(self->data.typeddict.fields[i].name);
                    Py_CLEAR(self->data.typeddict.fields[i].spec);
                }
            }
            break;
        case SPEC_NAMEDTUPLE:
            Py_CLEAR(self->data.namedtuple.cls);
            if (self->data.namedtuple.fields != NULL) {
                for (Py_ssize_t i = 0; i < self->data.namedtuple.count; i++) {
                    Py_CLEAR(self->data.namedtuple.fields[i].name);
                    Py_CLEAR(self->data.namedtuple.fields[i].spec);
                }
            }
            break;
        case SPEC_DECIMAL:
        case SPEC_UUID:
        case SPEC_PATH:
        case SPEC_DATETIME:
        case SPEC_DATE:
        case SPEC_TIME:
        case SPEC_TIMEDELTA:
            Py_CLEAR(self->data.stdlib.cls);
            Py_CLEAR(self->data.stdlib.aux1);
            Py_CLEAR(self->data.stdlib.aux2);
            break;
        case SPEC_CONSTRAINED:
            Py_CLEAR(self->data.constrained.inner);
            Py_CLEAR(self->data.constrained.gt);
            Py_CLEAR(self->data.constrained.ge);
            Py_CLEAR(self->data.constrained.lt);
            Py_CLEAR(self->data.constrained.le);
            if (self->data.constrained.patterns != NULL) {
                for (Py_ssize_t i = 0; i < self->data.constrained.pattern_count; i++) {
                    Py_CLEAR(self->data.constrained.patterns[i].fn);
                    Py_CLEAR(self->data.constrained.patterns[i].src);
                }
            }
            if (self->data.constrained.predicates != NULL) {
                for (Py_ssize_t i = 0; i < self->data.constrained.pred_count; i++) {
                    Py_CLEAR(self->data.constrained.predicates[i]);
                }
            }
            break;
        case SPEC_INSTANCE:
            Py_CLEAR(self->data.instance.cls);
            break;
        default:
            break;
    }
    return 0;
}

static void
spec_dealloc(PyObject *obj)
{
    CastingSpec *self = (CastingSpec *)obj;
    PyObject_GC_UnTrack(obj);
    spec_clear(obj);

    switch (self->kind) {
        case SPEC_TUPLE_FIXED:
            PyMem_Free(self->data.tuple_fixed.items);
            self->data.tuple_fixed.items = NULL;
            self->data.tuple_fixed.count = 0;
            break;
        case SPEC_UNION:
            PyMem_Free(self->data.union_.items);
            self->data.union_.items = NULL;
            self->data.union_.count = 0;
            break;
        case SPEC_DATACLASS:
            PyMem_Free(self->data.dataclass.fields);
            self->data.dataclass.fields = NULL;
            self->data.dataclass.count = 0;
            break;
        case SPEC_LITERAL:
            PyMem_Free(self->data.literal.values);
            self->data.literal.values = NULL;
            self->data.literal.count = 0;
            break;
        case SPEC_TYPEDDICT:
            PyMem_Free(self->data.typeddict.fields);
            self->data.typeddict.fields = NULL;
            self->data.typeddict.count = 0;
            break;
        case SPEC_NAMEDTUPLE:
            PyMem_Free(self->data.namedtuple.fields);
            self->data.namedtuple.fields = NULL;
            self->data.namedtuple.count = 0;
            break;
        case SPEC_CONSTRAINED:
            PyMem_Free(self->data.constrained.patterns);
            self->data.constrained.patterns = NULL;
            self->data.constrained.pattern_count = 0;
            PyMem_Free(self->data.constrained.predicates);
            self->data.constrained.predicates = NULL;
            self->data.constrained.pred_count = 0;
            break;
        default:
            break;
    }

    PyTypeObject *tp = Py_TYPE(obj);
    freefunc free_fn = (freefunc)PyType_GetSlot(tp, Py_tp_free);
    free_fn(obj);
    Py_DECREF(tp);
}

static PyType_Slot spec_type_slots[] = {
    {Py_tp_dealloc, spec_dealloc},
    {Py_tp_traverse, spec_traverse},
    {Py_tp_clear, spec_clear},
    {0, NULL},
};

static PyType_Spec spec_type_spec = {
    .name = "nanotape.casting._core.Spec",
    .basicsize = sizeof(CastingSpec),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC,
    .slots = spec_type_slots,
};

static CastingSpec *
spec_alloc(SpecKind kind)
{
    PyTypeObject *tp = (PyTypeObject *)CastingSpec_Type;
    allocfunc alloc_fn = (allocfunc)PyType_GetSlot(tp, Py_tp_alloc);
    CastingSpec *spec = (CastingSpec *)alloc_fn(tp, 0);
    if (spec == NULL) {
        return NULL;
    }
    spec->kind = kind;
    return spec;
}

static int
is_spec_object(PyObject *obj)
{
    return PyObject_TypeCheck(obj, (PyTypeObject *)CastingSpec_Type);
}

int
casting_spec_init(PyObject *module)
{
    CastingSpec_Type = PyType_FromSpec(&spec_type_spec);
    if (CastingSpec_Type == NULL) {
        return -1;
    }
    if (PyModule_AddObject(module, "Spec", CastingSpec_Type) < 0) {
        Py_CLEAR(CastingSpec_Type);
        return -1;
    }
    Py_INCREF(CastingSpec_Type);

    CastingValidationError = PyErr_NewException(
        "nanotape.casting.ValidationError", PyExc_ValueError, NULL
    );
    if (CastingValidationError == NULL) {
        return -1;
    }
    if (PyModule_AddObject(module, "ValidationError", CastingValidationError) < 0) {
        Py_CLEAR(CastingValidationError);
        return -1;
    }
    Py_INCREF(CastingValidationError);

    g_spec_cache = PyDict_New();
    if (g_spec_cache == NULL) {
        return -1;
    }

    g_str_args = PyUnicode_InternFromString("__args__");
    if (g_str_args == NULL) {
        return -1;
    }

    PyObject *abc_mod = PyImport_ImportModule("collections.abc");
    if (abc_mod == NULL) {
        return -1;
    }
    CastingMappingABC = PyObject_GetAttrString(abc_mod, "Mapping");
    Py_DECREF(abc_mod);
    if (CastingMappingABC == NULL) {
        return -1;
    }

    /* Export SpecKind integer constants for spec.py. */
    if (PyModule_AddIntConstant(module, "SPEC_ANY", SPEC_ANY) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_NONE", SPEC_NONE) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_BOOL", SPEC_BOOL) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_INT", SPEC_INT) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_FLOAT", SPEC_FLOAT) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_STR", SPEC_STR) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_BYTES", SPEC_BYTES) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_BYTEARRAY", SPEC_BYTEARRAY) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_COMPLEX", SPEC_COMPLEX) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_DECIMAL", SPEC_DECIMAL) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_UUID", SPEC_UUID) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_PATH", SPEC_PATH) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_DATETIME", SPEC_DATETIME) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_DATE", SPEC_DATE) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_TIME", SPEC_TIME) < 0 ||
        PyModule_AddIntConstant(module, "SPEC_TIMEDELTA", SPEC_TIMEDELTA) < 0) {
        return -1;
    }

    return 0;
}

PyObject *
casting_py_set_compiler(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyCallable_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "compiler must be callable");
        return NULL;
    }
    Py_XDECREF(g_spec_compiler);
    Py_INCREF(arg);
    g_spec_compiler = arg;
    PyDict_Clear(g_spec_cache);
    Py_RETURN_NONE;
}

PyObject *
casting_py_spec_primitive(PyObject *self, PyObject *arg)
{
    (void)self;
    long kind = PyLong_AsLong(arg);
    if (kind == -1 && PyErr_Occurred()) {
        return NULL;
    }
    if (kind < SPEC_ANY || kind > SPEC_COMPLEX) {
        PyErr_SetString(PyExc_ValueError, "invalid primitive spec kind");
        return NULL;
    }
    return (PyObject *)spec_alloc((SpecKind)kind);
}

PyObject *
casting_py_spec_list(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!is_spec_object(arg)) {
        PyErr_SetString(PyExc_TypeError, "list item must be a Spec");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_LIST);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.list.item = (CastingSpec *)arg;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_tuple_var(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!is_spec_object(arg)) {
        PyErr_SetString(PyExc_TypeError, "tuple item must be a Spec");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_TUPLE_VAR);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.tuple_var.item = (CastingSpec *)arg;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_tuple_fixed(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyTuple_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "tuple items must be a tuple of Spec");
        return NULL;
    }
    Py_ssize_t count = PyTuple_Size(arg);
    CastingSpec **items = NULL;
    if (count > 0) {
        items = PyMem_Malloc((size_t)count * sizeof(CastingSpec *));
        if (items == NULL) {
            return PyErr_NoMemory();
        }
        for (Py_ssize_t i = 0; i < count; i++) {
            PyObject *item = PyTuple_GetItem(arg, i);
            if (!is_spec_object(item)) {
                for (Py_ssize_t j = 0; j < i; j++) {
                    Py_DECREF(items[j]);
                }
                PyMem_Free(items);
                PyErr_SetString(PyExc_TypeError, "tuple items must be Spec");
                return NULL;
            }
            Py_INCREF(item);
            items[i] = (CastingSpec *)item;
        }
    }

    CastingSpec *spec = spec_alloc(SPEC_TUPLE_FIXED);
    if (spec == NULL) {
        for (Py_ssize_t i = 0; i < count; i++) {
            Py_DECREF(items[i]);
        }
        PyMem_Free(items);
        return NULL;
    }
    spec->data.tuple_fixed.items = items;
    spec->data.tuple_fixed.count = count;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_set(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!is_spec_object(arg)) {
        PyErr_SetString(PyExc_TypeError, "set item must be a Spec");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_SET);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.set.item = (CastingSpec *)arg;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_frozenset(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!is_spec_object(arg)) {
        PyErr_SetString(PyExc_TypeError, "frozenset item must be a Spec");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_FROZENSET);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.frozenset.item = (CastingSpec *)arg;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_dict(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *key_obj = NULL;
    PyObject *val_obj = NULL;
    if (!PyArg_ParseTuple(args, "OO", &key_obj, &val_obj)) {
        return NULL;
    }
    if (!is_spec_object(key_obj) || !is_spec_object(val_obj)) {
        PyErr_SetString(PyExc_TypeError, "dict key and value must be Spec");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_DICT);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(key_obj);
    Py_INCREF(val_obj);
    spec->data.dict.key = (CastingSpec *)key_obj;
    spec->data.dict.value = (CastingSpec *)val_obj;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_union(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyTuple_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "union items must be a tuple of Spec");
        return NULL;
    }
    Py_ssize_t count = PyTuple_Size(arg);
    if (count <= 0) {
        PyErr_SetString(PyExc_ValueError, "union must have at least one item");
        return NULL;
    }

    CastingSpec **items = PyMem_Malloc((size_t)count * sizeof(CastingSpec *));
    if (items == NULL) {
        return PyErr_NoMemory();
    }
    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *item = PyTuple_GetItem(arg, i);
        if (!is_spec_object(item)) {
            for (Py_ssize_t j = 0; j < i; j++) {
                Py_DECREF(items[j]);
            }
            PyMem_Free(items);
            PyErr_SetString(PyExc_TypeError, "union items must be Spec");
            return NULL;
        }
        Py_INCREF(item);
        items[i] = (CastingSpec *)item;
    }

    CastingSpec *spec = spec_alloc(SPEC_UNION);
    if (spec == NULL) {
        for (Py_ssize_t i = 0; i < count; i++) {
            Py_DECREF(items[i]);
        }
        PyMem_Free(items);
        return NULL;
    }
    spec->data.union_.items = items;
    spec->data.union_.count = count;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_dataclass_new(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "dataclass typ must be a type");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_DATACLASS);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.dataclass.cls = arg;
    spec->data.dataclass.fields = NULL;
    spec->data.dataclass.count = 0;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_dataclass_set_fields(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *spec_obj = NULL;
    PyObject *fields_tuple = NULL;
    if (!PyArg_ParseTuple(args, "OO", &spec_obj, &fields_tuple)) {
        return NULL;
    }
    if (!is_spec_object(spec_obj) || ((CastingSpec *)spec_obj)->kind != SPEC_DATACLASS) {
        PyErr_SetString(PyExc_TypeError, "first argument must be a dataclass Spec");
        return NULL;
    }
    if (!PyTuple_Check(fields_tuple)) {
        PyErr_SetString(PyExc_TypeError, "fields must be a tuple");
        return NULL;
    }

    CastingSpec *spec = (CastingSpec *)spec_obj;
    Py_ssize_t count = PyTuple_Size(fields_tuple);
    CastingField *fields = NULL;
    if (count > 0) {
        fields = PyMem_Malloc((size_t)count * sizeof(CastingField));
        if (fields == NULL) {
            return PyErr_NoMemory();
        }
    }

    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *entry = PyTuple_GetItem(fields_tuple, i);
        PyObject *name = NULL;
        PyObject *field_spec = NULL;
        int has_default = 0;
        int kw_only = 0;
        if (!PyTuple_Check(entry) ||
            !PyArg_ParseTuple(entry, "OOpp", &name, &field_spec, &has_default, &kw_only) ||
            !PyUnicode_Check(name) ||
            !is_spec_object(field_spec)) {
            if (!PyErr_Occurred()) {
                PyErr_SetString(PyExc_TypeError,
                                "field entry must be (str, Spec, bool, bool)");
            }
            for (Py_ssize_t j = 0; j < i; j++) {
                Py_DECREF(fields[j].name);
                Py_DECREF(fields[j].spec);
            }
            PyMem_Free(fields);
            return NULL;
        }
        Py_INCREF(name);
        Py_INCREF(field_spec);
        fields[i].name = name;
        fields[i].spec = (CastingSpec *)field_spec;
        fields[i].has_default = has_default;
        fields[i].kw_only = kw_only;
    }

    if (spec->data.dataclass.fields != NULL) {
        for (Py_ssize_t i = 0; i < spec->data.dataclass.count; i++) {
            Py_DECREF(spec->data.dataclass.fields[i].name);
            Py_DECREF(spec->data.dataclass.fields[i].spec);
        }
        PyMem_Free(spec->data.dataclass.fields);
    }
    spec->data.dataclass.fields = fields;
    spec->data.dataclass.count = count;
    Py_RETURN_NONE;
}

PyObject *
casting_py_spec_literal(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyTuple_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "literal values must be a tuple");
        return NULL;
    }
    Py_ssize_t count = PyTuple_Size(arg);
    if (count <= 0) {
        PyErr_SetString(PyExc_ValueError, "literal must have at least one value");
        return NULL;
    }

    PyObject **values = PyMem_Malloc((size_t)count * sizeof(PyObject *));
    if (values == NULL) {
        return PyErr_NoMemory();
    }
    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *item = PyTuple_GetItem(arg, i);
        Py_INCREF(item);
        values[i] = item;
    }

    CastingSpec *spec = spec_alloc(SPEC_LITERAL);
    if (spec == NULL) {
        for (Py_ssize_t i = 0; i < count; i++) {
            Py_DECREF(values[i]);
        }
        PyMem_Free(values);
        return NULL;
    }
    spec->data.literal.values = values;
    spec->data.literal.count = count;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_enum(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *cls = NULL;
    PyObject *value_spec = NULL;
    if (!PyArg_ParseTuple(args, "O|O", &cls, &value_spec)) {
        return NULL;
    }
    if (!PyType_Check(cls)) {
        PyErr_SetString(PyExc_TypeError, "enum typ must be a type");
        return NULL;
    }
    if (value_spec == Py_None) {
        value_spec = NULL;
    }
    if (value_spec != NULL && !is_spec_object(value_spec)) {
        PyErr_SetString(PyExc_TypeError, "enum value_spec must be a Spec or None");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_ENUM);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(cls);
    Py_XINCREF(value_spec);
    spec->data.enum_.cls = cls;
    spec->data.enum_.value_spec = (CastingSpec *)value_spec;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_typeddict_new(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "TypedDict typ must be a type");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_TYPEDDICT);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.typeddict.cls = arg;
    spec->data.typeddict.fields = NULL;
    spec->data.typeddict.count = 0;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_typeddict_set_fields(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *spec_obj = NULL;
    PyObject *fields_tuple = NULL;
    if (!PyArg_ParseTuple(args, "OO", &spec_obj, &fields_tuple)) {
        return NULL;
    }
    if (!is_spec_object(spec_obj) || ((CastingSpec *)spec_obj)->kind != SPEC_TYPEDDICT) {
        PyErr_SetString(PyExc_TypeError, "first argument must be a TypedDict Spec");
        return NULL;
    }
    if (!PyTuple_Check(fields_tuple)) {
        PyErr_SetString(PyExc_TypeError, "fields must be a tuple");
        return NULL;
    }

    CastingSpec *spec = (CastingSpec *)spec_obj;
    Py_ssize_t count = PyTuple_Size(fields_tuple);
    CastingTypedDictField *fields = NULL;
    if (count > 0) {
        fields = PyMem_Malloc((size_t)count * sizeof(CastingTypedDictField));
        if (fields == NULL) {
            return PyErr_NoMemory();
        }
    }

    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *entry = PyTuple_GetItem(fields_tuple, i);
        PyObject *name = NULL;
        PyObject *field_spec = NULL;
        int required = 0;
        if (!PyTuple_Check(entry) ||
            !PyArg_ParseTuple(entry, "OOp", &name, &field_spec, &required) ||
            !PyUnicode_Check(name) ||
            !is_spec_object(field_spec)) {
            if (!PyErr_Occurred()) {
                PyErr_SetString(PyExc_TypeError,
                                "TypedDict field entry must be (str, Spec, bool)");
            }
            for (Py_ssize_t j = 0; j < i; j++) {
                Py_DECREF(fields[j].name);
                Py_DECREF(fields[j].spec);
            }
            PyMem_Free(fields);
            return NULL;
        }
        Py_INCREF(name);
        Py_INCREF(field_spec);
        fields[i].name = name;
        fields[i].spec = (CastingSpec *)field_spec;
        fields[i].required = required;
    }

    if (spec->data.typeddict.fields != NULL) {
        for (Py_ssize_t i = 0; i < spec->data.typeddict.count; i++) {
            Py_DECREF(spec->data.typeddict.fields[i].name);
            Py_DECREF(spec->data.typeddict.fields[i].spec);
        }
        PyMem_Free(spec->data.typeddict.fields);
    }
    spec->data.typeddict.fields = fields;
    spec->data.typeddict.count = count;
    Py_RETURN_NONE;
}

PyObject *
casting_py_spec_namedtuple_new(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "NamedTuple typ must be a type");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_NAMEDTUPLE);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.namedtuple.cls = arg;
    spec->data.namedtuple.fields = NULL;
    spec->data.namedtuple.count = 0;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_namedtuple_set_fields(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *spec_obj = NULL;
    PyObject *fields_tuple = NULL;
    if (!PyArg_ParseTuple(args, "OO", &spec_obj, &fields_tuple)) {
        return NULL;
    }
    if (!is_spec_object(spec_obj) || ((CastingSpec *)spec_obj)->kind != SPEC_NAMEDTUPLE) {
        PyErr_SetString(PyExc_TypeError, "first argument must be a NamedTuple Spec");
        return NULL;
    }
    if (!PyTuple_Check(fields_tuple)) {
        PyErr_SetString(PyExc_TypeError, "fields must be a tuple");
        return NULL;
    }

    CastingSpec *spec = (CastingSpec *)spec_obj;
    Py_ssize_t count = PyTuple_Size(fields_tuple);
    CastingField *fields = NULL;
    if (count > 0) {
        fields = PyMem_Malloc((size_t)count * sizeof(CastingField));
        if (fields == NULL) {
            return PyErr_NoMemory();
        }
    }

    for (Py_ssize_t i = 0; i < count; i++) {
        PyObject *entry = PyTuple_GetItem(fields_tuple, i);
        PyObject *name = NULL;
        PyObject *field_spec = NULL;
        int has_default = 0;
        if (!PyTuple_Check(entry) ||
            !PyArg_ParseTuple(entry, "OOp", &name, &field_spec, &has_default) ||
            !PyUnicode_Check(name) ||
            !is_spec_object(field_spec)) {
            if (!PyErr_Occurred()) {
                PyErr_SetString(PyExc_TypeError,
                                "NamedTuple field entry must be (str, Spec, bool)");
            }
            for (Py_ssize_t j = 0; j < i; j++) {
                Py_DECREF(fields[j].name);
                Py_DECREF(fields[j].spec);
            }
            PyMem_Free(fields);
            return NULL;
        }
        Py_INCREF(name);
        Py_INCREF(field_spec);
        fields[i].name = name;
        fields[i].spec = (CastingSpec *)field_spec;
        fields[i].has_default = has_default;
        fields[i].kw_only = 0;
    }

    if (spec->data.namedtuple.fields != NULL) {
        for (Py_ssize_t i = 0; i < spec->data.namedtuple.count; i++) {
            Py_DECREF(spec->data.namedtuple.fields[i].name);
            Py_DECREF(spec->data.namedtuple.fields[i].spec);
        }
        PyMem_Free(spec->data.namedtuple.fields);
    }
    spec->data.namedtuple.fields = fields;
    spec->data.namedtuple.count = count;
    Py_RETURN_NONE;
}

PyObject *
casting_py_spec_stdlib(PyObject *self, PyObject *args)
{
    (void)self;
    int kind = 0;
    PyObject *cls = NULL;
    PyObject *aux1 = NULL;
    PyObject *aux2 = NULL;
    if (!PyArg_ParseTuple(args, "iO|OO", &kind, &cls, &aux1, &aux2)) {
        return NULL;
    }
    if (kind < SPEC_DECIMAL || kind > SPEC_TIMEDELTA) {
        PyErr_SetString(PyExc_ValueError, "invalid stdlib spec kind");
        return NULL;
    }
    if (!PyType_Check(cls)) {
        PyErr_SetString(PyExc_TypeError, "stdlib typ must be a type");
        return NULL;
    }
    if (kind == SPEC_DATETIME &&
        (aux1 == NULL || aux2 == NULL || !PyTuple_Check(aux2) || PyTuple_Size(aux2) != 2)) {
        PyErr_SetString(PyExc_TypeError, "datetime spec requires date_cls and (epoch, timedelta_cls)");
        return NULL;
    }
    if (kind == SPEC_DATE && aux1 == NULL) {
        PyErr_SetString(PyExc_TypeError, "date spec requires datetime_cls");
        return NULL;
    }
    if (kind == SPEC_TIME && aux1 == NULL) {
        PyErr_SetString(PyExc_TypeError, "time spec requires datetime_cls");
        return NULL;
    }

    CastingSpec *spec = spec_alloc((SpecKind)kind);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(cls);
    Py_XINCREF(aux1);
    Py_XINCREF(aux2);
    spec->data.stdlib.cls = cls;
    spec->data.stdlib.aux1 = aux1;
    spec->data.stdlib.aux2 = aux2;
    return (PyObject *)spec;
}

PyObject *
casting_py_spec_constrained(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *inner = NULL;
    Py_ssize_t min_len = -1;
    Py_ssize_t max_len = -1;
    PyObject *gt = Py_None;
    PyObject *ge = Py_None;
    PyObject *lt = Py_None;
    PyObject *le = Py_None;
    PyObject *patterns_tuple = NULL;
    PyObject *preds_tuple = NULL;

    if (!PyArg_ParseTuple(
            args, "OnnOOOOOO",
            &inner, &min_len, &max_len,
            &gt, &ge, &lt, &le,
            &patterns_tuple, &preds_tuple)) {
        return NULL;
    }
    if (!is_spec_object(inner)) {
        PyErr_SetString(PyExc_TypeError, "constrained inner must be a Spec");
        return NULL;
    }
    if (!PyTuple_Check(patterns_tuple)) {
        PyErr_SetString(PyExc_TypeError, "patterns must be a tuple");
        return NULL;
    }
    if (!PyTuple_Check(preds_tuple)) {
        PyErr_SetString(PyExc_TypeError, "predicates must be a tuple");
        return NULL;
    }

    Py_ssize_t pattern_count = PyTuple_Size(patterns_tuple);
    Py_ssize_t pred_count = PyTuple_Size(preds_tuple);

    CastingPattern *patterns = NULL;
    if (pattern_count > 0) {
        patterns = PyMem_Malloc((size_t)pattern_count * sizeof(CastingPattern));
        if (patterns == NULL) {
            return PyErr_NoMemory();
        }
        for (Py_ssize_t i = 0; i < pattern_count; i++) {
            PyObject *pair = PyTuple_GetItem(patterns_tuple, i);
            if (!PyTuple_Check(pair) || PyTuple_Size(pair) != 2) {
                PyMem_Free(patterns);
                PyErr_SetString(PyExc_TypeError, "pattern entry must be a (fn, src) tuple");
                return NULL;
            }
            PyObject *fn = PyTuple_GetItem(pair, 0);
            PyObject *src = PyTuple_GetItem(pair, 1);
            if (!PyCallable_Check(fn)) {
                PyMem_Free(patterns);
                PyErr_SetString(PyExc_TypeError, "pattern fn must be callable");
                return NULL;
            }
            patterns[i].fn = fn;
            patterns[i].src = src;
        }
    }

    PyObject **predicates = NULL;
    if (pred_count > 0) {
        predicates = PyMem_Malloc((size_t)pred_count * sizeof(PyObject *));
        if (predicates == NULL) {
            PyMem_Free(patterns);
            return PyErr_NoMemory();
        }
        for (Py_ssize_t i = 0; i < pred_count; i++) {
            PyObject *pred = PyTuple_GetItem(preds_tuple, i);
            if (!PyCallable_Check(pred)) {
                PyMem_Free(patterns);
                PyMem_Free(predicates);
                PyErr_SetString(PyExc_TypeError, "predicate must be callable");
                return NULL;
            }
            predicates[i] = pred;
        }
    }

    CastingSpec *spec = spec_alloc(SPEC_CONSTRAINED);
    if (spec == NULL) {
        PyMem_Free(patterns);
        PyMem_Free(predicates);
        return NULL;
    }

    Py_INCREF(inner);
    spec->data.constrained.inner = (CastingSpec *)inner;
    spec->data.constrained.min_len = min_len;
    spec->data.constrained.max_len = max_len;
    spec->data.constrained.gt = (gt == Py_None) ? NULL : gt;
    spec->data.constrained.ge = (ge == Py_None) ? NULL : ge;
    spec->data.constrained.lt = (lt == Py_None) ? NULL : lt;
    spec->data.constrained.le = (le == Py_None) ? NULL : le;
    Py_XINCREF(spec->data.constrained.gt);
    Py_XINCREF(spec->data.constrained.ge);
    Py_XINCREF(spec->data.constrained.lt);
    Py_XINCREF(spec->data.constrained.le);

    for (Py_ssize_t i = 0; i < pattern_count; i++) {
        Py_INCREF(patterns[i].fn);
        Py_INCREF(patterns[i].src);
    }
    spec->data.constrained.patterns = patterns;
    spec->data.constrained.pattern_count = pattern_count;

    for (Py_ssize_t i = 0; i < pred_count; i++) {
        Py_INCREF(predicates[i]);
    }
    spec->data.constrained.predicates = predicates;
    spec->data.constrained.pred_count = pred_count;

    return (PyObject *)spec;
}

PyObject *
casting_py_spec_instance(PyObject *self, PyObject *arg)
{
    (void)self;
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "instance typ must be a type");
        return NULL;
    }
    CastingSpec *spec = spec_alloc(SPEC_INSTANCE);
    if (spec == NULL) {
        return NULL;
    }
    Py_INCREF(arg);
    spec->data.instance.cls = arg;
    return (PyObject *)spec;
}

/* Preserve declared __args__ order in cache keys because Union/UnionType
 * equality and hashing ignore branch order (e.g. int | float == float | int). */
static PyObject *
make_cache_key(PyObject *typ)
{
    if (PyType_Check(typ) || typ == Py_None) {
        Py_INCREF(typ);
        return typ;
    }

    if (Py_EnterRecursiveCall(" while resolving type")) {
        return NULL;
    }

    PyObject *args = PyObject_GetAttr(typ, g_str_args);
    if (args == NULL) {
        Py_LeaveRecursiveCall();
        if (PyErr_ExceptionMatches(PyExc_AttributeError)) {
            PyErr_Clear();
            Py_INCREF(typ);
            return typ;
        }
        return NULL;
    }

    if (!PyTuple_Check(args) || PyTuple_Size(args) == 0) {
        Py_DECREF(args);
        Py_LeaveRecursiveCall();
        Py_INCREF(typ);
        return typ;
    }

    Py_ssize_t n = PyTuple_Size(args);
    PyObject *key = PyTuple_New(n + 1);
    if (key == NULL) {
        Py_DECREF(args);
        Py_LeaveRecursiveCall();
        return NULL;
    }
    Py_INCREF(typ);
    PyTuple_SetItem(key, 0, typ);
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *arg = PyTuple_GetItem(args, i);
        PyObject *arg_key = make_cache_key(arg);
        if (arg_key == NULL) {
            Py_DECREF(key);
            Py_DECREF(args);
            Py_LeaveRecursiveCall();
            return NULL;
        }
        PyTuple_SetItem(key, i + 1, arg_key);
    }
    Py_DECREF(args);
    Py_LeaveRecursiveCall();
    return key;
}

CastingSpec *
casting_resolve_spec(PyObject *typ)
{
    if (is_spec_object(typ)) {
        Py_INCREF(typ);
        return (CastingSpec *)typ;
    }

    PyObject *cache_key = make_cache_key(typ);
    if (cache_key == NULL) {
        return NULL;
    }

    int hashable = 1;
    PyObject *cached = PyDict_GetItemWithError(g_spec_cache, cache_key);
    if (cached != NULL) {
        Py_DECREF(cache_key);
        Py_INCREF(cached);
        return (CastingSpec *)cached;
    }
    if (PyErr_Occurred()) {
        if (PyErr_ExceptionMatches(PyExc_TypeError)) {
            PyErr_Clear();
            hashable = 0;
        } else {
            Py_DECREF(cache_key);
            return NULL;
        }
    }

    if (g_spec_compiler == NULL) {
        Py_DECREF(cache_key);
        PyErr_SetString(PyExc_RuntimeError, "nanotape.casting spec compiler not initialized");
        return NULL;
    }

    PyObject *compiled = PyObject_CallFunctionObjArgs(g_spec_compiler, typ, NULL);
    if (compiled == NULL) {
        Py_DECREF(cache_key);
        return NULL;
    }
    if (!is_spec_object(compiled)) {
        Py_DECREF(compiled);
        Py_DECREF(cache_key);
        PyErr_SetString(PyExc_TypeError, "spec compiler must return a Spec");
        return NULL;
    }

    if (hashable) {
        if (PyDict_Size(g_spec_cache) >= CASTING_SPEC_CACHE_MAX) {
            PyDict_Clear(g_spec_cache);
        }
        if (PyDict_SetItem(g_spec_cache, cache_key, compiled) < 0) {
            Py_DECREF(compiled);
            Py_DECREF(cache_key);
            return NULL;
        }
    }
    Py_DECREF(cache_key);
    return (CastingSpec *)compiled;
}
