precision highp float;
uniform sampler2D albedo;
uniform bool mesh;
uniform float rose,lip,sheen;
in vec3 mm;
in vec2 uv;
out vec4 color;

float bell(float x){return exp(-x*x);}
float pool(vec2 p){return exp(-dot(p,p));}
void main(){
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=textureSize(albedo,0).y-1-ij.y;
    color=texelFetch(albedo,ij,0);
    if(color.a<.002)return;
    vec3 c=color.rgb;
#ifdef SILKSKIN
    if(!mesh)return;
    vec3 p=mm-vec3(0.,1510.,0.);
    float x=abs(p.x);
    float ear=smoothstep(83.,98.,x)*(1.-smoothstep(10.,24.,p.z))*
        (1.-smoothstep(17.,34.,abs(p.y+13.)));
    float warm=.57+.43*pool(vec2((x-97.)/8.,(p.y+17.)/12.));
    c*=1.-rose*ear*warm*vec3(.01,.213,.156);
    if(p.z>32. && p.y< -15.){
        float cheek=pool(vec2((x-46.)/22.,(p.y+23.-.13*(x-46.))/9.5))*
            (1.-smoothstep(-20.,-15.,p.y))*smoothstep(33.,48.,p.z);
        c=mix(c,vec3(.986,.479,.481),rose*.36*cheek);
        float under=pool(vec2(x/4.,(p.y+38.)/2.6));
        float tip=pool(vec2((p.x+.52)/.89,(p.y+34.8)/.78));
        c*=1.-rose*under*vec3(.025,.077,.061);
        c=mix(c,vec3(1.,.98,.932),.49*tip);
        // Anchor lip color to the moving skin, not the open mouth.
        vec2 mouth=uv*1024.-vec2(512.,778.);
        float tint=pool(mouth/vec2(47.,6.4));
        float glint=pool((mouth-vec2(-5.,6.2))/vec2(11.,1.42));
        c*=1.-lip*tint*vec3(.012,.183,.128);
        c=mix(c,vec3(1.,.967,.917),lip*.86*glint);
    }
#else
    float u=uv.x;
    float v=uv.y;
    float lock=fract(u*5.);
    float fibers=sin(83.*u+4.*sin(21.*u))*.5+.5;
    float shards=smoothstep(.29,.73,fibers+.19*sin(284.*u));
    float grain=sin(526.*u+2.*sin(56.*u))*.5+.5;
#ifdef SILKCROWN
    float center=.209+.019*pow(abs(2.*lock-1.),2.)+.003*sin(82.*u);
    float band=bell((v-.211)/.029);
    vec3 base=mix(texture(albedo,vec2(u,.165)).rgb,texture(albedo,vec2(u,.265)).rgb,
                  clamp((v-.165)*10.,0.,1.));
    c=mix(c,base,sheen*.91*(1.-smoothstep(.02,.054,abs(v-.211))));
    float cut=abs(v-center)/(.004+.007*shards+.002*grain);
    float glint=(1.-smoothstep(.46,1.13,cut))*(.16+.52*shards);
    float gate=smoothstep(.02,.17,lock)*(1.-smoothstep(.83,.98,lock));
    c=mix(c,vec3(.985,.948,.876),sheen*glint*gate);
    c-=vec3(.019,.018,.014)*band*sheen;
    float blue=smoothstep(.009,.10,c.b-c.r);
    c=mix(c,vec3(c.g+.04,c.g+.008,c.g-.014),blue*sheen*.83);
#else
    float arc=v-.4-.046*cos(5.*u);
#ifdef SILKPLAIT
    arc=v-.37-.066*cos(4.9*u);
#endif
    float streak=bell(arc/.048)*(.1+.24*shards+.09*grain);
    c=mix(c,vec3(1.,.965,.868),sheen*streak);
#endif
    c*=1.-sheen*vec3(.027,.027,.022)*(1.-grain)*(.5+.5*fibers);
#endif
    color.rgb=clamp(c,0.,1.);
}
