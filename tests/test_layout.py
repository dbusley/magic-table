"""What only a browser can measure: the strip of spec 076, the movement and the hand of spec 077, and the
room for the coach's tag of spec 067."""

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which('node')
# Puppeteer's headless shell, where this computer has one. Never a person's own browser.
SHELL = os.environ.get('MAGIC_TABLE_HEADLESS_SHELL') or next(
    iter(
        sorted(
            glob.glob(
                os.path.expanduser(
                    '~/.cache/puppeteer/chrome-headless-shell/*/*/chrome-headless-shell'
                )
            )
        )[::-1]
    ),
    None,
)

# A stand-in server on 127.0.0.1, and the browser over a pipe. What it finds wrong, it writes out.
MEASURE = r"""
const http=require('http'),fs=require('fs'),{spawn}=require('child_process');
const[,,shell,profile,file,bars]=process.argv,page=fs.readFileSync(file);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const mine=['Goblin Guide','Monastery Swiftspear','Hired Claw','Heartfire Hero','Manifold Mouse'];
const theirs=['Aven Interrupter','Adorned Pouncer','Resolute Reinforcements','Sheltered by Ghosts Bearer','Cat Token'];
const hand=['Mountain','Burst Lightning','Burst Lightning','Kumano Faces Kakkazan','Emberheart Challenger','Mountain','Lightning Strike'];
const cards={},keys={};[...mine,...theirs,...hand,'Plains'].forEach((n,i)=>{cards[n]={cost:'{R}',type:'Creature',text:'Haste'};keys[n]=(i+1).toString(16).padStart(32,'0')});
for(const n of['Mountain','Plains'])cards[n]={cost:'',type:'Basic Land - '+n,text:''};
const creature=(id,name,own)=>({id,name,zone:'Battlefield',mine:own,creature:true,power:2,toughness:2});
const land=(id,name,own)=>({id,name,zone:'Battlefield',mine:own,land:true});
const you={name:'Ada',life:17,library:40,handSize:7,graveyard:[],exile:[],battlefield:[...mine.map((n,i)=>creature(10+i,n,true)),...[30,31,32].map(i=>land(i,'Mountain',true))]};
const them={name:'Ben',life:12,library:39,handSize:4,graveyard:[],exile:[],battlefield:[...theirs.map((n,i)=>creature(50+i,n,false)),land(70,'Plains',false)]};
const ask=(ids,more)=>Object.assign({turn:7,phase:'MAIN1',yourTurn:true,you,them,hand:hand.map((n,i)=>({id:100+i,name:n})),cards,said:[],stack:[],pool:{R:2},
  question:{kind:'priority',title:'',min:1,max:1,choices:[{id:'#0',kind:'tap',card:land(30,'Mountain',true),color:'R'},...ids.map(id=>({id,kind:id,label:id}))]}},more);
// the longest sentences there are, each with the warning about floating mana
const asks={main:ask(['pass','next','turn']),second:ask(['pass','next','turn'],{phase:'MAIN2'}),
  theirs:ask(['pass','next','turn'],{yourTurn:false,phase:'COMBAT_DECLARE_BLOCKERS'})};
const frame={turn:7,phase:'MAIN1',active:'Ada',at:0,nlog:1,log:['Turn: Turn 7 (Ada)'],stack:[],players:[you,them].map(p=>({name:p.name,life:p.life,lib:p.library,
  hand:p==you?hand.map((n,i)=>({i:100+i,n})):[1,2,3,4].map(()=>({i:0,n:''})),gy:[],ex:[],bf:p.battlefield.map(c=>Object.assign({i:c.id,n:c.name},c.creature?{pt:'2/2'}:{l:1}))}))};
// a server for each size, so that the sizes are measured at the same time
const table=()=>{let decision=0,view=null,refuse='',has=0,coach=null,full=false,over=null,down=false;const frames=[frame],posts=[];
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://x');
  const send=(type,body)=>{res.writeHead(200,{'Content-Type':type});res.end(body)},json=x=>send('application/json',JSON.stringify(x));
  if(u.pathname=='/')return send('text/html; charset=utf-8',page);
  if(/^\/(picture\/|ada|ben)/.test(u.pathname))return send('image/svg+xml','<svg xmlns="http://www.w3.org/2000/svg" width="244" height="340"><rect width="244" height="340" fill="#57675f"/></svg>');
  if(u.pathname=='/games')return json([]);
  if(u.pathname=='/options')return json({launch:true,running:true,person:true,note:'',error:'',decks:[],models:[]});
  if(req.method=='POST'){let body='';req.on('data',d=>body+=d);return req.on('end',()=>{if(req.url=='/answer')posts.push(JSON.parse(body).answer);if(!refuse)decision=0;json({error:refuse})})}
  if(u.pathname!='/game'){res.writeHead(404);return res.end()}
  if(down)return req.socket.destroy();
  const a={id:'g1',live:true,frames:frames.slice(+u.searchParams.get('from')),feed:[],cards,result:'',record:'',over:'',pictures:keys,people:['Ada'],pilots:['you',"Forge's AI"],decks:['Mono-Red','Auras']};
  if(u.searchParams.get('as')){has=+u.searchParams.get('decision');a.seat={name:'Ada',decision,pictures:1,problem:'',revealed:[],fullControl:full};if(coach)a.seat.coach=coach;if(decision&&decision!=+u.searchParams.get('decision'))a.seat.view=view}
  if(a.seat&&a.seat.view&&a.seat.view.offers)a.seat.names=a.seat.view.offers;
  json(Object.assign(a,over))});
return{server,frames,posts,get decision(){return decision},set decision(d){decision=d},get has(){return has},set view(v){view=v},set refuse(r){refuse=r},set down(d){down=d},refusal:()=>refuse,set coach(c){coach=c},set full(f){full=f},set over(o){over=o}}};

// Scroll bars that take room, or none, whatever is plugged in. A Mac shows them for good only with a mouse, unless the
// program is told: the argument is for this browser alone and changes no setting. It takes the place of the first page,
// which would be one page too many. Elsewhere the browser's bars take room as they are.
const way=bars=='none'?['--hide-scrollbars','about:blank']:process.platform=='darwin'?['-AppleShowScrollBars','Always']:['about:blank'];
// how much width a scroll bar takes from its box
const BAR=`(()=>{const d=document.createElement('div');d.style.cssText='width:100px;overflow:scroll';document.body.append(d);const w=d.offsetWidth-d.clientWidth;d.remove();return w})()`;

(async()=>{
const child=spawn(shell,['--remote-debugging-pipe',`--user-data-dir=${profile}`,'--no-first-run','--mute-audio','--disable-background-networking',
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',...way],{stdio:['ignore','ignore','ignore','pipe','pipe']});
let n=0,buf='';const waiting=new Map(),wrong=[];
child.stdio[4].on('data',d=>{buf+=d;let i;while((i=buf.indexOf('\0'))>=0){const m=JSON.parse(buf.slice(0,i));buf=buf.slice(i+1);
  if(m.id&&waiting.has(m.id)){const[ok,no]=waiting.get(m.id);waiting.delete(m.id);m.error?no(Error(m.error.message)):ok(m.result)}
  else if(m.method=='Runtime.exceptionThrown')wrong.push(m.params.exceptionDetails.text)}});
const send=(method,params={},sessionId)=>new Promise((ok,no)=>{const id=++n;waiting.set(id,[ok,no]);child.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0')});
const servers=[];
// a server and a window of this size, with the page on its way
const open=async([w,h])=>{const T=table(),server=T.server,at=`${w}x${h}`;servers.push(server);
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const{targetId}=await send('Target.createTarget',{url:'about:blank',newWindow:true}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
const cdp=(m,p)=>send(m,p,sessionId);await cdp('Runtime.enable');
const run=async code=>{const r=await cdp('Runtime.evaluate',{expression:code,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception.description);return r.result.value};
const until=async code=>{for(let i=0;i<100;i++){if(await run(code).catch(()=>false))return;await sleep(100)}throw Error('never: '+code)};
const check=(ok,what)=>{if(!ok)wrong.push(what)};
// until the page asks with this decision in hand, and the guard of a new question is over
const comes=async v=>{T.view=v;const d=++T.decision;for(let i=0;T.has!=d;i++){if(i>100)throw Error('the page never had decision '+d);await sleep(100)}await sleep(600)};
// each pass sentence is all there, and inside the strip and the window
const SENTENCES=`(()=>{const s=document.querySelector('#ask').getBoundingClientRect();return[...document.querySelectorAll('#pass p')].map(p=>{const b=p.getBoundingClientRect();
  return{text:p.textContent,whole:p.scrollHeight<=p.clientHeight&&p.scrollWidth<=p.clientWidth&&b.height>0&&b.width>60&&b.bottom<=s.bottom+.5&&b.right<=innerWidth}})})()`;
// a message: how wide its line is, how much of its own text shows, and whether all of it does
const SAID=id=>`(()=>{const x=document.querySelector('${id}'),line=document.querySelector('#said').getBoundingClientRect(),strip=document.querySelector('#ask').getBoundingClientRect(),
  r=document.createRange();r.selectNodeContents(x);const b=r.getBoundingClientRect(),s=document.querySelector('#said');
  return{line:line.width/strip.width,shows:b.width,inside:b.right<=line.right+.5&&b.bottom<=line.bottom+.5,open:s.scrollWidth<=s.clientWidth+1&&s.scrollHeight<=s.clientHeight+1,tab:s.tabIndex,text:x.textContent}})()`;
  await cdp('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:false});
  await cdp('Page.navigate',{url:'about:blank'});await cdp('Page.navigate',{url:`http://127.0.0.1:${server.address().port}/`});
  await until(`!!document.querySelector('#q')`);
  const bar=await run(BAR);check(bars=='none'?!bar:bar>=10,`the browser's scroll bars take ${bar} px: this run did not measure ${bars=='none'?'bars that take no room':'permanent scroll bars'}`);
  return{T,at,cdp,run,until,comes,check,SENTENCES,SAID}};
// spec 077: nine cards in hand have pictures where they fit in one line, and the creatures keep their room
const nine=[...hand,'Kumano Faces Kakkazan','Emberheart Challenger'].map((n,i)=>({id:100+i,name:n}));
const HAND=`(()=>{const c=[...document.querySelectorAll('.me>.h>.c')],img=c.flatMap(x=>[...x.querySelectorAll('img')].filter(i=>i.offsetParent).map(i=>i.offsetWidth+'x'+i.offsetHeight));
  // a word of a name that is broken over two lines
  const broken=c.flatMap(x=>{const t=x.querySelector('.n').firstChild,r=document.createRange();return[...t.data.matchAll(/[^ -]+/g)].filter(m=>{r.setStart(t,m.index);r.setEnd(t,m.index+m[0].length);return r.getClientRects().length>1}).map(m=>m[0])});
  return{broken:broken.join(),img:img.join(),n:c.length,lines:new Set(c.map(x=>x.offsetTop)).size,high:[...new Set(c.map(x=>x.offsetHeight))],wide:[...new Set(c.map(x=>x.offsetWidth))],
  cut:c.filter(x=>x.offsetParent&&!x.closest('.small')&&[...x.querySelectorAll('span,i')].some(y=>{const r=y.getBoundingClientRect(),b=x.getBoundingClientRect();return y.scrollWidth>y.clientWidth+1&&y.clientWidth||r.right>b.right+.5||r.bottom>b.bottom+.5})).length,
  creature:[...document.querySelectorAll('.me .field .c')].map(x=>x.offsetWidth)[0],
  lives:[...document.querySelectorAll('.life')].filter(e=>{const b=e.getBoundingClientRect();return b.height>0&&b.top>=0&&b.bottom<=innerHeight}).length}})()`;
const hands=async size=>{const{at,run,until,comes,check}=await open(size),wide=size[0]==1440;
  await comes(ask(['pass','next','turn'],{hand:nine,you:Object.assign({},you,{battlefield:[...mine.map((n,i)=>creature(10+i,n,true)),land(30,'Mountain',true)]})}));
  // every picture has come: the page asks for one at a time
  if(wide)await until(`document.querySelectorAll('.me>.h img').length==9&&document.querySelectorAll('.me .field img').length==5`);await sleep(300);
  const h=await run(HAND);check(h.n==9&&h.lives==(size[0]<861?h.lives:2),`${at} hand: ${JSON.stringify(h)}`);
  if(wide)check(h.img==Array(9).fill('36x50').join()&&h.lines==1&&h.high.length==1&&h.wide.join()=='104'&&!h.cut&&!h.broken&&h.creature==174,`${at} hand with pictures: ${JSON.stringify(h)}`);
  else check(!h.img&&(size[0]<861||h.lines==1),`${at} a hand without pictures: ${JSON.stringify(h)}`)};
// spec 077: what a movement does to the page while it runs, and what it leaves
const crew=more=>[...mine.map((n,i)=>Object.assign(creature(10+i,n,true),(more||{})[10+i])),land(30,'Mountain',true)];
const board=(life,bf,theirs,stack,foe=12)=>ask(['pass','next','turn'],{you:Object.assign({},you,{life,battlefield:bf}),them:Object.assign({},them,{life:foe,battlefield:theirs}),stack,
  question:{kind:'priority',title:'',min:1,max:1,choices:[...bf.filter(c=>c.creature).map((c,i)=>({id:'#'+i,kind:'activate',card:c,cost:'{1}',text:'Grows'})),...['pass','next','turn'].map(id=>({id,kind:id,label:id}))]}});
const theirs0=them.battlefield,before077=board(17,crew(),theirs0,[]);
const after077=board(14,[...crew({11:{damage:1},12:{sick:true}}).filter(c=>c.id!=14)],[...theirs0,creature(59,'Elk Token',false)],[{card:200,name:'Lightning Strike',by:'Ben',text:'x'}],15);
// where layout puts each box, which no translate or scale changes. The offsets are added up, as a moved half becomes the parent
const BOXES=`JSON.stringify([...document.querySelectorAll('#table .c,#table .ld,#table .side,#table .field,#table button,#ask,#phases,header,footer')].map(e=>{let t=0,l=0;for(let x=e;x;x=x.offsetParent){t+=x.offsetTop;l+=x.offsetLeft}return[t,l,e.offsetWidth,e.offsetHeight]}).concat([[document.querySelector('#table').clientWidth,document.querySelector('#table').clientHeight,document.documentElement.scrollWidth]]))`;
const REACH=`[...document.querySelectorAll('#table .can,#pass button,#concede,#prev,#live')].filter(e=>{const r=e.getBoundingClientRect(),y=r.top+r.height/2;const f=e.closest('.field'),room=f&&f.getBoundingClientRect();return y>0&&y<innerHeight&&(!room||r.top>=room.top&&r.bottom<=room.bottom)&&!e.contains(document.elementFromPoint(r.left+r.width/2,y))}).map(e=>e.dataset.n||e.textContent)`;
// The halves shaken by hand and held at their first moment, where they have moved by nothing, and then at rest again.
// What each box shows on the screen is the same all three times, unless something in a half is placed from outside it
const SHAKEN=`(()=>{const at=()=>JSON.stringify([...document.querySelectorAll('#table .c,#table .ld,#table .side,#table .field,#table button,#ask,#phases,header,footer')].map(e=>{const r=e.getBoundingClientRect();return[r.x,r.y,r.width,r.height]})),
  sides=[...document.querySelectorAll('.side')],before=at();for(const s of sides)s.classList.add('fx-shake');
  const held=sides.flatMap(s=>s.getAnimations());for(const a of held){a.pause();a.currentTime=0}
  const during=at();for(const s of sides)s.classList.remove('fx-shake');return{held:held.length,same:before==during&&before==at()}})()`;
const TRACES=`[document.querySelectorAll('.fx-in,.fx-hurt,.fx-shake,.fx-big,.fx-cast,#fx *,.hit,.up').length,[...document.querySelectorAll('[style*="animation"]')].length,document.getAnimations().length]`;
// what each row of the table looks like while it moves: the style as the browser computes it
const LOOK=`(()=>{const q=s=>document.querySelector(s),style=(s,p)=>q(s)&&getComputedStyle(q(s),p),runs=(s,p)=>q(s)?style(s,p).animationName:'',
  rgb=(s,k='color',p)=>q(s)?style(s,p)[k].match(/[0-9.]+/g).map(Number):[0,0,0],red=s=>rgb(s)[0]>rgb(s)[1]+40,green=s=>rgb(s)[1]>rgb(s)[0]+40,
  moves=(s,k)=>!!q(s)&&q(s).getAnimations().some(a=>a.effect.getKeyframes().some(f=>f[k]&&!/^(none|0px|0px 0px|1)$/.test(f[k]))),gold=rgb('.fx-in','borderTopColor','::after');
  return{runs:['.fx-in','.fx-hurt','.side.fx-shake','.life.fx-big','.st.fx-cast','#fx .num'].map(s=>runs(s)).concat(runs('.fx-in','::after')).join(),
    moves:moves('.fx-in','translate')&&moves('.fx-hurt','translate')&&moves('.side.fx-shake','translate')&&moves('.life.fx-big','scale')&&moves('.st.fx-cast','scale')&&moves('#fx .num','translate'),
    colors:[red('.life.hit'),red('#fx .down'),green('.life.up'),green('#fx .gain'),gold[0]>gold[2]+80&&rgb('.fx-in','borderTopWidth','::after')[0]>=2,rgb('.st.fx-cast','backgroundColor')[0]>rgb('.st.fx-cast','backgroundColor')[2]+30].join(),
    copy:[...document.querySelectorAll('#fx .ghost img')].map(i=>getComputedStyle(i).visibility).join()}})()`;
// every picture that the board asks for has come, and the cards have their sizes. On a busy computer they come late
const PICTURED=`!asking&&withPictures().every(e=>{const k=keyOf(e.dataset.n);return!k||typeof pics[k]=='boolean'})`;
// The effects last 0.6 s, and a busy computer reads too late. So before a change the page's clock stands, its timers of
// that length wait, and each animation is paused in its middle as soon as it is there. goOn() lets all of it go on.
// The 600 is the time that viewer.html gives an effect, and has to follow it
const HOLD=`(()=>{const clock=Date.now,now=clock(),timer=window.setTimeout,late=[],held=new Set();
  Date.now=()=>now;window.setTimeout=(f,ms,...a)=>ms==600?(late.push(f),0):timer(f,ms,...a);
  const watch=new MutationObserver(()=>{for(const a of document.getAnimations())if(a.animationName&&!held.has(a)){held.add(a);a.pause();a.currentTime=300}});
  watch.observe(document,{subtree:true,childList:true,attributes:true});
  // the colour of a life total fades back after the effects. A short fade is brought to its end, as a busy
  // computer draws late. A long one is left, so that it is noticed
  window.goOn=()=>{watch.disconnect();Date.now=clock;window.setTimeout=timer;for(const a of held)if(a.playState=='paused')a.play();late.forEach(f=>f());
    for(const a of document.getAnimations())if(a instanceof CSSTransition&&a.effect.getComputedTiming().endTime<=200)a.finish()}})()`;
// the copies that lie on a card
const ON=`[...document.querySelectorAll('#fx .ghost')].flatMap(g=>{const a=g.getBoundingClientRect();return[...document.querySelectorAll('#table .c,#table .ld')].filter(c=>{const b=c.getBoundingClientRect();return a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1}).map(c=>c.dataset.n||c.textContent)})`;
// the second creature of each half leaves and the next slides into its place, then the last of each
const copies=async({T,until,run,check},what,wide)=>{for(const[gone,left]of[[[11,51],0],[[14,54],2]]){
    await sleep(700);T.view=before077;T.decision++;await until(`document.querySelectorAll('.field [data-i="11"],.field [data-i="51"],.field [data-i="14"],.field [data-i="54"]').length==4`);await sleep(700);await until(PICTURED);
    await run(HOLD);T.view=board(17,crew().filter(c=>c.id!=gone[0]),theirs0.filter(c=>c.id!=gone[1]),[]);T.decision++;
    await until(`!document.querySelector('.field [data-i="${gone[0]}"]')`);await sleep(100);
    const on=await run(ON),n=await run(`document.querySelectorAll('#fx .ghost').length`);await run('goOn()');
    check(!on.length&&(!wide||n==left),`${what}: ${n} copies after ${gone} left, lying on ${on}`)}};
// where a land slides into the place of the creature that left: one of your five, and the opponent's only one
const lone=async()=>{const only=[theirs0[0],theirs0[theirs0.length-1]];
  for(const[size,from,to,id]of[[[1280,720],before077,board(17,crew().filter(c=>c.id!=14),theirs0,[]),14],[[1440,813],board(17,crew(),only,[]),board(17,crew(),only.slice(1),[]),only[0].id]]){
    const{T,at,run,until,comes,check}=await open(size);await comes(from);await sleep(700);await until(PICTURED);await run(HOLD);T.view=to;T.decision++;
    await until(`!document.querySelector('.field [data-i="${id}"]')`);await sleep(100);const on=await run(ON);await run('goOn()');check(!on.length,`${at}: a copy lies on ${on}`)}};
const movement=async([size,less])=>{const page=await open(size),{T,at,cdp,run,until,comes,check}=page;
  if(less)await cdp('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  const what=`${at}${less?' with less motion':''} movement`;await comes(before077);await until(PICTURED);
  if(!less){await sleep(300);const s=await run(SHAKEN);check(s.held==2&&s.same,`${what}: a box jumps while its half shakes: ${JSON.stringify(s)}`)}
  // a half that shakes becomes what its boxes are placed from, and whole pixels added up from there can be one off. So
  // for what follows the halves are that before, during and after
  await run(`document.querySelectorAll('.side').forEach(s=>s.style.position='relative')`);
  await run(`document.querySelector('#prev').focus()`);
  await run(HOLD);T.view=after077;T.decision++;await until(`!!document.querySelector('.fx-hurt')&&!!document.querySelector('#fx .num')`);await sleep(150);
  const during=await run(BOXES),seen=await run(`[document.querySelectorAll('#fx .num').length,document.querySelectorAll('#fx .ghost').length,document.getAnimations().filter(a=>a.animationName).length,
    !!document.querySelector('.fx-in')&&!!document.querySelector('.fx-shake')&&!!document.querySelector('.fx-cast')&&!!document.querySelector('.life.hit'),document.activeElement.id]`);
  // a number that stays where it is, with less motion, hides no life total
  if(less)check(await run(`[...document.querySelectorAll('#fx .num')].every(n=>{const a=n.getBoundingClientRect();return[...document.querySelectorAll('.life')].every(l=>{const b=l.getBoundingClientRect();return a.bottom<=b.top+3||b.bottom<=a.top||a.right<=b.left||b.right<=a.left})})`),`${what}: a number lies on a life total`);
  const look=await run(LOOK),still=less?/^(none,){5}none,none$/:/^drop,shake,shake,big,grow,rise,fade$/;
  check(still.test(look.runs)&&(less||look.moves)&&look.colors=='true,true,true,true,true,true'&&/^(hidden(,hidden)*)?$/.test(look.copy)&&(size[0]!=1440||less||look.copy),`${what}: ${JSON.stringify(look)}`);
  check(seen[0]==3&&seen[3]&&seen[4]=='prev'&&(less?!seen[1]&&!seen[2]:(seen[1]==1||size[0]!=1440&&!seen[1])&&seen[2]>4),`${what}: ${JSON.stringify(seen)}`);
  const out=await run(REACH);check(!out.length,`${what}: out of reach: ${out}`);
  await run('goOn()');await sleep(700);check(await run(BOXES)==during,`${what}: a box was moved or changed its size`);
  const left=await run(TRACES);check(left.every(x=>!x),`${what}: traces ${left}`);
  if(!less&&size[0]>=900)await copies(page,what,size[0]==1440)};

const measure=async([w,h])=>{const{T,at,cdp,run,comes,check,SENTENCES,SAID}=await open([w,h]);
  const heights=new Set();
  for(const[name,v]of Object.entries(asks)){await comes(v);
    for(const p of await run(SENTENCES))check(p.whole,`${at} ${name}: cut: ${p.text}`);
    check(await run(`(()=>{const a=document.querySelector('#ask').getBoundingClientRect(),all=[...document.querySelectorAll('#ask button,#pass p,#q')].filter(e=>e.offsetParent).map(e=>e.getBoundingClientRect());
      return all.every((x,i)=>x.bottom<=a.bottom+.5&&all.every((y,j)=>i==j||x.right<=y.left+.5||y.right<=x.left+.5||x.bottom<=y.top+.5||y.bottom<=x.top+.5))})()`),`${at} ${name}: something in the strip lies over something else`);
    heights.add(await run(`document.querySelector('#ask').offsetHeight`))}
  check(heights.size==1,`${at}: the strip has more than one height: ${[...heights]}`);
  if(w>=900){check((await run(`[...document.querySelectorAll('.life')].filter(e=>{const b=e.getBoundingClientRect();return b.height>0&&b.top>=0&&b.bottom<=innerHeight}).length`))==2,`${at}: a life total is out of sight`)}
  if(w==1440)check((await run(`[...document.querySelectorAll('#table .field .c')].filter(c=>{const b=c.getBoundingClientRect(),f=c.closest('.field').getBoundingClientRect();return b.top<f.top-1||b.bottom>f.bottom+1}).length`))==0,`${at}: a card is cut off`);
  // a refusal, and what went by: each is read where it stands
  await comes(asks.main);T.refuse='That question is no longer open.';await run(`document.querySelector('#pass button').click()`);await sleep(500);
  let m=await run(SAID('#told'));check(m.line>.9&&m.shows>100&&(w<900||m.inside)&&m.text=='That question is no longer open.',`${at}: the refusal: ${JSON.stringify(m)}`);
  T.refuse='';await run(`document.querySelector('#pass button').click()`);await sleep(500);
  await comes(Object.assign({},asks.main,{you:Object.assign({},you,{life:9})}));
  m=await run(SAID('#went'));check(m.shows>100&&m.inside&&/life went from 17 to 9/.test(m.text),`${at}: what went by: ${JSON.stringify(m)}`);
  // a wide window holds a shown hand without being asked
  if(w>=1240){await comes(Object.assign({},asks.main,{said:[{kind:'revealed',zone:'Hand',cards:Array.from({length:8},()=>({name:'The Theorist, Jace Beleren'})),of:8}]}));
    m=await run(SAID('#told'));check(m.open&&m.inside&&m.text.length>200,`${at}: a shown hand is cut: ${JSON.stringify(m)}`)}
  // longer than the line: all of it under Tab and under the pointer
  const shown=Array.from({length:24},(_,i)=>({name:'Lightning Helix '+i}));
  await comes(Object.assign({},asks.main,{said:[{kind:'revealed',zone:'Hand',cards:shown,of:24}]}));
  m=await run(SAID('#told'));check(!m.open&&m.tab===0&&/Helix 23/.test(m.text),`${at}: a long message: ${JSON.stringify(m)}`);
  await run(`document.querySelector('#said').focus()`);m=await run(SAID('#told'));check(m.open,`${at}: with the focus it is not all shown`);
  await run(`document.querySelector('#said').blur()`);
  const spot=await run(`(()=>{const b=document.querySelector('#said').getBoundingClientRect();return[b.left+20,b.top+9]})()`);
  await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:spot[0],y:spot[1]});await sleep(100);
  m=await run(SAID('#told'));check(m.open,`${at}: under the pointer it is not all shown`);
  await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:1,y:1});
  // a list with more above says so beside its name, and not under a button
  await comes(Object.assign({},asks.main,{said:Array.from({length:30},()=>({kind:'log',text:'Land: Ben played Swamp (3)'}))}));
  check(await run(`(()=>{const s=document.querySelector('#since summary'),b=s.getBoundingClientRect(),
    // a wide window has it above the log (spec 088)
    w=(document.querySelector('#since').closest('aside')||document.querySelector('#words')).getBoundingClientRect();
    return document.querySelector('#since').dataset.cut=='up'&&s.scrollWidth<=s.clientWidth&&b.right<=w.right+.5&&
      [...document.querySelectorAll('#ch button,#pass button')].filter(x=>x.offsetParent).every(x=>{const a=x.getBoundingClientRect();return a.left>=b.right||a.right<=b.left||a.top>=b.bottom||a.bottom<=b.top})})()`),`${at}: more above is under a button`);
  // what Forge decides wraps, and stays in the window
  await run(`document.querySelector('#forge').open=true`);
  check(await run(`(()=>{const l=[...document.querySelectorAll('#forge li')],u=document.querySelector('#forge ul'),b=u.getBoundingClientRect();
    return l.length>3&&b.left>=0&&b.right<=innerWidth&&u.scrollWidth<=u.clientWidth&&l.every(x=>x.getBoundingClientRect().right<=b.right+.5)})()`),`${at}: what Forge decides cannot be read`);
};
// with a window open over the board, and with it folded, the buttons of the strip stay in the strip
const lands=[land(30,'Mountain',true),land(31,'Mountain',true)];
const windowed={
  'hands off':[{id:'#0',kind:'play',card:{id:100,name:hand[0],zone:'Hand',mine:true}},{id:'#1',kind:'cast',card:{id:101,name:hand[1],zone:'Hand',mine:true},cost:'{R}'},
    {id:'#2',kind:'tap',card:lands[0],color:'R'}],
  'two lands, one ability':[...lands.map((c,i)=>({id:'#'+i,kind:'activate',card:c,cost:'{1}',text:['Becomes a 3/3 Elemental creature until end of turn','Gains flying and vigilance until the next turn'][i]})),{id:'#2',kind:'tap',card:lands[0],color:'R'}]};
const BUTTONS=`(()=>{const strip=document.querySelector('#ask'),a=strip.getBoundingClientRect();return[...strip.querySelectorAll('button,summary')]
  .filter(b=>b.offsetParent&&getComputedStyle(b).visibility!='hidden'&&!b.closest('#ch.win,#taps,#since ul')).filter(b=>{const r=b.getBoundingClientRect(),
    hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return!(r.top>=a.top-.5&&r.bottom<=a.bottom+.5&&r.left>=a.left-.5&&r.right<=a.right+.5&&b.contains(hit))}).map(b=>b.textContent)})()`;
const windows=async size=>{const{at,run,comes,check,SENTENCES}=await open(size);
  // up to 2 of 14 cards from a library: what ends it and the first card are under no header
  await comes(ask([],{question:{kind:'choose',title:'Choose up to 2 cards from your library',min:0,max:2,
    choices:Array.from({length:14},(_,i)=>({id:'#'+i,kind:'card',card:{id:200+i,name:'Lightning Strike '+i,zone:'Library',mine:true}}))}}));
  const list=await run(`(()=>{const all=[...document.querySelectorAll('#ask button')].filter(b=>b.offsetParent),named=t=>all.find(b=>b.textContent.startsWith(t));
    return['Done','None','Lightning Strike 0'].filter(t=>{const b=named(t);if(!b)return true;const r=b.getBoundingClientRect();return!b.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2))})})()`);
  check(!list.length,`${at} a long list: out of reach: ${list}`);
  for(const[name,choices]of Object.entries(windowed)){
    const board=Object.assign({},you,{battlefield:[...you.battlefield.filter(c=>!c.land),...lands]});
    await comes(ask(['pass','next','turn'],{you:board,said:[{kind:'revealed',zone:'Hand',cards:Array.from({length:8},()=>({name:'The Theorist, Jace Beleren'})),of:8}],
      question:{kind:'priority',title:'',min:1,max:1,choices:[...choices,...['pass','next','turn'].map(id=>({id,kind:id,label:id}))]}}));
    await run(`(b=>{if(b.getAttribute('aria-pressed')!='${name!='hands off'}')b.click()})(document.querySelector('#hands'))`);await sleep(100);
    check(await run(`!!document.querySelector('#ch.win')&&document.querySelectorAll('#pass button').length==3`),`${at} ${name}: no window, or not the three pass buttons`);
    check(await run(`(()=>{const f=document.querySelector('#fold').getBoundingClientRect(),r=document.createRange();r.selectNodeContents(document.querySelector('#told'));
      const line=document.querySelector('#said').getBoundingClientRect();return[...r.getClientRects()].every(x=>x.top>=line.bottom-1||x.right<=f.left||x.left>=f.right||x.top>=f.bottom||x.bottom<=f.top)&&
      (line.right<=f.left+.5||line.top>=f.bottom||line.bottom<=f.top)})()`),`${at} ${name}: a shown hand runs under the button that folds`);
    for(const state of['open','folded']){
      const out=await run(BUTTONS);check(!out.length,`${at} ${name}, ${state}: out of reach: ${out}`);
      for(const p of await run(SENTENCES))check(p.whole,`${at} ${name}, ${state}: cut: ${p.text}`);
      await run(`document.querySelector('#fold').click()`);await sleep(100)}}
  // the longest sentences there are on the other player's turn, where their columns are narrowest: with no window over
  // the board and with one. At 1240x600 a permanent scroll bar stands beside the table
  if(!/^(861x700|1240x)/.test(at))return;
  for(const choices of[[windowed['hands off'][2]],windowed['hands off']]){
    await comes(ask([],{yourTurn:false,phase:'COMBAT_DECLARE_BLOCKERS',question:{kind:'priority',title:'',min:1,max:1,choices:[...choices,...['pass','next','turn'].map(id=>({id,kind:id,label:id}))]}}));
    const what=`${at} the other player's turn, ${choices.length} to choose from`,out=await run(BUTTONS);
    check(!out.length,`${what}: out of reach: ${out}`);
    for(const p of await run(SENTENCES))check(p.whole,`${what}: cut: ${p.text}`);
    // the button for the lands alone stays in the strip: a repair that makes it wrap must not send it to a window
    if(choices.length==1)check(await run(`!document.querySelector('#ch.win')`),`${what}: a window opened for the lands`);
    check(await run(`!!document.querySelector('#skip-next')&&/floating/.test(document.querySelector('#skip-next').textContent)`),`${what}: not the longest sentences`)}
};
// the stack in the strip: the top entry whole, two to be read, and the rest counted and in reach (spec 076)
const spells=[['Monastery Swiftspear','Ada'],['Lightning Strike','Ben'],['Emberheart Challenger','Ada'],['Kumano Faces Kakkazan','Ben']];
// which entries are whole, with their caster, and are what the pointer finds there
const STACK=`(()=>{const m=document.querySelector('#ask>#mid'),a=m.getBoundingClientRect(),open=!!m.querySelector('.list:is(:hover,:focus-within)'),all=[...m.querySelectorAll('.st')];
  return{more:m.dataset.more||'',tab:(m.querySelector('.list')||m).tabIndex,top:all[0].getBoundingClientRect().top,all:all.map(e=>{const r=e.getBoundingClientRect(),by=(e.querySelector('em')||e).getBoundingClientRect(),name=e.querySelector('span')||e,
    hit=(x,y)=>e.contains(document.elementFromPoint(x,y));return{seen:hit(r.left+8,r.top+2)&&hit(r.left+8,r.bottom-2)&&hit(by.right-2,by.top+by.height/2)&&(open||r.bottom<=a.bottom+.5)&&by.right<=r.right+.5,
      name:name.scrollWidth<=name.clientWidth}})}})()`;
const stacks=async size=>{const{T,at,cdp,run,until,comes,check,SENTENCES}=await open(size);
  const put=async n=>{const stack=spells.slice(0,n).map(([name,by],i)=>({card:100+i,name,by,text:name}));T.frames.push(Object.assign({},frame,{at:T.frames.length,stack:stack.map(x=>({n:x.name,by:x.by}))}));
    await comes(ask(['pass','next','turn'],{stack,question:{kind:'priority',title:'',min:1,max:1,choices:[...stack.map((x,i)=>({id:'#'+i,kind:'card',card:{id:x.card,name:x.name,zone:'Stack'}})),...['pass','next','turn'].map(id=>({id,kind:id,label:id}))]}}));
    // the page shows a new picture in its own time
    await until(`document.querySelectorAll('#mid .st.can').length==${n}&&!!document.querySelector('#pass button')`);await sleep(500)};
  for(const n of[1,2,3,4]){await put(n);const what=`${at}, ${n} on the stack`,x=await run(STACK),seen=x.all.filter(e=>e.seen).length;
    check(x.all[0].seen&&(n<2||x.all[1].seen),`${what}: the first two cannot be read: ${JSON.stringify(x)}`);
    check(x.more==(seen<n?`${n-seen} more`:''),`${what}: ${seen} in sight and the sign says ${x.more}`);
    for(const p of await run(SENTENCES))check(p.whole||size[0]<861,`${what}: cut: ${p.text}`);
    if(!x.more&&x.all.every(e=>e.name))continue;
    check(x.tab===0,`${what}: Tab does not get there`);
    for(const way of['focus','pointer']){
      if(way=='focus')await run(`(document.querySelector('#mid .list')||document.querySelector('#mid')).focus()`);
      else{const p=await run(`(()=>{const b=document.querySelector('#mid .st').getBoundingClientRect();return[b.left+8,b.top+8]})()`);await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:p[0],y:p[1]})}
      await sleep(100);const y=await run(STACK);
      check(y.all.every(e=>e.seen&&e.name)&&Math.abs(y.top-x.top)<1,`${what}, by ${way}: not all of it: ${JSON.stringify(y)}`);
      await run(`document.activeElement.blur()`);await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:1,y:1})}}
  await run(`(document.querySelector('#mid .list')||document.querySelector('#mid')).scrollTop=40`);await put(4);
  check((await run(STACK)).all[0].seen,`${at}: a new question does not show the top of the stack`);
};
// spec 067: with the coach off the page is as without it. With it on, what is too low for the tag has room for it from
// the start, so nothing moves when the advice comes
const coached=async size=>{const{T,at,run,until,comes,check}=await open(size),narrow=size[0]<861;
  const aura={id:80,name:'Sheltered by Ghosts',zone:'Battlefield',mine:true,attachedTo:10},stack=[['Lightning Strike','Ben'],['Opt','Ada']].map(([name,by],i)=>({card:300+i,name,by,text:name}));
  const choices=[aura,{id:101,name:hand[1],zone:'Hand',mine:true},...stack.map(s=>({id:s.card,name:s.name,zone:'Stack'}))].map((card,i)=>({id:'#'+i,kind:'card',card}));
  const tip=(state,picks=[])=>({state,model:state=='off'?'':'m',measured:'',decision:T.decision,picks,why:'',problem:''});
  const ROOM=`[['.me>.h','marginTop'],['.c .worn.can','paddingBottom'],['#mid .st.can','paddingBottom'],['#ask>#mid','height']].slice(0,${narrow?4:3}).map(([s,p])=>getComputedStyle(document.querySelector(s))[p]).join()`;
  const RECTS=`JSON.stringify([...document.querySelectorAll('#table .c,#table .worn,#table .st,#table .ld,#table .who,.me>.h,#ask,#phases')].map(e=>{const r=e.getBoundingClientRect();return[r.x,r.y,r.width,r.height]}))`;
  T.coach=tip('off');
  await comes(ask([],{you:Object.assign({},you,{battlefield:[...you.battlefield,aura]}),stack,question:{kind:'choose',title:'Choose targets',min:0,max:4,choices}}));
  await until(`!!document.querySelector('.c .worn.can')&&document.querySelectorAll('#mid .st.can').length==2`);
  const off=await run(ROOM);check(off==(narrow?'0px,0px,0px,50px':'0px,0px,0px'),`${at} without a coach: ${off}`);
  T.coach=tip('thinking');await until(`!!document.querySelector('#ask.coached')`);await sleep(500);
  const on=await run(ROOM),before=await run(RECTS);check(on==(narrow?'7px,11px,11px,64px':'7px,11px,11px'),`${at} with a coach: ${on}`);
  T.coach=tip('ready',choices.map(c=>c.id));await until(`document.querySelectorAll('#table [data-coach]').length==4`);await sleep(500);
  check(await run(RECTS)==before,`${at}: something on the board moved when the advice came`)};
try{await Promise.all([...[[1440,813],[1280,720],[900,700],[390,844]].map(measure),...[[861,700],[1240,600],[1240,720],[1280,720],[1436,813],[1461,813]].map(windows),...[[861,700],[1100,720],[1240,720],[1280,720],[1440,813],[390,844]].map(stacks),
  ...[[1440,813],[1280,720],[860,700]].map(hands),...[[[1440,813]],[[900,700]],[[390,844]],[[1440,813],true]].map(movement),lone(),...[[1280,720],[390,844]].map(coached)])}
finally{try{await Promise.race([send('Browser.close'),sleep(3000)])}catch(e){}child.kill();for(const s of servers){s.closeAllConnections();s.close()}}
process.stdout.write(JSON.stringify(wrong))})().catch(e=>{console.error(e);process.exit(1)});
"""

