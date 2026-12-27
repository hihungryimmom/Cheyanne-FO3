#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <d3d9.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include "CelBytecode.h"
#include "MinHook.h"

typedef struct {
    uint32_t version, runtime, editor, isEditor;
} Fose;
typedef struct {
    uint32_t infoVersion;
    const char *name;
    uint32_t version;
} PluginInfo;
#define FO3_1730 0x01070030u
#define EXPORT __declspec(dllexport)
#define CHECK(call) SUCCEEDED(call)

static const WCHAR shaderPath[] = L"Data\\FOSE\\Plugins\\M200RmoCel.pso";
static const unsigned char marker[16] = {
    0xA9,0xD2,0xE1,0x52,0x3C,0xAF,0x01,0x87,
    0x64,0x71,0x16,0x3B,0xF2,0xA2,0xC9,0xED
};
static const GUID textureTag = {0x3ec1ef6f,0x1cca,0x45e4,{0x91,0x93,0x70,0x41,0x31,0xf1,0xbf,0x57}};
static IDirect3D9 *(WINAPI *realDirect3DCreate9)(UINT);
static HRESULT (WINAPI *realCreateDevice)(IDirect3D9 *,UINT,D3DDEVTYPE,HWND,DWORD,D3DPRESENT_PARAMETERS *,IDirect3DDevice9 **);
static HRESULT (WINAPI *realDraw)(IDirect3DDevice9 *,D3DPRIMITIVETYPE,INT,UINT,UINT,UINT,UINT);
static IDirect3DDevice9 *owner;
static DWORD suffix[1024];
static size_t suffixCount;
#define MATERIALS 12
#define RMO_MAPS 10
static IDirect3DTexture9 *rmo[RMO_MAPS];
static const unsigned char rmoMap[MATERIALS]={1,2,3,4,5,6,7,8,9,10,1,1};
static const char *surfaceName[MATERIALS]={
    "cloth 1", "cloth 2", "cloth 3", "cloth 4", "cloth 5", "battery",
    "body", "hair", "eyes", "face and neck", "gloves", "first-person gloves"
};
static UINT seen, rejected;
static struct {
    IDirect3DPixelShader9 *native,*cel;
    unsigned sampler;
} cache[128];
static unsigned cached;

