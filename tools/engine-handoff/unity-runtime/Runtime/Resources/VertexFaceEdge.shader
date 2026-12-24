Shader "Hidden/Skylight/VertexFaceEdge"
{
    SubShader
    {
        Cull Off ZWrite Off
        CGINCLUDE
        #include "UnityCG.cginc"
        struct Vertex { float4 pos:SV_POSITION; float2 uv:TEXCOORD0; };
        Vertex vert(appdata_base v)
        {
            Vertex o;
            o.pos=UnityObjectToClipPos(v.vertex);
            o.uv=float2(v.texcoord.x,1-v.texcoord.y);
            return o;
        }
        ENDCG
        Pass
        {
            ZTest Always
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            float4 frag(Vertex i):SV_Target { return 1; }
            ENDCG
        }
        Pass
        {
            ZTest LEqual
            Blend SrcAlpha OneMinusSrcAlpha
            ColorMask RGB
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert
            #pragma fragment frag
            sampler2D _VertexFaceCoverage;
            float4 _EdgeWidths;
            float _JawPressure;
            float3 _Cheek, _Chin, _NoseEdge, _Lip;
            float edgeSample(float2 p) { return tex2Dlod(_VertexFaceCoverage,float4(p,0,0)).r; }
            #include "VertexFaceEdge.cginc"
            float4 frag(Vertex i):SV_Target
            {
                float2 stepSize=1./_ScreenParams.xy;
                return faceEdge(i.uv,i.pos.xy*stepSize,stepSize,_EdgeWidths,_JawPressure,_Cheek,_Chin,_NoseEdge,_Lip);
            }
            ENDCG
        }
    }
}
