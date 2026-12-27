#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <d3d9.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#include "CelBytecode.h"
#define REQUIRE(ok) do { if (!(ok)) { fprintf(stderr,"Failed line %d: %s\n",__LINE__,#ok); return 1; } } while (0)
#define OK(hr) SUCCEEDED(hr)
typedef BOOL (__cdecl *FoseLoad)(const unsigned *);
typedef HRESULT (WINAPI *LoadDds)(IDirect3DDevice9 *,LPCWSTR,UINT,UINT,UINT,DWORD,D3DFORMAT,D3DPOOL,DWORD,DWORD,D3DCOLOR,void *,PALETTEENTRY *,IDirect3DTexture9 **);
typedef struct {float x,y,z,w,u,v;} Vertex;

static int validateCorpus(IDirect3DDevice9 *dev, BOOL legacy)
{
    FILE *input=fopen("Data/FOSE/Plugins/M200RmoCel.pso","rb");
    REQUIRE(input);
    DWORD suffix[1024],original[4096],patched[5120];
    size_t suffixCount=fread(suffix,4,1024,input);
    fclose(input);
    unsigned total=0, matched=0, accepted=0;
    WIN32_FIND_DATAA result;
    HANDLE files=FindFirstFileA("native-shaders\\*.pso",&result);
    REQUIRE(files!=INVALID_HANDLE_VALUE);
    do {
        char filename[MAX_PATH];
        snprintf(filename,sizeof(filename),"native-shaders/%s",result.cFileName);
        input=fopen(filename,"rb");
        REQUIRE(input);
        size_t count=fread(original,4,4096,input);
        fclose(input);
        ++total;
        unsigned sampler;
        if(!makeCel(original,count,suffix,suffixCount,patched,5120,&sampler,legacy)) continue;
        ++matched;
        IDirect3DPixelShader9 *ps=NULL;
        if(SUCCEEDED(IDirect3DDevice9_CreatePixelShader(dev,patched,&ps))) {
            IDirect3DPixelShader9_Release(ps);
            ++accepted;
        }
    } while(FindNextFileA(files,&result));
    FindClose(files);
    printf("Native FO3 SLS corpus: %u total, %u candidates, %u GPU-created.\n",total,matched,accepted);
    REQUIRE(accepted==matched && accepted>0);
    return 0;
}
static int validateVertices(IDirect3DDevice9 *dev)
{
    WIN32_FIND_DATAA result;
    HANDLE files=FindFirstFileA("native-vertices\\*.vso",&result);
    REQUIRE(files!=INVALID_HANDLE_VALUE);
    unsigned total=0, patched=0, accepted=0;
    do {
        char filename[MAX_PATH];
        snprintf(filename,sizeof(filename),"native-vertices/%s",result.cFileName);
        FILE *input=fopen(filename,"rb");
        REQUIRE(input);
        DWORD code[4096];
        size_t length=fread(code,4,4090,input);
        fclose(input);
        ++total;
        if(!addClipOutput(code,(unsigned)length,7))
            continue;
        ++patched;
        IDirect3DVertexShader9 *vs=NULL;
        if(OK(IDirect3DDevice9_CreateVertexShader(dev,code,&vs))) {
            ++accepted;
            IDirect3DVertexShader9_Release(vs);
        }
    } while(FindNextFileA(files,&result));
    FindClose(files);
    printf("Native FO3 SLS vertex shaders: %u total, %u transformed, %u GPU-created.\n",total,patched,accepted);
    REQUIRE(accepted==patched && accepted>0);
    return 0;
}

