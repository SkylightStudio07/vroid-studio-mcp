Shader "Hidden/Skylight/VertexSilk"
{
    SubShader
    {
        Pass
        {
            ZWrite Off ZTest Equal Cull Back
            Blend OneMinusDstColor One
            ColorMask RGB
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            #include "UnityCG.cginc"
            float3 _Key, _View, _HeadUp;
            float4 _Silk;
            struct Varyings {
                float4 pos : SV_POSITION;
                float3 world : TEXCOORD0;
                float3 normal : TEXCOORD1;
                float2 uv : TEXCOORD2;
            };
            Varyings vert(appdata_base v) {
                Varyings o;
                o.pos=UnityObjectToClipPos(v.vertex);
                o.world=mul(unity_ObjectToWorld,v.vertex).xyz;
                o.normal=UnityObjectToWorldNormal(v.normal);
                o.uv=v.texcoord.xy;
                return o;
            }
            float4 frag(Varyings i) : SV_Target {
                // Follow V along the skinned surface even when the VRM has no tangents.
                float3 t=ddy(i.world)*ddx(i.uv.x)-ddx(i.world)*ddy(i.uv.x);
                // Project the face derivative onto the smooth shading plane.
                float3 n=normalize(i.normal);
                t-=n*dot(t,n);
                float length2=dot(t,t);
                t*=rsqrt(max(length2,1e-24));
                if (dot(t,_HeadUp)<0) t=-t;
                float3 v=unity_OrthoParams.w>.5 ? _View : normalize(_WorldSpaceCameraPos-i.world);
                float3 h=normalize(_Key+v+float3(0,.00001,0));
                float u=i.uv.x*_Silk.w;
                float aa=1-smoothstep(.035,.19,fwidth(u));
                float fiber=sin(49*u+1.4*sin(16*u));
                float cuts=smoothstep(-.48,.37,fiber+.42*sin(93*u));
                float grain=.5+.5*cos(131*u);
                float shift=aa*(.012*fiber+.019*sin(13*u)+.006*grain);
                float arc=dot(t,h)+shift;
                float band=abs(arc+.058);
                float width=_Silk.y*(.78+.25*cuts);
                float feather=max(.058,.5*fwidth(arc));
                float primary=1-smoothstep(width,width+feather,band);
                float broad=exp(-band*band*62.);
                float second=exp(-pow(abs(arc-.112)*16.,2.));
                float face=smoothstep(.06,.78,dot(n,h))*smoothstep(.02,.45,dot(n,v));
                float gate=face*smoothstep(-.32,.42,dot(n,_Key))*step(1e-23,length2);
                float broken=lerp(.58,.36+.39*cuts+.07*grain,aa);
                float3 champagne=float3(1,.902,.737);
                float3 ice=float3(.56,.84,1.);
                float3 shine=champagne*(.72*primary*broken+.21*broad)+ice*second*_Silk.z*(.3+.55*broken);
                return float4(saturate(shine*gate*_Silk.x),1);
            }
            ENDCG
        }
    }
}
