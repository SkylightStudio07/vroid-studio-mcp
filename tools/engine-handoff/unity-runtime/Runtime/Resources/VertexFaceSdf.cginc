// Top-left Headset UVs, sRGB pigment. Key xyz points toward the light in
// positive-U, up, forward coordinates. Key w is the UV penumbra half-width.
float3 portraitSdf(float2 uv, float3 pigment, float4 key) {
    float2 p = uv - float2(.5,.64);
    float u = abs(p.x);
    float horizontal = length(key.xz);
    float2 ray = key.xz / max(horizontal,.001);
    float horizon = smoothstep(.04,.42,horizontal);
    float side = ray.x * horizon;
    float front = lerp(1.,ray.y,horizon);

    // Signed distance to a moving disk in the flattened cheek plane.
    float2 q = p * float2(1.,.68);
    q.y += .063 * key.y;
    float radius = .263 + .091 * front;
    float distanceToLight = length(q - float2(.255*side,0.)) - radius;
    float width = max(key.w,.001);
    float back = 1. - smoothstep(-.61,-.12,front);
    float shadow = smoothstep(-width,width,distanceToLight);
    float rim = smoothstep(.275,.345,u);
    shadow = lerp(shadow,1.-.63*rim,back);
    float band = (1.-back) * (1.-smoothstep(.0,width*1.55,abs(distanceToLight)));

    float brow = (1.-smoothstep(.43,.56,uv.y)) * (1.-smoothstep(.21,.35,u));
    float2 cheek = (float2(u,p.y)-float2(.165,-.026))/float2(.11,.063);
    float blush = 1.-smoothstep(.12,1.,length(cheek));
    float skin = smoothstep(.68,.93,pigment.r) * smoothstep(.43,.72,pigment.g);
    float3 tint = float3(.006,.009,.004) + brow*float3(-.009,.054,.045);
    tint += blush*float3(.002,.008,.013);
    tint -= shadow * (float3(.044,.111,.068)-blush*float3(.010,.018,.012));
    tint -= band * float3(.001,.026,.029);
    return clamp(pigment + tint*skin,0.,1.);
}
