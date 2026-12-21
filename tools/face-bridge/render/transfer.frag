precision highp float;
uniform sampler2D albedo;
uniform vec3 tones[5], levels;
uniform float strength, contrast, surface;
in vec2 st;
out vec4 color;

float bell(float x){return exp(-x*x);}

void main(){
#ifdef REFLECTION
    vec2 n=st*2.-1.;
    float y=n.y+.32+.14*n.x*n.x;
    float spec=bell(y/.15)*bell(n.x/.78);
    if(surface==1.) spec=.78*bell((y-.05)/.31)*bell((n.x+.19)/.68);
    if(surface==2.) spec=bell((y-.13+.18*n.x)/.134)*bell((n.x+.17)/.54)+.68*bell((n.x-.65)/.083)*bell(n.y/.64);
    if(surface==3.) spec=bell((y-.29-.45*n.x)/.15)+.91*bell((y-.78-.42*n.x)/.11);
    color=vec4(spec*(1.-smoothstep(.78,.99,length(n)))*vec3(.94,.95,1.),1.);
#else
    vec4 base=texture(albedo,st);
    vec3 c=base.rgb*255.;
    float l=dot(c,vec3(.2126,.7152,.0722));
    float unit=clamp((l-levels.y)/max(l>levels.y?levels.z-levels.y:levels.y-levels.x,4.),-1.,1.);
    float x=2.+2.*unit;
    int i=min(3,int(x));
    vec3 pigment=mix(tones[i],tones[i+1],x-float(i));
    // Preserve the identity of darker trim, linework and bright mixed-atlas hardware.
    float amount=smoothstep(5.,17.,l);
    if(surface!=0. && surface!=3.) amount*=1.-smoothstep(92.,139.,l);
    float targetL=dot(tones[2],vec3(.2126,.7152,.0722));
    float delta=clamp(targetL-levels.y,-16.,16.);
    float slope=clamp(contrast*.29,.1,.42);
    vec3 mapped=c+delta+(l-levels.y)*slope;
    float chroma=surface==0.?.67:.29;
    mapped=mix(mapped,pigment,chroma);
    if(surface==0.) {
        float glint=smoothstep(levels.y+16.,levels.y+44.,l);
        mapped=mix(mapped,tones[4]+vec3(7.,1.,1.),glint*.82);
        mapped+=vec3(3.,0.,1.)*unit;
    }
    // Reserve headroom for view-dependent reflections on dark equipment.
    if(surface==1.) mapped-=min(c*.32,vec3(13.));
    if(surface==2.) mapped-=min(c*.51,vec3(19.));
    if(surface==3.) mapped=mix(c*.73,tones[4],smoothstep(198.,252.,l)*.80);
    vec3 limit=surface==0.?vec3(32.,25.,20.):vec3(surface==3.?51.:18.);
    color=vec4(clamp(c+clamp(mapped-c,-limit,limit)*strength*amount,0.,255.)/255.,base.a);
#endif
}
