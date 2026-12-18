/*
 * simd_bench.c - scalar versus SIMD: SSE, AVX, AVX2 and AVX-512 intrinsics.
 *
 * Chapter 9, Section 9.7 (SIMD and vectorisation). A SIMD instruction applies
 * one operation to every lane of a wide register: a 128-bit SSE register holds
 * 16 x 8-bit, 8 x 16-bit, 4 x 32-bit or 2 x 64-bit elements; AVX/AVX2 registers
 * are 256 bits wide and AVX-512 registers 512 bits. In theory a W-bit register
 * holding B-bit elements gives a speedup of W / B. This program measures how
 * much of that theory survives on a real machine.
 *
 * Kernels (choose with --kernel):
 *   add    c[i] = a[i] + b[i]                         (all element types)
 *   dot    s = sum a[i] * b[i]                        (f32, f64)
 *   image  c[i] = min(a[i] + b[i], 255), 8-bit pixels (u8: saturating add of
 *          two grayscale images, e.g. brightening with a light overlay)
 *
 * Every SIMD kernel is written with intrinsics: C functions that map to single
 * machine instructions (_mm256_add_ps is one VADDPS). Each function is compiled
 * for its instruction set with __attribute__((target("..."))), so ONE binary
 * contains every version, and the program asks the CPU at run time which ones
 * it may execute (__builtin_cpu_supports). Versions the CPU lacks are reported
 * as unavailable; the web laboratory then shows a SIMULATED result instead.
 *
 * The scalar reference must really be scalar: the compiler would otherwise
 * vectorise it automatically and the comparison would be meaningless. The
 * Makefile compiles with -fno-tree-vectorize, and the scalar functions carry
 * NO_AUTOVEC as a second guard. `make check-scalar` disassembles them to prove
 * that they contain no packed (vector) instructions.
 *
 * Usage:
 *   ./simd_bench                           add, f32, every instruction set
 *   ./simd_bench --kernel dot --type f64 --n 1000000 --iters 200
 *   ./simd_bench --kernel image --type u8 --unaligned
 *   ./simd_bench --isa scalar,avx2 --json  machine-readable output (web lab)
 *   ./simd_bench --detect                  which instruction sets this CPU has
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stddef.h>
#include "timer.h"

#if defined(__x86_64__) || defined(__i386__)
#define X86 1
#include <immintrin.h>
#else
#define X86 0
#endif

/* Keep the compiler from auto-vectorising the scalar reference loops. */
#if defined(__clang__)
#define NO_AUTOVEC
#define SCALAR_LOOP _Pragma("clang loop vectorize(disable) interleave(disable)")
#elif defined(__GNUC__)
#define NO_AUTOVEC __attribute__((optimize("no-tree-vectorize")))
#define SCALAR_LOOP
#else
#define NO_AUTOVEC
#define SCALAR_LOOP
#endif

#define ALIGNMENT 64            /* a cache line, and an AVX-512 register */
#define MAX_N     (1L << 24)    /* 16 M elements */

/* ------------------------------------------------------------------------ */
/* Element types, instruction sets and kernels                              */
/* ------------------------------------------------------------------------ */
enum { T_I8, T_I16, T_I32, T_I64, T_F32, T_F64, T_U8, NTYPES };
static const char *TYPE_NAME[NTYPES] = {"i8", "i16", "i32", "i64", "f32", "f64", "u8"};
static const int TYPE_BYTES[NTYPES] = {1, 2, 4, 8, 4, 8, 1};

enum { ISA_SCALAR, ISA_SSE, ISA_AVX, ISA_AVX2, ISA_AVX512, NISAS };
static const char *ISA_NAME[NISAS] = {"scalar", "sse", "avx", "avx2", "avx512"};
static const int ISA_BITS[NISAS] = {0, 128, 256, 256, 512};   /* 0 = one element */

enum { K_ADD, K_DOT, K_IMAGE, NKERNELS };
static const char *KERNEL_NAME[NKERNELS] = {"add", "dot", "image"};

/* CPU features a kernel version may need. */
enum { F_NONE, F_SSE2, F_AVX, F_AVX2, F_AVX512F, F_AVX512BW, NFEATURES };
static const char *FEATURE_NAME[NFEATURES] =
    {"none", "sse2", "avx", "avx2", "avx512f", "avx512bw"};