# Spec 081, the graph of the chance to win, with the stand-in server and the browser of the script above
CURVE = r"""
// what has a height on the page, and the page itself
const HEIGHTS=`JSON.stringify([...document.querySelectorAll('header,#table,#foes,.side,.field,#phases,#ask,aside,footer,#curve')].map(e=>e.offsetHeight).concat(document.documentElement.scrollHeight,document.querySelector('#table').scrollHeight))`;
// both names and life totals, each whole in the window and on top there
const SIGHT=`[...document.querySelectorAll('.who,.life')].filter(e=>{const r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
  return r.height>0&&r.top>=0&&r.bottom<=innerHeight&&e.contains(hit)}).length`;
const WAITS=`JSON.stringify([document.querySelector('#q').textContent,[...document.querySelectorAll('#ch button,#pass button')].map(b=>[b.textContent,b.getAttribute('aria-pressed')])])`;
const curve=async size=>{const{T,at,cdp,run,until,comes,check}=await open(size),wide=size[0]>860;
  const bear=(id,i)=>({id:'#'+i,kind:'attack',card:you.battlefield[i]});
  for(const[n,who,life]of[[8,'Ben',9],[9,'Ada',14],[10,'Ben',4]])T.frames.push(Object.assign({},frame,{turn:n,active:who,at:T.frames.length,log:[`Turn: Turn ${n} (${who})`],
    players:frame.players.map(p=>Object.assign({},p,{life:p.name=='Ada'?life:p.life}))}));
  // a page that loads with them has no steps to go through
  await cdp('Page.navigate',{url:'about:blank'});await cdp('Page.navigate',{url:`http://127.0.0.1:${T.server.address().port}/`});await until(`!!document.querySelector('#q')`);
  await comes(ask([],{phase:'COMBAT_DECLARE_ATTACKERS',question:{kind:'attack',title:'',min:0,max:2,choices:[bear(10,0),bear(11,1)]}}));
  await until(`!!document.querySelector('#odds')&&!document.querySelector('#odds').hidden`);await sleep(500);
  await sleep(600);await run(`[...document.querySelectorAll("#ch button")].at(-1).click()`);await sleep(300);
  // closed, the button takes a place in the footer and no height: without it the page is as high
  const closed=await run(HEIGHTS);await run(`document.querySelector('#odds').hidden=true`);await sleep(200);
  const without=await run(HEIGHTS);check(closed==without,`${at} closed: ${closed} with the button, ${without} without`);
  check(await run(`document.querySelector('#curve').offsetHeight`)==0,`${at}: the closed strip takes room`);
  await run(`document.querySelector('#odds').hidden=false`);await sleep(200);
  // in every narrow window the slider and the footer are as without the button, so the slider is as wide as it was
  if(size[0]==390){const SLIDER=`[document.querySelector('#pos').getBoundingClientRect().width,document.querySelector('footer').offsetHeight]`;
    for(const w of[320,360,412,414,508,583,640,642,644,860]){await cdp('Emulation.setDeviceMetricsOverride',{width:w,height:800,deviceScaleFactor:1,mobile:false});
      await run(`document.querySelector('#odds').hidden=true`);await sleep(50);const a=await run(SLIDER);await run(`document.querySelector('#odds').hidden=false`);await sleep(50);const b=await run(SLIDER);
      check(b[0]>=80&&Math.abs(a[0]-b[0])<.1&&a[1]==b[1],`${w}: slider and footer ${b} with the button, ${a} without`);
      const hit=await run(`(()=>{const e=document.querySelector('#odds'),r=e.getBoundingClientRect();return[r.width,r.height,e.scrollWidth<=e.clientWidth]})()`);check(hit[0]>=40&&hit[1]>=25&&hit[2],`${w}: the button is ${hit}`)}
    await cdp('Emulation.setDeviceMetricsOverride',{width:size[0],height:size[1],deviceScaleFactor:1,mobile:false});await sleep(300)}
  const waits=await run(WAITS);check(/"true"/.test(waits),`${at}: nothing is marked: ${waits}`);
  await run(`document.querySelector('#odds').click()`);await sleep(500);
  const box=await run(`(()=>{const c=document.querySelector('#curve'),b=c.getBoundingClientRect(),f=document.querySelector('footer').getBoundingClientRect(),s=c.querySelector('svg').getBoundingClientRect();
    return{high:c.offsetHeight,wide:b.width,footer:f.width,above:b.bottom<=f.top+.5,graph:[s.width,s.height],wider:document.documentElement.scrollWidth-document.documentElement.clientWidth}})()`);
  check(box.high==72&&Math.abs(box.wide-box.footer)<1&&box.above&&box.graph[0]>box.wide*.7&&box.graph[1]>50&&box.wider<=0,`${at} open: ${JSON.stringify(box)}`);
  check(await run(WAITS)==waits,`${at}: the question changed: ${await run(WAITS)}`);
  // beside the board, the panel on the right ends where the strip begins
  if(wide){const side=await run(`[document.querySelector('aside').getBoundingClientRect().bottom,document.querySelector('#curve').getBoundingClientRect().top]`);check(side[0]<=side[1]+.5,`${at} open: the panel reaches ${side[0]}, the strip begins at ${side[1]}`)}
  if(size[0]>=1280){check(await run(SIGHT)==4,`${at} open: a name or a life total is out of sight: ${await run(SIGHT)}`);
    check(await run(`document.querySelector('footer').getBoundingClientRect().bottom<=innerHeight+.5&&document.documentElement.scrollHeight<=innerHeight`),`${at} open: the page scrolls`)}
  if(!wide)await run(`document.querySelector('#curve').scrollIntoView({block:'center'})`);
  // pointing at a turn says its number
  const spot=await run(`(()=>{const r=document.querySelectorAll('#curve rect')[1].getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
  await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:spot[0],y:spot[1]});await sleep(200);
  const tip=await run(`[getComputedStyle(document.querySelector('#tip')).display,document.querySelector('#tip').textContent]`);
  check(tip[0]=='block'&&/^Ben's turn \d+: you /.test(tip[1]),`${at}: pointing says ${tip}`);
  await run(`document.querySelector('#odds').click()`);await sleep(500);
  check(await run(`document.querySelector('#curve').offsetHeight`)==0,`${at}: the strip does not close`)};
// a finished game that is watched in a narrow window: the footer stays at the bottom, and the strip above it
const watched=async()=>{
  const over=[7,8,9,10].map((n,i)=>Object.assign({},frame,{turn:n,active:i%2?'Ben':'Ada',at:i,log:[`Turn: Turn ${n} (${i%2?'Ben':'Ada'})`]}));
  const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://x'),answer=(type,body)=>{res.writeHead(200,{'Content-Type':type});res.end(body)},json=x=>answer('application/json',JSON.stringify(x));
    if(u.pathname=='/')return answer('text/html; charset=utf-8',page);
    if(u.pathname=='/games')return json([]);
    if(u.pathname=='/options')return json({launch:false,running:false,decks:[],models:[]});
    if(u.pathname!='/game'){res.writeHead(404);return res.end()}
    json({id:'g1',live:false,frames:over.slice(+u.searchParams.get('from')),feed:[],cards,result:'Ada wins on turn 10',record:'',over:'',pilots:['google/x',"Forge's AI"],decks:['Mono-Red','Auras']})});
  servers.push(server);await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const{targetId}=await send('Target.createTarget',{url:'about:blank',newWindow:true}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
  const run=async code=>(await send('Runtime.evaluate',{expression:code,returnByValue:true},sessionId)).result.value;
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false},sessionId);
  await send('Page.navigate',{url:`http://127.0.0.1:${server.address().port}/`},sessionId);
  for(let i=0;i<100&&!await run(`!!document.querySelector('#odds:not([hidden])')`);i++)await sleep(100);
  // this window is not one of open(), which checks the kind of scroll bars itself
  const bar=await run(BAR);if(bars=='none'?bar:!(bar>=10))wrong.push(`390 watched: the browser's scroll bars take ${bar} px: this run did not measure ${bars=='none'?'bars that take no room':'permanent scroll bars'}`);
  await run(`document.querySelector('#odds').click()`);await sleep(500);
  // what comes after the turn on screen is pale: at the first turn all but its dot, at the last nothing. The last
  // picture's turn has no number, so three dots and two lines
  for(const[to,full]of[[0,1],[over.length-1,5]]){
    const seen=await run(`(()=>{const p=document.querySelector('#pos');p.value=${to};p.oninput({target:p});return[...document.querySelectorAll('#curve svg :is(line,circle):not(.half):not(.mark)')].map(e=>+getComputedStyle(e).opacity)})()`);
    if(!(seen.length==5&&seen.filter(o=>o==1).length==full&&seen.filter(o=>o<.6).length==5-full))wrong.push(`390 watched, at picture ${to}: the line has opacities ${seen}`)}
  for(const where of[0,'document.documentElement.scrollHeight/3']){
    const got=await run(`scrollTo(0,${where}),(()=>{const c=document.querySelector('#curve').getBoundingClientRect(),f=document.querySelector('footer').getBoundingClientRect();
      return{strip:[c.top,c.bottom],footer:[f.top,f.bottom],window:innerHeight,style:getComputedStyle(document.querySelector('footer')).position}})()`);
    if(!(got.style=='sticky'&&got.footer[1]<=got.window+.5&&got.strip[0]>=0&&got.strip[1]<=got.footer[0]+.5))wrong.push(`390 watched, scrolled to ${where}: ${JSON.stringify(got)}`)}};
try{await Promise.all([...[[1440,813],[1280,720],[861,700],[390,844],[360,740]].map(curve),watched()])}
finally{try{await Promise.race([send('Browser.close'),sleep(3000)])}catch(e){}child.kill();for(const s of servers){s.closeAllConnections();s.close()}}
process.stdout.write(JSON.stringify(wrong))})().catch(e=>{console.error(e);process.exit(1)});
"""
# spec 087, with the engine's own views. The mouse, a finger and a key, each at the same place before and after a change
SLIDE = r"""
const asked=JSON.parse(fs.readFileSync(require('path').join(require('path').dirname(file),'tests','engine_views_087.json'))),
  saved=JSON.parse(fs.readFileSync(require('path').join(require('path').dirname(file),'tests','seat_views.json')));
const E=n=>JSON.parse(JSON.stringify(asked[n][0]));
const mouse=async(cdp,type,[x,y])=>cdp('Input.dispatchMouseEvent',{type,x,y,button:type=='mouseMoved'?'none':'left',clickCount:type=='mouseMoved'?0:1});
const press=async(cdp,at)=>{await mouse(cdp,'mousePressed',at);await mouse(cdp,'mouseReleased',at);await sleep(300)};
const spot=(run,e)=>run(`(()=>{const r=(${e}).getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
const card=n=>`[...document.querySelectorAll('.me>.h>.c')].find(e=>e.dataset.n=='${n}')`;
const slide=async size=>{const{T,at,cdp,run,comes,check}=await open(size);
  // the board is that of the view, so the hand is the one the page was told
  const sent=()=>T.posts.length;
  await comes(E('hand'));const first=await spot(run,card('Duress'));await mouse(cdp,'mouseMoved',first);
  // a card that stays takes a click without a move
  await comes(E('hand'));await press(cdp,first);check(sent()==1,`${at}: the same card: ${T.posts}`);
  await comes(E('hand'));await mouse(cdp,'mouseMoved',first);await comes(E('less'));
  check(await run(`(()=>{const e=document.elementFromPoint(${first[0]},${first[1]}).closest('.c');return e&&e.dataset.n})()`)=='Requiting Hex',`${at}: no other card slid there`);
  await press(cdp,first);check(sent()==1,`${at}: a card that slid under the mouse was cast: ${T.posts}`);
  await mouse(cdp,'mouseMoved',[first[0]+4,first[1]]);await press(cdp,[first[0]+4,first[1]]);check(sent()==1,`${at}: after 4 pixels: ${T.posts}`);
  await mouse(cdp,'mouseMoved',[first[0]+5,first[1]]);await press(cdp,[first[0]+5,first[1]]);check(sent()==2,`${at}: after 5 pixels: ${T.posts}`);
  // a finger
  await comes(E('hand'));await mouse(cdp,'mouseMoved',first);await comes(E('less'));
  await cdp('Emulation.setTouchEmulationEnabled',{enabled:true});
  await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:first[0],y:first[1]}]});await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await sleep(500);
  check(sent()==3,`${at}: a touch waits for nothing: ${T.posts}`);await cdp('Emulation.setTouchEmulationEnabled',{enabled:false});
  // a key
  await comes(E('hand'));await mouse(cdp,'mouseMoved',first);await comes(E('less'));
  await run(`(${card('Requiting Hex')}).focus()`);
  await cdp('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13,text:'\r'});await cdp('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});await sleep(300);
  check(sent()==4,`${at}: Enter waits for nothing: ${T.posts}`);
  // the buttons of the strip and of the window: with three numbers in place of thirteen, another button is there
  const few=E('x');few.question.choices.splice(3,10);
  const RECTS=`[...document.querySelectorAll('#ch button')].map(b=>{const r=b.getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2,r.left,r.right,r.top,r.bottom,b.textContent]})`;
  await comes(E('x'));const before=await run(RECTS);await comes(few);
  const there=(await run(RECTS)).find(x=>before.some(y=>x[0]>y[2]+2&&x[0]<y[3]-2&&x[1]>y[4]+2&&x[1]<y[5]-2&&x[6]!=y[6]));
  check(!!there,`${at}: no place where another button comes`);if(!there)return;
  await comes(E('x'));await mouse(cdp,'mouseMoved',there);await comes(few);
  await press(cdp,there);check(sent()==4,`${at}: a button that slid under the mouse was pressed: ${there[6]} ${T.posts}`);
  await mouse(cdp,'mouseMoved',[there[0],there[1]+5]);await press(cdp,[there[0],there[1]+5]);check(sent()==5,`${at}: the button after a move: ${T.posts}`);
  // the board can change while nothing is asked, and the next question comes later
  const hand=E('hand').hand,picture=h=>Object.assign({},T.frames[0],{at:T.frames.length,players:T.frames[0].players.map((p,i)=>i?p:Object.assign({},p,{hand:h.map(c=>({i:c.id,n:c.name}))}))});
  T.frames.push(picture(hand));await comes(E('hand'));await press(cdp,await spot(run,`document.querySelector('#pass button')`));
  const asked_=sent();await mouse(cdp,'mouseMoved',first);T.frames.push(picture(E('less').hand));await sleep(1200);await comes(E('less'));
  await press(cdp,first);check(sent()==asked_,`${at}: a card that slid while nothing was asked was cast: ${T.posts}`);
  // equal lands are one card under the mouse: with one of them gone, the one that is left was there before
  const two=E('lands'),one=E('lands');one.you.battlefield=one.you.battlefield.filter(c=>c.id!=6);
  one.question.choices=one.question.choices.filter(c=>!(c.card&&c.card.id==6));
  await comes(two);await press(cdp,await spot(run,`[...document.querySelectorAll('#ch button')].find(b=>b.textContent=='Tap lands yourself')`));
  const swamp=`[...document.querySelectorAll('.me .ld')].find(e=>e.textContent.includes('Swamp'))`,here=await spot(run,swamp);
  check(/2/.test(await run(`(${swamp}).textContent`)),`${at}: the Swamps are not one group`);
  const had=sent();await mouse(cdp,'mouseMoved',here);await comes(one);await press(cdp,here);
  check(sent()==had+1,`${at}: the land that was there before takes no click: ${T.posts}`);
  // Pass stays where it is
  await comes(E('hand'));const pass=await spot(run,`document.querySelector('#pass button')`);await mouse(cdp,'mouseMoved',pass);await comes(E('less'));
  await press(cdp,pass);check(T.posts.at(-1)=='pass',`${at}: Pass stayed where it was: ${T.posts}`)};
// Done in the window for the order of triggers
const done=async size=>{const{T,at,cdp,run,comes,check}=await open(size);
  // the person orders, as they chose to (spec 092)
  await run(`(()=>{const b=document.querySelector('#myorder');b.checked=false;b.onchange()})()`);await comes(saved.order[0]);
  const DONE=`(()=>{const b=[...document.querySelectorAll('#ch button')].find(b=>b.firstChild.textContent=='Done');const r=b.getBoundingClientRect();return[Math.round(r.left),Math.round(r.top)]})()`;
  const was=await run(DONE),seen=[String(was)];
  check(await run(`!!document.querySelector('#ch.win')`),`${at}: the order is not asked in a window`);
  const n=await run(`[...document.querySelectorAll('#ch button')].filter(b=>b.answers).length`);
  for(let i=0;i<n;i++){const b=await spot(run,`[...document.querySelectorAll('#ch button')].filter(b=>b.answers)[${i}]`);
    await mouse(cdp,'mouseMoved',b);await press(cdp,b);seen.push(String(await run(DONE)))}
  check(await run(`document.querySelectorAll('#picked li').length`)==n&&n>1,`${at}: not all picked`);
  check(seen.every(p=>p==seen[0]),`${at}: Done moved: ${seen.join(' ')}`)};
"""


