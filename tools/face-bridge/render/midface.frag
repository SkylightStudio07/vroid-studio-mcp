precision highp float;
uniform sampler2D albedo;
in vec2 uv;
out vec4 color;

float spot(vec2 v) { return exp(-dot(v,v)); }
void main() {
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=1023-ij.y;
    color=texelFetch(albedo,ij,0);
    vec2 p=uv*1024.-vec2(512.,680.);
    if(abs(p.x)>240. || p.y< -72. || p.y>50.) return;

    // Recover the local skin gradient on both sides of the old triangle.
    float mask=1.-smoothstep(.60,1.,length(p/vec2(26.,35.)));
    vec3 skin=mix(texelFetch(albedo,ivec2(485,ij.y),0).rgb,
                  texelFetch(albedo,ivec2(538,ij.y),0).rgb,clamp(.5+p.x/53.,0.,1.));
    float t=clamp((p.y+9.)/20.,0.,1.);
    float bend=p.x+2.6-10.*(t-.5)*(t-.5);
    float wash=spot(vec2((p.x+1.2)/6.5,p.y/11.8));
    float stroke=spot(vec2(bend/2.35,(p.y-4.)/6.1));
    float glint=spot((p-vec2(1.3,-4.))/vec2(1.7,3.3));
    vec3 mark=skin-vec3(.025,.118,.103)*wash-vec3(.14,.185,.165)*stroke;
    mark+=vec3(.02,.064,.056)*glint;
    color.rgb=mix(color.rgb,mark,mask);
    // Lift the blush a few texels, fading out before the eye and oral masks.
    float cheek=1.-smoothstep(.32,1.,length(vec2((abs(p.x)-151.)/88.,(p.y+20.)/49.)));
    color.rgb=mix(color.rgb,texelFetch(albedo,ij+ivec2(0,9),0).rgb,.68*cheek);
}
