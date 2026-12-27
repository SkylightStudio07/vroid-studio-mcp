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

// Stage 34. Cavity is baked between separate locks, never across the same strand.
float3 headsetPlume(float3 color, float2 uv, float3 p, float3 n, float3 viewDir,
                    float3 key, float occlusion, float shine, float2 flow) {
    float exposure = 1.-smoothstep(.12,.90,occlusion);
    float facing = smoothstep(-.12,.72,dot(n,viewDir));
    float light = smoothstep(-.42,.76,dot(n,key));
    float edge = smoothstep(.48,.88,abs(uv.x-.5)*2.);
    float inner = (1.-exposure)*(.53+.47*(1.-light));
    float low = smoothstep(.06,.69,-p.y);
    float3 base = color + float3(.078,.063,.043)*(.5+.5*light);
    base += float3(.049,.043,.013)*exposure;
    base -= flow.y*float3(.112,.130,.087)*(inner+.19*edge);
    base += low*float3(.019,-.010,.018);

    // A continuous band over the plume, with shorter strokes inside the same contour.
    float x = p.x+.026;
    float wave = x*(.18*key.x-.19*viewDir.x)+.022*viewDir.y;
    float height = p.y+.58*x*x+wave+.023*(p.z+.21);
    float sweepHeight = height+.116+.042*key.y+.025*sin(13.*x+1.2);
    float crest = height-.086+.009*key.x;
    float second = height+.46-.068*key.y;
    float strand = sin(27.*uv.x+sin(9.*uv.x)+2.*uv.y);
    float grain = sin(68.*uv.x+.96*strand);
    float aa = 1.-smoothstep(.026,.10,fwidth(uv.x));
    float pattern = aa*(.0039*strand+.0028*grain);
    float feather = max(.004, .76*fwidth(height));
    float band = 1.-smoothstep(.012-feather,.012+feather,abs(sweepHeight+pattern));
    float cap = 1.-smoothstep(.007-feather,.007+feather,abs(crest+.6*pattern));
    float bounce = 1.-smoothstep(.008-feather,.008+feather,abs(second+pattern));
    float spec = facing*(.42+.58*light)*(.23+.77*exposure);
    float broken = .75+.25*aa*strand;
    float core = spec*(.39*band+.85*cap+.13*bounce)*broken;
    float haze = spec*(exp(-200.*sweepHeight*sweepHeight)+.92*exp(-640.*crest*crest));
    float3 lit = lerp(base,float3(1.,.899,.716),clamp((core+.25*haze)*shine,0.,1.));
    lit += float3(.036,.035,.043)*core*shine;
    return clamp(lerp(color,lit,flow.x),0.,1.);
}
