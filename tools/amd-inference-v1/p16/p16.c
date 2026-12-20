// P1.6 korzysta ze sprawdzonych funkcji ładowania i kontroli bibliotek P1.5.
#define main unused_p15_main
#include "../p15/p15.c"
#undef main
#include "graph.h"
#include <stdint.h>
#define N 256
#define LEN (N*N)
_Static_assert(sizeof(_Float16)==2,"FP16");
static _Float16 x[LEN],w[LEN],y[LEN];
static int ref[LEN];
static uint32_t seed=1234567;
static int sample(void){
    seed=1664525u*seed+1013904223u;
    return (int)((seed>>16)%3)-1;
}
static int execute(const OrtApi *a,OrtEnv *e){
    OrtSessionOptions *opt=NULL;
    ORT(CreateSessionOptions(&opt));
    ORT(SetIntraOpNumThreads(opt,1));
    ORT(SetInterOpNumThreads(opt,1));
    ORT(SetSessionGraphOptimizationLevel(opt,ORT_DISABLE_ALL));
    ORT(AddSessionConfigEntry(opt,"session.record_ep_graph_assignment_info","1"));
    ORT(EnableProfiling(opt,"profile"));
#ifndef CPU_TEST
    const OrtEpDevice *const *list=NULL,*chosen=NULL;
    size_t count=0;
    ORT(GetEpDevices(e,&list,&count));
    for(size_t i=0;i<count;i++){
        const OrtHardwareDevice *hw=a->EpDevice_Device(list[i]);
        if(hw && !strcmp(a->EpDevice_EpName(list[i]),"LAB-HIP") &&
           a->HardwareDevice_Type(hw)==OrtHardwareDeviceType_GPU &&
           a->HardwareDevice_VendorId(hw)==0x1002 && a->HardwareDevice_DeviceId(hw)==0x150e){
            REQUIRE(!chosen);chosen=list[i];
        }
    }
    REQUIRE(chosen);
    ORT(AddSessionConfigEntry(opt,"session.disable_cpu_ep_fallback","1"));
    ORT(SessionOptionsAppendExecutionProvider_V2(opt,e,&chosen,1,NULL,NULL,0));
#endif
    OrtSession *session=NULL;
    ORT(CreateSessionFromArray(e,model,sizeof(model),opt,&session));
    const OrtEpAssignedSubgraph *const *groups=NULL;
    size_t ng=0;unsigned assigned=0;
    ORT(Session_GetEpGraphAssignmentInfo(session,&groups,&ng));
    for(size_t i=0;i<ng;i++){
        const char *ep=NULL;
        const OrtEpAssignedNode *const *nodes=NULL;
        size_t nn=0;
        ORT(EpAssignedSubgraph_GetEpName(groups[i],&ep));
        ORT(EpAssignedSubgraph_GetNodes(groups[i],&nodes,&nn));
        for(size_t j=0;j<nn;j++){
            const char *op=NULL,*name=NULL;
            ORT(EpAssignedNode_GetName(nodes[j],&name));
            ORT(EpAssignedNode_GetOperatorType(nodes[j],&op));
            REQUIRE(ep && op && name);
            printf("ASSIGN %s %s %s\n",ep,op,name);
#ifndef CPU_TEST
            REQUIRE(!strcmp(ep,"LAB-HIP") && !strcmp(op,"MatMul") && !strcmp(name,"LAB_MM"));
#endif
            if(!strcmp(op,"MatMul"))assigned++;
        }
    }
    REQUIRE(assigned==1);
    OrtMemoryInfo *mem=NULL;
    ORT(CreateCpuMemoryInfo(OrtArenaAllocator,OrtMemTypeDefault,&mem));
    int64_t dims[]={N,N};
    OrtValue *v[3]={NULL};
    void *buf[]={x,w,y};
    for(int i=0;i<3;i++){
        ORT(CreateTensorWithDataAsOrtValue(mem,buf[i],sizeof(x),dims,2,ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16,&v[i]));
    }
    const char *inputs[]={"A","B"},*outputs[]={"Y"};
    const OrtValue *in[]={v[0],v[1]};
    for(int r=0;r<3;r++){
        for(int i=0;i<LEN;i++){x[i]=sample();w[i]=sample();y[i]=999;ref[i]=0;}
        for(int i=0;i<N;i++)for(int k=0;k<N;k++)for(int j=0;j<N;j++)
            ref[i*N+j]+=(int)x[i*N+k]*(int)w[k*N+j];
        ORT(Run(session,NULL,inputs,in,2,outputs,1,&v[2]));
        int bad=0;
        for(int i=0;i<LEN;i++)if((float)y[i]!=(float)ref[i])bad++;
        printf("CHECK %d %d %d\n",r+1,LEN,bad);
        REQUIRE(!bad);
    }
    OrtAllocator *alloc=NULL;char *file=NULL;
    ORT(GetAllocatorWithDefaultOptions(&alloc));
    ORT(SessionEndProfiling(session,alloc,&file));
    REQUIRE(file);printf("PROFILE %s\n",file);
    ORT(AllocatorFree(alloc,file));
    for(int i=0;i<3;i++)a->ReleaseValue(v[i]);
    a->ReleaseMemoryInfo(mem);a->ReleaseSession(session);a->ReleaseSessionOptions(opt);
    return 0;
}
int main(int argc,char **argv){
    setbuf(stdout,NULL);
    REQUIRE(getuid()!=0);
#ifdef CPU_TEST
    REQUIRE(argc==2 && !strcmp(argv[1],"CPU_TEST"));
#else
    REQUIRE(argc==3 && !strcmp(argv[1],"P1.6") && !isatty(0));
    REQUIRE(getenv("INVOCATION_ID") && getenv("ROCR_VISIBLE_DEVICES"));
    REQUIRE(getchar()=='G');
    void *h=load(HIP "libamdhip64.so.7"); REQUIRE(h);
    GET(h,hipInit,unsigned);GET(h,hipGetDeviceCount,int*);
    GET(h,hipDeviceGetPCIBusId,char*,int,int);GET(h,hipSetDevice,int);
    char pci[64]={0};int n=0;
    CALL(hipInit(0));CALL(hipGetDeviceCount(&n));REQUIRE(n==1);
    CALL(hipDeviceGetPCIBusId(pci,sizeof pci,0));REQUIRE(!strcasecmp(pci,argv[2]));
    CALL(hipSetDevice(0));printf("PCI %s\n",pci);
#endif
    void *o=load(EP "libonnxruntime.so.1");REQUIRE(o);
    const OrtApiBase *(*base)(void)=dlsym(o,"OrtGetApiBase");REQUIRE(base);
    REQUIRE(!strcmp(base()->GetVersionString(),"1.31.0"));
    const OrtApi *a=base()->GetApi(31);REQUIRE(a);
    OrtEnv *e=NULL;
    ORT(CreateEnv(ORT_LOGGING_LEVEL_WARNING,"LAB-P16",&e));
#ifndef CPU_TEST
    ORT(RegisterExecutionProviderLibrary(e,"LAB-HIP",EP "libamdgpu-ep.so"));
#endif
    REQUIRE(!execute(a,e));REQUIRE(!paths());
#ifndef CPU_TEST
    ORT(UnregisterExecutionProviderLibrary(e,"LAB-HIP"));
#endif
    a->ReleaseEnv(e);
#ifdef CPU_TEST
    puts("CPU_TEST_OK");
#else
    puts("P16_OK");
#endif
    return 0;
}