# what the player has to choose between is all there, in a window that never scrolls sideways
PAY = r"""
const whole=async size=>{const{at,run,comes,check}=await open(size);
  await comes(E('pay'));
  const got=await run(`(()=>{const ch=document.querySelector('#ch'),all=[...ch.querySelectorAll('button')];
    const cut=all.filter(b=>[b,...b.querySelectorAll('*')].some(e=>e.scrollHeight>e.clientHeight&&e.clientHeight||e.scrollWidth>e.clientWidth&&e.clientWidth)).map(b=>b.textContent.slice(0,12));
    const no=all.at(-1);no.scrollIntoView({block:'nearest'});const r=no.getBoundingClientRect(),hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
    return{n:all.length,cut,wide:ch.scrollWidth-ch.clientWidth,no:no.textContent,reach:no.contains(hit)}})()`);
  check(got.n==3&&!got.cut.length,`${at}: cut: ${got.n} ${got.cut.join(' / ')}`);
  check(got.wide<=0,`${at}: the window scrolls sideways by ${got.wide}`);
  check(got.no=='Do not cast it'&&got.reach,`${at}: ${got.no} is out of reach`)};
"""


# spec 114: every answer about an extra cost can be clicked, with a long text under them and with many numbers
EXTRA = r"""
const extras=async size=>{const{at,run,comes,check}=await open(size);
  const why=Array(3).fill('As you cast this spell, you may sacrifice a creature with power 1 or greater. When you do, copy this spell and you may choose new targets for the copy.').join(' ');
  const asked=(title,choices)=>ask([],{question:{kind:'choose',title:'EXTRA for '+title,min:1,max:1,choices:choices.map((c,i)=>Object.assign({id:'#'+i,kind:'text'},c))}});
  // on a phone Go back is in sight at once: nothing shows that the window scrolls
  const told=why.slice(0,why.length/3),upTo=(n,cost)=>Array.from({length:n+1},(_,i)=>({label:String(i),cost:cost(i),text:told}));
  const creature=n=>({label:`tap Gladewalker Ritualist ${n}/${n} id${n}`,cost:'{2}{R}',text:'You may cast this card from your graveyard for its harmonize cost. You may tap a creature you control to reduce that cost by {X}, where X is its power.'});
  if(size[0]==390)for(const view of[
    asked("Light 'Em Up: Casualty 2",[{label:'no',text:told},{label:'Sacrifice a creature with power 2 or greater',text:told}]),
    asked('Manifold Mouse: Offspring {2}',[{label:'no',text:told},{label:'{2}',text:told}]),
    asked('Galadhrim Brigade: Squad {1}{G}',upTo(2,i=>'{'+i+'}{G}{G}{G}')),
    asked('Ob Nixilis, the Adversary: Casualty X',upTo(3,i=>i?`Sacrifice a creature with power ${i} or greater`:'Cast it without')),
    asked('Winternight Stories: Harmonize {4}{U}',[{label:'no',cost:'{4}{U}',text:creature(1).text},creature(1),creature(2),creature(3)])]){
    await comes(view);
    const got=await run(`(()=>{const seen=(b,box)=>{const r=b.getBoundingClientRect();return r.top>=box.top&&r.bottom<=Math.min(box.bottom,innerHeight)&&[r.top+2,r.bottom-2].every(y=>b.contains(document.elementFromPoint(r.left+r.width/2,y)))};
      const ch=document.querySelector('#ch'),back=[...ch.querySelectorAll('button')].pop();
      return{back:seen(back,ch.getBoundingClientRect()),fold:document.querySelector('#fold').hidden||seen(document.querySelector('#fold'),{top:0,bottom:innerHeight})}})()`);
    check(got.back,`${at} ${view.question.title}: Go back is not in sight`);
    check(got.fold,`${at} ${view.question.title}: the button that hides the choices is covered`)}
  for(const[what,view]of[
    ['casualty',asked('Rob the Archives: Casualty 1',[{label:'no',text:why},{label:'Tap two untapped creature that shares a color with Wort, the Raidmother, and Burn Trails of the Quandrix Pledgemage you control',text:why}])],
    ['numbers',asked('Ultramarines Honour Guard: Squad {2}',Array.from({length:40},(_,i)=>({label:String(i),cost:'{'+2*i+'}'})))]]){
    await comes(view);
    const got=await run(`(()=>{const ch=document.querySelector('#ch'),all=[...ch.querySelectorAll('button')];
      const head=document.querySelector('header').getBoundingClientRect().bottom,top=ch.getBoundingClientRect().top;
      // only the window is scrolled, as the page itself would take the header along
      const no=all.filter(b=>{const box=ch.getBoundingClientRect();let r=b.getBoundingClientRect();
        if(r.top<box.top||r.bottom>box.bottom){ch.scrollTop+=r.top-box.top-8;r=b.getBoundingClientRect()}
        return[r.top+2,r.top+r.height/2,r.bottom-2].some(y=>!b.contains(document.elementFromPoint(r.left+r.width/2,y)))}).map(b=>b.textContent.slice(0,20));
      const cut=all.filter(b=>[b,...b.querySelectorAll('*')].some(e=>e.scrollHeight>e.clientHeight+1&&e.clientHeight)).map(b=>b.textContent.slice(0,20));
      ch.scrollTop=0;return{n:all.length,no,cut,head,top,wide:ch.scrollWidth-ch.clientWidth}})()`);
    check(got.top>=got.head-.5,`${at} ${what}: the window starts at ${got.top}, under the header that ends at ${got.head}`);
    check(got.n==(what=='numbers'?41:3)&&!got.no.length,`${at} ${what}: ${got.n} buttons, out of reach: ${got.no.join(' / ')}`);
    check(!got.cut.length,`${at} ${what}: cut: ${got.cut.join(' / ')}`);
    check(got.wide<=0,`${at} ${what}: the window scrolls sideways by ${got.wide}`)}};
"""


# spec 096: evidence from a graveyard of 25 cards. The cards scroll, and the total and the buttons do not
TOTAL = r"""
const total=async size=>{const{at,run,comes,check}=await open(size);
  const yard=Array.from({length:25},(_,i)=>({id:200+i,name:'Kumano Faces Kakkazan '+i,zone:'Graveyard',mine:true}));
  await comes(ask([],{question:{kind:'choose',title:'COST for Deadly Cover-Up: collect evidence 6',min:1,max:25,total:6,
    choices:yard.map((card,i)=>({id:'#'+i,kind:'card',label:card.name,text:'3',card}))}}));
  const look=()=>run(`(()=>{const ch=document.querySelector('#ch'),box=ch.getBoundingClientRect(),
    seen=e=>{const r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return!!hit&&e.contains(hit)&&r.top>=box.top-.5&&r.bottom<=box.bottom+.5};
    const named=t=>[...ch.querySelectorAll('button')].find(b=>b.firstChild.textContent==t),p=document.querySelector('#paying>p');
    return{win:ch.classList.contains('win'),scrolls:ch.scrollHeight-ch.clientHeight,wide:ch.scrollWidth-ch.clientWidth,at:ch.scrollTop,says:p&&p.textContent,total:!!p&&seen(p),done:seen(named('Done')),back:seen(named('Go back'))}})()`);
  for(const way of['top','bottom']){
    if(way=='bottom')await run(`(()=>{const ch=document.querySelector('#ch');ch.scrollTop=ch.scrollHeight})()`);
    const x=await look(),what=`${at}, at the ${way}: ${JSON.stringify(x)}`;
    check(x.win&&x.scrolls>0&&x.wide<=0&&(way=='top'||x.at>0),`${what}: no window that scrolls down only`);
    check(x.says=='0 of 6'&&x.total&&x.done&&x.back,`${what}: not in sight`)}
  // a pick far down counts, and the total is still there
  await run(`[...document.querySelectorAll('#ch button')].at(-1).click()`);await sleep(100);
  const x=await look();check(x.says=='3 of 6'&&x.total&&x.done,`${at}, after a pick: ${JSON.stringify(x)}`)};
"""

# spec 094. Today's page is this one without the button, so it is measured with the button taken out
FULL = r"""
const fullControl=async([w,h,coached])=>{const{T,at,run,comes,check,SENTENCES}=await open([w,h]);
  if(coached)T.coach={state:'off'};
  const long=ask(['pass','next','turn'],{yourTurn:false,phase:'COMBAT_END'}),
    stack=ask(['pass'],{yourTurn:false,phase:'UPKEEP',pool:{},stack:[{card:200,name:'Lightning Strike',by:'Ben',text:'x'}],
      said:[{kind:'log',text:'Add To Stack: Ben cast Lightning Strike targeting [Ada]'}]});
  // the heights of the top and the strip, and what of them is cut
  const LOOK=`(()=>{const b=document.querySelector('#full'),head=document.querySelector('header'),q=document.querySelector('#q'),
    out=[...head.children].filter(e=>e.offsetParent&&e.getBoundingClientRect().right>innerWidth+.5).map(e=>e.id||e.tagName);
    const look=()=>({top:document.querySelector('#top').offsetHeight,strip:document.querySelector('#ask').offsetHeight});
    const now=look(),shown=!b.hidden&&b.offsetWidth>0;b.hidden=true;const today=look(),had=[...head.children].filter(e=>e.offsetParent&&e.getBoundingClientRect().right>innerWidth+.5).map(e=>e.id||e.tagName);b.hidden=false;
    return{now,today,shown,out:out.filter(x=>!had.includes(x)),q:q.scrollHeight>q.clientHeight+1||q.scrollWidth>q.clientWidth+1,text:q.textContent,
      on:b.getAttribute('aria-pressed'),said:(()=>{const e=document.querySelector('#fullsaid'),r=e.getBoundingClientRect(),a=document.querySelector('#ask').getBoundingClientRect();return e.hidden?'':r.width>0&&r.top>=a.top&&r.right<=a.right&&r.bottom<=q.getBoundingClientRect().top+.5?e.textContent:'unseen'})(),label:b.scrollWidth>b.clientWidth+1}})()`;
  for(const[what,view]of[['main',asks.main],['theirs',long],['stack',stack]])for(const on of[false,true]){
    T.full=on;await comes(view);const got=await run(LOOK),name=`${at}${coached?' with a coach':''} ${what} ${on?'on':'off'}`;
    check(got.shown&&got.on==String(on)&&got.said==(on?'Full control':''),`${name}: the button and the strip: ${JSON.stringify(got)}`);
    check(got.now.top==got.today.top&&got.now.strip==got.today.strip,`${name}: the heights: ${JSON.stringify(got)}`);
    check(!got.out.length&&!got.q&&!got.label,`${name}: cut: ${JSON.stringify(got)}`);
    const cut=(await run(SENTENCES)).filter(s=>!s.whole);check(!cut.length,`${name}: a sentence is cut: ${JSON.stringify(cut)}`)}};
// Nothing at the top is cut, and the top is no higher, than without the button: with the longest turn of each player, with
// and without the coach and the link to the friend, and as a friend sees it
const head=async([w,h])=>{const{at,run,comes,check}=await open([w,h]);await comes(asks.main);
  const got=await run(`(()=>{const $=s=>document.querySelector(s),b=$('#full'),coach=$('#coaching').parentNode,link=$('#mylink'),stop=$('#stop'),pick=$('#pick');
    const look=()=>({high:$('#top').offsetHeight,turn:$('#turn').clientWidth,cut:[...document.querySelectorAll('header *')].filter(e=>e.offsetParent&&!e.closest('ul,select')&&
      (e.clientWidth&&e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>innerWidth+.5)).map(e=>e.id||e.tagName)});
    const out=[];for(const who of['Ada','Ben'])for(const step of['first main phase','combat first strike damage'])for(const has of['','coach','link','coach link','friend']){
      $('#turn').textContent=who+String.fromCharCode(39)+'s turn 12: '+step;
      coach.hidden=!has.includes('coach');link.hidden=!has.includes('link');stop.hidden=pick.hidden=has=='friend';
      b.hidden=false;const now=look(),r=b.getBoundingClientRect(),c=$('#concede').getBoundingClientRect();b.hidden=true;const today=look();b.hidden=false;
      const stacked=r.left<c.right&&c.left<r.right;
      if(now.high>today.high||now.cut.some(x=>!today.cut.includes(x))||now.cut.includes('turn')&&now.turn<today.turn||stacked&&Math.max(r.top-c.bottom,c.top-r.bottom)<2)
        out.push({who,step,has,now,today,gap:stacked?Math.max(r.top-c.bottom,c.top-r.bottom):null})}
    return out})()`);
  check(!got.length,`${at} the top: ${got.length} times, first ${JSON.stringify(got[0])}`)};
"""
HEAD_SIZES = (
    '[[375,700],[390,844],[560,800],[700,800],[860,700],[861,700],[1000,700],[1099,700],[1100,700],[1239,700],'
    '[1280,720],[1366,768],[1440,813],[1600,900]]'
)
FULL_PAGE_TASKS = (
    'try{await Promise.all([[1440,813],[1280,720],[861,700],[390,844]]'
    '.flatMap(([w,h])=>[[w,h],[w,h,true]]).map(fullControl));'
    'await Promise.all(' + HEAD_SIZES + '.map(head))}'
)


# spec 085: a title of many words wraps as it did before the button to read the cards stood under it
TITLE = r"""
const LONG=["my friend's very own long deck name vs another quite long deck name",'Dimir Control with Lanterns vs 4-Color Reanimator'];
// the page as it is and without the button, which is the page as it was before
const BOTH=`(()=>{const b=document.querySelector('#read'),top=document.querySelector('#top'),turn=document.querySelector('#turn'),title=document.querySelector('#title');
  const brand=document.querySelector('.brand');
  const look=()=>({page:document.documentElement.scrollWidth,top:top.offsetHeight,turn:turn.clientWidth,lines:Math.round(title.offsetHeight/parseFloat(getComputedStyle(title).lineHeight==='normal'?18:getComputedStyle(title).lineHeight))});
  const now=look(),read=b&&!b.hidden?b.offsetWidth:0;// without the button and its box, as the title stood before
  if(b){b.hidden=true;brand.style.display='contents'}const before=look();if(b){b.hidden=false;brand.style.display=''}return{now,before,read,width:innerWidth}})()`;
const titled=async([w,h,label])=>{const{T,at,run,until,check}=await open([w,h]);
  const replay=label!=null;
  if(replay)T.over={live:false,people:null,label:label||''};
  await until(`!document.querySelector('#read').hidden`);
  if(label)await until(`document.querySelector('#title').textContent===${JSON.stringify(label)}`);
  await sleep(600);
  const got=await run(BOTH),name=`${at} ${replay?'a replay':'a seat'} ${label||'Magic table'}: ${JSON.stringify(got)}`;
  check(got.now.page<=got.width,`${name}: the page is wider than the window`);
  check(got.read>0&&got.read<=100,`${name}: the button`);
  if(!label)check(got.now.top==got.before.top&&got.now.turn>=got.before.turn,`${name}: the top`);
  else check(got.now.lines==got.before.lines&&(w>400||got.now.lines>1),`${name}: the title does not wrap as before`)};
"""
def script(tasks):
    """The servers and windows of MEASURE, and these tasks."""
    return (
        MEASURE.split('try{await Promise.all(')[0]
        + SLIDE
        + PAY
        + tasks
        + r"""
finally{try{await Promise.race([send('Browser.close'),sleep(3000)])}catch(e){}child.kill();for(const s of servers){s.closeAllConnections();s.close()}}
process.stdout.write(JSON.stringify(wrong))})().catch(e=>{console.error(e);process.exit(1)});
"""
    )


SLIDE_PAGE = script('try{await slide([1440,813])}')
TOTAL_PAGE = script(TOTAL + 'try{await Promise.all([[1440,813],[1280,720],[900,700],[390,844]].map(total))}')
PAY_PAGE = script('try{await Promise.all([[1440,813],[900,700],[390,844]].map(whole))}')
DONE_PAGE = script('try{await Promise.all([[1440,813],[900,700]].map(done))}')
EXTRA_PAGE = script(EXTRA + 'try{await Promise.all([[1440,813],[390,844]].map(extras))}')

FULL_PAGE = script(FULL + FULL_PAGE_TASKS)


# spec 086: the words behind a name are on its line, inside its row and in sight
NAMES = r"""
const OFFERS={all:['Adorned Pouncer','Glimpse of Wonders','Lightning Strike'],mine:['Lightning Strike'],
  about:['Adorned Pouncer\nCreature Cat','Glimpse of Wonders\nSorcery\nblue\nLook at the top seven cards of your library, then draw a card.','Lightning Strike\nInstant']};
const NOTES=`[...document.querySelectorAll('#names>div')].map(row=>{const em=row.querySelector('em'),r=row.getBoundingClientRect();if(!em)return null;
  const e=em.getBoundingClientRect(),x=e.left+Math.min(e.width,r.right-e.left)/2,y=e.top+e.height/2;
  return{name:row.firstChild.textContent,note:em.textContent,inside:e.top>=r.top-.5&&e.bottom<=r.bottom+.5,wide:Math.min(e.right,r.right)-e.left,seen:document.elementFromPoint(x,y)===em,
    cut:getComputedStyle(row).textOverflow}}).filter(x=>x)`;
const noted=async size=>{const{at,run,comes,check}=await open(size);
  await comes(Object.assign({},asks.main,{offers:OFFERS,question:{kind:'name',title:'NAME a card for Petrified Hamlet: Land',min:1,max:1,choices:[]}}));
  const typed=async text=>{await run(`(()=>{const b=document.querySelector('#card');b.value=${JSON.stringify(text)};b.dispatchEvent(new Event('input'))})()`);await sleep(300);return run(NOTES)};
  const got=[...await typed(''),...await typed('draw')];
  for(const want of['Ben has shown it','In your deck','draw a card']){const x=got.find(x=>x.note.includes(want));
    check(x&&x.inside&&x.wide>=30&&x.seen&&x.cut=='ellipsis',`${at} ${want}: ${JSON.stringify(x||got)}`)}};
"""
NAMES_PAGE = script(NAMES + 'try{await Promise.all([[1440,813],[390,844]].map(noted))}')


# spec 086: a press anywhere in the list of names keeps the focus in the box, so that Enter sends what was clicked
PRESS = r"""
const NAMED={all:['Restless Anchorage','Restless Bivouac','Restless Cottage','Restless Fortress','Restless Prairie','Restless Reef','Restless Spire','Restless Vents'],mine:[]};
NAMED.about=NAMED.all.map(()=>'Land');
const pressed=async size=>{const{T,at,cdp,run,comes,check}=await open(size);
  await comes(Object.assign({},asks.main,{offers:NAMED,question:{kind:'name',title:'NAME a card for Petrified Hamlet: Land',min:1,max:1,choices:[]}}));
  const mouse=(type,x,y,more)=>cdp('Input.dispatchMouseEvent',Object.assign({type,x,y,button:'left',clickCount:1},more));
  const box=()=>run(`[document.activeElement.id,document.querySelector('#card').value]`);
  await run(`document.querySelector('#card').focus()`);await cdp('Input.insertText',{text:'rest'});await sleep(300);
  // the scroll bar of a low window's list is still dragged, also while the page asks its server (every 500 ms)
  const bar=await run(`(()=>{const n=document.querySelector('#names'),r=n.getBoundingClientRect();return{x:r.left+(n.offsetWidth+n.clientWidth)/2,y:r.top+8,far:n.clientHeight,scrolls:n.scrollHeight>n.clientHeight,wide:n.offsetWidth-n.clientWidth}})()`);
  if(size[1]<800){check(bar.scrolls&&bar.wide>=10,`${at}: no scroll bar to drag: ${JSON.stringify(bar)}`);
    // held for more than a second, and further than the bar is long: a drag that holds ends at the bottom of the list
    await mouse('mousePressed',bar.x,bar.y,{buttons:1});for(let i=1;i<=16;i++){await sleep(100);await mouse('mouseMoved',bar.x,bar.y+i*bar.far/16,{buttons:1})}
    await mouse('mouseReleased',bar.x,bar.y+bar.far);await sleep(200);
    const[top,most]=await run(`(n=>[n.scrollTop,n.scrollHeight-n.clientHeight])(document.querySelector('#names'))`),got=await box();
    check(top>=most-1&&got[0]=='card',`${at}: after a drag of the scroll bar: scrolled ${top} of ${most}, ${got}`);
    await run(`document.querySelector('#names').scrollTop=0`)}
  // a double click: the first picks and the list shrinks, so the second lands where no name is
  const p=await run(`(()=>{const r=document.querySelectorAll('#names>div')[2].getBoundingClientRect();return[r.left+20,r.top+r.height/2,document.querySelectorAll('#names>div')[2].textContent]})()`);
  for(const clickCount of[1,2]){await mouse('mousePressed',p[0],p[1],{clickCount});await mouse('mouseReleased',p[0],p[1],{clickCount});await sleep(100)}
  const got=await box();check(got[0]=='card'&&got[1]==p[2],`${at}: after a double click on ${p[2]}: ${got}`);
  for(const type of['keyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key:'Enter',code:'Enter',windowsVirtualKeyCode:13,...type=='keyDown'&&{text:'\r'}});
  await sleep(600);check(JSON.stringify(T.posts)==JSON.stringify([p[2]]),`${at}: sent ${JSON.stringify(T.posts)}, not ${p[2]} once`)};
"""
PRESS_PAGE = script(PRESS + 'try{await Promise.all([[1440,813],[1280,720],[900,700]].map(pressed))}')


# spec 086: a scrolled list of names stays where it is until there is a new list
KEPT = r"""
const MANY={all:[...'ABCDEFGH'].map(x=>'Remote '+x),mine:[]};MANY.about=MANY.all.map(()=>'Land');
const kept=async size=>{const{T,at,cdp,run,comes,check}=await open(size);
  T.frames.push(Object.assign({},frame,{nlog:1,log:[]}));
  await comes(Object.assign({},asks.main,{offers:MANY,question:{kind:'name',title:'NAME a card for Petrified Hamlet: Land',min:1,max:1,choices:[]}}));
  const polls=()=>sleep(1300),top=()=>run(`Math.round(document.querySelector('#names').scrollTop)`);
  const click=async sel=>{await run(`document.querySelector('${sel}').click()`);await sleep(300)};
  const type=async()=>{await run(`(()=>{const b=document.querySelector('#card');b.focus();b.select()})()`);await cdp('Input.insertText',{text:'re'});await sleep(300)};
  await type();
  const p=await run(`(()=>{const n=document.querySelector('#names'),r=n.getBoundingClientRect();return{x:r.left+30,y:r.top+36,more:n.scrollHeight-n.clientHeight}})()`);
  check(p.more>20,`${at}: the list is not low: ${p.more}`);
  await cdp('Input.dispatchMouseEvent',{type:'mouseWheel',x:p.x,y:p.y,deltaX:0,deltaY:p.more});await sleep(300);
  const under=()=>run(`document.elementFromPoint(${p.x},${p.y}).textContent`),was=[await top(),await under()];
  check(was[0]>20,`${at}: the wheel did not scroll: ${was[0]}`);
  const same=async what=>{const now=[await top(),await under()];check(`${now}`==`${was}`,`${at} ${what}: ${now} from ${was}`)};
  await polls();await same('after two polls');
  await cdp('Emulation.setDeviceMetricsOverride',{width:size[0],height:size[1]-6,deviceScaleFactor:1,mobile:false});await sleep(300);
  await cdp('Emulation.setDeviceMetricsOverride',{width:size[0],height:size[1],deviceScaleFactor:1,mobile:false});await polls();await same('after a resize');
  await click('#fold');await polls();await click('#fold');await polls();await same('hidden and shown');
  await click('#prev');await polls();await click('#live');await polls();await same('back and live');
  for(const type of['mousePressed','mouseReleased'])await cdp('Input.dispatchMouseEvent',{type,x:p.x,y:p.y,button:'left',clickCount:1});await sleep(200);
  const box=await run(`document.querySelector('#card').value`);check(box==was[1],`${at}: a click on ${was[1]} wrote ${box}`);
  // a new list begins at its top, and a name marked with the arrow keys stays in sight
  await type();check(await top()==0,`${at}: a new list begins at ${await top()}`);
  for(let i=0;i<8;i++)for(const type of['keyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key:'ArrowDown',code:'ArrowDown',windowsVirtualKeyCode:40});
  const seen=()=>run(`(()=>{const n=document.querySelector('#names'),m=n.querySelector('[aria-selected=true]'),r=n.getBoundingClientRect(),b=m&&m.getBoundingClientRect();
    return m&&b.top>=r.top-1&&b.bottom<=r.bottom+1?m.textContent:'out of sight'})()`);
  await sleep(100);check(await seen()=='Remote H',`${at}: marked: ${await seen()}`);
  await polls();check(await seen()=='Remote H',`${at} marked, after two polls: ${await seen()}`)};
"""
KEPT_PAGE = script(KEPT + 'try{await Promise.all([[1280,720],[900,700]].map(kept))}')


