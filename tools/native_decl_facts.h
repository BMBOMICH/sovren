/* Invocation-owned declaration facts. No persisted state or translated input.
 * Strings retain their source owner; interior spans are bounded by explicit
 * lengths. The legacy type consumer receives NUL-terminated effective spans.
 */
#ifndef SOV_DECL_FACTS_H
#define SOV_DECL_FACTS_H
#define DF_MAGIC UINT64_C(0x534f564446303031)
typedef struct { U raw, line, length, indent, colon, type_line, type_length, type_colon; } DFRow;
typedef struct { U magic, names, params, bodies, rows, returns; } DFHeader;
static int df_ws(unsigned c) { return c==32 || c==9 || c==10 || c==13; }
static int df_equal(const unsigned char *a,U an,const unsigned char *b,U bn) {
    if(an!=bn)return 0;
    for(U i=0;i<an;i++)if(a[i]!=b[i])return 0;
    return 1;
}
static U df_strlen(U s) { U n=0;if(s<4096)return 0;while(*(unsigned char*)(s+n))n++;return n; }
static int df_return(DFRow *r) {
    const unsigned char *p=(const unsigned char*)r->line;
    return r->length>=6 && p[0]=='r' && p[1]=='e' && p[2]=='t' &&
        p[3]=='u' && p[4]=='r' && p[5]=='n' && (r->length==6 || p[6]<33);
}
static int df_atom(const unsigned char *p,U n) {
    if(!n)return 0;
    for(U i=0;i<n;i++){
        unsigned c=p[i];
        if((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='.')continue;
        return 0;
    }
    return 1;
}
static int df_assign(DFRow *r,const unsigned char *name,U nn) {
    const unsigned char *p=(const unsigned char*)r->line;
    U n=r->length,co=r->colon;
    if((long long)co>0){
        U a=0,b=co;
        while(a<b && df_ws(p[a]))a++;
        while(b>a && df_ws(p[b-1]))b--;
        if(b-a==nn){
            U i=0;
            while(i<nn && (p[a+i]==' '?'_':p[a+i])==name[i])i++;
            if(i==nn)return 1;
        }
    }
    if(n>=nn && df_equal(p,nn,name,nn)){
        if(n>nn && p[nn]=='=')return 1;
        if(n>nn+1 && p[nn]==' ' && p[nn+1]=='=')return 1;
    }
    return 0;
}
/* rp_scan's exact decision order, with source spans in place of scut/repl.
 * A missing row (e.g. a future parser-generated law statement) declines to
 * the maintained reference instead of guessing at identity-return facts. */
static long long df_ret_scan(U rows,U body,U parameters) {
    U pc=*(U*)(parameters+8),bc=*(U*)(body+8);
    if(!pc)return -1;
    if(!rows || *(U*)(rows+8)!=bc)return -2;
    const unsigned char *atom=0;U atom_n=0,first=0,base=(U)-1,last=(U)-1;
    for(U i=0;i<bc;i++){
        DFRow *r=(DFRow*)*(U*)(rows+16+i*8);
        if(r->raw!=*(U*)(body+16+i*8))return -2;
        if(r->length && *(unsigned char*)r->line!='#'){
            if(base==(U)-1)base=r->indent;
            last=i;
            if(df_return(r)){
                if(r->length<8)return -1;
                const unsigned char *p=(const unsigned char*)r->line;
                U a=7,b=r->length;
                while(a<b&&df_ws(p[a]))a++;
                while(b>a&&df_ws(p[b-1]))b--;
                if(!df_atom(p+a,b-a))return -1;
                if(!atom){atom=p+a;atom_n=b-a;first=i;}
                if(!df_equal(atom,atom_n,p+a,b-a))return -1;
            }
        }
    }
    if(!atom || last==(U)-1)return -1;
    DFRow *tail=(DFRow*)*(U*)(rows+16+last*8);
    if(tail->indent!=base || !df_return(tail))return -1;
    long long pk=-1;
    for(U i=0;i<pc;i++){
        U name=*(U*)(parameters+16+i*8);
        if(df_equal(atom,atom_n,(const unsigned char*)name,df_strlen(name)))pk=(long long)i;
    }
    if(pk<0){
        U count=0,def=0;
        for(U i=0;i<bc;i++){
            DFRow *r=(DFRow*)*(U*)(rows+16+i*8);
            if(r->length && df_assign(r,atom,atom_n)){count++;def=i;}
        }
        if(count!=1 || def>=first)return -1;
        DFRow *r=(DFRow*)*(U*)(rows+16+def*8);
        if(r->indent!=base || (long long)r->colon<1)return -1;
        const unsigned char *p=(const unsigned char*)r->line;
        U a=r->colon+1,b=r->length;
        while(a<b&&df_ws(p[a]))a++;
        while(b>a&&df_ws(p[b-1]))b--;
        for(U i=0;i<pc;i++){
            U name=*(U*)(parameters+16+i*8);
            if(df_equal(p+a,b-a,(const unsigned char*)name,df_strlen(name)))pk=(long long)i;
        }
        if(pk<0)return -1;
    }
    U name=*(U*)(parameters+16+(U)pk*8),nn=df_strlen(name);
    for(U i=0;i<bc;i++)if(df_assign((DFRow*)*(U*)(rows+16+i*8),(const unsigned char*)name,nn))return -1;
    return pk;
}
#endif
