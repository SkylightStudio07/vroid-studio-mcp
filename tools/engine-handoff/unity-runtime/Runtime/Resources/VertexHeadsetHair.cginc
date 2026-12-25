// Eye midpoint origin, metres. Positive X follows the source glTF.
// kind: 0 fringe and side locks, 1 crown, 2 ponytail.
float3 headsetHair(float3 base, float2 uv, float3 p, float3 n, float3 viewDir,
                   float3 key, float kind, float width, float shine) {
    float tail = step(1.5,kind);
    float strips = kind<.5 ? 5. : 1.;
    float u = uv.x*strips;
    float aa = 1.-smoothstep(.025,.115,fwidth(u));
    float locks = sin(17.*u+.75*sin(6.*u));
    float comb = sin(31.*u+2.1*locks)+.47*sin(77.*u);
    float cuts = lerp(.72,smoothstep(-.83,-.06,comb+.22*locks),aa);
    float3 radial = normalize(float3(p.x,p.y-.036,p.z+.034)+float3(0.,.0001,0.));
    float3 axis = normalize(lerp(radial,n,.23+.52*tail));
    float keySide = dot(axis,key);
    float lit = smoothstep(-.28,.12,keySide);
    float slope = smoothstep(-.6,.92,keySide);
    float depth = smoothstep(.015,.096,-p.z)*(1.-smoothstep(.08,.25,abs(p.x)));
    float fall = (1.-smoothstep(-.10,.04,p.y))*(1.-tail);
    float root = smoothstep(.131,.169,p.y)*(1.-tail);

    // Keep the painted grain but mute the stationary glint in the fringe atlas.
    float baked = (1.-smoothstep(.012,.038,abs(uv.y-.24)))*(1.-step(.5,kind));
    float3 color = base-baked*max(0.,base.r-.865)*float3(.86,.68,.43);
    color += float3(.062,.048,.061)*(.42+.58*slope);
    color -= float3(.123,.131,.090)*(1.-lit)*.82;
    color -= float3(.093,.110,.083)*(.67*depth+.45*fall+.94*root);
    float fringe = (1.-tail)*smoothstep(.005,.057,p.z)*smoothstep(-.015,.055,p.y);
    color -= fringe*float3(.043,.050,.037);
    color += float3(.008,.005,.002)*locks*aa;
    float edge = 1.-smoothstep(.04,.18,abs(dot(n,viewDir)));
    color -= edge*float3(.057,.073,.053);

    // One arc across the crown, broken along the UV flow within each lock.
    float across = dot(p.xz,float2(viewDir.z,-viewDir.x));
    float offset = .099+.013*(key.y-.65)+.012*viewDir.y;
    float arc = p.y-offset+2.32*across*across+.035*across-.102*across*key.x;
    float clump = sin(125.*p.x+1.1*sin(48.*p.x)+.65*locks);
    float wisp = smoothstep(-.98,-.5,clump-.23*locks);
    float feather = max(.0024,.7*fwidth(arc));
    float broken = arc+.00053*comb*aa+.0014*clump+.00075*locks;
    float span = width*(.93+.13*cuts+.16*clump);
    float band = 1.-smoothstep(span-feather,span+feather,abs(broken));
    float light = smoothstep(-.36,.56,dot(radial,key)) * smoothstep(.08,.66,dot(radial,viewDir));
    float gate = light*(1.-tail)*(1.-smoothstep(.071,.111,abs(across)));
    gate *= smoothstep(.002,.058,p.z)*(.37+.63*wisp);
    float echo = 1.-smoothstep(.001,.004,abs(broken+.031));
    float haze = exp(-2900.*arc*arc);
    float primary = gate*(band*(.93+.07*cuts)+.10*haze+.045*echo*cuts);
    float3 gold = lerp(float3(1.,.866,.696),float3(1.,.939,.812),.15+.48*cuts);
    float glint = smoothstep(.62,.98,locks)*cuts*gate*band;
    color = lerp(color,gold,clamp(shine*primary,0.,1.));
    color += glint*shine*float3(.019,.045,.066);
    float sweep = sin(uv.y*18.+1.6*key.y+viewDir.x+.5*locks);
    float thread = smoothstep(.86,1.,sweep)*smoothstep(.15,.9,keySide)*cuts;
    color += tail*shine*thread*float3(.095,.072,.038);
    return clamp(color,0.,1.);
}
