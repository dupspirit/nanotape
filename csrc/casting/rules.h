/* Coercion rule bitmask definitions, presets, and parsing. */
#ifndef CASTING_RULES_H
#define CASTING_RULES_H

#include <stdint.h>
#include <Python.h>

typedef struct {
    uint64_t lo;
    uint64_t hi;
} CastingRules;

/* Single source of truth for all coercion rules (bit positions 0..127). */
#define CASTING_RULE_LIST(X)       \
    X(INT_TO_BOOL)               \
    X(STR_TO_BOOL)               \
    X(ANY_TO_BOOL)               \
    X(BOOL_TO_INT)               \
    X(FLOAT_TO_INT_EXACT)        \
    X(FLOAT_TO_INT_TRUNC)        \
    X(DECIMAL_TO_INT_EXACT)      \
    X(DECIMAL_TO_INT_TRUNC)      \
    X(STR_TO_INT)                \
    X(INT_TO_FLOAT)              \
    X(BOOL_TO_FLOAT)             \
    X(DECIMAL_TO_FLOAT)          \
    X(STR_TO_FLOAT)              \
    X(NUMERIC_TO_COMPLEX)        \
    X(BOOL_TO_COMPLEX)           \
    X(STR_TO_COMPLEX)            \
    X(NUMERIC_TO_STR)            \
    X(BOOL_TO_STR)               \
    X(BYTES_TO_STR)              \
    X(UUID_TO_STR)               \
    X(PATH_TO_STR)               \
    X(DATETIME_TO_STR)           \
    X(DATE_TO_STR)               \
    X(TIME_TO_STR)               \
    X(ANY_TO_STR)                \
    X(BYTEARRAY_TO_BYTES)        \
    X(MEMORYVIEW_TO_BYTES)       \
    X(STR_TO_BYTES)              \
    X(UUID_TO_BYTES)             \
    X(BYTES_TO_BYTEARRAY)        \
    X(MEMORYVIEW_TO_BYTEARRAY)   \
    X(STR_TO_BYTEARRAY)          \
    X(TUPLE_TO_LIST)             \
    X(SET_TO_LIST)               \
    X(ITER_TO_LIST)              \
    X(STR_TO_LIST)               \
    X(LIST_TO_TUPLE)             \
    X(SET_TO_TUPLE)              \
    X(ITER_TO_TUPLE)             \
    X(STR_TO_TUPLE)              \
    X(SET_TO_FROZENSET)              \
    X(FROZENSET_TO_SET)              \
    X(SEQ_TO_SET)                \
    X(ITER_TO_SET)               \
    X(STR_TO_SET)                \
    X(MAP_TO_DICT)               \
    X(ITER_TO_DICT)              \
    X(DATACLASS_TO_DICT)         \
    X(NAMEDTUPLE_TO_DICT)        \
    X(MAP_TO_DATACLASS)          \
    X(SEQ_TO_DATACLASS)          \
    X(ITER_TO_DATACLASS)         \
    X(VALUE_TO_ENUM)             \
    X(NAME_TO_ENUM)              \
    X(ENUM_TO_VALUE)             \
    X(MAP_TO_NAMEDTUPLE)         \
    X(SEQ_TO_NAMEDTUPLE)         \
    X(ITER_TO_NAMEDTUPLE)        \
    X(IGNORE_EXTRA_KEYS)         \
    X(INT_TO_DECIMAL)            \
    X(STR_TO_DECIMAL)            \
    X(FLOAT_TO_DECIMAL)          \
    X(BOOL_TO_DECIMAL)           \
    X(STR_TO_UUID)               \
    X(BYTES_TO_UUID)             \
    X(INT_TO_UUID)               \
    X(STR_TO_PATH)               \
    X(BYTES_TO_PATH)             \
    X(STR_TO_DATETIME)           \
    X(DATE_TO_DATETIME)          \
    X(TIMESTAMP_TO_DATETIME)     \
    X(DATETIME_TO_TIMESTAMP)     \
    X(STR_TO_DATE)               \
    X(DATETIME_TO_DATE)          \
    X(STR_TO_TIME)               \
    X(DATETIME_TO_TIME)          \
    X(NUMERIC_TO_TIMEDELTA)      \
    X(STR_TO_TIMEDELTA)          \
    X(TIMEDELTA_TO_FLOAT)        \
    X(EMPTY_STR_TO_NONE)         \
    X(TIMESTAMP_LOCAL_TIME)      \
    X(NONE_TO_DEFAULT)

