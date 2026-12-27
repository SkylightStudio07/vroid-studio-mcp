Shader "Hidden/Skylight/VertexHeadsetHair"
{
    Properties { _Pigment ("Hair atlas", 2D) = "white" {} }
    SubShader
    {
        Pass
        {
            ZWrite Off ZTest Equal Cull Back
            Blend SrcAlpha OneMinusSrcAlpha
            ColorMask RGB
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #include "UnityCG.cginc"
            #include "VertexHeadsetHair.cginc"
            sampler2D _Pigment;
            float4x4 _WorldToHair;
            float4 _Hair;
            float2 _Plume;
            float3 _HairKey, _HairView;
            struct Varyings {
                float4 pos : SV_POSITION;
                float3 local : TEXCOORD0;
                float3 normal : TEXCOORD1;
                float2 uv : TEXCOORD2;
                float cavity : TEXCOORD3;
            };
            Varyings vert(appdata_full v) {
                Varyings o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.local = mul(_WorldToHair,mul(unity_ObjectToWorld,v.vertex)).xyz;
                o.normal = mul((float3x3)_WorldToHair,UnityObjectToWorldNormal(v.normal));
                o.uv = float2(v.texcoord.x,1.-v.texcoord.y);
                o.cavity = v.texcoord1.x;
                return o;
            }
            float4 frag(Varyings i) : SV_Target {
                float3 pigment = tex2D(_Pigment,float2(i.uv.x,1.-i.uv.y)).rgb;
                #ifndef UNITY_COLORSPACE_GAMMA
                pigment = LinearToGammaSpace(pigment);
                #endif
                float3 c = headsetHair(pigment,i.uv,i.local,normalize(i.normal),_HairView,_HairKey,_Hair.x,_Hair.y,_Hair.z);
                if (_Hair.x>1.5 && _Plume.x>0.)
                    c = headsetPlume(c,i.uv,i.local,normalize(i.normal),_HairView,_HairKey,i.cavity,_Hair.z,_Plume);
                #ifndef UNITY_COLORSPACE_GAMMA
                c = GammaToLinearSpace(c);
                #endif
                return float4(c,_Hair.w);
            }
            ENDCG
        }
    }
}
