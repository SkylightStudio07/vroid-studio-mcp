precision highp float;
uniform sampler2D albedo;
uniform bool mesh;
uniform float band, width, sweep, breaks, highlight, contact;
uniform vec3 glint;
in vec2 uv;
in vec3 mm;
out vec4 color;

float noise1(float x){return fract(sin(x*27.71+9.83)*4375.54);}
float bell(float x){return exp(-x*x);}

void main(){
    ivec2 p=ivec2(gl_FragCoord.xy);
    p.y=textureSize(albedo,0).y-1-p.y;
    color=texelFetch(albedo,p,0);
#ifdef PONYTAIL
    float wave=uv.x*12.+.22*sin(uv.y*19.+uv.x*4.);
    float a=noise1(floor(wave));
    float d=uv.y-.26-.038*cos(uv.x*5.6)-.017*a;
    float streak=bell((fract(wave)-.5)/.29);
    float sheen=bell(d/.059)*(.12+.38*streak*a)+.25*bell(d/.014)*streak;
    color.rgb=mix(color.rgb,glint,highlight*sheen);
    color.rgb*=1.-vec3(.026,.06,.061)*highlight*smoothstep(.42,.89,uv.y);
#elif defined(GLINTS)
    float lane=floor(uv.x*5.);
    float u=fract(uv.x*5.);
    float y=uv.y-band;
    float strength=highlight*smoothstep(.12,.73,uv.x);
    float t=uv.x*49.+.34*sin(uv.x*91.);
    float cut=noise1(floor(t));
    float bend=sweep*(u-.55)+.005*sin(5.*u+lane*1.61);
    float tooth=1.-abs(2.*fract(t)-1.);
    float d=y-bend+breaks*(.008*(cut-.5)+.006*tooth);
    float w=width*mix(.95,.43+.58*cut+.36*tooth*tooth,breaks);
    float weight=mix(1.,smoothstep(.09,.47,cut),breaks);
    float edge=mix(.014,.0015,breaks);
    float shine=1.-smoothstep(w-edge,w+edge,abs(d));
    // Reconstruct the shaft beneath the original band from the same strand.
    vec3 shaft=mix(texture(albedo,vec2(uv.x,band-.046)).rgb,
                   texture(albedo,vec2(uv.x,band+.046)).rgb,smoothstep(-.046,.046,y));
    vec3 c=mix(color.rgb,shaft,strength*(1.-smoothstep(.025,.043,abs(y))));
    c=mix(c,min(c,shaft),.84*(1.-breaks)*strength*bell((y+.123)/.031));
    c+=vec3(.038,.017,.008)*strength*bell(d/.026);
    c=mix(c,glint,strength*shine*weight*(.76+.21*cut));
    c+=vec3(.017,.029,.047)*strength*bell(d/.003)*smoothstep(.76,.93,cut);
    color.rgb=c*(1.-vec3(.053,.085,.077)*highlight*smoothstep(.375,.57,uv.y));
#else
#ifdef PALETTE
    float amount=clamp((mod(float(p.y)+.5,16.)-3.)/10.,0.,1.);
#else
    float amount=mesh?clamp(mm.x*.001,0.,1.):0.;
#endif
    float shade=mix(amount,smoothstep(.015,.83,amount),.53)*contact;
    color.rgb*=1.-vec3(.60,.65,.51)*shade;
#endif
}
