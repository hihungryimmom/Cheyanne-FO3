static const WCHAR independentPath[] = L"Data\\FOSE\\Plugins\\M200Independent.pso";

static struct {
    const WCHAR *name[5];
    float parameters[4];
} independentMaterials[MATERIALS] = {
    {{L"N1", L"RMO1", L"White", L"ClothRamp", L"ClothSphere"}, {.62f, .60f, .17f, 0.003f}},
    {{L"N2", L"RMO2", L"White", L"Black", L"TrimSphere"}, {.64f, 0, .25f, 0.003f}},
    {{L"N3", L"RMO3", L"White", L"Black", L"GearSphere"}, {.62f, 0, .27f, 0.003f}},
    {{L"N4", L"RMO4", L"White", L"Black", L"Black"}, {.55f, 0, 0, 0.03f}},
    {{L"N5", L"RMO5", L"White", L"Black", L"Black"}, {.40f, 0, 0, 0.06f}},
    {{L"N6", L"RMO6", L"White", L"Black", L"GearSphere"}, {.64f, 0, .30f, 0.003f}},
    {0},
    {{L"FlatNormal", L"HairRmo", L"HairDetail", L"Black", L"HairSphere"}, {0, 0, .18f, 0.06f}},
    {0},
    {0},
    {{L"N1", L"RMO1", L"White", L"ClothRamp", L"TrimSphere"}, {.59f, .44f, .19f, 0.003f}},
    {{L"N1", L"RMO1", L"White", L"ClothRamp", L"TrimSphere"}, {.59f, .44f, .19f, 0.003f}},
};

static DWORD independentProgram[1024];
static unsigned independentLength;
static LoadDds independentLoadDds;
static IDirect3DPixelShader9 *independentPixels[8];
static BOOL triedIndependentPixels[8];
static struct {
    IDirect3DVertexShader9 *original, *shader[2];
    BOOL tried[2];
} independentVertices[256];
static unsigned independentVertexCount;
static struct {
    const WCHAR *name;
    IDirect3DTexture9 *handle;
} independentTextures[40];
static unsigned independentTextureCount;
static UINT independentSeen, independentNoUv, independentNoVertex, independentNoInput;

static void independentLog(unsigned material, const char *result, unsigned uv)
{
    char line[160];
    snprintf(line, sizeof(line), "[Independent] %s: %s (uv=%u)\r\n",
             surfaceName[material - 1], result, uv);
    logLine(line);
}

static void prepareIndependent(LoadDds load)
{
    HANDLE file = CreateFileW(independentPath, GENERIC_READ, FILE_SHARE_READ,
                              NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE)
        return;
    DWORD count = 0;
    BOOL ok = ReadFile(file, independentProgram, sizeof(independentProgram), &count, NULL);
    CloseHandle(file);
    if (!ok || count < 8 || count % 4 || independentProgram[count / 4 - 1] != 0xffff ||
        (independentProgram[0] != 0xffff0200 && independentProgram[0] != 0xffff0201))
        return;
    independentLength = count / 4;
    independentLoadDds = load;
    logLine("[Independent] Summer Cheyanne surface shader enabled.\r\n");
}

static unsigned textureCoordinate(IDirect3DPixelShader9 *native)
{
    DWORD code[4096];
    UINT bytes = sizeof(code);
    if (!CHECK(IDirect3DPixelShader9_GetFunction(native, code, &bytes)) || bytes < 12 ||
        (code[0] != 0xffff0200 && code[0] != 0xffff0201))
        return 8;
    unsigned coordinate = 8;
    for (unsigned i = 1, count = bytes / 4; i < count - 1;) {
        unsigned operation = code[i] & 0xffff, length = lengthOf(code[i]);
        if (i + length >= count)
            return 8;
        if (operation == 66 && length == 3 && isReg(code[i + 3], 10, 0)) {
            unsigned candidate = code[i + 2] & 0x7ff;
            if (typeOf(code[i + 2]) == 3 && candidate < 8)
                coordinate = candidate;
        }
        i += length + 1;
    }
    return coordinate;
}

