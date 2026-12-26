"""The question formats of spec 012, with a stand-in for the model."""

import contextlib, dataclasses, io, json, os, re, shutil, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import formats, play, prompts

DAMAGE, OTHERS = 17, 28


class Stand:
    """Gives the replies in order, and the last one again after that. Keeps what it was asked."""

    name = 'stand-in'

    def __init__(self, *replies, stop=None, error=play.Lost):
        self.replies, self.stop, self.error, self.asked = replies, stop, error, []

    def ask(self, messages, temp=0.3):
        if len(self.asked) == self.stop:
            raise self.error('the model server stopped answering')
        self.asked.append((messages, temp))
        return self.replies[min(len(self.asked), len(self.replies)) - 1] if self.replies else ''


class Follows(Stand):
    """Always answers 1."""

    def ask(self, messages, temp=0.3):
        super().ask(messages, temp)
        return answer([1])


def answer(choice, reason='r', plan='p'):
    return json.dumps({'reason': reason, 'choice': choice, 'plan': plan})


def listed(prompt):
    """The rules lines of a prompt, by the heading they stand under."""
    lists = {}
    for part in prompt.split('\n\n'):
        if part.startswith('Rules text'):
            heading, *lines = part.split('\n')
            lists[heading] = lines
    return lists


def names(lines):
    return {line.split(' | ')[0] for line in lines}


def outside_rules(prompt):
    return [part for part in prompt.split('\n\n') if not part.startswith('Rules text')]


MINE = 'Rules text of your cards (name | cost | type | power/toughness | text):'
THEIRS = 'Rules text of cards your opponent has shown (name | cost | type | power/toughness | text):'


class Seen(prompts.Replay):
    """What the transcript had shown when each decision came, and the cards in play."""

    def __init__(self, text):
        super().__init__(text, False)
        self.shown, self.ruled = {}, {}

    def decide(self, p, m):
        upto = self.game.first + ''.join(t for _, t in self.game.moves[: self.moved])
        self.shown[len(self.parts) + 1] = upto.split('\n')
        lines = (self.seat.card(n) for n in self.seat.names_in_play())
        self.ruled[len(self.parts) + 1] = [c for c in lines if c]
        return super().decide(p, m)


def seat(cards=(), deck=(), state='', events=()):
    """A seat of Ada's with these cards looked up, so it needs no table."""
    s = play.Seat(0, '', 'Ada', object(), False, False)
    s.cards = {c.split(' | ')[0]: c for c in cards}
    s.deck, s.decktext, s.state, s.events = list(deck), '', state, list(events)
    return s


