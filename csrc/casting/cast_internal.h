/* Internal shared declarations across csrc/cast*.c modules. */
#ifndef CASTING_CAST_INTERNAL_H
#define CASTING_CAST_INTERNAL_H

#include "cast.h"

extern PyObject *casting_str_decimal_mod;
extern PyObject *casting_str_Decimal_cls;
extern PyObject *casting_str_uuid_mod;
extern PyObject *casting_str_UUID_cls;
extern PyObject *casting_str_datetime_mod;
extern PyObject *casting_str_datetime_cls;
extern PyObject *casting_str_date_cls;
extern PyObject *casting_str_time_cls;
extern PyObject *casting_str_timedelta_cls;
extern PyObject *casting_str_pathlib_mod;
extern PyObject *casting_str_PurePath_cls;
extern PyObject *casting_str_enum_mod;
extern PyObject *casting_str_Enum_cls;

int casting_is_stdlib_instance(PyObject *obj, PyObject *mod_key, PyObject *cls_key);
int casting_decimal_is_finite(PyObject *obj);
PyObject *casting_decimal_to_finite_float(PyObject *obj);
void casting_err_set_local_time_exc(CastingError *err, const char *action, PyObject *obj);
PyObject *casting_datetime_to_timestamp(PyObject *obj, CastingRules rules, CastingError *err);
PyObject *casting_get_generic_iter(PyObject *obj);
int casting_extract_record_dict(PyObject *obj, CastingRules rules,
                              CastingError *err, PyObject **out_dict);

/* Primitives (cast_primitives.c) */
PyObject *casting_cast_bool(PyObject *obj, CastingRules rules, CastingError *err);
PyObject *casting_cast_int(PyObject *obj, CastingRules rules, CastingError *err);
PyObject *casting_cast_float(PyObject *obj, CastingRules rules, CastingError *err);
PyObject *casting_cast_complex(PyObject *obj, CastingRules rules, CastingError *err);
PyObject *casting_cast_str(PyObject *obj, CastingRules rules, CastingError *err);
PyObject *casting_cast_bytes(PyObject *obj, CastingRules rules, CastingError *err);
PyObject *casting_cast_bytearray(PyObject *obj, CastingRules rules, CastingError *err);

/* Collections (cast_collections.c) */
PyObject *casting_cast_list(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);
PyObject *casting_cast_tuple_var(PyObject *obj, const CastingSpec *spec,
                               CastingRules rules, CastingError *err);
PyObject *casting_cast_tuple_fixed(PyObject *obj, const CastingSpec *spec,
                                 CastingRules rules, CastingError *err);
PyObject *casting_cast_set_like(PyObject *obj, const CastingSpec *item_spec,
                              int is_frozen, CastingRules rules, CastingError *err);
PyObject *casting_cast_dict(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);

/* Composite types (cast_composite.c) */
PyObject *casting_cast_union(PyObject *obj, const CastingSpec *spec,
                           CastingRules rules, CastingError *err);
PyObject *casting_cast_dataclass(PyObject *obj, const CastingSpec *spec,
                               CastingRules rules, CastingError *err);
PyObject *casting_cast_literal(PyObject *obj, const CastingSpec *spec, CastingError *err);
PyObject *casting_cast_enum(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);
PyObject *casting_cast_typeddict(PyObject *obj, const CastingSpec *spec,
                               CastingRules rules, CastingError *err);
PyObject *casting_cast_namedtuple(PyObject *obj, const CastingSpec *spec,
                                CastingRules rules, CastingError *err);

/* Stdlib primitives (cast_stdlib.c) */
PyObject *casting_cast_decimal(PyObject *obj, const CastingSpec *spec,
                             CastingRules rules, CastingError *err);
PyObject *casting_cast_uuid(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);
PyObject *casting_cast_path(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);
PyObject *casting_cast_datetime(PyObject *obj, const CastingSpec *spec,
                              CastingRules rules, CastingError *err);
PyObject *casting_cast_date(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);
PyObject *casting_cast_time(PyObject *obj, const CastingSpec *spec,
                          CastingRules rules, CastingError *err);
PyObject *casting_cast_timedelta(PyObject *obj, const CastingSpec *spec,
                               CastingRules rules, CastingError *err);

#endif /* CASTING_CAST_INTERNAL_H */