# spec 085: waiting, the header with the button to read the cards, the tag on a new card, and the turn text
WAIT = r"""
const LIB={'Sheltered by Ghosts Bearer':{type:'Creature',cost:'{R}',text:'x'}};
const HALVES=`[...document.querySelectorAll('.side,#ask,#phases,header')].map(e=>e.offsetHeight).join()`;
// everything of the strip's words is inside its box
const WHOLE=`(()=>{const a=document.querySelector('#ask').getBoundingClientRect();return[...document.querySelectorAll('#q,#waits,#words')].filter(e=>{const r=e.getBoundingClientRect();
  return e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1||r.bottom>a.bottom+.5||r.right>innerWidth+.5}).map(e=>e.id+': '+e.textContent)})()`;
const waitsFit=async size=>{const{T,at,run,until,comes,check}=await open(size);
  await comes(asks.main);const before=await run(HALVES);
  const stack=[{n:'Sheltered by Ghosts Bearer',by:'Ada',d:'x'}];
  T.frames.push(Object.assign({},frame,{nlog:2,log:[],stack}));T.decision=0;
  await until(`document.querySelector('#waits').textContent=='Ben may answer Sheltered by Ghosts Bearer.'`);await sleep(300);
  check(await run(HALVES)==before,`${at} waiting: the heights ${await run(HALVES)} from ${before}`);
  const cut=await run(WHOLE);check(!cut.length,`${at} waiting: cut: ${cut}`)};
// The button takes no room: with it and without it the top is as high, the turn text as wide and nothing more is cut.
// Where a full top broke 'Magic table' in two, the button keeps it whole, and the turn text has a few pixels less
const head=async([w,h])=>{const{at,run,comes,check}=await open([w,h]);await comes(asks.main);
  const got=await run(`(()=>{const $=s=>document.querySelector(s),read=$('#read'),coach=$('#coaching').parentNode,link=$('#mylink'),stop=$('#stop'),pick=$('#pick'),full=$('#full');
    const look=()=>({high:$('#top').offsetHeight,turn:$('#turn').clientWidth,cut:[...document.querySelectorAll('header *')].filter(e=>e.offsetParent&&!e.closest('ul,select')&&
      (e.clientWidth&&e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>innerWidth+.5)).map(e=>e.id||e.tagName),
      at:[...document.querySelectorAll('header>:not(.brand)')].filter(e=>e.offsetParent).map(e=>[e.offsetLeft,e.offsetTop])});
    const out=[];for(const has of['','coach','link','coach link','friend','replay']){
      $('#turn').textContent='Ben'+String.fromCharCode(39)+'s turn 12: combat first strike damage';
      coach.hidden=!has.includes('coach');link.hidden=!has.includes('link');stop.hidden=pick.hidden=has=='friend';
      full.hidden=$('#concede').hidden=has=='replay';document.body.classList.toggle('seated',has!='replay');
      read.hidden=false;const now=look(),r=read.getBoundingClientRect(),t=$('#title').getBoundingClientRect();read.hidden=true;$('.brand').style.display='contents';const today=look(),broken=$('#title').offsetHeight>30;$('.brand').style.display='';read.hidden=false;
      if(now.high!=today.high||now.cut.join()!=today.cut.join()||(broken?now.turn<today.turn-12:now.turn!=today.turn||JSON.stringify(now.at)!=JSON.stringify(today.at))||r.top<t.bottom-.5||r.top<0||!r.height)out.push({has,now,today,read:[r.top,r.height],title:t.bottom})}
    return out})()`);
  check(!got.length,`${at} the top with the button: ${got.length} times, first ${JSON.stringify(got[0])}`)};
// The tag of a new card changes no card's size or place
const tags=async size=>{const{at,run,comes,check}=await open(size);await comes(asks.main);
  const got=await run(`(()=>{const c=[...document.querySelectorAll('.me>.h>.c')],look=()=>JSON.stringify([...document.querySelectorAll('#table .c,#table .ld')].map(e=>[e.offsetLeft,e.offsetTop,e.offsetWidth,e.offsetHeight]));
    const had=look(),b=document.createElement('b');b.className='fresh';b.textContent='new';c[1].append(b);const r=b.getBoundingClientRect(),now=look();b.remove();
    return{same:had==now,seen:r.width>0&&r.height>0&&r.left>=0&&r.right<=innerWidth}})()`);
  check(got.same&&got.seen,`${at} the tag: ${JSON.stringify(got)}`)};
// The end of a game stands whole in the strip, above Play again and the line for a friend, and the halves keep their height
// longer than any card's name in the strip. The middle of a watched game has less room, and gets a long real name's length
const LONG_CARD='Asmoranomardicadaistinaculdacar, Bearer of the Extraordinarily Long Name of Sheltered Ghosts';
const WATCHED_CARD='Sheltered Ghosts Bearer of the Endless Wilds';
const ENDED=`(()=>{const $=s=>document.querySelector(s),end=$('#end');if(!end)return{none:1};const box=e=>e.getBoundingClientRect(),a=box(end.parentElement),e=box(end);
  const lines=[...end.children],sides=[...document.querySelectorAll('.side')];
  return{lines:lines.map(p=>p.textContent),first:parseFloat(getComputedStyle(lines[0]).fontSize),next:parseFloat(getComputedStyle(lines[1]).fontSize),
    wide:document.documentElement.scrollWidth-innerWidth,
    cut:[end,...lines].filter(x=>x.scrollHeight>x.clientHeight+1||x.scrollWidth>x.clientWidth+1||box(x).bottom>a.bottom+.5||box(x).right>innerWidth+.5).map(x=>x.tagName),
    over:sides.filter(x=>{const r=box(x);return e.top<r.bottom-.5&&e.bottom>r.top+.5&&e.left<r.right-.5&&e.right>r.left+.5}).length,
    below:['#later','#rematch'].map($).filter(x=>x.offsetParent&&$('#words').contains(x)).map(x=>box(x).top>=e.bottom-.5&&box(x).bottom<=a.bottom+.5&&box(x).height>0),
    sides:sides.map(x=>x.offsetHeight).join(),strip:$('#ask').offsetHeight,mid:$('#mid').offsetHeight,
    squeezed:['#later','#rematch'].map($).filter(x=>x.offsetParent&&x.scrollHeight>x.clientHeight+1).map(x=>x.id)}})()`;
const ends=async([w,h,who])=>{const{T,at,cdp,run,until,comes,check}=await open([w,h]);const name=`${at} the end, ${who}:`;
  // a page learns who sits when it loads
  const seated=who!='a watcher';if(!seated){T.over={people:null};await cdp('Page.reload')}
  if(seated)await comes(asks.main);else await until(`!!document.querySelector('.side .c')`);await sleep(300);
  const sides=()=>run(`[...document.querySelectorAll('.side')].map(x=>x.offsetHeight).join()`);
  const players=frame.players.map(p=>p.name=='Ada'?Object.assign({},p,{life:0}):p);
  T.frames.push(Object.assign({},frame,{nlog:3,players,log:[`Damage: ${seated?LONG_CARD:WATCHED_CARD} (41) deals 17 combat damage to Ada.`,'Life: Life: Ada 17 > 0']}));
  // the same board while the game still waits, and then over
  T.decision=0;await until(`[...document.querySelectorAll('.side .life,.side .bar')].some(e=>/\\b0\\b/.test(e.textContent))`);await sleep(600);
  // what may not grow: the strip of a seat, or the middle of a watched game
  const strip=()=>run(`document.querySelector('${seated?'#ask':'#mid'}').offsetHeight`),before=await strip();
  T.over={live:false,result:'Ben wins on turn 7',ended:'life',people:seated?['Ada']:null};
  await until(`!!document.querySelector('#end')`);await sleep(600);
  // the line for a friend and Play again, which this server has no game for
  // shown and measured in one call: the page hides the button again when it next asks the server
  const shown=seated?`(()=>{const e=document.querySelector('${who=='a friend'?'#later':'#rematch'}');e.hidden=false;
    if(e.id=='later')e.textContent='Keep this page open. If your friend starts another game, it begins here.'})(),`:'';
  const got=await run(shown+ENDED),told=`${name} ${JSON.stringify(got)}`;
  check(got.lines&&got.lines.length==3&&got.lines[0]==(seated?'You lose':'Ben wins')&&got.first>got.next,`${told} the lines`);
  check(got.wide<=0&&got.cut&&!got.cut.length&&!got.over,`${told} cut or covered`);
  check(got.below&&got.below.length==(seated?1:0)&&got.below.every(x=>x),`${told} below`);
  check(got.squeezed&&!got.squeezed.length&&(seated?got.strip:got.mid)==before,`${told} the strip, from ${before}`);
  // the halves are as high with the result as without it
  await run(`document.querySelector('#end').remove();dispatchEvent(new Event('resize'))`);await sleep(400);
  check(got.sides==await sides(),`${told} the halves, without the end ${await sides()}`)};
"""
WAIT_PAGE = script(
    WAIT
    + 'try{const sizes=[[1440,813],[1280,720],[861,700],[390,844]];'
    'await Promise.all(sizes.map(waitsFit));await Promise.all(sizes.map(tags));'
    'await Promise.all([[1440,813],[1280,720],[861,700],[390,844],[375,844]]'
    ".flatMap(([w,h])=>['the owner','a friend','a watcher'].map(who=>[w,h,who])).map(ends));await Promise.all("
    + HEAD_SIZES
    + '.map(head))}'
)
TURN = r"""
const flying=async([size,less])=>{const{T,at,cdp,run,until,comes,check}=await open(size);
  if(less)await cdp('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  // with a creature that can be clicked
  const acts=more=>Object.assign(ask(['pass','next','turn'],more),{question:{kind:'priority',title:'',min:1,max:1,choices:[{id:'#9',kind:'activate',card:creature(10,mine[0],true),cost:'{1}',text:'Grows'},...['pass','next','turn'].map(id=>({id,kind:id,label:id}))]}});
  await comes(acts());
  // a button that a new question leaves in place: one in the strip is redrawn with it, whatever flies
  await run(`document.querySelector('#concede').focus()`);
  T.view=acts({turn:8,yourTurn:false});T.decision++;
  await until(`!!document.querySelector('#whoseturn>span')`);
  const where=()=>run(`(()=>{const s=document.querySelector('#whoseturn>span');if(!s)return null;const r=s.getBoundingClientRect(),t=document.querySelector('#table').getBoundingClientRect();
    return[r.left+r.width/2-(t.left+t.width/2),r.top+r.height/2-(Math.max(0,t.top)+Math.min(innerHeight,t.bottom))/2,s.textContent,getComputedStyle(s).animationName]})()`);
  const first=await where();await sleep(350);const middle=await where();
  check(first&&middle&&middle[2]=="Ben's turn"&&Math.abs(middle[0])<2&&Math.abs(middle[1])<2,`${at} the text: ${JSON.stringify([first,middle])}`);
  if(less)check(first[0]==middle[0]&&first[3]=='none',`${at} with less movement: ${JSON.stringify([first,middle])}`);
  else check(Math.abs(first[0])>20&&first[3]=='fly',`${at} it flies: ${JSON.stringify([first,middle])}`);
  // nothing under it is lost: every button and card that shows is what a click there gets
  const under=await run(`[...document.querySelectorAll('#table .can,#pass button,#ch button')].filter(e=>{const r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
    const f=e.closest('.field'),b=f&&f.getBoundingClientRect();if(!r.width||y<0||y>innerHeight||b&&(r.top<b.top||r.bottom>b.bottom))return false;return!e.contains(document.elementFromPoint(x,y))}).length`);
  check(!under,`${at}: ${under} under the text`);
  check(await run(`document.activeElement===document.querySelector('#concede')`),`${at}: the focus moved`);
  // a button and a card right below the text take a click
  for(const what of['#pass button','#table .can']){
    const hit=await run(`(()=>{const e=document.querySelector('${what}'),s=document.querySelector('#whoseturn>span'),r=e.getBoundingClientRect();
      const n=s||document.querySelector('#whoseturn').appendChild(document.createElement('span'));n.textContent="Ben's turn";n.style.animation='none';
      n.style.position='fixed';n.style.left=r.left+'px';n.style.top=r.top+r.height/2-n.offsetHeight/2+'px';n.id='over';
      return e.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2))})()`);
    check(hit,`${at}: ${what} is covered`)}
  await run(`document.querySelectorAll('#whoseturn>span').forEach(e=>e.remove())`)};
"""
TURN_PAGE = script(
    TURN + 'try{await Promise.all([[[1440,813]],[[1280,720]],[[390,844]],[[1440,813],true]].map(flying))}'
)

# the windows, the servers and the switch for the scroll bars of the script above, and these measurements
TITLE_PAGE = script(
    TITLE
    + 'try{await Promise.all([375,390].flatMap(w=>[null,"",...LONG].map(l=>[w,844,l]))'
    + '.concat([865,900,950,995].map(w=>[w,700,""])).map(titled))}'
)
# spec 097: the lines about commanders, for both players, on the owner's page and on a friend's. They are long, and there
# are many: partners on one side, damage from more than one commander, and costs that grow. With them no page is wider
# than its window, and the halves do not jump when a question comes, changes or goes (as in spec 076)
COMMANDERS = r"""
const KEY='k'.repeat(43);
const A=['Ardenn, Intrepid Archaeologist',"Kraum, Ludevic's Opus"],B=['Gisela, Blade of Goldnight'];
// before any cast, then with the commanders on the battlefield and damage from them, then back with what a cast costs more
const phases=[['{2}{W}',false],['',true],['{14}{W}{W}{W}',true]];
const sides=([cost,hit])=>[[A,B],[B,A]].map(([own,other],k)=>({cz:cost?own.map((n,i)=>({i:200+10*k+i,n})):[],cmd:own.map(n=>({n,cast:2,cost})),
  cd:hit?other.map(n=>({by:['Ben','Ada'][k],n,d:18})):[]}));
// a seat's board is drawn from the view of its question, and without one from the last picture: both have them
const viewed=(base,phase)=>{const[a,b]=sides(phase),side=(p,x)=>Object.assign({},p,{life:40,command:x.cz.map(c=>({id:c.i,name:c.n})),
  commanders:x.cmd.map(c=>({name:c.n,cast:c.cast,cost:c.cost})),commanderDamage:x.cd.map(d=>({by:d.by,name:d.n,damage:d.d}))});
  return Object.assign({},base,{you:side(you,a),them:side(them,b)})};
const commanded=(phase,nlog)=>Object.assign({},frame,{nlog,log:[],players:frame.players.map((p,k)=>Object.assign({},p,{life:40},sides(phase)[k]))});
const BOARD=`(()=>{const box=e=>{const r=e.getBoundingClientRect();return[Math.round(r.left),Math.round(r.top+scrollY),Math.round(r.width),Math.round(r.height)]};
  const lines=[...document.querySelectorAll('.bar span[data-n]')];
  return{wide:document.documentElement.scrollWidth,window:innerWidth,lines:lines.length,board:JSON.stringify([...document.querySelectorAll('.side,#phases,#ask,header')].map(box)),
    cut:lines.filter(e=>{const r=e.getBoundingClientRect(),side=e.closest('.side');return!r.width||r.left<0||r.right>innerWidth+.5||e.scrollWidth>e.clientWidth+1&&e.clientWidth
      ||side.scrollWidth>side.clientWidth+1}).map(e=>e.textContent)}})()`;
const commandedBoard=async([w,h,who])=>{const{T,at,cdp,run,until,check}=await open([w,h]),friend=who=='a friend',name=`${at} ${who}`;
  T.frames[0]=commanded(phases[0],1);
  // a question, or none for ''. The friend's page asks with no name, so the whole seat is given with each answer
  let decision=0;
  const asked=view=>{decision=view?decision+1:decision;const seat={name:'Ada',decision:view?decision:0,pictures:1,problem:'',revealed:[],fullControl:false};
    if(view)seat.view=view;
    T.over=Object.assign({pilots:['you','a friend'],seat},friend?{id:'friend-1',people:undefined,pictures:undefined}:{})};
  asked(viewed(asks.main,phases[0]));
  // again from the start, or the owner's page would keep the first picture without them
  await cdp('Page.navigate',{url:'about:blank'});await cdp('Page.navigate',{url:`http://127.0.0.1:${T.server.address().port}/`+(friend?`#seat=${KEY}`:'')});
  const titled=view=>view?`document.querySelectorAll('#moves button').length>0`:`!document.querySelectorAll('#pass button').length`;
  for(const[i,phase]of phases.entries()){
    if(i)T.frames.push(commanded(phase,1+i));
    let first='';
    for(const[step,view]of[['a question',asks.main],['a longer question',Object.assign({},asks.theirs,{yourTurn:true})],['no question',null],['a question again',asks.second]]){
      asked(view&&viewed(view,phase));
      // the commanders of both, three in all, and the damage from each once there is some
      const count=phase[1]?6:3,cost=phase[0]?`${phase[0]} to cast`:'18 commander damage';
      await until(`document.querySelectorAll('.bar span[data-n]').length==${count}&&document.querySelector('#table').textContent.includes(${JSON.stringify(cost)})&&${titled(view)}`);
      await sleep(700);const got=await run(BOARD),where=`${name} picture ${i}, ${step}`;
      check(got.wide<=got.window,`${where}: the page is wider than the window: ${JSON.stringify(got)}`);
      check(!got.cut.length,`${where}: cut: ${JSON.stringify(got.cut)}`);
      if(!first)first=got.board;else check(got.board==first,`${where}: the board jumps: ${first} then ${got.board}`)}}};
"""
COMMANDERS_PAGE = script(
    COMMANDERS
    + "try{await Promise.all([[1440,813],[1280,720],[390,844],[375,700]]"
    + ".flatMap(([w,h])=>['the owner','a friend'].map(who=>[w,h,who])).map(commandedBoard))}"
)
# spec 088: "Since your last choice" stands above the log and covers no line of it, and the new lines on the cards
# change no size
LOG = r"""
const NAMES=['Goblin Guide','Monastery Swiftspear','Hired Claw','Heartfire Hero','Manifold Mouse'];
const words={'Heartfire Hero':'Flying, first strike, vigilance, trample, lifelink, deathtouch, menace','Manifold Mouse':'Reach',
  'Goblin Guide':'Haste','Monastery Swiftspear':'Vigilance'};
const told=Object.fromEntries(Object.entries(cards).map(([n,c])=>[n,Object.assign({},c,{text:words[n]||c.text})]));
told['Cat Token']=told['Cat Token']||{cost:'',type:'Creature',text:''};
const attackers=['Monastery Swiftspear','Monastery Swiftspear','Aven Interrupter'].map((n,i)=>Object.assign(creature(50+i,n,false),{tapped:true}));
const plain=ask(['pass','next','turn'],{cards,you:Object.assign({},you,{battlefield:[...mine.map((n,i)=>creature(10+i,n,true)),land(30,'Mountain',true)]}),
  them:Object.assign({},them,{battlefield:[...attackers.map(c=>Object.assign({},c)),land(70,'Plains',false)]})});
const rich=ask(['pass','next','turn'],{cards:told,combat:[{attacker:50,blockers:[10,11]},{attacker:51,blockers:[12]},{attacker:52,blockers:[]}],
  you:Object.assign({},plain.you,{battlefield:plain.you.battlefield.map(c=>Object.assign({},c,
    c.id==10||c.id==11||c.id==13?{counters:{P1P1:1},keywords:words[c.name].split(', ').map(k=>k[0].toUpperCase()+k.slice(1))}:
    words[c.name]?{keywords:words[c.name].split(', ').map(k=>k[0].toUpperCase()+k.slice(1))}:{}))}),
  them:Object.assign({},plain.them,{battlefield:plain.them.battlefield.map(c=>c.id==50?Object.assign({},c,{counters:{P1P1:1},keywords:['Vigilance']}):c)}),said:Array.from({length:14},(_,i)=>({kind:'log',text:`Land: Ben played Swamp (${i+1})`}))});
const history=Array.from({length:12},(_,i)=>Object.assign({},frame,{turn:i+1,at:i,nlog:1,log:[`Turn: Turn ${i+1} (${i%2?'Ben':'Ada'})`,
  `Land: ${i%2?'Ben':'Ada'} played Mountain (${i+3})`,`Add To Stack: ${i%2?'Ben':'Ada'} cast Lightning Strike targeting [Hired Claw (12)]`,
  'Resolve Stack: Lightning Strike ability fizzles.']}));
// what of the list lies over what of the log, and whether the newest line of the log is there to be read
const SEEN088=`(()=>{const q=s=>document.querySelector(s),box=e=>e.getBoundingClientRect(),since=q('#since'),
  parts=[since.querySelector('summary'),...(since.open?[since.querySelector('ul')]:[])],log=[q('#acts').closest('section'),q('#log').closest('details')];
  const over=parts.flatMap(p=>log.filter(l=>{const a=box(p),b=box(l);return a.width&&b.width&&a.left<b.right-.5&&b.left<a.right-.5&&a.top<b.bottom-.5&&b.top<a.bottom-.5}).map(l=>l.tagName));
  // the newest turn is first, and its newest line is its last
  const rows=[...q('#acts').children],next=rows.findIndex((e,i)=>i&&e.classList.contains('T')),last=rows[(next<0?rows.length:next)-1],a=box(last),b=box(q('#acts')),hit=document.elementFromPoint(a.left+a.width/2,Math.min(a.bottom-3,b.bottom-3));
  const ul=since.querySelector('ul');
  return{over:over.join(),home:since.parentNode.tagName,open:since.open,shown:!since.hidden,list:since.open?box(ul).height:0,
    below:!since.open||box(ul).top>=box(since.querySelector('summary')).bottom-.5,
    newest:a.height>0&&a.bottom<=b.bottom+1.5&&a.top>=b.top-1.5,onTop:innerWidth<861||last.contains(hit),last:last.textContent}})()`;
const CARDSIZES=`JSON.stringify([...document.querySelectorAll('#table .field .c')].map(c=>[c.dataset.i,c.offsetWidth,c.offsetHeight]))`;
// each name, life total and power is there to be read, and nothing on a card runs out of it
const READ=`(()=>{const out=[],box=e=>e.getBoundingClientRect();
  for(const c of document.querySelectorAll('#table .field .c')){const f=c.closest('.field');c.scrollIntoView({block:'nearest'});const r=box(c);
    for(const x of c.querySelectorAll('.n,.pt,.kw,.f,.f i')){const a=box(x),hit=document.elementFromPoint(a.left+Math.min(a.width/2,20),a.top+a.height/2);
      if(!x.textContent)continue;
      if(!a.height||a.bottom>r.bottom+.5||a.top<r.top-.5||a.right>r.right+.5||a.left<r.left-.5)out.push(c.dataset.n+' out: '+x.className+' '+x.tagName+' '+x.textContent);
      else if(x.matches('.pt')&&!c.contains(hit))out.push(c.dataset.n+' hidden: '+x.textContent);
      else if(x.matches('.f i')&&(x.scrollWidth>x.clientWidth+1&&x.clientWidth||x.scrollHeight>x.clientHeight+1&&x.clientHeight))out.push(c.dataset.n+' cut: '+x.textContent)}}
  // what hangs below a card for a block keeps its numbers, and leaves the power in sight
  for(const x of document.querySelectorAll('#table .field .c>.fight')){const c=x.parentNode,r=box(c),a=box(x),p=c.querySelector('.pt');c.scrollIntoView({block:'nearest'});
    for(const n of x.querySelectorAll('b')){const b=box(n),t=box(x);if(!b.width||b.left<t.left-.5||b.right>t.right+.5||n.scrollWidth>n.clientWidth+1&&n.clientWidth)out.push(c.dataset.n+' number cut: '+x.textContent)}
    if(a.left<r.left-.5||a.right>r.right+.5)out.push(c.dataset.n+' tag too wide');
    if(p&&box(x).top<box(p).bottom-4.5)out.push(c.dataset.n+' tag over the power');
    // nor over what stands at the foot, such as a counter, but for the room below its letters
    for(const i of c.querySelectorAll('.f i')){if(!i.textContent)continue;const g=document.createRange();g.selectNodeContents(i);
      const under=g.getBoundingClientRect().bottom-box(x).top;if(under>1)out.push(c.dataset.n+' tag over '+i.textContent+' by '+under)}}
  for(const x of document.querySelectorAll('.life,.who')){const a=box(x);if(!a.height||a.width<1||x.scrollWidth>x.clientWidth+1&&x.clientWidth)out.push('bar: '+x.textContent)}
  return out})()`;
const logged=async size=>{const{T,at,cdp,run,until,comes,check}=await open(size),wide=size[0]>860;
  T.frames.splice(0,T.frames.length,...history);
  await cdp('Page.navigate',{url:'about:blank'});await cdp('Page.navigate',{url:`http://127.0.0.1:${T.server.address().port}/`});await until(`!!document.querySelector('#q')`);
  await comes(plain);await until(`document.querySelectorAll('#table .field .c').length==8&&document.querySelectorAll('#acts>*').length>8`);
  const sizes=await run(CARDSIZES);
  await comes(rich);await until(`!document.querySelector('#since').hidden&&!!document.querySelector('#table .kw')`);await sleep(900);
  check(await run(CARDSIZES)==sizes,`${at}: a card changed its size: ${sizes} then ${await run(CARDSIZES)}`);
  const read=await run(READ);check(!read.length,`${at}: ${JSON.stringify(read)}`);
  const said=await run(`document.querySelector('#table').textContent`);
  for(const want of[/blocks Monastery Swiftspear \(1\)/,/blocks Monastery Swiftspear \(2\)/,/blocked by /,/1 \+1\/\u2060?\+1/,/flying, first strike/])check(want.test(said),`${at}: no ${want}: ${said}`);
  for(const full of[false,true]){await run(`document.querySelector('#log').closest('details').open=${full}`);
    for(const open of[true,false,true]){await run(`(s=>{if(s.open!=${open})s.querySelector('summary').click()})(document.querySelector('#since'))`);await sleep(300);
      const got=await run(SEEN088),what=`${at} ${open?'open':'closed'}${full?' with the full log':''}: ${JSON.stringify(got)}`;
      check(got.shown&&got.open==open&&got.home==(wide?'ASIDE':'DIV'),`${what}: where it is`);
      check(!got.over,`${what}: it covers the log`);check((!wide||got.below)&&(!open||got.list>20),`${what}: the list`);
      if(wide)check(got.newest&&got.onTop,`${what}: the newest line is not in sight`)}}
  // with room again, the newest turn is back at the top of the log, under its name
  await run(`document.querySelector('#log').closest('details').open=false;scrollTo(0,0)`);await sleep(300);
  if(wide)check(await run(`(()=>{const a=document.querySelector('#acts');return a.firstElementChild.getBoundingClientRect().top>=a.getBoundingClientRect().top-1})()`),`${at}: the log stays scrolled`);
  const shot=process.env.SHOTS;
  if(shot){
    fs.writeFileSync(`${shot}/${at}.png`,Buffer.from((await cdp('Page.captureScreenshot',{format:'png'})).data,'base64'))}};
"""
LOG_PAGE = script(LOG + 'try{await Promise.all([[1440,813],[1280,720],[900,700],[860,700]].map(logged))}')
# spec 092: the edges round the half and the strip, the badge and the words before a question take no room
EDGE = r"""
const LOOKS=`JSON.stringify([...document.querySelectorAll('#table .c,#table .ld,#table .side,#table .bar,#table .field,#table .h,#ask,#phases,header,footer')].map(e=>{const r=e.getBoundingClientRect();return[r.x,r.y+scrollY,r.width,r.height]}).concat([[document.documentElement.scrollWidth]]))`;
const edges=async size=>{const{T,at,run,comes,check}=await open(size);
  const order=Object.assign({},asks.main,{question:{kind:'order',title:'ORDER your triggers: the first resolves last',min:2,max:2,
    choices:[0,1].map(i=>({id:'#'+i,kind:'trigger',label:'t',text:'Draw a card.',card:creature(10+i,mine[i],true)}))}});
  await comes(asks.main);await run(`(()=>{const b=document.querySelector('#myorder');b.checked=false;b.onchange()})()`);
  const strip=new Set();
  for(const[name,v]of[['your turn',asks.main],["Ben's turn",asks.theirs],['the order',order],['no question',null]]){
    if(v)await comes(v);else{await comes(asks.main);await run(`document.querySelector('#pass button').click()`);await sleep(800)}
    const got=await run(`(()=>{const q=s=>[...document.querySelectorAll(s)];return{edges:q('.side.turn,#ask.yours').map(e=>getComputedStyle(e).outlineWidth),badge:q('.side.turn .who').map(e=>e.dataset.badge),q:document.querySelector('#q').textContent}})()`);
    check(got.edges.length==(v?2:1)&&got.edges.every(x=>x=='3px')&&got.badge.length==1&&/turn$/.test(got.badge[0])&&got.q.startsWith('Your move: ')==!!v,`${at} ${name}: ${JSON.stringify(got)}`);
    strip.add(await run(`document.querySelector('#ask').offsetHeight`));
    // and as the page was before
    const now=await run(LOOKS);
    await run(`(()=>{document.querySelector('.side.turn .who').dataset.badge='active';for(const e of document.querySelectorAll('.side,#ask'))e.classList.remove('turn','yours');
      const t=document.querySelector('#q');t.textContent=t.textContent.replace('Your move: ','')})()`);
    const before=await run(LOOKS);
    check(now==before,`${at} ${name}: moved: ${now} from ${before}`)}
  check(strip.size==1,`${at}: the strip has more than one height: ${[...strip]}`)};
"""
EDGE_PAGE = script(EDGE + 'try{await Promise.all([[1440,813],[1280,720],[390,844],[375,700]].map(edges))}')

