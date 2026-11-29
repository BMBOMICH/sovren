/* wgpu-native C-ABI adapter, built against wgpu 0.19.3's actual headers.
 * No substitute GPU implementation or host evaluation of the shader exists.
 * Callers own valid raw addresses and serialize access to each context.
 */
#include <wgpu.h>
#include <stdint.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    WGPUInstance instance;
    WGPUAdapter adapter;
    WGPUDevice device;
    WGPUQueue queue;
    WGPUAdapterType kind;
    atomic_int error;
    atomic_int lost;
    pthread_mutex_t message_lock;
    char name[512];
    char message[1024];
    char snapshot[1024];
} SovWgpu;

static void on_error(WGPUErrorType type, const char *message, void *userdata) {
    SovWgpu *context = userdata;
    pthread_mutex_lock(&context->message_lock);
    snprintf(context->message, sizeof context->message, "%s", message ? message : "WebGPU error");
    pthread_mutex_unlock(&context->message_lock);
    atomic_store(&context->error, (int)type);
}

static void on_lost(WGPUDeviceLostReason reason, const char *message, void *userdata) {
    SovWgpu *context = userdata;
    if (reason != WGPUDeviceLostReason_Destroyed) {
        pthread_mutex_lock(&context->message_lock);
        snprintf(context->message, sizeof context->message, "%s", message ? message : "WebGPU device lost");
        pthread_mutex_unlock(&context->message_lock);
        atomic_store(&context->lost, 1);
    }
}

static void on_device(WGPURequestDeviceStatus status, WGPUDevice device,
                      const char *message, void *userdata) {
    SovWgpu *context = userdata;
    if (status == WGPURequestDeviceStatus_Success) context->device = device;
    else on_error(WGPUErrorType_Internal, message, context);
}

typedef struct { atomic_int status; atomic_int references; } MapRequest;

static void release_map(MapRequest *request) {
    if (request && atomic_fetch_sub(&request->references, 1) == 1) free(request);
}

static void on_map(WGPUBufferMapAsyncStatus status, void *userdata) {
    MapRequest *request = userdata;
    atomic_store(&request->status, (int)status + 1);
    release_map(request);
}

int32_t sov_wgpu_close(SovWgpu *context) {
    if (!context) return -1;
    if (context->queue) wgpuQueueRelease(context->queue);
    if (context->device) {
        wgpuDeviceDestroy(context->device);
        wgpuDeviceRelease(context->device);
    }
    if (context->adapter) wgpuAdapterRelease(context->adapter);
    if (context->instance) wgpuInstanceRelease(context->instance);
    pthread_mutex_destroy(&context->message_lock);
    free(context);
    return 0;
}