static int cpu_has(int f)
{
#if X86
    __builtin_cpu_init();
    switch (f) {            /* __builtin_cpu_supports needs string literals */
    case F_NONE:     return 1;
    case F_SSE2:     return __builtin_cpu_supports("sse2");
    case F_AVX:      return __builtin_cpu_supports("avx");
    case F_AVX2:     return __builtin_cpu_supports("avx2");
    case F_AVX512F:  return __builtin_cpu_supports("avx512f");
    case F_AVX512BW: return __builtin_cpu_supports("avx512bw");
    }
    return 0;
#else
    return f == F_NONE;
#endif
}

typedef void (*map_fn)(const void *a, const void *b, void *c, size_t n, int aligned);
typedef double (*dot_fn)(const void *a, const void *b, size_t n, int aligned);

static inline uint8_t sat_u8(unsigned x, unsigned y)
{
    unsigned s = x + y;
    return (uint8_t)(s > 255 ? 255 : s);
}

/* ------------------------------------------------------------------------ */
/* Scalar reference versions: one element per instruction                   */
/* ------------------------------------------------------------------------ */
#define DEF_SCALAR_ADD(T, SUF)                                               \
NO_AUTOVEC static void add_scalar_##SUF(const void *va, const void *vb,      \
                                        void *vc, size_t n, int aligned)     \
{                                                                            \
    const T *a = va, *b = vb; T *c = vc; (void)aligned;                      \
    SCALAR_LOOP                                                              \
    for (size_t i = 0; i < n; i++)                                           \
        c[i] = (T)(a[i] + b[i]);                                             \
}
DEF_SCALAR_ADD(int8_t, i8)
DEF_SCALAR_ADD(int16_t, i16)
DEF_SCALAR_ADD(int32_t, i32)
DEF_SCALAR_ADD(int64_t, i64)
DEF_SCALAR_ADD(float, f32)
DEF_SCALAR_ADD(double, f64)

#define DEF_SCALAR_DOT(T, SUF)                                               \
NO_AUTOVEC static double dot_scalar_##SUF(const void *va, const void *vb,    \
                                          size_t n, int aligned)             \
{                                                                            \
    const T *a = va, *b = vb; T s = 0; (void)aligned;                        \
    SCALAR_LOOP                                                              \
    for (size_t i = 0; i < n; i++)                                           \
        s += a[i] * b[i];                                                    \
    return (double)s;                                                        \
}
DEF_SCALAR_DOT(float, f32)
DEF_SCALAR_DOT(double, f64)

NO_AUTOVEC static void image_scalar_u8(const void *va, const void *vb, void *vc,
                                       size_t n, int aligned)
{
    const uint8_t *a = va, *b = vb; uint8_t *c = vc; (void)aligned;
    SCALAR_LOOP
    for (size_t i = 0; i < n; i++)
        c[i] = sat_u8(a[i], b[i]);              /* compare + select per pixel */
}

#if X86
/* ------------------------------------------------------------------------ */
/* SIMD versions                                                            */
/*                                                                          */
/* One macro writes the element-wise kernel (add / image) for one           */
/* instruction set and one element type. LD/ST are the aligned load/store,  */
/* LDU/STU the unaligned ones, OP the lane-wise operation and TAIL the      */
/* scalar code for the last n % lanes elements. The loop body is            */
/*      c[i .. i+L-1] = OP(a[i .. i+L-1], b[i .. i+L-1])                    */
/* i.e. ONE instruction processes L = (register bits / element bits) lanes. */
/* ------------------------------------------------------------------------ */
#define DEF_MAP(NAME, TARGET, T, VT, LD, LDU, ST, STU, OP, TAIL)             \
__attribute__((target(TARGET)))                                              \
static void NAME(const void *va, const void *vb, void *vc, size_t n,         \
                 int aligned)                                                \
{                                                                            \
    const T *a = va, *b = vb; T *c = vc;                                     \
    const size_t L = sizeof(VT) / sizeof(T);       /* lanes per register */  \
    size_t i = 0;                                                            \
    if (aligned)                                                             \
        for (; i + L <= n; i += L) {                                         \
            VT x = LD(a + i), y = LD(b + i);       /* load L lanes each  */  \
            ST(c + i, OP(x, y));                   /* L results at once  */  \
        }                                                                    \
    else                                                                     \
        for (; i + L <= n; i += L) {                                         \
            VT x = LDU(a + i), y = LDU(b + i);                               \
            STU(c + i, OP(x, y));                                            \
        }                                                                    \
    for (; i < n; i++)                             /* remainder (tail)   */  \
        c[i] = TAIL(a[i], b[i]);                                             \
}

