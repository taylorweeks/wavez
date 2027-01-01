// Runs every test, or those named: node run.js duels coop. A few side by side, the longest first, each with a port of its own.
const {spawn}=require('child_process'),os=require('os');
const all=['duels','chaos','partial','shuffle','duels-local','coop','replay','rounds','solo','kept','awake','mix','speed','guess'],names=process.argv.length>2?process.argv.slice(2):all;
const atOnce=Math.max(1,Math.min(+process.env.AT_ONCE||3,Math.floor(os.cpus().length/1.3)));   // (more, and the tests that time the sound get slow answers)
let bad=0,next=0;const began=Date.now();
const one=n=>new Promise(done=>{
  const t=Date.now(),p=spawn('node',[__dirname+'/'+n+'.js'],{env:{...process.env,PEER_PORT:9111+all.concat(names).indexOf(n)}});let o='';
  p.stdout.on('data',d=>o+=d);p.stderr.on('data',d=>o+=d);const stop=setTimeout(()=>p.kill(),300000);
  p.on('close',code=>{
    clearTimeout(stop);const ok=(o.match(/^ok /gm)||[]).length,no=o.split('\n').filter(l=>/^(FAIL|CRASH)/.test(l)),failed=no.length||code!==0||!ok;
    console.log((failed?'FAIL ':'ok   ')+n.padEnd(12),ok+' passed',((Date.now()-t)/1000).toFixed(0)+'s');if(failed){bad++;console.log(no.length?no.join('\n'):o.slice(-1500))}done();
  });
});
(async()=>{await Promise.all(Array.from({length:atOnce},async()=>{while(next<names.length)await one(names[next++])}));console.log(bad?bad+' failed':'all passed',((Date.now()-began)/1000).toFixed(0)+'s');process.exit(bad?1:0)})();