SovWgpu *sov_wgpu_open(int32_t require_hardware) {
    if (require_hardware != 0 && require_hardware != 1) return NULL;
    SovWgpu *context = calloc(1, sizeof *context);
    if (!context) return NULL;
    if (pthread_mutex_init(&context->message_lock, NULL)) { free(context); return NULL; }
    atomic_init(&context->error, 0);
    atomic_init(&context->lost, 0);
    /* This Linux adapter uses Vulkan explicitly; probing GLES may require a
       display connection and is outside this compute-only ABI's contract. */
    WGPUInstanceExtras extras = {
        .chain.sType = (WGPUSType)WGPUSType_InstanceExtras,
        .backends = WGPUInstanceBackend_Vulkan,
    };
    WGPUInstanceDescriptor instance_descriptor = {.nextInChain = &extras.chain};
    context->instance = wgpuCreateInstance(&instance_descriptor);
    if (!context->instance) goto failure;
    size_t count = wgpuInstanceEnumerateAdapters(context->instance, NULL, NULL);
    if (!count || count > SIZE_MAX / sizeof(WGPUAdapter)) goto failure;
    WGPUAdapter *adapters = calloc(count, sizeof *adapters);
    if (!adapters) goto failure;
    wgpuInstanceEnumerateAdapters(context->instance, NULL, adapters);
    int best = -1;
    for (size_t i = 0; i < count; ++i) {
        WGPUAdapterInfo info = {0};
        wgpuAdapterGetInfo(adapters[i], &info);
        int hardware = info.adapterType == WGPUAdapterType_DiscreteGPU ||
                       info.adapterType == WGPUAdapterType_IntegratedGPU;
        int score = hardware ? 2 : (require_hardware ? -1 : 0);
        if (score > best) {
            if (context->adapter) wgpuAdapterRelease(context->adapter);
            context->adapter = adapters[i];
            adapters[i] = NULL;
            context->kind = info.adapterType;
            snprintf(context->name, sizeof context->name, "%s", info.device ? info.device : "unnamed adapter");
            best = score;
        }
        wgpuAdapterInfoFreeMembers(info);
        if (adapters[i]) wgpuAdapterRelease(adapters[i]);
    }
    free(adapters);
    if (!context->adapter) goto failure;
    WGPUDeviceDescriptor descriptor = {0};
    descriptor.label = "Sovren WebGPU compute";
    descriptor.deviceLostCallback = on_lost;
    descriptor.deviceLostUserdata = context;
    descriptor.uncapturedErrorCallbackInfo.callback = on_error;
    descriptor.uncapturedErrorCallbackInfo.userdata = context;
    /* In this pinned wgpu-native ABI, request-device invokes its callback
       synchronously, as documented by the package's own native binding. */
    wgpuAdapterRequestDevice(context->adapter, &descriptor, on_device, context);
    if (!context->device || atomic_load(&context->error)) goto failure;
    context->queue = wgpuDeviceGetQueue(context->device);
    if (!context->queue) goto failure;
    return context;
failure:
    sov_wgpu_close(context);
    return NULL;
}

int32_t sov_wgpu_adapter_kind(SovWgpu *context) {
    return context ? (int32_t)context->kind : -1;
}

const char *sov_wgpu_adapter_name(SovWgpu *context) {
    return context ? context->name : "no context";
}

const char *sov_wgpu_error(SovWgpu *context) {
    if (!context) return "no context";
    pthread_mutex_lock(&context->message_lock);
    memcpy(context->snapshot, context->message, sizeof context->snapshot);
    pthread_mutex_unlock(&context->message_lock);
    return context->snapshot;
}

uint32_t sov_wgpu_version(void) { return wgpuGetVersion(); }

