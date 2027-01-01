// What has to stay instant, on a computer slowed down 4 times to be like a phone. The limits are several times what it takes now
const {chromium,out}=require('./common.js');require('./quiet.js');
(async()=>{const b=await chromium.launch(),c=await b.newContext(),p=await c.newPage();await p.addInitScript(()=>{window.__test=o=>window.B=o});await c.route('**/*',r=>r.request().url().startsWith('file:')?r.continue():r.abort());await p.goto('file://'+out+'/quiet.html');await (await c.newCDPSession(p)).send('Emulation.setCPUThrottlingRate',{rate:4});
 const took=await p.evaluate(()=>{
  const words=['love','night','river','golden','heart','summer','ghost','electric','paper','moon','the way you'],songs=Array.from({length:5000},(_,i)=>({title:`${words[i%11]} ${words[(i*7+3)%11]} ${words[(i/11|0)%11]} ${i}${i%5?'':' (feat. Somebody) - Remastered 2011'}`,artist:`Band ${i%700}${i%3?'':', Friends & Co'}`}));
  const middle=(times,f)=>{const a=[];for(let i=0;i<times;i++){const t=performance.now();f(i);a.push(performance.now()-t)}return a.sort((x,y)=>x-y)[times>>1]};
  const start=middle(5,()=>B.startGame({id:'',title:'t',songs:songs.map(s=>({...s}))}));B.closest('first');return{start,guess:middle(15,i=>B.closest(['golden hart river 17','unrelated thing altogether','lvoe nigth','summer','paper mon'][i%5]))}});
 for(const [what,ms,most] of [['starting a game of 5,000 songs',took.start,400],['a guess among 5,000 songs',took.guess,120]])console.log(ms<most?'ok  ':'FAIL',what,`${ms.toFixed(0)} ms, ${most} at most`);
 await b.close()})().catch(e=>{console.log('CRASH',e.message);process.exit(1)});