static IDirect3DPixelShader9 *independentPixel(IDirect3DDevice9 *device, unsigned uv)
{
    if (triedIndependentPixels[uv])
        return independentPixels[uv];
    triedIndependentPixels[uv] = TRUE;
    DWORD code[1024];
    memcpy(code, independentProgram, independentLength * sizeof(DWORD));
    for (unsigned i = 1; i < independentLength - 1;) {
        unsigned op = code[i] & 0xffff, length = lengthOf(code[i]);
        if (i + length >= independentLength)
            return NULL;
        if (op != 0xfffe && op != 81) {
            for (unsigned j = op == 31 ? 2 : 1; j <= length; ++j) {
                DWORD operand = code[i + j];
                if ((operand >> 31) && typeOf(operand) == 3) {
                    unsigned reg = operand & 0x7ff;
                    if (reg > 1)
                        return NULL;
                    code[i + j] = withReg(operand, 3, reg == 0 ? uv : (uv == 7 ? 6 : 7));
                }
            }
        }
        i += length + 1;
    }
    IDirect3DDevice9_CreatePixelShader(device, code, &independentPixels[uv]);
    return independentPixels[uv];
}

static IDirect3DVertexShader9 *independentVertex(IDirect3DDevice9 *device,
                                                IDirect3DVertexShader9 *native, unsigned uv)
{
    unsigned index = 0, variant = uv == 7;
    while (index < independentVertexCount && independentVertices[index].original != native)
        ++index;
    if (index == sizeof(independentVertices) / sizeof(independentVertices[0]))
        return NULL;
    if (index == independentVertexCount) {
        independentVertices[index].original = native;
        IDirect3DVertexShader9_AddRef(native);
        ++independentVertexCount;
    }
    if (!independentVertices[index].tried[variant]) {
        DWORD code[4096];
        UINT bytes = sizeof(code) - 6 * sizeof(DWORD);
        independentVertices[index].tried[variant] = TRUE;
        if (CHECK(IDirect3DVertexShader9_GetFunction(native, code, &bytes)) &&
            addClipOutput(code, bytes / 4, variant ? 6 : 7))
            IDirect3DDevice9_CreateVertexShader(device, code, &independentVertices[index].shader[variant]);
    }
    return independentVertices[index].shader[variant];
}

static IDirect3DBaseTexture9 *independentTexture(IDirect3DDevice9 *device, const WCHAR *name)
{
    for (unsigned i = 0; i < independentTextureCount; ++i)
        if (!wcscmp(independentTextures[i].name, name))
            return (IDirect3DBaseTexture9 *)independentTextures[i].handle;
    if (independentTextureCount >= sizeof(independentTextures) / sizeof(independentTextures[0]))
        return NULL;
    unsigned index = independentTextureCount++;
    independentTextures[index].name = name;
    WCHAR path[128];
    swprintf(path, 128, L"Data\\textures\\M200\\Independent\\%ls.dds", name);
    independentLoadDds(device, path, (UINT)-1, (UINT)-1, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED,
                       1, 1, 0, NULL, NULL, &independentTextures[index].handle);
    if (!independentTextures[index].handle) {
        char line[192];
        snprintf(line, sizeof(line), "[Independent] Unable to load %ls.\r\n", path);
        logLine(line);
    }
    return (IDirect3DBaseTexture9 *)independentTextures[index].handle;
}