enum {
#define CASTING_ENUM_BIT(name) CASTING_BIT_##name,
    CASTING_RULE_LIST(CASTING_ENUM_BIT)
#undef CASTING_ENUM_BIT
    CASTING_RULE_COUNT
};

typedef char casting_rule_count_must_fit_128[(CASTING_RULE_COUNT <= 128) ? 1 : -1];

#define CASTING_BIT_LO(b) ((b) < 64 ? (1ULL << ((b) & 63)) : 0ULL)
#define CASTING_BIT_HI(b) ((b) >= 64 ? (1ULL << ((b) & 63)) : 0ULL)
#define CASTING_RULE_MASK(b) ((CastingRules){ CASTING_BIT_LO(b), CASTING_BIT_HI(b) })

#define CASTING_R_INT_TO_BOOL              CASTING_RULE_MASK(CASTING_BIT_INT_TO_BOOL)
#define CASTING_R_STR_TO_BOOL              CASTING_RULE_MASK(CASTING_BIT_STR_TO_BOOL)
#define CASTING_R_ANY_TO_BOOL              CASTING_RULE_MASK(CASTING_BIT_ANY_TO_BOOL)
#define CASTING_R_BOOL_TO_INT              CASTING_RULE_MASK(CASTING_BIT_BOOL_TO_INT)
#define CASTING_R_FLOAT_TO_INT_EXACT       CASTING_RULE_MASK(CASTING_BIT_FLOAT_TO_INT_EXACT)
#define CASTING_R_FLOAT_TO_INT_TRUNC       CASTING_RULE_MASK(CASTING_BIT_FLOAT_TO_INT_TRUNC)
#define CASTING_R_DECIMAL_TO_INT_EXACT     CASTING_RULE_MASK(CASTING_BIT_DECIMAL_TO_INT_EXACT)
#define CASTING_R_DECIMAL_TO_INT_TRUNC     CASTING_RULE_MASK(CASTING_BIT_DECIMAL_TO_INT_TRUNC)
#define CASTING_R_STR_TO_INT               CASTING_RULE_MASK(CASTING_BIT_STR_TO_INT)
#define CASTING_R_INT_TO_FLOAT             CASTING_RULE_MASK(CASTING_BIT_INT_TO_FLOAT)
#define CASTING_R_BOOL_TO_FLOAT            CASTING_RULE_MASK(CASTING_BIT_BOOL_TO_FLOAT)
#define CASTING_R_DECIMAL_TO_FLOAT         CASTING_RULE_MASK(CASTING_BIT_DECIMAL_TO_FLOAT)
#define CASTING_R_STR_TO_FLOAT             CASTING_RULE_MASK(CASTING_BIT_STR_TO_FLOAT)
#define CASTING_R_NUMERIC_TO_COMPLEX       CASTING_RULE_MASK(CASTING_BIT_NUMERIC_TO_COMPLEX)
#define CASTING_R_BOOL_TO_COMPLEX          CASTING_RULE_MASK(CASTING_BIT_BOOL_TO_COMPLEX)
#define CASTING_R_STR_TO_COMPLEX           CASTING_RULE_MASK(CASTING_BIT_STR_TO_COMPLEX)
#define CASTING_R_NUMERIC_TO_STR           CASTING_RULE_MASK(CASTING_BIT_NUMERIC_TO_STR)
#define CASTING_R_BOOL_TO_STR              CASTING_RULE_MASK(CASTING_BIT_BOOL_TO_STR)
#define CASTING_R_BYTES_TO_STR             CASTING_RULE_MASK(CASTING_BIT_BYTES_TO_STR)
#define CASTING_R_UUID_TO_STR              CASTING_RULE_MASK(CASTING_BIT_UUID_TO_STR)
#define CASTING_R_PATH_TO_STR              CASTING_RULE_MASK(CASTING_BIT_PATH_TO_STR)
#define CASTING_R_DATETIME_TO_STR          CASTING_RULE_MASK(CASTING_BIT_DATETIME_TO_STR)
#define CASTING_R_DATE_TO_STR              CASTING_RULE_MASK(CASTING_BIT_DATE_TO_STR)
#define CASTING_R_TIME_TO_STR              CASTING_RULE_MASK(CASTING_BIT_TIME_TO_STR)
#define CASTING_R_ANY_TO_STR               CASTING_RULE_MASK(CASTING_BIT_ANY_TO_STR)
#define CASTING_R_BYTEARRAY_TO_BYTES       CASTING_RULE_MASK(CASTING_BIT_BYTEARRAY_TO_BYTES)
#define CASTING_R_MEMORYVIEW_TO_BYTES      CASTING_RULE_MASK(CASTING_BIT_MEMORYVIEW_TO_BYTES)
#define CASTING_R_STR_TO_BYTES             CASTING_RULE_MASK(CASTING_BIT_STR_TO_BYTES)
#define CASTING_R_UUID_TO_BYTES            CASTING_RULE_MASK(CASTING_BIT_UUID_TO_BYTES)
#define CASTING_R_BYTES_TO_BYTEARRAY       CASTING_RULE_MASK(CASTING_BIT_BYTES_TO_BYTEARRAY)
#define CASTING_R_MEMORYVIEW_TO_BYTEARRAY  CASTING_RULE_MASK(CASTING_BIT_MEMORYVIEW_TO_BYTEARRAY)
#define CASTING_R_STR_TO_BYTEARRAY         CASTING_RULE_MASK(CASTING_BIT_STR_TO_BYTEARRAY)
#define CASTING_R_TUPLE_TO_LIST            CASTING_RULE_MASK(CASTING_BIT_TUPLE_TO_LIST)
#define CASTING_R_SET_TO_LIST              CASTING_RULE_MASK(CASTING_BIT_SET_TO_LIST)
#define CASTING_R_ITER_TO_LIST             CASTING_RULE_MASK(CASTING_BIT_ITER_TO_LIST)
#define CASTING_R_STR_TO_LIST              CASTING_RULE_MASK(CASTING_BIT_STR_TO_LIST)
#define CASTING_R_LIST_TO_TUPLE            CASTING_RULE_MASK(CASTING_BIT_LIST_TO_TUPLE)
#define CASTING_R_SET_TO_TUPLE             CASTING_RULE_MASK(CASTING_BIT_SET_TO_TUPLE)
#define CASTING_R_ITER_TO_TUPLE            CASTING_RULE_MASK(CASTING_BIT_ITER_TO_TUPLE)
#define CASTING_R_STR_TO_TUPLE             CASTING_RULE_MASK(CASTING_BIT_STR_TO_TUPLE)
#define CASTING_R_SET_TO_FROZENSET         CASTING_RULE_MASK(CASTING_BIT_SET_TO_FROZENSET)
#define CASTING_R_FROZENSET_TO_SET         CASTING_RULE_MASK(CASTING_BIT_FROZENSET_TO_SET)
#define CASTING_R_SEQ_TO_SET               CASTING_RULE_MASK(CASTING_BIT_SEQ_TO_SET)
#define CASTING_R_ITER_TO_SET              CASTING_RULE_MASK(CASTING_BIT_ITER_TO_SET)
#define CASTING_R_STR_TO_SET               CASTING_RULE_MASK(CASTING_BIT_STR_TO_SET)
#define CASTING_R_MAP_TO_DICT              CASTING_RULE_MASK(CASTING_BIT_MAP_TO_DICT)
#define CASTING_R_ITER_TO_DICT             CASTING_RULE_MASK(CASTING_BIT_ITER_TO_DICT)
#define CASTING_R_DATACLASS_TO_DICT        CASTING_RULE_MASK(CASTING_BIT_DATACLASS_TO_DICT)
#define CASTING_R_NAMEDTUPLE_TO_DICT       CASTING_RULE_MASK(CASTING_BIT_NAMEDTUPLE_TO_DICT)
#define CASTING_R_MAP_TO_DATACLASS         CASTING_RULE_MASK(CASTING_BIT_MAP_TO_DATACLASS)
#define CASTING_R_SEQ_TO_DATACLASS         CASTING_RULE_MASK(CASTING_BIT_SEQ_TO_DATACLASS)
#define CASTING_R_ITER_TO_DATACLASS        CASTING_RULE_MASK(CASTING_BIT_ITER_TO_DATACLASS)
#define CASTING_R_VALUE_TO_ENUM            CASTING_RULE_MASK(CASTING_BIT_VALUE_TO_ENUM)
#define CASTING_R_NAME_TO_ENUM             CASTING_RULE_MASK(CASTING_BIT_NAME_TO_ENUM)
#define CASTING_R_ENUM_TO_VALUE            CASTING_RULE_MASK(CASTING_BIT_ENUM_TO_VALUE)
#define CASTING_R_MAP_TO_NAMEDTUPLE        CASTING_RULE_MASK(CASTING_BIT_MAP_TO_NAMEDTUPLE)
#define CASTING_R_SEQ_TO_NAMEDTUPLE        CASTING_RULE_MASK(CASTING_BIT_SEQ_TO_NAMEDTUPLE)
#define CASTING_R_ITER_TO_NAMEDTUPLE       CASTING_RULE_MASK(CASTING_BIT_ITER_TO_NAMEDTUPLE)
#define CASTING_R_IGNORE_EXTRA_KEYS        CASTING_RULE_MASK(CASTING_BIT_IGNORE_EXTRA_KEYS)
#define CASTING_R_INT_TO_DECIMAL           CASTING_RULE_MASK(CASTING_BIT_INT_TO_DECIMAL)
#define CASTING_R_STR_TO_DECIMAL           CASTING_RULE_MASK(CASTING_BIT_STR_TO_DECIMAL)
#define CASTING_R_FLOAT_TO_DECIMAL         CASTING_RULE_MASK(CASTING_BIT_FLOAT_TO_DECIMAL)
#define CASTING_R_BOOL_TO_DECIMAL          CASTING_RULE_MASK(CASTING_BIT_BOOL_TO_DECIMAL)
#define CASTING_R_STR_TO_UUID              CASTING_RULE_MASK(CASTING_BIT_STR_TO_UUID)
#define CASTING_R_BYTES_TO_UUID            CASTING_RULE_MASK(CASTING_BIT_BYTES_TO_UUID)
#define CASTING_R_INT_TO_UUID              CASTING_RULE_MASK(CASTING_BIT_INT_TO_UUID)
#define CASTING_R_STR_TO_PATH              CASTING_RULE_MASK(CASTING_BIT_STR_TO_PATH)
#define CASTING_R_BYTES_TO_PATH            CASTING_RULE_MASK(CASTING_BIT_BYTES_TO_PATH)
#define CASTING_R_STR_TO_DATETIME          CASTING_RULE_MASK(CASTING_BIT_STR_TO_DATETIME)
#define CASTING_R_DATE_TO_DATETIME         CASTING_RULE_MASK(CASTING_BIT_DATE_TO_DATETIME)
#define CASTING_R_TIMESTAMP_TO_DATETIME    CASTING_RULE_MASK(CASTING_BIT_TIMESTAMP_TO_DATETIME)
#define CASTING_R_DATETIME_TO_TIMESTAMP    CASTING_RULE_MASK(CASTING_BIT_DATETIME_TO_TIMESTAMP)
#define CASTING_R_STR_TO_DATE              CASTING_RULE_MASK(CASTING_BIT_STR_TO_DATE)
#define CASTING_R_DATETIME_TO_DATE         CASTING_RULE_MASK(CASTING_BIT_DATETIME_TO_DATE)
#define CASTING_R_STR_TO_TIME              CASTING_RULE_MASK(CASTING_BIT_STR_TO_TIME)
#define CASTING_R_DATETIME_TO_TIME         CASTING_RULE_MASK(CASTING_BIT_DATETIME_TO_TIME)
#define CASTING_R_NUMERIC_TO_TIMEDELTA     CASTING_RULE_MASK(CASTING_BIT_NUMERIC_TO_TIMEDELTA)
#define CASTING_R_STR_TO_TIMEDELTA         CASTING_RULE_MASK(CASTING_BIT_STR_TO_TIMEDELTA)
#define CASTING_R_TIMEDELTA_TO_FLOAT       CASTING_RULE_MASK(CASTING_BIT_TIMEDELTA_TO_FLOAT)
#define CASTING_R_EMPTY_STR_TO_NONE        CASTING_RULE_MASK(CASTING_BIT_EMPTY_STR_TO_NONE)
#define CASTING_R_TIMESTAMP_LOCAL_TIME     CASTING_RULE_MASK(CASTING_BIT_TIMESTAMP_LOCAL_TIME)
#define CASTING_R_NONE_TO_DEFAULT          CASTING_RULE_MASK(CASTING_BIT_NONE_TO_DEFAULT)

