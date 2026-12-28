// View-space normal, surface position and key. Output adds RGB and removes A of the toon base.
float3 hybridSafe(float3 v) {
    return v*rsqrt(max(1.e-10,dot(v,v)));
}

float4 hybridLight(float3 N, float3 p, float3 V, float3 L, float2 uv, float3 paint,
                   float4 tile, float profile, float amount, float environment, float maskKind) {
    float3 dx=ddx(p), dy=ddy(p);
    float2 du=ddx(uv), dv=ddy(uv);
    float signUV=du.x*dv.y-du.y*dv.x<0. ? -1. : 1.;
    float3 U=signUV*hybridSafe(dx*dv.y-dy*du.y);
    float3 T=signUV*hybridSafe(dy*du.x-dx*dv.x);
    if(maskKind>1.5) {
        // Both shoulder atlases store cloth and patch trim outside the zipper rows.
        amount*=step(.125,uv.y)*step(uv.y,.5625);
    } else if(maskKind>.5) {
        float u=abs(uv.x-.5);
        float palm=step(.135,u)*step(u,.275)*step(.705,uv.y);
        float wrist=step(.066,u)*step(u,.20)*step(uv.y,.19);
        amount*=max(palm,wrist)*(1.-smoothstep(.15,.44,max(paint.x,max(paint.y,paint.z))));
    }
    if(amount<=0.) return float4(0.,0.,0.,0.);
    float2 slope=tile.rg*2.-1.;
    N=hybridSafe(N+(U*slope.x+T*slope.y)*.78);
    if(dot(N,V)<0.) N=-N;
    float3 H=hybridSafe(V+L);
    float nv=max(.001,dot(N,V)), nl=max(0.,dot(N,L)), nh=max(0.,dot(N,H));
    float rough=clamp(tile.b,.19,.93), metal=tile.a;
    float a2=rough*rough*rough*rough;
    float f=nh*nh*(a2-1.)+1.;
    float D=a2/(3.141593*f*f);
    float vis=.5/max(.001,nl*sqrt(nv*nv*(1.-a2)+a2)+nv*sqrt(nl*nl*(1.-a2)+a2));
    float3 F0=lerp(float3(.04,.04,.04),clamp(paint,.16,.65),metal);
    float3 F=F0+(1.-F0)*pow(1.-clamp(dot(H,V),0.,1.),5.);
    float3 direct=D*vis*F*nl;
    float3 R=reflect(-V,N);
    if(profile>4.5) {
        // Hair V follows the lock. Stretch the highlight across the strand.
        float3 tangent=hybridSafe(T-N*dot(T,N));
        float tilt=dot(tangent,H)-.055;
        float band=exp(-tilt*tilt/(.012+.063*rough))*pow(nh,5.);
        direct=band*nl*(.28+.26*paint)*min(1.,length(tangent));
        R=hybridSafe(R-.38*tangent*dot(R,tangent));
    }
    float3 world=HYBRID_WORLD(R);
    float2 st=float2(atan2(world.x,world.z)*.15915494+.5,asin(clamp(world.y,-1.,1.))*.31830989+.5);
    float3 radiance=HYBRID_SKY(st,rough*8.)*4.;
    float3 grazing=F0+(max(F0,1.-rough)-F0)*pow(1.-min(nv,1.),5.);
    float3 indirect=environment*radiance*grazing*(1.-.62*rough);
    float3 extra=direct*float3(1.46,1.37,1.24)+indirect;
    float loss=.76*metal+.012;
    if(profile>2.5 && profile<4.5) {
        extra+=float3(.035,.043,.055)*nl*pow(1.-min(nv,1.),3.);
        if(profile<3.5) loss+=.18;
        else extra*=.72;
    }
    return float4(amount*extra/(1.+extra*(.94+.27*metal)),amount*loss);
}
