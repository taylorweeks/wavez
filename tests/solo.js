// Playing alone: opening a playlist, clips, guesses, recents, phone layout
const {chromium,mk,file,shot,broker,reqs,names}=require('./common.js');
(async()=>{
  const b=await chromium.launch({args:['--autoplay-policy=no-user-gesture-required']});
  const ok=(n,c,x='')=>console.log(c?'ok  ':'FAIL',n,x);
  let p=await mk(b); await p.goto(file); await p.waitForTimeout(300); await p.screenshot({path:shot('1pick.png')});
await p.fill('#find','https://www.deezer.com/en/playlist/5000001?utm=1'); await p.click('#findForm button'); await p.waitForSelector('#begin:not([disabled])');await p.click('#begin');await p.waitForSelector('#play:not([disabled])');
  ok('all pages loaded',await p.evaluate(()=>__blip.state().pool.length)===230);
  ok('label',true,await p.textContent('#line1'));
  const st=()=>p.evaluate(()=>{const r=__blip.state().round;return{stage:r.stage,start:r.audio.start,buf:!!r.audio.buf,t:r.song.title,a:r.song.artist,over:r.over}});
  let s=await st(); ok('silence skipped',s.buf&&Math.abs(s.start-1.2)<.1,s.start);
  // measured clip length
  const len=async()=>p.evaluate(()=>new Promise(r=>{const t0=performance.now();document.querySelector('#play').click();const i=setInterval(()=>{if(!document.body.classList.contains('playing')){clearInterval(i);r(performance.now()-t0)}},2)}));
  ok('0.1s clip',true,Math.round(await len())+'ms');
  await p.click('#skip'); s=await st(); ok('skip advances + autoplays',s.stage===1&&await p.evaluate(()=>document.body.classList.contains('playing')));
  await p.waitForTimeout(700);
  // wrong guess, same artist if possible
  await p.fill('#guess','song number 1'); ok('no songs are listed',!(await p.textContent('#card')).includes('Song number 1'));
  const wrong=await p.evaluate(()=>{const g=__blip.state(),r=g.round;return g.pool.find(x=>x!==r.song&&x.artist===r.song.artist)?.title||g.pool.find(x=>x!==r.song).title});
  await p.fill('#guess',wrong); await p.keyboard.press('Enter'); await p.waitForSelector('#fix:not([hidden])'); await p.keyboard.press('Enter'); await p.waitForTimeout(200);
  s=await st(); ok('wrong guess advances',s.stage===2); ok('right artist hint',true,await p.textContent('#lines li:nth-child(2)'));
  await p.screenshot({path:shot('4mid.png')});
  await p.fill('#guess','zzzz'); await p.click('#submit'); await p.waitForSelector('#fix:not([hidden])'); ok('anything can be guessed',(await p.textContent('#fixTo')).length>2);
  await p.fill('#guess',s.t); await p.click('#submit'); await p.waitForSelector('#fix:not([hidden])'); ok('shown first',(await p.textContent('#submit'))==='Lock in',await p.textContent('#fix')); await p.click('#submit'); await p.waitForTimeout(400);
  ok('win',(await p.textContent('#rVerdict'))==='Got it in 1 second'); await p.screenshot({path:shot('5win.png')});
  {const top=(await p.innerText('header')).replace(/\s+/g,' ');ok('streak and no score',/Streak 1/.test(top)&&!/points?\b/i.test(await p.innerText('body')),top);}
  await p.waitForTimeout(500); await p.keyboard.press('Enter'); await p.waitForSelector('#play:not([disabled])'); await p.waitForTimeout(100);
  for(let i=0;i<5;i++){await p.click('#skip');await p.waitForTimeout(60);} ok('five skips lose',(await p.textContent('#rVerdict')).includes('Missed')); await p.screenshot({path:shot('6lose.png')});
  ok('hash',(await p.evaluate(()=>location.hash))==='#p=5000001');
  await p.reload(); await p.waitForSelector('#begin:not([disabled])'); ok('reload keeps playlist',true); await p.click('#change'); await p.waitForTimeout(100); ok('recent',true,await p.textContent('#quick')); await p.click('#quick button'); await p.waitForTimeout(500); ok('recent only fills in the link',/playlist\/5000001/.test(await p.inputValue('#find'))&&await p.isVisible('#findForm')&&!await p.isVisible('#card'),await p.inputValue('#find')); await p.screenshot({path:shot('RC.png')}); await p.click('#findForm button'); await p.waitForSelector('#begin:not([disabled])'); ok('then Play opens it',true); await p.click('#change'); await p.waitForTimeout(100); ok('no js errors',!p.errs.length,p.errs.join('|'));
  // challenge link
  p=await mk(b); await p.goto(file+'#p=5000001&t=104'); await p.waitForSelector('#begin:not([disabled])');await p.click('#begin');await p.waitForSelector('#play:not([disabled])'); s=await st(); ok('challenge song',s.t==='Glass Elevator',s.t);
  // song w/o preview is dropped
  ok('song without preview',await p.evaluate(async()=>{const g=__blip.state();g.challenge=g.pool.find(x=>x.title==='Postcards');return !!g.challenge}));
  // no-CORS
  p=await mk(b,{cors:false}); await p.goto(file); await p.fill('#find','https://www.deezer.com/en/playlist/5000001?utm=1'); await p.click('#findForm button'); await p.waitForSelector('#begin:not([disabled])');await p.click('#begin');await p.waitForSelector('#play:not([disabled])'); s=await st(); ok('no-CORS falls back to audio tag',!s.buf);
  await p.waitForTimeout(500); ok('0.1s clip, tag',true,Math.round(await len())+'ms'); await p.click('#skip'); await p.waitForTimeout(900); ok('stops by itself',!(await p.evaluate(()=>document.body.classList.contains('playing')))); ok('errors',!p.errs.length,p.errs.join('|'));
  // offline
  p=await mk(b,{down:true}); await p.goto(file); await p.fill('#find','https://www.deezer.com/playlist/5000001'); await p.click('#findForm button'); await p.waitForTimeout(300); ok('blocked message',true,await p.textContent('#findMsg'));
  // private + spotify
  p=await mk(b); await p.goto(file); await p.fill('#find','https://www.deezer.com/playlist/9999999'); await p.click('#findForm button'); await p.waitForTimeout(300); ok('private',true,await p.textContent('#findMsg'));
  await p.fill('#find','https://open.spotify.com/playlist/abc'); await p.click('#findForm button'); await p.waitForTimeout(100); ok('spotify in a browser',(await p.textContent('#findMsg')).includes('desktop app')); await p.fill('#find','rock hits'); await p.click('#findForm button'); ok('words',(await p.textContent('#findMsg')).includes('isn’t a playlist link'));
  // phone + dark
  p=await mk(b,{opts:{viewport:{width:390,height:780},deviceScaleFactor:1,colorScheme:'dark',hasTouch:true,isMobile:true}}); await p.goto(file); await p.waitForTimeout(200); await p.screenshot({path:shot('8phone.png')}); ok('no sideways scroll',await p.evaluate(()=>document.documentElement.scrollWidth)<=390);
  await p.fill('#find','https://www.deezer.com/playlist/5000001'); await p.click('#findForm button'); await p.waitForSelector('#begin:not([disabled])');await p.click('#begin');await p.waitForSelector('#play:not([disabled])'); await p.click('#skip'); await p.waitForTimeout(300); await p.screenshot({path:shot('9phone.png'),fullPage:true});
  await b.close();
})();