/* Dot product: L partial sums in one register, combined at the end. */
#define DEF_DOT(NAME, TARGET, T, VT, LD, LDU, STU, MUL, ADD, ZERO)           \
__attribute__((target(TARGET)))                                              \
static double NAME(const void *va, const void *vb, size_t n, int aligned)    \
{                                                                            \
    const T *a = va, *b = vb;                                                \
    const size_t L = sizeof(VT) / sizeof(T);                                 \
    VT acc = ZERO();                                                         \
    size_t i = 0;                                                            \
    if (aligned)                                                             \
        for (; i + L <= n; i += L)                                           \
            acc = ADD(acc, MUL(LD(a + i), LD(b + i)));                       \
    else                                                                     \
        for (; i + L <= n; i += L)                                           \
            acc = ADD(acc, MUL(LDU(a + i), LDU(b + i)));                     \
    T part[64 / sizeof(T)];                        /* horizontal reduction */\
    STU(part, acc);                                                          \
    T s = 0;                                                                 \
    for (size_t k = 0; k < L; k++) s += part[k];                             \
    for (; i < n; i++) s += a[i] * b[i];                                     \
    return (double)s;                                                        \
}

#define WRAP_ADD(x, y) (x + y)          /* tail of a wrap-around integer add */

/* Loads and stores with the pointer casts each intrinsic expects. */
#define LDI128(p)     _mm_load_si128((const __m128i *)(const void *)(p))
#define LDUI128(p)    _mm_loadu_si128((const __m128i *)(const void *)(p))
#define STI128(p, v)  _mm_store_si128((__m128i *)(void *)(p), v)
#define STUI128(p, v) _mm_storeu_si128((__m128i *)(void *)(p), v)
#define LDI256(p)     _mm256_load_si256((const __m256i *)(const void *)(p))
#define LDUI256(p)    _mm256_loadu_si256((const __m256i *)(const void *)(p))
#define STI256(p, v)  _mm256_store_si256((__m256i *)(void *)(p), v)
#define STUI256(p, v) _mm256_storeu_si256((__m256i *)(void *)(p), v)
#define LDI512(p)     _mm512_load_si512((const void *)(p))
#define LDUI512(p)    _mm512_loadu_si512((const void *)(p))
#define STI512(p, v)  _mm512_store_si512((void *)(p), v)
#define STUI512(p, v) _mm512_storeu_si512((void *)(p), v)

/* ---- SSE2: 128-bit registers (xmm) ---- */
DEF_MAP(add_sse_i8,  "sse2", int8_t,  __m128i, LDI128, LDUI128, STI128, STUI128, _mm_add_epi8,  WRAP_ADD)
DEF_MAP(add_sse_i16, "sse2", int16_t, __m128i, LDI128, LDUI128, STI128, STUI128, _mm_add_epi16, WRAP_ADD)
DEF_MAP(add_sse_i32, "sse2", int32_t, __m128i, LDI128, LDUI128, STI128, STUI128, _mm_add_epi32, WRAP_ADD)
DEF_MAP(add_sse_i64, "sse2", int64_t, __m128i, LDI128, LDUI128, STI128, STUI128, _mm_add_epi64, WRAP_ADD)
DEF_MAP(add_sse_f32, "sse2", float,   __m128,  _mm_load_ps, _mm_loadu_ps, _mm_store_ps, _mm_storeu_ps, _mm_add_ps, WRAP_ADD)
DEF_MAP(add_sse_f64, "sse2", double,  __m128d, _mm_load_pd, _mm_loadu_pd, _mm_store_pd, _mm_storeu_pd, _mm_add_pd, WRAP_ADD)
DEF_MAP(image_sse_u8, "sse2", uint8_t, __m128i, LDI128, LDUI128, STI128, STUI128, _mm_adds_epu8, sat_u8)
DEF_DOT(dot_sse_f32, "sse2", float,  __m128,  _mm_load_ps, _mm_loadu_ps, _mm_storeu_ps, _mm_mul_ps, _mm_add_ps, _mm_setzero_ps)
DEF_DOT(dot_sse_f64, "sse2", double, __m128d, _mm_load_pd, _mm_loadu_pd, _mm_storeu_pd, _mm_mul_pd, _mm_add_pd, _mm_setzero_pd)

/* ---- AVX: 256-bit registers (ymm), floating point only ----
 * The first AVX generation widened only the floating-point instructions;
 * 256-bit integer arithmetic arrived with AVX2. */
