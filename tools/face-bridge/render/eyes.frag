precision highp float;
uniform sampler2D albedo;
uniform float ink, facets, irisLight, gloss, scleraShade;
in vec2 uv;
out vec4 color;

#define POLAR atan
// IRIS_LIBRARY
void main(){
    ivec2 size=textureSize(albedo,0);
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=size.y-1-ij.y;
    color=texelFetch(albedo,ij,0);
    if(color.a<.002)return;
    vec3 c=color.rgb;
#ifdef EYEIRIS
    vec2 xy=uv*vec2(size);
    vec2 p=(xy-vec2(xy.x<512.?257.5:767.5,248.5))/vec2(80.,160.5);
    c=iris(p,vec2(0.),0.,irisLight,facets,gloss);
#elif defined(EYEWHITE)
    float v=dot(c,vec3(.213,.715,.072));
    float tint=smoothstep(.045,.107,c.r-c.b);
    vec3 milk=mix(vec3(.917,.902,.939),vec3(.93,.792,.803),tint);
    float shade=smoothstep(.56,.811,v);
    vec3 shadow=mix(vec3(.49,.427,.571),vec3(.728,.667,.766),shade);
    vec3 white=mix(shadow,milk,smoothstep(.82,.875,v));
    c=mix(c,white,scleraShade);
#else
    float outer=abs(uv.x-.5)*2.;
    float lower=smoothstep(.441,.492,uv.y);
    float value=c.r+.36*c.g;
    vec3 root=mix(vec3(.142,.018,.05),vec3(.429,.049,.072),smoothstep(.06,.491,value));
    vec3 bevel=mix(vec3(.538,.039,.069),vec3(.764,.266,.262),smoothstep(.63,1.015,value));
    vec3 lash=mix(root,bevel,smoothstep(.218,.661,value));
    vec3 water=mix(vec3(.52,.176,.205),vec3(.315,.061,.103),smoothstep(.33,.72,outer));
    c=mix(c,mix(lash,water,lower),ink);
#endif
    color.rgb=clamp(c,0.,1.);
}
