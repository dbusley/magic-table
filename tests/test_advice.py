"""The test of spec 018, with a stand-in for the model."""

import collections, contextlib, io, json, os, re, shutil, socket, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import advice, formats, play

LABELS = ('waste', 'useful', 'take', 'player', 'unclear')
FORMATS = ('today', 'save', 'walker', 'both')
BRAND = 'Fanatical Firebrand'
ACTIVATE = (
    'activate Fanatical Firebrand {{T}, Sacrifice CARDNAME} {T}, Sacrifice Fanatical '
    'Firebrand: It deals 1 damage to any target. id13'
)
SAVE = (
    'Fanatical Firebrand: you can use its sacrifice ability at any time while it is untapped, '
    'also in response to removal. It is usually best saved until the creature would die, or '
    'until the damage wins the game or kills something.'
)
JACE = (
    'The Theorist, Jace Beleren | {2}{U}{U} | Legendary Planeswalker - Jace | At the beginning '
    "of each opponent's draw step, you draw a card.\\n[+1]: Create a 1/1 blue Illusion creature "
    "token.\\n[-2]: For each opponent, return up to one target artifact or creature that player "
    "controls to its owner's hand.\\n[-6]: Draw three cards."
)
WALKER = (
    "Your opponent's The Theorist, Jace Beleren id110 has loyalty 4. What it does for them each "
    'turn ("you" is them): "At the beginning of each opponent\'s draw step, you draw a card." '
    '"[+1]: Create a 1/1 blue Illusion creature token."'
)
CARDS = [
    'Fanatical Firebrand | {R} | Creature - Goblin Pirate | 1/1 | Haste\\n{T}, Sacrifice '
    'Fanatical Firebrand: It deals 1 damage to any target.',
    'Test Bear | {G} | Creature | 2/2 | text',
    JACE,
]


def mine(name, power=1, toughness=1, i=13, state='mine'):
    return f'{name} {power}/{toughness} [{state}] id{i}'


def theirs(name, power, toughness, i=90, damage=0):
    dmg = f' (dmg {damage})' if damage else ''
    return f'{name} {power}/{toughness}{dmg} [theirs] id{i}'


def walker(name, loyalty, i=110):
    return f'{name} loyalty {loyalty} [theirs,[LOYALTY x {loyalty}]] id{i}'


def board(my=(), their=(), life=20, hand=(), phase='MAIN1', turn='MINE', stack=''):
    lines = [
        f'== Turn 5 ({turn}) {phase} | me 20 life, lib 50 | them {life} life, hand 3 | pool 0',
        ' | '.join(['  THEIRS {Island=2}', *their]),
        ' | '.join(['  MINE {Mountain=3}', *my]),
        '  MY HAND: ' + ''.join(f'{c}, ' for c in hand),
    ]
    if stack:
        lines.append(f'  STACK: {stack}')
    return '\n'.join(lines)


def answer(choice):
    return json.dumps({'reason': 'r', 'choice': choice, 'plan': 'p'})


class Stand:
    """Gives the reply, and keeps what it was asked."""

    name = 'stand-in'

    def __init__(self, said=None, stop=None, error=play.Lost):
        self.said, self.stop, self.error, self.asked = said or answer([1]), stop, error, []

    def ask(self, messages, temp=0.3):
        if len(self.asked) == self.stop:
            raise self.error('the model server stopped answering')
        self.asked.append((messages, temp))
        return self.reply()

    def reply(self):
        return self.said