# spec 092: the open gold line covers no button and no card that can be clicked. The mouse really moves, as the line
# opens when it is crossed on the way
GOLD = r"""
const gold=async([w,h,count])=>{const{T,at,cdp,run,comes,check}=await open([w,h]),name=`${at}, ${count} sentences:`;
  const cards=['Bitter Triumph','Shock','Opt','Lightning Helix','Murder','Duress','Negate','Essence Scatter'];
  const told=Object.assign({},asks.main,{said:cards.slice(0,count).map(c=>({kind:'log',text:`Resolve Stack: ${c} ability fizzles.`}))});
  const move=(x,y)=>cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x,y});
  await comes(asks.main);await run(`document.querySelector('#pass button').click()`);await sleep(500);await comes(told);
  // however often the page is drawn, the strip stays where it is (spec 093: it is drawn again all the time)
  const tops=await run(`[1,2,3,4].map(()=>{draw();return Math.round(document.querySelector('#ask').getBoundingClientRect().top)})`);
  check(new Set(tops).size==1,`${name} the strip moves with each look: ${tops}`);
  const all=`[...document.querySelectorAll('#ask button,#ask summary,#table .can,#phases button')].filter(e=>e.offsetParent&&!e.disabled&&!e.closest('#said'))`;
  const many=await run(`${all}.length`);check(many>6,`${name} only ${many} to click`);
  let opened=0;
  for(let i=0;i<many;i++){
    const p=await run(`(()=>{const e=${all}[${i}];if(!e)return null;e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect(),x=r.left+Math.min(r.width/2,20),y=r.top+Math.min(r.height/2,12),f=e.closest('.field'),b=f&&f.getBoundingClientRect();
      if(!r.width||b&&(y<b.top||y>b.bottom)||!e.contains(document.elementFromPoint(x,y)))return null;
      return{x,y,phase:!!e.closest('#phases'),what:e.dataset.n||e.textContent,said:document.querySelector('#said').getBoundingClientRect().top}})()`);
    if(!p)continue;
    // up to a phase from your half, and down to all else from the other player's; through the line where that is its way
    const from=p.phase?h-2:2,step=p.y>from?9:-9;await move(1,from);
    for(let y=from;(p.y-y)*step>0;y+=step)await move(p.x,y);
    await move(p.x,p.y);await sleep(30);
    const got=await run(`(()=>{const e=${all}[${i}],s=document.querySelector('#said'),a=s.getBoundingClientRect(),r=e.getBoundingClientRect();
      return{hit:e.contains(document.elementFromPoint(${p.x},${p.y})),under:document.elementFromPoint(${p.x},${p.y}).id,open:s.matches(':hover')||a.height>32}})()`);
    check(got.hit,`${name} ${p.what} is covered: ${JSON.stringify(got)}`)}
  // under the pointer it is open, over nothing that can be clicked, and all of it can be read
  const spot=await run(`(()=>{const s=document.querySelector('#said');s.scrollIntoView({block:'nearest'});const b=s.getBoundingClientRect();return[b.left+30,b.top+8]})()`);
  await move(1,2);await move(spot[0],spot[1]);await sleep(100);
  const got=await run(`(()=>{const s=document.querySelector('#said'),a=s.getBoundingClientRect(),css=getComputedStyle(s);
    return{height:a.height,all:s.scrollHeight<=s.clientHeight+1||css.overflowY=='auto',text:document.querySelector('#went').textContent,
      over:${all}.filter(e=>{const r=e.getBoundingClientRect();return a.left<r.right-.5&&r.left<a.right-.5&&a.top<r.bottom-.5&&r.top<a.bottom-.5}).map(e=>e.dataset.n||e.textContent)}})()`);
  check(!got.over.length,`${name} open, it lies over ${got.over}`);
  check(got.all&&got.height>=15&&got.text.startsWith('Since your last action: ')&&cards.slice(0,count).every(c=>got.text.includes(c)),`${name} not all can be read: ${JSON.stringify(got)}`);
  // and the button under it takes a click
  await move(1,2);const end=await run(`(()=>{const e=[...document.querySelectorAll('#pass button')].pop();e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
  for(let y=2;y<end[1];y+=9)await move(end[0],y);
  await move(end[0],end[1]);const sent=T.posts.length;
  for(const type of['mousePressed','mouseReleased'])await cdp('Input.dispatchMouseEvent',{type,x:end[0],y:end[1],button:'left',clickCount:1});
  await sleep(500);const asked=await run(`document.querySelector('#sure').open`);
  check(T.posts.length==sent+1||asked,`${name} the click on End turn did nothing`)};
"""
GOLD_PAGE = script(
    GOLD
    + 'try{await Promise.all([[1440,813],[1280,720],[900,700],[390,844]]'
    '.flatMap(([w,h])=>[1,4,8].map(n=>[w,h,n])).map(gold))}'
)
# spec 092: after many lines the button under what Forge did is still in sight, and the newest line too
FORGE = r"""
const forged=async size=>{const{T,at,cdp,run,comes,check}=await open(size);
  const order=Object.assign({},asks.main,{question:{kind:'order',title:'ORDER your triggers: the first resolves last',min:3,max:3,
    choices:[0,1,2].map(i=>({id:'#'+i,kind:'trigger',label:'t',text:'Draw a card.',card:creature(10+i,mine[i],true)}))}});
  await comes(asks.main);T.view=order;T.decision++;await sleep(1500);
  await comes(Object.assign({},asks.main,{said:Array.from({length:30},(_,i)=>({kind:'log',text:`Land: Ben played Swamp (${i+1})`}))}));
  await run(`document.querySelector('#since summary').scrollIntoView({block:'end'})`);await sleep(200);
  const got=await run(`(()=>{const u=document.querySelector('#since ul'),all=[...u.children],b=u.querySelector('button'),
    seen=e=>{const r=e.getBoundingClientRect(),o=u.getBoundingClientRect(),y=r.top+r.height/2;return y>o.top&&y<o.bottom&&e.contains(document.elementFromPoint(r.left+Math.min(r.width/2,30),y))},
    r=b.getBoundingClientRect();return{button:seen(b),newest:seen(all[all.length-1]),first:all[0].contains(b),lines:all.length,scrolled:u.scrollTop>50,at:[r.left+r.width/2,r.top+r.height/2]}})()`);
  check(got.lines==31&&got.first&&got.scrolled&&got.button&&got.newest,`${at}: ${JSON.stringify(got)}`);
  for(const type of['mousePressed','mouseReleased'])await cdp('Input.dispatchMouseEvent',{type,x:got.at[0],y:got.at[1],button:'left',clickCount:1});
  await sleep(300);check(await run(`localStorage.getItem('triggers')=='own'`),`${at}: the button took no click`)};
"""
FORGE_PAGE = script(
    FORGE + 'try{await Promise.all([[1440,813],[1280,720],[900,700],[390,844]].map(forged))}'
)

# spec 100: the four looks of a face. Each file is drawn large, as the server sends it, and so is the one it replaces.
# All are on the page at once, as two looks of one file may be there, and each is shot at the same place, where a
# gradient comes out the same
LOOKS = r"""
const http=require('http'),fs=require('fs'),{spawn}=require('child_process');
const[,,shell,profile,root,policy]=process.argv;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const page='<!doctype html><style>img{position:absolute;left:0;top:0;width:200px;height:200px;visibility:hidden}</style>'+
  ['ada','ben'].flatMap(n=>['/tests/faces_before/'+n+'.svg','/'+n+'.svg','/'+n+'.svg#worried','/'+n+'.svg#beaten','/'+n+'.svg#skeleton']).map(s=>`<img src="${s}">`).join('');
const server=http.createServer((req,res)=>{const path=new URL(req.url,'http://x').pathname,
  send=(type,body)=>{res.writeHead(200,{'Content-Type':type,'Content-Security-Policy':policy,'X-Content-Type-Options':'nosniff'});res.end(body)};
  if(path=='/')return send('text/html; charset=utf-8',page);
  if(/^\/(tests\/faces_before\/)?(ada|ben)\.svg$/.test(path))return send('image/svg+xml',fs.readFileSync(root+path));
  res.writeHead(404);res.end()});
(async()=>{
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const child=spawn(shell,['--remote-debugging-pipe',`--user-data-dir=${profile}`,'--no-first-run','--mute-audio','--disable-background-networking',
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','about:blank'],{stdio:['ignore','ignore','ignore','pipe','pipe']});
let n=0,buf='';const waiting=new Map();
child.stdio[4].on('data',d=>{buf+=d;let i;while((i=buf.indexOf('\0'))>=0){const m=JSON.parse(buf.slice(0,i));buf=buf.slice(i+1);
  if(m.id&&waiting.has(m.id)){const[ok,no]=waiting.get(m.id);waiting.delete(m.id);m.error?no(Error(m.error.message)):ok(m.result)}}});
const send=(method,params={},sessionId)=>new Promise((ok,no)=>{const id=++n;waiting.set(id,[ok,no]);child.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0')});
try{
const{targetId}=await send('Target.createTarget',{url:'about:blank'}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
const cdp=(m,p)=>send(m,p,sessionId);await cdp('Runtime.enable');
const run=async code=>(await cdp('Runtime.evaluate',{expression:code,returnByValue:true})).result.value;
await cdp('Emulation.setDeviceMetricsOverride',{width:1000,height:400,deviceScaleFactor:1,mobile:false});
await cdp('Page.navigate',{url:`http://127.0.0.1:${server.address().port}/`});
for(let i=0;!await run(`document.images.length==10&&[...document.images].every(i=>i.complete&&i.naturalWidth)`).catch(()=>false);i++){if(i>100)throw Error('no pictures');await sleep(100)}
await sleep(500);
const shots=[];for(let i=0;i<10;i++){await run(`[...document.images].forEach((e,k)=>e.style.visibility=k==${i}?'visible':'hidden')`);await sleep(100);
  shots.push((await cdp('Page.captureScreenshot',{format:'png',clip:{x:0,y:0,width:200,height:200,scale:1}})).data)}
process.stdout.write(JSON.stringify(shots))}
finally{try{await Promise.race([send('Browser.close'),sleep(3000)])}catch(e){}child.kill();server.closeAllConnections();server.close()}
})().catch(e=>{console.error(e);process.exit(1)});
"""

# spec 100: a new look and the ring move nothing, and the ring and its number are there to be read
FACES = r"""
const FACEBOXES=`JSON.stringify([...document.querySelectorAll('#table .c,#table .ld,#table .side,#table .bar,#table .bar>*,#table .field,#table .h,#table .av,#ask,#phases,header,footer')].map(e=>{const r=e.getBoundingClientRect();return[r.x,r.y+scrollY,r.width,r.height]}).concat([[document.documentElement.scrollWidth]]))`;
// for each half: the size of its picture, what is wrong with its ring and number, and whether they are there
const RING=`(()=>[...document.querySelectorAll('.side')].map(side=>{const face=side.querySelector('.face'),[img,ring,num]=face.children,out=[];
  if(!num.hidden){face.scrollIntoView({block:'center'});const n=num.getBoundingClientRect(),o=ring.getBoundingClientRect(),s=side.getBoundingClientRect(),
    // the edge of the half whose turn it is lies inside it
    edge=side.classList.contains('turn')?3:0;
    for(const[what,r]of[['number',n],['ring',o]])if(!r.width||r.left<s.left+edge-.5||r.right>s.right-edge+.5||r.top<s.top+edge-.5||r.bottom>s.bottom-edge+.5)out.push(what+' at the edge: '+[r.left,r.top,r.right,r.bottom]+' in '+[s.left,s.top,s.right,s.bottom]);
    if(num.scrollWidth>num.clientWidth+1||n.height<9)out.push('number cut');
    const hits=[[n.left+2,n.top+n.height/2],[n.left+n.width/2,n.top+2],[n.left+n.width/2,n.top+n.height/2],[n.left+n.width/2,n.bottom-2],[n.right-2,n.top+n.height/2]];
    for(const[x,y]of hits)if(document.elementFromPoint(x,y)!=num)out.push('number covered at '+[x,y]+' by '+document.elementFromPoint(x,y).outerHTML.slice(0,80));
    for(const[x,y]of[[o.left+1,o.top+o.height/2],[o.right-1,o.top+o.height/2],[o.left+o.width/2,o.top+1]])if(!face.contains(document.elementFromPoint(x,y)))out.push('ring covered at '+[x,y])}
  // what a mouse that rests on the middle of the picture is told
  face.scrollIntoView({block:'center'});const m=img.getBoundingClientRect(),under=document.elementFromPoint(m.left+m.width/2,m.top+m.height/2).closest('[title]');
  return{size:img.offsetWidth+'x'+img.offsetHeight,look:img.getAttribute('src'),turn:side.classList.contains('turn'),num:num.hidden?'':num.textContent,title:under?under.title:'',out}}))()`;
const faced=async size=>{const{at,run,comes,check}=await open(size),narrow=size[0]<861,want=narrow?'30x30':'52x52';
  const by=damage=>[{by:'Ben',name:'Danitha Capashen, Paragon',damage}];
  const board=(a,b,hit,yourTurn)=>ask(['pass','next','turn'],{yourTurn,you:Object.assign({},you,{life:a},hit&&{commanderDamage:by(hit)}),them:Object.assign({},them,{life:b},hit&&{commanderDamage:by(hit)})});
  const plainly=`(()=>{for(const f of document.querySelectorAll('.face')){const[img,ring,num]=f.children;ring.hidden=num.hidden=true;img.src=img.getAttribute('src').split('#')[0]}})()`;
  for(const yourTurn of[true,false]){
    // the look alone, by life
    let first='';
    for(const[a,b,la,lb]of[[17,12,'',''],[9,4,'#worried','#beaten'],[0,-3,'#skeleton','#skeleton']]){
      await comes(board(a,b,0,yourTurn));await sleep(900);const got=await run(RING),now=await run(FACEBOXES),what=`${at} life ${a} ${b}: ${JSON.stringify(got)}`;
      check(got.every(x=>x.size==want&&!x.num&&!x.out.length)&&got.map(x=>x.look).sort().join()==['/ada.svg'+la,'/ben.svg'+lb].join(),what);
      if(!first)first=now;else check(now==first,`${at} life ${a} ${b}: moved: ${first} then ${now}`)}
    // and the ring, with the line about the damage that is there without it too
    for(const hit of[1,18,21]){
      await comes(board(17,12,hit,yourTurn));await sleep(900);
      for(const tight of[false,true]){
        // a half that scrolls holds its bar at the top or the bottom
        await run(`document.querySelector('#table').classList.toggle('tight',${tight})`);
        const got=await run(RING),what=`${at} ${hit} damage${tight?', tight':''}: ${JSON.stringify(got)}`;
        check(got.length==2&&got.filter(x=>x.turn).length==1&&got.every(x=>x.size==want&&x.num==hit+'/21'&&x.title==hit+' of 21 damage from Danitha Capashen, Paragon'&&!x.out.length),what);
        const ringed=await run(FACEBOXES);await run(plainly);const bare=await run(FACEBOXES);
        check(ringed==bare,`${at} ${hit} damage${tight?', tight':''}: the ring moves something: ${ringed} from ${bare}`);
        await comes(board(17,12,hit,yourTurn));await sleep(900)}}}};
// a narrow page keeps its footer and the open graph at the bottom: a face that is scrolled behind them is behind them,
// as the life beside it is, and takes no click from Back. This is the page of somebody who watches
const behind=async size=>{const{T,at,cdp,run,until,check}=await open(size);
  // the lower hand is long, so that the table has to be scrolled to its foot. Two turns, for the graph and for Back
  const turn=n=>Object.assign({},frame,{turn:n,at:n-6,players:frame.players.map((p,k)=>Object.assign({},p,{cz:[],cmd:[],cd:[{by:'Ben',n:'Danitha Capashen, Paragon',d:18}]},
    !k&&{hand:Array.from({length:30},(_,i)=>({i:400+i,n:'Mountain'}))}))});
  T.frames.splice(0,1,turn(6),turn(7));
  T.over={people:undefined,pilots:["Forge's AI","Forge's AI"]};
  await cdp('Page.navigate',{url:'about:blank'});await cdp('Page.navigate',{url:`http://127.0.0.1:${T.server.address().port}/`});
  await until(`document.querySelectorAll('.face>b:not([hidden])').length==2&&document.querySelector('#pos').value=='1'`);await sleep(900);
  // the table scrolls by itself here: this brings the part of your half to where the bar at the bottom lies over the table
  const BRING=`const bring=(e,bar)=>{const t=document.querySelector('#table');scrollTo(0,0);t.scrollTop=0;
    const b=bar.getBoundingClientRect(),c=t.getBoundingClientRect(),y=(Math.max(b.top,c.top)+Math.min(b.bottom,c.bottom))/2,a=e.getBoundingClientRect();
    t.scrollTop=a.top+a.height/2-y;
    // and the window, for what the table cannot scroll: the bar stays at its place
    const m=e.getBoundingClientRect();scrollBy(0,Math.max(0,m.top+m.height/2-y));return e.getBoundingClientRect()};`;
  const held=async bar=>{const got=await run(`(()=>{${BRING}const out=[];let seen=0;const bar=document.querySelector('${bar}');
    for(const sel of['.face>.av','.face>b','.life']){const a=bring(document.querySelector('.me '+sel),bar),x=a.left+a.width/2,y=a.top+a.height/2,c=bar.getBoundingClientRect();
      if(!c.height||y<c.top||y>c.bottom)continue;seen++;const top=document.elementFromPoint(x,y);if(!bar.contains(top))out.push(sel+' lies over it: '+top.outerHTML.slice(0,80))}
    return{seen,out}})()`);check(got.seen==3&&!got.out.length,`${at} behind ${bar}: ${JSON.stringify(got)}`)};
  await held('footer');
  // a click on Back, at a place where your face is behind it
  const spot=await run(`(()=>{${BRING}const back=document.querySelector('#prev'),a=bring(document.querySelector('.me .face'),back),b=back.getBoundingClientRect(),
    l=Math.max(a.left,b.left),r=Math.min(a.right,b.right),t=Math.max(a.top,b.top),d=Math.min(a.bottom,b.bottom,document.querySelector('#table').getBoundingClientRect().bottom);
    return r-l>3&&d-t>3?[(l+r)/2,(t+d)/2]:null})()`);
  check(spot,`${at}: the face does not come behind Back`);
  if(spot){for(const type of['mousePressed','mouseReleased'])await cdp('Input.dispatchMouseEvent',{type,x:spot[0],y:spot[1],button:'left',clickCount:1});
    await sleep(500);check(await run(`document.querySelector('#pos').value=='0'`),`${at}: a click on Back at the place of the face did not reach it`)}
  await run(`scrollTo(0,0);document.querySelector('#table').scrollTop=0;document.querySelector('#odds').click()`);await sleep(500);
  await held('#curve')};
"""
FACES_PAGE = script(
    FACES + 'try{await Promise.all([...[[1440,813],[390,844]].map(faced),...[[375,667],[700,600],[390,844],[800,600]].map(behind)])}'
)

