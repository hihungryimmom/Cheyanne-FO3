sampler2D Albedo : register(s0);
sampler2D Rmo : register(s15);

float4 main(float4 native : COLOR0, float2 uv : TEXCOORD0) : COLOR0
{
    float3 base = tex2D(Albedo, uv).rgb;
    float4 rmo = tex2D(Rmo, uv);
    float3 luma = float3(0.2126, 0.7152, 0.0722);
    float baseLuma = max(dot(base, luma), 0.07);
    float litLuma = dot(native.rgb, luma);
    float light = litLuma / baseLuma;
    float lowBand = saturate((light - 0.33) * 14.0);
    float highBand = saturate((light - 0.64) * 15.0);
    float band = 0.22 + 0.23 * lowBand + 0.46 * highBand;
    float gloss = (1.0 - rmo.r) * (0.25 + 0.75 * rmo.g);
    float cel = (band + 0.18 * gloss * highBand) * lerp(0.88, 1.0, rmo.b);
    // The ratio shapes native lighting while retaining its color and darkness.
    float strength = saturate(light * 3.0) * rmo.a;
    float gain = clamp(lerp(1.0, cel / max(light, 0.10), strength), 0.60, 1.35);
    return float4(native.rgb * gain, native.a);
}
