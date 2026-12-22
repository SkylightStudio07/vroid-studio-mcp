precision highp float;
uniform sampler2D albedo;
uniform bool mesh;
uniform float wetLine, warmth;
in vec3 mm;
in vec2 uv;
out vec4 color;

void main(){
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=textureSize(albedo,0).y-1-ij.y;
    color=texelFetch(albedo,ij,0);
    if(color.a<.002)return;
#ifdef LIDSKIN
    if(!mesh||mm.z<35.)return;
    float x=abs(mm.x), y=mm.y-1510.;
    float corner=length((vec2(x,y)-vec2(23.,-6.))/vec2(9.,7.));
    float fold=length(vec2((x-42.)/24.,(y-9.-.113*(x-42.))/4.));
    color.rgb*=1.-warmth*(vec3(.012,.18,.135)*(1.-smoothstep(.07,1.,corner))
                       +vec3(.017,.099,.082)*(1.-smoothstep(.06,1.,fold)));
#else
    float x=abs(uv.x*1024.-512.), y=uv.y*256.;
    if(y<118.){
        float root=smoothstep(55.,108.,y);
        color.rgb=mix(color.rgb,vec3(.217,.028,.071),.55*root);
    }else{
        float t=(x-55.)/330.;
        float rim=1.-smoothstep(.3,3.,abs(y-122.-3.*sin(t*3.14)));
        float glint=1.-smoothstep(.12,1.,min(abs(t-.37)/.117,abs(t-.71)/.052));
        float mask=smoothstep(.03,.15,t)*(1.-smoothstep(.87,.96,t));
        color.rgb=mix(color.rgb,vec3(1.,.84,.815),wetLine*mask*rim*(.26+.74*glint));
    }
#endif
}
