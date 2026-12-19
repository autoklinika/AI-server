// Test kompilowany oddzielnie. Brak wywołań rzeczywistego loadera HIP i ORT.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "onnxruntime_c_api.h"
static int scenario,registered;
static int init(unsigned n){return scenario==1;}
static int version(int *p){*p=71700000;return 0;}
static int count(int *p){*p=scenario==2?2:1;return 0;}
static int pci_id(char *p,int n,int i){strcpy(p,scenario==3?"other":"mock");return 0;}
static int gpu_name(char *p,int n,int i){strcpy(p,"mock");return 0;}
static int set_device(int i){return i;}
static int release(void *p){return 0;}
static int mem(size_t *f,size_t *t){*t=1024;*f=scenario==4?2048:512;return 0;}
static int create(void **h){*h=&registered;return scenario==5;}
static OrtStatus *env(OrtLoggingLevel l,const char *id,OrtEnv **e){*e=(OrtEnv*)&registered;return NULL;}
static void drop(OrtEnv *e){}
static OrtStatus *reg(OrtEnv *e,const char *n,const char *p){registered=1;return scenario==6?(OrtStatus*)&scenario:NULL;}
static OrtStatus *unreg(OrtEnv *e,const char *n){registered=0;return scenario==9?(OrtStatus*)&scenario:NULL;}
static const char *error(const OrtStatus *s){return "symulacja";}
static void free_status(OrtStatus *s){}
static OrtStatus *list(const OrtEnv *e,const OrtEpDevice *const **p,size_t *n){
    static const OrtEpDevice *items[]={(OrtEpDevice*)&registered};
    *p=items; *n=registered && scenario!=7;return NULL;
}
static const OrtHardwareDevice *hw(const OrtEpDevice *d){return (const OrtHardwareDevice*)d;}
static const char *ep_name(const OrtEpDevice *d){return "TEST";}
static OrtHardwareDeviceType kind(const OrtHardwareDevice *d){return scenario==10?OrtHardwareDeviceType_CPU:OrtHardwareDeviceType_GPU;}
static uint32_t vendor(const OrtHardwareDevice *d){return scenario==8?0:0x1002;}
static const OrtApi *api(uint32_t v){
    static OrtApi a={.CreateEnv=env,.ReleaseEnv=drop,.GetErrorMessage=error,.ReleaseStatus=free_status,
      .RegisterExecutionProviderLibrary=reg,.UnregisterExecutionProviderLibrary=unreg,
      .GetEpDevices=list,.EpDevice_Device=hw,.EpDevice_EpName=ep_name,.HardwareDevice_Type=kind,
      .HardwareDevice_VendorId=vendor,.HardwareDevice_DeviceId=vendor};
    return v==31?&a:NULL;
}
static const char *ver(void){return "TEST";}
static const OrtApiBase *api_base(void){static OrtApiBase b={api,ver};return &b;}
static void *fake_sym(void *h,const char *n){
#define SYMBOL(a,b) if(!strcmp(n,#a))return b
    SYMBOL(hipInit,init);SYMBOL(hipRuntimeGetVersion,version);SYMBOL(hipGetDeviceCount,count);
    SYMBOL(hipDeviceGetPCIBusId,pci_id);SYMBOL(hipDeviceGetName,gpu_name);SYMBOL(hipSetDevice,set_device);
    SYMBOL(hipFree,release);SYMBOL(hipMemGetInfo,mem);SYMBOL(hipblasLtCreate,create);
    SYMBOL(hipblasLtDestroy,release);SYMBOL(OrtGetApiBase,api_base);
    return NULL;
}
#define dlopen(p,flag) ((void*)(p))
#define dlsym fake_sym
#define main simulated
#define getchar() 'G'
#define getuid() 1000
#define isatty(fd) 0
#define getenv(k) "mock"
#include "p15.c"
#undef main
int main(void){
    char *args[]={"mock","P1.5","mock",NULL};
    for(scenario=0;scenario<=10;scenario++){
        registered=0;
        int result=simulated(3,args);
        if(result!=(scenario!=0))return 1;
    }
    puts("Symulacje C 11/11");
    return 0;
}
