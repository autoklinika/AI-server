// Jednorazowa sonda bez modelu. Nagłówki Microsoft ONNX Runtime v1.31.0.
#define _GNU_SOURCE
#include "onnxruntime_c_api.h"
#include <stdio.h>
#include <unistd.h>
#include <dlfcn.h>
#include <limits.h>
#include <sys/stat.h>
_Static_assert(ORT_API_VERSION == 31, "ORT ABI");
#define LAB "/srv/ai-data/lab/amd-inference-v1/runtimes/"
#define EP LAB "hipep-0.5.6/lib/"
#define HIP LAB "core-10.2/lib/"
#define REQUIRE(x) do { if (!(x)) {fprintf(stderr,"STOP %s\n",#x);return 1;} } while(0)
#define CALL(x) do {puts("Etap " #x);int rc=(x);if(rc){fprintf(stderr,"STOP %s rc=%d\n",#x,rc);return 1;}}while(0)
#define ORT(x) do {puts("ORT " #x);OrtStatus *st=a->x;if(st){fprintf(stderr,"ORT %s\n",a->GetErrorMessage(st));a->ReleaseStatus(st);return 1;}}while(0)
#define GET(h,n,...) int (*n)(__VA_ARGS__)=dlsym(h,#n);REQUIRE(n)
static void *load(const char *p){
    void *h=dlopen(p,RTLD_NOW|RTLD_LOCAL);
    if(!h) fprintf(stderr,"%s\n",dlerror());
    return h;
}
static int devices(const OrtApi *a,OrtEnv *e,size_t *count){
    const OrtEpDevice *const *list=NULL;
    size_t n=0;
    *count=0;
    ORT(GetEpDevices(e,&list,&n));
    for(size_t i=0;i<n;i++){
        const OrtHardwareDevice *hw=a->EpDevice_Device(list[i]);
        const char *name=a->EpDevice_EpName(list[i]);
        REQUIRE(hw && name);
        unsigned vendor=a->HardwareDevice_VendorId(hw),type=a->HardwareDevice_Type(hw);
        printf("EP %s typ=%u producent=%x id=%x\n",name,type,vendor,a->HardwareDevice_DeviceId(hw));
        if(type==OrtHardwareDeviceType_GPU && vendor==0x1002 && strcmp(name,"CPUExecutionProvider")) ++*count;
    }
    return 0;
}
static int paths(void){
    FILE *f=fopen("/proc/self/maps","r");
    REQUIRE(f);
    char line[8192],prev[8192]="";
    while(fgets(line,sizeof line,f)){
        char *p=strchr(line,'/');
        if(!p || !strstr(p,".so") || !strcmp(prev,p)) continue;
        strcpy(prev,p);
        printf("Biblioteka %s",p);
        REQUIRE(!strncmp(p,LAB,strlen(LAB)) || !strncmp(p,"/usr/lib/",9));
        if(strstr(p,"/libamd")||strstr(p,"/libhip")||strstr(p,"/libroc")||strstr(p,"/libhsa")||strstr(p,"/libonnx"))
            REQUIRE(!strncmp(p,LAB,strlen(LAB)));
    }
    fclose(f);
    return 0;
}
int main(int argc,char **argv){
    setbuf(stdout,NULL);
    REQUIRE(argc==3 && !strcmp(argv[1],"P1.5") && getuid()!=0 && !isatty(0));
    REQUIRE(getenv("INVOCATION_ID") && getenv("ROCR_VISIBLE_DEVICES"));
    // Zgoda rodzica dopiero po utworzeniu nadzorowanej jednostki.
    REQUIRE(getchar()=='G');
    void *h=load(HIP "libamdhip64.so.7"); REQUIRE(h);
    GET(h,hipInit,unsigned);GET(h,hipRuntimeGetVersion,int*);GET(h,hipGetDeviceCount,int*);
    GET(h,hipSetDevice,int);GET(h,hipDeviceGetPCIBusId,char*,int,int);
    GET(h,hipDeviceGetName,char*,int,int);GET(h,hipMemGetInfo,size_t*,size_t*);
    GET(h,hipFree,void*);
    int n=0,v=0;char pci[64]={0},name[256]={0};size_t avail=0,total=0;
    CALL(hipInit(0));CALL(hipRuntimeGetVersion(&v));CALL(hipGetDeviceCount(&n));
    printf("HIP %d GPU %d\n",v,n);REQUIRE(n==1);
    CALL(hipDeviceGetPCIBusId(pci,sizeof pci,0));REQUIRE(!strcasecmp(pci,argv[2]));
    CALL(hipDeviceGetName(name,sizeof name,0));printf("Radeon %s PCI %s\n",name,pci);
    CALL(hipSetDevice(0)); CALL(hipFree(NULL));CALL(hipMemGetInfo(&avail,&total));
    printf("Pamięć HIP wolna=%zu razem=%zu B\n",avail,total);REQUIRE(avail && avail<=total);
    void *lt=load(EP "libhipblaslt.so.1"),*handle=NULL;REQUIRE(lt);
    GET(lt,hipblasLtCreate,void**);GET(lt,hipblasLtDestroy,void*);
    CALL(hipblasLtCreate(&handle));REQUIRE(handle);CALL(hipblasLtDestroy(handle));
    void *o=load(EP "libonnxruntime.so.1");REQUIRE(o);
    const OrtApiBase *(*base)(void)=dlsym(o,"OrtGetApiBase");REQUIRE(base);
    printf("ORT %s\n",base()->GetVersionString());
    const OrtApi *a=base()->GetApi(31);REQUIRE(a);
    OrtEnv *e=NULL;size_t before,after;
    ORT(CreateEnv(ORT_LOGGING_LEVEL_WARNING,"LAB-P15",&e));
    REQUIRE(!devices(a,e,&before));
    ORT(RegisterExecutionProviderLibrary(e,"LAB-HIP",EP "libamdgpu-ep.so"));
    REQUIRE(!devices(a,e,&after));REQUIRE(after==before+1);
    REQUIRE(!paths());
    ORT(UnregisterExecutionProviderLibrary(e,"LAB-HIP"));
    a->ReleaseEnv(e);
    puts("P15_OK");
    return 0;
}