DEF_MAP(add_avx_f32, "avx", float,  __m256,  _mm256_load_ps, _mm256_loadu_ps, _mm256_store_ps, _mm256_storeu_ps, _mm256_add_ps, WRAP_ADD)
DEF_MAP(add_avx_f64, "avx", double, __m256d, _mm256_load_pd, _mm256_loadu_pd, _mm256_store_pd, _mm256_storeu_pd, _mm256_add_pd, WRAP_ADD)
DEF_DOT(dot_avx_f32, "avx", float,  __m256,  _mm256_load_ps, _mm256_loadu_ps, _mm256_storeu_ps, _mm256_mul_ps, _mm256_add_ps, _mm256_setzero_ps)
DEF_DOT(dot_avx_f64, "avx", double, __m256d, _mm256_load_pd, _mm256_loadu_pd, _mm256_storeu_pd, _mm256_mul_pd, _mm256_add_pd, _mm256_setzero_pd)

/* ---- AVX2: 256-bit registers, integers too ---- */
DEF_MAP(add_avx2_i8,  "avx2", int8_t,  __m256i, LDI256, LDUI256, STI256, STUI256, _mm256_add_epi8,  WRAP_ADD)
DEF_MAP(add_avx2_i16, "avx2", int16_t, __m256i, LDI256, LDUI256, STI256, STUI256, _mm256_add_epi16, WRAP_ADD)
DEF_MAP(add_avx2_i32, "avx2", int32_t, __m256i, LDI256, LDUI256, STI256, STUI256, _mm256_add_epi32, WRAP_ADD)
DEF_MAP(add_avx2_i64, "avx2", int64_t, __m256i, LDI256, LDUI256, STI256, STUI256, _mm256_add_epi64, WRAP_ADD)
DEF_MAP(add_avx2_f32, "avx2", float,   __m256,  _mm256_load_ps, _mm256_loadu_ps, _mm256_store_ps, _mm256_storeu_ps, _mm256_add_ps, WRAP_ADD)
DEF_MAP(add_avx2_f64, "avx2", double,  __m256d, _mm256_load_pd, _mm256_loadu_pd, _mm256_store_pd, _mm256_storeu_pd, _mm256_add_pd, WRAP_ADD)
DEF_MAP(image_avx2_u8, "avx2", uint8_t, __m256i, LDI256, LDUI256, STI256, STUI256, _mm256_adds_epu8, sat_u8)
DEF_DOT(dot_avx2_f32, "avx2", float,  __m256,  _mm256_load_ps, _mm256_loadu_ps, _mm256_storeu_ps, _mm256_mul_ps, _mm256_add_ps, _mm256_setzero_ps)
DEF_DOT(dot_avx2_f64, "avx2", double, __m256d, _mm256_load_pd, _mm256_loadu_pd, _mm256_storeu_pd, _mm256_mul_pd, _mm256_add_pd, _mm256_setzero_pd)

/* ---- AVX-512: 512-bit registers (zmm). 8/16-bit lanes need AVX512BW. ---- */
DEF_MAP(add_avx512_i8,  "avx512f,avx512bw", int8_t,  __m512i, LDI512, LDUI512, STI512, STUI512, _mm512_add_epi8,  WRAP_ADD)
DEF_MAP(add_avx512_i16, "avx512f,avx512bw", int16_t, __m512i, LDI512, LDUI512, STI512, STUI512, _mm512_add_epi16, WRAP_ADD)
DEF_MAP(add_avx512_i32, "avx512f", int32_t, __m512i, LDI512, LDUI512, STI512, STUI512, _mm512_add_epi32, WRAP_ADD)
DEF_MAP(add_avx512_i64, "avx512f", int64_t, __m512i, LDI512, LDUI512, STI512, STUI512, _mm512_add_epi64, WRAP_ADD)
DEF_MAP(add_avx512_f32, "avx512f", float,   __m512,  _mm512_load_ps, _mm512_loadu_ps, _mm512_store_ps, _mm512_storeu_ps, _mm512_add_ps, WRAP_ADD)
DEF_MAP(add_avx512_f64, "avx512f", double,  __m512d, _mm512_load_pd, _mm512_loadu_pd, _mm512_store_pd, _mm512_storeu_pd, _mm512_add_pd, WRAP_ADD)
DEF_MAP(image_avx512_u8, "avx512f,avx512bw", uint8_t, __m512i, LDI512, LDUI512, STI512, STUI512, _mm512_adds_epu8, sat_u8)
DEF_DOT(dot_avx512_f32, "avx512f", float,  __m512,  _mm512_load_ps, _mm512_loadu_ps, _mm512_storeu_ps, _mm512_mul_ps, _mm512_add_ps, _mm512_setzero_ps)
DEF_DOT(dot_avx512_f64, "avx512f", double, __m512d, _mm512_load_pd, _mm512_loadu_pd, _mm512_storeu_pd, _mm512_mul_pd, _mm512_add_pd, _mm512_setzero_pd)
#endif /* X86 */

