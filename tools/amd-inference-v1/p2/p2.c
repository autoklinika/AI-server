#define main unused_p15_main
#include "../p15/p15.c"
#undef main
#include "../p17d/ort_genai_c.h"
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
    REQUIRE(argc==3 && (!strcmp(argv[1],"2048") || !strcmp(argv[1],"16384") || !strcmp(argv[1],"32768") || !strcmp(argv[1],"65536")) && getuid()!=0 && !isatty(0));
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
    size_t ctx=strtoul(argv[1],NULL,10);
    char path[512],overlay[256];
    snprintf(path,sizeof path,"/srv/ai-data/lab/amd-inference-v1/benchmarks/p2/input-%zu.txt",ctx);
    FILE *source=fopen(path,"rb");REQUIRE(source);
    static char prompt[1048576];
    size_t bytes=fread(prompt,1,sizeof(prompt)-1,source);
    REQUIRE(bytes>0 && feof(source) && !ferror(source) && !fclose(source));
    REQUIRE(strlen(prompt)==bytes);
    snprintf(overlay,sizeof overlay,"{\"search\":{\"max_length\":%zu,\"chunk_size\":2048,\"do_sample\":false}}",ctx);
    OGA(OgaCreateConfig(MODEL,&cfg));
    OGA(OgaConfigOverlay(cfg,overlay));
    printf("CONTEXT %zu\n",ctx);
    double load_start=stamp();
    OGA(OgaCreateModelFromConfig(cfg,&model));
    printf("LOAD_S %.9f\n",stamp()-load_start);
    REQUIRE(!paths());
    OGA(OgaCreateTokenizer(model,&tok));
    for(int trial=0;trial<4;trial++){
        double begin=stamp();
        OGA(OgaCreateSequences(&seq));
        OGA(OgaTokenizerEncode(tok,prompt,seq));
        size_t input=OgaSequencesGetSequenceCount(seq,0),cap=256;
        REQUIRE(input>0 && input+cap==ctx);
        OGA(OgaCreateGeneratorParams(model,&params));
        OGA(OgaGeneratorParamsSetSearchNumber(params,"max_length",(double)ctx));
        OGA(OgaGeneratorParamsSetSearchBool(params,"do_sample",false));
        OGA(OgaCreateGenerator(model,params,&gen));
        printf("PREFILL %d %zu\n",trial,input);
        double start=stamp(),times[256]={0};
        OGA(OgaGenerator_AppendTokenSequences(gen,seq));
        double pre=stamp();
        REQUIRE(OgaGenerator_GetSequenceCount(gen,0)==input);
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
        REQUIRE(!memcmp(ids,OgaSequencesGetSequenceData(seq,0),input*sizeof(int32_t)));
        char filename[48]="answer.txt";
        snprintf(filename,sizeof filename,"answer%d.txt",trial);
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
    puts("P2_OK");
    return 0;
}
