precision highp float;
uniform bool mesh;
uniform sampler2D albedo;
uniform float fringe, streaks, folds, stitches;
in vec2 uv, st;
in vec3 mm;
out vec4 color;

float bell(float x) {return exp(-x*x);}
float rangeMask(float x,float a,float b,float feather) {
    return smoothstep(a-feather,a,x)*(1.-smoothstep(b,b+feather,x));
}
float rand1(float i){return fract(sin(i*37.13+2.76)*4375.2);}
float taper(float x,float d,float width) {
    float gate=rangeMask(x,.16,.77,.17);
    float w=width*(.08+.92*gate);
    return gate*(-.26*bell(d/w)-.14*bell(d/(.26*w+.18))+.163*bell((d-w*1.22)/(.72*w)));
}
float thread(float d,float travel) {
    float stitch=1.-smoothstep(.27,.42,abs(fract(travel/5.2)-.5));
    float groove=-.17*bell(d/.82)+.068*bell((d-1.2)/.62);
    return groove+.265*bell((d-3.3)/.67)*stitch-.05*bell((d-4.)/.6)*stitch;
}
vec3 cloth(vec3 c,float fold,float sewing){
    float v=folds*fold+stitches*sewing;
    return c*(1.+min(0.,v)*vec3(1.10,1.02,.80))+max(v,0.)*vec3(.54,.51,.49);
}

