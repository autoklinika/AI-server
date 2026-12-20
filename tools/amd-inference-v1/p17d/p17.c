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
    REQUIRE(argc==3 && (!strcmp(argv[1],"profile") || !strcmp(argv[1],"speed")) && getuid()!=0 && !isatty(0));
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
    int profile=!strcmp(argv[1],"profile");
    const char *question=profile?"Oblicz 17 razy 23. Podaj wyłącznie liczbę.":
      "Wypisz kolejno wszystkie liczby całkowite od 1 do 500, rozdzielone przecinkiem i spacją. Bez wstępu ani komentarza.";
    char prompt[4096];
    int len=snprintf(prompt,sizeof prompt,"<|im_start|>system\nReasoning effort is set to off.<|im_end|>\n"
      "<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think></think>",question);
    REQUIRE(len>0 && len<(int)sizeof prompt);
    OGA(OgaCreateConfig(MODEL,&cfg));
    OGA(OgaConfigOverlay(cfg,"{\"search\":{\"max_length\":2048,\"chunk_size\":2048,\"do_sample\":false}}"));
    if(profile){
#define PROF(s) "\"" s "\":{\"session_options\":{\"enable_profiling\":\"ort_" s "\",\"log_id\":\"" s "\",\"log_severity_level\":0}}"
        OGA(OgaConfigOverlay(cfg,"{\"model\":{" PROF("decoder") "," PROF("vision") "," PROF("embedding") "," PROF("engram") "}}"));
    }
    double load_start=stamp();
    OGA(OgaCreateModelFromConfig(cfg,&model));
    printf("LOAD_S %.9f\n",stamp()-load_start);
    REQUIRE(!paths());
    OGA(OgaCreateTokenizer(model,&tok));
    for(int trial=0;trial<(profile?1:4);trial++){
        double begin=stamp();
        OGA(OgaCreateSequences(&seq));
        OGA(OgaTokenizerEncode(tok,prompt,seq));
        size_t input=OgaSequencesGetSequenceCount(seq,0),cap=profile?32:256;
        REQUIRE(input>0 && input+cap<=2048);
        OGA(OgaCreateGeneratorParams(model,&params));
        OGA(OgaGeneratorParamsSetSearchNumber(params,"max_length",2048));
        OGA(OgaGeneratorParamsSetSearchBool(params,"do_sample",false));
        OGA(OgaCreateGenerator(model,params,&gen));
        double start=stamp(),times[256]={0};
        OGA(OgaGenerator_AppendTokenSequences(gen,seq));
        double pre=stamp();
        size_t nout=0;
        for(size_t k=0;k<cap && !OgaGenerator_IsDone(gen);k++){
            OGA(OgaGenerator_GenerateNextToken(gen));
            size_t total=OgaGenerator_GetSequenceCount(gen,0);
            REQUIRE(total>=input+nout && total<=input+nout+1);
            if(total==input+nout)continue;
            const int32_t *ids=OgaGenerator_GetSequenceData(gen,0);
            REQUIRE(ids);
            if(ids[total-1]==248046 || ids[total-1]==248044)break;
            times[nout++]=stamp();
        }
        REQUIRE(nout>0);
        const char *answer=NULL;
        const int32_t *ids=OgaGenerator_GetSequenceData(gen,0);
        REQUIRE(ids);
        OGA(OgaTokenizerDecode(tok,ids+input,nout,&answer));
        REQUIRE(answer && *answer);
        double done=stamp();
        char filename[48]="answer.txt";
        if(!profile)snprintf(filename,sizeof filename,"answer%d.txt",trial);
        FILE *f=fopen(filename,"wx");
        REQUIRE(f && fputs(answer,f)>=0 && !fclose(f));
        printf("MEASURE %d %zu %zu %.9f %.9f %.9f %.9f\n",trial,input,nout,pre-start,
               times[0]-start,times[nout-1]-times[0],done-begin);
        for(size_t i=0;i<nout;i++)printf("TOKEN %zu %.9f\n",i+1,times[i]-start);
        OgaDestroyString(answer);OgaDestroyGenerator(gen);OgaDestroyGeneratorParams(params);
        OgaDestroySequences(seq);
    }
    OgaDestroyTokenizer(tok);OgaDestroyModel(model);OgaDestroyConfig(cfg);
    OgaShutdown();
    puts("P17_OK");
    return 0;
}
