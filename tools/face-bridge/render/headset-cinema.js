import * as T from 'three';

const el=id=>document.getElementById(id);
const stage=`
uniform sampler2D frame;
uniform vec2 pixel;
uniform float mode,amount,drift,edgeLight;
uniform bool setLight;
varying vec2 p;

float lamp(vec2 q,vec2 center,vec2 span,float soft) {
  vec2 d=abs(q-center)-span;
  return 1.-smoothstep(-soft,soft,max(d.x,d.y));
}
float spot(vec2 q,vec2 center,float size) {
  return 1.-smoothstep(size*.38,size*1.62,length(q-center));
}
float hash21(vec2 x) {
  vec3 a=fract(x.xyx*.1031);
  a+=dot(a,a.yzx+33.33);
  return fract((a.x+a.y)*a.z);
}
vec3 hangar(vec2 uv,vec3 accent,vec3 sky) {
  vec2 q=vec2((uv.x-.5)*pixel.y/pixel.x+drift,uv.y);
  q.y-=.045*q.x;
  float warm=step(.5,mode)*(1.-step(1.5,mode));
  float night=step(1.5,mode);
  vec3 bg=mix(vec3(.047,.084,.145),sky,smoothstep(.16,1.54,q.y));
  float spill=spot(q,vec2(-.52,.77),.55);
  bg+=sky*spill*.29;
  vec2 window=vec2(mod(q.x+.025,.215)-.1075,q.y);
  float panes=lamp(window,vec2(0.,.83),vec2(.085,.26),.028);
  bg+=panes*(sky*.25+vec3(.092,.11,.12))*(1.-.58*night);
  bg=mix(bg,vec3(.074,.113,.164),.83*lamp(q,vec2(.53,.49),vec2(.36,.74),.062));
  vec2 rail=vec2(q.x-.37*q.y,q.y);
  bg*=1.-.54*lamp(rail,vec2(-.77,.55),vec2(.042,.74),.028);
  bg*=1.-.38*lamp(q,vec2(0.,.525),vec2(1.8,.043),.026);
  bg+=sky*lamp(q,vec2(-.48,.53),vec2(.36,.005),.014)*.7;
  vec2 rack=vec2(mod(q.x+.02,.33)-.165,q.y);
  bg+=vec3(.054,.063,.08)*lamp(rack,vec2(0.,.18),vec2(.133,.25),.04);
  bg*=1.-.40*lamp(q,vec2(.63,.23),vec2(.071,.72),.032);
  bg+=accent*(.41*lamp(q,vec2(.601,.61),vec2(.011,.38),.018)
        +.09*lamp(q,vec2(.60,.61),vec2(.042,.42),.091));
  bg+=accent*.44*lamp(q,vec2(.476,.82),vec2(.071,.009),.017);
  bg+=accent*.25*lamp(q,vec2(.512,.78),vec2(.036,.004),.012);
  for(int i=0;i<15;i++) {
    float f=float(i);
    float r=hash21(vec2(f,1.));
    vec2 pos=vec2(hash21(vec2(f,23.))*2.-1.,.13+.28*hash21(vec2(f,4.)));
    bg+=mix(accent,sky,step(.43,r))*spot(q,pos,.009+.028*r)*(.12+r*.51);
  }
  float pitchLine=q.y+.33*q.x;
  bg+=sky*.22*lamp(vec2(q.x,pitchLine),vec2(-.59,.67),vec2(.4,.006),.019);
  bg*=1.-.29*lamp(vec2(q.x,q.y-.23*q.x),vec2(.65,.09),vec2(.40,.027),.032);
  for(int i=0;i<4;i++) {
    float f=float(i);
    bg+=accent*(.16+.22*hash21(vec2(f,14.)))*lamp(q,vec2(.37+.039*f,.48),vec2(.009,.005),.016);
  }
  bg+=accent*(.18+.26*warm)*spot(q,vec2(.72,.65),.32);
  bg+=sky*.08*smoothstep(.07,.28,q.y);
  return bg;
}

void main() {
  vec4 center=texture2D(frame,p);
  vec3 col=sRGBTransferOETF(vec4(center.rgb/max(.01,center.a),1.)).rgb;
  vec3 sky=mode<.5 ? vec3(.35,.55,.67) : mode<1.5 ? vec3(.68,.42,.39) : vec3(.09,.28,.53);
  vec3 accent=mode<.5 ? vec3(.99,.71,.32) : mode<1.5 ? vec3(1.,.55,.22) : vec3(.20,.84,1.);
  vec2 stepUV=pixel*max(1.,1./(pixel.y*850.));
  vec3 halo=vec3(0.);
  float rim=0.;
  for(int i=0;i<8;i++) {
    float a=float(i)*.785398;
    vec2 d=vec2(cos(a),sin(a));
    vec4 texel=texture2D(frame,p+d*stepUV*3.);
    halo+=sRGBTransferOETF(vec4(texel.rgb,1.)).rgb*.125;
    float exposed=1.-texel.a;
    rim+=(exposed*.72+.28*(1.-texture2D(frame,p+d*stepUV*9.).a))
      *max(0.,dot(d,normalize(vec2(p.x<.5?-.84:.84,.61))))*.36;
  }
  vec3 back=vec3(.949,.937,.914);
  if(setLight) {
    back=hangar(p,accent,sky);
    vec3 rimTint=mix(sky*1.32,accent,smoothstep(.39,.59,p.x));
    col+=edgeLight*rim*rimTint*(.57-.26*col);
    col+=.09*edgeLight*rimTint*pow(abs(p.x-.5)*2.,1.6);
    col*=mix(vec3(1.),mode<.5?vec3(.96,.99,1.):mode<1.5?vec3(1.,.915,.87):vec3(.80,.90,.987),edgeLight);
    col+=.025*accent*edgeLight*spot(p,vec2(.76,.84),.48);
  }
  vec3 image=mix(back,col,center.a);
  vec3 grade=vertexCinema(image,mix(back,halo,center.a),p,mode,amount);
  float grain=hash21(gl_FragCoord.xy)-.5;
  gl_FragColor=vec4(grade+grain*.014*amount,1.);
}`;