/* ------------------------------------------------------------------------ */
/* The table of implementations: (kernel, type, isa) -> function            */
/* ------------------------------------------------------------------------ */
typedef struct {
    int kernel, type, isa, needs;
    map_fn map;
    dot_fn dot;
} impl_t;

#define MAP(k, t, i, f, fn) {k, t, i, f, fn, NULL}
#define DOT(t, i, f, fn)    {K_DOT, t, i, f, NULL, fn}
static const impl_t IMPLS[] = {
    MAP(K_ADD, T_I8,  ISA_SCALAR, F_NONE, add_scalar_i8),
    MAP(K_ADD, T_I16, ISA_SCALAR, F_NONE, add_scalar_i16),
    MAP(K_ADD, T_I32, ISA_SCALAR, F_NONE, add_scalar_i32),
    MAP(K_ADD, T_I64, ISA_SCALAR, F_NONE, add_scalar_i64),
    MAP(K_ADD, T_F32, ISA_SCALAR, F_NONE, add_scalar_f32),
    MAP(K_ADD, T_F64, ISA_SCALAR, F_NONE, add_scalar_f64),
    MAP(K_IMAGE, T_U8, ISA_SCALAR, F_NONE, image_scalar_u8),
    DOT(T_F32, ISA_SCALAR, F_NONE, dot_scalar_f32),
    DOT(T_F64, ISA_SCALAR, F_NONE, dot_scalar_f64),
#if X86
    MAP(K_ADD, T_I8,  ISA_SSE, F_SSE2, add_sse_i8),
    MAP(K_ADD, T_I16, ISA_SSE, F_SSE2, add_sse_i16),
    MAP(K_ADD, T_I32, ISA_SSE, F_SSE2, add_sse_i32),
    MAP(K_ADD, T_I64, ISA_SSE, F_SSE2, add_sse_i64),
    MAP(K_ADD, T_F32, ISA_SSE, F_SSE2, add_sse_f32),
    MAP(K_ADD, T_F64, ISA_SSE, F_SSE2, add_sse_f64),
    MAP(K_IMAGE, T_U8, ISA_SSE, F_SSE2, image_sse_u8),
    DOT(T_F32, ISA_SSE, F_SSE2, dot_sse_f32),
    DOT(T_F64, ISA_SSE, F_SSE2, dot_sse_f64),
    MAP(K_ADD, T_F32, ISA_AVX, F_AVX, add_avx_f32),
    MAP(K_ADD, T_F64, ISA_AVX, F_AVX, add_avx_f64),
    DOT(T_F32, ISA_AVX, F_AVX, dot_avx_f32),
    DOT(T_F64, ISA_AVX, F_AVX, dot_avx_f64),
    MAP(K_ADD, T_I8,  ISA_AVX2, F_AVX2, add_avx2_i8),
    MAP(K_ADD, T_I16, ISA_AVX2, F_AVX2, add_avx2_i16),
    MAP(K_ADD, T_I32, ISA_AVX2, F_AVX2, add_avx2_i32),
    MAP(K_ADD, T_I64, ISA_AVX2, F_AVX2, add_avx2_i64),
    MAP(K_ADD, T_F32, ISA_AVX2, F_AVX2, add_avx2_f32),
    MAP(K_ADD, T_F64, ISA_AVX2, F_AVX2, add_avx2_f64),
    MAP(K_IMAGE, T_U8, ISA_AVX2, F_AVX2, image_avx2_u8),
    DOT(T_F32, ISA_AVX2, F_AVX2, dot_avx2_f32),
    DOT(T_F64, ISA_AVX2, F_AVX2, dot_avx2_f64),
    MAP(K_ADD, T_I8,  ISA_AVX512, F_AVX512BW, add_avx512_i8),
    MAP(K_ADD, T_I16, ISA_AVX512, F_AVX512BW, add_avx512_i16),
    MAP(K_ADD, T_I32, ISA_AVX512, F_AVX512F, add_avx512_i32),
    MAP(K_ADD, T_I64, ISA_AVX512, F_AVX512F, add_avx512_i64),
    MAP(K_ADD, T_F32, ISA_AVX512, F_AVX512F, add_avx512_f32),
    MAP(K_ADD, T_F64, ISA_AVX512, F_AVX512F, add_avx512_f64),
    MAP(K_IMAGE, T_U8, ISA_AVX512, F_AVX512BW, image_avx512_u8),
    DOT(T_F32, ISA_AVX512, F_AVX512F, dot_avx512_f32),
    DOT(T_F64, ISA_AVX512, F_AVX512F, dot_avx512_f64),
#endif
};
#define NIMPLS (sizeof IMPLS / sizeof IMPLS[0])