# spec 093: ten lands, six of them nonbasic and all different, eight creatures and seven cards in hand on each side
MANY = r"""
const NONBASIC=[['Hallowed Fountain','WU'],['Gloomlake Verge','U','B'],['Restless Reef','UB'],['Mana Confluence','WUBRG'],['Maze of Ith',''],['Fountain of the Ancient Sunken Archipelago','C']];
const BASIC=['Island','Island','Swamp','Swamp'];
const landCards={},landKeys={};[...NONBASIC.map(x=>x[0]),'Island','Swamp'].forEach((n,i)=>{const basic=n=='Island'||n=='Swamp';
  landCards[n]={cost:'',type:basic?'Basic Land - '+n:'Land',text:basic?'':'{T}: Add {C}.\n{1}: Draw a card.'};landKeys[n]=(i+100).toString(16).padStart(32,'0')});
// the third, a card, and the ninth, a tile, are tapped
const landsOf=(from,own)=>[...NONBASIC.map(([n,m,mo],i)=>Object.assign(land(from+i,n,own),m&&{makes:m},mo&&{couldMake:mo},i==2&&{tapped:true})),
  ...BASIC.map((n,i)=>Object.assign(land(from+6+i,n,own),{makes:n=='Island'?'U':'B'},i==3&&{tapped:true}))];
const eight=(from,list,own)=>[...list,...list].slice(0,8).map((n,i)=>creature(from+i,n,own));
const crowd=withLands=>ask(['pass','next','turn'],{cards:Object.assign({},cards,landCards),
  you:Object.assign({},you,{battlefield:[...eight(10,mine,true),...withLands?landsOf(30,true):[]]}),
  them:Object.assign({},them,{battlefield:[...eight(50,theirs,false),...withLands?landsOf(70,false):[]]})});
// what lies on what, within a half and between the halves, by the boxes on the screen, which hold a lean too
const MANYNOW=`(()=>{const box=e=>e.getBoundingClientRect(),meet=(a,b)=>a.left<b.right-.5&&b.left<a.right-.5&&a.top<b.bottom-.5&&b.top<a.bottom-.5,out={covered:[],cut:[],outside:[]};
  const name=e=>(e.dataset.n||e.textContent)+' '+[box(e).left,box(e).top,box(e).right,box(e).bottom].map(Math.round);
  for(const f of document.querySelectorAll('.field')){const all=[...f.querySelectorAll('.c,.ld')],r=box(f);
    all.forEach((a,i)=>{for(const b of all.slice(i+1))if(meet(box(a),box(b)))out.covered.push(name(a)+' and '+name(b));
      const x=box(a);if(x.left<r.left-.5||x.right>r.right+.5||x.top+f.scrollTop<r.top-.5&&!f.closest('.side.them'))out.outside.push(name(a))})}
  // all that a tile says is on it. A leaning one is measured upright
  for(const e of document.querySelectorAll('.ld')){e.style.transform='none';const r=box(e);
    for(const x of e.querySelectorAll('b,.mn,.pip,.mn>span,.nm>i')){const y=box(x);if(x.offsetWidth&&(y.left<r.left-.5||y.right>r.right+.5||y.top<r.top-.5||y.bottom>r.bottom+.5))out.cut.push(name(e)+': '+x.tagName+' '+x.textContent)}
    if(!e.querySelector('bdi').offsetWidth)out.cut.push(name(e)+': no name');e.style.transform=''}
  const tiles=[...document.querySelectorAll('.me .field .ld')];
  return Object.assign(out,{tiles:tiles.length,theirs:document.querySelectorAll('.them .field .ld').length,pictured:document.querySelectorAll('.field .ld img').length,
    shown:[...document.querySelectorAll('.field .ld img')].filter(i=>i.offsetParent).length,small:[...document.querySelectorAll('.field')].map(f=>f.classList.contains('small')),
    sizes:[...new Set(tiles.map(e=>e.offsetWidth+'x'+e.offsetHeight))],faced:[...document.querySelectorAll('.me .field .c')].every(e=>!!e.querySelector('img')&&!!e.querySelector('img').offsetParent),
    carded:[...document.querySelectorAll('.field .ld img')].filter(i=>i.offsetParent).map(i=>i.parentNode.offsetWidth+'x'+i.parentNode.offsetHeight+' '+i.offsetWidth+'x'+i.offsetHeight),creature:(document.querySelector('.me .field .c')||{}).offsetWidth,
    lean:tiles.filter(e=>e.classList.contains('t')).map(e=>{const s=getComputedStyle(e),m=s.transform.match(/[-0-9.e]+/g);return[Math.round(Math.atan2(+m[1],+m[0])*180/Math.PI),e.querySelector('img')?getComputedStyle(e.querySelector('img')).opacity+getComputedStyle(e.querySelector('img')).filter:'none',getComputedStyle(e.querySelector('.nm')).opacity]}),
    wide:document.documentElement.scrollWidth-innerWidth})})()`;
// each card of the hand: its size, and whether it is what is at its own middle once it is in view
const HELD=`(()=>[...document.querySelectorAll('.me>.h>.c')].filter(c=>c.offsetParent).map(c=>{c.scrollIntoView({block:'nearest'});const r=c.getBoundingClientRect(),at=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
  return[c.offsetWidth,c.offsetHeight,c.contains(at)]}))()`;
const many=async size=>{const{T,at,run,comes,check}=await open(size),wide=size[0]>860;
  for(const pictures of[true,false]){
    T.over={pictures:pictures?Object.assign({},keys,landKeys):{}};
    const what=`${at}${pictures?' with':' without'} pictures`;
    // the same board with no land, for what the hand is
    await comes(crowd(false));await sleep(pictures?2500:600);const bare=await run(HELD);
    await comes(crowd(true));await sleep(pictures?2500:600);const now=await run(MANYNOW),hand=await run(HELD);
    const told=`${what}: ${JSON.stringify(now)}`;
    check(!now.covered.length&&!now.cut.length&&!now.outside.length&&now.wide<=0,told);
    // five and five alike are not: six nonbasic, and an Island and a Swamp, each once more for the tapped one
    check(now.tiles==9&&now.theirs==9,told);
    check(hand.length==7&&hand.every((c,i)=>c[2]&&c[0]>=bare[i][0]-1&&c[1]>=bare[i][1]),`${what}: the hand is ${JSON.stringify(hand)}, without lands ${JSON.stringify(bare)}`);
    check(now.lean.length==2&&now.lean.every(x=>x[0]==6&&x[2]=='0.6'),told);
    check(now.sizes.every(x=>x=='96x35'),told);
    // a handful of each: a land never costs your creatures their pictures, and a nonbasic one is a card where there is room
    await comes(ask(['pass','next','turn'],{cards:Object.assign({},cards,landCards),you:Object.assign({},you,{battlefield:[...eight(10,mine,true).slice(0,2),...landsOf(30,true).slice(0,3)]}),
      them:Object.assign({},them,{battlefield:landsOf(70,false).slice(0,4)})}));await sleep(pictures?2500:600);
    const few=await run(MANYNOW),said=`${what}, few: ${JSON.stringify(few)}`;
    // mine and theirs as cards at the full size. At the next mine are tiles beside pictured creatures, and theirs cards
    const high=pictures&&size[0]==1440&&size[1]==813,next=pictures&&size[0]==1280,cards4=high?7:next?4:0;
    check(!few.covered.length&&!few.cut.length&&!few.outside.length&&few.wide<=0,said);
    check(few.faced==(high||next)&&few.carded.length==cards4&&few.carded.every(x=>x=='174x81 40x56'),said)}};
"""
# a real mouse that rests on a tile of land while lands are tapped: it presses what it was pointed at, or nothing
UNDER = r"""
const under=async()=>{const{T,at,cdp,run,comes,check}=await open([1440,813]);
  const asked=tapped=>{const lands=[['Swamp',30],['Swamp',31],['Island',32]].map(([n,id])=>Object.assign(land(id,n,true),{makes:n[0]=='S'?'B':'U'},tapped.includes(id)&&{tapped:true}));
    return ask([],{cards:Object.assign({},cards,landCards),you:Object.assign({},you,{battlefield:lands}),
      question:{kind:'choose',title:'',min:1,max:1,choices:lands.map(c=>({id:'#'+c.id,kind:'card',label:'#'+c.id,card:c}))}})};
  const where=()=>run(`(()=>{const r=document.querySelector('.me .field .ld').getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
  const mouse=(type,[x,y])=>cdp('Input.dispatchMouseEvent',{type,x,y,button:type=='mouseMoved'?'none':'left',clickCount:type=='mouseMoved'?0:1});
  // pointed at the Swamps, then some are tapped, and the button is pressed where the mouse lies
  const press=async(tapped,move)=>{await comes(asked([]));await sleep(900);const spot=await where();await mouse('mouseMoved',spot);
    await comes(asked(tapped));await sleep(900);const before=T.posts.length;if(move)await mouse('mouseMoved',[spot[0]+12,spot[1]]);
    const now=move?[spot[0]+12,spot[1]]:spot;await mouse('mousePressed',now);await mouse('mouseReleased',now);await sleep(400);return T.posts.slice(before).join()};
  const one=await press([30],false),all=await press([30,31],false),moved=await press([30,31],true);
  // one of the two tapped: the tile is still the Swamps'. Both: the Island is there now, until the mouse has moved
  check(one=='#31'&&all==''&&moved=='#32',`${at} under the mouse: ${JSON.stringify([one,all,moved])}`)};
"""
# a half that is full makes tiles of its nonbasic lands before a creature loses its picture, and basic lands cost none
ROOM = r"""
const SHORT=['Mountain','Nova Hellkite','Stingcaster Mage','Hired Claw','Fanatical Firebrand','Fanatical Firebrand'];
const pics=Object.assign({},keys,landKeys),extra={Mountain:{cost:'',type:'Basic Land - Mountain',text:''}};
SHORT.forEach((n,i)=>{if(!pics[n])pics[n]=(i+200).toString(16).padStart(32,'0');if(!cards[n])extra[n]={cost:'{3}{R}{R}',type:'Creature',text:'Haste'}});
const HALF=`(()=>{const f=document.querySelector('.me .field'),shows=e=>{const i=e.querySelector('img');return!!i&&!!i.offsetParent},box=e=>e.getBoundingClientRect(),all=[...f.querySelectorAll('.c,.ld')];
  let covered=0;all.forEach((a,i)=>{for(const b of all.slice(i+1)){const x=box(a),y=box(b);if(x.left<y.right-.5&&y.left<x.right-.5&&x.top<y.bottom-.5&&y.top<x.bottom-.5)covered++}});
  return{pictured:[...f.querySelectorAll('.c')].filter(shows).length,cards:[...f.querySelectorAll('.ld')].filter(shows).length,covered,over:f.scrollHeight-f.clientHeight}})()`;
// drawn again and again, the halves and the strip stay as they are
const AGAIN=`[1,2,3,4].map(()=>{draw();return[Math.round(document.querySelector('#ask').getBoundingClientRect().top),...[...document.querySelectorAll('.field')].map(f=>f.className)].join()})`;
const room=async size=>{const{T,at,run,comes,check}=await open(size);T.over={pictures:pics};let first=true;
  const mountain=Object.assign(land(600,'Mountain',true),{makes:'R',tapped:true});
  // creatures, the lands, and how many of the lands are cards
  for(const[n,lands,cardsWanted]of[[1,[mountain],0],[5,[mountain,...landsOf(30,true).slice(6,10)],0],[4,landsOf(30,true).slice(0,2),0],
      [5,landsOf(30,true).slice(0,3),0],[2,landsOf(30,true).slice(0,3),3]]){
    await comes(ask(['pass','next','turn'],{cards:Object.assign({},cards,landCards,extra),hand:SHORT.map((x,i)=>({id:100+i,name:x})),
      you:Object.assign({},you,{battlefield:[...eight(10,mine,true).slice(0,n),...lands]}),them:Object.assign({},them,{battlefield:[]})}));
    await sleep(first?3000:1200);first=false;
    const got=await run(HALF),what=`${at} ${n} creatures, ${lands.length} lands: ${JSON.stringify(got)}`;
    check(got.pictured==n&&got.cards==cardsWanted&&!got.covered&&got.over<=0,what);
    const again=await run(AGAIN);check(new Set(again).size==1,`${what}: takes turns: ${again.join(' / ')}`)}};
// the chosen name of a land (spec 095) is on it, as a card and as a tile, and whole in its window
const named=async size=>{const{T,at,cdp,run,comes,check}=await open(size);T.over={pictures:Object.assign({'Petrified Hamlet':'7'.repeat(32)},pics)};let first=true;
  // a name, of which at least the first letters show, and a color, which is whole: two tapped ones would look the same without
  const picks=[['name','Watery Grave',false],['name','Progenitus',true],['color','red',true],['color','blue',true]],
    hamlets=picks.map(([kind,x,tapped],i)=>Object.assign(land(640+i,'Petrified Hamlet',true),{makes:'C'},kind=='name'?{chosenName:x}:{chosenColors:x=='red'?'R':'U'},tapped&&{tapped}));
  for(const others of[[],[...eight(10,mine,true),...landsOf(30,true)]]){
    await comes(ask(['pass','next','turn'],{cards:Object.assign({},cards,landCards,{'Petrified Hamlet':{cost:'',type:'Land',text:'{T}: Add {C}.'}}),
      you:Object.assign({},you,{battlefield:[...others,...hamlets]}),them:Object.assign({},them,{battlefield:[]})}));
    await sleep(first?3000:1200);first=false;
    const got=await run(`[...document.querySelectorAll('.me .field .ld')].filter(e=>e.dataset.n=='Petrified Hamlet').map(e=>{e.scrollIntoView({block:'nearest'});
      e.style.transform='none';const r=e.getBoundingClientRect(),n=e.querySelector('.named'),b=n.getBoundingClientRect(),w=document.createRange();
      // what shows of the choice itself, and not of the words before it
      w.selectNodeContents(n);const t=n.textContent,at=t.indexOf(': ')+2,node=[...n.querySelectorAll('*'),n].flatMap(x=>[...x.childNodes]).filter(x=>x.nodeType==3).pop();
      w.setStart(node,node.textContent.length-(t.length-at));w.setEnd(node,node.textContent.length);const c=w.getBoundingClientRect(),pre=n.querySelector('i');e.style.transform='';
      return{text:t,shows:Math.round(Math.min(c.right,b.right)-c.left),whole:c.right<=b.right+.5,words:!pre||pre.offsetWidth>0,inside:b.left>=r.left&&b.right<=r.right+.5&&b.top>=r.top&&b.bottom<=r.bottom+.5,high:e.offsetHeight}})`);
    const what=`${at} ${others.length?'a full half':'two lands'}, named: ${JSON.stringify(got)}`;
    check(got.length==4&&got.every(x=>{const[kind,,tapped]=picks.find(p=>x.text.endsWith(p[1]));
      return x.inside&&(x.high==35||x.high==81)&&x.words==!(tapped&&x.high==35)&&(kind=='color'?x.whole:x.shows>=30)}),what);
    for(const[i,x]of got.entries()){const[sx,sy]=await run(`(()=>{const e=[...document.querySelectorAll('.me .field .ld')].filter(e=>e.dataset.n=='Petrified Hamlet')[${i}];e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
      await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:sx,y:sy});await sleep(700);
      const tip=await run(`(()=>{const t=document.querySelector('#tip'),r=t.getBoundingClientRect();return[t.textContent,r.width>0&&r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight]})()`);
      check(tip[0].includes(`Chosen ${x.text.startsWith('named')?'name':'color'}: ${x.text.slice(x.text.indexOf(': ')+2)}.`)&&tip[1],`${what}: the window is ${JSON.stringify(tip)}`);
      await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:2,y:2});await sleep(300)}}};
// a tapped land takes no more height than it must: beside 4 creatures a Cavern with its type costs no picture. A tapped card on a
// line of its own covers no creature
const leaning=async size=>{const{T,at,run,comes,check}=await open(size);T.over={pictures:pics};let first=true;
  const low=size[1]==800,cavern=Object.assign(land(700,'Cavern of Souls',true),{makes:'WUBRGC',chosenType:'Shapeshifter'}),more={'Cavern of Souls':{cost:'',type:'Land',text:'{T}: Add {C}.'}};
  for(const tapped of[false,true]){
    const lands=low?[Object.assign({},cavern,tapped&&{tapped}),...landsOf(30,true).filter((c,i)=>[1,6,8].includes(i))]
      :[Object.assign({},landsOf(30,true)[1],tapped&&{tapped}),landsOf(30,true)[6]];
    if(low&&tapped)lands[2]=Object.assign({},lands[2],{tapped});
    await comes(ask(['pass','next','turn'],{cards:Object.assign({},cards,landCards,more),
      you:Object.assign({},you,{battlefield:[...eight(10,mine,true).slice(0,low?4:2),...lands]}),them:Object.assign({},them,{battlefield:[]})}));
    await sleep(first?3000:1200);first=false;
    const got=await run(HALF),what=`${at}${tapped?' tapped':''}: ${JSON.stringify(got)}`;
    check(got.pictured==(low?4:2)&&!got.covered&&got.over<=0&&(low||got.cards==1),what)}};
// how deep two lands lie in each other as they are drawn: turned ones by their corners, and not by the upright boxes around them
const TURNED=`(()=>{const corners=e=>{const r=e.getBoundingClientRect(),a=e.matches('.ld.t')?Math.PI/30:0,w=e.offsetWidth/2,h=e.offsetHeight/2;
    return[[-w,-h],[w,-h],[w,h],[-w,h]].map(([x,y])=>[r.left+r.width/2+x*Math.cos(a)-y*Math.sin(a),r.top+r.height/2+x*Math.sin(a)+y*Math.cos(a)])};
  const deep=(P,Q)=>Math.min(...[P,Q].flatMap(R=>[0,1].map(i=>{const[x,y]=R[i],[u,v]=R[i+1],l=Math.hypot(u-x,v-y),on=S=>S.map(([p,q])=>(p*(v-y)-q*(u-x))/l),a=on(P),b=on(Q);
    return Math.min(Math.max(...a),Math.max(...b))-Math.max(Math.min(...a),Math.min(...b))})));
  const all=[...document.querySelector('.me .field').querySelectorAll('.c,.ld')],out=[];
  all.forEach((a,i)=>{for(const b of all.slice(i+1)){const d=deep(corners(a),corners(b));if(d>.5)out.push([a.dataset.n,b.dataset.n,d])}});return out})()`;
// and so is a chosen type, which tells two Caverns apart. A leaning land covers nothing, with its corners
const typed=async size=>{const{T,at,cdp,run,comes,check}=await open(size);T.over={pictures:pics};let first=true;
  // one with a name too, which no card of the game has: both are whole in the window
  const lands=[['Cavern of Souls',{chosenType:'Goblin'}],['Cavern of Souls',{chosenType:'Human',tapped:true}],['Multiversal Passage',{chosenType:'Mountain',tapped:true}],
    ['Petrified Hamlet',{chosenType:'Elemental',chosenName:'Watery Grave'}]].map(([n,more],i)=>Object.assign(land(660+i,n,true),{makes:i<2?'WUBRGC':'R'},more));
  const more=Object.fromEntries(lands.map(c=>[c.name,{cost:'',type:'Land',text:'{T}: Add {C}.'}]));
  const LANDS=`[...document.querySelectorAll('.me .field .ld')].filter(e=>e.querySelector('.named'))`;
  for(const others of[[],[...eight(10,mine,true),...landsOf(30,true)]]){
    await comes(ask(['pass','next','turn'],{cards:Object.assign({},cards,landCards,more),you:Object.assign({},you,{battlefield:[...others,...lands]}),them:Object.assign({},them,{battlefield:[]})}));
    await sleep(first?3000:1200);first=false;
    const got=await run(`${LANDS}.map(e=>{const n=e.querySelector('.named');return{text:n.textContent,whole:n.clientWidth>0&&n.scrollWidth<=n.clientWidth,one:e.querySelectorAll('.named').length==1}})`);
    const covered=await run(TURNED);
    const what=`${at} ${others.length?'a full half':'four lands'}, typed: ${JSON.stringify([got,covered])}`;
    check(got.length==4&&got.filter(x=>x.one).every(x=>x.whole)&&got.map(x=>x.text).filter(x=>/Goblin|Human|Mountain/.test(x)).length==3&&!covered.length,what);
    for(const[i,x]of got.entries()){const[sx,sy]=await run(`(()=>{const e=${LANDS}[${i}];e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
      await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:sx,y:sy});await sleep(700);
      const tip=await run(`(()=>{const t=document.querySelector('#tip'),r=t.getBoundingClientRect();return[t.textContent,r.width>0&&r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight]})()`);
      const says=/(Goblin|Human|Mountain)/.exec(x.text);
      check((says?tip[0].includes(`Chosen type: ${says[1]}.`):tip[0].includes('Chosen type: Elemental.')&&tip[0].includes('Chosen name: Watery Grave.'))&&tip[1],`${what}: the window is ${JSON.stringify(tip)}`);
      await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:2,y:2});await sleep(300)}}};
"""
MANY_PAGE = script(
    MANY
    + ROOM
    + UNDER
    + 'try{await Promise.all([...[[1440,813],[1280,720],[900,700],[390,844],[1440,600]].map(many),under(),...[[1440,813],[1280,720],[900,700],[390,844],[1440,600]].map(named),...[[1440,813],[390,844]].map(typed)])}'
)
ROOM_PAGE = script(MANY + ROOM + 'try{await Promise.all([...[[1440,813],[1440,821]].map(room),...[[1440,800],[1440,1000]].map(leaning)])}')

CURVE_PAGE = MEASURE.split('try{await Promise.all(')[0] + CURVE
# Spec 105: the open graph stands above the footer, which a narrower window makes higher. In a game that is watched
# the graph stays in sight there, so it is that game
CHANCE_PAGE = CURVE_PAGE.split('try{await Promise.all([...[[1440')[0] + r"""
const covers=async()=>{
  const over=[7,8,9,10].map((n,i)=>Object.assign({},frame,{turn:n,active:i%2?'Ben':'Ada',at:i,log:[`Turn: Turn ${n} (${i%2?'Ben':'Ada'})`]}));
  const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://x'),answer=(type,body)=>{res.writeHead(200,{'Content-Type':type});res.end(body)},json=x=>answer('application/json',JSON.stringify(x));
    if(u.pathname=='/')return answer('text/html; charset=utf-8',page);
    if(u.pathname=='/games')return json([]);
    if(u.pathname=='/options')return json({launch:false,running:false,decks:[],models:[]});
    if(u.pathname!='/game'){res.writeHead(404);return res.end()}
    json({id:'g1',live:false,frames:over.slice(+u.searchParams.get('from')),feed:[],cards,result:'Ada wins on turn 10',record:'',over:'',pilots:['google/x',"Forge's AI"],decks:['Mono-Red','Auras']})});
  servers.push(server);await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const{targetId}=await send('Target.createTarget',{url:'about:blank',newWindow:true}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
  const run=async code=>(await send('Runtime.evaluate',{expression:code,returnByValue:true},sessionId)).result.value;
  const size=async(w,h)=>{await send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:false},sessionId);await sleep(500)};
  await size(1440,813);await send('Page.navigate',{url:`http://127.0.0.1:${server.address().port}/`},sessionId);
  for(let i=0;i<100&&!await run(`!!document.querySelector('#odds:not([hidden])')`);i++)await sleep(100);
  await run(`document.querySelector('#odds').click()`);await sleep(500);
  for(const[w,h]of[[390,844],[1440,813]]){
    await size(w,h);
    // no button and no slider has any of the graph on it, wherever the page is scrolled to
    for(const where of[0,200,1e6]){
      const got=await run(`scrollTo(0,${where}),(()=>{const c=document.querySelector('#curve'),o=c.getBoundingClientRect();return{high:c.offsetHeight,
        covered:[...document.querySelectorAll('footer button,footer input')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.top<o.bottom-.5&&r.bottom>o.top+.5&&r.top<innerHeight}).map(e=>e.id||e.textContent)}})()`);
      if(!got.high||got.covered.length)wrong.push(`${w}x${h} at ${where}: ${JSON.stringify(got)}`)}}};
try{await covers()}
""" + 'finally{' + CURVE.split('\nfinally{')[1]


# spec 095: large cards to choose from, and the two piles of surveil, worked with a mouse
CHOOSE = r"""
const LIB=Array.from({length:12},(_,i)=>({id:200+i,name:['Opt','Manifold Mouse','Kumano Faces Kakkazan'][i%3]+(i>2?' '+i:''),zone:'Library',mine:true}));
LIB.forEach((c,i)=>{cards[c.name]={cost:'{3}{U}{U}',type:'Legendary Enchantment Creature - Human Shaman',text:'When this creature enters, draw two cards, then discard two cards. When you discard a nonland card this way, it deals damage to target creature.\nFlash'};
  if(i%2)keys[c.name]=(100+i).toString(16).padStart(32,'0')});
const picking=(n,title,min,max)=>{const some=LIB.slice(0,n);return ask([],{cards,question:{kind:'choose',title,min,max,choices:some.map((card,i)=>({id:'#'+i,kind:'card',label:card.name,card}))}})};
const choose=async size=>{const{T,at,cdp,run,until,comes,check}=await open(size);
  const mouse=async(type,x,y)=>cdp('Input.dispatchMouseEvent',{type,x,y,button:type=='mouseMoved'?'none':'left',clickCount:1});
  // where the mouse has to go for the nth of these, after the window is scrolled to it, or null if something else is there
  const spot=(sel,k)=>run(`(()=>{const e=document.querySelectorAll('${sel}')[${k}];if(!e||!e.getClientRects().length)return null;e.scrollIntoView({block:'nearest'});
    const r=e.getBoundingClientRect(),w=document.querySelector('#ch').getBoundingClientRect(),bar=document.querySelector('#paying').getBoundingClientRect();
    // a card that is higher than the room below the bar is clicked in the part that shows
    const card=e.closest('#ch')&&!e.closest('#paying'),x=r.left+r.width/2,y=(Math.max(r.top,card?bar.bottom:0)+Math.min(r.bottom,innerHeight,card?w.bottom:innerHeight))/2,hit=document.elementFromPoint(x,y);
    return hit&&e.contains(hit)?[x,y]:null})()`);
  const click=async(sel,k=0)=>{const to=await spot(sel,k);check(to,`${at}: no way to ${sel} ${k}`);if(!to)return;
    await mouse('mouseMoved',to[0],to[1]);await mouse('mousePressed',to[0],to[1]);await mouse('mouseReleased',to[0],to[1]);await sleep(150)};
  const FIT=`(()=>{const ch=document.querySelector('#ch'),w=ch.getBoundingClientRect(),out=[];
    if(!ch.classList.contains('large')||ch.hidden)out.push('no window');
    if(w.left<-.5||w.right>innerWidth+.5||w.top<-.5||w.bottom>innerHeight+.5)out.push('window outside: '+[w.left,w.top,w.right,w.bottom]);
    if(ch.scrollWidth>ch.clientWidth+1||document.documentElement.scrollWidth>innerWidth+1)out.push('too wide');
    for(const b of ch.querySelectorAll('.big')){const r=b.getBoundingClientRect(),f=b.querySelector('.cf').getBoundingClientRect();
      if(r.left<w.left-.5||r.right>w.right+.5||f.left<r.left-.5||f.right>r.right+.5)out.push('cut: '+b.textContent.slice(0,30));
      // from 5 cards on, the piles of a narrow window have small ones
      const small=innerWidth<=860&&ch.querySelector('.piles')&&ch.querySelectorAll('.big').length>4;
      if(Math.round(f.width)!=(small?92:innerWidth<900?120:150))out.push('card '+f.width+' wide');
      // a picture is the whole card, with no frame around it
      const img=b.querySelector('.cf>img'),i=img&&img.getBoundingClientRect();if(img&&(Math.abs(i.width-f.width)>.5||Math.abs(i.height-f.height)>.5))out.push('picture '+i.width+' wide in '+f.width)}
    if(!ch.querySelector('.what').textContent)out.push('no question');
    // a player's face (spec 100) is a layer of its own, and goes below the window
    for(const e of document.querySelectorAll('.side .face')){const r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
      if(x>w.left&&x<w.right&&y>w.top&&y<w.bottom&&e.contains(document.elementFromPoint(x,y)))out.push('a face over the window')}
    for(const b of ch.querySelectorAll('#paying button')){const r=b.getBoundingClientRect();if(b.scrollWidth>b.clientWidth+1||r.bottom>w.bottom+.5||r.right>w.right+.5)out.push('button '+b.textContent)}
    return out})()`;
  await comes(asks.main);const high=`document.querySelector('#ask').offsetHeight`,before=await run(high);
  // in the normal window a surveil of 2, 3 or 5 and a look at 7 are seen whole: headings, cards and button, with no scroll
  const WHOLE=`(()=>{const ch=document.querySelector('#ch'),all=[...ch.querySelectorAll('.big')];all.at(-1).focus();const w=ch.getBoundingClientRect();
    return{scrolled:ch.scrollTop,high:[ch.scrollHeight,ch.clientHeight],cut:[...ch.querySelectorAll('h3,.pile2 p:not([hidden]),.big,.cf,#paying button')].filter(e=>{const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.left+r.width/2,r.top+2);
      return r.top<w.top||r.bottom>w.bottom+.5||!h||!e.contains(h)}).map(e=>e.textContent.slice(0,30))}})()`;
  const GRAVE='Put into GRAVEYARD (rest stays on top)';
  if(size[0]==1440)for(const[n,title]of[[2,GRAVE],[3,GRAVE],[5,GRAVE],[7,'Which card?']]){
    await comes(picking(n,title,0,title==GRAVE?n:1));await sleep(500);const got=await run(WHOLE);
    check(!got.scrolled&&!got.cut.length&&got.high[0]<=got.high[1]+1,`${at} ${n} whole: ${JSON.stringify(got)}`)}
  // the strip lies under the window: a refused answer and the coach's line are on top on the window too
  await comes(picking(12,GRAVE,0,12));
  T.coach={state:'ready',model:'m',measured:'',decision:T.decision,picks:['#0'],why:'',problem:''};T.refuse='That is not an answer to this question.';await sleep(900);
  await click('#paying button');await sleep(900);
  const ONTOP=sel=>`(()=>{const e=document.querySelector('#ch ${sel}');if(!e||!e.textContent)return'';const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.left+Math.min(20,r.width/2),r.top+r.height/2);
    return!!h&&e.contains(h)?e.textContent:'covered'})()`;
  const said=[await run(ONTOP('.told')),await run(ONTOP('.coached'))];
  check(said[0]==T.refusal()&&/^Coach /.test(said[1]),`${at} on the window: ${JSON.stringify(said)}`);
  T.refuse='';T.coach=null;await comes(picking(2,GRAVE,0,2));await sleep(500);
  check(await run(ONTOP('.told'))=='',`${at}: the message stays`);
  // without the server the window stays on top, not pale, with what is wrong on it, and so does the one for a card name
  const ONTOP_ALL=`(()=>{const ch=document.querySelector('#ch'),under=[];let pale=1;for(let e=ch;e;e=e.parentElement)pale*=+getComputedStyle(e).opacity;
    ch.scrollIntoView({block:'nearest'});const r=ch.getBoundingClientRect();
    for(let i=1;i<10;i++)for(let k=1;k<10;k++){const h=document.elementFromPoint(r.left+r.width*i/10,r.top+r.height*k/10);if(h&&!ch.contains(h)&&h.id!='fold')under.push(h.id||h.className||h.tagName)}
    const t=ch.querySelector('.told');if(t){t.scrollIntoView({block:'nearest'});const b=t.getBoundingClientRect(),h=document.elementFromPoint(b.left+10,b.top+b.height/2);if(!t.textContent.includes('Lost the connection')||!t.contains(h))under.push('message')}
    return{shown:!ch.hidden&&r.height>20,high:r.height,pale,under:[...new Set(under)],off:document.querySelector('#ask').classList.contains('off')}})()`;
  for(const[what,question]of[['cards',picking(12,GRAVE,0,12)],['name',ask([],{cards,question:{kind:'name',title:'Name a card for Pithing Needle',min:1,max:1,choices:[]}})]]){
    await comes(question);await sleep(500);T.down=true;await sleep(1800);
    const got=await run(ONTOP_ALL);check(got.off&&got.shown&&got.pale==1&&!got.under.length,`${at} lost with the ${what} window: ${JSON.stringify(got)}`);
    T.down=false;await sleep(1500)}
  // what has to be scrolled keeps the buttons and the headings of the piles in sight
  await comes(picking(12,GRAVE,0,12));await sleep(500);
  const held=await run(`(()=>{const ch=document.querySelector('#ch'),first=ch.querySelector('.pile2'),all=first.querySelectorAll('.big');ch.scrollTop=0;all[all.length-1].scrollIntoView({block:'end'});
    const w=ch.getBoundingClientRect(),seen=e=>{const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return r.top>=w.top&&r.bottom<=w.bottom+.5&&!!h&&e.contains(h)};
    return{scrolled:ch.scrollTop,head:seen(first.querySelector('h3')),button:seen(ch.querySelector('#paying button:not(.hide)'))}})()`);
  check(held.head&&held.button,`${at} scrolled: ${JSON.stringify(held)}`);
  // the window for a card is on top, beside the mouse, and the click still goes to the card
  await comes(picking(5,GRAVE,0,5));await sleep(500);
  const to=await spot('#ch .big',0);await mouse('mouseMoved',to[0]-3,to[1]);await mouse('mouseMoved',to[0],to[1]);await sleep(400);
  const tip=await run(`(()=>{const t=document.querySelector('#tip'),r=t.getBoundingClientRect(),x=${to[0]},y=${to[1]};const under=!!document.elementFromPoint(x,y).closest('.big');
    t.style.pointerEvents='auto';const top=[[r.left+5,r.top+5],[r.right-5,r.bottom-5],[r.left+r.width/2,r.top+r.height/2]].every(([a,b])=>t.contains(document.elementFromPoint(a,b)));t.style.pointerEvents='';
    return{shown:r.width>100,top,under,covers:x>=r.left&&x<=r.right&&y>=r.top&&y<=r.bottom}})()`);
  check(tip.shown&&tip.top&&tip.under&&!tip.covers,`${at} the window for a card: ${JSON.stringify(tip)}`);
  await mouse('mousePressed',to[0],to[1]);await mouse('mouseReleased',to[0],to[1]);await sleep(200);
  check(await run(`document.querySelectorAll('.big[aria-pressed=true]').length==1`),`${at}: the click under the window for a card`);
  for(const[n,title,min,max]of[[2,'Which card?',1,1],[5,'Take up to two',0,2],[12,'Which card?',1,1],[2,'Put into GRAVEYARD (rest stays on top)',0,2],
      [5,'Put into BOTTOM (rest stays on top)',0,5],[12,'Put into GRAVEYARD (rest stays on top)',0,12]]){
    const piles=/^Put/.test(title),what=`${at} ${n} ${piles?'in piles':'cards'}`;
    await comes(picking(n,title,min,max));await sleep(500);
    if(n>1)await until(`!!document.querySelector('#ch .cf.p>img')`);
    const got=await run(FIT);check(!got.length,`${what}: ${got}`);
    check(await run(high)==before,`${what}: the bar is ${await run(high)} high, not ${before}`);
    // every card can be reached, and the board can be looked at first
    for(let i=0;i<n;i++)check(await spot('#ch .big',i),`${what}: card ${i} out of reach`);
    await click('#fold');check(await run(`document.querySelector('#ch').hidden&&(()=>{const r=document.querySelector('.me .field .c').getBoundingClientRect();return!!document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)?.closest('.field')})()`),`${what}: the board is covered when folded`);
    await click('#fold');
    const sent=T.posts.length;
    await click('#ch .big',0);if(!piles&&max>1)await click('#ch .big',1);if(piles)await click('.pile2:last-child .slot');
    check(await run(`document.querySelectorAll('#ch .big').length`)==n&&T.posts.length==sent,`${what}: a click on a card sent`);
    await click('#paying button');
    const want=piles?'#0':max>1?'#0;#1':'#0';
    check(T.posts.at(-1)==want&&T.posts.length==sent+1,`${what}: sent ${T.posts.slice(sent)}, not ${want}`)}
};
"""
CHOOSE_PAGE = script(
    CHOOSE + 'try{await Promise.all([[1440,813],[1280,720],[900,700],[390,844]].map(choose))}'
)

