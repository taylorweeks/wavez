// A copy of the page that finds and loads every song at once, without sound: for playing thousands of rounds
const fs=require('fs'),path=require('path'),{out}=require('./common.js');
let s=fs.readFileSync(path.join(__dirname,'..','page.html'),'utf8');
for(const [a,b] of [['await findTrack(song)',"(window.__bad?.has(song.title) ? null : {preview: 'x', title: song.title})"],['audio: await loadAudio(track.preview)','audio: {duration: 30, length: 1, numberOfChannels: 1, sampleRate: 8000}'],['window.__test?.({','window.__test?.({nextRound, saved: () => saved, ']]){
  if(s.split(a).length!==2)throw Error('page.html no longer has exactly one: '+a);s=s.replace(a,()=>b);
}
const to=path.join(out,'quiet.html'),mine=to+'.'+process.pid;fs.writeFileSync(mine,s);fs.renameSync(mine,to);   // (whole at once: another test may be reading it)
