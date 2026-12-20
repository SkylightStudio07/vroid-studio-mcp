#version 300 es
precision highp float;
uniform vec2 size;
uniform bool isEye;
uniform vec3 honey, sand, plum, ink, rim;
uniform float radius, pupilWidth, pupilHeight, pupilY, ringWidth, glint;
out vec4 color;

float cover(float d) {
    float w = max(fwidth(d)*.65,.00001);
    return 1.-smoothstep(-w,w,d);
}

vec4 iris(vec2 uv) {
    float x = (abs(uv.x-.5)-.247)/radius;
    float y = (uv.y-.51)/.295;
    // Blunt lower corners and a darker outside edge under the upper lid.
    float edge = max(pow(pow(abs(x),5.)+pow(abs(y),5.),.2)+.077*y+.10*max(0.,-y),
                     abs(x)+.42*max(y-.33,0.)+.036);
    float border = 1.-ringWidth-.05*(1.-smoothstep(-.3,.16,y))+.045*smoothstep(.1,.55,y);
    vec3 pigment = mix(honey,sand,smoothstep(.58,border,edge));
    pigment += vec3(4.,5.,7.)*smoothstep(.1,.42,y);
    pigment = mix(pigment,vec3(149.,110.,118.),.74*(1.-smoothstep(-.25,.06,y-.24*x*x)));
    pigment = mix(pigment,plum,.83*(1.-smoothstep(-.38,-.29,y-.12*x*x)));
    pigment = mix(pigment,mix(ink,rim,smoothstep(-.12,.45,y)),cover(border-edge));
    vec2 p = vec2((x+.098)/pupilWidth,(uv.y-pupilY)/pupilHeight);
    p.x *= 1.+.13*p.y;
    float d = length(p);
    vec3 core = mix(plum,plum+vec3(37.,27.,35.),.75*cover(length((p-vec2(0.,.33))*vec2(1.5,1.85))-1.));
    core = mix(core, vec3(222.,223.,251.),glint*cover(length((p-vec2(.17,-.38))*vec2(1.,1.6))-.36));
    pigment = mix(pigment,rim,.45*cover(d-1.18));
    pigment = mix(pigment,core,cover(d-1.));
    return vec4(pigment/255.,cover(edge-1.));
}

vec4 liner(vec2 uv) {
    float u = abs(uv.x-.5);
    float s = clamp((u-.006)/.397,0.,1.);
    float v = uv.y;
    float top = max(.432-.59*s,.222+.066*s);
    top += .050*clamp((s-.71)/.18,0.,1.)-.047*smoothstep(.89,1.,s);
    float bottom = .447+.012*smoothstep(.72,.92,s)-.158*smoothstep(.87,1.,s);
    float stroke = cover(max(top-v,v-bottom))*cover(u-.403);
    // Keep the short fold and higher orbital crease independent of the lash.
    vec3 red = vec3(141.,33.,44.);
    vec3 tint = mix(ink,red,.49+.5*smoothstep(.72,1.,s)+.43*(1.-smoothstep(.0,.22,s)));
    tint = mix(tint,ink,smoothstep(.006,.061,v-top)*(1.-.91*smoothstep(.81,.999,s)));
    float crease = .105+.83*(s-.45)*(s-.45);
    float fold = cover(abs(v-crease)-.0043)*smoothstep(.20,.29,s)*(1.-smoothstep(.56,.74,s));
    float nearFold = .57*(top-.049)+.43*(crease+.093);
    float accent = cover(abs(v-nearFold)-.0055)*smoothstep(.16,.30,s)*(1.-smoothstep(.55,.79,s));
    // Separate UV islands below the upper lash share this material.
    float down = smoothstep(.30,.44,v);
    float width = .009*(1.-.44*smoothstep(.39,.60,v));
    float wing = cover(abs(u-.380)-width)*smoothstep(.30,.36,v)*(1.-smoothstep(.58,.612,v));
    float lower = cover(abs(v-.505)-.032)*smoothstep(.135,.17,u)*(1.-smoothstep(.29,.355,u));
    float tick = cover(abs(u-.301-.21*(v-.49))-.006)*smoothstep(.47,.49,v)*(1.-smoothstep(.51,.54,v));
    float alpha = max(max(stroke,.8*tick),max(wing,lower));
    tint = mix(tint,rim,down*.52);
    tint += vec3(74.,33.,36.)*smoothstep(.12,.33,s)*(1.-smoothstep(.6,.87,s))*cover(abs(v-top-.084)-.020);
    float creaseAlpha = max(.53*fold,.46*accent);
    tint = mix(tint,vec3(167.,82.,89.),step(alpha,creaseAlpha));
    return vec4(tint/255.,max(alpha,creaseAlpha));
}

void main() {
    vec2 uv = gl_FragCoord.xy/size;
    uv.y = 1.-uv.y;
    color = isEye ? iris(uv) : liner(uv);
}
