Shader "Hidden/Skylight/VertexCinema"
{
    Properties { _MainTex ("Frame", 2D) = "white" {} }
    SubShader {
        Cull Off ZWrite Off ZTest Always
        Pass {
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"
            #include "VertexCinema.cginc"
            sampler2D _MainTex;
            float4 _MainTex_TexelSize;
            float _Mode, _Amount;
            float4 frag(v2f_img input) : SV_Target {
                float2 uv=input.uv;
                float4 src=tex2D(_MainTex,uv);
                float2 d=_MainTex_TexelSize.xy*3.;
                float3 halo=.25*(tex2D(_MainTex,uv+d).rgb+tex2D(_MainTex,uv-d).rgb+
                    tex2D(_MainTex,uv+float2(-d.x,d.y)).rgb+tex2D(_MainTex,uv+float2(d.x,-d.y)).rgb);
                #ifndef UNITY_COLORSPACE_GAMMA
                    src.rgb=LinearToGammaSpace(src.rgb);
                    halo=LinearToGammaSpace(halo);
                #endif
                src.rgb=vertexCinema(src.rgb,halo,uv,_Mode,_Amount);
                #ifndef UNITY_COLORSPACE_GAMMA
                    src.rgb=GammaToLinearSpace(src.rgb);
                #endif
                return src;
            }
            ENDCG
        }
    }
}