export function bindCinema(renderer,scene,render) {
  const target=new T.WebGLRenderTarget(1,1,{samples:4,colorSpace:T.SRGBColorSpace});
  const post=new T.Scene(),lens=new T.OrthographicCamera(-1,1,1,-1,0,2);
  const u={frame:{value:target.texture},pixel:{value:new T.Vector2()},mode:{value:0},
    amount:{value:1},drift:{value:0},edgeLight:{value:1},setLight:{value:true}};
  const shader=new T.ShaderMaterial({uniforms:u,depthWrite:false,depthTest:false,
    vertexShader:'varying vec2 p; void main(){p=uv;gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader:el('cinemaShader').textContent+stage});
  post.add(new T.Mesh(new T.PlaneGeometry(2,2),shader));
  const size=new T.Vector2(),dir=new T.Vector3();
  el('cinema').oninput=render;
  for(const b of document.querySelectorAll('[data-grade]')) b.onclick=()=>{
    u.mode.value=Number(b.dataset.grade);
    for(const t of document.querySelectorAll('[data-grade]')) t.setAttribute('aria-pressed',String(t===b));
    el('film').checked=true;
    render();
  };
  return camera=>{
    const enabled=el('film').checked;
    u.amount.value=el('mix42').valueAsNumber/100;
    u.edgeLight.value=el('rim42').valueAsNumber/100;
    u.setLight.value=el('set42').checked;
    el('power42').value=el('mix42').value+'%';
    if(!enabled) return renderer.render(scene,camera);
    renderer.getDrawingBufferSize(size);
    target.setSize(size.x,size.y);
    u.pixel.value.set(1/size.x,1/size.y);
    u.drift.value=.18*camera.getWorldDirection(dir).x;
    const bg=scene.background;
    try {
      scene.background=null;
      renderer.setClearAlpha(0);
      renderer.setRenderTarget(target);
      renderer.render(scene,camera);
    } finally {
      renderer.setRenderTarget(null);
      renderer.setClearAlpha(1);
      scene.background=bg;
    }
    renderer.render(post,lens);
  };
}
