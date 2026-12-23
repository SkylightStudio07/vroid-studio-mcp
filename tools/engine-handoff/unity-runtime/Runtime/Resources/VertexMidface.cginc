// Shared with the three-vrm preview. The caller supplies texture color space.
float noseSpot(float2 p) { return exp(-dot(p,p)); }
float3 nosePigment(float2 p,float3 control) {
    float turn=control.x/sqrt(.125+control.x*control.x);
    float side=abs(turn);
    float shift=turn*(16.-11.5*smoothstep(.29,.63,abs(control.x)));
    float2 q=p-float2(shift+1.3*control.y,2.*side+2.*control.z);
    float curve=turn*(1.5-.022*q.y*q.y);
    float width=2.55+1.55*smoothstep(.27,.57,abs(control.x));
    float wash=noseSpot(q/float2(6.3,11.8));
    float stroke=noseSpot(float2((q.x-curve)/width,(q.y-4.)/6.4));
    float glint=noseSpot((q-float2(-2.*turn-2.*control.y,-4.))/float2(1.7,3.1));
    float shade=.78+.37*side+.13*control.z;
    float3 pigment=float3(.024,.115,.098)*wash+float3(.133,.182,.16)*stroke;
    return glint*float3(.02,.067,.058)-shade*pigment;
}
