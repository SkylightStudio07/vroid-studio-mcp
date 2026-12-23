Shader "Hidden/Skylight/VertexPortrait"
{
    SubShader
    {
        Cull Off ZWrite Off ZTest Always
        Blend DstColor SrcAlpha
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
            float2 _Skin;
            float3 _AxisX, _AxisY, _AxisZ;
            sampler2D _HairDepth;
            float _Fringe, _Penumbra;
            struct Interpolator { float4 pos : SV_POSITION; float3 mm : TEXCOORD0; float3 projected : TEXCOORD1; float2 uv : TEXCOORD2; };
            Interpolator vert(appdata_base v) {
                Interpolator o;
                float3 w = mul(unity_ObjectToWorld,v.vertex).xyz - _Origin;
                o.mm = float3(dot(w,_Right),dot(w,_Up),dot(w,_Forward));
                o.projected = .5+float3(dot(w,_AxisX),dot(w,_AxisY),dot(w,_AxisZ));
                o.uv = float2(v.texcoord.x,1-v.texcoord.y);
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
            float pool(float2 p) { return exp(-dot(p,p)); }
            float3 skin(float3 p,float2 uv,float visibility) {
                float cheekSide = saturate(.5+.66*sign(p.x)*_Key.x+.24*_Key.z);
                float2 q=float2(abs(p.x),p.y);
                float ear=smoothstep(82,97,q.x)*cover(p.z-13,12)*cover(abs(q.y+14)-26,10);
                float through=ear*saturate(-_Key.z+.43*sign(p.x)*_Key.x)*_Skin.y;
                float3 glow=float3(.24,-.075,-.117)*through;
                if (p.z<31 || p.y>-14) return glow;
                float cheek=pool((q-float2(49,-26))/float2(22,10))*cover(q.y+18,3);
                float glint=pool((q-float2(45+_Key.x*sign(p.x)*7,-23))/float2(9,2.2));
                float tip=pool((p.xy-float2(1.45*_Key.x,-36+_Key.y))/float2(1.45,1.12));
                float lip=pool((uv*1024-float2(512+_Key.x*13,784))/float2(11,1.92));
                float light=saturate(_Key.z+.32*_Key.y)*visibility;
                float3 bounce=float3(.092,.024,.017)*cheek*(.52+.48*cheekSide);
                float3 shine=float3(1,.88,.76)*light*(.27*tip+.21*lip+.086*glint*cheekSide);
                return glow+_Skin.x*(bounce+shine);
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
                float3 warmth = _Gains.w>.5 ? 0 : skin(p,i.uv,saturate(1-shade-cast));
                #ifndef UNITY_COLORSPACE_GAMMA
                tint*=1.85;
                warmth*=1.85;
                #endif
                float3 factor=1-(saturate(shade)+cast*float3(.83,.92,1.08))*tint+warmth;
                // Split gain above one into the destination coefficient on an UNorm atlas.
                float gain=max(0,max(factor.r,max(factor.g,factor.b))-1);
                return float4(factor-gain,gain);
            }
            ENDCG
        }
    }
}
