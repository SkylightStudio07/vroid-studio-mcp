precision highp float;
uniform sampler2D albedo;
uniform float jaw, center, tip, endV;
in vec2 uv;
out vec4 color;
void main(){
#ifdef PENFACE
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=textureSize(albedo,0).y-1-ij.y;
    color=texelFetch(albedo,ij,0);
    // Preserve the source eye sockets, suppress central folds on the nose and lips.
    float x=abs(uv.x-.5);
    float lower=smoothstep(.59,.65,uv.y)*(1.-smoothstep(.9,.95,uv.y));
    float middle=(1.-smoothstep(.025,.104,x))*(1.-smoothstep(.789,.844,uv.y));
    float chin=(1.-smoothstep(.012,.087,x))*smoothstep(.824,.869,uv.y);
    float width=mix(jaw,center,middle)*(1.-.12*chin);
    color.g*=mix(1.,width,lower);
#else
    float v=uv.y/endV;
    float taper=mix(1.,tip,smoothstep(.65,1.,v));
    float root=.76+.24*smoothstep(.02,.30,v);
    color=vec4(vec3(taper*root),1.);
#endif
}
