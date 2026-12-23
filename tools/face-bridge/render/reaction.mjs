import { paired } from './lift-pose.mjs';

const tracks=['gaze','yaw','pitch','roll','strength','blink','speech'];
export function curve(points,t) {
  for(let i=2;i<points.length;i+=2) {
    if(t>points[i]) continue;
    const x=Math.max(0,(t-points[i-2])/(points[i]-points[i-2]));
    const a=x*x*x*(10+x*(-15+6*x));
    return points[i-1]+(points[i+1]-points[i-1])*a;
  }
  return points.at(-1);
}

export function sample(clip,seconds) {
  if(!Number.isFinite(seconds)) throw Error('Invalid time');
  const t=Math.min(clip.duration,Math.max(0,seconds));
  const state={expression:clip.expression};
  for(const k of tracks) state[k]=curve(clip[k],t);
  return state;
}

export function validate(clip) {
  if(!paired.includes(clip.expression) || !Number.isFinite(clip.duration) || clip.duration<=0)
    throw Error('Invalid reaction');
  for(const k of tracks) {
    const p=clip[k];
    if(!Array.isArray(p)||p.length<2||p.length%2||p[0]!==0||p[1]!==0||p.at(-1)!==0)
      throw Error('Invalid loop '+k);
    for(let i=0;i<p.length;i+=2) {
      const v=p[i+1];
      if(!Number.isFinite(p[i]) || p[i]>clip.duration || (i>0&&p[i]<=p[i-2]) ||
        !Number.isFinite(v) || (tracks.indexOf(k)>=4 ? v<0||v>1 : Math.abs(v)>16))
        throw Error('Invalid knot '+k);
    }
  }
  return clip;
}
