"""What only a browser can measure of the strip of spec 076: words not cut, buttons within reach."""

import glob
import json
import os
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
const[,,shell,profile,file]=process.argv,page=fs.readFileSync(file);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const mine=['Goblin Guide','Monastery Swiftspear','Hired Claw','Heartfire Hero','Manifold Mouse'];
const theirs=['Aven Interrupter','Adorned Pouncer','Resolute Reinforcements','Sheltered by Ghosts Bearer','Cat Token'];
const hand=['Mountain','Burst Lightning','Burst Lightning','Kumano Faces Kakkazan','Emberheart Challenger','Mountain','Lightning Strike'];
const cards={},keys={};[...mine,...theirs,...hand,'Plains'].forEach((n,i)=>{cards[n]={cost:'{R}',type:'Creature',text:'Haste'};keys[n]=(i+1).toString(16).padStart(32,'0')});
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
const table=()=>{let decision=0,view=null,refuse='',has=0;const frames=[frame];
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://x');
  const send=(type,body)=>{res.writeHead(200,{'Content-Type':type});res.end(body)},json=x=>send('application/json',JSON.stringify(x));
  if(u.pathname=='/')return send('text/html; charset=utf-8',page);
  if(/^\/(picture\/|ada|ben)/.test(u.pathname))return send('image/svg+xml','<svg xmlns="http://www.w3.org/2000/svg" width="244" height="340"><rect width="244" height="340" fill="#57675f"/></svg>');
  if(u.pathname=='/games')return json([]);
  if(u.pathname=='/options')return json({launch:true,running:true,person:true,note:'',error:'',decks:[],models:[]});
  if(req.method=='POST'){req.resume();return req.on('end',()=>{if(!refuse)decision=0;json({error:refuse})})}
  if(u.pathname!='/game'){res.writeHead(404);return res.end()}
  const a={id:'g1',live:true,frames:frames.slice(+u.searchParams.get('from')),feed:[],cards,result:'',record:'',over:'',pictures:keys,people:['Ada'],pilots:['you',"Forge's AI"],decks:['Mono-Red','Auras']};
  if(u.searchParams.get('as')){has=+u.searchParams.get('decision');a.seat={name:'Ada',decision,pictures:1,problem:'',revealed:[]};if(decision&&decision!=+u.searchParams.get('decision'))a.seat.view=view}
  json(a)});
return{server,frames,get decision(){return decision},set decision(d){decision=d},get has(){return has},set view(v){view=v},set refuse(r){refuse=r}}};

(async()=>{
const child=spawn(shell,['--remote-debugging-pipe',`--user-data-dir=${profile}`,'--no-first-run','--disable-background-networking',
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','about:blank'],{stdio:['ignore','ignore','ignore','pipe','pipe']});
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
  return{T,at,cdp,run,until,comes,check,SENTENCES,SAID}};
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
  check(await run(`(()=>{const s=document.querySelector('#since summary'),b=s.getBoundingClientRect(),w=document.querySelector('#words').getBoundingClientRect();
    return document.querySelector('#since').dataset.cut=='up'&&s.scrollWidth<=s.clientWidth&&b.right<=w.right+.5&&
      [...document.querySelectorAll('#ch button,#pass button')].filter(x=>x.offsetParent).every(x=>{const a=x.getBoundingClientRect();return a.left>=b.right||a.right<=b.left||a.top>=b.bottom||a.bottom<=b.top})})()`),`${at}: more above is under a button`);
  // what Forge decides wraps, and stays in the window
  await run(`document.querySelector('#forge').open=true`);
  check(await run(`(()=>{const l=[...document.querySelectorAll('#forge li')],u=document.querySelector('#forge ul'),b=u.getBoundingClientRect();
    return l.length>3&&b.left>=0&&b.right<=innerWidth&&u.scrollWidth<=u.clientWidth&&l.every(x=>x.getBoundingClientRect().right<=b.right+.5)})()`),`${at}: what Forge decides cannot be read`);
};
// with a window open over the board, and with it folded, the buttons of the strip stay in the strip
const lands=[land(30,'Mountain',true),Object.assign(land(31,'Mountain',true),{tapped:true})];
const windowed={
  'hands off':[{id:'#0',kind:'play',card:{id:100,name:hand[0],zone:'Hand',mine:true}},{id:'#1',kind:'cast',card:{id:101,name:hand[1],zone:'Hand',mine:true},cost:'{R}'},
    {id:'#2',kind:'tap',card:lands[0],color:'R'}],
  'two lands, one ability':[...lands.map((c,i)=>({id:'#'+i,kind:'activate',card:c,cost:'{1}',text:'Becomes a creature'})),{id:'#2',kind:'tap',card:lands[0],color:'R'}]};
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
try{await Promise.all([...[[1440,813],[1280,720],[900,700],[390,844]].map(measure),...[[861,700],[1240,720],[1280,720],[1436,813],[1461,813]].map(windows),...[[861,700],[1100,720],[1240,720],[1280,720],[1440,813],[390,844]].map(stacks)])}
finally{try{await Promise.race([send('Browser.close'),sleep(3000)])}catch(e){}child.kill();for(const s of servers){s.closeAllConnections();s.close()}}
process.stdout.write(JSON.stringify(wrong))})().catch(e=>{console.error(e);process.exit(1)});
"""


@unittest.skipUnless(
    NODE and SHELL,
    'Node or a headless shell is missing: look at the strip of spec 076 by hand',
)
class Layout(unittest.TestCase):
    def test_the_strip_shows_every_word(self):
        with tempfile.TemporaryDirectory() as folder:
            script = os.path.join(folder, 'measure.js')
            with open(script, 'w', encoding='utf-8') as f:
                f.write(MEASURE)
            r = subprocess.run(
                [NODE, script, SHELL, os.path.join(folder, 'profile'), os.path.join(ROOT, 'viewer.html')],
                capture_output=True,
                text=True,
                encoding='utf-8',
                timeout=150,
            )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [])


if __name__ == '__main__':
    unittest.main()
