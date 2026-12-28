// Headset's paired 2048 x 1024 atlas, top-down UV. The material supplies coverage.
vec3 headsetIris(vec2 uv, vec2 drift, float closed, vec4 controls) {
    float side=uv.x<.5 ? -1. : 1.;
    vec2 p=(uv-vec2(.5+.247*side,.51))/vec2(.083,.295);
    vec2 q=abs(p);
    float edge=max(pow(pow(q.x,5.)+pow(q.y,5.),.2)+.077*p.y+.10*max(0.,-p.y),
                   q.x+.42*max(p.y-.33,0.)+.036);
    float key=controls.w;
    float lid=p.y-.15*p.x*p.x+.052*key*p.x-closed*.86;
    float fade=smoothstep(-.255,.054,lid);
    vec3 gold=mix(vec3(.815,.596,.32),vec3(.939,.822,.546),1.-smoothstep(.56,.876,edge));
    float pool=length((p-vec2(-.22*key,.235))*vec2(.95,1.25));
    float bounce=(1.-smoothstep(.16,.77,pool))*smoothstep(-.11,.19,p.y);
    gold+=vec3(.022,.035,.036)*bounce*controls.x;
    float arc=length((p-vec2(-.12*key,-.08))*vec2(.87,1.11));
    float crescent=(1.-smoothstep(.0,.125,abs(arc-.565)))*smoothstep(.125,.44,p.y);
    gold+=vec3(.013,.034,.038)*controls.x*crescent;
    vec3 shade=mix(vec3(.234,.139,.159),vec3(.67,.463,.35),smoothstep(-.42,-.026,lid));
    vec3 c=mix(shade,gold,fade);

    // Thin warm transition on the inside of the plum border.
    float border=.84+.033*smoothstep(-.16,.52,p.y)-.052*(1.-fade)-.077*(controls.y-1.);
    vec3 ink=mix(vec3(.065,.017,.037),vec3(.235,.082,.076),smoothstep(.01,.77,p.y));
    c=mix(c,vec3(.59,.247,.109),.33*fade*smoothstep(border-.09,border,edge));
    c=mix(c,ink,smoothstep(border-.024,border+.009,edge));
    c=mix(c,vec3(.096,.027,.042),.56*smoothstep(.93,1.,edge));

    // Leave the high, tapered pupil anchored to the bone-driven iris.
    vec2 pupil=p-vec2(-.098*side,-.099);
    vec2 u=pupil/vec2(.218,.361);
    u.x*=1.+.162*u.y;
    float r=length(u);
    float inner=length((u-vec2(.03,.322))*vec2(1.41,1.56));
    vec3 core=mix(vec3(.091,.039,.085),vec3(.222,.17,.257),1.-smoothstep(.74,.97,inner));
    c=mix(c,vec3(.061,.019,.045),1.-smoothstep(.99,1.105,r));
    c=mix(c,core,1.-smoothstep(.846,.933,r));
    float shadow=smoothstep(.06,.75,closed)*(1.-smoothstep(-.3,.05,lid));
    c*=mix(vec3(1.,1.,1.),vec3(.58,.455,.57),shadow);
    vec2 hit=pupil-vec2(-.077,-.108)-drift;
    float glint=length(vec2(hit.x+.18*hit.y,hit.y*1.46));
    float sheen=.097*(1.-smoothstep(.028,.107,glint))+.63*(1.-smoothstep(.043,.075,glint));
    return mix(c,vec3(1.,.938,.851),controls.z*sheen*(1.-smoothstep(.14,.67,closed)));
}

