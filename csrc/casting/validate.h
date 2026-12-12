/* Validation routines. */
#ifndef CASTING_VALIDATE_H
#define CASTING_VALIDATE_H

#include <Python.h>

#include "rules.h"
#include "spec.h"

/* Returns 1 if obj matches one of the Literal choices (exact type + eq), 0 if not, -1 on error. */
int casting_literal_matches(PyObject *obj, const CastingSpec *spec);

/* Returns 1 if valid, 0 if invalid, -1 on Python exception. */
int casting_validate_spec(PyObject *obj, const CastingSpec *spec, CastingRules rules);

PyObject *casting_py_validate(PyObject *self, PyObject *args, PyObject *kwargs);

#endif /* CASTING_VALIDATE_H */