static void logLine(const char *line)
{
    HANDLE file=CreateFileW(L"M200CelShader.log",FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE,
                            NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if (file!=INVALID_HANDLE_VALUE) {
        DWORD written;
        WriteFile(file,line,(DWORD)strlen(line),&written,NULL);
        CloseHandle(file);
    }
}

static unsigned materialId(IDirect3DBaseTexture9 *texture)
{
    if (!texture || IDirect3DBaseTexture9_GetType(texture)!=D3DRTYPE_TEXTURE)
        return FALSE;
    DWORD value, size=sizeof(value);
    if (CHECK(IDirect3DBaseTexture9_GetPrivateData(texture,&textureTag,&value,&size)) && size==sizeof(value))
        return value;
    IDirect3DTexture9 *color=(IDirect3DTexture9 *)texture;
    D3DSURFACE_DESC desc;
    D3DLOCKED_RECT lock;
    value=0;
    if (CHECK(IDirect3DTexture9_GetLevelDesc(color,0,&desc)) &&
        desc.Width>=256 && desc.Height>=256 && desc.Format==D3DFMT_DXT5) {
        if (!CHECK(IDirect3DTexture9_LockRect(color,0,&lock,NULL,D3DLOCK_READONLY)))
            return FALSE;
        for (unsigned y=0; y<16 && !value; ++y) {
            unsigned row=y<8?y:desc.Height/4-16+y;
            const unsigned char *start=(const unsigned char *)lock.pBits+row*lock.Pitch;
            for (unsigned x=0; x<32; ++x) {
                unsigned column=x<16?x:desc.Width/4-32+x;
                const unsigned char *tag=start+column*16;
                if (!memcmp(tag,marker,sizeof(marker)-1) && tag[15]>=1 && tag[15]<=MATERIALS) {
                    value=tag[15];
                    break;
                }
            }
        }
        IDirect3DTexture9_UnlockRect(color,0);
    }
    IDirect3DBaseTexture9_SetPrivateData(texture,&textureTag,&value,sizeof(value),0);
    return value;
}

typedef HRESULT (WINAPI *LoadDds)(IDirect3DDevice9 *,LPCWSTR,UINT,UINT,UINT,DWORD,D3DFORMAT,
                                   D3DPOOL,DWORD,DWORD,D3DCOLOR,void *,PALETTEENTRY *,IDirect3DTexture9 **);

#include "Independent.h"

static void prepare(IDirect3DDevice9 *device)
{
    owner=device;
    DWORD length=0;
    HANDLE file=CreateFileW(shaderPath,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if (file==INVALID_HANDLE_VALUE)
        return;
    const DWORD size=GetFileSize(file,NULL);
    BOOL read=size>8 && size<=sizeof(suffix) && !(size&3) && ReadFile(file,suffix,size,&length,NULL);
    CloseHandle(file);
    if (!read || length!=size || suffix[0]!=0xffff0200 || suffix[length/4-1]!=0xffff)
        return;
    suffixCount=length/4;

    HMODULE d3dx=GetModuleHandleW(L"d3dx9_38.dll");
    if (!d3dx)
        d3dx=LoadLibraryW(L"d3dx9_38.dll");
    LoadDds load=(LoadDds)(d3dx?GetProcAddress(d3dx,"D3DXCreateTextureFromFileExW"):NULL);
    if(!load) return;
    prepareIndependent(load);
    for(unsigned i=0;i<RMO_MAPS;++i) {
        if (independentLength && i != 6 && i != 8 && i != 9)
            continue;
        wchar_t name[96];
        swprintf(name,96,L"Data\\textures\\M200\\Cel\\RMO%u.dds",i+1);
        load(device,name,(UINT)-1,(UINT)-1,1,0,D3DFMT_A8R8G8B8,D3DPOOL_MANAGED,
             1,1,0,NULL,NULL,&rmo[i]);
    }
    logLine("Loaded FO3 cel shader and M200 surface inputs.\r\n");
}

static IDirect3DPixelShader9 *replacement(IDirect3DDevice9 *device, IDirect3DPixelShader9 *original, unsigned *sampler)
{
    for(unsigned i=0;i<cached;++i)
        if(cache[i].native==original) {
            *sampler=cache[i].sampler;
            return cache[i].cel;
        }
    if(cached>=sizeof(cache)/sizeof(cache[0])) return NULL;
    DWORD source[4096], output[5120];
    UINT bytes=0;
    IDirect3DPixelShader9 *pixel=NULL;
    if(CHECK(IDirect3DPixelShader9_GetFunction(original,NULL,&bytes)) && bytes<=sizeof(source) &&
       CHECK(IDirect3DPixelShader9_GetFunction(original,source,&bytes)) &&
       makeCel(source,bytes/4,suffix,suffixCount,output,sizeof(output)/sizeof(output[0]),sampler,FALSE)) {
        IDirect3DDevice9_CreatePixelShader(device,output,&pixel);
    }
    cache[cached].sampler=*sampler;
    cache[cached].native=original;
    cache[cached++].cel=pixel;
    IDirect3DPixelShader9_AddRef(original);
    return pixel;
}

static HRESULT WINAPI draw(IDirect3DDevice9 *device,D3DPRIMITIVETYPE type,INT base,UINT min,
                           UINT vertices,UINT first,UINT triangles)
{
    if (!owner)
        prepare(device);
    if(device!=owner || !suffixCount)
        return realDraw(device,type,base,min,vertices,first,triangles);
    IDirect3DBaseTexture9 *color=NULL,*saved=NULL;
    IDirect3DPixelShader9 *native=NULL,*cel=NULL;
    DWORD writeMask=0;
    unsigned material=0,sampler=15;
    if(CHECK(IDirect3DDevice9_GetTexture(device,0,&color))) {
        material=materialId(color);
        if(color) IDirect3DBaseTexture9_Release(color);
    }
    IDirect3DTexture9 *surface=material?rmo[rmoMap[material-1]-1]:NULL;
    if(material && (surface || independentLength) &&
       CHECK(IDirect3DDevice9_GetRenderState(device,D3DRS_COLORWRITEENABLE,&writeMask)) && (writeMask&7) &&
       CHECK(IDirect3DDevice9_GetPixelShader(device,&native)) && native) {
        HRESULT independentResult;
        if (drawIndependent(device, material, native, type, base, min, vertices, first, triangles,
                            &independentResult)) {
            IDirect3DPixelShader9_Release(native);
            return independentResult;
        }
        if (surface) {
            cel=replacement(device,native,&sampler);
            if (!cel && !(rejected & (1u << material))) {
                char line[128];
                snprintf(line,sizeof(line),"M200 %s: native pixel variant could not be augmented.\r\n",
                         surfaceName[material-1]);
                logLine(line);
                rejected |= 1u << material;
            }
        }
    }
    static const D3DSAMPLERSTATETYPE states[]={
        D3DSAMP_SRGBTEXTURE,D3DSAMP_ADDRESSU,D3DSAMP_ADDRESSV,D3DSAMP_MINFILTER,D3DSAMP_MAGFILTER
    };
    DWORD oldState[5],newState[5]={0};
    BOOL changed=FALSE,active=FALSE;
    if(cel && CHECK(IDirect3DDevice9_GetTexture(device,sampler,&saved))) {
        BOOL ready=TRUE;
        for(unsigned i=0;i<5;++i) {
            ready &= CHECK(IDirect3DDevice9_GetSamplerState(device,sampler,states[i],&oldState[i]));
            if(i) ready &= CHECK(IDirect3DDevice9_GetSamplerState(device,0,states[i],&newState[i]));
        }
        if(ready && CHECK(IDirect3DDevice9_SetPixelShader(device,cel))) {
            changed=TRUE;
            if(CHECK(IDirect3DDevice9_SetTexture(device,sampler,(IDirect3DBaseTexture9 *)surface))) {
                for(unsigned i=0;i<5;++i) IDirect3DDevice9_SetSamplerState(device,sampler,states[i],newState[i]);
                active=TRUE;
            } else IDirect3DDevice9_SetPixelShader(device,native);
        }
    }
    HRESULT result=realDraw(device,type,base,min,vertices,first,triangles);
    if(active && CHECK(result) && !(seen & (1u << material))) {
        char line[80];
        snprintf(line,sizeof(line),"M200 %s drawn with FO3 cel lighting.\r\n",surfaceName[material-1]);
        logLine(line);
        seen |= 1u << material;
    }
    if(changed) {
        IDirect3DDevice9_SetTexture(device,sampler,saved);
        for(unsigned i=0;i<5;++i) IDirect3DDevice9_SetSamplerState(device,sampler,states[i],oldState[i]);
        IDirect3DDevice9_SetPixelShader(device,native);
    }
    if(saved) IDirect3DBaseTexture9_Release(saved);
    if(native) IDirect3DPixelShader9_Release(native);
    return result;
}

static HRESULT WINAPI createDevice(IDirect3D9 *d3d,UINT adapter,D3DDEVTYPE type,HWND window,
                                    DWORD flags,D3DPRESENT_PARAMETERS *params,IDirect3DDevice9 **device)
{
    HRESULT status=realCreateDevice(d3d,adapter,type,window,flags,params,device);
    if (CHECK(status) && !realDraw) {
        void *target=(void *)(*device)->lpVtbl->DrawIndexedPrimitive;
        if (MH_CreateHook(target,(void *)draw,(void **)&realDraw)==MH_OK && MH_EnableHook(target)==MH_OK)
            logLine("Intercepting indexed draws on FO3 Direct3D 9 device.\r\n");
    }
    return status;
}

static IDirect3D9 *WINAPI createD3D(UINT sdk)
{
    IDirect3D9 *d3d=realDirect3DCreate9(sdk);
    if (d3d && !realCreateDevice) {
        void *target=(void *)d3d->lpVtbl->CreateDevice;
        if (MH_CreateHook(target,(void *)createDevice,(void **)&realCreateDevice)==MH_OK)
            MH_EnableHook(target);
    }
    return d3d;
}

EXPORT BOOL __cdecl FOSEPlugin_Query(const Fose *fose,PluginInfo *info)
{
    info->infoVersion=1;
    info->name="M200 FO3 cel shader";
    info->version=1;
    return !fose->isEditor && fose->runtime==FO3_1730;
}

EXPORT BOOL __cdecl FOSEPlugin_Load(const Fose *fose)
{
    if (fose->isEditor || fose->runtime!=FO3_1730)
        return FALSE;
    HMODULE d3d=GetModuleHandleW(L"d3d9.dll");
    if (!d3d)
        d3d=LoadLibraryW(L"d3d9.dll");
    void *target=d3d?(void *)GetProcAddress(d3d,"Direct3DCreate9"):NULL;
    if (!target || MH_Initialize()!=MH_OK)
        return FALSE;
    if (MH_CreateHook(target,(void *)createD3D,(void **)&realDirect3DCreate9)!=MH_OK ||
        MH_EnableHook(target)!=MH_OK)
        return FALSE;
    logLine("M200 cel shader hooked Direct3DCreate9.\r\n");
    return TRUE;
}
