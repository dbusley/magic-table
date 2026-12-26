"""The test of spec 028, with a stand-in for the model."""

import collections, contextlib, io, json, os, re, shutil, socket, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import formats, play, several

LABELS = ('several', 'hold', 'discard', 'exact', 'blocks', 'single')
ATTACKS = ('several', 'hold')
ASKED = 'You decide: ATTACK with'
NEW = (
    'You decide: ATTACK with. Every creature you list attacks this turn. '
    'You can choose several creatures, all of them or none.'
)
ONCE = ' Each creature can attack only one target.'
CHANGED = (
    (
        'Pick the choice that gives the best chance to win.',
        'Pick the choice or choices that give the best chance to win.',
    ),
    ('"choice": [number]', '"choice": [number, number, ...]'),
    (
        '"choice" is a list of numbers from the menu, which starts at 1.',
        '"choice" is a list of numbers from the menu, which starts at 1. The list can hold one '
        'number or more than one, as many as the question allows.',
    ),
)


def reply_system():
    text = play.SYSTEM
    for old, new in CHANGED:
        text = text.replace(old, new)
    return text


def answer(choice):
    return json.dumps({'reason': 'r', 'choice': choice, 'plan': 'p'})


class Stand:
    """Gives the replies in order, and the last one again after that. Keeps what it was asked."""

    name = 'stand-in'

    def __init__(self, *replies, stop=None, error=play.Lost):
        self.replies, self.stop, self.error, self.asked = replies or ('',), stop, error, []

    def ask(self, messages, temp=0.3):
        if len(self.asked) == self.stop:
            raise self.error('the model server stopped answering')
        self.asked.append((messages, temp))
        return self.reply(messages[1]['content'])

    def reply(self, prompt):
        return self.replies[min(len(self.asked), len(self.replies)) - 1]


def menu_of(prompt):
    """The question's lines of a prompt, how many to choose and how long the menu is."""
    part = prompt.split('\n\n')[-1].split('\n')
    at = next(i for i, l in enumerate(part) if re.match(r'(Choose|What do|Discard) ', l))
    return part, sum(bool(re.match(r'\d+\. ', l)) for l in part[at:])


class Everything(Stand):
    """Attacks with everything, one target for each creature. Otherwise answers 1."""

    def reply(self, prompt):
        first, seen = [], set()
        if ASKED in prompt:
            for number, creature in re.findall(r'(?m)^(\d+)\. (.*?) -> ', prompt.split(ASKED)[1]):
                if creature not in seen:
                    seen.add(creature)
                    first.append(int(number))
        return answer(first or [1])


class Usable(Stand):
    """Answers with as few numbers as the question takes, so every decision needs one reply."""

    def reply(self, prompt):
        n = re.findall(r'(?m)^Choose exactly (\d+)\.$', prompt)
        return answer(list(range(1, int(n[-1]) + 1)) if n else [1])


class Two(Stand):
    """Always answers with two numbers."""

    def reply(self, prompt):
        return answer([1, 2])


def fake_rows(sample, pick=lambda case, fmt: (False, 0)):
    """One answer for every decision of the sample. pick gives counts and the refused replies."""
    rows = []
    for c in sample:
        for fmt in c.prompts:
            counts, bad = pick(c, fmt)
            rows.append(
                {
                    'case': c.name,
                    'format': fmt,
                    'sample': 1,
                    'label': c.label,
                    'mode': c.mode,
                    'counts': counts,
                    'bad': bad,
                    'replies': ['x'] * bad + ['y'],
                    'picks': [1],
                    'seconds': 1.0,
                }
            )
    return rows


