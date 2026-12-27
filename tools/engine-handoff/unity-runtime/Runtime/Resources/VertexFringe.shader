Shader "Hidden/Skylight/VertexFringe"
{
    SubShader
    {
        Cull Off ZWrite Off ZTest Always
        CGINCLUDE
        #include "UnityCG.cginc"
        #include "VertexFaceSdf.cginc"
        #include "VertexHeadsetLids.cginc"
        float4 _LidState, _LidWeight;
        float _LidTip, _LidOn, _Ink36;
        float4 _SdfKey;
        float _SdfStrength;
        float3 shadePigment(float2 uv, float3 original) {
            float3 pigment = original;
            #ifndef UNITY_COLORSPACE_GAMMA
            pigment = LinearToGammaSpace(pigment);
            #endif
            pigment = portraitSdf(float2(uv.x,1.-uv.y),pigment,_SdfKey);
            #ifndef UNITY_COLORSPACE_GAMMA
            pigment = GammaToLinearSpace(pigment);
            #endif
            return lerp(original,pigment,_SdfStrength);
        }
        float4 _AxisX, _AxisY, _AxisZ, _Origin, _HeadUp, _HeadRight;
        float _Density, _FaceShade;
        sampler2D _HairDepth;
        struct Varyings {
            float4 pos : SV_POSITION;
            float3 projected : TEXCOORD0;
            float2 uv : TEXCOORD1;
            float2 local : TEXCOORD2;
        };
        float4 clipTexture(float2 uv) {
            float2 clip = uv * 2 - 1;
            #if UNITY_UV_STARTS_AT_TOP
            clip.y = -clip.y;
            #endif
            return float4(clip, 0.5, 1);
        }
        Varyings projectHair(appdata_base v) {
            Varyings o;
            float3 d = mul(unity_ObjectToWorld, v.vertex).xyz - _Origin.xyz;
            o.projected = float3(dot(d,_AxisX.xyz),dot(d,_AxisY.xyz),dot(d,_AxisZ.xyz)) + 0.5;
            o.pos = clipTexture(o.projected.xy);
            o.uv = v.texcoord.xy;
            o.local = float2(dot(d,_HeadRight.xyz),dot(d,_HeadUp.xyz));
            return o;
        }
        Varyings projectFace(appdata_base v) {
            Varyings o = projectHair(v);
            o.pos = clipTexture(o.uv);
            return o;
        }
        ENDCG
        Pass
        {
            Blend One One
            BlendOp Max
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex projectHair
            #pragma fragment depthFragment
            float4 depthFragment(Varyings i) : SV_Target { return i.projected.zzzz; }
            ENDCG
        }
        Pass
        {
            Blend DstColor Zero
            ColorMask RGB
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex projectFace
            #pragma fragment skinFragment
            float4 skinFragment(Varyings i) : SV_Target {
                float2 uv = i.projected.xy;
                float2 face = float2(abs(i.uv.x-.5),1-i.uv.y);
                float guard = smoothstep(.008,.054,face.x) * smoothstep(.417,.454,face.y)
                            * (1-smoothstep(.591,.624,face.y));
                float allowed = (1-guard) * smoothstep(-.009,.013,i.local.y);
                float shade = 0;
                [unroll] for (int x=-1; x<=1; ++x)
                [unroll] for (int y=-1; y<=1; ++y) {
                    float z = tex2D(_HairDepth,uv+float2(x,y)*.003).r;
                    float delta = (z-i.projected.z)*.48;
                    shade += smoothstep(.0003,.002,delta)*(1-smoothstep(.035,.066,delta));
                }
                float facing = smoothstep(-.02,.04,i.local.x*_HeadRight.w);
                float tone = _Density * shade/9 + _FaceShade * facing * abs(_HeadRight.w);
                #ifndef UNITY_COLORSPACE_GAMMA
                tone *= 1.85;
                #endif
                return float4(1-allowed*tone*float3(.07,.216,.186),1);
            }
            ENDCG
        }
        Pass
        {
            Blend SrcAlpha OneMinusSrcAlpha
            ColorMask RGB
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex projectFace
            #pragma fragment noseFragment
            sampler2D _SkinSource;
            float4 _Nose;
            #include "VertexMidface.cginc"
            float4 noseFragment(Varyings i) : SV_Target {
                float2 p=float2(i.uv.x,1-i.uv.y)*1024.-float2(512.,680.);
                float mask=1.-smoothstep(.76,1.,length(p/float2(35.,33.)));
                clip(mask-.001);
                float3 a=tex2Dlod(_SkinSource,float4(478./1024.,i.uv.y,0,0)).rgb;
                float3 b=tex2Dlod(_SkinSource,float4(546./1024.,i.uv.y,0,0)).rgb;
                float3 skin=lerp(a,b,saturate(.5+p.x/68.));
                float3 delta=nosePigment(p,_Nose.xyz);
                #ifndef UNITY_COLORSPACE_GAMMA
                delta*=1.73;
                #endif
                float3 result = saturate(skin+delta);
                if (_SdfStrength>0) result = shadePigment(i.uv,result);
                return float4(result,mask*_Nose.w);
            }
            ENDCG
        }
        Pass
        {
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex vert_img
            #pragma fragment sdfFragment
            sampler2D _SkinSource;
            float4 sdfFragment(v2f_img i) : SV_Target {
                float4 original = tex2D(_SkinSource,i.uv);
                float3 lit = shadePigment(i.uv,original.rgb);
                if (_LidOn>0.) {
                    float2 uv=float2(i.uv.x,1.-i.uv.y);
                    float blink=uv.x<.5 ? _LidState.x : _LidState.y;
                    float3 c=lit;
                    #ifndef UNITY_COLORSPACE_GAMMA
                    c=LinearToGammaSpace(c);
                    #endif
                    float3 ink=_Ink36>0. ? headsetInkSkin(uv,c,blink,_LidTip,_LidWeight.w) :
                        headsetLidSkin(uv,c,blink,_LidTip,_LidWeight.w);
                    #ifndef UNITY_COLORSPACE_GAMMA
                    lit+=GammaToLinearSpace(ink)-GammaToLinearSpace(c);
                    #else
                    lit=ink;
                    #endif
                }
                return float4(lit,original.a);
            }
            ENDCG
        }
        Pass
        {
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex vert_img
            #pragma fragment eyeFragment
            sampler2D _WhiteSource;
            float4 eyeFragment(v2f_img i) : SV_Target {
                float4 c=tex2D(_WhiteSource,i.uv);
                float2 uv=float2(i.uv.x,1.-i.uv.y);
                float blink=uv.x<.5 ? _LidState.x : _LidState.y;
                #ifndef UNITY_COLORSPACE_GAMMA
                c.rgb=LinearToGammaSpace(c.rgb);
                #endif
                c.rgb=headsetWhite(uv,c.rgb,blink,_LidState.zw,_LidWeight.xy);
                #ifndef UNITY_COLORSPACE_GAMMA
                c.rgb=GammaToLinearSpace(c.rgb);
                #endif
                return c;
            }
            ENDCG
        }
        Pass
        {
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex vert_img
            #pragma fragment lineFragment
            sampler2D _LineSource;
            float4 lineFragment(v2f_img i) : SV_Target {
                float4 c=tex2D(_LineSource,i.uv);
                float2 uv=float2(i.uv.x,1.-i.uv.y);
                float blink=uv.x<.5 ? _LidState.x : _LidState.y;
                #ifndef UNITY_COLORSPACE_GAMMA
                c.rgb=LinearToGammaSpace(c.rgb);
                #endif
                c=_Ink36>0. ? headsetInkLine(uv,c,blink,_LidWeight.z,_LidWeight.w) :
                    headsetLine(uv,c,blink,_LidWeight.z,_LidWeight.w);
                #ifndef UNITY_COLORSPACE_GAMMA
                c.rgb=GammaToLinearSpace(c.rgb);
                #endif
                return c;
            }
            ENDCG
        }
    }
}
