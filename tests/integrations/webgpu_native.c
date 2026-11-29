#include "sovren_webgpu.h"
#include <stdio.h>
#include <stdlib.h>

/* Hardware-only C adapter control. This does not execute a Sovren program. */
static void json_string(const char *text) {
    putchar(34);
    for (const unsigned char *p=(const unsigned char *)text; *p; ++p) {
        if (*p==34 || *p==92) { putchar(92); putchar(*p); }
        else if (*p<32) printf("\\u%04x",(unsigned int)*p);
        else putchar(*p);
    }
    putchar(34);
}
static const char *shader = "@group(0) @binding(0) var<storage, read_write> data: array<u32>; @compute @workgroup_size(64) fn main(@builtin(global_invocation_id) id: vec3<u32>) { if (id.x < arrayLength(&data)) { data[id.x] = data[id.x] * 3u + 7u; } }";
int main(void) {
    SovWgpu *context = sov_wgpu_open(1);
    if (!context) { puts("{\"hardware_execution\":false,\"error\":\"no real D3D12 hardware adapter\"}"); return 2; }
    int kind = sov_wgpu_adapter_kind(context);
    fputs("{\"schema\":1,\"scope\":\"native C adapter physical Windows D3D12 compute; Sovren Windows execution unverified\",\"adapter_name\":",stdout);
    json_string(sov_wgpu_adapter_name(context));
    printf(",\"adapter_kind\":%d,",kind);
    uint32_t values[259];
    for (uint32_t i=0;i<259;++i) values[i]=i;
    int dispatch=sov_wgpu_apply_u32(context,shader,values,259,5), all=dispatch==0;
    for (uint32_t i=0;i<259;++i) if(values[i]!=i*3+7)all=0;
    uint32_t recover[1]={42};
    int invalid=sov_wgpu_apply_u32(context,"this is not WGSL",recover,1,1);
    int untouched=recover[0]==42;
    int recovery=sov_wgpu_apply_u32(context,shader,recover,1,1);
    int refusal=sov_wgpu_apply_u32(context,shader,values,259,0);
    int null_buffer=sov_wgpu_apply_u32(context,shader,NULL,1,1);
    int empty=sov_wgpu_apply_u32(context,shader,NULL,0,0);
    int close=sov_wgpu_close(context);
    int null_context=sov_wgpu_close(NULL);
    int pass=(kind==0||kind==1)&&all&&invalid!=0&&untouched&&recovery==0&&recover[0]==133&&refusal==-2&&null_buffer==-1&&empty==0&&close==0&&null_context==-1;
    printf("\"dispatch_status\":%d,\"all_259_values_match\":%s,\"invalid_shader_status\":%d,\"failed_shader_preserved_input\":%s,\"recovery_status\":%d,\"recovery_value\":%u,\"zero_groups_status\":%d,\"null_buffer_status\":%d,\"empty_status\":%d,\"close_status\":%d,\"null_context_status\":%d,\"hardware_execution\":%s,\"sovren_windows_execution\":false,\"pass_all\":%s}\n",dispatch,all?"true":"false",invalid,untouched?"true":"false",recovery,recover[0],refusal,null_buffer,empty,close,null_context,all?"true":"false",pass?"true":"false");
    return pass?0:1;
}