void main() {
#ifdef MATCAP
    vec2 n=2.*uv-1.;
    float f=bell((n.y+.31+.11*n.x*n.x)/.134)*bell(n.x/.87);
    float secondary=bell((n.y-.34)/.32)*bell((n.x-.46)/.31);
    color=vec4(vec3(.94,.81,.67)*(f+.35*secondary)*(1.-smoothstep(.74,1.,length(n))),1.);
    return;
#else
    color=texture(albedo,st);
#endif
#if defined(SILK) || defined(TAIL) || defined(CROWN)
    vec3 c=color.rgb;
    float x=uv.x,y=uv.y;
    float strand=sin(x*67.+y*2.3)+.62*cos(x*32.+y*5.8);
#ifdef SILK
    float lane=floor(x*5.);
    float s=fract(x*5.);
    float d=y-.246;
    float weight=smoothstep(.1,.68,x);
    // Lift the original wide glow using neighboring shaft colors.
    vec3 local=mix(texture(albedo,vec2(x,.201)).rgb,texture(albedo,vec2(x,.293)).rgb,smoothstep(.201,.293,y));
    c=mix(c,local,fringe*weight*(1.-smoothstep(.020,.042,abs(d))));
    float cut=rand1(floor(x*64.));
    float offset=.0029*sin(s*5.1+lane)+.0022*sin(s*16.)+.0018*strand;
    float halfWidth=.006+.0055*cut+.0036*pow(max(0.,sin(x*402.)),6.);
    float glint=1.-smoothstep(halfWidth-.002,halfWidth+.002,abs(d+offset));
    float spark=bell((d+offset+.001)/.0038)*smoothstep(.61,.94,cut);
    c+=fringe*weight*bell(d/.032)*vec3(.073,.039,.012);
    c=mix(c,vec3(1.,.922,.79),fringe*weight*glint*(.52+.46*cut));
    c+=fringe*weight*spark*vec3(.08,.11,.20);
    c-=streaks*.023*bell((d-.05)/.024);
#else
    float wave=x+.038*sin(6.*y)+.02*cos(11.*y);
    float sliver=bell((wave-.33)/.097)+.28*bell((wave-.68)/.048);
    float arc=bell((y-.29-.072*sin(x*5.4))/.098)+.82*bell((y-.73+.043*sin(x*4.))/.121);
    float streak=.082*sliver+.005*strand+.018*sin(8.*wave);
#ifdef CROWN
    c+=streaks*.38*arc*streak;
#else
    c+=streaks*(arc*streak+.003*strand-.032*bell((y-.49)/.13)
        +.070*bell((y-.22-.038*cos(x*3.6))/.056))*vec3(1.,.93,.88);
#endif
#endif
    color.rgb=c;
#endif
#if defined(SLEEVE) || defined(CUFF)
    if(!mesh) {
        float row=clamp((uv.y*1152.-1024.)/128.,.0625,.9375);
        color=texture(albedo,vec2(uv.x,row));
        if(abs(row-.4375)<.055) color.rgb=mix(color.rgb,vec3(.35,.34,.41),.8*stitches);
        return;
    }
    float t=(uv.x*1024.-8.)/1008.;
    float a=(uv.y*1152.-8.)/1008.*6.283185;
    float side=sign(mm.x);
    float x=abs(mm.x);
    float f=0.,s=0.;
#ifdef SLEEVE
    float row=46.*t;
    float u=(x-105.)/136.;
    float y=mm.y-1327.;
    float front=smoothstep(-.15,.48,cos(a));
    f+=taper(u,y+55.-77.*u+22.*u*u+5.*side,4.2);
    f+=.68*taper((x-151.)/105.,y+62.-30.*u+4.*side,2.4);
    f+=.64*taper((245.-x)/60.,y-28.+38.*(1.-u)+4.*side,2.1);
    f*=.70+.30*front;
    f+=.54*taper((cos(a)+.27)/1.4,x-226.-7.2*sin(2.*a+.43),4.);
    float seam=5.8*(row-16.);
    s+=thread(-seam-5.1,70.*a);
    s+=.82*thread((row-4.71)*13.,58.*a);
    s+=.68*thread((a-2.657)*66.,x)*rangeMask(row,5.,14.,.75);
    s+=.8*thread((a-4.68)*66.,x)*rangeMask(row,5.,14.,.75);
    f*=rangeMask(row,4.,20.,2.);
#else
    float row=17.*t;
    float u=(x-278.)/72.;
    float y=mm.y-1326.;
    f+=taper(u,y+39.-30.*u+7.*side,4.9);
    f+=.64*taper((x-302.)/61.,y-8.+34.*(1.-u)+4.*side,2.4);
    f+=.42*taper(u,y-35.+18.*u,4.8);
    f*=rangeMask(row,3.,9.,1.);
    s+=thread((row-4.4)*6.,a*76.);
    s+=thread((8.9-row)*7.,a*70.);
#endif
    color.rgb=cloth(color.rgb,f,s);
#endif
#if defined(TOP) || defined(DENIM)
    if(!mesh) return;
    float x=abs(mm.x),y=mm.y,side=sign(mm.x);
    float f=0.,s=0.;
#ifdef TOP
    float u=(x-68.)/69.;
    f+=.52*taper((x-80.)/64.,y-1278.+37.*u-10.*u*u+2.*side,2.5);
    f+=.33*taper((x-87.)/56.,y-1292.+32.*u,1.45);
    f+=taper(u,y-1180.-19.*u+5.*u*u,2.7);
    s+=.75*thread(x-9.,y)*rangeMask(y,1130.,1315.,12.);
    s+=.62*thread(y-1309.+.094*x,x)*rangeMask(x,14.,116.,9.);
    s+=.52*thread(y-1169.+.0012*x*x,x)*rangeMask(x,16.,114.,8.);
    float front=smoothstep(35.,87.,mm.z);
    f*=front;s*=front;
#else
    float u=(x-62.)/102.;
    f+=.55*taper(u,y-884.-16.*u+4.*side,3.3);
    f+=.61*taper(u,y-893.-20.*u+3.*side,2.1);
    f+=.58*taper(u,y-928.+29.*u,3.7);
    s+=.53*thread(y-864.-.055*x,x)*rangeMask(x,47.,153.,10.);
    s+=.62*thread(x-12.-.14*(y-909.),y)*rangeMask(y,904.,970.,5.);
    f*=smoothstep(40.,90.,mm.z);
    s*=smoothstep(30.,91.,abs(mm.z));
#endif
    color.rgb=cloth(color.rgb,f,s);
#endif
}