int32_t sov_wgpu_apply_u32(SovWgpu *context, const char *shader,
                          uint32_t *values, uint32_t count, uint32_t groups) {
    if (!context || !shader || (!values && count)) return -1;
    if (atomic_load(&context->lost)) return -8;
    if (!count) return 0;
    WGPUSupportedLimits limits = {0};
    if (!wgpuDeviceGetLimits(context->device, &limits)) return -2;
    uint64_t bytes = (uint64_t)count * sizeof *values;
    if (!groups || groups > limits.limits.maxComputeWorkgroupsPerDimension ||
        bytes > limits.limits.maxBufferSize || bytes > limits.limits.maxStorageBufferBindingSize)
        return -2;
    atomic_store(&context->error, 0);
    pthread_mutex_lock(&context->message_lock);
    context->message[0] = 0;
    pthread_mutex_unlock(&context->message_lock);
    WGPUBuffer storage = NULL, readback = NULL;
    WGPUShaderModule module = NULL;
    WGPUComputePipeline pipeline = NULL;
    WGPUBindGroupLayout layout = NULL;
    WGPUBindGroup bind = NULL;
    WGPUCommandEncoder encoder = NULL;
    WGPUComputePassEncoder pass = NULL;
    WGPUCommandBuffer command = NULL;
    int32_t result = -3;
    int mapped = 0;
    MapRequest *map_request = NULL;
    WGPUBufferDescriptor buffer_descriptor = {
        .usage = WGPUBufferUsage_Storage | WGPUBufferUsage_CopyDst | WGPUBufferUsage_CopySrc,
        .size = bytes,
    };
    storage = wgpuDeviceCreateBuffer(context->device, &buffer_descriptor);
    buffer_descriptor.usage = WGPUBufferUsage_CopyDst | WGPUBufferUsage_MapRead;
    readback = wgpuDeviceCreateBuffer(context->device, &buffer_descriptor);
    if (!storage || !readback || atomic_load(&context->error)) goto cleanup;
    WGPUShaderModuleWGSLDescriptor wgsl = {
        .chain.sType = WGPUSType_ShaderModuleWGSLDescriptor, .code = shader,
    };
    WGPUShaderModuleDescriptor shader_descriptor = {.nextInChain = &wgsl.chain};
    module = wgpuDeviceCreateShaderModule(context->device, &shader_descriptor);
    if (!module || atomic_load(&context->error)) { result = -4; goto cleanup; }
    WGPUComputePipelineDescriptor pipeline_descriptor = {
        .compute = {.module = module, .entryPoint = "main"},
    };
    pipeline = wgpuDeviceCreateComputePipeline(context->device, &pipeline_descriptor);
    if (!pipeline || atomic_load(&context->error)) { result = -4; goto cleanup; }
    layout = wgpuComputePipelineGetBindGroupLayout(pipeline, 0);
    WGPUBindGroupEntry entry = {.binding = 0, .buffer = storage, .size = bytes};
    WGPUBindGroupDescriptor bind_descriptor = {.layout = layout, .entryCount = 1, .entries = &entry};
    bind = wgpuDeviceCreateBindGroup(context->device, &bind_descriptor);
    if (!bind || atomic_load(&context->error)) goto cleanup;
    wgpuQueueWriteBuffer(context->queue, storage, 0, values, (size_t)bytes);
    encoder = wgpuDeviceCreateCommandEncoder(context->device, NULL);
    if (!encoder) goto cleanup;
    pass = wgpuCommandEncoderBeginComputePass(encoder, NULL);
    if (!pass) goto cleanup;
    wgpuComputePassEncoderSetPipeline(pass, pipeline);
    wgpuComputePassEncoderSetBindGroup(pass, 0, bind, 0, NULL);
    wgpuComputePassEncoderDispatchWorkgroups(pass, groups, 1, 1);
    wgpuComputePassEncoderEnd(pass);
    wgpuComputePassEncoderRelease(pass);
    pass = NULL;
    wgpuCommandEncoderCopyBufferToBuffer(encoder, storage, 0, readback, 0, bytes);
    command = wgpuCommandEncoderFinish(encoder, NULL);
    if (!command || atomic_load(&context->error)) goto cleanup;
    wgpuQueueSubmit(context->queue, 1, &command);
    map_request = calloc(1, sizeof *map_request);
    if (!map_request) goto cleanup;
    atomic_init(&map_request->status, 0);
    atomic_init(&map_request->references, 2);
    wgpuBufferMapAsync(readback, WGPUMapMode_Read, 0, (size_t)bytes, on_map, map_request);
    wgpuDevicePoll(context->device, 1, NULL);
    if (atomic_load(&map_request->status) != (int)WGPUBufferMapAsyncStatus_Success + 1 ||
        atomic_load(&context->error) || atomic_load(&context->lost)) {
        result = -5;
        goto cleanup;
    }
    mapped = 1;
    const void *output = wgpuBufferGetConstMappedRange(readback, 0, (size_t)bytes);
    if (!output) { result = -5; goto cleanup; }
    memcpy(values, output, (size_t)bytes);
    result = 0;
cleanup:
    if (mapped) wgpuBufferUnmap(readback);
    if (command) wgpuCommandBufferRelease(command);
    if (pass) wgpuComputePassEncoderRelease(pass);
    if (encoder) wgpuCommandEncoderRelease(encoder);
    if (bind) wgpuBindGroupRelease(bind);
    if (layout) wgpuBindGroupLayoutRelease(layout);
    if (pipeline) wgpuComputePipelineRelease(pipeline);
    if (module) wgpuShaderModuleRelease(module);
    if (readback) { wgpuBufferDestroy(readback); wgpuBufferRelease(readback); }
    if (storage) { wgpuBufferDestroy(storage); wgpuBufferRelease(storage); }
    release_map(map_request);
    return result;
}
