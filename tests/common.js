// A stand-in for Deezer (a playlist of 230 songs, one tone as every preview) and a page to play in.
const {chromium}=require('playwright'),fs=require('fs');
const mp3=fs.readFileSync(__dirname+'/tone.mp3');
const path=require('path'),out=path.join(__dirname,'out');fs.mkdirSync(out,{recursive:true});
const file=process.env.PAGE||'file://'+path.join(__dirname,'..','page.html');
const port=+process.env.PEER_PORT||9111;   // (run.js gives each test its own, so they can run side by side)
const shot=n=>path.join(out,n);   // screenshots, to look at
const art='https://cdn-images.dzcdn.net/a.svg';
const names=[['Marigold Avenue','The Lantern Club'],['Second Hand Moon (feat. Ivo)','The Lantern Club'],['Paper Boats - Remastered 2011','Oda Reyes'],['Tyre Swing','Oda Reyes'],['Glass Elevator','Night Bus'],['Cold Coffee','Night Bus'],['Half Past Never','Juno Vale'],['Postcards','Juno Vale']];
const tracks=Array.from({length:230},(_,i)=>({id:100+i,title:i<8?names[i][0]:`Song number ${i}`,artist:{name:i<8?names[i][1]:`Band ${i%20}`},link:'https://www.deezer.com/track/'+(100+i),preview:i===7?'':'https://cdnt-preview.dzcdn.net/'+i+'.mp3',album:{cover_medium:art}}));
const reqs=[];
async function mk(b,{cors=true,down=false,opts={}}={}){
  const c=await b.newContext({viewport:{width:1280,height:800},...opts}); const p=await c.newPage(); await p.addInitScript(port=>{window.__test=o=>window.__blip=o;window.WAVEZ_PEER={host:'127.0.0.1',port,path:'/p',config:{iceServers:[]}}},port); p.errs=[];
  p.on('pageerror',e=>p.errs.push(e.message)); p.on('console',m=>m.type()==='error'&&!/CORS|ERR_FAILED|net::/.test(m.text())&&p.errs.push(m.text()));
  await c.route(/^https?:/,async r=>{
    const u=new URL(r.request().url()); if(u.hostname==='127.0.0.1')return r.continue(); reqs.push(u.href);
    if(u.host==='api.deezer.com'){
      if(down) return r.abort();
      let d,q=u.searchParams,m;
      if(u.pathname==='/playlist/5000001') d={id:5000001,title:'Late summer drive, the very long mix',nb_tracks:230,tracks:{data:tracks.slice(0,100)}};
      else if(u.pathname==='/playlist/5000002') d={id:5000002,title:'Kitchen radio',nb_tracks:40,tracks:{data:tracks.slice(210).concat(Array.from({length:20},(_,i)=>({...tracks[20],id:900+i,title:`Kitchen tune ${i}`,artist:{name:'The Pans'}})))}};
      else if(u.pathname==='/playlist/5000001/tracks') d={data:tracks.slice(+q.get('index'),+q.get('index')+100)};
      else if(m=u.pathname.match(/^\/track\/(\d+)$/)) d=tracks.find(t=>t.id==m[1])||{...tracks[20],id:+m[1],title:`Kitchen tune ${m[1]-900}`,artist:{name:'The Pans'}};
      else if(m=u.pathname.match(/^\/track\/isrc:(.+)$/)) d=m[1]==='USABC1234567'?tracks[0]:{error:{code:800,message:'no data'}};
      else if(u.pathname==='/search/playlist') d={data:[{id:5000001,title:'Late summer <b>drive</b>',nb_tracks:230,picture_small:art,user:{name:'mira'}},{id:6,title:'90s',nb_tracks:50,user:{name:'x'}}]};
      else if(u.pathname==='/search') { const s=q.get('q').toLowerCase(); d={data:tracks.filter(t=>s.includes(t.title.toLowerCase().split(/ [(-]/)[0]))}; }
      else d={error:{code:800,message:'no data',type:'DataException'}};
      return r.fulfill({contentType:'application/javascript',body:q.get('callback')+'('+JSON.stringify(d)+')'});
    }
    if(u.host==='cdnt-preview.dzcdn.net'&&!cors&&r.request().resourceType()==='fetch') return r.abort();
    if(u.host==='cdnt-preview.dzcdn.net') return r.fulfill({contentType:'audio/mpeg',body:mp3,headers:{...(cors&&{'access-control-allow-origin':'*'}),'accept-ranges':'bytes'}});
    if(u.href===art) return r.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path fill="#e07" d="M0 0h10v10H0z"/><circle fill="#fc3" cx="5" cy="5" r="3"/></svg>'});
    return r.abort();
  });
  return p;
}
// People find each other through PeerJS's service; the tests run their own, on this port
function broker(){require('peer').PeerServer({port,host:'127.0.0.1',path:'/p'});return new Promise(r=>setTimeout(r,500))}
module.exports={port,chromium,mk,file,reqs,names,shot,out,broker};
