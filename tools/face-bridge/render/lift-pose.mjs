export const paired = ['Signature','Smirk','TalkWarm'];

export function pose(manager, name, strength, close=0, speech=0) {
  if (![strength, close, speech].every(x=>Number.isFinite(x)&&x>=0&&x<=1))
    throw Error('Invalid expression mix');
  const closed=name+'Closed';
  if (close && (!paired.includes(name) || !manager.getExpression(closed)))
    throw Error('Missing paired blink');
  manager.setValue(name,strength*(1-close));
  if (close) {
    manager.setValue(closed,strength*close);
    // Signature and Smirk already attenuate blink by the expression weight.
    manager.setValue('blink',name==='TalkWarm'?close*(1-strength):close);
  }
  if (speech) manager.setValue('aa',strength*speech);
}
