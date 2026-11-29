/* Compile against NVIDIA's actual cuda.h and link a real libcuda.so.1.
 * This adapter does not emulate CUDA or evaluate a kernel on the host.
 */
#include <cuda.h>
#include <stdint.h>
#include <stddef.h>
#include <limits.h>

_Static_assert(sizeof(CUdeviceptr) == 8, "CUDA binding requires 64-bit device pointers");
_Static_assert(sizeof(size_t) == 8, "CUDA binding requires LP64 size_t");

CUresult sov_cuda_launch_1d(CUfunction function, uint32_t count,
                           uint32_t block_size, void **parameters) {
    if (!function || !count || !block_size || !parameters)
        return CUDA_ERROR_INVALID_VALUE;
    uint64_t groups = ((uint64_t)count + block_size - 1) / block_size;
    if (groups > UINT_MAX) return CUDA_ERROR_INVALID_VALUE;
    return cuLaunchKernel(function, (unsigned int)groups, 1, 1,
                          block_size, 1, 1, 0, NULL, parameters, NULL);
}
