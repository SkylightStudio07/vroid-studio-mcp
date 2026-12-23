Shader "Hidden/Skylight/VertexContour"
{
    Properties { _MainTex ("Source", 2D) = "white" {} }
    SubShader
    {
        Pass
        {
            Cull Off ZWrite Off ZTest Always
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            float2 _Pressure;
            float4 frag(v2f_img i) : SV_Target
            {
                float4 mask=tex2D(_MainTex,i.uv);
                float x=i.uv.x-.5;
                float v=1-i.uv.y;
                float cheek=smoothstep(.59,.68,v)*(1-smoothstep(.83,.91,v));
                float side=smoothstep(.03,.19,abs(x))*sign(x);
                // Headset's positive U cheek faces local -X in UniVRM.
                float light=saturate(.5-side*_Pressure.x);
                mask.g*=1-.59*light*cheek*_Pressure.y;
                return mask;
            }
            ENDCG
        }
    }
}
