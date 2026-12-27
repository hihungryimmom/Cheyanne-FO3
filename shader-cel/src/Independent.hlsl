sampler2D BaseMap : register(s0);
sampler2D NormalMap : register(s1);
sampler2D SurfaceMap : register(s2);
sampler2D DetailMap : register(s3);
sampler2D ShadeRamp : register(s4);
sampler2D SphereMap : register(s5);

float4 Material : register(c30);

// For the standard perspective camera, clip w is proportional to view depth.
// Passing the original clip position keeps the shape and animation in sync.
float4 main(float2 uv : TEXCOORD0, float4 clipPosition : TEXCOORD1) : COLOR0
{
    float4 base = tex2D(BaseMap, uv);
    float3 position = clipPosition.xyw * float3(0.68, 0.56, 1);
    float3 dx = ddx(position);
    float3 dy = ddy(position);
    float3 geometric = normalize(cross(dx, dy));
    float facing = step(0, dot(geometric, position));
    geometric *= 1 - 2 * facing;
    float2 uvx = ddx(uv);
    float2 uvy = ddy(uv);
    float handedness = 2 * step(0, uvx.x * uvy.y - uvx.y * uvy.x) - 1;
    float3 tangent = normalize((dx * uvy.y - dy * uvx.y) * handedness + 0.000001);
    float3 bitangent = normalize((dy * uvx.x - dx * uvy.x) * handedness + 0.000001);
    float2 nm = tex2D(NormalMap, uv).rg * 2 - 1;
    float3 normal = normalize(geometric + (tangent * nm.x + bitangent * nm.y) * Material.x);
    float3 light = float3(-0.45, 0.56, -0.69);
    float diffuse = saturate(dot(normal, light) * 0.5 + 0.5);
    float middle = saturate((diffuse - 0.48) * 22);
    float bright = saturate((diffuse - 0.72) * 24);
    float3 surface = tex2D(SurfaceMap, uv).rgb;
    float3 ramp = tex2D(ShadeRamp, float2(0.5, 1 - diffuse)).rgb;
    float4 detail = tex2D(DetailMap, uv);
    float3 sphere = tex2D(SphereMap, normal.xy * float2(0.5, -0.5) + 0.5).rgb;
    float highlight = saturate((dot(normal, float3(-0.23, 0.31, -0.92)) - 0.91) * 12);
    highlight *= (1 - surface.r) * (0.2 + 0.8 * surface.g) * (0.35 + 0.65 * detail.r);
    float band = 0.54 + 0.24 * middle + 0.25 * bright;
    float3 shade = lerp(float3(0.90, 0.94, 1.02), float3(1.03, 1.01, 0.98), middle);
    float3 color = base.rgb * shade * band * lerp(0.79, 1.0, surface.b);
    color *= 1 - ramp * Material.y;
    color += (sphere * Material.z + highlight * 0.35) * (0.12 + 0.88 * base.rgb);
    clip(base.a - Material.w);
    return float4(color, base.a);
}