static BOOL drawIndependent(IDirect3DDevice9 *device, unsigned material, IDirect3DPixelShader9 *native,
                            D3DPRIMITIVETYPE type, INT base, UINT min, UINT vertices,
                            UINT first, UINT triangles, HRESULT *result)
{
    if (!independentLength || !independentLoadDds || !independentMaterials[material - 1].name[0])
        return FALSE;

    DWORD blending, sourceBlend, destBlend;
    if (CHECK(IDirect3DDevice9_GetRenderState(device, D3DRS_ALPHABLENDENABLE, &blending)) && blending &&
        CHECK(IDirect3DDevice9_GetRenderState(device, D3DRS_SRCBLEND, &sourceBlend)) &&
        CHECK(IDirect3DDevice9_GetRenderState(device, D3DRS_DESTBLEND, &destBlend)) &&
        sourceBlend == D3DBLEND_ONE && destBlend == D3DBLEND_ONE) {
        if (!(independentSeen & (1u << material)))
            return FALSE;
        *result = D3D_OK;
        return TRUE;
    }

    unsigned uv = textureCoordinate(native);
    UINT bit = 1u << material;
    IDirect3DPixelShader9 *pixel = uv < 8 ? independentPixel(device, uv) : NULL;
    if (!pixel) {
        if (!(independentNoUv & bit))
            independentLog(material, "native pixel shader has no supported diffuse UV or pixel creation failed", uv);
        independentNoUv |= bit;
        return FALSE;
    }

    IDirect3DVertexShader9 *originalVertex = NULL;
    if (!CHECK(IDirect3DDevice9_GetVertexShader(device, &originalVertex)) || !originalVertex)
        return FALSE;
    IDirect3DVertexShader9 *vertex = independentVertex(device, originalVertex, uv);
    if (!vertex) {
        if (!(independentNoVertex & bit))
            independentLog(material, "vertex shader clip output unavailable", uv);
        independentNoVertex |= bit;
        IDirect3DVertexShader9_Release(originalVertex);
        return FALSE;
    }

    IDirect3DBaseTexture9 *maps[5], *saved[5] = {0};
    static const D3DSAMPLERSTATETYPE samplerFlags[] = {
        D3DSAMP_SRGBTEXTURE, D3DSAMP_ADDRESSU, D3DSAMP_ADDRESSV, D3DSAMP_MINFILTER,
        D3DSAMP_MAGFILTER, D3DSAMP_MIPFILTER
    };
    DWORD oldState[5][6], inherited[6] = {0};
    float oldParameters[4];
    BOOL ready = CHECK(IDirect3DDevice9_GetPixelShaderConstantF(device, 30, oldParameters, 1));
    for (unsigned j = 1; j < 5; ++j)
        ready &= CHECK(IDirect3DDevice9_GetSamplerState(device, 0, samplerFlags[j], &inherited[j]));
    for (unsigned i = 0; i < 5; ++i) {
        maps[i] = independentTexture(device, independentMaterials[material - 1].name[i]);
        ready &= maps[i] != NULL;
        ready &= CHECK(IDirect3DDevice9_GetTexture(device, i + 1, &saved[i]));
        for (unsigned j = 0; j < 6; ++j)
            ready &= CHECK(IDirect3DDevice9_GetSamplerState(device, i + 1, samplerFlags[j], &oldState[i][j]));
    }
    BOOL applied = ready;
    if (ready) {
        applied &= CHECK(IDirect3DDevice9_SetVertexShader(device, vertex));
        applied &= CHECK(IDirect3DDevice9_SetPixelShader(device, pixel));
        applied &= CHECK(IDirect3DDevice9_SetPixelShaderConstantF(device, 30,
                            independentMaterials[material - 1].parameters, 1));
        for (unsigned i = 0; i < 5; ++i) {
            applied &= CHECK(IDirect3DDevice9_SetTexture(device, i + 1, maps[i]));
            for (unsigned j = 0; j < 6; ++j) {
                DWORD value = inherited[j];
                if (i >= 3 && (j == 1 || j == 2))
                    value = D3DTADDRESS_CLAMP;
                applied &= CHECK(IDirect3DDevice9_SetSamplerState(device, i + 1, samplerFlags[j], value));
            }
        }
        if (applied)
            *result = realDraw(device, type, base, min, vertices, first, triangles);
        IDirect3DDevice9_SetVertexShader(device, originalVertex);
        IDirect3DDevice9_SetPixelShader(device, native);
        IDirect3DDevice9_SetPixelShaderConstantF(device, 30, oldParameters, 1);
        for (unsigned i = 0; i < 5; ++i) {
            IDirect3DDevice9_SetTexture(device, i + 1, saved[i]);
            for (unsigned j = 0; j < 6; ++j)
                IDirect3DDevice9_SetSamplerState(device, i + 1, samplerFlags[j], oldState[i][j]);
        }
    }
    for (unsigned i = 0; i < 5; ++i)
        if (saved[i])
            IDirect3DBaseTexture9_Release(saved[i]);
    IDirect3DVertexShader9_Release(originalVertex);

    if (applied && CHECK(*result) && !(independentSeen & bit)) {
        independentLog(material, "drawn with independent light and bound texture maps", uv);
        independentSeen |= bit;
    } else if (!applied && !(independentNoInput & bit)) {
        independentLog(material, "maps or device state unavailable", uv);
        independentNoInput |= bit;
    }
    return applied;
}
