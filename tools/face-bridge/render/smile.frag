precision highp float;
uniform sampler2D albedo;
out vec4 color;

void main() {
    ivec2 ij=ivec2(gl_FragCoord.xy);
    ij.y=1023-ij.y;
    color=texelFetch(albedo,ij,0);
    float x=float(ij.x)-511.5;
    float y=float(ij.y)-777.;
    if(abs(x)>69. || abs(y)>17.) return;
    // Leave the oral cavity intact. Break the painted stroke on the quieter side.
    vec3 skin=mix(texelFetch(albedo,ivec2(ij.x,760),0).rgb,
                  texelFetch(albedo,ivec2(ij.x,794),0).rgb,.5+y/34.);
    float gap=exp(-pow(abs(x+21.)/16.,2.));
    float fade=1.-smoothstep(57.,69.,abs(x));
    float light=mix(.48,.025,smoothstep(-26.,55.,x))+.49*gap;
    float amount=mix(light,.62,smoothstep(1.,5.,abs(y)));
    color.rgb=mix(color.rgb,skin,amount*fade*(1.-smoothstep(11.,17.,abs(y))));
}
