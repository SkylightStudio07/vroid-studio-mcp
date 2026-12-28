import {chromium} from 'playwright-core';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const [folder]=process.argv.slice(2);
const qa=JSON.parse(readFileSync(folder+'/Guard.json','utf8'));
const views=[90,125,-90,-125,70,-70,45,-45,0,180];
const {offsetPx,lateralPx,nasalPx}=qa.eyes.front[0];
const added=Object.values(qa.profiles.Portable.locks).reduce((sum,v)=>sum+v.addedTriangles,0);
const path=folder+'/Review.html';
const html=`<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>엔지니어 · 41차 검수</title>
<style>
*{box-sizing:border-box}body{background:#151820;color:#f0f2fa;font:16px/1.6 system-ui,sans-serif;margin:0}
main{margin:auto;max-width:1370px;padding:26px}header,nav,.bar{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
header,.bar{justify-content:space-between}h1{font-size:24px;margin:0}a{color:#80ddda;text-decoration:none}
nav{margin:18px 0}button{font:inherit;padding:5px 16px;border-radius:7px;border:1px solid #515768;background:transparent;color:inherit;cursor:pointer}
button[aria-pressed=true]{background:#87dfcd;color:#102728;border-color:transparent}
section{display:grid;grid-template-columns:1fr 1fr;gap:12px}figure{margin:0;background:#232735;border-radius:10px;overflow:hidden}
img{display:block;width:100%}figcaption{padding:10px 16px;color:#fad295}figure+figure figcaption{color:#9de5d5}
.bar{padding:12px 0;color:#b7c0d2;font-size:14px}article{margin-top:20px;padding-top:15px;border-top:1px solid #424958}
h2{font-size:18px}p{color:#c9cfdd}strong{color:#fff}
@media(max-width:740px){main{padding:14px}section{grid-template-columns:1fr}button{padding:5px 10px}}
</style>
<main><header><h1>엔지니어　/　헤드셋 옆머리 검수</h1><a href="Live.html">3D 뷰어 열기 ↗</a></header>
<nav>${views.map(v=>'<button data-view="'+v+'">'+(v===0?'정면':v===180?'후면':v+'°')+'</button>').join('')}</nav>
<div id="compare"><section>
<figure><img id="a" alt="기존 머리"><figcaption>40b　수정 전</figcaption></figure>
<figure><img id="b" alt="안쪽 머리층 추가"><figcaption>41　수정 후</figcaption></figure>
</section></div>
<div class="bar"><span id="angle"></span><span>10개 각도 · 각 구도에서 연속 3프레임 일치</span></div>
<article><h2>옆머리와 목덜미</h2>
<p>양쪽에 총 14개 머리카락 다발을 추가했습니다. 삼각형 ${added.toLocaleString('en-US')}개가 늘었습니다.
기준 자세에서 새 다발과 얼굴·몸·헤드셋·검사한 상의 사이의 교차는 0건입니다. 기존 머리카락과 장비 사이에는 교차가 남아 있습니다.</p>
<h2>시선과 눈 감기</h2>
<p>정면 확대에서 동공 중심 오차는 양쪽 모두 ${Math.abs(offsetPx)}px입니다. 같은 높이에서 코 쪽 흰자는 ${nasalPx}px, 바깥쪽은 ${lateralPx}px입니다.
<strong>좌우 6°에서는 안쪽으로 움직인 눈의 흰자 여유가 작습니다.</strong> 눈을 완전히 감았을 때 검사 영역에서 금색 홍채가 보이지 않았습니다. 눈꺼풀과 홍채의 기존 메시 교차 기록은 유지했습니다.</p>
<nav><a href="Axis.png">동공 비교</a> · <a href="Gaze.png">좌우 시선</a> · <a href="Closure.png">눈 감기</a> · <a href="Unity/GearResults/Side.png">Unity 측면</a> · <a href="Guard.json">검사 기록</a></nav>
</article></main>
<script>
const views=${JSON.stringify(qa.orbit)};
for(const button of document.querySelectorAll('button'))button.onclick=()=>{
 const yaw=button.dataset.view, detail=[90,125].includes(Math.abs(yaw));
 document.getElementById('a').src='Orbit/'+(detail?'Prior':'Parent')+yaw+'.png';
 document.getElementById('b').src='Orbit/'+(detail?'Detail':'Current')+yaw+'.png';
 for(const b of document.querySelectorAll('button'))b.setAttribute('aria-pressed',b===button);
 document.getElementById('angle').textContent=yaw+'°　·　확대 검사에서 사라진 외곽 픽셀 '+views[yaw].lostSilhouette+'개';
};
document.querySelector('button').click();
</script></html>`;
writeFileSync(path,html,{flag:'wx'});
const browser=await chromium.launch({channel:'chrome'});
try {
  const page=await browser.newPage({viewport:{width:1300,height:920}});
  await page.goto(pathToFileURL(path).href);
  for(const yaw of views) {
    await page.locator('[data-view="'+yaw+'"]').click();
    await page.evaluate(()=>Promise.all(Array.from(document.images,i=>i.decode())));
    if(yaw===90 || yaw===125) await page.locator('#compare').screenshot({path:folder+'/Compare'+yaw+'.png'});
  }
} finally {await browser.close()}