#define CASTING_BASIC_RULE_LIST(X) \
    X(INT_TO_BOOL)               \
    X(STR_TO_BOOL)               \
    X(FLOAT_TO_INT_EXACT)        \
    X(DECIMAL_TO_INT_EXACT)      \
    X(STR_TO_INT)                \
    X(INT_TO_FLOAT)              \
    X(STR_TO_FLOAT)              \
    X(NUMERIC_TO_COMPLEX)        \
    X(STR_TO_COMPLEX)            \
    X(BYTES_TO_STR)              \
    X(UUID_TO_STR)               \
    X(PATH_TO_STR)               \
    X(DATETIME_TO_STR)           \
    X(DATE_TO_STR)               \
    X(TIME_TO_STR)               \
    X(BYTEARRAY_TO_BYTES)        \
    X(MEMORYVIEW_TO_BYTES)       \
    X(STR_TO_BYTES)              \
    X(UUID_TO_BYTES)             \
    X(BYTES_TO_BYTEARRAY)        \
    X(MEMORYVIEW_TO_BYTEARRAY)   \
    X(STR_TO_BYTEARRAY)          \
    X(TUPLE_TO_LIST)             \
    X(LIST_TO_TUPLE)             \
    X(SET_TO_FROZENSET)              \
    X(FROZENSET_TO_SET)              \
    X(SEQ_TO_SET)                \
    X(MAP_TO_DICT)               \
    X(MAP_TO_DATACLASS)          \
    X(SEQ_TO_DATACLASS)          \
    X(VALUE_TO_ENUM)             \
    X(ENUM_TO_VALUE)             \
    X(MAP_TO_NAMEDTUPLE)         \
    X(SEQ_TO_NAMEDTUPLE)         \
    X(INT_TO_DECIMAL)            \
    X(STR_TO_DECIMAL)            \
    X(STR_TO_UUID)               \
    X(BYTES_TO_UUID)             \
    X(STR_TO_PATH)               \
    X(BYTES_TO_PATH)             \
    X(STR_TO_DATETIME)           \
    X(STR_TO_DATE)               \
    X(STR_TO_TIME)               \
    X(NUMERIC_TO_TIMEDELTA)      \
    X(STR_TO_TIMEDELTA)

