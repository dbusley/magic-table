"""The viewer page: its pure functions, run by node, and its markup."""

import gzip, json, os, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, 'viewer.html'), encoding='utf-8') as f:
    HTML = f.read()
NODE = shutil.which('node')
sys.path.insert(0, ROOT)
import viewer

TINTS = ('--tint-w', '--tint-u', '--tint-b', '--tint-r', '--tint-g', '--tint-n')
RUN = """
const [name, args] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const f = {frameOf, thought, actions, phaseOf, nextPhase, deckColors, backdrop, counters, notice,
    ownTurns, ending, logLine, commanders, heading};
process.stdout.write(JSON.stringify(f[name](...args)));
"""

# the page's polling, with a stand-in server and page. `answer` is what the next try gets
SERVER_HEAD = """
let G={id:'',frames:[],feed:[],cards:{}},at=0,playing=true,live=true,want='live',busy=false,
    ids=new Set(),lastLife={},held={},draws=0,breaks=false,answer,asked=[],texts=0;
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
    eq([...new Set(asked.map(x=>x[1].signal.ms))],[10000],'the time limit of a try');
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
const side = () => {}, happened = side, phases = side, fit = side, sync = side, hide = side, nice = side;
const status = side;
const [games] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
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


def page_run(code, data):
    r = subprocess.run(
        [NODE, '-e', code],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        encoding='utf-8',
        timeout=30,
    )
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


@unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 007 by hand')
class Page(unittest.TestCase):
    @staticmethod
    def call(name, *args):
        block = re.search(r'(?s)// pure:start\n(.*?)// pure:end', HTML)[1]
        r = subprocess.run(
            [NODE, '-e', block + RUN],
            input=json.dumps([name, args]),
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=30,
        )
        if r.returncode:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)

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
            ('Add To Stack: {p} triggered X targeting [Y (12)]', "{p}'s X triggered -> Y"),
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
            'Life: Life: Ada 20 > 18',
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
        draw = re.search(r'(?s)\n(let held=\{\},drawn=.*?;)\n', HTML)[1]
        draw += re.search(r'(?s)\n(function draw\(\)\{.*?)\nfunction go\(', HTML)[1]
        live, over = game(''), game('Bolt')
        r = subprocess.run(
            [NODE, '-e', block + draw + DRAW],
            input=json.dumps([[live, over, live]]),
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=30,
        )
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

    def test_counters(self):
        self.assertEqual(self.call('counters', ''), '')
        self.assertEqual(self.call('counters', 'LORE'), 'LORE')
        self.assertEqual(self.call('counters', 'P1P1'), '+1/+1')
        self.assertEqual(self.call('counters', ', '.join(['P1P1'] * 15)), '15 +1/+1')
        self.assertEqual(self.call('counters', 'P1P1, P1P1, LORE'), '2 +1/+1, LORE')
        self.assertEqual(
            self.call('counters', 'STUN, P1P1, STUN, M1M1, P1P1, STUN'), '3 STUN, 2 +1/+1, M1M1'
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
                r'setInterval\(\(\)=>\{if\([^)]*\)poll\(\)\},500\)',
            )
        ]
        r = subprocess.run(
            [NODE, '-e', block + SERVER_HEAD + state + code[0] + ''.join(lines) + SERVER],
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=30,
        )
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
        r = subprocess.run(
            [NODE, '-e', block + SERVER_HEAD + state + code[0] + TITLES],
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=30,
        )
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
            + page_line('let held={},drawn=')
            + page_part('function keep(', 'function phases(')
            + page_part('function draw(){', 'function go(')
            + """
let G, at, playing = false, live = false, hands = true, pin, foc, ids, lastLife = {};
const side = () => {}, phases = side, fit = side, sync = side, hide = side, status = side;
const [game, steps] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const seen = steps.map(step => {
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
const want = 'live', games = JSON.parse(require('fs').readFileSync(0, 'utf8'));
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
        # /game still sends the decks and, while a game is on, a label that names them
        self.assertNotRegex(HTML, r'\bG\.(decks|label)\b')
        self.assertIn("el('span','who',p.name),", HTML)
        # only the New game menu has decks, and nothing renames the browser's tab
        self.assertNotRegex(HTML, r'(?<!\bO)\.decks\b')
        self.assertNotIn('document.title', HTML)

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
        folded = re.search(r'(?s)<details([^>]*)>(.*?)</details>', HTML)
        self.assertNotIn('open', folded[1])
        self.assertIn('<summary>Full game log</summary>', folded[2])
        self.assertIn('id="log"', folded[2])
        self.assertIn('id="acts"', HTML)
        self.assertNotIn('id="feed"', HTML)


if __name__ == '__main__':
    unittest.main()
