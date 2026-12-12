/* Runtime constraint checks for SPEC_CONSTRAINED. */
#ifndef CASTING_CONSTRAINTS_H
#define CASTING_CONSTRAINTS_H

#include <Python.h>

#include "error.h"
#include "spec.h"

/*
 * Check all constraints attached to a SPEC_CONSTRAINED spec against val.
 * Returns 1 if all pass, 0 if any constraint fails (recording into err if non-NULL),
 * or -1 if an unexpected Python exception occurred.
 */
int casting_check_constraints(PyObject *val, const CastingSpec *spec, CastingError *err);

#endif /* CASTING_CONSTRAINTS_H */
