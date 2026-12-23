Shader "Hidden/Skylight/VertexPortrait"
{
    SubShader
    {
        Cull Off ZWrite Off ZTest Always
        Blend DstColor Zero
        ColorMask RGB
        Pass
        {
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            float3 _Right, _Up, _Forward, _Origin, _Key;
            float4 _Gains;
            float3 _AxisX, _AxisY, _AxisZ;
            sampler2D _HairDepth;
            float _Fringe, _Penumbra;
            struct Interpolator { float4 pos : SV_POSITION; float3 mm : TEXCOORD0; float3 projected : TEXCOORD1; };
            Interpolator vert(appdata_base v) {
                Interpolator o;
                float3 w = mul(unity_ObjectToWorld,v.vertex).xyz - _Origin;
                o.mm = float3(dot(w,_Right),dot(w,_Up),dot(w,_Forward));
                o.projected = .5+float3(dot(w,_AxisX),dot(w,_AxisY),dot(w,_AxisZ));
                float2 p = v.texcoord.xy*2-1;
                #if UNITY_UV_STARTS_AT_TOP
                p.y = -p.y;
                #endif
                o.pos = float4(p,0,1);
                return o;
            }
            float cover(float d,float width) { return 1-smoothstep(-width,width,d); }
            float capsule(float2 p,float2 a,float2 b,float r) {
                float2 v=b-a;
                return length(p-a-v*saturate(dot(p-a,v)/dot(v,v)))-r;
            }
            float fringe(float3 uvz,float3 p) {
                float mask = smoothstep(-21,4,p.y)*smoothstep(16,52,p.z)*cover(abs(p.x)-87,10);
                if (_Fringe<=0 || mask<=0 || any(abs(uvz.xy-.5)>.48)) return 0;
                float coverage=0;
                [unroll] for(int a=-1;a<=1;a++)
                [unroll] for(int b=-1;b<=1;b++) {
                    float z=tex2Dlod(_HairDepth,float4(uvz.xy+_Penumbra*float2(a,b),0,0)).r;
                    float gap=(z-uvz.z)*480;
                    float weight=(2-abs(a))*(2-abs(b));
                    coverage+=weight*smoothstep(.4,2.3,gap)*(1-smoothstep(36,74,gap));
                }
                return _Fringe*mask*coverage/16;
            }
            float4 frag(Interpolator i) : SV_Target {
                float3 p=i.mm;
                float side = abs(_Key.x);
                float x = _Key.x<0 ? -p.x : p.x;
                float2 q = float2(x,p.y);
                float angle = atan2(side,max(.0001,_Key.z));
                float above = saturate(_Key.y);
                float shade;
                float cast=0;
                if (_Gains.w>.5) {
                    float2 under = float2(p.x+_Key.x*17,p.y+76+above*17);
                    float chin = length(under*float2(.68,1))-26;
                    shade = _Gains.z * cover(chin,2.3)*smoothstep(-16,21,p.z)*
                        smoothstep(-154,-122,p.y)*cover(p.y+75,4);
                } else {
                    // Sweep a plane across the cheek, carving out the lit cheekbone.
                    float edge = 98-58*angle-.0042*(q.y+22)*(q.y+22);
                    float cheek = length((q-float2(-17,-16))*float2(.72,1))-19;
                    float plane=x+edge;
                    float carve=-cheek-max(0.,angle-1.18)*80;
                    float seam=saturate(1.-abs(plane-carve)/12.);
                    float d = max(plane,carve)+3.*seam*seam;
                    float mask=cover(d,2.2)*smoothstep(.08,.8,angle);
                    mask=lerp(mask,1,smoothstep(.02,.92,-_Key.z));
                    float nose=capsule(q,float2(-.6,-37),float2(-1.-side*4.,-38.-above*4.),1.45+side*.78);
                    nose+=max(0.,-x-1.)*.26;
                    float lip=length((q-float2(-side*2,-64))*float2(.31,1))-1.1;
                    float detail=cover(nose,1.25)*(.28+.57*side+.21*above)+.32*cover(lip,1.2);
                    shade = max(_Gains.x*mask,_Gains.y*detail)*smoothstep(9,34,p.z);
                    cast = (.76-.57*shade)*fringe(i.projected,p);
                }
                float3 tint = float3(.105,.286,.236);
                #ifndef UNITY_COLORSPACE_GAMMA
                tint*=1.85;
                #endif
                return float4(1-(saturate(shade)+cast*float3(.83,.92,1.08))*tint,1);
            }
            ENDCG
        }
    }
}
