precision highp float;
uniform sampler2D albedo;
uniform bool mesh;
uniform float blush, shadow, eyeY, elbow, wrist, knee, shoulder;
in vec2 uv,st;
in vec3 mm;
out vec4 color;

float spot(vec2 p) { return exp(-dot(p,p)); }

void main(){
    ivec2 size=textureSize(albedo,0);
    ivec2 p=ivec2(gl_FragCoord.xy);
    p.y=size.y-1-p.y;
    color=texelFetch(albedo,p,0);
    if(!mesh || color.a<.01) return;
    float x=abs(mm.x), y=mm.y;
    vec3 c=color.rgb;
#ifdef FACE
    // Keep the lid, liner, sclera aperture and inner corner completely unchanged.
    float center=abs(uv.x-.5);
    float keep=1.-smoothstep(.008,.054,center)*smoothstep(.417,.454,uv.y)
                  *(1.-smoothstep(.591,.624,uv.y));
    float front=smoothstep(13.,44.,mm.z);
    float dy=y-eyeY;
    float cheek=spot(vec2((x-48.)/22.,(dy+34.)/12.));
    float nose=spot(vec2(x/6.5,(dy+26.)/6.));
    float tint=(cheek*.9+nose*.8)*blush*front;
    c=mix(c,vec3(1.,.405,.37),tint*.16);
    float coverage=smoothstep(.07,.96,st.x)*front*smoothstep(-9.,13.,dy);
    c*=1.-shadow*coverage*vec3(.044,.156,.134);
    color.rgb=mix(color.rgb,c,keep);
#else
    float leg=(1.-smoothstep(176.,236.,x))*smoothstep(10.,85.,mm.z);
    float joint=spot(vec2((y-knee)/54.,0.))*leg;
    float arm=spot(vec2((y-shoulder)/89.,0.));
    float forearm=spot(vec2((x-elbow)/48.,0.));
    float fingers=smoothstep(wrist,wrist+52.,x)*.64;
    float tint=max(joint,(forearm+fingers)*arm);
    float neck=spot(vec2(x/62.,(y-eyeY+136.)/46.));
    float skin=smoothstep(.63,.86,c.r)*smoothstep(.005,.07,c.r-c.b);
    color.rgb=mix(c,vec3(1.,.433,.39),clamp(tint+.46*neck,0.,1.)*blush*.24*skin);
#endif
}