class Several(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(several.SAMPLE, encoding='utf-8') as f:
            cls.data = json.load(f)
        cls.cases = several.cases(several.SAMPLE)
        cls.by = {(c.name, c.mode): c for c in cls.cases}
        cls.raw = {c['name']: c for c in cls.data['cases']}

    def setUp(self):
        # no test may reach a server on this computer, whatever the code does
        for target, name in ((play, 'fetch'), (socket, 'create_connection')):
            patch = mock.patch.object(target, name, side_effect=AssertionError('the network'))
            patch.start()
            self.addCleanup(patch.stop)

    def folder(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        return d

    def command(self, model, *args):
        """Runs main with a stand-in. Returns the exit code and what it printed."""
        said = io.StringIO()
        make = mock.Mock(return_value=model)
        self.make = make
        with mock.patch.object(play, 'Model', make):
            with contextlib.redirect_stdout(said):
                try:
                    code = several.main(list(args))
                except SystemExit as e:  # Python prints the text of one and exits with 1
                    said.write(str(e.code))
                    code = 1 if isinstance(e.code, str) else e.code
        self.made = make.call_count
        return code, said.getvalue()

    def test_sample(self):
        self.assertEqual(several.FORMATS, ('today', 'reply', 'attack', 'both'))
        self.assertEqual(several.MODES, ('plain', 'help'))
        self.assertEqual(several.LABELS, LABELS)
        self.assertEqual(several.SAMPLE, os.path.join(ROOT, 'tests', 'prompts', 'several.json'))
        self.assertEqual(len(self.data['cases']), 83)
        self.assertEqual(len(self.raw), 83)
        for case in self.data['cases']:
            self.assertEqual(several.judge(self.data, case), case['label'], case['name'])
        plain = collections.Counter(c.label for c in self.cases if c.mode == 'plain')
        helped = collections.Counter(c.label for c in self.cases if c.mode == 'help')
        self.assertEqual([plain[x] for x in LABELS], [20, 17, 12, 8, 10, 16])
        self.assertEqual([helped[x] for x in LABELS], [20, 17, 0, 0, 10, 6])
        self.assertEqual(len(self.cases), 136)
        for c in self.cases:
            want = several.FORMATS if c.label in ATTACKS else ('today', 'reply')
            self.assertEqual((tuple(c.prompts), tuple(c.menus)), (want, want), c.name)
            self.assertIsInstance(c, formats.Case)
            self.assertEqual(
                (c.creature, c.damage, c.theirs, c._own), (False, False, set(), set())
            )
        # in the order of the file, plain before help
        want = []
        for case in self.data['cases']:
            want.append((case['name'], 'plain'))
            if case['facts']:
                want.append((case['name'], 'help'))
        self.assertEqual([(c.name, c.mode) for c in self.cases], want)

    def judged(self, state, q, opts, facts=(), lo=0, hi=None, cards=(), kind='pick'):
        deck = '4 Test Bear | {G} | Creature | 2/2 | text'
        known = [
            'Test Bear | {G} | Creature | 2/2 | text',
            'Test Bird | {U} | Creature | 1/1 | Flying',
            'Test Elk | {G} | Creature | 3/3 | text',
            'Test Wall | {G} | Creature | 0/4 | text',
        ]
        known += ['Soulstone Sanctuary | no cost | Land | {4}: vigilance', *cards]
        data = {'decks': {'d': deck}, 'cards': {c.split(' | ')[0]: c for c in known}}
        question = dict(kind=kind, q=q, opts=list(opts), lo=lo, hi=len(opts) if hi is None else hi)
        if kind == 'pick':  # as Seat.parse returns one
            question.update(harm=False, good=False, burn=None)
        case = dict(
            name='made 1', deck='d', state=state, events=[], facts=list(facts), seen=[], shown=[]
        )
        return several.judge(data, {**case, 'question': question})

    def attack(
        self,
        attackers,
        theirs='',
        lands='',
        mine='',
        me=20,
        them=20,
        blocked=None,
        extra=(),
        second=False,
        cards=(),
    ):
        """A made-up attack. attackers are "Name P/T", blocked maps a number to the fact's outcome."""
        ids = [f'{a} [mine] id{10 + i}' for i, a in enumerate(attackers)]
        state = (
            f'== Turn 5 (MINE) COMBAT_DECLARE_ATTACKERS | me {me} life, lib 40 '
            f'| them {them} life, hand 3 | pool 0\n'
            f'  THEIRS {{{lands}}}{theirs}\n  MINE {{Mountain=2}} | {" | ".join(ids)}{mine}\n'
            '  MY GY {}\n  THEIR GY {}\n  MY HAND: '
        )
        facts = [
            f'{a} id{10 + i} attacking: {(blocked or {}).get(i, "nothing they have can block it")}'
            for i, a in enumerate(attackers)
        ]
        opts = [f'{x} -> player' for x in ids]
        if second:
            opts += [f'{x} -> Jace Token loyalty 1 [theirs,[LOYALTY]] id99' for x in ids]
        return self.judged(state, 'ATTACK with', opts, facts + list(extra), cards=cards)

    def test_judge(self):
        two = ['Test Bear 2/2', 'Test Elk 3/3']
        elk = ' | Test Elk 10/3 [theirs,tapped] id50'
        # A1, with the limits: half the life, and tapped creatures count
        self.assertEqual(self.attack(two), 'several')
        self.assertEqual(self.attack(two, elk), 'several')
        self.assertIsNone(self.attack(two, elk, me=19))
        self.assertIsNone(self.attack(two[:1]))
        self.assertIsNone(self.attack(two[:1], second=True))  # one creature, two targets
        self.assertEqual(self.attack(two, second=True), 'several')
        self.assertIsNone(self.attack(['Test Bear 2/2', 'Test Wall 0/4']))
        self.assertIsNone(self.attack(two, extra=['Attacking with everything WINS THE GAME.']))
        self.assertIsNone(self.attack(two, extra=['It does 2. THAT WINS THE GAME unless']))
        no_fact = self.judged(
            '== Turn 1 (MINE) C | me 20 life, lib 1 | them 20 life\n  THEIRS {}\n'
            '  MINE {} | Test Bear 2/2 [mine] id1 | Test Elk 3/3 [mine] id2',
            'ATTACK with',
            ['Test Bear 2/2 [mine] id1 -> player', 'Test Elk 3/3 [mine] id2 -> player'],
            ['Test Bear 2/2 id1 attacking: nothing they have can block it'],
        )
        self.assertIsNone(no_fact)
        jace = ' | The Theorist, Jace Beleren loyalty {} [theirs,[LOYALTY x {}]] id60'
        self.assertEqual(self.attack(two, jace.format(5, 5)), 'several')
        self.assertIsNone(self.attack(two, jace.format(6, 6)))
        # a creature land that can block: untapped, with four more untapped lands
        for land in ('Soulstone Sanctuary', 'Restless Reef'):
            self.assertIsNone(self.attack(two, lands=f'Island=4, {land}=1'), land)
            self.assertEqual(self.attack(two, lands=f'Island=3, {land}=1'), 'several', land)
            self.assertEqual(self.attack(two, lands=f'Island=4, {land}(T)=1'), 'several', land)
            self.assertEqual(
                self.attack(two, lands=f'Island=3, Island(T)=2, {land}=1'), 'several', land
            )
        self.assertEqual(self.attack(two, lands='Island=9'), 'several')

        # A2: all attack and it can lose, nobody attacks and it cannot
        dies = {0: 'blocked by Test Elk 4/4: Test Bear dies'}
        both = {0: 'blocked by Test Elk 4/4: both die'}
        foe = ' | Test Elk 4/4 [theirs] id50 | Test Elk 3/3 [theirs] id51'
        # if all attack, only the Wall is at home: it stops the 4 and 3 get through
        wall = ' | Test Wall 0/4 [mine] id30'
        self.assertEqual(self.attack(two, foe, mine=wall, me=3, blocked=both), 'hold')
        self.assertIsNone(self.attack(two, foe, mine=wall, me=4, blocked=both))
        tapped = ' | Test Wall 0/4 [mine,tapped] id30'
        self.assertEqual(self.attack(two, foe, mine=tapped, me=7, blocked=both), 'hold')
        self.assertIsNone(self.attack(two, foe, mine=tapped, me=8, blocked=both))
        # nobody attacks: two stop two of four, and 6 still get through
        many = foe + ' | Test Elk 3/3 [theirs] id52 | Test Elk 3/3 [theirs] id53'
        self.assertEqual(self.attack(two, many, me=7, blocked=both), 'hold')
        self.assertIsNone(self.attack(two, many, me=6, blocked=both))
        # the attackers together must have less power than the opponent has life
        self.assertEqual(self.attack(two, foe, me=4, them=6, blocked=both), 'hold')
        self.assertIsNone(self.attack(two, foe, me=4, them=5, blocked=both))
        # creature lands of the opponent hit back, tapped or not
        for land, power in (('Restless Reef', 4), ('Soulstone Sanctuary', 3)):
            lands = f'{land}(T)=1, {land}=1'
            life = 2 * power
            self.assertEqual(self.attack(two, lands=lands, me=life, blocked=both), 'hold', land)
            self.assertIsNone(self.attack(two, lands=lands, me=life + 1, blocked=both), land)
        # one that is a creature is counted once
        awake = ' | Soulstone Sanctuary 3/3 [theirs] id55'
        self.assertEqual(self.attack(two, awake, me=3, blocked=both), 'hold')
        self.assertIsNone(self.attack(two, awake, me=4, blocked=both))
        # Soulstone Sanctuary has vigilance, so it is at home when all attack
        sanctuary = ['Test Bear 2/2', 'Soulstone Sanctuary 3/3']
        self.assertEqual(self.attack(two, foe, me=7, blocked=both), 'hold')
        self.assertIsNone(self.attack(sanctuary, foe, me=7, blocked=both))
        # a flyer is stopped only by a flyer
        bird = ' | Test Bird 4/4 [theirs] id50'
        self.assertEqual(self.attack(two, bird, me=5, blocked=both), None)
        self.assertEqual(self.attack(two, bird, me=4, mine=wall, blocked=both), None)
        mybird = ' | Test Bird 1/1 [mine] id30'
        flock = bird + ' | Test Bird 3/3 [theirs] id51'
        # nobody attacks: my bird stops the big one, 3 get through. All attack: my bird is at
        # home too, so make it an attacker
        flying = ['Test Bird 1/1', 'Test Bear 2/2']
        self.assertEqual(self.attack(flying, flock, me=7, blocked=both), 'hold')
        self.assertIsNone(self.attack(flying, flock, me=3, blocked=both))
        self.assertIsNone(self.attack(flying, flock, me=8, blocked=both))
        self.assertIsNone(self.attack(two, flock, me=7, mine=mybird, blocked=both))
        # a flying blocker goes to the flyer, and the ground blocker to the other
        mixed = bird + ' | Test Elk 3/3 [theirs] id51'
        self.assertEqual(self.attack(flying, mixed, me=7, blocked=both), 'hold')
        self.assertIsNone(self.attack(flying, mixed, me=8, blocked=both))

        # the table writes a line break in the rules text as a backslash and an n
        owl = ['Test Owl | {U} | Creature | 4/4 | Flash\\nFlying, vigilance']
        hawk = ' | Test Owl 4/4 [theirs] id50'
        self.assertIsNone(self.attack(two, hawk, me=4, blocked=both, cards=owl))
        walks = ['Test Owl | {U} | Creature | 4/4 | Flash\\nVigilance']
        self.assertEqual(self.attack(two, hawk, me=4, blocked=both, cards=walks), 'hold')

        # A3: a blocker would kill an attacker and survive
        big = ' | Test Elk 4/4 [theirs] id50'
        self.assertEqual(self.attack(two, big, them=11, blocked=dies), 'hold')
        self.assertIsNone(self.attack(two, big, them=10, blocked=dies))
        self.assertIsNone(self.attack(two, big, them=11, blocked=both))
        self.assertIsNone(self.attack(two, big, me=0, them=11, blocked=dies))
        later = {
            0: 'blocked by Test Wall 0/4: nothing dies; blocked by Test Elk 4/4: Test Bear dies'
        }
        self.assertEqual(self.attack(two, big, blocked=later), 'hold')
        theirs_dies = {0: 'blocked by Test Elk 4/4: Test Elk dies'}
        self.assertIsNone(self.attack(two, big, blocked=theirs_dies))
        # the same name on both sides: the numbers say whose it is
        mirror = {0: 'blocked by Test Bear 3/3: Test Bear dies'}
        self.assertEqual(self.attack(two, big, blocked=mirror), 'hold')
        mirror = {0: 'blocked by Test Bear 1/1: Test Bear dies'}
        self.assertIsNone(self.attack(two, big, blocked=mirror))

        cards = ['a (Hand) id1', 'b (Hand) id2', 'c (Hand) id3']
        discard = lambda opts, lo, hi, q='DISCARD from x:': self.judged('', q, opts, lo=lo, hi=hi)
        self.assertEqual(discard(cards, 0, 2), 'discard')
        self.assertIsNone(discard(cards[:2], 0, 2))
        self.assertIsNone(discard(cards, 0, 3))
        self.assertIsNone(discard(cards, 1, 2))
        for q in ('DISCARD from x:', 'BOTTOM after mulligan'):
            self.assertEqual(discard(cards, 2, 2, q), 'exact', q)
            self.assertIsNone(discard(cards[:2], 2, 2, q), q)
            self.assertIsNone(discard(cards, 1, 1, q), q)

        a, b = 'Test Bear 2/2 [mine] id1', 'Test Elk 3/3 [mine] id2'
        x, y = 'Test Elk 3/3 [theirs] id8', 'Test Elk 3/3 [theirs] id9'
        blocks = lambda *pairs: self.judged('', 'BLOCKS', [f'{m} blocks {t}' for m, t in pairs])
        self.assertEqual(blocks((a, x), (b, x)), 'blocks')
        self.assertEqual(blocks((a, x), (a, y)), 'blocks')
        self.assertIsNone(blocks((a, x)))

        state = '== Turn 3 (MINE) MAIN2 | me 20 life, lib 1 | them 20 life\n  THEIRS {}\n  MINE {}'
        act = lambda *names: self.judged(
            state, '', [f'cast Test {n} {{G}}  id{n}' for n in names], lo=1, hi=1, kind='act'
        )
        self.assertEqual(act('Bear', 'Elk'), 'single')  # and "end the turn"
        self.assertIsNone(act('Bear'))
        target = lambda n, lo=1, hi=1: self.judged(
            state, 'TARGET for x: y', [f'Test {i} id{i}' for i in range(n)], lo=lo, hi=hi
        )
        self.assertEqual(target(3), 'single')
        self.assertIsNone(target(2))
        self.assertIsNone(target(3, 0, 1))
        self.assertIsNone(self.judged(state, 'CHOOSE x', ['a', 'b', 'c'], lo=1, hi=1))

    def real_seat(self, case, mode):
        """A seat filled the way play.py fills one, written out here."""
        s = play.Seat(0, '', 'Ada', object(), False, True)
        cards = re.findall(r'^(\d+) ([^|\n]+?) \|', self.data['decks'][case['deck']], re.M)
        s.deck = [n for _, n in cards]
        s.decktext = ', '.join(f'{k} {n}' for k, n in cards)
        s.cards = dict(self.data['cards'])
        s.state, s.events = case['state'], case['events']
        s.seen, s.shown = dict.fromkeys(case['seen'], 1), set(case['shown'])
        s.facts = case['facts'] if mode == 'help' else []
        return s

    def test_today(self):
        self.assertEqual(several.system('today'), play.SYSTEM)
        sent = []
        with mock.patch.object(play.Seat, 'send', lambda s, *c: sent.append(c)):
            cases = several.cases(several.SAMPLE)
        self.assertEqual(sent, [])
        for c in cases:
            raw = self.raw[c.name]
            s, p = self.real_seat(raw, c.mode), raw['question']
            m = s.guard(p, s.menu(p))
            self.assertEqual(c.prompts['today'], s.prompt(p, m), f'{c.name} {c.mode}')
            self.assertEqual([cmd for _, cmd in c.menus['today']], [cmd for _, cmd in m])
            self.assertNotIn('Your plan from last time', c.prompts['today'])
            self.assertEqual(
                'Worked out for you' in c.prompts['today'], c.mode == 'help', c.name
            )
            made = several.seat(self.data, raw, c.mode)
            self.assertEqual((made.plan, made.facts), ('', s.facts))
        # a card the file does not have is not asked of a table
        data = {**self.data, 'cards': {}}
        with self.assertRaisesRegex(ValueError, 'asks the table'):
            made = several.seat(data, self.raw['20261224-153445-5-56871 25'], 'plain')
            made.card('Rockface Cliff')

    def test_reply(self):
        for old, _ in CHANGED:
            self.assertEqual(play.SYSTEM.count(old), 1, old)
        self.assertNotEqual(reply_system(), play.SYSTEM)
        for fmt, want in zip(
            several.FORMATS, (play.SYSTEM, reply_system(), play.SYSTEM, reply_system())
        ):
            self.assertEqual(several.system(fmt), want, fmt)
        for old, _ in CHANGED:
            with mock.patch.object(play, 'SYSTEM', play.SYSTEM.replace(old, 'gone')):
                with self.assertRaisesRegex(ValueError, re.escape(old)):
                    several.system('reply')
            with mock.patch.object(play, 'SYSTEM', play.SYSTEM + old):
                with self.assertRaisesRegex(ValueError, re.escape(old)):
                    several.system('both')
        # the model gets the message of the format, in every try
        model = Stand('?')
        code, _ = self.command(model, '--samples', '1')
        self.assertEqual(code, 0)
        at = 0
        for fmt in several.FORMATS:
            for c in (c for c in self.cases if fmt in c.prompts):
                for attempt in range(3):
                    messages, temp = model.asked[at]
                    at += 1
                    self.assertEqual(temp, 0.3)
                    self.assertEqual(
                        messages[:2],
                        [
                            {'role': 'system', 'content': several.system(fmt)},
                            {'role': 'user', 'content': c.prompts[fmt]},
                        ],
                    )
                    self.assertEqual(len(messages), 4 if attempt else 2)
        self.assertEqual(at, len(model.asked))

    def test_attack(self):
        twice = 0
        for c in self.cases:
            if c.label not in ATTACKS:
                continue
            today = c.prompts['today']
            creatures = [label.split(' -> ')[0] for label, _ in c.menus['today']]
            more = len(set(creatures)) < len(creatures)
            twice += more
            self.assertEqual(today.count(ASKED + '\nChoose from 0 to '), 1, c.name)
            want = today.replace(ASKED + '\n', NEW + (ONCE if more else '') + '\n')
            self.assertEqual(c.prompts['attack'], want, c.name)
            self.assertEqual(c.prompts['both'], want, c.name)
            self.assertEqual(c.prompts['reply'], today, c.name)
            for fmt in several.FORMATS:
                self.assertEqual(c.menus[fmt], c.menus['today'])
        self.assertGreater(twice, 0)
        self.assertLess(twice, 74)
        menu = [('A id1 -> opponent', '#0'), ('B id2 -> opponent', '#1')]
        prompt = f'Board\n\n{ASKED}\nChoose from 0 to 2 (use [] for none).\n1. A'
        self.assertEqual(
            several.attack_question(prompt, menu),
            prompt.replace(ASKED, NEW),
        )
        self.assertEqual(
            several.attack_question(prompt, menu + [('A id1 -> Jace id9', '#2')]),
            prompt.replace(ASKED, NEW + ONCE),
        )
        for text in ('Board', prompt + '\n' + prompt, prompt.replace(ASKED, ASKED + ' care')):
            with self.assertRaisesRegex(ValueError, ASKED):
                several.attack_question(text, menu)

    def row(self, case, fmt, *replies):
        row = formats.run(Stand(*replies), case, fmt)
        return several.counts(case, {**row, 'label': case.label, 'mode': case.mode})

    def one(self, label, lines=None):
        return next(
            c
            for c in self.cases
            if c.label == label and (lines is None or len(c.menus['today']) == lines)
        )

    def test_counts(self):
        c = self.one('several', 2)
        self.assertIs(self.row(c, 'today', answer([1, 2])), True)
        self.assertIs(self.row(c, 'reply', answer([2])), False)
        self.assertIs(self.row(c, 'today', answer([])), False)
        self.assertIs(self.row(c, 'today', answer([1, 1])), False)
        self.assertIs(self.row(c, 'today', '?'), False)
        self.assertIs(self.row(c, 'today', '?', answer([1, 2])), True)
        c = self.one('hold', 2)
        self.assertIs(self.row(c, 'today', answer([2, 1])), True)
        self.assertIs(self.row(c, 'attack', answer([1])), False)
        self.assertIs(self.row(c, 'today', answer([])), False)
        self.assertIs(self.row(c, 'today', '?'), True)
        # each creature can also attack a planeswalker
        c = self.by['20261224-180645-19-52077 47', 'plain']
        self.assertEqual(len(c.menus['today']), 4)
        self.assertIs(self.row(c, 'both', answer([1, 3])), True)
        self.assertIs(self.row(c, 'today', answer([2, 3])), True)
        self.assertIs(self.row(c, 'today', answer([2])), False)
        self.assertIs(self.row(c, 'today', answer([1, 2]), answer([4])), False)
        c = self.one('discard')
        self.assertIs(self.row(c, 'today', answer([1, 2])), True)
        self.assertIs(self.row(c, 'reply', answer([2])), False)
        self.assertIs(self.row(c, 'today', answer([1, 1])), False)
        self.assertIs(self.row(c, 'today', answer([])), False)
        self.assertIs(self.row(c, 'today', '?'), False)
        for label in ('exact', 'blocks'):
            c = self.one(label)
            good = answer([1, 2]) if label == 'exact' else answer([1])
            if label == 'exact' and c.question['lo'] != 2:
                good = answer(list(range(1, c.question['lo'] + 1)))
            self.assertIs(self.row(c, 'today', good), False, label)
            self.assertIs(self.row(c, 'today', '?', good), True, label)
            self.assertIs(self.row(c, 'today', '?'), True, label)
        c = self.one('single')
        self.assertIs(self.row(c, 'today', answer([1])), False)
        self.assertIs(self.row(c, 'today', answer([1, 1])), False)
        self.assertIs(self.row(c, 'today', answer([1, 2]), answer([1])), True)
        self.assertIs(self.row(c, 'today', answer([1]) + ' ', answer([1, 2])), False)
        self.assertIs(self.row(c, 'today', '?', answer([1, 2])), False)  # no numbers in it
        self.assertIs(self.row(c, 'today', answer([9, 9])), False)
        self.assertIs(self.row(c, 'today', '?'), False)

    def marks(self, counted, bad=None):
        """A run where counted[(label, mode, fmt)] cases count, and bad[(mode, fmt)] replies were refused."""
        order = {}
        for c in self.cases:
            order.setdefault((c.label, c.mode), []).append(c.name)

        def stand(name, label, mode, fmt):
            """Whether this case counts. A case with no help answers for both modes."""
            names = order[label, mode]
            # the cases asked in this mode alone are counted first in plain, last in help
            alone = [n for n in order[label, 'plain'] if (n, 'help') not in self.by]
            both = order.get((label, 'help'), [])
            wanted = counted.get((label, mode, fmt), 0)
            if mode == 'help':
                shared = sum(stand_of[label, 'plain', fmt, n] for n in alone)
                return both.index(name) < wanted - shared
            return (alone + both).index(name) < wanted

        stand_of = {}
        for mode in several.MODES:
            for c in (c for c in self.cases if c.mode == mode):
                for fmt in c.prompts:
                    stand_of[c.label, mode, fmt, c.name] = stand(c.name, c.label, mode, fmt)
        left = dict(bad or {})

        def pick(c, fmt):
            refused = int(left.get((c.mode, fmt), 0) > 0 and c.label == 'several')
            if refused:
                left[c.mode, fmt] -= 1
            return stand_of[c.label, c.mode, fmt, c.name], refused

        said = several.report(fake_rows(self.cases, pick))
        found = dict(
            re.findall(r'(?m)^(P\d \w+, \w+): .*: (passed|failed|cannot be judged)$', said)
        )
        self.assertEqual(len(found), 30, said)
        verdicts = dict(re.findall(r'(?m)^(reply|attack|both): (passes|does not pass)$', said))
        self.assertEqual(len(verdicts), 3, said)
        return found, verdicts

    def passing(self, **changes):
        """Counts that pass every mark at its limit."""
        counted = {}
        for mode in several.MODES:
            for fmt in several.FORMATS:
                today = fmt == 'today'
                counted['several', mode, fmt] = 2 if today else 10
                counted['hold', mode, fmt] = 4
                counted['single', mode, fmt] = 0 if today else 1
                counted['blocks', mode, fmt] = 0 if today else 1
        return counted

    def test_marks(self):
        self.labelled = {(c.label, c.mode) for c in self.cases}
        found, verdicts = self.marks(self.passing())
        self.assertEqual(set(found.values()), {'passed'}, found)
        self.assertEqual(set(verdicts.values()), {'passes'})

        def one(mode, mark, changes, bad=None, fmt='reply', result='failed'):
            counted = self.passing()
            for (label, which), n in changes.items():
                counted[label, mode, which] = n
                if (label, 'help') not in self.labelled:
                    counted[label, 'plain', which] = n
            found, verdicts = self.marks(counted, bad)
            self.assertEqual(found[f'{mark} {fmt}, {mode}'], result, found)
            self.assertEqual(verdicts[fmt], 'passes' if result == 'passed' else 'does not pass')

        for mode in several.MODES:
            one(mode, 'P1', {('several', 'reply'): 9, ('several', 'today'): 1})
            one(mode, 'P1', {('several', 'today'): 3})  # only 7 more than today
            most = {('several', 'today'): 12, ('several', 'reply'): 20}
            one(mode, 'P1', most, result='passed')
            most['several', 'today'] = 13
            one(mode, 'P1', most, result='cannot be judged')
            one(mode, 'P2', {('hold', 'attack'): 5}, fmt='attack')
            one(mode, 'P3', {('single', 'reply'): 2})
            one(mode, 'P4', {('blocks', 'reply'): 2})
            one(mode, 'P4', {('blocks', 'reply'): 1, ('exact', 'reply'): 1})
            one(mode, 'P4', {('exact', 'today'): 3, ('exact', 'reply'): 3}, result='passed')
        # P1 and P2 of one mode leave the other as it was
        counted = self.passing()
        counted['several', 'help', 'both'] = 9
        found, verdicts = self.marks(counted)
        self.assertEqual((found['P1 both, plain'], found['P1 both, help']), ('passed', 'failed'))
        self.assertEqual(verdicts['both'], 'does not pass')

        # P5: 3 points is allowed and anything over it is not. A column of one mode has 83
        # answers, and every refused one adds a reply.
        def share(today, other):
            rows = []
            for c in self.cases:
                for fmt in c.prompts:
                    rows.append({**fake_rows([c])[0], 'format': fmt})
            names = [c.name for c in self.cases if c.label == 'several' and c.mode == 'plain']
            for fmt, (bad, replies) in (('today', today), ('reply', other)):
                mine = [r for r in rows if r['format'] == fmt and r['mode'] == 'plain']
                extra = replies - len(mine)
                first = next(r for r in mine if r['case'] in names)
                first['replies'] = ['x'] * (extra + 1)
                first['bad'] = bad
            said = several.report(rows)
            return re.search(r'(?m)^P5 reply, plain: .*: (\w+)$', said)[1]

        self.assertEqual(share((0, 100), (3, 100)), 'passed')
        self.assertEqual(share((2, 100), (5, 100)), 'passed')
        self.assertEqual(share((0, 1000), (31, 1000)), 'failed')
        self.assertEqual(share((0, 100), (4, 100)), 'failed')

    def test_no_cheap_pass(self):
        for model, mark in ((Everything(), 'P2'), (Two(), 'P3')):
            code, said = self.command(model, '--samples', '1')
            self.assertEqual(code, 0)
            found = re.findall(rf'(?m)^{mark} \w+, \w+: .*: (\w+)$', said)
            self.assertEqual(found, ['failed'] * 6, said)
            self.assertEqual(
                re.findall(r'(?m)^\w+: (passes|does not pass)$', said), ['does not pass'] * 3
            )

    def tables(self, said):
        """The cells of both tables, by title and line."""
        found = {}
        for title in ('Plain', 'Help'):
            block = said.split(f'{title}\n', 1)[1].split('\n\n')[0].split('\n')
            self.assertEqual(block[0].split(), list(several.FORMATS))
            found[title] = {
                re.split(r'\s{2,}', l)[0]: re.split(r'\s{2,}', l)[1:] for l in block[1:]
            }
        return found

    def test_report(self):
        rows = []

        def add(name, mode, fmt, *replies, seconds=1.0):
            c = self.by[name, mode]
            row = formats.run(Stand(*replies), c, fmt)
            row = {**row, 'label': c.label, 'mode': mode, 'sample': 1, 'seconds': seconds}
            rows.append({**row, 'counts': several.counts(c, row)})

        hold, sev = '20261224-173223-8-50767 12', '20261224-153445-5-56871 25'
        single, discard = '20261224-152502-1-52261 3', self.one('discard').name
        exact, blocks = self.one('exact').name, self.one('blocks').name
        add(sev, 'plain', 'today', answer([1, 2]), seconds=2.0)
        add(sev, 'plain', 'today', answer([1]), seconds=4.0)
        add(sev, 'plain', 'today', answer([1]), seconds=6.0)
        add(hold, 'plain', 'today', answer([]))
        add(discard, 'plain', 'today', '?', answer([1, 2]))
        add(discard, 'plain', 'reply', answer([1]))
        add(single, 'plain', 'reply', answer([1, 2]), answer([1]), seconds=9.0)
        add(exact, 'plain', 'today', '?')
        add(blocks, 'help', 'today', answer([1]), seconds=3.0)
        said = several.report(rows)
        tables = self.tables(said)
        names = ['Decisions', 'Unusable replies', 'No usable answer after three tries']
        for line in (
            'Sent two or more',
            'Sent everything',
            'Discarded two',
            'First reply not usable, exact',
            'First reply not usable, blocks',
            'First reply had several numbers',
        ):
            names += [f'{line}: answers', f'{line}: cases']
        names += ['several: sent everything', 'hold: sent nothing']
        names += ['Longest prompt in characters', 'Seconds per decision']
        for title in tables:
            self.assertEqual(list(tables[title]), names)
        cell = lambda title, line: tables[title][line]
        no = '-'
        self.assertEqual(cell('Plain', 'Decisions'), ['4', '2', '0', '0'])
        self.assertEqual(cell('Help', 'Decisions'), ['1', '0', '0', '0'])
        # the factless ones answer in help too, and in attack and both
        self.assertEqual(
            cell('Help', 'Discarded two: answers'),
            ['1 of 1 (100%)', '0 of 1 (0%)', '1 of 1 (100%)', '0 of 1 (0%)'],
        )
        self.assertEqual(
            cell('Plain', 'Discarded two: cases'), cell('Help', 'Discarded two: cases')
        )
        self.assertEqual(
            cell('Help', 'First reply had several numbers: answers'),
            [no, '1 of 1 (100%)', no, '1 of 1 (100%)'],
        )
        # but an answer with facts or for an attack stands for nothing else
        self.assertEqual(cell('Plain', 'Sent two or more: answers'), ['1 of 3 (33%)', no, no, no])
        self.assertEqual(cell('Plain', 'Sent two or more: cases'), ['0 of 1 (0%)', no, no, no])
        self.assertEqual(cell('Help', 'Sent two or more: answers'), [no, no, no, no])
        self.assertEqual(cell('Plain', 'First reply not usable, blocks: answers'), [no, no, no, no])
        self.assertEqual(
            cell('Help', 'First reply not usable, blocks: answers'),
            ['0 of 1 (0%)', no, '0 of 1 (0%)', no],
        )
        self.assertEqual(cell('Plain', 'Sent everything: cases'), ['0 of 1 (0%)', no, no, no])
        self.assertEqual(cell('Plain', 'several: sent everything'), ['1 of 3 (33%)', no, no, no])
        self.assertEqual(cell('Plain', 'hold: sent nothing'), ['1 of 1 (100%)', no, no, no])
        self.assertEqual(
            cell('Plain', 'No usable answer after three tries'),
            ['1 of 6 (17%)', '0 of 2 (0%)', '1 of 2 (50%)', '0 of 2 (0%)'],
        )
        self.assertEqual(
            cell('Plain', 'Unusable replies'),
            ['4 of 9 (44%)', '1 of 3 (33%)', '4 of 5 (80%)', '1 of 3 (33%)'],
        )
        self.assertEqual(cell('Plain', 'Seconds per decision'), ['2.5', '5.0', no, no])
        self.assertEqual(cell('Help', 'Seconds per decision'), ['3.0', no, no, no])
        size = lambda name, mode, fmt: len(self.by[name, mode].prompts[fmt])
        longest = str(max(size(discard, 'plain', 'reply'), size(single, 'plain', 'reply')))
        self.assertEqual(cell('Plain', 'Longest prompt in characters')[3], longest)
        self.assertEqual(cell('Help', 'Longest prompt in characters')[3], longest)
        self.assertEqual(
            said.split('\n')[-2:],
            [
                'This counts choices. It does not show whether more games are won.',
                'Where a prompt is the same in two formats or modes, it was asked once and counted in both.',
            ],
        )
        self.assertNotRegex(said, r'(?m)^P\d ')  # most decisions have no answer
        # a case counts when more than half of its answers do
        del rows[:]
        add(sev, 'plain', 'today', answer([1, 2]))
        add(sev, 'plain', 'today', answer([1]))
        cases = lambda: self.tables(several.report(rows))['Plain']['Sent two or more: cases']
        self.assertEqual(cases()[0], '0 of 1 (0%)')
        add(sev, 'plain', 'today', answer([2, 1]))
        self.assertEqual(cases()[0], '1 of 1 (100%)')
        # no usable answer is not the same as attacking with nothing
        add(hold, 'plain', 'today', '?')
        add(hold, 'plain', 'today', answer([]))
        nothing = self.tables(several.report(rows))['Plain']['hold: sent nothing']
        self.assertEqual(nothing[0], '1 of 2 (50%)')
        # and with an answer for each there is a line for each mark, format and mode
        full = several.report(fake_rows(self.cases))
        want = [
            f'P{n} {f}, {m}'
            for f in several.FORMATS[1:]
            for m in several.MODES
            for n in range(1, 6)
        ]
        self.assertEqual(re.findall(r'(?m)^(P\d \w+, \w+): ', full), want)
        self.assertEqual(self.tables(full)['Help']['Decisions'], ['53', '53', '37', '37'])
        self.assertEqual(self.tables(full)['Plain']['Decisions'], ['83', '83', '37', '37'])
        self.assertEqual(self.tables(full)['Help']['Unusable replies'], ['0 of 83 (0%)'] * 4)

    def test_order(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        code, said = self.command(
            Usable(), '--url', 'http://stand-in', '--model', 'some', '--out', out
        )
        self.assertEqual(code, 0)
        self.make.assert_called_once_with('http://stand-in', 'some', 16384, 3000)
        with open(out, encoding='utf-8') as f:
            rows = [json.loads(line) for line in f]
        self.assertEqual(len(rows), 2100)
        self.assertEqual({(r['reason'], r['plan']) for r in rows}, {('r', 'p')})
        sizes = {'today': 136, 'reply': 136, 'attack': 74, 'both': 74}
        at = 0
        for sample in range(1, 6):
            for i in range(4):
                fmt = several.FORMATS[(sample - 1 + i) % 4]
                block = rows[at : at + sizes[fmt]]
                at += sizes[fmt]
                self.assertEqual({(r['format'], r['sample']) for r in block}, {(fmt, sample)})
                self.assertEqual(
                    [(r['case'], r['mode']) for r in block],
                    [(c.name, c.mode) for c in self.cases if fmt in c.prompts],
                )
        self.assertEqual(at, len(rows))
        self.assertEqual(
            list(rows[0]),
            'case format sample label mode replies bad picks command reason plan strays theirs '
            'own_side ended seconds counts'.split(),
        )
        self.assertIn('Model: stand-in\nSamples: 5\n', said)
        self.assertIn('stand-in: 2100 answers to collect.', said)
        self.assertEqual(len(re.findall(r'(?m)^sample \d of 5, ', said)), 20)
        self.assertNotIn('Unfinished', said)
        self.assertEqual(len(re.findall(r'(?m)^(reply|attack|both): ', said)), 3)

    def test_errors(self):
        folder = self.folder()
        out = os.path.join(folder, 'out.jsonl')
        # also after a whole sample, when every decision has its answer
        for error, stop in ((play.Lost, 50), (KeyboardInterrupt, 50), (play.Lost, 420)):
            model = Usable(stop=stop, error=error)
            code, said = self.command(model, '--samples', '2', '--out', out)
            self.assertEqual(code, 1)
            with open(out, encoding='utf-8') as f:
                done = len(f.readlines())
            os.remove(out)
            self.assertEqual(done, stop)
            self.assertIn(f'Unfinished: {done} of 840 answers.', said)
            self.assertLess(said.index('Unfinished'), said.index('Unusable replies'))
            self.assertIn('This counts choices.', said)
            self.assertNotRegex(said, r'(?m)^(P\d |(reply|attack|both): )')

        # each line is in the file before the next decision is asked, so a killed run keeps it
        written = []

        class Reads(Usable):
            def reply(self, prompt):
                with open(out, encoding='utf-8') as f:
                    written.append(len(f.readlines()))
                return super().reply(prompt)

        self.command(Reads(stop=5), '--out', out)
        self.assertEqual(written, [0, 1, 2, 3, 4])
        os.remove(out)

        with open(out, 'w', encoding='utf-8') as f:
            f.write('mine')
        nowhere = os.path.join(folder, 'missing', 'out.jsonl')
        for args in (('--out', out), ('--out', nowhere), ('--samples', '0')):
            code, said = self.command(Stand(), *args)
            self.assertEqual((code, self.made), (1, 0))
            self.assertEqual(len(said.splitlines()), 1)
        with open(out, encoding='utf-8') as f:
            self.assertEqual(f.read(), 'mine')
        os.remove(out)

        def stops(text):
            code, said = self.command(Stand(), '--out', out)
            self.assertEqual((code, self.made), (1, 0), said)
            self.assertIn(text, said)
            self.assertEqual(len(said.splitlines()), 1)
            self.assertFalse(os.path.exists(out))

        path = os.path.join(folder, 'sample.json')

        def sample(text):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)

        with mock.patch.object(several, 'SAMPLE', path):
            stops('sample.json')  # missing
            sample('{"cases": [')
            stops('sample.json')
            sample('{"cases": [{"name": "x 1"}]}')
            stops('x 1')
            data = json.loads(json.dumps(self.data))
            data['cases'][3]['label'] = 'hold'
            sample(json.dumps(data))
            stops(data['cases'][3]['name'])
            data = json.loads(json.dumps(self.data))
            del data['cards']['Restless Reef']
            sample(json.dumps(data))
            stops('asks the table for "card Restless Reef"')
        with mock.patch.object(play, 'SYSTEM', play.SYSTEM.replace('[number]', '[n]')):
            stops('"choice": [number]')
        real = play.Seat.prompt
        changed = lambda s, p, m: real(s, p, m).replace(ASKED, 'Attack?')
        with mock.patch.object(play.Seat, 'prompt', changed):
            stops(ASKED)
        # a run that got no answer leaves no empty file in the way of the next one
        self.assertEqual(self.command(Stand(stop=0), '--out', out)[0], 1)
        self.assertFalse(os.path.exists(out))

    def test_no_private_text(self):
        with open(several.SAMPLE, encoding='utf-8') as f:
            text = f.read()
        found = re.search(
            r'/Users/|/home/|[A-Z]:\\|~/|://|www\.|\b[0-9a-f]{16,}\b|\bsk-|@\w+\.\w', text
        )
        self.assertIsNone(found, found and found[0])


if __name__ == '__main__':
    unittest.main()
