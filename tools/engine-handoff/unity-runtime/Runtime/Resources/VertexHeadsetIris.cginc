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
