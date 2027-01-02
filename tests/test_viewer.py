"""The viewer page: its pure functions, run by node, and its markup."""

import functools, gzip, json, os, re, shutil, subprocess, sys, tempfile, unittest
from html.parser import HTMLParser
from xml.etree import ElementTree
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, 'viewer.html'), encoding='utf-8') as f:
    HTML = f.read()
NODE = shutil.which('node')
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import viewer
from test_layout import SHELL

TINTS = ('--tint-w', '--tint-u', '--tint-b', '--tint-r', '--tint-g', '--tint-n')
RUN = """
const [name, args] = JSON.parse(SENT());
const f = {frameOf, thought, actions, phaseOf, nextPhase, deckColors, backdrop, counters, notice,
    ownTurns, ending, logLine, commanders, heading, steps, strength, happenings, goldLine};
process.stdout.write(JSON.stringify(f[name](...args)));
"""

# the page's polling, with a stand-in server and page. `answer` is what the next try gets
SERVER_HEAD = """
// the owner's page, which has no link (spec 064)
const friend='',proof='';
let G={id:'',frames:[],feed:[],cards:{}},at=0,playing=true,live=true,want='live',busy=false,
    ids=new Set(),lastLife={},held={},draws=0,breaks=false,answer,asked=[],texts=0,before={},floor={id:'',n:0};
// the menu's own, which Start writes to
let O={},closed='',starts=0,sent=null;const spent=()=>{};
// a clock and a time limit the test can read, in place of the real ones
let clock='1:00',tick;
class Date{static now(){return 0}toLocaleTimeString(){return clock}}
const AbortSignal={timeout:ms=>({ms})},setInterval=f=>{tick=f},history={replaceState(){}},M={close(){}};
const list=()=>{},options=()=>{},send=async()=>({});
const made={},node=()=>{const c=new Set(),a={};let t='';return{hidden:true,disabled:false,value:'',
    get textContent(){return t},set textContent(x){t=x;texts++},classList:{toggle(n,on){on?c.add(n):c.delete(n)},has:n=>c.has(n)},
    setAttribute(n,v){a[n]=String(v)},a}};
const $=q=>made[q]||(made[q]=node());
function draw(){draws++;status();if(breaks)throw Error('drawing')}
const panel=()=>{};
const fetch=async(url,o)=>{asked.push([url,o]);const a=answer;if(a==='down')throw Error('no');
    return{status:a==='500'?500:200,json:async()=>{if(a==='text')throw Error('not JSON');return JSON.parse(JSON.stringify(a))}}};
"""

SERVER = """
const eq=(got,want,say)=>{if(JSON.stringify(got)!==JSON.stringify(want))throw Error(say+': '+JSON.stringify(got))};
const game=(id,n,more)=>Object.assign({id,live:true,frames:Array(n).fill({}),feed:[],cards:{},over:''},more);
const words=()=>$('#notice').hidden?'':$('#notice').textContent;
const see=()=>[words().slice(0,20),$('#table').classList.has('lost'),$('#live').disabled,$('#live').a['aria-pressed']];
const NONE={id:'',frames:[],feed:[],cards:{},live:false},CUT='Not live: lost the c';
const sleep=()=>new Promise(r=>setImmediate(r));
const pick=async v=>{$('#pick').onchange({target:{value:v}});await sleep()};
const lose=async()=>{answer='down';await poll();await poll()};
(async()=>{
    answer=game('a',3);await poll();eq([at,see()],[2,['',false,false,'true']],'following');
    for(const bad of ['down','500','text']){answer=bad;await poll();eq(see(),['',false,false,'true'],'one failure '+bad);
        await poll();eq(see(),[CUT,true,true,'false'],'two failures '+bad);
        const n=texts;await poll();eq(texts,n,'the same words are not written again');
        // nothing new in the answer, and Live works again
        answer=game('a',0);const d=draws;await poll();eq([see(),draws>d,G.frames.length],[['',false,false,'true'],true,3],'back '+bad);
        answer=bad;await poll();answer=game('a',0);await poll();answer=bad;await poll();eq(see()[0],'','not in a row');
        answer=game('a',0);await poll()}
    eq([...new Set(asked.map(x=>x[1].signal.aborted))],[false],'a try that can be given up, and was not');
    // the time is that of the last answer, also when it brought nothing new
    clock='2:00';answer=game('a',0);await poll();await lose();
    eq([words().includes('at 2:00.'),$('header').classList.has('told')],[true,true],'the last answer');
    answer=game('a',0);await poll();eq([$('#notice').hidden,$('header').classList.has('told')],[true,false],'hidden again');
    breaks=true;for(let i=0;i<2;i++){answer=game('a',1);await poll().catch(()=>{})}
    eq([see()[0],busy],['',false],'an error while drawing is not a failed try');breaks=false;
    // paused: the same step
    live=playing=false;at=1;answer='down';await poll();await poll();answer=game('a',2);await poll();
    eq([at,see()[0],see()[3]],[1,'','false'],'paused');live=playing=true;
    // the server is back with no game
    await lose();clock='3:00';answer=NONE;await poll();eq([see()[0],see().slice(1),G.frames.length,G.live],['Not live: the server',[false,true,'false'],7,false],'idle');
    await poll();eq([words().includes('at 2:00.'),see()[3]],[true,'false'],'idle until a game starts');
    answer=game('b',2);await poll();eq([G.id,at,see()],['b',1,['',false,false,'true']],'another game');
    // the score stays when the server stops, and goes with the next game
    answer=game('b',0,{live:false,over:'Finished.'});await poll();eq(see()[0],'Finished.','score');
    answer='down';await poll();await poll();eq(see()[0],'Finished. The viewer','score, then stopped');
    answer=NONE;await poll();eq(see()[0],'Finished.','the score stays with no game');
    answer=game('c',1);await poll();eq(see()[0],'','another game starts');
    answer=game('c',0,{over:'Done.'});await poll();answer=game('d',1,{over:undefined});await poll();
    eq([G.id,see()[0]],['d',''],'a game from disk says nothing of the last score');
    // picking another game forgets the last one: its score, its time and that no game was playing
    answer=game('d',0,{over:'Done.'});await poll();await lose();answer=NONE;await poll();
    answer='down';$('#pick').onchange({target:{value:'live'}});eq([words(),see()[3]],['','true'],'at once');
    await sleep();await poll();eq(words(),'Cannot reach the server. Trying to reconnect.','nothing received');
    await pick('live');answer=NONE;await poll();eq(see(),['',false,true,'false'],'no position, so no words');
    await poll();eq(see()[3],'false','still idle');
    // a restart too quick to be noticed: a live position, then a server with no game
    for(const failed of [0,1]){answer=game('e'+failed,2);await pick('live');
        if(failed){answer='down';await poll()}
        answer=NONE;await poll();eq(see(),['Not live: the server',false,true,'false'],'quick restart '+failed)}
    // a replay, then "Current game" or Start with no game yet
    const replay=game('r',3,{live:false,over:undefined});
    answer=replay;await pick('r');answer=NONE;await pick('live');eq(see(),['',false,true,'true'],'current game after a replay');
    answer=replay;await pick('r');answer=NONE;await $('#go').onclick();await poll();
    eq([want,words()],['live',''],'start after a replay');
    // the server is then lost before the first game: the replay on screen was never live
    await lose();eq(words(),'Cannot reach the server. Trying to reconnect.','lost after a replay');
    answer=NONE;await poll();eq(words(),'','back after a replay');
    // a finished game of this run, and a live game picked by its id, are positions received
    for(const[id,g]of [['live',game('f',2,{live:false})],['g',game('g',2)]]){
        answer=g;await pick(id);await lose();eq(see()[0],CUT,'lost '+id);answer=g;await poll()}
    // picked by its id and then gone: the page keeps asking
    await lose();answer=NONE;await poll();eq(see()[0],'Not live: the server','gone '+G.id);
    const n=asked.length;tick();await sleep();eq(asked.length,n+1,'still asking');
    // an answer for a game that is no longer wanted is dropped
    answer=game('g',0);await poll();answer=game('g',0,{over:'Old.'});const p=poll();want='x';await p;
    eq([see()[0],busy],['',false],'picked meanwhile');
    process.stdout.write('ok')})().catch(e=>{console.error(e.message);process.exit(1)});
"""


# what the title says as games come and go. `seen` is the title at each moment the page asks the server
TITLES = """
const eq=(got,want,say)=>{if(JSON.stringify(got)!==JSON.stringify(want))throw Error(say+': '+JSON.stringify(got))};
const game=(id,live,label)=>({id,live,label,frames:[{}],feed:[],cards:{},over:''});
const title=()=>$('#title').textContent,seen=[],push=asked.push.bind(asked);
asked.push=x=>{seen.push(title());return push(x)};
(async()=>{
    answer=game('a',true,'red vs auras');await poll();eq(title(),'Magic table','a game that is on');
    answer=game('a',false,'red vs auras');await poll();eq(title(),'red vs auras','the game is over');
    // the next game of a set has the same decks: the title must not wait for its second answer
    seen.length=0;answer=game('b',true,'red vs auras');await poll();eq(seen,['red vs auras','Magic table'],'the next game');
    answer='down';await poll();await poll();eq(title(),'Magic table','the server is gone');
    answer=game('c',false,'auras vs red');await poll();eq(title(),'auras vs red','a finished game');
    process.stdout.write('ok')})().catch(e=>{console.error(e.message);process.exit(1)});
"""


def frame(at, log=(), turn=1, active='Ada', phase='MAIN1', bf=None, **more):
    players = [dict(name=n, bf=(bf or {}).get(n, [])) for n in ('Ada', 'Ben')]
    return dict(
        more, at=at, turn=turn, active=active, phase=phase, players=players, stack=[], log=list(log)
    )


def said(who, pick, why, at, q=''):
    return dict(who=who, q=q, pick=pick, why=why, at=at)


def run(logs, feed=(), cards=(), **kw):
    """Actions for one frame a second, each holding the given log entries."""
    frames = [frame(i, l, **kw) for i, l in enumerate(logs)]
    return Page.call('actions', frames, list(feed), {c: {} for c in cards}, max(len(frames) - 1, 0))


def card(cost='', type='Instant', text=''):
    return dict(cost=cost, type=type, text=text)


def land(text, type='Land'):
    return card(type=type, text=text)


def seen(cards, log=(), name='Ada', **zones):
    """deckColors for one frame in which `name` has these names in these zones."""
    player = dict(name=name, hand=[], gy=[], ex=[], bf=[])
    for z, v in zones.items():
        player[z] = [dict(n=c) if isinstance(c, str) else c for c in v]
    return Page.call('deckColors', [dict(players=[player], log=list(log))], cards, name)


def rule(selector):
    """The declarations of the rule with exactly this selector."""
    found = re.findall(r'(?m)(?:^|\})%s\{([^}]*)\}' % re.escape(selector), HTML)
    if not found:
        raise AssertionError('no rule ' + selector)
    return ';'.join(found)


def color(name):
    root = re.search(r':root\{([^}]*)\}', HTML)[1]
    value = re.search(r'%s:#([0-9a-f]{6})\b' % re.escape(name), root)
    if not value:
        raise AssertionError('no color ' + name)
    return [int(value[1][i : i + 2], 16) for i in (0, 2, 4)]


def contrast(a, b):
    """The WCAG 2 contrast ratio of two colors."""

    def light(rgb):
        r, g, b = [
            v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4
            for v in rgb
        ]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    low, high = sorted((light(a), light(b)))
    return (high + 0.05) / (low + 0.05)


# draw() with everything around it stubbed, run on one G after another. Gives each half's background.
DRAW = """
const node = () => ({style:{}, dataset:{}, scrollTop:0, scrollHeight:0, setAttribute(){}, append(){}});
const nodes = {}, $ = q => nodes[q] || (nodes[q] = node()), el = node, document = {querySelectorAll: () => []};
let G, at = 0, playing = false, live = false, pin, foc, ids, lastLife = {};
const side = () => {}, happened = side, phases = side, fit = side, sync = side, hide = side, nice = side, drop = side, graph = side;
const status = side, mark = side, follow = side, move = side, stepping = () => false, openQuestion = () => null;
const shutHeap = side, drawHeap = side, waitShow = side, showEnd = side, atEnd = side;
const [games] = JSON.parse(SENT());
process.stdout.write(JSON.stringify(games.map(game => {
  G = game; draw(); return ['.me', '.them'].map(q => $(q).style.background);
})));
"""


# a page that keeps what draw() and list() write into it
PAGE = """
function node(tag) {
    return {tagName: tag.toUpperCase(), children: [], dataset: {}, style: {}, scrollTop: 0,
        scrollHeight: 0, own: '', parent: null,
        get textContent() { return this.own + this.children.map(c => c.textContent).join('') },
        set textContent(x) { this.own = String(x); this.children = [] },
        classList: {add() {}, remove() {}, toggle() {}},
        get lastChild() { return this.children[this.children.length - 1] },
        setAttribute() {}, getBoundingClientRect() { return {top: 0, bottom: 0} },
        append(...all) { for (const c of all) this.insertBefore(c, null) },
        insertBefore(c, ref) {
            c.remove(); c.parent = this;
            const i = ref ? this.children.indexOf(ref) : this.children.length;
            this.children.splice(i, 0, c) },
        remove() {
            if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1);
            this.parent = null }};
}
const nodes = {}, document = {createElement: node, querySelectorAll: () => [],
    querySelector: q => nodes[q] || (nodes[q] = node('div'))};
"""


def page_line(start):
    """The line of the page's script that begins so."""
    return re.search(r'(?m)^%s.*$' % re.escape(start), HTML)[0] + '\n'


def page_part(start, end):
    return re.search(r'(?s)\n(%s.*?)\n%s' % (re.escape(start), re.escape(end)), HTML)[1] + '\n'


# Linux takes at most 131,072 bytes for one argument, so a script goes to Node on standard input.
# What the script reads goes after it, as a function: that is hoisted, and the line numbers stay
# The run of all scenarios takes about 5 seconds, and three times that on a busy computer.
def node(code, sent=''):
    return subprocess.run(
        [NODE, '-'],
        input=f'{code}\nfunction SENT() {{ return {json.dumps(sent)} }}\n',
        capture_output=True,
        text=True,
        encoding='utf-8',
        timeout=90,
    )


def page_run(code, data):
    r = node(code, json.dumps(data))
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def turn(n, who):
    return f'Turn: Turn {n} ({who})'


def page_side_padding(half, narrow):
    """The left and right padding that the style rules give this half."""
    style = re.search(r'(?s)<style>(.*?)</style>', HTML)[1]
    media = r'(?m)^(.*?)@media\(max-width:(\d+)px\)\{(.*)\}$'
    wanted = {'.side': 1, '.side.' + half: 2}  # selector: how specific it is
    found = []
    for line in style.splitlines():
        m = re.match(media, line)
        if m:
            if not (narrow and m[2] == '860'):
                continue
            line = m[3]
        for selectors, body in re.findall(r'([^{}]+)\{([^{}]*)\}', line):
            for selector in selectors.split(','):
                if selector.strip() in wanted:
                    found.append((wanted[selector.strip()], len(found), body))
    left = right = None
    for _, _, body in sorted(found):
        for prop, value in re.findall(r'(padding[\w-]*):([^;]+)', body):
            v = value.split()
            if prop == 'padding':
                right, left = v[1 % len(v)], v[3 if len(v) > 3 else 1 % len(v)]
            elif prop == 'padding-inline':
                left, right = v[0], v[-1]
            elif prop == 'padding-left':
                left = v[0]
            elif prop == 'padding-right':
                right = v[0]
    return left, right


# the page under the app's policy in a headless browser, which makes no noise, and each sound rendered to numbers
IN_A_BROWSER = r"""
const http=require('http'),fs=require('fs'),crypto=require('crypto'),{spawn}=require('child_process');
const[,,shell,profile,file,policy]=process.argv,page=fs.readFileSync(file);
const script=/<script>([\s\S]*?)<\/script>/.exec(page.toString('latin1'))[1],hash=crypto.createHash('sha256').update(script,'latin1').digest('base64');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const asked=new Set(),side=(name,life)=>({name,life,lib:50,hand:[],gy:[],ex:[],bf:[]});
const picture=(log,life)=>({turn:1,phase:'MAIN1',active:'Ada',at:0,nlog:0,log,stack:[],players:[side('Ada',20),side('Ben',life)]});
const frames=[picture([],20)];
const server=http.createServer((req,res)=>{const u=new URL(req.url,'http://x');asked.add(u.pathname);
  const send=(type,body)=>{res.writeHead(200,{'Content-Type':type,'Content-Security-Policy':policy.replace("'sha256-'",`'sha256-${hash}'`)});res.end(body)};
  if(u.pathname=='/')return send('text/html; charset=utf-8',page);
  if(/^\/(ada|ben)\.svg$/.test(u.pathname))return send('image/svg+xml','<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"/>');
  const answers={'/games':[],'/options':{launch:false},'/game':{id:'g1',live:true,frames:frames.slice(+u.searchParams.get('from')),feed:[],cards:{},result:'',record:'',over:''}};
  if(answers[u.pathname]===undefined){res.writeHead(404);return res.end()}
  send('application/json',JSON.stringify(answers[u.pathname]))});
(async()=>{
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const child=spawn(shell,['--remote-debugging-pipe',`--user-data-dir=${profile}`,'--no-first-run','--mute-audio','--disable-background-networking',
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','about:blank'],{stdio:['ignore','ignore','ignore','pipe','pipe']});
let n=0,buf='';const waiting=new Map(),wrong=[];
child.stdio[4].on('data',d=>{buf+=d;let i;while((i=buf.indexOf('\0'))>=0){const m=JSON.parse(buf.slice(0,i));buf=buf.slice(i+1);
  if(m.id&&waiting.has(m.id)){const[ok,no]=waiting.get(m.id);waiting.delete(m.id);m.error?no(Error(m.error.message)):ok(m.result)}
  else if(m.method=='Runtime.exceptionThrown')wrong.push(m.params.exceptionDetails.text);
  // what the policy blocks is told here
  else if(m.method=='Log.entryAdded'&&m.params.entry.level=='error')wrong.push(m.params.entry.text)}});
const send=(method,params={},sessionId)=>new Promise((ok,no)=>{const id=++n;waiting.set(id,[ok,no]);child.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0')});
try{
const{targetId}=await send('Target.createTarget',{url:'about:blank'}),{sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
const cdp=(m,p)=>send(m,p,sessionId);await cdp('Runtime.enable');await cdp('Log.enable');
const run=async code=>{const r=await cdp('Runtime.evaluate',{expression:code,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception.description);return r.result.value};
const until=async code=>{for(let i=0;i<100;i++){if(await run(code).catch(()=>false))return;await sleep(100)}throw Error('never: '+code)};
await cdp('Page.navigate',{url:`http://127.0.0.1:${server.address().port}/`});
await until(`document.querySelector('#pos').value=='0'&&!document.querySelector('#sound').hidden`);
await run(`window.played=[];const made=tone;tone=(c,name,t)=>{played.push(name);made(c,name,t)}`);
// a real click, which the browser wants before it lets a page make a sound
const at=await run(`(()=>{const b=document.querySelector('#title').getBoundingClientRect();return[b.left+3,b.top+3]})()`);
for(const type of['mousePressed','mouseReleased'])await cdp('Input.dispatchMouseEvent',{type,x:at[0],y:at[1],button:'left',clickCount:1});
await until(`!!ears&&ears.state=='running'`);
frames.push(picture(['Turn: Turn 3 (Ben)','Add To Stack: Ben cast Shock targeting [Ben]'],18));
await until(`played.length>=2`).catch(()=>{});
// the chime, which a page without a seat never plays
await run(`ring(['turn'])`);
// how long each lasts, to its last sample that can be heard, and its loudest point
const render=list=>run(`(async()=>{const c=new OfflineAudioContext(1,44100,44100);for(const[name,t]of ${JSON.stringify(list)})made(c,name,t);
  const d=(await c.startRendering()).getChannelData(0);let top=0,end=0;d.forEach((x,i)=>{top=Math.max(top,Math.abs(x));if(Math.abs(x)>.001)end=i+1});return[end/44100,top]})()`);
const sounds={},together={};
for(const name of['mine','theirs','hurt','life','turn'])sounds[name]=await render([[name,0]]);
for(const spell of['mine','theirs'])for(const blow of['hurt','life'])together[spell+' '+blow]=await render([[spell,0],[blow,.15],['turn',.3]]);
process.stdout.write(JSON.stringify({wrong,played:await run('played'),asked:[...asked].sort(),sounds,together}))}
finally{try{await Promise.race([send('Browser.close'),sleep(3000)])}catch(e){}child.kill();server.closeAllConnections();server.close()}
})().catch(e=>{console.error(e);process.exit(1)});
"""


@unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 007 by hand')
class Page(unittest.TestCase):
    # spec 116
    def test_modes_with_targets(self):
        self.assertEqual(played()['modesWithTargets'], 'ok', played()['modesWithTargets'])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 076 by hand')
    def test_no_strip_without_a_seat(self):
        self.assertEqual(played()['noStrip'], 'ok')

    def test_damage_comes_off_the_toughness(self):
        def left(**card):
            return self.call('strength', card)

        self.assertEqual(left(pt='4/4', d=1), dict(power='4', toughness='3', hurt=1))
        self.assertEqual(left(pt='4/4'), dict(power='4', toughness='4', hurt=0))
        self.assertEqual(left(pt='2/2', d=3), dict(power='2', toughness='-1', hurt=3))
        self.assertEqual(left(pt='-1/4', d=4), dict(power='-1', toughness='0', hurt=4))
        # a power that is no number stays as it is, and nothing comes off a toughness that is none
        self.assertEqual(left(pt='*/4', d=1), dict(power='*', toughness='3', hurt=1))
        self.assertIsNone(left(pt='4/*', d=1))
        self.assertIsNone(left(d=1))
        self.assertIsNone(left(lo=3))

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 077 by hand')
    def test_the_card_shows_what_is_left(self):
        self.assertEqual(played()['leftOver'], 'ok')
        self.assertIn('font-weight:900', rule('.c .pt b'))
        red = re.search(r'color:#([0-9a-f]{6})', rule('.c .pt b'))[1]
        red = [int(red[i : i + 2], 16) for i in (0, 2, 4)]
        self.assertGreaterEqual(contrast(red, color('--card')), 4.5)
        self.assertGreater(red[0], 2 * max(red[1], red[2]), 'it is red')
        # every entry that names a damaged creature writes what is left, once
        bear = dict(id=1, name='Bear', mine=True, creature=True, power=4, toughness=4, damage=1, zone='Battlefield')
        ox = dict(id=2, name='Ox', mine=True, creature=True, power=2, toughness=2, zone='Battlefield')
        goblin = dict(id=3, name='Goblin', creature=True, power=3, toughness=3, damage=2, zone='Battlefield')

        def offered(*choices):
            question = dict(kind='priority', choices=[dict(id=f'#{i}', label='x', **c) for i, c in enumerate(choices)])
            view = dict(you=dict(name='Ada', battlefield=[bear, ox]), them=dict(name='Ben', battlefield=[goblin]), question=question)
            (entries,) = pure(('choices', view))
            return [(e['text'], e['hint']) for e in entries]

        self.assertEqual(
            offered(
                dict(kind='activate', card=bear, text='Grows'),
                dict(kind='activate', card=ox, text='Grows'),
                dict(kind='tap', card=bear, color='G'),
                dict(kind='tap', card=ox, color='G'),
                dict(kind='trigger', card=bear, text='Draw a card'),
                dict(kind='block', card=ox, other=3),
                dict(kind='block', card=bear, other=3),
                dict(kind='card', card=goblin),
                dict(kind='attack', card=bear),
            ),
            [
                ('Use Bear 4/3, 1 damage: Grows', ''),
                ('Use Ox: Grows', ''),
                ('Tap Bear 4/3, 1 damage for G', ''),
                ('Tap Ox for G', ''),
                ('Bear 4/3, 1 damage: Draw a card', ''),
                ('Ox 2/2 blocks Goblin 3/1, 2 damage', ''),
                ('Bear 4/3, 1 damage, blocks Goblin 3/1, 2 damage', ''),
                ("Goblin 3/1, 2 damage, Ben's", ''),
                ('Bear 4/3, 1 damage, attacks Ben', ''),
            ],
        )

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 077 by hand')
    def test_a_new_creature_has_a_sign(self):
        self.assertEqual(played()['sickSign'], 'ok')
        # at the size of the power, in both forms of a card, and the text a little paler
        size = lambda selector: re.search(r'font-size:(\d+px)', rule(selector))[1]
        self.assertEqual(size('.c .sk'), size('.c .pt'))
        self.assertEqual(size('.small .c .sk'), size('.small .c .pt'))
        pale = re.search(r'color:#([0-9a-f]{6})', rule('.c.sick .n,.c.sick .pt'))[1]
        pale = [int(pale[i : i + 2], 16) for i in (0, 2, 4)]
        self.assertGreater(contrast(color('--cink'), color('--card')), contrast(pale, color('--card')))
        self.assertGreaterEqual(contrast(pale, color('--card')), 4.5)

    def test_what_happened_between_two_pictures(self):
        def board(ada=(), ben=(), stack=(), ada_life=20, ben_life=20):
            players = [dict(name='Ada', life=ada_life, bf=list(ada)), dict(name='Ben', life=ben_life, bf=list(ben))]
            return dict(players=players, stack=[dict(n=n, by=by) for n, by in stack])

        def happened(before, after):
            return [(x['kind'], x['id'], x['name'], x['n']) for x in self.call('happenings', before, after)]

        def c(i, n='Bear', **more):
            return dict(i=i, n=n, pt='4/4', **more)

        first = board([c(1), c(2, 'Wall', d=1), dict(i=3, n='Mountain', l=1)], [c(4, 'Ox')], [('Shock', 'Ben')])
        self.assertEqual(happened(first, first), [])
        self.assertEqual(happened(None, first), [])
        self.assertEqual(happened(first, board([c(1), c(2, 'Wall'), dict(i=3, n='Mountain', l=1, t=1)], [c(4, 'Ox')], [('Shock', 'Ben')])), [], 'the turn ends')
        self.assertEqual(happened(board(), board([c(1)])), [('enter', 1, 'Bear', 0)])
        self.assertEqual(happened(board([c(1, d=1)]), board([c(1, d=3)])), [('hurt', 1, 'Bear', 2)])
        self.assertEqual(happened(board([c(1)]), board()), [('gone', 1, 'Bear', 0)])
        self.assertEqual(happened(board([dict(i=1, n='Mountain', l=1)]), board()), [], 'only a creature fades')
        self.assertEqual(happened(board(), board(ada_life=17)), [('life', 0, 'Ada', -3)])
        self.assertEqual(happened(board(), board(ben_life=23)), [('life', 0, 'Ben', 3)])
        self.assertEqual(happened(board(), board(stack=[('Shock', 'Ada')])), [('cast', 0, 'Shock', 0)])
        # a second of one name, on top: the new one is the first
        self.assertEqual(happened(board(stack=[('Shock', 'Ada')]), board(stack=[('Shock', 'Ada'), ('Shock', 'Ada')])), [('cast', 0, 'Shock', 0)])
        self.assertEqual(happened(board(stack=[('Bolt', 'Ben')]), board(stack=[('Shock', 'Ada'), ('Bolt', 'Ben')])), [('cast', 0, 'Shock', 0)])
        self.assertEqual(happened(board(stack=[('Shock', 'Ada')]), board()), [], 'it resolves')
        # a creature that changes sides has not left, and did not come
        self.assertEqual(happened(board([c(1)]), board(ben=[c(1)])), [])
        # several at once
        after = board([c(1, d=2), dict(i=3, n='Mountain', l=1), c(5, 'Elk')], [c(4, 'Ox')], [('Bolt', 'Ada'), ('Shock', 'Ben')], 17, 22)
        self.assertEqual(
            sorted(happened(first, after)),
            sorted([('hurt', 1, 'Bear', 2), ('enter', 5, 'Elk', 0), ('gone', 2, 'Wall', 0), ('life', 0, 'Ada', -3), ('life', 0, 'Ben', 2), ('cast', 0, 'Bolt', 0)]),
        )
        # a life total is matched by the player's name, not by the place
        turned = board(ada_life=17, ben_life=23)
        turned['players'].reverse()
        self.assertEqual(sorted(happened(board(ada_life=17, ben_life=23), turned)), [])
        # two players' spells of one name are two spells
        self.assertEqual(happened(board(stack=[('Shock', 'Ben')]), board(stack=[('Shock', 'Ada')])), [('cast', 0, 'Shock', 0)])
        # damage on what is no creature is not told
        jace = dict(i=8, n='Jace', lo=3)
        self.assertEqual(happened(board([jace]), board([dict(jace, d=2)])), [])
        # a face-down card has no name in a picture, and none is made up
        down = dict(i=7, n='', pt='2/2')
        self.assertEqual(happened(board(), board([down])), [('enter', 7, '', 0)])
        self.assertEqual(happened(board([down]), board()), [('gone', 7, '', 0)])
        # hands are not read
        secret = board()
        secret['players'][1]['hand'] = [dict(i=9, n='Secret')]
        self.assertEqual(happened(board(), secret), [])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 077 by hand')
    def test_a_movement_disturbs_nothing(self):
        got = played()
        for name in ('moves', 'replaced', 'ghost', 'slidIn', 'landSlides', 'plainCopy', 'outOfSight', 'disturbsNothing'):
            self.assertEqual(got[name], 'ok', name + ': ' + got[name])
        style = re.search(r'(?s)<style>(.*?)</style>', HTML)[1]
        # what moves moves by at most 6 pixels sideways, and only by what changes no box
        frames = dict(re.findall(r'@keyframes ([\w-]+)\{((?:[^{}]*\{[^{}]*\})*)\}', style))
        self.assertEqual(set(frames), {'drop', 'shake', 'big', 'grow', 'fade', 'rise', 'fly'})
        for name, body in frames.items():
            for declarations in re.findall(r'\{([^{}]*)\}', body):
                for prop in re.findall(r'(?:^|;)([\w-]+):', declarations):
                    self.assertIn(prop, ('translate', 'scale', 'opacity'), name)
        for x in re.findall(r'translate:(-?\d+)px', frames['shake']):
            self.assertLessEqual(abs(int(x)), 6)
        # nothing moves for longer than 600 milliseconds, and the layer takes no click. The name of whose turn
        # begins flies for 1.2 seconds (spec 085)
        self.assertEqual(set(re.findall(r'animation:(?!fly )\w+ ([\d.]+)s', style)), {'.6'})
        self.assertIn('pointer-events:none', rule('#fx'))
        self.assertIn('pointer-events:none', rule('.fx-in::after'))
        self.assertIn('position:fixed', rule('#fx'))
        # below the windows of choices
        depth = lambda selector: int(re.search(r'z-index:(\d+)', rule(selector))[1])
        for window in ('#ch.win,#taps', '#opts'):
            self.assertLess(depth('#fx'), depth(window))
        self.assertIn('overflow:hidden auto', rule('#table'))
        # each row of the table: what enters drops in with a gold edge, what is hurt or loses shakes
        self.assertIn('animation:drop', rule('.fx-in'))
        # no fade, or a picture would be see-through, and one animation, or a late picture would drop it again
        self.assertNotIn('opacity', frames['drop'])
        self.assertNotIn('.c.p.fx-in', HTML)
        for want in ('content:""', 'solid var(--gold)', 'animation:fade'):
            self.assertIn(want, rule('.fx-in::after'))
        self.assertIn('animation:shake', rule('.fx-hurt,.fx-shake'))
        for name in ('drop', 'shake'):
            self.assertRegex(frames[name], r'translate:(0 )?-?[1-9]')
        # a life total grows and is red or green, and so is its number
        self.assertIn('animation:big', rule('.fx-big'))
        self.assertIn('scale:1.3', frames['big'])
        self.assertIn('animation:rise', rule('#fx>.num'))
        for selector, name in (('.life.hit', '--hit'), ('#fx>.down', '--hit'), ('.life.up', '--up'), ('#fx>.gain', '--up')):
            self.assertIn(f'color:var({name})', rule(selector))
        self.assertGreater(color('--hit')[0], color('--hit')[1], 'red')
        self.assertGreater(color('--up')[1], color('--up')[0], 'green')
        # a spell's entry is lit and grows
        for want in ('background:#', 'animation:grow'):
            self.assertIn(want, rule('#table .st.fx-cast'))
        self.assertIn('scale:1.0', frames['grow'])
        # the copy is pale and fades, and shows no see-through picture
        for want in ('opacity:.45', 'animation:fade'):
            self.assertIn(want, rule('#fx>.ghost'))
        self.assertIn('visibility:hidden', rule('#fx>.ghost img'))

    def test_which_sounds_a_picture_makes(self):
        def picture(log=(), ada=20, ben=20, bf=(), gy=(), mine=(), buried_mine=()):
            players = [
                dict(name='Ada', life=ada, bf=list(mine), gy=list(buried_mine)),
                dict(name='Ben', life=ben, bf=list(bf), gy=list(gy)),
            ]
            return dict(players=players, log=list(log))

        def add(who, verb, what):
            return f'Add To Stack: {who} {verb} {what}'

        # The lines are those that Forge's engine wrote on a board set up by hand, as in Board.java, with Ben for
        # the board's Them. Its GameLogFormatter makes the Damage lines: a permanent has no 'combat', a player has
        still = picture()
        rows = [
            ('your spell', [add('Ada', 'cast', 'Shock targeting [Hill Giant (1)]')], {}, 'Ada', ['mine']),
            ('their spell', [add('Ben', 'cast', 'Opt')], {}, 'Ada', ['theirs']),
            ('two targets', [add('Ada', 'cast', 'Arc Trail targeting [Hill Giant (2)] [Ben]')], {}, 'Ada', ['mine']),
            ('an ability', [add('Ada', 'activated', 'Fanatical Firebrand targeting [Ben]')], {}, 'Ada', []),
            ('a trigger', [add('Ben', 'triggered', 'Soul Warden')], {}, 'Ada', []),
            ('cast in a name', [add('Ben', 'activated', 'Cast Out')], {}, 'Ada', []),
            ('a survivor', ['Damage: Fanatical Firebrand (1) deals 1 damage to Hill Giant (2).'], {}, 'Ada', ['hurt']),
            (
                'one that dies, in combat',
                [
                    'Damage: Hill Giant (1) deals 3 damage to Grizzly Bears (2).',
                    'Zone Change: Grizzly Bears (2) was put into Graveyard from Battlefield.',
                ],
                {},
                'Ada',
                ['hurt'],
            ),
            ('deathtouch', ['Damage: Typhoid Rats (1) deals 1 damage (Deathtouch) to Hill Giant (2).'], {}, 'Ada', ['hurt']),
            ('wither', ['Damage: Boggart Ram-Gang (1) deals 3 damage (As -1/-1 Counters) to Hill Giant (2).'], {}, 'Ada', ['hurt']),
            ('infect', ['Damage: Glistener Elf (1) deals 1 damage (As -1/-1 Counters) to Hill Giant (2).'], {}, 'Ada', ['hurt']),
            (
                'deathtouch and lifelink',
                ['Damage: Vampire Nighthawk (1) deals 2 damage (Deathtouch) to Hill Giant (2).', 'Life: Life: Ben 20 > 22'],
                dict(ben=22),
                'Ada',
                ['hurt'],
            ),
            ('redirected', ['Damage: Hill Giant (1) deals 3 damage to Palisade Giant (2).'], {}, 'Ada', ['hurt']),
            ('prevented', ['Replacement Effect: Protection from black'], {}, 'Ada', []),
            ('a token', ['Damage: Fanatical Firebrand (3) deals 1 damage to Goblin Token (2).'], {}, 'Ada', ['hurt']),
            (
                'brackets in a name',
                ['Damage: B.O.B. (Bevy of Beebles) (1) deals 1 damage to B.O.B. (Bevy of Beebles) (2).'],
                {},
                'Ada',
                ['hurt'],
            ),
            (
                "' to ' in a name",
                ['Damage: Tolsimir, Friend to Wolves (1) deals 1 damage to Tolsimir, Friend to Wolves (2).'],
                {},
                'Ada',
                ['hurt'],
            ),
            # two cards that are not real, in the engine's form
            ("a player's name in a card's", ["Damage: Hill Giant (1) deals 3 damage to Ada's Familiar (2)."], {}, 'Ada', ['hurt']),
            ('a card named as a player', ['Damage: Hill Giant (1) deals 3 damage to Ben (2).'], {}, 'Ada', ['hurt']),
            ('a face-down card', ['Damage: Hill Giant (2) deals 1 damage to Face-down card (H1).'], {}, 'Ada', ['hurt']),
            (
                'damage to you',
                ['Damage: Fanatical Firebrand (1) deals 1 non-combat damage to Ada.', 'Life: Life: Ada 20 > 19'],
                dict(ada=19),
                'Ada',
                ['life'],
            ),
            (
                'damage to them',
                ['Damage: Vampire Nighthawk (1) deals 2 combat damage to Ben.', 'Life: Life: Ben 20 > 18'],
                dict(ben=18),
                'Ada',
                ['life'],
            ),
            # infect takes no life, and names a player: no sound
            (
                'poison in combat',
                [
                    'Damage: Glistener Elf (1) deals 1 combat damage to Ben(as poison counters).',
                    'Damage: Ben receives 1 poison counter from Ada',
                ],
                {},
                'Ada',
                [],
            ),
            (
                'poison outside combat',
                ['Damage: Glistener Elf (1) deals 1 non-combat damage to Ada(as poison counters).'],
                {},
                'Ada',
                [],
            ),
            (
                'several at once',
                [
                    'Damage: Hill Giant (1) deals 2 damage to Grizzly Bears (2).',
                    'Damage: Hill Giant (1) deals 1 damage to Runeclaw Bear (3).',
                    'Damage: Hill Giant (1) deals 1 combat damage to Ada.',
                    'Life: Life: Ada 20 > 19',
                ],
                dict(ada=19),
                'Ada',
                ['life'],
            ),
            ('life paid', ['Life: Life: Ben 20 > 17'], dict(ben=17), 'Ada', ['life']),
            ('life gained', ['Life: Life: Ben 20 > 22'], dict(ben=22), 'Ada', []),
            ("a name in a card's", [add('Ben', 'cast', "Ada's Familiar")], {}, 'Ada', ['theirs']),
            ('your turn', [turn(3, 'Ada')], {}, 'Ada', ['turn']),
            ('an extra turn of yours', [turn(3, 'Ada'), turn(4, 'Ada')], {}, 'Ada', ['turn']),
            ("another's turn", [turn(2, 'Ben')], {}, 'Ada', []),
            ('over in the same picture', [turn(3, 'Ada'), turn(4, 'Ben')], {}, 'Ada', []),
            ('without a seat', [turn(3, 'Ada'), add('Ada', 'cast', 'Opt')], {}, '', ['theirs']),
            # one entry of two lines, as SeatViewTest.openLinesAreTold writes a spell with a mode
            ('a spell with a mode', [add('Ada', 'cast', 'Three Steps Ahead\n• Counter target spell.')], {}, 'Ada', ['mine']),
            # made up, to be unreadable
            ('lines it cannot read', ['Damage: something', 'Add To Stack: cast Duress', 'Turn: soon', ''], {}, 'Ada', []),
            ('nothing new', [], {}, 'Ada', []),
        ]
        got = pure(*[('sounds', still, picture(log, **life), me) for _, log, life, me, _ in rows])
        for (name, _, _, _, want), have in zip(rows, got):
            self.assertEqual(have, want, name)
        # A planeswalker, which Forge writes no damage line for. Its card in a picture is as Duel.spectate wrote it, and
        # a card in a graveyard keeps its number
        def jace(loyalty, i=1, **more):
            return dict(i=i, n='Jace Beleren', lo=loyalty, **more)

        def chandra(loyalty):
            return dict(i=3, n='Chandra, Torch of Defiance', lo=loyalty)

        buried = [dict(i=1, n='Jace Beleren')]
        use = add('Ben', 'activated', 'Jace Beleren')
        walkers = [
            ('hit and alive', [jace(4)], dict(bf=[jace(2)]), [], ['hurt']),
            ('hit and dead', [jace(2)], dict(gy=buried), [], ['hurt']),
            ('a token that is gone', [jace(3, k=1)], {}, [], ['hurt']),
            ('ability used', [jace(4)], dict(bf=[jace(3)]), [use], []),
            ('ability used, to the graveyard', [jace(1)], dict(gy=buried), [use], []),
            ('ability with a target', [chandra(4)], dict(bf=[chandra(1)]), [add('Ben', 'activated', 'Chandra, Torch of Defiance targeting [Hill Giant (2)]')], []),
            ('back to a hand', [jace(4)], {}, [], []),
            ('loyalty up', [jace(4)], dict(bf=[jace(6)]), [], []),
            ('the same loyalty', [jace(4)], dict(bf=[jace(4)]), [], []),
            ('one used its ability, the other was hit', [jace(4), chandra(4)], dict(bf=[jace(3), chandra(2)]), [use], ['hurt']),
            ('a new one', [], dict(bf=[jace(3)]), [], []),
            ("a creature's ability that names it", [jace(4)], dict(bf=[jace(3)]), [add('Ada', 'activated', 'Fanatical Firebrand targeting [Jace Beleren (1)]')], ['hurt']),
            ('a longer name is another', [dict(i=1, n='Jace', lo=4)], dict(bf=[dict(i=1, n='Jace', lo=3)]), [use], ['hurt']),
            ('a creature that dies has no loyalty', [dict(i=1, n='Ox', pt='2/2')], dict(gy=[dict(i=1, n='Ox')]), [], []),
        ]
        got = pure(*[('sounds', picture(bf=bf), picture(log, **after), 'Ada') for _, bf, after, log, _ in walkers])
        for (name, _, _, _, want), have in zip(walkers, got):
            self.assertEqual(have, want, name)
        # on either side of the table, among other cards, and also when it has changed sides
        sides = [
            ("one of Ada's that is hit", dict(mine=[jace(4)]), dict(mine=[jace(2)]), ['hurt']),
            ("one of Ada's that dies", dict(mine=[jace(2)]), dict(buried_mine=buried), ['hurt']),
            ('back to a hand, past another card in a graveyard', dict(bf=[jace(4)]), dict(gy=[dict(i=7, n='Ox')]), []),
            ('one that changes sides and is hit', dict(mine=[jace(4)]), dict(bf=[jace(2)]), ['hurt']),
        ]
        got = pure(*[('sounds', picture(**was), picture(**now), 'Ada') for _, was, now, _ in sides])
        for (name, _, _, want), have in zip(sides, got):
            self.assertEqual(have, want, name)
        # life goes before the hit
        got = pure(('sounds', picture(bf=[jace(4)]), picture(ben=18, bf=[jace(2)]), 'Ada'))
        self.assertEqual(got, [['life']])
        # the first picture of a page has none before it
        first = picture([add('Ben', 'cast', 'Opt'), turn(1, 'Ada')])
        self.assertEqual(pure(('sounds', None, first, 'Ada')), [[]])

    def test_one_sound_at_a_time(self):
        spells = ['Add To Stack: Ben cast Opt', 'Add To Stack: Ada cast Opt', 'Add To Stack: Ben cast Shock']
        hits = [f'Damage: Shock (3) deals 2 damage to Grizzly Bears ({i}).' for i in range(4)]
        players = [dict(name=n, life=20, bf=[], gy=[]) for n in ('Ada', 'Ben')]
        lost = [dict(players[0]), dict(players[1], life=18)]
        before = dict(players=players, log=[])
        two = dict(players=players, log=spells + hits)
        three = dict(players=players, log=[turn(3, 'Ada')] + spells + hits)
        both = dict(players=lost, log=spells + hits)
        got = pure(*[('sounds', before, after, 'Ada') for after in (two, three, both)])
        # theirs goes before mine, and life before hurt
        self.assertEqual(got, [['theirs', 'hurt'], ['theirs', 'hurt', 'turn'], ['theirs', 'life']])
        self.assertEqual(played()['soundOrder'], 'ok', played()['soundOrder'])
        self.assertEqual(played()['soundsPlayed'], 'ok', played()['soundsPlayed'])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 078 by hand')
    def test_when_it_is_quiet(self):
        self.assertEqual(played()['soundQuiet'], 'ok', played()['soundQuiet'])
        # a page in the background plays too
        self.assertNotRegex(HTML, r'visibilityState|visibilitychange|document\.hidden')

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 078 by hand')
    def test_the_sound_button(self):
        self.assertEqual(played()['soundButton'], 'ok', played()['soundButton'])
        # at the top
        self.assertRegex(HTML, r'<header>.*<button id="sound" type="button"[^>]*\shidden>.*</header>')

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 078 by hand')
    def test_no_sound_is_no_error(self):
        self.assertEqual(played()['soundNoError'], 'ok', played()['soundNoError'])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 078 by hand')
    def test_sounds_need_no_file(self):
        self.assertEqual(played()['soundRequests'], 'ok', played()['soundRequests'])
        self.assertNotRegex(HTML, r'new Audio\(|<audio|decodeAudioData|data:audio|\.(mp3|ogg|wav|m4a)\b')
        with open(os.path.join(ROOT, 'app/src/main/java/com/dnabusleyllc/magictable/app/Web.java')) as f:
            java = f.read()
        # the app's policy, as it is: no source for media
        start = java.index('"default-src')
        policy = ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', java[start : java.index(');', start)]))
        hole = "'sha256-'"
        self.assertEqual(
            policy,
            f"default-src 'none'; script-src {hole}; style-src 'unsafe-inline';"
            " img-src 'self' data:; connect-src 'self'; base-uri 'none';"
            " form-action 'none'; frame-ancestors 'none'",
        )
        if not SHELL:
            self.skipTest('no headless shell: the sounds were not made in a browser')
        with tempfile.TemporaryDirectory() as folder:
            script = os.path.join(folder, 'sounds.js')
            with open(script, 'w', encoding='utf-8') as f:
                f.write(IN_A_BROWSER)
            page = os.path.join(ROOT, 'viewer.html')
            profile = os.path.join(folder, 'profile')
            r = subprocess.run(
                [NODE, script, SHELL, profile, page, policy],
                capture_output=True,
                text=True,
                encoding='utf-8',
                timeout=60,
            )
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got['wrong'], [])
        self.assertEqual(got['played'], ['theirs', 'life', 'turn'])
        self.assertEqual(got['asked'], ['/', '/ada.svg', '/ben.svg', '/game', '/games', '/options'])
        self.assertEqual(set(got['sounds']), {'mine', 'theirs', 'hurt', 'life', 'turn'})
        for name, (seconds, loudest) in {**got['sounds'], **got['together']}.items():
            with self.subTest(name):
                # together they start 150 milliseconds apart
                longest = 0.7 if name in got['together'] else 0.4
                self.assertTrue(0.05 < seconds <= longest, seconds)
                self.assertTrue(0.03 < loudest <= 0.25, loudest)
        if os.environ.get('MAGIC_TABLE_SHOW_SOUNDS'):
            print(got['sounds'], got['together'])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 077 by hand')
    def test_when_nothing_moves(self):
        got = played()
        for name in ('still', 'skipped', 'anotherGame', 'lastBlow'):
            self.assertEqual(got[name], 'ok', name + ': ' + got[name])
        # also not what is drawn before or after an element
        less = re.search(r'@media\(prefers-reduced-motion:reduce\)\{([^{}]*)\{([^{}]*)\}\}', HTML)
        self.assertLessEqual({'*', '*::before', '*::after'}, {x.strip() for x in less[1].split(',')})
        self.assertIn('animation:none!important', less[2])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 075 by hand')
    def test_what_a_card_wears(self):
        def c(i, on=0, **more):
            return dict(more, i=i, n=f'c{i}', **({'on': on} if on else {}))

        ada = dict(name='Ada', bf=[c(1, pt='2/2'), c(2, on=1), c(3, on=2), c(4, l=1), c(5, on=4), c(6), c(7, on=99), c(8, lo=3), c(14, on=8), c(9, l=1, pt='1/1'), c(10, on=9)])
        ben = dict(name='Ben', bf=[c(11, on=1), c(12, pt='1/1'), c(13, on=12), c(15, on=16), c(16, on=15)])
        both = [ada, ben]
        worn = lambda who: {k: [x['i'] for x in v] for k, v in pure(['wearing', who, both])[0].items()}
        # on a creature, of both players in the order of the battlefield, a card on a card, on a planeswalker
        # and on a land that is a creature. Not on a bare land, not on what is not there, not on each other
        self.assertEqual(worn(ada), {'1': [2, 11], '2': [3], '8': [14], '9': [10]})
        self.assertEqual(worn(ben), {'12': [13]})
        # on a card that is itself on a bare land: that one has a card of its own
        ada['bf'].append(c(17, on=5))
        self.assertEqual(worn(ada)['5'], [17])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 075 by hand')
    def test_a_copy_says_what_it_is_now(self):
        printed = {'Spider': dict(cost='{2}{U}{B}', type='Creature', text='Printed.')}
        now = {'as': 'Emeritus', 'type': 'Creature - Wizard', 'text': 'Flying\\nCARDNAME draws.'}
        # a view leaves out an empty `as`
        spell = {'type': 'Instant', 'text': 'Draw.'}
        got = pure(['textOf', dict(n='Spider', now=now), printed], ['textOf', dict(n='Spider', now=spell), printed], ['textOf', dict(n='Spider'), printed], ['textOf', dict(n='constructor'), printed], ['pictured', dict(you=dict(name='Ada', battlefield=[dict(id=1, name='Spider', now=now, attachedTo=2)], exile=[dict(id=3, name='Spider', now=spell)]), them=dict(name='Ben'))])
        self.assertEqual(got[0], {'name': 'Spider', 'as': 'Emeritus', 'cost': '{2}{U}{B}', 'type': 'Creature - Wizard', 'text': 'Flying\nSpider draws.'})
        self.assertEqual(got[1], {'name': 'Spider', 'as': '', 'cost': '', 'type': 'Instant', 'text': 'Draw.'})
        self.assertEqual(got[2], {'name': 'Spider', 'as': '', 'cost': '{2}{U}{B}', 'type': 'Creature', 'text': 'Printed.'})
        self.assertEqual(got[3], {'name': 'constructor', 'as': '', 'cost': '', 'type': '', 'text': ''})
        # two copies of one name are two choices where they are not alike
        other = dict(now, text='Trample')
        for second, count in ((now, 1), (other, 2)):
            v = view('attack', [offer(i, 'attack', 'Spider', 'Battlefield', creature=True) for i in ('#0', '#1')])
            for c, what in zip(v['question']['choices'], (now, second)):
                c['card']['now'] = what
            self.assertEqual(len(pure(['choices', v])[0]), count, second)
        side = got[4]['players'][0]
        self.assertEqual((side['bf'][0]['now'], side['bf'][0]['on'], side['ex'][0]['now']), (now, 2, spell))
        self.assertEqual(played()['copyBox'], 'ok', played()['copyBox'])

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 075 by hand')
    def test_a_pile_has_the_whole_text(self):
        texts = {'Shock': dict(cost='{R}', type='Instant', text='One.\\nTwo.')}
        got = pure(['pile', [dict(i=1, n='Shock'), dict(i=0, n=''), dict(i=2, n='Shock')], texts])[0]
        shock = {'name': 'Shock', 'as': '', 'cost': '{R}', 'type': 'Instant', 'text': 'One.\nTwo.'}
        # equal cards are not put together, and a face-down card has nothing but those words
        self.assertEqual(got, [shock, {'name': 'A face-down card', 'as': '', 'cost': '', 'type': '', 'text': ''}, shock])
        self.assertEqual(played()['pileWindow'], 'ok', played()['pileWindow'])
        self.assertIn('max-height:84vh;overflow:auto', rule('#heap>div'))
        # the title and Close stay in sight over the rows of a long pile
        self.assertIn('scroll-padding-top:72px', rule('#heap>div'))
        for want in ('position:sticky', 'top:0', 'background:var(--bg)'):
            self.assertIn(want, rule('#heap h1'))

    @unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 075 by hand')
    def test_an_older_replay_looks_as_before(self):
        self.assertEqual(played()['olderReplay'], 'ok', played()['olderReplay'])

    def names_of(self, all, mine=(), about=None):
        return dict(all=sorted(all), mine=sorted(mine), about=about or ['Land'] * len(all))

    def test_find_a_card_name(self):
        names = self.names_of(
            ['Barad-d\u00fbr', 'Hallowed Fountain', 'Barn Owl', 'Scalding Tarn', 'Starnheim', 'Tarn']
            + ['Tarnished Citadel', "Urza's Saga"]
        )

        def find(typed, shown=(), of=names):
            return pure(('findNames', typed, of, list(shown)))[0]

        self.assertEqual(pure(('plainName', "  Lim-D\u00fbl's  Vault! ")), ['lim duls vault'])
        self.assertEqual(find('barad dur'), ['Barad-d\u00fbr'])
        self.assertEqual(find('urzas saga'), ["Urza's Saga"])
        self.assertEqual(find('foun hal'), ['Hallowed Fountain'])
        self.assertEqual(find('ountai'), ['Hallowed Fountain'])
        self.assertEqual(find('halowed fontain'), ['Hallowed Fountain'])
        # one name for each group, in the order of the groups
        want = ['Tarn', 'Tarnished Citadel', 'Scalding Tarn', 'Starnheim', 'Barn Owl']
        self.assertEqual(find('tarn'), want)
        # in a group: shown, then of the own deck, then the others, each in alphabetical order
        caves = self.names_of([f'Cave {x}' for x in 'ABCDEFGHIJ'], ['Cave H', 'Cave D'])
        want = [f'Cave {x}' for x in 'JDHABCEF']
        self.assertEqual(find('cave', ['Cave J'], caves), want)
        self.assertEqual(find('', ['Cave J', 'Nothing'], caves), ['Cave J', 'Cave D', 'Cave H'])
        self.assertEqual(find('?!', ['Cave J'], caves), [])
        # a better group stands before one that is shown: each pair is against the order of the alphabet
        self.assertEqual(find('tarn', ['Barn Owl'])[0], 'Tarn')
        self.assertEqual(find('tarn', ['Tarnished Citadel'])[:2], ['Tarn', 'Tarnished Citadel'])
        inside = self.names_of(['Astarn', 'Scalding Tarn'])
        self.assertEqual(find('tarn', (), inside), ['Scalding Tarn', 'Astarn'])
        # fewer mistakes stand first
        wrong = self.names_of(['Lamtorn Shed', 'Lantirn'])
        self.assertEqual(find('lantern', (), wrong), ['Lantirn', 'Lamtorn Shed'])

    def test_a_name_that_is_nearly_right(self):
        names = self.names_of(['Reef', 'Shark', 'Fountain'])

        def find(typed):
            return pure(('findNames', typed, names, []))[0]

        # words of 4 and 5 letters: one letter wrong, missing, too many, or two that changed places
        for typed in ('reaf', 'shzrk', 'shrk', 'reeef', 'shrak', 'eref'):
            self.assertTrue(find(typed), typed)
        for typed in ('rzaf', 'shzzk', 'shk', 'zhrak', 'rzzef'):
            self.assertEqual(find(typed), [], typed)
        # longer words: two
        for typed in ('fzuntain', 'funtain', 'foountain', 'fuontain', 'fzuntzin', 'funtin'):
            self.assertEqual(find(typed), ['Fountain'], typed)
        for typed in ('fzuntzzn', 'fntin', 'fooountainn'):
            self.assertEqual(find(typed), [], typed)

    def test_a_card_by_its_description(self):
        def reef(name, colors, creature):
            text = f'{{T}}: Add mana.\n{name} becomes a 4/4 {creature} creature. It\'s still a land.'
            return name, f'Land\n{colors}\n{text}'

        cards = dict(
            [
                reef('Restless Reef', 'blue black', 'blue and black Shark'),
                reef('Restless Spire', 'blue red', 'blue and red Elemental'),
                reef('Restless Cottage', 'black green', 'black and green Horror'),
                ('Darkslick Shores', 'Land\nblue black\n{T}: Add {U} or {B}.'),
                ('Shark Typhoon', 'Enchantment\nblue\nCycling {X}{1}{U}'),
            ]
            + [(f'Cave {x}', 'Land\n{T}: Add {C}.') for x in 'ABCDEFGHIJKL']
        )
        names = self.names_of(cards, about=[cards[n] for n in sorted(cards)])
        want = dict(names=['Restless Reef'], count=1)
        for typed in ('shark land', 'that black blue land that can become a 4/4 shark'):
            self.assertEqual(pure(('describedNames', typed, names, [])), [want], typed)
        for typed in ('shark zebra', 'that can become a', ''):
            got = pure(('describedNames', typed, names, []))
            self.assertEqual(got, [dict(names=[], count=0)], typed)
        # an s at the end of a long word does not matter
        self.assertEqual(pure(('describedNames', 'sharks creatures', names, [])), [want])
        got = pure(('describedNames', 'add land', names, ['Cave L']))[0]
        self.assertEqual(got['count'], 16)
        self.assertEqual(got['names'], ['Cave L'] + [f'Cave {x}' for x in 'ABCDEFG'])
        # a word of four letters keeps its s
        ties = self.names_of(['Bow', 'Rope'], about=['Artifact\nIt is a tie.', 'Artifact\nIt ties.'])
        got = pure(('describedNames', 'ties', ties, []))
        self.assertEqual(got, [dict(names=['Rope'], count=1)])
        # a word of five letters loses it
        ties = self.names_of(['Bow', 'Rope'], about=['Artifact\nA boar.', 'Artifact\nA bear.'])
        got = pure(('describedNames', 'boars', ties, []))
        self.assertEqual(got, [dict(names=['Bow'], count=1)])
        # 4/4 is one word, so two fours are not it
        fours = self.names_of(
            ['Bolt', 'Giant'], about=['Instant\nDeals 4 damage to 4 things.', 'Creature\n4/4\nReach']
        )
        got = pure(('describedNames', '4/4', fours, []))
        self.assertEqual(got, [dict(names=['Giant'], count=1)])

    def test_how_many_cards_fit(self):
        def got(typed, cards):
            names = self.names_of(list(cards), about=[cards[n] for n in sorted(cards)])
            r = pure(('nameLines', typed, names, [], 'Ben'))[0]
            return [x['name'] for x in r['lines']], r['count']

        # fewer than nine fit the description, and the names that were found leave room for two
        cards = {f'Cave {x}': 'Land' for x in 'ABCDEF'}
        cards.update({n: 'Creature\nAn avenger.' for n in ('Gnoll', 'Ibex', 'Lynx')})
        found = [f'Cave {x}' for x in 'ABCDEF']
        self.assertEqual(got('ave', cards), (found + ['Gnoll', 'Ibex'], 3))
        # two words search the descriptions also when eight names were found
        cards = {f'Sea Cave {x}': 'Land' for x in 'ABCDEFGH'}
        cards['Gnoll'] = 'Creature\nIt lives in a sea cave.'
        self.assertEqual(got('sea cave', cards), ([f'Sea Cave {x}' for x in 'ABCDEFGH'], 9))

    def test_the_line_of_rules_text(self):
        about = ['Creature Fish\n4/4\nblue black\nIt swims.', 'Land\nblue\nTap for blue.']
        names = self.names_of(['Angler', 'Cove'], about=about)

        def lines(typed):
            return pure(('nameLines', typed, names, [], 'Ben'))[0]['lines']

        # never the line of the colors or of the size, also when it has the word
        want = [dict(name='Angler', note=''), dict(name='Cove', note='Tap for blue.')]
        self.assertEqual(lines('blue'), want)
        self.assertEqual(lines('4/4'), [dict(name='Angler', note='')])

    @staticmethod
    def call(name, *args):
        block = re.search(r'(?s)// pure:start\n(.*?)// pure:end', HTML)[1]
        r = node(block + RUN, json.dumps([name, args]))
        if r.returncode:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)

    def test_a_life_total_is_told_once(self):
        def view(turn, ada, ben):
            you, them = dict(name='Ada', life=ada), dict(name='Ben', life=ben)
            return dict(turn=turn, yourTurn=True, you=you, them=them)

        def went(who, a, b):
            return '= %s went from %d to %d life' % (who, a, b)

        def told(was, now, mine, his):
            lines = mine if his is None else [*mine, 'Turn: Turn 3 (Ben)', *his]
            before, after = view(2, *was), view(4 if his is not None else 2, *now)
            return self.call('goldLine', before, after, 'pass', lines, {'3': "Ben's turn 2"})

        cast, hit = 'Ben cast Gray Ogre', 'Ben attacked Ada with Goblin Guide'
        # hit at the end of your turn, and again in Ben's: what the line shows of it is not all
        self.assertEqual(
            told((17, 20), (13, 20), [went('Ada', 17, 15)], [cast, hit, went('Ada', 15, 13)]),
            [cast + '.', hit + '.', 'Your life went from 17 to 13.'],
        )
        # your own card cost you life, before Ben's turn
        self.assertEqual(
            told((20, 20), (16, 20), [went('Ada', 20, 18)], [cast, went('Ada', 18, 16)]),
            [cast + '.', 'Your life went from 20 to 16.'],
        )
        # gained and lost, both shown: the steps tell it all
        self.assertEqual(
            told((17, 20), (15, 20), [], [went('Ada', 17, 19), went('Ada', 19, 15)]),
            ['You went from 17 to 19 life.', 'You went from 19 to 15 life.'],
        )
        # gained and lost, and the first step is not among the last three
        self.assertEqual(
            told((17, 20), (15, 20), [], [went('Ada', 17, 19), cast, hit, went('Ada', 19, 15)]),
            [cast + '.', hit + '.', 'Your life went from 17 to 15.'],
        )
        # both players: Ben's is covered, yours is not
        self.assertEqual(
            told((17, 20), (13, 18), [went('Ada', 17, 15)], [went('Ben', 20, 18), went('Ada', 15, 13)]),
            ['Ben went from 20 to 18 life.', 'Your life went from 17 to 13.'],
        )
        # and the other way round
        self.assertEqual(
            told((17, 20), (13, 15), [went('Ben', 20, 18)], [went('Ben', 18, 15), went('Ada', 17, 13)]),
            ["Ben's life went from 20 to 15.", 'You went from 17 to 13 life.'],
        )
        # nothing but the total
        self.assertEqual(
            told((17, 20), (15, 20), [went('Ada', 17, 15)], None), ['Your life went from 17 to 15.']
        )

    def test_deck_sentences(self):
        def said(format, **more):
            answer = dict(error='', usable=True, deck=60, sideboard=15, commander=0, problems=[])
            return pure(['checked', dict(answer, **more), format])[0]

        wrong = [dict(line=0, text='x')]
        self.assertEqual(said('Standard', error='Pick a format.'), 'Pick a format.')
        self.assertEqual(pure(['checked', dict(error='Nope.'), 'Standard']), ['Nope.'])
        self.assertEqual(said('Standard'), 'This deck fits Standard. Deck 60, sideboard 15.')
        self.assertEqual(
            said('Standard', problems=wrong, deck=58, sideboard=0),
            'This deck does not fit Standard yet. Deck 58, sideboard 0.',
        )
        self.assertEqual(
            said('Standard', usable=False, problems=wrong), 'Some lines could not be read.'
        )
        self.assertEqual(said('Any cards'), 'This deck can be played. Deck 60, sideboard 15.')
        self.assertEqual(
            said('Any cards', problems=wrong),
            'This deck cannot be played yet. Deck 60, sideboard 15.',
        )
        for name in ('Brawl', 'Commander'):
            self.assertEqual(
                said(name, commander=1, deck=99, sideboard=0),
                f'This deck fits {name}. Commander 1, deck 99.',
            )
        self.assertEqual(
            said('Standard', id='mine/standard/Burn'),
            'Saved. This deck fits Standard. Deck 60, sideboard 15.',
        )
        self.assertEqual(
            pure(
                ['problem', dict(line=3, text='Black Lotus is banned in Commander')],
                ['problem', dict(line=0, text='The deck should have at least 60 cards')],
            ),
            ['Line 3: Black Lotus is banned in Commander', 'The deck should have at least 60 cards'],
        )

    def test_fan_content_note(self):
        note = (
            'Magic Table is unofficial Fan Content permitted under the Fan Content Policy. Not'
            ' approved/endorsed by Wizards. Portions of the materials used are property of Wizards'
            ' of the Coast. ©Wizards of the Coast LLC.'
        )
        with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
            readme = ' '.join(line.lstrip('> ') for line in f.read().split('\n'))
        self.assertIn(note, readme)
        # below "What happened", and hidden until an answer has pictures
        self.assertRegex(
            HTML,
            r'<h2>What happened</h2><div class="sc" id="acts" tabindex="0"></div></section>'
            r'<p id="note" hidden><span>%s</span><span>Card pictures from Scryfall</span></p>'
            % re.escape(note),
        )

    def test_thought_clears_with_the_turn(self):
        frames = [frame(i) for i in range(4)] + [frame(4, turn=2, active='Ben')]
        feed = [said('Ada', 'end the turn', 'nothing left', 3.5)]
        self.assertEqual(self.call('frameOf', frames, feed[0]), 3)
        self.assertEqual(self.call('frameOf', frames, dict(at=-1)), 0)
        self.assertEqual(self.call('thought', frames, feed, 2, 'Ada'), '')
        self.assertEqual(self.call('thought', frames, feed, 3, 'Ada'), 'nothing left')
        self.assertEqual(self.call('thought', frames, feed, 4, 'Ada'), '')

    def test_thought_latest_per_pilot(self):
        frames = [frame(0), frame(1), frame(2)]
        feed = [
            said('Ada', 'a', 'first', 0.1),
            said('Ben', 'b', 'his own', 0.2),
            said('Ada', 'c', 'second', 1.1),
            said('Ada', 'd', '', 1.2),
            said('Ada', 'e', 'you', 1.3),
        ]
        self.assertEqual(self.call('thought', frames, feed, 2, 'Ada'), 'second')
        self.assertEqual(self.call('thought', frames, feed, 0, 'Ada'), 'first')
        self.assertEqual(self.call('thought', frames, feed, 2, 'Ben'), 'his own')
        for f in ([said('Ada', 'a', '', 0)], [said('Ada', 'a', 'you', 0)], []):
            self.assertEqual(self.call('thought', frames, f, 2, 'Ada'), '')

    def test_every_kind_of_line(self):
        rows = [
            ('Add To Stack: {p} cast X targeting [Y (12)]', '{p} cast X -> Y'),
            ('Add To Stack: {p} cast X', '{p} cast X'),
            ('Add To Stack: {p} activated X targeting [Y (12)]', '{p} used X -> Y'),
            ('Add To Stack: {p} triggered X targeting [Y (12)]', "{p}'s X triggered at Y."),
            ('Land: {p} played X (24)', '{p} played X'),
            (
                'Combat: {p} assigned X (1) and Y (2) to attack {o}.',
                '{p} attacked {o} with X and Y',
            ),
            ('Combat: {p} assigned X (1) to block Y (2).', '{p} blocked Y with X'),
            ('Discard: {p} discards X (7).', '{p} discarded X'),
            ('Mulligan: {p} has kept a hand of 7 cards', '{p} kept 7 cards'),
            ('Mulligan: {p} has mulliganed down to 6 cards.', '{p} mulliganed to 6 cards'),
        ]
        logs, want = [], []
        for p, o in (('Ada', 'Ben'), ('Ben', 'Ada')):
            for line, text in rows:
                logs.append(line.format(p=p, o=o))
                want.append((p, text.format(p=p, o=o)))
        got = run([logs])
        self.assertEqual([(a['who'], a['text']) for a in got], want)
        self.assertEqual([a['key'] for a in got[:3]], ['0:0', '0:1', '0:2'])
        # one entry, several lines, and names with commas
        got = run(
            [
                [
                    "Combat: Ada didn't block Z (3).\nAda assigned Tomik, Izzet Sparkmage (6) and "
                    'Y (4) to block Chandra, Torch of Defiance (9).'
                ]
            ]
        )
        self.assertEqual(
            [a['text'] for a in got],
            ['Ada blocked Chandra, Torch of Defiance with Tomik, Izzet Sparkmage and Y'],
        )

    def test_spell_and_target_are_one_line(self):
        feed = [
            said('Ada', 'cast Plasma Bolt {R}', 'kill it', 0.5),
            said(
                'Ada',
                'Ben',
                'go face',
                0.9,
                q='TARGET for Plasma Bolt: CARDNAME deals 2 damage to any target.',
            ),
        ]
        got = run([[], ['Add To Stack: Ada cast Plasma Bolt targeting [Ben]']], feed)
        self.assertEqual([a['text'] for a in got], ['Ada cast Plasma Bolt -> Ben'])
        self.assertEqual(got[0]['why'], 'kill it\ngo face')

    def test_no_rules_text(self):
        cards = ['Lightning', 'Lightning Strike', 'Spell Snare']
        got = run(
            [
                [
                    'Add To Stack: Ben cast Spell Snare targeting '
                    '[Lightning Strike deals 3 damage to any target.]',
                    'Add To Stack: Ben cast Spell Snare targeting [Destroy target creature (2).]',
                ]
            ],
            cards=cards,
        )
        self.assertEqual(
            [a['text'] for a in got],
            ['Ben cast Spell Snare -> Lightning Strike', 'Ben cast Spell Snare -> a spell'],
        )

    def test_left_out(self):
        logs = [
            'Damage: X (1) deals 2 damage to Ada.',
            'Resolve Stack: X',
            'Zone Change: X (1) was put into graveyard.',
            "Combat: Ada didn't block X (1).",
            'Add To Stack: Ada triggered X',
            'Add To Stack: Ada triggered X targeting []',
            'Something: nobody has seen before',
            '',
        ]
        feed = [
            said('Ada', 'done here, go to combat', 'on to combat', 0),
            said('Ada', 'end the turn', 'done', 0),
            said('Ada', 'do not respond, let it resolve', 'fine', 0),
        ]
        self.assertEqual(run([logs], feed), [])
        got = run([['Add To Stack: Ada cast X targeting []']])
        self.assertEqual([a['text'] for a in got], ['Ada cast X'])

    def test_results(self):
        rows = [
            ('Life: Life: Ben 20 > 16', 'Ben went from 20 to 16 life'),
            ('Life: Life: Ada 2 > -1', 'Ada went from 2 to -1 life'),
            (
                'Zone Change: Spider Token (122) was put into Graveyard from Battlefield.',
                'Spider Token went to the graveyard',
            ),
            (
                'Zone Change: Chandra, Torch of Defiance (5) was put into Exile from Battlefield.',
                'Chandra, Torch of Defiance went to exile',
            ),
            (
                "Zone Change: Kumano's Pupils 2 (7) was put into Graveyard from Battlefield.",
                "Kumano's Pupils 2 went to the graveyard",
            ),
            # as Forge writes a card that went away face down
            (
                'Zone Change: Face-down card (H1) was put into Graveyard from Battlefield.',
                'A face-down card went to the graveyard',
            ),
            (
                'Zone Change: Face-down card (H12) was put into Exile from Battlefield.',
                'A face-down card went to exile',
            ),
            (
                'Zone Change:  (9) was put into Graveyard from Battlefield.',
                'A face-down card went to the graveyard',
            ),
            ('Zone Change: X (1) was put into Graveyard from Hand.', ''),
            ('Zone Change: X (1) was put into Exile from Library.', ''),
            ('Zone Change: Ben milled X (1).', ''),
            ('Zone Change: X has moved from Command Zone to Ben\'s hand.', ''),
            ('Damage: X (1) deals 2 damage to Ada.', ''),
            ('Land: Ada played Mountain (39)', ''),
            ('', ''),
        ]
        got = pure(*[('result', line) for line, _ in rows])
        self.assertEqual(got, [want for _, want in rows])

    def test_what_you_lost_is_named(self):
        def bf(*cards):
            return [dict(id=i, name=n) if n else dict(id=i, faceDown=True) for i, n in cards]

        def seen(you=(), them=(), gone=(), down=0, zone='Graveyard'):
            text = 'Zone Change: %s was put into %s from Battlefield.'
            log = [text % (f'{n} ({i})', zone) for i, n in gone]
            log += [text % (f'Face-down card (H{i})', zone) for i in range(down)]
            return dict(
                you=dict(name='Ada', battlefield=bf(*you)),
                them=dict(name='Ben', battlefield=bf(*them)),
                said=[dict(kind='log', text=t) for t in log],
            )

        claw, spider, other = (1, 'Hired Claw'), (2, 'Spider Token'), (3, 'Spider Token')
        nova = (4, 'Nova Hellkite')
        before = seen([claw, spider, other], [nova])
        came_and_went = (9, 'Goblin Token')
        six = [(i, c) for i, c in enumerate('ABCDEF', 1)]
        rows = [
            (before, seen(gone=[claw]), ['You lost Hired Claw.']),
            (
                before,
                seen(gone=[claw, spider, came_and_went, other, nova]),
                ['You lost Hired Claw and Spider Token (2).', 'Ben lost Nova Hellkite.'],
            ),
            (before, seen(gone=[nova], zone='Exile'), ['Ben lost Nova Hellkite.']),
            # gone, and the log names no way to the graveyard or to exile
            (before, seen([claw]), []),
            (seen([(5, '')]), seen(down=1), ['You lost a face-down card.']),
            (seen([(5, ''), (6, '')]), seen(down=2), ['You lost 2 face-down cards.']),
            # one of two face-down cards left in another way: the log does not say which
            (seen([(5, '')], [(6, '')]), seen(down=1), []),
            (seen([(5, '')]), seen([(5, '')]), []),
            (seen(six[:5]), seen(gone=six[:5]), ['You lost A, B, C, D and E.']),
            (seen(six), seen(gone=six), ['You lost A, B, C, D and 2 more.']),
            (None, seen(gone=[claw]), []),
            # back under the same number, as after a blink or persist, under either player
            (before, seen([claw], gone=[claw]), []),
            (before, seen(them=[nova], gone=[nova]), []),
            (before, seen(them=[claw], gone=[claw]), []),
            (before, seen([claw], gone=[claw, spider]), ['You lost Spider Token.']),
        ]
        got = pure(*[('losses', a, b) for a, b, _ in rows])
        for i, (row, lines) in enumerate(zip(rows, got)):
            self.assertEqual(lines, row[2], i)

    def test_what_is_on_the_stack(self):
        def seen(by='Ben', name='Burst Lightning', *log):
            said = [dict(kind='log', text='Add To Stack: ' + t) for t in log]
            return view(stack=[dict(name=name, by=by)], said=said)

        cast = 'Ben cast Burst Lightning targeting '
        theirs = 'Ben has Burst Lightning on the stack.'
        mage = 'Stingcaster Mage'
        rows = [
            (seen('Ben', 'Burst Lightning', 'Ben cast Burst Lightning'), theirs),
            (seen('Ben', 'Burst Lightning', cast + '[Fanatical Firebrand (12)]'), theirs),
            (seen('Ben', 'Burst Lightning', cast + '[Ada]'), theirs + ' It targets you.'),
            (seen('Ben', 'Burst Lightning', cast + '[Ox (3), Ada]'), theirs + ' It targets you.'),
            (
                seen('Ben', mage, f'Ben triggered {mage} targeting [Ada]'),
                f'Ben has an ability of {mage} on the stack.',
            ),
            (
                seen('Ben', mage, f'Ben activated {mage}'),
                f'Ben has an ability of {mage} on the stack.',
            ),
            (
                seen('Ada', 'Burst Lightning', 'Ada cast Burst Lightning targeting [Ben]'),
                'Your Burst Lightning is on the stack.',
            ),
            (seen('Ada', mage, f'Ada triggered {mage}'), f'Your ability of {mage} is on the stack.'),
            # the newest line that names it
            (
                seen('Ben', mage, f'Ben cast {mage}', f'Ben triggered {mage}'),
                f'Ben has an ability of {mage} on the stack.',
            ),
            # no line names the top: as before
            (seen('Ben', 'Burst Lightning', f'Ben triggered {mage}'), theirs),
            (seen('Ben', 'Burst Lightning'), theirs),
            (view(), ''),
            # a spell with separate targets has a pair of brackets for each, as Forge writes it
            (
                seen('Ben', 'Arc Trail', 'Ben cast Arc Trail targeting [Ben] [Ada]'),
                'Ben has Arc Trail on the stack. It targets you.',
            ),
            (
                seen('Ben', 'Arc Trail', 'Ben cast Arc Trail targeting [Hired Claw (71)] [Ada]'),
                'Ben has Arc Trail on the stack. It targets you.',
            ),
            # your name inside the name of a card is not you
            (seen('Ben', 'Burst Lightning', cast + '[Adanto Vanguard (5)]'), theirs),
            # a newer line about the other player's card of that name says nothing of this one
            (
                seen(
                    'Ben',
                    'Burst Lightning',
                    'Ben cast Burst Lightning',
                    'Ada cast Burst Lightning targeting [Ada]',
                ),
                theirs,
            ),
        ]
        got = pure(*[('onStack', v) for v, _ in rows])
        self.assertEqual(got, [want for _, want in rows])
        (asked,) = pure(('question', rows[2][0]))
        self.assertEqual(asked['text'], theirs + ' It targets you.')

    def test_a_cost_stands_below_what_it_paid_for(self):
        died = 'Zone Change: Fanatical Firebrand (74) was put into Graveyard from Battlefield.'
        used = 'Add To Stack: Ben activated Fanatical Firebrand targeting [Ada]'
        game = [
            'Add To Stack: Ada cast Burst Lightning targeting [Ben]',
            died,
            used,
            'Damage: Fanatical Firebrand (74) deals 1 non-combat damage to Ada.',
            'Life: Life: Ada 8 > 7',
            'Add To Stack: Ben triggered Nova Hellkite targeting [Fanatical Firebrand (12)]',
        ]
        swapped = [game[0], used, died, *game[3:]]
        other = [died.replace('Fanatical Firebrand', 'Ox'), used]
        # a line that is not shown does not come between, and one that is shown does
        hidden = [died, 'Resolve Stack: Shock', used]
        between = [died, 'Life: Life: Ada 8 > 7', used]
        cast = [died, 'Add To Stack: Ben cast Fanatical Firebrand']
        got = pure(*[('costsAfter', x) for x in (game, other, hidden, between, cast, swapped)])
        self.assertEqual(
            got, [swapped, other, [used, 'Resolve Stack: Shock', died], between, cast, swapped]
        )
        # both lists: What happened, and Since your last choice
        said = [dict(kind='log', text=t) for t in game[1:3]]
        (moves, since) = pure(
            ('actions', [frame(0, game[1:3])], [], {}, 0), ('since', view(said=said))
        )
        want = ['Ben used Fanatical Firebrand -> Ada', '= Fanatical Firebrand went to the graveyard']
        self.assertEqual(([a['text'] for a in moves], since), (want, want))

    def test_you_discard_not_ada(self):
        def asked(you):
            title = 'DISCARD from Ada - Tersa Lightshatter: '
            v = view('card', you=dict(name=you), them=dict(name='Ben' if you == 'Ada' else 'Ada'))
            v['question']['title'] = title
            return v

        got = pure(('question', asked('Ada')), ('question', asked('Ben')))
        self.assertEqual(
            [q['text'] for q in got],
            [
                'Choose what to discard for Tersa Lightshatter.',
                'Choose what Ada discards for Tersa Lightshatter.',
            ],
        )

    def test_lives(self):
        def seen(you, them):
            return dict(you=dict(name='Ada', life=you), them=dict(name='Ben', life=them))

        got = pure(
            ('lives', seen(20, 16), seen(13, 32)),
            ('lives', seen(20, 16), seen(20, 14)),
            ('lives', seen(20, 20), seen(20, 20)),
            ('lives', None, seen(13, 32)),
            # a view leaves out a life of 0, and may list the players of them
            ('lives', seen(3, 20), dict(you=dict(name='Ada'), them=[dict(name='Ben', life=20)])),
        )
        self.assertEqual(
            got,
            [
                ['Your life went from 20 to 13.', "Ben's life went from 16 to 32."],
                ["Ben's life went from 16 to 14."],
                [],
                [],
                ['Your life went from 3 to 0.'],
            ],
        )

    def test_results_are_no_steps(self):
        plain = [
            [turn(2, 'Ben'), 'Land: Ben played Swamp (3)'],
            ['Combat: Ben assigned Ape (4) to attack Ada.'],
            [],
            [turn(3, 'Ada')],
        ]
        results = [
            [],
            ['Life: Life: Ada 20 > 13'],
            ['Zone Change: Ox (3) was put into Graveyard from Battlefield.'],
            ['Life: Life: Ben 20 > 19'],
        ]

        def steps(logs):
            frames = [
                frame(i, log, turn=2 if i < 3 else 3, active='Ben' if i < 3 else 'Ada')
                for i, log in enumerate(logs)
            ]
            return self.call('steps', frames, {}, -1, 3, 'Ada')

        both = [a + b for a, b in zip(plain, results)]
        self.assertEqual(steps(both), steps(plain))
        self.assertEqual(
            [s['text'] for s in steps(both)],
            ["Ben's turn 1", 'Ben played Swamp', 'Ben attacked Ada with Ape'],
        )
        # the results are in the list, below the move that came before them
        frames = [frame(i, log) for i, log in enumerate(both)]
        self.assertEqual(
            [a['text'] for a in self.call('actions', frames, [], {}, 3)],
            [
                'Ben played Swamp',
                'Ben attacked Ada with Ape',
                '= Ada went from 20 to 13 life',
                '= Ox went to the graveyard',
                '= Ben went from 20 to 19 life',
            ],
        )

    def test_same_card_twice(self):
        cast = 'Add To Stack: Ada cast Burst Lightning'
        feed = [
            said('Ben', 'cast Burst Lightning {R}', 'not hers', 0),
            said('Ada', 'activate Burst Lightning {R}', 'wrong kind', 0),
            said('Ada', 'cast Burst Lightning {R}', 'one', 0.2),
            said('Ada', 'cast Burst Lightning {R}', 'two', 1.3),
            said('Ada', 'cast Burst Lightning {R}', 'too late', 5),
        ]
        got = run([[cast], [cast], [cast]], feed)
        self.assertEqual([a['why'] for a in got], ['one', 'two', ''])
        # every other kind of line finds its own reason too
        logs = [
            'Mulligan: Ada has mulliganed down to 6 cards.',
            'Mulligan: Ada has kept a hand of 6 cards',
            'Add To Stack: Ada activated F targeting [Ben]',
            'Land: Ada played Mountain (2)',
            'Combat: Ada assigned Claw (7) to attack Ben.',
            'Combat: Ada assigned Elf (8) to block Claw (9).',
            'Discard: Ada discards Bolt (3).',
        ]
        feed = [
            said('Ada', 'no', 'm1', 0, q='KEEP? (on the draw)'),
            said('Ada', 'yes', 'm2', 0, q='KEEP? (on the draw)'),
            said('Ada', 'activate F {T}', 'act', 0),
            said('Ada', 'play Mountain', 'land', 0),
            said('Ada', 'none', 'no attack', 0, q='ATTACK with'),
            said('Ada', 'Claw 1/2 -> player', 'swing', 0, q='ATTACK with'),
            said('Ada', 'Elf 1/1 blocks Claw 1/2', 'chump', 0, q='BLOCKS'),
            said('Ada', 'Bolt', 'pitch', 0, q='DISCARD to hand size'),
        ]
        self.assertEqual(
            [a['why'] for a in run([logs], feed)],
            ['m1', 'm2', 'act', 'land', 'swing', 'chump', 'pitch'],
        )

    def test_reason_from_its_own_turn(self):
        cast = 'Add To Stack: Ada cast Bolt targeting [Ben]'
        q = 'TARGET for Bolt: 2 damage to any target.'

        def whys(at, turns=(14, 16, 16, 16)):
            """The line is in the last frame, at 3 seconds. An old target entry is made at `at`."""
            frames = [frame(i, turn=t) for i, t in enumerate(turns)]
            frames[-1]['log'] = [cast]
            feed = [
                said('Ada', 'Ben', 'old', at, q=q),
                said('Ada', 'cast Bolt {R}', 'cast', 2.5),
                said('Ada', 'Ben', 'new', 2.9, q=q),
            ]
            got = self.call('actions', frames, feed, {}, len(frames) - 1)
            return got[0]['why'].split('\n')

        self.assertEqual(whys(0.5), ['cast', 'new'])
        # at the time of the first frame of turn 16, it was made before that frame
        self.assertEqual(whys(1), ['cast', 'new'])
        # the same turn, so it still counts
        self.assertEqual(whys(1.5), ['cast', 'old'])
        # made just before the line's frame, though the turn passed in between
        self.assertEqual(whys(2.2, (14, 14, 14, 16)), ['cast', 'old'])
        # a dropped entry is not saved for a later line
        frames = [frame(0, turn=14), frame(1, turn=16), frame(2, [cast], turn=16)]
        frames.append(frame(3, [cast], turn=18))
        feed = [said('Ada', 'Ben', 'old', 0.5, q=q)]
        got = self.call('actions', frames, feed, {}, 3)
        self.assertEqual([a['why'] for a in got], ['', ''])

    def test_own_side_label(self):
        bf = dict(Ada=[dict(i=5, n='Mine', pt='1/1')], Ben=[dict(i=6, n='Theirs', pt='1/1')])

        def labels(target, damage):
            logs = [['Add To Stack: Ada cast Bolt targeting [%s]' % target], damage]
            return [a['label'] for a in run(logs, bf=bf)]

        def hit(to, kind=''):
            return ['Damage: Bolt (1) deals 2 %sdamage to %s.' % (kind, to)]

        self.assertEqual(labels('Ada', hit('Ada', 'non-combat ')), ['hit own side'])
        self.assertEqual(labels('Mine (5)', hit('Mine (5)')), ['hit own side'])
        self.assertEqual(labels('Theirs (6)', hit('Theirs (6)')), [''])
        self.assertEqual(labels('Ada', hit('Ada', 'combat ')), [''])
        self.assertEqual(labels('Ada', ['Resolve Stack: Counterspell']), [''])
        self.assertEqual(labels('Ghost (9)', hit('Ghost (9)')), [''])
        # damage after that player's next cast of the same card belongs to that cast
        again = ['Add To Stack: Ada cast Bolt targeting [Theirs (6)]'] + hit('Ada')
        self.assertEqual(labels('Ada', again), ['', ''])

    def test_in_time_with_the_board(self):
        frames = [
            frame(0, ['Add To Stack: Ada cast Bolt targeting [Ada]']),
            frame(1, ['Damage: Bolt (1) deals 2 damage to Ada.']),
            frame(2, ['Land: Ada played X (2)']),
        ]
        feed = [said('Ada', 'play X', 'land', 2)]
        first = self.call('actions', frames, feed, {}, 0)
        self.assertEqual(first, self.call('actions', frames[:1], feed, {}, 0))
        self.assertEqual([(a['key'], a['label']) for a in first], [('0:0', '')])
        last = self.call('actions', frames, feed, {}, 2)
        self.assertEqual(
            [(a['key'], a['label']) for a in last], [('0:0', 'hit own side'), ('2:0', '')]
        )

    def test_gaps_and_old_games(self):
        def texts(a, b):
            frames = [
                frame(0, ['Land: Ada played A (1)'], nlog=a),
                frame(1, ['Land: Ada played B (2)'], nlog=b),
            ]
            return self.call('actions', frames, [], {}, 1)

        got = texts(5, 46)
        self.assertEqual(
            [a['text'] for a in got],
            ['Ada played A', 'Some moves here may be missing', 'Ada played B'],
        )
        self.assertEqual((got[1]['who'], got[1]['why'], got[1]['label']), ('', '', ''))
        self.assertEqual(len({a['key'] for a in got}), 3)
        self.assertEqual(len(texts(5, 45)), 2)
        self.assertEqual(len(run([['Land: Ada played A (1)'], []])), 1)
        # lines are filed under the turn they happened in
        frames = [
            frame(0, ['Mulligan: Ada has kept a hand of 7 cards'], turn=0, active=None),
            frame(1, ['Turn: Turn 1 (Ada)', 'Land: Ada played A (1)']),
            frame(
                2,
                ['Land: Ada played B (2)', 'Turn: Turn 2 (Ben)', 'Land: Ben played C (3)'],
                turn=2,
                active='Ben',
            ),
        ]
        got = self.call('actions', frames, [], {}, 2)
        self.assertEqual([a['turn'] for a in got], [0, 1, 1, 2])
        self.assertEqual([a['active'] for a in got], ['', 'Ada', 'Ada', 'Ben'])

    def test_phase_groups(self):
        groups = {
            'Draw': ('UNTAP', 'UPKEEP', 'DRAW'),
            'Main 1': ('MAIN1',),
            'Attack': ('COMBAT_BEGIN', 'COMBAT_DECLARE_ATTACKERS'),
            'Block': ('COMBAT_DECLARE_BLOCKERS',),
            'Damage': ('COMBAT_FIRST_STRIKE_DAMAGE', 'COMBAT_DAMAGE', 'COMBAT_END'),
            'Main 2': ('MAIN2',),
            'End': ('END_OF_TURN', 'CLEANUP'),
            '': ('null', None, '', 'SOMETHING', 'constructor'),
        }
        for want, steps in groups.items():
            for s in steps:
                self.assertEqual(self.call('phaseOf', dict(phase=s)), want, s)

    def test_next_phase(self):
        steps = [
            (1, 'MAIN1'),
            (1, 'MAIN1'),
            (1, 'COMBAT_DAMAGE'),
            (2, 'UNTAP'),
            (2, 'DRAW'),
            (2, 'COMBAT_DECLARE_ATTACKERS'),
            (3, 'MAIN1'),
            (4, 'MAIN1'),
        ]
        frames = [frame(i, turn=t, phase=p) for i, (t, p) in enumerate(steps)]

        def nxt(at, p):
            return self.call('nextPhase', frames, at, p)

        self.assertEqual(nxt(0, 'Main 1'), 6)
        self.assertEqual(nxt(6, 'Main 1'), 7)
        self.assertEqual(nxt(2, 'Draw'), 3)
        self.assertEqual(nxt(3, 'Draw'), -1)
        self.assertEqual(nxt(0, 'Block'), -1)
        self.assertEqual(nxt(7, 'Main 1'), -1)

    def test_hidden_opponent(self):
        frames = [frame(0, ['Land: Ada played A (1)', 'Land: Ben played B (2)'])]
        feed = [said('Ada', 'play A', 'mine', 0)]
        self.assertEqual(self.call('thought', frames, feed, 0, 'Ben'), '')
        got = self.call('actions', frames, feed, {}, 0)
        self.assertEqual([(a['who'], a['why']) for a in got], [('Ada', 'mine'), ('Ben', '')])

    def test_deck_colors(self):
        cards = {
            'Elf': card('{2}{G}'),
            'Angel': card('{W}{W}'),
            'Bolt': card('{R}'),
            'Verge': land('{T}: Add {U}.\\n{T}: Add {B}. Activate only if you control a Swamp.'),
            'Ore': card('{3}', 'Artifact'),
        }
        self.assertEqual(seen(cards, hand=['Elf']), 'G')
        self.assertEqual(seen(cards, gy=['Angel']), 'W')
        self.assertEqual(seen(cards, bf=[dict(n='Verge', l=1)]), 'UB')
        self.assertEqual(seen(cards, ['Add To Stack: Ada cast Bolt targeting [Ben]']), 'R')
        # several lines in one entry, and ids are removed
        several = ['Add To Stack: Ada activated Ore\nAda cast Bolt (3)']
        self.assertEqual(seen(cards, several), 'R')
        got = seen(cards, ['Add To Stack: Ada cast Bolt'], hand=['Elf', 'Verge'], gy=['Angel'])
        self.assertEqual(got, 'WUBRG')
        self.assertEqual(seen(cards, ['Add To Stack: Ben cast Bolt']), '')
        self.assertEqual(seen(cards, hand=['Ore']), '')
        self.assertEqual(seen({}), '')
        # every frame counts, not only the last
        frames = [
            dict(players=[dict(name='Ada', hand=[dict(n='Elf')], gy=[], ex=[], bf=[])], log=[]),
            dict(players=[dict(name='Ada', hand=[], gy=[], ex=[], bf=[])], log=[]),
        ]
        self.assertEqual(self.call('deckColors', frames, cards, 'Ada'), 'G')
        # a land counts also while it is a creature
        self.assertEqual(seen(cards, bf=[dict(n='Verge', l=1, pt='4/4')]), 'UB')

    def test_two_color_symbols(self):
        cards = {
            'Spider': card('{1}{G}{W/U}', 'Creature - Spider'),
            'Deceit': card('{4}{U/B}{U/B}', 'Creature - Elemental'),
            'Elf': card('{G}'),
            'Island': land('({T}: Add {U}.)', 'Basic Land - Island'),
        }
        self.assertEqual(seen(cards, hand=['Deceit']), 'UB')
        for hand in (['Deceit', 'Island'], ['Island', 'Deceit']):
            self.assertEqual(seen(cards, hand=hand), 'U')
        # one of the two comes from a one-color symbol elsewhere: Spider adds nothing blue
        self.assertEqual(seen(cards, hand=['Spider']), 'WUG')
        for hand in (['Spider', 'Island'], ['Island', 'Spider']):
            self.assertEqual(seen(cards, hand=hand), 'UG')
        self.assertEqual(seen(cards, hand=['Spider', 'Deceit']), 'WUBG')

    def test_what_gives_no_color(self):
        cards = {
            'Clone': card('{U}', 'Creature - Shapeshifter'),
            'Angel': card('{W}'),
            'Passage': land('As this land enters, choose a basic land type.', 'Land - Mountain'),
            'Keep': land('{T}: Add {C}.\\n{R}, {T}: Target creature gains haste.'),
            'Goblin Token': card('{R}', 'Creature - Goblin'),
        }
        self.assertEqual(seen(cards, bf=[dict(n='Clone', pt='1/1')]), '')
        self.assertEqual(seen(cards, bf=[dict(n='Goblin Token', pt='1/1', k=1)]), '')
        self.assertEqual(seen(cards, bf=[dict(n='Passage', l=1, k=1)]), '')
        self.assertEqual(seen(cards, ex=['Angel']), '')
        self.assertEqual(seen(cards, bf=[dict(n='Passage', l=1)]), '')
        self.assertEqual(seen(cards, bf=[dict(n='Keep', l=1)]), '')
        cards['Token Land'] = land('{T}: Add {U}.')
        token = dict(n='Token Land', l=1, k=1)
        self.assertEqual(seen(cards, bf=[token]), '')
        self.assertEqual(seen(cards, hand=[token]), '')
        self.assertEqual(seen(cards, gy=[token]), '')
        unknown = ['', 'Ghost', 'constructor', dict(n='')]
        self.assertEqual(seen(cards, hand=unknown, gy=unknown), '')
        log = [
            'Add To Stack: Ada activated Angel',
            'Add To Stack: Ada triggered Angel targeting [Ben]',
            'Add To Stack: Ada cast Ghost',
            'Land: Ada played Angel (1)',
        ]
        self.assertEqual(seen(cards, log), '')

    def test_colors_of_a_hidden_opponent(self):
        cards = {
            'Angel': card('{W}'),
            'Elf': card('{G}'),
            'Bolt': card('{R}'),
            'Island': land('({T}: Add {U}.)'),
            'Zombie': card('{B}'),
        }
        blank = dict(i=0, n='')
        mine = dict(name='Ada', hand=[dict(n='Angel')], gy=[], ex=[], bf=[])
        theirs = dict(name='Ben', hand=[blank, blank], gy=[], ex=[], bf=[])

        def colors(log=(), **zones):
            frames = [dict(players=[mine, dict(theirs, **zones)], log=list(log))]
            return self.call('deckColors', frames, cards, 'Ben')

        self.assertEqual(colors(), '')
        self.assertEqual(colors(gy=[dict(n='Elf')]), 'G')
        self.assertEqual(colors(bf=[dict(n='Island', l=1)]), 'U')
        self.assertEqual(colors(['Add To Stack: Ben cast Bolt']), 'R')
        self.assertEqual(colors(['Add To Stack: Ada cast Angel']), '')

    def test_backdrop(self):
        self.assertEqual(self.call('backdrop', ''), 'var(--tint-n)')
        self.assertEqual(self.call('backdrop', 'R'), 'var(--tint-r)')
        self.assertEqual(
            self.call('backdrop', 'UB'), 'linear-gradient(90deg,var(--tint-u),var(--tint-b))'
        )
        self.assertEqual(
            self.call('backdrop', 'WUBRG'),
            'linear-gradient(90deg,var(--tint-w),var(--tint-u),var(--tint-b),'
            'var(--tint-r),var(--tint-g))',
        )

    def test_colors_are_worked_out_for_each_game(self):
        # a person's live game and its saved replay have one id and as many frames
        cards = {'Elf': card('{G}'), 'Bolt': card('{R}')}

        def game(hand):
            players = [
                dict(name=n, life=20, hand=[dict(n=c)], gy=[], ex=[], bf=[])
                for n, c in (('Ada', 'Elf'), ('Ben', hand))
            ]
            f = dict(turn=1, active='Ada', phase='MAIN1', players=players, stack=[], log=[])
            return dict(id='g', frames=[f, f], feed=[], cards=cards)

        block = re.search(r'(?s)// pure:start\n(.*?)// pure:end', HTML)[1]
        draw = re.search(r'(?s)\n(let held=\{\},lastId=.*?;)\n', HTML)[1]
        draw += re.search(r'(?s)\n(function draw\(\)\{.*?)\nfunction go\(', HTML)[1]
        live, over = game(''), game('Bolt')
        r = node(block + draw + DRAW, json.dumps([[live, over, live]]))
        self.assertEqual(r.returncode, 0, r.stderr)
        green, red = 'var(--tint-g)', 'var(--tint-r)'
        grey = 'var(--tint-n)'
        self.assertEqual(json.loads(r.stdout), [[green, grey], [green, red], [green, grey]])

    def test_commanders(self):
        def says(player):
            return [(x['text'], x['name']) for x in self.call('commanders', player)]

        danitha, ardenn = 'Danitha Capashen, Paragon', 'Ardenn, Intrepid Archaeologist'
        there = {'i': 1, 'n': danitha}

        def player(cz=(), cmd=(), cd=()):
            return dict(name='Ada', cz=list(cz), cmd=list(cmd), cd=list(cd))

        def of(name, cost='', cast=0):
            return {'n': name, 'cast': cast, 'cost': cost}

        self.assertEqual(
            says(player([there], [of(danitha, '{4}{W}', 1)])),
            [(f'Commander: {danitha}, {{4}}{{W}} to cast', danitha)],
        )
        self.assertEqual(
            says(player(cmd=[of(danitha, cast=1)])), [(f'Commander: {danitha}', danitha)]
        )
        self.assertEqual(
            says(player([there], [of(danitha, '{2}{W}'), of(ardenn)])),
            [
                (f'Commander: {danitha}, {{2}}{{W}} to cast', danitha),
                (f'Commander: {ardenn}', ardenn),
            ],
        )
        self.assertEqual(
            says(player(cd=[{'by': 'Ben', 'n': danitha, 'd': 10}])),
            [(f'10 commander damage from {danitha} (Ben)', danitha)],
        )
        self.assertEqual(
            says(player([there, {'i': 9, 'n': 'Emblem — Ajani'}], [of(danitha)])),
            [
                (f'Commander: {danitha}', danitha),
                ('Command zone: Emblem — Ajani', 'Emblem — Ajani'),
            ],
        )
        # a replay from before this has none of the keys
        self.assertEqual(says(dict(name='Ada', life=20, hand=[], bf=[])), [])
        # and the page writes them as text, with the card to point at
        side = page_part('function side(', 'let held=')
        self.assertIn('for(const x of commanders(p)){', side)
        self.assertIn("el('span','meta',x.text)", side)
        self.assertIn('dataset.n=x.name', side)

    def test_the_look_at_each_life(self):
        lives = [40, 20, 10, 9, 5, 4, 1, 0, -3]
        got = pure(*[('look', dict(life=n)) for n in lives], ('look', {}), ('look', dict(life=None)))
        worried, beaten, dead = '#worried', '#beaten', '#skeleton'
        self.assertEqual(
            got, ['', '', '', worried, worried, beaten, beaten, dead, dead, '', '']
        )

    @unittest.skipUnless(NODE, 'Node is not installed: check AC-2 of spec 100 by hand')
    def test_faces_follow_the_life(self):
        self.assertEqual(played()['facesFollowTheLife'], 'ok')

    def test_the_look_after_commander_damage(self):
        def of(*damage, life=30):
            cd = [dict(by='Ben', n=f'Commander {i}', d=d) for i, d in enumerate(damage)]
            return dict(life=life, cd=cd)

        self.assertEqual(
            pure(('struck', {}), ('struck', of()), ('struck', of(3, 11)), ('struck', of(11, 3))),
            [0, 0, 11, 11],
        )
        # never the sum of two
        self.assertEqual(pure(('struck', of(11, 11)), ('look', of(11, 11))), [11, ''])
        cases = [of(11), of(12), of(16), of(17), of(20), of(21), of(12, life=4), of(17, life=9)]
        cases += [of(2, 21), of(21, life=0)]
        self.assertEqual(
            pure(*[('look', p) for p in cases]),
            ['', '#worried', '#worried', '#beaten', '#beaten', '#skeleton', '#beaten', '#beaten']
            + ['#skeleton', '#skeleton'],
        )

    @unittest.skipUnless(NODE, 'Node is not installed: check AC-4 of spec 100 by hand')
    def test_a_ring_for_commander_damage(self):
        self.assertEqual(played()['ringForCommanderDamage'], 'ok')

    def test_faces_are_only_drawings(self):
        for name in ('ada.svg', 'ben.svg'):
            root = ElementTree.parse(os.path.join(ROOT, name)).getroot()
            ids = [e.get('id') for e in root.iter() if e.get('id')]
            for look in ('worried', 'beaten', 'skeleton'):
                self.assertIn(look, ids, name)
            for e in root.iter():
                tag = e.tag.rsplit('}', 1)[-1]
                self.assertNotIn(
                    tag, ('script', 'foreignObject', 'image', 'a', 'use', 'animate', 'set'), name
                )
                said = list(e.attrib.values()) + ([e.text or ''] if tag == 'style' else [])
                for key in e.attrib:
                    key = key.rsplit('}', 1)[-1]
                    self.assertFalse(key.startswith('on'), (name, key))
                    self.assertNotIn(key, ('href', 'src'), name)
                for value in said:
                    self.assertNotRegex(value, r'(?i)//|@import|javascript:|data:', name)
                    self.assertNotRegex(value, r'url\((?!#)', name)

    def test_casting_a_commander(self):
        danitha, ardenn = 'Danitha Capashen, Paragon', 'Ardenn, Intrepid Archaeologist'

        def says(you, casts, name=danitha, zone='Command', cost='{2}{W}', kind='cast', **more):
            choice = offer('#0', kind, name, zone=zone, cost=cost, **more)
            v = view(
                choices=[choice],
                you=dict(name=you, commanders=casts),
                them=dict(name='Ben' if you == 'Ada' else 'Ada', commanders=[]),
            )
            (got,) = pure(('choices', v))
            return got[0]['text'], got[0]['hint']

        def of(name, cast):
            return dict(name=name, cast=cast, cost='{4}{W}')

        for you in ('Ada', 'Ben'):
            self.assertEqual(
                says(you, [of(danitha, 0)]),
                (f'Cast {danitha}, {{2}}{{W}}', 'From your command zone'),
            )
            self.assertEqual(
                says(you, [of(danitha, 1)]),
                (
                    f'Cast {danitha}, {{2}}{{W}} plus {{2}}',
                    'From your command zone. You cast it from there once',
                ),
            )
            self.assertEqual(
                says(you, [of(danitha, 2)]),
                (
                    f'Cast {danitha}, {{2}}{{W}} plus {{4}}',
                    'From your command zone. You cast it from there 2 times',
                ),
            )
        partners = [of(danitha, 1), of(ardenn, 3)]
        self.assertEqual(says('Ada', partners)[0], f'Cast {danitha}, {{2}}{{W}} plus {{2}}')
        self.assertEqual(
            says('Ada', partners, name=ardenn)[0], f'Cast {ardenn}, {{2}}{{W}} plus {{6}}'
        )
        # an alternative cost costs the extra too
        self.assertEqual(
            says('Ada', [of(danitha, 1)], cost='{1}{W}', text='Evoke')[0],
            f'Cast {danitha} with Evoke, {{1}}{{W}} plus {{2}}',
        )
        # from the hand it is a card like any other, and a card without an entry has nothing added
        self.assertEqual(
            says('Ada', [of(danitha, 2)], zone='Hand'), (f'Cast {danitha}, {{2}}{{W}}', '')
        )
        self.assertEqual(
            says('Ada', [of(ardenn, 2)]),
            (f'Cast {danitha}, {{2}}{{W}}', 'From your command zone'),
        )
        # their commander may have the same name: your casts say nothing about theirs
        self.assertEqual(
            says('Ada', [of(danitha, 2)], mine=False),
            (f'Cast {danitha}, {{2}}{{W}}', "From Ben's command zone"),
        )
        # nor is a land that is played from there paid for again
        self.assertEqual(
            says('Ada', [of(danitha, 2)], kind='play', cost=''),
            (f'Play {danitha}', 'From your command zone'),
        )
        # a card from another zone is told as before
        self.assertEqual(says('Ada', [], zone='Graveyard')[1], 'From your graveyard')

    def test_pictured_commanders(self):
        danitha, torbran = 'Danitha Capashen, Paragon', 'Torbran, Thane of Red Fell'
        there = dict(id=5, name=danitha, zone='Command', mine=True)
        v = view(
            you=dict(
                name='Ada',
                command=[there, dict(id=6, name='Emblem — Ajani')],
                commanders=[dict(name=danitha, cast=1, cost='{4}{W}')],
                commanderDamage=[dict(by='Ben', name=torbran, damage=7)],
            ),
            them=dict(name='Ben', handSize=1, commanders=[dict(name=torbran, cast=2)]),
        )
        spectated = [
            dict(
                name='Ada',
                cz=[dict(i=5, n=danitha), dict(i=6, n='Emblem — Ajani')],
                cmd=[dict(n=danitha, cast=1, cost='{4}{W}')],
                cd=[dict(by='Ben', n=torbran, d=7)],
            ),
            dict(name='Ben', cz=[], cmd=[dict(n=torbran, cast=2, cost='')], cd=[]),
        ]
        (got,) = pure(('pictured', v))
        for have, want in zip(got['players'], spectated):
            self.assertEqual({k: have[k] for k in ('cz', 'cmd', 'cd')}, {k: want[k] for k in ('cz', 'cmd', 'cd')})
        said = [self.call('commanders', p) for p in got['players'] + spectated]
        self.assertEqual(said[:2], said[2:])
        # any one of the three for anyone is enough
        for side, key, value in (
            ('you', 'command', [there]),
            ('them', 'commanders', [dict(name=torbran, cast=0)]),
            ('them', 'commanderDamage', [dict(by='Ada', name=danitha, damage=1)]),
        ):
            one = view(you=dict(name='Ada'), them=dict(name='Ben'))
            one[side][key] = value
            (got,) = pure(('pictured', one))
            for player in got['players']:
                self.assertLessEqual({'cz', 'cmd', 'cd'}, set(player), key)
        # a view of a Constructed game
        saved = [v[0] for v in views().values()]
        for got in pure(*[('pictured', v) for v in saved]):
            for player in got['players']:
                self.assertFalse({'cz', 'cmd', 'cd'} & set(player))

    def test_commander_questions(self):
        def asks(title):
            v = view('choose')
            v['question']['title'] = title
            return pure(('question', v))[0]['text']

        rule = (
            'If a commander is in a graveyard or in exile and that card was put into that zone since'
            ' the last time state-based actions were checked, its owner may put it into the command'
            ' zone.'
        )
        for name in ('Danitha Capashen, Paragon', "Be'lakor, the Dark Master", 'Krenko'):
            want = f'{name} was put into your graveyard or into exile. Put it into the command zone?'
            self.assertEqual(asks(f'{name}: {name}: {rule}'), want)
            self.assertEqual(asks(f'{name}: {rule}'), want)
            for place in ('hand', 'library'):
                title = f'{name} would go to your {place}. Put it into the command zone instead?'
                self.assertEqual(asks(title), title)

    def test_titles_of_triggers(self):
        eerie = (
            'Eerie — Whenever an enchantment you control enters and whenever you fully unlock a'
            ' Room, put a +1/+1 counter on target creature.'
        )
        kite = 'When this creature enters, it deals 1 damage to target creature an opponent controls.'
        vendor = (
            'At the beginning of combat on your turn, you may pay {1}. When you do, create a'
            ' Sorcerer Role token attached to target creature you control. (If you control another'
            ' Role on it, put that one into the graveyard. Enchanted creature gets +1/+1 and has'
            ' "Whenever this creature attacks, scry 1.")'
        )
        want = {
            f'TARGET for Optimistic Scavenger: {eerie}': f'Choose a target for Optimistic Scavenger: {eerie}',
            f'TARGET for Nova Hellkite: {kite}': f'Choose a target for Nova Hellkite: {kite}',
            'TARGET for Ethereal Armor: ': 'Choose a target for Ethereal Armor.',
            f'Use trigger? Spellbook Vendor: {vendor}': f'Use trigger? Spellbook Vendor: {vendor}',
        }
        for title, text in want.items():
            v = view('choose')
            v['question']['title'] = title
            (got,) = pure(('question', v))
            self.assertEqual(got['text'], text)
            self.assertNotRegex(got['text'], r'CARDNAME|\(\d+\)')

    def test_what_a_spell_aims_at(self):
        rows = [
            # a spell, a trigger: both say their targets in the same words
            (dict(to='Spider Token (12)', d='Shock (3) - Shock deals 2.'), 'at Spider Token'),
            (dict(to='Grizzly Bears (1), Hired Claw (2)'), 'at Grizzly Bears and Hired Claw'),
            (dict(to='Grizzly Bears (1), Ben, Ox (4)'), 'at Grizzly Bears, Ben and Ox'),
            (dict(to='Ben', d='Fireball (2) - deals\nFireball (X=2)'), 'at Ben, X = 2'),
            (dict(to='', d='Mind Spring (2) - Ada draws two cards. (X=2)'), 'X = 2'),
            (dict(to='Tomik, Izzet Sparkmage (6)'), 'at Tomik, Izzet Sparkmage'),
            (dict(to='Hired Claw - Creature 1 / 2'), 'at Hired Claw'),
            (dict(to='Face-down card (H2)'), 'at a face-down card'),
            # none, and what the page cannot read is left out
            (dict(d='Shock (3) - Shock deals 2.'), ''),
            (dict(to='Destroy target creature (2).'), ''),
        ]
        got = pure(*[('aim', entry) for entry, _ in rows])
        self.assertEqual(got, [want for _, want in rows])

        # the line that put an entry on the stack stays with it as long as it stands there
        def picture(stack, *log):
            entries = [dict(by='Ben', n=n, d=n) for n in stack]
            return dict(stack=entries, log=['Add To Stack: Ben ' + line for line in log])

        shock = 'cast Shock targeting [Ox (4)]'
        frames = [
            picture(['Shock'], shock),
            picture(['Shock', 'Shock'], 'cast Shock targeting [Ada]'),
            picture(['Soul Warden', 'Shock', 'Shock'], 'triggered Soul Warden'),
        ]
        self.assertEqual(pure(['targeted', frames])[0], ['', 'Ada', 'Ox (4)'])
        self.assertEqual(pure(['targeted', frames + [picture(['Shock'])]])[0], ['Ox (4)'])
        # many groups are empty, as Forge wrote it in a real game
        for groups, want in (
            ('[] [] [Deceit (66)] [] [] [] [] []', 'at Deceit'),
            ('[] [] [] [] [] [] [] []', ''),
        ):
            line = 'triggered Soul Warden targeting ' + groups
            (to,) = pure(['targeted', [picture(['Soul Warden'], line)]])[0]
            self.assertEqual(pure(['aim', dict(to=to)])[0], want)

    def test_what_happened_in_words(self):
        nothing = 'Bitter Triumph did nothing: its target was gone or could not be chosen any more.'
        fizzles = 'Resolve Stack: Bitter Triumph ability fizzles.'
        self.assertEqual(pure(['logLine', fizzles, []])[0], nothing)
        other = 'Resolve Stack: Shock (3) - Shock deals 2 damage.'
        self.assertEqual(pure(['logLine', other, []])[0], other)
        got = run(
            [
                [
                    'Add To Stack: Ben triggered Superior Spider-Man',
                    'Add To Stack: Ben triggered Soul Warden targeting [Ada]',
                    'Add To Stack: Ben triggered Ox targeting [Ox (4)]',
                    'Add To Stack: Ben triggered Elk targeting [Gain 1 life (2).]',
                    # Forge writes two groups of targets side by side
                    'Add To Stack: Ben triggered Fury targeting [Ox (4)] [Elk (5)]',
                    'Add To Stack: Ben cast Seeds of Strength targeting [Ox (4)] [Elk (5)]',
                    fizzles,
                ]
            ]
        )
        texts = [a['text'] for a in got]
        self.assertIn("Ben's Soul Warden triggered at Ada.", texts)
        # a target with no name, and its own name again, are not said
        self.assertIn("Ben's Elk triggered.", texts)
        self.assertIn("Ben's Ox triggered.", texts)
        self.assertIn("Ben's Fury triggered at Ox and Elk.", texts)
        self.assertIn('Ben cast Seeds of Strength -> Ox, Elk', texts)
        self.assertIn(nothing, texts)
        for text in (t for t in texts if 'triggered' in t):
            self.assertNotIn('->', text)
            self.assertNotIn('a spell', text)
            self.assertNotIn('Ox triggered at Ox', text)

        # empty groups of targets, in lines of real games: every target that is left is named
        theorix = (
            'Add To Stack: Ada triggered Uldaros Theorix targeting '
            '[] [] [Deceit (66)] [] [Theorix Charm (112)] [] [] [Stock Up (97)]'
        )
        spider = (
            'Add To Stack: Ada triggered Superior Spider-Man targeting '
            '[] [] [Deceit (66)] [] [] [] [] []'
        )
        none = ' targeting [] [] [] [] [] [] [] []'
        got = run(
            [
                [
                    theorix,
                    spider,
                    'Add To Stack: Ada triggered Deceit' + none,
                    'Add To Stack: Ada cast Shock' + none,
                ]
            ]
        )
        self.assertEqual(
            [a['text'] for a in got],
            [
                "Ada's Uldaros Theorix triggered at Deceit, Theorix Charm and Stock Up.",
                "Ada's Superior Spider-Man triggered at Deceit.",
                'Ada cast Shock',
            ],
        )
        # a trigger with a target after empty groups is a line of its own, and one with none is not
        went = 'Zone Change: Wall (1) was put into Graveyard from Battlefield.'
        used = 'Add To Stack: Ada activated Wall'
        for line, moved in ((theorix, False), ('Add To Stack: Ada triggered Deceit' + none, True)):
            want = [used, line, went] if moved else [went, line, used]
            self.assertEqual(pure(['costsAfter', [went, line, used]])[0], want)

        # a Saga that had its last chapter is finished. One that was destroyed before is lost
        text = '(As this Saga enters, add a lore counter.)\\nI \u2014 A.\\nII \u2014 B.\\nIII \u2014 C.'
        cards = {'Origin of Spider-Man': dict(text=text)}

        def board(lore):
            saga = dict(
                id=5,
                name='Origin of Spider-Man',
                type='Enchantment - Saga',
                zone='Battlefield',
                counters=dict(LORE=lore),
            )
            return view(you=dict(name='Ada', battlefield=[saga]), cards=cards)

        def after(*log):
            went = 'Zone Change: Origin of Spider-Man (5) was put into Graveyard from Battlefield.'
            said = [dict(kind='log', text=line) for line in (*log, went)]
            return view(you=dict(name='Ada'), said=said, cards=cards)

        chapter = 'Add To Stack: Ada triggered Origin of Spider-Man'
        finished, lost = ['Origin of Spider-Man is finished.'], ['You lost Origin of Spider-Man.']
        got = pure(
            ['losses', board(3), after()],
            ['losses', board(2), after(chapter)],
            ['losses', board(2), after()],
            ['losses', board(1), after(chapter)],
        )
        self.assertEqual(got, [finished, finished, lost, lost])
        self.assertEqual(played()['fizzledInGold'], 'ok', played()['fizzledInGold'])

    def test_keywords_in_play(self):
        def words(**card):
            return pure(['keywords', dict(dict(n='Bear'), **card)])[0]

        self.assertEqual(words(text='Flying, vigilance'), ['flying', 'vigilance'])
        self.assertEqual(words(text='Trample\\nFirst strike (This creature deals first.)'), ['first strike', 'trample'])
        self.assertEqual(words(text='Ward {2} (Counter it.)\nMenace'), ['menace', 'ward'])
        self.assertEqual(words(text='Ward\u2014Pay 3 life.'), ['ward'])
        # a sentence that only names a keyword gives none
        self.assertEqual(words(text='Destroy target creature with flying.'), [])
        self.assertEqual(words(text='Whenever you attack, Bear gains lifelink.'), [])
        aura = 'Enchant creature\\nEnchanted creature gets +1/+1 and has first strike and flying.'
        self.assertEqual(words(text='Flying', worn=[aura]), ['flying', 'first strike'])
        # and gone with the Aura
        self.assertEqual(words(text='Flying', worn=[]), ['flying'])
        self.assertEqual(words(worn=['Enchanted creature has flying as long as you control a Cat.']), [])
        # what Forge itself says, where a view has it
        self.assertEqual(words(text='Flying', kw=['Reach', 'Ward:{2}', 'Reach', 'Haste']), ['reach', 'ward'])
        self.assertEqual(words(kw=[], text='Flying'), [])
        self.assertEqual(words(n='', text='Flying'), [])
        self.assertEqual(words(faceDown=True, text='Flying'), [])
        # what does not fit ends with three dots
        for want in ('white-space:nowrap', 'overflow:hidden', 'text-overflow:ellipsis'):
            self.assertIn(want, rule('.c .kw'))
        self.assertEqual(played()['keywordsOnCards'], 'ok', played()['keywordsOnCards'])

    def test_counters(self):
        self.assertEqual(self.call('counters', ''), '')
        self.assertEqual(self.call('counters', 'LORE'), 'LORE 1')
        self.assertEqual(self.call('counters', 'P1P1'), '1 +1/+1')
        self.assertEqual(self.call('counters', ', '.join(['P1P1'] * 15)), '15 +1/+1')
        self.assertEqual(self.call('counters', 'P1P1, P1P1, LORE'), '2 +1/+1, LORE 1')
        self.assertEqual(
            self.call('counters', 'STUN, P1P1, STUN, M1M1, P1P1, STUN'), '3 STUN, 2 +1/+1, 1 M1M1'
        )

    def test_notice(self):
        def says(lost=False, idle=False, since='', over=''):
            return self.call('notice', lost, idle, since, over)

        stopped = "The viewer's server has stopped. Trying to reconnect."
        cut = (
            'Not live: lost the connection to the server. This is the last position received, '
            'at 12:00:01. Trying to reconnect.'
        )
        never = 'Cannot reach the server. Trying to reconnect.'
        idle = (
            'Not live: the server is back, but no game is playing. This is the last position '
            'received, at 12:00:01.'
        )
        t = '12:00:01'
        self.assertEqual(says(lost=True, over='Score.'), 'Score. ' + stopped)
        self.assertEqual(says(lost=True, idle=True, since=t, over='Score.'), 'Score. ' + stopped)
        self.assertEqual(says(lost=True, since=t), cut)
        self.assertEqual(says(lost=True, idle=True, since=t), cut)
        self.assertEqual(says(lost=True), never)
        self.assertEqual(says(lost=True, idle=True), never)
        self.assertEqual(says(over='Score.'), 'Score.')
        self.assertEqual(says(idle=True, since=t, over='Score.'), 'Score.')
        self.assertEqual(says(idle=True, since=t), idle)
        self.assertEqual(says(idle=True), '')
        self.assertEqual(says(since=t), '')
        self.assertEqual(says(), '')

    def test_losing_and_finding_the_server(self):
        block = re.search(r'(?s)// pure:start\n(.*?)// pure:end', HTML)[1]
        code = re.search(r'(?s)\n// what the page knows about.*?(?=\nasync function list\()', HTML)
        state = re.search(r'\nlet fails=0,.*;\n', HTML)[0]
        # the page's own lines for the menu's Start, the list of games and the timer
        lines = [
            re.search(pattern, HTML)[0] + ';\n'
            for pattern in (
                r"\$\('#pick'\)\.onfocus=list;.*",
                r"\$\('#go'\)\.onclick=.*",
                r'async function begin\(.*\n.*',
                r'setInterval\(\(\)=>\{if\([^)]*\)poll\(\)\},500\)',
            )
        ]
        r = node(block + SERVER_HEAD + state + code[0] + ''.join(lines) + SERVER)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, 'ok')

    def test_title_hides_the_decks_until_the_end(self):
        label = 'red vs control lantern'
        for game, want in (
            (dict(live=True, label=label), 'Magic table'),
            (dict(live=True), 'Magic table'),
            (dict(live=False, label=label), label),
            (dict(live=False, label=''), 'Magic table'),
            (dict(live=False), 'Magic table'),
            # no answer says that the game is over, so no deck is named
            (dict(label=label), 'Magic table'),
        ):
            self.assertEqual(self.call('heading', game), want, game)
        block = re.search(r'(?s)// pure:start\n(.*?)// pure:end', HTML)[1]
        code = re.search(r'(?s)\n// what the page knows about.*?(?=\nasync function list\()', HTML)
        state = re.search(r'\nlet fails=0,.*;\n', HTML)[0]
        r = node(block + SERVER_HEAD + state + code[0] + TITLES)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, 'ok')

    def test_own_turns(self):
        owners = ('Ada', 'Ben', 'Ben', 'Ada')
        frames = [frame(n, [turn(n, who)], turn=n, active=who) for n, who in enumerate(owners, 1)]
        want = ['', "Ada's turn 1", "Ben's turn 1", "Ben's turn 2", "Ada's turn 2"]
        self.assertEqual(self.call('ownTurns', frames), want)
        # Ben begins, and the hands before turn 1 are no turn
        frames = [
            frame(0, ['Mulligan: Ada has kept a hand of 7 cards'], turn=0, active=None),
            frame(1, [turn(1, 'Ben')], active='Ben'),
            frame(2, [turn(2, 'Ada')], turn=2),
        ]
        self.assertEqual(self.call('ownTurns', frames), ['', "Ben's turn 1", "Ada's turn 1"])
        self.assertEqual(self.call('ownTurns', frames[:1]), [''])
        self.assertEqual(self.call('ownTurns', []), [''])

    def test_own_turns_with_gaps(self):
        def owners(*frames):
            return [t.split("'")[0] for t in self.call('ownTurns', list(frames))[1:]]

        # a line of a later frame, also when `active` says otherwise
        self.assertEqual(
            owners(frame(0, active='Ada'), frame(1, [turn(1, 'Ben')], turn=2, active='Ben')),
            ['Ben', 'Ben'],
        )
        self.assertEqual(owners(frame(0, [turn(1, 'Ben')], active='Ada')), ['Ben'])
        # `active` of the last frame with the number, before taking turns
        self.assertEqual(
            owners(
                frame(0, [turn(1, 'Ada')]),
                frame(1, turn=2, active='Ben'),
                frame(2, turn=2, active='Ada'),
            ),
            ['Ada', 'Ada'],
        )
        # taking turns, for several in a row
        self.assertEqual(
            owners(frame(0, [turn(1, 'Ada')]), frame(1, [turn(5, 'Ada')], turn=5)),
            ['Ada', 'Ben', 'Ada', 'Ben', 'Ada'],
        )
        # and counted back from the first known turn
        self.assertEqual(owners(frame(0, turn=4, active='Ben')), ['Ada', 'Ben', 'Ada', 'Ben'])
        self.assertEqual(owners(frame(0, [turn(3, 'Ben')], turn=0)), ['Ben', 'Ada', 'Ben'])
        # only all of a line has the form
        for line in (
            'Add To Stack: Ada cast Turn: Turn 2 (Ada)',
            'Turn: Turn 2 (Ada) again',
            'Turn 2 (Ada)',
            'Turn: Turn 02 (Ada)',
            'Turn: Turn 10000 (Ada)',
            'Turn: Turn \u0662 (Ada)',
        ):
            self.assertEqual(owners(frame(0, [turn(1, 'Ada'), line])), ['Ada'], line)

    def test_turns_are_the_players_own(self):
        def land(n, who):
            return [turn(n, who), f'Land: {who} played Card {n} ({n})']

        frames = [frame(0, ['Mulligan: Ada has kept a hand of 7 cards'], turn=0, active='')]
        for n, who in enumerate(('Ada', 'Ben', 'Ben', 'Ada'), 1):
            frames.append(frame(n, land(n, who), turn=n, active=who))
        for f in frames:  # as draw() reads them
            f['players'] = [dict(p, hand=[], gy=[]) for p in f['players']]
        code = (
            PAGE
            + page_line("const $=q=>")
            + page_part('// pure:start', '// pure:end')
            + page_line('const nice=')
            + page_line('let held={},lastId=')
            + page_part('function keep(', 'function phases(')
            + page_part('function draw(){', 'function go(')
            + """
let G, at, playing = false, live = false, hands = true, pin, foc, ids, lastLife = {};
const side = () => {}, phases = side, fit = side, sync = side, hide = side, status = side, graph = side;
const mark = side, drop = side, follow = side, move = side, stepping = () => false, openQuestion = () => null;
const shutHeap = side, drawHeap = side, waitShow = side, showEnd = side, atEnd = side;
const [game, walk] = JSON.parse(SENT());
const seen = walk.map(step => {
    G = game; at = step; draw();
    return {top: $('#turn').textContent, mid: $('#mid').textContent,
        heads: $('#acts').children.filter(e => e.className == 'l T').map(e => e.textContent),
        log: $('#log').children.map(e => [e.className, e.textContent])};
});
process.stdout.write(JSON.stringify(seen));
"""
        )
        game = dict(id='g', frames=frames, feed=[], cards={}, result='Ben wins on turn 3')
        hands, first, last = page_run(code, [game, [0, 1, 4]])
        self.assertEqual((hands['top'], hands['heads']), ('Opening hands', ['Opening hands']))
        self.assertEqual(first['top'], "Ada's turn 1: first main phase")
        self.assertEqual(last['top'], "Ada's turn 2: first main phase")
        self.assertEqual(
            last['heads'],
            ["Ada's turn 2", "Ben's turn 2", "Ben's turn 1", "Ada's turn 1", 'Opening hands'],
        )
        turns = [text for kind, text in last['log'] if kind == 'l T']
        self.assertEqual(turns, ["Ada's turn 2", "Ben's turn 2", "Ben's turn 1", "Ada's turn 1"])
        self.assertIn(['l', 'Ben played Card 3 (3)'], last['log'])
        self.assertEqual(last['mid'], "Ben wins on Ben's turn 2")
        self.assertNotRegex(json.dumps([hands, first, last]), r'Turn \d')
        # a turn's line counts also when only a later frame than the one shown has it
        late = [
            frame(0, turn=1, active='Ada'),
            frame(1, [turn(1, 'Ben')], turn=2, active='Ada'),
        ]
        for f in late:
            f['players'] = [dict(p, hand=[], gy=[]) for p in f['players']]
        (shown,) = page_run(code, [dict(game, frames=late), [0]])
        self.assertEqual(shown['top'], "Ben's turn 1: first main phase")

    def test_the_curve_has_the_numbers_of_the_bars(self):
        def side(name, life):
            return dict(name=name, life=life, lib=50, hand=[dict(i=1, n='Plains')], gy=[], ex=[], bf=[])

        def pictures(turns):
            frames = []
            for n, phases in enumerate(turns, 1):
                who = ('Ada', 'Ben')[(n - 1) % 2]
                for i, phase in enumerate(phases):
                    players = [side('Ada', 22 - 2 * n), side('Ben', 25 - 4 * n)]
                    log = [] if i else [turn(n, who)]
                    frames.append(dict(turn=n, active=who, phase=phase, players=players, log=log))
            return frames

        usual = ['UPKEEP', 'MAIN1', 'COMBAT_DAMAGE']
        names = ["Ada's turn 1", "Ben's turn 1", "Ada's turn 2", "Ben's turn 2", "Ada's turn 3"]
        game = dict(decks=['Mono-Red', 'Dimir Deceit'], label='x')
        run = page_part('// pure:start', '// pure:end') + """
const [game, frames, ats] = JSON.parse(SENT());
process.stdout.write(JSON.stringify([curve(game, frames), ats.map(at => chances(game, frames, at))]));
"""
        computers = ['google/x', "Forge's AI"]
        cases = [
            # the turns that are over, and the last picture of the game
            ('finished', dict(pilots=computers, live=False, result='Ada wins on turn 5'), [usual] * 4 + [['UPKEEP', 'DRAW', 'MAIN1']]),
            ('live', dict(pilots=computers, live=True, result=''), [usual] * 5),
            ('own', dict(pilots=['you', "Forge's AI"], live=True, result=''), [usual] * 5),
        ]
        for name, more, turns in cases:
            frames = pictures(turns)
            last = [max(i for i, f in enumerate(frames) if f['turn'] == n) for n in range(1, 6)]
            if name == 'finished':
                # the game's last picture has no number: the turn shows the one before
                last[4] -= 1
            # opening hands are no turn
            frames.insert(0, dict(frames[0], turn=0, active='', phase='', log=[]))
            last = [i + 1 for i in last]
            got, bars = page_run(run, [dict(game, **more), frames, last])
            self.assertEqual([t['turn'] for t in got], names, name)
            self.assertEqual([t['odds'] for t in got], bars, name)
            self.assertEqual([frames[t['at']]['phase'] for t in got], ['MAIN1'] * 4 + [('DRAW' if name == 'finished' else 'MAIN1')], name)
            self.assertEqual([t['at'] for t in got[:4]], [2, 5, 8, 11], name)
            self.assertEqual({tuple(t['odds']) for t in got}, {('Ada',) if name == 'own' else ('Ada', 'Ben')}, name)
            self.assertEqual(len({json.dumps(t['odds']) for t in got}), 5, name)
        # without a result the last picture counts like any other: the turn has just reached its main phase
        frames = pictures([usual] * 2 + [['UPKEEP', 'MAIN1']])
        frames[-2]['players'][0]['life'] = 3
        got, bars = page_run(run, [dict(game, **cases[1][1]), frames, [len(frames) - 1, len(frames) - 2]])
        self.assertEqual((got[-1]['at'], got[-1]['odds']), (len(frames) - 1, bars[0]))
        self.assertNotEqual(bars[0], bars[1])
        # a turn whose only picture is that last one has no point
        frames = pictures([usual] * 2 + [['MAIN1']])
        got, _ = page_run(run, [dict(game, **cases[0][1]), frames, []])
        self.assertEqual([bool(t['odds']) for t in got], [True, True, False])

    def test_when_there_is_no_curve(self):
        self.assertEqual(played()['curveNone'], 'ok', played()['curveNone'])

    def test_a_click_on_the_curve_goes_to_the_turn(self):
        self.assertEqual(played()['curveClick'], 'ok', played()['curveClick'])

    def test_a_broken_curve_stops_nothing(self):
        self.assertEqual(played()['curveBroken'], 'ok', played()['curveBroken'])

    def test_ending(self):
        turns = [''] + [f"{('Ben', 'Ada')[n % 2 == 0]}'s turn {(n + 1) // 2}" for n in range(1, 31)]
        for result, want in (
            ('Ben wins on turn 9', "Ben wins on Ben's turn 5"),
            ('draw wins on turn 30', "Draw on Ada's turn 15"),
            ('Ben wins on turn 31', 'Ben wins'),
            ('draw wins on turn 31', 'Draw'),
            ('Ada wins on turn 0', 'Ada wins'),
            ('Game not finished', 'Game not finished'),
            ('', ''),
        ):
            self.assertEqual(self.call('ending', result, turns), want, result)
        for line, want in (
            ('Turn: Turn 9 (Ben)', "Ben's turn 5"),
            ('Turn: Turn 31 (Ben)', "Ben's turn"),
            ('Land: Ben played Swamp (9)', 'Land: Ben played Swamp (9)'),
            ('Game Outcome: Turn 9', 'Game Outcome: Turn 9'),
        ):
            self.assertEqual(self.call('logLine', line, turns), want, line)


# one Node process for many calls of the page's pure functions
SEAT_RUN = """
const calls = JSON.parse(SENT());
const f = {pictured, question, choices, skips, landLeft, reply, forgePays, FORGE: () => FORGE,
    clicks, steps, since, wentBy, seatKey, checked, problem, result, lives, actions, losses, onStack,
    costsAfter, needsButton, phaseMoves, sounds, wearing, pile, textOf, wardNote, logLine, aim, targeted, keywords,
    coaching, advised, reviewed, sorted, drawn, shape, goldLine, happenings, cameFrom, effect, source, does, actions, since,
    struck, look, landNotes, plainName, findNames, describedNames, nameLines,
    shownByThem};
const plain = (k, v) => v instanceof Map ? Object.fromEntries(v) : v;
process.stdout.write(JSON.stringify(calls.map(([name, ...args]) => f[name](...args)), plain));
"""


def pure(*calls):
    """The results of these calls, each a name and its arguments."""
    block = re.search(r'(?s)// pure:start\n(.*?)// pure:end', HTML)[1]
    return page_run(block + SEAT_RUN, calls)


def views():
    """Views of real games: by name, [view] or [view, the referee's picture of the same moment]."""
    with open(os.path.join(ROOT, 'tests', 'seat_views.json'), encoding='utf-8') as f:
        return json.load(f)


def view(kind='priority', choices=(), **more):
    """A small view made by hand, for what no saved one has."""
    q = dict(kind=kind, min=1, max=1, choices=list(choices))
    more.setdefault('you', dict(name='Ada'))
    more.setdefault('them', dict(name='Ben'))
    return dict(more, question=q)


def offer(id, kind, name='', zone='Hand', mine=True, creature=False, **more):
    card = dict(id=int(id[1:] or 0) + 1, name=name, zone=zone, mine=mine, creature=creature)
    for key in ('power', 'toughness', 'tapped', 'sick', 'damage', 'counters', 'under'):
        if key in more:
            card[key] = more.pop(key)
    return dict(more, id=id, kind=kind, card=card)


PAGE_HARNESS = r"""
const assert=require('assert'),INPUT=JSON.parse(SENT());
let H={};
// A selector in its parts. They are remembered: taking it apart for every element took over half of the time.
const PARSED=new Map();
function parsed(sel){let p=PARSED.get(sel);if(p)return p;
    p=sel.split(',').map(one=>{const parts=one.trim().split(/\s*(>)\s*|\s+/).filter(x=>x),simple={};
        for(const x of parts)simple[x]=[...x.matchAll(/([#.]?)([\w-]+)|\[([\w-]+)\]/g)];return{parts,simple}});
    PARSED.set(sel,p);return p}
class El{
    constructor(tag,attrs={}){this.tagName=tag.toUpperCase();this.children=[];this.parent=null;this.own='';
        this.attrs={};this.dataset=new Proxy({},{set(o,k,v){o[k]=String(v);return true}});this.value='';this.disabled=false;this.hidden=false;this.open=false;
        this.scrollTop=this.scrollHeight=this.clientHeight=this.offsetTop=this.offsetWidth=this.offsetHeight=0;
        this.style={setProperty(k,v){this[k]=v}};this.className='';this.id='';
        for(const[k,v]of Object.entries(attrs))this.setAttribute(k,v===null?'':v);
        // a test can have every card of a hand from the nth on stand on a second line
        if(H&&H.wrap)Object.defineProperty(this,'offsetTop',{get:()=>this.parent&&this.parent.classList.contains('h')&&H.wrap&&this.parent.children.indexOf(this)>=H.wrap?60:0,set(){}});
        if(this.tagName=='TEXTAREA'){let t='';Object.defineProperty(this,'value',{get:()=>t,set:v=>{t=String(v).replace(/\r\n?/g,'\n')}})}}
    setSelectionRange(from,to){this.selection=[from,to]}
    get classList(){const e=this,has=()=>e.className.split(' ').filter(x=>x);
        return{contains:n=>has().includes(n),add(...n){e.className=[...new Set([...has(),...n])].join(' ')},
        remove(...n){e.className=has().filter(x=>!n.includes(x)).join(' ')},
        toggle(n,on){const want=on===undefined?!has().includes(n):!!on;this[want?'add':'remove'](n);return want}}}
    setAttribute(n,v){this.attrs[n]=String(v);if(n=='id')this.id=String(v);if(n=='class')this.className=String(v);
        if(n=='hidden')this.hidden=true;if(n.startsWith('data-'))this.dataset[n.slice(5)]=String(v);
        if(n=='value')this.value=String(v)}
    getAttribute(n){return n in this.attrs?this.attrs[n]:null}
    removeAttribute(n){delete this.attrs[n];if(n.startsWith('data-'))delete this.dataset[n.slice(5)]}
    get textContent(){return this.own+this.children.map(c=>c.textContent).join('')}
    set textContent(x){for(const c of this.children)c.parent=null;this.own=String(x);this.children=[]}
    get firstChild(){return this.children[0]||null}
    get lastChild(){return this.children[this.children.length-1]||null}
    get parentNode(){return this.parent}
    get isConnected(){let e=this;while(e.parent)e=e.parent;return e.tagName=='ROOT'}
    append(...all){for(const c of all)this.insertBefore(c,null)}
    insertBefore(c,ref){c.remove();c.parent=this;const i=ref?this.children.indexOf(ref):this.children.length;
        this.children.splice(i,0,c)}
    remove(){if(this.parent){this.parent.children.splice(this.parent.children.indexOf(this),1);this.parent=null}}
    cloneNode(){const e=new El(this.tagName);Object.assign(e,{own:this.own,className:this.className,id:this.id,attrs:{...this.attrs},style:{...this.style}});
        for(const[k,v]of Object.entries(this.dataset))e.dataset[k]=v;for(const c of this.children)e.append(c.cloneNode());return e}
    contains(e){for(;e;e=e.parent)if(e==this)return true;return false}
    matches(sel){if(sel==':focus-visible')return !this.clicked;return parsed(sel).some(({parts,simple})=>{
        const fits=(e,s)=>simple[s].every(m=>m[3]?m[3] in e.attrs||
            e.dataset[m[3].slice(5)]!==undefined:m[1]=='#'?e.id==m[2]:m[1]=='.'?e.classList.contains(m[2]):
            e.tagName==m[2].toUpperCase());
        const up=(e,i,direct)=>{if(i<0)return true;if(parts[i]=='>')return up(e,i-1,true);
            for(let p=e.parent;p;p=p.parent){if(fits(p,parts[i])&&up(p,i-1,false))return true;if(direct)return false}
            return false};
        return fits(this,parts[parts.length-1])&&up(this,parts.length-2,false)})}
    all(into=[]){for(const c of this.children){into.push(c);c.all(into)}return into}
    querySelectorAll(sel){return this.all().filter(e=>e.matches(sel))}
    querySelector(sel){return this.querySelectorAll(sel)[0]||null}
    closest(sel){for(let e=this;e&&e.matches;e=e.parent)if(e.matches(sel))return e;return null}
    getBoundingClientRect(){return H.rects&&H.rects(this)||{top:0,bottom:0,left:0,right:0,width:0,height:0}}
    scrollIntoView(){this.sought=(this.sought||0)+1}
    focus(options){H.document.activeElement=this;this.focused=options}
    click(){if(this.onclick&&!this.disabled)this.onclick({target:this})}
    select(){this.selected=true}
    showModal(){this.open=true}
    close(){this.open=false;(this.listeners||[]).forEach(f=>f())}
    addEventListener(type,f){if(type=='close')(this.listeners=this.listeners||[]).push(f)}
}
const tree=([tag,attrs,children,text])=>{const e=new El(tag,attrs);e.own=text;
    for(const c of children)e.append(tree(c));return e};

// the app's server: one game. A seat is told its question unless it says it has it
const SEATS=['Ada','Ben'];
function server(more){return Object.assign({id:'g1',live:true,people:['Ada'],frames:[picture()],
    decision:0,view:null,problem:'',revealed:[],pictures:1,posts:[],asked:[],refuse:'',down:false,
    hold:null,result:'',record:'',over:'',person:true,running:true,models:[]},more)}
function picture(more){const side=name=>({name,life:20,lib:50,hand:[{i:name=='Ada'?1:2,n:name=='Ada'?'Mountain':'Island'}],
    gy:[],ex:[],bf:[]});
    return Object.assign({turn:1,phase:'MAIN1',active:'Ada',players:SEATS.map(side),stack:[],nlog:0,log:[],at:0},more)}
// the friends' port (spec 063): a link opens one seat, and the answer has no other field
async function friendsPort(S,url,o,json){
    const path=url.split('?')[0];
    const refuse=(status,text)=>({status,json:async()=>{throw Error(text)}});
    const picture=path.startsWith('/picture/');
    if(!picture&&!['/game','/answer','/concede','/control'].includes(path))return refuse(404,'Not found.');
    if((o&&o.headers||{})['X-Magic-Seat']!==S.key)return refuse(403,'This link does not work.');
    // the pictures of spec 074
    if(picture){const key=path.slice(9);(S.got=S.got||[]).push(key);if(S.wait)await S.wait;
        const status=(S.status||{})[key]||200;if(status=='down')throw Error('down');
        return{status,arrayBuffer:async()=>{if(S.cut==key)throw Error('cut');
            return new TextEncoder().encode('RIFF....WEBP'+key).buffer}}}
    if(S.fails)return refuse(S.fails,'Something is wrong.');
    if(o.method=='POST'){const body=JSON.parse(o.body);S.posts.push([url,body]);
        if(S.hold){await S.hold;if(S.gone)return refuse(403,'This link does not work.')}
        const error=S.refuse;if(!error&&path=='/answer')S.decision=0;return json({error})}
    const q=new URLSearchParams(url.split('?')[1]),from=+q.get('from'),seat=S.seat;
    const pilots=['Ada','Ben'].map(n=>n==seat?'you':'a friend');
    if(!S.ready)return json({id:'',live:true,result:'',pilots,frames:[],feed:[],cards:{}});
    const frames=S.frames.slice(from).map(f=>Object.assign({},f,{players:f.players.map(p=>
        p.name==seat?p:Object.assign({},p,{hand:p.hand.map(()=>({i:0,n:''}))}))}));
    const a={id:S.game||'friend-1',live:S.live,result:S.result,pilots,frames,feed:[],cards:S.cards||{},
        seat:{name:seat,decision:S.decision,pictures:S.pictures,problem:S.problem,revealed:S.revealed,
            fullControl:!!S.full}};
    // the app sends a friend none: the page must show none even so
    if(S.coach)a.seat.coach=S.coach;
    if(S.keys)a.pictures=S.keys;
    if(S.decks)a.decks=S.decks;
    if(S.ended!=null)a.ended=S.ended;
    if(S.decision&&S.decision!=+q.get('decision')){const view=a.seat.view=JSON.parse(JSON.stringify(S.view));
        if(view.you){view.you.name=seat;view.them.name=seat=='Ben'?'Ada':'Ben'}
        if(S.names)a.seat.names=S.names}
    return json(a)}
async function serve(S,url,o){
    (S.all=S.all||[]).push([url,(o&&o.headers)||{},(o&&o.body)||'',o&&o.signal&&o.signal.aborted===false]);
    if(S.down)throw Error('down');
    const json=x=>({status:200,json:async()=>JSON.parse(JSON.stringify(x))});
    if(S.key)return friendsPort(S,url,o,json);
    // the deck builder (spec 060): the lists, one deck, check and save
    if(url=='/decks'){if(S.noDecks)throw Error('down');return json({formats:FORMATS,list:S.list})}
    if(url.startsWith('/deck?')){const id=decodeURIComponent(url.slice(9));if(S.holdDeck)await S.holdDeck;
        return json(S.texts[id]===undefined?{error:'There is no such deck.'}:
            Object.assign({},S.list.find(d=>d.id==id),{text:S.texts[id]}))}
    if(url=='/check'||url=='/save'){const body=JSON.parse(o.body);S.posts.push([url,body]);const reply=()=>S.reply;
        if(S.holdCheck)await S.holdCheck;if(reply()=='down')throw Error('down');return json(reply())}
    if(S.forbidden&&url.startsWith('/game?'))return{status:403,json:async()=>{throw Error('Forbidden.')}};
    if(o&&o.method=='POST'){const body=JSON.parse(o.body);S.posts.push([url,body]);
        if(S.hold)await S.hold;
        const error=S.refuse;if(!error&&url=='/answer')S.decision=0;return json({error})}
    const[path,query]=url.split('?');
    if(path=='/games')return json([]);
    if(url.startsWith('/picture/')){const key=url.slice(9);(S.got=S.got||[]).push(key);
        if(S.wait)await S.wait;
        const status=(S.status||{})[key]||200;if(status=='down')throw Error('down');
        return{status,blob:async()=>{(S.read=S.read||[]).push(key)}}}
    if(path=='/options'){const a=json(Object.assign({launch:true,running:S.running,note:'',error:S.error||'',
            decks:S.menuDecks||[{id:'red',name:'Mono-Red'}],models:S.models},S.person?{person:true}:{},S.builder?{builder:true}:{},
            S.friends?{friends:true}:{},S.link?{link:S.link}:{},S.canCoach?{coach:true}:{},
            S.nomodel?{nomodel:S.nomodel}:{},S.formats?{formats:S.formats}:{}));
        S.answered=(S.answered||0)+1;if(S.slow)await S.slow;return a}
    S.asked.push(url);if(url.includes('from=1000000')){S.limit=o&&o.signal&&o.signal.ms;if(S.hold)await S.hold}
    const q=new URLSearchParams(query),as=q.get('as'),from=+q.get('from');
    const hide=S.people&&S.live;
    const frames=S.frames.slice(from).map(f=>!hide?f:Object.assign({},f,{players:f.players.map(p=>
        p.name==as?p:Object.assign({},p,{hand:p.hand.map(()=>({i:0,n:''}))}))}));
    const a={id:S.id,live:S.live,frames,feed:[],cards:S.cards||{},result:S.result,record:S.record,over:S.over};
    if(S.keys)a.pictures=S.keys;
    if(!S.id)a.live=false;
    if(S.people)a.people=S.people;
    if(S.saved)a.coach=S.saved;
    if(S.ended!=null)a.ended=S.ended;
    // a server that told a watcher of the coach: the page is to show none even so
    if(S.tellsAll&&!a.seat)a.seat={coach:S.coach};
    if(S.pilots)a.pilots=S.pilots;
    if(S.decks)a.decks=S.decks;
    if(S.format)a.format=S.format;
    if(hide&&S.people.includes(as)){a.seat={name:as,decision:S.decision,pictures:S.pictures,problem:S.problem,
        revealed:S.revealed,fullControl:!!S.full};
        if(S.coach)a.seat.coach=S.coach;
        if(S.decision&&S.decision!=+q.get('decision')){a.seat.view=JSON.parse(JSON.stringify(S.view));
            // a saved view may be of the other seat
            if(a.seat.view.you){a.seat.view.you.name=as;a.seat.view.them.name=as=='Ben'?'Ada':'Ben'}
            // the card names of a question that asks for one (spec 086)
            if(S.names)a.seat.names=S.names}}
    return json(a)}

const settle=()=>new Promise(r=>setImmediate(()=>setImmediate(r)));
// sound (spec 078). S.audio stands in for AudioContext and writes down what is started, S.store for localStorage
const param=()=>({first:null,setValueAtTime(v){if(this.first==null)this.first=v},linearRampToValueAtTime(){},exponentialRampToValueAtTime(){}});
const wire=(more)=>Object.assign({connect(to){this.to=to;return to},stop(){}},more);
function audioStandIn(A){return class{
    constructor(){A.made++;if(A.throws)throw Error('no audio');this.state=A.state||'running';this.sampleRate=1000;this.destination={}}
    get currentTime(){return A.time===undefined?H.now/1000:A.time}
    resume(){A.resumed++;if(A.breaks)throw Error('broken');if(A.refuses)return Promise.reject(Error('refused'));return Promise.resolve().then(()=>{this.state='running'})}
    createGain(){if(A.mute)throw Error('mute');return wire({gain:param()})}
    createBiquadFilter(){return wire({frequency:param(),Q:param()})}
    createOscillator(){return wire({frequency:param(),start(t){A.played.push([this.frequency.first,t])}})}
    createBufferSource(){return wire({start(t){A.played.push([this.to.frequency.first,t])}})}
    createBuffer(channels,length){return{getChannelData:()=>new Float32Array(length)}}}}
const speakers=more=>Object.assign({made:0,resumed:0,played:[]},more);
const keeps=(all={})=>({all,getItem:k=>k in all?all[k]:null,setItem(k,v){all[k]=String(v)}});

// one load of the page
async function page(S,more){
    const root=new El('root');root.append(tree(INPUT.tree));
    const P={S,now:1000,timers:[],keys:[],ups:[],clicks:[],moves:[],ins:[],outs:[],scrolls:[],resizes:[],hashes:[],sized:new Map(),seq:0,
        reloads:0,replaced:[],copied:[],selected:null};H=P;
    P.location={hash:S.hash||'',reload(){P.reloads++}};
    P.navigator={clipboard:{writeText:async t=>{if(S.noClipboard)throw Error('refused');P.copied.push(t)}}};
    root.querySelector('#speed').value='800';
    // the markup has no body tag: a browser's body is around what follows the style
    const document={activeElement:null,body:root.querySelector('#nolink').parent,
        createElement:t=>new El(t),createElementNS:(ns,t)=>new El(t),elementFromPoint:()=>null,documentElement:{style:{},scrollTop:0,clientHeight:800,scrollHeight:800},querySelector:s=>root.querySelector(s),querySelectorAll:s=>root.querySelectorAll(s)};
    P.document=document;P.root=root;
    const later=(f,ms,every)=>{const id=++P.seq;P.timers.push({id,f,at:P.now+ms,every});return id};
    class Clock{static now(){return P.now}toLocaleTimeString(){return'1:00'}}
    // a scenario that sets S.wire answers /game in its own time
    const stopped=ms=>{if(!S.wire)return{ms};const c=new AbortController();later(()=>c.abort(),ms);return c.signal};
    await start(document,(u,o)=>S.wire&&u.startsWith('/game?')?S.wire(()=>serve(S,u,o),o.signal):serve(S,u,o),
        (f,ms)=>later(f,ms||0),(f,ms)=>later(f,ms,ms),Clock,
        {timeout:stopped},(t,f,c)=>{const to={keydown:P.keys,keyup:P.ups,click:P.clicks,mousemove:P.moves,scroll:P.scrolls,resize:P.resizes,hashchange:P.hashes,focusin:P.ins,focusout:P.outs}[t];if(to)c?to.unshift(f):to.push(f)},P.location,{replaceState(...a){P.replaced.push(a)}},
        class{constructor(f){this.f=f}observe(e){P.sized.set(e,this.f)}},q=>({matches:/reduce/.test(q)?!!S.still:!!more}),1280,800,P.navigator,
        S.audio&&audioStandIn(S.audio),S.store,id=>{const i=P.timers.findIndex(t=>t.id==id);if(i>=0)P.timers.splice(i,1)});
    P.$=s=>root.querySelector(s);
    P.pass=async ms=>{const end=P.now+ms;await settle();
        for(;;){const due=P.timers.filter(t=>t.at<=end).sort((a,b)=>a.at-b.at||a.id-b.id)[0];if(!due)break;
            P.now=due.at;if(due.every)due.at+=due.every;else P.timers.splice(P.timers.indexOf(due),1);
            due.f();await settle()}
        P.now=end;await settle()};
    // every button the person can see, by its words
    const seen=e=>{for(;e;e=e.parent)if(e.hidden||e.style.visibility=='hidden')return false;return true};
    P.buttons=where=>root.querySelector(where||'#ask').querySelectorAll('button').filter(seen);
    P.words=b=>b.firstChild?b.firstChild.textContent:b.textContent;
    P.names=where=>P.buttons(where).map(P.words);
    P.button=(name,where)=>{const b=P.buttons(where).find(b=>P.words(b)==name);
        assert(b,'no button '+name+' in '+JSON.stringify(P.names(where)));return b};
    P.press=async(name,detail,where)=>{const b=typeof name=='string'?P.button(name,where):name;
        if(!b.disabled&&b.onclick)b.onclick({target:b,detail:detail===undefined?1:detail});await settle()};
    P.off=b=>b.getAttribute('aria-disabled')=='true';
    const fire=async(all,key,repeat,target)=>{let stopped=false,done=false;
        for(const f of all){if(done)break;f({key,repeat,target:target||P.document.body,preventDefault(){stopped=true},
            stopImmediatePropagation(){done=true}})}
        await settle();return stopped};
    // the window was scrolled, or changed its size
    P.scroll=async()=>{for(const f of P.scrolls)f({});await settle()};
    P.resize=async()=>{for(const f of P.resizes)f({});await settle()};
    P.key=(key,repeat,target)=>fire(P.keys,key,repeat,target);
    P.up=(key,target)=>fire(P.ups,key,false,target);
    // a click as a browser gives it: to the element, then to the window
    P.click=async(e,detail)=>{const ev={target:e,detail:detail===undefined?1:detail,preventDefault(){},stopPropagation(){}};
        if(e.onclick)e.onclick(ev);for(const f of P.clicks)f(ev);await settle()};
    // a key on the element itself, then on the window, unless it is taken before
    P.type=async(e,key,repeat)=>{let done=false,up=false;const ev={key,repeat:!!repeat,target:e,preventDefault(){},
            stopPropagation(){done=true},stopImmediatePropagation(){done=true}};
        if(e.onkeydown)e.onkeydown(ev);if(!done)for(const f of P.keys){if(done)break;f(ev)}
        await settle()};
    P.let=async(e,key)=>{const ev={key,target:e,preventDefault(){},stopPropagation(){}};if(e.onkeyup)e.onkeyup(ev);await settle()};
    // the cards, players and stack entries that can be clicked, and one by its name
    P.can=()=>P.$('#table').querySelectorAll('.can');
    P.label=e=>e.getAttribute('aria-label');
    P.card=(name,where)=>{const e=P.$(where||'#table').all().find(e=>e.dataset.n==name);assert(e,'no card '+name);return e};
    P.list=()=>P.$('#opts').hidden?null:P.$('#opts').querySelectorAll('button').map(P.words);
    P.option=async(name,detail)=>{const b=P.$('#opts').querySelectorAll('button').find(b=>P.words(b)==name);
        assert(b,'no option '+name+' in '+JSON.stringify(P.list()));await P.click(b,detail)};
    P.pressed=()=>P.can().filter(e=>e.getAttribute('aria-pressed')=='true').map(e=>e.dataset.n||e.textContent);
    // how long the line above the question stays as it is
    P.lasts=async()=>{const was=P.q(),from=P.now;while(P.q()==was&&P.now<from+9000)await P.pass(10);return P.now-from};
    P.until=async line=>{for(let i=0;i<300&&P.q()!=line;i++)await P.pass(10);assert.strictEqual(P.q(),line)};
    // the question's title without 'Your move:' (spec 092), which stands exactly where the strip has its edge
    P.q=()=>{const t=P.$('#q').textContent,mine=t.startsWith('Your move: ');
        assert.strictEqual(mine,!P.$('#ask').hidden&&P.$('#ask').classList.contains('yours'),'the edge and the words: '+t);
        return mine?t[11].toUpperCase()+t.slice(12):t};
    P.panel=()=>!P.$('#ask').hidden;
    // the result, in the place of the question (spec 085), or else the question
    P.outcome=()=>{const e=P.root.all().find(e=>e.id=='end');return e?e.children.map(c=>c.textContent).join(' '):P.q()};
    P.posts=()=>S.posts.map(p=>p[1]);
    await P.pass(1000);
    return P}
// a question comes, and the person has had the time to read it
async function comes(P,view,decision,more){Object.assign(P.S,{view,decision},more);await P.pass(1000)}
"""
PAGE_SCENARIOS = r"""
const WORDS=[
    "theirs UPKEEP | Ben's turn: upkeep. | Goes on to the draw step.",
    "theirs DRAW | Ben's turn: draw step. | Goes on to the first main phase.",
    "theirs MAIN1 | Ben's turn: first main phase. | Goes on to combat.",
    "theirs COMBAT_BEGIN | Ben's turn: start of combat. | Goes on to attacks.",
    "theirs COMBAT_DECLARE_ATTACKERS | Ben's turn: no attackers. | Goes on to the end of combat.",
    "theirs COMBAT_END | Ben's turn: end of combat. | Goes on to the second main phase.",
    "theirs MAIN2 | Ben's turn: second main phase. | Goes on to the end step.",
    "theirs END_OF_TURN | Ben's turn: end step. | Goes on to your turn.",
    "mine UPKEEP | Your upkeep. | Goes on to the next step.",
    "mine DRAW | Your draw step. | Goes on to the next step.",
    "mine MAIN1 | Your first main phase. | Goes to combat. You can still play cards in your second main phase.",
    "mine COMBAT_BEGIN | Your start of combat. | Goes on to the next step.",
    "mine COMBAT_DECLARE_ATTACKERS | Your turn: no attackers. | Goes on to the end of combat.",
    "mine COMBAT_END | Your end of combat. | Goes on to the next step.",
    "mine MAIN2 | Your second main phase. | Goes on to the end step.",
    "mine END_OF_TURN | Your end step. | Ends your turn.",
    "theirs COMBAT_DECLARE_ATTACKERS | Ben's turn: after attacks. | Goes on to blocks.",
    "theirs COMBAT_DECLARE_BLOCKERS | Which creatures block? Click a creature, then what it blocks. | ",
    "theirs COMBAT_DECLARE_BLOCKERS | Ben's turn: after blocks. | Goes on to damage.",
    "theirs COMBAT_FIRST_STRIKE_DAMAGE | Ben's turn: first strike damage. | Goes on to the next step of combat.",
    "theirs COMBAT_DAMAGE | Ben's turn: combat damage. | Goes on to the end of combat.",
    "mine COMBAT_DECLARE_ATTACKERS | Which creatures attack? Click them. | ",
    "mine COMBAT_DECLARE_ATTACKERS | Your attack, after attackers. | Goes on to blocks.",
    "mine COMBAT_DECLARE_BLOCKERS | Your turn: after blocks. | Goes on to the next step.",
    "mine COMBAT_FIRST_STRIKE_DAMAGE | Your turn: first strike damage. | Goes on to the next step.",
    "mine UPKEEP | Choose a target for Shock: Shock deals 2 damage to any target. | ",
    "mine UPKEEP | Your Shock is on the stack. | Lets your spell resolve.",
    "mine UPKEEP | Choose a target for Prodigal Pyromancer: {T}: Prodigal Pyromancer deals 1 damage to any target. | ",
    "mine UPKEEP | Your ability of Prodigal Pyromancer is on the stack. | Lets your ability resolve.",
    "mine UPKEEP | Your spell or ability from Shock is on the stack. | Lets it resolve.",
    "mine MAIN1 | Your Raging Goblin is on the stack. | Lets your spell resolve.",
    "mine MAIN1 | Your ability of Soul Warden is on the stack. | Lets your ability resolve.",
    "mine COMBAT_DAMAGE | Your turn: combat damage. | Goes on to the next step.",
    "mine CLEANUP | Discard down to your hand size. Click them. Pick 2. | ",
    "mine CLEANUP | Which of your triggers happens first? Pick them in that order. | ",
    "mine CLEANUP | Your ability of Bone Miser is on the stack. | Lets your ability resolve.",
    "mine CLEANUP | Your cleanup step. | Goes on to the next step.",
    "theirs CLEANUP | Ben has an ability of Bone Miser on the stack. | Bone Miser resolves.",
    "theirs CLEANUP | Ben's turn: cleanup step. | Goes on to your turn."];
const V=name=>JSON.parse(JSON.stringify(INPUT.views[name][0])),eq=assert.deepStrictEqual;
// the card names of a question (spec 086)
const NAMED=(all,mine,about)=>({all,mine:mine||[],about:about||all.map(()=>'Land\n{T}: Add {C}.')});
// a small question made by hand
const ask=(kind,choices,more)=>Object.assign({phase:'MAIN1',yourTurn:true,you:{name:'Ada'},them:{name:'Ben'},
    question:{kind,title:'',min:1,max:1,choices}},more);
const way=(id,kind)=>({id,kind:kind||id,label:id});
const creature=(id,card,name,other)=>({id,kind:'attack',label:id,other,card:{id:card,name,zone:'Battlefield',mine:true,creature:true,power:2,toughness:2}});
// which of the elements of spec 067 a person can see
const shownCoach=P=>['#coach','#coaching','#advice'].filter(x=>{for(let e=P.$(x);e;e=e.parent)if(e.hidden)return false;return true})
    .concat(P.$('#table').querySelectorAll('.coach').map(()=>'mark'));
const SCENARIOS={
async loads(){
    const view=V('land');view.hand=[{id:1,name:'Mountain'},{id:2,name:'Shock'}];
    const S=server({decision:5,view});const P=await page(S);
    eq(S.asked.slice(0,2),['/game?id=live&from=0&feed=0','/game?id=live&from=0&feed=0&as=Ada&decision=0']);
    eq(S.asked.at(-1),'/game?id=live&from=1&feed=0&as=Ada&decision=5');
    eq([P.panel(),P.q()],[true,'Your first main phase.']);
    assert(P.names('#ch').includes('Play Mountain ×5'),P.names('#ch'));
    eq(P.names('#pass'),['Pass','Pass this phase','End turn']);
    assert(P.$('#pass').textContent.includes('Goes to combat.'));
    // the board is that of the view: the lands there are those of the view, not of the picture
    assert(P.$('.me').textContent.includes('Mountain'));
    eq(P.$('.me').querySelectorAll('.h > .c').map(c=>c.dataset.n),['Mountain','Shock'],'your hand');
    assert(!P.$('.them').textContent.includes('Island in'),'their hand');
    // a reload asks the same way and shows the same question
    S.asked=[];const again=await page(S);
    eq(S.asked.slice(0,2),['/game?id=live&from=0&feed=0','/game?id=live&from=0&feed=0&as=Ada&decision=0']);
    eq(again.q(),'Your first main phase.')},
async answers(){
    const view=V('land');view.hand=[{id:1,name:'Mountain'},{id:2,name:'Shock'}];
    const S=server({decision:5,view});const P=await page(S);
    let free;S.hold=new Promise(r=>free=r);
    const play=P.button('Play Mountain ×5'),pass=P.button('Pass');
    await P.press(play);await P.press(play,2);await P.press(pass);await P.press(play);
    eq(S.posts,[['/answer',{as:'Ada',game:'g1',decision:5,answer:'#0'}]]);
    eq(P.buttons('#moves').map(P.off),P.buttons('#moves').map(()=>true),'all off while it is on its way');
    S.hold=null;free();await settle();
    await P.press(play);eq(S.posts.length,1,'off until the next question');
    // without a new picture the board stays that of the view
    await P.pass(1000);
    eq(P.$('.me').querySelectorAll('.h > .c').length,2,'the hand of the view');
    // the next question
    S.asked=[];await comes(P,V('ok'),6);
    eq(P.q(),'Ben has Raging Goblin on the stack. Floating: {R}. It is gone when this step ends.');
    assert(!P.off(P.button('Let it resolve')));
    await P.press('Let it resolve');
    eq(P.posts().at(-1),{as:'Ada',game:'g1',decision:6,answer:'ok'})},
async pickACardName(){
    const names=NAMED(['Barad-d\u00fbr','Hallowed Fountain','Island',"Urza's Saga"]);
    const S=server({decision:5,view:V('name'),names});const P=await page(S);let box=P.$('#card');
    const rows=()=>P.$('#names').children,marked=()=>rows().filter(r=>r.getAttribute('aria-selected')=='true').map(r=>r.own);
    const type=t=>{box.value=t;box.oninput()};
    eq([box.getAttribute('role'),box.getAttribute('aria-controls'),P.$('#names').getAttribute('role')],['combobox','names','listbox']);
    type('fount');eq(rows().map(r=>r.own),['Hallowed Fountain']);assert(P.off(P.button('Done')));
    await P.press(rows()[0]);eq([box.value,S.posts],['Hallowed Fountain',[]]);
    assert(!P.off(P.button('Done')));await P.press('Done');eq(P.posts().map(x=>x.answer),['Hallowed Fountain']);
    await comes(P,V('name'),6,{names});box=P.$('#card');type('a');
    const all=rows().map(r=>r.own);assert(all.length>2,all.join());
    await P.type(box,'ArrowDown');await P.type(box,'ArrowDown');
    eq([marked(),box.getAttribute('aria-activedescendant')],[[all[1]],'name-1']);
    await P.type(box,'ArrowUp');eq(marked(),[all[0]]);
    await P.type(box,'Escape');eq([marked(),box.getAttribute('aria-activedescendant')],[[],null]);
    // a held Enter neither picks a marked name nor sends one
    await P.type(box,'ArrowDown');await P.type(box,'Enter',true);eq([box.value,S.posts.length,marked()],['a',1,[all[0]]]);
    // typing takes the mark away
    type('al');type('a');eq([marked(),box.getAttribute('aria-activedescendant')],[[],null]);
    await P.type(box,'ArrowDown');await P.type(box,'Enter');eq([box.value,S.posts.length,marked()],[all[0],1,[]]);
    await P.type(box,'Enter',true);eq(S.posts.length,1,'held down');
    await P.type(box,'Enter');eq(P.posts().map(x=>x.answer),['Hallowed Fountain',all[0]]);
    await comes(P,V('name'),7,{names});box=P.$('#card');type('BARAD dur');await P.type(box,'Enter');
    eq(P.posts().at(-1).answer,'Barad-d\u00fbr')},
async noName(){
    const names=NAMED(['Hallowed Fountain',"Urza's Saga"]),WRONG='No card has exactly this name. Pick one from the list.';
    const S=server({decision:5,view:V('name'),names});const P=await page(S);let box=P.$('#card');
    const type=t=>{box.value=t;box.oninput()},said=()=>P.$('#wrong').textContent;
    eq(said(),'');
    for(const text of['halowed fontain','Hallowed','saga']){type(text);eq(said(),WRONG,text);
        assert(P.off(P.button('Done')),text);await P.press('Done');await P.type(box,'Enter');eq(S.posts,[],text)}
    type('qqqq');eq(said(),'No card like this can be named here.');
    type(' urzas saga ');eq(said(),'');await P.type(box,'Enter');eq(P.posts().map(x=>x.answer),["Urza's Saga"]);
    await comes(P,V('name'),6,{names:NAMED([])});eq(said(),'No card like this can be named here.')},
async boxWithoutNames(){
    const S=server({decision:5,view:V('name')});const P=await page(S);const box=P.$('#card');
    eq([P.$('#names'),box.getAttribute('role')],[null,null]);
    box.value=' Anything at all ';box.oninput();assert(!P.off(P.button('Done')));await P.type(box,'Enter');
    eq(P.posts().map(x=>x.answer),['Anything at all'])},
async namesAsText(){
    const bad='<img src=x onerror=alert(1)>';
    const S=server({decision:5,view:V('name'),names:NAMED([bad],[bad],['Land\n<b>{T}</b> img'])});
    const P=await page(S);const box=P.$('#card'),row=()=>P.$('#names').children[0];
    eq([row().own,row().children.map(c=>c.tagName)],[bad,['EM']]);
    box.value='img land';box.oninput();eq(row().children[0].textContent,'In your deck \u00b7 <b>{T}</b> img');
    eq(P.$('#ch').all().filter(e=>/^(IMG|B)$/.test(e.tagName)),[]);
    await P.press(row());eq(box.value,bad)},
async namesShown(){
    const names=NAMED(['Blood Crypt','Breeding Pool','Hallowed Fountain','Island','Sacred Foundry','Steam Vents','Temple Garden'],['Blood Crypt','Temple Garden']);
    const view=V('name');view.them.name='Ben';view.them.hand=[{name:'Island'}];
    view.them.battlefield=[{id:901,name:'Sacred Foundry',faceDown:true,zone:'Battlefield'}];
    view.said=[{kind:'revealed',zone:'Hand',cards:[{name:'Breeding Pool'}],of:1}];
    const first=picture();first.players[1].gy=[{i:902,n:'Hallowed Fountain'}];first.players[0].gy=[{i:903,n:'Island'}];
    const S=server({decision:5,view,names,frames:[first],revealed:[{pictures:1,zone:'Hand',cards:['Steam Vents'],of:1}]});
    const P=await page(S);const box=P.$('#card'),rows=()=>P.$('#names').children.map(r=>r.textContent);
    eq(rows(),['Breeding PoolBen has shown it','Hallowed FountainBen has shown it','Steam VentsBen has shown it','Blood CryptIn your deck','Temple GardenIn your deck']);
    box.value='e';box.oninput();
    eq(rows(),['Breeding PoolBen has shown it','Hallowed FountainBen has shown it','Steam VentsBen has shown it','Temple GardenIn your deck','Sacred Foundry'])},
async pickADescribedCard(){
    const reef='Land\nblue black\n{T}: Add {U} or {B}.\n{2}{U}{B}: Until end of turn, Restless Reef becomes a 4/4 blue and black Shark creature. It\'s still a land.';
    const lands=[...'ABCDEFGHIJKL'].map(x=>'Cave '+x);
    const all=[...lands,'Restless Reef','Shark Typhoon'];
    const about=all.map(n=>n=='Restless Reef'?reef:n=='Shark Typhoon'?'Enchantment\nblue\nCycling {X}{1}{U}':'Land\n{T}: Add {C}.');
    const names=NAMED(all,[],about);
    const S=server({decision:5,view:V('name'),names});const P=await page(S);let box=P.$('#card');
    const rows=()=>P.$('#names').children,type=t=>{box.value=t;box.oninput()};
    type('shark');eq(rows().map(r=>r.own),['Shark Typhoon','Restless Reef']);
    assert(rows()[1].textContent.startsWith('Restless Reef{2}{U}{B}: Until end of turn'),rows()[1].textContent);
    type('add land');eq([rows().length,P.$('#fits').textContent],[8,'13 cards fit. Add a word.']);
    type('shark land');eq([rows().map(r=>r.own),P.$('#fits').textContent],[['Restless Reef'],'']);
    assert(P.off(P.button('Done')));await P.type(box,'Enter');await P.press('Done');eq(S.posts,[],'a description is never sent');
    await P.press(rows()[0]);eq([box.value,S.posts],['Restless Reef',[]]);await P.type(box,'Enter');
    await comes(P,V('name'),6,{names});box=P.$('#card');type('shark land');
    await P.type(box,'ArrowDown');await P.type(box,'Enter');eq([box.value,S.posts.length],['Restless Reef',1]);
    await P.type(box,'Enter');eq(P.posts().map(x=>x.answer),['Restless Reef','Restless Reef'])},
async doubleClick(){
    const names=NAMED(['Academy Ruins','Cave','Cave of Koilos'],['Academy Ruins','Cave']);
    const S=server({decision:5,view:V('name'),names});const P=await page(S);const box=P.$('#card');
    const rows=()=>P.$('#names').children,own=()=>rows().map(r=>r.own);
    eq(own(),['Academy Ruins','Cave']);
    // the second of a double click hits what the first has put there
    await P.press(rows()[1]);eq(own(),['Cave','Cave of Koilos']);
    await P.press(rows()[1],2);eq(box.value,'Cave','a double click');
    await P.press(rows()[1],3);eq(box.value,'Cave');
    // two quick clicks on two names are two picks
    await P.press(rows()[1]);eq(box.value,'Cave of Koilos');await P.press(rows()[0]);eq(box.value,'Cave of Koilos');
    await P.type(box,'Enter');eq(P.posts().map(x=>x.answer),['Cave of Koilos'])},
// a try ends when nothing at all has arrived for 10 seconds, and not while data keeps coming
async silence(){
    const names=NAMED(['Barad-d\u00fbr','Island']);
    // an answer that arrives as the scenario says
    const wire=signal=>{const got=[],waiting=[];
        signal.addEventListener('abort',()=>waiting.splice(0).forEach(w=>w[1](Error('given up'))));
        const read=()=>got.length?Promise.resolve(got.shift()):signal.aborted?Promise.reject(Error('given up')):
            new Promise((ok,no)=>waiting.push([ok,no]));
        const feed=value=>{const x={done:!value,value};waiting.length?waiting.shift()[0](x):got.push(x)};
        const json=async()=>{const all=[];for(;;){const x=await read();if(x.done)return JSON.parse(Buffer.concat(all));all.push(x.value)}};
        return{feed,response:{status:200,json,body:{getReader:()=>({read})}}}};
    for(const S of[server({decision:5,view:V('name'),names}),friend('Ada',{ready:true,decision:5,view:V('name'),names})]){
        const P=await page(S),tries=[],lost=()=>P.$('#notice').textContent.includes('lost the connection');
        S.wire=(get,signal)=>new Promise((answer,no)=>{signal.addEventListener('abort',()=>no(Error('given up')));
            tries.push({get,signal,answer,at:P.now})});
        const next=async()=>{const n=tries.length;for(let i=0;i<100&&tries.length==n;i++)await P.pass(100);
            assert(tries.length>n,'no next try');return tries.at(-1)};
        // given up 10 seconds after `from`, and not before
        const givenUp=async(t,from,what)=>{await P.pass(from+9900-P.now);assert(!t.signal.aborted,what+': too early');
            await P.pass(200);assert(t.signal.aborted,what+': not given up')};
        let t=await next();await givenUp(t,t.at,'no answer');assert(!lost(),'one failed try');
        // the beginning of an answer, and then nothing
        t=await next();let w=wire(t.signal);await P.pass(9000);t.answer(w.response);await P.pass(9000);
        assert(!t.signal.aborted,'the head arrived');w.feed(Buffer.from('{"id"'));await P.pass(0);
        await givenUp(t,P.now,'silent in the middle');assert(lost(),'two failed tries');
        // a slow line: a piece every 9 seconds, and one piece ends in the middle of a letter
        S.decision=6;t=await next();const n=tries.length;w=wire(t.signal);
        const all=Buffer.from(JSON.stringify(await(await t.get()).json())),cut=all.indexOf('\u00fb')+1;
        assert(cut>1);await P.pass(9000);t.answer(w.response);
        for(const part of[all.subarray(0,20),all.subarray(20,cut),all.subarray(cut,cut+30),all.subarray(cut+30)]){
            await P.pass(9000);w.feed(part);await P.pass(0)}
        eq([t.signal.aborted,tries.length],[false,n],'one try, which goes on');
        w.feed(null);await P.pass(0);assert(!lost(),'back');
        const box=P.$('#card');box.value='barad';box.oninput();eq(P.$('#names').children.map(r=>r.own),['Barad-d\u00fbr'])}},
async soon(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    await P.press('Pass');S.asked=[];await P.pass(1900);
    assert(S.asked.length>=12&&S.asked.length<=18,'every 0.15 s: '+S.asked.length);
    assert(S.asked[0].endsWith('&decision=0'));
    eq(P.q(),'Waiting for Ben');S.asked=[];await P.pass(2000);S.asked=[];await P.pass(2000);
    eq(S.asked.length,4,'then every 0.5 s')},
async refused(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    S.refuse='That question is no longer open.';
    await P.press('Pass');
    assert(P.$('#told').textContent.includes('That question is no longer open.'));
    assert(!P.off(P.button('Pass')),'on again');
    await P.pass(1000);assert(P.$('#told').textContent.includes('no longer open'),'it stays');
    S.refuse='';await P.press('Pass');eq(S.posts.length,2);
    // refused by the game: the table asks again with the reason, under the same number
    const view=V('land');view.said=[{kind:'error',text:'illegal discard'}];
    await comes(P,view,5);
    assert(P.$('#told').textContent.includes('illegal discard'),P.$('#told').textContent);
    assert(!P.off(P.button('Pass')));
    // and a card name that the table rejected opens the question again
    await P.press('Pass');await comes(P,V('land'),5,{problem:'not an answer: deck'});
    assert(P.$('#told').textContent.includes('not an answer: deck'));assert(!P.off(P.button('Pass')))},
async lostAnswer(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    S.down=true;await P.press('Pass');
    assert(P.$('#told').textContent.includes('no answer'),P.$('#told').textContent);
    await P.pass(2000);assert(P.off(P.button('Pass')),'off without a server');
    await P.press('Pass');S.down=false;await P.press('Pass');eq(S.posts.length,0,'still not live');
    await P.pass(1000);assert(!P.off(P.button('Pass')));
    await P.press('Pass');eq(S.posts.length,1);
    // a server that is back with no game has no question
    Object.assign(S,{id:'',people:null,frames:[]});await P.pass(2000);eq(P.panel(),false)},
async readFirst(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    Object.assign(S,{decision:6,view:V('ok')});
    while(!P.names().includes('Let it resolve'))await P.pass(50);
    await P.press('Let it resolve');eq(S.posts,[],'within 0.4 s of the question');
    await P.pass(300);await P.press('Let it resolve');eq(S.posts,[]);
    await P.pass(200);await P.press('Let it resolve',2);eq(S.posts,[],'the second press of a double click');
    await P.press('Let it resolve');eq(S.posts.length,1);
    // a choice about a card is held to the same
    Object.assign(S,{decision:7,view:V('words')});
    while(!P.names().includes('Cast Duress, {B}'))await P.pass(50);
    await P.press('Cast Duress, {B}');eq(S.posts.length,1);
    await P.pass(500);await P.press('Cast Duress, {B}',2);eq(S.posts.length,1);
    await P.press('Cast Duress, {B}');eq(S.posts.length,2)},
async keys(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    const b=P.button('Pass');
    eq([await P.key('Enter',true,b),await P.key(' ',true,b),await P.key('Enter',false,b),await P.key('Tab',true,b)],
        [true,true,false,false],'a held key presses once');
    // Space in the panel scrolls what is there, and does not pause the pictures
    let plays=0;P.$('#play').click=()=>plays++;
    const inside=P.$('#forge').querySelector('ul');assert(inside);
    await P.key(' ',false,inside);await P.key(' ',false,P.$('#q'));eq(plays,0);await P.key(' ');eq(plays,1);
    // the focus is not moved to a new question, nor left on a button that is gone
    const outside=P.$('#prev');outside.focus();await comes(P,V('ok'),6);eq(P.document.activeElement,outside);
    P.button('Let it resolve').focus();await comes(P,V('land'),7);eq(P.document.activeElement,P.$('#ask'))},
async land(){
    const S=server({decision:5,view:V('land2')});const P=await page(S);
    for(const name of ['Pass','Pass this phase','End turn']){
        await P.press(name);
        eq([P.$('#sure').open,P.$('#st').textContent],[true,'You can still play a land this turn. End your turn anyway?']);
        eq(P.document.activeElement,P.$('#back'));eq(P.$('#yes').textContent,'End turn');
        await P.pass(500);await P.press(P.$('#back'));eq(P.$('#sure').open,false)}
    eq(S.posts,[]);
    await P.press('End turn');await P.press(P.$('#yes'));eq(S.posts,[],'too soon');
    await P.pass(500);await P.press(P.$('#yes'),2);eq(S.posts,[],'a double click');
    await P.press(P.$('#yes'));eq(P.posts(),[{as:'Ada',game:'g1',decision:5,answer:'turn'}]);
    eq(P.$('#sure').open,false);
    // without a land to play there is nothing to ask
    await comes(P,V('chosen'),6);await P.press('End turn');eq(P.$('#sure').open,false);eq(S.posts.length,2);
    // the dialog goes with its question, and its button answers no other
    await comes(P,V('land2'),7);await P.press('Pass');eq(P.$('#sure').open,true);
    await comes(P,V('land'),8);eq(P.$('#sure').open,false);await P.press(P.$('#yes'));eq(S.posts.length,2)},
async twoTabs(){
    const S=server({decision:5,view:V('land')});const A=await page(S),B=await page(S);
    H=A;await A.press('Pass');H=B;await B.pass(1000);
    eq([B.q(),B.names('#ch')],['Waiting for Ben',[]])},
async attack(){
    const view=ask('attack',[creature('#0',1,'Bear'),creature('#1',1,'Bear',9),creature('#2',2,'Bear'),creature('#3',2,'Bear',9),creature('#4',3,'Ox')],
        {phase:'COMBAT_DECLARE_ATTACKERS'});
    view.you.battlefield=[];view.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];
    Object.assign(view.question,{min:0,max:3});
    const S=server({decision:5,view});const P=await page(S);
    eq(P.names('#moves'),['Attack with all','Done','No attack','Bear 2/2 attacks Ben ×2','Bear 2/2 attacks Jace (loyalty 4) ×2','Ox 2/2 attacks Ben']);
    const pressed=()=>P.buttons('#ch').filter(b=>b.getAttribute('aria-pressed')=='true').map(P.words);
    const face=P.buttons('#ch')[3],jace=P.buttons('#ch')[4];
    assert(!P.off(P.button('Done')),'none is enough');
    // each press picks one more, and after the last takes them back
    await P.press(face);eq(pressed(),['Bear 2/2 attacks Ben, 1 of 2 picked']);
    await P.press(face,2);eq(pressed(),['Bear 2/2 attacks Ben, 2 of 2 picked']);
    await P.press(face,3);eq(pressed(),[]);
    await P.press(face);await P.press(face);
    // an attacker has one target: picking it for another moves it
    await P.press(jace);eq(pressed(),['Bear 2/2 attacks Ben, 1 of 2 picked','Bear 2/2 attacks Jace (loyalty 4), 1 of 2 picked']);
    eq(S.posts,[]);await P.press('Done');eq(P.posts()[0].answer,'#2;#1');
    // a creature that attacks nobody yet goes first
    await comes(P,view,6);await P.press(P.buttons('#ch')[4]);await P.press(P.buttons('#ch')[3]);
    await P.press('Done');eq(P.posts()[1].answer,'#1;#2');
    const other=JSON.parse(JSON.stringify(view));other.question.choices.reverse();
    Object.assign(S,{decision:7,view:other});
    while(!P.names().includes('Ox 2/2 attacks Ben'))await P.pass(50);
    await P.press(P.buttons('#ch')[3]);eq(pressed(),[],'too soon to pick');
    await P.pass(500);await P.press('Attack with all');await P.press('Done');eq(P.posts()[2].answer,'#4;#2;#0');
    await comes(P,view,8);await P.press('Attack with all');eq(S.posts.length,3,'it only picks');
    await P.press('Attack with all');await P.press('Done');eq(P.posts()[3].answer,'#0;#2;#4');
    await comes(P,view,9);await P.press('No attack');eq(P.posts()[4].answer,'none')},
async block(){
    const hit=(id,card,other)=>({id,kind:'block',label:id,other,card:{id:card,name:'Wall',mine:true,creature:true,toughness:4,zone:'Battlefield'}});
    const view=ask('block',[hit('#0',1,8),hit('#1',1,9)],{});
    view.them.battlefield=[8,9].map(id=>({id,name:'Goblin',creature:true,power:1,toughness:1,zone:'Battlefield'}));
    Object.assign(view.question,{min:0,max:2});
    const S=server({decision:5,view});const P=await page(S);
    eq(P.names('#moves'),['Done','No block','Wall 0/4 blocks Goblin 1/1 (1)','Wall 0/4 blocks Goblin 1/1 (2)']);
    const [,,one]=P.buttons('#ch');
    await P.press(one);await P.press(one);await P.press('Done');eq(P.posts()[0].answer,'none');
    // one creature blocks one attacker
    await comes(P,view,6);const [,,c,d]=P.buttons('#ch');await P.press(c);await P.press(d);eq(P.buttons('#ch').map(x=>x.getAttribute('aria-pressed')).slice(2),['false','true']);
    await P.press('Done');eq(P.posts()[1].answer,'#1')},
async several(){
    const view=V('discard');Object.assign(view.question,{min:2,max:2});
    Object.assign(view.said[0],{cards:view.said[0].cards.slice(0,2),of:4});
    const S=server({decision:5,view,revealed:[{pictures:1,zone:'Hand',cards:['Shock'],of:3}]});const P=await page(S);
    assert(P.q().endsWith('Pick 2.'),P.q());
    eq([P.names('#moves')[0],P.names('#moves').includes('None')],['Done',false],'no None when some must be picked');
    assert(P.off(P.button('Done')));await P.press('Done');eq(S.posts,[]);
    const two=P.buttons('#ch')[1];await P.press(two);assert(P.off(P.button('Done')));await P.press(two);
    assert(!P.off(P.button('Done')));await P.press(P.buttons('#ch')[2]);
    assert(P.off(P.button('Done')),'one too many');await P.press(P.buttons('#ch')[2]);
    assert(P.$('#told').textContent.includes("You were shown Ben's hand: Raise the Alarm, Boggart Brute (2 of 4 cards)"),P.$('#told').textContent);
    assert(P.$('#acts').textContent.includes("You were shown Ben's hand: Shock (1 of 3 cards)"),P.$('#acts').textContent);
    await P.press('Done');eq(P.posts()[0].answer,'#0;#2');
    // one of at most one, or none of it
    await comes(P,V('targets'),6);eq(P.names('#moves').at(-1),'None','after the choice of one');
    await P.press('None');eq(P.posts()[1].answer,'none');
    await comes(P,V('targets'),7);await P.click(P.card('Gravedigger','.me'));eq(P.posts()[2].answer,'#1')},
async order(){
    const S=server({decision:5,view:V('order'),store:keeps({triggers:'own'})});const P=await page(S);
    const all=P.buttons('#ch').filter(b=>!['Done','None'].includes(P.words(b)));eq(P.words(P.buttons('#ch')[0]),'Done');
    assert(P.off(P.button('Done')));await P.press(all[1]);assert(!P.off(P.button('Done')));
    eq(P.$('#picked').children.map(c=>c.textContent.slice(0,6)),['Nova H','Impact']);
    await P.press('Start over');eq(P.$('#picked').children,[]);
    await P.press(all[1]);await P.press(all[1]);await P.press(all[0]);
    eq(P.$('#picked').children.map(c=>c.textContent.slice(0,6)),['Nova H','Impact']);
    await P.press('Done');eq(P.posts()[0].answer,'#0;#1')},
async name(){
    const S=server({decision:5,view:V('name')});const P=await page(S);
    const box=P.$('#card');assert(P.off(P.button('Done')));
    box.value='  Watery Grave ';box.oninput();assert(!P.off(P.button('Done')));
    box.onkeydown({key:'Enter',repeat:true,preventDefault(){}});await settle();eq(S.posts,[],'held down');
    box.onkeydown({key:'Enter',preventDefault(){}});await settle();eq(P.posts()[0].answer,'Watery Grave')},
async taps(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    assert(!P.names('#ch').some(n=>n.startsWith('Tap Mountain')));
    await P.press('Tap lands yourself');eq(S.posts,[]);
    await P.press('Tap Mountain for R ×2');eq(P.posts()[0].answer,'#5')},
async unseen(){
    const S=server({decision:5,view:{line:3,error:'x'}});const P=await page(S);
    eq(P.q(),'Forge could not describe this question. Only Stop and Concede are left.');
    eq(P.names('#moves'),[]);assert(P.names('header').includes('Concede'))},
async lookingBack(){
    const S=server({decision:5,view:V('land'),frames:[picture(),picture({at:1,nlog:1})],pictures:2});const P=await page(S);
    await P.press(P.$('#prev'));
    eq([P.q(),P.names('#moves')],['You are looking back. The game waits. Press Live to go on.',[]]);
    eq(P.$('.me').querySelectorAll('.c').length,1,'the older picture');
    S.asked=[];await P.pass(2000);eq(P.q().slice(0,20),'You are looking back');
    await P.press(P.$('#live'));eq(P.q(),'Your first main phase.');
    await P.press('Pass');eq(S.posts,[],'the question is new on the page');
    await P.pass(500);await P.press('Pass');eq(S.posts.length,1)},
async ends(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    await P.press('Pass');
    Object.assign(S,{live:false,result:'Ben wins on turn 1',over:'Finished.'});S.asked=[];await P.pass(1000);
    eq(S.asked[1].replace(/&as.*/,''),'/game?id=live&from=0&feed=0','everything from 0');
    eq([P.panel(),P.outcome(),P.names('#moves')],[true,'You lose The game ended on your turn 1.',[]]);
    assert(P.$('.them').querySelectorAll('.c').some(c=>c.textContent.includes('Island')),'both hands');
    assert(!P.names().includes('Concede'));
    // Start: nothing of the last game stands there as the next one's
    await P.press(P.$('#go'));await P.pass(1000);eq(P.panel(),false,'after Start');
    Object.assign(S,{id:'g2',live:true,result:'',over:'',decision:0,view:null});await P.pass(2000);
    eq([P.panel(),P.q(),P.$('#told').textContent],[true,'Waiting for Ben','']);
    // and a game of Forge's AIs after it has no panel
    Object.assign(S,{id:'g3',people:null});await P.pass(2000);
    eq([P.panel(),P.$('#concede').hidden],[false,true])},
async concedeInPanel(){
    const S=server({decision:5,view:V('land'),frames:[picture(),picture({at:1,nlog:1})],pictures:2});const P=await page(S);
    const give=P.$('#concede'),there=()=>P.buttons('header').includes(give);
    // at the top of the page since spec 076, and not among the choices, which are rebuilt and switched off
    assert(give.parent===P.$('header')&&!P.$('#ask').contains(give));
    eq([P.words(give),there()],['Concede',true],'during a question');
    await P.press(P.$('#prev'));eq([P.q().slice(0,20),there()],['You are looking back',true]);
    await P.press(P.$('#live'));await P.pass(500);await P.press('Pass');
    eq([P.q(),there()],['Waiting for Ben',true]);
    S.frames.push(picture({at:2,nlog:2,log:['Land: Ben played Swamp (3)']}));S.pictures=3;await P.until('Ben played Swamp');
    assert(there(),'while the moves are shown one by one');
    await comes(P,{line:3,error:'x'},6);await P.pass(3000);
    eq([P.q().slice(0,30),there()],['Forge could not describe this ',true]);
    Object.assign(S,{live:false,result:'Ben wins on turn 1',over:'Finished.'});await P.pass(2000);
    eq([P.panel(),P.outcome(),give.hidden],[true,'You lose The game ended on your turn 1.',true],'over');
    Object.assign(S,{id:'old'});P.$('#pick').onchange({target:{value:'old'}});await P.pass(1000);
    eq([P.panel(),give.hidden],[false,true],'a replay');
    // a game whose first question has not come
    const W=await page(server({}));
    eq([W.q(),W.names('header').includes('Concede')],['Waiting for Ben',true])},
async fullControl(){
    const mine=ask('priority',[way('pass'),way('next'),way('turn')]);
    const theirs=(phase,more)=>ask('priority',[way('pass'),way('next')],Object.assign({phase,yourTurn:false,turn:4},more));
    const S=server({decision:5,view:mine});const P=await page(S);const b=P.$('#full');
    // what the strip says, from the top: Full control while that is on, then the question
    const strip=()=>(P.$('#fullsaid').hidden?'':P.$('#fullsaid').textContent+'. ')+P.q();
    const order=P.$('#ask').all().map(e=>e.id);assert(order.indexOf('fullsaid')>=0&&order.indexOf('fullsaid')<order.indexOf('q'));
    const is=()=>[b.hidden,b.getAttribute('aria-pressed'),strip()];
    const sentence=()=>P.$('#skip-pass').textContent;
    eq(is(),[false,'false','Your first main phase.']);
    assert(b.parent===P.$('header'));eq([P.words(b),b.getAttribute('title')],['Full control',
        'You are asked at every step at which you may act, also in the other player\'s turn. The game takes longer.']);
    // what was clicked is sent, and the button shows what the server says
    await P.press(b);await P.pass(1000);
    eq(S.posts,[['/control',{as:'Ada',game:'g1',on:true}]]);eq(is(),[false,'false','Your first main phase.']);
    // the question that is open stays, and the strip says Full control before it
    S.full=true;await P.pass(1000);eq(is(),[false,'true','Full control. Your first main phase.']);
    // after a reload, and in a second tab
    const B=await page(S);eq([B.$('#full').getAttribute('aria-pressed'),B.$('#fullsaid').hidden,B.q()],['true',false,'Your first main phase.']);H=P;
    const fight=[{attacker:1,blockers:[]}],bear=power=>({name:'Ben',battlefield:[{id:1,name:'Bear',creature:true,power,toughness:2}]});
    // the step that comes next in the other turn
    let n=5;
    for(const[phase,next,more]of [['UPKEEP','the draw step'],['UPKEEP','the first main phase',{turn:1}],['DRAW','the first main phase'],
        ['MAIN1','combat'],['COMBAT_BEGIN','attacks'],['COMBAT_DECLARE_ATTACKERS','the end of combat'],
        ['COMBAT_DECLARE_ATTACKERS','blocks',{combat:fight}],['COMBAT_DECLARE_BLOCKERS','damage',{combat:fight,them:bear(2)}],
        ['COMBAT_DECLARE_BLOCKERS','the end of combat',{combat:fight,them:bear(0)}],['COMBAT_DECLARE_BLOCKERS','the end of combat'],
        ['COMBAT_FIRST_STRIKE_DAMAGE','the next step of combat',{combat:fight,them:bear(2)}],['COMBAT_DAMAGE','the end of combat'],['COMBAT_END','the second main phase'],
        ['MAIN2','the end step'],['END_OF_TURN','your turn'],['CLEANUP','your turn']]){
        await comes(P,theirs(phase,more),++n);eq(sentence(),`Goes on to ${next}.`,phase)}
    // and while nothing is asked
    await comes(P,theirs('UPKEEP'),0);eq(strip(),'Full control. Waiting for Ben');
    // the switch changes while a question is open, and the sentence under Pass with it
    await comes(P,theirs('UPKEEP'),++n);eq(sentence(),'Goes on to the draw step.');
    S.full=false;await P.pass(1000);eq(sentence(),'Lets this step go. You may be asked again this turn.');
    S.full=true;await P.pass(1000);eq(sentence(),'Goes on to the draw step.');
    // on your own turn too, under Pass and on the phase that passes
    const own=(phase,more)=>ask('priority',[way('pass'),way('next'),way('turn')],Object.assign({phase,turn:5},more));
    const mains='Goes to combat. You can still play cards in your second main phase.';
    const turn=async full=>{for(const[phase,without,withIt,more]of [['UPKEEP'],['DRAW'],['MAIN1',mains],['COMBAT_BEGIN'],
            ['COMBAT_DECLARE_ATTACKERS','Goes on to blocks.',null,{combat:fight}],
            ['COMBAT_DECLARE_ATTACKERS','Goes on to blocks.','Goes on to the end of combat.'],['COMBAT_DECLARE_BLOCKERS'],
            ['COMBAT_DAMAGE'],['COMBAT_END'],['MAIN2','Ends your turn.','Goes on to the end step.'],
            ['END_OF_TURN',null,'Ends your turn.'],['CLEANUP']]){
        S.full=full;await comes(P,own(phase,more),++n);
        const want=full&&withIt||without||'Goes on to the next step.';eq(sentence(),want,phase+' '+full);
        if(phase=='MAIN2')eq(P.$('#phases').querySelectorAll('button').find(x=>x.dataset.p=='End').title,'Pass. '+want)}};
    await turn(true);await turn(false);
    // and where a land is left
    for(const[full,text,yes]of [[true,'You can still play a land this turn. Leave your second main phase anyway?','Pass'],
            [false,'You can still play a land this turn. End your turn anyway?','End turn']]){
        S.full=full;await comes(P,ask('priority',[way('#0','play'),way('pass')],{phase:'MAIN2',turn:5}),++n);
        await P.press('Pass');eq([P.$('#st').textContent,P.$('#yes').textContent],[text,yes]);await P.pass(500);await P.press(P.$('#back'))}
    S.full=true;await comes(P,theirs('UPKEEP'),0);
    // off again, and it is as it was
    await P.press(b);eq(S.posts.at(-1),['/control',{as:'Ada',game:'g1',on:false}]);
    S.full=false;await P.pass(1000);eq(is(),[false,'false','Waiting for Ben']);
    await comes(P,theirs('UPKEEP'),++n);eq([sentence(),strip()],['Lets this step go. You may be asked again this turn.',"Ben's turn: upkeep."]);
    // refused, and not arrived: the button stays, and the strip says why
    S.refuse='The table did not take it. Try again.';await P.press(b);await P.pass(1000);
    eq([b.getAttribute('aria-pressed'),P.$('#told').textContent],['false',S.refuse]);
    S.refuse='';await P.press(b);await P.pass(1000);eq(P.$('#told').textContent,'');
    const sends=S.posts.length;S.down=true;await P.press(b);S.down=false;eq(S.posts.length,sends);
    eq([b.getAttribute('aria-pressed'),P.$('#told').textContent],['false','The server gave no answer.']);
    // what Forge decides for you says when one is asked
    assert(P.$('#forge').textContent.includes('before the attack when something has just become a creature'));
    assert(P.$('#forge').textContent.includes('With Full control you are asked at every step'));
    // none between games, in a replay and for who watches
    Object.assign(S,{live:false,result:'Ben wins on turn 1',over:'Finished.'});await P.pass(2000);eq(b.hidden,true);
    Object.assign(S,{id:'old'});P.$('#pick').onchange({target:{value:'old'}});await P.pass(1000);eq(b.hidden,true,'a replay');
    const W=await page(server({people:null}));eq(W.$('#full').hidden,true);
    // a friend's names no seat
    const F=friend('Ben');F.ready=true;const R=await page(F);await comes(R,mine,5);
    await R.press(R.$('#full'));eq(F.posts.at(-1),['/control',{game:'friend-1',on:true}]);
    F.full=true;await R.pass(1000);eq([R.$('#full').getAttribute('aria-pressed'),R.$('#fullsaid').hidden,R.q()],['true',false,'Your first main phase.'])},
async fullWords(){
    const S=server({decision:0,view:null,full:true,store:keeps({triggers:'own'})});const P=await page(S);let n=0;
    const names={You:'Ada',Them:'Ben'};
    const at=async v=>{v=JSON.parse(JSON.stringify(v));for(const x of v.stack||[])x.by=names[x.by]||x.by;await comes(P,v,++n);await P.pass(20000)};
    const words=()=>{const p=P.$('#skip-pass')||P.$('#skip-ok');return[P.q(),p?p.textContent:'']};
    // each question once, in the order in which the engine came to it
    const table=async()=>{const rows=[];for(const name of['quiet','combat','own','cleanup','theirCleanup'])for(const v of INPUT.stepped[name].views){await at(v);
        const row=`${v.yourTurn?'mine':'theirs'} ${v.phase} | ${words().join(' | ')}`;if(!rows.includes(row))rows.push(row)}return rows};
    eq(await table(),WORDS);
    // without it every question reads as before
    S.full=false;const off=await table();
    for(const q of['theirs COMBAT_DECLARE_ATTACKERS | Ben\'s turn: after attacks. |','mine COMBAT_DECLARE_ATTACKERS | Your attack, after attackers. |',
            'mine COMBAT_DECLARE_BLOCKERS | Your after blocks. |','mine COMBAT_FIRST_STRIKE_DAMAGE | Your first strike damage. |',
            'mine COMBAT_DAMAGE | Your combat damage. |','mine MAIN1 | Your Soul Warden is on the stack. |',
            'theirs CLEANUP | Ben has Bone Miser on the stack. |'])
        assert(off.some(row=>row.startsWith(q)),q+' not in '+JSON.stringify(off))},
async fullStack(){
    const S=server({decision:0,view:null,full:true});const P=await page(S);let n=0;
    // whether what is on top is a spell or an ability, the same under Pass as in the strip. Every view is one the engine made
    const is=async(name,i,strip,under)=>{await comes(P,JSON.parse(JSON.stringify(INPUT.stepped[name].views[i])),++n);await P.pass(20000);
        eq([P.q(),P.$('#skip-pass').textContent],[strip,under],name+' '+i+' '+S.full)};
    const spell=x=>[`Your ${x} is on the stack.`,'Lets your spell resolve.'],ability=x=>[`Your ability of ${x} is on the stack.`,'Lets your ability resolve.'];
    const isamaru='Isamaru, Hound of Konda',oloro='Oloro, Ageless Ascetic';
    // a sacrificed token is in no zone: the first question, which has the log's line, and the second
    for(const i of[7,10])await is('clue',i,...ability('Clue Token'));
    // an ability from the command zone, and a commander that is cast from it
    for(const i of[0,3])await is('oloro',i,...ability(oloro));
    for(const i of[4,7])await is('commander',i,...spell(isamaru));
    await is('clue',4,...spell('Thraben Inspector'));await is('clue',5,...ability('Thraben Inspector'));
    // an instant whose line was told before: the view cannot tell it from an ability
    await is('twice',4,...spell('Shock'));await is('twice',5,'Your spell or ability from Shock is on the stack.','Lets it resolve.');
    // without full control every word is as before
    S.full=false;const before=(x,line)=>[line||`Your ${x} is on the stack.`,'Lets your spell resolve.'];
    await is('clue',7,...before('',ability('Clue Token')[0]));await is('clue',10,...before('Clue Token'));
    await is('oloro',0,...before('',ability(oloro)[0]));await is('oloro',3,...before(oloro));await is('twice',5,...before('Shock'))},
async fullSince(){
    const S=server({decision:0,view:null,full:true});const P=await page(S);let n=0;
    const told=()=>P.$('#went').textContent.split('\n');
    const none='There was no attack: none of your creatures could.',ended='Your turn ended.';
    const said=()=>told().map(x=>x.replace('Since your last action: ',''));
    // a turn of yours with no creature, and one with an attack, each answered question by question
    for(const[name,want]of[['quiet',[['COMBAT_DECLARE_ATTACKERS',none]]],['combat',[]]]){
        const{views,answers}=INPUT.stepped[name],got=[];
        for(let i=0;i<views.length;i++){await comes(P,JSON.parse(JSON.stringify(views[i])),++n);await P.pass(20000);
            for(const line of said())if(line==none||line==ended)got.push([views[i].phase,line]);
            if(views[i].question.kind=='priority')await P.press(answers[i]=='ok'?'OK':'Pass');
            else{S.decision=0;await P.pass(1000)}}
        eq(got,want,name)}},
async concedeKeepsFocus(){
    const S=server({decision:5,view:V('land')});const P=await page(S);const give=P.$('#concede');
    const asks=async()=>{await P.press(give);eq(P.$('#sure').open,true);await P.pass(500);await P.press(P.$('#back'))};
    give.focus();await comes(P,V('ok'),6);assert(P.document.activeElement===give,'a new question');
    // in the time in which a new question takes no answer
    Object.assign(S,{decision:7,view:V('land')});while(!P.names().includes('Pass'))await P.pass(50);
    await P.press('Pass');eq(S.posts,[]);await asks();
    // and while an answer is on its way, when the choices are off
    let free;S.hold=new Promise(r=>free=r);await P.press('Pass');
    assert(P.off(P.button('Pass')));assert(!P.off(give)&&!give.disabled);await asks();
    S.hold=null;free();await settle();
    // a game that ends leaves the focus on the panel, if Concede had it
    await comes(P,V('ok'),8);give.focus();
    Object.assign(S,{live:false,result:'Ben wins on turn 1',over:'Finished.'});await P.pass(2000);
    // without scrolling there, which would move what is under the pointer
    eq([give.hidden,P.document.activeElement===P.$('#ask'),P.$('#ask').focused],[true,true,{preventScroll:true}]);
    // the same while the dialog that Concede opened has it
    const D=server({decision:5,view:V('land')});const R=await page(D);
    await R.press(R.$('#concede'));eq([R.$('#sure').open,R.document.activeElement===R.$('#back')],[true,true]);
    Object.assign(D,{live:false,result:'Ben wins on turn 1',over:'Finished.'});await R.pass(2000);
    eq([R.$('#sure').open,R.document.activeElement===R.$('#ask')],[false,true]);
    // and leaves it where it is, if it was elsewhere
    const T=server({decision:5,view:V('land')});const Q=await page(T);const out=Q.$('#prev');out.focus();
    Object.assign(T,{live:false,result:'Ben wins on turn 1',over:'Finished.'});await Q.pass(2000);
    assert(Q.document.activeElement===out)},
async neverShorter(){
    const P=await page(server({decision:5,view:V('land')}));const e=P.document.documentElement;
    const at=async(scrollTop,scrollHeight,clientHeight=800)=>{Object.assign(e,{scrollTop,scrollHeight,clientHeight});await P.scroll();return e.style.minHeight};
    // as tall as the foot of what is on the screen, so that no shorter page is scrolled back
    eq([await at(0,1400),await at(599.5,1400),await at(300,1400,700)],['800px','1400px','1000px']);
    // and no taller than the page, when it is pulled past its end
    eq(await at(650,1400),'1400px');
    // a window made wider starts over. This page has the height a browser would give it: its content's, or what is held
    let content=1400,top=600;const tall=()=>Math.max(content,parseInt(e.style.minHeight)||0,e.clientHeight);
    Object.defineProperties(e,{scrollHeight:{get:tall},scrollTop:{get:()=>top=Math.min(top,tall()-e.clientHeight)}});
    e.clientHeight=800;await P.scroll();eq(e.style.minHeight,'1400px');
    content=e.clientHeight=700;await P.resize();eq([e.style.minHeight,e.scrollTop],['700px',0]);
    // and the focus that a new question moves to the panel does not scroll there
    P.button('Pass').focus();await comes(P,V('ok'),6);
    eq([P.document.activeElement===P.$('#ask'),P.$('#ask').focused],[true,{preventScroll:true}])},
async replayFromTheList(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    Object.assign(S,{id:'old',live:false,result:'Ada wins on turn 1'});
    P.$('#pick').onchange({target:{value:'old'}});await P.pass(1000);
    eq(P.panel(),false)},
async stopAndConcede(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    for(const[button,text,yes,path]of [['#concede','Give up this game? It counts as a loss.','Concede','/concede'],
        ['#stop','Throw this game out? It counts for nobody.','Stop','/stop']]){
        await P.press(P.$(button));eq([P.$('#sure').open,P.$('#st').textContent,P.$('#yes').textContent],[true,text,yes]);
        await P.pass(500);await P.press(P.$('#back'));eq(S.posts.filter(p=>p[0]==path),[]);
        await P.press(P.$(button));await P.pass(500);await P.press(P.$('#yes'));
        eq(S.posts.filter(p=>p[0]==path).length,1,path)}
    eq(S.posts.find(p=>p[0]=='/concede')[1],{as:'Ada',game:'g1'})},
async asBen(){
    const S=server({people:['Ben'],decision:5,view:V('land'),frames:[picture({active:'Ben'})],pilots:["Forge's AI",'you']});
    const P=await page(S);
    eq(S.asked[1],'/game?id=live&from=0&feed=0&as=Ben&decision=0');
    const who=side=>P.$(side).querySelector('.who').textContent;
    eq([who('.me'),who('.them')],['Ben','Ada']);
    await P.press('Pass');eq(P.posts()[0].as,'Ben');
    await P.pass(1000);eq([who('.me'),who('.them'),P.q()],['Ben','Ada','Waiting for Ada'],'between questions');
    // the command zone has a place beside each hand, empty and hidden
    S.frames.push(picture({active:'Ben',at:1,nlog:1}));await P.pass(1000);
    eq([who('.me'),who('.them')],['Ben','Ada'],'a new picture');
    assert(P.$('.me').querySelector('.bar').textContent.includes('you · '),P.$('.me').textContent);
    for(const side of ['.me','.them'])eq([P.$(side).querySelector('.cz').hidden,P.$(side).querySelector('.cz').textContent],[true,''])},
async menu(){
    const S=server({id:'',people:null,frames:[],running:false});const P=await page(S);
    for(const pilot of ['#ada','#ben'])eq(P.$(pilot).children.map(o=>[o.value,o.textContent]),[['me','Me'],['ai',"Forge's AI"]]);
    eq([P.$('#ada').value,P.$('#ben').value,P.$('#games').disabled],['me','ai',true],'where a person can sit, I do');
    for(const pilot of ['#ada','#ben']){
        P.$('#games').value='7';P.$(pilot).value='me';P.$(pilot).onchange();
        eq([String(P.$('#games').value),P.$('#games').disabled],['1',true]);
        P.$(pilot).value='ai';P.$(pilot).onchange();eq(P.$('#games').disabled,false)}},
async errorOnce(){
    const E='The table did not start.',S=server({id:'',people:null,frames:[],running:false,error:E});
    const state=P=>[P.$('#menu').open,P.$('#bad').textContent];
    const stays=async P=>{const had=S.answered;
        for(let i=0;i<10;i++){await P.pass(1500);eq(P.$('#menu').open,false,'answer '+i)}
        assert(S.answered>=had+10,String(S.answered-had))};
    const browser=P=>{const M=P.$('#menu');
        // a browser closes at once and says so later
        M.close=function(){this.open=false;setImmediate(()=>this.listeners.forEach(f=>f()))};return M};
    // a page without a game to show keeps the words, and has its lists
    let P=await page(S),M=browser(P);
    eq([state(P),P.$('#deck_a').children.length],[[true,E],1]);
    await P.press(P.$('#cancel'));await settle();await stays(P);
    await P.press(P.$('#new'));eq(state(P),[true,''],'asked for by hand');
    await P.press(P.$('#cancel'));await settle();await stays(P);
    // a reload says it once more, and Escape keeps it closed too
    P=await page(S);M=browser(P);eq(state(P),[true,E]);
    await P.key('Escape');M.close();await settle();await stays(P);
    // with a finished game on the screen
    Object.assign(S,{id:'g1',live:false,frames:[picture()]});
    P=await page(S);M=browser(P);
    eq([state(P),P.$('#deck_a').children.length,P.$('#ada').children.length],[[true,E],1,2]);
    M.close();await settle();await stays(P);
    // other words are another error
    S.error='Another one.';await P.pass(1500);eq(state(P),[true,'Another one.'])},
async sameError(){
    const E='The table did not start.',S=server({id:'',people:null,frames:[],running:false,error:E});
    const P=await page(S),M=P.$('#menu');
    // said after what is running now, and before any answer of the server
    M.close=function(){if(!this.open)return;this.open=false;queueMicrotask(()=>this.listeners.forEach(f=>f()))};
    const state=()=>[M.open,P.$('#bad').textContent];
    const cancel=async()=>{await P.press(P.$('#cancel'));await P.pass(1500);eq(M.open,false)};
    await cancel();
    // the page sees the other set run
    S.running=true;await P.pass(1500);S.running=false;await P.pass(1500);eq(state(),[true,E]);
    // it fails before the page has seen it run
    await cancel();await P.press(P.$('#new'));
    await P.press(P.$('#go'));await P.pass(1500);eq([state(),S.posts.length],[[true,E],1]);
    // Escape while Start is on its way does not keep the old error closed
    await cancel();await P.press(P.$('#new'));
    let go;S.hold=new Promise(r=>go=r);await P.press(P.$('#go'));M.close();await settle();S.hold=null;go();
    await P.pass(1500);eq(state(),[true,E]);
    // an answer that was asked for before Start says nothing any more
    await cancel();await P.press(P.$('#new'));
    let late;S.slow=new Promise(r=>late=r);await P.pass(1500);S.slow=null;
    Object.assign(S,{running:true,error:''});await P.press(P.$('#go'));late();await settle();
    eq(M.open,false,'over the game that was started')},
async forge(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    // the six things, and the box of spec 092
    const items=P.$('#forge').querySelectorAll('li');eq([items.length,items.filter(l=>l.querySelector('input')).map(l=>l.textContent)],[7,['Put my triggers in order for me']]);
    eq(P.$('#forge').querySelector('summary').textContent,'What Forge decides for you')},
async twoPeople(){
    const S=server({people:['Ada','Ben'],decision:5,view:V('land')});const P=await page(S);await P.pass(1000);
    eq([P.panel(),[...new Set(S.asked.map(u=>u.includes('&as=')))]],[false,[false]])},
async cards(){
    const land={id:1,name:'Passage',zone:'Battlefield',mine:true,land:true,type:'Land - Swamp',chosenType:'Swamp',keywords:['Indestructible']};
    const bird={id:2,name:'Bird',zone:'Battlefield',mine:true,creature:true,power:1,toughness:1,keywords:['Flying']};
    const view=ask('priority',[way('pass')],{you:{name:'Ada',battlefield:[land,bird]},hand:[{id:3,name:'Shock'}],
        cards:{Shock:{cost:'{R}',type:'Instant',text:'Deals 2 damage.'}}});
    const S=server({decision:5,view});const P=await page(S);
    // the text of a card can come with the view alone
    assert(P.$('.me').querySelector('.h > .c').textContent.includes('{R}'));
    const ld=P.$('.me').querySelector('.ld'),c=P.$('.me').querySelector('.field').querySelector('.c');
    eq([ld.style['--k'],ld.dataset.more,c.dataset.more],['#5a4f63','Indestructible\nChosen type: Swamp.','Flying']);
    for(const f of P.moves)f({target:c,clientX:1,clientY:1});
    assert(P.$('#tip').textContent.includes('Flying'),P.$('#tip').textContent)},
async twoAndTwo(){
    const soldier=id=>({id,name:'Soldier Token',zone:'Battlefield',mine:true,creature:true,token:true,power:1,toughness:1});
    const goblin=id=>({id,name:'Goblin Token',zone:'Battlefield',creature:true,token:true,power:1,toughness:1,tapped:true});
    for(const needs of [0,2]){
        // your creatures are not on this board, so each block keeps its button (spec 076)
        const view=ask('block',[],{you:{name:'Ada'},them:{name:'Ben',battlefield:[goblin(8),goblin(9)]},
            combat:[{attacker:8},{attacker:9}]});
        for(const s of [1,2])for(const g of [8,9])view.question.choices.push({id:'#'+view.question.choices.length,kind:'block',other:g,needs,card:soldier(s)});
        Object.assign(view.question,{min:0,max:4});
        const S=server({decision:5,view});const P=await page(S);
        const more=needs?', needs 2 blockers':'';
        const one='Soldier Token 1/1 blocks Goblin Token 1/1 (1)'+more,two='Soldier Token 1/1 blocks Goblin Token 1/1 (2)'+more;
        eq(P.names('#ch'),['Done','No block',one+' ×2',two+' ×2']);
        const [,,a,b]=P.buttons('#ch'),sent=async()=>{await P.press('Done');const x=P.posts().at(-1).answer;await comes(P,view,++S.n);return x};S.n=5;
        await P.press(a);await P.press(b);eq(await sent(),'#0;#3','one on each');
        const [,,c,d]=P.buttons('#ch');await P.press(c);await P.press(c);eq(await sent(),'#0;#2','both on one');
        const [,,e,f]=P.buttons('#ch');await P.press(f);await P.press(f);eq(await sent(),'#1;#3','both on the other');
        const [,,g,h]=P.buttons('#ch');await P.press(g);await P.press(g);await P.press(g);eq(await sent(),'none','taken back');
        const [,,i,j]=P.buttons('#ch');await P.press(i);await P.press(i);await P.press(j);eq(await sent(),'#2;#1','one moved over');
        const [,,k,l]=P.buttons('#ch');await P.press(k);await P.press(l);await P.press(k);eq(await sent(),'#0;#2','both again')}},
async twoWalkers(){
    const jace=id=>({id,name:'Jace',zone:'Battlefield',planeswalker:true,loyalty:4});
    const view=ask('attack',[creature('#0',1,'Bear',8),creature('#1',1,'Bear',9),creature('#2',2,'Bear',8),creature('#3',2,'Bear',9)]);
    view.them.battlefield=[jace(8),jace(9)];Object.assign(view.question,{min:0,max:2});
    const S=server({decision:5,view});const P=await page(S);
    eq(P.names('#ch'),['Attack with all','Done','No attack','Bear 2/2 attacks Jace (1 of 2) (loyalty 4) ×2','Bear 2/2 attacks Jace (2 of 2) (loyalty 4) ×2']);
    const [,,,a,b]=P.buttons('#ch');await P.press(a);await P.press(b);await P.press('Done');eq(P.posts()[0].answer,'#0;#3')},
async movedOn(){
    // after an answer, here or in another tab, a new picture is the board
    for(const elsewhere of [false,true]){
        const view=V('land');view.hand=[{id:1,name:'Mountain'},{id:2,name:'Shock'}];
        const S=server({decision:5,view});const P=await page(S);
        const hand=()=>P.$('.me').querySelectorAll('.h > .c').length;eq(hand(),2);
        if(elsewhere){S.decision=0;await P.pass(1000);eq([P.q(),hand()],['Waiting for Ben',1])}
        else{await P.press('Pass');await P.pass(1000);eq(hand(),2);
            S.frames.push(picture({at:1,nlog:1}));await P.pass(1000);eq(hand(),1)}}},
async stopOverAReplay(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    const replay=async()=>{const id=S.id,live=S.live;Object.assign(S,{id:'old',live:false});P.$('#pick').onchange({target:{value:'old'}});await P.pass(1000);Object.assign(S,{id,live})};
    await replay();eq([P.panel(),P.buttons('header').map(P.words)],[false,['Read the cards','Stop']]);
    S.asked=[];await P.press(P.$('#stop'));
    eq([S.posts,P.$('#sure').open,P.$('#st').textContent],[[],true,'Throw this game out? It counts for nobody.']);
    assert(S.asked.some(u=>u.startsWith('/game?id=live&')),S.asked);
    await P.pass(500);await P.press(P.$('#yes'));eq(S.posts.map(p=>p[0]),['/stop']);
    // the question to the server has a time limit, and a second press while it is out does nothing
    eq(S.limit,2000);await P.press(P.$('#back'));
    let free;S.hold=new Promise(r=>free=r);S.asked=[];await P.press(P.$('#stop'));await P.press(P.$('#stop'));
    Object.assign(S,{people:null});S.hold=null;free();await settle();await settle();
    eq([S.posts.length,S.asked.filter(u=>u.includes('from=1000000')).length],[2,1]);Object.assign(S,{people:['Ada']});
    // nor without an answer from the server
    S.down=true;await P.press(P.$('#stop'));eq([S.posts.length,P.$('#sure').open],[2,true]);
    await P.press(P.$('#back'));S.down=false;await P.pass(2000);
    // a game of Forge's AIs is stopped at once, as before
    Object.assign(S,{people:null});await P.press(P.$('#stop'));eq([S.posts.length,P.$('#sure').open],[3,false])},
async refusedConcede(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    S.refuse='You have no seat in a game that is on.';
    await P.press(P.$('#concede'));await P.pass(500);await P.press(P.$('#yes'));
    await P.pass(3000);assert(P.$('#told').textContent.includes('no seat'),P.$('#told').textContent);
    S.refuse='';await comes(P,V('ok'),6);eq(P.$('#told').textContent,'')},
async scrolled(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    const parts=['#told','#q','#ch'].map(x=>P.$(x));
    for(const x of parts)x.scrollTop=200;await P.pass(1000);eq(parts.map(x=>x.scrollTop),[200,200,200]);
    await comes(P,V('ok'),6);eq(parts.map(x=>x.scrollTop),[0,0,0])},
async other(){
    // served by viewer.py or app.py: no person in /options and no people in /game
    const S=server({people:null,person:false,frames:[picture()]});const P=await page(S);
    S.asked=[];await P.pass(2000);
    eq([...new Set(S.asked)],['/game?id=live&from=1&feed=0']);
    eq([P.panel(),P.buttons('header').map(P.words)],[false,['Read the cards','Stop']]);
    eq([P.$('#invite').hidden,P.$('#nolink').hidden,P.$('#pick').hidden],[true,true,false]);
    eq(S.all.flatMap(([u,h])=>Object.keys(h)),[],'no header of this spec');
    eq(P.$('#ada').children.length,0);
    await P.press(P.$('#new'));await P.pass(100);
    eq(P.$('#ada').children.map(o=>o.value),['ai']);
    S.asked=[];await P.press(P.$('#stop'));eq([P.$('#sure').open,S.posts.map(p=>p[0]),S.asked.filter(u=>u.includes('from=1000000'))],[false,['/stop'],[]]);
    assert(!P.document.body.classList.contains('seated'))
    // the other player's moves come as fast as ever, with no steps, edges or words of this spec
    S.frames.push(picture({turn:2,active:'Ben',at:1,nlog:3,log:['Turn: Turn 2 (Ben)','Land: Ben played Swamp (3)','Land: Ben played Island (4)']}));
    S.asked=[];await P.pass(1000);
    eq([P.$('#pos').value,P.can(),P.$('#table').all().filter(e=>e.getAttribute('role')=='button'),P.panel(),P.$('#opts').hidden],[1,[],[],false,true]);
    eq([...new Set(S.asked)].slice(-1),['/game?id=live&from=2&feed=0']);
    assert(!P.names('header').includes('Skip'))
    eq(shownCoach(P),[],'nothing of the coach');
    // the app without a coach: the same Start, with no field of it, and no /coach
    const A=server({id:'',people:null,frames:[],running:false,models:['m']});const R=await page(A);
    R.$('#ada').value='me';R.$('#ada').onchange();await R.press(R.$('#go'));
    eq([Object.keys(A.posts.at(-1)[1]).includes('coach'),shownCoach(R)],[false,[]]);
    const B=server({decision:5,view:V('land'),models:['m']});const Q=await page(B);await Q.press('Pass');
    eq([shownCoach(Q),Q.$('#ask').classList.contains('coached'),B.posts.map(p=>p[0])],[[],false,['/answer']])},
};
// your hand and your side of the board, as a view of a saved game would have them
const KEY='Ab-_0123456789'.repeat(4).slice(0,43);
// a friend's page on the friends' port
function friend(seat,more){return server(Object.assign({seat,key:KEY,hash:'#seat='+KEY,ready:false,people:null},more))}
// where the page has the secret, or all of it but one end: texts, properties, attributes and data
const secret=v=>typeof v=='string'&&(v.includes(KEY.slice(1))||v.includes(KEY.slice(0,-1)));
const elsewhere=(P,field)=>[P.root,...P.root.all()].flatMap(e=>[e,e.attrs,{...e.dataset}].flatMap((o,i)=>Object.entries(o)
    .filter(([k,v])=>secret(v)&&!(!i&&k=='value'&&e===field)).map(([k])=>e.tagName+'#'+e.id+' '+k)))
    .concat(secret(P.document.title)?['the title of the window']:[]);
Object.assign(SCENARIOS,{
async friendInTheMenu(){
    const S=server({id:'',people:null,frames:[],running:false,friends:true});const P=await page(S);
    for(const pilot of ['#ada','#ben'])
        eq(P.$(pilot).children.map(o=>[o.value,o.textContent]),[['me','Me'],['friend','A friend'],['ai',"Forge's AI"]]);
    for(const pilot of ['#ada','#ben']){
        P.$('#games').value='7';P.$(pilot).value='friend';P.$(pilot).onchange();
        eq([String(P.$('#games').value),P.$('#games').disabled],['1',true],pilot);
        P.$(pilot).value='ai';P.$(pilot).onchange();eq(P.$('#games').disabled,false)}
    // the server says what is wrong, and either seat can have any deck
    P.$('#ada').value='friend';S.refuse='A friend can only play against you for now.';await P.press(P.$('#go'));
    eq([P.$('#bad').textContent,P.posts().at(-1).ada],['A friend can only play against you for now.','friend']);
    // without friends nothing is different: the lists and every request
    const A=server({id:'',people:null,frames:[],running:false});const Q=await page(A);
    eq(Q.$('#ada').children.map(o=>o.value),['me','ai']);
    Q.$('#ada').value='me';Q.$('#ada').onchange();await Q.press(Q.$('#go'));
    eq(A.all.map(([u,h])=>[u.split('?')[0],Object.keys(h).includes('X-Magic-Seat')]).filter(x=>x[1]),[]);
    eq(Object.keys(A.all.find(x=>x[0]=='/start')[1]),['Content-Type','X-Magic-Table'])},
async theLink(){
    const link='https://my-computer.tail1234.ts.net/#seat='+KEY;
    const S=server({id:'',people:null,frames:[],running:false,friends:true});const P=await page(S);
    eq(P.$('#invite').hidden,true,'no link yet');
    S.link=link;S.running=true;await P.pass(2000);
    eq([P.$('#invite').hidden,P.$('#link').value],[false,link]);
    assert(P.$('#invite').textContent.includes('Send this link to your friend. It works until you close the app or make a new one.'));
    // in the value of the field and nowhere else, its value attribute included
    eq(elsewhere(P,P.$('#link')),[]);eq([P.replaced.length,JSON.stringify(P.S.all).includes(KEY),P.location.hash],[0,false,'']);
    await P.press(P.$('#copylink'));eq([P.copied,P.$('#copylink').textContent],[[link],'Copied.']);
    await P.pass(3000);eq(P.$('#copylink').textContent,'Copied.','the same link');
    // a reload shows it again
    const R=await page(S);eq([R.$('#invite').hidden,R.$('#link').value],[false,link]);
    // a browser that refuses: the link is selected
    S.noClipboard=true;await R.press(R.$('#copylink'));
    eq([R.$('#copylink').textContent,R.$('#link').selected,R.document.activeElement===R.$('#link')],['Press Cmd+C or Ctrl+C',true,true]);
    // a new link, a new button
    S.link=link.replace(KEY,'b'.repeat(43));await R.pass(2000);
    eq([R.$('#link').value,R.$('#copylink').textContent],[S.link,'Copy link']);
    // an answer that does not come says nothing about the link
    S.down=true;await R.pass(2000);eq(R.$('#invite').hidden,false);S.down=false;
    // and after the game the server has it still
    S.running=false;await R.pass(2000);eq([R.$('#invite').hidden,R.$('#link').value],[false,S.link],'the game is over');
    // and it goes away with the server's
    delete S.link;await R.pass(2000);eq([R.$('#invite').hidden,R.$('#link').value],[true,''])},
async friendAsks(){
    const S=friend('Ben');const P=await page(S);
    eq([P.$('#turn').textContent,P.panel()],['Waiting for the game to start',false]);eq(elsewhere(P),[]);
    eq([P.$('#decks').hidden,P.$('#builder').open],[true,false]);
    S.ready=true;await comes(P,V('land'),5);eq(P.q(),'Your first main phase.');eq(elsewhere(P),[]);
    await P.press('Pass');await P.pass(1000);eq(P.q(),'Waiting for Ada');
    await comes(P,V('ok'),6);await P.press('Let it resolve');await P.pass(1000);
    await P.press(P.$('#concede'));await P.pass(500);await P.press(P.$('#yes'));
    Object.assign(S,{live:false,result:'Ada wins on turn 1'});await P.pass(5000);eq(elsewhere(P),[]);
    for(const[url,headers,body]of S.all){
        assert(['/game','/answer','/concede'].includes(url.split('?')[0]),url);
        assert(!/^\/(decks?|check|save)\b/.test(url),url);
        eq(headers['X-Magic-Seat'],KEY,url);
        assert(!(url+body).includes(KEY),url+body);
        assert(!/[?&](as|game|id|feed)=/.test(url),url);
        // a POST names the game that the page was told (spec 080), and no seat
        if(body)eq([JSON.parse(body).game,'as' in JSON.parse(body)],['friend-1',false],body)}
    eq(S.all[0][0],'/game?from=0&decision=0');
    // every try can be given up, or the page would never ask again. When it is, is the scenario `silence`
    assert(S.all.filter(x=>x[0].startsWith('/game')).every(x=>x[3]),'a try without a limit');
    assert(S.all.some(x=>x[0]=='/game?from=1&decision=5'),'the question it has');
    eq(P.posts(),[{game:'friend-1',decision:5,answer:'pass'},{game:'friend-1',decision:6,answer:'ok'},{game:'friend-1'}]);
    eq([P.replaced,P.location.hash],[[],'#seat='+KEY])},
async friendPlays(){
    for(const seat of ['Ada','Ben']){
        const foe=seat=='Ada'?'Ben':'Ada';
        const S=friend(seat,{ready:true,decision:5,view:shown('words'),frames:[picture({active:foe})]});const P=await page(S);
        const who=side=>P.$(side).querySelector('.who').textContent;
        eq([who('.me'),who('.them')],[seat,foe]);
        assert(P.$('.me').querySelector('.bar').textContent.includes('you · '));
        assert(P.$('.them').querySelector('.bar').textContent.includes('a friend · '));
        // nothing of the menu can be seen or reached: each is hidden, or in a dialog that is shut
        const seen=e=>{for(;e;e=e.parent)if(e.hidden||e.tagName=='DIALOG'&&!e.open)return false;return true};
        for(const id of ['#new','#stop','#pick','#go','#ada','#invite','#copylink','#link','#nolink','#decks','#b_text','#b_save'])eq(seen(P.$(id)),false,id);
        eq(P.names('header'),['Read the cards','Concede','Full control']);eq([P.$('#menu').open,P.$('#sure').open],[false,false]);
        // by a click on a card, and by a button, once
        await P.click(P.card('Multiversal Passage','.me'));await P.click(P.card('Multiversal Passage','.me'),2);
        eq([S.posts.length,S.posts[0][1].decision],[1,5]);
        await comes(P,V('land'),6);const pass=P.button('Pass');await P.press(pass);await P.press(pass,2);
        eq(S.posts.map(p=>p[1]).at(-1),{game:'friend-1',decision:6,answer:'pass'});eq(S.posts.length,2);
        // a reload in the middle of a question shows it again
        S.decision=7;S.view=V('land');const R=await page(S);eq(R.q(),'Your first main phase.');
        // a lost connection, and then it goes on
        S.down=true;await R.pass(3000);assert(R.$('#notice').textContent.includes('Trying to reconnect'));
        assert(R.off(R.button('Pass')));S.down=false;await R.pass(1000);eq(R.$('#notice').textContent,'');
        await R.press('Pass');eq(S.posts.length,3);
        // a refusal is told
        S.refuse='That question is no longer open.';await comes(R,V('land'),8);await R.press('Pass');
        eq(R.$('#told').textContent,S.refuse);S.refuse='';
        // only Concede is left
        await comes(R,{line:3,error:'x'},9);
        eq(R.q(),'Forge could not describe this question. Only Concede is left.');assert(R.names('header').includes('Concede'))}},
async friendFollows(){
    // the opponent's moves one by one, then back and forth through them
    const S=friend('Ben',{ready:true,decision:5,view:V('land')});const P=await page(S);await P.press('Pass');
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ada played Swamp (3)']}));await P.until('Ada played Swamp');
    assert(P.names('#ch').includes('Skip'));await P.press('Skip');
    await P.press(P.$('#prev'));eq([P.$('#pos').value,P.q().slice(0,20)],[0,'You are looking back']);
    await P.press(P.$('#next'));eq(P.$('#pos').value,1);
    await P.press(P.$('#live'));eq(P.q(),'Waiting for Ada')},
async friendsCardWithoutText(){
    // its text comes with the friend's next question. The last picture may keep such a card
    const played=picture();played.players[0].bf=[{i:30,n:'Ox',pt:'2/2'}];played.players[0].gy=[{i:31,n:'Elk'}];
    const S=friend('Ben',{ready:true,frames:[played]});const P=await page(S);eq(P.q(),'Waiting for Ada');
    for(const stage of ['on','over']){
        const ox=P.card('Ox','.them');eq([ox.querySelector('.n').textContent,ox.querySelector('.pt').textContent],['Ox','2/2']);
        for(const f of P.moves)f({target:ox,clientX:1,clientY:1});
        eq(P.$('#tip').textContent,'Ox',stage);
        for(const f of P.moves)f({target:P.root,clientX:1,clientY:1});eq(P.$('#tip').style.display,'none');
        Object.assign(S,{live:false,result:'Ada wins on turn 1'});await P.pass(2000)}},
async friendSeesTheResult(){
    const hand=P=>P.$('.them').querySelectorAll('.h > .c').map(c=>c.dataset.n||'');
    const end={live:false,result:'Ben wins on turn 1',decision:0};
    const S=friend('Ada',{ready:true,decision:5,view:V('land2')});const P=await page(S);
    // over while a question, and the question about the land, are open
    await P.press('Pass');eq(P.$('#sure').open,true);
    S.frames.push(picture({at:1,nlog:1}));Object.assign(S,end);await P.pass(3000);
    eq([P.$('#sure').open,P.panel(),P.q(),P.names('#moves'),P.$('#concede').hidden],[false,true,'',[],true]);
    eq([endOf(P),P.$('#pos').value],[['words','You lose',"The game ended on your turn 1."],1]);
    eq(hand(P),[''],'the other hand stays hidden');eq(elsewhere(P),[]);
    assert(!S.all.some((x,i)=>i>0&&x[0].includes('from=0')),'not loaded again');
    eq([P.$('#later').hidden,P.$('#later').textContent],[false,'Keep this page open. If your friend starts another game, it begins here.']);
    // it asks on, and the end of the link shows no error over the result (spec 080)
    S.key='gone';await P.pass(5000);const asked=S.all.length;await P.pass(60000);
    eq([S.all.length,P.$('#nolink').hidden,P.$('#notice').textContent,P.outcome()],[asked,true,'','You lose The game ended on your turn 1.']);
    // and Back and Next still work
    await P.press(P.$('#prev'));eq(P.$('#pos').value,0);await P.press(P.$('#next'));eq(P.$('#pos').value,1);
    // over while an answer is on its way, and a game that was not finished
    const T=friend('Ben',{ready:true,decision:5,view:V('land')});const Q=await page(T);
    let free;T.hold=new Promise(r=>free=r);await Q.press('Pass');
    Object.assign(T,{live:false,result:'Game not finished',decision:0});await Q.pass(2000);
    T.refuse='You have no seat in a game that is on.';T.hold=null;free();await settle();await Q.pass(5000);
    eq([Q.q(),Q.$('#told').textContent,T.posts.length],['Game not finished','',1]);eq(elsewhere(Q),[]);
    // the same after an answer that was taken: nothing follows it
    const U=friend('Ben',{ready:true,decision:5,view:V('land')});const R=await page(U);
    let go;U.hold=new Promise(r=>go=r);await R.press('Pass');
    Object.assign(U,{live:false,result:'Game not finished',decision:0});await R.pass(2000);
    U.hold=null;go();await settle();await R.pass(5000);eq(U.posts.length,1);
    // only the end of the game slows the asking, not a result alone
    const W=friend('Ben',{ready:true,result:'Ada wins on turn 1'});const N=await page(W);
    const before=W.all.length;await N.pass(5000);assert(W.all.length>before+5,W.all.length+' after '+before);
    // a page that opens after the end, and asks every 2 seconds
    const V2=friend('Ben',{ready:true,live:false,result:'Ada wins on turn 1'});const L=await page(V2);
    const at=V2.all.length;await L.pass(10000);assert(V2.all.length-at>=4&&V2.all.length-at<=5,V2.all.length-at+' in 10 seconds');
    eq([L.outcome(),L.panel()],["You lose The game ended on Ada's turn 1.",true]);eq(elsewhere(L),[])},
async friendNextGame(){
    const key='k'.repeat(32),slow='s'.repeat(32),none='n'.repeat(32),ox=picture({at:1,nlog:1,log:['Land: Ada played Swamp (3)']});
    ox.players[0].bf=[{i:30,n:'Ox',pt:'2/2'},{i:32,n:'Cat',pt:'1/1'},{i:33,n:'Imp',pt:'1/1'}];
    const asked=k=>S.got.filter(x=>x==k).length;
    const S=friend('Ben',{ready:true,frames:[picture(),ox],keys:{Ox:key,Cat:slow,Imp:none},status:{[slow]:202,[none]:404},
        revealed:[{pictures:1,zone:'Library',cards:['Elk'],of:1}]});
    const P=await page(S);await P.pass(3000);
    const has=()=>['#table','#acts','#log','#ask'].map(s=>P.$(s).textContent).join('|');
    for(const word of ['Ox','Swamp','Elk'])assert(has().includes(word),word+' in '+has());
    eq([P.card('Ox','.them').querySelectorAll('img').length,asked(key),asked(none)],[1,1,1]);
    assert(asked(slow)>1,'the one on its way is asked for again');
    // looking back when the game ends
    await P.press(P.$('#prev'));
    // over: the server names no pictures between two games, and the page keeps those it has, and asks for none
    Object.assign(S,{live:false,result:'Ada wins on turn 1',decision:0});delete S.keys;await P.pass(3000);
    const had=S.got.length;
    eq([P.outcome(),P.$('#later').textContent,P.$('#later').hidden],
        ['','Keep this page open. If your friend starts another game, it begins here.',false]);
    await P.press(P.$('#next'));await P.pass(3000);eq([P.card('Ox','.them').querySelectorAll('img').length,S.got.length],[1,had]);
    // who won is said at the last picture
    eq(P.outcome(),"You lose The game ended on Ada's turn 1.");
    await P.press(P.$('#prev'));
    // it asks every 2 seconds
    const at=S.all.length;await P.pass(10000);assert(S.all.length-at>=4&&S.all.length-at<=5,S.all.length-at+' in 10 seconds');
    // the next game, in the other seat
    S.asked=[];Object.assign(S,{game:'friend-2',seat:'Ada',live:true,result:'',decision:1,view:V('land'),frames:[picture({turn:0,phase:''})],
        revealed:[],keys:{Ox:key,Imp:none},status:{}});S.all.length=0;await P.pass(3000);
    eq([P.$('.me').querySelector('.who').textContent,P.$('.them').querySelector('.who').textContent,P.$('#later').hidden,P.$('#pos').value,
        P.$('#turn').textContent],['Ada','Ben',true,0,'Opening hands']);
    for(const word of ['Ox','Swamp','Elk','wins'])assert(!has().includes(word),word+' in '+has());
    assert(P.button('Pass'),'live again, with its question');
    // it was asked for from its start
    assert(S.all.some(x=>x[0]=='/game?from=0&decision=0'),JSON.stringify(S.all.map(x=>x[0])));
    await P.press('Pass');eq(S.posts.at(-1),['/answer',{game:'friend-2',decision:1,answer:'pass'}]);
    // the picture that it has is shown without being asked for again
    const back=picture({turn:0,phase:'',at:1,nlog:1});back.players[1].bf=[{i:31,n:'Ox',pt:'2/2'},{i:34,n:'Imp',pt:'1/1'}];
    S.frames.push(back);await P.pass(3000);
    // and one that was not to be had is asked for in the new game
    eq([P.card('Ox','.them').querySelectorAll('img').length,asked(key),asked(none),P.card('Imp','.them').querySelectorAll('img').length],[1,1,2,1]);
    // a dialog about the game before closes, and nothing is sent for it
    await comes(P,V('land'),2);await P.press(P.$('#concede'));eq([P.$('#sure').open,P.$('#st').textContent],[true,'Give up this game? It counts as a loss.']);
    const posts=S.posts.length;
    Object.assign(S,{game:'friend-3',decision:0,frames:[picture()]});await P.pass(3000);
    eq([P.$('#sure').open,S.posts.length],[false,posts]);
    // a next game that is over before the page heard of it: its own result, not the one on the screen
    Object.assign(S,{live:false,result:'Ada wins on turn 1'});await P.pass(3000);
    Object.assign(S,{game:'friend-4',result:'Ben wins on turn 1'});await P.pass(3000);
    eq(P.outcome(),'You lose The game ended on your turn 1.');eq(elsewhere(P),[])},
async friendKeepsTheResult(){
    const over={live:false,result:'Ada wins on turn 1',decision:0},keep='Keep this page open. If your friend starts another game, it begins here.';
    const S=friend('Ben',{ready:true,decision:5,view:V('land')});const P=await page(S);
    Object.assign(S,over);await P.pass(3000);
    const see=()=>[P.outcome(),P.$('#later').textContent,P.$('#notice').textContent,P.$('#table').classList.contains('lost'),P.$('#nolink').hidden];
    eq(see(),["You lose The game ended on Ada's turn 1.",keep,'',false,true]);
    // the server is gone
    S.down=true;await P.pass(10000);
    eq(see(),["You lose The game ended on Ada's turn 1.",'The table does not answer. Trying again.','',false,true]);
    // and back
    S.down=false;await P.pass(3000);eq(see(),["You lose The game ended on Ada's turn 1.",keep,'',false,true]);
    // the link is gone
    S.key='gone';await P.pass(3000);
    eq(see(),["You lose The game ended on Ada's turn 1.",'This link does not work any more. Ask your friend for a new one.','',false,true]);
    assert(P.$('.me').textContent.includes('Island'),'the last board');
    const n=S.all.length;await P.pass(60000);eq(S.all.length,n,'it stops asking');eq(elsewhere(P),[]);
    // during a game, and before the first one, a 403 still empties the page
    for(const ready of [true,false]){
        const T=friend('Ben',{ready,decision:5,view:V('land')});const Q=await page(T);eq(Q.$('#later').hidden,true);
        T.key='gone';await Q.pass(3000);
        eq([Q.$('#nolink').hidden,Q.document.body.children.map(c=>c.id)],[false,['nolink']],ready)}
    // and a lost server during a game is told as before
    const U=friend('Ben',{ready:true,decision:5,view:V('land')});const R=await page(U);U.down=true;await R.pass(3000);
    assert(R.$('#notice').textContent.includes('Trying to reconnect'));eq([R.$('#later').hidden,R.$('#table').classList.contains('lost')],[true,true])},
async linkRow(){
    const link='https://my-computer.tail1234.ts.net/#seat='+KEY,next=link.replace(KEY,'b'.repeat(43));
    const open=()=>picture({turn:0,phase:'',active:null}),later=picture({at:1,nlog:1,log:['Turn: Turn 1 (Ada)']});
    for(const narrow of [false,true]){
        const S=server({id:'',people:null,frames:[],running:false,friends:true});const P=await page(S,narrow);
        const see=()=>[P.$('#invite').hidden?'':'row',P.$('#mylink').hidden?'':'button'];
        const newlink=()=>!P.$('#newlink').hidden;
        // Start with a friend: no New link while the table gets ready, and the row opens for the new link
        P.$('#ada').value='me';P.$('#ben').value='friend';Object.assign(S,{running:true,link});await P.press(P.$('#go'));await P.pass(2000);
        eq([see(),newlink()],[['row',''],false]);
        Object.assign(S,{id:'g1',people:['Ada'],pilots:['you','a friend'],frames:[open()]});await P.pass(2000);
        eq([see(),newlink()],[['row',''],false]);
        S.frames.push(later);await P.pass(2000);eq(see(),narrow?['row','']:['','button']);
        Object.assign(S,{live:false,running:false,result:'Ada wins on turn 1'});await P.pass(3000);
        eq([see(),newlink()],[narrow?['row','']:['','button'],true]);
        // it asks first, and going back sends nothing
        const posts=()=>S.posts.filter(p=>p[0]=='/link');
        await P.press(P.$('#newlink'));
        eq([P.$('#sure').open,P.$('#st').textContent,P.$('#yes').textContent],[true,'Make a new link? The old one stops working.','New link']);
        await P.pass(500);await P.press(P.$('#back'));eq(posts(),[]);
        // the second game with the same link: behind the button from its opening hands on, in either window
        await P.press(P.$('#rematch'));eq(see(),narrow?['','button']:['','button'],'while it gets ready');
        Object.assign(S,{id:'g2',live:true,running:true,result:'',frames:[open()]});await P.pass(3000);
        eq([see(),newlink(),P.$('#link').value],[['','button'],false,link]);
        await P.press(P.$('#mylink'));eq(see(),['row','button']);await P.press(P.$('#mylink'));eq(see(),['','button']);
        Object.assign(S,{live:false,running:false,result:'Ada wins on turn 1'});await P.pass(3000);
        // the new link has its row, and a refusal is told in it
        // also when the game on the screen is past its opening hands
        S.frames.push(later);await P.pass(3000);
        S.refuse='Start a game with a friend first.';await P.press(P.$('#newlink'));await P.pass(500);await P.press(P.$('#yes'));await P.pass(2000);
        eq([posts().length,posts()[0][1],P.$('#invite').textContent.includes(S.refuse)],[1,{},narrow?true:true]);
        S.refuse='';S.link=next;await P.press(P.$('#newlink'));await P.pass(500);await P.press(P.$('#yes'));await P.pass(2000);
        eq([see(),P.$('#link').value,posts().length],[['row',''],next,2]);
        assert(P.$('#invite').textContent.includes('It works until you close the app or make a new one.'));
        // the first game with the new link opens with the row again
        await P.press(P.$('#rematch'));
        Object.assign(S,{id:'g3',live:true,running:true,result:'',frames:[open()]});await P.pass(3000);
        eq(see(),['row',''],'the first game of the new link');
        // which then folds it as ever, and the button opens and closes it
        S.frames.push(later);await P.pass(2000);eq(see(),narrow?['row','']:['','button'],'past its opening hands');
        if(!narrow){await P.press(P.$('#mylink'));eq(see(),['row','button']);await P.press(P.$('#mylink'));eq(see(),['','button'])}
        // the question goes by itself when a game with a friend starts elsewhere
        Object.assign(S,{live:false,running:false,result:'Ada wins on turn 1'});await P.pass(3000);
        await P.press(P.$('#newlink'));eq(P.$('#sure').open,true);const before=posts().length;
        Object.assign(S,{id:'g4',live:true,running:true,result:'',frames:[open()]});await P.pass(3000);
        eq([P.$('#sure').open,newlink(),posts().length],[false,false,before])}
    // a game that was started elsewhere: the button by what the game says, and shown in one without a friend
    const S=server({friends:true,link,pilots:['you','a friend'],frames:[open()]});const P=await page(S);
    eq(P.$('#newlink').hidden,true,'after a reload');
    const T=server({friends:true,link,pilots:['you',"Forge's AI"],frames:[open()]});const Q=await page(T);
    eq(Q.$('#newlink').hidden,false,'no friend in this game')},
async playAgain(){
    const link='https://my-computer.tail1234.ts.net/#seat='+KEY;
    const S=server({id:'',people:null,frames:[],running:false,friends:true});const P=await page(S);
    const shown=(Q=P)=>!Q.$('#rematch').hidden&&!Q.$('#ask').hidden;
    const starts=()=>S.posts.filter(p=>p[0]=='/start').map(p=>p[1]);
    const over=async(result)=>{Object.assign(S,{live:false,running:false,result:result||'Ada wins on turn 1'});await P.pass(3000)};
    const begins=async(id,pilots)=>{Object.assign(S,{id,live:true,running:true,result:'',people:['Ada'],pilots,frames:[picture()]});await P.pass(3000)};
    P.$('#ada').value='me';P.$('#ben').value='friend';S.link=link;S.running=true;await P.press(P.$('#go'));
    await begins('g1',['you','a friend']);eq(shown(),false,'while the game is on');
    // over, but the set still runs
    Object.assign(S,{live:false,result:'Ada wins on turn 1'});await P.pass(3000);eq(shown(),false,'while something runs');
    await over();eq([shown(),P.$('#rematch').textContent],[true,'Play again']);
    // under the result
    const words=P.$('#words').children.map(c=>c.id);assert(words.indexOf('q')<words.indexOf('rematch'),words);
    eq(P.outcome(),'You win The game ended on your turn 1.');
    // refused: the server's message shows with the result, and the button stays
    S.refuse='Pick a deck for both players.';await P.press(P.$('#rematch'));
    eq([P.$('#told').textContent,shown(),P.outcome(),starts().length],[S.refuse,true,'You win The game ended on your turn 1.',2]);
    S.refuse='';await P.press(P.$('#rematch'));
    eq(starts().length,3);eq(starts()[2],starts()[0]);eq(shown(),false,'started');
    // not what the menu shows by now, but what was sent
    P.$('#ben').value='ai';
    // stopped
    await begins('g2',['you','a friend']);await over('Game not finished');eq(shown(),true,'stopped');
    await P.press(P.$('#rematch'));eq(starts()[3],starts()[0]);
    // a double click starts once, and so does a second press while the first is on its way
    await begins('g2a',['you','a friend']);await over();const had=starts().length;
    await P.press(P.$('#rematch'),2);eq(starts().length,had,'the second click of a double click');
    let free;S.hold=new Promise(r=>free=r);const b=P.$('#rematch');await P.press(b);await P.press(b);
    eq(starts().length,had+1,'on its way');
    // /game answers before /options has said that the table is getting ready
    let late;S.slow=new Promise(r=>late=r);S.running=true;S.hold=null;free();await P.pass(2000);
    eq([shown(),P.panel()],[false,false],'no old result before /options answers');S.slow=null;late();await P.pass(100);
    // stopped before the table was ready: the game before is still the newest, and is shown with its button again
    await P.pass(3000);eq([shown(),P.panel()],[false,false],'no old result while the table gets ready');
    S.running=false;await P.pass(3000);eq([shown(),P.outcome()],[true,'You win The game ended on your turn 1.'],'stopped before it was ready');
    await P.press(P.$('#rematch'));eq(starts().at(-1),starts()[0]);
    // the table did not start, and one closes the menu that says so
    S.running=true;await P.pass(3000);eq(shown(),false);
    Object.assign(S,{running:false,error:'The table did not start.'});await P.pass(3000);
    eq([P.$('#menu').open,P.$('#bad').textContent],[true,'The table did not start.']);await P.press(P.$('#cancel'));await P.pass(2000);
    eq([shown(),P.outcome()],[true,'You win The game ended on your turn 1.'],'a start that failed');
    S.error='';await P.press(P.$('#rematch'));eq(starts().at(-1),starts()[0]);
    // and once the next game is on, nothing of the old result
    await begins('g2b',['you','a friend']);eq([shown(),P.q().includes('wins')],[false,false]);
    // a reload does not know what was sent
    await over();await begins('g3',['you','a friend']);await over();const R=await page(S);await R.pass(3000);eq(shown(R),false,'after a reload');eq(shown(),true);
    // a start from the menu that is refused is not what was sent
    await P.press(P.$('#new'));P.$('#ada').value='me';P.$('#ben').value='ai';S.refuse='A game is already running. Stop it first.';
    await P.press(P.$('#go'));S.refuse='';await P.press(P.$('#cancel'));await P.press(P.$('#rematch'));eq(starts().at(-1),starts()[0]);
    // a game without a friend that was started elsewhere
    await begins('g5',['you',"Forge's AI"]);await over();eq(shown(),false,'against an AI, started elsewhere');
    // none after a game without a friend, also not one that was started here
    await P.press(P.$('#new'));P.$('#ada').value='me';P.$('#ben').value='ai';S.running=true;await P.press(P.$('#go'));
    await begins('g4',['you',"Forge's AI"]);await over();eq(shown(),false,'against an AI')},
async deadLink(){
    const nothing=(P,S)=>{
        eq([P.$('#nolink').hidden,P.$('#nolink').textContent,P.$('#nolink').getAttribute('role')],[false,'This link does not work.','alert']);
        // nothing of the page is left in it, and so none of the game
        eq(P.document.body.children.map(c=>c.id),['nolink']);
        for(const part of ['header','main','aside','footer','dialog','input','button','select','textarea','#builder'])eq(P.root.querySelector(part),null,part);
        eq(P.root.textContent.match(/Mountain|Island|Ada|Ben|Swamp/g),null);eq(elsewhere(P),[])};
    const quiet=async(P,S)=>{const n=S.all.length;await P.pass(60000);eq(S.all.length,n,'no more requests: '+S.all.slice(n));
        // and what is done to the window then raises nothing
        for(const f of P.moves)f({target:P.root,clientX:1,clientY:1});
        for(const k of ['ArrowLeft','ArrowRight',' ','Escape','Enter'])await P.key(k);
        for(const f of P.clicks)f({target:P.root,detail:1});await P.scroll();await P.resize();
        for(const f of P.sized.values())f();await settle();eq(S.all.length,n)};
    // a wrong secret, and an address without one
    for(const hash of ['#seat='+'w'.repeat(43),'','#seat='+KEY.slice(1),'#seat='+KEY+'.','#Seat='+KEY,'#seat%3D'+KEY,'#seat%3d'+KEY]){
        const S=friend('Ben',{ready:true,hash});const P=await page(S);nothing(P,S);await quiet(P,S);
        // the secret is in no path, also when the address is cut off or spoiled
        for(const[url]of S.all){assert(!url.includes(KEY.slice(1)),url);assert(!url.includes('seat'),url);
            // only the game that is on is asked for, by a link that is no friend's
            if(url.startsWith('/game?')&&!hash.startsWith('#seat=w'))assert(url.startsWith('/game?id=live&'),url)}
        // a new link in the same tab loads the page again
        eq(P.reloads,0);for(const f of P.hashes)f({});eq(P.reloads,1)}
    // in the middle of a game
    const S=friend('Ben',{ready:true,decision:5,view:V('land')});const P=await page(S);
    assert(P.$('.me').textContent.includes('Mountain'));
    S.key='gone';await P.pass(2000);nothing(P,S);await quiet(P,S);
    // with an answer on its way, taken or not
    for(const taken of [true,false]){
        const T=friend('Ben',{ready:true,decision:5,view:V('land')});const Q=await page(T);
        let free;T.hold=new Promise(r=>free=r);await Q.press('Pass');
        T.key='gone';T.gone=!taken;await Q.pass(2000);nothing(Q,T);
        T.hold=null;free();await settle();nothing(Q,T);await quiet(Q,T)}
    // with a question of the page open, and steps to come
    const U=friend('Ben',{ready:true,decision:5,view:V('land')});const R=await page(U);await R.press('Pass');
    U.frames.push(picture({at:1,nlog:1,log:['Land: Ada played Swamp (3)']}));await R.until('Ada played Swamp');
    await R.press(R.$('#concede'));U.key='gone';await R.pass(2000);nothing(R,U);await quiet(R,U);
    // the owner's port never says 403 to its own page. If something does, the menu's requests stop too
    for(const late of [false,true]){
        const W=server({people:null,forbidden:!late,frames:[picture()]});const N=await page(W);
        if(late){W.forbidden=true;await N.pass(2000)}
        nothing(N,W);await quiet(N,W);
        if(!late)eq(W.all.filter(x=>x[0]=='/options').length,0)}
    // only a 403 says that about the link
    for(const fails of [401,404,500]){
        const M=friend('Ben',{ready:true,fails});const L=await page(M);await L.pass(3000);
        eq([L.$('#nolink').hidden,!!L.root.querySelector('header'),L.$('#notice').textContent.includes('Trying to reconnect')],[true,true,true],fails)}
    // a friend's page that works loads another link too, and no other page does
    const F=await page(friend('Ben',{ready:true}));for(const f of F.hashes)f({});eq(F.reloads,1);
    const O=await page(server({people:null,frames:[picture()]}));for(const f of O.hashes)f({});eq(O.reloads,0)},
});
const shown=(name,hand,field)=>{const view=V(name);const at=z=>(view.question.choices||[]).map(c=>c.card).filter(c=>c&&c.zone==z);
    const once=l=>[...new Map(l.map(c=>[c.id,c])).values()];view.hand=once(at('Hand')).map(c=>({id:c.id,name:c.name}));
    view.you.battlefield=once([...view.you.battlefield||[],...at('Battlefield')]);
    view.you.graveyard=once([...view.you.graveyard||[],...at('Graveyard')]);return view};
const bear=(id,name,more)=>Object.assign({id,name,zone:'Battlefield',mine:true,creature:true,power:2,toughness:2},more);
Object.assign(SCENARIOS,{
async clickHand(){
    const S=server({decision:5,view:shown('words')});const P=await page(S);
    const one=P.card('Multiversal Passage','.me'),two=P.card('Bitter Triumph','.me');
    eq([one.classList.contains('can'),one.getAttribute('role'),one.getAttribute('tabindex'),P.label(one)],[true,'button','0','Play Multiversal Passage']);
    assert(P.label(two).includes('Pay 3 life')&&P.label(two).includes('Discard a card'),P.label(two));
    eq([one.getAttribute('aria-haspopup'),two.getAttribute('aria-haspopup')],[null,'true']);
    // several choices open a list with the words of the panel
    await P.click(two);eq([P.list(),S.posts],[['Cast Bitter Triumph, {1}{B}, Pay 3 life','Cast Bitter Triumph, {1}{B}, Discard a card'],[]]);
    // the text of the card does not lie over its own list
    for(const f of P.moves)f({target:two,clientX:1,clientY:1});eq(P.$('#tip').style.display,'none');
    for(const f of P.moves)f({target:one,clientX:1,clientY:1});eq(P.$('#tip').style.display,'block');
    eq(P.document.activeElement,P.$('#opts').querySelector('button'),'the keyboard is in the list');
    assert(await P.key('Escape')===false);eq([P.list(),P.document.activeElement],[null,two]);
    await P.click(two);await P.click(P.$('#q'));eq(P.list(),null,'a click elsewhere');
    await P.click(two);await P.option('Cast Bitter Triumph, {1}{B}, Discard a card');
    eq([P.posts().map(p=>p.answer),P.list()],[['#4'],null]);
    // sent: nothing can be clicked any more
    await P.click(one);eq(S.posts.length,1);
    // one choice in hand is done at once, and the card that is one of two is the one that is sent
    await comes(P,shown('words'),6);const corpses=P.$('.me').querySelectorAll('.h > .c').filter(c=>c.dataset.n=='Walking Corpse');
    eq(corpses.length,2);await P.click(corpses[1]);eq([P.posts().at(-1).answer,P.list()],['#2',null]);
    // the second click of a double click does nothing, and nor does one on a question that is just there
    Object.assign(S,{decision:7,view:shown('words')});while(P.q()!='Your first main phase.')await P.pass(50);
    await P.click(P.card('Duress','.me'));await P.click(P.card('Bitter Triumph','.me'));eq([S.posts.length,P.list()],[2,null],'within 0.4 s');
    await P.pass(500);await P.click(P.card('Duress','.me'),2);await P.click(P.card('Bitter Triumph','.me'),2);eq([S.posts.length,P.list()],[2,null]);
    await P.click(P.card('Duress','.me'));eq(P.posts().at(-1).answer,'#5');
    // a list goes when its question goes, and its buttons answer no other
    await comes(P,shown('words'),8);await P.click(P.card('Bitter Triumph','.me'));
    const old=P.$('#opts').querySelector('button');await comes(P,shown('words'),9);eq(P.list(),null);
    await P.click(old);eq(S.posts.length,3)},
async clickBattlefield(){
    const S=server({decision:5,view:shown('sacrifice')});const P=await page(S);
    const brand=P.card('Fanatical Firebrand','.me');
    await P.click(brand);eq(S.posts,[],'one choice, and still a list');eq(P.list().length,1);
    assert(P.list()[0].startsWith('Use Fanatical Firebrand:'),P.list());
    await P.option(P.list()[0],2);eq(S.posts,[],'a double click');
    await P.option(P.list()[0]);eq(P.posts()[0].answer,'#0');
    // the list goes with its card
    await comes(P,shown('sacrifice'),6);await P.click(P.card('Fanatical Firebrand','.me'));
    const gone=V('chosen');await comes(P,gone,7);eq(P.list(),null);
    // and with the server
    await comes(P,shown('sacrifice'),8);await P.click(P.card('Fanatical Firebrand','.me'));
    S.down=true;await P.pass(2000);eq(P.list(),null);await P.click(P.card('Fanatical Firebrand','.me'));eq(P.list(),null)},
async clickLands(){
    const view=V('land');const mine=id=>({id,name:'Mountain',zone:'Battlefield',mine:true,land:true,tapped:id==7});
    view.you.battlefield=[mine(7),mine(81),mine(113)];view.hand=[{id:116,name:'Mountain'}];
    const S=server({decision:5,view});const P=await page(S);
    const group=()=>P.$('.me').querySelector('.ld');
    eq([group().classList.contains('can'),group().onclick||null],[false,null],'no tapping by accident');
    await P.click(group());eq([S.posts,P.list()],[[],null]);
    await P.press('Tap lands yourself');
    // one color, so there is nothing to ask (spec 087)
    eq([group().classList.contains('can'),group().getAttribute('aria-haspopup')],[true,null]);
    assert(P.label(group()).includes('Tap Mountain for R')&&P.label(group()).includes('2 Mountain, untapped'),P.label(group()));
    await P.press('Tap lands yourself');eq(group().classList.contains('can'),false,'and put away again');
    await P.press('Tap lands yourself');
    // and they stay taken out when the panel is built anew, as after a step
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (9)']}));await P.until('Ben played Swamp');
    await P.pass(2000);eq([group().classList.contains('can'),P.$('#taps').hidden],[true,false]);
    // the first of them that has a choice: the tapped one has none
    await P.click(group());eq([P.list(),P.posts().map(p=>p.answer)],[null,['#5']])},
async clickGraveyard(){
    const S=server({decision:5,view:shown('flashback')});const P=await page(S);
    const card=P.card('Think Twice','.me');
    // the hint of the button is part of the name
    eq(P.label(card),'Cast Think Twice with Flashback, {2}{U}. From your graveyard');
    assert(card.textContent.includes('graveyard'),card.textContent);
    await P.click(card);eq([S.posts,P.list()],[[],['Cast Think Twice with Flashback, {2}{U}']]);
    await P.option(P.list()[0]);eq(P.posts()[0].answer,'#0');
    // one that offers nothing stays in the pile
    const view=shown('flashback');view.you.graveyard.push({id:900,name:'Shock'});view.them.exile=[{id:901,name:'Opt'}];
    await comes(P,view,6);assert(!P.$('.me').all().some(e=>e.dataset.n=='Shock'));assert(!P.$('.them').all().some(e=>e.dataset.n=='Opt'));
    // a choice of theirs in exile is on their side, and goes with its question
    view.question.choices[0].card={id:901,name:'Opt',zone:'Exile'};await comes(P,view,7);
    assert(P.card('Opt','.them').classList.contains('can'));
    await comes(P,V('chosen'),8);assert(!P.$('.them').all().some(e=>e.dataset.n=='Opt'))},
async clickPlayers(){
    const S=server({decision:5,view:V('target')});const P=await page(S);
    const who=side=>P.$(side).querySelector('.who');
    eq(P.can().map(e=>e.textContent).sort(),['Ada','Ben']);
    eq([who('.them').getAttribute('role'),P.label(who('.them'))],['button','Ben']);
    await P.click(who('.them'));eq(P.posts()[0].answer,'#1');
    // and you, as one of two to pick
    const view=V('target');Object.assign(view.question,{min:2,max:2});await comes(P,view,6);
    await P.click(who('.me'));eq([P.pressed(),S.posts.length],[['Ada'],1]);
    await P.click(who('.me'));eq(P.pressed(),[]);await P.click(who('.me'));await P.click(who('.them'));await P.press('Done');
    eq(P.posts()[1].answer,'#0;#1')},
async clickTargets(){
    const view=shown('targets');view.them.battlefield=[];
    const S=server({decision:5,view});const P=await page(S);
    eq(P.can().map(e=>e.dataset.n).sort(),['Gravedigger','The Theorist, Jace Beleren','Walking Corpse']);
    await P.click(P.card('Gravedigger','.me'));eq([P.posts()[0].answer,P.list()],['#1',null]);
    // a target on the stack is clicked there
    const spell=ask('choose',[{id:'#0',kind:'card',label:'x',card:{id:30,name:'Shock',zone:'Stack'}}],
        {stack:[{card:30,name:'Shock',by:'Ben',text:'Shock'},{card:31,name:'Opt',by:'Ben',text:'Opt'}]});
    await comes(P,spell,6);eq(P.can().length,1);await P.click(P.can()[0]);eq(P.posts()[1].answer,'#0');
    // an ability on the stack is not its source
    const ability=ask('priority',[{id:'#0',kind:'activate',label:'x',card:bear(30,'Ox')},way('pass')],
        {stack:[{card:30,name:'Ox',by:'Ben',text:'Ping.'}]});
    ability.you.battlefield=[bear(30,'Ox')];await comes(P,ability,7);
    eq(P.$('#mid').querySelectorAll('.can'),[])},
async clickAttack(){
    const view=ask('attack',[creature('#0',1,'Bear'),creature('#1',2,'Bear'),creature('#2',3,'Ox')],{phase:'COMBAT_DECLARE_ATTACKERS'});
    view.you.battlefield=[bear(1,'Bear'),bear(2,'Bear'),bear(3,'Ox'),bear(4,'Wall')];Object.assign(view.question,{min:0,max:3});
    const S=server({decision:5,view});const P=await page(S);
    const bears=()=>P.$('.me').querySelectorAll('.c').filter(e=>e.dataset.n=='Bear');
    eq(P.can().length,3,'the wall cannot attack');
    await P.click(bears()[1]);eq([bears().map(e=>e.getAttribute('aria-pressed')),S.posts,P.list()],[['false','true'],[],null]);
    assert(P.$('#ch').textContent.includes('1 of 2 picked'));
    await P.click(bears()[1]);eq(P.pressed(),[],'a second click takes it back');
    await P.click(bears()[1]);await P.click(P.card('Ox','.me'));await P.press('Done');eq(P.posts()[0].answer,'#1;#2');
    // with a planeswalker there is a list, and one target at a time
    const two=ask('attack',[creature('#0',1,'Bear'),creature('#1',1,'Bear',9)],{phase:'COMBAT_DECLARE_ATTACKERS'});
    two.you.battlefield=[bear(1,'Bear')];two.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];
    Object.assign(two.question,{min:0,max:2});await comes(P,two,6);
    eq(P.can().map(e=>e.dataset.n),['Bear']);
    await P.click(P.card('Bear','.me'));eq(P.list(),['Bear 2/2 attacks Ben','Bear 2/2 attacks Jace (loyalty 4)']);
    await P.option('Bear 2/2 attacks Ben');eq([P.list(),P.pressed(),S.posts.length],[null,['Bear'],1]);
    eq(P.document.activeElement,P.card('Bear','.me'),'back at the card');
    await P.click(P.card('Bear','.me'));eq(P.$('#opts').querySelectorAll('button').map(b=>b.getAttribute('aria-pressed')),['true','false']);
    await P.option('Bear 2/2 attacks Jace (loyalty 4)');await P.press('Done');eq(P.posts()[1].answer,'#1');
    await comes(P,two,7);await P.click(P.card('Bear','.me'));await P.option('Bear 2/2 attacks Ben');
    await P.click(P.card('Bear','.me'));await P.option('Bear 2/2 attacks Ben');eq(P.pressed(),[])},
async clickBlock(){
    const hit=(id,card,other)=>({id,kind:'block',label:id,other,card:bear(card,'Wall',{power:0})});
    const view=ask('block',[hit('#0',1,8),hit('#1',1,9),hit('#2',2,9)],{});
    view.you.battlefield=[bear(1,'Wall',{power:0}),bear(2,'Wall',{power:0,tapped:true})];
    view.them.battlefield=[{id:8,name:'Goblin',creature:true,power:1,toughness:1},{id:9,name:'Ogre',creature:true,power:3,toughness:3}];
    Object.assign(view.question,{min:0,max:3});
    const S=server({decision:5,view});const P=await page(S);
    const walls=()=>P.$('.me').querySelectorAll('.c'),foe=n=>P.card(n,'.them');
    // every block is also marked on its button, which is hidden: the cards answer (spec 076)
    const lines=()=>P.$('#ch').querySelectorAll('button').filter(b=>b.getAttribute('aria-pressed')=='true').map(P.words);
    eq(P.names('#ch'),['Done','No block']);
    eq(P.can().map(e=>e.dataset.n),['Wall','Wall']);
    await P.click(foe('Goblin'));eq(lines(),[],'your creature comes first');
    await P.click(walls()[0]);eq([P.pressed(),P.can().map(e=>e.dataset.n).sort()],[['Wall'],['Goblin','Ogre','Wall','Wall']]);
    eq(P.label(foe('Ogre')),'Wall 0/2 blocks Ogre 3/3');
    const gone=foe('Ogre');await P.click(walls()[0]);eq(P.can().length,2,'and let go of it');
    // and the attacker is a card like any other again
    eq(['role','tabindex','aria-label','aria-pressed','aria-disabled'].filter(x=>gone.getAttribute(x)!==null),[]);
    eq([gone.onclick,gone.onkeydown,gone.onkeyup],[null,null,null]);
    await P.click(walls()[0]);await P.click(foe('Ogre'));
    const goblin='Wall 0/2 blocks Goblin 1/1',ogre='Wall 0/2 blocks Ogre 3/3';
    eq([lines(),P.can().length,P.pressed(),S.posts],[[ogre+', 1 of 2 picked'],2,['Wall'],[]]);
    // the second wall cannot block the goblin
    await P.click(walls()[1]);eq(P.can().map(e=>e.dataset.n).sort(),['Ogre','Wall','Wall']);
    await P.click(foe('Ogre'));eq(lines(),[ogre+', 2 of 2 picked']);
    await P.click(walls()[0]);await P.click(foe('Goblin'));eq(lines(),[goblin,ogre+', 1 of 2 picked'],'moved over');
    await P.click(walls()[0]);await P.click(foe('Goblin'));eq(lines(),[ogre+', 1 of 2 picked'],'the same again');
    await P.press('Done');eq(P.posts()[0].answer,'#2');
},
async oneBlock(){
    const hit=(id,other)=>({id,kind:'block',label:id,other,card:bear(1,'Wall',{power:0})});
    const view=ask('block',[hit('#0',8)],{});view.you.battlefield=[bear(1,'Wall',{power:0})];
    view.them.battlefield=[{id:8,name:'Goblin',creature:true,power:1,toughness:1},{id:9,name:'Ogre',creature:true,power:3,toughness:3}];
    Object.assign(view.question,{min:0,max:1});
    const S=server({decision:5,view});const P=await page(S);
    const wall=()=>P.card('Wall','.me'),foe=n=>P.card(n,'.them'),goblin='Wall 0/2 blocks Goblin 1/1';
    // hidden, as the cards answer it (spec 076): it is still marked, and is pressed here as a button would be
    const hidden=name=>P.$('#ch').querySelectorAll('button').find(b=>P.words(b)==name);
    const line=name=>hidden(name||goblin).getAttribute('aria-pressed');
    eq([P.names('#ch'),line(),hidden(goblin).hidden],[['No block'],null,true]);
    const block=async n=>{await P.click(wall());await P.click(foe(n||'Goblin'))};
    await block();eq([S.posts,line(),P.pressed(),P.names('#ch')],[[],'true',['Wall'],['Done','No block']]);
    await block();eq([S.posts,line(),P.pressed(),P.names('#ch')],[[],null,[],['No block']],'the same again');
    await block();await P.press('Done');eq(P.posts().map(x=>x.answer),['#0']);
    // the button still sends with one press
    await comes(P,view,6);await P.press(hidden(goblin));eq(P.posts()[1].answer,'#0');
    // but a marked one takes the pick back, and the second press of a double click does nothing
    await comes(P,view,6.5);await block();await P.press(hidden(goblin));eq([S.posts.length,line(),P.names('#ch')],[2,null,['No block']]);
    await block();await P.press(hidden(goblin),2);eq([S.posts.length,line()],[2,'true']);
    // one blocker of two attackers: the second takes the place of the first
    const two=JSON.parse(JSON.stringify(view));two.question.choices=[hit('#0',8),hit('#1',9)];
    await comes(P,two,7);await block();await block('Ogre');
    eq([line(),line('Wall 0/2 blocks Ogre 3/3')],[null,'true']);
    await P.press('Done');eq(P.posts()[2].answer,'#1')},
async oneAttacker(){
    const view=ask('attack',[creature('#0',1,'Ox')],{phase:'COMBAT_DECLARE_ATTACKERS'});view.you.battlefield=[bear(1,'Ox')];
    Object.assign(view.question,{min:0,max:1});
    const S=server({decision:5,view});const P=await page(S);
    // hidden, as the card answers it (spec 076): it is still marked, and is pressed here as a button would be
    const ox=()=>P.card('Ox','.me'),words='Ox 2/2 attacks Ben',hidden=()=>P.$('#ch').querySelectorAll('button').find(b=>P.words(b)==words),line=()=>hidden().getAttribute('aria-pressed');
    eq([P.names('#ch'),line(),ox().getAttribute('aria-pressed'),hidden().hidden],[['No attack'],null,'false',true]);
    await P.click(ox());eq([S.posts,line(),P.pressed(),P.names('#ch')],[[],'true',['Ox'],['Done','No attack']]);
    await P.click(ox());eq([S.posts,line(),P.pressed(),P.names('#ch')],[[],null,[],['No attack']],'a second click takes it back');
    await P.click(ox());await P.press('Done');eq(P.posts().map(x=>x.answer),['#0']);
    await comes(P,view,6);await P.press(hidden());eq(P.posts()[1].answer,'#0','one press, as before');
    await comes(P,view,6.5);await P.click(ox());await P.press(hidden(),0);
    eq([S.posts.length,line(),ox().getAttribute('aria-pressed'),P.names('#ch')],[2,null,'false',['No attack']],'taken back, also by key');
    await P.press(hidden());eq(P.posts()[2].answer,'#0');
    // the same through the list, where a planeswalker can be attacked too
    const two=ask('attack',[creature('#0',1,'Ox'),creature('#1',1,'Ox',9)],{phase:'COMBAT_DECLARE_ATTACKERS'});
    two.you.battlefield=[bear(1,'Ox')];two.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];
    Object.assign(two.question,{min:0,max:1});await comes(P,two,7);
    const at='Ox 2/2 attacks Jace (loyalty 4)',marked=()=>P.$('#opts').querySelectorAll('button').map(b=>b.getAttribute('aria-pressed'));
    await P.click(ox());await P.option(at);eq([S.posts.length,P.pressed()],[3,['Ox']]);
    await P.click(ox());eq(marked(),['false','true']);await P.option(at);eq([S.posts.length,P.pressed()],[3,[]]);
    await P.click(ox());await P.option(words);await P.click(ox());await P.option(at);await P.press('Done');
    eq(P.posts()[3].answer,'#1')},
async twoTriggers(){
    const trigger=(id,text)=>({id,kind:'trigger',label:id,text,card:bear(1,'Ox')});
    const view=ask('order',[trigger('#0','Draw.'),trigger('#1','Ping.')],{});view.you.battlefield=[bear(1,'Ox')];
    Object.assign(view.question,{min:2,max:2});
    const S=server({decision:5,view,store:keeps({triggers:'own'})});const P=await page(S);const ox=()=>P.card('Ox','.me');
    await P.click(ox());await P.option('Ox: Draw.');
    await P.press('Done');eq(P.posts()[0].answer,'#1;#0')},
async clickOrder(){
    const view=shown('order');
    const S=server({decision:5,view,store:keeps({triggers:'own'})});const P=await page(S);
    // one click picks the first, and the other has its place
    await P.click(P.card('Nova Hellkite','.me'));eq([S.posts,P.pressed().length],[[],2]);
    await P.click(P.card('Impact Tremors','.me'));eq(P.pressed(),['Nova Hellkite']);
    await P.click(P.card('Impact Tremors','.me'));await P.press('Done');eq(P.posts()[0].answer,'#0;#1')},
async closed(){
    // only while the question is open and the board is the current one, also where
    // the pictures hold the same cards
    const view=shown('words');Object.assign(view,{turn:1,yourTurn:true});
    const held=at=>{const f=picture({at,nlog:at});f.players[0].hand=view.hand.map(c=>({i:c.id,n:c.name}));return f};
    const S=server({decision:5,view,frames:[held(0),held(1)],pictures:2});const P=await page(S);
    const two=()=>P.card('Bitter Triumph','.me');
    for(const f of P.moves)f({target:two(),clientX:1,clientY:1});eq(P.$('#tip').style.display,'block');
    await P.click(two());eq([P.$('#tip').style.display,P.list().length],['none',2],'no text over the list');
    await P.press(P.$('#prev'));await P.press(P.$('#play'));
    eq([P.can(),two().dataset.n],[[],'Bitter Triumph'],'an older picture that plays on');
    await P.press(P.$('#live'));await P.pass(500);assert(P.can().length>2);
    S.decision=0;await P.pass(1000);eq([P.can(),two().dataset.n],[[],'Bitter Triumph'],'answered elsewhere');
    // and nothing is told against a question that this page did not answer
    const next=shown('words');Object.assign(next,{turn:3,yourTurn:true,
        said:[{kind:'log',text:'Turn: Turn 2 (Ben)'},{kind:'log',text:'Turn: Turn 3 (Ada)'}]});
    const third=Object.assign(held(2),{turn:3,nlog:3,log:['Turn: Turn 2 (Ben)','Land: Ben played Swamp (3)','Turn: Turn 3 (Ada)']});
    await comes(P,next,6,{frames:[held(0),held(1),third],pictures:3});await P.pass(6000);
    eq([P.$('#went').textContent,P.can().length>2],['',true]);
    await P.click(P.card('Multiversal Passage','.me'));eq([S.posts.length,P.can()],[1,[]],'answered here')},
async slowAnswer(){
    // the next question can come before the answer has its reply
    const view=shown('land');Object.assign(view,{turn:1,yourTurn:true,phase:'MAIN2',stack:[]});
    const S=server({decision:5,view});const P=await page(S);
    S.hold=new Promise(()=>{});await P.press('Pass');await P.press(P.$('#yes'));await P.pass(500);await P.press(P.$('#yes'));
    eq(S.posts.length,1);
    const next=shown('words');Object.assign(next,{turn:3,yourTurn:true,said:['Turn: Turn 2 (Ben)','Turn: Turn 3 (Ada)'].map(text=>({kind:'log',text}))});
    await comes(P,next,6,{frames:[picture(),picture({turn:3,at:1})],pictures:2});await P.pass(6000);
    assert(P.$('#went').textContent.startsWith('Since your last action: Ben did nothing on '),P.$('#went').textContent)},
async clickOff(){
    const view=shown('words');const S=server({decision:5,view});const P=await page(S);
    const two=()=>P.card('Bitter Triumph','.me'),off=()=>two().getAttribute('aria-disabled');
    eq([off(),two().getAttribute('aria-haspopup')],['false','true']);
    let go;S.hold=new Promise(done=>go=done);
    await P.press('Pass');await P.pass(500);
    eq(off(),'true','an answer is on its way');await P.click(two());await P.type(two(),'Enter');eq(P.list(),null);
    S.hold=null;go();await P.pass(500);
    // the same card with one choice left has no list
    const one=JSON.parse(JSON.stringify(view)),all=one.question.choices;
    const first=all.find(c=>c.card&&c.label.includes('Bitter Triumph'));
    one.question.choices=all.filter(c=>c===first||!c.label.includes('Bitter Triumph'));
    await comes(P,one,6);eq([off(),two().getAttribute('aria-haspopup')],['false',null]);
    S.down=true;await P.pass(2000);eq(off(),'true','no server')},
async clickKeys(){
    const S=server({decision:5,view:shown('words')});const P=await page(S);
    let plays=0;P.$('#play').click=()=>plays++;
    const card=()=>P.card('Bitter Triumph','.me');
    await P.type(card(),'Enter',true);eq(P.list(),null,'a held key');
    await P.type(card(),'Enter');eq(P.list().length,2);await P.key('Escape');
    // space presses a card as it presses a button: when it comes up
    await P.type(card(),' ');eq([P.list(),plays],[null,0]);await P.let(card(),' ');eq(P.list().length,2);await P.key('Escape');
    await P.let(card(),' ');eq(P.list(),null,'it did not go down on the card');
    await P.type(card(),'Tab');await P.let(card(),'Enter');eq([P.list(),S.posts],[null,[]]);
    eq(await P.key('Enter',true,card()),true,'held down');
    // arrows in the list do not look back
    let back=0;P.$('#prev').click=()=>back++;await P.type(card(),'Enter');
    await P.key('ArrowLeft',false,P.$('#opts').querySelector('button'));eq(back,0);await P.key('Escape');
    // the focus stays on the card when the board is drawn again, and leaves it with its question
    card().focus();S.frames.push(picture({at:1,nlog:1}));await P.pass(1000);
    eq([P.document.activeElement.dataset.n,P.document.activeElement.isConnected],['Bitter Triumph',true]);
    await comes(P,shown('words'),6);eq(P.document.activeElement,P.$('#ask'))},
async noEdges(){
    const view=shown('words');
    const S=server({decision:5,view,frames:[picture(),picture({at:1,nlog:1})],pictures:2});const P=await page(S);
    assert(P.can().length>2);
    await P.click(P.card('Bitter Triumph','.me'));await P.press(P.$('#prev'));
    eq([P.can(),P.list()],[[],null],'looking back');
    await P.press(P.$('#live'));await P.pass(500);assert(P.can().length>2);
    // answered in another tab
    await P.click(P.card('Bitter Triumph','.me'));S.decision=0;await P.pass(1000);eq([P.can(),P.list()],[[],null]);
    Object.assign(S,{id:'g2',decision:0,view:null});await P.pass(2000);eq(P.can(),[],'the next game')},

async waits(){
    const S=server({decision:5,view:shown('land')});const P=await page(S);
    await P.press('Pass');
    const log=['Land: Ada played Mountain (1)','Turn: Turn 2 (Ben)','Land: Ben played Swamp (3)','Add To Stack: Ben cast Requiting Hex targeting [Hired Claw (7)]'];
    S.frames.push(picture({turn:2,active:'Ben',at:1,nlog:4,log}));
    Object.assign(S,{decision:6,view:shown('words'),pictures:2});
    await P.until("Ben's turn 1");
    eq([P.names('#moves'),P.can(),P.$('#ch').textContent],[['Skip'],[],'2 more after this.Skip']);
    assert(P.$('#turn').textContent.startsWith("Ben's turn 1"),P.$('#turn').textContent);
    eq(P.$('#pos').value,1);
    eq(await P.lasts(),1600);eq([P.q(),P.$('#ch').textContent],['Ben played Swamp','1 more after this.Skip']);
    eq(await P.lasts(),1600);eq([P.q(),P.$('#ch').textContent],['Ben cast Requiting Hex -> Hired Claw','This is the last one.Skip']);
    eq(P.can(),[]);eq(await P.lasts(),1600);
    eq(P.q(),'Your first main phase.');assert(P.can().length);
    // the question has only now been there for the person to read
    await P.press('Pass');eq(S.posts.length,1);await P.pass(500);await P.press('Pass');eq(S.posts.length,2)},
async speeds(){
    for(const[speed,ms]of [['1600',3200],['300',600]]){
        const S=server({decision:5,view:V('land')});const P=await page(S);await P.press('Pass');P.$('#speed').value=speed;
        S.frames.push(picture({at:1,nlog:2,log:['Land: Ben played Swamp (3)','Land: Ben played Island (4)']}));
        await P.until('Ben played Swamp');eq(await P.lasts(),ms);eq(await P.lasts(),ms)}},
async skips(){
    const S=server({decision:5,view:shown('land')});const P=await page(S);
    const moves=n=>Array.from({length:n},(x,i)=>'Land: Ben played Swamp '+i);
    let nlog=0;const turn=async(decision,n)=>{if(P.q()!='Waiting for Ben'){await P.pass(500);await P.press('Pass')}
        nlog+=n;S.frames.push(picture({at:nlog,nlog,log:moves(n)}));
        Object.assign(S,{decision,view:shown('words'),pictures:S.frames.length});await P.until('Ben played Swamp 0')};
    await turn(6,3);await P.press('Skip',2);eq(P.q(),'Ben played Swamp 0','the second press of a double click');
    await P.press('Skip');eq(P.q(),'Your first main phase.');await P.press('Pass');eq(S.posts.length,1,'just there');
    eq(P.$('#pos').value,1);
    // space ends them too, and presses nothing: not the button that has the focus
    let plays=0;P.$('#play').click=()=>plays++;
    for(const focus of ['#play','#concede',null]){
        await turn(S.decision+1,2);
        eq(await P.key(' ',false,focus?P.$(focus):undefined),true,'taken');eq(P.q(),'Your first main phase.');
        eq(await P.key(' ',true),true,'still held down');eq(await P.up(' ',focus?P.$(focus):undefined),true,'nor when it comes up')}
    eq(plays,0);
    // the second of two quick presses was meant for the steps, after the space bar or Skip
    await turn(S.decision+1,2);await P.key(' ');await P.up(' ');await P.pass(300);
    eq(await P.key(' '),true);await P.up(' ');eq(plays,0);
    await turn(S.decision+1,2);await P.press('Skip');await P.pass(300);await P.key(' ');await P.up(' ');eq(plays,0);
    // later, space pauses again
    await P.pass(500);await P.key(' ');eq(plays,1);eq(await P.up(' '),false);
    // and so it does when the page never heard it come up
    await turn(S.decision+1,2);await P.key(' ');eq(P.q(),'Your first main phase.');await P.pass(500);await P.key(' ');eq(plays,2);
    // not in a field or a list to choose from
    await turn(S.decision+1,2);for(const at of ['#speed','#pick'])eq(await P.key(' ',false,P.$(at)),false);
    eq(P.q(),'Ben played Swamp 0');await P.press('Skip')},
async pauses(){
    const S=server({decision:5,view:shown('land')});const P=await page(S);await P.press('Pass');
    S.frames.push(picture({at:1,nlog:3,log:['Land: Ben played Swamp (1)','Land: Ben played Island (2)','Land: Ben played Plains (3)']}));
    Object.assign(S,{decision:6,view:shown('words'),pictures:2});
    await P.until('Ben played Swamp');await P.pass(1000);
    const back='You are looking back. The game waits. Press Live to go on.';
    const stops=[async()=>P.press(P.$('#prev')),async()=>{P.$('#pos').value='0';P.$('#pos').oninput({target:P.$('#pos')});await settle()},
        async()=>P.press(P.$('#play'))];
    for(const stop of stops){
        await stop();eq([P.q(),P.names('#moves'),P.can()],[back,[],[]]);await P.pass(9000);eq(P.q(),back);
        await P.press(P.$('#live'));eq(P.q(),'Ben played Swamp','goes on where it was');
        // and has its whole time again
        await P.pass(1500);eq(P.q(),'Ben played Swamp')}
    await P.pass(200);eq(P.q(),'Ben played Island');
    // space, while nothing runs, is Play and Pause as ever
    let plays=0;P.$('#play').click=()=>plays++;await P.press(P.$('#prev'));await P.key(' ');eq(plays,1)},
async reloads(){
    const S=server({decision:5,view:V('land'),frames:[picture(),picture({at:1,nlog:2,log:['Turn: Turn 2 (Ben)','Land: Ben played Swamp (3)']})],pictures:2});
    const P=await page(S);eq([P.q(),P.names('#moves').includes('Skip')],['Your first main phase.',false]);
    // your own moves have no step
    await P.press('Pass');S.frames.push(picture({at:2,nlog:3,log:['Land: Ada played Mountain (4)']}));
    Object.assign(S,{decision:6,view:V('words'),pictures:3});await P.pass(400);eq(P.q(),'Your first main phase.');
    assert(!P.names('#moves').includes('Skip'))},
async asBenSteps(){
    const view=V('land');const S=server({people:['Ben'],decision:5,view,frames:[picture({active:'Ben'})]});const P=await page(S);
    await P.press('Pass');
    S.frames.push(picture({turn:2,at:1,nlog:3,log:['Land: Ben played Swamp (1)','Turn: Turn 2 (Ada)','Land: Ada played Island (2)']}));
    await P.until("Ada's turn 1");eq(await P.lasts(),1600);eq([P.q(),P.$('#ch').textContent],['Ada played Island','This is the last one.Skip'])},
async moreComes(){
    const S=server({decision:5,view:V('land')});const P=await page(S);await P.press('Pass');
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (3)']}));await P.until('Ben played Swamp');
    // more moves while a step is shown do not give it its time again
    await P.pass(1000);S.frames.push(picture({at:2,nlog:2,log:['Land: Ben played Island (4)']}));
    eq(await P.lasts(),600);eq(P.q(),'Ben played Island')},
async late(){
    // a move that comes while a question is up takes the choices away, and their buttons answer nothing
    const S=server({decision:5,view:shown('words')});const P=await page(S);
    const pass=P.button('Pass'),card=P.card('Duress','.me');
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (3)']}));await P.until('Ben played Swamp');
    await P.pass(500);await P.press(pass);await P.click(card);eq(S.posts,[]);
    P.$('#play').click=()=>{};
    // a space that is held down does not end steps that begin under it
    await P.key(' ',true);eq(P.q(),'Ben played Swamp')},
async farBack(){
    // several pictures: the board of a step is not the last one
    const S=server({decision:5,view:shown('land')});const P=await page(S);await P.press('Pass');
    const step=n=>picture({at:n,nlog:n,log:[`Land: Ben played Swamp ${n}`]});
    S.frames.push(step(1),step(2),step(3));Object.assign(S,{decision:6,view:shown('words'),pictures:4});
    await P.until('Ben played Swamp 1');eq(P.$('#pos').value,1);
    await P.press(P.$('#prev'));eq(P.$('#pos').value,0);await P.press(P.$('#live'));
    eq([P.q(),P.$('#pos').value],['Ben played Swamp 1',1],'Live goes to the step, not past it');
    await P.press('Skip');eq([P.q(),P.$('#pos').value],['Your first main phase.',3],'Skip goes to the end')},
async newestInSight(){
    const view=shown('land');view.said=[{kind:'log',text:'Land: Ben played Swamp (3)'}];
    const S=server({decision:5,view});const P=await page(S);const since=P.$('#since'),box=P.$('#since ul');
    // the list shows 60 px of the 200 that the lines take
    box.scrollHeight=200;box.clientHeight=60;
    const at=()=>[box.scrollTop,since.dataset.cut];
    await P.press('Pass');await comes(P,view,6);eq(at(),[200,'up'],'a new question shows its newest line');
    const to=top=>{box.scrollTop=top;box.onscroll();return since.dataset.cut};
    eq([to(50),to(0),to(140),to(138),to(1)],['both','down','up','both','down']);
    since.open=false;eq(to(50),'','folded, the title says that there is more');since.open=true;
    // the person reads an older line: the polls with the same question leave it there
    to(50);const polls=S.asked.length;await P.pass(2000);assert(S.asked.length-polls>=2,'polled');
    eq(at(),[50,'both'],'it stays where the person has it');
    await P.press('Pass');await comes(P,view,7);eq(at(),[200,'up'],'and the next question starts at its newest line');
    // unfolded by hand, or a column that changes its height
    for(const change of [()=>since.ontoggle(),()=>P.sized.get(box)()]){to(0);change();eq(at(),[200,'up'])}
    box.scrollHeight=box.clientHeight=0;since.ontoggle();eq(since.dataset.cut,'','all of it shows')},
async eachPicture(){
    // the board is that of the picture the move is in, at every step
    const S=server({decision:5,view:shown('land')});const P=await page(S);await P.press('Pass');
    const step=n=>picture({at:n,nlog:n,log:[`Land: Ben played Swamp ${n}`]});
    S.frames.push(step(1),step(2),step(3),picture({at:4,nlog:3}));Object.assign(S,{decision:6,view:shown('words'),pictures:5});
    for(const n of [1,2,3]){await P.until('Ben played Swamp '+n);eq(P.$('#pos').value,n)}
    await P.until('Your first main phase.');eq(P.$('#pos').value,4)},
async endTurnAsked(){
    const S=server({decision:5,view:shown('land')});const P=await page(S);
    await P.press('End turn');eq(P.$('#sure').open,true);
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (1)']}));await P.until('Ben played Swamp');
    eq(P.$('#sure').open,false,'the question goes when the steps begin');
    await P.pass(500);await P.press(P.$('#yes'));eq(S.posts,[])},
async spaces(){
    const S=server({decision:5,view:shown('land')});const P=await page(S);await P.press('Pass');
    let plays=0;P.$('#play').click=()=>plays++;
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (1)']}));
    Object.assign(S,{decision:6,view:shown('words'),pictures:2});await P.until('Ben played Swamp');
    // in an open dialog the space bar is the dialog's
    await P.key(' ',false,P.$('#go'));eq([P.q(),plays],['Ben played Swamp',0]);await P.up(' ');
    // one that comes just after the last step was still meant for it
    await P.until('Your first main phase.');await P.pass(100);
    eq(await P.key(' '),true,'taken');await P.up(' ');eq(plays,0);
    await P.pass(500);await P.key(' ');eq(plays,1,'and then it is Play and Pause again')},
async lastMoves(){
    const S=server({decision:5,view:V('land')});const P=await page(S);await P.press('Pass');
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (3)']}));await P.until('Ben played Swamp');
    // the game ends while a step is shown: the rest of it is shown, then the result
    S.frames.push(picture({at:2,nlog:2,log:['Land: Ben played Island (4)']}));
    Object.assign(S,{live:false,result:'Ben wins on turn 1',over:'Finished.',decision:0,view:null});await P.pass(1000);
    eq([P.outcome(),P.names('#moves')],['Ben played Swamp',['Skip']]);assert(!P.$('#mid').textContent.includes('wins'));
    await P.until('Ben played Island');await P.pass(1700);eq(P.outcome(),'You lose The game ended on your turn 1.')},
async newGame(){
    const S=server({decision:5,view:V('land')});const P=await page(S);await P.press('Pass');
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (3)']}),picture({at:2,nlog:2,log:['Land: Ben played Island (4)']}));
    await P.until('Ben played Swamp');
    await P.press(P.$('#go'));await P.pass(100);eq(P.panel(),false,'Start ends them');await P.pass(3000);
    eq([P.panel(),P.$('#pos').value],[false,1],'and the old board does not go on');
    Object.assign(S,{id:'g2',frames:[picture()],decision:1,view:V('keep'),pictures:1});await P.pass(2000);
    assert(!P.names('#moves').includes('Skip'),P.q())},

async tells(){
    const view=shown('land');view.turn=1;view.yourTurn=true;view.phase='MAIN2';view.stack=[];
    const S=server({decision:5,view});const P=await page(S);
    eq([P.$('#went').textContent,P.$('#since').hidden],['',true],'the first question of a page');
    await P.press('Pass');await P.press(P.$('#yes'));await P.pass(500);await P.press(P.$('#yes'));eq(S.posts.length,1);
    const said=['Turn: Turn 2 (Ben)','Land: Ben played Swamp (3)','Turn: Turn 3 (Ada)'].map(text=>({kind:'log',text}));
    const next=shown('words');Object.assign(next,{turn:3,yourTurn:true,said});
    S.frames.push(picture({turn:3,at:1,nlog:3,log:said.map(s=>s.text)}));
    Object.assign(S,{decision:6,view:next,pictures:2});await P.pass(2000);await P.until('Your first main phase.');
    eq(P.$('#went').textContent,'Since your last action: Ben played Swamp.');
    const since=P.$('#since');eq([since.hidden,since.open],[false,true]);
    eq(since.querySelector('summary').textContent,'Since your last action');
    eq(since.querySelectorAll('li').map(l=>l.textContent),["Ben's turn 1",'Ben played Swamp',"Ada's turn 2"]);
    // open also with more than four lines (spec 073)
    await P.pass(500);await P.press('Pass');
    const many=shown('words');Object.assign(many,{turn:3,yourTurn:true,
        said:[1,2,3,4,5].map(i=>({kind:'log',text:'Land: Ada played Swamp '+i}))});
    await comes(P,many,7);eq([since.open,since.querySelectorAll('li').length,P.$('#went').textContent],[true,5,'']);
    // answered elsewhere: the page does not know what was sent, so it says nothing
    S.decision=0;await P.pass(1000);eq([since.hidden,P.$('#went').textContent],[true,'']);
    const later=shown('words');Object.assign(later,{turn:5,yourTurn:true,said});await comes(P,later,8);
    eq(P.$('#went').textContent,'')},
async noWrongNumber(){
    // the pictures say that Ben had two turns in a row, so the count from the views would be wrong
    const view=V('land');Object.assign(view,{turn:5,yourTurn:true,phase:'MAIN2',stack:[]});
    const at=(turn,active)=>picture({turn,active,at:turn});
    const S=server({decision:5,view,frames:[at(1,'Ben'),at(2,'Ben'),at(3,'Ada'),at(4,'Ben'),at(5,'Ada')],pictures:5});
    const P=await page(S);await P.press('End turn');await P.pass(100);if(P.$('#sure').open){await P.pass(500);await P.press(P.$('#yes'))}
    const next=V('words');Object.assign(next,{turn:7,yourTurn:true,said:['Turn: Turn 6 (Ben)','Turn: Turn 7 (Ada)'].map(text=>({kind:'log',text}))});
    S.frames.push(at(6,'Ben'),at(7,'Ada'));Object.assign(S,{decision:6,view:next,pictures:7});
    await P.pass(1000);await P.pass(4000);
    // the pictures count Ben's turns: half of Forge's number would say 3
    eq(P.$('#went').textContent,"Since your last action: Ben did nothing on Ben's turn 4.")},
async noModel(){
    // an app that can say why there is no local model is believed, and Look again asks it anew
    const said=P=>[P.$('#nomodel').hidden,P.$('#nomodel span').textContent];
    const own="No local model found. Start the server in LM Studio's Developer tab, or start Ollama.";
    const S=server({running:false,nomodel:'Local models need Python. <b>Install it</b>.'});const P=await page(S);
    await P.press(P.$('#new'));eq(said(P),[false,S.nomodel]);
    delete S.nomodel;await P.press(P.$('#again'));await settle();eq(said(P),[false,own]);
    S.nomodel='Again.';await P.press(P.$('#again'));await settle();eq(said(P),[false,'Again.']);
    S.models=['a/model'];await P.press(P.$('#again'));await settle();eq(P.$('#nomodel').hidden,true)},
async picturesBesideText(){
    const S=boardWithPictures();const P=await page(S);
    const bear=P.card('Bear'),shock=P.card('Shock'),mountain=P.card('Mountain'),words=bear.textContent;
    eq([bear.classList.contains('p'),bear.children[0].tagName,bear.children[0].src,bear.children[0].alt],[true,'IMG','/picture/'+S.keys.Bear,'']);
    eq(bear.children.slice(1).map(e=>e.className),['n','f']);
    // only what is on the battlefield is fetched without being pointed at
    eq(S.got,[S.keys.Bear,S.keys.Wall]);
    // each is read to its end, so that the img element finds it in the browser's cache
    eq(S.read,S.got);
    for(const e of [shock,mountain])eq(e.querySelectorAll('img'),[]);
    eq(P.$('#note').hidden,false);
    // the text is that of a page without pictures, and complete
    const without=await page(Object.assign(boardWithPictures(),{keys:undefined}));eq(without.card('Bear').textContent,words);
    assert(words.includes('Bear')&&words.includes('+1/\u2060+1')&&words.includes('2/1')&&!words.includes('damage'),words);
    // pointed at: the picture beside the text, for a land and a card in a hand too
    const tip=P.$('#tip'),over=async e=>{for(const f of P.moves)f({target:e,clientX:5,clientY:5});await P.pass(500)};
    for(const name of ['Bear','Mountain','Shock']){
        await over(P.card(name));
        eq([tip.className,tip.style.display,tip.children.map(c=>c.tagName)],['p','grid',['IMG','DIV']],name);
        eq([tip.children[0].src,tip.children[0].alt],['/picture/'+S.keys[name],'']);
        eq(tip.children[1].children.map(c=>c.tagName).slice(0,3),['B','I','SPAN']);
        assert(tip.children[1].textContent.includes('Text of '+name),tip.textContent)}
    eq(S.got.length,4);
    for(const name of ['Shock','Mountain'])eq(P.card(name).querySelectorAll('img'),[],name+' only on hover');
    // no key, no picture: the box is as it was
    await over(P.card('Unkeyed'));eq([tip.className,tip.style.display,tip.children.map(c=>c.tagName)],['','block',['B','I','SPAN']]);
    await over(P.card('Bear'));await over(P.root);eq([tip.className,tip.style.display],['','none']);
    // a reason has no picture, also after a card had one
    await over(P.card('Bear'));const why=P.$('#table').all().find(e=>e.className=='say');why.dataset.why='Because.';await over(why);
    eq([tip.className,tip.style.display,tip.textContent],['','block','Because.']);
    // a card that is drawn again has its picture at once
    S.frames.push(S.frames[0]);S.got=[];await P.pass(1000);
    eq([P.card('Bear')!==bear,P.card('Bear').children[0].tagName,S.got],[true,'IMG',[]])},
async picturesInTurn(){
    const S=boardWithPictures();S.frames[0].players[0].bf=['Bear','Wall','Ox'].map((n,i)=>({i:20+i,n,pt:'1/1'}));
    let free;S.wait=new Promise(r=>free=r);const P=await page(S);await P.pass(1000);
    eq(S.got,[S.keys.Bear],'one at a time');
    S.status={[S.keys.Bear]:202,[S.keys.Wall]:404};S.wait=null;S.got=[];free();
    await P.pass(500);eq(S.got,[S.keys.Wall,S.keys.Ox],'the others meanwhile');
    eq([P.card('Ox').children[0].tagName,P.card('Bear').children[0].tagName],['IMG','SPAN']);
    S.got=[];await P.pass(400);eq(S.got,[],'not within the second');
    await P.pass(700);eq(S.got,[S.keys.Bear]);
    S.got=[];await P.pass(10000);assert(S.got.length>=8&&S.got.length<=10,'once a second: '+S.got.length);
    eq([...new Set(S.got)],[S.keys.Bear],'not again after 404 or 200');
    // a request that gets no answer is tried again, and then the picture is there
    S.status={[S.keys.Bear]:'down'};S.got=[];await P.pass(2500);assert(S.got.length>=2&&S.got.length<=3,''+S.got.length);
    S.status={};S.got=[];await P.pass(2000);eq([S.got,P.card('Bear').children[0].tagName],[[S.keys.Bear],'IMG']);
    // many that wait are all asked, not only the first ones
    const many=boardWithPictures(),names=[...Array(25).keys()].map(i=>'Card '+i);
    many.frames[0].players[0].bf=names.map((n,i)=>({i:100+i,n,pt:'1/1'}));
    many.keys=Object.fromEntries(names.map((n,i)=>[n,String(i).padStart(32,'0')]));
    many.status=Object.fromEntries(Object.values(many.keys).map(k=>[k,202]));
    const Q=await page(many);await Q.pass(3000);eq(new Set(many.got).size,25);
    // what is pointed at goes first
    many.got=[];const hand=Q.card('Shock');many.keys.Shock='f'.repeat(32);await Q.pass(1000);many.got=[];
    for(const f of Q.moves)f({target:hand,clientX:5,clientY:5});await Q.pass(100);eq(many.got[0],'f'.repeat(32));
    // before those that were never asked for either, and a box that was left does not come back with its picture
    let go;const late=boardWithPictures();late.wait=new Promise(r=>go=r);const R=await page(late);
    const tip=R.$('#tip'),at=e=>{for(const f of R.moves)f({target:e,clientX:5,clientY:5})};
    at(R.card('Shock'));await R.pass(100);late.wait=new Promise(r=>late.free=r);late.got=[];go();await R.pass(100);eq(late.got,[late.keys.Shock]);
    at(R.root);late.wait=null;late.free();await R.pass(1000);eq([tip.style.display,tip.className],['none','']);
    assert(late.got.length>1)},
async friendsPictures(){
    // spec 074: the friend is Ada, with three cards in hand and two on the battlefield
    const names=['Shock','Bear','Wall','Gone','Cut'],keys=Object.fromEntries(names.map((n,i)=>[n,String(i).repeat(32)]));
    const f=picture();f.players[0].hand=['Shock','Gone','Cut'].map((n,i)=>({i:i+1,n}));
    f.players[0].bf=['Bear','Wall'].map((n,i)=>({i:10+i,n,pt:'1/1'}));
    const S=friend('Ada',{ready:true,frames:[f],cards:{},status:{[keys.Bear]:202,[keys.Wall]:403,[keys.Gone]:404},cut:keys.Cut});
    const P=await page(S);await P.pass(3000);
    const h=()=>P.$('.me .h'),src=key=>'data:image/webp;base64,'+Buffer.from('RIFF....WEBP'+key).toString('base64');
    const has=name=>P.card(name).querySelectorAll('img').map(i=>i.src),count=name=>(S.got||[]).filter(k=>k==keys[name]).length;
    eq([S.got,h().classList.contains('pics'),P.$('#note').hidden],[undefined,false,true]);
    // they are ready later, when nothing else happens: the hand is drawn with them. A copy of a card that just
    // left goes as a picture makes the cards wider
    const ghost=P.document.createElement('div');ghost.className='ghost';P.$('#fx').append(ghost);
    // One picture at a time, as on the owner's page.
    let free;S.wait=new Promise(r=>free=r);S.keys=keys;await P.pass(3000);eq(S.got.length,1,'one at a time');
    S.wait=null;free();await P.pass(3000);eq(P.$('#fx').querySelectorAll('.ghost'),[]);
    eq([h().classList.contains('pics'),P.$('#note').hidden],[true,false]);
    eq([has('Shock'),has('Bear'),has('Wall'),has('Gone'),has('Cut')],[[src(keys.Shock)],[],[],[],[]]);
    // once each, but again after 202 and after a body that was cut off
    eq([count('Shock'),count('Wall'),count('Gone')],[1,1,1]);
    assert(count('Bear')>=2&&count('Bear')<=5,'Bear '+count('Bear'));assert(count('Cut')>=2&&count('Cut')<=5,'Cut '+count('Cut'));
    S.status={[keys.Wall]:403,[keys.Gone]:404};S.cut='';await P.pass(3000);
    eq([has('Bear'),has('Cut')],[[src(keys.Bear)],[src(keys.Cut)]]);
    const asked=S.got.length;await P.pass(20000);eq(S.got.length,asked);
    // pointed at, from memory too
    for(const g of P.moves)g({target:P.card('Shock'),clientX:5,clientY:5});await P.pass(500);
    eq([P.$('#tip').children[0].src,S.got.length],[src(keys.Shock),asked]);
    // the secret is in the header of each request and in no address
    for(const[url,headers]of S.all){eq(headers['X-Magic-Seat'],KEY,url);assert(!url.includes(KEY),url)}
    for(const e of P.root.all())assert(!(String(e.src)+JSON.stringify(e.attrs)).includes(KEY)&&!String(e.src).startsWith('/picture/'),e.src);
    // the owner's page asks as before: an address, and no header
    const O=boardWithPictures();let go;O.wait=new Promise(r=>go=r);const Q=await page(O);
    // and its pictures leave a copy of a card that left where it is
    const copy=Q.document.createElement('div');copy.className='ghost';Q.$('#fx').append(copy);
    O.wait=null;go();await Q.pass(2000);eq(Q.$('#fx').querySelectorAll('.ghost').length,1);
    eq(Q.card('Bear').children[0].src,'/picture/'+O.keys.Bear);
    const mine=O.all.filter(x=>x[0].startsWith('/picture/'));assert(mine.length);
    for(const[url,headers]of mine)eq(headers,{},url)},
async noPictures(){
    const S=Object.assign(boardWithPictures(),{keys:undefined});const P=await page(S);await P.pass(2000);
    eq(S.got,undefined);eq(P.$('#note').hidden,true);
    eq(P.$('#table').all().filter(e=>e.tagName=='IMG'&&e.className!='av'),[]);
    const bear=P.card('Bear');eq([bear.className,bear.children.map(e=>e.className)],['c',['n','f']]);
    for(const f of P.moves)f({target:bear,clientX:5,clientY:5});await P.pass(500);
    // the Bear is damaged, so the box has a line for that (spec 077)
    const tip=P.$('#tip');eq([S.got,tip.className,tip.style.display,tip.children.map(c=>c.tagName)],[undefined,'','block',['B','I','SPAN','I']]);
    // a server that has pictures shows the note, and one without them takes it away
    S.keys={};S.frames.push(S.frames[0]);await P.pass(1000);eq(P.$('#note').hidden,false);
    S.keys=undefined;await P.pass(1000);eq(P.$('#note').hidden,true)},
});
// what a turn did, and more room for the board (spec 071)
const visible=(P,where)=>P.$(where).querySelectorAll('.c').filter(e=>{for(;e;e=e.parent)if(e.hidden)return false;return true});
const names=(P,where)=>visible(P,where).map(e=>e.dataset.n||'');
const point=async(P,e,x,y)=>{for(const f of P.moves)f({target:e,clientX:x,clientY:y});await settle()};
Object.assign(SCENARIOS,{
// spec 073: the buttons that act stand first, then the choices, in the order of the page
async actsFirst(){
    const goblin=id=>({id,name:'Goblin',creature:true,power:1,toughness:1,zone:'Battlefield'});
    const attack=ask('attack',[creature('#0',1,'Ox'),creature('#1',2,'Bear'),creature('#2',1,'Ox',9)],{phase:'COMBAT_DECLARE_ATTACKERS'});
    attack.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];Object.assign(attack.question,{min:0,max:2});
    const hit=(id,other)=>({id,kind:'block',label:id,other,card:{id:1,name:'Wall',mine:true,creature:true,toughness:4,zone:'Battlefield'}});
    const block=ask('block',[hit('#0',8),hit('#1',9)],{});block.them.battlefield=[goblin(8),goblin(9)];Object.assign(block.question,{min:0,max:2});
    const card=(id,n,name)=>({id,kind:'card',label:id,card:{id:n,name,zone:'Hand',mine:true}});
    const many=ask('card',[card('#0',1,'Ox'),card('#1',2,'Bear')],{});Object.assign(many.question,{min:0,max:2});
    const S=server({decision:5,view:attack});const P=await page(S);
    const order=()=>P.$('#ch').querySelectorAll('button').map(P.words);
    eq(order().slice(0,3),['Attack with all','Done','No attack']);eq(order().length,6);
    await comes(P,block,6);eq(order().slice(0,2),['Done','No block']);eq(order().length,4);
    await comes(P,many,7);eq(order().slice(0,2),['Done','None']);eq(order().length,4);
    // with one to pick Done keeps its place while it is not seen, so No attack does not move
    const one=ask('attack',[creature('#0',1,'Ox')],{phase:'COMBAT_DECLARE_ATTACKERS'});one.you.battlefield=[bear(1,'Ox')];
    Object.assign(one.question,{min:0,max:1});await comes(P,one,8);
    const done=()=>P.$('#ch').querySelectorAll('button')[0];
    eq([order().slice(0,2),done().hidden,done().style.visibility],[['Done','No attack'],false,'hidden']);
    await P.click(P.card('Ox','.me'));eq(done().style.visibility,'')},
async doubleClicks(){
    const attack=ask('attack',[creature('#0',1,'Ox'),creature('#1',2,'Bear')],{phase:'COMBAT_DECLARE_ATTACKERS'});Object.assign(attack.question,{min:0,max:2});
    const hit=(id,card)=>({id,kind:'block',label:id,other:8,card:{id:card,name:'Wall',mine:true,creature:true,toughness:4,zone:'Battlefield'}});
    const block=ask('block',[hit('#0',1),hit('#1',2)],{});Object.assign(block.question,{min:0,max:2});
    const S=server({decision:5,view:attack});const P=await page(S);let n=5;
    for(const[view,name,answer]of[[attack,'Done','none'],[attack,'No attack','none'],[block,'No block','none'],[block,'Done','none']]){
        await comes(P,view,++n);const sent=S.posts.length;
        await P.press(name,2);eq(S.posts.length,sent,'the second click of a double click on '+name);
        await P.press(name);eq([S.posts.length,P.posts().at(-1).answer],[sent+1,answer],name)}},
async lossesAbove(){
    const bf=[{id:3,name:'Ox',creature:true,zone:'Battlefield'}];
    const first=shown('land');Object.assign(first,{turn:1,yourTurn:true,phase:'MAIN2',stack:[]});first.you.life=20;first.them.life=20;first.you.battlefield=bf;
    const S=server({decision:5,view:first});const P=await page(S);
    await P.press('Pass');await P.press(P.$('#yes'));await P.pass(500);await P.press(P.$('#yes'));eq(S.posts.length,1);
    const log=['Turn: Turn 2 (Ben)','Life: Life: Ada 20 > 13','Zone Change: Ox (3) was put into Graveyard from Battlefield.','Turn: Turn 3 (Ada)'];
    const next=shown('words');Object.assign(next,{turn:3,yourTurn:true,phase:'MAIN1',said:log.map(text=>({kind:'log',text}))});next.you.life=13;next.them.life=20;next.you.battlefield=[];
    S.frames.push(picture({turn:3,at:1,nlog:4,log}));Object.assign(S,{decision:6,view:next,pictures:2});
    await P.pass(2000);await P.until('Your first main phase.');
    eq(P.$('#went').textContent.split('\n'),['Since your last action: You went from 20 to 13 life.','You lost Ox.'])},
async listStaysOpen(){
    const view=shown('land');view.stack=[];const lines=n=>Array.from({length:n},(_,i)=>({kind:'log',text:'Land: Ben played Swamp '+i}));
    const S=server({decision:5,view});const P=await page(S);const since=P.$('#since');let n=5;
    const next=async(count,more)=>{await P.press('Pass');if(P.$('#sure').open){await P.pass(500);await P.press(P.$('#yes'))}
        const v=JSON.parse(JSON.stringify(view));v.said=lines(count);await comes(P,v,++n,more)};
    // the page tells a change of the list, as a browser does
    const toggled=open=>{since.open=open;since.ontoggle()};
    await next(1);eq([since.hidden,since.open],[false,true],'one line');
    await next(20);eq([since.open,since.querySelectorAll('li').length],[true,20],'twenty lines');
    toggled(false);await next(3);eq(since.open,false,'closed by the player');
    await next(20);eq(since.open,false,'and at the question after');
    toggled(true);await next(3);eq(since.open,true,'opened again');
    toggled(false);Object.assign(S,{id:'g2',frames:[picture()],decision:0,view:null,pictures:1});await P.pass(2000);
    const v=JSON.parse(JSON.stringify(view));v.said=lines(2);await comes(P,v,++n);
    await next(2);eq(since.open,true,'open in a new game')},
async cutOption(){
    const long='Use Chandra: -2: '+'Chandra deals damage to any target. '.repeat(8).trim();
    const view=ask('priority',[{id:'#0',kind:'activate',label:'#0',text:'-2: '+long.slice(17),card:{id:1,name:'Chandra',zone:'Battlefield',mine:true}},way('ok')],{});
    const S=server({decision:5,view});const P=await page(S);
    const b=P.$('#ch').querySelector('button'),tip=P.$('#tip'),span=b.firstChild;
    const hover=()=>{for(const f of P.moves)f({target:span,clientX:5,clientY:5})},away=()=>{for(const f of P.moves)f({target:P.$('#q'),clientX:9,clientY:9})};
    const focus=()=>{for(const f of P.ins)f({target:b})},blur=()=>{for(const f of P.outs)f({target:b})};
    const see=()=>[tip.style.display,tip.textContent];
    // not cut: nothing opens
    hover();focus();eq(tip.style.display=='block',false,'a text that fits');blur();
    span.scrollHeight=108;span.clientHeight=36;
    hover();eq(see(),['block',span.textContent]);eq(span.textContent,long,'the whole text');away();eq(tip.style.display,'none');
    focus();eq(see(),['block',long],'by the keyboard');
    // the button says its text itself: nothing is added that would say it twice, and nothing takes from it
    eq([b.getAttribute('aria-label'),b.getAttribute('aria-describedby'),span.textContent],[null,null,long]);
    blur();eq(tip.style.display,'none');
    b.clicked=true;focus();eq(tip.style.display,'none','a click gives no keyboard focus')},
// spec 073: a half that scrolls keeps a focused card clear of the bar that stays, at your bottom and at their top
async barsKeptClear(){
    const S=server({decision:5,view:V('land')});const P=await page(S);
    const table=P.$('#table'),them=P.$('.them'),me=P.$('.me'),pad=()=>[them.style.scrollPaddingTop,me.style.scrollPaddingBottom];
    // more on the table than it has room for, so that a name would leave the window
    them.firstChild.offsetHeight=61;me.firstChild.offsetHeight=83;table.scrollHeight=900;table.clientHeight=300;
    P.sized.get(table)();assert(table.classList.contains('tight'));eq(pad(),['61px','83px']);
    // a bar that wraps to another line later
    me.firstChild.offsetHeight=120;P.sized.get(table)();eq(pad(),['61px','120px'])},
async resultsAreTold(){
    const first=shown('land');Object.assign(first,{turn:1,yourTurn:true,phase:'MAIN2',stack:[]});first.you.life=20;first.them.life=20;
    const S=server({decision:5,view:first});const P=await page(S);
    await P.press('Pass');await P.press(P.$('#yes'));await P.pass(500);await P.press(P.$('#yes'));eq(S.posts.length,1);
    const log=['Turn: Turn 2 (Ben)','Combat: Ben assigned Ape (4) to attack Ada.','Life: Life: Ada 20 > 13',
        'Zone Change: Ox (3) was put into Graveyard from Battlefield.',
        'Zone Change: Face-down card (H1) was put into Graveyard from Battlefield.',
        'Zone Change: Face-down card (H2) was put into Exile from Battlefield.','Turn: Turn 3 (Ada)'];
    const next=shown('words');Object.assign(next,{turn:3,yourTurn:true,phase:'MAIN1',said:log.map(text=>({kind:'log',text}))});
    next.you.life=13;next.them.life=20;
    S.frames.push(picture({turn:3,at:1,nlog:7,log}));Object.assign(S,{decision:6,view:next,pictures:2});
    await P.pass(2000);await P.until('Your first main phase.');
    const went=P.$('#went').textContent;
    // Ben had a whole turn: the last three things of it, and the life total among them
    assert(went.startsWith('Since your last action: Ben attacked Ada with Ape.\nYou went from 20 to 13 life.'),went);
    const want=['Ben attacked Ada with Ape','= Ada went from 20 to 13 life','= Ox went to the graveyard',
        '= A face-down card went to the graveyard','= A face-down card went to exile'];
    const after=list=>list.slice(list.indexOf(want[0]),list.indexOf(want[0])+want.length);
    eq(after(P.$('#since').querySelectorAll('li').map(l=>l.textContent)),want);
    const acts=P.$('#acts').children;eq(after(acts.map(e=>e.textContent)),want);
    // a result is no button
    eq(acts.filter(e=>e.textContent.startsWith('= ')).map(e=>e.tagName),['DIV','DIV','DIV','DIV']);
    // nothing about life after a reload: there is no view before
    const R=await page(S);eq(R.$('#went').textContent,'');
    // hit in your own turn: no turn went by, and the line says it all the same
    await P.pass(500);await P.press('Pass');eq(S.posts.length,2);const own=shown('words');Object.assign(own,{turn:3,yourTurn:true});own.you.life=11;own.them.life=32;
    await comes(P,own,7);
    assert(P.$('#went').textContent.startsWith("Since your last action: Your life went from 13 to 11.\nBen's life went from 20 to 32."),JSON.stringify(P.$('#went').textContent))},
async inviteFolds(){
    const link='https://my-computer.tail1234.ts.net/#seat='+KEY;
    const opening=(at)=>picture({turn:0,phase:'',active:null,at});
    const later=picture({at:1,nlog:1,log:['Turn: Turn 1 (Ada)']});
    const S=server({friends:true,link,frames:[opening(0)]});const P=await page(S);
    const see=(Q=P)=>[Q.$('#invite').hidden?'':'row',Q.$('#mylink').hidden?'':'button'];
    eq(see(),['row',''],'in the opening hands');
    S.frames.push(later);await P.pass(2000);
    eq(see(),['','button'],'after them');eq([P.$('#mylink').textContent,P.$('#link').value],["Friend's link",link]);
    await P.press(P.$('#mylink'));eq(see(),['row','button']);eq(P.$('#mylink').getAttribute('aria-expanded'),'true');
    await P.pass(2000);eq(see(),['row','button'],'it stays shown');
    await P.press(P.$('#mylink'));eq(see(),['','button']);eq(P.$('#mylink').getAttribute('aria-expanded'),'false');
    eq(elsewhere(P,P.$('#link')),[]);
    // looking back at the opening hands does not bring it back
    await P.press(P.$('#prev'));eq(see(),['','button']);await P.press(P.$('#live'));
    // a reload, and the end of the game
    const R=await page(S);eq(see(R),['','button'],'reload');
    Object.assign(S,{live:false,running:false,result:'Ada wins on turn 1'});await P.pass(3000);eq(see(),['','button'],'the game is over');
    await P.press(P.$('#mylink'));
    // a new game has a new link, and starts with the row
    Object.assign(S,{id:'g2',live:true,running:true,result:'',link:link.replace(KEY,'b'.repeat(43)),frames:[opening(0)]});
    await P.pass(3000);eq(see(),['row',''],'a new game');eq(P.$('#link').value,S.link);
    S.frames.push(later);await P.pass(2000);eq(see(),['','button'],'and it folds again');
    delete S.link;await P.pass(2000);eq(see(),['',''],'without a link there is neither');
    // New game and Start after a finished game: the row is there before the new game's first picture
    const F=server({friends:true,link,frames:[opening(0),later]});const Q=await page(F);eq(see(Q),['','button']);
    Object.assign(F,{live:false,running:false,result:'Ada wins on turn 1'});await Q.pass(3000);
    await Q.press(Q.$('#new'));Q.$('#ada').value='me';Q.$('#ben').value='friend';
    Object.assign(F,{running:true,link:link.replace(KEY,'c'.repeat(43))});await Q.press(Q.$('#go'));await Q.pass(3000);
    eq([Q.posts().length,Q.$('#link').value],[1,F.link]);eq(see(Q),['row',''],'after Start, with the old board still there');
    Object.assign(F,{id:'g2',live:true,result:'',frames:[opening(0)]});await Q.pass(2000);eq(see(Q),['row',''],'its first picture');
    // a narrow window keeps the row
    const N=await page(server({friends:true,link,frames:[opening(0),later]}),true);eq(see(N),['row','']);
    // and so does a game without a friend
    eq(see(await page(server({frames:[later]}))),['',''])},
async hiddenHand(){
    const view=shown('land');view.them.handSize=3;
    const S=server({decision:5,view});const P=await page(S);
    eq([P.$('.them .h').hidden,names(P,'.them .h')],[true,[]]);
    // the bar has their backs, which say how many and nothing else (spec 095)
    const held=P.$('.them .bar').querySelector('.backs');
    eq([held.getAttribute('aria-label'),held.textContent,held.querySelectorAll('i').length],['Ben has 3 cards in hand','3',3]);
    assert(!P.$('.me .h').hidden&&names(P,'.me .h').length,'your own hand has its row');
    // a card of theirs from a pile, with a choice for it, has a row, and the backs have none
    const pile=shown('land');pile.them.handSize=2;pile.them.graveyard=[{id:900,name:'Shock'}];
    pile.question={kind:'choose',title:'TARGET for X: ',min:1,max:1,choices:[{id:'#0',kind:'card',card:{id:900,name:'Shock',zone:'Graveyard'}}]};
    await P.press('Pass');await comes(P,pile,6);
    // alone it is a large card in the window (spec 095), and not on the board too
    eq([P.$('.them .h').hidden,P.$('#ch').querySelectorAll('.big').map(b=>b.dataset.n)],[true,['Shock']]);
    // with a card of the board to choose from too, it is chosen on the board, and so has its row
    const two=JSON.parse(JSON.stringify(pile));two.them.battlefield=[{id:901,name:'Ox'}];
    two.question.choices.push({id:'#1',kind:'card',card:{id:901,name:'Ox',zone:'Battlefield'}});
    await comes(P,two,7);
    eq([P.$('.them .h').hidden,names(P,'.them .h')],[false,['Shock']]);
    // a narrow window has the row, as before
    const N=await page(server({decision:5,view}),true);eq([N.$('.them .h').hidden,names(N,'.them .h')],[false,['','','']]);
    // a replay shows the hand, and Hands takes it away. Your own side keeps its row of backs
    const R=await page(server({people:null,live:false,frames:[picture()]}));
    eq([R.$('.them .h').hidden,names(R,'.them .h')],[false,['Island']]);
    await R.press(R.$('#hands'));eq([R.$('.them .h').hidden,names(R,'.them .h')],[true,[]]);
    eq([R.$('.me .h').hidden,names(R,'.me .h')],[false,['']])},
async cardTextGoes(){
    // beside the cards with a choice: a creature of theirs, a card in hand that cannot be played and a land
    const first=shown('words');first.them.battlefield=[{id:800,name:'Ox',creature:true,power:2,toughness:2}];
    first.hand.push({id:801,name:'Elk'});first.you.battlefield.push({id:802,name:'Island',land:true});
    const S=server({decision:5,view:first});const P=await page(S);
    const tip=()=>P.$('#tip').style.display,card=()=>P.card('Bitter Triumph','.me');
    let x=10;const over=async()=>{await point(P,card(),x+=10,5);eq(tip(),'block','a move onto a card shows it')};
    const gone=async how=>{eq(tip(),'none',how);await point(P,card(),x,5);eq(tip(),'none',how+', and the mouse rests')};
    await over();await P.click(card());eq([tip(),P.list().length],['none',2],'a click that opens the list');
    await P.key('Escape');eq(P.list(),null);await gone('a click on a card');
    for(const[name,side]of[['Ox','.them'],['Elk','.me'],['Island','.me']]){const e=P.card(name,side),how='a click on '+name+', which has no choice';
        eq(e.classList.contains('can'),false,name);await point(P,e,x+=10,5);eq(tip(),'block',name);
        await P.click(e);eq(tip(),'none',how);await point(P,e,x,5);eq(tip(),'none',how+', and the mouse rests')}
    await over();await P.click(P.button('Pass this phase'));await gone('a click on a choice');
    await P.pass(1000);await comes(P,shown('words'),6);
    await over();await P.type(P.card('Multiversal Passage','.me'),'Enter');eq(S.posts.length,2);await gone('a key that answers');
    await comes(P,shown('words'),7);
    await over();await P.press('Pass');await gone('an answer');
    await comes(P,shown('words'),8);
    await over();S.frames.push(picture({at:1,nlog:1}));await P.pass(1000);await gone('a new drawing');
    await over();
    // a reason that a click pinned stays
    const why=P.$('#title');why.dataset.why='Because.';
    await P.click(why);eq([tip(),P.$('#tip').textContent],['block','Because.']);
    S.frames.push(picture({at:2,nlog:2}));await P.pass(1000);eq([tip(),P.$('#tip').textContent],['block','Because.'],'a new drawing');
    await P.press('Pass');eq([tip(),P.$('#tip').textContent],['block','Because.'],'an answer')},
async exileList(){
    const view=shown('land');view.you.graveyard=[{id:900,name:'Shock'}];view.you.exile=[{id:901,name:'Opt'},{id:903},{id:902,name:'Duress'}];
    view.them.exile=[];view.them.graveyard=[];
    const S=server({decision:5,view});const P=await page(S);
    const said=(where,start)=>P.$(where).all().find(e=>e.classList.contains('meta')&&e.textContent.startsWith(start));
    const over=async(e,x)=>{await point(P,e,x,5);return[P.$('#tip').children[0].textContent,P.$('#tip').children[1].textContent]};
    eq(said('.me .bar','exile').textContent,'exile 3');eq(said('.me .bar','graveyard').textContent,'graveyard 1');
    eq(await over(said('.me .bar','exile'),5),['Exile, newest first','Duress\na face-down card\nOpt']);
    eq(await over(said('.me .bar','graveyard'),50),['Graveyard, newest first','Shock']);
    eq(said('.them .bar','exile'),undefined,'nothing in exile, no text');
    assert(!P.$('.them .bar').textContent.includes('exile'))},
});
// one click does not waste a card (spec 087). These views are the engine's own
const E=name=>JSON.parse(JSON.stringify(INPUT.asked[name][0]));
const tapButtons=P=>P.$('#taps').querySelectorAll('button').map(P.words);
const group=(P,name)=>{const e=P.$('.me').querySelectorAll('.ld').find(e=>e.textContent.includes(name));assert(e,'no land '+name);return e};
const modeShown=P=>[P.$('#taps').hidden,P.button('Tap lands yourself').getAttribute('aria-expanded')];
Object.assign(SCENARIOS,{
async onlyUnusualCost(){
    const S=server({decision:5,view:E('evoke')});const P=await page(S);
    const deceit=P.card('Deceit','.me');
    eq(deceit.getAttribute('aria-haspopup'),'true');
    await P.click(deceit);eq([S.posts,P.list()],[[],['Cast Deceit with Evoke, {U/B}{U/B}']]);
    // no bracket in its text, and an effect can be paid for
    eq(P.$('#opts').querySelectorAll('p'),[]);
    await P.option(P.list()[0]);await P.option(P.list()?P.list()[0]:'',1).catch(()=>{});eq(P.posts().map(p=>p.answer),['#0']);
    // an ordinary cost is one click
    await comes(P,E('evoke'),6);await P.click(P.card('Duress','.me'));eq([P.list(),P.posts().map(p=>p.answer)],[null,['#0','#1']]);
    // what the cost means, and that nothing will come of it
    await comes(P,E('catharsis'),7);await P.click(P.card('Catharsis','.me'));
    eq(P.list(),['Cast Catharsis with Evoke, {R/W}{R/W}']);
    const note=P.$('#opts').querySelector('p');
    eq(note.textContent,"If you do, it's sacrificed when it enters.\nNot enough mana of one color: the effect will not happen.");
    eq(P.$('#opts').querySelector('button').getAttribute('aria-describedby'),note.id);
    await P.option(P.list()[0]);eq(P.posts().map(p=>p.answer),['#0','#1','#0'])},
async howToPay(){
    const S=server({decision:5,view:E('pay')});const P=await page(S);
    eq(P.q(),'Which effect of Deceit do you pay for?');
    const names=P.names('#ch');eq([names.length,names.at(-1)],[3,'Do not cast it']);
    assert(names[0].startsWith('{B}{B}: When this creature enters')&&names[1].startsWith('{U}{U}: '),names);
    await P.press(names[1]);eq(P.posts().map(p=>p.answer),['#1']);
    await comes(P,E('pay'),6);await P.press('Do not cast it');eq(P.posts().map(p=>p.answer),['#1','none']);
    await comes(P,E('x'),7);eq(P.q(),'Choose X for Banefire.');
    eq(P.names('#ch'),[...Array(13).keys()].map(String).concat('Do not cast it'));
    await P.press('12');await comes(P,E('x'),8);await P.press('Do not cast it');
    eq(P.posts().map(p=>p.answer).slice(2),['#12','none']);
    // the table names the card it refused, for the coach. A person reads other words for an X or a color to pay
    let n=9;const told=async(name,card)=>{const v=E(name);v.said=[{kind:'error',text:'engine could not play '+card+' (3)'}];
        await comes(P,v,n++);return P.$('#told').textContent};
    eq(await told('x','Banefire'),'The game could not cast it.');
    eq(await told('pay','Deceit'),'The game could not cast it.');
    eq(await told('evoke','Duress'),'engine could not play Duress (3)')},
async tapOnBoard(){
    const S=server({decision:5,view:E('lands')});const P=await page(S);
    const answers=()=>P.posts().map(p=>p.answer);
    await P.press('Tap lands yourself');eq(S.posts,[]);
    // in the order of the names, and then of the colors
    const all=['Tap Island for U','Tap Restless Reef for U ×2','Tap Restless Reef for B ×2','Tap Swamp for B ×2','Tap Watery Grave for U','Tap Watery Grave for B'];
    eq(tapButtons(P),all);
    // one color: the click taps
    await P.click(group(P,'Swamp'));eq([P.list(),answers()],[null,['#3']]);
    // the mode stays over the next question, and a land that is tapped goes while the others keep their places
    await comes(P,E('floating'),6);eq(modeShown(P),[false,'true']);
    eq(tapButtons(P),all.map(n=>n.replace('Swamp for B ×2','Swamp for B')));
    assert(P.q().endsWith('Floating: {B}. It is gone when this step ends.'),P.q());
    await P.click(group(P,'Watery Grave'));eq(P.list(),['Tap Watery Grave for U','Tap Watery Grave for B']);
    // one of two lands of a name is tapped, and can still be used: the group taps the other
    await comes(P,E('reef'),7);eq(modeShown(P),[false,'true']);
    await P.click(group(P,'Restless Reef'));eq(P.list(),['Tap Restless Reef for U','Tap Restless Reef for B']);
    await P.option('Tap Restless Reef for B');eq(answers(),['#3','#4']);
    // a spell ends it
    await comes(P,E('lands'),8);eq(modeShown(P),[false,'true']);await P.click(P.card('Duress','.me'));eq(answers().at(-1),'#0');
    await comes(P,E('floating'),9);eq([modeShown(P),group(P,'Swamp').classList.contains('can')],[[true,'false'],false]);
    // and so does a pass
    await P.press('Tap lands yourself');await comes(P,E('lands'),10);eq(modeShown(P),[false,'true']);
    await P.press('Pass');await comes(P,E('floating'),11);eq(modeShown(P),[true,'false'])},
});
// the strip between the halves, and phases that answer (spec 076)
const PASSES={pass:'Pass',next:/^Pass (this phase|until my turn)$/,turn:'End turn',ok:'Let it resolve'};
const chButtons=P=>P.$('#ch').querySelectorAll('button');
const passButton=(P,id)=>P.buttons('#pass').find(b=>PASSES[id] instanceof RegExp?PASSES[id].test(P.words(b)):P.words(b)==PASSES[id]);
// answers with one choice of the question, as a person would, by mouse or by keyboard. Returns how it was answered
async function choose(P,view,c,keys){
    // a card of the large window (spec 095) is picked and then sent
    const q=view.question,kind=q.kind,many=q.max>1||kind=='order',big=P.$('#ch').classList.contains('large'),done=many||big||/^(attack|block)$/.test(kind),detail=keys?0:1;
    const press=b=>{assert(b.tagName=='BUTTON'&&!b.disabled&&!P.off(b),'a button that answers');return P.press(b,detail)};
    const use=async e=>{if(!keys)return P.click(e);assert.strictEqual(e.getAttribute('tabindex'),'0','reached with Tab');await P.type(e,'Enter')};
    if(c.kind=='tap'&&!chButtons(P).some(b=>b.hidden===false&&b.answers&&b.answers.ids.includes(c.id)&&!P.$('#taps').hidden))await press(P.button('Tap lands yourself'));
    let how,own=false,ids=[c.id];
    const b=chButtons(P).find(b=>b.answers&&b.answers.ids.includes(c.id));
    if(b)ids=b.answers.ids;
    if(PASSES[c.id]){await press(passButton(P,c.id));if(P.$('#sure').open){await P.pass(500);await press(P.$('#yes'))}how='pass'}
    else if(!b.hidden){await press(b);how='button'}
    else{const words=P.words(b),cards=()=>P.$('#table').querySelectorAll('[data-i]').filter(e=>e.classList.contains('can'));
        const of=id=>cards().find(e=>e.dataset.i==String(id))||cards().find(e=>e.dataset.i.split(',').includes(String(id)));
        let e;if(c.kind=='player')e=P.$('#table').querySelectorAll('[data-who]').find(e=>e.dataset.who==c.label);
        else e=of(c.card.id);
        assert(e&&e.classList.contains('can'),'a card with a gold edge for '+c.id);
        own=c.kind!='player'&&e.dataset.i==String(c.card.id);
        await use(e);
        if(c.kind=='block'){const other=of(c.other);assert(other,'the attacker of '+c.id);own=true;await use(other)}
        if(P.list()){const o=P.$('#opts').querySelectorAll('button').find(x=>P.words(x)==words);assert(o,'no option '+words+' in '+JSON.stringify(P.list()));
            await P.click(o,detail)}
        how='card'}
    if(done){
        // as many more as must be picked, by their buttons or cards
        for(const x of q.choices){const now=chButtons(P).find(b=>P.words(b)=='Done');if(!P.off(now))break;
            if(x.id!=c.id){const y=chButtons(P).find(b=>b.answers&&b.answers.ids.includes(x.id));
                if(y&&!y.hidden)await P.press(y,detail);
                else await P.click(x.kind=='player'?P.$('#table').querySelectorAll('[data-who]').find(e=>e.dataset.who==x.label):
                    P.$('#table').querySelectorAll('[data-i]').find(e=>e.classList.contains('can')&&e.dataset.i==String(x.card.id)))}}
        await press(P.button('Done'))}
    return{how,own,ids,done}}
Object.assign(SCENARIOS,{
async everyChoice(){
    const hand=(id,name)=>({id,name,zone:'Hand',mine:true}),lib=(id,name)=>({id,name,zone:'Library',mine:true});
    const views=[];
    // the saved questions, as saved and with their cards on the board
    for(const name of Object.keys(INPUT.views)){views.push([name,V(name)]);views.push([name+', on the board',shown(name)])}
    // what none of them has
    const mixed=ask('choose',[{id:'#0',kind:'card',card:lib(70,'Opt')},{id:'#1',kind:'player',label:'Ben'},{id:'#2',kind:'card',card:{id:71,name:'Elk',zone:'Graveyard',mine:true}},
        {id:'#3',kind:'text',label:'none of them'},{id:'#4',kind:'card',card:{id:72,name:'Shock',zone:'Stack'}}],{stack:[{card:72,name:'Shock',by:'Ben',text:'Shock'}]});
    mixed.you.graveyard=[{id:71,name:'Elk'}];views.push(['mixed',mixed]);
    const two=JSON.parse(JSON.stringify(mixed));Object.assign(two.question,{min:2,max:3});views.push(['two of them',two]);
    const jace=ask('attack',[creature('#0',1,'Bear'),creature('#1',1,'Bear',9)]);jace.you.battlefield=[bear(1,'Bear')];
    jace.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];Object.assign(jace.question,{min:0,max:1});views.push(['a planeswalker',jace]);
    const manland=(id,tapped)=>({id,name:'Den',zone:'Battlefield',mine:true,land:true,tapped});
    const lands=ask('choose',[{id:'#0',kind:'card',card:manland(1,false)},{id:'#1',kind:'card',card:manland(2,true)}],{});
    lands.you.battlefield=[manland(1,false),manland(2,true)];views.push(['lands that are shown as one',lands]);
    const alike=ask('choose',[{id:'#0',kind:'card',card:hand(1,'Ox')},{id:'#1',kind:'card',card:hand(2,'Ox')}],{hand:[{id:1,name:'Ox'},{id:2,name:'Ox'}]});
    Object.assign(alike.question,{min:2,max:2});views.push(['two alike',alike]);
    const three=ask('choose',[1,2,3].map(id=>({id:'#'+(id-1),kind:'card',card:manland(id,false)})),{});
    three.you.battlefield=[1,2,3].map(id=>manland(id,false));Object.assign(three.question,{min:2,max:2});views.push(['two of three lands in one chip',three]);
    const used={};
    for(const[name,view]of views){
        if(view.question.kind=='name')continue;
        for(const c of view.question.choices||[])for(const keys of [false,true]){
            const S=server({decision:5,view,store:keeps({triggers:'own'})});const P=await page(S);
            let got;try{got=await choose(P,view,c,keys)}catch(e){e.message=`${name} ${c.id} ${keys?'keyboard':'mouse'}: ${e.message}`;throw e}
            used[got.how]=1;
            assert.strictEqual(S.posts.length,1,`${name} ${c.id}: one answer`);
            const sent=S.posts[0][1].answer.split(';');
            // the answer of its button, which is the first of those that read the same, or of its own card
            const want=got.how=='pass'?[c.id]:got.how=='button'&&!got.done?[got.ids[0]]:got.own?[c.id]:got.ids;
            assert(sent.some(i=>want.includes(i)),`${name} ${c.id}: sent ${sent}, not ${want}`)}
    }
    eq(Object.keys(used).sort(),['button','card','pass']);
    // no button that answers was taken away without a card: what is left unpicked is sent as before
    for(const[name,view]of [['attack',shown('attack')],['block',shown('block')],['targets',shown('targets')]]){
        const S=server({decision:5,view,store:keeps({triggers:'own'})});const P=await page(S);
        await P.press(/^No/.test(P.names('#ch')[0])?P.names('#ch')[0]:P.names('#ch').find(n=>/^(No|None)/.test(n)));eq(P.posts()[0].answer,'none',name)}
    // a name is typed, and sent with Enter or with Done
    for(const by of ['key','button']){const S=server({decision:5,view:V('name')});const P=await page(S);const box=P.$('#card');
        box.value='Watery Grave';box.oninput();if(by=='key'){box.onkeydown({key:'Enter',preventDefault(){}});await settle()}else await P.press('Done');
        eq(P.posts().map(x=>x.answer),['Watery Grave'],by)}
    // with the hands put away there is no card to click, so its button is there
    const S=server({decision:5,view:shown('words')});const P=await page(S);
    assert(!P.names('#ch').includes('Cast Duress, {B}'));await P.press(P.$('#hands'));await P.pass(500);
    await P.press('Cast Duress, {B}');eq(P.posts()[0].answer,'#5')},
async phaseClicks(){
    const view=shown('land');view.stack=[];
    const phase=(P,name)=>P.$('#phases').querySelectorAll('button').find(b=>b.dataset.p==name);
    const gold=P=>P.$('#phases').querySelectorAll('.go').map(b=>b.dataset.p);
    const S=server({decision:5,view,frames:[picture(),picture({at:1,nlog:1,phase:'MAIN2'})],pictures:2});const P=await page(S);
    eq(gold(P),['Attack','End']);
    eq([phase(P,'Attack').getAttribute('aria-disabled'),phase(P,'Attack').title],['false','Pass. Goes to combat. You can still play cards in your second main phase.']);
    assert(phase(P,'End').title.startsWith('End turn. '));
    // one that does not answer does nothing
    await P.press(phase(P,'Main 2'));eq([S.posts.length,P.$('#pos').value,P.q()],[0,1,'Your first main phase.']);
    // one click, one answer, and no second from a double click or from the next click
    await P.press(phase(P,'Attack'),2);eq(S.posts.length,0);
    let free;S.hold=new Promise(r=>free=r);
    await P.press(phase(P,'Attack'));await P.press(phase(P,'Attack'));await P.press(phase(P,'End'));
    eq([P.posts().map(x=>x.answer),gold(P),P.$('#sure').open],[['pass'],[],false]);
    S.hold=null;free();await settle();await P.press(phase(P,'Attack'));eq([S.posts.length,gold(P),phase(P,'Attack').title],[1,[],'']);
    // in the first 400 milliseconds of a question it does nothing
    Object.assign(S,{decision:6,view});while(!gold(P).length)await P.pass(50);
    await P.press(phase(P,'Attack'));eq([S.posts.length,P.$('#pos').value],[1,1]);
    // with a land left to play, the end of the turn is asked about first
    await P.pass(500);await P.press(phase(P,'End'));
    eq([S.posts.length,P.$('#sure').open,P.$('#st').textContent],[1,true,'You can still play a land this turn. End your turn anyway?']);
    await P.pass(500);await P.press(P.$('#yes'));eq(P.posts().at(-1).answer,'turn');
    const second=shown('land2');second.stack=[];await comes(P,second,7);eq(gold(P),['End']);
    await P.press(phase(P,'End'));eq([S.posts.length,P.$('#sure').open],[2,true]);await P.press(P.$('#back'));
    // looking back, a phase goes to the next picture with that phase, and answers nothing
    await comes(P,view,8);await P.press(P.$('#prev'));eq(gold(P),[]);
    // the second click of a double click looks nowhere: the first may have answered, and pictures come since
    await P.press(phase(P,'Main 2'),2);eq([P.$('#pos').value,S.posts.length],[0,2]);
    await P.press(phase(P,'Main 2'));eq([P.$('#pos').value,S.posts.length],[1,2]);
    await P.press(P.$('#live'));await P.pass(500);eq(gold(P),['Attack','End']);
    // without the server it does nothing
    S.down=true;await P.pass(2000);eq(gold(P),[]);await P.press(phase(P,'Attack'));eq([S.posts.length,P.$('#pos').value],[2,1]);
    S.down=false;await P.pass(1000);
    // a held key answers once: the page stops the repeats of a phase that answers
    eq([await P.key('Enter',true,phase(P,'Attack')),await P.key('Enter',false,phase(P,'Attack'))],[true,false]);
    // the attack: Main 2 is no attack, unless an attacker is picked
    const attack=ask('attack',[creature('#0',1,'Ox')],{phase:'COMBAT_DECLARE_ATTACKERS'});attack.you.battlefield=[bear(1,'Ox')];
    Object.assign(attack.question,{min:0,max:1});await comes(P,attack,9);
    eq([gold(P),phase(P,'Main 2').title],[['Main 2'],'No attack']);
    await P.click(P.card('Ox','.me'));eq(gold(P),[]);await P.press(phase(P,'Main 2'));eq(S.posts.length,2);
    await P.click(P.card('Ox','.me'));await P.press(phase(P,'Main 2'));eq(P.posts().at(-1).answer,'none');
    eq(S.posts.length,3)},
async strip(){
    const S=server({decision:5,view:shown('words')});const P=await page(S);
    const table=P.$('#table'),ids=()=>table.children.map(e=>e.id||e.className.replace(' turn',''));
    // in the page's order, which Tab follows: the strip, your half, the other. The rows put them where they are seen
    eq(ids(),['ask','phases','side me','foes']);
    eq(P.$('#ask').children.map(e=>e.id),['msg','advice','mid','words','fold','moves']);
    assert(P.$('#mid').parentNode===P.$('#ask')&&P.$('#ask').contains(P.$('#q'))&&P.$('#ask').contains(P.$('#pass')));
    const me=P.$('.me');eq(me.children.slice(0,3).map(e=>e.classList.contains('h')?'hand':e.classList.contains('field')?'field':'bar'),['bar','hand','field']);
    // concede and what Forge decides are at the top
    eq(['#concede','#forge'].map(x=>[P.$(x).parentNode===P.$('header'),P.$(x).hidden]),[[true,false],[true,false]]);
    assert(P.document.body.classList.contains('seated'));
    // the pieces of the strip are there while you wait too
    await P.press('Pass');await P.pass(1000);eq([P.q(),ids()],['Waiting for Ben',['ask','phases','side me','foes']]);
    eq(P.$('#mid').textContent,'Nothing on the stack');
    // a target says what to do, as no button shows it
    await comes(P,V('targets'),6);eq([P.q(),P.names('#ch')],['Choose a target for Deceit. Click it.',['None']]);
    await comes(P,shown('attack'),7);eq([P.q(),P.$('#count').textContent],['Which creatures attack? Click them.','0 attackers']);
    await P.click(P.can().find(e=>e.dataset.i));eq(P.$('#count').textContent,'1 attacker');
    await P.press('Attack with all');eq(P.$('#count').textContent,'3 attackers');
    eq(P.names('#ch'),['Attack with all','Done','No attack']);
    await comes(P,shown('block'),8);eq(P.$('#count').textContent,'0 blockers');
    // without a seat the page is as it was
    Object.assign(S,{people:null,id:'g2'});await P.pass(2000);
    eq(ids(),['foes','phases','mid','ask','side me'])},
async longList(){
    const many=ask('choose',Array.from({length:12},(_,i)=>({id:'#'+i,kind:'text',label:'Name '+i})),{});Object.assign(many.question,{min:0,max:3});
    const S=server({decision:5,view:many,store:keeps({triggers:'own'})});const P=await page(S);
    const ch=P.$('#ch'),fold=P.$('#fold'),win=()=>ch.classList.contains('win');
    eq([win(),fold.hidden,fold.textContent,fold.getAttribute('aria-expanded')],[true,false,'Hide the choices','true']);
    await P.press('Name 3');await P.press('Name 5');
    await P.press(fold);eq([ch.hidden,fold.hidden,fold.textContent,P.names('#moves'),S.posts.length],[true,false,'Show the choices',[],0]);
    await P.pass(2000);eq(ch.hidden,true,'it stays folded');
    await P.press(fold,2);eq(ch.hidden,true,'the second click of a double click');
    await P.press(fold);eq([ch.hidden,chButtons(P).filter(b=>b.getAttribute('aria-pressed')=='true').length],[false,2]);
    await P.press('Done');eq(P.posts().map(x=>x.answer),['#3;#5']);
    // a name to type, an order, and one to pick from more than the strip holds
    for(const[n,name]of [[6,'name'],[7,'order']]){await comes(P,V(name),n);eq([win(),fold.hidden,ch.hidden],[true,false,false],name)}
    const one=ask('choose',[way('yes','text'),way('no','text')],{});await comes(P,one,8);eq([win(),fold.hidden],[false,true],'what fits');
    ch.scrollWidth=900;ch.clientWidth=300;for(const f of P.resizes)f({});eq([win(),fold.hidden],[true,false],'what does not');
    ch.scrollWidth=0;
    // lands that you tap yourself open over the board, and the strip stays as it was
    await comes(P,V('land'),9);eq([win(),P.$('#taps').hidden],[false,true]);
    await P.press('Tap lands yourself');eq([P.$('#taps').hidden,win()],[false,false]);
    // waiting, there is no window
    await comes(P,V('order'),10);await P.pass(500);S.decision=0;await P.pass(1000);eq([win(),fold.hidden],[false,true])},
async stripSays(){
    const view=shown('land');view.said=[{kind:'revealed',zone:'Hand',cards:[{name:'Shock'}],of:1},{kind:'log',text:'Land: Ben played Swamp (3)'}];
    const S=server({decision:5,view});const P=await page(S);const strip=P.$('#ask');
    const inside=x=>assert(strip.contains(P.$(x)),x);
    for(const x of ['#told','#went'])inside(x);
    // a wide window has the list of what happened above the log (spec 088)
    for(const x of ['#since','#since ul'])assert(P.$('aside').contains(P.$(x)),x);
    eq([P.$('#told').textContent,P.$('#told').title],["You were shown Ben's hand: Shock","You were shown Ben's hand: Shock"]);
    eq([P.$('#since').hidden,P.$('#since').open,P.$('#since ul').textContent.includes('Ben played Swamp')],[false,true,true]);
    S.refuse='That question is no longer open.';await P.press('Pass');assert(P.$('#told').textContent.startsWith('That question is no longer open.'));
    S.refuse='';S.down=true;await P.press('Pass');assert(P.$('#told').textContent.startsWith('The server gave no answer.'));
    await P.pass(2000);assert(P.$('#ask').classList.contains('off')&&P.off(P.button('Pass')));
    assert(P.$('#notice').textContent.includes('lost the connection'));assert(P.$('#ask').contains(P.$('#told')));
    // a lost connection is said first, in the strip
    assert(P.$('#told').textContent.startsWith('Lost the connection to the server.'));
    // where no button shows what to do, the question does
    const t=shown('land');t.question={kind:'choose',title:'Choose a target.',min:1,max:1,choices:[t.question.choices.find(c=>c.card)]};
    const Q=await page(server({decision:5,view:t}));eq(Q.$('#q').textContent,'Your move: choose a target. Click it.');
    const u=JSON.parse(JSON.stringify(t));u.question.title='Choose target creature or player';
    const R=await page(server({decision:5,view:u}));eq(R.$('#q').textContent,'Your move: choose target creature or player. Click it.')},
async noStrip(){
    const S=server({people:null,person:false,frames:[picture(),picture({at:1,nlog:1})]});const P=await page(S);
    eq(P.$('#table').children.map(e=>e.id||e.className.replace(' turn','')),['foes','phases','mid','ask','side me']);
    eq([P.$('#ask').hidden,P.$('#concede').hidden,P.$('#forge').hidden,P.document.body.classList.contains('seated')],[true,true,true,false]);
    eq([P.$('#phases').querySelectorAll('.go'),P.$('#mid').textContent],[[],'Nothing on the stack']);
    // a phase still goes to the next picture that has it
    await P.press(P.$('#prev'));eq(P.$('#pos').value,0);
    eq(P.$('#phases').querySelectorAll('button').filter(b=>b.title).length,0);
    // and a game of a person that is left for a replay gives the page back
    const T=server({decision:5,view:shown('land')});const Q=await page(T);eq(Q.$('#mid').parentNode.id,'ask');
    Object.assign(T,{id:'old',live:false,people:null});Q.$('#pick').onchange({target:{value:'old'}});await Q.pass(1000);
    eq(Q.$('#table').children.map(e=>e.id||e.className.replace(' turn','')),['foes','phases','mid','ask','side me']);
    eq([Q.$('#concede').hidden,Q.$('#forge').hidden,Q.$('#phases').querySelectorAll('.go')],[true,true,[]])},
});
// what the page says happened (spec 088)
Object.assign(SCENARIOS,{
async fizzledInGold(){
    const view=ask('priority',[way('pass')],{said:[{kind:'log',text:'Resolve Stack: Bitter Triumph ability fizzles.'}]});
    const P=await page(server({decision:5,view}));
    eq(P.$('#went').textContent,'Since your last action: Bitter Triumph did nothing: its target was gone or could not be chosen any more.');
    const S=server({decision:5,view:asked(1,true,[],{phase:'MAIN2'}),frames:[picture()]}),Q=await page(S);await Q.press('Pass');
    const frames=['Ada','Ben','Ada'].map((active,i)=>picture({turn:i+1,active,at:i}));
    await comes(Q,asked(3,true,turns('Turn: Turn 2 (Ben)','Add To Stack: Ben cast Shock','Resolve Stack: Shock ability fizzles.','Turn: Turn 3 (Ada)')),6,{frames,pictures:3});await Q.pass(8000);
    eq(Q.$('#went').textContent,'Since your last action: Ben cast Shock.\nShock did nothing: its target was gone or could not be chosen any more.')},
async keywordsOnCards(){
    const cards={Bear:{type:'Creature - Bear',text:'Vigilance'},Wings:{type:'Enchantment - Aura',text:'Enchant creature\\nEnchanted creature has flying.'}};
    const S=watched(boardOf([{i:1,n:'Bear',pt:'2/2'},{i:2,n:'Wings',on:1}]),{cards});const P=await page(S);
    const bear=()=>onBoard(P,'Bear')[0],small=()=>bear().querySelectorAll('.kw').map(e=>e.textContent);
    eq(small(),['flying, vigilance']);
    // below the name
    eq(bear().children.slice(0,2).map(e=>e.className),['n','kw']);
    // the mouse has them all, also the one that the card's own text does not say
    await pointAt(P,bear());assert(P.$('#tip').textContent.includes('flying'),P.$('#tip').textContent);
    await push(P,boardOf([{i:1,n:'Bear',pt:'2/2'}]));eq(small(),['vigilance']);
    // a face-down card has none
    const down=boardOf([{i:1,n:'',pt:'2/2'}]);await push(P,down);eq(P.$('#table').querySelectorAll('.kw'),[])},
async blocksBeforeDone(){
    const wall=(id,n)=>({id,name:n,mine:true,creature:true,power:0,toughness:4,zone:'Battlefield'});
    const hit=(id,card,other)=>({id,kind:'block',label:id,other,card:wall(card,'Wall')});
    const view=ask('block',[hit('#0',1,8),hit('#1',1,9)],{combat:[{attacker:8},{attacker:9}],cards:CARDS});
    view.you.battlefield=[wall(1,'Wall')];
    view.them.battlefield=[8,9].map(id=>({id,name:'Goblin',creature:true,power:1,toughness:1,zone:'Battlefield'}));
    view.you.life=view.them.life=20;Object.assign(view.question,{min:0,max:2});
    const S=server({decision:5,view});const P=await page(S);
    // who blocks whom hangs below the card (spec 088), so the whole card is read
    const foot=(side,i)=>onBoard(P,side=='me'?'Wall':'Goblin')[i||0].textContent;
    const names=()=>onBoard(P,'Goblin').map(e=>e.querySelector('.n').textContent);
    // the two of one name are numbered from the left
    eq(names(),['Goblin (1)','Goblin (2)']);
    const wallCard=()=>onBoard(P,'Wall')[0],goblin=i=>onBoard(P,'Goblin')[i];
    await P.click(wallCard());eq(P.label(goblin(1)),'Wall 0/4 blocks Goblin 1/1 (2)');
    await P.click(goblin(1));
    assert(foot('me').includes('blocks Goblin (2)'),foot('me'));assert(foot('them',1).includes('blocked by Wall'),foot('them',1));
    assert(!foot('them').includes('blocked'),foot('them'));
    // taken back
    await P.click(wallCard());await P.click(goblin(1));
    assert(!foot('me').includes('blocks'),foot('me'));assert(!foot('them',1).includes('blocked'),foot('them',1))},
async blocksAfterDone(){
    // the pictures after Done, as you and the other player have them
    const f=boardOf([{i:1,n:'Wall',pt:'0/4',b:[9]}],[{i:8,n:'Goblin',pt:'1/1',a:'Ada'},{i:9,n:'Goblin',pt:'1/1',a:'Ada'}]);
    f.log=['Combat: Ada assigned Wall (1) to block Goblin (9).'];f.nlog=1;f.players[1].name='Ben';
    const S=watched(f);const P=await page(S);
    const foot=(name,i)=>onBoard(P,name)[i||0].textContent;
    assert(foot('Wall').includes('blocks Goblin (2)'),foot('Wall'));assert(foot('Goblin',1).includes('blocked by Wall'),foot('Goblin',1));
    assert(foot('Goblin').includes('attacking'),foot('Goblin'));
    assert(P.$('#acts').textContent.includes('Ada blocked Goblin (2) with Wall'),P.$('#acts').textContent);
    // the number is in the text at the mouse too
    await pointAt(P,onBoard(P,'Wall')[0]);assert(P.$('#tip').textContent.includes('blocks Goblin (2)'),P.$('#tip').textContent)},
async blocksAfterCombat(){
    // the next question comes in the second main phase: combat is over, and both lists still number the attacker
    const fight=boardOf([{i:1,n:'Wall',pt:'0/4',b:[9]}],[{i:8,n:'Goblin',pt:'1/1',a:'Ada'},{i:9,n:'Goblin',pt:'1/1',a:'Ada'}]);
    const log='Combat: Ada assigned Wall (1) to block Goblin (9).';fight.log=[log];fight.nlog=1;
    const after=boardOf([{i:1,n:'Wall',pt:'0/4'}],[{i:8,n:'Goblin',pt:'1/1'},{i:9,n:'Goblin',pt:'1/1'}],{phase:'MAIN2',at:1,nlog:1});
    const view=ask('priority',[way('pass')],{phase:'MAIN2',turn:1,combat:[],said:[{kind:'log',text:log}],cards:CARDS});view.you.life=view.them.life=20;
    const P=await page(server({decision:5,view,frames:[fight,after],cards:CARDS}));
    for(const where of['#acts','#since'])assert(P.$(where).textContent.includes('Ada blocked Goblin (2) with Wall'),where+': '+P.$(where).textContent)},
async blocksAfterADeath(){
    // three attack and are blocked, one dies, and both lists number them as they attacked
    const gob=i=>({i,n:'Goblin',pt:'1/1',a:'Ada'}),quiet=i=>({i,n:'Goblin',pt:'1/1'});
    // Forge writes who attacks before who blocks
    const log='Combat: Ben assigned Goblin (8), Goblin (9) and Goblin (10) to attack Ada.\nAda assigned Wall (1) to block Goblin (8).\nAda assigned Ox (2) to block Goblin (9).\nAda assigned Elk (3) to block Goblin (10).';
    const me=b=>['Wall','Ox','Elk'].map((n,k)=>({i:k+1,n,pt:'0/4',b:b?[8+k]:undefined}));
    const fight=boardOf(me(1),[gob(8),gob(9),gob(10)]);fight.log=[log];fight.nlog=1;
    const damage=boardOf(me(0),[gob(9),gob(10)],{phase:'COMBAT_DAMAGE',at:1,nlog:1});
    const after=boardOf(me(0),[quiet(9),quiet(10)],{phase:'MAIN2',at:2,nlog:1});
    const view=ask('priority',[way('pass')],{phase:'MAIN2',turn:1,combat:[],said:[{kind:'log',text:log}],cards:CARDS});view.you.life=view.them.life=20;
    const P=await page(server({decision:5,view,frames:[fight,damage,after],cards:CARDS}));
    for(const where of['#acts','#since'])for(const[k,n]of['Wall','Ox','Elk'].entries()){const want=`Ada blocked Goblin (${k+1}) with ${n}`;assert(P.$(where).textContent.includes(want),where+': '+P.$(where).textContent)}},
async blocksSaidOnce(){
    // the tag says who blocks whom, so the text at the mouse does not say it again
    const card=(id,name,more)=>Object.assign({id,name,creature:true,power:1,toughness:1,zone:'Battlefield',keywords:['Flying']},more);
    const view=ask('priority',[way('pass')],{combat:[{attacker:8,attacked:0,blockers:[1,2]}],cards:CARDS});
    view.you.battlefield=[card(1,'Wall'),card(2,'Ox')];view.them.battlefield=[card(8,'Bear')];view.you.life=view.them.life=20;
    const P=await page(server({decision:5,view}));
    for(const[name,want]of[['Wall','blocks Bear'],['Bear','blocked by Wall and Ox']]){
        await pointAt(P,onBoard(P,name)[0]);const text=P.$('#tip').textContent;
        eq(text.match(/blocks |blocked by /gi).length,1,text);assert(text.includes(want)&&text.includes('Flying'),text)}},
async smallWords(){
    const cards={Bear:{cost:'{G}',type:'Creature - Bear',text:'Vigilance'},'Origin of Spider-Man':{type:'Enchantment - Saga',text:'I \u2014 A.'},
        Elk:{type:'Creature - Elk',text:'[Zone Changer: this is a note] Trample'}};
    // the type that it has now, and LORE with its number
    const saga={i:2,n:'Origin of Spider-Man',c:'LORE'};
    const f=boardOf([{i:1,n:'Bear',pt:'2/2',now:{as:'',type:'Creature - Spider Bear',text:'Vigilance'}},saga]);
    const P=await page(watched(f,{cards}));
    await pointAt(P,onBoard(P,'Bear')[0]);eq(P.$('#tip').querySelector('i').textContent,'Creature - Spider Bear');
    assert(P.$('#table').querySelectorAll('.c').find(e=>e.dataset.n=='Origin of Spider-Man').textContent.includes('LORE 1'));
    // no badge while the opening hands are chosen
    const T=await page(watched(picture({turn:0,phase:''}),{cards}));eq(T.$('#table').querySelectorAll('.bar.on'),[]);
    const U=await page(watched(picture(),{cards}));eq(U.$('#table').querySelectorAll('.bar.on').length,1);
    // a view tells the type of a card and the size of a creature in the hand
    const view=ask('priority',[way('pass')],{cards,turn:2,active:'Ada'});view.you.life=view.them.life=20;
    view.you.battlefield=[own(1,'Bear',{type:'Creature - Bear Spider',keywords:['Reach']})];view.hand=[{id:3,name:'Elk',creature:true,power:5,toughness:6}];
    const Q=await page(server({decision:5,view,cards}));
    const elk=Q.$('.me').querySelectorAll('.h .c')[0];eq(elk.querySelector('.pt').textContent,'5/6');
    await pointAt(Q,elk);const tip=Q.$('#tip').textContent;assert(tip.includes('5/6'),tip);assert(!tip.includes('Zone Changer'),tip);
    await pointAt(Q,onBoard(Q,'Bear')[0]);eq(Q.$('#tip').querySelector('i').textContent,'Creature - Bear Spider');
    eq(onBoard(Q,'Bear')[0].querySelector('.kw').textContent,'reach')},
async smallChoices(){
    const cards={'Watery Grave':{type:'Land',text:"As Watery Grave enters, you may pay 2 life. If you don't, it enters tapped."},
        Ox:{type:'Creature',text:'Text of Ox'},Elk:{type:'Land',text:'Elk.'}};
    const yesno=[{id:'#0',kind:'text',label:'yes'},{id:'#1',kind:'text',label:'no'}];
    const asked=(title,choices,more)=>{const v=ask('confirm',choices,Object.assign({cards},more));v.question.title=title;return v};
    const S=server({decision:5,view:asked('Pay Pay 2 life for Watery Grave: ?',yesno)});const P=await page(S);
    eq(P.names('#ch'),['Pay 2 life','It enters tapped']);
    await comes(P,asked('Pay 2 life for Elk: ?',yesno),6);eq(P.names('#ch'),['yes','no']);
    await comes(P,asked('Apply? copy a creature with Spider-Man',yesno),7);
    eq(P.q(),'Copy a creature with Superior Spider-Man?');
    // Forge's notes in brackets are not shown
    await comes(P,asked('Choose one. [Added once: a note]',[{id:'#0',kind:'text',label:'Draw [Zone Changer: a note]'}]),8);
    assert(!P.$('#ask').textContent.includes('['),P.$('#ask').textContent);
    // the text of a card that is chosen comes at its button too
    await comes(P,asked('Choose a card to discard.',[{id:'#0',kind:'card',card:{id:4,name:'Ox',zone:'Hand',mine:false}}]),9);
    const b=P.buttons('#ch').find(x=>x.dataset.n=='Ox');assert(b,P.names('#ch'));
    await pointAt(P,b);assert(P.$('#tip').textContent.includes('Text of Ox'),P.$('#tip').textContent);
    // in their end step Pass until my turn does what Pass does
    const next=(yourTurn,phase)=>{const v=ask('priority',[way('pass'),way('next'),way('turn')],{yourTurn,phase,turn:5});v.question.title='';return v};
    await comes(P,next(false,'END_OF_TURN'),10);assert(!P.names('#moves').includes('Pass until my turn'),P.names('#moves'));
    await comes(P,next(false,'MAIN1'),11);assert(P.names('#moves').includes('Pass until my turn'),P.names('#moves'));
    // in your own end step the button stays
    await comes(P,next(true,'END_OF_TURN'),12);assert(P.names('#moves').includes('Pass this phase'),P.names('#moves'))},
async deadLink(){
    const S=server({decision:5,view:shown('land')});const P=await page(S);
    const dead=()=>['#invite','#mylink'].map(x=>P.$(x).classList.contains('dead'));eq(dead(),[false,false]);
    // the app stops answering: the page says to send no link
    S.down=true;await P.pass(5000);eq(dead(),[true,true]);
    S.down=false;await P.pass(5000);eq(dead(),[false,false])},
async aTriggerOnItsWay(){
    const ways=[{id:'#0',kind:'player',label:'Ben'}];
    const asked=title=>{const v=ask('target',ways);v.question.title=title;return v};
    const S=server({decision:5,view:asked('TARGET for Origin of Spider-Man: II \u2014 Origin of Spider-Man deals 1 damage to any target.')});const P=await page(S);
    eq(P.$('#mid').textContent,'A trigger is on its way.');
    await comes(P,asked('TARGET for Soul Warden: When Soul Warden enters, it deals 1 damage.'),6);eq(P.$('#mid').textContent,'A trigger is on its way.');
    await comes(P,asked('TARGET for Shock: Shock deals 2 damage to any target.'),7);eq(P.$('#mid').textContent,'Nothing on the stack')},
async lookingBack(){
    const end={live:false,result:'Ada wins on turn 1',record:'Ada 1, Ben 0',ended:0};
    const S=server(Object.assign({decision:0,frames:[picture(),picture({at:1,nlog:1,log:['Land: Ada played Swamp (3)']})]},end));
    const P=await page(S);await P.pass(3000);
    const won=()=>P.root.all().some(e=>e.id=='end');eq(won(),true);
    await P.press(P.$('#prev'));eq(won(),false,'not at an earlier picture');
    await P.press(P.$('#next'));await P.pass(100);eq(won(),true)},
async menuRemembers(){
    const store=keeps(),decks=[{id:'control_lantern',name:'Lantern'},{id:'red',name:'Mono-Red'},{id:'auras',name:'Auras'}];
    const menu=more=>server(Object.assign({id:'',people:null,frames:[],running:false,models:['gemma','qwen'],formats:FORMAT_DECKS,menuDecks:decks,store},more));
    const picked=P=>['#format','#deck_a','#deck_b','#ada','#ben'].map(q=>P.$(q).value);
    const pick=async(P,q,v)=>{const e=P.$(q);e.value=v;if(e.onchange)await e.onchange();await settle()};
    const first=['','control_lantern','red','me','ai'];
    const S=menu();const P=await page(S);eq(picked(P),first);eq(Object.keys(store.all),[]);
    await pick(P,'#deck_a','auras');await pick(P,'#deck_b','auras');await pick(P,'#ada','me');await pick(P,'#ben','local:qwen');
    // nothing is kept before Start
    eq(Object.keys(store.all),[]);
    await P.press(P.$('#go'));
    eq(JSON.parse(store.all.menu),{format:'',deck_a:'auras',deck_b:'auras',ada:'me',ben:'local:qwen'});
    // a reload has them
    eq(picked(await page(menu())),['','auras','auras','me','local:qwen']);
    // also the format, with its decks
    const F=menu();const Q=await page(F);await pick(Q,'#format','brawl');await pick(Q,'#deck_b','mine/brawl/Mice');await Q.press(Q.$('#go'));
    eq(picked(await page(menu())),['brawl','torbran','mine/brawl/Mice','me','ai']);
    // a deck or a seat that is gone falls back to today's choice, and so does a broken memory or none
    store.all.menu=JSON.stringify({format:'',deck_a:'gone',deck_b:'auras',ada:'local:gone',ben:'ai'});
    eq(picked(await page(menu())),['','control_lantern','auras','me','ai']);
    for(const broken of ['{','null','7','"x"']){store.all.menu=broken;eq(picked(await page(menu())),first,broken)}
    eq(picked(await page(menu({store:undefined}))),first);
    const shut={getItem(){throw Error('refused')},setItem(){throw Error('refused')}};
    const N=menu({store:shut});const R=await page(N);eq(picked(R),first);await R.press(R.$('#go'));eq(N.posts.at(-1)[0],'/start');
    // a friend's page keeps nothing
    const own=keeps();await page(friend('Ben',{ready:true,store:own}));eq(Object.keys(own.all),[])},
async newLinesAreText(){
    const bad='<img src=x onerror=alert>';
    const cards={[bad]:{type:'Creature - '+bad,text:'Flying'}};
    const f=boardOf([{i:1,n:bad,pt:'2/2',b:[8]}],[{i:8,n:bad,pt:'1/1',a:'Ada'},{i:9,n:bad,pt:'1/1',a:'Ada'}]);
    f.stack=[{n:bad,by:'Ben',d:bad+' (X=2)'}];
    f.log=['Add To Stack: Ben triggered '+bad,'Resolve Stack: '+bad+' ability fizzles.',
        'Add To Stack: Ben cast '+bad+' targeting ['+bad+' (8)]','Combat: Ada assigned '+bad+' (1) to block '+bad+' (8).'];f.nlog=4;
    const P=await page(watched(f,{cards}));
    // the page's own pictures are the two avatars
    for(const where of ['#table','#acts','#log'])eq(P.$(where).querySelectorAll('img').filter(e=>e.className!='av').length,0,where);
    assert(P.$('#mid').textContent.includes(bad+' at '+bad+', X = 2'),P.$('#mid').textContent);
    assert(P.$('#table').textContent.includes('blocked by '+bad));
    assert(P.$('#acts').textContent.includes(bad+' did nothing'),P.$('#acts').textContent)},
});
// the formats with a commander (spec 062)
Object.assign(SCENARIOS,{
async menuFormats(){
    const menu=[{id:'control_lantern',name:'Lantern'},{id:'red',name:'Mono-Red'},{id:'auras',name:'Auras'}];
    const S=server({id:'',people:null,frames:[],running:false,models:['gemma','qwen'],formats:FORMAT_DECKS,menuDecks:menu});
    const P=await page(S);
    const seen=e=>{for(;e;e=e.parent)if(e.hidden)return false;return true};
    const ids=q=>P.$(q).children.map(o=>o.value);
    const picked=()=>['#format','#deck_a','#deck_b','#ada','#ben'].map(q=>P.$(q).value);
    const pick=async(q,v)=>{const e=P.$(q);e.value=v;if(e.onchange)await e.onchange();await settle()};
    eq(P.$('#format').children.map(o=>[o.value,o.textContent]),[['','Constructed'],['brawl','Brawl'],['commander','Commander']]);
    eq([seen(P.$('#format')),picked()],[true,['','control_lantern','red','me','ai']]);
    await pick('#ben','local:qwen');await pick('#deck_a','auras');
    // only the decks of the format, the first for both, and no model
    await pick('#format','brawl');
    for(const seat of ['#deck_a','#deck_b'])eq(ids(seat),['torbran','red','mine/brawl/Mice']);
    for(const seat of ['#ada','#ben'])eq(P.$(seat).children.map(o=>[o.value,o.textContent]),[['me','Me'],['ai',"Forge's AI"]]);
    eq(picked(),['brawl','torbran','torbran','me','ai']);
    // the words about models are for Constructed
    eq(P.$('#nomodel').hidden,true);
    await pick('#ada','me');eq([String(P.$('#games').value),P.$('#games').disabled],['1',true]);
    await pick('#deck_b','mine/brawl/Mice');
    // a refresh keeps what is picked, and so do the regular requests
    await P.press(P.$('#again'));await P.pass(3000);
    eq(picked(),['brawl','torbran','mine/brawl/Mice','me','ai']);
    S.refuse='no';await P.press(P.$('#go'));
    const sent=Object.assign({},S.posts.at(-1)[1]);delete sent.votes;delete sent.help;
    eq([S.posts.at(-1)[0],sent],['/start',{format:'brawl',deck_a:'torbran',deck_b:'mine/brawl/Mice',ada:'me',ben:'ai',games:1}]);
    await pick('#format','commander');
    eq([ids('#deck_a'),picked()],[['danitha','mine/commander/Big'],['commander','danitha','danitha','me','ai']]);
    await P.press(P.$('#go'));eq(S.posts.at(-1)[1].format,'commander');
    // back: the decks of Constructed and the models
    await pick('#format','');
    eq([ids('#deck_a'),picked()],[['control_lantern','red','auras'],['','control_lantern','red','me','ai']]);
    eq(ids('#ben'),['me','local:gemma','local:qwen','ai']);
    await P.press(P.$('#go'));eq('format' in S.posts.at(-1)[1],false);
    // an answer that was asked for before the format changed fills the decks of the new one
    let go;S.slow=new Promise(r=>go=r);await P.press(P.$('#again'));await pick('#format','brawl');S.slow=null;go();
    await settle();await settle();eq([ids('#deck_a').length,picked()[1]],[3,'torbran']);
    // no model: its words come back with Constructed, and a friend stays for a format (spec 097)
    const F=server({id:'',people:null,frames:[],running:false,formats:FORMAT_DECKS,friends:true});const Q=await page(F);
    eq(Q.$('#nomodel').hidden,false);
    Q.$('#ada').value='friend';Q.$('#ada').onchange();Q.$('#format').value='brawl';await Q.$('#format').onchange();await settle();
    eq([Q.$('#ada').children.map(o=>o.value),Q.$('#ada').value,Q.$('#games').disabled,Q.$('#nomodel').hidden],[['me','friend','ai'],'friend',true,true]);
    Q.$('#format').value='';await Q.$('#format').onchange();await settle();eq(Q.$('#nomodel').hidden,false);
    // what was wrong with the last format is not said of the next
    Q.$('#bad').textContent='Pick a deck for both players.';Q.$('#format').value='brawl';await Q.$('#format').onchange();
    eq(Q.$('#bad').textContent,'');
    // a deck of a format that is called as the usual pick of Constructed is not picked for that
    const lantern=server({id:'',people:null,frames:[],running:false,formats:[{id:'brawl',name:'Brawl',
        decks:[{id:'torbran',name:'torbran'},{id:'control_lantern',name:'Lantern'}]}]});
    const L=await page(lantern);L.$('#format').value='brawl';await L.$('#format').onchange();await settle();
    eq([L.$('#deck_a').value,L.$('#deck_b').value],['torbran','torbran']);
    // a server that has no formats any more: nothing of the one that was picked is sent
    delete lantern.formats;await L.press(L.$('#again'));await L.press(L.$('#go'));
    eq([seen(L.$('#format')),'format' in lantern.posts.at(-1)[1]],[false,false]);
    // a server without formats, as app.py
    const A=server({id:'',people:null,frames:[],running:false});const R=await page(A);
    eq(seen(R.$('#format')),false);await R.press(R.$('#go'));eq('format' in A.posts.at(-1)[1],false)},
async friendInAFormat(){
    const link='https://my-computer.tail1234.ts.net/#seat='+KEY;
    const S=server({id:'',people:null,frames:[],running:false,models:['gemma'],formats:FORMAT_DECKS,friends:true});const P=await page(S);
    const pick=async(q,v)=>{const e=P.$(q);e.value=v;await e.onchange();await settle()};
    const pilots=()=>['#ada','#ben'].map(q=>P.$(q).value);
    const offered=q=>P.$(q).children.map(o=>[o.value,o.textContent]);
    for(const[a,b]of[['me','friend'],['friend','me']]){
        await pick('#format','');await pick('#ada',a);await pick('#ben',b);
        for(const format of['brawl','commander','brawl','']){
            await pick('#format',format);eq(pilots(),[a,b],format);eq([String(P.$('#games').value),P.$('#games').disabled],['1',true],format);
            const models=format?[]:[['local:gemma','gemma']];
            for(const q of['#ada','#ben'])eq(offered(q),[['me','Me'],['friend','A friend'],...models,['ai',"Forge's AI"]],format)}}
    await pick('#format','brawl');S.link=link;S.running=true;await P.press(P.$('#go'));
    const starts=()=>S.posts.filter(p=>p[0]=='/start').map(p=>p[1]);
    eq([starts()[0].format,starts()[0].ada,starts()[0].ben],['brawl','friend','me']);
    // Play again sends the same format, decks and seats
    Object.assign(S,{id:'g1',live:true,people:['Ben'],pilots:['a friend','you'],frames:[picture()]});await P.pass(3000);
    Object.assign(S,{live:false,running:false,result:'Ada wins on turn 1'});await P.pass(3000);
    eq(P.$('#rematch').hidden,false);await P.press(P.$('#rematch'));eq(starts()[1],starts()[0]);
    // without friends there is none to pick
    const A=server({id:'',people:null,frames:[],running:false,formats:FORMAT_DECKS});const R=await page(A);
    R.$('#format').value='brawl';await R.$('#format').onchange();await settle();
    eq(R.$('#ada').children.map(o=>o.value),['me','ai'])},
async commanderCard(){
    const name='Danitha Capashen, Paragon',card={id:9,name,zone:'Command',mine:true,creature:true,power:2,toughness:2};
    const cast={id:'#0',kind:'cast',label:'cast',cost:'{2}{W}',card};
    const view=choices=>ask('priority',choices,{you:{name:'Ada',command:[card],commanders:[{name,cast:1,cost:'{4}{W}'}]},
        them:{name:'Ben',command:[{id:80,name:'Torbran'}],commanders:[{name:'Torbran',cast:0,cost:'{1}{R}{R}{R}'}]},
        hand:[{id:3,name:'Shock'}]});
    const S=server({decision:5,view:view([cast,way('pass')])});const P=await page(S);
    const row=side=>P.$(side).querySelectorAll('.h > .c');
    eq(row('.me').map(c=>c.dataset.n),['Shock',name]);
    const there=row('.me')[1];
    eq([there.className.split(' ').includes('from'),there.querySelector('.zone').textContent],[true,'command zone']);
    eq(row('.them').map(c=>c.dataset.n),[],'their commander has no choice: its card is not there');
    assert(P.$('.me').querySelector('.bar').textContent.includes(`Commander: ${name}, {4}{W} to cast`),P.$('.me').textContent);
    assert(P.$('.them').querySelector('.bar').textContent.includes('Commander: Torbran, {1}{R}{R}{R} to cast'));
    assert(there.classList.contains('can'));
    await P.click(there);
    eq(P.list(),[`Cast ${name}, {2}{W} plus {2}`]);
    await P.pass(500);await P.option(`Cast ${name}, {2}{W} plus {2}`);
    eq(P.posts()[0].answer,'#0');
    // without a choice for it there is no card, and the bar still names it
    await comes(P,view([way('pass')]),6);
    eq(row('.me').map(c=>c.dataset.n),['Shock']);
    assert(P.$('.me').querySelector('.bar').textContent.includes(`Commander: ${name}, {4}{W} to cast`))},
});
// the deck builder (spec 061)
const FORMATS=Object.entries({standard:'Standard',pioneer:'Pioneer',modern:'Modern',historic:'Historic',any:'Any cards',
    brawl:'Brawl',commander:'Commander'}).map(([id,name])=>({id,name}));
const answered=more=>Object.assign({error:'',usable:true,name:'',text:'Deck\n60 Mountain\n',deck:60,sideboard:15,
    commander:0,problems:[]},more);
const GONE='Magic Table is not running any more. Start it again.';
// what /options has for the formats with a commander
const FORMAT_DECKS=[{id:'brawl',name:'Brawl',decks:[{id:'torbran',name:'torbran'},{id:'red',name:'Mono-Red'},{id:'mine/brawl/Mice',name:'Mice (Brawl)'}]},
    {id:'commander',name:'Commander',decks:[{id:'danitha',name:'danitha'},{id:'mine/commander/Big',name:'Big (Commander)'}]}];
function decks(more){const entry=(id,name,format)=>({id,name,format,mine:id.startsWith('mine/')});
    return server(Object.assign({id:'',people:null,frames:[],running:false,builder:true,reply:answered(),
        list:[entry('mine/standard/Burn','Burn','standard'),entry('mine/brawl/Mice','Mice','brawl'),
            entry('red','Mono-Red','any'),entry('brawl/torbran','torbran','brawl')],
        texts:{'mine/standard/Burn':'Deck\n4 Shock\n','mine/brawl/Mice':'Commander\n1 Mice\n',red:'Deck\r\n20 Mountain\r\n',
            'brawl/torbran':'Commander\n1 Torbran\n'},
        menuDecks:[{id:'red',name:'Mono-Red'},{id:'mine/standard/Burn',name:'Burn (Standard)'}]},more))}
// the builder, opened from the New game window of this page
async function building(S,P){P=P||await page(S);if(!P.$('#menu').open)await P.press(P.$('#new'));await P.press(P.$('#decks'));
    await settle();
    P.text=()=>P.$('#b_text').value;P.said=()=>P.$('#b_said').textContent;
    P.problems=()=>P.$('#b_problems').children.map(li=>li.textContent);
    P.write=async(id,value)=>{const e=P.$(id);e.value=value;if(e.oninput)e.oninput();await settle()};
    P.choose=async(id,value)=>{const e=P.$(id);e.value=value;await e.onchange();await settle()};
    P.hit=async(id,detail)=>{await P.press(P.$(id),detail);await settle()};
    P.off=()=>['#b_check','#b_save','#b_play','#b_copy','#b_close'].map(id=>P.$(id).disabled);
    P.sent=()=>S.posts.filter(p=>p[0]=='/check'||p[0]=='/save');
    P.saves=()=>S.posts.filter(p=>p[0]=='/save').map(p=>p[1]);
    P.lists=()=>S.all.filter(x=>x[0]=='/decks').length;
    // the answer to what is sent next waits until it is let go
    P.hold=()=>{let go;S.holdCheck=new Promise(r=>go=r);return async()=>{S.holdCheck=null;go();await settle();await settle()}};
    P.yes=async()=>{await P.pass(500);await P.press(P.$('#yes'));await settle()};
    P.shown=()=>[P.$('#builder').open,P.$('#menu').open,P.$('#sure').open];
    return P}
const FREE=[false,false,false,false,false],WAITING=[true,true,true,false,false];
const BUILDER={
async builderOpens(){
    const no=await page(server({id:'',people:null,frames:[],running:false}));
    eq([no.$('#menu').open,no.$('#decks').hidden],[true,true],'no builder, no button');
    const S=decks();const P=await page(S);
    eq([P.$('#decks').hidden,P.$('#decks').textContent,P.$('#builder').open],[false,'Your decks',false]);
    eq(S.all.filter(x=>x[0].startsWith('/deck')),[],'not before it is asked for');
    await building(S,P);
    eq(P.shown(),[true,false,false]);
    eq(P.$('#b_open').children.map(o=>[o.value,o.textContent]),[['','New deck'],['mine/standard/Burn','Burn (Standard)'],
        ['mine/brawl/Mice','Mice (Brawl)'],['red','Mono-Red'],['brawl/torbran','torbran (Brawl)']]);
    eq(P.$('#b_format').children.map(o=>[o.value,o.textContent]),FORMATS.map(f=>[f.id,f.name]));
    eq([P.$('#b_open').value,P.$('#b_name').value,P.$('#b_format').value,P.text(),P.said(),P.problems()],
        ['','','standard','','',[]]);
    eq([P.off(),P.document.activeElement===P.$('#b_text')],[FREE,true]);
    // the second click of a double click on the button that opened it closes nothing
    await P.hit('#b_close',2);eq(P.shown(),[true,false,false]);
    await P.write('#b_name','x');await P.hit('#b_close');eq(P.shown(),[false,true,false]);
    eq(P.document.activeElement===P.$('#decks'),true,'back at the button');
    // it starts anew each time
    await P.hit('#decks');eq([P.$('#b_name').value,P.text(),P.$('#b_format').value],['','','standard']);
    // an own deck for Any cards says so, unlike one of the repository
    const own=decks();own.list=[{id:'mine/any/Odd',name:'Odd',format:'any',mine:true}];const A=await building(own);
    eq(A.$('#b_open').children.map(o=>o.textContent),['New deck','Odd (Any cards)']);
    // the lists cannot be read
    const T=decks({noDecks:true});const R=await building(T);
    eq([R.shown(),R.said(),R.off()],[[true,false,false],GONE,[true,true,true,false,false]]);
    await R.write('#b_text','4 Shock');eq(R.off(),[true,true,true,false,false]);
    T.noDecks=false;await R.hit('#b_close');await R.yes();await R.hit('#decks');eq([R.said(),R.off()],['',FREE]);
    // lists of an earlier opening do not count
    T.noDecks=true;await R.hit('#b_close');await R.hit('#decks');
    eq([R.said(),R.off(),R.$('#b_open').children],[GONE,[true,true,true,false,false],[]])},
async builderKeys(){
    // the keys of the page are not the builder's: a space types, and the arrows move in the text
    const S=decks({id:'g1',live:false,frames:[picture(),picture({at:1,nlog:1}),picture({at:2,nlog:2})]});
    const P=await building(S);const pos=P.$('#pos').value,text=P.$('#b_text');
    let plays=0;P.$('#play').click=()=>plays++;P.$('#prev').click=P.$('#next').click=()=>plays++;
    for(const target of [text,P.$('#b_name'),P.$('#b_check'),P.$('#builder'),P.document.body])
        for(const k of [' ','ArrowLeft','ArrowRight'])eq(await P.key(k,false,target),false,k+' on '+(target.id||'body'));
    eq([plays,P.$('#pos').value],[0,pos]);
    // a key that is held down presses once, and still writes new lines
    eq(await P.key('Enter',true,P.$('#b_check')),true);eq(await P.key('Enter',true,text),false);
    eq(await P.key(' ',true,text),false);
    await P.hit('#b_close');eq(await P.key(' '),true,'and then the space bar is the page\'s again');eq(plays,1)},
async builderSteps(){
    // moves of the opponent that wait are not ended by a space in the builder
    const S=server({decision:5,view:V('land'),builder:true,list:[],texts:{},reply:answered()});const P=await page(S);
    await P.press('Pass');await P.press(P.$('#new'));await P.press(P.$('#decks'));
    S.frames.push(picture({at:1,nlog:1,log:['Land: Ben played Swamp (3)']}));await P.until('Ben played Swamp');
    eq(await P.key(' ',false,P.$('#b_text')),false);eq(await P.key(' '),false);eq(P.q(),'Ben played Swamp')},
async builderChecks(){
    const S=decks({reply:answered({name:'Burn'})});const P=await building(S);
    await P.write('#b_text','60 Mountain');await P.choose('#b_format','modern');
    let go=P.hold();await P.hit('#b_check');
    eq(P.sent(),[['/check',{format:'modern',text:'60 Mountain'}]]);
    eq([P.said(),P.off()],['Checking...',WAITING]);
    await P.hit('#b_check');await P.hit('#b_save');await P.hit('#b_play');eq(P.sent().length,1,'one at a time');
    // the button that was pressed lost the focus when it was switched off
    await go();
    eq([P.text(),P.$('#b_name').value,P.said(),P.problems(),P.off()],
        ['Deck\n60 Mountain\n','Burn','This deck fits Modern. Deck 60, sideboard 15.',[],FREE]);
    P.$('#b_check').focus();go=P.hold();await P.hit('#b_check');P.document.activeElement=P.document.body;await go();
    eq(P.document.activeElement===P.$('#b_check'),true,'the focus is back');
    // and stays where the person has put it since
    go=P.hold();await P.hit('#b_check');P.$('#b_text').focus();await go();eq(P.document.activeElement===P.$('#b_text'),true);
    // a name that is there stays
    await P.write('#b_name','Mine');await P.hit('#b_check');eq(P.$('#b_name').value,'Mine');
    // not usable: the text stays as it is
    S.reply=answered({usable:false,text:'',name:'No',problems:[{line:2,text:'there is no card "Shok"'},{line:0,text:'Too small'}]});
    await P.write('#b_name','');await P.write('#b_text','Deck\n4 Shok');await P.hit('#b_check');
    eq([P.text(),P.said(),P.problems()],['Deck\n4 Shok','Some lines could not be read.',
        ['Line 2: there is no card "Shok"','Too small']]);
    eq(P.$('#b_problems').children.map(li=>li.children.map(c=>[c.tagName,c.type])),[[['BUTTON','button']],[]]);
    // after any change the last result goes away
    for(const change of [()=>P.write('#b_text','4 Shock'),()=>P.choose('#b_format','standard'),()=>P.write('#b_name','Other')]){
        await P.hit('#b_check');eq(P.problems().length,2);await change();eq([P.said(),P.problems()],['',[]])}
    S.reply={error:'Paste a deck first.'};await P.write('#b_text',' ');await P.hit('#b_check');
    eq([P.said(),P.text(),P.problems()],['Paste a deck first.',' ',[]])},
async builderLate(){
    const S=decks({reply:answered({name:'Late'})});const P=await building(S);
    const late=async(change,want)=>{await P.write('#b_text','4 Shock');await P.choose('#b_format','standard');
        const go=P.hold();await P.hit('#b_check');await change();await go();
        eq([P.text(),P.$('#b_name').value,P.said(),P.problems(),P.off()],want,String(change))};
    await late(()=>P.write('#b_text','4 Shock\n'),['4 Shock\n','','',[],FREE]);
    await late(()=>P.choose('#b_format','modern'),['4 Shock','','',[],FREE]);
    // still off until the answer has come
    let off;await late(async()=>{await P.write('#b_text','x');off=[P.said(),P.off()]},['x','','',[],FREE]);eq(off,['',WAITING]);
    // a name that is typed meanwhile does not undo a check
    let waits;await late(async()=>{await P.write('#b_name','x');waits=P.said()},['Deck\n60 Mountain\n','x','This deck fits Standard. Deck 60, sideboard 15.',[],FREE]);
    eq(waits,'Checking...');await P.write('#b_name','');
    await late(()=>P.write('#b_name','Typed'),['Deck\n60 Mountain\n','Typed','This deck fits Standard. Deck 60, sideboard 15.',[],FREE]);
    await P.write('#b_name','');
    await late(async()=>{await P.choose('#b_open','mine/standard/Burn');await P.yes()},['Deck\n4 Shock\n','Burn','',[],FREE]);
    // closed, and opened again: nothing of the old answer
    await P.write('#b_name','');
    await late(async()=>{await P.hit('#b_close');await P.yes();await P.hit('#decks');off=P.off()},['','','',[],FREE]);
    eq(off,WAITING,'and no second request meanwhile');
    // closed for good
    await P.write('#b_text','4 Shock');let go=P.hold();await P.hit('#b_check');await P.hit('#b_close');await P.yes();await go();
    eq([P.shown(),P.text(),P.said()],[[false,true,false],'4 Shock','Checking...']);
    // the app is stopped during a check
    await P.hit('#decks');await P.write('#b_text','4 Shock');S.reply='down';go=P.hold();await P.hit('#b_check');await go();
    eq([P.text(),P.said(),P.off()],['4 Shock',GONE,FREE])},
async builderTooLong(){
    const S=decks();const P=await building(S);const long='This deck is too long to be checked. Take some text out.';
    for(const text of ['x'.repeat(70000),'é'.repeat(33000)]){
        for(const button of ['#b_check','#b_save','#b_play']){await P.write('#b_text',text);await P.hit(button);
            eq([P.said(),P.sent(),P.text()==text,P.off()],[long,[],true,FREE])}}
    // the largest that the server takes is sent
    const room=65536-JSON.stringify({format:'standard',text:''}).length;
    await P.write('#b_text','x'.repeat(room));await P.hit('#b_check');eq(P.sent().length,1);
    await P.write('#b_text','x'.repeat(room+1));await P.hit('#b_check');eq([P.sent().length,P.said()],[1,long])},
async builderLines(){
    const text='Deck\r\n4 Shok\r\n\r\n20 Mountan';
    const lines=[1,2,3,4,9].map(line=>({line,text:'wrong'}));
    const S=decks({reply:answered({usable:false,text:'',problems:lines})});const P=await building(S);
    await P.write('#b_text',text);await P.hit('#b_check');
    const box=P.$('#b_text'),buttons=P.$('#b_problems').querySelectorAll('button');
    box.clientHeight=100;
    const press=async i=>{box.selection=null;box.scrollLeft=7;P.document.activeElement=null;await P.press(buttons[i]);
        return box.selection&&box.value.slice(...box.selection)};
    for(const[i,want]of [[0,'Deck'],[1,'4 Shok'],[2,''],[3,'20 Mountan']]){
        eq(await press(i),want,'line '+(i+1));eq([P.document.activeElement===box,box.scrollLeft],[true,0]);
        // the line is in the middle of what the box shows, each line 20 px high
        eq(box.scrollTop,i*20-50)}
    eq(box.selection,[13,23]);
    // a line that the text does not have
    eq(await press(4),null);eq(P.document.activeElement===box,true);
    // every kind of line end counts, as it does in the app
    await P.write('#b_text','a\u2028bb\u0085ccc\vd\fe\u2029ff');S.reply.problems=[2,3,6].map(line=>({line,text:'w'}));
    await P.hit('#b_check');const more=P.$('#b_problems').querySelectorAll('button');
    for(const[i,want]of ['bb','ccc','ff'].entries()){await P.press(more[i]);eq(box.value.slice(...box.selection),want)}},
async builderSaves(){
    const S=decks({reply:answered({id:'mine/standard/New one',problems:[{line:0,text:'Too small'}],deck:40,sideboard:0})});
    const P=await building(S);
    await P.write('#b_text','40 Mountain');await P.write('#b_name','New one');
    S.list.push({id:'mine/standard/New one',name:'New one',format:'standard',mine:true});
    let go=P.hold();await P.hit('#b_save');eq([P.said(),P.off()],['Checking...',WAITING]);await go();
    eq(P.saves(),[{format:'standard',name:'New one',text:'40 Mountain',was:''}]);
    eq([P.said(),P.problems(),P.text()],['Saved. This deck does not fit Standard yet. Deck 40, sideboard 0.',['Too small'],'Deck\n60 Mountain\n']);
    // the lists are read again, and the saved deck is the opened one
    eq([P.lists(),P.$('#b_open').value,P.$('#b_open').children.length],[2,'mine/standard/New one',6]);
    await P.hit('#b_save');eq(P.saves()[1].was,'mine/standard/New one');
    // the format stays when the lists are read again
    await P.choose('#b_format','modern');await P.hit('#b_save');eq([P.$('#b_format').value,P.lists()],['modern',4]);
    // and nothing has changed since
    await P.hit('#b_close');eq(P.shown(),[false,true,false]);await P.hit('#decks');
    // a deck of the player's own, and one of the repository
    await P.choose('#b_open','mine/standard/Burn');eq([P.$('#b_name').value,P.$('#b_format').value,P.text()],['Burn','standard','Deck\n4 Shock\n']);
    await P.hit('#b_save');eq(P.saves().at(-1).was,'mine/standard/Burn');
    await P.choose('#b_open','red');if(P.$('#sure').open)await P.yes();
    eq([P.$('#b_name').value,P.$('#b_format').value,P.text(),P.$('#b_open').value],['','any','Deck\n20 Mountain\n','red']);
    S.reply={error:"A deck's name can have up to 40 letters."};await P.hit('#b_save');
    eq([P.saves().at(-1),P.said(),P.text(),P.$('#b_open').value],[{format:'any',name:'',text:'Deck\n20 Mountain\n',was:''},S.reply.error,'Deck\n20 Mountain\n','red']);
    // not usable: nothing is saved, so nothing is read again
    const lists=P.lists();
    S.reply=answered({usable:false,text:'',problems:[{line:1,text:'wrong'}]});await P.hit('#b_save');
    eq([P.said(),P.problems(),P.lists()],['Some lines could not be read.',['Line 1: wrong'],lists]);
    // lists that cannot be read again leave the sentence
    S.reply=answered({id:'mine/standard/New one'});S.noDecks=true;await P.write('#b_name','New one');await P.hit('#b_save');
    eq(P.said(),'Saved. This deck fits Any cards'.replace('This deck fits Any cards','This deck can be played. Deck 60, sideboard 15.'));
    S.noDecks=false;
    // a new deck again
    await P.choose('#b_open','');eq([P.$('#b_name').value,P.$('#b_format').value,P.text(),P.said(),P.problems(),P.$('#b_open').value],['','standard','','',[],'']);
    // a deck that is gone
    delete S.texts.red;await P.write('#b_name','Keep');await P.choose('#b_open','red');
    eq([P.said(),P.$('#b_name').value,P.$('#b_open').value],['There is no such deck.','Keep',''])},
async builderSavesLate(){
    const S=decks({reply:answered({id:'mine/standard/Burn'})});const P=await building(S);
    const late=async change=>{const go=P.hold();await P.hit('#b_save');await change();await go()};
    await P.write('#b_text','4 Shock');await P.write('#b_name','Burn');
    // the text changes while it is saved: it is saved, and the box stays
    await late(()=>P.write('#b_text','4 Shock\n2 Bolt'));
    eq([P.text(),P.said(),P.$('#b_open').value,P.off()],['4 Shock\n2 Bolt','','mine/standard/Burn',FREE]);
    await P.hit('#b_close');eq(P.shown(),[true,false,true],'what was typed since is not saved');await P.press(P.$('#back'));
    await late(()=>{});eq(P.saves()[1].was,'mine/standard/Burn');
    // the name changes: the answer is about the old one
    await late(()=>P.write('#b_name','Burn 2'));eq([P.said(),P.$('#b_name').value],['','Burn 2']);
    // another deck is opened meanwhile: it stays the opened one, and the list has what was saved
    S.reply=answered({id:'mine/standard/Burn 2',text:'Deck\n1 Other\n'});
    const lists=P.lists();
    await late(async()=>{await P.choose('#b_open','red');if(P.$('#sure').open)await P.yes()});
    eq([P.text(),P.$('#b_open').value,P.said(),P.lists()],['Deck\n20 Mountain\n','red','',lists+1]);
    await P.hit('#b_close');eq(P.shown(),[false,true,false])},
async builderLoadsLate(){
    // what is typed while a deck is on its way stays
    const S=decks();const P=await building(S);
    const slow=()=>{let go;S.holdDeck=new Promise(r=>go=r);return async()=>{S.holdDeck=null;go();await settle();await settle()}};
    for(const[id,value]of [['#b_text','4 Shock'],['#b_name','Mine']]){
        const go=slow();await P.choose('#b_open','mine/standard/Burn');await P.write(id,value);await go();
        eq([P.$(id).value,P.$('#b_open').value],[value,'']);assert(P.text()!='Deck\n4 Shock\n');await P.write(id,'')}
    // of two that are asked for, the last one counts
    let go=slow();await P.choose('#b_open','mine/standard/Burn');await P.choose('#b_open','red');await go();
    eq([P.text(),P.$('#b_open').value],['Deck\n20 Mountain\n','red']);
    // Save pressed while a deck is on its way: what it saved is not the deck that is shown then
    go=slow();await P.choose('#b_open','mine/standard/Burn');
    S.reply=answered({id:'mine/any/Old',text:'Deck\n1 Old\n'});await P.write('#b_name','Old');await P.choose('#b_open','mine/brawl/Mice');
    if(P.$('#sure').open)await P.yes();
    const loaded=slow();await P.choose('#b_open','mine/standard/Burn');const saved=P.hold();await P.hit('#b_save');
    await loaded();await saved();eq([P.text(),P.$('#b_open').value],['Deck\n4 Shock\n','mine/standard/Burn']);
    await P.hit('#b_save');eq(P.saves().at(-1).was,'mine/standard/Burn');await P.choose('#b_open','red');if(P.$('#sure').open)await P.yes();
    // and one that comes after the builder was closed is dropped
    go=slow();await P.choose('#b_open','mine/standard/Burn');await P.hit('#b_close');await go();
    eq([P.shown(),P.text()],[[false,true,false],'Deck\n20 Mountain\n'])},
async builderCopies(){
    const S=decks();const P=await building(S);
    await P.write('#b_text','4 Shock\n\n  2 Bolt ');const n=S.all.length;
    await P.hit('#b_copy');
    eq([P.copied,P.said(),S.all.length],[['4 Shock\n\n  2 Bolt '],'Copied. In Arena, press Import in your decks.',n]);
    S.noClipboard=true;P.document.activeElement=null;await P.hit('#b_copy');
    const box=P.$('#b_text');
    eq([P.said(),box.selected,P.document.activeElement===box,S.all.length],['Press Cmd+C or Ctrl+C to copy.',true,true,n]);
    // a copy that takes its time says nothing about a deck that was opened since
    for(const refused of [false,true]){let go;P.navigator.clipboard.writeText=()=>new Promise((ok,no)=>go=refused?no:ok);
        await P.hit('#b_copy');await P.choose('#b_open','red');if(P.$('#sure').open)await P.yes();box.selected=false;
        go();await settle();await settle();eq([P.said(),box.selected],['',false]);await P.choose('#b_open','')}
    P.navigator.clipboard.writeText=async t=>{P.copied.push(t)};await P.write('#b_text','x');
    // after a check the box has Arena's text, and copy works while the next one runs
    delete S.noClipboard;await P.hit('#b_check');P.hold();await P.hit('#b_check');await P.hit('#b_copy');
    eq([P.copied[1],P.said()],['Deck\n60 Mountain\n','Copied. In Arena, press Import in your decks.'])},
async builderPlays(){
    const id='mine/standard/Burn';
    const S=decks({reply:answered({id}),formats:FORMAT_DECKS});const P=await building(S);
    for(const format of ['brawl','commander']){await P.choose('#b_format',format);eq(P.off(),FREE,format)}
    await P.choose('#b_open','mine/standard/Burn');
    // what keeps the builder open
    for(const reply of [answered({id,problems:[{line:0,text:'Too small'}]}),{error:'There is already a deck called Burn.'},
        answered({usable:false,text:'',problems:[{line:1,text:'wrong'}]}),'down']){
        S.reply=reply;await P.hit('#b_play');eq(P.shown(),[true,false,false]);
        assert(P.said(),JSON.stringify(reply));assert(P.said()!='Checking...')}
    S.reply=answered({id});await P.hit('#b_play');
    eq(P.sent().at(-1),['/save',{format:'standard',name:'Burn',text:'Deck\n60 Mountain\n',was:id}]);
    eq(P.shown(),[false,true,false]);
    eq([P.$('#format').value,P.$('#deck_a').value,P.$('#ada').value,String(P.$('#games').value),P.$('#games').disabled],['',id,'me','1',true]);
    eq(P.document.activeElement===P.$('#deck_b'),true,'the opponent is next');
    eq(S.posts.filter(p=>p[0]=='/start'),[],'the player presses Start');
    await P.press(P.$('#go'));eq([S.posts.at(-1)[1].deck_a,S.posts.at(-1)[1].ada,S.posts.at(-1)[1].format],[id,'me',undefined]);
    // Brawl and Commander: the format is chosen, Ben has its first deck and Forge's AI, whatever was picked before
    const state=()=>[P.$('#format').value,P.$('#deck_a').value,P.$('#deck_b').value,P.$('#ada').value,P.$('#ben').value,
        String(P.$('#games').value),P.$('#games').disabled];
    for(const[format,own,first]of [['brawl','mine/brawl/Mice','torbran'],['commander','mine/commander/Big','danitha']]){
        P.$('#menu').close();await P.press(P.$('#new'));
        P.$('#deck_b').value=P.$('#deck_b').children.at(-1).value;P.$('#ben').value='me';
        S.reply=answered({id:own,commander:1,deck:99,sideboard:0});
        await building(S,P);await P.choose('#b_format',format);await P.write('#b_name','x');await P.write('#b_text','1 x');
        await P.hit('#b_play');eq(P.shown(),[false,true,false],format);
        eq(state(),[format,own,first,'me','ai','1',true]);
        eq(P.$('#deck_a').children.map(o=>o.value),FORMAT_DECKS.find(f=>f.id==format).decks.map(d=>d.id));
        await P.press(P.$('#go'));
        eq([S.posts.at(-1)[1].format,S.posts.at(-1)[1].deck_a,S.posts.at(-1)[1].ada],[format,own,'me'])}
    // and back: a Standard deck is played in Constructed, after a game of another format
    P.$('#menu').close();await P.press(P.$('#new'));S.reply=answered({id});
    await building(S,P);await P.choose('#b_open','mine/standard/Burn');await P.hit('#b_play');
    eq([P.$('#format').value,P.$('#deck_a').value,P.$('#deck_b').value,P.$('#ada').value],['',id,'red','me']);
    eq(P.$('#deck_a').children.map(o=>o.value),['red',id]);
    // what Ben had in Constructed stays
    P.$('#deck_b').value=id;P.$('#ben').value='me';P.$('#menu').close();await P.press(P.$('#new'));
    await building(S,P);await P.choose('#b_open','mine/standard/Burn');await P.hit('#b_play');
    eq([P.$('#deck_b').value,P.$('#ben').value],[id,'me']);
    // a deck of Ben's that the new format has too is not kept: he gets the first of that format
    P.$('#menu').close();await P.press(P.$('#new'));P.$('#deck_b').value='red';eq(P.$('#deck_b').value,'red');
    S.reply=answered({id:'mine/brawl/Mice',commander:1,deck:99,sideboard:0});
    await building(S,P);await P.choose('#b_format','brawl');await P.write('#b_name','x');await P.write('#b_text','1 x');
    await P.hit('#b_play');eq([P.$('#format').value,P.$('#deck_b').value],['brawl','torbran'])},
async builderPlaysLate(){
    const id='mine/standard/Burn';
    const S=decks({reply:answered({id})});const P=await building(S);
    await P.choose('#b_open','mine/standard/Burn');
    const late=async change=>{const go=P.hold();await P.hit('#b_play');await change();await go()};
    await late(()=>P.write('#b_text','x'));eq([P.shown(),P.text()],[[true,false,false],'x']);
    // a question on the screen: what comes now does not take the builder away
    await P.write('#b_text','z');await late(async()=>{await P.choose('#b_open','red')});eq(P.shown(),[true,false,true]);
    await P.press(P.$('#back'));
    // closed meanwhile: the menu keeps what it had
    await P.write('#b_text','y');await late(async()=>{await P.hit('#b_close');await P.yes()});
    eq([P.shown(),P.$('#deck_a').value,P.$('#ada').value],[[false,true,false],'red','me'])},
async builderKeepsChanges(){
    const S=decks();const P=await building(S);
    const asks=yes=>eq([P.shown(),P.$('#st').textContent,P.$('#yes').textContent],[[true,false,true],'Close without saving this deck?',yes]);
    await P.hit('#b_close');eq(P.shown(),[false,true,false],'nothing was typed');
    await P.hit('#decks');eq(await P.key('Escape'),true);await settle();eq(P.shown(),[false,true,false],'Escape too');
    await P.hit('#decks');await P.write('#b_text','4 Shock');
    await P.hit('#b_close');asks('Close it');await P.press(P.$('#back'));eq([P.shown(),P.text()],[[true,false,false],'4 Shock']);
    // Escape asks, the next closes the question only, and a held one does nothing
    eq(await P.key('Escape'),true);asks('Close it');
    eq(await P.key('Escape',true),true);asks('Close it');
    eq(await P.key('Escape'),true);eq(P.shown(),[true,false,false]);
    eq(await P.key('Escape',true),true);eq(P.shown(),[true,false,false]);
    // the browser's own way to close a window asks as well
    let kept=false;P.$('#builder').oncancel({preventDefault(){kept=true}});await settle();eq(kept,true);asks('Close it');
    // too soon, or the second click of a double click
    await P.press(P.$('#yes'));asks('Close it');await P.pass(500);await P.press(P.$('#yes'),2);asks('Close it');
    await P.press(P.$('#yes'));await settle();eq(P.shown(),[false,true,false]);
    // and Escape is the page's again
    eq(await P.key('Escape'),false);
    // another deck
    await P.hit('#decks');await P.write('#b_text','mine');await P.choose('#b_open','red');asks('Open it');
    eq(P.$('#b_open').value,'','until the answer it shows what is open');
    await P.press(P.$('#back'));eq([P.text(),P.$('#b_open').value],['mine','']);
    await P.choose('#b_open','red');await P.yes();eq([P.shown(),P.text(),P.$('#b_open').value],[[true,false,false],'Deck\n20 Mountain\n','red']);
    // a deck that was opened has no changes, also one with Windows line ends
    await P.choose('#b_open','mine/standard/Burn');eq(P.shown(),[true,false,false]);
    // the server is lost: the builder can still be left
    await P.write('#b_text','kept');S.down=true;await P.pass(3000);await P.hit('#b_close');await P.yes();
    eq(P.$('#builder').open,false)},
async builderWhenASetRuns(){
    const E='The table did not start.',S=decks();const P=await building(S);
    await P.write('#b_text','kept');
    // a set of another tab runs and fails
    S.running=true;await P.pass(2000);S.running=false;S.error=E;await P.pass(5000);
    eq([P.shown(),P.text()],[[true,false,false],'kept']);
    await P.hit('#b_close');await P.yes();
    eq([P.shown(),P.$('#bad').textContent],[[false,true,false],E]);
    // a menu that was on its way does not open over the builder
    let late;S.slow=new Promise(r=>late=r);P.$('#menu').close();P.$('#new').onclick();await settle();
    S.slow=null;await P.press(P.$('#new'));await P.press(P.$('#decks'));late();await settle();await settle();
    eq(P.shown(),[true,false,false]);
    // nor does the one that a page shows when nothing is on
    const T=decks({id:'g1',live:false,frames:[picture()]});const Q=await page(T);await Q.press(Q.$('#new'));await Q.press(Q.$('#decks'));
    Object.assign(T,{id:'',frames:[],live:true});await Q.pass(5000);
    eq([Q.$('#builder').open,Q.$('#menu').open],[true,false])},
async builderShowsText(){
    const bad='<img src=x onerror=alert(1)>';
    const S=decks({reply:answered({usable:false,text:'',name:bad,problems:[{line:1,text:bad},{line:0,text:bad}]})});
    S.list=[{id:'mine/standard/x',name:bad,format:'standard',mine:true}];S.texts={'mine/standard/x':'4 '+bad};
    const P=await building(S);const count=()=>P.root.all().filter(e=>e.tagName=='IMG').length,before=count();
    eq(P.$('#b_open').children[1].textContent,bad+' (Standard)');
    await P.choose('#b_open','mine/standard/x');eq([P.text(),P.$('#b_name').value],['4 '+bad,bad]);
    await P.hit('#b_check');eq(P.problems(),['Line 1: '+bad,bad]);
    S.reply={error:bad};await P.hit('#b_save');eq(P.said(),bad);
    eq(count(),before);eq(P.root.all().filter(e=>e.getAttribute('onerror')!==null),[])},
};
Object.assign(SCENARIOS,BUILDER);
// a finished board with a creature that is damaged and countered, a tapped one, a land and a hand
function boardWithPictures(){const names=['Bear','Wall','Ox','Mountain','Shock','Unkeyed'];
    const cards=Object.fromEntries(names.map(n=>[n,{cost:'{R}',type:'Type of '+n,text:'Text of '+n,col:'R'}]));
    // a basic land has no picture on the board (spec 093)
    cards.Mountain.type='Basic Land - Mountain';
    const f=picture();f.players[0].hand=[{i:1,n:'Shock'},{i:2,n:'Unkeyed'}];
    f.players[0].bf=[{i:10,n:'Bear',pt:'2/2',d:1,c:'P1P1'},{i:11,n:'Wall',pt:'0/4',t:1},{i:12,n:'Mountain',l:1}];
    return server({people:undefined,frames:[f],cards,keys:Object.fromEntries(names.filter(n=>n!='Unkeyed').map((n,i)=>[n,String(i).repeat(32)]))})}
// spec 077: damage, the sign of a new creature, movement, and pictures in the hand
const ursa=(i,n,more)=>Object.assign({i,n,pt:'4/4'},more);
const boardOf=(ada,ben,more)=>{const f=picture(more);f.players[0].bf=ada;f.players[1].bf=ben||[];return f};
const CARDS=Object.fromEntries(['Bear','Wall','Ox','Elk','Shock','Kumano Faces Kakkazan','Unkeyed','Mountain'].map(n=>[n,{cost:'{R}',type:'Creature',text:'Text of '+n}]));
const pointAt=async(P,e)=>{P.S.n=(P.S.n||0)+1;for(const f of P.moves)f({target:e,clientX:5+P.S.n,clientY:5});await settle()};
const ptOf=c=>c.querySelector('.pt'),marks=P=>['fx-in','fx-hurt','fx-shake','fx-big','fx-cast'].flatMap(k=>P.$('#table').querySelectorAll('.'+k).map(e=>k+' '+(e.dataset.i||e.dataset.n||e.dataset.side||e.textContent)));
const layer=P=>P.$('#fx').children.map(e=>e.className+' '+e.textContent);
// the next picture, up to the moment the page draws it
const push=async(P,f)=>{P.S.frames.push(f);const n=P.S.frames.length;for(let i=0;i<200&&+P.$('#pos').max!=n-1;i++)await P.pass(10);assert.strictEqual(+P.$('#pos').max,n-1)};
// a live game that someone watches
const watched=(first,more)=>server(Object.assign({people:null,person:false,frames:[first],cards:CARDS},more));
// spec 100: the picture of one half, and the parts of its ring
const faceOf=(P,half)=>{const face=P.$(half+' .face'),[img,ring,num]=face.children;return{face,img,ring,num}};
Object.assign(SCENARIOS,{
async facesFollowTheLife(){
    const at=(ada,ben,more)=>{const f=picture(more);f.players[0].life=ada;f.players[1].life=ben;return f};
    const shows=(P,ada,ben,say)=>eq([faceOf(P,'.me').img.src,faceOf(P,'.them').img.src],['/ada.svg'+ada,'/ben.svg'+ben],say);
    // a finished game, looked at from its last picture back to its first
    const frames=[at(20,20),at(9,4,{at:1,nlog:1}),at(14,0,{at:2,nlog:2})];
    const S=watched(frames[0],{frames,live:false,result:'Ada wins on turn 1',ended:0});const P=await page(S);await P.pass(3000);
    shows(P,'','#skeleton','the last picture of a finished game');
    await P.press(P.$('#prev'));shows(P,'#worried','#beaten','looking back');
    await P.press(P.$('#prev'));shows(P,'','','the first');
    await P.press(P.$('#next'));shows(P,'#worried','#beaten','a replay goes on');
    await P.press(P.$('#next'));shows(P,'','#skeleton','life gained is a better look');
    eq(faceOf(P,'.me').img.alt,'');eq(faceOf(P,'.me').face.hidden,false);
    // live, and with a question: the look follows the life beside it
    const view=V('land');view.you.life=4;view.them.life=0;
    const live=await page(server({decision:5,view,frames:[at(20,20)]}));
    shows(live,'#beaten','#skeleton','the view of a question');
    eq([live.$('.me .life').textContent,live.$('.them .life').textContent],['4','0']);
    // another name has no picture
    const other=at(3,3);other.players[0].name='Cat';other.players[1].name='Dog';
    const Q=await page(watched(other));
    eq([faceOf(Q,'.me').face.hidden,faceOf(Q,'.them').face.hidden,faceOf(Q,'.me').img.src],[true,true,undefined])},
async ringForCommanderDamage(){
    const name='<img src=x onerror=a()> Danitha',hit=(d,more)=>[{by:'Ben',n:name,d}].concat(more||[]);
    const at=(n,cd)=>{const f=picture({at:n,nlog:n});Object.assign(f.players[0],{life:30,cz:[],cmd:[],cd});return f};
    const shows=(P,d,look,say)=>{const{face,img,ring,num}=faceOf(P,'.me'),said=d?`${d} of 21 damage from ${name}`:'';
        // the text is given once: on the ring, and for a mouse on the number, which no screen reader reads
        eq([ring.hidden,num.hidden,ring.title,num.title,face.title,img.src],[!d,!d,said,said,undefined,'/ada.svg'+look],say);
        if(d)eq([ring.getAttribute('role'),ring.getAttribute('aria-label'),num.getAttribute('aria-hidden'),num.textContent,ring.style['--full'],ring.children.length],
            ['img',said,'true',`${d}/21`,`${Math.min(d,21)/21*360}deg`,0],say)};
    // the commander with the most damage is not always the first
    const frames=[at(0,[]),at(1,[{by:'Ben',n:'Other',d:3},...hit(11)]),at(2,hit(18,[{by:'Ben',n:'Other',d:17}])),at(3,hit(25))];
    const S=watched(frames[0],{frames,live:false,result:'Ben wins on turn 1',ended:0});const P=await page(S);await P.pass(3000);
    shows(P,25,'#skeleton','the last picture, with the ring full');
    await P.press(P.$('#prev'));shows(P,18,'#beaten','back');
    await P.press(P.$('#prev'));shows(P,11,'','the highest, not the sum');
    eq(P.$('.me .face').all().filter(e=>e.tagName=='IMG').length,1,'the name stays text');
    // the line in the bar stays
    assert(P.$('.me .bar').textContent.includes(`11 commander damage from ${name} (Ben)`));
    await P.press(P.$('#prev'));shows(P,0,'','before any damage');
    eq([faceOf(P,'.them').ring.hidden,faceOf(P,'.them').num.hidden],[true,true],'none for who was not hit');
    // a game that is not Commander has none
    const plain=await page(watched(picture()));shows(plain,0,'','no commanders');
    // a person's seat, from the view of a question, for both halves
    const view=V('land');view.you.life=view.them.life=30;
    view.you.commanderDamage=[{by:'Ben',name,damage:13}];view.them.commanderDamage=[{by:'Ada',name,damage:1}];
    const seat=await page(server({decision:5,view}));
    shows(seat,13,'#worried','the seat');
    eq([faceOf(seat,'.them').num.textContent,faceOf(seat,'.them').img.src],['1/21','/ben.svg'])}});
// a question whose board has these creatures of yours, each of which can attack
const attackers=(bf,theirs)=>{const v=ask('attack',bf.map((c,i)=>({id:'#'+i,kind:'attack',label:'#'+i,card:c})),{phase:'COMBAT_DECLARE_ATTACKERS',cards:CARDS});
    Object.assign(v.question,{min:0,max:bf.length});v.you.battlefield=bf;v.them.battlefield=theirs||[];v.you.life=v.them.life=20;return v};
const own=(id,name,more)=>Object.assign({id,name,zone:'Battlefield',mine:true,creature:true,power:4,toughness:4},more);
Object.assign(SCENARIOS,{
async leftOver(){
    const S=watched(boardOf([ursa(10,'Bear',{d:1}),ursa(11,'Wall',{pt:'2/2',d:3}),ursa(12,'Ox',{pt:'3/3'})]));const P=await page(S);
    const c=P.card('Bear'),pt=ptOf(c);
    eq([pt.textContent,pt.children.map(e=>[e.tagName,e.textContent])],['4/3',[['B','3']]]);
    eq([pt.getAttribute('role'),pt.getAttribute('aria-label')],['img','4/4 with 1 damage, 3 left']);
    assert(!c.textContent.includes('damage')&&!c.textContent.includes('4/4'),c.textContent);
    // nothing left, or less, is shown as it is
    eq([ptOf(P.card('Wall')).textContent,ptOf(P.card('Wall')).getAttribute('aria-label')],['2/-1','2/2 with 3 damage, -1 left']);
    const ox=P.card('Ox');eq([ptOf(ox).textContent,ptOf(ox).children.length,ptOf(ox).getAttribute('aria-label'),ox.dataset.state],['3/3',0,null,undefined]);
    await pointAt(P,c);assert(P.$('#tip').textContent.includes('4/4 with 1 damage'),P.$('#tip').textContent);
    // the turn ends, and the damage is gone
    await push(P,boardOf([ursa(10,'Bear'),ursa(11,'Wall',{pt:'2/2'}),ursa(12,'Ox',{pt:'3/3'})],[],{turn:2}));
    eq([ptOf(P.card('Bear')).textContent,ptOf(P.card('Bear')).children.length],['4/4',0]);
    // where a click answers, the card's name for a screen reader has both numbers too
    const Q=await page(server({decision:5,view:attackers([own(10,'Bear',{damage:1})]),cards:CARDS}));
    const can=Q.card('Bear','.me .field');assert(can.classList.contains('can'));
    assert(Q.label(can).includes('Bear 4/3, 1 damage, attacks Ben')&&Q.label(can).endsWith('. 4/4 with 1 damage, 3 left'),Q.label(can))},
async sickSign(){
    const S=watched(boardOf([ursa(10,'Bear',{s:1}),ursa(11,'Wall'),ursa(12,'Ox',{s:1,c:'P1P1'}),ursa(13,'Elk',{s:1,a:'Ben'})]));const P=await page(S);
    for(const name of['Bear','Ox','Elk']){const c=P.card(name),f=c.querySelector('.f');
        assert(c.classList.contains('sick'),name);
        // the sign stands before the other notes
        eq(f.children.map(e=>e.className),['sk','','pt'],name);const k=f.children[0];
        eq([k.textContent,k.getAttribute('role'),k.getAttribute('aria-label')],['\u{1F4AB}','img','summoning sick'],name);
        assert(!/\bnew\b/.test(c.textContent),c.textContent)}
    const w=P.card('Wall');eq([w.classList.contains('sick'),w.querySelectorAll('.sk'),w.dataset.state],[false,[],undefined]);
    await pointAt(P,P.card('Bear'));assert(P.$('#tip').textContent.includes('Came this turn: it cannot attack or use abilities with the tap symbol yet.'),P.$('#tip').textContent);
    // it goes when Forge says so
    await push(P,boardOf([ursa(10,'Bear'),ursa(11,'Wall')],[],{turn:3}));
    eq([P.card('Bear').querySelectorAll('.sk'),P.card('Bear').classList.contains('sick')],[[],false]);
    const Q=await page(server({decision:5,view:attackers([own(10,'Bear',{sick:true})]),cards:CARDS}));
    assert(Q.label(Q.card('Bear','.me .field')).endsWith('. summoning sick'),Q.label(Q.card('Bear','.me .field')))},
async moves(){
    const first=boardOf([ursa(10,'Bear'),ursa(11,'Wall'),{i:12,n:'Mountain',l:1}]);first.players[1].bf=[ursa(20,'Ox')];
    const S=watched(first);const P=await page(S);
    P.rects=e=>e.classList.contains('life')?{top:e.closest('.them')?100:500,bottom:0,left:0,right:0,width:0,height:0}:null;
    // the first picture: nothing happened before it
    eq([marks(P),layer(P)],[[],[]]);
    const next=boardOf([ursa(10,'Bear',{d:2}),{i:12,n:'Mountain',l:1},ursa(13,'Elk'),{i:14,n:'Mountain',l:1}],[ursa(20,'Ox')],{stack:[{n:'Shock',by:'Ben'}]});
    next.players[0].life=17;next.players[1].life=23;
    P.$('#prev').focus();const focused=P.document.activeElement;
    await push(P,next);
    eq(marks(P).sort(),['fx-big 17','fx-big 23','fx-cast Shock','fx-hurt 10','fx-in 12,14','fx-in 13','fx-shake Ada'].sort());
    const life=side=>P.$(side).querySelector('.life');
    const at=Object.fromEntries(P.$('#fx').children.filter(e=>e.className.startsWith('num')).map(e=>[e.textContent,e.style.top]));
    eq([at['\u22123'],at['+3']],['490px','90px'],'each number by its own total');
    eq([life('.me').classList.contains('hit'),life('.them').classList.contains('up')],[true,true]);
    // the numbers, and the copy of the creature that left
    eq(layer(P).sort(),['ghost Wall4/4','num down \u22122','num down \u22123','num gain +3']);
    const copy=P.$('#fx').querySelector('.c');eq([copy.dataset.i,copy.dataset.n,copy.onclick||null],[undefined,undefined,null],'nothing of the copy can be pointed at or clicked');
    assert(P.document.activeElement===focused,'the focus stays');
    // the same picture again, after other news: it goes on where it was, and does not start again
    await P.pass(200);const card=()=>P.card('Bear','.me .field'),was=card();S.record='1-0';S.frames.push(next);
    for(let i=0;i<60&&card()===was;i++)await P.pass(5);
    assert(card()!==was,'drawn again');assert(card().classList.contains('fx-hurt'));
    const late=parseInt(card().style.animationDelay);assert(late<=-200&&late>-600,'delay '+late);
    eq(layer(P).length,4,'no second number');
    // after it no trace is left
    await P.pass(600);eq([marks(P),layer(P)],[[],[]]);
    eq(P.$('#table').all().filter(e=>e.style.animationDelay),[]);eq([life('.me').className,life('.them').className],['life','life']);
    // and the polls that follow start nothing
    await P.pass(3000);eq([marks(P),layer(P)],[[],[]])},
async replaced(){
    const S=watched(boardOf([ursa(10,'Bear'),ursa(11,'Wall')]));const P=await page(S);
    await push(P,boardOf([ursa(10,'Bear',{d:1}),ursa(11,'Wall')]));
    eq([marks(P),layer(P)],[['fx-hurt 10'],['num down \u22121']]);
    await P.pass(100);await push(P,boardOf([ursa(10,'Bear',{d:1}),ursa(11,'Wall',{d:3})]));
    eq([marks(P),layer(P)],[['fx-hurt 11'],['num down \u22123']],'the newer replaces the older');
    // the older one's end does not end the newer
    await P.pass(150);eq(marks(P),['fx-hurt 11']);await P.pass(500);eq(marks(P),[])},
async ghost(){
    // Creatures stand above the lands. A copy stands where its creature did, unless the line below has moved
    for(const moved of[false,true]){const land={i:12,n:'Mountain',l:1};
        const S=watched(boardOf([ursa(10,'Bear'),ursa(11,'Wall'),land]));const P=await page(S);
        const gone=()=>!P.$('.me .field').all().some(e=>e.dataset.i=='11');
        P.rects=e=>{const box=(top,left=40)=>({top,bottom:top+80,left,right:left+100,width:100,height:80});
            if(e.id=='table'||e.classList.contains('side')||e.classList.contains('field'))return{top:0,bottom:900,left:0,right:900,width:900,height:900};
            return e.dataset.i=='12'?box(moved&&gone()?150:200):e.dataset.i=='10'?box(100,160):e.dataset.i=='11'?box(100):null};
        await push(P,boardOf([ursa(10,'Bear'),land]));
        eq(layer(P),moved?[]:['ghost Wall4/4'],'moved: '+moved);
        if(!moved)eq([P.$('#fx').firstChild.style.left,P.$('#fx').firstChild.style.top],['90px','140px']);
        P.rects=null}},
async slidIn(){
    // the second of three leaves, and the third slides into its place: no copy. The last keeps its copy
    for(const[half,side]of[[0,'.me'],[1,'.them']]){
        const three=[ursa(10,'Bear'),ursa(11,'Wall'),ursa(12,'Ox')],both=bf=>half?boardOf([],bf):boardOf(bf);
        const S=watched(both(three));const P=await page(S);
        const box=(left,width)=>({top:100,bottom:180,left,right:left+(width||100),width:width||100,height:80}),big={top:0,bottom:900,left:0,right:900,width:900,height:900};
        const gone=i=>!P.$(side+' .field').all().some(e=>e.dataset.i==i);
        P.rects=e=>e.id=='table'||e.classList.contains('side')||e.classList.contains('field')?big:
            e.dataset.i=='10'?box(0):e.dataset.i=='11'?box(105):e.dataset.i=='12'?box(gone('11')?105:210):null;
        await push(P,both([three[0],three[2]]));eq(layer(P),[],side+' the third stands there');
        await P.pass(700);await push(P,both([three[0]]));eq(layer(P),['ghost Ox4/4'],side+' the last keeps its copy');
        P.rects=null}},
async plainCopy(){
    // the copy of a small card is small, and nothing about it can be reached or read as a button
    const S=watched(boardOf([ursa(10,'Bear'),ursa(11,'Wall')]));const P=await page(S);
    const wall=P.card('Wall','.me .field'),names=['role','tabindex','aria-label','aria-pressed','aria-haspopup','aria-disabled'];
    P.$('.me .field').classList.add('small');wall.classList.add('can');for(const x of names)wall.setAttribute(x,'0');
    await push(P,boardOf([ursa(10,'Bear')]));
    const box=P.$('#fx').children[0],copy=box.querySelector('.c');
    eq([box.className,copy.classList.contains('can'),names.filter(x=>copy.getAttribute(x)!=null)],['ghost small',false,[]])},
async landSlides(){
    // the opponent's only creature leaves, and the land below it slides into its place: no copy lies on it
    const land={i:12,n:'Mountain',l:1},S=watched(boardOf([],[ursa(10,'Bear'),land]));const P=await page(S);
    const gone=()=>!P.$('.them .field').all().some(e=>e.dataset.i=='10');
    P.rects=e=>{const box=top=>({top,bottom:top+80,left:40,right:140,width:100,height:80});
        return e.id=='table'||e.classList.contains('side')||e.classList.contains('field')?{top:0,bottom:900,left:0,right:900,width:900,height:900}:
            e.dataset.i=='10'?box(100):e.dataset.i=='12'?box(gone()?100:0):null};
    await push(P,boardOf([],[land]));assert(gone());eq(layer(P),[])},
async outOfSight(){
    // no copy of a creature that was out of sight when it left
    for(const out of[true,false]){
        const S=watched(boardOf([ursa(10,'Bear')]));const P=await page(S);
        const box=(top,bottom)=>({top,bottom,left:0,right:900,width:900,height:bottom-top});
        P.rects=e=>e.dataset.i=='10'?box(200,280):e.id=='table'||e.classList.contains('side')||e.classList.contains('field')?box(0,e.classList.contains('field')&&out?150:900):null;
        await push(P,boardOf([]));eq(layer(P).length,out?0:1,'out of view: '+out);P.rects=null}
    // a damaged creature that is scrolled out of its field, its half or the table shakes, and no number floats
    for(const where of['field','side','table',null]){
        const S=watched(boardOf([ursa(10,'Bear')]));const P=await page(S);
        const box=(top,bottom)=>({top,bottom,left:0,right:900,width:900,height:bottom-top});
        P.rects=e=>e.dataset.i=='10'?box(200,280):e.id=='table'?box(0,where=='table'?150:900):
            e.classList.contains('side')?box(0,where=='side'?150:900):e.classList.contains('field')?box(0,where=='field'?150:900):null;
        await push(P,boardOf([ursa(10,'Bear',{d:1})]));
        eq([marks(P),layer(P).length],[['fx-hurt 10'],where?0:1],String(where));P.rects=null}},
async disturbsNothing(){
    const bf=[own(10,'Bear'),own(11,'Wall')];
    const S=server({decision:5,view:attackers(bf),cards:CARDS});const P=await page(S);
    eq(marks(P),[]);
    // a new question, with damage on a creature
    Object.assign(S,{view:attackers([own(10,'Bear'),own(11,'Wall',{damage:2})]),decision:6});
    for(let i=0;i<200&&!marks(P).length;i++)await P.pass(10);
    eq(marks(P),['fx-hurt 11']);
    const moving=P.card('Wall','.me .field'),done=P.button('Done','#ch');done.focus();
    // only a class and the time it began: nothing about its size or place
    eq(Object.keys(moving.style).filter(k=>k!='setProperty'&&k!='--k'),['animationDelay']);
    await P.pass(430);assert(marks(P).length,'still moving');assert(P.document.activeElement===done,'the focus stays');
    await P.click(P.card('Wall','.me .field'));eq(P.pressed(),['Wall'],'a click on the card still answers');
    await P.press(done);eq(P.posts().map(p=>p.answer),['#1']);
    await P.pass(400);eq([marks(P),layer(P)],[[],[]])},
async still(){
    const first=boardOf([ursa(10,'Bear'),ursa(11,'Wall')]),hit=boardOf([ursa(10,'Bear',{d:1})]);hit.players[0].life=16;
    // with less motion the colors and the number stay, and no copy is made
    const S=watched(first,{still:true});const P=await page(S);await push(P,hit);
    eq([marks(P).includes('fx-hurt 10'),P.$('.me').querySelector('.life').classList.contains('hit'),layer(P).sort()],[true,true,['num down \u22121','num down \u22124']]);
    await P.pass(700);eq([marks(P),layer(P)],[[],[]]);
    // a replay: stepping through it, and playing it
    const R=await page(watched(first,{live:false,frames:[first,hit,first,hit]}));
    for(const b of['#prev','#prev','#next','#next']){await R.press(R.$(b));eq([marks(R),layer(R)],[[],[]],b)}
    await R.press(R.$('#prev'));await R.press(R.$('#prev'));await R.press(R.$('#prev'));
    await R.press(R.$('#play'));await R.pass(900);assert(+R.$('#pos').value>0,'it runs');eq([marks(R),layer(R)],[[],[]],'running');
    // looking back, and back to the game
    const T=watched(first);const Q=await page(T);await push(Q,hit);await Q.pass(700);
    await Q.press(Q.$('#prev'));eq([marks(Q),layer(Q)],[[],[]],'back');
    await Q.press(Q.$('#live'));eq([marks(Q),layer(Q)],[[],[]],'and forth');
    await Q.press(Q.$('#prev'));T.frames.push(first);await Q.pass(1000);await Q.press(Q.$('#live'));eq([marks(Q),layer(Q)],[[],[]],'what came meanwhile');
    // what comes after the connection was lost is a jump too
    // with and without a redraw while the server is away
    for(const[drawn,frame]of[[false,hit],[true,first]]){
        T.down=true;await Q.pass(2000);const was=+Q.$('#pos').max;
        if(drawn){await Q.press(Q.$('#hands'));await Q.press(Q.$('#hands'))}
        T.frames.push(frame);T.down=false;
        for(let i=0;i<30;i++){await Q.pass(100);eq([marks(Q),layer(Q)],[[],[]],'after a loss, drawn '+drawn)}
        eq([+Q.$('#pos').max-was,Q.$('#pos').max-Q.$('#pos').value],[1,0],'the game is back')}
    // looking back while something moves ends it
    await push(Q,hit);assert(marks(Q).length);await Q.press(Q.$('#prev'));eq([marks(Q),layer(Q)],[[],[]])},
async lastBlow(){
    // your game ends while the opponent's moves are still being shown: the steps move, the blow too, and each once
    const own=v=>{v.you.life=v.them.life=20;v.you.battlefield=[];v.them.battlefield=[];return v};
    const frame=(at,turn,active,log,life)=>{const f=boardOf([],[],{at,turn,active,nlog:at,log});f.players[0].life=life;return f};
    const S=server({decision:5,view:own(ask('priority',[way('pass'),way('next')],{turn:1,cards:CARDS})),cards:CARDS,frames:[frame(0,1,'Ada',['Turn: Turn 1 (Ada)'],20)]});const P=await page(S);
    await P.press('Pass');
    S.frames.push(frame(1,2,'Ben',['Turn: Turn 2 (Ben)'],20),frame(2,2,'Ben',['Add To Stack: Ben cast Shock targeting [Ada]'],18),
        frame(3,2,'Ben',['Add To Stack: Ben cast Bolt targeting [Ada]'],0));
    Object.assign(S,{live:false,result:'Ben wins',decision:0,view:null});
    const seen=new Set();let big=0;
    for(let i=0;i<800;i++){await P.pass(10);for(const e of P.$('#fx').children)seen.add(e);if(P.$('.me').querySelector('.life').classList.contains('hit'))big++}
    eq([[...seen].map(e=>e.textContent),big>0,P.$('#pos').value,marks(P)],[['\u22122','\u221218'],true,P.$('#pos').max,[]]);
    // the same game opened from the list moves nothing
    P.$('#pick').value='g1';P.$('#pick').onchange({target:P.$('#pick')});await P.pass(1000);
    for(const b of['#prev','#prev','#next','#next','#play']){await P.press(P.$(b));await P.pass(100);eq([marks(P),layer(P)],[[],[]],'from the list, '+b)}},
async anotherGame(){
    const S=watched(boardOf([ursa(10,'Bear'),ursa(11,'Wall')]));const P=await page(S);
    await push(P,boardOf([ursa(10,'Bear',{d:1})]));assert(marks(P).length&&layer(P).length);
    // another game within 0.6 s: nothing moves on its board, also not what still moved
    const next=boardOf([ursa(10,'Bear',{d:3}),ursa(14,'Elk')]);next.players[0].life=12;
    Object.assign(S,{id:'g2',frames:[next]});
    for(let i=0;i<100&&!P.$('#table').all().some(e=>e.dataset.i=='14');i++)await P.pass(5);
    assert(P.$('#table').all().some(e=>e.dataset.i=='14'),'the new game is shown');
    eq([marks(P),layer(P)],[[],[]]);
    assert(!('ids' in globalThis),'no name of the page is left in the window')},
async skipped(){
    // the steps of the other player's turn, skipped with Skip: a jump
    const own=turn=>{const v=ask('priority',[way('pass'),way('next')],{turn,cards:CARDS});v.you.life=v.them.life=20;v.you.battlefield=[];v.them.battlefield=[];return v};
    const frame=(at,turn,active,log,bf)=>Object.assign(boardOf([],bf,{at,turn,active,nlog:at,log}),{});
    const S=server({decision:5,view:own(1),cards:CARDS,frames:[frame(0,1,'Ada',['Turn: Turn 1 (Ada)'])]});const P=await page(S);
    await P.press('Pass');
    const first=frame(1,2,'Ben',['Turn: Turn 2 (Ben)']);first.players[0].life=18;
    S.frames.push(first,frame(2,2,'Ben',['Turn: Turn 2 (Ben)','Land: Ben played Mountain (20)'],[{i:20,n:'Mountain',l:1}]),
        frame(3,2,'Ben',['Add To Stack: Ben cast Bear'],[{i:20,n:'Mountain',l:1},ursa(21,'Bear')]));
    for(let i=0;i<300&&!P.names('#ch').includes('Skip');i++)await P.pass(10);
    // the first step is shown. After 0.4 s the button can be pressed, and the pictures between are passed over
    await P.pass(450);assert(+P.$('#pos').value<+P.$('#pos').max,'stepping');
    assert(marks(P).length,'it moves');await P.press('Skip');eq([P.$('#pos').value,marks(P),layer(P)],[P.$('#pos').max,[],[]])},
async handPictures(){
    const names=['Shock','Kumano Faces Kakkazan','Unkeyed'],view=ask('priority',[way('pass')],{cards:CARDS,hand:names.map((n,i)=>({id:i+1,name:n}))});
    view.you.battlefield=[own(10,'Bear')];
    const keys=Object.fromEntries(['Shock','Kumano Faces Kakkazan','Bear'].map((n,i)=>[n,String(i).repeat(32)]));
    const S=server({decision:5,view,cards:CARDS,keys});const P=await page(S);await P.pass(2000);
    const h=()=>P.$('.me .h'),cards=()=>h().querySelectorAll('.c');
    assert(h().classList.contains('pics'),h().className);
    eq(cards().map(c=>[c.dataset.n,c.classList.contains('hp'),c.querySelectorAll('img').map(i=>i.src)]),
        [['Shock',true,['/picture/'+keys.Shock]],['Kumano Faces Kakkazan',true,['/picture/'+keys['Kumano Faces Kakkazan']]],['Unkeyed',false,[]]]);
    // the name and the cost stand beside the picture, and without one
    for(const c of cards())eq([c.children.filter(e=>e.tagName!='IMG').map(e=>e.className),c.textContent.endsWith('{R}')],[['n','f'],true],c.dataset.n);
    // asked for as those of the battlefield: nothing else
    eq([...S.got].sort(),Object.values(keys).sort());
    eq([P.$('.them .h').querySelectorAll('img'),P.$('.them .h').classList.contains('pics')],[[],false]);
    eq([h().classList.contains('small'),h().classList.contains('bare')],[false,false]);
    // where the pictures would cost the creatures their room, they go; where they make no difference, they stay
    const field=P.$('.me .field'),room=need=>{Object.defineProperty(field,'clientHeight',{configurable:true,get:()=>100});
        Object.defineProperty(field,'scrollHeight',{configurable:true,get:need,set(){}})};
    for(const[need,bare]of[[()=>h().classList.contains('bare')?100:120,true],[()=>120,false]]){
        room(need);await comes(P,view,S.decision+1);eq(h().classList.contains('bare'),bare)}
    // also where the creatures fit only in their small form, and they come back when there is room again
    room(()=>h().classList.contains('bare')||field.classList.contains('small')?100:120);await comes(P,view,S.decision+1);eq(h().classList.contains('bare'),true);
    room(()=>100);await comes(P,view,S.decision+1);eq(h().classList.contains('bare'),false);
    // they come back also when only the window changes, and no picture is drawn anew
    room(()=>h().classList.contains('bare')?100:120);await comes(P,view,S.decision+1);eq(h().classList.contains('bare'),true);
    room(()=>100);P.sized.get(P.$('#table'))();eq(h().classList.contains('bare'),false);
    // the pictures also go where with them a half would have to scroll, though without them the creatures are small
    const table=P.$('#table');Object.defineProperty(table,'clientHeight',{configurable:true,get:()=>300});
    Object.defineProperty(table,'scrollHeight',{configurable:true,get:()=>h().classList.contains('bare')?300:900,set(){}});
    room(()=>field.classList.contains('small')?100:120);await comes(P,view,S.decision+1);
    eq([h().classList.contains('bare'),table.classList.contains('tight')],[true,false]);
    delete table.scrollHeight;delete table.clientHeight;table.scrollHeight=table.clientHeight=0;room(()=>100);await comes(P,view,S.decision+1);
    // a card from a pile stands beside the hand, and has no picture
    const piled=Object.assign({},view,{you:Object.assign({},view.you,{graveyard:[{id:9,name:'Shock'}]}),question:{kind:'priority',title:'',min:1,max:1,choices:[way('pass'),{id:'#9',label:'#9',kind:'cast',card:{id:9,name:'Shock',zone:'Graveyard',mine:true}}]}});
    await comes(P,piled,S.decision+1);const from=h().querySelectorAll('.from');
    eq([from.length,from.flatMap(e=>e.querySelectorAll('img'))],[1,[]]);await comes(P,view,S.decision+1);
    // a hand that does not fit in one line loses the pictures: the small form, as before
    P.wrap=1;await comes(P,view,S.decision+1);eq(h().classList.contains('small'),true);
    P.wrap=0;await comes(P,view,S.decision+1);eq(h().classList.contains('small'),false);
    // from 860 pixels down there are none, and none is asked for the hand
    const narrow=server({decision:5,view,cards:CARDS,keys}),N=await page(narrow,true);await N.pass(2000);
    eq([N.$('.me .h').classList.contains('small'),N.$('.me .h').querySelectorAll('img'),[...narrow.got]],[true,[],[keys.Bear]]);
    // without pictures the hand is as before: a friend's page
    const Q=await page(server({decision:5,view,cards:CARDS}));
    eq([Q.$('.me .h').classList.contains('pics'),Q.$('.me .h').querySelectorAll('img')],[false,[]]);
    // a game that others play, with both hands shown, and a finished one
    const R=await page(server({people:undefined,person:false,frames:[boardOf([])],cards:CARDS,keys:{Mountain:'7'.repeat(32),Island:'8'.repeat(32)}}));await R.pass(2000);
    eq([R.$('#table').querySelectorAll('.h.pics'),R.$('#table').querySelectorAll('.h img')],[[],[]]);
    // once another game is started, the board that still stands is a finished game's: hands as today
    await P.press(P.$('#go'));await P.press(P.$('#hands'));await P.press(P.$('#hands'));
    eq([P.$('#table').querySelectorAll('.h.pics'),P.$('.me .h').querySelectorAll('img'),P.$('.me .h').querySelectorAll('.c').length],[[],[],3])},
});

// spec 078: sounds. The first frequency of a source says which sound it begins
const TUNES={500:'mine',1100:'theirs',220:'hurt',140:'life',660:'turn',523:'win',392:'lose'};
const heardOf=A=>A.played.filter(x=>TUNES[x[0]]).map(x=>TUNES[x[0]]),timed=A=>A.played.filter(x=>TUNES[x[0]]).map(x=>[TUNES[x[0]],Math.round((x[1]-A.played[0][1])*1000)]);
const cast=(who,card='Shock')=>`Add To Stack: ${who} cast ${card}`;
// only damage to a player says 'non-combat' (GameLogFormatter)
const hit=(to='Bear (10)')=>`Damage: Shock (30) deals 2 ${to.endsWith(')')?'':'non-combat '}damage to ${to}.`;
const logged=(log,life,more)=>{const f=boardOf([],[],Object.assign({log},more));if(life!==undefined)f.players[0].life=life;return f};
const gesture=P=>P.click(P.$('#title'));
// a live game someone watches, on a computer with sound, after a first click
const listening=async(more,first)=>{const A=speakers(),S=watched(first||logged([]),Object.assign({audio:A,store:keeps()},more));const P=await page(S);await gesture(P);return{A,S,P}};
// a seat of a person, who is Ada, with a question open
const seatedAt=async(more)=>{const v=ask('priority',[way('pass'),way('next')],{turn:1,cards:CARDS});v.you.life=v.them.life=20;v.you.battlefield=[];v.them.battlefield=[];
    const A=speakers(),S=server(Object.assign({audio:A,store:keeps(),decision:5,view:v,cards:CARDS,frames:[logged(['Turn: Turn 1 (Ada)'])]},more));const P=await page(S);await gesture(P);return{A,S,P}};
// the next picture, and the time for the opponent's moves in it to be shown one by one
const thenShown=async(P,f)=>{await push(P,f);await P.pass(8000)};
Object.assign(SCENARIOS,{
async soundOrder(){
    const{A,S,P}=await seatedAt();
    await thenShown(P,logged(['Turn: Turn 3 (Ada)',cast('Ada'),cast('Ben'),cast('Ben','Opt'),hit(),hit(),hit('Wall (11)'),hit()],undefined,{turn:3}));
    eq(timed(A),[['theirs',0],['hurt',150],['turn',300]]);
    // alone, a chime comes at once
    A.played=[];A.time=50;await thenShown(P,logged(['Turn: Turn 3 (Ada)'],undefined,{turn:3}));
    // the same kind within 200 milliseconds of the last one is left out, and mine and theirs are one kind
    A.played=[];A.time=100;await thenShown(P,logged([cast('Ben'),hit()]));eq(timed(A),[['theirs',0],['hurt',150]]);
    A.played=[];A.time=100.19;await thenShown(P,logged([cast('Ada'),hit('Ada')],19));eq(heardOf(A),[],'both left out');
    A.time=100.21;await thenShown(P,logged([hit()],19));eq(heardOf(A),[],'a hit within 200 of the last hit');
    await thenShown(P,logged([cast('Ada')],19));eq(heardOf(A),['mine'],'the spell is 210 after the last spell');
    // what is left out leaves no gap before what follows
    A.played=[];A.time=100.36;await thenShown(P,logged([cast('Ben'),hit()],19));eq(A.played.map(x=>[TUNES[x[0]],x[1]]),[['hurt',100.36]])},
async soundsPlayed(){
    // the page hands the sounds the two pictures and your name
    const{A,S,P}=await seatedAt();A.time=1;
    await push(P,logged([cast('Ada')]));eq(heardOf(A),['mine']);
    // a redraw of the same picture says nothing again
    A.played=[];A.time=2;await P.press(P.$('#hands'));await P.pass(1500);eq(heardOf(A),[]);
    // pictures that are passed over between two that are drawn are heard: what was cast and died in them
    A.time=3;S.frames.push(logged([cast('Ben')]),logged([hit()]),logged([]));await P.pass(4000);eq(heardOf(A),['theirs','hurt']);
    // a planeswalker is compared with the last picture that was drawn, and the lines of all between are read
    const walker=(lo,log)=>{const f=logged(log||[]);f.players[1].bf=[{i:9,n:'Jace Beleren',lo}];return f};
    const p=await listening({},walker(4));p.S.frames.push(walker(4,['Add To Stack: Ben activated Jace Beleren']),walker(3));await p.P.pass(3000);eq(heardOf(p.A),[],'its own ability, in a picture that was passed over');
    p.A.time=40;await push(p.P,walker(1));eq(heardOf(p.A),['hurt'],'a planeswalker is hit');
    // the last drawn picture, not the one before the newest: what changed lies before two pictures that are equal
    const l=await listening();l.S.frames.push(logged([],18),logged([],18));await l.P.pass(3000);eq(heardOf(l.A),['life'],'life in a picture that was passed over');
    const h=await listening({},walker(4));h.S.frames.push(walker(2),walker(2));await h.P.pass(3000);eq(heardOf(h.A),['hurt'],'loyalty in a picture that was passed over');
    // without a seat every spell is theirs and no turn has a sound. Less motion does not turn it off
    const w=await listening({still:true});await push(w.P,logged([cast('Ada'),'Turn: Turn 3 (Ada)']));eq(heardOf(w.A),['theirs'])},
async soundQuiet(){
    // the first picture
    const loud=logged([cast('Ben'),hit('Ada'),'Turn: Turn 3 (Ada)'],15);
    const f=await listening({},loud);await f.P.pass(2000);eq(heardOf(f.A),[],'the first picture');
    // a replay, stepped and running
    const frames=[logged([]),loud,logged([cast('Ada'),hit()]),logged([cast('Ben')])],R=speakers(),Q=await page(watched(frames[0],{live:false,frames,audio:R,store:keeps()}));await gesture(Q);
    for(const b of['#prev','#prev','#next','#next']){await Q.press(Q.$(b));R.time=(R.time||0)+1}
    await Q.press(Q.$('#prev'));await Q.press(Q.$('#prev'));await Q.press(Q.$('#prev'));await Q.press(Q.$('#play'));await Q.pass(4000);assert(+Q.$('#pos').value>0,'it runs');eq(heardOf(R),[],'replay');
    // looking back, back to the game, and what came meanwhile
    const{A,S,P}=await listening();await push(P,logged([cast('Ben')]));eq(heardOf(A),['theirs']);A.played=[];
    await P.pass(1000);await P.press(P.$('#prev'));await P.press(P.$('#next'));await P.press(P.$('#live'));eq(heardOf(A),[],'back and forth');
    await P.press(P.$('#prev'));S.frames.push(loud);await P.pass(1000);await P.press(P.$('#live'));eq(heardOf(A),[],'what came meanwhile');
    // after a lost connection, a jump
    S.down=true;await P.pass(2000);S.frames.push(logged([cast('Ben')]));S.down=false;await P.pass(2000);eq(heardOf(A),[],'after a loss');
    // another game
    Object.assign(S,{id:'g2',frames:[loud]});await P.pass(2000);eq(heardOf(A),[],'another game');
    await push(P,logged([cast('Ben')]));eq(heardOf(A),['theirs'],'and then it goes on');
    // skipped steps are a jump
    const k=await seatedAt();await k.P.press('Pass');
    k.S.frames.push(logged(['Turn: Turn 2 (Ben)'],18,{turn:2,active:'Ben',nlog:1}),logged(['Land: Ben played Mountain (20)'],18,{turn:2,active:'Ben',nlog:2}),logged([cast('Ben','Bear')],18,{turn:2,active:'Ben',nlog:3}));
    for(let i=0;i<300&&!k.P.names('#ch').includes('Skip');i++)await k.P.pass(10);
    await k.P.pass(450);assert(+k.P.$('#pos').value<+k.P.$('#pos').max,'stepping');const n=k.A.played.length;await k.P.press('Skip');await k.P.pass(2000);eq(k.A.played.length,n,'skipped');
    // before the first click or key nothing is made, and nothing is saved up
    for(const first of['click','key']){const B=speakers(),T=watched(logged([]),{audio:B,store:keeps()}),N=await page(T);
        await push(N,logged([cast('Ben')]));eq([B.made,heardOf(B)],[0,[]],'before');
        if(first=='key')await N.key('a');else await gesture(N);await N.pass(2000);eq([B.made,heardOf(B)],[1,[]],'nothing saved up');
        await gesture(N);await N.key('a');eq(B.made,1,'one for the page');
        await push(N,logged([cast('Ben')]));eq(heardOf(B),['theirs'],first)}
    // less motion does not turn sounds off
    const m=await listening({still:true});await push(m.P,logged([cast('Ben'),hit()]));eq(heardOf(m.A),['theirs','hurt'],'less motion');
    // with Sound off
    const o=await listening({store:keeps({sound:'off'})});await push(o.P,logged([cast('Ben'),hit()]));eq(heardOf(o.A),[])},
async soundButton(){
    const look=P=>{const b=P.$('#sound');return[b.hidden,b.textContent,b.getAttribute('aria-pressed')]};
    const store=keeps(),A=speakers(),S=watched(logged([]),{audio:A,store});const P=await page(S);
    eq(look(P),[false,'Sound on','true'],'on for who never chose');
    await P.press(P.$('#sound'));eq([look(P),store.all,heardOf(A)],[[false,'Sound off','false'],{sound:'off'},[]]);
    await push(P,logged([cast('Ben')]));eq(heardOf(A),[],'off at once');
    // loaded again, it is still off
    const B=speakers(),Q=await page(watched(logged([]),{audio:B,store}));eq(look(Q),[false,'Sound off','false']);
    // turned on, it plays the whoosh, also as the first click of the page
    await Q.press(Q.$('#sound'));eq([look(Q),store.all,B.made,heardOf(B)],[[false,'Sound on','true'],{sound:'on'},1,['mine']]);
    // also where the browser must first wake it
    const C=speakers({state:'suspended'}),R=await page(watched(logged([]),{audio:C,store:keeps({sound:'off'})}));await R.press(R.$('#sound'));eq(heardOf(C),['mine'],'woken');
    // without a place to keep it, the button works until the page is loaded again
    const deny=()=>{throw Error('denied')};
    for(const broken of[{getItem:deny,setItem:deny},undefined]){const D=speakers(),T=watched(logged([]),{audio:D,store:broken}),N=await page(T);
        eq(look(N),[false,'Sound on','true']);await N.press(N.$('#sound'));eq(look(N),[false,'Sound off','false']);await push(N,logged([cast('Ben')]));eq(heardOf(D),[]);
        await N.press(N.$('#sound'));eq(look(N),[false,'Sound on','true']);await push(N,logged([cast('Ben'),hit()]));assert(heardOf(D).includes('hurt'))}
    // only for who sees the game live: not in a saved game, also one picked from the list
    eq(look(await page(watched(logged([]),{audio:speakers(),live:false,hash:'#g1'})))[0],true,'a saved game');
    P.$('#pick').value='g1';P.$('#pick').onchange({target:P.$('#pick')});await P.pass(1000);eq(look(P)[0],true,'picked from the list');
    // a person and a friend have it too
    const k=await seatedAt();eq(look(k.P)[0],false);
    // a friend too, whose browser keeps the choice and nothing of the link
    const kept=keeps(),F=await page(friend('Ben',{audio:speakers(),store:kept,ready:true,frames:[logged([])]}));eq(look(F)[0],false,'a friend');
    await F.press(F.$('#sound'));eq(kept.all,{sound:'off'});await F.press(F.$('#sound'));eq(kept.all,{sound:'on'})},
async soundNoError(){
    const view=()=>{const v=V('land');v.hand=[{id:1,name:'Mountain'}];return v};
    // no AudioContext: no button. One that throws, refuses, breaks or cannot make a sound: the page works
    for(const audio of[undefined,speakers({throws:true}),speakers({state:'suspended',refuses:true}),speakers({state:'suspended',breaks:true}),speakers({mute:true})]){
        const S=server({decision:5,view:view(),audio,store:keeps(),frames:[logged([])]}),P=await page(S),what=JSON.stringify(audio);
        eq(P.$('#sound').hidden,!audio,what);await gesture(P);await P.key('a');
        if(audio){await P.press(P.$('#sound'));await P.press(P.$('#sound'))}
        S.frames.push(logged([cast('Ben'),hit('Ada'),'Turn: Turn 3 (Ada)'],12,{turn:3}));await P.pass(5000);eq(+P.$('#pos').max,1,what);
        await P.press('Pass');eq(P.posts(),[{as:'Ada',game:'g1',decision:5,answer:'pass'}],what);
        if(audio)eq(audio.played,[],what)}},
async soundRequests(){
    const{A,S,P}=await listening();await push(P,logged([cast('Ada'),hit()]));A.time=9;await push(P,logged([hit('Ada')],10));await P.press(P.$('#sound'));await P.press(P.$('#sound'));
    eq([...new Set(S.all.map(x=>x[0].split('?')[0]))].sort(),['/game','/games','/options']);eq(heardOf(A).slice(0,3),['theirs','hurt','life'])}});
// spec 075: what a card wears, what it is now, and the windows of the piles. `now` and the stack are as Duel writes them
const COPY={as:'Emeritus of Ideation',type:'Creature - Human Wizard Spider Hero',
    text:'Flying, ward {2}\\nThis creature enters prepared.\\nWhenever this creature attacks, you may exile eight cards from your graveyard. If you do, this creature becomes prepared.'};
const SPELL={type:'Instant',text:'Target player draws three cards.'},SPIDER='Superior Spider-Man';
const KNOWN=Object.assign({},CARDS,{[SPIDER]:{cost:'{2}{U}{B}',type:'Legendary Creature - Spider Human Hero',text:'Mind Swap \u2014 You may have CARDNAME enter as a copy.'},
    'Ethereal Armor':{cost:'{W}',type:'Enchantment - Aura',text:'Enchant creature'}});
const WARD='Ward {2} (Whenever this permanent becomes the target of a spell or ability an opponent controls, counter it unless that player pays {2}.) [Source: Shock (3), Target: Emeritus of Ideation (4)]';
const lines=e=>e.querySelectorAll('.worn').map(x=>x.textContent),boxed=P=>P.$('#tip').style.display=='none'?'':P.$('#tip').textContent;
const onBoard=(P,name,where)=>P.$(where||'#table').querySelectorAll('.field .c').filter(e=>e.dataset.n==name);
const focused=async(P,e)=>{e.focus();for(const f of P.ins)f({target:e});await settle()};
Object.assign(SCENARIOS,{
async auraOnCreature(){
    const on=(id,name,to)=>({id,name,zone:'Battlefield',attachedTo:to});
    const view=ask('card',[['#0',11],['#1',21],['#2',10]].map(([id,n])=>({id,kind:'card',label:id,card:{id:n,name:{11:'Ethereal Armor',21:'Pacifism',10:'Bear'}[n],zone:'Battlefield',mine:n!=21,creature:n==10}})),{cards:KNOWN});
    view.you.battlefield=[bear(10,'Bear',{counters:{P1P1:1}}),on(11,'Ethereal Armor',10),on(12,'Short Sword'),on(13,'Spirit Link',11),
        {id:14,name:'Forest',land:true,zone:'Battlefield'},on(15,'Wild Growth',14)];
    view.them.battlefield=[on(21,'Pacifism',10)];view.you.life=view.them.life=20;
    const S=server({decision:5,view,cards:KNOWN});const P=await page(S);
    const host=onBoard(P,'Bear')[0];
    // a card on a card stands below the one it is on, and the other player's name comes after theirs
    eq(lines(host),['Ethereal Armor','Spirit Link',"Ben's Pacifism"]);
    eq(host.children.map(e=>e.className).filter(c=>c!='n'),['f','worn can','worn','worn can'],'its own marks first');
    for(const name of['Ethereal Armor','Spirit Link','Pacifism'])eq(onBoard(P,name),[],name+' has no card of its own');
    eq(onBoard(P,'Short Sword').length,1,'that nobody wears');
    const growth=onBoard(P,'Wild Growth')[0];assert(growth.textContent.includes('on Forest'),growth.textContent);
    const[armor,link,pacifism]=host.querySelectorAll('.worn');
    await pointAt(P,armor);eq(boxed(P).includes('Enchant creature'),true,boxed(P));assert(boxed(P).includes('Attached to Bear'),boxed(P));
    await P.key('Escape');await focused(P,pacifism);eq(boxed(P).startsWith('Pacifism'),true,boxed(P));
    for(const f of P.outs)f({target:pacifism});await settle();eq(boxed(P),'','gone with the focus');
    eq([link.getAttribute('tabindex'),link.getAttribute('role')],['0',null],'reached with Tab, though nothing can be done with it');
    eq([armor.getAttribute('role'),armor.getAttribute('tabindex'),host.getAttribute('role')],['button','0','button']);
    // the click on a line is the line's alone, though the card under it may be clicked too
    await P.pass(600);
    host.onclick({target:armor,detail:1});await settle();eq(S.posts,[],'not the creature');
    await P.type(host,'Enter');assert(S.posts.length==1&&S.posts[0][1].answer=='#2','the creature is chosen on its card');
    S.posts=[];await comes(P,view,6);await P.pass(600);
    const under=onBoard(P,'Bear')[0],line=under.querySelectorAll('.worn')[2],bubbles=under.onclick;
    // as a browser does: the line first, and then the card under it
    line.onclick({target:line,detail:1});bubbles({target:line,detail:1});await settle();
    eq(S.posts.map(x=>x[1].answer),['#1'],'the line was chosen');
    // Enter that bubbles from a line without a choice leaves the card alone
    S.posts=[];await comes(P,view,7);await P.pass(600);
    const card=onBoard(P,'Bear')[0];card.onkeydown({key:'Enter',target:card.querySelectorAll('.worn')[1],preventDefault(){},stopPropagation(){}});await settle();eq(S.posts,[]);
    // the line keeps the focus over a new drawing
    const again=card.querySelectorAll('.worn')[1];again.focus();
    S.frames.push(picture({nlog:1,log:['x']}));await P.pass(1000);
    eq([P.document.activeElement.textContent,P.document.activeElement!==again],['Spirit Link',true],'a line with no choice');
    // three are all shown, also where none can be chosen
    const three=JSON.parse(JSON.stringify(view));three.question.choices=[];
    const E=await page(server({decision:5,view:three,cards:KNOWN}));
    eq(lines(onBoard(E,'Bear')[0]),['Ethereal Armor','Spirit Link',"Ben's Pacifism"]);
    // four are two and a count
    const four=JSON.parse(JSON.stringify(view));four.question.choices=[];four.you.battlefield.push(on(16,'Holy Strength',10));
    const F=await page(server({decision:5,view:four,cards:KNOWN}));
    eq(lines(onBoard(F,'Bear')[0]),['Ethereal Armor','Spirit Link','and 2 more']);
    // more than three become two and a count, which names the others
    const many=JSON.parse(JSON.stringify(view));many.question.choices=[];many.you.battlefield.push(on(16,'Holy Strength',10),on(17,'Rancor',10));
    const M=await page(server({decision:5,view:many,cards:KNOWN}));
    eq(lines(onBoard(M,'Bear')[0]),['Ethereal Armor','Spirit Link','and 3 more']);
    const more=onBoard(M,'Bear')[0].querySelectorAll('.worn')[2];await pointAt(M,more);
    assert(boxed(M).includes("Holy Strength\nRancor\nBen's Pacifism"),boxed(M));
    await M.key('Escape');await focused(M,more);assert(boxed(M).includes('Rancor'),'and under the focus');
    // one of those that would go can be chosen: then all are shown
    many.question.choices=view.question.choices;const N=await page(server({decision:5,view:many,cards:KNOWN}));
    eq(lines(onBoard(N,'Bear')[0]).length,5);
    // an Aura that enters drops in with its gold edge around its line, and the name is cut short inside it
    const before=boardOf([{i:1,n:'Bear',pt:'2/2'}]),after=boardOf([{i:1,n:'Bear',pt:'3/3'},{i:2,n:'Ethereal Armor',on:1}]);after.nlog=1;after.log=['x'];
    const W=await page(watched(before,{cards:KNOWN}));await push(W,after);
    const worn=onBoard(W,'Bear')[0].querySelector('.worn');
    eq(worn.getAttribute('tabindex'),'0','with no question open');
    eq([worn.classList.contains('fx-in'),worn.children.map(e=>[e.tagName,e.textContent])],[true,[['BDI','Ethereal Armor']]]);
    // the line that counts the folded ones too, which no question ever marks
    const worns=JSON.parse(JSON.stringify(after));worns.nlog=2;worns.log=['x','y'];for(const i of[3,4,5])worns.players[0].bf.push({i,n:'Ethereal Armor',on:1});
    await push(W,worns);eq(onBoard(W,'Bear')[0].querySelectorAll('.worn').map(e=>[e.textContent,e.getAttribute('tabindex')]),[['Ethereal Armor','0'],['Ethereal Armor','0'],['and 2 more','0']]);},
async copyBox(){
    const f=boardOf([{i:6,n:SPIDER,pt:'4/4',now:COPY},{i:8,n:SPIDER,pt:'4/4',now:Object.assign({},COPY,{as:''})}]);
    f.players[0].ex=[{i:7,n:SPIDER,now:Object.assign({as:''},SPELL)}];
    const P=await page(watched(f,{cards:KNOWN}));
    const[copy,unnamed]=onBoard(P,SPIDER);
    assert(copy.textContent.includes('copy of Emeritus of Ideation'),copy.textContent);
    assert(!unnamed.textContent.includes('copy'),unnamed.textContent);
    const box=async e=>{await pointAt(P,e);return P.$('#tip').children.map(x=>x.textContent)};
    const now=COPY.text.replace(/\\n/g,'\n'),printed='Mind Swap \u2014 You may have '+SPIDER+' enter as a copy.';
    eq(await box(copy),[SPIDER+'  {2}{U}{B}',COPY.type,now,'Now a copy of Emeritus of Ideation. Printed: ',printed]);
    eq((await box(unnamed)).slice(-2),['Now a copy. Printed: ',printed]);
    // a prepared spell that is offered from exile says what it is, and has its own text and no one else's cost
    const view=ask('priority',[{id:'#0',kind:'cast',label:'#0',card:{id:7,name:SPIDER,zone:'Exile',mine:true}}],{cards:KNOWN});
    view.you.exile=[{id:7,name:SPIDER,zone:'Exile',now:SPELL}];view.you.life=view.them.life=20;
    const Q=await page(server({decision:5,view,cards:KNOWN}));
    const spell=Q.$('.me .h').children.find(e=>e.dataset.n==SPIDER);
    assert(spell.textContent.includes('prepared spell'),spell.textContent);assert(!spell.textContent.includes('{2}'),spell.textContent);
    await pointAt(Q,spell);eq(Q.$('#tip').children.map(x=>x.textContent).slice(0,3),[SPIDER,'Instant',SPELL.text]);
    assert(!boxed(Q).includes('Printed'),boxed(Q));
    // copied lands of one name lie apart where they are not alike
    const land=(i,text)=>({i,n:'Mountain',l:1,now:{as:'',type:'Land',text}});
    const L=await page(watched(boardOf([land(1,'One.'),land(2,'One.'),land(3,'Two.')]),{cards:KNOWN}));
    eq(L.$('#table').querySelectorAll('.field .ld').map(e=>e.textContent),['2Mountain','Mountain'])},
async pileWindow(){
    const f=boardOf([]);f.players[0].gy=[{i:1,n:'Shock'},{i:2,n:'Ethereal Armor'}];
    f.players[0].ex=[{i:3,n:'Elk'},{i:0,n:''},{i:7,n:SPIDER,now:Object.assign({as:''},SPELL)}];
    f.players[1].ex=[{i:4,n:'Ox'}];
    const long='Text of Shock. '.repeat(40),cards=Object.assign({},KNOWN,{Shock:{cost:'{R}',type:'Instant',text:long+'\\nThe end.'}});
    const keys={Shock:'1'.repeat(32),Elk:'2'.repeat(32)};
    const S=watched(f,{cards,keys});const P=await page(S);await P.pass(2000);
    const button=(who,pile)=>P.$('#table').querySelectorAll('.pile').find(e=>e.dataset.side==who&&e.dataset.pile==pile);
    const rows=()=>P.$('#rows').children.map(r=>r.children.filter(e=>e.tagName!='IMG').flatMap(w=>w.children.length?w.children.map(x=>x.textContent):[w.textContent]));
    eq(S.got||[],[],'nothing is asked for a pile that is shut');
    await P.click(button('Ada','gy'));
    eq([P.$('#heap').open,P.$('#ht').textContent],[true,"Ada's graveyard, newest first"]);
    eq(rows(),[['Ethereal Armor  {W}','Enchantment - Aura','Enchant creature'],['Shock  {R}','Instant',long+'\nThe end.']]);
    await P.pass(2000);eq(S.got,[keys.Shock]);eq(P.$('#rows').children[1].children[0].tagName,'IMG');
    await P.click(P.$('#shut'));eq(P.$('#heap').open,false,'its button');
    await P.click(button('Ada','ex'));eq(P.$('#ht').textContent,"Ada's exile, newest first");
    eq(rows(),[[SPIDER,'Instant \u00b7 prepared spell',SPELL.text],['A face-down card'],['Elk  {R}','Creature','Text of Elk']]);
    eq(P.$('#rows').children[1].children.length,1,'no picture for what lies face down');
    await P.click(P.$('#heap'));eq(P.$('#heap').open,false,'a click beside it');
    // the other player's, and an empty one
    await P.click(button('Ben','ex'));eq([P.$('#ht').textContent,rows()[0][0]],["Ben's exile, newest first",'Ox  {R}']);
    await P.key('Escape');eq(P.$('#heap').open,false,'Esc');
    await P.click(button('Ben','gy'));eq(P.$('#rows').textContent,'There is nothing here.');
    // it follows the picture on screen
    const g=JSON.parse(JSON.stringify(f));g.players[1].gy=[{i:9,n:'Bear'}];g.nlog=1;g.log=['x'];
    S.frames.push(g);await P.pass(1000);eq(rows()[0][0],'Bear  {R}');
    await P.click(P.$('#prev'));eq(P.$('#rows').textContent,'There is nothing here.','the picture before');
    // another game shuts it
    Object.assign(S,{id:'g2',frames:[picture()]});await P.pass(2000);eq(P.$('#heap').open,false,'another game');
    // a pile opens at its top, whatever was scrolled before; drawn again while open, it stays where it is
    const Y=watched(f,{cards}),Q=await page(Y),box=Q.$('#heap>div'),open=async(who,pile)=>Q.click(Q.$('#table').querySelectorAll('.pile').find(e=>e.dataset.side==who&&e.dataset.pile==pile));
    for(const[who,pile]of[['Ada','gy'],['Ada','gy'],['Ben','ex']]){await open(who,pile);eq(box.scrollTop||0,0,who+' '+pile);box.scrollTop=300;await Q.click(Q.$('#shut'))}
    await open('Ada','gy');box.scrollTop=120;const h=JSON.parse(JSON.stringify(f));h.players[0].gy.push({i:9,n:'Bear'});h.nlog=1;h.log=['x'];
    Y.frames.push(h);await Q.pass(1000);eq([Q.$('#rows').children.length,box.scrollTop],[3,120],'drawn again');
    // a window shut before its pictures came asks for none of them
    const Z=watched(f,{cards,keys}),shut=await page(Z);await shut.pass(2000);
    await shut.click(shut.$('.me .bar').querySelectorAll('.pile')[0]);await shut.click(shut.$('#shut'));await shut.pass(3000);
    eq(Z.got||[],[]);
    // a card that has no text yet has its name alone
    const bare=await page(watched(f,{cards:{}}));await bare.click(bare.$('.me .bar').querySelectorAll('.pile')[0]);
    eq(bare.$('#rows').children[0].textContent,'Ethereal Armor')},
async olderReplay(){
    const f=boardOf([{i:1,n:'Bear',pt:'2/2',c:'P1P1'},{i:2,n:'Ethereal Armor'},{i:3,n:'Mountain',l:1}]);
    f.players[0].gy=[{i:4,n:'Shock'}];f.stack=[{n:'Shock',by:'Ben',d:WARD}];
    const P=await page(watched(f,{cards:CARDS,live:false,hash:'#g1'}));
    eq(P.$('#table').querySelectorAll('.field .c,.field .ld').map(e=>e.textContent),['Bear1 +1/\u2060+12/2','Ethereal Armor','Mountain']);
    eq([P.$('#table').querySelectorAll('.worn').length,P.$('#mid').querySelectorAll('.ward').length],[0,0]);
    assert(!P.$('#table').textContent.includes('copy'));
    eq(P.$('.me .bar').querySelectorAll('.pile').map(e=>e.textContent),['graveyard 1']);
    await pointAt(P,onBoard(P,'Bear')[0]);eq(P.$('#tip').children.map(x=>x.textContent),['Bear  {R}','Creature','Text of Bear'])},
async pileBesideQuestion(){
    const view=attackers([own(1,'Ox'),own(2,'Bear')]);view.you.graveyard=[{id:30,name:'Shock'}];
    const S=server({decision:5,view,cards:CARDS});const P=await page(S);await P.pass(600);
    await P.click(onBoard(P,'Ox')[0]);
    const marked=()=>[P.pressed(),P.names('#ch'),P.q()],before=marked();eq(before[0],['Ox']);
    const button=()=>P.$('.me .bar').querySelectorAll('.pile')[0];
    eq([button().tagName,button().type],['BUTTON','button']);
    // Enter on a button is its click: nothing on the page takes the key away from it
    button().focus();eq(await P.key('Enter',false,button()),false);
    await P.click(button());eq([P.$('#heap').open,P.document.activeElement===P.$('#shut')],[true,true]);
    await P.key(' ',false,P.$('#shut'));eq(P.$('#play').textContent,'Pause','the game is not paused from the window');
    eq(await P.key('Escape'),true);eq([P.$('#heap').open,P.document.activeElement===button()],[false,true]);
    eq([marked(),S.posts],[before,[]]);
    // drawn anew under the window: the focus goes to the number as it is now
    await P.click(button());S.frames.push(picture({nlog:1,log:['x']}));const old=button();await P.pass(1000);assert(button()!==old);
    await P.click(P.$('#shut'));assert(P.document.activeElement===button(),'the new button');
    eq([marked(),S.posts],[before,[]]);
    // the arrow keys pressed in the window move neither the picture nor the marks
    S.posts=[];await comes(P,view,6);await P.pass(600);await P.click(onBoard(P,'Ox')[0]);const now=[marked(),P.$('#pos').value];eq(now[0][0],['Ox']);
    await P.click(button());await P.key('ArrowLeft',false,P.$('#shut'));await P.key('ArrowRight',false,P.$('#shut'));await P.click(P.$('#shut'));
    eq([marked(),P.$('#pos').value],now)},
async wardNote(){
    const note=P=>P.$('#mid').querySelectorAll('.ward').map(e=>e.textContent);
    const ward=(by,d)=>({card:4,name:'Emeritus of Ideation',by,text:d||WARD}),shock={card:3,name:'Shock',by:'Ada',text:'Shock (3) - Shock (3) deals 2 damage to Emeritus of Ideation (4).'};
    const asked=stack=>{const v=ask('priority',[],{stack,cards:CARDS});v.you.life=v.them.life=20;return v};
    const KEEP='Ward: keep {2} ready. You are asked to pay when this resolves.';
    const S=server({decision:5,view:asked([ward('Ben'),shock]),cards:CARDS});const P=await page(S);
    eq(note(P),[KEEP]);
    await comes(P,asked([ward('Ben','Ward {1}{U} (x)'),ward('Ben'),shock]),6);eq(note(P),['Ward: keep {1}{U} ready. You are asked to pay when this resolves.'],'once, for the top one');
    await comes(P,asked([ward('Ben','Ward\u2014Pay 3 life. (Whenever this permanent becomes the target.)')]),7);eq(note(P),['Ward: you are asked to pay when this resolves.']);
    await comes(P,asked([ward('Ben','Ward Waterbend {4} (Whenever this permanent becomes the target of a spell or ability an opponent controls, counter it unless that player pays Waterbend {4}.)')]),8);
    eq(note(P),['Ward: you are asked to pay when this resolves.'],'waterbend');
    await comes(P,asked([ward('Ada'),shock]),9);eq(note(P),[],'your own ward');
    await comes(P,asked([shock]),10);eq(note(P),[]);
    // a friend's page has it too
    const F=await page(friend('Ben',{ready:true,cards:CARDS,decision:5,view:asked([ward('Ada'),shock]),frames:[picture()]}));eq(note(F),[KEEP],'a friend');
    // nor your own game once it is over, though its last picture has the ward
    const last=picture({nlog:1,log:['x']});last.stack=[{n:'Emeritus of Ideation',by:'Ben',d:WARD}];
    const O=server({decision:5,view:asked([ward('Ben')]),cards:CARDS});const Q=await page(O);eq(note(Q),[KEEP]);
    O.frames.push(last);Object.assign(O,{live:false,result:'Ben wins on turn 1',decision:0});await Q.pass(10000);
    eq([Q.$('#mid').querySelectorAll('.st').length,note(Q)],[1,[]],'over');
    // and a replay does not
    const f=picture();f.stack=[{n:'Emeritus of Ideation',by:'Ben',d:WARD}];
    const R=await page(watched(f,{cards:CARDS,live:false,hash:'#g1'}));eq([R.$('#mid').querySelectorAll('.st').length,note(R)],[1,[]])}});
// the coach (spec 067). In a block, so that its names meet no others
{
const NOBODY='Nobody has measured it.';
const tip=(state,more)=>Object.assign({state,model:state=='off'?'':'google/gemma-3-4b',measured:state=='off'?'':NOBODY,decision:0,picks:[],why:'',problem:''},more);
const coached=more=>server(Object.assign({decision:5,view:V('land'),canCoach:true,models:['google/gemma-3-4b','qwen'],coach:tip('idle')},more));
const line=P=>P.$('#advice').children[0].textContent,below=P=>P.$('#advice').children[1].textContent;
const sel=P=>P.$('#coaching'),hasSelect=P=>!sel(P).parentNode.hidden;
const pickCoach=async(P,v)=>{sel(P).value=v;sel(P).onchange();await settle()};
const marks=P=>P.$('#moves').querySelectorAll('button').filter(b=>b.querySelector('.coach')).map(b=>[P.words(b),b.querySelector('.coach').textContent]);
// the next answer of the server with this advice
const advise=async(P,c)=>{P.S.coach=c;await P.pass(600)};
Object.assign(SCENARIOS,{
async coachMenu(){
    const S=server({id:'',people:null,frames:[],running:false,canCoach:true,friends:true,models:['google/gemma-3-4b'],formats:FORMAT_DECKS});
    const P=await page(S),c=P.$('#coach'),there=()=>!c.parentNode.hidden;
    const seats=(a,b)=>{for(const[x,v]of[['#ada',a],['#ben',b]]){P.$(x).value=v;P.$(x).onchange()}};
    const start=async()=>{await P.press(P.$('#go'));return S.posts.at(-1)[1].coach};
    const again=async()=>{await P.press(P.$('#new'));await P.pass(100)};
    eq([P.$('#menu').open,there()],[true,true],'me against Forge');
    seats('me','ai');
    eq([there(),c.value,c.children.map(o=>[o.value,o.textContent])],[true,'',[['','Off'],['local:google/gemma-3-4b','google/gemma-3-4b']]]);
    eq(await start(),'');
    await again();P.$('#format').value='';P.$('#format').onchange();seats('me','ai');c.value='local:google/gemma-3-4b';eq(await start(),'local:google/gemma-3-4b');
    // Off each time the menu opens
    await again();seats('me','ai');eq(c.value,'');
    for(const[a,b,yes]of[['ai','me',true],['me','local:google/gemma-3-4b',true],['me','me',false],['me','friend',false],['ai','ai',false]]){
        seats(a,b);eq(there(),yes,a+' '+b)}
    seats('me','ai');c.value='local:google/gemma-3-4b';seats('me','me');eq(await start(),'','what is hidden');
    await again();seats('me','ai');c.value='local:google/gemma-3-4b';P.$('#format').value='brawl';P.$('#format').onchange();seats('me','ai');
    eq(there(),false,'a format with a commander');eq(await start(),'');
    for(const more of[{canCoach:false},{models:[]}]){
        const N=server(Object.assign({id:'',people:null,frames:[],running:false,canCoach:true,models:['m']},more));const Q=await page(N);
        Q.$('#ada').value='me';Q.$('#ada').onchange();eq(Q.$('#coach').parentNode.hidden,true,JSON.stringify(more))}
    // Off too when the menu opens of itself, because a game did not start
    await again();P.$('#format').value='';P.$('#format').onchange();seats('me','ai');c.value='local:google/gemma-3-4b';eq(await start(),'local:google/gemma-3-4b');
    c.value='local:google/gemma-3-4b';Object.assign(S,{error:'The game did not start.',running:false});await P.pass(2000);
    eq([P.$('#menu').open,c.value],[true,''])},
async coachNextGame(){
    const S=coached({coach:tip('ready',{decision:5,picks:['pass'],why:'old'})});const P=await page(S);
    eq(shownCoach(P),['#coaching','#advice','mark']);
    await P.press(P.$('#new'));await P.pass(100);P.$('#ada').value='me';P.$('#ben').value='ai';await P.press(P.$('#go'));
    // the old game is still what the server tells of, and nothing of its coach is left
    eq([shownCoach(P).filter(x=>x!='#coach'),marks(P)],[[],[]]);
    await P.pass(1000);eq(shownCoach(P).filter(x=>x!='#coach'),[])},
// a change that waits for another is for the game it was made in, and so is a refusal
async coachLate(){
    const M='local:google/gemma-3-4b';
    let S=coached({coach:tip('off')}),P=await page(S),free,next;
    S.hold=new Promise(r=>free=r);await pickCoach(P,M);await pickCoach(P,'');
    S.id='g2';await P.pass(2000);S.hold=null;free();await settle();
    eq(S.posts.map(x=>x[1].game),['g1','g1']);
    S=coached({coach:tip('off')});P=await page(S);
    S.hold=new Promise(r=>free=r);await pickCoach(P,M);
    S.id='g2';await P.pass(2000);S.refuse='No coach.';S.hold=null;free();await settle();await P.pass(1000);
    eq(P.$('#told').textContent,'');
    // the refusal of an older choice leaves a newer one standing
    S=coached({coach:tip('off')});P=await page(S);
    S.hold=new Promise(r=>free=r);await pickCoach(P,M);await pickCoach(P,'local:qwen');
    S.hold=new Promise(r=>next=r);S.refuse='No coach.';free();await settle();
    eq([S.posts.length,sel(P).value],[2,'local:qwen']);
    // and it goes when a later choice is taken
    eq(P.$('#told').textContent,'No coach.');S.refuse='';S.hold=null;next();await settle();await P.pass(1000);
    eq(P.$('#told').textContent,'')},
async coachOnAndOff(){
    const S=coached({coach:tip('off')});const P=await page(S),pick=sel(P),M='local:google/gemma-3-4b';
    eq([hasSelect(P),pick.value,pick.children.map(o=>o.textContent),P.$('#advice').hidden,P.$('#ask').classList.contains('coached')],[true,'',['Off','google/gemma-3-4b','qwen'],true,false]);
    await pickCoach(P,M);eq(S.posts,[['/coach',{as:'Ada',game:'g1',model:M}]]);
    await advise(P,tip('loading'));eq([pick.value,P.$('#ask').classList.contains('coached')],[M,true]);
    await pickCoach(P,'');eq(P.posts().at(-1),{as:'Ada',game:'g1',model:''});eq(S.posts.length,2);
    await advise(P,tip('off'));eq([pick.value,P.$('#advice').hidden],['',true]);
    // a refusal is shown, and the select goes back to what is on
    S.refuse='That coach is not available. Check that its model server is running.';
    await pickCoach(P,'local:qwen');await P.pass(1000);
    eq([pick.value,P.$('#told').textContent],['',S.refuse]);
    // on and then off while the first is slow: the second waits for it, so it cannot lose
    S.refuse='';let free;S.hold=new Promise(r=>free=r);const had=S.posts.length;
    await pickCoach(P,M);await pickCoach(P,'');eq([S.posts.length-had,pick.value],[1,'']);
    await advise(P,tip('loading'));eq(pick.value,'','what was chosen last');
    S.hold=null;free();await settle();eq(P.posts().slice(had).map(p=>p.model),[M,'']);
    await advise(P,tip('off'));eq(pick.value,'');
    // and what another tab chooses shows here too
    await pickCoach(P,M);await advise(P,tip('loading'));eq(pick.value,M);
    await advise(P,tip('idle',{model:'qwen'}));eq(pick.value,'local:qwen');
    await advise(P,tip('off'));eq(pick.value,'');
    // the focus does not go with the advice that is read
    await advise(P,tip('idle'));P.$('#advice').focus();await advise(P,tip('off'));assert(P.document.activeElement===pick);
    // it keeps the focus when a question comes, and works while an answer is on its way
    pick.focus();await comes(P,V('ok'),6);assert(P.document.activeElement===pick);
    S.hold=new Promise(r=>free=r);await P.press('Let it resolve');const n=S.posts.length;
    assert(!pick.disabled);pick.value=M;pick.onchange();await settle();S.hold=null;free();await settle();eq(S.posts.length,n+1);
    // the list is asked for with the focus
    await advise(P,tip('off'));S.models=['google/gemma-3-4b','qwen','new'];const asked=S.all.filter(a=>a[0]=='/options').length;
    await pick.onfocus();await settle();eq([S.all.filter(a=>a[0]=='/options').length,pick.children.length],[asked+1,4]);
    // over, and nothing of it is left
    await advise(P,tip('idle'));P.$('#advice').focus();
    Object.assign(S,{live:false,result:'Ben wins on turn 1'});await P.pass(2000);
    eq([shownCoach(P),P.document.activeElement===P.$('#ask')],[[],true]);
    // a friend and a watcher see none, whatever the server sends
    const F=friend('Ben',{ready:true,decision:5,view:V('land'),coach:tip('ready',{decision:5,picks:[],why:'secret'})});const Q=await page(F);
    eq(Q.q(),'Your first main phase.');eq(shownCoach(Q),[]);assert(!Q.$('#ask').textContent.includes('secret'));
    const W=await page(server({people:['Ada','Ben'],canCoach:true,models:['m'],tellsAll:true,
        coach:tip('ready',{decision:5,picks:[],why:'secret'}),decision:5,view:V('land')}));
    await W.pass(1000);eq(shownCoach(W),[]);assert(!W.$('#ask').textContent.includes('secret'))},
async coachSays(){
    const S=coached();const P=await page(S),name='google/gemma-3-4b';
    for(const[c,text]of[[tip('loading'),`Coach ${name} is loading. You can play on.`],[tip('idle'),`Coach ${name} is on.`],
        [tip('thinking',{decision:5}),`Coach ${name} is thinking. You can answer now.`],
        [tip('ready',{decision:5,picks:['#0'],why:'You need the mana.'}),`Coach ${name} suggests: Play Mountain\nYou need the mana.`],
        [tip('failed',{decision:5,problem:'The coach took too long.'}),`No advice from coach ${name}: The coach took too long.`],
        [tip('failed',{problem:'The model could not be loaded.'}),`No advice from coach ${name}: The model could not be loaded.`]]){
        await advise(P,c);eq([line(P),below(P),P.$('#advice').hidden],[text,NOBODY,false],c.state)}
    // written when it changes and not at each poll, so a screen reader tells it once
    await advise(P,tip('ready',{decision:5,picks:['#0'],why:'Once.'}));
    let writes=0;const said=P.$('#advice').children[0];let now=said.textContent;
    Object.defineProperty(said,'textContent',{configurable:true,get:()=>now,set:x=>{writes++;now=x}});
    await P.pass(5000);eq(writes,0);delete said.textContent;said.textContent=now;
    await advise(P,tip('off'));eq([P.$('#advice').hidden,line(P),below(P)],[true,'','']);
    // hidden with the choices while looking back, and the strip keeps its room
    await advise(P,tip('idle'));S.frames.push(picture({at:1,nlog:1}));await P.pass(1000);await P.press(P.$('#prev'));
    eq([P.$('#advice').style.visibility,P.$('#ask').classList.contains('coached')],['hidden',true]);
    await P.press(P.$('#live'));eq(P.$('#advice').style.visibility,'');
    // and during the other player's moves one by one
    S.frames.push(picture({at:2,nlog:2,log:['Land: Ben played Swamp (3)']}));await P.until('Ben played Swamp');
    eq(P.$('#advice').style.visibility,'hidden')},
// spec 085, AC-1
async coachTrigger(){
    // the coach answers as the table wants it: what it says and marks is turned round too
    const C=coached({store:keeps({triggers:'own'})});const Q=await page(C);
    await comes(Q,triggers(3),6,{coach:tip('idle')});await advise(Q,tip('ready',{decision:6,picks:['#2','#0','#1']}));
    eq(marks(Q),[['Ox: Draw.','Coach: 2nd'],['Ox: Ping.','Coach: 1st'],['Ox: Gain.','Coach: 3rd']]);
    eq(line(Q),'Coach google/gemma-3-4b suggests: Ox: Ping.; Ox: Draw.; Ox: Gain.');
    for(const t of['Ping.','Draw.'])await Q.press(Q.buttons('#ch').find(b=>Q.words(b)=='Ox: '+t));
    await Q.press('Done');eq(Q.posts()[0].answer,'#2;#0;#1','as the coach said')},
async coachMarks(){
    const S=coached({view:V('land'),store:keeps({triggers:'own'})});const P=await page(S);
    const one=async(view,picks,decision)=>{await comes(P,view,decision,{coach:tip('idle')});await advise(P,tip('ready',{decision,picks}));return[marks(P),line(P).split(': ').slice(1).join(': ')]};
    eq(await one(V('land'),['#0'],6),[[['Play Mountain ×5','Coach']],'Play Mountain']);
    eq(await one(V('land'),['pass'],7),[[['Pass','Coach']],'Pass']);
    assert(P.button('Pass').classList.contains('advised')&&!P.button('End turn').classList.contains('advised'));
    const many=ask('choose',[1,2,3].map(i=>({id:'#'+i,kind:'card',card:{id:i,name:'Bear',zone:'Library',mine:true}})).concat({id:'#4',kind:'card',card:{id:4,name:'Ox',zone:'Library',mine:true}}));
    Object.assign(many.question,{min:0,max:3});
    eq(await one(many,['#1','#4'],8),[[['Bear, yours, in the library ×3','Coach'],['','Coach']],'Bear, yours, in the library; Ox, yours, in the library']);
    eq(await one(many,['#3','#1'],9),[[['Bear, yours, in the library ×3','Coach: 2']],'Bear, yours, in the library ×2']);
    // picked by the person, the mark and the number of picks stay apart
    await P.press(P.buttons('#ch').find(b=>P.words(b).startsWith('Bear')));
    eq(marks(P),[['Bear, yours, in the library, 1 of 3 picked','Coach: 2']]);
    const order=V('order'),words=(await one(order,['#1','#0'],10));
    eq(words[0].map(m=>m[1]),['Coach: 1st','Coach: 2nd']);eq(words[1].split('; ').map(x=>x.slice(0,6)),['Impact','Nova H']);
    const attack=ask('attack',[creature('#0',1,'Bear'),creature('#1',2,'Ox')],{phase:'COMBAT_DECLARE_ATTACKERS'});
    Object.assign(attack.question,{min:0,max:2});
    eq(await one(attack,['#1'],11),[[['Ox 2/2 attacks Ben','Coach']],'Ox 2/2 attacks Ben']);
    eq(await one(attack,[],12),[[['No attack','Coach']],'No attack']);
    const block=ask('block',[{id:'#0',kind:'block',label:'b',other:8,card:{id:1,name:'Wall',mine:true,creature:true,toughness:4,zone:'Battlefield'}}],{them:{name:'Ben',battlefield:[{id:8,name:'Goblin',creature:true,power:1,toughness:1,zone:'Battlefield'}]}});
    Object.assign(block.question,{min:0,max:1});
    eq(await one(block,['#0'],13),[[['Wall 0/4 blocks Goblin 1/1','Coach']],'Wall 0/4 blocks Goblin 1/1']);
    eq(await one(block,[],14),[[['No block','Coach']],'No block']);
    eq((await one(V('targets'),[],15))[0],[['None','Coach']])},
async coachOld(){
    const S=coached();const P=await page(S);
    for(const state of['ready','thinking','failed']){
        await advise(P,tip(state,{decision:4,picks:['pass'],why:'old',problem:'old'}));eq([line(P),marks(P)],['',[]],state);
        eq(below(P),NOBODY)}
    await advise(P,tip('ready',{decision:5,picks:['pass'],why:'now'}));
    eq([line(P).includes('now'),marks(P)],[true,[['Pass','Coach']]]);
    // answered: gone at once, while the answer is on its way and before another question is there
    let free;S.hold=new Promise(r=>free=r);await P.press('Pass');
    eq([line(P),marks(P)],['',[]]);S.hold=null;free();await settle();
    await P.pass(1000);eq([P.q(),line(P),marks(P)],['Waiting for Ben','',[]]);
    // the next question, while the server still has the advice on the last one
    await comes(P,V('ok'),6);eq([line(P),marks(P)],['',[]]);
    await advise(P,tip('ready',{decision:6,picks:['ok']}));eq(marks(P),[['Let it resolve','Coach']]);
    // answered in another tab
    S.decision=0;await P.pass(1000);eq([P.q(),line(P),marks(P)],['Waiting for Ben','',[]])},
async coachChangesNothing(){
    const view=ask('attack',[creature('#0',1,'Bear'),creature('#1',2,'Ox'),creature('#2',3,'Elk')],{phase:'COMBAT_DECLARE_ATTACKERS'});
    Object.assign(view.question,{min:0,max:3});
    const S=coached({view,coach:tip('thinking',{decision:5})});const P=await page(S);
    await P.press(P.button('Bear 2/2 attacks Ben'));await P.press(P.button('Ox 2/2 attacks Ben'));
    const done=P.button('Done');done.focus();
    const all=P.buttons('#moves'),pressed=()=>all.map(b=>b.getAttribute('aria-pressed')),had=pressed(),asked=S.asked.length;
    S.coach=tip('ready',{decision:5,picks:['#2'],why:'r'.repeat(300)});
    for(let i=0;i<100&&!marks(P).length;i++)await P.pass(10);
    eq(marks(P),[['Elk 2/2 attacks Ben','Coach']]);
    assert(P.buttons('#moves').length==all.length&&P.buttons('#moves').every((b,i)=>b===all[i]),'no button moved or was made anew');
    eq([pressed(),P.document.activeElement===done,S.posts],[had,true,[]]);
    // at once after it: the 0.4 seconds do not begin again
    await P.press(done);eq(P.posts(),[{as:'Ada',game:'g1',decision:5,answer:'#0;#1'}])},
async coachNeverWaited(){
    for(const coach of[tip('thinking',{decision:5}),tip('failed',{decision:5,problem:'The coach stopped.'}),tip('loading')]){
        for(const[name,answer]of[['Play Mountain ×5','#0'],['Pass','pass'],['Pass this phase','next'],['End turn','turn']]){
            const S=coached({view:V(name=='End turn'?'chosen':'land'),coach});const P=await page(S);
            if(name=='Play Mountain ×5'||name=='Pass'){assert(!P.off(P.button(name)));await P.press(name)}
            else if(name=='Pass this phase'){await P.press(name);if(P.$('#sure').open){await P.pass(500);await P.press(P.$('#yes'))}}
            else await P.press(name);
            eq(P.posts().map(p=>p.answer),[answer],name+' '+coach.state)}}},
async coachNoHtml(){
    const bad='<img src=x onerror=alert(1)>';
    const S=coached({models:[bad],coach:tip('ready',{model:bad,measured:bad,decision:5,picks:['pass'],why:bad})});const P=await page(S);
    eq([line(P),below(P)],[`Coach ${bad} suggests: Pass\n${bad}`,bad]);
    eq([P.$('#advice').children.map(c=>c.children.length),sel(P).children.map(o=>o.textContent)],[[0,0],['Off',bad]]);
    await advise(P,tip('failed',{model:bad,decision:5,problem:bad}));eq(line(P),`No advice from coach ${bad}: ${bad}`)},
async coachAfterwards(){
    const M='google/gemma-3-4b',d=(more)=>Object.assign({decision:1,pictures:1,model:M,state:'ready',seen:true,why:'Because.',suggested:['cast Shock {{R}}  id36'],did:['play Mountain  id116'],followed:false},more);
    const saved={Ada:{changes:[{at:0,pictures:0,model:M},{at:9,pictures:2,model:''}],decisions:[d({}),d({pictures:2,followed:true,did:['cast Shock {{R}}  id36'],why:''}),d({seen:false,suggested:['unseen']}),d({state:'thinking',suggested:['late']})]}};
    const frames=[picture({turn:0,phase:''}),picture({at:1,nlog:1,log:['Turn: Turn 1 (Ada)','Land: Ada played Mountain (116)']}),picture({at:2,nlog:2,log:[]})];
    const lines=P=>P.$('#acts').querySelectorAll('.act').map(e=>[e.firstChild.textContent,e.dataset.why||'']);
    const S=server({id:'g1',live:false,people:null,frames,saved,result:'Ben wins on turn 1'});const P=await page(S,null);
    await P.pass(5000);
    const all=lines(P).map(x=>x[0]);
    for(const want of[`Coached by ${M}: you followed 1 of 2 suggestions.`,`Coach ${M} was turned on.`,`Coach ${M} was turned off.`,
        'The coach suggested: cast Shock {R}. You did: play Mountain.','You followed the coach: cast Shock {R}.'])assert(all.includes(want),want+' in '+JSON.stringify(all));
    assert(!all.join().match(/unseen|late/),all);
    eq(lines(P).filter(x=>x[0].includes('coach')&&x[1]),[['The coach suggested: cast Shock {R}. You did: play Mountain.','Because.']]);
    const why=P.$('#acts').querySelectorAll('.act').find(e=>e.textContent.startsWith('The coach suggested'));
    eq([why.tagName,why.querySelector('.why').textContent],['BUTTON','why']);
    // each before the move it was about, under its turn, and none ahead of the slider
    const d2=(pictures,why)=>d({pictures,why,suggested:[why],did:['x']});
    const two={Ada:{changes:[{at:0,pictures:0,model:M}],decisions:[d2(1,'one'),d2(2,'mid'),d2(3,'two')]}};
    const turns=[picture({turn:0,phase:''}),picture({at:1,nlog:1,log:['Turn: Turn 1 (Ada)','Land: Ada played Mountain (116)']}),
        picture({at:2,nlog:2,log:['Add To Stack: Ada cast Shock']}),picture({turn:2,active:'Ben',at:3,nlog:3,log:['Turn: Turn 2 (Ben)','Land: Ben played Swamp (3)']})];
    const T=await page(server({id:'g1',live:false,people:null,frames:turns,saved:two,result:'Ben wins on turn 2'}),null);await T.pass(5000);
    const read=()=>T.$('#acts').all().filter(e=>e.classList.contains('act')||e.classList.contains('T')).map(e=>e.textContent.replace(/why$/,''));
    const open=['Opening hands',`Coached by ${M}: you followed 0 of 3 suggestions.`,`Coach ${M} was turned on.`,'The coach suggested: one. You did: x.'];
    const first=["Ada's turn 1",'Ada played Mountain','The coach suggested: mid. You did: x.','Ada cast Shock','The coach suggested: two. You did: x.'];
    eq(read(),["Ben's turn 1",'Ben played Swamp',...first,...open]);
    const to=async i=>{T.$('#pos').oninput({target:{value:String(i)}});await settle();return read()};
    eq(await to(0),open);eq(await to(1),[...first.slice(0,3),...open]);
    // not while the game is on, whatever the server sends
    const L=server({people:['Ada'],decision:5,view:V('land'),frames,saved});const Q=await page(L);await Q.pass(2000);
    assert(!Q.$('#acts').textContent.match(/coach/i),Q.$('#acts').textContent)},
});
// the mark on the board: what is tagged, by its name, with the tag
const tags=P=>P.$('#table').querySelectorAll('[data-coach]').map(e=>[e.dataset.n||e.dataset.who||e.textContent,e.dataset.coach]);
const listTags=P=>P.$('#opts').querySelectorAll('button').map(b=>b.dataset.coach||'');
const thing=(id,name,more)=>Object.assign({id,name,zone:'Battlefield',mine:true},more);
const target=(id,card)=>({id,kind:'card',label:id,card});
const beast=(id,name)=>thing(id,name,{creature:true,power:2,toughness:2});
Object.assign(SCENARIOS,{
async coachBoard(){
    const S=coached({view:V('land'),coach:tip('thinking',{decision:5}),store:keeps({triggers:'own'})});const P=await page(S);
    eq(tags(P),[]);
    let n=5;
    const one=async(view,picks)=>{await comes(P,view,++n,{coach:tip('idle')});await advise(P,tip('ready',{decision:n,picks}));return tags(P)};
    const said=e=>P.label(e).endsWith('. suggested by the coach');
    // a land to play, from the hand
    const mountains=ask('priority',[1,2].map(i=>({id:'#'+i,kind:'play',card:thing(i,'Mountain',{zone:'Hand',land:true})})).concat(way('pass')));
    mountains.hand=mountains.question.choices.slice(0,2).map(c=>c.card);
    eq(await one(mountains,['#1']),[['Mountain','Coach']]);assert(said(P.$('#table').querySelector('[data-coach]')));
    eq(P.$('#table').querySelectorAll('.can').filter(e=>!e.dataset.coach).some(said),false);
    eq(await one(mountains,['pass']),[]);
    // a spell to cast, and no other card in the hand
    const hand=[[1,'Shock'],[2,'Opt']].map(([i,name])=>({id:'#'+i,kind:'cast',card:thing(i,name,{zone:'Hand'})}));
    const cast=ask('priority',hand.concat(way('pass')),{hand:hand.map(c=>c.card)});
    eq(await one(cast,['#2']),[['Opt','Coach']]);
    // a player and a creature as targets, one of two alike, and a group of lands
    const lands=[5,6,7].map(i=>thing(i,'Mountain',{land:true})),bears=[1,2].map(i=>beast(i,'Bear'));
    const at=ask('choose',bears.concat(lands).map(c=>target('#'+c.id,c)).concat({id:'#9',kind:'player',label:'Ben'}));
    at.you.battlefield=bears.concat(lands);Object.assign(at.question,{min:0,max:5});
    eq(await one(at,['#2','#9']),[['Bear','Coach'],['Ben','Coach']]);
    eq(P.$('.me').querySelectorAll('.c').filter(c=>c.dataset.n=='Bear').map(c=>c.dataset.coach||''),['','Coach']);
    eq((await one(at,['#6'])).map(x=>x[1]),['Coach']);
    eq((await one(at,['#5','#7'])).map(x=>x[1]),['Coach: 2']);
    assert(said(P.$('#table').querySelector('.ld')));
    // lands that a click does not treat alike: the tag only where a click answers with the suggested one
    const mixed=ask('choose',[target('#5',lands[0]),target('#6',thing(6,'Mountain',{land:true,counters:{CHARGE:1}}))]);
    mixed.you.battlefield=[lands[0],mixed.question.choices[1].card];
    eq([await one(mixed,['#6']),(await one(mixed,['#5'])).map(x=>x[1])],[[],['Coach']]);
    mixed.you.battlefield[1].tapped=true;
    eq((await one(mixed,['#6'])).map(x=>x[1]),['Coach']);assert(said(P.$('#table').querySelector('.ld.t')));
    // an Aura's line, and the card it is on keeps none
    const pinned=ask('choose',[target('#1',thing(20,'Pacifism',{attachedTo:1})),target('#2',beast(2,'Ox'))]);
    pinned.you.battlefield=[beast(1,'Bear'),thing(20,'Pacifism',{attachedTo:1}),beast(2,'Ox')];
    eq(await one(pinned,['#1']),[['Pacifism','Coach']]);
    assert(P.$('#table').querySelector('[data-coach]').classList.contains('worn'));
    // an entry of the stack
    const spell=ask('choose',[target('#0',{id:30,name:'Shock',zone:'Stack'}),target('#1',{id:31,name:'Opt',zone:'Stack'})],
        {stack:[{card:30,name:'Shock',by:'Ben',text:'Shock'},{card:31,name:'Opt',by:'Ben',text:'Opt'}]});
    eq(await one(spell,['#1']),[['Opt','Coach']]);
    // two triggers of one card are one card
    const bear=beast(1,'Bear'),triggers=ask('order',[0,1].map(i=>({id:'#'+i,kind:'trigger',card:bear,text:'Trigger '+i})));
    triggers.you.battlefield=[bear];Object.assign(triggers.question,{min:2,max:2});
    eq(await one(triggers,['#1','#0']),[['Bear','Coach']]);
    // every suggested attacker
    const attack=ask('attack',[creature('#0',1,'Bear'),creature('#1',2,'Ox'),creature('#2',3,'Elk')],{phase:'COMBAT_DECLARE_ATTACKERS'});
    attack.you.battlefield=[beast(1,'Bear'),beast(2,'Ox'),beast(3,'Elk')];Object.assign(attack.question,{min:0,max:3});
    eq(await one(attack,['#0','#2']),[['Bear','Coach'],['Elk','Coach']]);
    eq(await one(attack,[]),[]);
    // every suggested blocker, and the attacker while its blocker is taken up
    const block=ask('block',[{id:'#0',kind:'block',label:'a',other:8,card:beast(1,'Wall')},{id:'#1',kind:'block',label:'b',other:9,card:beast(2,'Ox')}]);
    block.you.battlefield=[beast(1,'Wall'),beast(2,'Ox')];Object.assign(block.question,{min:0,max:2});
    block.them.battlefield=[8,9].map(i=>thing(i,i==8?'Goblin':'Ogre',{creature:true,power:1,toughness:1,mine:false}));
    eq(await one(block,['#0','#1']),[['Wall','Coach'],['Ox','Coach']]);
    await P.click(P.card('Wall','.me'));eq(tags(P),[['Wall','Coach'],['Ox','Coach'],['Goblin','Coach']]);
    await P.click(P.card('Wall','.me'));eq(tags(P),[['Wall','Coach'],['Ox','Coach']]);
    // a card with a list, and the entry in it, also when the advice comes while it is open
    const two=ask('attack',[creature('#0',1,'Bear'),creature('#1',1,'Bear',9)],{phase:'COMBAT_DECLARE_ATTACKERS'});
    two.you.battlefield=[beast(1,'Bear')];two.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];
    Object.assign(two.question,{min:0,max:2});
    await comes(P,two,++n,{coach:tip('thinking',{decision:n})});await P.click(P.card('Bear','.me'));eq(listTags(P),['','']);
    await advise(P,tip('ready',{decision:n,picks:['#1']}));eq([listTags(P),tags(P)],[['','Coach'],[['Bear','Coach']]]);
    await advise(P,tip('thinking',{decision:n}));eq([listTags(P),tags(P)],[['',''],[]]);
    await advise(P,tip('ready',{decision:n,picks:['#0']}));eq(listTags(P),['Coach','']);
    // and in one that is opened after the advice
    await P.key('Escape');await P.click(P.card('Bear','.me'));eq(listTags(P),['Coach','']);
    // gone with the coach, with a number of another question, and while looking back
    await P.pass(1000);
    for(const c of[tip('off'),tip('ready',{decision:n-1,picks:['#0']}),tip('failed',{decision:n,picks:['#0']})]){
        await advise(P,tip('ready',{decision:n,picks:['#0']}));eq(tags(P),[['Bear','Coach']]);
        await advise(P,c);eq(tags(P),[],c.state)}
    await advise(P,tip('ready',{decision:n,picks:['#0']}));
    S.frames.push(picture({at:1,nlog:1}));await P.pass(1000);await P.press(P.$('#prev'));eq(tags(P),[]);
    await P.press(P.$('#live'));eq(tags(P),[['Bear','Coach']]);
    // answered: gone at once
    let free;S.hold=new Promise(r=>free=r);await P.pass(1000);await P.click(P.card('Bear','.me'));await P.option('Bear 2/2 attacks Ben');
    await P.press('Done');eq([S.posts.length,tags(P)],[1,[]]);S.hold=null;free();await settle();
    // a replay, a friend and a watcher
    const R=await page(server({id:'g1',live:false,people:null,result:'Ben wins on turn 1',coach:tip('ready',{decision:5,picks:['#0']})}),null);
    await R.pass(3000);eq(tags(R),[]);
    // with cards in the hand, so that there is something that could be tagged
    const held=V('land');held.hand=held.question.choices.filter(c=>c.card).map(c=>c.card);
    for(const Q of[await page(friend('Ben',{ready:true,decision:5,view:held,coach:tip('ready',{decision:5,picks:['#0']})})),
        await page(server({people:['Ada'],decision:5,view:held}))]){await Q.pass(2000);assert(Q.can().length);eq(tags(Q),[])}},
async coachTagChangesNothing(){
    const board=()=>{const view=ask('choose',[1,2,3].map(i=>target('#'+i,i<3?thing(i,'Mountain',{land:true}):beast(i,'Bear'))));
        view.you.battlefield=view.question.choices.map(c=>c.card);Object.assign(view.question,{min:1,max:1});return view};
    // a click on a card, and one on the group of lands where the coach suggests the second of them
    for(const[click,suggested,answer]of[[P=>P.card('Bear','.me'),['#1','#3'],'#3'],[P=>P.$('.me').querySelector('.ld'),['#2'],'#1']]){
    const sent=[];
    for(const picks of[null,suggested]){
        const S=coached({view:board(),coach:tip('thinking',{decision:5})});const P=await page(S);
        const whole=()=>['.me','.them','#mid'].flatMap(s=>P.$(s).all());
        const all=whole(),had=all.map(e=>[e.className,e.textContent,e.children.length,JSON.stringify(e.style)]);
        if(picks){await advise(P,tip('ready',{decision:5,picks}));eq(tags(P).length,picks.length);
            const now=whole();assert(now.length==all.length&&now.every((e,i)=>e===all[i]),'nothing on the board came or went');
            eq(now.map(e=>[e.className,e.textContent,e.children.length,JSON.stringify(e.style)]),had)}
        await P.click(click(P));sent.push(P.posts())}
    eq(sent[1],sent[0]);eq(sent[0].map(p=>p.answer),[answer])}
    // and a tagged card with more than one choice still opens its list, with the same entries
    const two=ask('attack',[creature('#0',1,'Bear'),creature('#1',1,'Bear',9)],{phase:'COMBAT_DECLARE_ATTACKERS'});
    two.you.battlefield=[beast(1,'Bear')];two.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];
    Object.assign(two.question,{min:0,max:2});
    const S=coached({view:two,coach:tip('ready',{decision:5,picks:['#1']})});const P=await page(S);
    eq(tags(P),[['Bear','Coach']]);await P.click(P.card('Bear','.me'));
    eq([P.list(),S.posts],[['Bear 2/2 attacks Ben','Bear 2/2 attacks Jace (loyalty 4)'],[]])},
});
}
// the graph of the chance to win (spec 081)
// four turns by turns, two pictures each. life: what each side has on the turn
const DECKS=['Mono-Red','Dimir Deceit'],PAIR=['google/x',"Forge's AI"],LIFE=[[20,20],[18,15],[9,14],[12,4]];
const game081=(life=LIFE,more=()=>({}))=>life.flatMap(([a,b],n)=>['MAIN1','COMBAT_DAMAGE'].map((phase,k)=>{
    const who=n%2?'Ben':'Ada';
    return picture(Object.assign({turn:n+1,phase,active:who,log:k?[]:[`Turn: Turn ${n+1} (${who})`],
        players:[['Ada',a],['Ben',b]].map(([name,l])=>Object.assign({name,life:l,lib:50,hand:[{i:1,n:'Plains'},{i:2,n:'Plains'}],gy:[],ex:[],bf:[]}))},more(n,k,name=>name)))}));
const computers=more=>server(Object.assign({people:null,pilots:PAIR,decks:DECKS,frames:game081()},more));
const hidden=P=>[P.$('#odds').hidden,P.$('#curve').hidden];
const strip=(P,tag)=>P.$('#curve svg').all().filter(e=>e.tagName==tag);
const words=P=>strip(P,'RECT').map(e=>e.dataset.why);
const click=async(P,x)=>{H.rects=e=>e===P.$('#curve svg')&&{left:100,width:300};P.$('#curve').onclick({clientX:x,stopPropagation(){}});await P.pass(0)};
const open081=async P=>{await P.press(P.$('#odds'));await P.pass(100)};
// up is Ada, or "You win": each dot is as high as the number that pointing at its turn says
const heights=P=>strip(P,'CIRCLE').map(e=>[100-parseFloat(e.getAttribute('cy')),+/(?:Ada|you) (\d+)%/.exec(words(P)[e.turn])[1]]);
// each dot stands at its turn's place, and each line runs from the dot of the turn before to the dot of its own
const joined=P=>{const n=strip(P,'RECT').length,dot={},pieces=strip(P,'LINE').filter(e=>e.turn!=null);
    for(const c of strip(P,'CIRCLE')){dot[c.turn]=[c.getAttribute('cx'),c.getAttribute('cy')];assert(Math.abs(parseFloat(dot[c.turn][0])-100*c.turn/(n-1))<.01,`turn ${c.turn} at ${dot[c.turn]}`)}
    assert(pieces.length,'a line');for(const l of pieces)eq([[l.getAttribute('x1'),l.getAttribute('y1')],[l.getAttribute('x2'),l.getAttribute('y2')]],[dot[l.turn-1],dot[l.turn]],'the line to turn '+l.turn)};
const labels=P=>P.$('#curve>div').children.map(e=>e.textContent);
const ends=(P,c)=>strip(P,'LINE').filter(e=>e.getAttribute('class')==c).map(e=>['x1','y1','x2','y2'].map(k=>e.getAttribute(k)));
const upright=P=>{assert(heights(P).some(([,said])=>Math.abs(said-50)>10),'a game far from even');eq(heights(P).filter(([high,said])=>Math.abs(high-said)>.51),[])};
// the number on a player's bar
const bar=(P,name)=>/(\d+)% to win/.exec(P.$('#table').all().find(e=>e.dataset.side==name).textContent)[1];
Object.assign(SCENARIOS,{
async curveNone(){
    // a turn that lacks something is a gap: no point, no line to it or from it
    const broken=game081(LIFE,(n,k)=>n==2?{players:[{name:'Ada',life:9,hand:[],gy:[],ex:[],bf:[]},{name:'Ben',life:14,hand:[],gy:[],ex:[],bf:[]}]}:{});
    const P=await page(computers({frames:broken}));
    eq(hidden(P),[false,true]);await open081(P);eq(hidden(P),[false,false]);
    eq([strip(P,'RECT').length,strip(P,'CIRCLE').length],[4,3]);
    eq(strip(P,'LINE').filter(e=>e.turn!=null).map(e=>e.getAttribute('x1')),['0%']);
    assert(words(P)[2]=="Ada's turn 2: no number",words(P)[2]);
    // two points are enough
    const two=await page(computers({frames:game081(LIFE.slice(0,2))}));eq(hidden(two),[false,true]);await open081(two);
    eq([hidden(two),strip(two,'CIRCLE').length],[[false,false],2]);
    // fewer than two points: no button
    for(const life of [[[20,20]],[[20,20],[0,20]]]){
        const Q=await page(computers({frames:game081(life)}));eq(hidden(Q),[true,true],JSON.stringify(life))}
    const R=await page(computers({pilots:['a friend','you']}));eq(hidden(R),[true,true],'a game with a friend');
    const C=await page(computers({format:'commander'}));eq(hidden(C),[true,true],'a commander');
    const F=await page(friend('Ben',{ready:true,decks:DECKS,frames:game081()}));await F.pass(2000);eq(hidden(F),[true,true],"a friend's page");
    eq(F.$('#curve svg').all(),[]);
    // the strip was open, and the next game has no curve
    const S=computers();const T=await page(S);await open081(T);eq(hidden(T),[false,false]);
    Object.assign(S,{id:'g2',format:'brawl'});await T.pass(2000);eq(hidden(T),[true,true],'brawl')},
async curveOwn(){
    // the person's own game, as Ada or as Ben, against this deck and hand
    const told=(seat,foe,card,more)=>{const mine=seat=='Ada'?0:1,pilots=["Forge's AI","Forge's AI"],decks=[foe,foe];pilots[mine]='you';decks[mine]='Mono-Red';
        return Object.assign({people:[seat],pilots,decks,live:true,result:'',frames:game081().map(f=>{f.players[1-mine].hand=[{i:2,n:card}];return f})},more)};
    const over={live:false,result:'Ada wins on turn 4'};
    const all=P=>[P.$('#curve'),...P.$('#curve').all(),P.$('#odds')].map(e=>[e.own,e.className,e.title||'',...Object.values(e.attrs),...Object.values(e.dataset)].join('|')).join('\n');
    for(const seat of ['Ada','Ben']){
        const got=[];
        for(const[foe,card]of[['Dimir Deceit','Island'],['Zzq Secret','Zzq Card']]){
            const P=await page(server(told(seat,foe,card)));await open081(P);eq(hidden(P),[false,false]);got.push(all(P));
            eq(labels(P),['You win','You lose'],seat);
            upright(P);
            for(const why of words(P))assert(/^(Ada|Ben)'s turn \d: you (under |over )?\d+%$/.test(why),why);
            assert(/^Your chance to win: first \d+% on Ada's turn 1, lowest .*, highest .*, last \d+% on Ben's turn 2\.$/.test(P.$('#curve>p').textContent),P.$('#curve>p').textContent);
            assert(P.$('#odds').title.includes(`from what ${seat} can see`),P.$('#odds').title)}
        // nothing changes with the other hand and deck, and no number has a name
        eq(got[0],got[1],seat);
        assert(!/(Ada|Ben) (under |over )?\d+%|(Ada|Ben)'s chance|Zzq|Dimir|Island/.test(got[0]),got[0]);
        assert(!got[0].includes('never seen'),got[0]);
        // on a page that showed a finished game of other decks, with the strip open, nothing of it stays
        const S=computers(Object.assign({decks:['Zzq Old','Zzq Older']},over));const P=await page(S);await P.pass(2000);await open081(P);
        assert(P.$('#odds').title.includes('never seen one of these decks'),P.$('#odds').title);
        Object.assign(S,told(seat,'Zzq Secret','Zzq Card'),{id:'g2'});await P.pass(4000);
        const fresh=await page(server(Object.assign(told(seat,'Zzq Secret','Zzq Card'),{id:'g2'})));await open081(fresh);
        eq(hidden(P),[false,false]);eq(all(P),all(fresh),'after another game, '+seat)}
    // the same game once it is over has both numbers, so the walk could have found them
    const F=await page(server(told('Ada','Dimir Deceit','Island',over)));await open081(F);
    assert(/Ada \d+%, Ben \d+%/.test(all(F)),all(F))},
async curveClick(){
    const S=computers({live:false,result:'Ada wins on turn 4'});const P=await page(S);await P.pass(2000);await open081(P);
    const mark=()=>strip(P,'LINE').find(e=>e.getAttribute('class')=='mark'),pale=()=>[...strip(P,'LINE'),...strip(P,'CIRCLE')].filter(e=>e.turn!=null).map(e=>[e.turn,e.getAttribute('class')=='later']);
    const at=()=>P.$('#at').textContent,curved=H.curved;
    upright(P);joined(P);eq(labels(P),['Ada','Ben']);
    // the line at 50% goes all the way across, and the mark from bottom to top
    eq(ends(P,'half'),[['0%','50%','100%','50%']]);eq(ends(P,'mark'),[['100%','0%','100%','100%']]);
    // one sentence: the first, the lowest, the highest and the last number
    const all=words(P).map(w=>{const[,turn,p]=/^(.*): Ada (\d+)%/.exec(w);return{turn,p:+p}}),low=all.reduce((a,b)=>b.p<a.p?b:a),high=all.reduce((a,b)=>b.p>a.p?b:a),say=x=>`${x.p}% on ${x.turn}`;
    assert(low!==all[0]&&high!==all[0]&&low!==all[3]&&low.p!=high.p,JSON.stringify(all));
    eq(P.$('#curve>p').textContent,`Ada's chance to win: first ${say(all[0])}, lowest ${say(low)}, highest ${say(high)}, last ${say(all[3])}.`);
    // the part after the mark is pale, by where each piece ends
    const beyond=()=>[...strip(P,'LINE'),...strip(P,'CIRCLE')].filter(e=>e.turn!=null).filter(e=>(e.getAttribute('class')=='later')!=(parseFloat(e.getAttribute(e.tagName=='LINE'?'x2':'cx'))>parseFloat(mark().getAttribute('x1'))+.01));
    // what pointing finds at a place: the last area drawn that covers it
    const pointed=x=>strip(P,'RECT').filter(r=>{const f=(x-100)/3,from=parseFloat(r.getAttribute('x'));return f>=from&&f<=from+parseFloat(r.getAttribute('width'))}).pop();
    eq([at(),mark().getAttribute('x1'),mark().getAttribute('visibility')],['8 of 8','100%','visible']);
    eq(pale().filter(x=>x[1]),[]);
    // the turns are 100 apart: each click goes to the nearest, to its first picture with the number
    for(const[x,i,where]of[[100,0,'0%'],[149,0,'0%'],[151,1,'33.333333333333336%'],[240,1,'33.333333333333336%'],[260,2,'66.66666666666667%'],[399,3,'100%'],[50,0,'0%'],[900,3,'100%']]){
        await click(P,x);eq([at(),mark().getAttribute('x1'),mark().getAttribute('x2')],[`${2*i+1} of 8`,where,where],'click at '+x);
        eq(pale().filter(([turn,later])=>later!=(turn>i)),[],'pale after '+x);eq(beyond(),[],'pale after '+x);
        if(x>=100&&x<400)eq(pointed(x).dataset.why,words(P)[i],'pointing at '+x);
        // the turn that the click went to says the numbers of the bars, each at its name
        if(i<3)assert(words(P)[i].endsWith(`: Ada ${bar(P,'Ada')}%, Ben ${bar(P,'Ben')}%`),words(P)[i])}
    // the mark follows the slider and the buttons
    P.$('#pos').oninput({target:{value:'3'}});eq(mark().getAttribute('x1'),'33.333333333333336%');
    await P.press(P.$('#next'));eq(mark().getAttribute('x1'),'66.66666666666667%');
    // drawing again does not work the points out again
    eq(H.curved,curved);
    // a live game: a click looks back, and Live goes on
    const L=computers();const Q=await page(L);await open081(Q);eq(labels(Q),['Ada','Ben']);joined(Q);await click(Q,100);
    eq([Q.$('#at').textContent,Q.$('#live').getAttribute('aria-pressed')],['1 of 8','false']);
    await Q.press(Q.$('#live'));eq([Q.$('#at').textContent,Q.$('#live').getAttribute('aria-pressed')],['8 of 8','true']);
    const before=H.curved;await Q.pass(3000);eq(H.curved,before,'a poll with nothing new');
    L.frames=game081([...LIFE,[11,3]]);await Q.pass(2000);eq([H.curved,strip(Q,'RECT').length],[before+1,5],'new pictures');
    // the game ends: a result, and later no longer live, each with no new picture
    L.result='Ada wins on turn 5';await Q.pass(2000);eq(H.curved,before+2,'a result');
    L.live=false;await Q.pass(2000);eq(H.curved,before+3,'no longer live');
    // on an upkeep picture, before the one that has the turn's number, the mark is on that turn already
    const U=await page(computers({live:false,frames:game081().flatMap((f,i)=>i%2?[f]:[Object.assign({},f,{phase:'UPKEEP'}),f])}));await open081(U);
    U.$('#pos').oninput({target:{value:'6'}});
    eq([U.$('#at').textContent,strip(U,'LINE').find(e=>e.getAttribute('class')=='mark').getAttribute('x1')],['7 of 12','66.66666666666667%']);
    // a last turn with only the game's final picture has no number: the sentence ends with the turn before
    const E=await page(computers({live:false,result:'Ada wins on turn 5',frames:[...game081(),picture({turn:5,active:'Ada',log:['Turn: Turn 5 (Ada)']})]}));await E.pass(2000);await open081(E);
    eq([strip(E,'RECT').length,words(E)[4]],[5,"Ada's turn 3: no number"]);
    assert(/, last \d+% on Ben's turn 2\.$/.test(E.$('#curve>p').textContent),E.$('#curve>p').textContent);
    // opening hands are no turn: no mark there, and all of the line is still to come
    const O=await page(computers({frames:[picture({turn:0,active:'',phase:''}),...game081()]}));await open081(O);eq(strip(O,'RECT').length,4);
    O.$('#pos').oninput({target:{value:'0'}});
    eq(strip(O,'LINE').find(e=>e.getAttribute('class')=='mark').getAttribute('visibility'),'hidden');
    eq([...strip(O,'LINE'),...strip(O,'CIRCLE')].filter(e=>e.turn!=null&&e.getAttribute('class')!='later'),[])},
async curveAsk(){
    const view=ask('attack',[creature('#0',1,'Bear'),creature('#1',1,'Bear',9),creature('#2',2,'Ox')],{phase:'COMBAT_DECLARE_ATTACKERS'});
    view.you.battlefield=[];view.them.battlefield=[{id:9,name:'Jace',planeswalker:true,loyalty:4,zone:'Battlefield'}];
    Object.assign(view.question,{min:0,max:2});
    const S=server({decision:5,view,pilots:['you',"Forge's AI"],decks:DECKS,frames:game081()});S.store=keeps();const P=await page(S);
    await P.press(P.buttons('#ch').find(b=>P.words(b).includes('Ox')));
    const seen=()=>[P.q(),P.names('#moves'),P.buttons('#moves').map(b=>b.getAttribute('aria-pressed')),P.$('#ask').hidden],was=seen();
    assert(was[2].includes('true'),JSON.stringify(was));
    eq([P.$('#odds').getAttribute('aria-expanded'),hidden(P)],['false',[false,true]]);
    await open081(P);eq([P.$('#odds').getAttribute('aria-expanded'),hidden(P),seen()],['true',[false,false],was]);
    await open081(P);eq([P.$('#odds').getAttribute('aria-expanded'),hidden(P),seen()],['false',[false,true],was]);
    await open081(P);await P.press('Done');eq(P.posts()[0].answer,'#2');
    // the choice stays for the next game, and is not kept in the browser
    Object.assign(S,{id:'g2',decision:0,view:null});await P.pass(2000);eq(hidden(P),[false,false]);
    eq(Object.keys(S.store.all).filter(k=>/curve|odds|chance/i.test(k+S.store.all[k])),[]);
    eq(hidden(await page(S)),[false,true],'a reload')},
async curveBroken(){
    const stands=async(P,what)=>{eq(hidden(P),[true,true],what);assert(P.$('.me .bar').textContent.includes('Ada'),what);
        await P.press(P.$('#prev'));eq(P.$('#at').textContent,'7 of 8',what)};
    for(const what of ['breakCurve','breakDraw']){
        const S=computers({frames:[]});const P=await page(S);
        if(what=='breakCurve')H.breakCurve=true;else P.document.createElementNS=()=>{throw Error('no')};
        S.frames=game081();await P.pass(2000);await stands(P,what)}
    // an error later takes an open strip away
    const S=computers();const P=await page(S);await open081(P);eq(hidden(P),[false,false]);
    H.breakCurve=true;S.frames=game081([...LIFE,[11,3]]);await P.pass(2000);eq(hidden(P),[true,true]);
    eq(P.$('#at').textContent,'10 of 10')}});
// a share of what a spell divides (spec 082)
SCENARIOS.sharesOfDamage=async()=>{
    const view=ask('choose',[0,1].map(i=>({id:'#'+i,kind:'text',label:String(i+1)})));
    view.question.title='SHARE for Arc Lightning: damage to Grizzly Bears 2/2 [theirs] id7, 3 left';
    const S=server({decision:5,view});const P=await page(S);
    eq([P.q(),P.names('#ch')],['How much damage to Grizzly Bears 2/2? 3 left.',['1','2']]);
    await P.press('2');
    eq(P.posts(),[{as:'Ada',game:'g1',decision:5,answer:'#1'}])};

// spec 114: whether a person pays an extra cost
const extraAsk=(title,labels,more)=>{const v=ask('choose',labels.map((label,i)=>Object.assign({id:'#'+i,kind:'text',label},(more||[])[i])));
    v.question.title='EXTRA for '+title;return v};
SCENARIOS.extraCosts=async()=>{
    const why='As you cast this spell, you may sacrifice a creature. <i>x</i>';
    const view=extraAsk('Rob <b>the</b> Archives: Casualty 1',['no','Sacrifice a creature with power 1 or greater'],[{text:why},{text:why}]);
    const S=server({decision:5,view});const P=await page(S);
    eq(P.q(),'Casualty 1 for Rob <b>the</b> Archives: do you want to pay it?');
    eq(P.names('#ch'),['Cast it without','Sacrifice a creature with power 1 or greater','Go back']);
    const under=()=>P.$('#ch').children.map(e=>e.tagName.toLowerCase()+' '+e.textContent);
    eq(under()[2],'p '+why);
    // a long cost is read in full
    assert(P.$('#ch').classList.contains('whole'));
    assert(P.button('Go back').textContent.includes('Nothing has been paid yet.'));
    eq(P.$('#ch').querySelectorAll('i,b').length,0);
    await P.press('Cast it without');eq(P.posts(),[{as:'Ada',game:'g1',decision:5,answer:'#0'}]);
    await comes(P,view,6);await P.press('Go back');eq(P.posts()[1].answer,'none');
    // a mana cost is paid, and one in small letters gets its capital
    await comes(P,extraAsk('Manifold Mouse: Offspring {2}',['no','{2}']),7);
    eq(P.names('#ch'),['Cast it without','Pay {2}','Go back']);
    await comes(P,extraAsk('Aethertow: Conspire',['no','tap two <img> creatures']),8);
    eq(P.names('#ch'),['Cast it without','Tap two <img> creatures','Go back']);
    eq(P.$('#ch').querySelectorAll('img').length,0);
    // numbers, with what each costs in all
    await comes(P,extraAsk('Ultramarines Honour Guard: Squad {2}',['0','1','2'],[{cost:'{0}'},{cost:'{2}'},{cost:'{4}'}]),9);
    eq(P.q(),'Squad {2} for Ultramarines Honour Guard: how many times?');
    eq(P.names('#ch'),['0','1','2','Go back']);
    eq(P.buttons('#ch').slice(0,3).map(e=>e.querySelector('em').textContent),['{0}','{2}','{4}']);
    await P.press('2');eq(P.posts()[2].answer,'#2');
    await comes(P,extraAsk('Ob Nixilis, the Adversary: Casualty X',['0','1'],[{cost:'Cast it without'},{cost:'Sacrifice a creature'}]),10);
    eq(P.q(),'Casualty X for Ob Nixilis, the Adversary: what is X?');
    // the creature to tap for harmonize, with the mana that is left
    await comes(P,extraAsk('Winternight Stories: Harmonize {4}{U}',['no','tap Hill Giant 3/3 id7','tap Hill Giant 3/3 id8'],[{cost:'{4}{U}'},{cost:'{1}{U}'},{cost:'{1}{U}'}]),11);
    // tapping none pays everything, so neither the question nor that answer says "without"
    eq(P.q(),'Tap a creature to pay less for Winternight Stories?');
    eq(P.names('#ch'),['Tap no creature','Tap Hill Giant 3/3 (1 of 2)','Tap Hill Giant 3/3 (2 of 2)','Go back']);
    eq(P.buttons('#ch')[0].querySelector('em').textContent,'You pay the whole {4}{U}');
    eq(P.buttons('#ch')[1].querySelector('em').textContent.split('.')[0],'{1}{U}');
    await P.press('Tap no creature');eq(P.posts()[3].answer,'#0')};

// spec 096: what a person gives up to pay a cost
const costAsk=(what,cards,more,side)=>{const v=ask('choose',cards.map((card,i)=>Object.assign({id:'#'+i,kind:'card',label:card.name,card},(more||{}).texts&&{text:more.texts[i]})),
    {you:Object.assign({name:'Ada'},side)});
    Object.assign(v.question,{title:'COST for '+what,min:1,max:1},more&&more.q);return v};
SCENARIOS.payingACost=async()=>{
    // a token, of which one is new: each is a tile, and nothing is paid at once
    const fish=[3,4,5].map(i=>({id:i,name:'Fish Token',zone:'Battlefield',mine:true,token:true,creature:true,power:1,toughness:1,sick:i==5}));
    const view=costAsk('Fountainport: sacrifice 1 token',fish,null,{battlefield:fish});
    const S=server({decision:5,view});const P=await page(S);
    eq(P.q(),'Sacrifice a token for Fountainport. Click it.');
    eq(P.names('#ch'),['Done','Go back']);
    assert(P.button('Go back').textContent.includes('Nothing has been paid yet.'));
    const tiles=()=>P.can();
    eq(tiles().length,3);
    assert(P.label(tiles()[2]).includes('new')&&!P.label(tiles()[0]).includes('new'),P.label(tiles()[2]));
    eq(P.off(P.button('Done')),true);
    await P.click(tiles()[0]);eq([P.pressed().length,S.posts,P.off(P.button('Done'))],[1,[],false]);
    // one is to pick: another takes its place, and a second click takes it back
    await P.click(tiles()[2]);eq(tiles().map(e=>e.getAttribute('aria-pressed')),['false','false','true']);
    await P.click(tiles()[2]);eq([P.pressed(),P.off(P.button('Done'))],[[],true]);
    await P.click(tiles()[2]);await P.press('Done');
    eq(P.posts(),[{as:'Ada',game:'g1',decision:5,answer:'#2'}]);
    await comes(P,view,6);await P.press('Go back');
    eq(P.posts()[1],{as:'Ada',game:'g1',decision:6,answer:'none'});
    // two lands of one name, one of them tapped, are two tiles while the cost is asked
    const forests=[7,8].map(i=>({id:i,name:'Forest',zone:'Battlefield',mine:true,land:true,tapped:i==7}));
    const back=costAsk('Quirion Ranger: return 1 Forest you control to your hand',forests,null,{battlefield:forests});
    await comes(P,back,7);
    eq(P.q(),'Return a Forest you control to your hand for Quirion Ranger. Click it.');
    eq(P.can().map(e=>e.textContent),['Forest','Foresttapped']);
    await P.click(P.can()[0]);await P.press('Done');eq(P.posts()[2].answer,'#1');
    const other=ask('priority',[way('pass')],{you:{name:'Ada',battlefield:forests}});
    await comes(P,other,8);eq(P.$('.me').querySelectorAll('.ld').map(e=>e.textContent),['Forest','Foresttapped']);
    // evidence: a window of cards, lands last, and a total that counts along
    const yard=['Mountain','Hill Giant','Grizzly Bears','Shock'].map((name,i)=>({id:11+i,name,zone:'Graveyard',mine:true}));
    const evidence=costAsk('Deadly Cover-Up: collect evidence 6',yard,{texts:['0','4','2','1'],q:{total:6,max:4}},{graveyard:yard});
    await comes(P,evidence,9);
    eq(P.q(),'Exile cards from your graveyard for Deadly Cover-Up.');
    const named=n=>n+', yours, in the graveyard';
    // a large card says its name on its face: the words below are left out, and the label keeps them
    const giant=n=>P.buttons('#ch').find(b=>b.dataset.n==n),cards=['Hill Giant','Grizzly Bears','Shock','Mountain'];
    eq(cards.map(n=>giant(n).getAttribute('aria-label')),cards.map(named));
    eq(P.buttons('#ch').slice(2).map(b=>b.firstChild.textContent),['','','','']);
    assert(giant('Hill Giant').textContent.includes('counts 4'));
    assert(giant('Mountain').textContent.includes('counts 0'));
    assert(!inHand(P).includes('Hill Giant'),'the cards are in the window and not on the board');
    const total=()=>P.$('#paying').firstChild.textContent;
    eq([total(),P.off(P.button('Done'))],['0 of 6',true]);
    await P.press(giant('Hill Giant'));eq([total(),P.off(P.button('Done'))],['4 of 6',true]);
    await P.press(giant('Shock'));
    eq([total(),P.off(P.button('Done'))],['5 of 6',true]);
    await P.press(giant('Grizzly Bears'));
    eq([total(),P.off(P.button('Done'))],['7 of 6',false]);
    await P.press('Done');eq(P.posts()[3].answer,'#1;#3;#2')};
SCENARIOS.costNotPayable=async()=>{
    const cast=(id,card,name)=>({id,kind:'cast',label:name,cost:'{3}{B}{B}',card:{id:card,name,zone:'Hand',mine:true}});
    const view=ask('priority',[cast('#0',21,'Deadly Cover-Up'),cast('#1',22,'Burst Lightning'),way('pass')],
        {hand:[{id:21,name:'Deadly Cover-Up'},{id:22,name:'Burst Lightning'}]});
    view.question.closed=[{card:21,text:'Collect evidence 6: your graveyard has only 4.'},{card:23,text:'Kicker: you control no creature.'}];
    const S=server({decision:5,view});const P=await page(S);
    await P.click(P.card('Deadly Cover-Up'));
    eq([S.posts,P.list()],[[],['Cast Deadly Cover-Up, {3}{B}{B}']]);
    eq(P.$('#opts').querySelectorAll('.closed').length,1,'only what is about this card');
    const shut=P.$('#opts').querySelector('.closed');
    eq([shut.tagName,shut.textContent,!!shut.onclick],['P','Collect evidence 6: your graveyard has only 4.',false]);
    await P.click(shut);eq(S.posts,[],'it is no answer');
    await P.option('Cast Deadly Cover-Up, {3}{B}{B}');eq(P.posts().map(p=>p.answer),['#0']);
    // without an entry a click casts at once, whatever else could not be paid, as a kicker
    await comes(P,view,6);await P.click(P.card('Burst Lightning'));
    eq([P.posts().map(p=>p.answer),P.list()],[['#0','#1'],null])};

// spec 085
const triggers=n=>{const v=ask('order',['Draw.','Ping.','Gain.'].slice(0,n).map((text,i)=>({id:'#'+i,kind:'trigger',label:'t',text,card:bear(1,'Ox')})));
    v.you.battlefield=[bear(1,'Ox')];Object.assign(v.question,{title:'ORDER your triggers: the first resolves last',min:n,max:n});return v};
const picked=P=>P.$('#picked').children.map(c=>c.textContent);
const seen=e=>[e.tagName,e.className,e.attrs,Object.entries(e.dataset),e.own,e.children.map(seen)];
const inHand=(P,where)=>P.$(where||'.me').querySelectorAll('.h>.c').map(e=>e.dataset.n);
const tagged=(P,where)=>P.$(where||'.me').querySelectorAll('.h>.c').filter(e=>e.querySelector('.fresh')).map(e=>+e.dataset.i);
const held=ids=>ids.map(i=>({i,n:'Card '+i}));
// a picture with these hands, the nth that the page gets
const dealt=(n,turn,ada,ben,more)=>{const f=picture(Object.assign({turn,nlog:n,at:n},more));f.players[0].hand=held(ada);f.players[1].hand=held(ben||[]);return f};
const arrives=async(P,f,ms)=>{P.S.frames.push(f);await P.pass(ms||600)};
// as soon as the page has the picture, while what it moves still moves
const soon=async(P,f)=>{P.S.frames.push(f);for(let k=0;k<20&&+P.$('#pos').max<P.S.frames.length-1;k++)await P.pass(50)};
const TYPES={Mountain:{type:'Basic Land - Mountain',cost:'',text:'{T}: Add {R}.'},Island:{type:'Basic Land - Island',cost:'',text:'{T}: Add {U}.'},
    Shock:{type:'Instant',cost:'{R}',text:'CARDNAME deals 2 damage.'},Bear:{type:'Creature - Bear',cost:'{1}{G}',text:'It sleeps.'},
    Pit:{type:'Sorcery // Land',cost:'{B}',text:'Dig.'},Opt:{type:'Instant',cost:'{U}',text:'Draw.'}};
// what flies over the board, each time it is written
const flights=P=>{const box=P.$('#whoseturn'),all=[],add=box.append.bind(box);box.append=e=>{all.push(e.textContent);add(e)};return all};
Object.assign(SCENARIOS,{
async firstTrigger(){
    const S=server({decision:5,view:triggers(3),store:keeps({triggers:'own'})});const P=await page(S);
    eq(P.q(),'Which of your triggers happens first? Pick them in that order.');
    const pick=t=>P.press('Ox: '+t),done=()=>P.off(P.button('Done'));
    await pick('Draw.');eq([picked(P),done()],[['Ox: Draw. (first)'],true]);
    await pick('Ping.');eq([picked(P),done()],[['Ox: Draw. (first)','Ox: Ping.','Ox: Gain.'],false],'one is left');
    await P.press('Start over');eq([picked(P),done()],[[],true]);
    await pick('Draw.');await pick('Ping.');await P.press('Done');eq(P.posts()[0].answer,'#2;#1;#0','the first picked is last');
    // with two, one pick fills the list
    await comes(P,triggers(2),6);await pick('Ping.');eq(picked(P),['Ox: Ping. (first)','Ox: Draw.']);
    await P.press('Done');eq(P.posts()[1].answer,'#0;#1');},
async keepMulligan(){
    const S=server({decision:5,view:V('keep')});const P=await page(S);
    eq([P.names('#ch'),P.q()],[['Keep','Mulligan'],'Keep this hand? You are on the draw.']);
    await P.press('Mulligan');await comes(P,V('keep'),6);await P.press('Keep');
    eq(P.posts().map(p=>p.answer),['#1','#0']);
    const other=ask('choose',[way('yes','text'),way('no','text')]);other.question.title='Use it?';
    await comes(P,other,7);eq(P.names('#ch'),['yes','no'])},
async waitsFor(){
    for(const me of['Ada','Ben']){
        const foe=me=='Ada'?'Ben':'Ada';let n=0;
        const at=(turn,active,phase,more)=>{const f=picture(Object.assign({turn,active,phase,nlog:++n,at:n},more));return f};
        const attack=turn=>{const f=at(turn,me,'COMBAT_DECLARE_BLOCKERS');f.players[0].bf=[{i:5,n:'Ox',pt:'2/2',a:foe}];return f};
        const rows=[[at(0,me,''),`${foe} is choosing whether to keep their hand.`],
            [at(1,me,'MAIN1',{stack:[{n:'Shock',by:me}]}),`${foe} may answer Shock.`],
            [at(1,foe,'MAIN1',{stack:[{n:'',by:foe}]}),`${foe} may answer what is on the stack.`],
            [attack(1),`${foe} may choose blocks.`],
            [at(1,me,'COMBAT_DECLARE_BLOCKERS'),'It is your declare blockers step.'],
            [at(2,foe,'COMBAT_DECLARE_ATTACKERS'),`${foe} may choose attackers.`],
            [at(2,foe,'MAIN1'),`It is ${foe}'s first main phase.`],
            [at(3,me,'MAIN2'),'It is your second main phase.'],
            [at(3,me,'END_OF_TURN'),'It is your end step.']];
        // the owner against Forge's AI, and a friend
        for(const S of[server({people:[me],frames:[rows[0][0]],pilots:me=='Ada'?['you',"Forge's AI"]:["Forge's AI",'you']}),friend(me,{ready:true,frames:[rows[0][0]]})]){
            const P=await page(S);
            for(const[i,[f,want]]of rows.entries()){if(i)await arrives(P,f,12000);else await P.pass(1000);
                eq([P.q(),P.$('#waits').textContent],['Waiting for '+foe,want])}
            // a question takes it away
            await comes(P,V('land'),5);eq(P.$('#waits').textContent,'')}}},
async waitsNext(){
    const S=server({people:['Ada'],frames:[picture({turn:1,active:'Ada',phase:'MAIN2'})],pilots:['you',"Forge's AI"]});const P=await page(S);
    eq(P.$('#waits').textContent,'It is your second main phase.');
    Object.assign(S,{id:'next',frames:[]});await P.pass(3000);eq([P.q(),P.$('#waits').textContent],['Waiting for Ben',''],'a new game with no picture')},
async waitsHidden(){
    const told=[];
    for(const hands of[[[1,2],[3,4]],[[7,8],[9,10]]]){
        const of=(n,phase,stack)=>{const f=dealt(n,1,hands[0],hands[1],{phase,stack:stack||[]});return f};
        const S=server({frames:[of(0,'MAIN1')]}),F=friend('Ben',{ready:true,frames:[of(0,'MAIN1')]});
        for(const T of[S,F]){const P=await page(T),got=[P.$('#waits').textContent];
            for(const f of[of(1,'COMBAT_DECLARE_ATTACKERS'),of(2,'END_OF_TURN'),of(3,'MAIN1',[{n:'Shock',by:'Ada'}])]){await arrives(P,f);got.push(P.$('#waits').textContent)}
            told.push(got)}}
    assert(told[0].every(x=>x));eq(told[2],told[0],'the owner');eq(told[3],told[1],'a friend')},
async readCards(){
    const down=(id)=>({id,name:'',faceDown:true,creature:true,power:2,toughness:2});
    const view=ask('priority',[way('pass')],{cards:TYPES,hand:[{id:1,name:'Shock'},{id:2,name:'Mountain'},{id:3,name:'Mountain'}],
        stack:[{card:9,name:'Opt',by:'Ben',text:'x'},{card:10,name:'',by:'Ben',text:'Face-down'}]});
    view.you.battlefield=[bear(4,'Bear'),bear(5,'Bear'),Object.assign(down(6),{under:'Pit'})];
    view.them.battlefield=[down(7),bear(8,'Bear',{mine:false})];view.them.handSize=2;
    const S=server({decision:5,view});const P=await page(S);
    const rows=Q=>Q.$('#rows').children.map(r=>r.tagName=='H2'?r.textContent:r.children.filter(e=>e.tagName!='IMG').flatMap(w=>w.children.map(x=>x.textContent)));
    const button=P.$('#read');eq([button.tagName,button.hidden],['BUTTON',false]);
    button.focus();eq(await P.key('Enter',false,button),false,'Enter is the click of a button');
    eq(await P.key(' ',false,button),false,'and so is Space');
    await P.click(button);eq([P.$('#heap').open,P.$('#ht').textContent,P.document.activeElement===P.$('#shut')],[true,'The cards in play',true]);
    const mountain=['Mountain \u00d72','Basic Land - Mountain','{T}: Add {R}.'],nameless=['A face-down card'],one=['Bear  {1}{G}','Creature - Bear','It sleeps.'];
    eq(rows(P),['The stack',['Opt  {U}','Instant','Draw.'],nameless,
        'Your hand',mountain,['Shock  {R}','Instant','Shock deals 2 damage.'],
        'Your side',['Bear \u00d72  {1}{G}','Creature - Bear','It sleeps.'],nameless,
        'The other side',nameless,one]);
    assert(!P.$('#rows').textContent.includes('Pit'),'what lies face down has no name');
    eq(await P.key('Escape'),true);eq([P.$('#heap').open,P.document.activeElement===button],[false,true]);
    await P.click(button);await P.click(P.$('#shut'));eq([P.$('#heap').open,P.document.activeElement===button],[false,true]);
    // it follows the board, and a question waits behind it
    await P.click(button);const next=JSON.parse(JSON.stringify(view));next.stack=[];next.hand=[{id:1,name:'Shock'}];
    await comes(P,next,6);eq([P.$('#heap').open,rows(P).slice(0,2)],[true,['Your hand',['Shock  {R}','Instant','Shock deals 2 damage.']]]);
    await P.click(P.$('#shut'));await P.press('Pass');eq(P.posts()[0].decision,6);
    // a watcher sees both hands, and Hands takes them away
    const f=picture();f.players[0].hand=[{i:1,n:'Shock'}];f.players[1].hand=[{i:2,n:'Opt'}];f.players[1].bf=[{i:3,n:'Bear',pt:'2/2'}];
    const W=await page(watched(f,{cards:TYPES}));await W.click(W.$('#read'));
    const heads=()=>W.$('#rows').querySelectorAll('h2').map(e=>e.textContent);
    eq(heads(),["Ada's hand","Ben's hand","Ben's side"]);
    await W.click(W.$('#shut'));await W.press(W.$('#hands'));await W.click(W.$('#read'));eq(heads(),["Ben's side"]);
    // a friend: their own hand and not the owner's
    const F=await page(friend('Ben',{ready:true,cards:TYPES,frames:[f]}));await F.click(F.$('#read'));
    eq(F.$('#rows').querySelectorAll('h2').map(e=>e.textContent),['Your hand','Your side']);assert(!F.$('#rows').textContent.includes('Shock'));
    // no board, no button
    const E=await page(server({id:'',people:null,frames:[],running:false}));eq(E.$('#read').hidden,true)},
async landsLeft(){
    const names=['Shock','Mountain','Bear','Island','Mountain','Pit'],want=['Mountain','Mountain','Island','Shock','Bear','Pit'];
    const view=ask('priority',[1,3,4].map((i,k)=>({id:'#'+k,kind:'play',card:{id:i+1,name:names[i],zone:'Hand',mine:true}})).concat(way('pass')),
        {cards:TYPES,hand:names.map((n,i)=>({id:i+1,name:n}))});
    const S=server({decision:5,view,cards:TYPES});const P=await page(S);
    eq(inHand(P),want);
    // Tab follows the elements. The buttons keep the order of the table
    eq(P.names('#ch').filter(n=>n.startsWith('Play')),[]);
    eq(P.$('#ch').querySelectorAll('button').map(P.words),['Play Mountain \u00d72','Play Island']);
    await P.click(P.$('.me').querySelectorAll('.h>.c').find(e=>e.dataset.i=='5'));eq(P.posts()[0].answer,'#2');
    const f=picture();for(const p of f.players)p.hand=names.map((n,i)=>({i:(p.name=='Ada'?0:10)+i+1,n}));
    for(const live of[true,false]){const W=await page(watched(f,{cards:TYPES,live}));eq([inHand(W,'.me'),inHand(W,'.them')],[want,want],live?'watched':'a replay')}
    // while you choose whether to keep it
    const keep=V('keep');keep.hand=view.hand;keep.cards=TYPES;
    const K=await page(server({decision:5,view:keep}));eq(inHand(K),want)},
async newCards(){
    const S=watched(dealt(0,0,[1,2],[20]),{cards:{}});const P=await page(S);
    const is=(want,how)=>eq(tagged(P),want,how);
    is([],'the first hand');
    await soon(P,dealt(1,0,[3,4],[20]));is([],'after a mulligan');
    eq(P.$('.me').querySelectorAll('.h>.fx-in'),[],'the new hand does not drop in');
    await arrives(P,dealt(2,1,[3,4],[20]));is([]);
    // the last picture before turn 1 can still hold the hand before the mulligan
    const M=watched(dealt(0,0,[8,9],[]),{cards:{}});const O=await page(M);await arrives(O,dealt(1,1,[1,2],[]));eq(tagged(O),[],'the first turn after a mulligan');
    await soon(P,dealt(3,2,[3,4,5],[20,21]));is([5],'drawn');eq(tagged(P,'.them'),[21]);
    const card=P.$('.me').querySelectorAll('.h>.c').find(e=>e.dataset.i=='5');
    eq(card.querySelector('.fresh').textContent,'new');assert(card.classList.contains('fx-in'),'it drops in');
    assert(!P.$('.me').querySelectorAll('.h>.c')[0].classList.contains('fx-in'));
    await arrives(P,dealt(4,2,[3,4,5,6,7],[20,21]));is([5,6,7],'two at once');
    await arrives(P,dealt(5,2,[4,5,6,7],[20,21]));await arrives(P,dealt(6,2,[3,4,5,6,7],[20,21]));is([3,5,6,7],'one that came back');
    await arrives(P,dealt(7,3,[3,4,5,6,7],[20,21]));is([],'the next turn');
    await arrives(P,dealt(8,3,[3,4,5,6,7,8],[20,21]));is([8]);
    const again=await page(S);eq(tagged(again),[],'a page just loaded');
    await arrives(again,dealt(9,3,[3,4,5,6,7,8,9],[20,21]));eq(tagged(again),[9]);
    // a person's seat: a card of the question's board, and what a screen reader hears
    const view=ask('priority',[{id:'#0',kind:'play',card:{id:2,name:'Mountain',zone:'Hand',mine:true}},way('pass')],{turn:2,hand:[{id:1,name:'Shock'},{id:2,name:'Mountain'}]});
    const T=server({frames:[dealt(0,1,[1],[])]});const Q=await page(T);
    T.frames.push(dealt(1,2,[1,2],[]));await comes(Q,view,5,{pictures:2});await Q.pass(8000);
    eq(tagged(Q),[2]);assert(Q.label(Q.card('Mountain','.me')).includes('. new'),Q.label(Q.card('Mountain','.me')));
    eq(Q.$('.them').querySelectorAll('.fresh'),[])},
async hiddenSays(){
    for(const more of[false,true]){
        const got=[];
        for(const names of[['Mountain','Island','Shock'],['Shock','Bear','Opt']]){
            const of=(n,turn,count)=>{const f=picture({turn,nlog:n,at:n});f.players[1].hand=names.slice(0,count).map((name,i)=>({i:n*10+i,n:name}));return f};
            // a person's page gets the other hand as backs, as the server sends it
            const all=[];
            for(const S of[server({frames:[of(0,1,2)],cards:TYPES}),friend('Ada',{ready:true,frames:[of(0,1,2)],cards:TYPES})]){
                const P=await page(S,more),look=()=>seen(P.$('.them .h'));
                all.push(look());await soon(P,of(1,2,3));all.push(look());
                eq([P.$('.them').querySelectorAll('.fresh,.fx-in'),P.$('.them .h').querySelectorAll('[data-i],[data-n]')],[[],[]])}
            got.push(all)}
        eq(got[1],got[0],more?'a narrow window':'a wide one')}},
async turnText(){
    // for a seat, a friend and who watches
    for(const[who,S]of[['seat',server({frames:[dealt(0,1,[],[])]})],['friend',friend('Ben',{ready:true,frames:[dealt(0,1,[],[])]})],['watcher',watched(dealt(0,1,[],[]))]]){
        const P=await page(S),all=flights(P),box=P.$('#whoseturn');
        eq(box.textContent,'',who+': a load');
        await arrives(P,dealt(1,2,[],[],{active:'Ben'}),300);await P.pass(who=='seat'?4000:200);eq(all,["Ben's turn"],who);
        await arrives(P,dealt(2,2,[],[],{active:'Ben'}),2000);eq([all.length,box.textContent],[1,''],who+': once, and gone');
        await soon(P,dealt(3,3,[],[]));eq([all.at(-1),box.children.length],["Ada's turn",1],who);
        if(who=='friend'){await arrives(P,dealt(4,4,[],[],{active:'Ben'}),4000);eq([all.length,all.at(-1)],[3,"Ben's turn"],who)}
        if(who=='watcher'){await soon(P,dealt(4,4,[],[],{active:'Ben'}));
            eq([box.children.map(e=>e.textContent),all.length],[["Ben's turn"],3],who+': the newer replaces the older');await P.pass(1300);eq(box.textContent,'');
            // a look back and Live are jumps
            await P.press(P.$('#prev'));await P.press(P.$('#live'));await P.pass(600);eq(all.length,3,who+': no jump')}}
    // the question's board is a turn ahead of the pictures, and then they are behind it again
    const A=server({frames:[dealt(0,1,[],[])]});const Q=await page(A),named=flights(Q);
    await comes(Q,ask('priority',[way('pass')],{turn:2,yourTurn:false}),5,{pictures:1});await Q.pass(4000);eq(named,["Ben's turn"],'from the question');
    await Q.press('Pass');await Q.pass(2000);
    await arrives(Q,dealt(1,1,[],[]),3000);await arrives(Q,dealt(2,2,[],[],{active:'Ben'}),4000);eq(named,["Ben's turn"],'once');
    const frames=[dealt(0,0,[],[]),dealt(1,1,[],[]),dealt(2,1,[],[]),dealt(3,2,[],[],{active:'Ben'})];
    const S=server({people:null,live:false,frames});const P=await page(S),all=flights(P);
    eq(all,[],'a replay just loaded');
    const press=async id=>{await P.press(P.$(id));await P.pass(100)};
    const slide=async i=>{P.$('#pos').oninput({target:{value:String(i)}});await settle()};
    await slide(0);eq(all,[],'a replay opens at its end');
    await press('#next');eq(all,["Ada's turn"]);await press('#next');eq(all.length,1);await press('#next');eq(all.at(-1),"Ben's turn");
    await press('#prev');eq(all.length,2,'a step back');await press('#next');eq(all.length,3);
    await slide(0);await slide(3);eq(all.length,3,'the slider');
    // it plays from the start
    await slide(0);await press('#play');await P.pass(5000);eq(all.slice(3),["Ada's turn","Ben's turn"])},
});
// spec 085, the end of a game: the pictures of a game of turns, Ada's and Ben's in turn, with these lines in the last
const ended=(turns,lines,life)=>{const out=[];for(let n=1;n<=turns;n++){const who=n%2?'Ada':'Ben',f=picture({turn:n,active:who,nlog:n,at:n,log:[`Turn: Turn ${n} (${who})`,...n==turns?lines||[]:[]]});
    if(n==turns)for(const p of f.players)p.life=(life||{})[p.name]??20;out.push(f)}return out};
// #end: where it stands, and its lines
const endOf=P=>{const e=P.root.all().find(e=>e.id=='end');return e?[e.parent.id,...e.children.map(c=>c.textContent)]:null};
// the page of the winner, of the loser and of who watches, with this finished game
const sides=async(game,f)=>{for(const[who,S]of[['Ada',server(Object.assign({live:false},game))],['Ben',server(Object.assign({live:false,people:['Ben']},game))],
    ['',watched(game.frames[0],Object.assign({live:false},game))]])f(await page(S),who,S)};
Object.assign(SCENARIOS,{
async theEnd(){
    const rows=[['life',{Ben:-3},["Ben's life went to 0 on your turn 2.","Your life went to 0 on Ada's turn 2.","Ben's life went to 0 on Ada's turn 2."]],
        ['library',{},["Ben could not draw a card on your turn 2.","You could not draw a card on Ada's turn 2.","Ben could not draw a card on Ada's turn 2."]],
        ['conceded',{},["Ben conceded on your turn 2.","You conceded on Ada's turn 2.","Ben conceded on Ada's turn 2."]],
        ['',{Ben:0},['The game ended on your turn 2.',"The game ended on Ada's turn 2.","The game ended on Ada's turn 2."]]];
    const first={Ada:'You win',Ben:'You lose','':'Ada wins'};
    for(const[why,life,lines]of rows)await sides({frames:ended(3,[],life),result:'Ada wins on turn 3',ended:why},(P,who)=>{
        eq(endOf(P),[who?'words':'mid',first[who],lines[['Ada','Ben',''].indexOf(who)]],why+' '+who);
        if(who)eq([P.q(),P.panel()],['',true]);else eq(P.root.all().filter(e=>e.id=='big'),[])});
    // a replay from before has no such field: the life in the last picture says it, and nothing else does
    for(const[life,line]of[[{Ben:0},"Ben's life went to 0 on Ada's turn 2."],[{Ben:1},"The game ended on Ada's turn 2."]]){
        const P=await page(watched(ended(1)[0],{live:false,frames:ended(3,[],life),result:'Ada wins on turn 3'}));eq(endOf(P),['mid','Ada wins',line],'old')}
    const D=await page(server({live:false,frames:ended(3,[],{Ada:0,Ben:0}),result:'draw wins on turn 3',ended:''}));
    eq(endOf(D),['words','Draw','The game ended on your turn 2.']);
    // a friend is told as the owner is, and a game shows it at its last picture only
    const F=await page(friend('Ben',{ready:true,live:false,frames:ended(3),result:'Ada wins on turn 3',ended:'conceded'}));
    eq(endOf(F),['words','You lose',"You conceded on Ada's turn 2."]);
    const W=await page(watched(ended(1)[0],{live:false,frames:ended(3),result:'Ada wins on turn 3',ended:'life'}));
    await W.press(W.$('#prev'));eq(endOf(W),null,'a step back');await W.press(W.$('#next'));eq(endOf(W)[1],'Ada wins');
    // the game ends while it is followed
    const S=server({decision:5,view:V('land'),frames:ended(2)});const P=await page(S);eq(endOf(P),null,'while it goes on');
    S.frames.push(ended(3)[2]);Object.assign(S,{live:false,result:'Ada wins on turn 3',ended:'library',decision:0});await P.pass(10000);
    eq([endOf(P),P.q()],[['words','You win','Ben could not draw a card on your turn 2.'],'']);
    eq(P.root.all().filter(e=>e.id=='end').length,1)},
async lastBlow(){
    const hit=(n,to,card)=>`Damage: ${card||'Nova Hellkite'} (41) deals ${n} combat damage to ${to||'Ben'}.`,life=(a,b)=>`Life: Life: Ben ${a} > ${b}`;
    const rows=[[[hit(2),hit(4,'Ben','Emberheart Challenger'),life(6,0)],'Emberheart Challenger, 4','the last of them'],
        [[hit(4),life(4,0),'Damage: Shock (7) deals 2 damage to Spider Token (124).'],'Nova Hellkite, 4','a creature is no player'],
        [[hit(4),life(4,0),life(0,-1)],'Nova Hellkite, 4','a loss after the end'],
        [['Damage: Lightning Strike (3) deals 3 damage to Ben.',life(3,0)],'Lightning Strike, 3','no combat'],
        [[hit(2),life(6,4),life(4,0)],'','the last life went without damage'],
        [[life(4,0)],'','lost life alone'],
        [[hit(4,'Ada'),life(4,0)],'','the other player was hit']];
    for(const[lines,blow,how]of rows){const P=await page(server({live:false,frames:ended(3,lines,{Ben:0}),result:'Ada wins on turn 3',ended:'life'}));
        eq(endOf(P).slice(3),blow?[`The last damage: ${blow}.`]:[],how)}
    // damage of an earlier turn did not end it, and another end has no last blow
    const early=ended(3,[life(4,0)],{Ben:0});early[1].log.push(hit(9));
    for(const game of[{frames:early,ended:'life'},{frames:ended(3,[hit(4),life(4,0)]),ended:'library'},{frames:ended(3,[hit(4),life(4,0)]),ended:'conceded'}]){
        const P=await page(server(Object.assign({live:false,result:'Ada wins on turn 3'},game)));eq(endOf(P).length,3,game.ended)}
    // lines that came with different pictures of the turn
    const split=ended(3,[hit(4)],{Ben:0});split.push(picture({turn:3,nlog:4,at:4,log:[life(4,0)],players:split[2].players}));
    const Q=await page(server({live:false,frames:split,result:'Ada wins on turn 3',ended:'life'}));eq(endOf(Q)[3],'The last damage: Nova Hellkite, 4.')},
async otherEnds(){
    // void: as today, without #end
    for(const why of['',undefined]){const game={live:false,frames:ended(3),result:'Game not finished',ended:why};
        const P=await page(server(game));eq([endOf(P),P.q()],[null,'Game not finished']);
        const W=await page(watched(ended(1)[0],game));eq([endOf(W),W.$('#big').textContent],[null,'Game not finished'])}
    const stopped={live:false,frames:ended(3),result:'Game not finished',ended:'stopped'};
    await sides(stopped,(P,who)=>{eq(endOf(P),[who?'words':'mid','The game was stopped.'],who);if(who)eq(P.q(),'')});
    // spec 080: the line for a friend and Play again stand below
    const F=await page(friend('Ben',{ready:true,live:false,frames:ended(3),result:'Ada wins on turn 3',ended:'life'}));
    const words=F.$('#words').children.map(c=>c.id);assert(words.indexOf('end')<words.indexOf('later')&&words.indexOf('end')<words.indexOf('rematch'),words);
    eq([F.$('#later').hidden,F.$('#later').textContent],[false,'Keep this page open. If your friend starts another game, it begins here.']);
    // the next game takes its place
    const S=server({decision:5,view:V('land'),frames:ended(2)});const P=await page(S);
    S.frames.push(ended(3)[2]);Object.assign(S,{live:false,result:'Ada wins on turn 3',ended:'life',decision:0});await P.pass(10000);assert(endOf(P));
    Object.assign(S,{id:'next',live:true,result:'',ended:'',frames:[picture()]});await P.pass(3000);eq([endOf(P),P.q()],[null,'Waiting for Ben'])},
});
// spec 092
const turns=(...lines)=>lines.map(text=>({kind:'log',text}));
// a priority question of Ada's, with these life totals and what was said since the question before
const asked=(turn,mine,said,more)=>ask('priority',[way('pass'),way('next'),way('turn')],Object.assign({turn,yourTurn:mine,phase:mine?'MAIN2':'COMBAT_DECLARE_ATTACKERS',
    you:{name:'Ada',life:20,battlefield:[]},them:{name:'Ben',life:20,battlefield:[]},stack:[],said:said||[]},more));
const since=P=>P.$('#since ul').querySelectorAll('li').map(l=>l.own+l.children.filter(c=>c.tagName!='BUTTON').map(c=>c.textContent).join(''));
const forgeLine=n=>`Forge put your ${n} triggers in order.`;
// what a person sees of a question about the order
const noQuestion=(P,why)=>eq([P.$('#q').textContent.startsWith('Your move'),P.$('#ch').children,P.$('#ask').classList.contains('yours'),P.document.title,P.$('#fold').hidden,P.$('#forgeit').hidden],
    [false,[],false,'Magic table',true,true],why);
// spec 105: what was countered, which modes, and what paying for ward buys
{
const DOOM=['Turn: Turn 2 (Ben)','Add To Stack: Ada cast Doom Blade targeting [Bear (3)]','Add To Stack: Ben cast Counterspell targeting [Doom Blade (4)]',
    'Zone Change: Send countered spell to graveyard','Land: Ben played Island (9)'];
const NEWS=[{n:'Doom Blade',by:'Ada'},{n:'Deceit',by:'Ada',ability:true},{n:'',by:'Ben'}];
const SAID=[...turns(...DOOM),{kind:'countered',text:'Ada Doom Blade'},{kind:'countered',text:'Ada ability of Deceit'},{kind:'countered',text:'Ben '},...turns('Turn: Turn 3 (Ada)')];
const inLog=P=>P.$('#acts').querySelectorAll('.act').map(e=>[e.firstChild.textContent,...e.children.filter(c=>c.className=='mo').map(c=>c.textContent)]);
const went=P=>P.$('#went').textContent;
const first=asked(1,true,[]),then=said=>asked(3,true,said);
const pictures=(log,news)=>[picture(),picture(Object.assign({turn:2,active:'Ben',at:1,log,nlog:log.length},news))];
// the same table for either seat: the person's page, or the friend's
async function table(seat,log,news,said){
    const S=seat=='Ada'?server({decision:5,view:first,frames:[picture()]}):friend('Ben',{ready:true,decision:5,view:first,frames:[picture()]});
    const P=await page(S);await P.press('Pass');
    await comes(P,then(said),6,{frames:pictures(log,news),pictures:2});await P.pass(8000);return P}
Object.assign(SCENARIOS,{
async whatWasCountered(){
    for(const[seat,words]of[['Ada',['Your Doom Blade was countered.','Your ability of Deceit was countered.',"Ben's face-down card was countered."]],
        ['Ben',["Ada's Doom Blade was countered.","Ada's ability of Deceit was countered.",'Your face-down card was countered.']]]){
        const P=await table(seat,DOOM,{countered:NEWS},SAID),mine=l=>l.endsWith(' was countered.');
        // the log, where the spell stands after what countered it
        const lines=inLog(P).map(l=>l[0]);eq(lines.filter(mine),words,seat);
        const at=lines.indexOf(words[0]);
        assert(at>lines.findIndex(l=>l.startsWith('Ben cast Counterspell'))&&at<lines.indexOf('Ben played Island'),lines.join('\n'));
        const told=since(P);eq(told.filter(mine),words,seat+' since');
        assert(told.indexOf(words[0])>told.findIndex(l=>l.startsWith('Ben cast Counterspell')),told.join('\n'));
        // the gold line, each once
        eq(went(P).split('\n').map(l=>l.replace('Since your last action: ','')).filter(mine),words,seat+' gold')}
    // an old replay has Forge's line and no more
    const R=await page(watched(picture(),{frames:pictures(DOOM,{}),live:false,hash:'#g1'}));await R.pass(100);
    eq(inLog(R).filter(l=>/countered/.test(l[0])),[])},
// spec 116: a mode says what it is aimed at, and the page shows it wherever the modes stand
async modesWithTargets(){
    const cast='Add To Stack: Ben cast Boros Charm',log=['Turn: Turn 2 (Ben)',cast];
    const mo=['Boros Charm deals 4 damage to target player or planeswalker. → Ada','Target creature gains double strike until end of turn. → a face-down card, Grizzly Bears'];
    const stacked=P=>stackOf(P).map(e=>e.querySelectorAll('.mo').map(m=>m.textContent)),line='Ben cast Boros Charm';
    const news={chose:[{n:'Boros Charm',by:'Ben',mo}]},said=[...turns(log[0],cast),{kind:'chose',text:['Ben Boros Charm',...mo].join('\n')},...turns('Turn: Turn 3 (Ada)')];
    // the person who is asked, with the spell on the stack, and both lists
    const view=asked(1,false,[],{stack:[{card:3,name:'Boros Charm',by:'Ben',text:'x',kind:'spell',modes:mo}]});
    eq(stacked(await page(server({decision:5,view,frames:[picture()]}))),[mo]);
    const P=await table('Ada',log,news,said);
    eq(inLog(P).filter(l=>l[0]==line),[[line,...mo]]);
    eq(since(P).filter(l=>l.startsWith('\u2003')),mo.map(m=>'\u2003'+m));
    // who watches, and a saved game
    const W=await page(server(replayed([{n:'Boros Charm',by:'Ben',d:'x',kd:'spell',mo}])));
    eq(stacked(W),[mo])},
async whichModes(){
    const cast='Add To Stack: Ben cast Three Steps Ahead',log=['Turn: Turn 2 (Ben)',cast,cast];
    const one=['Draw a card.','Draw a card.'],two=['Counter target spell.'];
    const news={chose:[{n:'Three Steps Ahead',by:'Ben',mo:one},{n:'Three Steps Ahead',by:'Ben',mo:two}]};
    const chose=mo=>({kind:'chose',text:['Ben Three Steps Ahead',...mo].join('\n')});
    const said=[...turns(log[0],cast),chose(one),...turns(cast),chose(two),...turns('Turn: Turn 3 (Ada)')],line='Ben cast Three Steps Ahead';
    for(const seat of['Ada','Ben']){
        const P=await table(seat,log,news,said);
        eq(inLog(P).filter(l=>l[0]==line),[[line,...one],[line,...two]],seat);
        eq(since(P).slice(1,-1),[line,...one.map(m=>'\u2003'+m),line,...two.map(m=>'\u2003'+m)],seat+' since');
        assert(!/Draw a card|Counter target/.test(went(P)),went(P))}
    // who watches, with each spell in a picture of its own, and an old replay
    const at=(n,chose)=>picture({turn:2,active:'Ben',at:n,log:n==1?log.slice(0,2):[cast],chose});
    const W=await page(watched(picture(),{frames:[picture(),at(1,[news.chose[0]]),at(2,[news.chose[1]])],live:false,hash:'#g1'}));await W.pass(100);
    W.$('#pos').value=2;W.$('#pos').oninput({target:W.$('#pos')});await W.pass(100);
    eq(inLog(W).filter(l=>l[0]==line),[[line,...one],[line,...two]],'watched');
    const R=await page(watched(picture(),{frames:pictures(log,{}),live:false,hash:'#g1'}));await R.pass(100);
    eq(inLog(R).filter(l=>l.length>1),[]);
    // news that come a picture after the cast line go to the latest such line, not to an older one without modes
    const later=(n,log,more)=>picture(Object.assign({turn:2,active:'Ben',at:n,log},more));
    const L=await page(watched(picture(),{frames:[picture(),later(1,[log[0],cast]),later(2,[cast]),later(3,[],{chose:[news.chose[0]]})],live:false,hash:'#g1'}));await L.pass(100);
    L.$('#pos').value=3;L.$('#pos').oninput({target:L.$('#pos')});await L.pass(100);
    eq(inLog(L).filter(l=>l[0]==line),[[line],[line,...one]],'a picture later')},
async payingForWard(){
    const yesNo=title=>{const v=ask('yesno',[{id:'yes',kind:'text',label:'yes'},{id:'no',kind:'text',label:'no'}],{cards:CARDS,
        stack:[{card:4,name:'Emeritus of Ideation',by:'Ben',text:'Ward {2} (Whenever this creature becomes the target of a spell or ability an opponent controls, counter it unless that player pays {2}.)'},
        {card:3,name:'Doom Blade',by:'Ada',text:'Doom Blade (3) - Destroy Emeritus of Ideation (4).'}]});v.question.title=title;v.you.life=v.them.life=20;return v};
    const labels=P=>P.names('#ch').length?P.names('#ch'):P.names();
    for(const[cost,yes]of[['{2}','Pay {2}'],['Pay 3 life','Pay 3 life']]){
        const P=await page(server({decision:5,view:yesNo(`Pay ${cost} for Tomakul Honor Guard: ? If not, your Doom Blade is countered.`),cards:CARDS}));
        eq([P.q(),labels(P)],[`${yes} for Tomakul Honor Guard? If not, your Doom Blade is countered.`,[yes,'Do not pay']]);
        eq(P.$('#mid').querySelectorAll('.ward').length,0,'nothing is left to keep ready')}
    // nor while what pays it is picked, but a cost of another card leaves it
    for(const[title,notes]of[['COST for Emeritus of Ideation: discard a card',0],['COST for Doom Blade: discard a card',1]]){
        const v=yesNo(title);v.question.kind='choose';v.question.choices=[{id:'#0',kind:'card',label:'Shock',card:{id:9,name:'Shock',zone:'Hand',mine:true}}];
        const C=await page(server({decision:5,view:v,cards:CARDS}));
        eq(C.$('#mid').querySelectorAll('.ward').length,notes,title)}
    // what counts on nothing of yours asks as before
    const Q=await page(server({decision:5,view:yesNo('Pay {2} for Tomakul Honor Guard: ?'),cards:CARDS}));
    eq(labels(Q),['yes','no'])},
async startsWithMe(){
    const decks=['control_lantern','red'],store=keeps();
    const menu=more=>server(Object.assign({id:'',people:null,frames:[],running:false,decks,store},more));
    const seats=P=>[P.$('#ada').value,P.$('#ben').value];
    const S=menu(),P=await page(S);eq(seats(P),['me','ai']);
    P.$('#ada').value='ai';P.$('#ada').onchange();await P.press(P.$('#go'));
    eq(seats(await page(menu())),['ai','ai'],'what was chosen comes first');
    // where nobody can sit down, there is no Me to start with
    const old=await page(menu({person:false,store:keeps()}));
    eq([old.$('#ada').children.map(o=>o.value).includes('me'),old.$('#ada').value],[false,'ai'])}})}
Object.assign(SCENARIOS,{
async triggersByForge(){
    const S=server({decision:5,view:triggers(3)});
    // while the answer is on its way, and after it
    let free;S.hold=new Promise(r=>free=r);const P=await page(S);
    eq(S.posts,[['/answer',{as:'Ada',game:'g1',decision:5,answer:'#0;#1;#2'}]],'the choices as they stand');
    noQuestion(P,'on its way');eq(P.q(),'Waiting for Ben');
    S.hold=null;free();await settle();await P.pass(3000);
    eq([S.posts.length,since(P),P.$('#since').hidden],[1,[forgeLine(3)],false]);noQuestion(P,'answered');
    eq(P.$('#since ul').querySelectorAll('button').map(b=>b.textContent),['Order them myself']);
    // what was told with the order question is still there at the next question, and the line in its place
    await comes(P,asked(1,true,turns('Land: Ben played Swamp (3)'),{phase:'MAIN1'}),6);await P.press('Pass');
    const order=triggers(2);order.turn=2;order.said=turns('Turn: Turn 2 (Ben)','Land: Ben played Island (4)');await comes(P,order,7);
    eq([S.posts.length,S.posts[2][1].answer,S.posts[2][1].decision],[3,'#0;#1',7]);
    const next=asked(3,true,turns('Turn: Turn 3 (Ada)'));await comes(P,next,8,{frames:[picture(),picture({turn:2,active:'Ben',at:1}),picture({turn:3,at:2})],pictures:3});await P.pass(8000);
    eq(since(P),["Ben's turn 1",'Ben played Island',forgeLine(2),"Ada's turn 2"]);
    // the gold line tells since your last action, which was the pass, and not since the order
    eq(P.$('#went').textContent,'Since your last action: There was no attack: none of your creatures could.\nBen played Island.');
    eq(S.posts.length,3,'no other question is answered')},
async triggersOnceForADecision(){
    // the table asks again, with why it refused: the person answers
    for(const more of[{said:[{kind:'error',text:'need each one once'}]},{problem:'not an answer'}]){
        const view=triggers(2);if(more.said)view.said=more.said;
        const S=server(Object.assign({decision:5,view},more.problem?more:{}));const P=await page(S);await P.pass(2000);
        eq([S.posts.length,P.q()],[0,'Which of your triggers happens first? Pick them in that order.'],JSON.stringify(more))}
    // an answer that does not arrive: the question is shown, and nothing is sent again
    const S=server({decision:0,view:null});const P=await page(S);S.down=true;
    const down=serveDown=>{S.down=serveDown};
    down(false);let free;S.hold=new Promise((r,no)=>free=no);await comes(P,triggers(2),5);eq(S.posts.length,1);
    S.hold=null;free(Error('lost'));await settle();await P.pass(3000);
    eq([S.posts.length,P.q(),P.$('#forgeit').hidden,P.$('#told').textContent],[1,'Which of your triggers happens first? Pick them in that order.',false,'']);
    // a page loaded again while the question is still open answers it again, as it has not been answered
    const again=await page(S);eq(S.posts.length,2);again.S.posts.length=0;S.decision=0;await page(S);eq(S.posts,[],'and not one that is answered')},
async triggersAskedAgain(){
    // the answer is accepted, and the table asks the same decision again, with no word of why
    const S=server({decision:5,view:triggers(2)});let free;S.hold=new Promise(r=>free=r);const P=await page(S);
    S.hold=null;free();await settle();S.decision=5;await P.pass(7000);
    eq([S.posts.length,P.q(),P.$('#forgeit').hidden],[1,'Which of your triggers happens first? Pick them in that order.',false])},
async triggersInTwoTabs(){
    // the other tab was first: this one's answer is refused, and nothing is shown of it
    const S=server({decision:5,view:triggers(2),refuse:'That question is no longer open.'});
    let free;S.hold=new Promise(r=>free=r);const P=await page(S);S.decision=0;S.hold=null;free();await settle();
    noQuestion(P,'refused');await P.pass(2000);noQuestion(P,'gone');
    eq([S.posts.length,P.$('#told').textContent,P.q(),since(P)],[1,'','Waiting for Ben',[]]);
    // and what was told with it is told at the next question
    const order=triggers(2);order.said=turns('Land: Ben played Island (4)');S.hold=new Promise(r=>free=r);await comes(P,order,6);S.decision=0;S.hold=null;free();await P.pass(2000);
    await comes(P,asked(1,true,turns('Land: Ada played Swamp (5)')),7);eq(since(P),['Ben played Island','Ada played Swamp'])},
async triggerSetting(){
    const store=keeps(),S=server({decision:5,view:triggers(2),store});const P=await page(S);
    const box=(Q=P)=>Q.$('#myorder').checked,mine='Which of your triggers happens first? Pick them in that order.';
    eq([box(),S.posts.length,store.all],[true,1,{}],'Forge, for who never chose');
    await P.press(P.$('#since ul').querySelector('button'));
    eq([box(),S.posts.length,store.all,P.$('#since ul').querySelectorAll('button')],[false,1,{triggers:'own'},[]],'for the next time');
    await comes(P,triggers(2),6);eq([S.posts.length,P.q(),P.$('#forgeit').hidden,P.$('#forgeit').textContent],[1,mine,false,'Let Forge do it']);
    // after a reload it is as it was left
    const R=await page(S);eq([box(R),R.q(),S.posts.length],[false,mine,1]);
    // not within the time in which a new question takes no answer, and not by a second click
    Object.assign(S,{decision:7});for(let i=0;i<100&&R.$('#forgeit').hidden;i++)await R.pass(10);
    await comes(R,triggers(2),7);await R.press(R.$('#forgeit'),2);eq(S.posts.length,1);
    await R.press(R.$('#forgeit'));eq([S.posts.length,S.posts[1][1],box(R),store.all,since(R)],
        [2,{as:'Ada',game:'g1',decision:7,answer:'#0;#1'},true,{triggers:'auto'},[forgeLine(2)]]);
    // the box
    const box2=R.$('#myorder');box2.checked=false;box2.onchange();eq(store.all,{triggers:'own'});await comes(R,triggers(2),8);eq([S.posts.length,R.q()],[2,mine]);
    box2.checked=true;box2.onchange();eq(store.all,{triggers:'auto'});await comes(R,triggers(2),9);eq(S.posts.length,3);
    // without a place to keep it, the choice holds until the page is loaded again
    const N=await page(server({decision:5,view:V('land')})),n=N.$('#myorder');eq(n.checked,true);n.checked=false;n.onchange();await comes(N,triggers(2),6);eq(N.S.posts.length,0);
    // the button stands at the order question alone
    const L=await page(server({decision:5,view:V('land'),store:keeps({triggers:'own'})}));eq(L.$('#forgeit').hidden,true);
    // a friend's page has its own, and answers with its link
    const kept=keeps(),T=friend('Ben',{store:kept,ready:true,frames:[picture()],decision:5,view:triggers(2)}),F=await page(T);
    eq([box(F),T.posts,kept.all],[true,[['/answer',{game:'friend-1',decision:5,answer:'#0;#1'}]],{}]);
    assert(T.all.filter(x=>x[0]=='/answer').every(x=>x[1]['X-Magic-Seat']==KEY));
    await F.press(F.$('#since ul').querySelector('button'));eq([kept.all,store.all],[{triggers:'own'},{triggers:'auto'}])},
async triggerRefused(){
    const S=server({decision:5,view:triggers(2),refuse:'That is not an answer to this question.'});const P=await page(S);await P.pass(2000);
    eq([S.posts.length,P.q(),P.$('#forgeit').hidden,P.$('#told').textContent,since(P)],[1,'Which of your triggers happens first? Pick them in that order.',false,'',[]]);
    // the person answers it, or asks Forge again
    S.refuse='';await P.press(P.$('#forgeit'));eq([S.posts.length,since(P)],[2,[forgeLine(2)]])},
async whoseTurn(){
    const look=P=>{const half=x=>{const s=P.$(x),b=s.querySelector('.who').dataset.badge;return[s.classList.contains('turn'),b||'']};
        return[half('.me'),half('.them'),P.$('#ask').classList.contains('yours'),P.$('#q').textContent,P.document.title]};
    const pic=(turn,active)=>picture({turn,active,at:turn});
    const S=server({decision:5,view:asked(1,true,[],{phase:'MAIN1'}),frames:[pic(1,'Ada')]});const P=await page(S);const on='Your move - Magic table';
    eq(look(P),[[true,'Your turn'],[false,''],true,'Your move: your first main phase.',on],'your turn, a question');
    await P.press('Pass');await P.pass(1000);
    eq(look(P),[[true,'Your turn'],[false,''],false,'Waiting for Ben','Magic table'],'your turn, none');
    await comes(P,asked(2,false),6,{frames:[pic(1,'Ada'),pic(2,'Ben')],pictures:2});await P.pass(8000);
    eq(look(P),[[false,''],[true,"Ben's turn"],true,"Your move: Ben's turn: after attacks.",on],"Ben's turn, a question");
    await P.press('Pass');await P.pass(1000);
    eq(look(P),[[false,''],[true,"Ben's turn"],false,'Waiting for Ben','Magic table'],"Ben's turn, none");
    // looking back, the game waits all the same, and only while it does
    await comes(P,asked(2,false),7);await P.press(P.$('#prev'));
    eq(look(P).slice(2),[true,'Your move: you are looking back. The game waits. Press Live to go on.',on]);
    S.decision=0;await P.pass(1000);eq(look(P).slice(2),[false,'You are looking back. The game waits. Press Live to go on.','Magic table']);
    // a finished game names them
    await P.press(P.$('#live'));Object.assign(S,{live:false,result:'Ada wins on turn 9'});await P.pass(3000);
    eq(look(P).slice(0,2),[[false,''],[true,"Ben's turn"]]);eq(P.document.title,'Magic table');
    // a friend
    const F=await page(friend('Ben',{ready:true,frames:[pic(2,'Ben')],decision:5,view:asked(2,true,[],{phase:'MAIN1'})}));
    eq(look(F),[[true,'Your turn'],[false,''],true,'Your move: your first main phase.',on],'a friend');
    Object.assign(F.S,{live:false,result:'Ada wins on turn 2'});await F.pass(3000);eq(look(F)[0],[true,"Ben's turn"],'a finished game');
    // who only watches, and a replay: names, and never Your
    for(const more of[{},{live:false,hash:'#g1'}]){const W=await page(watched(pic(1,'Ada'),more));
        const badges=()=>W.$('#table').querySelectorAll('.side').map(s=>[s.classList.contains('turn'),s.querySelector('.who').dataset.badge||'']);
        eq(badges().filter(x=>x[0]),[[true,"Ada's turn"]],JSON.stringify(more));eq([W.$('#ask').hidden,W.document.title],[true,'Magic table'])}
    // the opening hands have neither
    const O=await page(watched(picture({turn:0,phase:'',active:null})));eq(O.$('#table').querySelectorAll('.side').map(s=>s.classList.contains('turn')),[false,false])},
async sinceLine(){
    const pic=(turn,active,at)=>picture({turn,active,at});const own=['Ada','Ben','Ada','Ben','Ada','Ben','Ada','Ben','Ada'];
    const S=server({decision:5,view:asked(1,true,[]),frames:[pic(1,'Ada',0)],cards:{}});const P=await page(S);let n=5;
    const went=()=>P.$('#went').textContent,gone=['Your turn ended.','went by, as you asked.','went by without a question'];
    // each time: you pass, and the next question comes after Ben's turn
    const next=async(lines,more)=>{await P.press('Pass');const turn=2*(n-4)+1;
        const said=turns(`Turn: Turn ${turn-1} (Ben)`,...lines,`Turn: Turn ${turn} (Ada)`);
        const view=asked(turn,true,said,more);const frames=own.slice(0,turn).map((a,i)=>pic(i+1,a,i));
        await comes(P,view,++n,{frames,pictures:frames.length});await P.pass(8000);
        for(const x of gone)assert(!P.root.textContent.includes(x),x);return went()};
    const life=(a,b)=>`Life: Life: Ada ${a} > ${b}`,you=(l)=>({you:{name:'Ada',life:l,battlefield:[]}});
    // three things, as What happened words them
    eq(await next(['Land: Ben played Mountain (3)','Add To Stack: Ben cast Tersa Lightshatter',life(20,19)],you(19)),
        'Since your last action: Ben played Mountain.\nBen cast Tersa Lightshatter.\nYou went from 20 to 19 life.');
    // one thing, one name: the list has them under it
    eq([P.$('#since summary').textContent,P.$('#since ul').getAttribute('aria-label')],['Since your last action','Since your last action']);
    // of five, the last three
    eq(await next(['Land: Ben played Island (4)','Add To Stack: Ben cast Opt','Land: Ben played Swamp (5)','Add To Stack: Ben cast Shock targeting [Ada]',life(19,17)],you(17)),
        'Since your last action: Ben played Swamp.\nBen cast Shock -> Ada.\nYou went from 19 to 17 life.');
    // a total that the three do not tell from end to end has its own sentence
    eq(await next([life(17,15),'Land: Ben played Island (6)','Land: Ben played Island (7)','Land: Ben played Island (8)'],you(15)),
        'Since your last action: Your life went from 17 to 15.\nBen played Island.\nBen played Island.\nBen played Island.');
    // nothing, and the pictures count the turn
    eq(await next([],you(15)),"Since your last action: Ben did nothing on Ben's turn 4.");
    // a lost creature has its sentence, and is not one of the three
    const ox={id:3,name:'Ox',creature:true,zone:'Battlefield'};
    await next([],{you:{name:'Ada',life:15,battlefield:[ox]}});
    eq(await next(['Add To Stack: Ben cast Murder targeting [Ox (3)]','Zone Change: Ox (3) was put into Graveyard from Battlefield.'],you(15)),
        'Since your last action: Ben cast Murder -> Ox.\nYou lost Ox.');
    // what happened in your own turn comes first, and the sentence about an attack before it
    await P.press('Pass');const t=2*(n-4)+1;const view=asked(t+2,true,turns(life(15,14),`Turn: Turn ${t+1} (Ben)`,'Land: Ben played Island (9)',`Turn: Turn ${t+2} (Ada)`),you(14));
    await comes(P,view,++n,{frames:own.concat(['Ben','Ada','Ben','Ada','Ben','Ada']).slice(0,t+2).map((a,i)=>pic(i+1,a,i)),pictures:t+2});await P.pass(8000);
    eq(went(),'Since your last action: Your life went from 15 to 14.\nBen played Island.');
    // a line that has its full stop gets no second one
    await P.press('Pass');const u=2*(n-4)+3,caught=asked(u,true,turns(`Turn: Turn ${u-1} (Ben)`,'Add To Stack: Ben triggered Ravenous Chupacabra targeting [Ox (3)]',`Turn: Turn ${u} (Ada)`),you(14));
    await comes(P,caught,++n,{frames:Array.from({length:u},(_,i)=>pic(i+1,i%2?'Ben':'Ada',i)),pictures:u});await P.pass(8000);
    eq(went(),"Since your last action: Ben's Ravenous Chupacabra triggered at Ox.");
    // with nothing to say neither the words nor the line are there
    await P.press('Pass');await comes(P,asked(u,true,[],you(14)),++n);await P.pass(3000);eq([went(),P.$('#went').children],['',[]]);
    // what was refused has no such beginning
    S.refuse='That question is no longer open.';await P.press('Pass');eq(P.$('#told').textContent,'That question is no longer open.')},
async sinceLineTurns(){
    const after=async(view,active)=>{const S=server({decision:5,view:asked(1,true,[],{phase:'MAIN2'}),frames:[picture()]}),P=await page(S);await P.press('Pass');
        const frames=active.map((a,i)=>picture({turn:i+1,active:a,at:i}));await comes(P,view,6,{frames,pictures:frames.length});await P.pass(8000);return P.$('#went').textContent};
    // a turn that is still going on is not told of
    eq(await after(asked(2,false,turns('Turn: Turn 2 (Ben)','Land: Ben played Island (3)')),['Ada','Ben']),'');
    // a life change after Ben's turn: the step of his turn is not all of it
    const view=asked(3,true,turns('Turn: Turn 2 (Ben)','Life: Life: Ada 20 > 18','Turn: Turn 3 (Ada)','Life: Life: Ada 18 > 17'),{you:{name:'Ada',life:17,battlefield:[]}});
    eq(await after(view,['Ada','Ben','Ada']),'Since your last action: Your life went from 20 to 17.')},
async noButtonWithOwn(){
    const S=server({decision:5,view:triggers(2)}),P=await page(S),box=P.$('#myorder');box.checked=false;box.onchange();
    await comes(P,asked(1,true,[]),6);eq([since(P),P.$('#since ul').querySelectorAll('button')],[[forgeLine(2)],[]])},
async soundAtTheEnd(){
    const notes=A=>A.played.filter(x=>[523,659,784,1047,392,330,262].includes(x[0])).map(x=>x[0]);
    const WIN=[523,659,784,1047],LOSE=[392,330,262];
    const over=async(P,result,more)=>{Object.assign(P.S,{live:false,result},more);await P.pass(3000)};
    for(const[result,more,want]of[['Ada wins on turn 9',{ended:'life'},WIN],['Ben wins on turn 9',{ended:'life'},LOSE],['Ben wins on turn 9',{ended:'conceded'},LOSE],
            ['draw wins on turn 9',{},[]],['Ada wins on turn 9',{ended:'stopped'},[]],['',{ended:'stopped'},[]],['void',{},[]]]){
        const{A,P}=await seatedAt();A.time=10;await over(P,result,more);eq(notes(A),want,result+JSON.stringify(more));
        // once: not at another look, back and forth
        await P.press(P.$('#prev'));await P.press(P.$('#next'));await P.press(P.$('#live'));await P.pass(5000);eq(notes(A),want,'once')}
    // after the last hit: it ends first
    const{A,S,P}=await seatedAt();A.time=20;S.frames.push(logged([hit('Ada')],18));await over(P,'Ada wins on turn 9');
    const at=f=>{const x=A.played.find(x=>x[0]==f);assert(x,f+' in '+JSON.stringify(A.played));return x[1]};assert(at(523)>=at(140)+.16,'the hit ends first: '+JSON.stringify(A.played));
    // after the steps of the other player's last moves, and their hit: also skipped, at other speeds, and paused
    for(const how of['800','3200','160','skip','pause']){
        const{A,S,P}=await seatedAt();A.time=20;P.$('#speed').value=how>0?how:'800';
        S.frames.push(logged(['Turn: Turn 2 (Ben)','Land: Ben played Mountain (3)'],20,{turn:2,active:'Ben',at:1}),logged([cast('Ben'),hit('Ada')],0,{turn:2,active:'Ben',at:2}));
        Object.assign(S,{live:false,result:'Ben wins on turn 2',ended:'life',decision:0});
        const stepping=()=>!P.$('#end');
        for(let i=0;i<300&&+P.$('#pos').max!=2;i++)await P.pass(10);
        assert(stepping(),how+': the steps are shown');eq(notes(A),[],how+': not while they are');
        if(how=='pause'){await P.press(P.$('#play'));await P.pass(9000);eq(notes(A),[],'paused');
            // a game that is over has no Live to go back to: on by hand, to the last picture
            await P.press(P.$('#play'));for(let i=0;i<5&&stepping();i++){eq(notes(A),[],'paused, on by hand');await P.press(P.$('#next'))}}
        if(how=='skip')await P.key(' ');
        for(let i=0;i<300&&stepping();i++){eq(notes(A),[],how+': not before the result');await P.pass(100)}
        await P.pass(5000);assert(!stepping(),how+': the result');eq(notes(A),LOSE,how);
        const first=f=>{const x=A.played.find(x=>x[0]==f);return x&&x[1]};
        if(first(140)!==undefined)assert(first(392)>=first(140)+.38-1e-9,how+': the hit ends first: '+JSON.stringify(A.played));
        // nothing that was passed over is heard
        else assert(how=='skip'||how=='pause',how+': the hit is heard');
        await P.press(P.$('#prev'));await P.press(P.$('#live'));await P.pass(5000);eq(notes(A),LOSE,how+': once')}
    // a reload, with the sound awake
    const B=speakers(),R=await page(Object.assign(S,{audio:B}));await gesture(R);await R.pass(3000);eq(notes(B),[],'a reload');
    // Sound off
    const o=await seatedAt({store:keeps({sound:'off'})});await over(o.P,'Ada wins on turn 9');eq(notes(o.A),[],'off');
    // who only watches, and a replay
    const w=await listening();await over(w.P,'Ada wins on turn 9');eq(notes(w.A),[],'a watcher');
    const C=speakers(),V2=await page(watched(logged([]),{audio:C,store:keeps(),live:false,result:'Ada wins on turn 9',hash:'#g1'}));await gesture(V2);await V2.pass(3000);eq(notes(C),[],'a replay');
    // a friend, who wins and who loses
    for(const[result,want]of[['Ben wins on turn 9',WIN],['Ada wins on turn 9',LOSE]]){
        const D=speakers(),F=await page(friend('Ben',{audio:D,store:keeps(),ready:true,frames:[logged([])]}));await gesture(F);D.time=5;
        await over(F,result,{ended:'life'});eq(notes(D),want,'a friend, '+result)}}});
Object.assign(SCENARIOS,{
async ownerKeepsThree(){
    const store=keeps(),S=server({id:'',people:null,frames:[],running:false,formats:FORMAT_DECKS,menuDecks:[{id:'red',name:'Mono-Red'},{id:'auras',name:'Auras'}],store}),P=await page(S);
    eq(store.all,{},'nothing until a person chooses');
    const box=P.$('#myorder'),order=mine=>{box.checked=!mine;box.onchange()},two=()=>[store.all.sound,store.all.triggers];
    await P.press(P.$('#sound'));order(true);eq(two(),['off','own']);
    await P.press(P.$('#sound'));order(false);eq(two(),['on','auto']);
    await P.press(P.$('#go'));
    eq(Object.keys(store.all).sort(),['menu','sound','triggers']);
    eq(Object.keys(JSON.parse(store.all.menu)),['format','deck_a','deck_b','ada','ben'])},
async friendKeepsTwo(){
    const kept=keeps(),S=friend('Ben',{store:kept,ready:true,frames:[picture()],decision:5,view:triggers(2)}),P=await page(S);
    eq(kept.all,{},'nothing until a person chooses');
    await P.press(P.$('#sound'));await P.press(P.$('#since ul').querySelector('button'));eq(kept.all,{sound:'off',triggers:'own'});
    await P.press(P.$('#sound'));const box=P.$('#myorder');box.checked=true;box.onchange();eq(kept.all,{sound:'on',triggers:'auto'})}});
// spec 093: lands that are seen at a glance
const LAND_CARDS=Object.fromEntries([['Hallowed Fountain','Land - Plains Island','({T}: Add {W} or {U}.)\nAs this land enters, you may pay 2 life. If you don\'t, it enters tapped.'],
    ['Gloomlake Verge','Land','{T}: Add {U}.\n{T}: Add {B}. Activate only if you control an Island or a Swamp.'],
    ['Restless Reef','Land','This land enters tapped.\n{T}: Add {U} or {B}.\n{2}{U}{B}: Until end of turn, this land becomes a 4/4 blue and black Shark creature with deathtouch. It\'s still a land.'],
    ['Maze of Ith','Land','{T}: Untap target attacking creature.'],['Swamp','Basic Land - Swamp','({T}: Add {B}.)'],['Island','Basic Land - Island','({T}: Add {U}.)'],
    ['Wastes','Basic Land','{T}: Add {C}.'],['Mana Confluence','Land','{T}, Pay 1 life: Add texts mana of any color.']]
    .map(([n,type,text])=>[n,{cost:'',type,text,col:''}]));
const landOf=(i,n,m,more)=>Object.assign({i,n,l:1},m&&{m},more);
const tilesOf=(P,side)=>P.$(side||'.me').querySelectorAll('.field .ld');
const texts=(e,sel)=>e.querySelectorAll(sel).map(x=>x.textContent).join();
const looks=e=>[texts(e,'b'),texts(e,'bdi'),e.querySelectorAll('.pip').map(x=>x.className=='pip'?x.textContent:'('+x.textContent+')').join(''),texts(e,'.mn>span'),!!e.querySelector('.nm>i'),e.classList.contains('t')];
const landBoard=bf=>boardOf(bf);
const permanent=(id,name,more)=>Object.assign({id,name,zone:'Battlefield',mine:true},more);
Object.assign(SCENARIOS,{
async landsAtAGlance(){
    const f=landBoard([landOf(1,'Hallowed Fountain','WU'),landOf(2,'Hallowed Fountain','WU',{t:1}),landOf(3,'Hallowed Fountain','WU'),
        landOf(4,'Hallowed Fountain','WU',{t:1}),landOf(5,'Hallowed Fountain','WU')]);
    const P=await page(watched(f,{cards:LAND_CARDS}));
    eq(tilesOf(P).map(looks),[['3','Hallowed Fountain','WU','',false,false],['2','Hallowed Fountain','','tapped',false,true]]);
    eq(tilesOf(P).map(e=>[e.getAttribute('role'),e.getAttribute('aria-label')]),
        [['img','3 Hallowed Fountain, untapped, makes white or blue'],['img','2 Hallowed Fountain, tapped']]);
    eq(tilesOf(P).map(e=>e.classList.contains('gap')),[false,true]);
    eq([tilesOf(P)[0].style['--k'],tilesOf(P)[1].style['--k'],tilesOf(P)[1].style.borderImage],[tilesOf(P)[0].style['--k'],'#6b716f','']);
    // nonbasic ones first, and the tapped after all the untapped. A ring, a star, colorless and no sign at all
    const g=landBoard([landOf(1,'Swamp','B'),landOf(2,'Gloomlake Verge','U',{mo:'B'}),landOf(3,'Restless Reef','UB',{t:1}),landOf(4,'Wastes','C'),
        landOf(5,'Maze of Ith'),landOf(6,'Restless Reef','UB'),landOf(7,'Mana Confluence','WUBRG'),landOf(8,'Island','U',{t:1})]);
    const Q=await page(watched(g,{cards:LAND_CARDS}));
    eq(tilesOf(Q).map(e=>looks(e).slice(1)),[['Gloomlake Verge','U(B)','',false,false],['Restless Reef','UB','',true,false],['Maze of Ith','','',true,false],
        ['Mana Confluence','WUBRG','',false,false],['Swamp','B','',false,false],['Wastes','C','',false,false],['Restless Reef','','tapped',true,true],['Island','','tapped',false,true]]);
    eq(tilesOf(Q).map(e=>e.getAttribute('aria-label')).slice(0,4),['Gloomlake Verge, untapped, makes blue, cannot make black now','Restless Reef, untapped, makes blue or black',
        'Maze of Ith, untapped','Mana Confluence, untapped, makes white, blue, black, red or green']);
    eq(tilesOf(Q).map(e=>e.classList.contains('nb')),[true,true,true,true,false,false,true,false]);
    eq(tilesOf(Q).map(e=>e.querySelector('.mn').classList.contains('many')),[false,false,false,true,false,false,false,false]);
    eq(tilesOf(Q).map(e=>e.classList.contains('gap')),[false,false,false,false,false,false,true,false]);
    // the window of a card: what is special about it above its text, and what is missing
    const tip=async e=>{await pointAt(Q,e);return Q.$('#tip').children.map(x=>[x.tagName,x.textContent])};
    eq(await tip(tilesOf(Q)[0]),[['B','Gloomlake Verge'],['I','Land'],['EM','Makes some mana only while you control an Island or a Swamp.'],['EM','Cannot make {B} right now.'],
        ['SPAN',LAND_CARDS['Gloomlake Verge'].text]]);
    eq((await tip(tilesOf(Q)[1])).map(x=>x[0]),['B','I','EM','EM','SPAN']);
    eq((await tip(tilesOf(Q)[4])).map(x=>x[0]),['B','I','SPAN']);
    // two rings say which colors, and a card that is no land has no sentence
    const h=landBoard([landOf(1,'Mana Confluence','',{mo:'WB'}),{i:2,n:'Bear',pt:'2/2'}]);
    const R=await page(watched(h,{cards:Object.assign({Bear:{type:'Creature',text:'This land enters tapped.'}},LAND_CARDS)}));
    await pointAt(R,tilesOf(R)[0]);eq(R.$('#tip').children.map(x=>x.textContent)[2],'Cannot make {W} or {B} right now.');
    await pointAt(R,R.card('Bear'));eq(R.$('#tip').children.map(x=>x.tagName),['B','I','SPAN']);
    // and in a person's own game, where the board comes from the seat's view
    const verge=permanent(1,'Gloomlake Verge',{land:true,makes:'U',couldMake:'B'});
    const mine=ask('priority',[way('pass')],{you:{name:'Ada',battlefield:[verge]},cards:LAND_CARDS});
    const V=await page(server({decision:5,view:mine}));
    eq(tilesOf(V).map(e=>looks(e).slice(1,3)),[['Gloomlake Verge','U(B)']]);
    await pointAt(V,tilesOf(V)[0]);
    eq(V.$('#tip').children.map(x=>x.textContent).slice(2,4),['Makes some mana only while you control an Island or a Swamp.','Cannot make {B} right now.']);
    // a chosen type has a line of its own, which is not cut with the name, and is read once
    const T=await page(watched(landBoard([landOf(1,'Cavern of Souls','C',{ct:'Goblin'}),landOf(2,'Cavern of Souls','C',{ct:'Human'})]),{cards:LAND_CARDS}));
    eq(tilesOf(T).map(e=>[texts(e,'bdi'),texts(e,'.named'),e.dataset.more,e.getAttribute('aria-label')]),
        ['Goblin','Human'].map(x=>['Cavern of Souls',x,`Chosen type: ${x}.`,`Cavern of Souls (${x}), untapped, makes colorless`]));
    // and lands that differ only in what they cannot make now are not one tile
    const U=await page(watched(landBoard([landOf(1,'Gloomlake Verge','U',{mo:'B'}),landOf(2,'Gloomlake Verge','U')]),{cards:LAND_CARDS}));eq(tilesOf(U).length,2);
    // the first of a name being tapped swaps no others
    const order=async t=>tilesOf(await page(watched(landBoard([landOf(1,'Swamp','B',t),landOf(2,'Island','U'),landOf(3,'Swamp','B')]),{cards:LAND_CARDS}))).map(e=>texts(e,'bdi'));
    eq([await order(),await order({t:1})],[['Swamp','Island'],['Swamp','Island','Swamp']])},
async landsAsBefore(){
    const swamp=(id,more)=>permanent(id,'Swamp',Object.assign({land:true,makes:'B',type:'Basic Land - Swamp'},more));
    const ask3=lands=>{const v=ask('choose',lands.map(c=>({id:'#'+c.id,kind:'card',label:'#'+c.id,card:c})));v.you.battlefield=lands;v.cards=LAND_CARDS;return v};
    const S=server({decision:5,view:ask3([swamp(1),swamp(2),swamp(3)])}),P=await page(S);
    eq(tilesOf(P).map(e=>[e.dataset.i,e.classList.contains('can')]),[['1,2,3',true]]);
    assert(P.label(tilesOf(P)[0]).endsWith('. 3 Swamp, untapped, makes black'),P.label(tilesOf(P)[0]));
    await P.click(tilesOf(P)[0]);eq(P.posts().map(p=>p.answer),['#1']);
    // one of them is tapped before the next look: each tile answers with a land of its own
    await comes(P,ask3([swamp(1,{tapped:true}),swamp(2),swamp(3)]),6);
    eq(tilesOf(P).map(e=>[e.dataset.i,e.classList.contains('can')]),[['2,3',true],['1',true]]);
    await P.click(tilesOf(P)[0]);await comes(P,ask3([swamp(1,{tapped:true}),swamp(2),swamp(3)]),7);
    await P.click(tilesOf(P)[1]);eq(P.posts().map(p=>p.answer),['#1','#2','#1']);
    // the coach's tag goes on the tile that answers with what it suggests
    const mixed=ask3([swamp(1),swamp(2,{tapped:true})]);
    const C=await page(server({decision:5,view:mixed,coach:{state:'ready',model:'m',measured:'',decision:5,picks:['#2'],why:'',problem:''}}));await C.pass(2000);
    eq(tilesOf(C).map(e=>e.dataset.coach||''),['','Coach'])},
async landsCounted(){
    const words=(P,side)=>{const m=P.$(side).querySelector('.bar .meta');return['.wide','.thin'].map(c=>texts(m,c))};
    const board=(ada,ben)=>boardOf(ada,ben);
    const many=[1,2,3,4,5].map(i=>landOf(i,'Swamp','B',i<3?{t:1}:{})).concat({i:6,n:'Mutavault',l:1,pt:'2/2'},{i:7,n:'Bear',pt:'2/2'});
    for(const live of[true,false]){
        const P=await page(watched(board(many,[landOf(20,'Island','U')]),{cards:LAND_CARDS,live,hash:live?'':'#g1'}));
        eq([words(P,'.me'),words(P,'.them')],[[' \u00b7 4 of 6 lands untapped',' \u00b7 4/6 lands'],[' \u00b7 1 of 1 land untapped',' \u00b7 1/1 land']],String(live));
        assert(P.$('.me .bar .meta').textContent.includes('in library \u00b7 4 of 6'),P.$('.me .bar .meta').textContent)}
    const N=await page(watched(board([{i:7,n:'Bear',pt:'2/2'}],[landOf(8,'Swamp','B',{t:1})]),{cards:LAND_CARDS}));
    eq([words(N,'.me'),words(N,'.them')],[['',''],[' \u00b7 0 of 1 land untapped',' \u00b7 0/1 land']]);
    // and from the view of a seat
    const view=ask('priority',[way('pass')],{you:{name:'Ada',battlefield:[permanent(1,'Swamp',{land:true}),permanent(2,'Swamp',{land:true,tapped:true}),permanent(3,'Island',{land:true})]},cards:LAND_CARDS});
    const V=await page(server({decision:5,view}));eq(words(V,'.me')[0],' \u00b7 2 of 3 lands untapped')},
async landsOfAnOldReplay(){
    const old=[landOf(1,'Hallowed Fountain'),landOf(2,'Swamp'),landOf(3,'Gloomlake Verge'),landOf(4,'Mana Confluence'),landOf(5,'Maze of Ith'),landOf(6,'Wastes'),landOf(7,'Restless Reef')];
    const replay=bf=>watched(landBoard(bf),{cards:LAND_CARDS,live:false,hash:'#g1'});
    const P=await page(replay(old));
    eq(tilesOf(P).map(e=>looks(e).slice(1,3)),[['Hallowed Fountain','WU'],['Gloomlake Verge','UB'],['Mana Confluence','WUBRG'],['Maze of Ith',''],['Restless Reef','UB'],['Swamp','B'],['Wastes','C']]);
    assert(!P.$('#table').querySelector('.pip.no'));
    // a replay that says it for one land says it for all: one without has no sign
    const Q=await page(replay([landOf(1,'Hallowed Fountain'),landOf(2,'Swamp','B')]));eq(tilesOf(Q).map(e=>looks(e)[2]),['','B']);
    // and so does a live game, before any land of it has said a thing
    const R=await page(watched(landBoard([landOf(1,'Hallowed Fountain')]),{cards:LAND_CARDS}));eq(tilesOf(R).map(e=>looks(e)[2]),[''])},
async landPictures(){
    const keys={'Restless Reef':'1'.repeat(32),'Gloomlake Verge':'2'.repeat(32),Swamp:'3'.repeat(32)};
    const f=landBoard([landOf(1,'Restless Reef','UB'),landOf(2,'Gloomlake Verge','U',{t:1}),landOf(3,'Swamp','B')]);
    f.players[1].bf=[landOf(4,'Gloomlake Verge','U')];
    const pictured=(P,side)=>tilesOf(P,side).map(e=>[e.dataset.n,e.classList.contains('p'),e.querySelectorAll('img').length,e.children[0].tagName=='IMG']);
    const S=watched(f,{cards:LAND_CARDS,keys}),P=await page(S);await P.pass(3000);
    eq(pictured(P),[['Restless Reef',true,1,true],['Swamp',false,0,false],['Gloomlake Verge',true,1,true]]);
    eq(pictured(P,'.them'),[['Gloomlake Verge',true,1,true]]);
    eq(tilesOf(P)[0].children[0].src,'/picture/'+keys['Restless Reef']);eq([...new Set(S.got)].sort(),[keys['Restless Reef'],keys['Gloomlake Verge']]);
    // without pictures they are tiles
    const N=await page(watched(f,{cards:LAND_CARDS}));await N.pass(3000);eq(pictured(N).map(x=>x[2]),[0,0,0]);
    const F=friend('Ben',{ready:true,frames:[f],cards:LAND_CARDS,keys}),Q=await page(F);await Q.pass(3000);
    eq(pictured(Q).map(x=>x[1]),[true]);assert(tilesOf(Q)[0].children[0].src.startsWith('data:image/webp;base64,'));
    eq(pictured(Q,'.them').map(x=>x[1]),[true,false,true])}});

// spec 095: what is chosen from is seen as cards, and what the other player chose is said
const TEXTS={Opt:{cost:'{U}',type:'Instant',text:'Scry 1.\\nDraw a card.'},Shock:{cost:'{R}',type:'Instant',text:'Shock deals 2 damage.'},
    'Grizzly Bears':{cost:'{1}{G}',type:'Creature - Bear',text:''}};
const lib=(id,name,more)=>Object.assign({id,name,zone:'Library',mine:true,type:TEXTS[name]?TEXTS[name].type:''},more);
const pickFrom=(cards,title,min,max)=>ask('choose',cards.map((card,i)=>({id:'#'+i,kind:'card',label:card.name,card})),{you:{name:'Ada'},cards:TEXTS,
    question:{kind:'choose',title,min,max,choices:cards.map((card,i)=>({id:'#'+i,kind:'card',label:card.name,card}))}});
const bigs=P=>P.$('#ch').querySelectorAll('.big');
const faceText=b=>b.querySelector('.cf').children.map(c=>c.textContent).join('|');
SCENARIOS.largeCards=async()=>{
    const cards=[lib(1,'Opt'),lib(2,'Grizzly Bears',{creature:true,power:2,toughness:2})];
    const view=pickFrom(cards,'Consult the Star Charts: put which into your hand?',1,1);
    const S=server({decision:5,view,keys:{Shock:'k3'}});const P=await page(S);
    assert(P.$('#ch').classList.contains('win')&&P.$('#ch').classList.contains('large'));
    eq(P.$('#fold').hidden,false);
    assert(P.q().endsWith('Pick 1.'),P.q());
    eq(bigs(P).map(faceText),['Opt  {U}|Instant|Scry 1.\nDraw a card.','Grizzly Bears  {1}{G}|Creature - Bear||2/2']);
    eq(bigs(P).map(b=>b.dataset.n),['Opt','Grizzly Bears']);
    eq(bigs(P).map(b=>b.hidden),[false,false]);
    // none of them stands on the board too
    eq(inHand(P).filter(n=>n=='Opt'||n=='Grizzly Bears'),[]);
    assert(P.$('#ch').querySelector('.what').textContent.endsWith(P.q()));
    eq(P.$('#fold').classList.contains('over'),true);
    await P.press(P.$('#fold'));eq([P.$('#ch').hidden,P.$('#fold').classList.contains('over')],[true,false]);await P.press(P.$('#fold'));eq(P.$('#ch').hidden,false);
    const done=P.button('Done');eq(P.off(done),true);
    // a click picks and sends nothing, and it can be taken back
    await P.press(bigs(P)[0]);eq([bigs(P)[0].getAttribute('aria-pressed'),S.posts,P.off(done)],['true',[],false]);
    await P.press(bigs(P)[0]);eq([bigs(P)[0].getAttribute('aria-pressed'),P.off(done)],['false',true]);
    await P.press(bigs(P)[0]);await P.press(bigs(P)[1]);
    eq(bigs(P).map(b=>b.getAttribute('aria-pressed')),['false','true']);
    await P.press(done);eq(P.posts(),[{as:'Ada',game:'g1',decision:5,answer:'#1'}]);
    // with a picture, and up to two
    const two=pickFrom([lib(1,'Shock'),lib(2,'Opt')],'Take',0,2);
    await comes(P,two,6);await P.pass(500);
    assert(P.q().endsWith('Take. Pick up to 2.'),P.q());
    const face=bigs(P)[0].querySelector('.cf');
    eq([face.classList.contains('p'),face.querySelector('img').src],[true,'/picture/k3']);
    await P.press('Done');eq(P.posts()[1].answer,'none');
    // one name, and what sets them apart stands below
    const yard=[{id:1,name:'Grizzly Bears',zone:'Graveyard',mine:true},{id:2,name:'Grizzly Bears',zone:'Graveyard',mine:false}];
    await comes(P,pickFrom(yard,'Which?',0,1),7);
    eq(bigs(P).map(b=>b.firstChild.textContent),['Grizzly Bears, yours, in the graveyard',"Grizzly Bears, Ben's, in the graveyard"]);
    assert(P.q().endsWith('Pick up to 1.'),P.q());
    // cards of both players say whose they are, each of them
    const both=[{id:1,name:'Evolving Wilds',zone:'Graveyard',mine:false},{id:2,name:'Opt',zone:'Graveyard',mine:true},{id:3,name:'Shock',zone:'Graveyard',mine:true}];
    await comes(P,pickFrom(both,'Soul-Guide Lantern: which card?',1,1),8);
    eq(bigs(P).map(b=>b.firstChild.textContent),["Evolving Wilds, Ben's, in the graveyard",'Opt, yours, in the graveyard','Shock, yours, in the graveyard']);
    // with more than one to pick no caption is written back, before or after a click
    await comes(P,pickFrom([lib(1,'Sol Ring'),lib(2,'Opt')],'Pick',0,2),9);
    eq(bigs(P).map(b=>b.firstChild.textContent),['','']);
    await P.press(bigs(P)[0]);eq(bigs(P).map(b=>b.firstChild.textContent),['','']);
    // what is wrong stands on the window too, as the strip under it cannot be seen
    const wrong=()=>P.$('#ch').querySelector('.told').textContent;
    eq(wrong(),'');
    S.refuse='That is not an answer to this question.';await P.press('Done');await P.pass(100);
    eq([wrong(),P.$('#told').textContent],[S.refuse,S.refuse]);
    S.refuse='';S.down=true;await P.pass(1500);
    assert(wrong().includes('Lost the connection'),wrong());
    S.down=false;await P.pass(1500);eq(wrong(),P.$('#told').textContent);assert(!wrong().includes('Lost'),wrong());
    // names and texts go in as text, whatever they are
    const odd=pickFrom([lib(1,'<img src=x>')],'Which?',1,1);odd.cards={'<img src=x>':{text:'<script>'}};
    await comes(P,odd,10);
    eq([faceText(bigs(P)[0]),bigs(P)[0].querySelectorAll('img').length],['<img src=x>||<script>',0]);
};
// spec 115: a card is dragged, or picked up with a click and put down on the empty place
const cardOf=(P,name)=>bigs(P).find(b=>b.dataset.n==name);
const sidesOf=P=>P.$('#ch').querySelectorAll('.pile2'),slotsOf=P=>P.$('#ch').querySelectorAll('.slot');
const inPiles=P=>sidesOf(P).map(p=>p.querySelectorAll('.big').map(b=>b.dataset.n));
const pickedUp=P=>bigs(P).filter(b=>b.getAttribute('aria-pressed')=='true').map(b=>b.dataset.n);
const moved=async(P,name)=>{const from=inPiles(P).findIndex(x=>x.includes(name));await P.press(cardOf(P,name));await P.press(slotsOf(P)[1-from])};
const surveil=async(names,more)=>{const S=server(Object.assign({decision:5,view:pickFrom(names.map((n,i)=>lib(i+1,n)),'Put into GRAVEYARD (rest stays on top)',0,names.length)},more));
    const P=await page(S);await P.pass(1000);return[S,P]};
const done=P=>P.buttons('#ch')[0];
const sent=async P=>{await P.press(done(P));return P.posts()[P.posts().length-1].answer};
// the mouse, as a browser tells of it: over is what lies under the pointer, and a click follows the release
const mouse=(P,card)=>{const at=(x,y)=>({pointerType:'mouse',button:0,pointerId:1,clientX:x,clientY:y||0});return{
    down:(type,button)=>card.onpointerdown(Object.assign(at(10),type&&{pointerType:type},button&&{button})),
    move:async(over,far=100)=>{P.document.elementFromPoint=()=>over;card.onpointermove(at(10+far));await settle()},
    up:async over=>{P.document.elementFromPoint=()=>over;card.onpointerup(at(110));await settle();await P.click(card)}}};
const drag=async(P,name,over,type)=>{const m=mouse(P,cardOf(P,name));m.down(type);await m.move(over);await m.up(over)};
const carried=P=>P.$('#ch').querySelectorAll('.carried').length,lit=P=>sidesOf(P).map(p=>p.classList.contains('lit'));
SCENARIOS.dragBetweenPiles=async()=>{
    const[S,P]=await surveil(['Opt','Shock']);const[keep,gone]=sidesOf(P),opt=cardOf(P,'Opt');
    const m=mouse(P,opt);let captured;opt.setPointerCapture=id=>{captured=id};m.down();eq(captured,1);
    // less than 6 pixels is no drag
    await m.move(gone,5);eq([carried(P),opt.style.opacity,lit(P)],[0,undefined,[false,false]]);
    await m.move(gone,6);eq([carried(P),opt.style.opacity,lit(P)],[1,'0',[false,true]]);
    eq(P.$('#ch').querySelector('.carried').style.left,'6px');
    // the pile below it is lit, and it stays in its place until it is dropped
    await m.move(keep);eq([lit(P),inPiles(P)[0]],[[true,false],['Opt','Shock']]);
    await m.move(null);eq(lit(P),[false,false]);
    // pointing shows a card large, and not while one is dragged
    const over=()=>{for(const f of P.moves)f({target:cardOf(P,'Shock'),clientX:500,clientY:300})};
    over();assert(P.$('#tip').style.display=='none'||!P.$('#tip').style.display,'shown while dragged');
    await m.up(gone.querySelector('h3'));
    eq([carried(P),opt.style.opacity,lit(P),pickedUp(P),S.posts],[1-1,'',[false,false],[],[]]);
    // dropped on a pile, which is asked for with closest
    eq(inPiles(P),[['Shock'],['Opt']]);eq(P.document.activeElement===opt,true);eq(P.words(done(P)),'Keep 1, put 1 into the graveyard');
    // and back, with a pen
    await drag(P,'Opt',keep,'pen');eq(inPiles(P),[['Shock','Opt'],[]]);
    const same=async what=>eq([inPiles(P),carried(P),lit(P),pickedUp(P),cardOf(P,'Opt').style.opacity],[[['Shock','Opt'],[]],0,[false,false],[],''],what);
    await drag(P,'Opt',null);await same('outside');
    await drag(P,'Opt',keep);await same('its own pile');
    await drag(P,'Opt',P.$('#table'));await same('beside the window');
    let x=mouse(P,cardOf(P,'Opt'));x.down();await x.move(gone);eq(await P.key('Escape'),true);await x.up(gone);await same('Escape');
    for(const how of['onpointercancel','onlostpointercapture']){x=mouse(P,cardOf(P,'Opt'));x.down();await x.move(gone);cardOf(P,'Opt')[how]({});await same(how);await x.up(gone);await same(how+', released')}
    // a finger scrolls, and the other buttons of a mouse do nothing
    for(const[type,button]of[['touch',0],['mouse',2]]){x=mouse(P,cardOf(P,'Opt'));x.down(type,button);await x.move(gone);eq(carried(P),0,type);cardOf(P,'Opt').onpointerup({clientX:110,clientY:0});await settle();eq(inPiles(P)[1],[],type)}
    // a tap picks it up, as a click does
    x=mouse(P,cardOf(P,'Opt'));x.down('touch');await P.click(cardOf(P,'Opt'));eq(pickedUp(P),['Opt']);
    // a drag puts down what was picked up
    await drag(P,'Shock',gone);eq([inPiles(P),pickedUp(P)],[[['Opt'],['Shock']],[]]);
    // a key still presses a card that was dragged and got no click
    x=mouse(P,cardOf(P,'Opt'));x.down();await x.move(null);cardOf(P,'Opt').onpointercancel({});await P.press(cardOf(P,'Opt'),0);eq(pickedUp(P),['Opt']);
    eq(S.posts,[]);eq(await sent(P),'#1');
};
SCENARIOS.pickUpAndPutDown=async()=>{
    const[S,P]=await surveil(['Opt','Shock','Duress']);const[keep,gone]=sidesOf(P),[onTop,away]=slotsOf(P);
    const texts=()=>slotsOf(P).map(s=>s.textContent);eq(texts(),['Put a card here','Put a card here']);
    await P.press(cardOf(P,'Shock'));
    eq([pickedUp(P),inPiles(P),texts(),S.posts],[['Shock'],[['Opt','Shock','Duress'],[]],['Put a card here','Put Shock here'],[]]);
    // the place in its own pile takes nothing
    await P.press(onTop);await P.click(keep);eq([pickedUp(P),inPiles(P)[1]],[['Shock'],[]]);
    // a second click puts it down
    await P.press(cardOf(P,'Shock'));eq([pickedUp(P),texts()[1],inPiles(P)[1]],[[],'Put a card here',[]]);
    // another card takes its place
    await P.press(cardOf(P,'Opt'));await P.press(cardOf(P,'Duress'));eq(pickedUp(P),['Duress']);
    await P.press(away);eq([pickedUp(P),inPiles(P)],[[],[['Opt','Shock'],['Duress']]]);
    // the free area does the same as the box, and a click on a card in it is the card's
    await P.press(cardOf(P,'Opt'));gone.onclick({target:cardOf(P,'Duress').querySelector('.cf'),detail:1});await settle();eq(inPiles(P)[1],['Duress']);
    await P.click(gone);eq([pickedUp(P),inPiles(P)],[[],[['Shock'],['Duress','Opt']]]);
    await P.press(cardOf(P,'Duress'));await P.click(keep.querySelector('h3'));eq(inPiles(P)[0],['Shock']);
    await P.click(keep);eq(inPiles(P),[['Shock','Duress'],['Opt']]);
    eq(P.words(done(P)),'Keep 2, put 1 into the graveyard');eq(await sent(P),'#0');
};
SCENARIOS.theEmptyPlace=async()=>{
    const NONE='Click a card first, or drag it here.';
    const[S,P]=await surveil(['Opt']);const texts=()=>slotsOf(P).map(s=>s.textContent);
    // with one card the box alone moves it, and back
    const said=()=>P.$('#ch').querySelector('.sr').textContent,HERE='Opt is already here.';
    // its own pile says where it is
    await P.press(slotsOf(P)[0]);eq([inPiles(P),texts(),said()],[[['Opt'],[]],[HERE,'Put a card here'],HERE]);
    await P.press(slotsOf(P)[1]);eq([inPiles(P),texts(),said()],[[[],['Opt']],['Put a card here','Put a card here'],'']);
    await P.press(slotsOf(P)[1]);eq([inPiles(P),texts()[1]],[[[],['Opt']],HERE]);
    await P.click(sidesOf(P)[0]);eq(inPiles(P),[['Opt'],[]]);
    // the second click of a double click does nothing
    await P.press(slotsOf(P)[1],2);await P.click(sidesOf(P)[1],2);eq(inPiles(P),[['Opt'],[]]);
    // with several and none picked up it moves nothing and says why
    await comes(P,pickFrom([lib(1,'Opt'),lib(2,'Shock')],'Put into BOTTOM (rest stays on top)',0,2),6);
    await P.press(slotsOf(P)[1]);eq([inPiles(P),texts()],[[['Opt','Shock'],[]],['Put a card here',NONE]]);
    eq(P.$('#ch').querySelector('.sr').textContent,NONE);
    await P.click(sidesOf(P)[0]);eq(texts(),[NONE,'Put a card here']);
    // a pick ends it
    await P.press(cardOf(P,'Opt'));eq([texts(),P.$('#ch').querySelector('.sr').textContent],[['Put a card here','Put Opt here'],'']);
    await P.press(cardOf(P,'Opt'));eq([texts(),inPiles(P)],[['Put a card here','Put a card here'],[['Opt','Shock'],[]]]);
    // with a card picked up its own pile says so, for Enter too, which comes as a click with no count, and it stays picked up
    await P.press(cardOf(P,'Opt'));
    for(const press of[()=>P.press(slotsOf(P)[0]),()=>P.press(slotsOf(P)[0],0),()=>P.click(sidesOf(P)[0])]){
        // put down and picked up again, so that the message of the way before is gone
        await P.press(cardOf(P,'Opt'));await P.press(cardOf(P,'Opt'));eq([texts(),said()],[['Put a card here','Put Opt here'],'']);
        await press();eq([texts(),said(),pickedUp(P),inPiles(P)],[[HERE,'Put Opt here'],HERE,['Opt'],[['Opt','Shock'],[]]])}
    await P.press(slotsOf(P)[1]);eq([inPiles(P),texts(),said()],[[['Shock'],['Opt']],['Put a card here','Put a card here'],'']);
    // a pile whose place has no room, as where it would stand on a second line, says it in its heading row and is lit
    for(const s of slotsOf(P))s.offsetTop=60;
    const notes=()=>sidesOf(P).map(p=>{const n=p.querySelector('.at');return n.classList.contains('said')?n.textContent:''}),lit=()=>sidesOf(P).map(p=>p.classList.contains('takes'));
    await P.press(cardOf(P,'Opt'));await P.press(cardOf(P,'Opt'));
    eq([slotsOf(P).map(s=>s.hidden),notes(),lit(),said()],[[true,true],['',''],[false,false],'']);
    await P.click(sidesOf(P)[0]);eq([notes(),lit(),said()],[[NONE,''],[false,false],NONE]);
    await P.press(cardOf(P,'Opt'));
    eq([notes(),lit(),said()],[['Put Opt here',''],[true,false],'Put Opt here']);
    // the button there has the words and the label of the place, and is no second status line
    const ats=()=>sidesOf(P).map(p=>p.querySelector('.at')),names=all=>all.map(e=>[e.textContent,e.getAttribute('aria-label')]);
    eq([ats().map(n=>n.hidden),names(ats())],[[false,false],names(slotsOf(P))]);
    eq(ats().flatMap(n=>[n,...n.children]).map(e=>e.getAttribute('role')||e.getAttribute('aria-live')),[null,null,null,null]);
    eq(P.$('#ch').querySelectorAll('div').filter(e=>e.getAttribute('role')=='status').length,1);
    await P.click(sidesOf(P)[1]);eq([notes(),lit(),said()],[['Put Opt here',HERE],[true,false],HERE]);
    await P.press(sidesOf(P)[0].querySelector('.at'));
    eq([inPiles(P),notes(),lit(),said()],[[['Shock','Opt'],[]],['',''],[false,false],'']);
    // a click on the button moves the card once, and the pile it lies in does nothing more
    const at=ats()[1];await P.press(cardOf(P,'Opt'));sidesOf(P)[1].onclick({target:at.children[0],detail:1});await settle();eq(inPiles(P),[['Shock','Opt'],[]]);
    await P.press(at);eq([inPiles(P),said()],[[['Shock'],['Opt']],'']);
    // a card face down has no name
    await comes(P,pickFrom([lib(1,'')],'Put into GRAVEYARD (rest stays on top)',0,1),7);
    await P.press(slotsOf(P)[0]);eq(said(),'A face-down card is already here.');
    // the status line is written only when its words change, or a screen reader says them again at every redraw
    await comes(P,pickFrom([lib(1,'Opt'),lib(2,'Shock'),lib(3,'Duress')],'Put into GRAVEYARD (rest stays on top)',0,3),8);
    await moved(P,'Duress');for(const s of slotsOf(P))s.offsetTop=60;
    const line=P.$('#ch').querySelector('.sr'),own=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(line),'textContent'),writes=[];
    Object.defineProperty(line,'textContent',{get:own.get,set(x){writes.push(x);own.set.call(this,x)}});
    await P.press(cardOf(P,'Opt'));await P.pass(1600);eq(writes,['Put Opt here']);
    await P.press(cardOf(P,'Opt'));await P.pass(1600);eq(writes,['Put Opt here','']);
    await P.press(sidesOf(P)[1].querySelector('.at'));await P.pass(1600);eq(writes,['Put Opt here','',NONE]);
    eq(S.posts,[]);
};
// spec 116: what stays on top, and what goes under a library, in any order
SCENARIOS.orderOfThePiles=async()=>{
    const[S,P]=await surveil(['Opt','Shock','Duress']);let n=5;
    const ends=name=>cardOf(P,name).parentNode.querySelectorAll('button').filter(b=>b!==cardOf(P,name));
    const shown=name=>cardOf(P,name).parentNode.querySelector('.ends').classList.contains('on');
    const off=name=>ends(name).map(b=>b.getAttribute('aria-disabled')=='true');
    const numbers=()=>sidesOf(P).map(p=>p.querySelectorAll('.big').map(b=>b.querySelector('.num').textContent));
    const notes=()=>sidesOf(P).map(p=>p.querySelectorAll('p').filter(x=>!x.hidden).map(x=>x.textContent));
    const said=()=>P.$('#ch').querySelector('.sr').textContent;
    const again=async(title,names)=>{await comes(P,pickFrom(names.map((x,i)=>lib(i+1,x)),`Put into ${title} (rest stays on top)`,0,names.length),++n)};
    const key=async(name,k,on)=>{await P.type(on||cardOf(P,name),k)};
    eq([numbers(),notes()],[[['1','2','3'],[]],[['1 is drawn first'],[]]]);
    eq(ends('Opt').map(b=>[b.tagName,b.textContent]),[['BUTTON','Earlier'],['BUTTON','Later']]);
    // only on the card that is picked up, and the button that leads nowhere is off
    eq(['Opt','Shock','Duress'].map(shown),[false,false,false]);
    await P.press(cardOf(P,'Opt'));eq([['Opt','Shock','Duress'].map(shown),off('Opt')],[[true,false,false],[true,false]]);
    await P.press(ends('Opt')[0]);eq([inPiles(P)[0],said()],[['Opt','Shock','Duress'],'']);
    ends('Opt')[1].focus();await P.press(ends('Opt')[1]);
    eq([inPiles(P)[0],pickedUp(P),off('Opt'),said()],[['Shock','Opt','Duress'],['Opt'],[false,false],'Opt is now 2 of 3.']);
    eq(P.document.activeElement===ends('Opt')[1],true);
    eq(cardOf(P,'Opt').getAttribute('aria-label'),'Opt, on top, 2 of 3, picked up. Press to put it down');
    await P.press(ends('Opt')[1]);eq([inPiles(P)[0],off('Opt'),numbers()[0]],[['Shock','Duress','Opt'],[false,true],['1','2','3']]);
    // the keys do the same, from the card and from its buttons, and the focus stays
    // with a tap nothing is scrolled, with the keys the card is followed
    const sought=()=>cardOf(P,'Opt').sought||0;eq(sought(),0);
    cardOf(P,'Opt').focus();await key('Opt','ArrowLeft');eq(sought(),1);
    await P.press(ends('Opt')[0],0);await P.press(ends('Opt')[1],0);eq(sought(),3);
    eq([inPiles(P)[0],P.document.activeElement===cardOf(P,'Opt'),said()],[['Shock','Opt','Duress'],true,'Opt is now 2 of 3.']);
    await key('Opt','ArrowLeft',ends('Opt')[0]);eq(inPiles(P)[0],['Opt','Shock','Duress']);
    await key('Opt','ArrowLeft');eq(inPiles(P)[0],['Opt','Shock','Duress']);
    // not for a card that is not picked up
    await key('Shock','ArrowRight');eq(inPiles(P)[0],['Opt','Shock','Duress']);
    // the old order again is no other order
    eq(await sent(P),'none');
    await again('GRAVEYARD',['Opt','Shock','Duress']);
    await P.press(cardOf(P,'Duress'));await key('Duress','ArrowLeft');await key('Duress','ArrowLeft');
    eq(inPiles(P)[0],['Duress','Opt','Shock']);eq(await sent(P),'top;#2;#0;#1');
    // one that goes away, and the others in another order. The graveyard has no order to show
    await again('GRAVEYARD',['Opt','Shock','Duress']);
    await moved(P,'Shock');eq([numbers(),notes()],[[['1','2'],['']],[['1 is drawn first'],[]]]);
    await P.press(cardOf(P,'Shock'));eq(shown('Shock'),false);await key('Shock','ArrowLeft');eq(inPiles(P),[['Opt','Duress'],['Shock']]);
    await P.press(cardOf(P,'Opt'));await key('Opt','ArrowRight');eq(await sent(P),'#1;top;#2;#0');
    // one card on top has no number
    await again('GRAVEYARD',['Opt','Shock']);await moved(P,'Shock');eq([numbers()[0],notes()[0]],[[''],[]]);
    // scry: the bottom has an order too, and the last one is the lowest
    await again('BOTTOM',['Opt','Shock','Duress']);
    await moved(P,'Duress');await moved(P,'Opt');
    eq([inPiles(P),numbers(),notes()],[[['Shock'],['Duress','Opt']],[[''],['1','2']],[[],['The last one is the lowest']]]);
    await P.press(cardOf(P,'Opt'));eq(off('Opt'),[false,true]);await key('Opt','ArrowLeft');
    eq([inPiles(P)[1],await sent(P)],[['Opt','Duress'],'#0;#2']);
    // dragged: to a certain place, with a line that shows where. The cards stand side by side, the bottom pile below
    await again('BOTTOM',['Opt','Shock','Duress']);
    P.rects=e=>{const one=e.classList.contains('one')?e:null;if(!one)return null;const pile=one.closest('.pile2'),i=sidesOf(P).indexOf(pile),k=pile.querySelectorAll('.one').indexOf(one);
        return{left:100*k,right:100*k+90,top:500*i,bottom:500*i+200,width:90,height:200}};
    const line=()=>{const l=P.$('#ch').querySelector('.drop');return l&&!l.hidden?[l.style.left,l.style.top,l.style.height]:null};
    const drag=async(name,k,x,y,check)=>{const card=cardOf(P,name),over=sidesOf(P)[k],at=(x,y)=>({pointerType:'mouse',button:0,pointerId:1,clientX:x,clientY:y});
        P.document.elementFromPoint=()=>over;card.onpointerdown(at(0,0));card.onpointermove(at(x,y));await settle();if(check)check();card.onpointerup(at(x,y));await settle();await P.click(card)};
    await drag('Duress',0,10,100,()=>eq([line(),cardOf(P,'Duress').parentNode.classList.contains('away')],[['-5px','0px','200px'],true]));
    eq([inPiles(P)[0],line(),cardOf(P,'Duress').parentNode.classList.contains('away'),pickedUp(P)],[['Duress','Opt','Shock'],null,false,[]]);
    // behind the last one
    await drag('Duress',0,250,100,()=>eq(line(),['292px','0px','200px']));
    eq(inPiles(P)[0],['Opt','Shock','Duress']);
    // into a certain place of the other pile
    await drag('Opt',1,10,600);await drag('Duress',1,10,600,()=>eq(line(),['-5px','500px','200px']));
    eq(inPiles(P),[['Shock'],['Duress','Opt']]);
    // in the graveyard no line: the order does not count there
    await again('GRAVEYARD',['Opt','Shock']);await drag('Shock',1,10,600,()=>eq(line(),null));
    await drag('Shock',1,10,600);eq(inPiles(P),[['Opt'],['Shock']]);
    P.rects=null;
    // what the coach suggests is marked, and leaves the order alone
    S.coach={state:'ready',model:'m',decision:++n,picks:['#1'],why:''};
    await comes(P,pickFrom([lib(1,'Opt'),lib(2,'Shock'),lib(3,'Duress')],'Put into GRAVEYARD (rest stays on top)',0,3),n);
    await P.pass(1000);eq(inPiles(P),[['Opt','Shock','Duress'],[]]);
    // with one card there is nothing to order
    await again('BOTTOM',['Opt']);eq([numbers()[0],P.$('#ch').querySelector('.piles').classList.contains('ordered')],[[''],false]);
};
SCENARIOS.pilesWithTheKeyboard=async()=>{
    const[S,P]=await surveil(['Opt','Shock']);const opt=cardOf(P,'Opt'),[onTop,away]=slotsOf(P),label=e=>e.getAttribute('aria-label');
    // cards and boxes are buttons, so Tab reaches them and Enter and space press them: a click with no count
    for(const b of[...bigs(P),...slotsOf(P)])eq([b.tagName,b.getAttribute('type')||b.type,b.getAttribute('tabindex')],['BUTTON','button',null]);
    eq(sidesOf(P).map(p=>[p.getAttribute('role'),label(p)]),[['group','Keep on top'],['group','Graveyard']]);
    eq([label(opt),label(away),P.$('#ch').querySelector('.sr').getAttribute('role')],['Opt, on top, 1 of 2. Press to pick it up','Put a card here','status']);
    opt.focus();await P.press(opt,0);
    eq([label(opt),opt.getAttribute('aria-pressed'),label(away),label(onTop)],['Opt, on top, 1 of 2, picked up. Press to put it down','true','Put Opt here','Put a card here']);
    eq(P.document.activeElement===opt,true);
    await P.key('Escape');eq([pickedUp(P),label(away),inPiles(P)[1]],[[],'Put a card here',[]]);
    await P.press(opt,0);away.focus();await P.press(away,0);
    eq([inPiles(P),P.document.activeElement===opt,label(opt),pickedUp(P)],[[['Shock'],['Opt']],true,'Opt, in the graveyard. Press to pick it up',[]]);
    await P.press(opt,0);eq(label(onTop),'Put Opt here');await P.press(onTop,0);
    eq([inPiles(P),P.document.activeElement===opt],[[['Shock','Opt'],[]],true]);
    await P.press(onTop,0);eq(label(onTop),'Click a card first, or drag it here.');
    // one card: the box says which it would take, picked up or not
    await comes(P,pickFrom([lib(1,'Opt')],'Put into GRAVEYARD (rest stays on top)',0,1),6);
    eq(slotsOf(P).map(label),['Put a card here','Put Opt here']);
    await P.press(slotsOf(P)[1],0);eq(P.document.activeElement===cardOf(P,'Opt'),true);
    // a card face down has no name
    await comes(P,pickFrom([lib(1,'')],'Put into GRAVEYARD (rest stays on top)',0,1),7);
    eq([label(slotsOf(P)[1]),label(bigs(P)[0])],['Put a face-down card here','A face-down card, on top. Press to pick it up']);
    // where a place has no room, the button in the heading row does what it does. Tab comes to it after the cards, as to the
    // place
    await comes(P,pickFrom([lib(1,'Opt'),lib(2,'Shock'),lib(3,'Duress')],'Put into GRAVEYARD (rest stays on top)',0,3),8);
    const ats=()=>sidesOf(P).map(p=>p.querySelector('.at')),hidden=()=>[slotsOf(P)[1].hidden,ats()[1].hidden];eq(ats().map(n=>n.hidden),[true,true]);
    for(const p of sidesOf(P))eq([p.children.at(-1).className,p.querySelectorAll('.at').length],['at',1]);
    for(const b of ats())eq([b.tagName,b.getAttribute('type')||b.type,b.getAttribute('tabindex')],['BUTTON','button',null]);
    await moved(P,'Duress');for(const s of slotsOf(P))s.offsetTop=60;
    await P.press(cardOf(P,'Opt'),0);const at=ats()[1];eq([hidden(),label(at)],[[true,false],'Put Opt here']);
    await P.press(at,0);eq([inPiles(P),P.document.activeElement===cardOf(P,'Opt')],[[['Shock'],['Duress','Opt']],true]);
    // with none picked up it says why, and keeps the focus while the page is drawn again
    at.focus();await P.press(at,0);await P.pass(1600);
    eq([label(at),P.document.activeElement===at],['Click a card first, or drag it here.',true]);
    // room is made: the focus goes from the button to the place. And lost again: back
    const here=slotsOf(P)[1];
    for(const s of slotsOf(P))s.offsetTop=0;
    await P.press(cardOf(P,'Shock'),0);at.focus();await P.press(cardOf(P,'Shock'),0);
    eq([hidden(),P.document.activeElement===here],[[false,true],true]);
    for(const s of slotsOf(P))s.offsetTop=60;
    await P.press(cardOf(P,'Shock'),0);here.focus();await P.press(cardOf(P,'Shock'),0);
    eq([hidden(),P.document.activeElement===at],[[true,false],true]);
    eq(S.posts,[]);
};
SCENARIOS.aDragThatIsCutOff=async()=>{
    const[S,P]=await surveil(['Opt','Shock']);
    const start=async()=>{const m=mouse(P,cardOf(P,'Opt'));m.down();await m.move(sidesOf(P)[1]);eq(carried(P),1);return m};
    // the game is stopped: the window goes, and what was carried with it
    let m=await start();const first=cardOf(P,'Opt'),[,old]=sidesOf(P);
    await comes(P,null,0,{id:''});await P.pass(3000);
    eq([P.panel(),carried(P),old.classList.contains('lit'),first.style.opacity],[false,0,false,'']);
    await m.up(old);eq(S.posts,[]);
    // the table goes on to another question
    await comes(P,pickFrom([lib(1,'Opt'),lib(2,'Shock')],'Put into GRAVEYARD (rest stays on top)',0,2),6,{id:'g2'});await P.pass(3000);
    m=await start();const was=sidesOf(P)[1];
    await comes(P,pickFrom([lib(3,'Opt'),lib(4,'Shock')],'Put into GRAVEYARD (rest stays on top)',0,2),7);
    eq([carried(P),inPiles(P),lit(P),cardOf(P,'Opt').style.opacity],[0,[['Opt','Shock'],[]],[false,false],undefined]);
    await m.up(was);eq([inPiles(P),S.posts],[[['Opt','Shock'],[]],[]]);
    // and the next one works
    await drag(P,'Shock',sidesOf(P)[1]);eq(inPiles(P),[['Opt'],['Shock']]);eq(await sent(P),'#1');
};
SCENARIOS.twoPiles=async()=>{
    const title=w=>`Put into ${w} (rest stays on top)`;
    const cards=[lib(1,'Opt'),lib(2,'Shock')];
    const S=server({decision:5,view:pickFrom(cards,title('GRAVEYARD'),0,2)});const P=await page(S);
    const pileNames=()=>P.$('#ch').querySelectorAll('.pile2').map(p=>[p.getAttribute('aria-label'),p.querySelectorAll('.big').map(b=>b.dataset.n)]);
    const card=name=>cardOf(P,name),move=name=>moved(P,name),done=()=>P.buttons('#ch')[0],said=()=>P.words(done());
    let n=5;
    const again=async(what,list,max)=>{await comes(P,pickFrom(list,title(what),0,max||list.length),++n)};
    const sent=async()=>{await P.press(done());return P.posts()[P.posts().length-1].answer};
    eq(P.q(),'Surveil 2: which cards do you keep on top?');
    const heads=()=>P.$('#ch').querySelectorAll('h3').map(h=>h.textContent);
    eq(pileNames(),[['Keep on top',['Opt','Shock']],['Graveyard',[]]]);eq(heads(),['Keep on top (2)','Graveyard (0)']);
    const note=()=>P.$('#ch').querySelector('.pile2').querySelector('p');
    eq([note().textContent,note().hidden],['1 is drawn first',false]);
    eq(card('Opt').getAttribute('aria-label'),'Opt, on top, 1 of 2. Press to pick it up');
    eq(said(),'Keep both');eq(await sent(),'none');
    await again('GRAVEYARD',cards);
    await move('Shock');
    eq([pileNames(),S.posts.length],[[['Keep on top',['Opt']],['Graveyard',['Shock']]],1]);eq(heads(),['Keep on top (1)','Graveyard (1)']);
    eq(card('Shock').getAttribute('aria-label'),'Shock, in the graveyard. Press to pick it up');
    // with one left on top there is no order to tell
    eq(note().hidden,true);
    eq(said(),'Keep 1, put 1 into the graveyard');eq(await sent(),'#1');
    await again('GRAVEYARD',cards);
    await move('Opt');await move('Shock');eq(said(),'Put both into the graveyard');
    // back again: it stands last (spec 116)
    await move('Opt');eq(pileNames()[0][1],['Opt']);
    await move('Shock');eq(pileNames(),[['Keep on top',['Opt','Shock']],['Graveyard',[]]]);
    await move('Opt');await move('Shock');eq((await sent()).split(';').sort(),['#0','#1']);
    // only the first goes away and comes back: it stands last, which is another order (spec 116)
    await again('GRAVEYARD',[lib(1,'Opt'),lib(2,'Shock'),lib(3,'Duress')]);
    await move('Opt');await move('Opt');eq(pileNames()[0][1],['Shock','Duress','Opt']);eq(await sent(),'top;#1;#2;#0');
    await again('GRAVEYARD',[lib(1,'Opt')]);
    eq([said(),note().hidden],['Keep it',true]);
    await move('Opt');eq(said(),'Put it into the graveyard');eq(await sent(),'#0');
    await again('BOTTOM',cards);
    eq(P.q(),'Scry 2: which cards do you keep on top?');
    eq(pileNames()[1][0],'Bottom of the library');
    eq(card('Opt').getAttribute('aria-label'),'Opt, on top, 1 of 2. Press to pick it up');
    eq(said(),'Keep both');eq(await sent(),'none');
    await again('BOTTOM',cards);await move('Opt');
    eq([said(),card('Opt').getAttribute('aria-label')],['Keep 1, put 1 on the bottom','Opt, on the bottom. Press to pick it up']);
    eq(await sent(),'#0');
    await again('BOTTOM',cards);await move('Opt');await move('Shock');
    eq(said(),'Put both on the bottom');eq((await sent()).split(';').sort(),['#0','#1']);
    await again('BOTTOM',[lib(1,'Opt')]);await move('Opt');eq(said(),'Put it on the bottom');
    // with three cards the numbers differ, and it is all and not both
    for(const[what,to]of[['GRAVEYARD','into the graveyard'],['BOTTOM','on the bottom']]){
      const three=[lib(1,'Opt'),lib(2,'Shock'),lib(3,'Duress')];
      for(const[picked,words,answer]of[[['Shock'],`Keep 2, put 1 ${to}`,'#1'],[['Opt','Duress'],`Keep 1, put 2 ${to}`,'#0;#2'],[['Opt','Shock','Duress'],`Put all 3 ${to}`,'#0;#1;#2']]){
        await again(what,three);for(const name of picked)await move(name);
        eq(said(),words);eq((await sent()).split(';').sort().join(';'),answer)}}
    await again('BOTTOM',[lib(1,'Opt'),lib(2,'Shock'),lib(3,'Opt')]);eq(said(),'Keep all 3');
    // what the coach suggests is marked on its card, wherever that lies, and told
    S.coach={state:'ready',model:'m',measured:'',decision:n+1,picks:['#1'],why:'',problem:''};
    await again('GRAVEYARD',cards);
    const marked=()=>bigs(P).filter(b=>b.classList.contains('advised')).map(b=>b.dataset.n);
    eq(marked(),['Shock']);assert(P.$('#advice').textContent.startsWith('Coach m suggests: put into the graveyard: Shock'),P.$('#advice').textContent);
    await move('Shock');eq([marked(),said()],[['Shock'],'Keep 1, put 1 into the graveyard']);
};
const stackOf=(P)=>P.$('#mid').querySelectorAll('.st');
const entry=(n,kd,d,more)=>Object.assign({n,by:'Ben',d},kd&&{kd},more);
const MODES=['Counter target spell.','Draw two cards, then discard a card.'];
const CRYO={'Seasoned Cryomancer':{type:'Creature',text:'When this creature enters, draw two cards, then discard two cards.\\n{3}{U}{U}, Exile this card from your graveyard: Draw two cards.'},
    'Three Steps Ahead':{type:'Instant',text:'Spree'}};
const replayed=stack=>({people:null,live:false,id:'g1',cards:CRYO,frames:[picture({stack})]});
SCENARIOS.modesOnTheStack=async()=>{
    const stack=[entry('Three Steps Ahead','spell','Three Steps Ahead (3) - x',{mo:[MODES[0],MODES[1],MODES[1]]})];
    const lines=P=>stackOf(P).map(e=>e.querySelectorAll('.mo').map(m=>m.textContent));
    // who watches, and a replay
    let P=await page(server(replayed(stack)));
    eq(lines(P),[[MODES[0],MODES[1],MODES[1]]]);
    // each player, with their question about it
    const view=ask('priority',[way('ok')],{you:{name:'Ada'},them:{name:'Ben'},stack:[{card:3,name:'Three Steps Ahead',by:'Ben',text:'x',kind:'spell',modes:MODES}]});
    P=await page(server({decision:5,view}));
    eq(lines(P),[MODES]);
    // an older replay has none, and opens
    P=await page(server(replayed([{n:'Three Steps Ahead',by:'Ben',d:'x'}])));
    eq([lines(P),stackOf(P)[0].textContent],[[[]],'Three Steps Ahead by Ben']);
};
const HOME=(more)=>ask('priority',[way('ok')],Object.assign({you:{name:'Ada'},them:{name:'Ben'},cards:CRYO},more));
const onStack=(kind,text)=>({card:7,name:'Seasoned Cryomancer',by:'Ben',kind,text});
SCENARIOS.noSpell=async()=>{
    // the texts are the engine's own, with Ben for the player
    const all=[['spell','Seasoned Cryomancer - Creature 2 / 2'],['trigger','Seasoned Cryomancer - When this creature enters, draw two cards.'],['ability','Seasoned Cryomancer (7) - Ben draws two cards.']];
    const drawn=P=>stackOf(P).map(e=>[e.className.split(' ').includes('ab'),e.children.filter(c=>c.tagName!='IMG').map(c=>c.textContent)]);
    const want=[[false,['Seasoned Cryomancer',' by Ben']],
        [true,['Seasoned Cryomancer triggers','Seasoned Cryomancer - When this creature enters, draw two cards.']],
        [true,['Ben uses Seasoned Cryomancer from the graveyard','Draw two cards.']]];
    // before it came on the stack the card lay in a graveyard
    const buried=()=>{const f=picture();f.players[1].gy=[{i:7,n:'Seasoned Cryomancer'}];return f};
    const came=(kind,text,more)=>[buried(),picture(Object.assign({at:1,nlog:1,stack:[entry('Seasoned Cryomancer',kind,text)],
        log:['Add To Stack: Ben activated Seasoned Cryomancer']},more))];
    for(const[i,[kind,text]]of all.entries()){
        // who watches and a replay
        const P=await page(server({people:null,live:false,id:'g1',cards:CRYO,frames:came(kind,text)}));
        eq(drawn(P),[want[i]],kind);
        // the players
        const Q=await page(server({decision:5,view:HOME({stack:[onStack(kind,text)],said:[{kind:'log',text:'Add To Stack: Ben activated Seasoned Cryomancer'}]}),frames:[buried()]}));
        eq(drawn(Q),[want[i]],kind+' asked');
    }
    const Q=await page(server({decision:5,view:HOME({stack:[onStack('ability',all[2][1])]}),frames:[buried()]}));
    eq(Q.q(),'Ben used Seasoned Cryomancer: Draw two cards.');
    // a replay that begins with it on the stack cannot tell from where
    const first=await page(server(replayed([entry('Seasoned Cryomancer','ability',all[2][1])])));
    eq(drawn(first)[0][1][0],'Ben uses Seasoned Cryomancer');
    // without kd the entry is as it was
    const old=await page(server(replayed([{n:'Seasoned Cryomancer',by:'Ben',d:all[2][1]}])));
    eq(drawn(old),[[false,['Seasoned Cryomancer',' by Ben']]]);
    // it lights the graveyard it came from, or its card on the battlefield, and only a spell moves as a card
    const LAVA='Grim Lavamancer (9) - Grim Lavamancer deals 2 damage to Ada.';
    for(const[kind,name,text,lit,grown]of[['ability','Seasoned Cryomancer',all[2][1],['pile'],0],['spell','Seasoned Cryomancer',all[0][1],[],1],
            ['trigger','Seasoned Cryomancer',all[1][1],[],0],['ability','Grim Lavamancer',LAVA,['Grim Lavamancer'],0]]){
        const before=buried();before.players[1].bf=[{i:9,n:'Grim Lavamancer',pt:'1/1'}];
        const S=server({people:null,id:'g1',cards:CRYO,frames:[before]});const P=await page(S);
        const next=picture({nlog:1,at:1,stack:[entry(name,kind,text)],log:[`Add To Stack: Ben activated ${name}`]});next.players[1].bf=before.players[1].bf;next.players[1].gy=before.players[1].gy;
        S.frames.push(next);await P.pass(600);
        eq([P.$('#table').querySelectorAll('.fx-used').map(e=>e.className.includes('pile')?'pile':e.dataset.n),
            P.$('#table').querySelectorAll('.fx-cast').length],[lit,grown],kind+' '+name);
    }
};
SCENARIOS.oneDot=async()=>{
    const cost='{3}{U}{U}, Exile this card from your graveyard',card={id:7,name:'Seasoned Cryomancer',zone:'Graveyard',mine:true};
    const view=HOME({you:{name:'Ada',graveyard:[{id:7,name:'Seasoned Cryomancer'}]}});
    view.question.choices.push({id:'#1',kind:'activate',card,cost,text:cost+': Draw two cards.'});
    const P=await page(server({decision:5,view}));
    const said=P.root.all().flatMap(e=>[...Object.values(e.attrs),...Object.values(e.dataset),e.title||'']).filter(x=>String(x).includes('Draw two cards'));
    assert(said.length,'no label');eq(said.filter(x=>String(x).includes('..')),[]);
};
SCENARIOS.handOfBacks=async()=>{
    const hand=n=>Array.from({length:n},()=>({i:0,n:''}));
    const theirs=P=>P.$('.them .bar').querySelector('.meta');
    const shown=(P,n)=>{const m=theirs(P),b=m.querySelector('.backs');
        if(!n)return eq([m.textContent.includes('no cards in hand'),b],[true,null]);
        eq([b.querySelectorAll('i').length,b.querySelector('b').textContent,b.getAttribute('aria-label'),b.title,b.getAttribute('role')],
            [Math.min(7,n),String(n),`Ben has ${n} card${n==1?'':'s'} in hand`,`Ben has ${n} card${n==1?'':'s'} in hand`,'img']);
        assert(!/in hand/.test(m.textContent),m.textContent)};
    const dealt=n=>{const f=picture();f.players[1].hand=hand(n);return f};
    for(const n of[0,1,5,7,12]){
        // a person's seat, who watches a hidden hand, and a replay of it
        for(const more of[{},{people:null},{people:null,live:false}]){
            const P=await page(server(Object.assign({frames:[dealt(n)]},more)));shown(P,n)}
        const P=await page(friend('Ada',{ready:true,frames:[dealt(n)]}));shown(P,n);
    }
    // your own hand keeps its number, and so does one that a watcher sees
    const S=server({people:null,live:false});const P=await page(S);
    eq([theirs(P).textContent.includes('1 in hand'),theirs(P).querySelector('.backs')],[true,null]);
    await P.press(P.$('#hands'));await P.pass(100);
    assert(theirs(P).querySelector('.backs'));assert(!theirs(P).textContent.includes('Island'));
};
const HAMLET=(i,cn)=>Object.assign({i,n:'Petrified Hamlet',l:1},cn&&{cn});
SCENARIOS.chosenOnCards=async()=>{
    const frames=[picture(),picture({at:1,nlog:1}),picture({at:2,nlog:2})];
    frames[0].players[0].bf=[HAMLET(5),HAMLET(6)];
    frames[1].players[0].bf=[HAMLET(5,'Watery Grave'),HAMLET(6,'Opt')];
    frames[1].players[1].bf=[{i:8,n:'Pithing Needle',cn:'Shock'},{i:9,n:'Coldsteel Heart',cc:'WU'}];
    frames[2].players.forEach((p,i)=>p.bf=frames[1].players[i].bf);
    const P=await page(server({people:null,live:false,id:'g1',frames}));
    const mine=P.$('.me').querySelectorAll('.ld'),theirs=P.$('.them .field').querySelectorAll('.c');
    eq(mine.map(e=>e.querySelectorAll('.named').map(x=>x.textContent)),[['named: Watery Grave'],['named: Opt']]);
    eq(mine.map(e=>e.dataset.more),['Chosen name: Watery Grave.','Chosen name: Opt.']);
    eq(theirs.map(e=>e.querySelector('.named').textContent),['named: Shock','chosen: white and blue']);
    assert(theirs[0].dataset.state.includes('Chosen name: Shock.'));
    const log=P.$('#acts').textContent;
    for(const line of['Ada named Watery Grave for Petrified Hamlet.','Ada named Opt for Petrified Hamlet.','Ben named Shock for Pithing Needle.','Ben chose white and blue for Coldsteel Heart.'])
        eq(log.split(line).length,2,line+' once in '+log);
    // the words before the choice stand apart, so that a tapped tile can leave them out. A screen reader hears them all the same
    const taps=picture();taps.players[0].bf=[HAMLET(5,'Opt'),Object.assign({t:1},HAMLET(6,'Opt')),{i:7,n:'Uncharted Haven',l:1,t:1,cc:'R'}];
    const U=await page(server({people:null,live:false,id:'g1',frames:[taps]})),tiles=U.$('.me').querySelectorAll('.ld');
    eq(tiles.map(e=>[e.classList.contains('t'),e.querySelector('.named').children.map(x=>[x.tagName,x.textContent])]),
        [[false,[['I','named: '],['SPAN','Opt']]],[true,[['I','named: '],['SPAN','Opt']]],[true,[['I','chosen: '],['SPAN','red']]]]);
    eq(tiles.map(e=>e.getAttribute('aria-label').split(', ').pop()),['named: Opt','named: Opt','chosen: red']);
    // the same in a question, and in the gold line, for both players
    const land=(id,cn)=>Object.assign({id,name:'Petrified Hamlet',zone:'Battlefield',mine:false,land:true},cn&&{chosenName:cn});
    const before=HOME({them:{name:'Ben',battlefield:[land(5)]},you:{name:'Ada',life:20}});
    const after=HOME({them:{name:'Ben',battlefield:[land(5,'Watery Grave')]},you:{name:'Ada',life:20}});
    const S=server({decision:5,view:before});const Q=await page(S);
    await Q.press('Let it resolve',1);await comes(Q,after,6);
    assert(Q.$('#went').textContent.includes('Ben named Watery Grave for Petrified Hamlet.'),Q.$('#went').textContent);
    eq(Q.$('.them .field').querySelector('.ld').querySelector('.named').textContent,'named: Watery Grave');
};
(async()=>{const out={};for(const[name,f]of Object.entries(SCENARIOS)){
    if(INPUT.only?name!=INPUT.only:name=='everyChoice')continue;
    try{await f();out[name]='ok'}catch(e){out[name]=String(e&&e.stack||e).split('\n').slice(0,30).join('\n')}}
    process.stdout.write(JSON.stringify(out))})();
"""

class Tree(HTMLParser):
    """The page's markup as [tag, attributes, children, own text], for the stand-in browser."""

    def __init__(self):
        super().__init__()
        self.root = ['html', {}, [], '']
        self.open = [self.root]
        self.feed(re.sub(r'(?s)<(style|script)>.*?</\1>', '', HTML))

    def handle_starttag(self, tag, attrs):
        node = [tag, dict(attrs), [], '']
        self.open[-1][2].append(node)
        if tag not in ('meta', 'link', 'img', 'input', 'br'):
            self.open.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, 0, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                return

    def handle_data(self, data):
        self.open[-1][3] += data.strip()


@functools.lru_cache(maxsize=None)
def played(only=None):
    """How each scenario went. One Node process runs them all, but for `everyChoice`: it takes as
    long as the rest, so only its own test runs it."""
    script = re.search(r'(?s)<script>(.*)</script>', HTML)[1]
    start = (
        'async function start(document,fetch,setTimeout,setInterval,Date,AbortSignal,addEventListener,'
        'location,history,ResizeObserver,matchMedia,innerWidth,innerHeight,navigator,AudioContext,localStorage,clearTimeout){\n' + script + '\n}\n'
    )
    # counts how often the points of the graph are worked out, and can make that fail (spec 081)
    begins = 'function curve(game,frames){\n'
    assert script.count(begins) == 1
    start = start.replace(begins, begins + "H.curved=(H.curved||0)+1;if(H.breakCurve)throw Error('broken');\n")
    with open(os.path.join(ROOT, 'tests', 'engine_views_087.json'), encoding='utf-8') as f:
        asked = json.load(f)
    # every question of turns played with full control on (spec 094), as the engine asked them
    with open(os.path.join(ROOT, 'tests', 'engine_views_094.json'), encoding='utf-8') as f:
        stepped = json.load(f)
    sent = dict(tree=Tree().root, views=views(), asked=asked, stepped=stepped, only=only)
    return page_run(PAGE_HARNESS + start + PAGE_SCENARIOS, sent)


@unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 045 by hand')
class Seat(unittest.TestCase):
    def test_lands_at_a_glance(self):
        self.played('landsAtAGlance')
        # a tapped one leans by 6 degrees and is faded, but not its picture
        self.assertIn('transform:rotate(6deg)', rule('.ld.t'))
        self.assertIn('opacity:.6', rule('.ld.t>:not(img)'))
        self.assertNotIn('opacity', rule('.ld.t'))

    def test_lands_can_be_chosen_as_before(self):
        self.played('landsAsBefore', 'clickLands', 'tapOnBoard')

    def test_how_many_lands_are_left(self):
        self.played('landsCounted')
        self.assertIn('display:none', rule('.thin'))
        narrow = re.search(r'@media\(max-width:1239px\)\{\.meta>\.wide\{display:none\}\.meta>\.thin\{display:inline\}', HTML)
        self.assertTrue(narrow)

    def test_land_notes(self):
        only = 'Makes some mana only while you control an Island or a Swamp.'
        tapped = 'Enters tapped, so you can use it from the next turn on.'
        rows = [
            # a real card of each row of spec 093, section 4
            ('{T}: Add {U}.\n{T}: Add {B}. Activate only if you control an Island or a Swamp.', [only]),
            (
                'This land enters tapped unless you control two or more other lands.\n{T}: Add {U} or {B}.',
                ['Enters tapped, unless you control two or more other lands.'],
            ),
            ('This land enters tapped.\n{T}: Add {U} or {B}.', [tapped]),
            ('Dimir Guildgate enters tapped.\n{T}: Add {U} or {B}.', [tapped]),
            (
                "({T}: Add {U} or {B}.)\nAs this land enters, you may pay 2 life. If you don't, it enters tapped.",
                ['Pay 2 life to use it at once. Otherwise it enters tapped.'],
            ),
            (
                "This land enters tapped.\n{T}: Add {U} or {B}.\n{2}{U}{B}: Until end of turn, this land becomes a 4/4 blue and black Shark creature with deathtouch. It's still a land.",
                [tapped, 'Can become a 4/4 creature for {2}{U}{B}.'],
            ),
            (
                "{T}: Add {C}.\n{4}: Dread Statuary becomes a 4/2 Golem artifact creature until end of turn. It's still a land.",
                ['Can become a 4/2 creature for {4}.'],
            ),
            (
                '{T}, Sacrifice this land: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle.',
                ['Can be sacrificed for an effect.'],
            ),
            (
                '{T}, Pay 1 life, Sacrifice Arid Mesa: Search your library for a Mountain or Plains card.',
                ['Can be sacrificed for an effect.'],
            ),
            (
                '{T}: Add {C}.\n{T}: Add {U} or {B}. This land deals 1 damage to you.',
                ['Costs you life when you tap it for some mana.'],
            ),
            (
                'Whenever this land becomes tapped, it deals 1 damage to you.\n{T}: Add one mana of any color.',
                ['Costs you life when you tap it for some mana.'],
            ),
            (
                'As this land enters, choose a creature type.\n{T}: Add {C}.',
                ['You choose something when it enters.'],
            ),
            (
                "When this land enters, choose a land card name.\nLands with the chosen name have \"{T}: Add {C}.\"",
                ['You choose something when it enters.'],
            ),
            # no sentence: a basic land, and five complicated lands that fit no row
            ('({T}: Add {B}.)', []),
            ('{T}: Add one mana of any type that a land you control could produce.', []),
            ('{T}: Add one mana of any color that a land an opponent controls could produce.', []),
            ('{T}: Untap target attacking creature. Prevent all combat damage that would be dealt to and dealt by that creature this turn.', []),
            ("{T}: Add {C}. If you control an Urza's Mine and an Urza's Power-Plant, add {C}{C}{C} instead.", []),
            ('{2}, {T}: Add {B} for each Swamp you control.', []),
            # nor where a sentence would not be certain
            ('If you control two or more other lands, this land enters tapped.\n{T}: Add {G}.', []),
            ('As this land enters, you may reveal a Giant card from your hand. If you don\'t, this land enters tapped.', []),
            ('{T}: Add {C}{C}. This land deals 2 damage to you.', []),
            ('{T}: This land deals 1 damage to target attacking creature.', []),
            ('{3}, {T}, Sacrifice a land: Destroy target nonbasic land.', []),
            ('{2}{G}: Target land becomes a 3/3 creature.', []),
            ('{X}{G}: Until end of turn, this land becomes an X/X green Hydra creature.', []),
            ('Lands you control have "{T}, Sacrifice this land: Draw a card."', []),
            # three at most
            (
                'This land enters tapped.\n{T}: Add {B}. Activate only if you control a Swamp.\n{1}: This land becomes a 8/8 creature.\n{T}, Sacrifice this land: Draw.',
                ['Makes some mana only while you control a Swamp.', tapped, 'Can become an 8/8 creature for {1}.'],
            ),
        ]
        got = pure(*[('landNotes', text) for text, _ in rows])
        for row, notes in zip(rows, got):
            self.assertEqual(notes, row[1], row[0])

    def test_lands_of_an_old_replay(self):
        self.played('landsOfAnOldReplay')

    def test_nonbasic_lands_have_their_picture(self):
        self.played('landPictures')
        # a card as large as a creature's, and a tile where the cards are small
        self.assertIn('width:174px;min-height:81px', rule('.field:not(.small,.tiles) .ld.p'))
        self.assertIn('width:174px;min-height:81px', rule('.c.p'))
        self.assertIn('display:none', rule('.small .ld>img,.tiles .ld>img'))

    def test_who_blocks_whom(self):
        self.played(
            'blocksBeforeDone',
            'blocksAfterDone',
            'blocksAfterCombat',
            'blocksAfterADeath',
            'blocksSaidOnce',
        )

        def creatures(*ids, a=None):
            return [dict(i=i, n='Goblin', **(dict(a=a) if a else {})) for i in ids]

        def blocked(*frames):
            got = Page.call('actions', frames, [], {}, len(frames) - 1)
            return [a['text'] for a in got if ' blocked ' in a['text']]

        lines = (
            'Combat: Ben assigned Goblin (8) and Goblin (9) to attack Ada.\n'
            'Ada assigned Wall (1) to block Goblin (8).'
        )
        wall = [dict(i=1, n='Wall')]

        def board(at, *ids, log=(), a=None, turn=2):
            bf = dict(Ada=wall, Ben=creatures(*ids, a=a))
            return frame(at, log, turn=turn, phase='MAIN2', bf=bf)

        # no picture shows the fight: the picture before has the order, which is not the line's
        got = blocked(board(0, 9, 8), board(1, 9, 8, log=[lines]))
        self.assertEqual(got, ['Ada blocked Goblin (2) with Wall'])
        # or the line's own picture, where the one before lacks one of them
        got = blocked(board(0, 9), board(1, 9, 8, log=[lines]))
        self.assertEqual(got, ['Ada blocked Goblin (2) with Wall'])
        # or the one before, where an attacker is gone by the line's own picture
        got = blocked(board(0, 9, 8), board(1, 9, log=[lines]))
        self.assertEqual(got, ['Ada blocked Goblin (2) with Wall'])
        # where neither has them all, there is no number
        got = blocked(board(0, 9), board(1, 9, log=[lines]))
        self.assertEqual(got, ['Ada blocked Goblin with Wall'])

        # the block is told after one of three has died: the others keep their numbers
        two = lines.replace('to block Goblin (8)', 'to block Goblin (9)')
        got = blocked(board(0, 8, 9, 10, a='Ada'), board(1, 9, 10, a='Ada', log=[two]))
        self.assertEqual(got, ['Ada blocked Goblin (2) with Wall'])

        # a later combat of some of them does not number the lines of an earlier one anew
        def block(*ids):
            return 'Combat: ' + '\n'.join(f'Ada assigned Wall (1) to block Goblin ({i}).' for i in ids)

        got = blocked(
            board(0, 8, 9, 10, a='Ada', log=[block(8, 9, 10)], turn=1),
            board(1, 8, 9, 10, turn=1),
            board(2, 9, 10, a='Ada', log=[block(9, 10)], turn=3),
        )
        want = [f'Ada blocked Goblin ({n}) with Wall' for n in (1, 2, 3, 1, 2)]
        self.assertEqual(got, want)

        # a creature that had a number has none when it attacks alone later, with or without a picture
        # of that fight
        alone = (
            'Combat: Ben assigned Goblin (8) to attack Ada.\nAda assigned Wall (1) to block Goblin (8).'
        )
        first = board(0, 8, 9, a='Ada')
        for between in ([board(1, 8, 9)], []):
            for seen in ('Ada', None):
                bf = dict(Ada=wall, Ben=creatures(8, a=seen) + creatures(9))
                later = frame(2, [alone], turn=4, bf=bf)
                got = blocked(first, *between, later)
                self.assertEqual(got, ['Ada blocked Goblin with Wall'], (between, seen))

    def test_small_words(self):
        self.played('smallWords', 'smallChoices', 'lookingBack', 'aTriggerOnItsWay', 'deadLink')
        self.assertRegex(HTML, r'[},]\.dead\{display:none!important\}')
        # Pass stands for the pass that the page does not have in the other player's end step
        priority = view('priority', [dict(id=i, kind=i, label=i) for i in ('pass', 'next', 'turn')])
        coach = dict(state='ready', decision=3, picks=['next'])
        for yours, want in ((False, 'pass'), (True, 'next')):
            at_end = dict(priority, yourTurn=yours, phase='END_OF_TURN')
            got = pure(['advised', coach, at_end, 3])[0]
            self.assertEqual(got, [dict(id=want, n=1)], yours)

    def test_the_menu_remembers(self):
        self.played('menuRemembers')

    def test_new_lines_are_text(self):
        self.played('newLinesAreText')

    def test_a_loss_after_it_was_turned_up(self):
        down = 1_000_000

        def seen(you=(), them=(), log=(), mine=(), theirs=(), zone='graveyard'):
            def bf(ids):
                return [dict(id=i, faceDown=True) if i > down else dict(id=i, name='N') for i in ids]

            def pile(ids):
                return [dict(id=i) for i in ids]

            text = 'Zone Change: %s was put into Graveyard from Battlefield.'
            return dict(
                you={'name': 'Ada', 'battlefield': bf(you), zone: pile(mine)},
                them={'name': 'Ben', 'battlefield': bf(them), zone: pile(theirs)},
                said=[dict(kind='log', text=text % x) for x in log],
            )

        morph, other = down + 1, down + 2
        died, dead = 'Skirk Commando (13)', 'Face-down card (H2)'
        token = 'Goblin Token (90)'
        rows = [
            # turned face up and died
            (seen([morph]), seen(log=[died], mine=[13]), ['You lost Skirk Commando.']),
            (seen([], [morph]), seen(log=[died], theirs=[13]), ['Ben lost Skirk Commando.']),
            (seen([morph]), seen(log=[died], mine=[13], zone='exile'), ['You lost Skirk Commando.']),
            # one is turned up and lives, the other dies face down
            (seen([morph, other]), seen([14], log=[dead]), ['You lost a face-down card.']),
            # both die, one of them turned up
            (
                seen([morph, other]),
                seen(log=[died, dead], mine=[13]),
                ['You lost a face-down card and Skirk Commando.'],
            ),
            # turned up, it lives: nothing is lost
            (seen([morph]), seen([13]), []),
            # died and came back, as with persist
            (seen([morph]), seen([13], log=[died]), []),
            # the face-down card left in another way, and a token came and went
            (seen([morph]), seen(log=[token]), []),
            # a card with a name of its own, face down
            (seen([morph]), seen(log=['Cyberman (H1)']), ['You lost Cyberman.']),
            # nothing was face down: a card that came and went takes no one's place
            (seen([20]), seen([20], log=['Elvish Mystic (90)'], mine=[90]), []),
            # the one turned up is told once, not again for another that came down face down
            (seen([morph]), seen(log=[died, dead], mine=[13]), ['You lost Skirk Commando.']),
        ]
        got = pure(*[('losses', a, b) for a, b, _ in rows])
        for i, (row, lines) in enumerate(zip(rows, got)):
            self.assertEqual(lines, row[2], i)

    def test_an_aura_is_on_its_creature(self):
        self.played('auraOnCreature')
        # the edge of an Aura that enters lies 4px outside its line, so the line cuts nothing off: the name does
        line = rule('.c .worn')
        self.assertNotIn('overflow', line)
        self.assertIn('position:relative', line)
        for want in ('display:block', 'white-space:nowrap', 'overflow:hidden', 'text-overflow:ellipsis'):
            self.assertIn(want, rule('.c .worn>bdi'))

    def test_the_curve_tells_only_your_own_chance(self):
        self.played('curveOwn')

    def test_the_curve_opens_beside_a_question(self):
        self.played('curveAsk')

    def test_a_pile_opens_beside_a_question(self):
        self.played('pileBesideQuestion')

    def test_ward_says_that_a_question_comes(self):
        self.played('wardNote')
        got = pure(['wardNote', [dict(by='Ben', d='Ward of Bones (5) - Artifact')], 'Ada'], ['wardNote', [dict(by='Ben', d='Ward {2} (x)')], ''])
        self.assertEqual(got, ['', ''])

    def test_the_hand_has_pictures(self):
        self.assertEqual(played()['handPictures'], 'ok', played()['handPictures'])
        full = '.h.pics:not(.small):not(.bare)>'
        image = rule(full + '.c.hp>img')
        for want in ('width:36px', 'height:50px', 'object-fit:contain'):
            self.assertIn(want, image)
        # as wide as before, one height with and without a picture, and no pictures in the small form
        self.assertIn('width:104px', rule('.h .c'))
        self.assertIn('min-height:58px', rule(full + '.c:not(.x)'))
        self.assertIn('display:none', rule('.h.small>.c>img,.h.bare>.c>img'))

    def test_full_control(self):
        self.played('fullControl', 'fullWords', 'fullStack', 'fullSince')

    def test_every_choice_in_words(self):
        saved = views()
        got = dict(zip(saved, pure(*[('choices', v[0]) for v in saved.values()])))
        for name, entries in got.items():
            offered = [c['id'] for c in saved[name][0]['question'].get('choices', [])]
            self.assertEqual(sorted(i for e in entries for i in e['ids']), sorted(offered), name)
            for e in entries:
                self.assertEqual((e['id'], e['count']), (e['ids'][0], len(e['ids'])), name)
                # a blocker's question numbers the attackers of one name, from 1 (spec 088)
                text = re.sub(r'(?<=/\d) \([1-9]\)(?=,|$)', '', e['text'])
                self.assertNotRegex(text + e['hint'], 'CARDNAME|NICKNAME| id\\d|\\(\\d+\\)')

        def says(name, *want):
            have = [(e['text'], e['hint'], e['count']) for e in got[name]]
            for text, hint, count in want:
                self.assertIn((text, hint, count), have, name)

        says('land', ('Play Mountain', '', 5), ('Tap Mountain for R', '', 2))
        says('stacked', ('Cast Shock, {R}', '', 2), ('Let it resolve', 'Raging Goblin resolves.', 1))
        says('words', ('Play Multiversal Passage', '', 1))
        says('attack', ('Raging Goblin 1/1 attacks Ada', 'Haste', 2))
        says('kick', ('Cast Burst Lightning with Kicker – {4}, {4}{R}', '', 1))
        says('evoke', ('Cast Deceit with Evoke, {U/B}{U/B}', '', 1))
        says('warp', ('Cast Nova Hellkite with Warp, {2}{R}', '', 1))
        says('flashback', ('Cast Think Twice with Flashback, {2}{U}', 'From your graveyard', 1))
        web = "{W}, Return a Creature.tapped you control to its owner's hand"
        text = 'Cast Spider-Man, Web-Slinger with Web Slinging, ' + web
        says('web', (text, '', 1))
        says('words', ('Cast Bitter Triumph, {1}{B}, Pay 3 life', '', 1))
        says('words', ('Cast Bitter Triumph, {1}{B}, Discard a card', '', 1))
        firebrand = 'Use Fanatical Firebrand: {T}, Sacrifice Fanatical Firebrand: It deals 1 damage'
        self.assertTrue(got['sacrifice'][0]['text'].startswith(firebrand))
        self.assertIn('Haste', got['sacrifice'][0]['hint'])
        self.assertNotIn('Forge picks', got['sacrifice'][0]['hint'])
        says('walker', ('Raging Goblin 1/1 attacks Ben', 'Haste', 1))
        jace = 'attacks The Theorist, Jace Beleren (loyalty '
        self.assertIn(jace, got['walker'][1]['text'])
        needs = [e['text'] for e in got['needs']]
        self.assertTrue(all(t.endswith(', needs 2 blockers') for t in needs), needs)
        self.assertRegex(got['block'][0]['text'], r'^Walking Corpse 2/2 blocks .+ \d+/\d+ \(1\)$')
        says('targets', ('Walking Corpse 2/2, yours', '', 1), ('Gravedigger 2/2, yours', '', 1))
        says('discard', ("Raise the Alarm, Ada's, in hand", '', 2), ("Shock, Ada's, in hand", '', 1))
        says('target', ('Ada', '', 1), ('Ben', '', 1))
        says('keep', ('Keep', '', 1), ('Mulligan', '', 1))
        self.assertTrue(got['order'][0]['text'].startswith('Impact Tremors: Whenever a creature'))
        says('land', ('Pass', 'Goes to combat. You can still play cards in your second main phase.', 1))
        self.assertEqual(got['name'], [])
        # what the saved views do not have: state that tells two cards apart, and a face-down card
        claw = dict(name='Hired Claw', zone='Battlefield', creature=True, power=1, toughness=2)
        entries, hidden, mode = pure(
            (
                'choices',
                view(
                    'choose',
                    [
                        offer('#0', 'card', tapped=True, **claw),
                        offer('#1', 'card', **claw),
                        offer('#2', 'card', damage=1, **claw),
                        offer('#3', 'card', counters={'P1P1': 2}, **claw),
                        offer('#4', 'card', mine=False, **claw),
                        offer('#5', 'card', **claw),
                        offer('#6', 'card', sick=True, **claw),
                    ],
                ),
            ),
            (
                'choices',
                view('choose', [offer('#0', 'card', zone='Exile', under='Shock')]),
            ),
            (
                'choices',
                dict(
                    view('choose', [dict(id='#0', kind='text', label='CARDNAME deals 2 damage.')]),
                    question=dict(
                        kind='choose',
                        title='MODE for Abrade: ',
                        min=1,
                        max=1,
                        choices=[dict(id='#0', kind='text', label='CARDNAME deals 3 damage.')],
                    ),
                ),
            ),
        )
        self.assertEqual(
            [(e['text'], e['hint'], e['ids']) for e in entries],
            [
                ('Hired Claw 1/2, yours, tapped', '', ['#0']),
                ('Hired Claw 1/2, yours', '', ['#1', '#5']),
                # damage comes off the toughness, and is named beside it (spec 077)
                ('Hired Claw 1/1, 1 damage, yours', '', ['#2']),
                ('Hired Claw 1/2, yours', '2 +1/+1', ['#3']),
                ("Hired Claw 1/2, Ben's", '', ['#4']),
                ('Hired Claw 1/2, yours', 'new', ['#6']),
            ],
        )
        self.assertEqual(hidden[0]['text'], 'a face-down card (Shock), yours, in exile')
        self.assertEqual(mode[0]['text'], 'Abrade deals 3 damage.')

    def test_only_cards_alike_are_one_button(self):
        for name, saved in views().items():
            v = saved[0]
            offered = {c['id']: c for c in v['question'].get('choices', [])}
            (entries,) = pure(('choices', v))
            for e in entries:
                alike, ids = set(), []
                for i in e['ids']:
                    c = json.loads(json.dumps(offered[i]))
                    ids.append(c.get('card', {}).pop('id', i))
                    del c['id']
                    c.pop('label', None) if 'card' in c else None
                    alike.add(json.dumps(c, sort_keys=True))
                self.assertEqual(len(alike), 1, (name, e['text']))
                self.assertEqual(len(ids), len(set(ids)), (name, e['text']))

        def told(cards, choices, **more):
            you = dict(name='Ada', battlefield=cards)
            (entries,) = pure(('choices', view('choose', choices, you=you, **more)))
            return [(e['text'], e['hint'], e['ids']) for e in entries]

        claw = dict(name='Hired Claw', zone='Battlefield', creature=True, mine=True, type='Creature')

        def two(kind, first=None, second=None, **more):
            cards = [dict(claw, id=1, **(first or {})), dict(claw, id=2, **(second or {}))]
            offered = [dict(id='#%d' % i, kind=kind, card=c, text='Ping.') for i, c in enumerate(cards)]
            return told(cards, offered, **more)

        self.assertEqual(two('activate')[0][2], ['#0', '#1'])
        rows = [
            (dict(tapped=True), 'tapped'),
            (dict(sick=True), 'new'),
            (dict(counters={'P1P1': 1}), '+1/+1'),
            (dict(keywords=['Flying']), 'Flying'),
            (dict(chosenType='Goblin'), 'Goblin'),
            (dict(token=True), 'token'),
            (dict(type='Legendary Creature'), 'Legendary Creature'),
        ]
        for differs, word in rows:
            got = two('activate', differs)
            self.assertEqual([ids for _, _, ids in got], [['#0'], ['#1']], word)
            self.assertIn(word, got[0][1])
        # damage is told in the text of the one that has it, and not a second time beside it (spec 077)
        got = two('activate', dict(damage=1))
        self.assertEqual([(t, h, i) for t, h, i in got], [('Use Hired Claw 0/-1, 1 damage: Ping.', '', ['#0']), ('Use Hired Claw: Ping.', '', ['#1'])])
        # two cards alike but for one thing that the text or the number then tells
        for differs in (
            dict(power=1),
            dict(toughness=1),
            dict(under='Shock'),
            dict(faceDown=True),
            dict(loyalty=3),
            dict(zone='Graveyard'),
        ):
            got = two('activate', differs)
            self.assertEqual([ids for _, _, ids in got], [['#0'], ['#1']], differs)
            self.assertNotEqual(got[0][:2], got[1][:2], differs)
        # an attacker by the planeswalker it attacks, and by who blocks it
        walkers = dict(them=dict(name='Ben', battlefield=[dict(id=i, name='Jace', planeswalker=True) for i in (8, 9)]))
        got = two('card', combat=[dict(attacker=1, attacked=8), dict(attacker=2, attacked=9)], **walkers)
        self.assertEqual([i for _, _, i in got], [['#0'], ['#1']])
        walls = dict(them=dict(name='Ben', battlefield=[dict(id=8, name='Wall'), dict(id=9, name='Bear')]))
        got = two('card', combat=[dict(attacker=1, blockers=[8]), dict(attacker=2, blockers=[9])], **walls)
        self.assertEqual([h for _, h, _ in got], ['attacking, blocked by Wall', 'attacking, blocked by Bear'])
        # the source of what is on the stack is not named by it
        got = two('card', stack=[dict(card=1, name='Claw', by='Ada', text='Fight.')])
        self.assertEqual([h for _, h, _ in got], ['Claw on the stack', ''])
        # two equal Auras on different creatures
        bears = [dict(claw, id=i) for i in (1, 2)]
        auras = [dict(id=i + 5, name='Pacifism', zone='Battlefield', mine=True, attachedTo=i) for i in (1, 2)]
        got = told(bears + auras, [dict(id='#%d' % i, kind='card', card=c) for i, c in enumerate(auras)])
        self.assertEqual([i for _, _, i in got], [['#0'], ['#1']])
        attack = dict(combat=[dict(attacker=1, blockers=[])])
        for kind in ('activate', 'card'):
            got = two(kind, **attack)
            self.assertEqual([(h, i) for _, h, i in got], [('attacking', ['#0']), ('', ['#1'])])
        blocking = dict(combat=[dict(attacker=9, blockers=[2])])
        self.assertEqual([h for _, h, _ in two('card', **blocking)], ['', 'blocking a face-down card'])
        aura = dict(id=7, name='Pacifism', zone='Battlefield', attachedTo=1)
        cards = [dict(claw, id=1), dict(claw, id=2), aura]
        got = told(cards, [dict(id='#%d' % i, kind='card', card=c) for i, c in enumerate(cards)])
        self.assertEqual([h for _, h, _ in got], ['with Pacifism', '', 'on Hired Claw'])
        targeted = dict(stack=[dict(card=9, name='Shock', by='Ben', text='Shock deals 2 damage to Hired Claw (2).')])
        self.assertEqual([h for _, h, _ in two('card', **targeted)], ['', 'named by Shock on the stack'])
        # two of one spell on the stack are told apart, though nothing but their place differs
        spell = dict(name='Shock', zone='Stack')
        stack = [dict(card=i, name='Shock', by='Ben', text='Shock deals 2 damage to Ada.') for i in (1, 2)]
        got = told([], [dict(id='#%d' % i, kind='card', card=dict(spell, id=i + 1)) for i in (0, 1)], stack=stack)
        self.assertEqual([i for _, _, i in got], [['#0'], ['#1']])
        self.assertTrue(got[0][0].endswith('(1 of 2)'))
        # each of these two can block one of two equal attackers only
        goblin = dict(name='Goblin', zone='Battlefield', creature=True)
        walls = [dict(claw, id=1), dict(claw, id=2)]
        them = dict(name='Ben', battlefield=[dict(goblin, id=8), dict(goblin, id=9)])
        hits = [dict(id='#%d' % i, kind='block', card=walls[i], other=8 + i) for i in (0, 1)]
        self.assertEqual([i for _, _, i in told(walls, hits, them=them)], [['#0'], ['#1']])
        # two in exile may differ in what lets them be cast
        flame = dict(name='Shock', zone='Exile', mine=True)
        got = told([], [dict(id='#%d' % i, kind='cast', card=dict(flame, id=i + 1)) for i in (0, 1)])
        self.assertEqual([i for _, _, i in got], [['#0'], ['#1']])
        # an adventure and its creature: one card, one cost, and nothing in the view between them
        rider = dict(name='Murderous Rider', zone='Hand', mine=True)
        cast = [dict(id='#%d' % i, kind='cast', card=dict(rider, id=i // 2), cost='{1}{B}{B}') for i in range(4)]
        same = 'The table does not tell these apart'
        self.assertEqual(
            told([], cast),
            [
                ('Cast Murderous Rider, {1}{B}{B} (1 of 2)', same, ['#0', '#2']),
                ('Cast Murderous Rider, {1}{B}{B} (2 of 2)', same, ['#1', '#3']),
            ],
        )

    def test_the_question_in_words(self):
        saved = views()
        got = dict(zip(saved, pure(*[('question', v[0]) for v in saved.values()])))
        want = {
            'land': ('Your first main phase.', 1, 1),
            'land2': ('Your second main phase.', 1, 1),
            'ok': ('Ben has Raging Goblin on the stack. Floating: {R}. It is gone when this step ends.', 1, 1),
            'attack': ('Which creatures attack?', 0, 3),
            'block': ('Which creatures block?', 0, 3),
            'target': ('Choose a target for Shock: Shock deals 2 damage to any target.', 1, 1),
            'targets': ('Choose a target for Deceit.', 0, 1),
            'discard': ('Choose what Ada discards for Duress.', 1, 1),
            'tohand': ('Discard down to your hand size.', 1, 1),
            'order': ('Which of your triggers happens first? Pick them in that order.', 2, 2),
            'name': ('Name a card for Petrified Hamlet.', 1, 1),
            'type': ('Multiversal Passage: choose Basic Land', 1, 1),
            'keep': ('Keep this hand? You are on the draw.', 1, 1),
        }
        for name, (text, low, high) in want.items():
            self.assertEqual(got[name], dict(text=text, **{'from': low, 'to': high}), name)
        titles = {
            'Pay Pay 2 life for Multiversal Passage: ?': 'Pay 2 life for Multiversal Passage?',
            'Pay {1} for Soul Warden: ?': 'Pay {1} for Soul Warden?',
            'Pay Sacrifice a creature for X: ?': 'Sacrifice a creature for X?',
            'KEEP? (on the draw) bottom 2 | Shock': 'Keep this hand? You are on the draw. 2 of these cards would go to the bottom.',
            'MODE for Abrade: ': 'Choose a mode for Abrade.',
            'TARGET for Feather of Flight: CARDNAME': 'Choose a target for Feather of Flight.',
            'Use trigger? Spellbook Vendor: ': 'Use the trigger of Spellbook Vendor?',
            'DISCARD 2, or 1 of type Creature': 'Discard 2 cards, or 1 Creature.',
            'DISCARD Faithless Looting: ': 'Choose what to discard for Faithless Looting.',
            'BOTTOM after mulligan': 'Choose what goes to the bottom of your library.',
            'Put into BOTTOM (rest stays on top)': 'Choose what goes to the bottom. The rest stays on top.',
            'Put into GRAVEYARD (rest stays on top)': 'Choose what goes to your graveyard. The rest stays on top.',
            'SACRIFICE Sheoldred: pick one (33)': 'SACRIFICE Sheoldred: pick one',
            ': You have multiple legendary permanents named "X" (4) id7': 'You have multiple legendary permanents named "X"',
            'Use trigger? Soul Warden: CARDNAME gains 1.': 'Use trigger? Soul Warden: Soul Warden gains 1.',
        }
        asked = []
        for title in titles:
            v = view('choose')
            v['question']['title'] = title
            asked.append(('question', v))
        self.assertEqual([q['text'] for q in pure(*asked)], list(titles.values()))
        theirs = view(phase='COMBAT_DECLARE_BLOCKERS')
        mine = view(yourTurn=True, stack=[dict(name='Shock', by='Ada')])
        self.assertEqual(
            [q['text'] for q in pure(('question', theirs), ('question', mine))],
            ["Ben's turn: after blocks.", 'Your Shock is on the stack.'],
        )

    def test_reply(self):
        one = view(choices=[offer('#0', 'play'), offer('#1', 'pass')])

        def asks(low, high, kind='choose'):
            q = [offer('#%d' % i, 'card') for i in range(3)]
            v = view(kind, q)
            v['question'].update(min=low, max=high)
            return v

        rows = [
            (one, ['#1'], '#1'),
            (one, [], ''),
            (one, ['#0', '#1'], ''),
            (one, ['#7'], ''),
            (asks(1, 2), ['#2', '#0'], '#2;#0'),
            (asks(2, 3), ['#0'], ''),
            (asks(1, 2), ['#0', '#1', '#2'], ''),
            (asks(1, 2), ['#0', '#0'], ''),
            (asks(3, 3, 'order'), ['#2', '#0', '#1'], '#1;#0;#2'),
            (asks(3, 3, 'order'), ['#2', '#0'], ''),
            (asks(0, 3, 'attack'), [], 'none'),
            (view('name'), ['Shock'], 'Shock'),
            (view('name'), [' Shock '], 'Shock'),
            (view('name'), [''], ''),
            (view('name'), [], ''),
            (view('name'), ['a\nb'], ''),
            (view('name'), ['x' * 201], ''),
            (view('name'), ['x' * 200], 'x' * 200),
            (dict(view(choices=[offer('#0', 'pass')]), error='x'), ['#0'], ''),
        ]
        got = pure(*[('reply', v, picked) for v, picked, _ in rows])
        self.assertEqual(got, [want for _, _, want in rows])

    def test_shares_of_damage(self):
        def asked(what, target):
            v = view('choose', [dict(id='#0', kind='text', label='1')])
            v['question']['title'] = 'SHARE for Arc Lightning: %s to %s, 3 left' % (what, target)
            return v

        # the targets as ClaudeController writes them
        bears = 'Grizzly Bears 2/2 [theirs] id7'
        rows = [
            (asked('damage', bears), 'How much damage to Grizzly Bears 2/2? 3 left.'),
            (asked('damage', 'Ben'), 'How much damage to Ben? 3 left.'),
            (
                asked('counters', 'Hill Giant 4/4 [theirs,[P1P1]] id1'),
                'How many counters on Hill Giant 4/4? 3 left.',
            ),
            (
                asked('counters', 'Colossal Dreadmaw 8/8 [mine,sick,[P1P1 x 2, STUN]] id2'),
                'How many counters on Colossal Dreadmaw 8/8? 3 left.',
            ),
            (
                asked('prevention', 'Colossal Dreadmaw 6/6 (dmg 1) [theirs,tapped] id3'),
                'How much damage to prevent for Colossal Dreadmaw 6/6, 1 damage? 3 left.',
            ),
            (
                asked('damage', 'Chandra, Torch of Defiance loyalty 4 [theirs,[LOYALTY x 4]] id4'),
                'How much damage to Chandra, Torch of Defiance loyalty 4? 3 left.',
            ),
            (
                asked('amount', 'Goblin Token 1/1 [mine,sick] id9'),
                'How much for Goblin Token 1/1? 3 left.',
            ),
            # a name with parentheses of its own stays whole
            (
                asked('damage', 'B.O.B. (Bevy of Beebles) 1/1 [mine,[P1P1]] id5'),
                'How much damage to B.O.B. (Bevy of Beebles) 1/1? 3 left.',
            ),
        ]
        got = pure(*[('question', v) for v, _ in rows])
        self.assertEqual([q['text'] for q in got], [want for _, want in rows])
        self.played('sharesOfDamage')

    def test_what_forge_pays(self):
        yes = [
            'Sacrifice a creature',
            '{1}{B}, Exile a card from your graveyard',
            '{T}, Tap an untapped creature you control',
            "{W}, Return a Creature.tapped you control to its owner's hand",
            'Reveal a card from your hand',
            'Remove 2 counters from among creatures you control',
            'Sacrifice a creature other than CARDNAME',
        ]
        no = [
            '',
            '{2}{R}',
            '{T}, Sacrifice CARDNAME',
            'Pay 3 life',
            '{1}{B}, Discard a card',
            '{T}',
            '-2',
            'Exile CARDNAME from your graveyard',
            "Return CARDNAME to its owner's hand",
            'Remove 2 LORE counters from CARDNAME',
            'Sacrifice this creature',
        ]
        got = pure(*[('forgePays', cost) for cost in yes + no])
        self.assertEqual(got, [True] * len(yes) + [False] * len(no))
        forge = pure(('FORGE',))[0]
        self.assertEqual(len(forge), 6)
        self.assertEqual(forge[0], 'Which lands and other mana pay, unless you tap them first.')
        self.assertIn('Forge picks', 'Forge picks what pays')

    def test_what_each_pass_skips(self):
        lost = ' Your floating mana is lost.'
        ok = 'Fanatical Firebrand resolves.'
        rows = [
            (True, 'MAIN1', 'pass', 'Goes to combat. You can still play cards in your second main phase.'),
            (True, 'COMBAT_DECLARE_ATTACKERS', 'pass', 'Goes on to blocks.'),
            (True, 'MAIN2', 'pass', 'Ends your turn.'),
            (True, 'UPKEEP', 'pass', 'Goes on to the next step.'),
            (True, 'MAIN1', 'next', 'The same, and you are not asked again in this phase, unless something is on the stack.'),
            (True, 'MAIN2', 'turn', 'Skips everything you could still play this turn. You are still asked about attacking, and about triggers and targets.'),
            (None, 'END_OF_TURN', 'pass', 'Lets this step go. You may be asked again this turn.'),
            (None, 'END_OF_TURN', 'next', 'You can no longer play anything this turn, unless something is on the stack. You are still asked about blocks, triggers and targets.'),
        ]
        calls, want = [], []
        for mine, phase, id, text in rows:
            for pool in ({}, {'R': 1}):
                calls.append(('skips', id, view(yourTurn=mine, phase=phase, pool=pool)))
                want.append(text + (lost if pool else ''))
        stacks = (('Ben', 'ok', ok), ('Ada', 'pass', 'Lets your spell resolve.'))
        for by, id, text in stacks:
            for pool in ({}, {'R': 1}):
                stack = [dict(name='Fanatical Firebrand', by=by), dict(name='Shock', by='Ada')]
                calls.append(('skips', id, view(stack=stack, pool=pool, yourTurn=True)))
                want.append(text)
        self.assertEqual(pure(*calls), want)

    def test_land_question(self):
        land = offer('#0', 'play', 'Mountain')
        calls, want = [], []
        for phase in ('MAIN1', 'COMBAT_DECLARE_ATTACKERS', 'MAIN2'):
            for mine in (True, None):
                for held in (True, False):
                    for id in ('pass', 'next', 'turn', 'ok', '#0'):
                        v = view(choices=[land] if held else [], yourTurn=mine, phase=phase)
                        calls.append(('landLeft', id, v))
                        ends = (
                            id == 'turn'
                            and phase in ('MAIN1', 'MAIN2')
                            or id in ('pass', 'next')
                            and phase == 'MAIN2'
                        )
                        want.append(bool(mine and held and ends))
        # with something on the stack no pass ends the turn
        stack = [dict(name='Shock', by='Ada')]
        calls.append(('landLeft', 'pass', view(choices=[land], yourTurn=True, phase='MAIN2', stack=stack)))
        spell = offer('#0', 'cast', 'Shock')
        calls.append(('landLeft', 'turn', view(choices=[spell], yourTurn=True, phase='MAIN2')))
        self.assertEqual(pure(*calls), want + [False, False])

    def test_pictured(self):
        saved = {k: v for k, v in views().items() if len(v) == 2}
        got = dict(zip(saved, pure(*[('pictured', v[0]) for v in saved.values()])))
        seats, kinds = set(), set()
        for name, (v, referee) in saved.items():
            me = v['you']['name']
            seats.add(me)
            mine = got[name]
            self.assertEqual(mine['players'][0]['name'], me, name)
            self.assertEqual(
                [mine[k] for k in ('turn', 'phase', 'active')],
                [referee[k] for k in ('turn', 'phase', 'active')],
                name,
            )
            self.assertEqual(mine['stack'], referee['stack'], name)
            players = {p['name']: p for p in mine['players']}
            for want in referee['players']:
                have = players[want['name']]
                self.assertEqual((have['life'], have['lib']), (want['life'], want['lib']), name)
                if want['name'] != me:
                    want = dict(want, hand=[dict(i=0, n='')] * len(want['hand']))
                for zone in ('hand', 'gy', 'ex', 'bf'):
                    cards = [{k: x for k, x in c.items() if k != 'h'} for c in have[zone]]
                    self.assertEqual(cards, want[zone], (name, want['name'], zone))
                    kinds.update(k for c in cards for k in c)
        self.assertEqual(seats, {'Ada', 'Ben'})
        self.assertLessEqual({'i', 'n', 'pt', 'l', 't', 's', 'a', 'b', 'c', 'ct'}, kinds)
        # what you see when you point at a card
        bear = dict(id=5, name='Grizzly Bears', creature=True, keywords=['Flying', 'Lifelink'])
        aura = dict(id=6, name='Pacifism', attachedTo=5)
        thief = dict(id=7, name='Thief', creature=True, token=True, damage=1, loyalty=3, planeswalker=True)
        thief['counters'] = dict(LOYALTY=3, P1P1=2)
        v = view(
            turn=4,
            yourTurn=True,
            combat=[dict(attacker=5, attacked=7, blockers=[9]), dict(attacker=7, attacked=-1)],
            you=dict(name='Ada', battlefield=[bear, aura]),
            them=[
                dict(name='Ben', handSize=2, battlefield=[thief, dict(id=9, name='Wall', creature=True)]),
                dict(name='Cy', exile=[dict(faceDown=True)]),
            ],
            said=[dict(kind='log', text='Land: Ada played X'), dict(kind='note', text='n')],
        )
        (three,) = pure(('pictured', v))
        self.assertEqual([p['name'] for p in three['players']], ['Ada', 'Ben', 'Cy'])
        self.assertEqual(three['players'][1]['hand'], [dict(i=0, n='')] * 2)
        self.assertEqual(three['players'][2]['ex'], [dict(i=0, n='')])
        self.assertEqual(three['players'][2]['life'], 0)
        self.assertEqual(three['log'], ['Land: Ada played X'])
        cards = {c['n']: c for p in three['players'] for c in p['bf']}
        self.assertEqual(cards['Grizzly Bears']['h'], 'Flying, Lifelink\nAttacks Thief\nBlocked by Wall\nHas Pacifism')
        self.assertEqual(cards['Pacifism']['h'], 'Attached to Grizzly Bears')
        self.assertEqual(cards['Wall']['h'], 'Blocks Grizzly Bears')
        self.assertEqual((cards['Wall']['b'], cards['Grizzly Bears']['a']), ([5], 'Thief (7)'))
        self.assertEqual(
            {k: cards['Thief'][k] for k in ('k', 'd', 'lo', 'c', 'a')},
            dict(k=1, d=1, lo=3, c='P1P1, P1P1', a='?'),
        )

    def played(self, *names):
        got = played()
        for name in names:
            self.assertEqual(got[name], 'ok', name + ': ' + got[name])

    def test_the_shape_of_a_question(self):
        def asked(cards, title='Which?', kind='card', **more):
            choices = [dict(id='#%d' % i, kind=kind, card=c) for i, c in enumerate(cards)]
            v = view('choose', choices, **more)
            v['question']['title'] = title
            return ['shape', v]

        def cards(n, zone='Library', mine=True):
            return [dict(id=i + 1, name='Opt', zone=zone, mine=mine) for i in range(n)]

        got = pure(
            asked(cards(2), 'Put into GRAVEYARD (rest stays on top)'),
            asked(cards(1), 'Put into BOTTOM (rest stays on top)'),
            asked(cards(1)),
            asked(cards(12)),
            asked(cards(13)),
            asked(cards(3, 'Graveyard')),
            asked(cards(2, 'Hand', False)),
            asked(cards(2, 'Battlefield')),
            asked(cards(2, 'Hand')),
            asked(cards(1) + cards(1, 'Battlefield')),
            asked(cards(2), kind='player'),
            ['shape', view('choose', [dict(id='#0', kind='text', label='Draw a card.')])],
            ['shape', view('choose', [])],
        )
        self.assertEqual(
            got, ['piles', 'piles', 'cards', 'cards', '', 'cards', 'cards', '', '', '', '', '', '']
        )

    def test_what_the_engine_writes_for_an_ability(self):
        # name, what Forge writes on the stack, the printed text, what the page says, its place
        two = 'Draw two cards.'
        cryo = (
            'When this creature enters, draw two cards, then discard two cards.\\n'
            '{3}{U}{U}, Exile this card from your graveyard: Draw two cards.'
        )
        lava = '{R}, {T}, Exile two cards from your graveyard: Grim Lavamancer deals 2 damage to any target.'
        jhoira = (
            "{2}, Exile a nonland card from your hand: Put four time counters on the exiled card. If it doesn't"
            " have suspend, it gains suspend. (At the beginning of your upkeep, remove a time counter from that card.)"
        )
        censor = 'Counter target spell unless its controller pays {1}.\\nCycling {U} ({U}, Discard this card: Draw a card.)'
        unearth = 'Unearth {B} ({B}: Return this card from your graveyard to the battlefield. It gains haste.)'
        boseiju = (
            '{T}: Add {G}.\\nChannel \u2014 {1}{G}, Discard Boseiju, Who Endures: Destroy target artifact, enchantment,'
            ' or nonbasic land an opponent controls.'
        )
        destroys = (
            'Destroy target artifact, enchantment, or nonbasic land an opponent controls.'
            ' May search that player library for a land card, put it onto the battlefield, then shuffle.'
        )
        cases = [
            ('Seasoned Cryomancer', 'Ada draws two cards.', cryo, two, 'gy', 'graveyard'),
            ('Grim Lavamancer', 'Grim Lavamancer deals 2 damage to any target.', lava,
             'Grim Lavamancer deals 2 damage to any target.', 'bf', ''),
            # with a target it says more than the card, and Forge's words are shown
            ('Grim Lavamancer', 'Grim Lavamancer (1) deals 2 damage to Ben.', lava,
             'Grim Lavamancer deals 2 damage to Ben.', 'bf', ''),
            ('Jhoira of the Ghitu', "Put four time counters on the exiled card. If it doesn't have suspend, it gains suspend.",
             jhoira, "Put four time counters on the exiled card. If it doesn't have suspend, it gains suspend.", 'bf', ''),
            ('Censor', 'Ada draws a card.', censor, 'Draw a card.', 'hidden', 'hand'),
            ('Censor', 'Ada draws a card.', censor, 'Draw a card.', 'hand', 'hand'),
            ('Dregscape Zombie', 'Unearth: Return Dregscape Zombie to the battlefield.', unearth,
             'Unearth: Return Dregscape Zombie to the battlefield.', 'gy', 'graveyard'),
            ('Boseiju, Who Endures', destroys, boseiju, destroys, 'hidden', 'hand'),
            ('Censor', 'Ada draws a card.', censor, 'Draw a card.', 'ex', 'exile'),
            # what cannot be told is left out: a card that was in no zone, with a hand as large as before
            ('Censor', 'Ada draws a card.', censor, 'Draw a card.', 'milled', ''),
            ('Censor', 'Ada draws a card.', censor, 'Draw a card.', 'first', ''),
        ]

        def frames(zone, name, d):
            card = dict(i=4, n=name)
            nameless = dict(i=0, n='')
            side = lambda **more: dict(dict(name='Ada', hand=[], gy=[], ex=[], bf=[]), **more)
            before = side(hand=[nameless, nameless])
            if zone in ('bf', 'gy', 'ex', 'hand'):
                before[zone] = before[zone] + [card]
            after = side(hand=[nameless], ex=[card])
            if zone == 'milled':
                after = side(hand=[nameless, nameless], gy=[card])
            stack = [dict(n=name, by='Ada', d=d, kd='ability')]
            log = ['Add To Stack: Ada activated %s' % name]
            if zone in ('hand', 'hidden'):
                log.insert(0, 'Discard: Ada discards %s (4).' % name)
            if zone == 'milled':
                log.insert(0, 'Zone Change: Ada milled %s (4).' % name)
            out = [dict(stack=[], log=[], players=[before]), dict(stack=stack, log=log, players=[after])]
            return out[1:] if zone == 'first' else out, stack[0]

        calls = []
        for name, said, printed, _, zone, _ in cases:
            pictures, entry = frames(zone, name, '%s (4) - %s' % (name, said))
            calls += [['effect', entry, {name: dict(text=printed)}], ['cameFrom', pictures, entry]]
        got = pure(*calls)
        for i, case in enumerate(cases):
            self.assertEqual(got[2 * i : 2 * i + 2], [case[3], case[5]], case[0] + ' ' + case[4])

    def test_the_place_an_ability_was_used_from(self):
        # what the pictures of real games showed: much happens between two of them
        def pictures(name, zones, logs, hand=(2, 2, 2)):
            card = dict(i=4, n=name)
            out = []
            for zone, log, held in zip(zones, logs, hand):
                side = dict(name='Ben', hand=[dict(i=0, n='')] * held, gy=[], ex=[], bf=[])
                if zone:
                    side[zone] = side[zone] + [card]
                out.append(dict(stack=[], log=log, players=[side]))
            entry = dict(n=name, by='Ben', d='%s (4) - x' % name, kd='ability')
            out[-1]['stack'] = [entry]
            return out, entry

        def act(name):
            return 'Add To Stack: Ben activated %s targeting [Rockface Village (48)]' % name

        def gone(name):
            return 'Zone Change: %s (4) was put into Graveyard from Battlefield.' % name

        field, lantern = 'Demolition Field', 'Soul-Guide Lantern'
        jace = 'The Theorist, Jace Beleren'
        played = 'Land: Ben played %s (4)' % field
        cast = ['Add To Stack: Ben cast %s', 'Resolve Stack: %s']
        cases = [
            # played and used between two pictures, and seen in the hand before
            (field, ['hand', 'gy'], [[], [played, gone(field), act(field)]], ''),
            # or in no zone at all, with the hand one smaller
            (field, ['', 'gy'], [[], [played, gone(field), act(field)]], ''),
            # it was in the graveyard a picture before its ability stood on the stack
            (field, ['bf', 'gy', 'gy'], [[], [gone(field)], [act(field)]], ''),
            (field, ['bf', 'gy', 'gy'], [[], [gone(field), act(field)], []], ''),
            (lantern, ['hand', 'gy'], [[], [x % lantern for x in cast] + [act(lantern)]], ''),
            ('Soul-Guide Lantern', ['', 'gy'], [[], [x % lantern for x in cast] + [act(lantern)]], ''),
            (jace, ['hand', 'bf'], [[], [x % jace for x in cast] + [act(jace)]], ''),
            # what is certain: cycled, and used from the graveyard some time after it died
            ('Censor', ['hand', 'gy'], [[], ['Discard: Ben discards Censor (4).', act('Censor')]], 'hand'),
            ('Censor', ['', 'gy'], [[], ['Discard: Ben discards Censor (4).', act('Censor')]], 'hand'),
            # two of one name, sacrificed and used between the same two pictures
            (field, ['bf', 'gy', 'gy'], [[], [gone(field)], [act(field), 'Zone Change: %s (5) was put into Graveyard from Battlefield.' % field, act(field)]], ''),
            # it was in the graveyard, and was cast from there before it was used
            (lantern, ['gy', 'bf'], [[], [x % lantern for x in cast] + [act(lantern)]], ''),
            (lantern, ['gy', 'bf'], [[], [act(lantern)]], ''),
            ('Seasoned Cryomancer', ['bf', 'gy', 'ex'], [[], [gone('Seasoned Cryomancer'), 'Turn: Turn 4 (Ada)'], [act('Seasoned Cryomancer')]], 'graveyard'),
        ]
        calls = [['cameFrom', *pictures(name, zones, logs, (2, 1, 1))] for name, zones, logs, _ in cases]
        self.assertEqual(pure(*calls), [case[3] for case in cases])

    def test_forge_names_the_player_where_the_card_says_you(self):
        entry = dict(n='Food Token', by='Ben', kd='ability', d='Food Token (9) - Ben gains 3 life.')
        cards = {'Food Token': dict(text='{2}, {T}, Sacrifice this token: You gain 3 life.')}
        self.assertEqual(pure(['effect', entry, cards])[0], 'Ben gains 3 life.')

    def test_a_choice_is_told_where_its_card_came(self):
        # the first picture with the name is one of the next turn
        needle = dict(i=8, n='Pithing Needle', cn='Opt')

        def frame(log, bf=()):
            side = lambda name, cards: dict(name=name, hand=[], gy=[], ex=[], bf=list(cards))
            players = [side('Ada', []), side('Ben', bf)]
            return dict(log=log, nlog=0, stack=[], players=players, turn=1, active='Ben')

        cast = 'Add To Stack: Ben cast Pithing Needle'
        turn = 'Turn: Turn 2 (Ada)'
        frames = [
            frame(['Turn: Turn 1 (Ben)']),
            frame([cast]),
            frame([turn, 'Land: Ada played Island'], [needle]),
        ]
        named = 'Ben named Opt for Pithing Needle.'
        got = pure(['actions', frames, [], {}, 2])[0]
        self.assertEqual(
            [[a['active'], a['text']] for a in got],
            [['Ben', 'Ben cast Pithing Needle'], ['Ben', named], ['Ada', 'Ada played Island']],
        )
        said = [dict(kind='log', text=x) for x in (cast, turn, 'Land: Ada played Island')]
        card = dict(id=8, name='Pithing Needle', zone='Battlefield', mine=False)
        after = view('priority', said=said, turn=2)
        after['them'] = dict(after['them'], battlefield=[dict(card, chosenName='Opt')])
        before = view('priority', turn=1)
        lines, line = pure(
            ['since', after, [], before], ['goldLine', before, after, None, [], {}]
        )
        self.assertEqual(lines[:3], ['Ben cast Pithing Needle', named, turn])
        self.assertEqual(lines.count(named), 1)
        gold = pure(['goldLine', before, after, None, lines, {}])[0]
        self.assertEqual(gold.count(named), 1, gold)
        # also where it was named in a whole turn of Ben's between two of yours
        whole = [turn, 'Ada played Island', 'Turn: Turn 3 (Ben)', 'Ben cast Pithing Needle', named]
        after['turn'] = 4
        before['turn'] = 2
        whole.append('Turn: Turn 4 (Ada)')
        gold = pure(['goldLine', before, after, None, whole, {}])[0]
        self.assertEqual(gold.count(named), 1, gold)

    def test_whose_line_a_choice_follows(self):
        def frame(log, bf=()):
            side = lambda name, cards: dict(name=name, hand=[], gy=[], ex=[], bf=list(cards))
            return dict(log=log, nlog=0, stack=[], players=[side('Ada', []), side('Ben', bf)], turn=1, active='Ben')

        def heart(i, **more):
            return dict(i=i, n='Coldsteel Heart', cc='U', **more)

        cast = 'Add To Stack: Ben cast Coldsteel Heart'
        steps = 'Add To Stack: Ben cast Three Steps Ahead'
        chose = 'Ben chose blue for Coldsteel Heart.'

        def told(frames):
            turn = 1
            for f in frames:
                for line in f['log']:
                    if line.startswith('Turn: '):
                        turn = int(line.split()[2])
                f['turn'] = turn
            return [[a['turn'], a['text']] for a in pure(['actions', frames, [], {}, len(frames) - 1])[0]]

        first = [frame(['Turn: Turn 1 (Ben)']), frame([cast], [heart(8)])]
        turn = frame(['Turn: Turn 2 (Ada)'], [heart(8)])
        third = frame(['Turn: Turn 3 (Ben)', steps], [heart(8)])
        start = [[1, 'Ben cast Coldsteel Heart'], [1, chose], [3, 'Ben cast Three Steps Ahead']]
        # a token copy, a second card of the name, and one that is put there without being cast
        copy = first + [turn, third, frame([], [heart(8), heart(9, k=1)])]
        self.assertEqual(told(copy), start + [[3, chose]])
        second = first + [turn, third, frame([cast], [heart(8), heart(9)])]
        self.assertEqual(told(second), start + [[3, 'Ben cast Coldsteel Heart'], [3, chose]])
        back = first + [turn, third, frame([], [heart(8), heart(9)])]
        self.assertEqual(told(back), start + [[3, chose]])
        # the turn ends in the picture that has the copy
        late = first + [turn, third, frame([], [heart(8)])]
        late[-1]['stack'] = [dict(n='Three Steps Ahead', by='Ben', d='x')]
        late += [frame(['Turn: Turn 4 (Ada)', 'Land: Ada played Island'], [heart(8), heart(9, k=1)])]
        self.assertEqual(told(late)[-2:], [[3, chose], [4, 'Ada played Island']])
        # cast, copied and the turn over, all between two pictures
        fast = first + [turn, frame([], [heart(8)])]
        fast += [frame(['Turn: Turn 3 (Ben)', steps, 'Turn: Turn 4 (Ada)'], [heart(8), heart(9, k=1)])]
        self.assertEqual(told(fast)[-2:], [[3, 'Ben cast Three Steps Ahead'], [3, chose]])
        # it leaves and comes back, and gets another name: the new one stands where it came back
        needle = lambda name: dict(i=8, n='Pithing Needle', cn=name)
        again = [
            frame(['Turn: Turn 1 (Ben)']),
            frame(['Add To Stack: Ben cast Pithing Needle'], [needle('Opt')]),
            frame(['Turn: Turn 2 (Ada)']),
            frame(['Turn: Turn 3 (Ben)', 'Land: Ben played Island'], [needle('Shock')]),
        ]
        self.assertEqual(told(again)[-2:], [[3, 'Ben played Island'], [3, 'Ben named Shock for Pithing Needle.']])
        # the card's own line, and not the end: it left, and counts anew
        anew = again[:3] + [frame(['Turn: Turn 3 (Ben)', 'Add To Stack: Ben cast Pithing Needle', 'Land: Ben played Island'], [needle('Shock')])]
        anew[2] = frame(['Turn: Turn 2 (Ada)'])
        self.assertEqual(
            told(anew)[-3:],
            [[3, 'Ben cast Pithing Needle'], [3, 'Ben named Shock for Pithing Needle.'], [3, 'Ben played Island']],
        )
        # it lay there for turns and was not used: a trigger asks, and the choice is of now
        late = [
            frame(['Turn: Turn 1 (Ben)']),
            frame(['Add To Stack: Ben cast Garth One-Eye'], [dict(i=5, n='Garth One-Eye')]),
            frame(['Turn: Turn 2 (Ada)'], [dict(i=5, n='Garth One-Eye')]),
            frame(['Turn: Turn 3 (Ben)'], [dict(i=5, n='Garth One-Eye', cn='Opt')]),
        ]
        self.assertEqual(told(late)[-1], [3, 'Ben named Opt for Garth One-Eye.'])
        # a card that chooses by an ability, turns after it came: Garth One-Eye
        garth = lambda **more: dict(i=5, n='Garth One-Eye', **more)
        used = [
            frame(['Turn: Turn 1 (Ben)']),
            frame(['Add To Stack: Ben cast Garth One-Eye'], [garth()]),
            frame(['Turn: Turn 2 (Ada)'], [garth()]),
            frame(['Turn: Turn 3 (Ben)', 'Add To Stack: Ben activated Garth One-Eye'], [garth()]),
            frame([], [garth(cn='Regrowth')]),
        ]
        named = 'Ben named Regrowth for Garth One-Eye.'
        self.assertEqual(told(used)[-1], [3, named])
        # and one that is used in the turn in which it came
        soon = [used[0], used[1], frame(['Add To Stack: Ben activated Garth One-Eye'], [garth()]), used[4]]
        self.assertEqual(told(soon)[-1], [1, named])
        self.assertEqual(len(told(soon)), 3)
        self.assertEqual(told(soon)[1][1], 'Ben used Garth One-Eye')

    def test_a_choice_made_before_your_next_question_stands_in_its_turn(self):
        # the views of two real games: a spell and a trigger of Ben's on the stack at your last answer
        heart = dict(id=14, name='Coldsteel Heart', zone='Battlefield', mine=False)
        hamlet = dict(id=14, name='Petrified Hamlet', zone='Battlefield', mine=False, land=True)
        cases = [
            (heart, [], 'spell', 'Land: Ben played Wastes (2)', dict(chosenColors='W'), 'Ben chose white for Coldsteel Heart.'),
            (hamlet, [hamlet], 'trigger', 'Land: Ben played Petrified Hamlet (14)', dict(chosenName='Stifle'), 'Ben named Stifle for Petrified Hamlet.'),
        ]
        turn = 'Turn: Turn 5 (Ada)'
        for card, there, kind, log, chosen, line in cases:
            before = view('priority', turn=4, said=[dict(kind='log', text=log)])
            before['them'] = dict(before['them'], battlefield=list(there))
            before['stack'] = [dict(card=14, name=card['name'], by='Ben', text=card['name'], kind=kind)]
            after = view('priority', turn=5, yourTurn=True, said=[dict(kind='log', text=turn)])
            after['them'] = dict(after['them'], battlefield=[dict(card, **chosen)])
            self.assertEqual(pure(['since', after, [], before])[0], [line, turn], card['name'])
        # a card that lay there, and had nothing on the stack, chooses now
        before['stack'] = [dict(card=3, name='Opt', by='Ben', text='x')]
        self.assertEqual(pure(['since', after, [], before])[0], [turn, line])
        # a token with the spell on the stack, where you have cast something since
        said = [dict(kind='log', text=x) for x in (turn, 'Add To Stack: Ada cast Opt')]
        before = view('priority', turn=4)
        before['stack'] = [dict(card=3, name='Three Steps Ahead', by='Ben', text='x')]
        after = view('priority', turn=5, said=said)
        after['them'] = dict(after['them'], battlefield=[dict(heart, id=9, token=True, chosenColors='W')])
        got = pure(['since', after, [], before])[0]
        self.assertEqual(got, ['Ben chose white for Coldsteel Heart.', turn, 'Ada cast Opt'])

    def test_since_your_last_action_has_a_copy_in_its_turn(self):
        heart = dict(id=8, name='Coldsteel Heart', zone='Battlefield', mine=False, chosenColors='U')
        copy = dict(heart, id=9, token=True)
        said = [dict(kind='log', text=x) for x in ('Add To Stack: Ben cast Three Steps Ahead', 'Turn: Turn 2 (Ada)', 'Land: Ada played Island')]

        def side(turn, cards, stack=(), **more):
            v = view('priority', turn=turn, **more)
            v['them'] = dict(v['them'], battlefield=list(cards))
            v['stack'] = list(stack)
            return v

        chose = 'Ben chose blue for Coldsteel Heart.'
        after = side(2, [heart, copy], said=said)
        spell = dict(card=3, name='Three Steps Ahead', by='Ben', text='x')
        lines = pure(['since', after, [], side(1, [heart], [spell])])[0]
        self.assertEqual(lines[-3:], [chose, 'Turn: Turn 2 (Ada)', 'Ada played Island'])

    def test_forges_notes_are_left_out(self):
        entry = dict(n='Howling Mine', by='Ada', kd='trigger')
        entry['d'] = "At the beginning of each player's draw step, that player draws. [Phase: Ada]"
        scried = dict(entry, d='Draw a card. [Card: Opt, Activator: Ben, SpellAbility: Scry 1. Draw a card.]')
        self.assertEqual(
            pure(['does', entry], ['does', scried]),
            ["At the beginning of each player's draw step, that player draws.", 'Draw a card.'],
        )
        stun = 'Put a stun counter on each of them.'
        coin = 'You flips a coin.'
        notes = [
            stun + ' ([Notion Rain, Grim Lavamancer]) (Targeting: [[Grim Lavamancer, Diamond Knight]])',
            stun + ' ([Opt, Island]) (Targeting: [[]])',
            coin + ' Targeting: [Amulet of Quoz (1016), ].',
            stun + ' (Targeting: [[Ada]]) [Number Attackers: [Hired Claw (75)]]',
        ]
        got = pure(*[['does', dict(entry, d=text)] for text in notes])
        self.assertEqual(got, [stun, stun, coin, stun])
        # brackets of a card's own text stay
        own = '[+1]: Draw a card. Canopy Dragon loses [Trample] until end of turn.'
        self.assertEqual(pure(['does', dict(entry, d=own)])[0], own)

    def test_a_label_has_one_dot(self):
        self.played('oneDot')

    def test_large_cards_to_choose(self):
        self.played('largeCards')

    def test_two_piles(self):
        self.played('twoPiles')

    def test_drag_between_piles(self):
        self.played('dragBetweenPiles')
        # a finger scrolls the page by the same movement, and it must stay able to
        self.assertNotIn('touch-action', rule('.pile2 .big'))

    def test_pick_up_and_put_down(self):
        self.played('pickUpAndPutDown')

    def test_the_empty_place(self):
        self.played('theEmptyPlace')

    def test_piles_with_the_keyboard(self):
        self.played('pilesWithTheKeyboard')

    def test_order_of_the_piles(self):
        self.played('orderOfThePiles')
        # a strip of at least 24 px for Earlier and Later, and 40 on a phone
        self.assertIn('height:32px', rule('.ordered .ends'))
        self.assertIn('@media(max-width:899px){#ch.large .num{height:40px;line-height:40px}#ch.large .ordered .counts .cf{height:128px}.ordered .ends{height:40px}}', HTML)

    def test_a_drag_that_is_cut_off(self):
        self.played('aDragThatIsCutOff')

    def test_modes_on_the_stack(self):
        self.played('modesOnTheStack')

    def test_a_hand_of_backs(self):
        self.played('handOfBacks')

    def test_a_chosen_name_on_the_card(self):
        self.played('chosenOnCards')
        # a tapped tile says the choice without the words before it, and a tapped card with them
        self.assertIn('display:none', rule('.ld.t .named>i'))
        self.assertIn('display:inline', rule('.field:not(.small,.tiles) .ld.p.t .named>i'))
        self.assertNotRegex(HTML, r'(?<![.\w])\.ld \.named>i\{display:none')

    def test_an_ability_is_no_spell(self):
        self.played('noSpell')
        # the button that uses it says the same, with the cost below
        cost = '{3}{U}{U}, Exile Seasoned Cryomancer from your graveyard'
        used = dict(
            offer('#0', 'activate', 'Seasoned Cryomancer', 'Graveyard'),
            cost=cost,
            text=cost + ': Draw two cards.',
        )
        entry = dict(card=7, name='Seasoned Cryomancer', by='Ben', kind='ability', text='x')
        entry['text'] = 'Seasoned Cryomancer (7) - Ben draws two cards.'
        printed = '{3}{U}{U}, Exile this card from your graveyard: Draw two cards.'
        log = dict(kind='log', text='Add To Stack: Ben activated Seasoned Cryomancer')
        got = pure(
            ['choices', view('priority', [used])],
            ['since', view('priority', stack=[entry], said=[log], cards={entry['name']: {'text': printed}})],
        )
        self.assertEqual(
            got[0][0]['text'], 'Use Seasoned Cryomancer from your graveyard: Draw two cards.'
        )
        self.assertEqual(got[0][0]['hint'], cost)
        cycling = 'Cycling {U} ({U}, Discard this card: Draw a card.)'
        cycled = dict(offer('#0', 'activate', 'Censor', 'Hand'), cost='x', text=cycling)
        button = pure(['choices', view('priority', [cycled])])[0][0]
        self.assertEqual(
            [button['text'], button['hint']],
            ['Use Censor from your hand: Draw a card.', '{U}, Discard this card'],
        )
        self.assertEqual(got[1], ['Ben used Seasoned Cryomancer: Draw two cards.'])

    def test_names_the_opponent_has_shown(self):
        self.played('namesShown')
        # the page's own reading of it, with the opponent's hand in the data
        face = dict(name='Sacred Foundry', faceDown=True)
        zones = ('battlefield', 'graveyard', 'exile', 'command')
        them = {z: [face, dict(name=f'View {z}')] for z in zones}
        them.update(name='Ben', hand=[dict(name='Island')])
        token = dict(i=2, n='Shark', k=1)
        side = dict(hand=[dict(i=3, n='Island')], gy=[], ex=[dict(i=0, n='')], cz=[], bf=[token])
        ben = dict(side, name='Ben', bf=[token, dict(i=6, n='Picture bf')])
        ben.update(gy=[dict(i=4, n='Fire // Ice')], ex=[dict(i=7, n='Picture ex')])
        ben.update(cz=[dict(i=8, n='Picture cz')])
        ada = dict(side, name='Ada', bf=[dict(i=5, n='Forest')])
        frames = [dict(players=[ada, ben], stack=[dict(n='Opt', by='Ben'), dict(n='Duress', by='Ada')])]
        revealed = [dict(zone='Hand', cards=['Steam Vents'])]
        said = [dict(kind='revealed', cards=[dict(name='Swamp')])]
        stack = [dict(name='View spell', by='Ben'), dict(name='Own spell', by='Ada')]
        asked = view('name', them=them, said=said, stack=stack)
        got = pure(('shownByThem', frames, asked, revealed, 'Ada'))[0]
        want = ['Fire', 'Ice', 'Opt', 'Steam Vents', 'Swamp', 'View spell']
        want += ['Picture bf', 'Picture ex', 'Picture cz'] + [f'View {z}' for z in zones]
        self.assertEqual(got, sorted(want))

    def test_pick_a_card_name(self):
        self.played('pickACardName')

    def test_a_text_that_is_no_name(self):
        self.played('noName')

    def test_a_box_without_names(self):
        self.played('boxWithoutNames')

    def test_names_are_text(self):
        self.played('namesAsText')

    def test_pick_a_described_card(self):
        self.played('pickADescribedCard')

    def test_a_double_click_picks_one_name(self):
        self.played('doubleClick')

    def test_a_slow_answer_is_waited_for(self):
        self.played('silence')

    def test_extra_costs(self):
        self.played('extraCosts')

    def test_paying_a_cost(self):
        self.played('payingACost')
        card = dict(id=1, name='Hill Giant', zone='Graveyard', mine=True)
        asked = view('choose', [dict(id='#0', kind='card', label='x', text='4', card=card)])
        asked['question'].update(title='COST for Deadly Cover-Up: collect evidence 6', total=6)
        # too little cannot be sent
        self.assertEqual(pure(['reply', asked, ['#0']]), [''])

    def test_a_cost_that_cannot_be_paid(self):
        self.played('costNotPayable')

    def test_what_was_countered(self):
        self.played('whatWasCountered')

    def test_paying_for_ward(self):
        self.played('payingForWard')

    def test_which_modes_were_chosen(self):
        self.played('whichModes')

    def test_a_new_game_starts_with_me(self):
        self.played('startsWithMe')

    def test_whose_cards_and_how_many(self):
        def asked(title, *mine, zone=None):
            zone = zone or ('Hand' if 'hand' in title else 'Graveyard')
            cards = [
                dict(
                    id='#%d' % i,
                    kind='card',
                    label='x',
                    card=dict(id=i + 1, name='N', mine=m, zone=zone),
                )
                for i, m in enumerate(mine)
            ]
            v = view('choose', cards, you=dict(name='Ada'), them=dict(name='Ben'))
            v['question']['title'] = title
            return ['question', v]

        titles = [
            ('Select a card from your graveyard', False),
            ('Choose a card from their hand', False, False),
            ('Select a card from your graveyard', True),
            ('Select a card from your graveyard', True, False),
        ]
        self.assertEqual(
            [q['text'] for q in pure(*[asked(*t) for t in titles])],
            [
                "Select a card from Ben's graveyard",
                "Choose a card from Ben's hand",
                'Select a card from your graveyard',
                'Select a card from your graveyard',
            ],
        )

        # a card's own text, asked about creatures of the other player: it is not about their cards
        for text in (
            'Fire Prophecy deals 3 damage to target creature. You may put a card from your hand '
            'on the bottom of your library.',
            'Heated Argument deals 6 damage to target creature. You may exile a card from your '
            'graveyard.',
            'Exile this card from your graveyard: Put two +1/+1 counters on target creature.',
        ):
            title = 'TARGET for Card: ' + text
            got = pure(asked(title, False, False, zone='Battlefield'))[0]['text']
            self.assertNotIn("Ben's", got)

        def board(*names):
            bf = [dict(id=i, name=n) for i, n in enumerate(names)]
            return dict(you=dict(name='Ada', battlefield=bf), them=dict(name='Ben'))

        gone = ['Zone Change: %s (%d) was put into Graveyard from Battlefield.']
        for name in ('Grizzly Bears', 'Soldier Token'):
            after = board()
            after['said'] = [dict(kind='log', text=gone[0] % (name, i)) for i in range(2)]
            self.assertEqual(
                pure(['losses', board(name, name), after]), [['You lost %s (2).' % name]]
            )

    def test_a_countered_ability_stands_after_what_countered_it(self):
        news = [dict(n='Sedgemoor Witch', by='Ben', ability=True)]
        attack = 'Combat: Ben assigned Sedgemoor Witch (164) to attack Ada.'
        for resolved in (
            "Resolve Stack: Disallow (5) - Counter Sedgemoor Witch (164)'s ability.",
            'Resolve Stack: Ward\u2014Pay 3 life. (Whenever this permanent becomes the target of a '
            'spell or ability an opponent controls, counter it unless that player pays 3 life.)',
            # what Table.seen gives in place of both while a person plays
            # (TableTest.aCounteredAbilityIsPlacedByAFixedText)
            'Resolve Stack: An ability is countered.',
        ):
            log = ['Add To Stack: Ada cast Disallow targeting [Bear (3)]', resolved, attack]
            told = [a['text'] for a in pure(['actions', [frame(0, log, countered=news)], [], {}, 0])[0]]
            at = told.index("Ben's ability of Sedgemoor Witch was countered.")
            self.assertTrue(told[at - 1].startswith('Ada cast Disallow'), told)
            self.assertTrue(told[at + 1].startswith('Ben attacked'), told)
        # a counter on a permanent is not a counter of anything
        log = ['Resolve Stack: Put a +1/+1 counter on it.', attack]
        told = pure(['actions', [frame(0, log, countered=news)], [], {}, 0])[0]
        self.assertEqual(told[-1]['text'], "Ben's ability of Sedgemoor Witch was countered.")

    def test_a_target_of_many_lines_keeps_its_cast(self):
        # Forge ends the lines of a card's text with both signs
        entry = (
            'Add To Stack: Ada cast Counterspell targeting [Choose one \u2014\r\n'
            '\u2022 Exile all cards.\r\n\r\n Jund Charm deals 2 damage to each creature.]'
        )
        v = view(turn=1, you=dict(name='Ada', battlefield=[]), them=dict(name='Ben', battlefield=[]))
        v['said'] = [dict(kind='log', text=entry), dict(kind='countered', text='Ben Jund Charm')]
        told = pure(['since', v])[0]
        self.assertEqual(
            told, ['Ada cast Counterspell -> a spell', "Ben's Jund Charm was countered."]
        )

    def test_whose_graveyard(self):
        def asked(what, *mine):
            zone = next((z for z in ('hand', 'library') if 'your ' + z in what), 'graveyard')
            cards = [
                dict(
                    id='#%d' % i,
                    kind='card',
                    label='x',
                    card=dict(id=i + 1, name='N', mine=m, zone=zone.title()),
                )
                for i, m in enumerate(mine)
            ]
            v = view('choose', cards, you=dict(name='Ada'), them=dict(name='Ben'))
            v['question']['title'] = 'COST for Soul Trap: ' + what
            return ['question', v]

        got = pure(
            asked('exile 1 card from your graveyard', False),
            asked('exile 2 cards from a graveyard', False, False),
            asked('exile 1 card from your graveyard', True),
            asked('exile 2 cards from a graveyard', True, False),
            asked('exile 1 card from your hand', False),
            asked('put 1 card from your library into your library', False),
        )
        # a face-down card has no name
        nameless = asked('sacrifice 1 creature')
        nameless[1]['question']['title'] = 'COST for : sacrifice 1 creature'
        self.assertEqual(
            pure(nameless)[0]['text'], 'Sacrifice a creature for a face-down card.'
        )
        self.assertEqual(
            [q['text'] for q in got],
            [
                "Exile a card from Ben's graveyard for Soul Trap.",
                "Exile 2 cards from Ben's graveyard for Soul Trap.",
                'Exile a card from your graveyard for Soul Trap.',
                'Exile 2 cards from a graveyard for Soul Trap.',
                "Exile a card from Ben's hand for Soul Trap.",
                "Put a card from Ben's library into your library for Soul Trap.",
            ],
        )

    def test_the_first_trigger_picked_happens_first(self):
        self.played('firstTrigger', 'coachTrigger')
        three = view('order', [offer('#%d' % i, 'trigger') for i in range(3)])
        three['question'].update(min=3, max=3)
        self.assertEqual(pure(['reply', three, ['#0', '#1', '#2']]), ['#2;#1;#0'])

    def test_keep_and_mulligan(self):
        self.played('keepMulligan')

    def test_what_you_wait_for(self):
        self.played('waitsFor', 'waitsNext')
        # read out once: 'Waiting for' is a status, the second sentence is not
        self.assertIn('<p id="q" role="status"></p><p id="waits"></p>', HTML)

    def test_waiting_tells_nothing_hidden(self):
        self.played('waitsHidden')

    def test_read_the_cards(self):
        self.played('readCards')

    def test_lands_stand_at_the_left(self):
        self.played('landsLeft')
        hand = [dict(i=i, n=n) for i, n in enumerate(['Shock', 'Pit', 'Mountain', '', 'Ox'])]
        cards = {'Mountain': dict(type='Basic Land'), 'Pit': dict(type='Sorcery // Land'), 'Ox': dict(type='Land Creature')}
        self.assertEqual([c['i'] for c in pure(['sorted', hand, cards])[0]], [2, 4, 0, 1, 3])

    def test_the_end_of_a_game(self):
        self.played('theEnd')

    def test_the_last_blow(self):
        self.played('lastBlow')

    def test_other_ends(self):
        self.played('otherEnds')

    def test_the_card_you_just_drew(self):
        self.played('newCards')
        before, after = [dict(i=1), dict(i=2)], [dict(i=2), dict(i=3), dict(i=1), dict(i=0)]
        self.assertEqual(pure(['drawn', before, after], ['drawn', None, after]), [[3], []])
        # a hand that was hidden and is shown now, as when a game is over, tells of no new card
        self.assertEqual(pure(['drawn', [dict(i=0), dict(i=0)], after]), [[]])
        tag = rule('.c>.fresh')
        self.assertIn('position:absolute', tag)
        self.assertNotIn('--gold', tag)

    def test_a_hidden_hand_says_nothing(self):
        self.played('hiddenSays')

    def test_whose_turn_it_is(self):
        self.played('turnText')
        self.assertIn('<div id="whoseturn" aria-hidden="true"></div>', HTML)
        self.assertIn('pointer-events:none', rule('#whoseturn'))

    def test_only_an_unusual_cost(self):
        self.played('onlyUnusualCost')

    def test_how_to_pay(self):
        self.played('howToPay')

    def test_tap_lands_on_the_board(self):
        self.played('tapOnBoard')

    def test_what_still_needs_a_button(self):
        def of(kind, offered, **more):
            v = view(kind, [offered], **more)
            return ('needsButton', dict(id=offered['id'], ids=[offered['id']], kind=offered['kind']), v)

        def card(zone, on='', kind='card', **more):
            here = {on: [dict(id=1)]} if on else {}
            you = dict(name='Ada', **(here if on != 'hand' else {}))
            return of('choose', offer('#0', kind, 'Ox', zone=zone, **more), you=you, hand=here.get('hand', []))

        rows = [
            (card('Hand', 'hand', 'play'), False),
            (card('Hand', 'hand', 'cast'), False),
            (card('Graveyard', 'graveyard', 'cast'), False),
            (card('Exile', 'exile', 'cast'), False),
            (card('Command', 'command', 'cast'), False),
            (card('Battlefield', 'battlefield', 'activate'), False),
            (card('Battlefield', 'battlefield', 'attack'), False),
            (card('Hand', 'hand'), False),
            # a library, their hand, and a card that the view does not have
            (card('Library'), True),
            (card('Hand'), True),
            (card('Battlefield'), True),
            (card('Stack'), True),
            # a tap, and an order, also of cards that are there
            (card('Battlefield', 'battlefield', 'tap'), True),
            (of('order', offer('#0', 'trigger', 'Ox', zone='Battlefield'), you=dict(name='Ada', battlefield=[dict(id=1)])), True),
            (of('order', offer('#0', 'card', 'Ox', zone='Battlefield'), you=dict(name='Ada', battlefield=[dict(id=1)])), True),
            (of('name', offer('#0', 'card', 'Ox', zone='Battlefield'), you=dict(name='Ada', battlefield=[dict(id=1)])), True),
            (of('choose', dict(id='#0', kind='player', label='Ben')), False),
            (of('choose', dict(id='#0', kind='player', label='Cy')), True),
            (of('choose', dict(id='#0', kind='text', label='yes')), True),
            (of('priority', dict(id='pass', kind='pass', label='pass')), True),
            (of('choose', offer('#0', 'card', zone='Stack'), stack=[dict(card=1)]), False),
            # an attacker that is not on the page
            (of('block', offer('#0', 'block', zone='Battlefield', other=9), you=dict(name='Ada', battlefield=[dict(id=1)])), True),
            (
                of(
                    'block',
                    offer('#0', 'block', zone='Battlefield', other=9),
                    you=dict(name='Ada', battlefield=[dict(id=1)]),
                    them=dict(name='Ben', battlefield=[dict(id=9)]),
                ),
                False,
            ),
        ]
        self.assertEqual(pure(*[call for call, _ in rows]), [want for _, want in rows])
        # an entry of several that read the same has a button if one of its cards is not there
        v = view('choose', [offer('#0', 'card'), offer('#1', 'card')], hand=[dict(id=1)])
        self.assertEqual(pure(('needsButton', dict(ids=['#0', '#1']), v)), [True])

    def test_every_choice_can_still_be_answered(self):
        self.assertEqual(played('everyChoice'), {'everyChoice': 'ok'})

    def test_a_phase_is_an_answer(self):
        def asked(phase, mine=True, kind='priority', ids=('pass', 'next', 'turn'), **more):
            v = view(kind, [dict(id=i, kind=i, label=i) for i in ids], phase=phase, yourTurn=mine, **more)
            return ('phaseMoves', v)

        attack = view('attack', [offer('#0', 'attack', 'Ox', zone='Battlefield')])
        attack['question']['min'] = 0
        forced = view('attack', [offer('#0', 'attack', 'Ox', zone='Battlefield')])
        got = pure(
            asked('MAIN1'),
            ('phaseMoves', attack),
            asked('MAIN2'),
            asked('MAIN1', stack=[dict(name='Shock', by='Ada')]),
            asked('MAIN1', mine=None),
            asked('MAIN2', mine=None),
            asked('UPKEEP'),
            asked('COMBAT_DECLARE_ATTACKERS'),
            asked('END_OF_TURN'),
            asked('MAIN1', kind='choose'),
            asked('MAIN1', ids=('ok',)),
            ('phaseMoves', forced),
            ('phaseMoves', view('block', [offer('#0', 'block', 'Ox')])),
            ('phaseMoves', dict(view(), error='x')),
        )
        main1, fight, main2, *rest = got
        self.assertEqual({k: v['id'] for k, v in main1.items()}, {'Attack': 'pass', 'End': 'turn'})
        self.assertEqual(main1['Attack']['hint'], 'Pass. Goes to combat. You can still play cards in your second main phase.')
        self.assertTrue(main1['End']['hint'].startswith('End turn. Skips everything'))
        self.assertEqual(fight, {'Main 2': {'id': 'none', 'hint': 'No attack'}})
        self.assertEqual(main2, {'End': {'id': 'pass', 'hint': 'Pass. Ends your turn.'}})
        self.assertEqual(rest, [{}] * len(rest))

    def test_a_click_on_a_phase(self):
        self.played('phaseClicks')
        self.assertIn('var(--gold)', rule('#phases button.go'))
        self.assertIn('visibility:visible', rule('#phases button.go span'))

    def test_the_strip_is_in_the_middle(self):
        self.played('strip')
        for name, row in (('#foes', 1), ('#phases', 2), ('.me', 4)):
            self.assertRegex(HTML, r'(?m)(?:^|\})%s\{grid-row:%d\}' % (re.escape(name), row))
        self.assertIn('#mid,#ask{grid-row:3}', HTML)
        # one height for every question, and nothing of the seat below your half but the bar for replays
        self.assertRegex(rule('#ask'), r'(^|;)height:\d+px')
        main = re.search(r'(?s)<main id="table">(.*?)</main>', HTML)[1]
        self.assertIn('<section id="ask"', main)
        self.assertRegex(HTML, r'</main>\s*<aside>')
        self.assertRegex(HTML, r'(?s)</aside>\s*<footer>')

    def test_a_long_list_opens_over_the_board(self):
        self.played('longList')
        over = next(body for head, body in re.findall(r'([^{}]+)\{([^{}]*)\}', HTML) if '#ch.win' in [h.strip() for h in head.split(',')])
        self.assertIn('position:absolute', over)
        self.assertIn('bottom:100%', over)
        self.assertIn('overflow:auto', over)

    def test_the_strip_says_what_the_panel_said(self):
        self.played('stripSays')
        self.assertIn('position:absolute', rule('#since ul'))
        for part in ('white-space:nowrap', 'text-overflow:ellipsis'):
            self.assertIn(part, rule('#said'))
        # its own line, over the whole width. tests/test_layout.py measures it in a browser
        self.assertIn('flex:0 0 100%', rule('#msg'))

    def test_clicks(self):
        saved = views()
        got = dict(zip(saved, pure(*[('clicks', v[0]) for v in saved.values()])))
        for name, cards in got.items():
            offered = saved[name][0]['question'].get('choices', [])
            want = {}
            for c in offered:
                if 'card' in c and c['kind'] != 'tap':
                    want.setdefault(str(c['card']['id']), []).append(c['id'])
            self.assertEqual({k: v['ids'] for k, v in cards.items()}, want, name)
            kind = saved[name][0]['question']['kind']
            for c in offered:
                if 'card' not in c or c['kind'] == 'tap':
                    continue
                entry = cards[str(c['card']['id'])]
                self.assertEqual(sorted(entry), ['ids', 'list'])
                several = len(entry['ids']) > 1
                if kind == 'priority':
                    # a cast that has only an unusual cost opens its list too (spec 087)
                    open_ = c['card']['zone'] != 'Hand' or several or bool(c.get('text'))
                else:
                    open_ = kind == 'attack' and several
                self.assertEqual(entry['list'], open_, (name, c['card']['name']))
        every = lambda name: sorted(x['list'] for x in got[name].values())
        self.assertEqual(every('words'), [False, False, False, False, True])
        for name in ('sacrifice', 'loyalty', 'flashback'):
            self.assertEqual(every(name), [True], name)
        for name in ('targets', 'attack', 'block', 'needs', 'order', 'discard', 'tohand'):
            self.assertTrue(got[name] and not any(every(name)), name)
        self.assertEqual(every('walker'), [True, True])
        for name in ('target', 'name', 'type', 'keep', 'chosen', 'counter'):
            self.assertEqual(got[name], {}, name)
        exile = view(choices=[offer('#0', 'cast', 'Shock', zone='Exile')])
        hidden = dict(view(choices=[offer('#0', 'play')]), error='x')
        self.assertEqual(
            pure(('clicks', exile), ('clicks', hidden)), [{'1': {'ids': ['#0'], 'list': True}}, {}]
        )
        self.played('clickHand', 'clickBattlefield', 'clickLands', 'clickGraveyard', 'clickPlayers')
        self.played('clickTargets', 'clickAttack', 'clickBlock', 'clickOrder', 'oneBlock', 'oneAttacker', 'twoTriggers', 'clickKeys', 'clickOff', 'closed', 'slowAnswer', 'noEdges')

    def test_steps(self):
        hex_ = 'Add To Stack: %s cast Requiting Hex targeting [Hired Claw (7)]'
        seven = [
            turn(2, 'Ben'),
            'Land: Ben played Swamp (1)',
            hex_ % 'Ben',
            'Add To Stack: Ben activated Soul Warden',
            'Add To Stack: Ben triggered Soul Warden targeting [Ada]',
            'Combat: Ben assigned Hired Claw (7) to attack Ada.',
            'Discard: Ben discards Shock (9).',
            'Mulligan: Ben has kept a hand of 7 cards',
        ]
        mine = [turn(3, 'Ada'), 'Land: Ada played Mountain (2)', hex_ % 'Ada']
        frames = [
            frame(0, ['Land: Ada played Mountain (3)'], nlog=1),
            frame(1, seven, turn=2, active='Ben', nlog=9),
            frame(2, mine, turn=3, nlog=12),
            frame(3, [], turn=3, nlog=12),
            # the recorder lost the line that says whose turn began
            frame(4, ['Land: Ben played Swamp (4)'], turn=4, active='Ben', nlog=60),
        ]
        texts = [
            "Ben's turn 1",
            'Ben played Swamp',
            'Ben cast Requiting Hex -> Hired Claw',
            'Ben used Soul Warden',
            "Ben's Soul Warden triggered at Ada.",
            'Ben attacked Ada with Hired Claw',
            'Ben discarded Shock',
            'Ben kept 7 cards',
        ]
        lost = 'Some moves here may be missing'
        later = [(4, lost), (4, "Ben's turn 2"), (4, 'Ben played Swamp')]
        ada, ben, part, first, none = pure(
            ('steps', frames, {}, -1, 4, 'Ada'),
            ('steps', frames, {}, -1, 4, 'Ben'),
            ('steps', frames, {}, 1, 3, 'Ada'),
            ('steps', frames, {}, 0, 1, 'Ada'),
            ('steps', frames, {}, 4, 4, 'Ada'),
        )
        as_pairs = lambda got: [(x['at'], x['text']) for x in got]
        self.assertEqual(as_pairs(ada), [(1, t) for t in texts] + later)
        self.assertTrue(all(sorted(x) == ['at', 'text'] for x in ada))
        self.assertEqual(
            as_pairs(ben),
            [
                (0, "Ada's turn 1"),
                (0, 'Ada played Mountain'),
                (2, "Ada's turn 2"),
                (2, 'Ada played Mountain'),
                (2, 'Ada cast Requiting Hex -> Hired Claw'),
                (4, lost),
            ],
        )
        self.assertEqual((part, none), ([], []))
        self.assertEqual(as_pairs(first), [(1, t) for t in texts])
        # a turn that ends and one that begins in one picture
        both = [
            frame(0, [], turn=1),
            frame(1, ['Land: Ada played Mountain (3)', turn(2, 'Ben'), turn(3, 'Ada')], turn=3, nlog=3),
        ]
        (got,) = pure(('steps', both, {}, 0, 1, 'Ada'))
        self.assertEqual(as_pairs(got), [(1, "Ben's turn 1")])
        # a turn with no move and no line, and a target that the line names by its words
        quiet = [frame(0), frame(1, turn=2, active='Ben', nlog=0)]
        words = 'Add To Stack: Ben cast Shock targeting [Hired Claw - Creature 1 / 2]'
        aimed = [frame(0), frame(1, [words], turn=1, nlog=1)]
        got, named = pure(
            ('steps', quiet, {}, 0, 1, 'Ada'), ('steps', aimed, {'Hired Claw': {}}, 0, 1, 'Ada')
        )
        self.assertEqual(as_pairs(got), [(1, "Ben's turn 1")])
        self.assertEqual(as_pairs(named), [(1, 'Ben cast Shock -> Hired Claw')])
        # two opponents
        def three(at, log, n, active):
            players = [dict(name=x, bf=[]) for x in ('Ada', 'Ben', 'Cy')]
            return dict(at=at, turn=n, active=active, phase='MAIN1', players=players, stack=[], log=log)

        table = [
            three(0, [], 1, 'Ada'),
            three(1, [turn(2, 'Ben'), 'Land: Ben played Swamp (1)'], 2, 'Ben'),
            three(2, ['Turn: Turn 3 (Cy)', 'Land: Cy played Island (2)'], 3, 'Cy'),
            three(3, ['Turn: Turn 4 (Ada)', 'Land: Ada played Plains (3)'], 4, 'Ada'),
        ]
        (got,) = pure(('steps', table, {}, 0, 3, 'Ada'))
        self.assertEqual(
            [x['text'] for x in got],
            ["Ben's turn 1", 'Ben played Swamp', "Cy's turn 1", 'Cy played Island'],
        )

    def test_question_waits_for_the_steps(self):
        self.played('waits', 'speeds', 'skips', 'pauses', 'reloads', 'lastMoves', 'newGame', 'asBenSteps', 'moreComes', 'farBack', 'eachPicture', 'newestInSight', 'endTurnAsked', 'spaces', 'late')

    def test_triggers_by_themselves(self):
        self.played(
            'triggersByForge',
            'triggersOnceForADecision',
            'triggersAskedAgain',
            'triggersInTwoTabs',
            'noButtonWithOwn',
        )

    def test_the_setting_for_triggers(self):
        self.played('triggerSetting', 'triggerRefused')

    def test_two_values_in_the_browser(self):
        self.played('ownerKeepsThree', 'friendKeepsTwo')
        # no other key, and no other way to keep something
        call = r"localStorage\.(?:getItem|setItem)\('(\w+)'"
        self.assertEqual(set(re.findall(call, HTML)), {'sound', 'triggers', 'menu'})
        self.assertEqual(len(re.findall(call, HTML)), HTML.count('localStorage'))
        for other in ('sessionStorage', 'indexedDB', 'document.cookie', 'caches.'):
            self.assertNotIn(other, HTML)

    def test_whose_turn_and_whose_move(self):
        self.played('whoseTurn')
        # a color of its own, which takes no room, and the words that the badge has
        turn = re.search(r'--turn:(#\w+)', HTML)[1]
        self.assertNotIn(turn, [re.search(r'--%s:(#\w+)' % n, HTML)[1] for n in ('gold', 'red', 'block')])
        self.assertIn('.side.turn,#ask.yours{outline:3px solid var(--turn);outline-offset:-3px}', HTML)
        self.assertIn('.on .who::after{content:attr(data-badge);', HTML)
        self.assertNotIn('content:"active"', HTML)

    def test_a_sound_at_the_end(self):
        self.played('soundAtTheEnd')
        tunes = re.search(r'(?s)\nconst TUNES=(\{.*?\});\n', HTML)[1]
        code = 'process.stdout.write(JSON.stringify(%s))' % re.sub(r'//.*', '', tunes)
        got = json.loads(node(code, '[]').stdout)
        for name, count in (('win', 4), ('lose', 3)):
            notes = got[name]
            self.assertEqual(len(notes), count, name)
            self.assertLessEqual(max(n[3] + n[4] for n in notes), 1.5, name)
            self.assertLessEqual(max(n[5] for n in notes), 0.25, name)
        pitches = [n[1] for n in got['win']]
        self.assertEqual(pitches, sorted(pitches))
        pitches = [n[1] for n in got['lose']]
        self.assertEqual(pitches, sorted(pitches, reverse=True))
        self.assertLess(max(n[5] for n in got['lose']), max(n[5] for n in got['win']), 'softer')

    def test_since_your_last_action(self):
        self.played('sinceLine', 'sinceLineTurns', 'triggersByForge')
        for gone in ('Your turn ended', 'went by', 'Since your last choice'):
            self.assertNotIn(gone, HTML)

    def test_since_your_last_choice(self):
        lands = ['Land: Ben played Swamp (%d)' % i for i in range(45)]
        log = [turn(2, 'Ben'), *lands, 'Add To Stack: Ben cast Shock targeting [Ada]']
        said = [dict(kind='log', text=t) for t in log]
        said.insert(1, dict(kind='note', text='  HELPFUL'))
        cards = [dict(name='Shock'), dict(name='Opt')]
        said.insert(3, dict(kind='revealed', zone='Hand', cards=cards, of=4))
        said.append(dict(kind='error', text='illegal discard'))
        said.append(dict(kind='log', text='Add To Stack: Ben cast Opt targeting [Hired Claw - Creature 1 / 2]'))
        said.append(dict(kind='log', text='Life: Life: Ada 20 > 18'))
        said.append(dict(kind='log', text='Combat: Ada didn\'t block Hired Claw (3).'))
        said.append(dict(kind='log', text='Combat: Ben assigned Hired Claw (3) to attack Ada.'))
        (got, none) = pure(('since', view(said=said, cards={'Hired Claw': {}})), ('since', view()))
        want = [turn(2, 'Ben'), 'Ben played Swamp']
        want += ["You were shown Ben's hand: Shock, Opt (2 of 4 cards)"]
        want += ['Ben played Swamp'] * 44 + ['Ben cast Shock -> Ada', 'Ben cast Opt -> Hired Claw']
        want += ['= Ada went from 20 to 18 life', 'Ben attacked Ada with Hired Claw']
        self.assertEqual((got, none), (want, []))
        self.played('tells')

    def test_what_went_by(self):
        def asked(n, mine, phase, kind='priority', said=(), **more):
            lines = [dict(kind='log', text=t) for t in said]
            v = view(kind, turn=n, yourTurn=mine, phase=phase, said=lines, **more)
            return {k: x for k, x in v.items() if x not in (None, False, 0)}

        attack = 'There was no attack: none of your creatures could.'
        t = lambda n, who='Ben': turn(n, who)
        hit = 'Combat: Ada assigned Ox (3) to attack Ben.'
        main1, main2 = asked(7, True, 'MAIN1'), asked(7, True, 'MAIN2')
        theirs = asked(8, None, 'COMBAT_DECLARE_ATTACKERS')
        next_ = asked(9, True, 'MAIN1', said=[t(8), t(9, 'Ada')])
        rows = [
            # before, after, sent, sentences
            (main2, next_, 'pass', []),
            (main2, next_, 'next', []),
            (main2, next_, 'turn', []),
            (main1, next_, 'turn', [attack]),
            (main1, next_, 'pass', [attack]),
            (main2, next_, '#0', []),
            (theirs, next_, 'next', []),
            (theirs, next_, 'pass', []),
            (main1, main2, 'pass', [attack]),
            (main1, main2, 'next', [attack]),
            (main1, main2, '#0', []),
            (main1, asked(7, True, 'END_OF_TURN'), 'pass', [attack]),
            (main1, asked(7, True, 'COMBAT_BEGIN'), 'pass', []),
            (main1, asked(7, True, 'COMBAT_DECLARE_ATTACKERS', 'attack'), 'turn', []),
            (main1, asked(7, True, 'COMBAT_DECLARE_ATTACKERS'), 'pass', []),
            (main1, asked(7, True, 'MAIN2', 'attack'), 'pass', []),
            (main1, asked(7, True, 'MAIN2', said=[hit]), 'pass', []),
            (asked(7, True, 'MAIN1', stack=[dict(name='Shock')]), main2, 'pass', []),
            (asked(7, True, 'MAIN1', 'choose'), main2, 'pass', []),
            # a block of yours is no attack
            (main1, asked(9, True, 'MAIN1', said=['Combat: Ada assigned Ox (3) to block Ape (4).', t(8), t(9, 'Ada')]), 'pass', [attack]),
            # your own turns are not told of
            (asked(6, None, 'MAIN2'), asked(9, True, 'MAIN1', said=[t(7, 'Ada'), t(8), t(9, 'Ada')]), 'ok', []),
            # only a priority question of your own turn is passed
            (asked(8, None, 'MAIN1'), next_, 'pass', []),
            (asked(8, None, 'MAIN2'), next_, 'turn', []),
            (asked(7, True, 'MAIN2', 'choose'), next_, 'pass', []),
            # two questions of the same step
            (main1, main1, 'pass', []),
            (main1, main1, 'turn', []),
            (main2, main2, 'pass', []),
            (theirs, theirs, 'next', []),
            (theirs, asked(8, None, 'END_OF_TURN'), 'next', []),
            # the other player begins the game, and nothing is asked in that turn
            (asked(0, None, '', 'choose'), asked(2, True, 'MAIN1', said=[t(1), t(2, 'Ada')]), '#0', []),
            # a question in their turn: it did not go by without one
            (main2, asked(8, None, 'END_OF_TURN', said=[t(8)]), 'pass', []),
            # two turns in a row for one player: the count would be wrong, so no turn is named
            (main2, asked(10, True, 'MAIN1', said=[t(8), t(9), t(10, 'Ada')]), 'pass', []),
            # whose turn it was is not told
            (main2, asked(9, True, 'MAIN1'), 'pass', []),
        ]
        got = pure(*[('wentBy', before, after, sent) for before, after, sent, _ in rows])
        for i, (row, lines) in enumerate(zip(rows, got)):
            self.assertEqual(lines, row[3], i)
        self.assertEqual(pure(('wentBy', None, next_, 'pass')), [[]])
        self.played('tells', 'noWrongNumber')

    def test_the_buttons_that_act_stand_first(self):
        self.played('actsFirst')

    def test_a_double_click_sends_nothing_more(self):
        self.played('doubleClicks')

    def test_losses_stand_above_the_question(self):
        self.played('lossesAbove')

    def test_the_list_is_open_until_you_close_it(self):
        self.played('listStaysOpen')

    def test_a_cut_option_keeps_its_whole_text(self):
        self.assertIn('-webkit-line-clamp:2', rule('#ch button>span'))
        self.assertIn('overflow:hidden', rule('#ch button>span'))
        self.played('cutOption')

    def test_a_half_that_scrolls_shows_it(self):
        # every class that scrolls on the table has the thin scrollbar, in each way of styling one
        style = re.search(r'(?s)<style>(.*?)</style>', HTML)[1]
        rules = re.findall(r'([^{}]+)\{([^{}]*)\}', style)
        scrolls = {
            re.search(r'\.\w+$', selector)[0]
            for selectors, body in rules
            for selector in selectors.split(',')
            if 'overflow:hidden auto' in body and re.search(r'\.(field|side)$', selector)
        }
        self.assertEqual(scrolls, {'.field', '.side'})
        for part, has in (
            ('::-webkit-scrollbar', 'width:'),
            ('::-webkit-scrollbar-thumb', 'background:'),
            ('', 'scrollbar-width:'),
        ):
            styled = {
                selector.strip()
                for selectors, body in rules
                if has in body
                for selector in selectors.split(',')
            }
            for name in scrolls:
                self.assertIn(name + part, styled)
        self.played('barsKeptClear')

    def test_results_are_told(self):
        self.played('resultsAreTold')

    def test_asks_and_answers(self):
        self.played('loads', 'answers', 'soon', 'refused', 'lostAnswer', 'ends', 'movedOn')

    def test_error_opens_the_menu_once(self):
        self.played('errorOnce')

    def test_same_error_of_another_set(self):
        self.played('sameError')

    def test_why_there_is_no_model(self):
        self.played('noModel')

    def test_one_press_one_answer(self):
        self.played('readFirst', 'keys', 'land', 'twoTabs', 'lookingBack')

    def test_every_kind_of_question_is_answered(self):
        self.played('attack', 'block', 'twoAndTwo', 'twoWalkers', 'scrolled', 'several', 'order', 'name', 'taps', 'unseen', 'forge')

    def test_the_game_and_the_menu(self):
        self.played('stopAndConcede', 'replayFromTheList', 'asBen', 'menu', 'twoPeople', 'cards', 'stopOverAReplay', 'refusedConcede')

    def test_invite_folds(self):
        self.played('inviteFolds')

    def test_hidden_hand_has_no_row(self):
        self.played('hiddenHand')

    def test_concede_is_in_the_panel(self):
        self.played('concedeInPanel', 'unseen', 'ends')
        # quieter than the choices: no gold. How far it stands from them is checked by hand
        css = re.search(r'(?s)<style>(.*?)</style>', HTML)[1]
        own = [body for head, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css) if '#concede' in head]
        self.assertTrue(own)
        self.assertNotRegex(' '.join(own), 'gold')

    def test_concede_keeps_the_focus(self):
        self.played('concedeKeepsFocus')

    def test_concede_stays_in_a_narrow_window(self):
        # Where it lies needs a browser's layout. Held here: what keeps the panel's top where it is
        self.played('neverShorter')
        css = re.search(r'(?s)<style>(.*?)</style>', HTML)[1]
        narrow = next(line for line in css.split('\n') if line.startswith('@media(max-width:860px){'))
        self.assertIn('html{overflow-anchor:none}', narrow)
        self.assertIn('#turn{flex:1 1 17em;min-width:0;overflow:hidden;white-space:nowrap', narrow)

    def test_other_games_are_unchanged(self):
        self.played('other')

    def test_coach_in_the_menu(self):
        self.played('coachMenu')
        self.assertRegex(HTML, r'<label hidden>Coach<select id="coach">')

    def test_coach_on_and_off(self):
        self.played('coachOnAndOff', 'coachLate', 'coachNextGame')
        self.assertRegex(HTML, r'<label hidden>Coach <select id="coaching"></select></label><button id="concede"')

    def test_what_the_coach_says(self):
        self.played('coachSays')
        self.assertRegex(HTML, r'<div id="advice"[^>]*><p aria-live="polite"></p>')
        self.assertRegex(HTML, r'id="told".*id="advice".*id="q"')
        name = 'm'
        said = lambda coach, n=5: pure(['coaching', coach, view(), n])[0]
        nothing = dict(text='', why='', problem='')
        self.assertEqual(said(None), nothing)
        self.assertEqual(said(dict(state='off', model='', decision=0)), nothing)
        for state, text in (('loading', 'is loading. You can play on.'), ('idle', 'is on.')):
            coach = dict(state=state, model=name, decision=0)
            self.assertEqual(said(coach, 0), dict(nothing, text=f'Coach {name} {text}'))
        coach = dict(state='thinking', model=name, decision=5)
        self.assertEqual(said(coach)['text'], f'Coach {name} is thinking. You can answer now.')
        coach = dict(state='failed', model=name, decision=5, problem='No.')
        self.assertEqual(
            said(coach), dict(nothing, text=f'No advice from coach {name}: ', problem='No.')
        )
        passing = view(choices=[dict(id='pass', kind='pass', label='pass')])
        coach = dict(state='ready', model=name, decision=5, picks=['pass'], why='So.')
        self.assertEqual(
            pure(['coaching', coach, passing, 5])[0],
            dict(text=f'Coach {name} suggests: Pass', why='So.', problem=''),
        )
        coach = dict(state='ready', model=name, decision=5, why='')
        # two that are called the same are told apart as their buttons tell them
        hero = dict(zone='Battlefield', creature=True, power=2, toughness=2)
        keyed = lambda c, word: dict(c, card=dict(c['card'], keywords=[word]))
        pairs = [
            ('attack', [offer('#0', 'attack', 'Heartfire Hero', **hero),
                        keyed(offer('#1', 'attack', 'Heartfire Hero', **hero), 'Trample')]),
            ('priority', [offer('#0', 'cast', 'Lightning Strike', zone='Hand'),
                          offer('#1', 'cast', 'Lightning Strike', zone='Exile')]),
            ('choose', [offer('#0', 'card', 'Goblin', zone='Battlefield', creature=True),
                        keyed(offer('#1', 'card', 'Goblin', zone='Battlefield', creature=True), 'Flying')]),
        ]  # fmt: skip
        for kind, choices in pairs:
            v = view(kind, choices)
            words = [
                pure(['coaching', dict(coach, picks=[i]), v, 5])[0]['text'].split(': ', 1)[1]
                for i in ('#0', '#1')
            ]
            self.assertNotEqual(words[0], words[1], kind)
            hint = next(x for x in pure(['choices', v])[0] if '#1' in x['ids'])['hint']
            self.assertTrue(hint and words[1].endswith(f' ({hint})'), words)
        # one that no other shares needs none
        one = view('choose', [keyed(offer('#0', 'card', 'Goblin', zone='Battlefield'), 'Flying')])
        self.assertNotIn('(', pure(['coaching', dict(coach, picks=['#0']), one, 5])[0]['text'])
        # surveil and scry: the coach says which cards go away, or that none does
        lib = [offer('#0', 'card', 'Opt', zone='Library'), offer('#1', 'card', 'Shock', zone='Library')]
        for where, to in (('GRAVEYARD', 'into the graveyard'), ('BOTTOM', 'on the bottom')):
            v = view('choose', lib)
            v['question'].update(title=f'Put into {where} (rest stays on top)', min=0, max=2)
            for picks, text in ((['#1'], f'put {to}: Shock, yours, in the library'), ([], 'keep all on top')):
                got = pure(['coaching', dict(coach, picks=picks), v, 5])[0]['text']
                self.assertEqual(got, f'Coach {name} suggests: {text}')

    def test_two_of_a_name_with_another_choice_are_two_choices(self):
        def entries(key, one, two):
            pair = [offer(f'#{i}', 'card', 'Petrified Hamlet', zone='Battlefield') for i in (0, 1)]
            pair[0]['card'][key], pair[1]['card'][key] = one, two
            return len(pure(['choices', view('choose', pair)])[0])

        self.assertEqual(entries('chosenName', 'Opt', 'Shock'), 2)
        self.assertEqual(entries('chosenColors', 'W', 'U'), 2)
        self.assertEqual(entries('chosenName', 'Opt', 'Opt'), 1)

    def test_the_suggested_move_is_marked(self):
        self.played('coachMarks')
        card = lambda i, name='Bear': offer(f'#{i}', 'card', name, zone='Library')
        many = view('choose', [card(1), card(2), card(3), card(4, 'Ox')])
        order = view('order', [card(1, 'A'), card(2, 'B'), card(3, 'A')])
        # the two cards named A read the same, so one entry stands for both
        ready = lambda picks: dict(state='ready', decision=5, picks=picks)
        ask = lambda v, picks, n=5: pure(['advised', ready(picks), v, n])[0]
        self.assertEqual(ask(many, ['#4']), [dict(id='#4', n=1)])
        self.assertEqual(ask(many, ['#4', '#2']), [dict(id='#1', n=1), dict(id='#4', n=1)])
        self.assertEqual(ask(many, ['#3', '#1']), [dict(id='#1', n=2)])
        self.assertEqual(ask(many, []), [dict(id='none', n=1)])
        got = ask(order, ['#1', '#2', '#3'])
        self.assertEqual([x['n'] for x in got], [1, 1, 1])
        self.assertEqual(got[0]['id'], got[2]['id'])
        for kind in ('attack', 'block'):
            v = view(kind, [offer('#0', kind, 'Bear', zone='Battlefield', creature=True)])
            self.assertEqual(ask(v, ['#0']), [dict(id='#0', n=1)], kind)
        self.assertEqual(ask(many, ['#4'], 6), [])
        self.assertEqual(pure(['advised', dict(state='thinking', decision=5), many, 5]), [[]])

    def test_old_advice_is_not_shown(self):
        self.played('coachOld')

    def test_advice_changes_nothing_else(self):
        self.played('coachChangesNothing')
        # the word takes no room, so no button grows
        self.assertIn('position:absolute', rule('.coach'))

    def test_the_suggested_card_is_marked(self):
        self.played('coachBoard')

    def test_the_coachs_tag_changes_nothing(self):
        self.played('coachTagChangesNothing')
        # the word is drawn beside what is there, takes no click and no room
        for part in ('position:absolute', 'pointer-events:none', 'content:attr(data-coach)'):
            self.assertIn(part, rule('[data-coach]::before'))
        css = HTML.split('<style>')[1].split('</style>')[0]
        styled = re.findall(r'([^{}]*\[data-coach\][^{}]*)\{([^}]*)\}', css)
        sizes = [(k, v) for k, v in styled if '::before' not in k]
        self.assertEqual([v for _, v in sizes], ['position:relative'])

    def test_never_waits_for_the_coach(self):
        self.played('coachNeverWaited')

    def test_going_back_over_it(self):
        self.played('coachAfterwards')
        change = lambda pictures, model: dict(pictures=pictures, model=model)
        label = 'cast Bitter Triumph {{1}{B}, Pay 3 life}  id74'
        one = dict(
            pictures=4, model='b', state='ready', seen=True, followed=False, why='w',
            suggested=[label, 'pass'], did=[],
        )  # fmt: skip
        saved = dict(Ada=dict(changes=[change(1, 'a'), change(4, 'b'), change(6, '')], decisions=[one]))
        got = pure(['reviewed', saved])[0]
        self.assertEqual(
            [(x['at'], x['text']) for x in got],
            [
                (0, 'Coached by a, b: you followed 0 of 1 suggestion.'),
                (1, 'Coach a was turned on.'),
                (4, 'Coach b was turned on.'),
                (4, 'The coach suggested: cast Bitter Triumph {1}{B}, Pay 3 life; pass. You did: nothing.'),
                (6, 'Coach b was turned off.'),
            ],
        )
        self.assertEqual([x['why'] for x in got], ['', '', '', 'w', ''])
        self.assertEqual(pure(['reviewed', None], ['reviewed', {}]), [[], []])
        # an order of triggers is saved as the table takes it, and said as the page shows it (spec 085)
        order = dict(one, question='ORDER your triggers: the first resolves last', suggested=['Draw', 'Ping'])
        order['did'] = ['Ping', 'Draw']
        saved = dict(Ada=dict(changes=[change(4, 'b')], decisions=[order]))
        self.assertEqual(
            pure(['reviewed', saved])[0][-1]['text'],
            'The coach suggested: Ping; Draw. You did: Draw; Ping.',
        )

    def test_a_friend_in_the_menu(self):
        self.played('friendInTheMenu', 'menu')

    def test_a_friend_in_a_format(self):
        self.played('friendInAFormat', 'menuFormats')

    def test_the_link_to_copy(self):
        self.played('theLink')
        self.assertRegex(HTML, r'<label>Link for your friend\s*<input id="link"[^>]*\sreadonly')
        self.assertIn('>Copy link</button>', HTML)

    def test_a_friends_page_goes_on_to_the_next_game(self):
        self.played('friendNextGame')

    def test_the_result_stays_when_the_link_ends(self):
        self.played('friendKeepsTheResult')

    def test_the_row_of_the_link(self):
        self.played('linkRow')
        self.assertRegex(HTML, r'<button id="newlink" type="button">New link</button>')

    def test_play_again(self):
        self.played('playAgain')
        self.assertIn('<button id="rematch" type="button" hidden>Play again</button>', HTML)
        self.assertIn('<p id="later" role="status" hidden></p>', HTML)

    def test_seat_key(self):
        key = 'Ab-_0123456789' * 3 + 'z'
        self.assertEqual(len(key), 43)
        wrong = [
            '',
            '#',
            '#live',
            '#app-20261229-111115-1',
            '#seat=',
            '#seat=' + key[1:],
            '#seat=' + key + 'a',
            '#seat=' + key[1:] + '.',
            '#seat=' + key[1:] + '+',
            '#seat=' + key[1:] + '/',
            '#seat=' + key[1:] + '%',
            '#Seat=' + key,
            'seat=' + key,
            '#x&seat=' + key,
            '#seat=' + key + '\n',
        ]
        self.assertEqual(pure(['seatKey', '#seat=' + key]), [key])
        self.assertEqual(pure(*(['seatKey', w] for w in wrong)), [''] * len(wrong))

    def test_a_friend_asks_only_for_the_seat(self):
        self.played('friendAsks')

    def test_a_friend_plays(self):
        self.played('friendPlays', 'friendFollows', 'friendsCardWithoutText')

    def test_a_friend_sees_the_result(self):
        self.played('friendSeesTheResult')

    def test_a_link_that_does_not_work(self):
        self.played('deadLink')

    def test_nothing_lies_over_the_choices(self):
        # what a page without a browser can hold of the layout: only the choices scroll, and the
        # passes are beside them, not in them and not stuck over them
        css = re.search(r'(?s)<style>(.*?)</style>', HTML)[1]
        rules = re.findall(r'([^{}]+)\{([^{}]*)\}', css)

        def style(name):
            return ';'.join(body for head, body in rules if name in [h.strip() for h in head.split(',')])

        for part in ('#ask', '#moves', '#pass', '#pass>div'):
            self.assertNotRegex(style(part), 'overflow|sticky|absolute|fixed|max-height', part)
        self.assertNotRegex(style('#ch'), 'sticky|absolute|fixed')
        self.assertIn('overflow:auto', style('#ch'))
        # at every width, so in its first rule
        self.assertIn('max-height', next(body for head, body in rules if head.strip() == '#ch'))
        self.assertIn('<div id="moves"><div id="ch"></div><div id="pass"></div></div>', HTML)

    def test_pictures_beside_the_text(self):
        self.played('picturesBesideText')
        # What a page without a browser can hold of the layout.
        css = re.search(r'(?s)<style>(.*?)</style>', HTML)[1]
        for rule in (
            '.c.p>img{grid-area:1/1/3/2;width:50px;height:70px;object-fit:contain}',
            '#tip img{width:244px;height:340px}',
            '.small .c.p>img{display:none}',
            # A tapped card is turned, and only the text is faded.
            '.c.p.t{opacity:1}.c.p.t:not(.a)>span{opacity:.62}',
            '.fx-in{animation:drop .6s}',
            # A lost server dims the text of a board with pictures, not the pictures.
            '#table.lost:has(.c>img){opacity:1}#table.lost:has(.c>img) :is(.bar,.h,.ld,.c>span,#mid,#phases){opacity:.5}',
        ):
            self.assertIn(rule, css)
        for head, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
            # rules for a picture itself, the avatars and the menu's apart
            if re.search(r'img(?![\w)])', head) and '.av' not in head and 'legend' not in head:
                self.assertNotRegex(body, 'radius|filter|opacity|transform|cover|clip', head)

    def test_a_friends_pictures_come_with_the_link(self):
        self.played('friendsPictures')
        # kept in memory only. The one thing the page keeps is the choice about sound (spec 078)
        for store in ('sessionStorage', 'indexedDB', 'caches.open'):
            self.assertNotIn(store, HTML)
        self.assertKeepsOnlySound()

    def test_asks_for_pictures_in_turn(self):
        self.played('picturesInTurn')

    def test_no_pictures(self):
        self.played('noPictures')

    def test_card_text_goes(self):
        self.played('cardTextGoes')

    def test_exile_has_its_list(self):
        self.played('exileList')

    def test_menu_formats(self):
        self.played('menuFormats')
        self.assertRegex(HTML, r'<label[^>]*\shidden>Format<select id="format">')

    def test_commander_can_be_clicked(self):
        self.played('commanderCard')

    def test_builder_opens(self):
        self.played('builderOpens', 'builderKeys', 'builderSteps')
        self.assertRegex(HTML, r'id=decks hidden>Your decks</button><button type="button" id="cancel">')
        # A friend gets this page too, and FriendTest forbids that word in double quotes in all a
        # friend gets, as it is the name of a field of the server's. So the id stands without quotes
        self.assertNotIn('"%s"' % 'decks', HTML)

    def test_builder_checks(self):
        self.played('builderChecks', 'builderLate', 'builderTooLong')
        # as long as the app takes a name (spec 060)
        self.assertRegex(HTML, r'<input id="b_name"[^>]*\smaxlength="40"')

    def test_problem_selects_its_line(self):
        self.played('builderLines')
        # a line of the box is one line of the text, of a height the page knows
        self.assertRegex(HTML, r'<textarea id="b_text"[^>]*\swrap="off"')
        self.assertIn('line-height:20px', rule('#b_text'))
        # at least 8 of those lines in a low window, with the padding and the border
        self.assertIn('min-height:172px', rule('#b_text'))

    def test_builder_saves(self):
        self.played('builderSaves', 'builderSavesLate', 'builderLoadsLate')

    def test_builder_copies(self):
        self.played('builderCopies')

    def test_builder_plays(self):
        self.played('builderPlays', 'builderPlaysLate')
        self.assertNotIn('Constructed games only', HTML)

    def test_builder_keeps_changes(self):
        self.played('builderKeepsChanges', 'builderWhenASetRuns')

    def test_builder_shows_text_only(self):
        self.played('builderShowsText')
        self.assertIn('<p id="b_said" role="status"></p>', HTML)
        self.assertIn('<label for="b_text">Deck, as Arena exports it</label>', HTML)

    def test_builds_no_html_from_text(self):
        self.played('coachNoHtml')
        self.assertEqual(len(re.findall(r'<script\b', HTML)), 1)
        made = r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|createContextualFragment|\beval\(|new Function|setAttribute\([\'"](on|href|src|style)'
        self.assertNotRegex(HTML, made)
        kept = r'sessionStorage|indexedDB|document\.cookie|\bcaches\b|window\.name'
        self.assertNotRegex(HTML, kept)
        self.assertKeepsOnlySound()

    def assertKeepsOnlySound(self):
        self.assertEqual(
            re.findall(r'localStorage[^;}]*', HTML),
            [
                "localStorage.getItem('sound')=='off'",
                "localStorage.setItem('sound',muted?'off':'on')",
                "localStorage.getItem('triggers')=='own'",
                "localStorage.setItem('triggers',own?'own':'auto')",
                "localStorage.getItem('menu'))",
                "localStorage.setItem('menu',JSON.stringify({format:b.format||'',deck_a:b.deck_a,"
                'deck_b:b.deck_b,ada:b.ada,ben:b.ben',
            ],
        )


def game_folder(root, name, log=None, summary=None):
    """A finished game under root/games. log: the bytes of gamelog.txt."""
    d = os.path.join(root, 'games', name)
    os.makedirs(d)
    with gzip.open(os.path.join(d, 'replay.json.gz'), 'wt') as f:
        f.write('{}')
    if log is not None:
        with open(os.path.join(d, 'gamelog.txt'), 'wb') as f:
            f.write(log)
    if summary is not None:
        with open(os.path.join(d, 'summary.json'), 'w') as f:
            json.dump(summary, f)
    return d


def log_of(*owners):
    return ''.join(turn(n, who) + '\n' for n, who in enumerate(owners, 1)).encode()


class OwnTurns(unittest.TestCase):
    def test_from_the_log(self):
        with tempfile.TemporaryDirectory() as root:

            def last(name, log):
                return viewer.last_turn(game_folder(root, name, log))

            extra = log_of('Ada', 'Ben', 'Ben', 'Ada')
            owners = viewer.turn_owners(extra.decode())
            self.assertEqual(owners, {1: 'Ada', 2: 'Ben', 3: 'Ben', 4: 'Ada'})
            self.assertEqual(
                [viewer.own_turn(owners, n) for n in range(1, 5)],
                ["Ada's turn 1", "Ben's turn 1", "Ben's turn 2", "Ada's turn 2"],
            )
            self.assertEqual(last('extra', extra), "Ada's turn 2")
            for n in (0, 5, -1, 10**12):
                self.assertEqual(viewer.own_turn(owners, n), '', n)
            self.assertEqual(last('missing', None), '')
            self.assertEqual(last('empty', b''), '')
            gap = f"{turn(1, 'Ada')}\n{turn(3, 'Ada')}\n"
            self.assertEqual(last('gap', gap.encode()), '')
            self.assertEqual(viewer.own_turn(viewer.turn_owners(gap), 1), "Ada's turn 1")
            self.assertEqual(viewer.own_turn(viewer.turn_owners(gap), 3), '')
            os.mkdir(os.path.join(game_folder(root, 'folder'), 'gamelog.txt'))
            self.assertEqual(viewer.last_turn(os.path.join(root, 'games', 'folder')), '')
            # bytes that are not UTF-8 do no harm, and neither do the line ends of Windows
            odd = b'Zone Change: \xff\xfe\r\n' + extra.replace(b'\n', b'\r\n')
            self.assertEqual(last('odd', odd), "Ada's turn 2")
            self.assertEqual(last('old-mac', extra.replace(b'\n', b'\r')), "Ada's turn 2")

        for line in (
            'Turn 3 (Ada)',
            'Add To Stack: Ada cast Turn 3 (Ada)',
            'Add To Stack: Ada cast Turn: Turn 3 (Ada)',
            'Turn: Turn 3 (Ada) and more',
            'Turn: Turn 03 (Ada)',
            'Turn: Turn 10000 (Ada)',
            'Turn: Turn \u0663 (Ada)',
            'Turn: Turn 3 (Eve)',
            '  > Turn: Turn 3 (Ada)',
        ):
            self.assertEqual(viewer.turn_owners(line), {}, line)
        self.assertEqual(viewer.turn_owners('Turn: Turn 9999 (Ada)'), {9999: 'Ada'})
        # a seat's transcript
        transcript = f"? KEEP?\n  > #0\n  | {turn(1, 'Ben')}\n  | {turn(2, 'Ada')}\n== Turn 2\n"
        self.assertEqual(viewer.turn_owners(transcript), {1: 'Ben', 2: 'Ada'})

    def test_list_of_games(self):
        log = log_of('Ada', 'Ben', 'Ben')
        with tempfile.TemporaryDirectory() as root:
            for name, game, won in (
                ('5-win', log, 'Ben'),
                ('4-draw', log, 'draw'),
                ('3-void', log, 'void'),
                ('2-unknown', log, None),
                ('1-no-log', None, 'Ada'),
            ):
                summary = None if won is None else dict(winner=won, turns=3, label='L')
                game_folder(root, name, game, summary)
            with mock.patch.object(viewer, 'H', root):
                games = viewer.Show().games()
        self.assertEqual(
            [(g['winner'], g['turns'], g['on']) for g in games],
            [
                ('Ben', 3, "Ben's turn 2"),
                ('draw', 3, "Ben's turn 2"),
                ('void', 3, ''),
                ('?', 0, "Ben's turn 2"),
                ('Ada', 3, ''),
            ],
        )
        self.assertEqual(list(games[0]), ['id', 'winner', 'turns', 'label', 'on'])
        if NODE:
            self.page_list(games)

    def page_list(self, games):
        code = (
            PAGE
            + page_line("const $=q=>")
            + page_line('async function list(){')
            + """
const want = 'live', games = JSON.parse(SENT());
const fetch = async () => ({json: async () => games});
list().then(() => process.stdout.write(JSON.stringify($('#pick').children.map(o => o.textContent))));
"""
        )
        games = [dict(g, id=f'20261225-18280{i}-1-5') for i, g in enumerate(games)]
        games.append(dict(games[0], on="Ben's turn 2", winner='void'))
        self.assertEqual(
            [text.split(' · ', 1)[-1] for text in page_run(code, games)[1:]],
            ["Ben won on Ben's turn 2", "draw on Ben's turn 2", 'void', '?', 'Ada won', 'void'],
        )
        self.assertEqual(page_run(code, games)[1], "12/25 18:28 · Ben won on Ben's turn 2")


class Final(unittest.TestCase):
    def test_sentences(self):
        def arm(ada=0, ben=0, draw=0, void=0):
            return dict(Ada=ada, Ben=ben, draw=draw, void=void)

        self.assertEqual(
            viewer.final({'': arm(13, 7)}, 20),
            'Finished: 20 of 20 games. Final score: Ada 13, Ben 7.',
        )
        self.assertEqual(
            viewer.final({'': arm(2, 1, 1, 1)}, 20),
            'Stopped early: 5 of 20 games. Final score: Ada 2, Ben 1, draws 1, not counted 1.',
        )
        self.assertEqual(
            viewer.final({'plain': arm(1, 4), 'with help': arm(2, 3)}, 10),
            'Finished: 10 of 10 games. Final score: plain: Ada 1, Ben 4; with help: Ada 2, Ben 3.',
        )
        self.assertEqual(viewer.final({'': arm()}, 5), '')
        self.assertEqual(viewer.final({'plain': arm(), 'with help': arm()}, 4), '')
        # a void game is not a finished one
        self.assertEqual(viewer.final({'': arm(void=1)}, 1), '')
        self.assertEqual(viewer.final({'plain': arm(void=2), 'with help': arm(void=1)}, 4), '')
        self.assertEqual(
            viewer.final({'': arm(draw=2)}, 2),
            'Finished: 2 of 2 games. Final score: Ada 0, Ben 0, draws 2.',
        )
        # one finished game is enough, in either arm, and void games still count as played
        self.assertEqual(
            viewer.final({'plain': arm(void=1), 'with help': arm(draw=1)}, 2),
            'Finished: 2 of 2 games. Final score: plain: Ada 0, Ben 0, not counted 1; '
            'with help: Ada 0, Ben 0, draws 1.',
        )

    def test_sent_with_the_live_game(self):
        show = viewer.Show()
        self.assertEqual(show.over, '')
        game = viewer.Recorder(show, 0, 'k', 'games/x', {})
        self.assertEqual(show.fetch('live', 0, 0)['over'], '')
        show.over = 'Score.'
        for gid in ('live', 'x'):
            self.assertEqual(show.fetch(gid, 0, 0)['over'], 'Score.')
        game.done = True
        self.assertEqual(show.fetch('live', 0, 0)['over'], 'Score.')
        with tempfile.TemporaryDirectory() as d, mock.patch.object(viewer, 'H', d):
            os.makedirs(d + '/games/x')
            with gzip.open(d + '/games/x/replay.json.gz', 'wt') as f:
                json.dump(dict(id='x', frames=[], feed=[], cards={}), f)
            for gid in ('x', 'gone'):
                self.assertNotIn('over', show.fetch(gid, 0, 0), gid)
            self.assertEqual(show.fetch('x', 0, 0)['id'], 'x')


class Source(unittest.TestCase):
    def test_notice_markup(self):
        header = re.search(r'(?s)<header>(.*?)</header>', HTML)[1]
        tag = re.search(r'<\w+ id="notice"[^>]*>', header)[0]
        self.assertIn('role="status"', tag)
        self.assertRegex(tag, r'\shidden[\s>]')
        # draw() keeps the notice and Live right, also when it returns early
        draw = re.search(r'(?s)\nfunction draw\(\)\{.*?\nfunction go\(', HTML)[0]
        self.assertLess(draw.index('status();'), draw.index('if(!f)return'))
        self.assertRegex(rule('#table.lost'), r'opacity:0?\.\d')
        # below the title: the strip takes a whole line of the header
        self.assertIn('flex:0 0 100%', rule('#notice'))
        self.assertIn('flex-wrap:wrap', rule('header.told'))

    def test_no_deck_name_at_the_table(self):
        # /game still sends the decks and, while a game is on, a label that names them. Only viewOf,
        # for the chance to win, and side(), for its note, may read the decks (spec 072)
        may = [
            page_part('function viewOf(', '// The same numbers'),
            page_part('function side(', 'let held='),
        ]
        rest = HTML
        for part in may:
            self.assertEqual(rest.count(part), 1)
            rest = rest.replace(part, '')
        self.assertNotRegex(HTML, r'\bG\.label\b')
        self.assertIn("el('span','who',p.name),", HTML)
        # elsewhere only the New game menu has decks, its own or a format's (spec 062), and nothing
        # renames the browser's tab but for the two fixed names of spec 092
        self.assertNotRegex(rest, r'(?<!\bO)(?<!\boffered)\.decks\b')
        # nor by another way of writing it
        self.assertNotRegex(HTML, r"""\[\s*['"`]decks['"`]\s*\]|[{,]\s*decks\s*[:,}=]""")
        self.assertIn('const f=(O.formats||[]).find(', HTML)
        self.assertIn('offered=f||O;', HTML)
        self.assertEqual(
            re.findall(r'document\.title[^;}]*', HTML),
            ['document.title!==t)document.title=t'],
        )
        self.assertIn("const t=tab?'Your move - Magic table':'Magic table';", HTML)

    @unittest.skipUnless(NODE, 'Node is not installed: check AC-13 of spec 072 by hand')
    def test_no_deck_name_reaches_the_page(self):
        # everything that draw() writes: texts, hover texts, attributes and any other property
        frames = [frame(n, turn=n, active=who) for n, who in enumerate(('Ada', 'Ben', 'Ada'), 1)]
        for f in frames:
            f['players'] = [dict(p, life=20, lib=50, hand=[], gy=[], ex=[]) for p in f['players']]
        decks = ['Zzq One', 'Zzq Two']
        top = dict(id='g', frames=frames, feed=[], cards={}, decks=decks, label='Zzq label')
        games = [
            dict(top, pilots=pilots, live=live, result='' if live else 'Ada wins on turn 3')
            for pilots in (['m', "Forge's AI"], ['you', "Forge's AI"], ["Forge's AI", 'you'])
            for live in (True, False)
        ]
        code = (
            PAGE
            + page_line('const $=q=>')
            + page_part('// pure:start', '// pure:end')
            + page_line('const nice=')
            + page_line('let held={},lastId=')
            + page_part('function side(', 'let held=')
            + page_part('function keep(', 'function phases(')
            + page_part('// the graph (spec 081)', 'function draw(')
            + page_part('function draw(){', 'function go(')
            + """
const friend = '';
let G, at = 1, playing = false, live = false, hands = true, pin, foc, ids, lastLife = {};
const bubble = () => '', scrolled = () => {}, card = () => node('div'), lands = card;
const phases = () => {}, fit = phases, sync = phases, hide = phases, status = phases;
const mark = phases, drop = phases, follow = phases, move = phases, stepping = () => false, openQuestion = () => null;
const shutHeap = phases, drawHeap = phases, waitShow = phases, atEnd = phases;
const plain = document.createElement;
document.createElementNS = (ns, tag) => document.createElement(tag);
document.body = {classList: {contains: () => false}};
document.querySelector('#curve>div').children.push(node('span'), node('span'));
document.querySelector('#curve svg').setAttribute = () => {};
document.querySelector('#odds').setAttribute = () => {};
document.querySelector('footer');
document.createElement = tag => {
    const e = Object.assign(plain(tag), {attributes: {}, classList: {add() {}, remove() {}, toggle() {}},
        style: {setProperty() {}}});
    e.setAttribute = (k, v) => { e.attributes[k] = String(v) };
    e.getAttribute = k => e.attributes[k];
    if (tag == 'button') e.append(node('span'));
    Object.defineProperty(e, 'firstChild', {get() { return this.children[0] }});
    return e };
const strings = x => typeof x == 'string' ? [x] : x && typeof x == 'object'
    ? Object.entries(x).filter(([k]) => k != 'parent' && k != 'textContent')
        .flatMap(([, v]) => strings(v))
    : [];
const [games] = JSON.parse(SENT());
process.stdout.write(JSON.stringify(games.map(game => {
    for (const k in nodes) delete nodes[k];
    G = game; draw(); return strings(nodes).join('\\n') })));
"""
        )
        for g, text in zip(games, page_run(code, [games])):
            # the number and its note are there, so the walk did reach them
            self.assertIn('to win', text, g['pilots'])
            self.assertIn('It has never seen', text)
            self.assertNotIn('Zzq', text)

    def test_contrast_on_every_tint(self):
        least = {
            '--ink': 4.5,
            '--dim': 4.5,
            '--hit': 4.5,
            '--up': 4.5,
            '--red': 3,
            '--block': 3,
            '--gold': 3,
            '--edge': 3,
            '--card': 3,
        }
        for tint in TINTS:
            for name, want in least.items():
                self.assertGreaterEqual(contrast(color(name), color(tint)), want, (name, tint))

    def test_contrast_of_a_tapped_card(self):
        opacity = float(re.search(r'(?<![\w-])opacity:([\d.]+)', rule('.c.t'))[1])
        # every piece of text on a tapped card is then in --cink
        self.assertIn('color:var(--cink)', rule('.c.t .f i'))
        self.assertIn('color:var(--cink)', rule('.c'))
        for tint in TINTS:
            under = color(tint)

            def blend(rgb):
                return [opacity * a + (1 - opacity) * b for a, b in zip(rgb, under)]

            got = contrast(blend(color('--cink')), blend(color('--card')))
            self.assertGreaterEqual(got, 4.5, tint)

    def test_both_halves_have_the_same_side_padding(self):
        for half in ('me', 'them'):
            self.assertEqual(page_side_padding(half, narrow=False), ('16px', '16px'), half)
            self.assertEqual(page_side_padding(half, narrow=True), ('10px', '10px'), half)

    def test_colors_are_used_by_name(self):
        self.assertIn('color:var(--hit)', rule('.life.hit'))
        self.assertIn('color:var(--up)', rule('.life.up'))
        self.assertRegex(rule('.c.b'), r'outline:\dpx solid var\(--block\)')
        for selector in ('.h .c.x', '.ld', '.say'):
            self.assertIn('box-shadow:0 0 0 1px var(--edge)', rule(selector), selector)

    def test_one_script_and_nothing_from_outside(self):
        self.assertEqual(len(re.findall(r'<script\b', HTML)), 1)
        self.assertIsNone(re.search(r'https?:|@import|url\(|<(iframe|object|embed)\b', HTML))
        for address in re.findall(r'(?:src|href)="([^"]*)"', HTML):
            self.assertRegex(address, r'^(/(ada|ben)\.svg|data:,)$')

    def test_no_function_is_defined_twice(self):
        # a second definition silently replaces the first
        names = re.findall(r'\bfunction (\w+)\(', HTML)
        self.assertEqual(sorted(names), sorted(set(names)))

    def test_markup(self):
        strip = re.search(r'(?s)<div id="phases">(.*?)</div>', HTML)[1]
        buttons = re.findall(r'(?s)<button\b([^>]*)>(.*?)</button>', strip)
        names = [re.search(r'aria-label="([^"]+)"', a)[1] for a, _ in buttons]
        self.assertEqual(names, ['Draw', 'Main 1', 'Attack', 'Block', 'Damage', 'Main 2', 'End'])
        for _, inside in buttons:
            self.assertIn('<svg', inside)
        folded = re.search(r'(?s)<details([^>]*)>(\s*<summary>Full game log</summary>.*?)</details>', HTML)
        self.assertNotIn('open', folded[1])
        self.assertIn('<summary>Full game log</summary>', folded[2])
        self.assertIn('id="log"', folded[2])
        self.assertIn('id="acts"', HTML)
        self.assertNotIn('id="feed"', HTML)


if __name__ == '__main__':
    unittest.main()
