/* Unwind-only validation error and path tracking. */
#ifndef CASTING_ERROR_H
#define CASTING_ERROR_H

#include <Python.h>

#include "spec.h"

#define CASTING_ERROR_INLINE_CAP 16

typedef enum {
    CASTING_PATH_INDEX,
    CASTING_PATH_KEY,
    CASTING_PATH_DICT_KEY,
    CASTING_PATH_FIELD,
    CASTING_PATH_SET_ITEM,
} CastingPathKind;

typedef struct {
    CastingPathKind kind;
    Py_ssize_t index;
    PyObject *obj;
} CastingPathStep;

typedef struct {
    int failed;
    const char *expected;
    PyObject *expected_obj;
    PyObject *message;
    PyObject *obj;

    CastingPathStep inline_steps[CASTING_ERROR_INLINE_CAP];
    CastingPathStep *steps;
    Py_ssize_t depth;
    Py_ssize_t capacity;
} CastingError;

static inline void
casting_err_init(CastingError *err)
{
    err->failed = 0;
    err->expected = NULL;
    err->expected_obj = NULL;
    err->message = NULL;
    err->obj = NULL;
    err->steps = err->inline_steps;
    err->depth = 0;
    err->capacity = CASTING_ERROR_INLINE_CAP;
}

void casting_err_clear(CastingError *err);

/* Leaf error recorders (no-op when err == NULL). */
void casting_err_set_type(CastingError *err, const char *expected, PyObject *obj);
void casting_err_set_spec(CastingError *err, const CastingSpec *spec, PyObject *obj);
void casting_err_set_msg(CastingError *err, const char *fmt, ...);
void casting_err_prefix_detail(CastingError *err, const char *fmt, ...);

/* Unwind path step pushers (no-op when err == NULL or !err->failed). */
void casting_err_push_index(CastingError *err, Py_ssize_t index);
void casting_err_push_key(CastingError *err, PyObject *key);
void casting_err_push_dict_key(CastingError *err, PyObject *key);
void casting_err_push_field(CastingError *err, PyObject *field_name);
void casting_err_push_set_item(CastingError *err);

/* Format and set CastingValidationError from err. */
void casting_err_raise(CastingError *err);

#endif /* CASTING_ERROR_H */
