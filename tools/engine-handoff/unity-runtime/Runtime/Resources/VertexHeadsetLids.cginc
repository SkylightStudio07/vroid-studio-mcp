// Headset UVs measured from the top left. Work in sRGB on all three surfaces.
float lidWindow(float x, float a, float b, float c, float d) {
    return smoothstep(a,b,x)*(1.-smoothstep(c,d,x));
}

float lidVisibility(float blink) {
    return 1.-smoothstep(.57,.985,blink);
}

float3 headsetWhite(float2 uv, float3 src, float blink, float2 light, float2 strength) {
    float x=abs(uv.x-.5)*2.;
    float side=uv.x<.5 ? -1. : 1.;
    float corner=1.-smoothstep(.16,.39,x);
    float outer=smoothstep(.70,.97,x);
    float y=uv.y;
    float edge=.432+.41*(x-.53)*(x-.53)+.025*light.y-.055*side*light.x*(x-.52);
    float shadow=1.-smoothstep(edge-.017,edge+.078,y);
    float contact=1.-smoothstep(.224,edge+.01,y);
    float3 porcelain=float3(.939,.932,.917);
    float3 tone=lerp(porcelain,float3(.885,.735,.723),.54*corner+.18*outer);
    tone-=float3(.018,.049,.048)*smoothstep(.66,.88,y);
    float3 shade=lerp(float3(.737,.683,.74),float3(.52,.379,.42),contact);
    shade+=float3(.071,.047,.032)*corner;
    float3 c=lerp(src,tone,strength.y);
    c=lerp(c,shade,shadow*strength.x);
    return lerp(src,c,lidVisibility(blink));
}

float4 headsetLine(float2 uv, float4 src, float blink, float ink, float fold) {
    float x=1024.+abs(uv.x-.5)*2048.;
    float y=uv.y*512.;
    float4 c=src;
    if(y<115. && x>1210. && x<1620.) {
        float k=lidWindow(x,1210.,1290.,1510.,1620.)*fold;
        float crease=1.-smoothstep(66.,85.,y);
        c.a*=1.-k*(1.-crease*.86);
        c.rgb=lerp(c.rgb,float3(.627,.324,.257),k*crease);
    } else if(x>1777. && y>198.) {
        float lower=smoothstep(206.,302.,y);
        c.rgb=lerp(src.rgb,float3(.24,.056,.067),ink);
        float cut=smoothstep(1812.-4.*lower,1818.-4.*lower,x);
        c.a*=1.-ink*smoothstep(199.,226.,y)*(.08*lower+.73*cut);
    } else if(y<237.) {
        float tip=smoothstep(1580.,1860.,x);
        float3 espresso=lerp(float3(.092,.012,.026),float3(.412,.056,.069),tip);
        float bevel=smoothstep(.055,.36,src.r);
        float warmth=1.-smoothstep(130.,166.,y);
        c.rgb=lerp(c.rgb,espresso+float3(.160,.031,.035)*bevel,ink*(.95-.52*warmth));
        float arch=125.+.00010*(x-1444.)*(x-1444.);
        float slim=lidWindow(x,1210.,1290.,1580.,1670.)*(1.-smoothstep(arch,arch+3.,y));
        c.a*=1.-slim*ink;
    } else {
        float outer=smoothstep(1410.,1610.,x);
        float lower=lidWindow(x,1210.,1420.,1665.,1750.);
        float stroke=1.-smoothstep(257.-3.*outer,263.-6.*outer,y);
        float3 base=lerp(float3(.477,.194,.184),float3(.223,.056,.069),outer);
        c.rgb=lerp(c.rgb,base,ink);
        c.a=lerp(c.a,src.a*(.42+.58*lower)*stroke,ink);
        // Keep the small, asymmetric lower lash on the character's left.
        if(uv.x>.5 && x>1600. && y>=247.) {
            float t=(x-1610.)/127.;
            float s=abs(y-247.-13.*t);
            float lash=(1.-smoothstep(.75,max(1.,4.-3.*t),s))*lidWindow(t,-.05,.15,.81,1.);
            c.a=lerp(c.a,max(lash,c.a),ink);
        }
    }
    return lerp(src,c,lidVisibility(blink));
}

float3 headsetLidSkin(float2 uv, float3 src, float blink, float corner, float fold) {
    float x=512.+abs(uv.x-.5)*1024.;
    float y=uv.y*1024.;
    if(x<572. || x>760. || y<454. || y>642.) return src;
    float u=(x-670.)/74.;
    float wash=lidWindow(x,608.,652.,700.,747.)*lidWindow(y+24.*u*u,588.,603.,607.,634.);
    float3 c=src-fold*wash*float3(.005,.061,.037);
    // Preserve the painted descending point. Narrow only its outer ink edge.
    float taper=lidWindow(x,588.,596.,619.,631.)*lidWindow(y,529.,541.,553.,560.);
    float dark=1.-smoothstep(.40,.88,src.r);
    float edge=620.-.89*(y-540.);
    float trim=smoothstep(edge-4.,edge+2.,x);
    float strength=corner*taper*dark*(1.-smoothstep(.09,.49,blink));
    c=lerp(c,float3(.276,.037,.057),.54*strength);
    c=lerp(c,float3(.956,.845,.8),.47*strength*trim);
    return lerp(src,c,lidVisibility(blink));
}

// Stage 36 owns the silhouettes in the atlas, including the single lower lash.
float4 headsetInkLine(float2 uv, float4 src, float blink, float ink, float fold) {
    float x=1024.+abs(uv.x-.5)*2048.;
    float y=uv.y*512.;
    float4 c=src;
    // Only Ruby's ribbons sample below the original atlas. Keep the dark root
    // separate from the red bevel even when the lighting is cool.
    if(y>330.) {
        float accent=1.-smoothstep(380.,420.,y);
        float tip=1.-lidWindow(x,1160.,1280.,1610.,1750.);
        c.rgb+=float3(.038,.006,.005)*max(accent,tip)*ink*lidVisibility(blink);
        return c;
    }
    if(y<92.) {
        c.rgb=lerp(src.rgb,float3(.645,.322,.264),fold);
        c.a*=1.-.17*fold;
    } else {
        float edge=1.-smoothstep(144.,186.,y);
        float corner=smoothstep(1660.,1830.,x);
        float3 pigment=lerp(float3(.101,.027,.059),float3(.349,.067,.089),corner);
        float3 shine=float3(.223,.092,.069)*edge;
        float pressure=1.-smoothstep(.13,.47,src.r);
        c.rgb=lerp(src.rgb,pigment+shine,ink*(.36+.39*pressure));
    }
    return lerp(src,c,lidVisibility(blink));
}

float3 headsetInkSkin(float2 uv, float3 src, float blink, float corner, float fold) {
    float3 c=headsetLidSkin(uv,src,blink,0.,fold);
    float x=512.+abs(uv.x-.5)*1024.;
    float y=uv.y*1024.;
    float tip=lidWindow(x,588.,594.,623.,632.)*lidWindow(y,524.,535.,558.,563.);
    float mask=tip*min(1.,corner*1.2)*(1.-smoothstep(.03,.45,blink));
    float boundary=594.5+(560.-y)*1.13;
    float thin=smoothstep(boundary-2.,boundary+2.,x);
    float3 warm=lerp(c,float3(.395,.063,.081),.62*(1.-smoothstep(.52,.94,src.r)));
    return lerp(c,lerp(warm,float3(.996,.90,.87),thin*lidWindow(x,590.,596.,617.,624.)*(1.-smoothstep(.80,.98,src.r))),mask);
}