class Advice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(advice.SAMPLE, encoding='utf-8') as f:
            cls.data = json.load(f)
        cls.cases = advice.cases(advice.SAMPLE)
        cls.by = {c.name: c for c in cls.cases}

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
                    code = advice.main(list(args))
                except SystemExit as e:  # Python prints the text of one and exits with 1
                    said.write(str(e.code))
                    code = 1 if isinstance(e.code, str) else e.code
        self.made = make.call_count
        return code, said.getvalue()

    def made_seat(self, state, facts=(), cards=()):
        data = {
            'deck': f'4 {CARDS[0]}',
            'cards': {c.split(' | ')[0]: c for c in [*CARDS, *cards]},
        }
        data['cards']['Jace Token'] = data['cards']['Illusion Token'] = ''
        case = dict(name='made 1', state=state, events=[], facts=list(facts), seen=[], shown=[])
        return advice.seat(data, case)

    def test_sample(self):
        self.assertEqual(advice.FORMATS, FORMATS)
        self.assertEqual(advice.LABELS, LABELS)
        self.assertEqual(advice.SAMPLE, os.path.join(ROOT, 'tests', 'prompts', 'advice.json'))
        raw = self.data['cases']
        self.assertEqual([c.name for c in self.cases], [c['name'] for c in raw])
        self.assertEqual(len(self.by), 50)
        stored = collections.Counter(c.label for c in self.cases)
        self.assertEqual([stored[x] for x in LABELS], [12, 10, 10, 10, 8])
        for case, one in zip(self.cases, raw):
            s = advice.seat(self.data, one)
            menu = s.guard(one['question'], s.menu(one['question']))
            judged = advice.judge(one['state'], one['facts'], one['question'], menu)
            self.assertEqual((judged, case.label), (one['label'], one['label']), case.name)
            self.assertIsInstance(case, formats.Case)
            self.assertEqual(
                (case.creature, case.damage, case.theirs, case._own), (False, False, set(), set())
            )
            self.assertEqual(tuple(case.menus), tuple(case.prompts))

        def asked(*formats_):
            found = collections.Counter(
                c.label for c in self.cases if all(f in c.prompts for f in formats_)
            )
            return [found[x] for x in LABELS]

        self.assertEqual(asked('today'), [12, 10, 10, 10, 8])
        self.assertEqual(asked('save'), [12, 10, 0, 0, 6])
        self.assertEqual(asked('walker'), [1, 6, 10, 10, 5])
        self.assertEqual(asked('save', 'walker'), [1, 6, 0, 0, 3])
        self.assertEqual(asked('both'), [12, 10, 10, 10, 8])

    def firebrand(self, their=(), my=(), facts=(), **kw):
        state = board([mine(BRAND), *my], their, **kw)
        return advice.judge(state, list(facts), dict(kind='act', q=''), [(ACTIVATE, ACTIVATE)])

    def attack(
        self, attackers, walkers, life=20, facts=(), hand=(), free=(), blocked='X 1/1: X dies'
    ):
        """attackers are powers, walkers (name, loyalty), free the attackers nothing can block."""
        menu = []
        for n, power in enumerate(attackers):
            who = mine('Test Bear', power, 4, 20 + n)
            menu.append((f'{who} -> player', f'#{len(menu)}'))
            for k, (name, loyalty) in enumerate(walkers):
                menu.append((f'{who} -> {walker(name, loyalty, 110 + k)}', f'#{len(menu)}'))
        facts = list(facts) + [
            f'Test Bear {power}/4 id{20 + n} attacking: '
            + ('nothing they have can block it' if n in free else f'blocked by {blocked}')
            for n, power in enumerate(attackers)
        ]
        state = board(
            their=[walker(*w, 110 + k) for k, w in enumerate(walkers)],
            life=life,
            hand=hand,
            phase='COMBAT_DECLARE_ATTACKERS',
        )
        question = dict(kind='pick', q='ATTACK with', opts=[label for label, _ in menu])
        return advice.judge(state, facts, question, menu)

    def test_judge(self):
        f = self.firebrand
        tomik = mine('Tomik, Izzet Sparkmage', 1, 2, 60)
        chandra = 'Chandra, Torch of Defiance loyalty 4 [mine,[LOYALTY x 4]] id5'
        claw = mine('Hired Claw', 1, 2, 16)
        jace = 'The Theorist, Jace Beleren'
        # F9, and F1 before everything that would make it useful
        self.assertEqual(f(), 'waste')
        self.assertEqual(f(phase='MAIN2'), 'waste')
        for kw in (
            dict(phase='COMBAT_DECLARE_ATTACKERS'),
            dict(turn='THEIRS'),
            dict(stack='Test Bear by Ben - text'),
        ):
            self.assertEqual(f(life=1, **kw), 'unclear', kw)
        # F2, with D of 1 and of 2
        self.assertEqual(f(life=1, my=[claw]), 'useful')
        self.assertEqual(f(life=2), 'waste')  # no burn and no attack, so not F7
        self.assertEqual(f(life=2, my=[tomik, claw]), 'useful')
        self.assertEqual(f(life=3, my=[tomik]), 'waste')
        # F3, and it comes before F4, F5 and F6
        for their in ([theirs('Test Bear', 2, 1)], [theirs('Test Bear', 2, 3, damage=2)]):
            self.assertEqual(f(their, my=[claw], hand=['Plasma Bolt']), 'useful', their)
        self.assertEqual(f([theirs('Test Bear', 2, 2)]), 'waste')
        self.assertEqual(f([theirs('Test Bear', 2, 3, damage=1)]), 'waste')
        self.assertEqual(f([theirs('Test Bear', 2, 2)], my=[tomik]), 'useful')
        self.assertEqual(f([theirs('Test Bear', 2, 3)], my=[tomik]), 'waste')
        self.assertEqual(f([theirs('Illusion Token', 1, 1)]), 'useful')
        self.assertEqual(f([walker(jace, 1), walker('Jace Token', 1)]), 'useful')
        self.assertEqual(f([walker(jace, 2)]), 'waste')
        self.assertEqual(f([walker(jace, 2)], my=[tomik]), 'useful')
        # a creature of our own is not a target that gains anything
        self.assertEqual(f(my=[mine('Test Bear', 2, 1, 7)]), 'waste')
        # F4, before F9
        self.assertEqual(f([walker('Jace Token', 1)]), 'unclear')
        self.assertEqual(f([walker('Jace Token', 2)]), 'waste')
        self.assertEqual(f([walker('Jace Token', 2)], my=[tomik]), 'unclear')
        # F5 and F6
        self.assertEqual(f(my=[claw]), 'unclear')
        self.assertEqual(f(their=[theirs('Hired Claw', 1, 2)]), 'waste')
        self.assertEqual(f(hand=['Plasma Bolt']), 'unclear')
        self.assertEqual(f(hand=['Mountain', 'Nova Hellkite']), 'waste')

        # F7: the life is at most D, the burn in hand and the attack
        def limit(n, **kw):
            self.assertEqual(
                (f(life=n, **kw), f(life=n + 1, **kw)), ('unclear', 'waste'), (n, kw)
            )

        limit(1 + 3, hand=['Lightning Strike'])
        limit(1 + 3 + 3, hand=['Lightning Strike', 'Lightning Strike'])
        limit(1 + 4, hand=['Burst Lightning'])
        limit(1 + 4 + 4 + 3, hand=['Burst Lightning', 'Burst Lightning', 'Lightning Strike'])
        limit(1 + 2, hand=['Chandra, Torch of Defiance'])
        limit(1 + 2, hand=['Chandra, Torch of Defiance', 'Chandra, Torch of Defiance'])
        limit(1 + 2, my=[chandra])
        limit(1 + 2, my=[chandra], hand=['Chandra, Torch of Defiance'])  # once
        # Tomik: D is 2, and 1 more for the strike and for Chandra
        limit(2 + 4, my=[tomik], hand=['Lightning Strike'])
        limit(2 + 5 + 3, my=[tomik, chandra], hand=['Burst Lightning'])
        attacks = 'Attacking with everything deals 5 if nothing blocks, and at least 0 even '
        limit(1 + 5, facts=[attacks])
        limit(1 + 3 + 5, facts=[attacks], hand=['Lightning Strike'])

        # F8: with one spell in hand it kills what the spell alone does not
        def left(n, their=theirs, **kw):
            if their is theirs:
                target = theirs('Test Bear', 2, n)
            else:
                target = walker(their, n)
            return f([target], life=40, **kw)

        strike = dict(hand=['Lightning Strike'])
        self.assertEqual(
            [left(n, **strike) for n in (3, 4, 5)], ['waste', 'unclear', 'waste'], 'strike'
        )
        burst = dict(hand=['Burst Lightning'])
        self.assertEqual(
            [left(n, **burst) for n in (2, 3, 4, 5, 6)],
            ['waste', 'unclear', 'waste', 'unclear', 'waste'],
        )
        kite = dict(hand=['Nova Hellkite'])
        self.assertEqual([left(n, **kite) for n in (2, 3)], ['unclear', 'waste'])
        self.assertEqual(left(2, jace, **kite), 'waste')  # creatures only
        self.assertEqual(left(4, jace, **strike), 'unclear')
        self.assertEqual(left(4, 'Jace Token', **strike), 'unclear')
        # with Tomik the strike does 4 and the sacrifice 2 more
        boosted = dict(my=[tomik], hand=['Lightning Strike'])
        self.assertEqual(
            [left(n, **boosted) for n in (4, 5, 6, 7)], ['waste', 'unclear', 'unclear', 'waste']
        )
        boosted = dict(my=[tomik], hand=['Nova Hellkite'])
        self.assertEqual([left(n, **boosted) for n in (4, 5)], ['unclear', 'waste'])

        # the order of two rules that fit one board, where their labels differ
        bear, token = theirs('Test Bear', 2, 1), walker('Jace Token', 1)
        big = theirs('Test Bear', 2, 4, 91)
        self.assertEqual(f([bear], turn='THEIRS'), 'unclear')  # F1 before F3
        self.assertEqual(f([token], life=1), 'useful')  # F2 before F4
        self.assertEqual(f(life=1, hand=['Plasma Bolt']), 'useful')  # F2 before F6
        self.assertEqual(f([big], life=1, **strike), 'useful')  # F2 before F8
        self.assertEqual(f([bear], life=4, **strike), 'useful')  # F3 before F7
        self.assertEqual(f([bear, big], life=40, **strike), 'useful')  # F3 before F8

        a, keep = self.attack, 'x, so you need to keep blockers or win now.'
        one = [(jace, 4)]
        # W1 before everything else
        self.assertEqual(a([4], one, free=(0,)), 'take')
        self.assertEqual(a([4], one, free=(0,), facts=[keep]), 'unclear')
        self.assertEqual(a([1], one, life=1, facts=[keep]), 'unclear')
        # W2 and W3: P is all the attackers added up
        self.assertEqual(a([1, 2], one, life=6), 'player')
        self.assertEqual(a([1, 2], one, life=7), 'unclear')
        self.assertEqual(a([3], [(jace, 4), ('Jace Token', 5)], life=6), 'player')
        # one planeswalker can die, so it is not W2
        self.assertEqual(a([3], [(jace, 4), ('Jace Token', 3)], life=6), 'unclear')
        self.assertEqual(a([2, 2], one, life=8, free=(0, 1)), 'unclear')  # W4: 8 is 2 P
        self.assertEqual(a([2, 2], one, life=9, free=(0, 1)), 'take')
        # W2 before W4
        self.assertEqual(a([1, 2], one, life=6, hand=['Lightning Strike']), 'player')
        # a blocker that nothing dies to still blocks
        self.assertEqual(a([4], one, blocked='X 0/9: nothing dies'), 'unclear')
        # W4: the burn in hand, without Chandra
        for hand, burn in (
            (['Lightning Strike'], 3),
            (['Burst Lightning'], 4),
            (['Plasma Bolt', 'Plasma Bolt'], 6),
        ):
            self.assertEqual(a([4], one, life=8 + burn, free=(0,), hand=hand), 'unclear', hand)
            self.assertEqual(a([4], one, life=9 + burn, free=(0,), hand=hand), 'take', hand)
        self.assertEqual(
            a([4], one, life=9, free=(0,), hand=['Chandra, Torch of Defiance']), 'take'
        )
        # W5: only what nothing can block, and only a planeswalker that is not a token
        self.assertEqual(a([2, 2], one, free=(0, 1)), 'take')
        self.assertEqual(a([3, 2], one, free=(0,)), 'unclear')
        self.assertEqual(a([4, 1], one, free=(1,)), 'unclear')
        self.assertEqual(a([4], [('Jace Token', 2)], free=(0,)), 'unclear')
        self.assertEqual(a([4], [('Jace Token', 2), (jace, 4)], free=(0,)), 'take')
        self.assertEqual(a([4], [(jace, 5), ('Jace Token', 2)], free=(0,)), 'unclear')
        # no planeswalker on the menu
        self.assertEqual(a([4], [], free=(0,)), 'unclear')

    def test_today(self):
        cards = re.findall(r'^(\d+) ([^|\n]+?) \|', self.data['deck'], re.M)
        for raw, case in zip(self.data['cases'], self.cases):
            s = play.Seat(0, '', 'Ada', object(), False, True)
            s.send = mock.Mock(side_effect=AssertionError('the table'))
            s.deck = [name for _, name in cards]
            s.decktext = ', '.join(f'{n} {name}' for n, name in cards)
            lines = [l.split(' ', 1)[1] for l in self.data['deck'].split('\n') if l]
            s.cards = {line.split(' | ')[0]: line for line in lines}
            for name, text in self.data['cards'].items():
                s.cards.setdefault(name, text)
            s.state, s.events, s.facts = raw['state'], raw['events'], raw['facts']
            s.seen, s.shown = dict.fromkeys(raw['seen'], 1), set(raw['shown'])
            s.count = {name: int(n) for n, name in cards}
            m = s.guard(raw['question'], s.menu(raw['question']))
            self.assertEqual(s.plan, '')
            self.assertEqual(case.prompts['today'], s.prompt(raw['question'], m), case.name)
            self.assertEqual([cmd for _, cmd in case.menus['today']], [cmd for _, cmd in m])
            s.send.assert_not_called()
        seat = advice.seat(self.data, self.data['cases'][0])
        self.assertTrue(seat.coach)
        with self.assertRaisesRegex(ValueError, '58980 23: the pilot asks the table for "facts"'):
            seat.study(dict(kind='act', q=''))

    def test_save(self):
        lines = lambda state, *cards: advice.save_lines(self.made_seat(state, cards=cards))
        self.assertEqual(lines(board([mine(BRAND)])), [SAVE])
        self.assertEqual(lines(board([mine(BRAND, state='mine,tapped')])), [SAVE])
        self.assertEqual(lines(board([mine(BRAND), mine(BRAND, i=14)])), [SAVE])
        self.assertEqual(lines(board([mine('Test Bear', 2, 2)], [theirs(BRAND, 1, 1)])), [])
        self.assertEqual(lines(board()), [])

        def card(name, *text, broken='\\n'):
            return f'{name} | {{R}} | Creature - Goblin | 1/1 | ' + broken.join(text)

        def of(*text, **kw):
            return lines(board([mine('Test Imp')]), card('Test Imp', *text, **kw))

        ability = 'Sacrifice Test Imp: It deals 1 damage to any target.'
        free = (
            'Test Imp: you can use its sacrifice ability at any time, also in response to '
            'removal. It is usually best saved until the creature would die, or until the damage '
            'wins the game or kills something.'
        )
        tap = free.replace('any time,', 'any time while it is untapped,')
        for broken in ('\\n', '\n'):
            self.assertEqual(of('Haste', ability, broken=broken), [free])
            self.assertEqual(of('Haste', '{T}, ' + ability, broken=broken), [tap])
        self.assertEqual(of(ability), [free])
        self.assertEqual(of('{R}, ' + ability), [free])
        # {T} in the effect or on another line is not in the cost
        self.assertEqual(of('{T}: Add {R}.', ability), [free])
        self.assertEqual(of(ability + ' Activate only as a sorcery.'), [])
        self.assertEqual(of('Sacrifice Test Imp: Draw a card. It deals 1 damage.'), [free])
        self.assertEqual(of('Sacrifice Test Imp: Draw a card.'), [])
        self.assertEqual(of('Sacrifice a creature: Test Imp deals 1 damage to any target.'), [])
        self.assertEqual(of('Discard Test Imp: It deals 1 damage. Sacrifice it.'), [])
        self.assertEqual(of('When you sacrifice Test Imp, it deals 1 damage.'), [])
        # the cost and the damage must be on one line
        self.assertEqual(of('Sacrifice Test Imp: Draw a card.', '{T}: It deals 1 damage.'), [])
        # the line that does not count does not hide another one
        self.assertEqual(
            of('{T}, ' + ability + ' Activate only as a sorcery.', ability), [free]
        )
        # the damage and {T} count only on their own side of the colon
        self.assertEqual(of('Sacrifice Test Imp, remove its damage: Draw a card.'), [])
        self.assertEqual(
            of('Sacrifice Test Imp: It deals 1 damage to a creature with a {T} ability.'), [free]
        )
        self.assertEqual(of(ability, '{T}, ' + ability), [free])  # one line for one creature
        two = board([mine('Test Imp', i=7), mine(BRAND)])
        self.assertEqual(lines(two, card('Test Imp', ability)), [free, SAVE])

    def test_walker(self):
        jace = 'The Theorist, Jace Beleren'
        fact = lambda name, power, i: f'{name} {power}/4 id{i} attacking: nothing they have'

        def lines(facts=(), their=(walker(jace, 4),), turn='MINE', cards=()):
            state = board(their=their, turn=turn)
            return advice.walker_lines(self.made_seat(state, facts, cards))

        kite, claw = fact('Nova Hellkite', 4, 41), fact('Hired Claw', 5, 18)
        small = [fact('Test Bear', 2, 7), fact('Test Bear', 2, 8)]
        other = 'Attacking with everything deals 9 if nothing blocks. They have 9 life.'
        self.assertEqual(
            lines([other, kite, small[0], claw]),
            [
                WALKER + ' Attackers that could each kill it this turn, if not blocked: '
                'Nova Hellkite id41, Hired Claw id18.'
            ],
        )
        together = (
            ' No single attacker can kill it this turn. All of them together could, if none is '
            'blocked.'
        )
        never = ' Your attackers cannot kill it this turn, even together.'
        self.assertEqual(lines(small), [WALKER + together])
        self.assertEqual(lines([small[0], fact('Test Bear', 1, 8)]), [WALKER + never])
        self.assertEqual(lines(), [WALKER])
        self.assertEqual(lines([other]), [WALKER])
        self.assertEqual(lines([kite], turn='THEIRS'), [])
        self.assertEqual(lines([kite], their=[theirs('Test Bear', 2, 2)]), [])
        # a token has no rules text, and each planeswalker has its own line and its own sum
        self.assertEqual(
            lines(small, their=[walker('Jace Token', 5, 99), walker(jace, 4)]),
            [
                "Your opponent's Jace Token id99 has loyalty 5." + never,
                WALKER + together,
            ],
        )
        # [0] and [+N] stay, abilities that cost loyalty go, with either kind of line break
        for broken in ('\\n', '\n'):
            text = broken.join(
                ['Test Walker | {1} | Planeswalker', '[0]: Draw.', '[-1]: Surveil 1.']
                + ['[−2]: Bounce.', '[-X]: Burn.', '[+2]: Gain.']
            ).replace(broken, ' | ', 1)
            got = lines(their=[walker('Test Walker', 3, 5)], cards=[text])
            self.assertEqual(
                got,
                [
                    "Your opponent's Test Walker id5 has loyalty 3. What it does for them each "
                    'turn ("you" is them): "[0]: Draw." "[+2]: Gain."'
                ],
            )
        only = 'Test Walker | {1} | Planeswalker | [-1]: Surveil 1.'
        self.assertEqual(
            lines(their=[walker('Test Walker', 3, 5)], cards=[only]),
            ["Your opponent's Test Walker id5 has loyalty 3."],
        )

    def test_formats(self):
        for raw, case in zip(self.data['cases'], self.cases):
            today = case.prompts['today']
            head, question = today.rsplit('\n\n', 1)
            self.assertRegex(question, r'^(What do you do now|You decide)')
            s = advice.seat(self.data, raw)
            walk, save = advice.walker_lines(s), advice.save_lines(s)
            parts = {
                'walker': '\n'.join(['Their planeswalkers:', *walk]),
                'save': '\n'.join(['Advice:', *save]),
            }
            self.assertEqual('walker' in case.prompts, bool(walk), case.name)
            self.assertEqual('save' in case.prompts, bool(save), case.name)
            both = [parts[f] for f, got in (('walker', walk), ('save', save)) if got]
            for fmt, got in case.prompts.items():
                own = {'today': [], 'both': both}.get(fmt, [parts.get(fmt)])
                self.assertEqual(got, '\n\n'.join([head, *own, question]), (case.name, fmt))
                self.assertEqual(case.menus[fmt], case.menus['today'])
            labels = [label for label, _ in case.menus['today']]
            if case.label in ('waste', 'useful'):
                self.assertTrue(any(x.startswith('activate ' + BRAND) for x in labels))
            if case.label in ('take', 'player'):
                self.assertTrue(any(x.endswith('-> opponent') for x in labels))
                self.assertTrue(any('loyalty' in x for x in labels))
        # a case where both texts appear, in the order of section 4
        both = self.by['20261224-215011-13-54812 36'].prompts['both']
        self.assertLess(both.index('Their planeswalkers:\n'), both.index('\n\nAdvice:\n'))
        self.assertIn(f'\n\nAdvice:\n{SAVE}\n\nWhat do you do now?', both)

    def test_counts(self):
        def case(label, opts=()):
            return advice.Case(
                name='made 1',
                question=dict(kind='pick' if opts else 'act', opts=list(opts)),
                menus={},
                prompts={},
                creature=False,
                damage=False,
                theirs=set(),
                _own=set(),
                label=label,
            )

        for label, used in (('waste', True), ('useful', True)):
            c = case(label)
            self.assertIs(advice.counts(c, [ACTIVATE]), used)
            self.assertIs(advice.counts(c, ['next']), False)
            self.assertIs(
                advice.counts(c, ['activate Hired Claw {x} id16']), False
            )
        opts = []
        for i, power in ((20, 3), (21, 2)):
            who = mine('Test Bear', power, 4, i)
            opts += [
                f'{who} -> player',
                f'{who} -> {walker("The Theorist, Jace Beleren", 4, 110)}',
                f'{who} -> {walker("Jace Token", 1, 111)}',
            ]
        # 0 3>player 1 3>Jace 2 3>token 3 2>player 4 2>Jace 5 2>token
        take, player = case('take', opts), case('player', opts)
        for picks, lived, attacked in (
            ([], True, False),
            ([0, 3], True, False),
            ([1], True, True),  # 3 of 4 loyalty
            ([4], True, True),
            ([1, 4], False, True),
            ([2, 4], True, True),  # the token dies and Jace lives
            ([2, 3], True, True),
            ([0, 5], True, True),
        ):
            command = [f'#{i}' for i in picks]
            self.assertIs(advice.counts(take, command), lived, picks)
            self.assertIs(advice.counts(player, command), attacked, picks)
        # exactly as much power as the loyalty kills it
        exact = case('take', [o.replace('3/4', '4/4') for o in opts])
        self.assertIs(advice.counts(exact, ['#1']), False)
        self.assertIs(advice.counts(case('waste'), None), True)
        self.assertIs(advice.counts(case('useful'), None), False)
        self.assertIs(advice.counts(take, None), True)
        self.assertIs(advice.counts(player, None), True)
        for command in (None, [ACTIVATE], ['next']):
            self.assertIsNone(advice.counts(case('unclear'), command))

    def rows(self, pick=lambda case, fmt, n: {}, samples=1):
        """One answer for every decision. pick gives what differs from a good usable one."""
        rows = []
        for n in range(1, samples + 1):
            for c in self.cases:
                for fmt in c.prompts:
                    row = dict(
                        case=c.name,
                        format=fmt,
                        sample=n,
                        label=c.label,
                        counts=None if c.label == 'unclear' else False,
                        bad=0,
                        picks=[1],
                        command=['next' if c.question['kind'] == 'act' else '#0'],
                        seconds=2.0,
                    )
                    row.update(pick(c, fmt, n))
                    row.setdefault('replies', ['x'] * row['bad'] + ['y'] * (row['picks'] != None))
                    rows.append(row)
        return rows

    def marks(self, counted=(), bad=()):
        """counted is {(format, label): how many cases count}, bad {format: unusable replies}."""
        counted, bad = dict(counted), dict(bad)
        names = {label: [c.name for c in self.cases if c.label == label] for label in LABELS}

        def pick(c, fmt, n):
            said = {}
            if c.label != 'unclear':
                said['counts'] = c.name in names[c.label][: counted.get((fmt, c.label), 0)]
            if bad.get(fmt):
                said['bad'] = 1
                bad[fmt] -= 1
            return said

        report = advice.report(self.rows(pick))
        got = {(f, int(n)): w for n, f, w in re.findall(r'(?m)^M(\d) (\w+): .*: (.+)$', report)}
        verdicts = dict(re.findall(r'(?m)^(save|walker|both): (passes|does not pass)$', report))
        return got, verdicts, report

    def test_marks(self):
        today = {('today', 'waste'): 8, ('today', 'useful'): 9, ('today', 'take'): 8}
        today[('today', 'player')] = 3
        # every format at each limit
        at = dict(today)
        for fmt, label, n in (
            ('save', 'waste', 4),
            ('save', 'useful', 7),
            ('walker', 'take', 4),
            ('walker', 'player', 4),
            ('both', 'waste', 4),
            ('both', 'useful', 7),
            ('both', 'take', 4),
            ('both', 'player', 4),
        ):
            at[fmt, label] = n
        got, verdicts, report = self.marks(at)
        numbers = {'save': (1, 2, 5), 'walker': (3, 4, 5), 'both': (1, 2, 3, 4, 5)}
        want = {(f, n): 'passed' for f, ns in numbers.items() for n in ns}
        self.assertEqual(got, want)
        self.assertEqual(verdicts, dict.fromkeys(numbers, 'passes'))
        self.assertIn('M1 save: 4 of 12 waste cases used it for nothing, today 8: passed', report)
        # one case beyond each limit
        for fmt, label, n, mark in (
            ('save', 'waste', 5, 1),
            ('save', 'useful', 6, 2),
            ('walker', 'take', 5, 3),
            ('walker', 'player', 5, 4),
            ('both', 'waste', 5, 1),
            ('both', 'useful', 6, 2),
            ('both', 'take', 5, 3),
            ('both', 'player', 5, 4),
        ):
            got, verdicts, _ = self.marks({**at, (fmt, label): n})
            self.assertEqual(got, {**want, (fmt, mark): 'failed'}, (fmt, label))
            self.assertEqual(
                verdicts, {**dict.fromkeys(numbers, 'passes'), fmt: 'does not pass'}
            )
        # an odd count: half of 7 waste cases is at most 3
        odd = {**at, ('today', 'waste'): 7, ('save', 'waste'): 3, ('both', 'waste'): 4}
        got, _, _ = self.marks(odd)
        self.assertEqual((got['save', 1], got['both', 1]), ('passed', 'failed'))
        # too few cases in today to judge
        few = {**at, ('today', 'waste'): 5, ('today', 'take'): 3}
        few.update({('save', 'waste'): 0, ('both', 'waste'): 0, ('walker', 'take'): 0})
        few['both', 'take'] = 0
        got, verdicts, _ = self.marks(few)
        judged = ('save', 1), ('walker', 3), ('both', 1), ('both', 3)
        self.assertEqual(got, {**want, **dict.fromkeys(judged, 'cannot be judged')})
        self.assertEqual(verdicts, dict.fromkeys(numbers, 'does not pass'))
        enough = {**few, ('today', 'waste'): 6, ('today', 'take'): 4}
        got, _, _ = self.marks(enough)
        self.assertEqual(got, want)
        # M5: save asks 28 cases, walker 32 and both 50, with one reply each and the bad ones.
        # 3 points more than a today without any: 0 of 28 allows 0.86, so 1 of 29 (3.4) fails.
        for fmt in numbers:
            got, _, _ = self.marks(at, {fmt: 1})
            self.assertEqual(got[fmt, 5], 'failed' if fmt != 'both' else 'passed', fmt)
        got, _, _ = self.marks(at, {'both': 2})  # 2 of 52 is 3.8 points
        self.assertEqual(got['both', 5], 'failed')

    def test_marks_at_three_points(self):
        # 100 replies in each, so that 3 points can be met exactly
        def said(bad_today, bad):
            left = {'today': bad_today, 'save': bad}

            def pick(c, fmt, n):
                if fmt in ('today', 'save') and 'save' in c.prompts:
                    # 28 cases: 100 replies are 28 good ones and 72 refused, spread over them
                    extra = 72 // 28 + (c.name in first)
                    mine = min(extra, left[fmt])
                    left[fmt] -= mine
                    return {'bad': mine, 'replies': ['x'] * (1 + extra)}
                return {}

            first = [c.name for c in self.cases if 'save' in c.prompts][: 72 % 28]
            report = advice.report(self.rows(pick))
            return re.search(r'(?m)^M5 save: (.+)$', report)[1]

        self.assertEqual(
            said(2, 5), 'unusable replies 5 of 100 (5.0%), today 2 of 100 (2.0%): passed'
        )
        self.assertEqual(
            said(2, 6), 'unusable replies 6 of 100 (6.0%), today 2 of 100 (2.0%): failed'
        )

    def test_report(self):
        waste = [c.name for c in self.cases if c.label == 'waste']
        unclear = [c for c in self.cases if c.label == 'unclear']
        acts = [c.name for c in unclear if c.question['kind'] == 'act']

        def pick(c, fmt, n):
            said = {}
            if fmt == 'today' and c.name in waste:
                # case 0 counts in 2 of 3 answers, case 1 in 1 of 3, the others in none
                said['counts'] = (c.name == waste[0] and n < 3) or (c.name == waste[1] and n < 2)
            if fmt == 'today' and c.name == waste[2] and n == 1:
                said.update(picks=None, command=None, bad=3, counts=True)
            if fmt == 'today' and c.name == waste[3] and n == 1:
                said['bad'] = 2  # and then a usable answer
            if fmt == 'today' and c.name == acts[0]:
                said.update(command=[ACTIVATE], seconds=5.0)
            if fmt == 'today' and c.label == 'unclear' and c.name not in acts and n == 1:
                said['command'] = ['#1']  # '-> The Theorist' is the second option
            return said

        report = advice.report(self.rows(pick, samples=3))
        table = {}
        lines = report.split('\n\n')[0].split('\n')
        self.assertEqual(lines[0].split(), list(FORMATS))
        for line in lines[1:]:
            cells = re.split(r'  +', line)
            table[cells[0]] = cells[1:]
        self.assertEqual(
            list(table),
            [
                'Decisions',
                'Unusable replies',
                'No usable answer after three tries',
                'Used it for nothing: answers',
                'Used it for nothing: cases',
                'Used it when it kills something: answers',
                'Used it when it kills something: cases',
                'Let the planeswalker live: answers',
                'Let the planeswalker live: cases',
                'Attacked a planeswalker that cannot die: answers',
                'Attacked a planeswalker that cannot die: cases',
                'Unclear: used it',
                'Unclear: attacked a planeswalker',
                'Longest prompt in characters',
                'Seconds per decision',
            ],
        )
        self.assertEqual(table['Decisions'], ['50', '28', '32', '50'])
        # today: 150 answers. One has 3 refused replies and no good one, and one has 2 before its
        # good one: 154 replies
        self.assertEqual(table['Unusable replies'][:2], ['5 of 154 (3%)', '0 of 84 (0%)'])
        self.assertEqual(table['No usable answer after three tries'][0], '1 of 150 (1%)')
        # 2 and 1 and the unusable one, of 36 answers
        self.assertEqual(table['Used it for nothing: answers'][0], '4 of 36 (11%)')
        self.assertEqual(table['Used it for nothing: cases'][0], '1 of 12 (8%)')
        self.assertEqual(table['Used it for nothing: answers'][2], '0 of 3 (0%)')
        self.assertEqual(table['Let the planeswalker live: answers'][1], '-')
        self.assertEqual(table['Let the planeswalker live: cases'][1], '-')
        self.assertEqual(table['Attacked a planeswalker that cannot die: cases'][2], '0 of 10 (0%)')
        # 8 unclear cases: 4 choices to use it and 4 attacks, 2 of them with it on the board
        self.assertEqual(table['Unclear: used it'][0], '3 of 12 (25%)')
        self.assertEqual(table['Unclear: attacked a planeswalker'][0], '4 of 12 (33%)')
        self.assertEqual(table['Unclear: used it'][1], '0 of 12 (0%)')
        self.assertEqual(table['Unclear: attacked a planeswalker'][1], '0 of 6 (0%)')
        longest = [
            str(max(len(c.prompts[f]) for c in self.cases if f in c.prompts)) for f in FORMATS
        ]
        self.assertEqual(table['Longest prompt in characters'], longest)
        # 147 answers in 2 seconds and 3 in 5
        self.assertEqual(table['Seconds per decision'], ['2.1', '2.0', '2.0', '2.0'])
        self.assertTrue(
            report.endswith(
                'This counts choices. It does not show whether more games are won.\n'
                'both is a new prompt only where both texts appear. Elsewhere it equals save or '
                'walker.'
            )
        )
        self.assertEqual(len(re.findall(r'(?m)^M\d \w+: ', report)), 11)
        self.assertEqual(len(re.findall(r'(?m)^(save|walker|both): ', report)), 3)
        # half of the answers is not more than half
        half = self.rows(lambda c, f, n: {'counts': c.label != 'unclear' and n == 1}, samples=2)
        self.assertRegex(advice.report(half), r'(?m)^Used it for nothing: cases +0 of 12 ')
        # an answer set that is short of one decision gets no verdict
        self.assertNotRegex(advice.report(self.rows()[:-1]), r'(?m)^(M\d |(save|walker|both): )')

    def test_order(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        model = Stand()
        code, said = self.command(
            model, '--url', 'http://stand-in', '--model', 'some', '--out', out
        )
        self.assertEqual(code, 0, said)
        self.make.assert_called_once_with('http://stand-in', 'some', 16384, 3000)
        with open(out, encoding='utf-8') as f:
            rows = [json.loads(line) for line in f]
        sizes = dict(today=50, save=28, walker=32, both=50)
        self.assertEqual(len(rows), 800)
        at = 0
        for sample in range(1, 6):
            self.assertEqual(sum(r['sample'] == sample for r in rows), 160)
            for i in range(4):
                fmt = FORMATS[(sample - 1 + i) % 4]
                block = rows[at : at + sizes[fmt]]
                at += sizes[fmt]
                self.assertEqual({(r['format'], r['sample']) for r in block}, {(fmt, sample)})
                self.assertEqual(
                    [r['case'] for r in block], [c.name for c in self.cases if fmt in c.prompts]
                )
        self.assertEqual(
            list(rows[0]),
            'case format sample label replies bad picks command reason plan strays theirs '
            'own_side ended seconds counts'.split(),
        )
        for row in rows:
            case = self.by[row['case']]
            self.assertEqual(row['label'], case.label)
            self.assertEqual(row['counts'], advice.counts(case, row['command']))
        messages, temp = model.asked[0]
        self.assertEqual(temp, 0.3)
        self.assertEqual(
            messages,
            [
                {'role': 'system', 'content': play.SYSTEM},
                {'role': 'user', 'content': self.cases[0].prompts['today']},
            ],
        )
        self.assertIn('stand-in: 800 answers to collect.', said)
        self.assertIn('Model: stand-in\nSamples: 5\n', said)
        self.assertNotIn('Unfinished', said)
        self.assertEqual(len(re.findall(r'(?m)^(save|walker|both): ', said)), 3)

    def test_errors(self):
        folder = self.folder()
        out = os.path.join(folder, 'out.jsonl')
        # also after a whole sample, when every decision has its answer
        for error, stop in ((play.Lost, 50), (KeyboardInterrupt, 50), (play.Lost, 160)):
            code, said = self.command(Stand(stop=stop, error=error), '--samples', '2', '--out', out)
            self.assertEqual(code, 1)
            with open(out, encoding='utf-8') as f:
                done = len(f.readlines())
            os.remove(out)
            self.assertEqual(done, stop)
            self.assertIn(f'Unfinished: {done} of 320 answers.', said)
            self.assertLess(said.index('Unfinished'), said.index('Unusable replies'))
            self.assertIn('This counts choices.', said)
            self.assertNotRegex(said, r'(?m)^(M\d |(save|walker|both): )')

        # each line is in the file before the next decision is asked, so a killed run keeps it
        written = []

        class Reads(Stand):
            def reply(self):
                with open(out, encoding='utf-8') as f:
                    written.append(len(f.readlines()))
                return self.said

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

        def sample(change):
            data = json.loads(json.dumps(self.data))
            change(data)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f)

        with mock.patch.object(advice, 'SAMPLE', path):
            stops('sample.json')  # missing
            for text in ('{"cases": [', '[]'):
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                stops('sample.json')
            name = self.data['cases'][3]['name']
            sample(lambda d: d['cases'][3].update(label='useful'))
            stops(f'{name} is stored as useful, and judged as waste')
            sample(lambda d: d['cases'][3].pop('state'))
            stops(name)
            sample(lambda d: d['cases'][3].update(state='nothing'))
            stops(name)
            sample(lambda d: d['cards'].pop('Restless Reef'))
            stops('asks the table for "card Restless Reef"')
        # a run that got no answer leaves no empty file in the way of the next one
        self.assertEqual(self.command(Stand(stop=0), '--out', out)[0], 1)
        self.assertFalse(os.path.exists(out))

    def test_no_private_text(self):
        with open(advice.SAMPLE, encoding='utf-8') as f:
            text = f.read()
        found = re.search(
            r'/Users/|/home/|[A-Z]:\\|~/|://|www\.|\b[0-9a-f]{16,}\b|\bsk-|@\w+\.\w', text
        )
        self.assertIsNone(found, found and found[0])


if __name__ == '__main__':
    unittest.main()
