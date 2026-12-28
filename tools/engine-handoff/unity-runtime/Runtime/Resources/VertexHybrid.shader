Shader "Hidden/Skylight/VertexHybrid" {
    SubShader {
        Pass {
            Cull Off ZWrite Off ZTest Equal ColorMask RGB
            Blend One OneMinusSrcAlpha
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #include "UnityCG.cginc"
            sampler2D _Paint, _DetailMap, _Studio;
            float _Power, _Environment, _MaskKind, _Repeat, _Profile, _Detail;
            float4 _HybridKey;
            float4x4 _ToWorld;
            #define HYBRID_WORLD(v) mul((float3x3)_ToWorld,v)
            #define HYBRID_SKY(uv,lod) tex2Dlod(_Studio,float4(uv,0.,lod)).rgb
            #include "VertexHybrid.cginc"
            struct Out { float4 pos : SV_POSITION; float3 n : TEXCOORD0; float3 p : TEXCOORD1; float2 uv : TEXCOORD2; };
            Out vert(appdata_base input) {
                Out o;
                o.pos=UnityObjectToClipPos(input.vertex);
                o.n=mul((float3x3)UNITY_MATRIX_V,UnityObjectToWorldNormal(input.normal));
                o.p=UnityObjectToViewPos(input.vertex);
                o.uv=input.texcoord.xy;
                return o;
            }
            float4 frag(Out i) : SV_Target {
                float2 uv=float2(i.uv.x,1.-i.uv.y);
                float4 tile=tex2D(_DetailMap,uv*_Repeat);
                tile.rg=lerp(float2(.5,.5),tile.rg,_Detail);
                float3 paint=tex2D(_Paint,i.uv).rgb;
                #ifdef UNITY_COLORSPACE_GAMMA
                    paint=GammaToLinearSpace(paint);
                #endif
                float3 V=unity_OrthoParams.w>.5 ? float3(0.,0.,1.) : hybridSafe(-i.p);
                float4 add=hybridLight(hybridSafe(i.n),i.p,V,_HybridKey.xyz,uv,paint,tile,
                                       _Profile,_Power,_Environment,_MaskKind);
                #ifdef UNITY_COLORSPACE_GAMMA
                    // Approximate a linear-light increment on gamma framebuffers.
                    float3 base=paint*(1.-add.a);
                    add.rgb=LinearToGammaSpace(base+add.rgb)-LinearToGammaSpace(base);
                    add.a=1.-sqrt(1.-add.a);
                    add.a*=1.-.28*tile.a;
                #endif
                return add;
            }
            ENDCG
        }
    }
}
