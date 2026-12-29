// Runs every test, or those named: node run.js duels coop. One at a time, as the online ones share a port.
const {spawnSync}=require('child_process'),all=['solo','guess','rounds','coop','duels','duels-local','replay','partial','shuffle'];
let bad=0;for(const n of process.argv.length>2?process.argv.slice(2):all){
  const t=Date.now(),r=spawnSync('node',[__dirname+'/'+n+'.js'],{encoding:'utf8',timeout:300000}),o=(r.stdout||'')+(r.stderr||''),ok=(o.match(/^ok /gm)||[]).length,no=o.split('\n').filter(l=>/^(FAIL|CRASH)/.test(l)),failed=no.length||r.status!==0||!ok;
  console.log((failed?'FAIL ':'ok   ')+n.padEnd(12),ok+' passed',((Date.now()-t)/1000).toFixed(0)+'s');if(failed){bad++;console.log(no.length?no.join('\n'):o.slice(-1500))}
}
process.exit(bad?1:0);
