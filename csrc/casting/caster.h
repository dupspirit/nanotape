/* Immutable C-level Caster type storing a compiled CastingRules bitmask. */
#ifndef CASTING_CASTER_H
#define CASTING_CASTER_H

#include <Python.h>

#include "rules.h"

typedef struct {
    PyObject_HEAD
    CastingRules rules;
} CastingCaster;

extern PyObject *CastingCaster_Type;

int casting_caster_init(PyObject *module);

#endif /* CASTING_CASTER_H */