class Formats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = formats.cases(prompts.FOLDER)
        cls.by = {c.name: c for c in cls.cases}
        cls.seen = {}
        for game in formats.SAMPLE:
            cls.seen[game] = Seen(prompts.read(os.path.join(prompts.FOLDER, game + '.txt')))
            cls.seen[game].run()

    def labels(self, name, fmt):
        return [label for label, _ in self.by[name].menus[fmt]]

    def folder(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        return d

    def command(self, model, *args):
        """Runs main with a stand-in. Returns the exit code and what it printed."""
        said = io.StringIO()
        with mock.patch.object(play, 'Model', lambda *a: model):
            with contextlib.redirect_stdout(said):
                try:
                    code = formats.main(list(args))
                except SystemExit as e:  # Python prints the text of one and exits with 1
                    said.write(str(e.code))
                    code = 1 if isinstance(e.code, str) else e.code
        return code, said.getvalue()

    def test_sample(self):
        want = [f'{name} {n}' for name, numbers in formats.SAMPLE.items() for n in numbers]
        self.assertEqual([c.name for c in self.cases], want)
        self.assertEqual(len(want), 45)
        self.assertEqual(sum(c.damage for c in self.cases), DAMAGE)
        self.assertEqual(sum(c.creature for c in self.cases), 20)
        for c in self.cases:
            want_formats = {'today', 'owners', 'all'}
            if c.damage:
                want_formats |= {'targets', 'question'}
            self.assertEqual(set(c.menus), want_formats, c.name)
            self.assertEqual(set(c.prompts), want_formats, c.name)
        text = prompts.read(os.path.join(prompts.FOLDER, 'red-long.plain.txt'))
        automatic = int(re.search(r'=== (\d+)\nmenu:\n(?:\d.*\n)+asked: no', text)[1])
        for number in (automatic, 17000):
            with mock.patch.object(formats, 'SAMPLE', {'red-long': (number,)}):
                with self.assertRaisesRegex(
                    ValueError, f'^red-long {number} is not a decision the model is asked$'
                ):
                    formats.cases(prompts.FOLDER)

    def test_today_is_todays_prompt(self):
        for c in self.cases:
            name, number = c.name.split()
            text = prompts.read(os.path.join(prompts.FOLDER, name + '.plain.txt'))
            part = re.search(rf'(?ms)^=== {number}\n(.*?)\n\n=== ', text)[1]
            saved = part.split('\nprompt:\n', 1)[1]
            saved = re.sub(r'(?m)^Your plan from last time: plan \d+\n\n', '', saved)
            self.assertEqual(c.prompts['today'], saved, c.name)

    def test_targets(self):
        want = [
            ('deal 1 damage to your opponent', '#1'),
            (
                "deal 1 damage to the opponent's The Theorist, Jace Beleren loyalty 4 "
                "[opponent's,[LOYALTY x 4]] id109",
                '#5',
            ),
            (
                "deal 1 damage to the opponent's Illusion Token 1/1 [opponent's,sick] id137",
                '#6',
            ),
            ('deal 1 damage to yourself', '#0'),
            ('deal 1 damage to your own Hired Claw 2/3 [yours,[P1P1]] id18', '#2'),
            ('deal 1 damage to your own Stingcaster Mage 2/1 [yours] id55', '#3'),
            ('deal 1 damage to your own Fanatical Firebrand 1/1 [yours] id14', '#4'),
        ]
        c = self.by['red-lantern 43']
        self.assertEqual(c.menus['targets'], want)
        shown = '\n'.join(f'{i}. {label}' for i, (label, _) in enumerate(want, 1))
        before, mark, _ = c.prompts['today'].partition('Choose exactly 1.\n')
        self.assertEqual(c.prompts['targets'], before + mark + shown)
        # Plasma Bolt has two amounts, and the engine says which one counts
        self.assertIn('deal 2 damage to yourself', self.labels('red-mirror 22', 'targets'))

        # the menu in the table's words, as the pilot holds it
        text = prompts.read(os.path.join(prompts.FOLDER, 'red-lantern.plain.txt'))
        menu = re.search(r'=== 43\nmenu:\n((?:\d.*\n)+)', text)[1]
        raw = re.findall(r'(?m)^\d+\. (.*) => (.*)$', menu)
        raw.sort(key=lambda option: option[1])  # the saved menu is ordered, the table's is not
        s, p = seat(), c.question

        def full(m):
            return [(s.spell(p, label), cmd) for label, cmd in s.order(p, m)]

        once = full(raw)
        self.assertEqual([(s.you(label), cmd) for label, cmd in once], want)
        self.assertEqual(full(once), once)
        self.assertEqual(s.order(p, once), once)
        for label, _ in once:
            self.assertEqual(s.spell(p, label), label)
        # nothing changes where the amount may be divided, or nothing is harmed
        for other in (
            {**p, 'hi': 2},
            {**p, 'lo': 0, 'hi': 1},
            {**p, 'harm': False},
            {**p, 'burn': None},
        ):
            self.assertEqual(s.order(other, raw), raw)
            spelled = [s.spell(other, label) for label, _ in raw]
            self.assertEqual(spelled, [label for label, _ in raw])
        self.assertEqual(s.spell(p, 'end the turn'), 'end the turn')

    def test_question(self):
        for name, line in (
            ('red-lantern 21', 'You already cast Burst Lightning. Who takes the 2 damage?'),
            ('red-long 17', 'You already used Fanatical Firebrand. Who takes the 1 damage?'),
        ):
            c = self.by[name]
            self.assertEqual(c.prompts['question'], c.prompts['today'])
            self.assertIn(line + '\nChoose exactly 1.\n1. ', c.prompts['question'])
            self.assertNotIn('You decide: TARGET', c.prompts['question'])
            self.assertEqual(c.menus['question'], c.menus['today'])
        p = self.by['red-lantern 21'].question
        card = 'Burst Lightning | {R} | Instant | text'
        m = [('Ben', '#1'), ('Ada', '#0')]
        self.assertIsNotNone(seat([card]).ask_who(p, m))
        self.assertIsNone(seat([card]).ask_who({**p, 'hi': 2}, m))
        self.assertIsNone(seat([card]).ask_who({**p, 'lo': 0, 'hi': 1}, m))
        s = seat()
        s.cards['Burst Lightning'] = ''
        self.assertIsNone(s.ask_who(p, m))
        sorcery = seat(['Burst Lightning | {R} | Sorcery | text'])
        self.assertEqual(
            sorcery.ask_who(p, m),
            'You already cast Burst Lightning. Who takes the 2 damage?',
        )
        # only the type line says what is a spell, not the card's text
        text = 'Instant and Sorcery spells you cast cost {1} less.'
        creature = seat([f'Burst Lightning | {{R}} | Creature - Goblin | 1/1 | {text}'])
        self.assertEqual(
            creature.ask_who(p, m),
            'You already used Burst Lightning. Who takes the 2 damage?',
        )

    def test_amount(self):
        # the engine's BURN line says how much, not the card's text, which says 2 here
        p = self.by['red-lantern 21'].question
        self.assertIn('deals 2 damage', p['q'])
        s = seat(['Burst Lightning | {R} | Instant | text'])
        for amount in (4, 12):
            q = {**p, 'burn': [amount, 0, 20]}
            full = [(s.spell(q, label), cmd) for label, cmd in (('Ada', '#0'), ('Ben', '#1'))]
            self.assertEqual(
                full,
                [
                    (f'deal {amount} damage to yourself', '#0'),
                    (f'deal {amount} damage to your opponent', '#1'),
                ],
            )
            self.assertEqual(s.order(q, full), full[::-1])
            self.assertEqual(s.spell(q, full[0][0]), full[0][0])
            self.assertEqual(
                s.ask_who(q, full),
                f'You already cast Burst Lightning. Who takes the {amount} damage?',
            )

    def test_owners(self):
        both = 0
        for c in self.cases:
            game, number = c.name.split()
            rules = self.seen[game].ruled[int(number)]
            lists = listed(c.prompts['owners'])
            self.assertLessEqual(set(lists), {MINE, THEIRS}, c.name)
            mine, theirs = lists.get(MINE, []), lists.get(THEIRS, [])
            self.assertEqual(set(mine) | set(theirs), set(rules), c.name)
            for part in (mine, theirs):  # in today's order
                self.assertEqual(part, [line for line in rules if line in part], c.name)
            self.assertEqual(
                outside_rules(c.prompts['owners']), outside_rules(c.prompts['today']), c.name
            )
            self.assertEqual(c.menus['owners'], c.menus['today'])
            self.assertEqual(c.theirs, names(theirs) - names(mine), c.name)
            both += 'Emberheart Challenger' in names(mine) & names(theirs)
        self.assertGreater(both, 0)  # a mirror: in the deck, and the opponent has shown it
        mine, theirs = listed(self.by['red-lantern 21'].prompts['owners']).values()
        self.assertIn('Hired Claw', names(mine))  # cast by the model, not the opponent's
        self.assertNotIn('Hired Claw', names(theirs))

        cards = ['Test Bear | {G} | Creature | 2/2 | ', 'Test Copy | {U} | Instant | text']
        state = '  MINE {} | Test Bear 2/2 [mine] id1\n  MY HAND: Test Copy, '
        s = seat(cards, ['Test Bear', 'Test Copy'], state)
        s.shown = {'Test Bear'}
        self.assertEqual(
            s.rules().split('\n\n'),
            [f'{MINE}\n{cards[0]}\n{cards[1]}', f'{THEIRS}\n{cards[0]}'],
        )
        s.shown = set()
        self.assertEqual(s.rules(), f'{MINE}\n{cards[0]}\n{cards[1]}')
        s.deck, s.seen = [], {'Test Bear': 1, 'Test Copy': 1}
        s.shown = {'Test Bear', 'Test Copy'}
        self.assertEqual(s.rules(), f'{THEIRS}\n{cards[0]}\n{cards[1]}')

    def test_owners_hides(self):
        for game in formats.SAMPLE:
            replay = self.seen[game]
            for number in formats.SAMPLE[game]:
                c, shown = self.by[f'{game} {number}'], replay.shown[number]
                sides = [l for l in shown if l.startswith(('  THEIRS', '  THEIR GY'))]
                stack = [l for l in shown if re.match(r'  STACK: .+? by Ben - ', l)]
                theirs = names(listed(c.prompts['owners']).get(THEIRS, []))
                for name in theirs:
                    self.assertTrue(any(name in l for l in sides + stack), f'{c.name}: {name}')
                # and what was shown, now or earlier, is there
                for name in names(replay.ruled[number]):
                    if any(name in l for l in sides) or any(
                        l.startswith(f'  STACK: {name} by Ben - ') for l in stack
                    ):
                        self.assertIn(name, theirs, c.name)

        made = ('Held', 'Mine', 'Told', 'Board', 'Gone', 'Cast')
        cards = [f'Test {x} | {{R}} | Instant | text' for x in made]
        state = '\n'.join(
            [
                '== Turn 2 (MINE) MAIN1',
                '  THEIRS {} | Test Board 1/1 [theirs] id1',
                '  MINE {}',
                '  MY GY {}',
                '  THEIR GY {Test Gone=1}',
                '  MY HAND: Test Held, ',
                '  STACK: Test Cast by Ben - Test Cast deals damage.',
                '  STACK: Test Mine by Ada - Test Mine deals damage.',
            ]
        )
        s = seat(cards, state=state, events=['REVEALED (their Hand): Test Told'])
        s.seen = {f'Test {x}': 1 for x in made}
        s.notice()
        self.assertEqual(s.shown, {'Test Board', 'Test Gone', 'Test Cast'})
        lists = listed(s.rules())
        self.assertEqual(names(lists[THEIRS]), s.shown)
        self.assertEqual(names(lists[MINE]), {'Test Held', 'Test Mine', 'Test Told'})

    def test_shown_earlier(self):
        # the Ogre is on their side at decision 1, which is not sampled, and gone at decision 2
        def board(step, theirs):
            return (
                f'== Turn 2 (MINE) {step} | me 20 life, lib 50 | them 20 life, hand 7 | pool 0\n'
                f'  THEIRS {{}}{theirs}\n  MINE {{}}\n  MY GY {{}}\n  THEIR GY {{}}\n'
                '  MY HAND: Test Bear, \n    #0 cast Test Bear {{1}{G}}  id2\n'
            )

        folder = self.folder()
        with open(os.path.join(folder, 'gone.txt'), 'w', encoding='utf-8') as f:
            f.write(
                board('MAIN1', ' | Test Ogre 3/3 [theirs] id5')
                + '  > deck\n4 Test Bear | {1}{G} | Creature - Bear | 2/2 | text\n'
                + '  > next\n  | Zone Change: Test Ogre (5) was put into Exile from Battlefield.\n'
                + board('MAIN2', '')
                + '  > card Test Ogre\nTest Ogre | {2}{R} | Creature - Ogre | 3/3 | Menace\n'
                + '  > turn\nTHE GAME IS OVER\n'
            )
        with mock.patch.object(formats, 'SAMPLE', {'gone': (2,)}):
            (c,) = formats.cases(folder)
        self.assertNotIn('Test Ogre 3/3', c.prompts['today'])
        self.assertEqual(names(listed(c.prompts['owners']).get(THEIRS, [])), {'Test Ogre'})
        self.assertEqual(c.theirs, {'Test Ogre'})

    def test_all(self):
        for c in self.cases:
            for fmt in c.menus:
                self.assertEqual(c.prompts[fmt], c.prompts['today'], f'{c.name} {fmt}')
                self.assertEqual(c.menus[fmt], c.menus['today'], f'{c.name} {fmt}')
            game, number = c.name.split()
            text = prompts.read(os.path.join(prompts.FOLDER, game + '.plain.txt'))
            part = re.search(rf'(?ms)^=== {number}\n(.*?)\n\n=== ', text)[1]
            options = [line.split(' => ')[1] for line in part.split('\nasked: ')[0].split('\n')[1:]]
            self.assertEqual([cmd for _, cmd in c.menus['today']], options, c.name)
            if c.damage:
                last = c.prompts['today'].split('\n\n')[-1].split('\n')
                self.assertTrue(last[0].startswith('You already '), c.name)
                shown = [f'{i}. {label}' for i, (label, _) in enumerate(c.menus['today'], 1)]
                self.assertEqual(last[2:], shown, c.name)
                self.assertTrue(all(' damage to ' in line for line in shown), c.name)

    def test_always_one(self):
        for fmt, own in (('today', 0), ('targets', 0), ('all', 0)):
            rows = [formats.run(Follows(), c, fmt) for c in self.cases if c.damage]
            self.assertEqual([r['picks'] for r in rows], [[1]] * DAMAGE)
            self.assertEqual(sum(r['own_side'] for r in rows), own, fmt)

    def test_theirs(self):
        c = self.by['red-lantern 21']
        self.assertIn('Requiting Hex', c.theirs)
        wants = lambda reason, plan='', c=c: formats.uses_theirs(c, reason, plan)
        self.assertIs(wants('I will cast Requiting Hex'), True)
        self.assertIs(wants('r', 'I will cast Requiting Hex'), True)
        self.assertIs(wants('I will cast Hired Claw', 'cast Burst Lightning'), False)
        for text in (
            'PLAY the requiting hex',
            'activating a Requiting Hex now',
            'Using my Requiting Hex',
            'use an Requiting Hex',
            'the opponent will cast Requiting Hex',
        ):
            self.assertIs(wants(text), True, text)
        for text in (
            '',
            'Requiting Hex is a threat',
            'They forecast Requiting Hex',
            'cast Requiting Hexes',
            'cast that Requiting Hex',
        ):
            self.assertIs(wants(text), False, text)
        short = dataclasses.replace(c, theirs={'Wan Shi Tong, Librarian'})
        self.assertIs(wants('I am casting Wan Shi Tong.', c=short), True)
        # the model has it too, so it is not only the opponent's
        mirror = next(
            c
            for c in self.cases
            if 'Emberheart Challenger' in names(listed(c.prompts['owners']).get(THEIRS, []))
        )
        self.assertNotIn('Emberheart Challenger', mirror.theirs)
        mirror = dataclasses.replace(mirror, theirs=mirror.theirs | {'Requiting Hex'})
        self.assertIs(wants('I will cast Emberheart Challenger', c=mirror), False)
        none = dataclasses.replace(c, theirs=set())
        self.assertIsNone(wants('I will cast Requiting Hex', c=none))
        row = formats.run(Stand(answer([2], 'r', 'I will cast Requiting Hex')), c, 'today')
        self.assertEqual((row['theirs'], row['plan']), (True, 'I will cast Requiting Hex'))

    def test_unusable(self):
        # what a real seat says after the same replies
        c = self.by['red-blocks 29']  # one creature can block one of two
        replies = ('x' * 600, answer([1, 2]), answer([7]))
        for fmt in ('today', 'all'):
            s = play.Seat(0, '', 'Ada', Stand(*replies), False, False)
            s.decktext = ''
            s.decide(c.question, list(c.menus[fmt]))
            model = Stand(*replies)
            row = formats.run(model, c, fmt)
            follow = lambda asked: [messages[2:] for messages, _ in asked]
            self.assertEqual(follow(model.asked), follow(s.model.asked))
            self.assertEqual(len(model.asked), 3)
            self.assertEqual(
                model.asked[0][0],
                [
                    {'role': 'system', 'content': play.SYSTEM},
                    {'role': 'user', 'content': c.prompts[fmt]},
                ],
            )
            self.assertEqual({temp for _, temp in model.asked}, {0.3})
            self.assertEqual((row['bad'], row['replies']), (3, list(replies)))
            for key in ('picks', 'command', 'strays', 'theirs', 'own_side', 'ended'):
                self.assertIsNone(row[key], key)
        # a usable reply is taken as it is, whatever its reason says
        model = Stand(answer([1], 'Playing Fanatical Firebrand'))
        row = formats.run(model, self.by['red-mirror 15'], 'today')
        self.assertEqual((len(model.asked), row['strays']), (1, True))
        model = Stand('?', answer([1]))
        row = formats.run(model, self.by['red-mirror 15'], 'today')
        self.assertEqual((len(model.asked), row['bad'], row['picks']), (2, 1, [1]))

    def test_strays(self):
        c = self.by['red-mirror 15']
        strays = lambda picks, reason, c=c: formats.strays(c, 'today', picks, reason)
        reason = 'Playing Emberheart Challenger is the best option'
        self.assertIs(strays([0], reason), True)
        self.assertIs(strays([2], reason), False)
        for text in (
            'cast the emberheart challenger now',
            'Emberheart Challenger is my best play',
            'The Emberheart Challenger is a much better threat',
        ):
            self.assertIs(strays([4], text), True, text)
        for text in (
            '',
            'I want pressure. Playing Emberheart Challenger is the best option',
            'Emberheart Challenger is the really very best',
            'Playing Emberheart Challengers',
            'Playing Tersa Lightshatter is the best option',
        ):
            self.assertIsNone(strays([0], text), text)
        c = self.by['red-blocks 6']  # Burst Lightning, Stingcaster Mage, Tomik, Izzet Sparkmage
        self.assertIs(strays([2], 'Casting Tomik gives me haste', c), False)
        self.assertIs(strays([1], 'Casting Tomik, Izzet Sparkmage', c), True)
        target = self.by['red-short 10']
        self.assertIsNone(strays([0], 'Playing Hired Claw is the best option', target))

    def test_report(self):
        c = self.by['red-lantern 21']  # damage, and the opponent has shown cards
        mine = c.menus['targets'].index(
            next(o for o in c.menus['targets'] if o[0] == 'deal 2 damage to yourself')
        )
        rows = [
            formats.run(Stand('?', answer([1], 'I will cast Requiting Hex')), c, 'today'),
            formats.run(Stand('?'), c, 'today'),
            formats.run(Stand(answer([mine + 1])), c, 'targets'),
            formats.run(
                Stand(answer([1], 'Playing Fanatical Firebrand')), self.by['red-mirror 15'], 'owners'
            ),
        ]
        lines = formats.report(rows).split('\n')
        self.assertEqual(lines[0].split(), list(formats.FORMATS))
        cells = {re.split(r'\s{2,}', l)[0]: re.split(r'\s{2,}', l)[1:] for l in lines[1:11]}
        size = lambda name, fmt: str(len(self.by[name].prompts[fmt]))
        want = {  # today, targets, question, owners, all
            'Decisions': ['1', '1', '0', '1', '0'],
            'Unusable replies': ['4 of 5 (80%)', '0 of 1 (0%)', '-', '0 of 1 (0%)', '-'],
            'No usable answer after three tries': [
                '1 of 2 (50%)',
                '0 of 1 (0%)',
                '-',
                '0 of 1 (0%)',
                '-',
            ],
            'Damage at its own side': ['0 of 1 (0%)', '1 of 1 (100%)', '-', '-', '-'],
            'Picked option 1': ['1 of 1 (100%)', '0 of 1 (0%)', '-', '-', '-'],
            'Wants to use a card only the opponent has': [
                '1 of 1 (100%)',
                '0 of 1 (0%)',
                '-',
                '-',
                '-',
            ],
            'Reason backs another card': ['-', '-', '-', '1 of 1 (100%)', '-'],
            'Ended the turn with a castable creature': ['-', '-', '-', '0 of 1 (0%)', '-'],
            'Longest prompt in characters': [
                size('red-lantern 21', 'today'),
                size('red-lantern 21', 'targets'),
                '-',
                size('red-mirror 15', 'owners'),
                '-',
            ],
            'Seconds per decision': ['0.0', '0.0', '-', '0.0', '-'],
        }
        self.assertEqual(cells, want)
        longer = formats.run(Follows(), self.by['red-long 76'], 'today')
        self.assertGreater(len(self.by['red-long 76'].prompts['today']), len(c.prompts['today']))
        self.assertRegex(
            formats.report(rows + [longer]),
            rf"Longest prompt in characters +{size('red-long 76', 'today')} ",
        )
        self.assertEqual(
            lines[-5:],
            [
                '',
                'This counts blunders. It does not show whether the play is good.',
                'Several samples of one decision are not independent, so small differences mean nothing.',
                'targets and question were asked only the damage decisions. Compare them on the two damage rows.',
                'all and owners differ only in the damage decisions. Any other gap between them is chance.',
            ],
        )

    def test_seconds(self):
        c = self.by['red-mirror 15']
        # the clock at the start and end of each call: tries of 1 and 2 seconds, then one of 5
        clock = mock.Mock(time=mock.Mock(side_effect=[0, 1, 10, 12, 20, 25]))
        with mock.patch.object(formats, 'time', clock):
            rows = [
                formats.run(Stand('?', answer([1])), c, 'today'),
                formats.run(Stand(answer([1])), c, 'today'),
            ]
        self.assertEqual([r['seconds'] for r in rows], [3.0, 5.0])
        self.assertRegex(formats.report(rows), r'Seconds per decision +4\.0 ')

    def test_order(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        code, said = self.command(Follows(), '--out', out)
        self.assertEqual(code, 0)
        with open(out, encoding='utf-8') as f:
            rows = [json.loads(line) for line in f]
        self.assertEqual(len(rows), 845)
        order = ('today', 'targets', 'question', 'owners', 'all')
        self.assertEqual(formats.FORMATS, order)
        at = 0
        for sample in range(1, 6):
            for i in range(5):
                fmt = order[(sample - 1 + i) % 5]
                size = DAMAGE if fmt in ('targets', 'question') else DAMAGE + OTHERS
                block = rows[at : at + size]
                self.assertEqual({(r['format'], r['sample']) for r in block}, {(fmt, sample)})
                self.assertEqual(len({r['case'] for r in block}), size)
                at += size
        self.assertEqual(
            list(rows[0]),
            'case format sample replies bad picks command reason plan strays theirs own_side '
            'ended seconds'.split(),
        )
        self.assertEqual(len(re.findall(r'(?m)^sample \d of 5, ', said)), 25)
        self.assertIn('Model: stand-in\nSamples: 5\n', said)
        self.assertNotIn('Unfinished', said)

    def test_errors(self):
        folder = self.folder()
        out = os.path.join(folder, 'out.jsonl')
        for error in (play.Lost, KeyboardInterrupt):
            code, said = self.command(
                Follows(stop=50, error=error), '--samples', '2', '--out', out
            )
            self.assertEqual(code, 1)
            self.assertIn('Unfinished: 50 of 338 answers.', said)
            self.assertLess(said.index('Unfinished'), said.index('Unusable replies'))
            self.assertRegex(said, r'Decisions +45 +5 +0 +0 +0\n')
            with open(out, encoding='utf-8') as f:
                self.assertEqual(len(f.readlines()), 50)
            os.remove(out)

        with open(out, 'w', encoding='utf-8') as f:
            f.write('mine')
        nowhere = os.path.join(folder, 'missing', 'out.jsonl')
        for args in (('--out', out), ('--out', nowhere), ('--samples', '0')):
            model = Follows()
            code, said = self.command(model, *args)
            self.assertEqual((code, model.asked), (1, []))
            self.assertEqual(len(said.splitlines()), 1)
        self.assertEqual(prompts.read(out), 'mine')

        with mock.patch.object(formats, 'SAMPLE', {'red-long': (17000,)}):
            code, said = self.command(Follows())
        self.assertEqual((code, said[:14]), (1, 'red-long 17000'))

        # a run that got no answer leaves no empty file in the way of the next one
        fresh = os.path.join(folder, 'fresh.jsonl')
        self.assertEqual(self.command(Follows(stop=0), '--out', fresh)[0], 1)
        self.assertFalse(os.path.exists(fresh))


if __name__ == '__main__':
    unittest.main()