int main(int argc,char **argv)
{
    HMODULE plugin=LoadLibraryW(L"Data\\FOSE\\Plugins\\M200ShaderPrototype.dll");
    REQUIRE(plugin);
    FoseLoad load=(FoseLoad)GetProcAddress(plugin,"FOSEPlugin_Load");
    const unsigned fose[]={0,0x01070030,0,0};
    const BOOL independent=argc>1 && !strncmp(argv[1],"independent",11);
    const BOOL hooked=argc==1 || !strcmp(argv[1],"test") || (independent && !strcmp(argv[1],"independent"));
    if(hooked) REQUIRE(load && load(fose));
    HWND window=CreateWindowExW(0,L"STATIC",L"M200 Direct3D smoke",WS_POPUP,0,0,128,64,0,0,GetModuleHandleW(0),0);
    REQUIRE(window);
    IDirect3D9 *api=Direct3DCreate9(D3D_SDK_VERSION);
    REQUIRE(api);
    D3DPRESENT_PARAMETERS pp={0};
    pp.BackBufferWidth=128;
    pp.BackBufferHeight=64;
    pp.BackBufferFormat=D3DFMT_X8R8G8B8;
    pp.BackBufferCount=1;
    pp.SwapEffect=D3DSWAPEFFECT_DISCARD;
    pp.hDeviceWindow=window;
    pp.Windowed=TRUE;
    IDirect3DDevice9 *dev=NULL;
    REQUIRE(OK(IDirect3D9_CreateDevice(api,D3DADAPTER_DEFAULT,D3DDEVTYPE_HAL,window,
        D3DCREATE_SOFTWARE_VERTEXPROCESSING,&pp,&dev)));
    if(argc>1 && !strcmp(argv[1],"corpus")) return validateCorpus(dev,FALSE);
    if(argc>1 && !strcmp(argv[1],"legacy-corpus")) return validateCorpus(dev,TRUE);
    if(argc>1 && !strcmp(argv[1],"vertex-corpus")) return validateVertices(dev);
    HMODULE d3dx=LoadLibraryW(L"d3dx9_38.dll");
    REQUIRE(d3dx);
    LoadDds texture=(LoadDds)GetProcAddress(d3dx,"D3DXCreateTextureFromFileExW");
    REQUIRE(texture);
    IDirect3DTexture9 *marker=NULL,*ordinary=NULL;
    WCHAR map[MAX_PATH]=L"Data\\textures\\m200\\c_cheyannessr01_slg_cloth1_d.dds";
    if(argc>2) REQUIRE(MultiByteToWideChar(CP_UTF8, 0, argv[2], -1, map, MAX_PATH));
    REQUIRE(OK(texture(dev,map,(UINT)-1,(UINT)-1,1,0,D3DFMT_DXT5,D3DPOOL_MANAGED,1,1,0,NULL,NULL,&marker)));
    REQUIRE(OK(IDirect3DDevice9_CreateTexture(dev,4,4,1,0,D3DFMT_A8R8G8B8,D3DPOOL_MANAGED,&ordinary,NULL)));
    D3DLOCKED_RECT pixels;
    REQUIRE(OK(IDirect3DTexture9_LockRect(ordinary,0,&pixels,NULL,0)));
    for (int y=0;y<4;++y)
        for (int x=0;x<4;++x)
            ((DWORD *)((char *)pixels.pBits+y*pixels.Pitch))[x]=0xffe02030;
    IDirect3DTexture9_UnlockRect(ordinary,0);
    Vertex vertices[]={
        {0,0,0,1,0,.24f},{64,0,0,1,1,.24f},{0,64,0,1,0,.51f},{64,64,0,1,1,.51f},
        {64,0,0,1,0,.24f},{128,0,0,1,1,.24f},{64,64,0,1,0,.51f},{128,64,0,1,1,.51f}
    };
    IDirect3DVertexShader9 *vertex=NULL;
    if(independent) {
        FILE *vs=fopen("independent-control.vso","rb");
        REQUIRE(vs);
        DWORD program[512];
        REQUIRE(fread(program,4,512,vs)>3);
        fclose(vs);
        REQUIRE(OK(IDirect3DDevice9_CreateVertexShader(dev,program,&vertex)));
        for(unsigned i=0;i<8;++i) {
            float w=1.0f + vertices[i].x/256.0f;
            vertices[i].x=(vertices[i].x/64.0f-1.0f)*w;
            vertices[i].y=(1.0f-vertices[i].y/32.0f)*w;
            vertices[i].z=.45f*w;
            vertices[i].w=w;
        }
    }
    WORD indices[]={0,1,2,2,1,3};
    IDirect3DVertexBuffer9 *vb=NULL;
    IDirect3DIndexBuffer9 *ib=NULL;
    void *data;
    const DWORD fvf=D3DFVF_XYZRHW|D3DFVF_TEX1;
    REQUIRE(OK(IDirect3DDevice9_CreateVertexBuffer(dev,sizeof(vertices),0,fvf,D3DPOOL_MANAGED,&vb,NULL)));
    REQUIRE(OK(IDirect3DVertexBuffer9_Lock(vb,0,0,&data,0)));
    memcpy(data,vertices,sizeof(vertices));
    IDirect3DVertexBuffer9_Unlock(vb);
    REQUIRE(OK(IDirect3DDevice9_CreateIndexBuffer(dev,sizeof(indices),0,D3DFMT_INDEX16,D3DPOOL_MANAGED,&ib,NULL)));
    REQUIRE(OK(IDirect3DIndexBuffer9_Lock(ib,0,0,&data,0)));
    memcpy(data,indices,sizeof(indices));
    IDirect3DIndexBuffer9_Unlock(ib);
    if(independent) {
        D3DVERTEXELEMENT9 elements[]={
            {0,0,D3DDECLTYPE_FLOAT4,D3DDECLMETHOD_DEFAULT,D3DDECLUSAGE_POSITION,0},
            {0,16,D3DDECLTYPE_FLOAT2,D3DDECLMETHOD_DEFAULT,D3DDECLUSAGE_TEXCOORD,0},
            D3DDECL_END()
        };
        IDirect3DVertexDeclaration9 *decl=NULL;
        REQUIRE(OK(IDirect3DDevice9_CreateVertexDeclaration(dev,elements,&decl)));
        REQUIRE(OK(IDirect3DDevice9_SetVertexDeclaration(dev,decl)));
        REQUIRE(OK(IDirect3DDevice9_SetVertexShader(dev,vertex)));
        IDirect3DVertexDeclaration9_Release(decl);
    } else REQUIRE(OK(IDirect3DDevice9_SetFVF(dev,fvf)));
    REQUIRE(OK(IDirect3DDevice9_SetStreamSource(dev,0,vb,0,sizeof(Vertex))));
    REQUIRE(OK(IDirect3DDevice9_SetIndices(dev,ib)));
    REQUIRE(OK(IDirect3DDevice9_SetRenderState(dev,D3DRS_CULLMODE,D3DCULL_NONE)));
    FILE *source=fopen("control.pso","rb");
    REQUIRE(source);
    DWORD code[256];
    REQUIRE(fread(code,4,256,source)>3);
    fclose(source);
    IDirect3DPixelShader9 *shader=NULL;
    REQUIRE(OK(IDirect3DDevice9_CreatePixelShader(dev,code,&shader)));
    REQUIRE(OK(IDirect3DDevice9_SetPixelShader(dev,shader)));
    REQUIRE(OK(IDirect3DDevice9_BeginScene(dev)));
    REQUIRE(OK(IDirect3DDevice9_SetTexture(dev,0,(IDirect3DBaseTexture9 *)marker)));
    REQUIRE(OK(IDirect3DDevice9_DrawIndexedPrimitive(dev,D3DPT_TRIANGLELIST,0,0,4,0,2)));
    IDirect3DPixelShader9 *restored=NULL;
    REQUIRE(OK(IDirect3DDevice9_GetPixelShader(dev,&restored)) && restored==shader);
    IDirect3DPixelShader9_Release(restored);
    if(independent) {
        IDirect3DVertexShader9 *restoredVertex=NULL;
        REQUIRE(OK(IDirect3DDevice9_GetVertexShader(dev,&restoredVertex)) && restoredVertex==vertex);
        IDirect3DVertexShader9_Release(restoredVertex);
    }
    REQUIRE(OK(IDirect3DDevice9_SetTexture(dev,0,(IDirect3DBaseTexture9 *)ordinary)));
    REQUIRE(OK(IDirect3DDevice9_DrawIndexedPrimitive(dev,D3DPT_TRIANGLELIST,4,0,4,0,2)));
    REQUIRE(OK(IDirect3DDevice9_EndScene(dev)));
    IDirect3DSurface9 *back=NULL,*copy=NULL;
    REQUIRE(OK(IDirect3DDevice9_GetRenderTarget(dev,0,&back)));
    REQUIRE(OK(IDirect3DDevice9_CreateOffscreenPlainSurface(dev,128,64,D3DFMT_X8R8G8B8,D3DPOOL_SYSTEMMEM,&copy,NULL)));
    REQUIRE(OK(IDirect3DDevice9_GetRenderTargetData(dev,back,copy)));
    REQUIRE(OK(IDirect3DSurface9_LockRect(copy,&pixels,NULL,D3DLOCK_READONLY)));
    FILE *capture=fopen(independent ? (hooked ? "independent-bgra.bin" : "independent-native-bgra.bin") : (hooked ? "cel-bgra.bin" : "native-bgra.bin"),"wb");
    REQUIRE(capture);
    for (int y=0;y<64;++y)
        REQUIRE(fwrite((char *)pixels.pBits+y*pixels.Pitch,4,128,capture)==128);
    fclose(capture);
    IDirect3DSurface9_UnlockRect(copy);
    return 0;
}