#define CASTING_EXTENDED_ONLY_RULE_LIST(X) \
    X(BOOL_TO_INT)               \
    X(BOOL_TO_FLOAT)             \
    X(DECIMAL_TO_FLOAT)          \
    X(BOOL_TO_COMPLEX)           \
    X(NUMERIC_TO_STR)            \
    X(BOOL_TO_STR)               \
    X(SET_TO_LIST)               \
    X(ITER_TO_LIST)              \
    X(SET_TO_TUPLE)              \
    X(ITER_TO_TUPLE)             \
    X(ITER_TO_SET)               \
    X(ITER_TO_DICT)              \
    X(DATACLASS_TO_DICT)         \
    X(NAMEDTUPLE_TO_DICT)        \
    X(ITER_TO_DATACLASS)         \
    X(NAME_TO_ENUM)              \
    X(ITER_TO_NAMEDTUPLE)        \
    X(FLOAT_TO_DECIMAL)          \
    X(BOOL_TO_DECIMAL)           \
    X(INT_TO_UUID)               \
    X(DATE_TO_DATETIME)          \
    X(TIMESTAMP_TO_DATETIME)     \
    X(DATETIME_TO_TIMESTAMP)     \
    X(TIMEDELTA_TO_FLOAT)

#define CASTING_UNSAFE_RULE_LIST(X) \
    X(ANY_TO_BOOL)               \
    X(FLOAT_TO_INT_TRUNC)        \
    X(DECIMAL_TO_INT_TRUNC)      \
    X(ANY_TO_STR)                \
    X(STR_TO_LIST)               \
    X(STR_TO_TUPLE)              \
    X(STR_TO_SET)                \
    X(DATETIME_TO_DATE)          \
    X(DATETIME_TO_TIME)          \
    X(EMPTY_STR_TO_NONE)

