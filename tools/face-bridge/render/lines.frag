precision highp float;
uniform sampler2D albedo;
uniform bool mesh;
uniform float warm, jaw, ear, tip, cheeks, nose, lip, neckShade, hair, lanes, band, chin;
in vec2 uv,st;
in vec3 mm;
out vec4 color;

float spot(vec2 v){return exp(-dot(v,v));}
float ramp(float a,float b,float v){return smoothstep(a,b,v);}
float hash(float i){return fract(sin(i*51.67+1.7)*4183.31);}
float segment(vec2 p,vec2 a,vec2 b,float w){
    vec2 d=b-a;
    float u=clamp(dot(p-a,d)/dot(d,d),0.,1.);
    return 1.-ramp(w*.35,w+.48,length(p-a-u*d));
}

void main(){
    ivec2 size=textureSize(albedo,0);
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=size.y-1-ij.y;
    color=texelFetch(albedo,ij,0);
    vec2 px=uv*1024.;
    float x=abs(px.x-512.),y=px.y;
    vec3 c=color.rgb;
#ifdef CONTOUR
    // Preserve the existing eye and oral aperture masks.
    float rim=ramp(613.,787.,y)*ramp(150.,260.,x);
    float lower=ramp(800.,899.,y);
    float taper=1.-ramp(18.,145.,x);
    float ears=(1.-ramp(110.,161.,y))*ramp(280.,363.,x);
    float gain=mix(1.,jaw,max(lower,rim));
    gain=mix(gain,tip,lower*taper);
    color.rgb*=mix(gain,ear,ears);
#elif defined(PORTRAIT)
    if(y<160. && x>285.){
        float fold=ramp(.07,.32,c.r-c.g);
        c=mix(c,vec3(.88,.69,.66),fold*.29*(1.-warm));
    }
    if(y<604.){color.rgb=c;return;}
    vec3 skin=texelFetch(albedo,ivec2(512,736),0).rgb;
    vec2 p=vec2(px.x-512.,y-680.);
    float blush=spot(vec2((x-172.)/83.,(y-660.)/49.));
    float lifted=spot(vec2((x-153.)/54.,(y-636.)/26.))*ramp(616.,627.,y);
    c=mix(c,skin,cheeks*blush);
    c=mix(c,vec3(1.,.48,.49),.151*warm*lifted);
    // Replace the stock vertical nose accent inside a small feathered island.
    float zone=1.-ramp(.67,1.14,length(p/vec2(17.,26.)));
    vec3 n=mix(skin,vec3(.99,.67,.59),.17*spot(p/vec2(10.,13.)));
    vec2 q=vec2(p.x*(1.-2.*warm),p.y*(1.36-.27*warm));
    float height=ramp(-7.,-4.,q.y)*(1.-ramp(10.,13.,q.y));
    float triangle=ramp(-2.,.9,q.x+.21*q.y+1.5)*(1.-ramp(6.2,9.,q.x+abs(q.y-3.)*.72))*height;
    n=mix(n,mix(vec3(.69,.47,.48),vec3(.67,.38,.3),warm),triangle*.77);
    n=mix(n,vec3(1.,.995,.94),spot((q-vec2(-2.,-3.))/vec2(2.8,3.4)));
    c=mix(c,n,nose*zone);
    // Follow the UV edge of the deforming lips, keeping the oral cavity separate.
    vec2 m=vec2(x,y-778.);
    float zoneLip=(1.-ramp(4.,10.,abs(m.y)))*(1.-ramp(63.,71.,x));
    float ink=ramp(.35,.53,skin.g-c.g+.07);
    float thin=1.-ramp(.38,1.89,abs(m.y+.46+.00046*x*x));
    float end=1.-ramp(36.+warm*14.,45.+warm*16.,x);
    vec3 pigment=mix(vec3(.31,.15,.15),vec3(.39,.16,.12),warm);
    vec3 mouth=mix(skin,pigment,ink*end*(thin*.83+.13));
    c=mix(c,mouth,lip*zoneLip);
    float corner=segment(m,vec2(35.+warm*14.,-1.),vec2(44.+warm*16.,-2.55),1.35);
    c=mix(c,pigment,corner*.87*lip);
    float edge=spot(vec2(x/22.,(m.y-9.)/3.));
    c=mix(c,vec3(.83,.49,.43),edge*lip*(.09+.12*warm));
    float gleam=spot(vec2((p.x+6.)/6.,(m.y-6.)/1.9));
    c=mix(c,vec3(1.,1.,.96),gleam*lip*(.28+.61*warm));
    color.rgb=c;
#elif defined(NECK)
    if(!mesh || color.a<.98 || uv.y>.2)return;
    float side=abs(mm.x);
    float d=mm.y-chin+.31*mm.x;
    float mask=(1.-ramp(42.,64.,side))*ramp(-44.,-12.,mm.z)*ramp(-57.,-24.,d)*(1.-ramp(38.,72.,d));
    float shadow=ramp(-22.,-20.5,d);
    vec3 tint=mix(vec3(.68,.48,.5),vec3(.79,.486,.43),warm);
    c=mix(c,c*vec3(.94,.93,1.),.28*mask*neckShade);
    color.rgb=mix(c,tint,shadow*mask*neckShade*.72);
#elif defined(STRANDS)
    // A few tapered, broken strokes per ribbon, with a clear highlight band.
    float u=fract(uv.x*lanes);
    float lane=floor(uv.x*lanes);
    float light=0.,ink=0.;
    for(int i=0;i<5;i++){
        float seed=lane*10.+float(i);
        float a=hash(seed+1.),b=hash(seed+47.);
        float t=(uv.y-.06-.47*a)/(.27+.38*b);
        float stroke=ramp(0.,.28,t)*(1.-ramp(.6,1.,t));
        float mid=(float(i)+.19+.64*b)*.2+.033*sin(uv.y*5.+seed);
        float d=(u-mid)*float(size.x)/lanes;
        ink+=stroke*(.56+.44*a)*(1.-ramp(.13,1.15,abs(d)));
        light+=stroke*(1.-ramp(.2,1.45,abs(d-1.55)));
    }
    float gloss=ramp(.017,.079,abs(uv.y-band));
    vec2 du=vec2(2./float(size.x),0.);
    vec3 neighbor=(texture(albedo,uv+du).rgb+texture(albedo,uv-du).rgb)*.5;
    c=mix(c,max(c,neighbor),.32*gloss*ramp(.01,.06,u)*(1.-ramp(.94,.99,u)));
    color.rgb=mix(c,mix(vec3(.23,.091,.16),vec3(.4,.2,.116),warm),hair*gloss*ink)
               +.04*light*hair*gloss;
#endif
}