static const impl_t *find_impl(int k, int t, int isa)
{
    for (size_t i = 0; i < NIMPLS; i++)
        if (IMPLS[i].kernel == k && IMPLS[i].type == t && IMPLS[i].isa == isa)
            return &IMPLS[i];
    return NULL;
}

/* ------------------------------------------------------------------------ */
/* Test data. The patterns keep every value small and every partial sum     */
/* exactly representable, so the scalar and SIMD results must be IDENTICAL */
/* (for the dot product the sum over each period of 13 * 17 = 221 elements  */
/* is exactly zero, whatever the order of the additions).                   */
/* ------------------------------------------------------------------------ */
static void fill(void *p, int type, size_t n, int which)
{
    for (size_t i = 0; i < n; i++) {
        long v = which == 0 ? (long)(i % 17) - 8 : (long)(i % 13) - 6;
        switch (type) {
        case T_I8:  ((int8_t *)p)[i] = (int8_t)v; break;
        case T_I16: ((int16_t *)p)[i] = (int16_t)v; break;
        case T_I32: ((int32_t *)p)[i] = (int32_t)v; break;
        case T_I64: ((int64_t *)p)[i] = v; break;
        case T_F32: ((float *)p)[i] = (float)v * (which ? 0.25f : 0.125f); break;
        case T_F64: ((double *)p)[i] = (double)v * (which ? 0.25 : 0.125); break;
        case T_U8:  ((uint8_t *)p)[i] =                /* pixels 0..255 */
                        (uint8_t)(which == 0 ? (i * 37) & 255 : (i * 11) & 127);
                    break;
        }
    }
}

/* ------------------------------------------------------------------------ */
/* Measurement                                                              */
/* ------------------------------------------------------------------------ */
typedef struct {
    int isa, available, supported, correct;
    double seconds;          /* best time for all iterations */
    const char *reason;
} result_t;

static volatile double sink;    /* keeps dot-product results alive */

static double time_impl(const impl_t *im, const void *a, const void *b, void *c,
                        size_t n, long iters, int aligned)
{
    double best = 1e30;
    for (int rep = 0; rep < 3; rep++) {        /* best of 3 repetitions */
        double t0 = now_sec();
        if (im->dot) {
            double s = 0;
            for (long r = 0; r < iters; r++) s += im->dot(a, b, n, aligned);
            sink = s;
        } else {
            for (long r = 0; r < iters; r++) {
                im->map(a, b, c, n, aligned);
                do_not_optimise(c);
            }
        }
        double t = now_sec() - t0;
        if (t < best) best = t;
        if (t > 1.0) break;                    /* long runs: one is enough */
    }
    return best;
}

static int parse_isa(const char *s)
{
    for (int i = 0; i < NISAS; i++) if (!strcmp(s, ISA_NAME[i])) return i;
    return -1;
}

static void usage(const char *prog)
{
    fprintf(stderr,
        "usage: %s [--kernel add|dot|image] [--type i8|i16|i32|i64|f32|f64|u8]\n"
        "          [--n ELEMENTS] [--iters N] [--isa all|scalar,sse,avx,avx2,avx512]\n"
        "          [--unaligned] [--json] [--detect]\n", prog);
}

static void print_detect(int json)
{
    if (json) {
        printf("{\"arch\": \"%s\", \"features\": {", X86 ? "x86" : "other");
        for (int f = F_SSE2; f < NFEATURES; f++)
            printf("%s\"%s\": %s", f > F_SSE2 ? ", " : "", FEATURE_NAME[f],
                   cpu_has(f) ? "true" : "false");
        printf("}}\n");
    } else {
        printf("SIMD instruction sets on this CPU:\n");
        for (int f = F_SSE2; f < NFEATURES; f++)
            printf("  %-9s %s\n", FEATURE_NAME[f], cpu_has(f) ? "yes" : "no");
    }
}