#define CASTING_OR_LO(name) | CASTING_BIT_LO(CASTING_BIT_##name)
#define CASTING_OR_HI(name) | CASTING_BIT_HI(CASTING_BIT_##name)

#define CASTING_RULES_NONE_LO 0ULL
#define CASTING_RULES_NONE_HI 0ULL
#define CASTING_RULES_NONE ((CastingRules){ CASTING_RULES_NONE_LO, CASTING_RULES_NONE_HI })

#define CASTING_RULES_BASIC_LO (0ULL CASTING_BASIC_RULE_LIST(CASTING_OR_LO))
#define CASTING_RULES_BASIC_HI (0ULL CASTING_BASIC_RULE_LIST(CASTING_OR_HI))
#define CASTING_RULES_BASIC ((CastingRules){ CASTING_RULES_BASIC_LO, CASTING_RULES_BASIC_HI })

#define CASTING_RULES_EXTENDED_LO (CASTING_RULES_BASIC_LO CASTING_EXTENDED_ONLY_RULE_LIST(CASTING_OR_LO))
#define CASTING_RULES_EXTENDED_HI (CASTING_RULES_BASIC_HI CASTING_EXTENDED_ONLY_RULE_LIST(CASTING_OR_HI))
#define CASTING_RULES_EXTENDED ((CastingRules){ CASTING_RULES_EXTENDED_LO, CASTING_RULES_EXTENDED_HI })

