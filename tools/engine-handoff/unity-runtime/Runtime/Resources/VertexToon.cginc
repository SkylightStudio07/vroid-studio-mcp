// View-space normals and key. Multipliers are in display space.
float3 vertexToon(float3 n, float3 key, float group, float softness) {
    float facing=abs(n.z);
    float3 front=n.z<0. ? -n : n;
    float l=dot(front,key);
    float rim=1.-smoothstep(.07,.33,facing);
    float3 gain;
    if(group<.5) {
        float edge=.26*softness;
        float leave=smoothstep(.08-edge,.08+edge,l+.23*facing);
        float shade=1.-smoothstep(-.37,-.08,l);
        gain=lerp(float3(.973,.882,.866),float3(1.006,1.,.996),leave);
        gain-=shade*float3(.031,.047,.025);
        gain=lerp(gain,float3(1.,1.,1.),.87*smoothstep(.48,.82,facing));
    } else if(group<1.5) {
        float edge=.089*softness;
        float lit=smoothstep(.34-edge,.34+edge,l);
        float deep=1.-smoothstep(-.40,-.19,l);
        float glint=smoothstep(.84,.94,l)*smoothstep(.21,.43,front.y);
        gain=lerp(float3(.812,.739,.756),float3(.962,.939,.917),lit);
        gain-=float3(.106,.09,.053)*deep;
        gain+=float3(.108,.092,.060)*(glint+rim*(.19+.31*lit));
    } else {
        float edge=.18*softness;
        float lit=smoothstep(.42-edge,.42+edge,l);
        float deep=1.-smoothstep(-.31,-.08,l);
        float fold=smoothstep(.76,.94,l);
        gain=lerp(float3(.565,.609,.684),float3(.823,.829,.862),lit);
        gain-=float3(.108,.093,.073)*deep;
        gain+=float3(.096,.115,.138)*rim+float3(.054,.061,.069)*fold;
    }
    return gain;
}