# spec 115: the empty place of the two piles, and a card dragged by a real mouse
PLACE = r"""
const GRAVE='Put into GRAVEYARD (rest stays on top)';
// the sizes of the cards, of the places that show, and where the two piles are in the large window
const PILES=`(()=>{const ch=document.querySelector('#ch'),w=ch.getBoundingClientRect(),box=e=>e.getBoundingClientRect();
  return{win:ch.classList.contains('large')&&!ch.hidden,wide:ch.scrollWidth<=ch.clientWidth+1,scrolls:ch.scrollHeight>ch.clientHeight+1,high:w.height,
  cards:[...ch.querySelectorAll('.big')].map(b=>[b.dataset.n,box(b).width,box(b).height]),
  piles:[...ch.querySelectorAll('.pile2')].map(p=>{const r=box(p),s=p.querySelector('.slot'),q=box(s),all=[...p.querySelectorAll('.big')],last=all.length&&box(all.at(-1));
    return{n:all.length,inside:r.left>=w.left-.5&&r.right<=w.right+.5,seen:r.top>=w.top-.5&&r.bottom<=w.bottom+.5,
      slot:s.hidden?null:[q.width,q.height],beside:!s.hidden&&!!last&&Math.abs(q.top-last.top)<1&&q.left>=last.right,
      // how much of the last row of cards is free
      free:last?p.querySelector('.cards').clientWidth-all.filter(b=>Math.abs(box(b).top-last.top)<1).reduce((a,b)=>a+box(b).width+6,-6):0}})}})()`;
// what can be seen and tapped where the window stands now: the headings, and of each place its words and all of it
const NOW=`(()=>{const ch=document.querySelector('#ch'),w=ch.getBoundingClientRect(),top=document.querySelector('#paying').getBoundingClientRect().bottom,low=Math.min(w.bottom,innerHeight);
  const at=(e,x,y)=>{const h=document.elementFromPoint(x,y);return!!h&&e.contains(h)},whole=(e,r)=>r.height>0&&r.top>=top-.5&&r.bottom<=low+.5&&at(e,r.left+8,r.top+8)&&at(e,r.right-8,r.bottom-8);
  return{scrolled:ch.scrollTop,scrolls:ch.scrollHeight>ch.clientHeight+1,focus:document.activeElement.dataset.n,
  heads:[...ch.querySelectorAll('.pile2 h3')].map(h=>whole(h,h.getBoundingClientRect())),
  places:[...ch.querySelectorAll('.slot')].map(s=>{const r=document.createRange();r.selectNodeContents(s.firstChild);const b=r.getBoundingClientRect();
    return{words:whole(s,b)&&at(s,b.left+b.width/2,b.top+b.height/2),whole:whole(s,s.getBoundingClientRect())}})}})()`;
// of the place of the kth pile, or of its heading row without one: how much can be seen below the buttons and the heading
// that lies over it, whether its words can, and what lies between the window's lower edge and what had to be seen
const SIGHT=k=>`(()=>{const ch=document.querySelector('#ch'),p=ch.querySelectorAll('.pile2')[${k}],s=p.querySelector('.slot'),head=p.querySelector('.head'),box=s.hidden?head:s,text=s.hidden?p.querySelector('.at'):s.querySelector('i');
  const shown=text.hidden;if(shown){text.hidden=false;text.textContent='Put it here'}
  const a=box.getBoundingClientRect(),w=text.getBoundingClientRect(),bar=document.querySelector('#paying').getBoundingClientRect().bottom,top=s.hidden?bar:Math.max(bar,head.getBoundingClientRect().bottom),
  low=Math.min(ch.getBoundingClientRect().bottom,innerHeight)-1,need=Math.min(44,a.height),h=document.elementFromPoint(w.left+w.width/2,w.top+w.height/2);
  const out={seen:Math.max(0,Math.min(a.bottom,low)-Math.max(a.top,top)),need,words:w.height>0&&w.top>=top-.5&&w.bottom<=low+.5&&!!h&&(s.hidden?text:box).contains(h),
    slack:a.top<top?Math.min(a.bottom-need,w.top)-top:low-Math.max(a.top+need,w.bottom),hidden:s.hidden};
  if(shown)text.hidden=true;return out})()`;
const place=async size=>{const{T,at,cdp,run,comes,check}=await open(size);
  const mouse=async(type,[x,y],down)=>cdp('Input.dispatchMouseEvent',{type,x,y,button:type=='mouseMoved'&&!down?'none':'left',buttons:down?1:0,clickCount:type=='mouseMoved'?0:1});
  // the middle of the part of it that shows
  const spot=sel=>run(`(()=>{const e=document.querySelector('${sel}');e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect(),w=document.querySelector('#ch').getBoundingClientRect(),
    bar=document.querySelector('#paying').getBoundingClientRect();return[r.left+r.width/2,(Math.max(r.top,bar.bottom)+Math.min(r.bottom,w.bottom,innerHeight))/2]})()`);
  const click=async sel=>{const to=await spot(sel);await mouse('mouseMoved',to);await mouse('mousePressed',to,1);await mouse('mouseReleased',to);await sleep(200)};
  const card=i=>`#ch .big[data-n="${LIB[i].name}"]`,other=k=>`#ch .pile2:nth-child(${k}) .slot`;
  for(const n of[1,2,3,5]){await comes(picking(n,GRAVE,0,n));await sleep(700);let sizes;
    const look=async what=>{const got=await run(PILES),at_=`${at} ${n} ${what}: ${JSON.stringify(got)}`,now=JSON.stringify(got.cards.sort());
      check(got.win&&got.wide&&got.piles.length==2&&got.piles.every(p=>p.inside),at_);
      // a window that is high enough shows both whole
      if(size[0]>860)check(!got.scrolls&&got.piles.every(p=>p.seen),`whole: ${at_}`);
      check(!sizes||now==sizes,`a card changed its size: ${sizes} then ${now}`);sizes=now;
      const[,cw,ch]=got.cards[0];
      for(const p of got.piles){check(p.n||p.slot,`no place in an empty pile: ${at_}`);
        if(p.slot)check(Math.abs(p.slot[0]-cw)<1&&Math.abs(p.slot[1]-ch)<1,`the place is not as large as a card: ${at_}`);
        if(p.slot&&p.n)check(p.beside,`the place is not beside the cards: ${at_}`);
        // it is left out only where it has no room
        if(!p.slot&&p.n)check(p.free<cw+6,`room for the place: ${at_}`)}
      check(await run(`new Set([...document.querySelectorAll('#ch .big')].map(b=>getComputedStyle(b).fontWeight)).size`)==1,`other letters on a card: ${at_}`)};
    await look('at first');
    // on a phone, before anything is scrolled: both headings, and the other pile's place at its words. With 3 cards the
    // rest of that place may be further down. With 1, 2 and 5 nothing is
    if(size[0]<861&&size[1]>800){const got=await run(NOW);
      check(!got.scrolled&&got.heads.every(x=>x)&&got.places[1].words,`${at} ${n} at once: ${JSON.stringify(got)}`);
      if(n!=3)check(got.places[1].whole&&!got.scrolls,`${at} ${n} the place at once: ${JSON.stringify(got)}`);
      if(n==5)check(got.places[0].whole,`${at} ${n} both places at once: ${JSON.stringify(got)}`)}
    await click(card(0));await look('picked up');
    await click(other(2));await look('one moved');
    for(let i=1;i<n;i++){await click(card(i));await click(other(2));
      // a full row has no place: its free area takes the card
      if(!await run(`!!document.querySelector('[aria-label=Graveyard] [data-n="${LIB[i].name}"]')`))await click('#ch .pile2:nth-child(2) h3');await look(`${i+1} moved`)}
    check(await run(`document.querySelectorAll('[aria-label=Graveyard] .big').length`)==n,`${at} ${n}: not all moved`)}
  // what does not fit comes into sight when a card is picked up, and the focus stays on the card
  for(const n of[3,5,7]){await comes(picking(n,GRAVE,0,n));await sleep(700);
    // the gold edge lies inside the card's button, where no heading cuts it, also where the coach suggests the card
    T.coach={state:'ready',model:'m',measured:'',decision:T.decision,picks:['#0'],why:'',problem:''};await sleep(900);
    await click(card(0));await sleep(700);const got=await run(NOW);
    check(got.focus==LIB[0].name,`${at} ${n} picked up: ${JSON.stringify(got)}`);
    const edge=await run(`(()=>{const s=getComputedStyle(document.querySelector('${card(0)}'));return[document.querySelector('#ch .advised')!==null,s.outlineColor,s.outlineOffset,s.outlineWidth]})()`);
    check(edge+''=='true,rgb(226, 180, 92),-3px,3px',`${at} the edge of a suggested card: ${edge}`);T.coach=null}
  // a pick scrolls only when less than 44 px of the place, or of the heading row without one, or its words can be seen,
  // and then by as little as will do
  const element=sel=>run(`document.querySelector('${sel}').click()`),scrolled=v=>run(`(()=>{const c=document.querySelector('#ch');${v===undefined?'':`c.scrollTop=${v};`}return c.scrollTop})()`);
  const judged=async(what,sel,k,old)=>{await element(sel);await sleep(200);const now=await scrolled(),after=await run(SIGHT(k));
    await scrolled(old);const before=await run(SIGHT(k));await scrolled(now);
    const ok=x=>x.seen>=x.need-.5&&x.words,said=`${at} ${what}: from ${old} to ${now}, before ${JSON.stringify(before)}, after ${JSON.stringify(after)}`;
    check(ok(after),`not in sight: ${said}`);
    if(ok(before))check(now==old,`scrolled for nothing: ${said}`);else check(Math.abs(after.slack)<=2,`scrolled too far: ${said}`)};
  for(const n of[1,2,3,4,5,6,7,12]){await comes(picking(n,GRAVE,0,n));await sleep(700);await judged(`${n} all on top`,card(0),1,await scrolled())}
  // from the lower pile, with the end of the window in sight: the heading of its pile lies over the place above
  await comes(picking(12,GRAVE,0,12));await sleep(700);
  for(let i=2;i<12;i++){await element(card(i));await element(other(2));
    if(!await run(`!!document.querySelector('[aria-label=Graveyard] [data-n="${LIB[i].name}"]')`))await element('#ch .pile2:nth-child(2) h3')}
  await judged('from below',card(5),0,await scrolled(9999));
  // without a place, far down: the heading row of that pile is what comes into sight
  await comes(picking(12,GRAVE,0,12));await sleep(700);
  for(const i of[3,4,5]){await element(card(i));await element(other(2));
    // a full row has no place: its heading takes the card
    if(!await run(`!!document.querySelector('[aria-label=Graveyard] [data-n="${LIB[i].name}"]')`))await element('#ch .pile2:nth-child(2) h3')}
  await judged('12, three below',card(0),1,await scrolled(0));
  // a pile without a place says in its heading row where the card can go, is lit, and nothing moves for it
  const GEOM=`(()=>{const ch=document.querySelector('#ch');return JSON.stringify([...ch.querySelectorAll('.pile2,.head,.big,.slot')].map(e=>{const r=e.getBoundingClientRect();return[r.left,r.top+ch.scrollTop,r.width,r.height]}))})()`;
  const NOTE=k=>`(()=>{const p=document.querySelectorAll('#ch .pile2')[${k}],n=p.querySelector('.at'),head=p.querySelector('.head');n.scrollIntoView({block:'nearest'});const r=n.getBoundingClientRect(),h=head.getBoundingClientRect(),
    hit=document.elementFromPoint(r.right-4,r.top+r.height/2);return{without:p.querySelector('.slot').hidden,text:!n.hidden&&getComputedStyle(n).opacity=='1'?n.textContent:'',lit:p.classList.contains('takes'),edge:getComputedStyle(p).borderTopColor,
    seen:n.contains(hit),inside:r.left>=h.left-.5&&r.right<=h.right+.5&&r.top>=h.top-.5&&r.bottom<=h.bottom+.5,cut:getComputedStyle(n.firstChild).textOverflow=='ellipsis'&&getComputedStyle(n.firstChild).whiteSpace=='nowrap'}})()`;
  const noted=async(what,k,text,lit,geom)=>{const got=await run(NOTE(k)),said=`${at} ${what}: ${JSON.stringify(got)}`;
    check(got.without&&got.text==text&&got.lit==lit&&(got.edge=='rgb(226, 180, 92)')==lit&&got.seen&&got.inside&&got.cut,said);
    if(geom)check(await run(GEOM)==geom,`moved: ${said}`)};
  // two in each pile of a narrow window, and one card in the graveyard of five in a wide one
  const[count,gone]=size[0]<861?[4,[2,3]]:[5,[2]];
  if(size[0]<861||size[0]==1440){await comes(picking(count,GRAVE,0,count));await sleep(700);
    for(const i of gone){await element(card(i));await element(other(2))}
    let geom=await run(GEOM);const long=LIB[2].name;
    await element(card(0));await noted('picked up',1,`Put ${LIB[0].name} here`,true,geom);
    await element('#ch .pile2:nth-child(1) h3');
    if(size[0]<861)await noted('its own pile',0,`${LIB[0].name} is already here.`,false,geom);
    await element(card(0));await element(card(1));await noted('another',1,`Put ${LIB[1].name} here`,true,geom);
    // a click on the words moves the card
    await element('#ch .pile2:nth-child(2) .at');
    // and once: nothing takes a second click for one on the empty place, which would say that no card was picked up
    check(await run(`!!document.querySelector('[aria-label=Graveyard] [data-n="${LIB[1].name}"]')&&!document.querySelector('#ch .sr').textContent`),`${at}: a click on the heading row`);
    // a long name is cut, and moves nothing
    await comes(picking(count,GRAVE,0,count));await sleep(700);
    for(const i of size[0]<861?[0,1]:[0]){await element(card(i));await element(other(2))}
    geom=await run(GEOM);await element(card(2));await noted('a long name',1,`Put ${long} here`,true,geom)}
  // a real mouse drags: the card follows it, the pile below is lit, and no click follows
  await comes(picking(2,GRAVE,0,2));await sleep(700);
  const from=await spot(card(0));await mouse('mouseMoved',from);await mouse('mousePressed',from,1);
  const to=await run(`(()=>{const p=document.querySelector('[aria-label=Graveyard]');p.scrollIntoView({block:'nearest'});const r=p.getBoundingClientRect();return[r.left+r.width/2,Math.min(r.top+r.height/2,innerHeight-60)]})()`);
  await mouse('mouseMoved',[from[0]+3,from[1]+3],1);await mouse('mouseMoved',to,1);await sleep(300);
  const during=await run(`(()=>{const c=document.querySelector('#ch .carried'),r=c&&c.getBoundingClientRect(),g=document.querySelector('[aria-label=Graveyard]');
    return{at:r&&[r.left,r.top,r.width,r.height],lit:g.classList.contains('lit'),old:getComputedStyle(document.querySelector('${card(0)}')).opacity,tip:getComputedStyle(document.querySelector('#tip')).display}})()`);
  check(during.at&&Math.abs(during.at[0]+during.at[2]/2-to[0])<during.at[2]&&Math.abs(during.at[1]+during.at[3]/2-to[1])<during.at[3]&&during.lit&&during.old=='0'&&during.tip=='none',`${at} dragging to ${to}: ${JSON.stringify(during)}`);
  await mouse('mouseReleased',to);await sleep(300);
  const HOW=`[document.querySelectorAll('[aria-label=Graveyard] .big').length,document.querySelectorAll('#ch .carried,#ch .lit').length,document.querySelectorAll('.big[aria-pressed=true]').length,getSelection().toString().length]`;
  check(await run(HOW)+''=='1,0,0,0',`${at} dropped: ${await run(HOW)}`);
  // dropped in its own pile it goes back, and is not picked up by the release
  const here=await spot(card(1));await mouse('mouseMoved',here);await mouse('mousePressed',here,1);await mouse('mouseMoved',[here[0]+20,here[1]+10],1);await mouse('mouseReleased',[here[0]+20,here[1]+10]);await sleep(300);
  check(await run(HOW)+''=='1,0,0,0',`${at} dropped where it was: ${await run(HOW)}`);
  // a finger drags nothing. A tap picks up, and a swipe over a card scrolls what scrolls
  await cdp('Emulation.setTouchEmulationEnabled',{enabled:true});
  const tap=async sel=>{const[x,y]=await spot(sel);await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y}]});await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await sleep(300)};
  await tap(card(0));check((await run(HOW))[2]==1,`${at} a tap: ${await run(HOW)}`);await tap(other(1));
  check(await run(HOW)+''=='0,0,0,0',`${at} two taps: ${await run(HOW)}`);
  await comes(picking(12,GRAVE,0,12));await sleep(700);
  const high=await run(`(()=>{const c=document.querySelector('#ch');c.scrollTop=0;return c.scrollHeight-c.clientHeight})()`);
  if(size[0]<861){check(high>50,`${at}: nothing to scroll ${high}`);const[x,y]=await spot(card(2));await run(`document.querySelector('#ch').scrollTop=0`);
    await cdp('Input.synthesizeScrollGesture',{x,y,yDistance:-150,gestureSourceType:'touch'});await sleep(500);
    const got=await run(`[document.querySelector('#ch').scrollTop,document.querySelectorAll('#ch .carried').length,document.querySelectorAll('[aria-label=Graveyard] .big').length]`);
    check(got[0]>50&&!got[1]&&!got[2],`${at} a swipe over a card: ${got}`)
    // a small card shows its whole text (spec 095): a swipe scrolls it, and once it is at its end, the next one the window
    await run(`document.querySelector('#ch').scrollTop=0`);const[a,b]=await spot(card(0));await run(`document.querySelector('#ch').scrollTop=0`);
    const both=[];for(let k=0;k<6&&!(k&&both[k-1][1]>50);k++){await cdp('Input.synthesizeScrollGesture',{x:a,y:b,yDistance:-150,gestureSourceType:'touch'});await sleep(700);
      both.push(await run(`[document.querySelector('${card(0)} .cf').scrollTop,document.querySelector('#ch').scrollTop]`))}
    check(both[0][0]>20&&both[0][1]==0&&both.at(-1)[1]>50,`${at} a swipe over a card with a long text: ${JSON.stringify(both)}`)}
  // a second tap at the same place puts the same card down
  if(size[1]<700){await comes(picking(5,GRAVE,0,5));await sleep(700);const[x,y]=await spot(card(0));
    const again=async()=>{await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y}]});await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await sleep(300)
      return run(`[document.querySelector('#ch').scrollTop,...[...document.querySelectorAll('.big[aria-pressed=true]')].map(b=>b.dataset.n)]`)};
    const first=await again(),second=await again();
    check(first[0]>0&&first[0]<44&&first[1]==LIB[0].name&&second.length==1,`${at} a second tap: ${JSON.stringify([first,second])}`)}
  // with Tab, Enter and the space bar alone every card goes to the other pile and back, where a place has no room too
  if(size[1]<700)return;
  await cdp('Emulation.setTouchEmulationEnabled',{enabled:false});
  const key=async(key,code,vk,text,shift)=>{await cdp('Input.dispatchKeyEvent',{type:text?'keyDown':'rawKeyDown',key,code,windowsVirtualKeyCode:vk,text,modifiers:shift?8:0});
    await cdp('Input.dispatchKeyEvent',{type:'keyUp',key,code,windowsVirtualKeyCode:vk});await sleep(50)};
  const enter=()=>key('Enter','Enter',13,'\r'),space=()=>key(' ','Space',32,' ');
  const much=size[0]==1024?3:5,title=size[0]==1024?GRAVE:'Put into BOTTOM (rest stays on top)',names=LIB.slice(0,much).map(c=>c.name);
  const inPile=k=>run(`[...document.querySelectorAll('#ch .pile2')[${k}].querySelectorAll('.big')].map(b=>b.dataset.n)`);
  // the focus: on a card, or on what stands for the empty place of a pile, and how that looks
  const FOCUS=`(()=>{const a=document.activeElement,p=a.closest('.pile2'),s=getComputedStyle(a),r=a.getBoundingClientRect(),h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
    return{is:a.classList.contains('at')?'at':a.classList.contains('slot')?'slot':a.className=='big'?a.dataset.n:a.textContent,pile:p?[...p.parentNode.children].indexOf(p):-1,
      seen:s.opacity=='1'&&!!h&&a.contains(h),ring:s.outlineStyle=='solid'&&s.outlineColor=='rgb(226, 180, 92)',says:a.getAttribute('aria-label')}})()`;
  const tabTo=async(want,back)=>{for(let t=0;t<2*much+12;t++){await key('Tab','Tab',9,undefined,back);const f=await run(FOCUS);if(want(f))return f}return null};
  let headed=0;
  const carry=async(name,to)=>{await run(`document.querySelector('#ch .big[data-n=${JSON.stringify(name)}]').focus()`);await (to?enter():space());
    const f=await tabTo(f=>f.pile==to&&(f.is=='slot'||f.is=='at'),!to);
    if(!f)return check(false,`${at}: the keyboard finds no way for ${name} into pile ${to}`);
    check(f.ring&&f.seen&&f.says==`Put ${name} here`,`${at} ${name}: what Tab reached: ${JSON.stringify(f)}`);headed+=f.is=='at';
    // the page is drawn again every half second
    await sleep(600);const still=await run(FOCUS);check(still.is==f.is&&still.pile==f.pile,`${at} ${name}: the focus was lost: ${JSON.stringify(still)}`);
    await (to?space():enter());await sleep(100);
    const now=await run(FOCUS);check((await inPile(to)).includes(name)&&now.is==name,`${at} ${name}: not moved, or the focus: ${JSON.stringify(now)}`)};
  const done=async want=>{const sent=T.posts.length;await run(`[...document.querySelectorAll('#paying button')].find(b=>b.textContent.startsWith('Keep')||b.textContent.startsWith('Put')).focus()`);await enter();await sleep(300);
    check(T.posts.length==sent+1&&String(T.posts.at(-1)).split(';').sort().join()==want,`${at}: sent ${JSON.stringify(T.posts.slice(sent))}, not ${want}`)};
  await comes(picking(much,title,0,much));await sleep(700);
  for(const name of names)await carry(name,1);
  await done(names.map((x,i)=>'#'+i).join());
  await comes(picking(much,title,0,much));await sleep(700);
  for(const name of names)await carry(name,1);
  for(const name of names)await carry(name,0);
  await done('none');
  check(headed>0,`${at}: no place was without room, so no button was tried`);
  // with nothing picked up it says what the place would say, and is not seen before the keyboard is on it
  await comes(picking(much,title,0,much));await sleep(700);
  for(const name of names.slice(0,2))await carry(name,1);
  await run(`document.activeElement.blur()`);
  const idle=await run(`[...document.querySelectorAll('#ch .at')].filter(a=>!a.hidden).map(a=>getComputedStyle(a).opacity)`);
  check(idle.length&&idle.every(x=>x=='0'),`${at}: seen with nothing to say: ${idle}`);
  await run(`document.querySelector('#ch .big').focus()`);
  const empty=await tabTo(f=>f.is=='at');
  if(!empty)return check(false,`${at}: Tab finds no button in a heading row`);
  check(empty.seen&&empty.ring&&empty.says=='Put a card here',`${at}: ${JSON.stringify(empty)}`);
  await enter();await sleep(600);const told=await run(FOCUS),line=await run(`document.querySelector('#ch .sr').textContent`);
  check(told.is=='at'&&told.seen&&told.says=='Click a card first, or drag it here.'&&line==told.says,`${at} nothing picked up: ${JSON.stringify([told,line])}`);
  // room is made while the keyboard is on the button: the focus goes to the place, and back
  if(size[0]==1024){const wide=async w=>{await cdp('Emulation.setDeviceMetricsOverride',{width:w,height:size[1],deviceScaleFactor:1,mobile:false});await sleep(1500);return run(FOCUS)};
    const more=await wide(1440),less=await wide(1024);
    check(more.is=='slot'&&less.is=='at'&&less.pile==more.pile&&more.pile==told.pile,`${at} room made and lost: ${JSON.stringify([more,less])}`)}
};
"""
PLACE_PAGE = script(
    # 390x664 is a phone with the bars of its browser
    CHOOSE + PLACE + 'try{await Promise.all([[1440,813],[1024,700],[390,844],[390,664]].map(place))}'
)

