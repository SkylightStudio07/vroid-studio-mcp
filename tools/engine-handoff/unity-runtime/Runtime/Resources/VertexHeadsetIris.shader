Shader "Hidden/Skylight/VertexHeadsetIris"
{
    Properties { _MainTex ("Iris", 2D) = "white" {} }
    SubShader
    {
        Cull Off ZWrite Off ZTest Always
        Pass
        {
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment frag
            #pragma target 3.5
            #include "UnityCG.cginc"
            #define vec2 float2
            #define vec3 float3
            #define vec4 float4
            #define mix lerp
            #include "VertexHeadsetIris.cginc"
            sampler2D _MainTex;
            float4 _Drift, _IrisControl;
            float2 _Lids;
            float _Gold39, _Centered, _Honey44;

            float4 frag(v2f_img i) : SV_Target
            {
                float4 src=tex2D(_MainTex,i.uv);
                if(src.a<.002) return src;
                float2 uv=float2(i.uv.x,1.-i.uv.y);
                float2 drift=uv.x<.5 ? _Drift.xy : _Drift.zw;
                float closed=uv.x<.5 ? _Lids.x : _Lids.y;
                float3 pigment=saturate(_Gold39>0. ? headsetPigment(uv,drift,closed,_IrisControl,_Centered>0. ? 0. : .098,_Honey44>0.) :
                    headsetIris(uv,drift,closed,_IrisControl));
                #ifndef UNITY_COLORSPACE_GAMMA
                    pigment=GammaToLinearSpace(pigment);
                #endif
                return float4(lerp(pigment,src.rgb,smoothstep(.84,.995,closed)),src.a);
            }
            ENDCG
        }
    }
}
