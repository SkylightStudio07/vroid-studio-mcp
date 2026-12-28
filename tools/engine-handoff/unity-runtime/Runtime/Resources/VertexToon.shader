Shader "Hidden/Skylight/VertexToon" {
    SubShader {
        Pass {
            Cull Off ZWrite Off ZTest Equal ColorMask RGB
            Blend DstColor SrcAlpha
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"
            #include "VertexToon.cginc"
            float _Group, _Power, _Softness;
            float4 _Key;
            struct Out { float4 pos : SV_POSITION; float3 normal : TEXCOORD0; };
            Out vert(appdata_base input) {
                Out o;
                o.pos=UnityObjectToClipPos(input.vertex);
                o.normal=mul((float3x3)UNITY_MATRIX_V,UnityObjectToWorldNormal(input.normal));
                return o;
            }
            float4 frag(Out i) : SV_Target {
                float3 n=i.normal*rsqrt(max(dot(i.normal,i.normal),1.e-8));
                float3 gain=lerp(float3(1.,1.,1.),vertexToon(n,normalize(_Key.xyz),_Group,_Softness),_Power);
                #ifndef UNITY_COLORSPACE_GAMMA
                    gain=pow(gain,2.2);
                #endif
                // Leave room for gain above one on normalized targets.
                return float4(gain-.24,.24);
            }
            ENDCG
        }
    }
}
