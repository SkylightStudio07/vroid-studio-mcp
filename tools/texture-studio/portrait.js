// Shared by the local studio and the VRM fitting pass. Coordinates start at the top left.
globalThis.Portrait = (() => {
  const clamp = (x,lo=0,hi=1) => Math.max(lo,Math.min(hi,x));
  const luma = c => .2126*c[0]+.7152*c[1]+.0722*c[2];
  const mix = (a,b,t) => a.map((x,i)=>x+(b[i]-x)*t);
  const quantile = (a,q) => a.slice().sort((x,y)=>x-y)[Math.floor(q*(a.length-1))];
  const ramp = (a,b,x) => {const t=clamp((x-a)/(b-a));return t*t*(3-2*t)};
  function at(path,t) {
    const x=clamp(t)*(path.length-1), i=Math.floor(x);
    return path[i]+(x-i)*(path[Math.min(i+1,path.length-1)]-path[i]);
  }
  function sample(image,x,y) {
    const offset=(clamp(Math.floor(y),0,image.height-1)*image.width+clamp(Math.floor(x),0,image.width-1))*4;
    return Array.from(image.data.subarray(offset,offset+4));
  }
  function crop(img,box) {
    const [x,y,right,bottom]=box;
    if(!box.every(Number.isFinite)||x<0||y<0||right>img.width||bottom>img.height||right-x<16||bottom-y<8)
      throw Error('Select a larger region inside the image');
    const w=Math.round(right-x),h=Math.round(bottom-y);
    return {w,h,get:(i,j)=>sample(img,x+i,y+j)};
  }

  // Find a coherent dark band. A column containing the pupil must not drag the lash down.
  function trace(img,box) {
    const {w,h,get}=crop(img,box);
    if(w*h>2000000)throw Error('Select a smaller eye region');
    const W=Math.min(w,320), H=Math.min(128,Math.ceil(h*.64));
    const rgb=(x,y)=>get((x+.5)*w/W,(y+.5)*h*.64/H);
    const values=Array.from({length:W},(_,x)=>Array.from({length:H},(_,y)=>{
      const c=rgb(x,y);return 255-(255-luma(c))*c[3]/255;
    }));
    const all=values.flat(),lo=quantile(all,.08),hi=quantile(all,.83);
    if(hi-lo<55)throw Error('No distinct upper lash. Include the lid and skin directly above it.');
    const cut=lo+(hi-lo)*.43;
    const scores=[],parents=[];
    for(let x=0;x<W;x++){
      const col=values[x],row=[],parent=[];
      for(let y=0;y<H;y++){
        const darkness=1-ramp(lo,cut+20,col[y]);
        const above=col[Math.max(0,y-2)];
        const merit=darkness+clamp((above-col[y])/(hi-lo))*.74-.8*(y/H-.32)**2;
        let best=-Infinity,link=0;
        if(x)for(let z=Math.max(0,y-5);z<=Math.min(H-1,y+5);z++){
          const score=scores[x-1][z]-.22*Math.abs(z-y)-.09*(z-y)**2;
          if(score>best){best=score;link=z}
        }
        row.push(merit+(x?best:0));parent.push(link);
      }
      scores.push(row);parents.push(parent);
    }
    const top=[],width=[],pigment=[];
    let y=scores.at(-1).indexOf(Math.max(...scores.at(-1)));
    for(let x=W-1;x>=0;x--){
      const col=values[x];
      let a=y,b=y;
      while(a>0 && y-a<2 && col[a-1]<cut)a--;
      while(b<H && col[b]<cut && b-a<Math.max(2,H*.45))b++;
      top[x]=a*.64/H;
      width[x]=(b-a)*.64/H;
      if(col[y]<cut)pigment.push(rgb(x,y));
      y=parents[x][y];
    }
    const confidence=pigment.length/W;
    if(confidence<.6)throw Error('Lash partly hidden. Narrow the box around one visible eye.');
    const median=quantile(width.filter(n=>n>0),.4);
    const knots=Array.from({length:17},(_,k)=>{
      const i=Math.round(k*(W-1)/16),radius=Math.max(1,Math.round(W/40));
      const window=a=>a.slice(Math.max(0,i-radius),i+radius+1);
      return [quantile(window(top),.5),clamp(quantile(window(width),.4),median*.35,median*1.42)];
    });
    const colors=pigment.sort((a,b)=>luma(a)-luma(b));
    const smooth=path=>path.map((v,i)=>.5*v+.25*(path[i-1]??v)+.25*(path[i+1]??v));
    return {top:smooth(knots.map(k=>k[0])),width:smooth(smooth(knots.map(k=>k[1]))),confidence,
      ink:colors[Math.floor(colors.length*.16)].slice(0,3),box};
  }

  function lash(shape,weight,spikes,outerLeft=false) {
    const w=1024,h=256,rgba=new ImageData(w,h);
    for(let x=0;x<w;x++){
      const u=(x+.5)/w,t=outerLeft?1-u:u;
      const top=at(shape.top,u),width=at(shape.width,u)*weight;
      const taper=ramp(0,.07,t)*ramp(1,.89,t);
      const root=top+width*(.15+.85*taper);
      for(let y=0;y<h;y++){
        const v=(y+.5)/h;
        let depth=Math.min(v-top,root-v);
        if(spikes>0)for(const [base,dx,dy] of [[.7,.052,.072],[.81,.07,.105],[.88,.084,.067]]){
          const along=(t-base)/dx;
          if(along<0||along>1)continue;
          const center=at(shape.top,outerLeft?1-base:base)+width*.46-(dy*spikes+width*.46)*along;
          depth=Math.max(depth,width*.37*(1-along)-Math.abs(v-center));
        }
        const i=(y*w+x)*4;
        rgba.data.set(shape.ink,i);
        rgba.data[i+3]=255*ramp(-.002,.002,depth)*ramp(0,.02,t)*ramp(1,.975,t);
      }
    }
    return rgba;
  }

  function palette(img,box) {
    const {w,h,get}=crop(img,box),colors=[];
    for(let j=0;j<64;j++)for(let i=0;i<64;i++){
      const c=get((i+.5)*w/64,(j+.5)*h/64);
      if(c[3]>=160)colors.push(c.slice(0,3));
    }
    if(colors.length<100)throw Error('Select visible hair');
    colors.sort((a,b)=>luma(a)-luma(b));
    return [.055,.32,.66,.91,.992].map(q=>colors[Math.floor(q*colors.length)]);
  }

  function hair(img,box,colors,strength,shine) {
    const {w,h,get}=crop(img,box);
    const output=new ImageData(w,h),values=[];
    for(let y=0;y<128;y++)for(let x=0;x<128;x++){
      const c=get((x+.5)*w/128,(y+.5)*h/128);
      if(c[3]>4)values.push(luma(c));
    }
    if(!values.length)throw Error('Select an existing strand texture');
    const anchors=[.055,.32,.66,.91,.992].map(q=>quantile(values,q));
    if(anchors[4]-anchors[0]<5)throw Error('The strand texture needs a visible tone gradient');
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const c=get(x,y),light=luma(c),i=(y*w+x)*4;
      let k=0;
      while(k<3 && light>anchors[k+1])k++;
      const f=clamp((light-anchors[k])/Math.max(1,anchors[k+1]-anchors[k]));
      const tint=mix(colors[k],colors[k+1],f);
      const shineMask=ramp(anchors[3],Math.max(anchors[3]+1,anchors[4]),light);
      const residual=clamp(light,anchors[0],anchors[4])-light;
      for(let j=0;j<3;j++){
        const mapped=tint[j]-residual*.6+shineMask*shine;
        output.data[i+j]=c[j]+strength*(mapped-c[j]);
      }
      output.data[i+3]=c[3];
    }
    return output;
  }
  return {trace,lash,palette,hair,at};
})();
