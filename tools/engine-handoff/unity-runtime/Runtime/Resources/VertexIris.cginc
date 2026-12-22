float cut(float a,float b,float x){return 1.-smoothstep(a,b,x);}
float disk(vec2 p,float r){return cut(r-.012,r+.012,length(p));}
float soft(float x){return exp(-x*x);}
float shard(vec2 p,vec2 dims,float slope){
    p.x+=p.y*slope;
    vec2 q=abs(p)/dims;
    return cut(.85,1.08,max(max(q.x,q.y),.73*(q.x+q.y)));
}

vec3 iris(vec2 p,vec2 drift,float lightSide,float irisLight,float facets,float gloss){
    float r=length(p);
    float a=POLAR(p.x,p.y+.002);
    float arc=p.y+.18*p.x*p.x+(.032+.052*lightSide)*p.x;
    vec3 c=mix(vec3(.099,.065,.173),vec3(.29,.225,.435),smoothstep(-.45,.15,arc));
    // Two planes of refracted light beneath the lid.
    c=mix(c,vec3(.449,.429,.711),smoothstep(-.11,.069,arc));
    c=mix(c,vec3(.626,.649,.889),smoothstep(.052,.46,arc));
    float rays=cos(29.*a+1.5*sin(9.*a));
    float gate=smoothstep(.29,.5,r)*cut(.76,.94,r)*smoothstep(-.03,.24,p.y);
    float slivers=smoothstep(.31,.98,rays)*smoothstep(.26,.66,r+.1*cos(7.*a));
    c+=facets*gate*(vec3(.065,.059,.043)*slivers+.025*cos(8.*a));
    float facet=soft((r-.51+.023*cos(7.*a))/.079);
    c+=vec3(.067,.035,.049)*facet*facets*gate;
    float pool=length((p-vec2(.02,.27))*vec2(.93,1.21));
    float bounce=smoothstep(.32,.58,pool)*smoothstep(.23,.75,p.y)*cut(.714,.93,r);
    c=mix(c,vec3(.776,.827,.98),bounce*irisLight);
    float crescent=soft((r-.688)/.049)*smoothstep(.28,.59,p.y)*smoothstep(.01,.36,abs(p.x+.2-.2*lightSide));
    c+=irisLight*crescent*vec3(.078,.091,.059);
    float rim=smoothstep(.776,.938,r);
    vec3 plum=mix(vec3(.106,.042,.121),vec3(.29,.152,.263),smoothstep(.24,.8,p.y));
    c=mix(c,plum,rim);
    c=mix(c,vec3(.085,.027,.082),smoothstep(.933,.995,r)*.68);
    // Preserve the small vertically elongated pupil and leave space for a bright rim.
    vec2 pupil=(p-vec2(0.,.024))*vec2(1.,.83);
    float core=length(pupil);
    c+=vec3(.146,.057,.092)*soft((core-.254)/.067)*smoothstep(.015,.22,p.y);
    c=mix(c,mix(vec3(.064,.027,.118),vec3(.228,.117,.269),smoothstep(.07,.26,p.y)),cut(.208,.231,core));
    c=mix(c,vec3(.069,.031,.13),cut(.177,.204,core)*.74);
    // A compact key reflection, a detached edge and an opposing pin.
    vec2 q=p-vec2(-.419,.022)-drift;
    float highlight=shard(q,vec2(.094,.067),.37);
    float fleck=shard(q-vec2(-.146,.103),vec2(.022,.029),.42);
    float pin=disk(p-vec2(.46,.366)+.48*drift,.039);
    c+=vec3(.085,.124,.16)*soft(length(q)/.193)*gloss;
    c=mix(c,vec3(1.,.987,.982),gloss*max(highlight,max(.79*pin,.63*fleck)));
    c+=gloss*vec3(.057,.043,.061)*shard(p-vec2(.53,.055)-.66*drift,vec2(.158,.031),-.45);
    return c;
}
