#define main unused_p15_main
#include "../p15/p15.c"
#undef main
#include "ort_genai_c.h"
#include <time.h>
#define MODEL "/srv/ai-data/lab/amd-inference-v1/models/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32/ddd740721c058a6cb261f39b37251c7f224fc874"
#define OGA(expr) do {OgaResult *err=(expr); if(err){fprintf(stderr,"STOP %s: %s\n",#expr,OgaResultGetError(err)); OgaDestroyResult(err); return 1;}}while(0)
static double stamp(void){
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec+1e-9*t.tv_nsec;
}
int main(int argc,char **argv){
    setbuf(stdout,NULL);
    REQUIRE(argc==3 && !strcmp(argv[1],"P1.7") && getuid()!=0 && !isatty(0));
    REQUIRE(getenv("INVOCATION_ID") && getenv("ROCR_VISIBLE_DEVICES"));
    REQUIRE(getchar()=='G');
    void *h=load(HIP "libamdhip64.so.7"); REQUIRE(h);
    GET(h,hipInit,unsigned);GET(h,hipGetDeviceCount,int*);
    GET(h,hipDeviceGetPCIBusId,char*,int,int);GET(h,hipSetDevice,int);
    char pci[64]={0};int n=0;
    CALL(hipInit(0));CALL(hipGetDeviceCount(&n));REQUIRE(n==1);
    CALL(hipDeviceGetPCIBusId(pci,sizeof pci,0));REQUIRE(!strcasecmp(pci,argv[2]));
    CALL(hipSetDevice(0));printf("PCI %s\n",pci);
    OgaConfig *cfg=NULL;OgaModel *model=NULL;OgaTokenizer *tok=NULL;
    OgaGeneratorParams *params=NULL;OgaGenerator *gen=NULL;OgaSequences *seq=NULL;
    const char prompt[]="<|im_start|>system\nReasoning effort is set to off.<|im_end|>\n"
      "<|im_start|>user\nOblicz 17 razy 23. Podaj wyłącznie liczbę.<|im_end|>\n"
      "<|im_start|>assistant\n<think></think>";
    puts("P17 CONFIG");
    OGA(OgaCreateConfig(MODEL,&cfg));
    OGA(OgaConfigOverlay(cfg,"{\"search\":{\"max_length\":2048,\"chunk_size\":2048,\"do_sample\":false}}"));
    puts("P17 LOAD");
    double start=stamp();
    OGA(OgaCreateModelFromConfig(cfg,&model));
    printf("LOAD_S %.6f\n",stamp()-start);
    REQUIRE(!paths());
    OGA(OgaCreateTokenizer(model,&tok));
    OGA(OgaCreateSequences(&seq));
    OGA(OgaTokenizerEncode(tok,prompt,seq));
    size_t input=OgaSequencesGetSequenceCount(seq,0);
    printf("INPUT %zu\n",input);
    REQUIRE(input>0 && input+32<=2048);
    OGA(OgaCreateGeneratorParams(model,&params));
    OGA(OgaGeneratorParamsSetSearchNumber(params,"max_length",2048));
    OGA(OgaGeneratorParamsSetSearchBool(params,"do_sample",false));
    OGA(OgaCreateGenerator(model,params,&gen));
    OGA(OgaGenerator_SetRuntimeOption(gen,"enable_profiling","p17profile"));
    puts("P17 PREFILL");
    start=stamp();
    OGA(OgaGenerator_AppendTokenSequences(gen,seq));
    double pre=stamp();
    printf("APPEND_S %.6f\n",pre-start);
    for(int k=0;k<32 && !OgaGenerator_IsDone(gen);k++){
        OGA(OgaGenerator_GenerateNextToken(gen));
        printf("TOKEN %d %.6f\n",k+1,stamp()-start);
    }
    OGA(OgaGenerator_SetRuntimeOption(gen,"enable_profiling","0"));
    size_t total=OgaGenerator_GetSequenceCount(gen,0);
    REQUIRE(total>input && total<=input+32);
    const int32_t *ids=OgaGenerator_GetSequenceData(gen,0);
    REQUIRE(ids);
    size_t end=total;
    if(ids[end-1]==248046 || ids[end-1]==248044)--end;
    REQUIRE(end>input);
    const char *answer=NULL;
    OGA(OgaTokenizerDecode(tok,ids+input,end-input,&answer));
    REQUIRE(answer && *answer);
    FILE *f=fopen("answer.txt","wx");
    REQUIRE(f && fputs(answer,f)>=0 && !fclose(f));
    printf("OUTPUT %zu\n",total-input);
    OgaDestroyString(answer);OgaDestroyGenerator(gen);OgaDestroyGeneratorParams(params);
    OgaDestroySequences(seq);OgaDestroyTokenizer(tok);OgaDestroyModel(model);OgaDestroyConfig(cfg);
    OgaShutdown();
    puts("P17_OK");
    return 0;
}
