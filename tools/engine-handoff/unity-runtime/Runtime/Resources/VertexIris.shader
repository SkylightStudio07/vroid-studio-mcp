Shader "Hidden/Skylight/VertexIris"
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
            #define POLAR atan2
            #define vec2 float2
            #define vec3 float3
            #define mix lerp
            #include "VertexIris.cginc"
            #undef mix
            #undef vec3
            #undef vec2
            sampler2D _MainTex;
            float4 _Drift;
            float4 _IrisControl;
            float2 _Lids;
            float4 frag(v2f_img i) : SV_Target
            {
                float4 src = tex2D(_MainTex,i.uv);
                if (src.a < .002) return src;
                float2 pixel = float2(i.uv.x,1-i.uv.y)*float2(1024,512);
                float2 p = (pixel-float2(pixel.x<512 ? 257.5 : 767.5,248.5))/float2(80,160.5);
                float2 offset = pixel.x<512 ? _Drift.xy : _Drift.zw;
                float3 albedo = saturate(iris(p,offset,_IrisControl.w,_IrisControl.x,_IrisControl.y,_IrisControl.z));
                float closed = saturate(pixel.x<512 ? _Lids.x : _Lids.y);
                float edge = -.15+closed*1.55-.13*p.x*p.x;
                float shadow = smoothstep(0,.28,closed)*(1-smoothstep(edge-.08,edge+.09,p.y));
                albedo *= lerp(float3(1,1,1),float3(.54,.48,.69),shadow);
                #ifndef UNITY_COLORSPACE_GAMMA
                    albedo = GammaToLinearSpace(albedo);
                #endif
                return float4(albedo,src.a);
            }
            ENDCG
        }
    }
}
