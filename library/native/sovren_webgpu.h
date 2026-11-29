#ifndef SOVREN_WEBGPU_H
#define SOVREN_WEBGPU_H
#include <stdint.h>
#if defined(_WIN32)
# if defined(SOVREN_WEBGPU_IMPLEMENTATION)
#  define SOVREN_WGPU_API __declspec(dllexport)
# else
#  define SOVREN_WGPU_API __declspec(dllimport)
# endif
#else
# define SOVREN_WGPU_API
#endif
#ifdef __cplusplus
extern "C" {
#endif
typedef struct SovWgpu SovWgpu;
SOVREN_WGPU_API SovWgpu *sov_wgpu_open(int32_t require_hardware);
SOVREN_WGPU_API int32_t sov_wgpu_close(SovWgpu *context);
SOVREN_WGPU_API int32_t sov_wgpu_adapter_kind(SovWgpu *context);
SOVREN_WGPU_API const char *sov_wgpu_adapter_name(SovWgpu *context);
SOVREN_WGPU_API const char *sov_wgpu_error(SovWgpu *context);
SOVREN_WGPU_API uint32_t sov_wgpu_version(void);
SOVREN_WGPU_API int32_t sov_wgpu_apply_u32(SovWgpu *context, const char *shader,
                                        uint32_t *values, uint32_t count, uint32_t groups);
#ifdef __cplusplus
}
#endif
#endif
