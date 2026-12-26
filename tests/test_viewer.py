"""The viewer page: its pure functions, run by node, and its markup."""

import json, os, re, shutil, subprocess, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, 'viewer.html'), encoding='utf-8') as f:
    HTML = f.read()
NODE = shutil.which('node')
TINTS = ('--tint-w', '--tint-u', '--tint-b', '--tint-r', '--tint-g', '--tint-n')
RUN = """
const [name, args] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const f = {frameOf, thought, actions, phaseOf, nextPhase, deckColors, backdrop, counters};
process.stdout.write(JSON.stringify(f[name](...args)));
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
    return Page.call(
        'actions', frames, list(feed), {c: {} for c in cards}, max(len(frames) - 1, 0)
    )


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
const [games] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(games.map(game => {
  G = game; draw(); return ['.me', '.them'].map(q => $(q).style.background);
})));
"""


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

    def test_counters(self):
        self.assertEqual(self.call('counters', ''), '')
        self.assertEqual(self.call('counters', 'LORE'), 'LORE')
        self.assertEqual(self.call('counters', 'P1P1'), '+1/+1')
        self.assertEqual(self.call('counters', ', '.join(['P1P1'] * 15)), '15 +1/+1')
        self.assertEqual(self.call('counters', 'P1P1, P1P1, LORE'), '2 +1/+1, LORE')
        self.assertEqual(
            self.call('counters', 'STUN, P1P1, STUN, M1M1, P1P1, STUN'), '3 STUN, 2 +1/+1, M1M1'
        )


class Source(unittest.TestCase):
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
