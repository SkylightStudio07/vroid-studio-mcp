#version 300 es
precision highp float;
uniform vec2 size;
uniform bool isEye;
uniform vec3 honey, sand, plum, ink, rim;
uniform float radius, pupilWidth, pupilHeight, pupilY, ringWidth, glint;
uniform float lashWeight, stockLayout;
uniform vec3 creaseColor;
uniform float traceStrength, lashWidths[17], lashTips;
uniform float sculptInk, cornerRed, lowerFlick;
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
    float border = 1.-ringWidth-.064*(1.-smoothstep(-.3,.16,y))+.026*smoothstep(.1,.55,y);
    vec3 pigment = mix(honey,sand,smoothstep(.58,border,edge));
    pigment += vec3(4.,5.,7.)*smoothstep(.1,.42,y);
    pigment = mix(pigment,vec3(149.,110.,118.),.74*(1.-smoothstep(-.25,.06,y-.24*x*x)));
    pigment = mix(pigment,plum,.83*(1.-smoothstep(-.38,-.29,y-.12*x*x)));
    pigment = mix(pigment,plum,.34*traceStrength*(1.-smoothstep(-.20,.06,y-.12*x*x)));
    pigment = mix(pigment,mix(ink,rim,smoothstep(-.02,.75,y)),cover(border-edge));
    vec2 p = vec2((x+.098)/pupilWidth,(uv.y-pupilY)/pupilHeight);
    p.x *= 1.+.20*p.y;
    float d = length(p);
    vec3 core = mix(plum,plum+vec3(29.,27.,49.),.76*cover(length((p-vec2(0.,.33))*vec2(1.5,1.85))-1.));
    float spot = length((p-vec2(-.18*sign(uv.x-.5),-.30))*vec2(1.,1.6));
    core = mix(core, vec3(222.,223.,251.),glint*(1.-smoothstep(.07,.38,spot)));
    pigment = mix(pigment,ink,.82*cover(d-1.13));
    pigment = mix(pigment,core,cover(d-1.));
    return vec4(pigment/255.,cover(edge-1.));
}

vec4 liner(vec2 uv) {
    float u = abs(uv.x-.5);
    float s = clamp((u-.006)/.397,0.,1.);
    float v = uv.y;
    if (stockLayout > .5 && v < .436) v = .436+(v-.436)*.833;
    float top = max(.432-.59*s,.222+.066*s);
    top += .050*clamp((s-.71)/.18,0.,1.)-.047*smoothstep(.89,1.,s);
    if (lashWeight > 0.) top = .436-(.436-top)*lashWeight;
    float z = s*16.;
    int k = min(int(z),15);
    float weight = mix(lashWidths[k],lashWidths[k+1],z-float(k));
    top = mix(top,.436-(.436-top)*weight,traceStrength);
    top -= sculptInk*smoothstep(.075,.31,s)*(1.-smoothstep(.57,.91,s))*.086;
    float bottom = .447+.012*smoothstep(.72,.92,s)-.158*smoothstep(.87,1.,s);
    float stroke = cover(max(top-v,v-bottom))*cover(u-.403);
    float tapered = 0.;
    for(int i=0;i<2;i++){
        float start = .76+float(i)*.07;
        float q = clamp((s-start)/.112,0.,1.);
        float d = abs(v-(.354-.093*q+.012*float(i)))-.018*(1.-q);
        tapered = max(tapered,cover(d)*step(start,s)*(1.-step(1.,q)));
    }
    stroke = max(stroke, tapered*lashTips);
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
    float width = .010*(1.-.29*smoothstep(.39,.60,v));
    float wing = cover(abs(u-.380)-width)*smoothstep(.30,.36,v)*(1.-smoothstep(.58,.612,v));
    float lowerDepth = .510-.018*smoothstep(.23,.295,uv.x-.5);
    float lower = cover(max(.472-v,v-lowerDepth))*smoothstep(.128,.17,u)*(1.-smoothstep(.306,.349,u));
    float t = clamp((v-.482)/.055,0.,1.);
    float tick = cover(abs(uv.x-.814-.033*t)-.008*(1.-t))*cover(abs(v-.509)-.027);
    if (lowerFlick > 0.) {
        float f = clamp((uv.x-.813)/.048,0.,1.);
        float barb = cover(abs(v-.494-.027*f)-.012*(1.-f))*step(.813,uv.x)*step(uv.x,.861);
        tick = mix(tick,barb,lowerFlick);
    }
    float alpha = max(max(stroke,tick),max(wing,lower));
    tint = mix(tint,rim,down*.52);
    tint += vec3(74.,33.,36.)*smoothstep(.12,.33,s)*(1.-smoothstep(.6,.87,s))*cover(abs(v-top-.084)-.020);
    tint = mix(tint,red,traceStrength*.41*cover(abs(bottom-v)-.025)*smoothstep(.04,.35,s));
    tint = mix(tint,vec3(96.,41.,34.),.89*lower);
    tint = mix(tint,vec3(138.,64.,65.),tick*(1.-lower));
    tint = mix(tint,vec3(156.,29.,46.),cornerRed*stroke*
        max(1.-smoothstep(.06,.29,s),smoothstep(.79,.99,s)));
    float waterline = cover(abs(v-lowerDepth-.004)-.006)*smoothstep(.139,.18,u)*(1.-smoothstep(.24,.286,u));
    tint = mix(tint,vec3(255.,239.,217.),waterline*(1.-alpha));
    alpha = max(alpha,.60*waterline);
    float creaseAlpha = max(.77*fold,.71*accent);
    tint = mix(tint,creaseColor.r > 0. ? creaseColor : vec3(199.,139.,113.),step(alpha,creaseAlpha));
    return vec4(tint/255.,max(alpha,creaseAlpha));
}

void main() {
    vec2 uv = gl_FragCoord.xy/size;
    uv.y = 1.-uv.y;
    color = isEye ? iris(uv) : liner(uv);
}