// Headset 39. Keep pupil and rim in the bone's UV frame. Only light travels.
vec3 headsetPigment(vec2 uv, vec2 drift, float closed, vec4 controls, float inset, bool honey) {
    float side=uv.x<.5 ? -1. : 1.;
    vec2 p=(uv-vec2(.5+.247*side,.51))/vec2(.083,.295);
    float x=abs(p.x);
    float y=p.y;
    float key=controls.w;
    float lid=y-.087*x-.066*side*p.x+.047*key*p.x-.84*closed;
    float light=smoothstep(-.29,.145,lid);
    vec3 shade=mix(vec3(.155,.087,.127),vec3(.536,.426,.411),smoothstep(-.39,.058,lid));
    vec3 gold=mix(vec3(.836,.658,.384),vec3(.94,.829,.541),smoothstep(-.08,.36,y));
    if(honey) {
        light=smoothstep(-.39,-.014,lid);
        shade=mix(vec3(.253,.146,.143),vec3(.714,.554,.432),smoothstep(-.45,-.123,lid));
        gold=mix(vec3(.909,.725,.471),vec3(.952,.852,.621),smoothstep(-.18,.395,y));
    }
    float pool=length((p-vec2(-.23*key,.335))*vec2(.88,1.46));
    float glow=1.-smoothstep(.13,.765,pool);
    float arc=length((p-vec2(-.15*key,.028))*vec2(.91,1.11));
    float caustic=(1.-smoothstep(.0,.117,abs(arc-.516)))*smoothstep(.17,.4,y);
    gold+=controls.x*(vec3(.038,.059,.078)*glow+vec3(.013,.029,.034)*caustic);
    if(honey) gold-=controls.x*vec3(.006,.014,.012)*caustic;
    vec3 c=mix(shade,gold,light);

    // Straight flanks, cut lower corners and a warmer, thinner foot.
    float edge=max(max(x+.44*max(y-.32,0.),y+.14*x),-y+.28*x);
    float low=smoothstep(.11,.7,y);
    float border=.784+.051*low-.055*(1.-light)-.089*(controls.y-1.);
    vec3 ink=mix(vec3(.082,.025,.048),vec3(.272,.105,.081),low);
    if(honey) {
        border+=.029*smoothstep(.54,.76,x);
        ink=mix(vec3(.161,.055,.062),vec3(.363,.148,.099),low);
    }
    c=mix(c,vec3(.635,.354,.162),.54*light*smoothstep(border-.155,border,edge));
    c=mix(c,ink,smoothstep(border-.033,border+.025,edge));
    c=mix(c,vec3(.141,.051,.068),.48*smoothstep(.895,.977,edge));

    // An asymmetric bevel narrows the lower corners of the pupil.
    vec2 pupil=p-vec2(-inset*side,-.099);
    vec2 u=pupil/vec2(.221,.344);
    float flank=abs(u.x+.037*side*u.y)+.104*u.y;
    float bevel=max(max(flank,u.y+.31*flank),-u.y-.28);
    float r=mix(bevel,length(vec2(flank,u.y)),.43);
    float depth=smoothstep(-.69,.52,u.y);
    vec3 core=mix(vec3(.094,.047,.099),vec3(.233,.175,.269),depth);
    c=mix(c,vec3(.088,.028,.062),1.-smoothstep(.922,1.109,r));
    c=mix(c,core,1.-smoothstep(.613,.943,r));
    float shadow=smoothstep(.055,.62,closed)*(1.-smoothstep(-.28,.07,lid));
    c*=mix(vec3(1.,1.,1.),vec3(.53,.44,.54),shadow);
    vec2 hit=pupil-vec2(-.161,-.087)-drift;
    float glint=length(vec2(hit.x+.26*hit.y,hit.y*1.32));
    float sheen=.256*(1.-smoothstep(.02,.193,glint))+.54*(1.-smoothstep(.018,.104,glint));
    if(honey) sheen=.229*(1.-smoothstep(.035,.205,glint))+.722*(1.-smoothstep(.036,.115,glint));
    return mix(c,vec3(.996,.962,.927),controls.z*sheen*(1.-smoothstep(.13,.65,closed)));
}

vec3 headsetGold(vec2 uv, vec2 drift, float closed, vec4 controls, float inset) {
    return headsetPigment(uv,drift,closed,controls,inset,false);
}
