// UV origin at top left. The mask contains skin only, before hair or accessories.
float4 faceEdge(float2 uv, float2 screen, float2 texel, float4 widths, float pressure,
                float3 cheek, float3 chin, float3 nose, float3 lip) {
    float x=abs(uv.x-.5);
    float lower=smoothstep(.49,.60,uv.y);
    float tip=smoothstep(.797,.868,uv.y)*(1.-smoothstep(.085,.23,x));
    float center=1.-smoothstep(.07,.14,x);
    float bridge=center*smoothstep(.565,.61,uv.y)*(1.-smoothstep(.696,.735,uv.y));
    float mouth=center*smoothstep(.70,.733,uv.y)*(1.-smoothstep(.785,.821,uv.y));
    float4 weights=float4((1.-tip)*(1.-bridge-mouth),tip*(1.-bridge-mouth),bridge,mouth);
    // The reference stroke gains weight below the cheek and tapers at the tip.
    float jaw=smoothstep(.758,.85,uv.y)*(1.-.45*tip)*(weights.x+weights.y);
    float accent=smoothstep(.789,.867,uv.y)*smoothstep(.0,.05,x)*(1.-smoothstep(.065,.21,x));
    float radius=dot(widths,weights)*lower*(1.+.65*jaw+pressure*(.6*jaw+4.6*accent));
    radius=min(radius,9.);
    if (radius<.001) return float4(0.,0.,0.,0.);
    // Do not redraw the eye opening or its lashes.
    if (uv.y<.62 && x<.247 && x>.065) return float4(0.,0.,0.,0.);
    float3 ink=cheek*weights.x+chin*weights.y+nose*weights.z+lip*weights.w;
    float2 r=texel*max(.8,radius)*1.04;
    float coverage=min(edgeSample(screen+float2(r.x,0.)),edgeSample(screen-float2(r.x,0.)));
    coverage=min(coverage,min(edgeSample(screen+float2(0.,r.y)),edgeSample(screen-float2(0.,r.y))));
    r*=.70710678;
    coverage=min(coverage,min(edgeSample(screen+r),edgeSample(screen-r)));
    r.y=-r.y;
    coverage=min(coverage,min(edgeSample(screen+r),edgeSample(screen-r)));
    return float4(ink,(1.-coverage)*min(1.,radius/.8)*.94);
}
