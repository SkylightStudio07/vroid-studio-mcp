// Display-referred sRGB. Keep this function compatible with GLSL and HLSL.
float3 vertexCinema(float3 c, float3 halo, float2 uv, float mode, float amount) {
    float y = dot(c,float3(.2126,.7152,.0722));
    float shadow = 1.-smoothstep(.08,.61,y);
    float bright = smoothstep(.38,.95,y);
    float2 xy = (uv-.5)*float2(1.09,.88);
    float corner = smoothstep(.052,.53,dot(xy,xy));
    float3 low = float3(.027,.045,.095);
    float3 high = float3(.055,.005,-.036);
    float contrast = 1.105;
    if (mode>1.5) {
        low=float3(.005,.058,.110);
        high=float3(-.033,.016,.061);
        contrast=1.139;
    } else if (mode>.5) {
        low=float3(.084,.031,.073);
        high=float3(.092,.020,-.066);
        contrast=1.073;
    }
    float3 film=(c-.46)*contrast+.46;
    film+=low*shadow+high*bright*(1.-.63*bright);
    film+=.105*(c-y)*(1.-.65*bright);
    film+=.11*max(halo-.62,0.)*(1.-.75*y);
    film-=.56*max(film-.91,0.);
    film*=1.-.20*corner;
    return lerp(c,clamp(film,0.,1.),amount);
}
