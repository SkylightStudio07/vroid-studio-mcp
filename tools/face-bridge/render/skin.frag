#version 300 es
precision highp float;
precision highp int;
uniform int pass;
uniform highp sampler2D albedo, hairDepth;
uniform vec3 skinTone, flush, shadow;
uniform float skinMix, rouge, nose, fringeShade, softness;
in vec2 uv, lightUV;
in vec3 point;
out vec4 color;

float fringe() {
    float coverage = 0.;
    for (int i=-2;i<=2;i++) for (int j=-2;j<=2;j++) {
        float depth = texture(hairDepth,lightUV+vec2(i,j)*softness/1024.).r;
        coverage += step(depth,.5-point.z*2.5-.004);
    }
    return coverage/25.;
}

void main() {
    if (pass==0) return;
    vec4 base = texture(albedo,uv);
    color = base;
    if (pass==1) return;
    vec2 mm = point.xy*1000.;
    float face = smoothstep(-.036,-.015,point.z)*(1.-smoothstep(70.,98.,abs(mm.x)));
    // Keep the original lip and brow pigments, even on a lightly colored complexion.
    face *= smoothstep(.55,.82,base.r)*smoothstep(.38,.68,base.g);
    vec3 skin = mix(base.rgb,skinTone/255.,skinMix*smoothstep(.72,.9,base.g));
    vec2 cheek = (vec2(abs(mm.x),mm.y)-vec2(49.,-25.))/vec2(19.,9.);
    float blush = exp(-dot(cheek,cheek));
    skin = mix(skin,flush/255.,rouge*blush);
    vec2 tip = (mm-vec2(-1.,-36.))/vec2(1.25,2.2);
    float wedge = 1.-smoothstep(.62,1.,abs(tip.x+.34*tip.y)+abs(tip.y)*.78);
    skin = mix(skin,shadow*vec3(.79,.86,.72)/255.,wedge*nose);
    skin += .06*nose*exp(-dot(tip-vec2(.85,-.32),tip-vec2(.85,-.32))*4.);
    float occlusion = fringe()*smoothstep(-8.,7.,mm.y);
    vec3 warm = mix(shadow,flush,.25)*vec3(1.035,1.,.96);
    skin *= mix(vec3(1.),warm/max(skinTone,vec3(1.)),occlusion*fringeShade);
    color = vec4(mix(base.rgb,skin,face),base.a);
}
