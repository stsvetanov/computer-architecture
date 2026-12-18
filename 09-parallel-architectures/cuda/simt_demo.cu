/*
 * simt_demo.cu - SIMT on a real NVIDIA GPU (OPTIONAL: needs nvcc and a GPU).
 *
 * Chapter 9, Section 9.8.2 (the CUDA programming model). Nothing else in the
 * repository needs a GPU: the web laboratory's "GPU SIMT" experiment is a
 * hardware-independent simulation. Run this program where a GPU is available,
 * for example in a free Google Colab notebook with a GPU runtime:
 *
 *     nvcc -O2 -o simt_demo simt_demo.cu && ./simt_demo
 *
 * It does two things:
 *   1. matrix addition with a 2-D grid of 2-D thread blocks; every thread
 *      computes one element (C = A + B), checked against the CPU;
 *   2. branch divergence: the same arithmetic, once with a branch that every
 *      thread of a warp takes the same way (by warp) and once with a branch
 *      that splits each warp (by lane). The divergent version runs both
 *      paths one after the other and is measurably slower.
 */
#include <cstdio>
#include <cstdlib>
#include <vector>

#define CHECK(call) do {                                                    \
    cudaError_t e_ = (call);                                                \
    if (e_ != cudaSuccess) {                                                \
        fprintf(stderr, "CUDA error %s at %s:%d\n",                         \
                cudaGetErrorString(e_), __FILE__, __LINE__);                \
        exit(1);                                                            \
    }                                                                       \
} while (0)

__global__ void matAdd(const float *A, const float *B, float *C, int n, int m)
{
    int col = blockIdx.x * blockDim.x + threadIdx.x;   // global thread index
    int row = blockIdx.y * blockDim.y + threadIdx.y;
    if (row < n && col < m)                             // threads past the edge idle
        C[row * m + col] = A[row * m + col] + B[row * m + col];
}

// Heavy arithmetic on each path so that the cost of divergence is visible.
__device__ float pathA(float x) { for (int k = 0; k < 256; k++) x = x * 1.0001f + 0.5f; return x; }
__device__ float pathB(float x) { for (int k = 0; k < 256; k++) x = x * 0.9999f - 0.5f; return x; }

__global__ void uniformBranch(float *x, int n)
{
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    if ((i / warpSize) % 2 == 0) x[i] = pathA(x[i]);   // whole warps agree
    else                         x[i] = pathB(x[i]);
}

__global__ void divergentBranch(float *x, int n)
{
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n) return;
    if (i % 2 == 0) x[i] = pathA(x[i]);                // every warp splits
    else            x[i] = pathB(x[i]);
}

static float timeKernel(void (*launch)(float *, int), float *d, int n)
{
    cudaEvent_t t0, t1;
    CHECK(cudaEventCreate(&t0)); CHECK(cudaEventCreate(&t1));
    launch(d, n);                                      // warm-up
    CHECK(cudaEventRecord(t0));
    for (int r = 0; r < 10; r++) launch(d, n);
    CHECK(cudaEventRecord(t1));
    CHECK(cudaEventSynchronize(t1));
    float ms = 0;
    CHECK(cudaEventElapsedTime(&ms, t0, t1));
    return ms / 10;
}

static void launchUniform(float *d, int n)   { uniformBranch<<<(n + 255) / 256, 256>>>(d, n); }
static void launchDivergent(float *d, int n) { divergentBranch<<<(n + 255) / 256, 256>>>(d, n); }

int main()
{
    cudaDeviceProp p;
    CHECK(cudaGetDeviceProperties(&p, 0));
    printf("GPU: %s, %d SMs, warp size %d\n\n", p.name, p.multiProcessorCount,
           p.warpSize);

    // ---- 1. matrix addition ----
    const int n = 1000, m = 1500;                      // not multiples of 16
    std::vector<float> A(n * m), B(n * m), C(n * m);
    for (int i = 0; i < n * m; i++) { A[i] = i % 7; B[i] = i % 11; }
    float *dA, *dB, *dC;
    CHECK(cudaMalloc(&dA, n * m * sizeof(float)));
    CHECK(cudaMalloc(&dB, n * m * sizeof(float)));
    CHECK(cudaMalloc(&dC, n * m * sizeof(float)));
    CHECK(cudaMemcpy(dA, A.data(), n * m * sizeof(float), cudaMemcpyHostToDevice));
    CHECK(cudaMemcpy(dB, B.data(), n * m * sizeof(float), cudaMemcpyHostToDevice));
    dim3 block(16, 16);                                // 256 threads = 8 warps
    dim3 grid((m + block.x - 1) / block.x, (n + block.y - 1) / block.y);
    matAdd<<<grid, block>>>(dA, dB, dC, n, m);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(C.data(), dC, n * m * sizeof(float), cudaMemcpyDeviceToHost));
    int bad = 0;
    for (int i = 0; i < n * m; i++) bad += C[i] != A[i] + B[i];
    long threads = (long)grid.x * grid.y * block.x * block.y;
    printf("matAdd %d x %d: grid %u x %u blocks of %u x %u threads\n", n, m,
           grid.x, grid.y, block.x, block.y);
    printf("  %ld threads for %d elements (%ld idle at the edges), %s\n\n",
           threads, n * m, threads - (long)n * m, bad ? "WRONG" : "correct");

    // ---- 2. divergence ----
    const int N = 1 << 22;
    float *dx;
    CHECK(cudaMalloc(&dx, N * sizeof(float)));
    CHECK(cudaMemset(dx, 0, N * sizeof(float)));
    float tu = timeKernel(launchUniform, dx, N);
    float td = timeKernel(launchDivergent, dx, N);
    printf("branch by warp (no divergence) : %7.3f ms\n", tu);
    printf("branch by lane (every warp splits): %7.3f ms  (%.2fx slower)\n",
           td, td / tu);
    printf("Within a warp both paths run one after the other, half the lanes idle.\n");

    cudaFree(dA); cudaFree(dB); cudaFree(dC); cudaFree(dx);
    return 0;
}