int main(int argc, char **argv)
{
    int kernel = K_ADD, type = T_F32, aligned = 1, json = 0, detect = 0;
    long n = 1L << 16, iters = 2000;
    int want[NISAS] = {1, 1, 1, 1, 1};

    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "--json")) json = 1;
        else if (!strcmp(a, "--detect")) detect = 1;
        else if (!strcmp(a, "--unaligned")) aligned = 0;
        else if (!strcmp(a, "--aligned")) aligned = 1;
        else if (v && !strcmp(a, "--n")) { n = atol(v); i++; }
        else if (v && !strcmp(a, "--iters")) { iters = atol(v); i++; }
        else if (v && !strcmp(a, "--kernel")) {
            kernel = -1;
            for (int k = 0; k < NKERNELS; k++) if (!strcmp(v, KERNEL_NAME[k])) kernel = k;
            i++;
        } else if (v && !strcmp(a, "--type")) {
            type = -1;
            for (int t = 0; t < NTYPES; t++) if (!strcmp(v, TYPE_NAME[t])) type = t;
            i++;
        } else if (v && !strcmp(a, "--isa")) {
            if (strcmp(v, "all")) {
                char buf[128];
                memset(want, 0, sizeof want);
                snprintf(buf, sizeof buf, "%s", v);
                for (char *tok = strtok(buf, ","); tok; tok = strtok(NULL, ",")) {
                    int k = parse_isa(tok);
                    if (k < 0) { usage(argv[0]); return 2; }
                    want[k] = 1;
                }
            }
            i++;
        } else { usage(argv[0]); return 2; }
    }
    if (detect) { print_detect(json); return 0; }
    if (kernel < 0 || type < 0 || n < 1 || n > MAX_N || iters < 1) {
        usage(argv[0]); return 2;
    }
    if (kernel == K_IMAGE) type = T_U8;                 /* pixels are bytes */
    if (kernel == K_DOT && type != T_F32 && type != T_F64) {
        fprintf(stderr, "the dot product is defined for f32 and f64\n");
        return 2;
    }
    if (kernel == K_ADD && type == T_U8) type = T_I8;
    want[ISA_SCALAR] = 1;                               /* the reference */

    /* Three arrays, 64-byte aligned. In unaligned mode every array starts one
     * element past the alignment boundary, so vector loads straddle lines. */
    const size_t esz = (size_t)TYPE_BYTES[type];
    const size_t off = aligned ? 0 : esz;
    const size_t bytes = ((size_t)n * esz + off + ALIGNMENT) / ALIGNMENT * ALIGNMENT;
    char *ba = aligned_alloc(ALIGNMENT, bytes), *bb = aligned_alloc(ALIGNMENT, bytes);
    char *bc = aligned_alloc(ALIGNMENT, bytes), *ref = aligned_alloc(ALIGNMENT, bytes);
    if (!ba || !bb || !bc || !ref) { fprintf(stderr, "out of memory\n"); return 1; }
    void *a = ba + off, *b = bb + off, *c = bc + off;
    fill(a, type, (size_t)n, 0);
    fill(b, type, (size_t)n, 1);

    /* Reference result from the scalar version. */
    const impl_t *sc = find_impl(kernel, type, ISA_SCALAR);
    double ref_dot = 0;
    if (sc->dot) ref_dot = sc->dot(a, b, (size_t)n, aligned);
    else sc->map(a, b, ref + off, (size_t)n, aligned);

    result_t res[NISAS];
    for (int isa = 0; isa < NISAS; isa++) {
        result_t *r = &res[isa];
        memset(r, 0, sizeof *r);
        r->isa = isa;
        if (!want[isa]) { r->reason = "not requested"; continue; }
        const impl_t *im = find_impl(kernel, type, isa);
        if (!im) {
            r->reason = !X86 && isa ? "not an x86 processor"
                      : isa == ISA_AVX ? "AVX has no 256-bit integer instructions (they arrived with AVX2)"
                      : "no such kernel version";
            continue;
        }
        r->supported = 1;
        if (!cpu_has(im->needs)) {
            static char why[NISAS][64];
            snprintf(why[isa], sizeof why[isa], "this CPU lacks %s", FEATURE_NAME[im->needs]);
            r->reason = why[isa];
            continue;
        }
        r->available = 1;
        memset(c, 0, (size_t)n * esz);
        if (im->dot) r->correct = im->dot(a, b, (size_t)n, aligned) == ref_dot;
        else {
            im->map(a, b, c, (size_t)n, aligned);
            r->correct = memcmp(c, ref + off, (size_t)n * esz) == 0;
        }
        r->seconds = time_impl(im, a, b, c, (size_t)n, iters, aligned);
    }

    /* Derived metrics. */
    const int is_float = type == T_F32 || type == T_F64;
    const double elems = (double)n * (double)iters;
    const double flop_per_elem = kernel == K_DOT ? 2.0 : 1.0;
    const double bytes_per_elem = (kernel == K_DOT ? 2.0 : 3.0) * (double)esz;
    const double t_scalar = res[ISA_SCALAR].seconds;
    const int elem_bits = 8 * (int)esz;

    if (json) {
        printf("{\"kernel\": \"%s\", \"type\": \"%s\", \"elem_bits\": %d, "
               "\"n\": %ld, \"iters\": %ld, \"aligned\": %s, "
               "\"working_set_bytes\": %.0f, \"bytes_per_elem\": %.0f, "
               "\"flops_per_elem\": %s, \"arch\": \"%s\", \"results\": [",
               KERNEL_NAME[kernel], TYPE_NAME[type], elem_bits, n, iters,
               aligned ? "true" : "false", (double)n * bytes_per_elem,
               bytes_per_elem, is_float ? (kernel == K_DOT ? "2" : "1") : "null",
               X86 ? "x86" : "other");
        for (int isa = 0; isa < NISAS; isa++) {
            result_t *r = &res[isa];
            int lanes = ISA_BITS[isa] ? ISA_BITS[isa] / elem_bits : 1;
            printf("%s{\"isa\": \"%s\", \"bits\": %d, \"lanes\": %d, "
                   "\"supported\": %s, \"available\": %s",
                   isa ? ", " : "", ISA_NAME[isa], ISA_BITS[isa] ? ISA_BITS[isa] : elem_bits,
                   lanes, r->supported ? "true" : "false",
                   r->available ? "true" : "false");
            if (r->available) {
                double t = r->seconds;
                printf(", \"time_s\": %.6f, \"ns_per_elem\": %.4f, "
                       "\"elems_per_s\": %.4e, \"bandwidth_gbs\": %.3f, "
                       "\"speedup\": %.3f, \"correct\": %s",
                       t, t / elems * 1e9, elems / t,
                       elems * bytes_per_elem / t / 1e9, t_scalar / t,
                       r->correct ? "true" : "false");
                if (is_float) printf(", \"gflops\": %.3f", elems * flop_per_elem / t / 1e9);
            } else if (r->reason) {
                printf(", \"reason\": \"%s\"", r->reason);
            }
            printf("}");
        }
        printf("]}\n");
    } else {
        printf("Kernel %s, %s elements (%d-bit), n = %ld, %ld iterations, %s\n",
               KERNEL_NAME[kernel], TYPE_NAME[type], elem_bits, n, iters,
               aligned ? "aligned" : "unaligned (offset by one element)");
        printf("Working set %.1f KiB\n\n", (double)n * bytes_per_elem / 1024);
        printf("  %-7s %5s %9s %10s %11s %9s %9s %8s\n", "ISA", "lanes", "time [s]",
               "Melem/s", is_float ? "GFLOP/s" : "", "GB/s", "speedup", "ideal");
        for (int isa = 0; isa < NISAS; isa++) {
            result_t *r = &res[isa];
            int lanes = ISA_BITS[isa] ? ISA_BITS[isa] / elem_bits : 1;
            if (!r->available) {
                if (want[isa]) printf("  %-7s %5d   -- %s\n", ISA_NAME[isa], lanes, r->reason);
                continue;
            }
            double t = r->seconds;
            char gf[16] = "";
            if (is_float) snprintf(gf, sizeof gf, "%.2f", elems * flop_per_elem / t / 1e9);
            printf("  %-7s %5d %9.4f %10.1f %11s %9.2f %8.2fx %7dx%s\n", ISA_NAME[isa],
                   lanes, t, elems / t / 1e6, gf, elems * bytes_per_elem / t / 1e9,
                   t_scalar / t, lanes, r->correct ? "" : "  WRONG RESULT");
        }
        printf("\n'ideal' is the number of lanes: the speedup if only the\n"
               "arithmetic mattered. Memory bandwidth, loads/stores, the loop\n"
               "overhead and the clock frequency decide how much of it you get.\n");
    }
    free(ba); free(bb); free(bc); free(ref);
    return 0;
}
