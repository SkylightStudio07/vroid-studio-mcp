precision highp float;
uniform sampler2D albedo;
uniform bool mesh;
uniform float irisGradient, irisDarkShare, lidContrast, cheekRed, skinSpread, eyeY;
uniform float glintSpan, glintContrast, strandContrast;
uniform float fabricContrast, fabricDetail, armorContrast, armorDetail;
in vec2 uv,st;
in vec3 mm;
out vec4 color;

float bell(float t){ return exp(-t*t); }
float value(vec3 c){ return dot(c,vec3(.213,.715,.072)); }

void main(){
    ivec2 size=textureSize(albedo,0);
    ivec2 p=ivec2(gl_FragCoord.xy);
    p.y=size.y-1-p.y;
    color=texelFetch(albedo,p,0);
    if(color.a<.01) return;
    vec3 c=color.rgb;
#ifdef IRISINK
    vec2 d=(vec2(fract(uv.x*2.)-.5,uv.y-.485))/vec2(.156,.313);
    float shade=1.-smoothstep(-.52,.43,d.y);
    float ring=smoothstep(.71,.94,length(d));
    float glint=smoothstep(.885,.966,min(c.r,min(c.g,c.b)));
    c*=1.-(1.-glint)*(.29*shade*irisGradient+.105*ring*irisDarkShare);
    c*=1.-vec3(.07,.09,.015)*bell((d.y-.46)/.31)*irisGradient;
    // The stock pin light is hidden by the upper lash at rest.
    float spark=length((d-vec2(-.31,.075))*vec2(1.,1.4));
    c=mix(c,vec3(1.,.985,.99),lidContrast*(1.-smoothstep(.044,.096,spark)));
#elif defined(SKININK)
    if(!mesh || p.y>=675) return;
    float front=smoothstep(14.,49.,mm.z);
    float dy=mm.y-eyeY;
    float blush=bell((abs(mm.x)-46.)/20.)*bell((dy+31.)/12.)*smoothstep(610.,629.,float(p.y))*(1.-smoothstep(654.,674.,float(p.y)));
    c=mix(c,vec3(1.,.36,.36),blush*front*cheekRed*.31);
    float limit=469.+48.*(1.-smoothstep(23.,56.,abs(float(p.x)-512.)));
    float shade=smoothstep(.04,.85,st.x)*smoothstep(1.,16.,dy)*front*(1.-smoothstep(limit-24.,limit,float(p.y)));
    c*=1.-vec3(.135,.18,.118)*shade*(lidContrast+skinSpread);
#elif defined(HAIRINK)
    float u=fract(uv.x*float(size.x)/180.);
    float lane=abs(u-.5)*2.;
    float sheen=0.;
    if(size.x==900){
        float w=.012+.014*glintSpan;
        sheen=max(bell((uv.y-.124)/w),bell((uv.y-.213)/w));
    }
    float stroke=pow(.5+.5*cos(38.*u+1.7*sin(16.*u+uv.y*3.)),12.)*bell((uv.y-.54)/.31);
    float depth=(size.x==900?.112:.14)*glintContrast+.068*strandContrast*(stroke+pow(lane,4.));
    c*=1.-depth*(1.-.74*sheen);
#else
    // Only full-resolution fabric maps have spatially adjacent texels.
    float gain=fabricContrast, detail=fabricDetail, pivot=.195;
#ifdef ARMORINK
    gain=armorContrast;
    detail=armorDetail;
    pivot=.11;
#endif
    float v=value(c);
    float edge=0.;
    if(size.x>256){
        for(int n=0;n<4;n++){
            ivec2 offset=ivec2(n==0?2:n==1?-2:0,n==2?2:n==3?-2:0);
            vec4 s=texelFetch(albedo,clamp(p+offset,ivec2(0),size-1),0);
            edge+=s.a*(v-value(s.rgb))*.25;
        }
    }
    c*=1.+.23*gain*clamp((v-pivot)/pivot,-.63,1.)+detail*clamp(1.6*edge,-.14,.14);
#ifdef FABRICINK
    c*=1.-vec3(.125,.09,.06)*gain;
    c*=1.+detail*.18*clamp((v-pivot)/pivot,-.6,.8);
#else
    c+=detail*.062*smoothstep(.104,.24,v);
#endif
#endif
    color.rgb=clamp(c,0.,1.);
}