# spec 116: the numbers, Earlier, Later and the line cover no name and no text, and an order is made with the keys
# alone and with a finger
ORDER = r"""
const SCRY='Put into BOTTOM (rest stays on top)',NOTES=[];
// every card, its face with the name and the text, what its strip holds, and what else may not be covered
const MEASURE_ORDER=`(()=>{const ch=document.querySelector('#ch'),box=e=>{const r=e.getBoundingClientRect();return[r.left,r.top,r.right,r.bottom]},
  over=(a,b)=>Math.min(a[2],b[2])-Math.max(a[0],b[0])>.5&&Math.min(a[3],b[3])-Math.max(a[1],b[1])>.5,
  ones=[...ch.querySelectorAll('.one')],faces=ones.map(o=>box(o.querySelector('.cf'))),
  things=[...faces.map(r=>['a face',r]),...[...ch.querySelectorAll('.pile2 h3,.pile2 .head p,.slot:not([hidden])')].map(e=>[e.textContent,box(e),e.closest('.head')&&e])],
  // a heading that sticks covers what is scrolled under it, which is not covered the other way round
  covers=(el,a,[,b,h])=>{if(!over(a,b))return false;if(!h)return true;const x=document.elementFromPoint((Math.max(a[0],b[0])+Math.min(a[2],b[2]))/2,(Math.max(a[1],b[1])+Math.min(a[3],b[3]))/2);return!!x&&!h.closest('.head').contains(x)&&el.contains(x)},bad=[],sizes=new Set(),ends=[];
  ones.forEach((o,i)=>{const b=o.querySelector('.big'),num=o.querySelector('.num'),card=box(b),r=box(num),name=b.dataset.n;
    sizes.add([b.offsetWidth,b.offsetHeight,Math.round(faces[i][3]-faces[i][1])].join('x'));
    if(num.textContent){if(num.scrollWidth>num.clientWidth)bad.push(name+': the number is cut');
      for(const[what,t,h]of things)if(covers(num,r,[what,t,h]))bad.push(name+': the number covers '+what);
      if(r[0]<card[0]-.5||r[2]>card[2]+.5||r[3]>card[3]+.5)bad.push(name+': the number is not on its card')}
    for(const x of o.querySelectorAll('.ends>button')){if(getComputedStyle(x).visibility!='visible')continue;const q=box(x),w=document.createRange();w.selectNodeContents(x);const t=w.getBoundingClientRect();
      ends.push([x.textContent,Math.floor(q[2]-q[0]),Math.floor(q[3]-q[1])]);
      for(const[what,other,h]of things)if(covers(x,q,[what,other,h]))bad.push(name+': '+x.textContent+' covers '+what);
      if(num.textContent){const m=document.createRange();m.selectNodeContents(num);if(over(q,box(m)))bad.push(name+': '+x.textContent+' covers the number')}
      if(t.left<q[0]-.5||t.right>q[2]+.5)bad.push(name+': the word '+x.textContent+' is wider than its button')}});
  // what says in a heading where the card can go leaves the heading and its hint to be read, where there is room
  for(const n of ch.querySelectorAll('.pile2 .at.said:not([hidden])')){const head=n.closest('.pile2').querySelector('.head'),said=[...head.children].filter(e=>e.getClientRects().length),words=document.createRange();words.selectNodeContents(n.firstChild);
    // the button is stretched over what is left of the heading, so it is its words that are measured
    if(Math.max(...said.map(e=>e.offsetLeft+e.offsetWidth))+8+words.getBoundingClientRect().width+8<=head.offsetWidth)for(const e of said)if(over(box(n),box(e)))bad.push(n.textContent+' covers '+e.textContent)}
  const slot=ch.querySelector('.slot:not([hidden])'),card=ch.querySelector('.big');
  if(slot&&(Math.abs(slot.offsetHeight-card.offsetHeight)>1||Math.abs(slot.offsetWidth-card.offsetWidth)>1))bad.push('the place is not as large as a card');
  return{bad,sizes:[...sizes],ends,numbers:[...ch.querySelectorAll('.pile2')].map(p=>[...p.querySelectorAll('.num')].map(n=>n.textContent).join('')),
    wide:ch.scrollWidth<=ch.clientWidth+1,scrolls:ch.scrollHeight>ch.clientHeight+1}})()`;
const PILES_NOW=`[...document.querySelectorAll('#ch .pile2')].map(p=>[...p.querySelectorAll('.big')].map(b=>b.dataset.n))`;
// the focus: where it is, and whether it is seen below the buttons with nothing over it
const FOCUSED=`(()=>{const a=document.activeElement,o=a.closest('.one'),p=a.closest('.pile2'),r=a.getBoundingClientRect(),h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
  return{is:a.classList.contains('at')?'at':a.classList.contains('slot')?'slot':a.className=='big'?'card':a.textContent,name:o?o.querySelector('.big').dataset.n:'',
    pile:p?[...p.parentNode.children].indexOf(p):-1,seen:!!h&&a.contains(h),ring:a.matches(':focus-visible'),
    ...!(h&&a.contains(h))&&{box:[r.top,r.bottom].map(Math.round),by:h&&(h.className||h.tagName)+' '+h.textContent.slice(0,30)}}})()`;
const ordering=async size=>{const{T,at,cdp,run,comes,check}=await open(size);
  const key=async(key,code,vk,text,shift)=>{await cdp('Input.dispatchKeyEvent',{type:text?'keyDown':'rawKeyDown',key,code,windowsVirtualKeyCode:vk,text,modifiers:shift?8:0});
    await cdp('Input.dispatchKeyEvent',{type:'keyUp',key,code,windowsVirtualKeyCode:vk});await sleep(60)};
  const enter=()=>key('Enter','Enter',13,'\r'),space=()=>key(' ','Space',32,' '),escape=()=>key('Escape','Escape',27),
    left=()=>key('ArrowLeft','ArrowLeft',37),right=()=>key('ArrowRight','ArrowRight',39);
  const tabTo=async(want,back)=>{for(let t=0;t<60;t++){const f=await run(FOCUSED);if(want(f))return f;await key('Tab','Tab',9,undefined,back)}return null};
  const element=sel=>run(`document.querySelector('${sel}').click()`),card=name=>`#ch .big[data-n="${name}"]`;
  const down=async(name,k)=>{await element(card(name));await element(`#ch .pile2:nth-child(${k+1}) .slot`);
    if(!await run(`!!document.querySelectorAll('#ch .pile2')[${k}].querySelector('[data-n="${name}"]')`))await element(`#ch .pile2:nth-child(${k+1}) h3`)};
  const look=async what=>{const got=await run(MEASURE_ORDER);check(!got.bad.length&&got.wide,`${at} ${what}: ${JSON.stringify(got.bad)} ${got.wide}`);
    check(got.sizes.length==1,`${at} ${what}: cards of two sizes: ${got.sizes}`);
    for(const[word,w,h]of got.ends)check(w>=24&&h>=(size[0]<900?36:24),`${at} ${what}: ${word} is ${w}x${h}`);return got};
  for(const n of COUNTS){const names=LIB.slice(0,n).map(c=>c.name);await comes(picking(n,SCRY,0,n));await sleep(700);
    const all=await look(`${n} all on top`);check(all.numbers[0]==names.map((x,i)=>i+1).join(''),`${at} ${n}: numbers ${all.numbers}`);
    let sizes=all.sizes;
    // picked up, every card of both piles, in a pile at each end and in its middle
    const each=async what=>{for(const name of names){await element(card(name));await sleep(50);
        const got=await look(`${n} ${what}, ${name} picked up`);check(got.ends.length==2&&got.sizes+''==sizes+'',`${at} ${n} ${what} ${name}: ${JSON.stringify(got)}`);
        // Earlier and Later can be reached by a pointer: nothing lies over them, once they are in sight
        const hit=await run(`[...document.querySelector('${card(name)}').parentNode.querySelectorAll('.ends>button')].map(x=>{x.scrollIntoView({block:'nearest'});const r=x.getBoundingClientRect();const h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return x.contains(h)||[r.top,r.bottom,h&&(h.className||h.tagName)].join()})`);
        check(hit.length==2&&hit.every(x=>x===true),`${at} ${n} ${what} ${name}: covered: ${hit}`);
        await element(card(name))}};
    await each('all on top');
    const under=names.slice(Math.ceil(n/2));for(const name of under)await down(name,1);
    const both=await look(`${n} in two piles`);NOTES.push({at,n,card:both.sizes[0],ends:all.ends});
    await each('in two piles');
    // with the keys alone, every card: picked up, moved with the arrows and with both buttons, and put down
    await comes(picking(n,SCRY,0,n));await sleep(700);
    await run(`document.querySelector('#paying button').focus()`);
    for(const name of names){
      const f=await tabTo(f=>f.is=='card'&&f.name==name)||await tabTo(f=>f.is=='card'&&f.name==name,true);
      if(!f){check(false,`${at} ${n}: Tab does not reach ${name}`);continue}
      check(f.seen&&f.ring,`${at} ${n} ${name}: ${JSON.stringify(f)}`);
      const place=async()=>(await run(PILES_NOW))[0].indexOf(name);
      await (n%2?enter():space());const from=await place(),on=from<n-1;
      // the page is drawn again every half second
      await sleep(600);let now=await run(FOCUSED);check(now.is=='card'&&now.name==name,`${at} ${n} ${name}: the focus after the redraw: ${JSON.stringify(now)}`);
      await (on?right():left());now=await run(FOCUSED);
      check(await place()==from+(on?1:-1)&&now.is=='card'&&now.name==name&&now.seen,`${at} ${n} ${name}: the arrow key: ${await run(PILES_NOW)} ${JSON.stringify(now)}`);
      for(const[word,by]of[['Earlier',-1],['Later',1]]){const was=await place(),there=await tabTo(f=>f.is==word&&f.name==name,word=='Earlier'&&now.is=='Later');
        if(!there){check(false,`${at} ${n} ${name}: Tab does not reach ${word}`);continue}
        check(there.seen&&there.ring,`${at} ${n} ${name} ${word}: ${JSON.stringify(there)}`);
        await (by<0?enter():space());await sleep(600);now=await run(FOCUSED);const is=await place();
        check(is==Math.min(n-1,Math.max(0,was+by))&&now.is==word&&now.name==name&&now.seen,`${at} ${n} ${name} ${word}: from ${was} to ${is}, ${JSON.stringify(now)}`)}
      await escape();await sleep(60);check(!await run(`document.querySelectorAll('#ch .big[aria-pressed=true]').length`),`${at} ${n} ${name}: Escape`)}
    // and to the bottom with the keys, each of them, where the order counts too
    await comes(picking(n,SCRY,0,n));await sleep(700);
    for(const name of names){await run(`document.querySelector('${card(name)}').focus()`);await enter();
      const f=await tabTo(f=>f.pile==1&&(f.is=='slot'||f.is=='at'));if(!f){check(false,`${at} ${n}: no way down for ${name}`);continue}
      await enter();await sleep(100);const now=await run(FOCUSED);check(now.is=='card'&&now.name==name&&now.pile==1,`${at} ${n} ${name} to the bottom: ${JSON.stringify(now)}`)}
    const sent=T.posts.length;await run(`[...document.querySelectorAll('#paying button')].find(b=>/^(Keep|Put)/.test(b.textContent)).focus()`);await enter();await sleep(300);
    check(T.posts.length==sent+1&&T.posts.at(-1)==names.map((x,i)=>'#'+i).join(';'),`${at} ${n}: sent ${JSON.stringify(T.posts.slice(sent))}`)}
  // a finger: a tap picks up, a tap on Later moves, and a second tap at that place moves no other card and picks up none
  await cdp('Emulation.setTouchEmulationEnabled',{enabled:true});
  const tap=async([x,y])=>{await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y}]});await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await sleep(300)};
  const STATE=`JSON.stringify([${PILES_NOW},[...document.querySelectorAll('.big[aria-pressed=true]')].map(b=>b.dataset.n),document.querySelector('#ch').scrollTop])`;
  const GEOM=`JSON.stringify([...document.querySelectorAll('#ch .pile2,#ch .head,#ch .one')].map(e=>{const r=e.getBoundingClientRect();return[Math.round(r.left),Math.round(r.top),Math.round(r.width),Math.round(r.height)].join()}).sort())`;
  const spot=sel=>run(`(()=>{const e=document.querySelector('${sel}');e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
  await comes(picking(5,SCRY,0,5));await sleep(700);const first=LIB[0].name;
  await tap(await spot(card(first)+' .cf'));
  const later=await spot(`#ch .one:has([data-n="${first}"]) .ends>button:last-child`),geom=await run(GEOM);
  await tap(later);const once=await run(STATE);check(once.startsWith(`[[["${LIB[1].name}","${first}"`)&&await run(GEOM)==geom,`${at} a tap on Later: ${once}, or something else moved`);
  await tap(later);check(await run(STATE)==once,`${at} a second tap: ${once} then ${await run(STATE)}`);
  // with nothing picked up the strip is the card's own, also its number
  await tap(await spot(card(first)+' .cf'));await tap(await spot(card(LIB[2].name)+' .num'));
  check(JSON.parse(await run(STATE))[1]+''==LIB[2].name,`${at} a tap on a number: ${await run(STATE)}`);
  await tap(await spot(card(LIB[2].name)+' .num'));check(!JSON.parse(await run(STATE))[1].length,`${at} a second tap on a number: ${await run(STATE)}`);
  await cdp('Emulation.setTouchEmulationEnabled',{enabled:false});
  // in the graveyard the order does not count: a picked-up card has no empty strip below its face, and is no smaller
  await comes(picking(3,'Put into GRAVEYARD (rest stays on top)',0,3));await sleep(700);
  for(const c of LIB.slice(1,3))await down(c.name,1);
  await element(card(LIB[1].name));await sleep(100);
  const yard=await run(`[...document.querySelectorAll('#ch .big')].map(b=>{const r=b.getBoundingClientRect(),f=b.querySelector('.cf').getBoundingClientRect();return[b.offsetWidth,b.offsetHeight,Math.round(r.bottom-f.bottom),b.closest('.pile2').classList.contains('counts')]})`);
  check(new Set(yard.map(x=>x[0]+'x'+x[1])).size==1&&yard.filter(x=>!x[3]).length==2&&yard.every(x=>x[3]||x[2]<16),`${at} the graveyard: ${JSON.stringify(yard)}`);
  await element(card(LIB[1].name));
  // a real mouse drags to a place in the other pile and in its own: the line is there, over no card, and the card lands there
  const mouse=async(type,[x,y],held)=>cdp('Input.dispatchMouseEvent',{type,x,y,button:type=='mouseMoved'&&!held?'none':'left',buttons:held?1:0,clickCount:type=='mouseMoved'?0:1});
  const LINE=`(()=>{const l=document.querySelector('#ch .drop');if(!l||l.hidden)return null;const a=l.getBoundingClientRect(),over=[...document.querySelectorAll('#ch .one:not(.away),#ch .pile2 h3,#ch .pile2 .head p')].filter(e=>{const b=e.getBoundingClientRect();return Math.min(a.right,b.right)-Math.max(a.left,b.left)>.5&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>.5}).length,h=document.elementFromPoint(a.left+1,a.top+a.height/2);
    return{over,high:a.height,inside:!!h&&!!h.closest('.pile2')}})()`;
  await comes(picking(4,SCRY,0,4));await sleep(700);for(const name of[LIB[2].name,LIB[3].name])await down(name,1);
  for(const[name,to,k]of[[LIB[1].name,LIB[0].name,0],[LIB[3].name,LIB[2].name,1],[LIB[0].name,LIB[3].name,1]]){
    await run(`document.querySelector('${card(name)}').scrollIntoView({block:'center'})`);
    const from=await run(`(()=>{const r=document.querySelector('${card(name)} .cf').getBoundingClientRect();return[r.left+r.width/2,Math.max(r.top+8,Math.min(r.bottom-8,r.top+r.height/2))]})()`);
    await mouse('mouseMoved',from);await mouse('mousePressed',from,1);
    // onto the left half of the card before which it is to land
    const target=await run(`(()=>{const r=document.querySelector('${card(to)}').getBoundingClientRect();return[r.left+r.width/4,Math.max(8,Math.min(innerHeight-60,r.top+r.height/2))]})()`);
    await mouse('mouseMoved',[from[0]+8,from[1]+8],1);await mouse('mouseMoved',target,1);await sleep(200);
    const line=await run(LINE);check(line&&!line.over&&line.high>20&&line.inside,`${at} the line before ${to}: ${JSON.stringify(line)}`);
    await mouse('mouseReleased',target);await sleep(300);const piles=await run(PILES_NOW);
    check(piles[k].indexOf(name)>=0&&piles[k].indexOf(name)==piles[k].indexOf(to)-1&&!await run(`document.querySelectorAll('#ch .drop,#ch .carried,#ch .away,#ch .lit').length`),
      `${at} ${name} dropped before ${to}: ${JSON.stringify(piles)}`)}
  // cards in two rows: one is dragged from the upper to before a card of the lower, and lands there
  await comes(picking(7,SCRY,0,7));await sleep(700);const last=LIB[6].name;
  await run(`document.querySelector('${card(last)}').scrollIntoView({block:'end'})`);await sleep(100);
  const faces=await run(`[...document.querySelectorAll('#ch .big')].map(b=>{const r=b.querySelector('.cf').getBoundingClientRect();return[r.left,r.top,r.width,r.bottom]})`);
  const z=faces[6],above=faces.filter(f=>f[3]<=z[1]),j=above.length?faces.findIndex(f=>f[1]==above.at(-1)[1]):0,a=faces[j];
  const start=[a[0]+a[2]/2,a[3]-8],end=[z[0]+z[2]/4,z[1]+20];
  check(above.length&&start[1]>0&&end[1]<size[1],`${at} two rows: ${JSON.stringify(faces)}`);
  await mouse('mouseMoved',start);await mouse('mousePressed',start,1);await mouse('mouseMoved',[start[0]+8,start[1]+8],1);await mouse('mouseMoved',end,1);await sleep(200);
  await mouse('mouseReleased',end);await sleep(300);const rows=(await run(PILES_NOW))[0],want=LIB.slice(0,7).map(c=>c.name).filter((x,i)=>i!=j);want.splice(5,0,LIB[j].name);
  check(rows+''==want+'',`${at} a drop in the second row: ${rows}`);
};
"""
ORDER_PAGE = script(
    CHOOSE + 'const COUNTS=[2,3,5];' + ORDER + 'try{await Promise.all([[1440,813],[390,844],[390,664]].map(ordering))}'
)

# spec 095: what is on top of the stack is never left out, with the engine's own long texts
STACKED = r"""
const LONG='When this creature enters, draw two cards, then discard two cards. When you discard one or more nonland cards this way, tap up to that many target creatures and put a stun counter on each of them. [Zone Changer: Seasoned Cryomancer (2)]';
const MODES=['Counter target spell.',"Create a token that's a copy of target artifact or creature you control.",'Draw two cards, then discard a card.'];
const mine3={card:305,name:'Howling Mine',by:'Ben',kind:'trigger',text:"Howling Mine (305) - At the beginning of each player's draw step, if Howling Mine is untapped, that player draws an additional card. [Phase: Ben]"};
const tops=[{card:300,name:'Three Steps Ahead',by:'Ben',kind:'spell',text:'Three Steps Ahead (300) - x',modes:MODES},
  {card:301,name:'Seasoned Cryomancer',by:'Ben',kind:'trigger',text:LONG}];
const below=[{card:302,name:'Lightning Strike',by:'Ada',kind:'spell',text:'x'},{card:303,name:'Heartfire Hero',by:'Ada',kind:'trigger',text:'Heartfire Hero (303) - Ada draws a card.'}];
const stacked=async size=>{const{T,at,cdp,run,until,comes,check,SENTENCES}=await open(size);
  const board=`JSON.stringify([...document.querySelectorAll('.side,#phases,#ask,footer,header')].map(e=>{const r=e.getBoundingClientRect();return[r.left,r.top,r.width,r.height]}))`;
  await comes(ask(['ok'],{stack:[below[0]]}));await sleep(900);const still=await run(board);
  for(const top of[...tops,mine3])for(const under of[[],top===mine3?[mine3,mine3]:below]){const what=`${at} ${top.name} over ${under.length}`;
    await comes(ask(['ok'],{stack:[top,...under]}));await sleep(900);
    const got=await run(`(()=>{const l=document.querySelector('#mid .list'),e=l.querySelector('.st'),strip=document.querySelector('#ask').getBoundingClientRect(),r=e.getBoundingClientRect(),o=l.getBoundingClientRect(),
      seen=(x,y)=>{const h=document.elementFromPoint(x,y);return!!h&&e.contains(h)};
      return{shown:getComputedStyle(e).visibility=='visible'&&seen(r.left+r.width/2,r.top+4),inside:r.top>=strip.top-.5&&r.bottom<=strip.bottom+.5&&r.bottom<=o.bottom+.5,high:r.height,
        modes:[...e.querySelectorAll('.mo')].map(m=>{const b=m.getBoundingClientRect();return m.scrollWidth<=m.clientWidth&&b.bottom<=r.bottom+.5&&b.bottom<=strip.bottom&&seen(b.left+8,b.bottom-3)}),
        gap:(()=>{const[a,b]=[e.querySelector(':scope>span'),e.querySelector(':scope>em')].map(x=>x&&x.getBoundingClientRect());return!e.querySelector('.mo')||Math.abs(a.top-b.top)>5?9:b.left-a.right})(),
        text:[...e.querySelectorAll(':scope>span')].map(x=>x.textContent.slice(0,20))}})()`);
    check(got.shown&&got.inside&&got.high>=30,`${what}: the top is not seen: ${JSON.stringify(got)}`);
    check(got.gap>=3,`${what}: no space before who cast it: ${JSON.stringify(got)}`);
    check(got.modes.length==(top.modes||[]).length&&got.modes.every(x=>x),`${what}: modes: ${JSON.stringify(got)}`);
    // less than two pixels: one question and the next differ by that much without a stack too
    const now=await run(board);check(JSON.parse(now).every((box,i)=>box.every((x,k)=>Math.abs(x-JSON.parse(still)[i][k])<2)),`${what}: the board moved from ${still} to ${now}`);
    const said=await run(SENTENCES);check(said.length&&said.every(x=>x.whole),`${what}: ${JSON.stringify(said)}`)}
  const knight={card:306,name:'Diamond Knight',by:'Ben',kind:'trigger',text:'Diamond Knight (306) - Whenever you cast a spell of the chosen color, put a +1/+1 counter on Diamond Knight.'};
  // with full control, whose note takes a line of the strip too
  T.full=true;await comes(ask(['ok'],{stack:[knight,Object.assign({},tops[0],{modes:MODES.slice(1)})]}));await sleep(900);
  if(size[0]==1440)check(await run(`!document.querySelector('#mid').dataset.more`),`${at}: two modes under a trigger are left out: ${await run(`document.querySelector('#mid').dataset.more`)}`);
  // pointing at the stack, its modes are read: the window for the card is beside them
  const to=await run(`(()=>{const r=document.querySelectorAll('#mid .st')[1].getBoundingClientRect(),s=document.querySelector('#ask').getBoundingClientRect();return[r.left+30,Math.min(r.top+8,s.bottom-4)]})()`);
  await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:to[0]-2,y:to[1]});await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:to[0],y:to[1]});await sleep(400);
  const tip=await run(`(()=>{const t=document.querySelector('#tip'),r=t.getBoundingClientRect(),l=document.querySelector('#mid .list').getBoundingClientRect();
    return{shown:r.width>100,over:Math.max(0,Math.min(r.right,l.right)-Math.max(r.left,l.left))*Math.max(0,Math.min(r.bottom,l.bottom)-Math.max(r.top,l.top))}})()`);
  check(tip.shown&&tip.over<1,`${at} the window for a card over the stack: ${JSON.stringify(tip)}`);
  // the card's picture stands at the left of an ability and of a trigger, and no letter lies under it
  await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:1,y:1});T.full=false;
  const uses={card:11,name:'Monastery Swiftspear',by:'Ada',kind:'ability',text:'Monastery Swiftspear (11) - Monastery Swiftspear gets +1/+1 until end of turn.'},
    fires={card:13,name:'Heartfire Hero',by:'Ada',kind:'trigger',text:'Heartfire Hero (13) - '+LONG},
    picks={card:12,name:'Hired Claw',by:'Ben',kind:'trigger',text:'Hired Claw (12) - x',modes:MODES.slice(1)};
  const COVERED=`[...document.querySelectorAll('#mid .st.ab')].map(e=>{const img=e.querySelector('img'),a=img&&img.getBoundingClientRect(),walk=document.createTreeWalker(e,NodeFilter.SHOW_TEXT),r=document.createRange(),under=[];
    for(let t;t=walk.nextNode();){r.selectNodeContents(t);for(const b of r.getClientRects())if(a&&b.left<a.right&&b.right>a.left+.5&&b.top<a.bottom&&b.bottom>a.top+.5)under.push(t.data.slice(0,20))}
    return{wide:a?a.width:0,under}})`;
  const clear=async(what,n)=>{await until(`document.querySelectorAll('#mid .st.ab.p>img').length==${n}`);await sleep(400);
    const got=await run(COVERED);check(got.length==n&&got.every(x=>x.wide>20&&!x.under.length),`${what}: letters under the picture: ${JSON.stringify(got)}`)};
  for(const stack of[[uses,fires],[picks,uses],[fires,uses,picks]]){const what=`${at} ${stack.map(x=>x.name)}`;
    await comes(ask(['ok'],{stack}));await clear(what,stack.length);
    const got=await run(`(()=>{const m=document.querySelector('#mid'),l=m.querySelector('.list'),e=l.querySelector('.st'),s=document.querySelector('#ask').getBoundingClientRect(),r=e.getBoundingClientRect(),o=l.getBoundingClientRect(),h=document.elementFromPoint(r.left+r.width/2,r.top+4);
      return{shown:!!h&&e.contains(h)&&r.top>=s.top-.5&&r.bottom<=s.bottom+.5&&r.bottom<=o.bottom+.5,high:r.height,modes:[...e.querySelectorAll('.mo')].every(x=>{const b=x.getBoundingClientRect();return x.scrollWidth<=x.clientWidth&&b.bottom<=r.bottom+.5&&b.bottom<=s.bottom}),out:l.querySelectorAll('.st.out').length,more:m.dataset.more||''}})()`);
    check(got.shown&&got.high>=38&&got.modes&&got.more==(got.out?`${got.out} more`:''),`${what}: ${JSON.stringify(got)}`);
    const now=await run(board);check(JSON.parse(now).every((box,i)=>box.every((x,k)=>Math.abs(x-JSON.parse(still)[i][k])<2)),`${what}: the board moved from ${still} to ${now}`)}
  T.over={people:null};await cdp('Page.reload');await until(`!!document.querySelector('.side .c')`);
  T.frames.push(Object.assign({},frame,{nlog:2,stack:[uses,fires].map(x=>({n:x.name,by:x.by,d:x.text,kd:x.kind}))}));
  await clear(`${at} watched`,2);
};
"""
STACKED_PAGE = script(
    STACKED + 'try{await Promise.all([[1440,813],[1280,720],[900,700],[390,844]].map(stacked))}'
)

@unittest.skipUnless(
    NODE and SHELL,
    'Node or a headless shell is missing: look at the pages of specs 067, 076 and 077 by hand',
)
class Layout(unittest.TestCase):
    # Two tests, so that they run beside each other. A mouse makes a Mac's scroll bars permanent.
    def test_the_strip_shows_every_word(self):
        self.measure('permanent')

    def test_the_strip_shows_every_word_with_bars_that_take_no_room(self):
        self.measure('none')

    def test_the_curve_takes_no_room_when_closed(self):
        self.measure('permanent', CURVE_PAGE)

    def test_the_curve_takes_no_room_when_closed_with_bars_that_take_no_room(self):
        self.measure('none', CURVE_PAGE)

    def test_chance_covers_no_button(self):
        self.measure('permanent', CHANCE_PAGE)

    def test_nothing_slides_under_the_mouse(self):
        self.measure('permanent', SLIDE_PAGE)

    def test_the_words_behind_a_name_are_in_sight(self):
        self.measure('permanent', NAMES_PAGE)

    def test_a_press_in_the_list_keeps_the_box(self):
        self.measure('permanent', PRESS_PAGE)

    def test_a_scrolled_list_of_names_stays(self):
        self.measure('permanent', KEPT_PAGE)

    def test_the_effects_to_pay_for_are_whole(self):
        self.measure('permanent', PAY_PAGE)

    def test_every_answer_of_an_extra_cost_can_be_clicked(self):
        self.measure('permanent', EXTRA_PAGE)

    def test_the_total_stays_in_sight(self):
        for bars in ('permanent', 'none'):
            self.measure(bars, TOTAL_PAGE)

    def test_done_stays_at_its_place(self):
        self.measure('permanent', DONE_PAGE)

    def test_full_control_takes_no_room(self):
        self.measure('permanent', FULL_PAGE)

    def test_the_end_and_waiting_fit(self):
        self.measure('permanent', WAIT_PAGE)

    def test_nothing_covers_the_log(self):
        self.measure('permanent', LOG_PAGE)

    maxDiff = None

    def test_a_long_title_wraps(self):
        self.measure('permanent', TITLE_PAGE)

    def test_the_turn_text_blocks_nothing(self):
        self.measure('permanent', TURN_PAGE)

    def test_commanders_with_a_friend(self):
        self.measure('permanent', COMMANDERS_PAGE)

    def test_the_edge_moves_nothing(self):
        self.measure('permanent', EDGE_PAGE)

    def test_the_gold_line_covers_no_button(self):
        self.measure('permanent', GOLD_PAGE)

    def test_the_button_for_triggers_stays_in_sight(self):
        self.measure('permanent', FORGE_PAGE)

    def test_the_top_of_the_stack_is_seen(self):
        self.measure('permanent', STACKED_PAGE)

    def test_cards_to_choose_fit(self):
        for bars in ('permanent', 'none'):
            self.measure(bars, CHOOSE_PAGE)

    def test_room_for_an_empty_place(self):
        self.measure('permanent', PLACE_PAGE)

    def test_room_for_the_order(self):
        self.measure('permanent', ORDER_PAGE)

    def test_a_new_look_moves_nothing(self):
        self.measure('permanent', FACES_PAGE)

    def test_many_lands(self):
        self.measure('permanent', MANY_PAGE)

    def test_lands_make_room_for_creatures(self):
        self.measure('permanent', ROOM_PAGE)

    def test_four_looks_in_one_file(self):
        # the policy that the server sends with each file
        with open(os.path.join(ROOT, 'viewer.py'), encoding='utf-8') as f:
            policy = re.search(r"'Content-Security-Policy': f\"([^\"]*)\"", f.read())[1]
        with tempfile.TemporaryDirectory() as folder:
            script = os.path.join(folder, 'looks.js')
            with open(script, 'w', encoding='utf-8') as f:
                f.write(LOOKS)
            r = subprocess.run(
                [NODE, script, SHELL, os.path.join(folder, 'profile'), ROOT, policy],
                capture_output=True,
                text=True,
                encoding='utf-8',
                timeout=150,
            )
        self.assertEqual(r.returncode, 0, r.stderr)
        shots = json.loads(r.stdout)
        for name, (before, plain, *looks) in zip(('ada', 'ben'), (shots[:5], shots[5:])):
            self.assertTrue(plain == before, name + ': without # it is another picture than before')
            self.assertEqual(len({plain, *looks}), 4, name + ': four different pictures')

    def measure(self, bars, code=MEASURE):
        with tempfile.TemporaryDirectory() as folder:
            script = os.path.join(folder, 'measure.js')
            with open(script, 'w', encoding='utf-8') as f:
                f.write(code)
            r = subprocess.run(
                [
                    NODE,
                    script,
                    SHELL,
                    os.path.join(folder, 'profile'),
                    os.path.join(ROOT, 'viewer.html'),
                    bars,
                ],
                capture_output=True,
                text=True,
                encoding='utf-8',
                timeout=150,
            )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [])


if __name__ == '__main__':
    unittest.main()
