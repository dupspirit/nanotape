/* Casting and dataclass construction routines. */
#ifndef CASTING_CAST_H
#define CASTING_CAST_H

#include <Python.h>

#include "error.h"
#include "rules.h"
#include "spec.h"

static inline int
casting_is_bool(PyObject *obj)
{
    return obj == Py_True || obj == Py_False;
}

PyObject *casting_call_kwargs(PyObject *cls, PyObject *kwargs);

int casting_cast_init(void);

/* Returns a new reference on success, or NULL on failure.
 * On validation failure, records into err (if non-NULL) with no Python
 * exception set; on unexpected errors, leaves a Python exception set. */
PyObject *casting_cast_spec(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);

/* Cast obj to spec under rules, eagerly validating optional default_val. */
PyObject *casting_cast_with_default(PyObject *obj, const CastingSpec *spec,
                                  CastingRules rules, PyObject *default_val);

PyObject *casting_py_cast(PyObject *self, PyObject *args, PyObject *kwargs);

#endif /* CASTING_CAST_H */