#define CASTING_RULES_UNSAFE_LO (0ULL CASTING_UNSAFE_RULE_LIST(CASTING_OR_LO))
#define CASTING_RULES_UNSAFE_HI (0ULL CASTING_UNSAFE_RULE_LIST(CASTING_OR_HI))
#define CASTING_RULES_UNSAFE ((CastingRules){ CASTING_RULES_UNSAFE_LO, CASTING_RULES_UNSAFE_HI })

#define CASTING_RULES_VALID_LO \
    ((CASTING_RULE_COUNT) >= 64 ? ~0ULL : ((1ULL << ((CASTING_RULE_COUNT) & 63)) - 1ULL))
#define CASTING_RULES_VALID_HI \
    ((CASTING_RULE_COUNT) <= 64 ? 0ULL : \
     ((CASTING_RULE_COUNT) == 128 ? ~0ULL : ((1ULL << ((CASTING_RULE_COUNT) & 63)) - 1ULL)))
#define CASTING_RULES_VALID ((CastingRules){ CASTING_RULES_VALID_LO, CASTING_RULES_VALID_HI })

/* ALL includes every coercion rule and permissive policy, excluding behavioral mode flags. */
#define CASTING_RULES_ALL_LO (CASTING_RULES_VALID_LO & ~CASTING_BIT_LO(CASTING_BIT_TIMESTAMP_LOCAL_TIME))
#define CASTING_RULES_ALL_HI (CASTING_RULES_VALID_HI & ~CASTING_BIT_HI(CASTING_BIT_TIMESTAMP_LOCAL_TIME))
#define CASTING_RULES_ALL ((CastingRules){ CASTING_RULES_ALL_LO, CASTING_RULES_ALL_HI })

static inline int
casting_rules_is_none(CastingRules r)
{
    return r.lo == 0ULL && r.hi == 0ULL;
}

static inline int
casting_rules_eq(CastingRules a, CastingRules b)
{
    return a.lo == b.lo && a.hi == b.hi;
}

static inline int
casting_rules_any(CastingRules r, CastingRules mask)
{
    return ((r.lo & mask.lo) | (r.hi & mask.hi)) != 0ULL;
}

static inline int
casting_rules_has_all(CastingRules r, CastingRules mask)
{
    return (r.lo & mask.lo) == mask.lo && (r.hi & mask.hi) == mask.hi;
}

static inline CastingRules
casting_rules_or(CastingRules a, CastingRules b)
{
    CastingRules out = { a.lo | b.lo, a.hi | b.hi };
    return out;
}

static inline CastingRules
casting_rules_andnot(CastingRules a, CastingRules b)
{
    CastingRules out = { a.lo & ~b.lo, a.hi & ~b.hi };
    return out;
}

int casting_rules_init(PyObject *module);
int casting_parse_rules(PyObject *obj, CastingRules *out);
PyObject *casting_rules_to_py(CastingRules rules);
PyObject *casting_rules_to_names(CastingRules rules);
PyObject *casting_rules_format_repr(CastingRules rules);

PyObject *casting_py_set_rule_type(PyObject *self, PyObject *arg);

#endif /* CASTING_RULES_H */
