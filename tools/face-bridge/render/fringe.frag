precision highp float;
uniform sampler2D albedo, cleanSkin;
uniform float staticShade;
out vec4 color;
void main() {
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=textureSize(albedo,0).y-1-ij.y;
    color=texelFetch(albedo,ij,0);
    float x=abs(float(ij.x)-511.5), y=float(ij.y)+.5;
#ifdef FRINGESKIN
    vec3 clean=texelFetch(cleanSkin,ij,0).rgb;
    float forehead=(1.-smoothstep(504.,532.,y))*(1.-smoothstep(290.,360.,x));
    color.rgb=mix(color.rgb,clean,forehead*(1.-staticShade));
    // The old hook was painted on skin. The new hook follows the lash mesh.
    if(x>66. && x<128. && y>=508. && y<575. && clean.g<.872 && clean.r-clean.g>.11) {
        vec2 offset=(vec2(x,y)-vec2(88.,560.))/vec2(19.,13.);
        float flush=exp(-.78*dot(offset,offset));
        color.rgb=(vec3(250.,225.,215.)-flush*vec3(3.,28.,21.))/255.;
    }
#else
    // Separate the old fold from the opaque lash root. Keep the lower rim intact.
    float u=x+512.;
    float cut=52.+.00136*(u-717.)*(u-717.);
    cut=mix(cut,77.+.13*(u-850.),smoothstep(803.,865.,u));
    if (u>577. && y<96.) {
        cut+=5.*(1.-smoothstep(603.,642.,u));
        float band=smoothstep(cut-1.,cut+1.,y);
        float span=smoothstep(577.,600.,u)*(1.-smoothstep(877.,901.,u));
        float fill=1.-smoothstep(cut+1.,max(cut+3.,94.),y);
        color.rgb=mix(color.rgb,vec3(.51,.054,.083),fill*span);
        color.a=mix(color.a,1.,span*fill)*band;
        if(u>902.)color.a*=1.-smoothstep(902.,924.,u);
        if(u<620.)color.a*=smoothstep(581.,600.,u);
    }
    if(y>109. && y<118.)color.a*=1.-.33*smoothstep(109.,117.,y);
    if(y>180. && y<242.) {
        if(ij.x<320) color=vec4(mix(vec3(.355,.038,.069),vec3(.50,.058,.093),smoothstep(64.,161.,float(ij.x))),1.);
        else if(ij.x<640) color=vec4(.615,.314,.309,.91);
        else color=vec4(.397,.045,.091,smoothstep(703.,743.,float(ij.x)));
    }
#endif
}
