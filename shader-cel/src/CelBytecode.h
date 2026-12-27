#include <windows.h>
#include <d3d9.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>

static unsigned typeOf(DWORD operand)
{
    return ((operand >> 28) & 7) | ((operand >> 8) & 24);
}

static DWORD withReg(DWORD op,unsigned type,unsigned reg)
{
    return (op & ~0x70001fffu) | ((type & 7) << 28) | ((type & 24) << 8) | reg;
}

static unsigned lengthOf(DWORD op)
{
    return (op & 0xffff)==0xfffe ? (op>>16)&0x7fff : (op>>24)&15;
}

static BOOL isReg(DWORD op,unsigned type,unsigned reg)
{
    return (op >> 31) && typeOf(op)==type && (op&0x7ff)==reg;
}

// Accept the FO3 ps_2_x and standard ps_2_0 versions with one final color
// output and a direct surface UV read from sampler 0.
static size_t makeCel(const DWORD *original, size_t originalCount,
                      const DWORD *suffix,size_t suffixCount,DWORD *out,size_t cap,unsigned *surfaceSampler,BOOL legacy)
{
    if (originalCount<4 || originalCount+suffixCount+2>cap ||
        (original[0]!=0xffff0200 && original[0]!=0xffff0201) || suffix[0]!=0xffff0200 ||
        original[originalCount-1]!=0xffff || suffix[suffixCount-1]!=0xffff)
        return 0;
    unsigned uv=8,maxTemp=0,maxConst=0;
    uint32_t usedConstants=0, usedSamplers=0;
    size_t final=0,prefixEnd=0;
    for (size_t i=1;i<originalCount-1;) {
        DWORD token=original[i];
        unsigned op=token&0xffff,len=lengthOf(token);
        if (!len || i+len>=originalCount) return 0;
        if (op==0xfffe) { i+=len+1; continue; }
        if (op==66 && len==3 && isReg(original[i+3],10,0) && typeOf(original[i+2])==3)
            uv=original[i+2]&0x7ff;
        for(unsigned j=1;j<=len;++j) {
            if ((op==31 && j==1) || (op==81 && j>1)) continue;
            DWORD operand=original[i+j];
            if (!(operand >> 31)) continue;
            unsigned type=typeOf(operand),reg=operand&0x7ff;
            if (type==0 && reg>maxTemp) maxTemp=reg;
            if (type==2 && reg>maxConst) maxConst=reg;
            if (type==2 && reg<32) {
                if (operand & 0x2000) return 0;
                usedConstants|=1u<<reg;
            }
            if (type==10 && reg<16) usedSamplers|=1u<<reg;
            if (type==8) {
                if (j!=1 || reg || final || i+len+1!=originalCount-1 ||
                    (operand & 0x000f0000u)!=0x000f0000u)
                    return 0;
                final=i+1;
            }
        }
        if(op==31 || op==81) prefixEnd=i+len+1;
        i+=len+1;
    }
    if(!final || !prefixEnd || uv>=8) return 0;
    const unsigned tempLimit=original[0]==0xffff0201?32u:12u;
    const unsigned lit=legacy?maxTemp+1:tempLimit-1;
    if(lit>=tempLimit || (legacy && (usedSamplers & (1u<<15)))) return 0;
    unsigned sampler=15;
    while (sampler>0 && (usedSamplers & (1u<<sampler))) --sampler;
    if (!sampler) return 0;
    unsigned constants[32];
    for(unsigned i=0;i<32;++i) constants[i]=32;
    size_t count=0;
    for(size_t i=0;i<prefixEnd;++i) out[count++]=original[i];
    for(size_t i=1;i<suffixCount-1;) {
        unsigned op=suffix[i]&0xffff,len=lengthOf(suffix[i]);
        if(!len || i+len>=suffixCount) return 0;
        if(op==81) {
            unsigned constant=suffix[i+1]&0x7ff,reg=0;
            if(constant>=32) return 0;
            while(reg<32 && (usedConstants & (1u<<reg))) ++reg;
            if(legacy) reg=maxConst+1+constant;
            if(reg>=32) return 0;
            usedConstants|=1u<<reg;
            constants[constant]=reg;
            out[count++]=suffix[i];
            out[count++]=withReg(suffix[i+1],2,reg);
            memcpy(out+count,suffix+i+2,16);
            count+=4;
        } else if(op==31 && len==2 && isReg(suffix[i+2],10,15)) {
            out[count++]=suffix[i];
            out[count++]=suffix[i+1];
            out[count++]=withReg(suffix[i+2],10,sampler);
        }
        i+=len+1;
    }
    for(size_t i=prefixEnd;i<originalCount-1;++i)
        out[count++]=i==final?withReg(original[i],0,lit):original[i];
    for(size_t i=1;i<suffixCount-1;) {
        unsigned op=suffix[i]&0xffff,len=lengthOf(suffix[i]);
        if(op!=0xfffe && op!=31 && op!=81) {
            out[count++]=suffix[i];
            for(unsigned j=1;j<=len;++j) {
                DWORD operand=suffix[i+j];
                unsigned reg=operand&0x7ff;
                switch(typeOf(operand)) {
                    case 0: if(legacy) reg+=lit+1; else if(reg>=lit) return 0; if(reg>=tempLimit) return 0; operand=withReg(operand,0,reg); break;
                    case 1: if(reg) return 0; operand=withReg(operand,0,lit); break;
                    case 2: if(reg>=32 || constants[reg]>=32) return 0; operand=withReg(operand,2,constants[reg]); break;
                    case 3: if(reg) return 0; operand=withReg(operand,3,uv); break;
                    case 10: if(reg==15) operand=withReg(operand,10,sampler); break;
                }
                out[count++]=operand;
            }
        }
        i+=len+1;
    }
    *surfaceSampler=sampler;
    out[count++]=0xffff;
    return count;
}
static unsigned addClipOutput(DWORD *code, unsigned count, unsigned output)
{
    if (count < 4 || code[0] != 0xfffe0200 || code[count - 1] != 0xffff)
        return 0;
    unsigned used = 0, positionMask = 0;
    for (unsigned i = 1; i < count - 1;) {
        unsigned op = code[i] & 0xffff, length = lengthOf(code[i]);
        if (i + length >= count || (op >= 25 && op <= 30) || (op >= 38 && op <= 45))
            return 0;
        if (op != 0xfffe && op != 81 && op != 48 && op != 47) {
            for (unsigned j = op == 31 ? 2 : 1; j <= length; ++j) {
                DWORD operand = code[i + j];
                if (!(operand >> 31))
                    continue;
                if (typeOf(operand) == 0 && (operand & 0x7ff) < 12)
                    used |= 1u << (operand & 0x7ff);
                if (j == 1 && isReg(operand, 4, 0))
                    positionMask |= (operand >> 16) & 15;
            }
        }
        i += length + 1;
    }
    if (positionMask != 15 || used == 0xfff)
        return 0;
    unsigned temporary = 0;
    while (used & (1u << temporary))
        ++temporary;
    for (unsigned i = 1; i < count - 1;) {
        unsigned op = code[i] & 0xffff, length = lengthOf(code[i]);
        if (op != 0xfffe && op != 81 && op != 48 && op != 47 && length &&
            isReg(code[i + 1], 4, 0))
            code[i + 1] = withReg(code[i + 1], 0, temporary);
        i += length + 1;
    }
    DWORD tempSource = 0x80e40000u | temporary;
    unsigned at = count - 1;
    code[at++] = 0x02000001;
    code[at++] = withReg(0x800f0000u, 4, 0);
    code[at++] = tempSource;
    code[at++] = 0x02000001;
    code[at++] = withReg(0x800f0000u, 6, output);
    code[at++] = tempSource;
    code[at++] = 0xffff;
    return at;
}
