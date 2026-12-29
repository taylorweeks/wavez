// The shuffle, and the game's use of it, with 5,000 songs
const {chromium,out}=require('./common.js');require('./quiet.js');
(async()=>{const b=await chromium.launch();const c=await b.newContext();const p=await c.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
await p.addInitScript(()=>{window.__test=o=>window.B=o});await c.route('**/*',r=>r.request().url().startsWith('file:')?r.continue():r.abort());
const url='file://'+out+'/quiet.html';await p.goto(url);
const N=5000;const ok=(n,v,x)=>console.log(v?'ok  ':'FAIL',n,x??'');
{const x=(await p.evaluate(N=>{
  const R=1500,K=50,cell=new Uint32Array(N*K),first=new Uint32Array(N);let follow=0,rho=0,rho2=0,same=0;const a=Array.from({length:N},(_,i)=>i);
  for(let r=0;r<R;r++){const s=B.shuffle(a);first[s[N-1]]++;let d=0;for(let i=0;i<N;i++){cell[s[i]*K+(i*K/N|0)]++;d+=(s[i]-i)**2;if(i&&s[i]===s[i-1]+1)follow++;if(s[i]===i)same++}const q=1-6*d/(N*(N*N-1));rho+=q;rho2+=q*q}
  const e=R/K;let x=0;for(const v of cell)x+=(v-e)**2/e;const df=(N-1)*(K-1);let f=0;const fe=R/N;for(const v of first)f+=(v-fe)**2/fe;
  return{runs:R,positions_z:(x-df)/Math.sqrt(2*df),firstSong_z:(f-(N-1))/Math.sqrt(2*(N-1)),followsPerShuffle:follow/R,sameSpotPerShuffle:same/R,meanCorr:rho/R,corr_z:rho/R/Math.sqrt(1/(N-1)/R)}},N));ok('every song as likely anywhere in the order (z under 5)',[x.positions_z,x.firstSong_z,x.corr_z].every(z=>Math.abs(z)<5),JSON.stringify(x))}
{const x=(await p.evaluate(N=>{const h=new Uint32Array(N),D=5e6;for(let i=0;i<D;i++)h[B.random(N)]++;const e=D/N;let x=0;for(const v of h)x+=(v-e)**2/e;return{draws:D,z:(x-(N-1))/Math.sqrt(2*(N-1)),min:Math.min(...h),max:Math.max(...h),expected:e}},N));ok('every number as likely',Math.abs(x.z)<5,JSON.stringify(x))}
// the game itself, closed and reopened between sittings
const sit=async(k,bad)=>p.evaluate(async([N,k,bad])=>{window.__bad=new Set(bad);const songs=Array.from({length:N},(_,i)=>({title:'Tune '+i+'x',artist:'Band '+(i%700)}));B.startGame({id:'big',title:'Big',songs});B.setRounds(0);const G=B.state();G.at='play';const out=[];for(let i=0;i<k;i++){await B.nextRound();if(!B.state().round)break;out.push(+B.state().round.song.title.match(/\d+/)[0])}return out},[N,k,bad]);
let t=Date.now(),all=[];for(const k of [1700,1500,1800]){all.push(...await sit(k,[]));await p.waitForTimeout(600);await p.reload()}
ok('closed and reopened twice: all 5,000 once each',all.length===N&&new Set(all).size===N);
const two=await sit(10000,[]);const A=two.slice(0,N),Z=two.slice(N);const at=new Map(A.map((x,i)=>[x,i]));let d=0;Z.forEach((x,i)=>d+=(at.get(x)-i)**2);let w=0;all.forEach((x,i)=>w+=(at.get(x)-i)**2);
ok('endless: all, then all again in a new order',new Set(A).size===N&&new Set(Z).size===N&&Math.abs(1-6*d/(N*(N*N-1)))<.08&&!two.some((x,i)=>x===two[i-1]));
await p.evaluate(()=>localStorage.clear());await p.reload();
const bad=Array.from({length:400},(_,i)=>'Tune '+(i*12)+'x');const m=await sit(9200,bad);ok('400 that can’t be played are left out, the others still once each',new Set(m.slice(0,4600)).size===4600&&new Set(m.slice(4600)).size===4600&&!m.some(x=>bad.includes('Tune '+x+'x')));
ok('no js errors',!errs.length,errs.slice(0,3).join());await b.close()})().catch(e=>{console.log('CRASH',e.message);process.exit(1)});
