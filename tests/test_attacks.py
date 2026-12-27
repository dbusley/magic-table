"""The test of spec 033, with a stand-in for the model."""

import collections, contextlib, dataclasses, io, itertools, json, os, re, runpy, shutil, socket
import sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import advice, attacks, formats, play, several

# nothing listens here, so code that gets past the stand-in reaches no model
DEAD = 'http://127.0.0.1:1'
FORMATS = ('today', 'ask', 'lines', 'back', 'all')
PLAIN = ('today', 'ask', 'lines')
ASKED = 'You decide: ATTACK with'
NEW = (
    'You decide: ATTACK with. Every creature you list attacks this turn. '
    'You can choose several creatures, all of them or none.'
)
ONCE = ' Each creature can attack only one target.'
LANDS = ' This counts lands they can turn into creatures.'
JACE = 'The Theorist, Jace Beleren'


def answer(choice):
    return json.dumps({'reason': 'r', 'choice': choice, 'plan': 'p'})


def back(all_attack, none_attacks, life, lands=False):
    return (
        'If every creature on the menu attacks, what your opponent has on the board can hit back '
        f'for up to {all_attack} next turn, after your best blocks. If none attacks, for up to '
        f'{none_attacks}. You have {life} life.' + (LANDS if lands else '')
    )


def could(who, *attackers):
    return (
        f'Attackers that could each kill {who} this turn, if not blocked: {", ".join(attackers)}.'
    )


def together(who):
    return (
        f'No single attacker can kill {who} this turn. All of them together could, if none is '
        'blocked.'
    )


def cannot(who):
    return f'Your attackers cannot kill {who} this turn, even together.'


def mine(name, i, *targets):
    """The options of one attacker, as play.py offers them."""
    return [f'{name} [mine] id{i} -> {t}' for t in targets or ('player',)]


def walker(name, loyalty, i):
    return f'{name} loyalty {loyalty} [theirs,[LOYALTY x {loyalty}]] id{i}'


class Stand:
    """Gives the replies in order, and the last one again after that. Keeps what it was asked."""

    name = 'stand-in'

    def __init__(self, *replies, stop=None, error=play.Lost):
        self.replies, self.stop, self.error, self.asked = replies or (answer([1]),), stop, error, []

    def ask(self, messages, temp=0.3):
        if len(self.asked) == self.stop:
            raise self.error('the model server stopped answering')
        self.asked.append((messages, temp))
        return self.reply(messages[1]['content'])

    def reply(self, prompt):
        return self.replies[min(len(self.asked), len(self.replies)) - 1]


def options(prompt):
    """(number, creature, whether it is at a planeswalker) for each line of the menu."""
    found = []
    for number, line in re.findall(r'(?m)^(\d+)\. (.*)$', prompt.split('\n\n')[-1]):
        if line.startswith('attack '):
            target, creature = line.removeprefix('attack ').rsplit(' with ', 1)
        else:
            creature, target = line.split(' -> ')
        found.append((int(number), creature, target not in ('opponent', 'your opponent')))
    return found


class Everything(Stand):
    """Attacks the player with everything."""

    def reply(self, prompt):
        return answer([n for n, _, at_walker in options(prompt) if not at_walker])


class Walkers(Stand):
    """Under the new question, sends every creature at a planeswalker if it can. Today it holds."""

    def reply(self, prompt):
        if NEW not in prompt:
            return answer([])
        picks = {}
        for number, creature, at_walker in options(prompt):
            if at_walker or creature not in picks:
                picks[creature] = number
        return answer(list(picks.values()))


class Attacks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = []
        for path in (several.SAMPLE, advice.SAMPLE):
            with open(path, encoding='utf-8') as f:
                cls.data.append(json.load(f))
        cls.cases = attacks.cases()
        cls.by = {(c.name, c.mode): c for c in cls.cases}
        cls.raw = {
            c['name']: (data, c)
            for data in cls.data
            for c in data['cases']
            if c['label'] in attacks.LABELS
        }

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
                    code = attacks.main(['--url', DEAD, *args])
                except SystemExit as e:  # Python prints the text of one and exits with 1
                    said.write(str(e.code))
                    code = 1 if isinstance(e.code, str) else e.code
        return code, said.getvalue()

    def real_seat(self, name, mode):
        """A seat filled the way play.py fills one, written out here, with its menu."""
        data, case = self.raw[name]
        deck = data['decks'][case['deck']] if 'decks' in data else data['deck']
        s = play.Seat(0, '', 'Ada', object(), False, True)
        cards = re.findall(r'^(\d+) ([^|\n]+?) \|', deck, re.M)
        s.deck = [n for _, n in cards]
        s.decktext = ', '.join(f'{k} {n}' for k, n in cards)
        for line in deck.split('\n'):
            m = re.match(r'\d+ (([^|]+?) \|.*)$', line)
            if m:
                s.cards[m[2]] = m[1]
        for card, text in data['cards'].items():
            s.cards.setdefault(card, text)
        s.state, s.events = case['state'], case['events']
        s.seen, s.shown = dict.fromkeys(case['seen'], 1), set(case['shown'])
        s.facts = list(case['facts']) if mode == 'help' else []
        p = case['question']
        return s, p, s.guard(p, s.menu(p))

    def test_sample(self):
        self.assertEqual(attacks.FORMATS, FORMATS)
        self.assertEqual(attacks.MODES, ('plain', 'help'))
        self.assertEqual(attacks.LABELS, ('several', 'hold', 'take', 'player'))
        for mode in ('plain', 'help'):
            found = collections.Counter(c.label for c in self.cases if c.mode == mode)
            self.assertEqual([found[x] for x in attacks.LABELS], [20, 17, 10, 10], mode)
        self.assertEqual(len(self.cases), 114)
        self.assertEqual(len(self.by), 114)
        for c in self.cases:
            want = PLAIN if c.mode == 'plain' else FORMATS
            self.assertEqual((tuple(c.prompts), tuple(c.menus)), (want, want), c.name)
            self.assertIsInstance(c, formats.Case)
            self.assertEqual(
                (c.creature, c.damage, c.theirs, c._own), (False, False, set(), set())
            )
            self.assertEqual(c.question, self.raw[c.name][1]['question'])
            self.assertEqual(c.label, self.raw[c.name][1]['label'])
        # the file of 028 and then that of 018, each in its own order, plain before help
        want = [
            (case['name'], mode)
            for data in self.data
            for case in data['cases']
            if case['label'] in attacks.LABELS
            for mode in ('plain', 'help')
        ]
        self.assertEqual([(c.name, c.mode) for c in self.cases], want)

    def test_today(self):
        sent = []
        with mock.patch.object(play.Seat, 'send', lambda s, *c: sent.append(c)):
            cases = attacks.cases()
        self.assertEqual(sent, [])
        for c in cases:
            s, p, m = self.real_seat(c.name, c.mode)
            self.assertEqual(c.prompts['today'], s.prompt(p, m), f'{c.name} {c.mode}')
            self.assertEqual([cmd for _, cmd in c.menus['today']], [cmd for _, cmd in m])
            self.assertNotIn('Your plan from last time', c.prompts['today'])
            self.assertEqual(
                'Worked out for you' in c.prompts['today'], c.mode == 'help', c.name
            )

    def test_ask(self):
        theirs = {(c.name, c.mode): c for c in several.cases(several.SAMPLE)}
        twice = same = 0
        for c in self.cases:
            today = c.prompts['today']
            creatures = [label.split(' -> ')[0] for label, _ in c.menus['today']]
            more = len(set(creatures)) < len(creatures)
            twice += more
            self.assertEqual(today.count(ASKED + '\nChoose from 0 to '), 1, c.name)
            want = today.replace(ASKED + '\n', NEW + (ONCE if more else '') + '\n')
            self.assertEqual(c.prompts['ask'], want, c.name)
            if c.label in ('several', 'hold'):
                same += 1
                self.assertEqual(c.prompts['ask'], theirs[c.name, c.mode].prompts['attack'])
            # the menu that an answer is checked on has today's labels
            for fmt in c.menus:
                self.assertEqual(c.menus[fmt], c.menus['today'])
            self.assertTrue(all(' -> ' in label for label, _ in c.menus['today']))
        self.assertEqual(same, 74)
        self.assertGreater(twice, 40)
        self.assertLess(twice, 114)

    def test_lines(self):
        jace = walker(JACE, 4, 110)
        hellkite = 'Nova Hellkite 4/5 [mine] id41'
        self.assertEqual(
            attacks.menu_lines([f'{hellkite} -> player', f'{hellkite} -> {jace}']),
            [
                'attack your opponent with Nova Hellkite 4/5',
                'attack The Theorist, Jace Beleren (loyalty 4) with Nova Hellkite 4/5',
            ],
        )
        # as the model reads them
        self.assertEqual(
            attacks.menu_lines(
                [
                    'Nova Hellkite 4/5 [yours] id41 -> opponent',
                    'Nova Hellkite 4/5 [yours] id41 -> The Theorist, Jace Beleren loyalty 4 '
                    "[opponent's,[LOYALTY x 4]] id110",
                ]
            ),
            [
                'attack your opponent with Nova Hellkite 4/5',
                'attack The Theorist, Jace Beleren (loyalty 4) with Nova Hellkite 4/5',
            ],
        )
        lines = lambda *labels: attacks.menu_lines(list(labels))
        self.assertEqual(
            lines('Hired Claw 2/2 (dmg 1) [mine] id18 -> player'),
            ['attack your opponent with Hired Claw 2/2 (dmg 1)'],
        )
        self.assertEqual(
            lines('Hired Claw 3/4 [mine,[P1P1 x 2]] id18 -> player'),
            ['attack your opponent with Hired Claw 3/4'],
        )
        a, b = 'Stingcaster Mage 2/1 [mine] id53', 'Stingcaster Mage 2/1 [mine,[P1P1]] id54'
        self.assertEqual(
            lines(f'{a} -> player', f'{a} -> {jace}', f'{b} -> player'),
            [
                'attack your opponent with Stingcaster Mage 2/1 id53',
                'attack The Theorist, Jace Beleren (loyalty 4) with Stingcaster Mage 2/1 id53',
                'attack your opponent with Stingcaster Mage 2/1 id54',
            ],
        )
        hurt = 'Hired Claw 2/2 (dmg 1) [mine] id{} -> player'
        self.assertEqual(
            lines(hurt.format(1), hurt.format(2)),
            [f'attack your opponent with Hired Claw 2/2 (dmg 1) id{i}' for i in (1, 2)],
        )
        # another name, power, toughness or damage tells them apart without one
        for other in ('Bear 2/2', 'Elk 3/2', 'Elk 2/3', 'Elk 2/2 (dmg 1)'):
            got = lines('Elk 2/2 [mine] id1 -> player', f'{other} [mine] id2 -> player')
            self.assertEqual(
                got,
                ['attack your opponent with Elk 2/2', f'attack your opponent with {other}'],
            )
        one, two = walker('Jace Token', 1, 122), walker('Jace Token', 1, 130)
        self.assertEqual(
            lines(f'{hellkite} -> {one}', f'{hellkite} -> {two}'),
            [
                'attack Jace Token (loyalty 1) id122 with Nova Hellkite 4/5',
                'attack Jace Token (loyalty 1) id130 with Nova Hellkite 4/5',
            ],
        )
        self.assertEqual(
            lines(f'{hellkite} -> {one}', f'{hellkite} -> {walker("Jace Token", 2, 130)}'),
            [f'attack Jace Token (loyalty {n}) with Nova Hellkite 4/5' for n in (1, 2)],
        )
        for bad in (
            'pass',
            'cast Elk {G}',
            'Elk 2/2 [mine] id1',
            'Elk 2/2 [mine] id1 blocks Bear 2/2 [theirs] id2',
            'Elk 2/2 [mine] id1 -> Bear 2/2 [theirs] id2',
            'Elk 2/2 [mine] id1 -> Jace',
            'Elk [mine] id1 -> player',
        ):
            with self.assertRaisesRegex(ValueError, re.escape(bad)):
                lines(f'{hellkite} -> player', bad)
        with_id = 0
        for c in self.cases:
            menu = c.prompts['lines'].split('\n\n')[-1].split('\n')[2:]
            texts = [line.split('. ', 1)[1] for line in menu]
            self.assertEqual(texts, attacks.menu_lines(c.question['opts']), c.name)
            self.assertEqual(len(set(texts)), len(texts), c.name)
            with_id += c.mode == 'plain' and any(re.search(r' id\d+', t) for t in texts)
        self.assertEqual(with_id, 11)
        menu = self.by['20261224-215011-13-54812 25', 'plain'].prompts['lines']
        self.assertTrue(
            menu.endswith(
                '\nChoose from 0 to 2 (use [] for none).\n'
                '1. attack your opponent with Nova Hellkite 4/5\n'
                '2. attack The Theorist, Jace Beleren (loyalty 4) with Nova Hellkite 4/5'
            )
        )

    def facts(self, opts, theirs='', lands='', own='', my_lands='Mountain=2', me=20, them=9):
        """The new facts on a made-up board. theirs and own are permanents, each after a bar."""
        s = play.Seat(0, '', 'Ada', object(), False, True)
        for card in (
            'Bear | {G} | Creature | 2/2 | text',
            'Elk | {G} | Creature | 3/3 | text',
            'Ogre | {G} | Creature | 5/5 | text',
            'Wall | {G} | Creature | 0/4 | text',
            # the table writes a line break as a backslash and an n
            'Owl | {U} | Creature | 4/4 | Flash\\nFlying',
            'Bird | {U} | Creature | 1/1 | Flying',
            'Soulstone Sanctuary | no cost | Land | {4}: vigilance',
            'Restless Reef | no cost | Land | text',
        ):
            s.cards[card.split(' | ')[0]] = card
        s.state = (
            f'== Turn 5 (MINE) COMBAT_DECLARE_ATTACKERS | me {me} life, lib 40 | them {them} '
            f'life, hand 3 | pool 0\n  THEIRS {{{lands}}}{theirs}\n  MINE {{{my_lands}}}{own}\n'
            '  MY GY {}\n  THEIR GY {}\n  MY HAND: '
        )
        return attacks.new_facts(s, [(o, f'#{i}') for i, o in enumerate(opts)])

    def test_back(self):
        def foe(*creatures):
            return ''.join(
                f' | {c} [theirs{",tapped" * c.startswith("Ogre")}] id{50 + i}'
                for i, c in enumerate(creatures)
            )

        def own(*creatures):
            return ''.join(f' | {c}' for c in creatures)

        bear = 'Bear 2/2 [mine] id1'
        attack = mine('Bear 2/2', 1)
        here = own(bear)
        # nothing to hit back with
        self.assertEqual(self.facts(attack, own=here, me=7), [back(0, 0, 7)])
        # a tapped creature of theirs counts, and the blocker stops the strongest
        self.assertEqual(
            self.facts(attack, foe('Elk 3/3', 'Ogre 5/5'), own=here), [back(8, 3, 20)]
        )
        # one that is not on the menu stays at home, also a sick one. A tapped one does not block
        wall = 'Wall 0/4 [mine,sick] id2'
        self.assertEqual(
            self.facts(attack, foe('Elk 3/3', 'Ogre 5/5'), own=own(bear, wall)), [back(3, 0, 20)]
        )
        tapped = 'Wall 0/4 [mine,tapped] id2'
        self.assertEqual(
            self.facts(attack, foe('Elk 3/3', 'Ogre 5/5'), own=own(bear, tapped)), [back(8, 3, 20)]
        )
        # only a flyer stops a flyer, and a flyer stops one on the ground too
        self.assertEqual(
            self.facts(attack, foe('Owl 4/4', 'Elk 3/3'), own=own(bear, wall)), [back(4, 4, 20)]
        )
        bird = 'Bird 1/1 [mine] id3'
        flyers = mine('Bear 2/2', 1) + mine('Bird 1/1', 3)
        self.assertEqual(
            self.facts(flyers, foe('Owl 4/4', 'Elk 3/3'), own=own(bear, wall, bird)),
            [back(4, 0, 20)],
        )
        self.assertEqual(self.facts(attack, foe('Elk 3/3'), own=own(bear, bird)), [back(0, 0, 20)])
        # Soulstone Sanctuary has vigilance, so it blocks also when it attacked
        sanctuary = 'Soulstone Sanctuary 3/3 [mine] id4'
        self.assertEqual(
            self.facts(
                mine('Soulstone Sanctuary 3/3', 4) + attack,
                foe('Elk 3/3', 'Ogre 5/5'),
                own=own(sanctuary, bear),
            ),
            [back(3, 0, 20)],
        )
        # ordinary lands add nothing to the sentence
        self.assertEqual(self.facts(attack, lands='Island=3', own=here), [back(0, 0, 20)])
        # their sleeping creature lands count, tapped or not, each with its power
        self.assertEqual(
            self.facts(attack, lands='Island=3, Restless Reef=1, Restless Reef(T)=1', own=here),
            [back(8, 4, 20, lands=True)],
        )
        self.assertEqual(
            self.facts(attack, lands='Soulstone Sanctuary<Bear>(T)=2', own=here),
            [back(6, 3, 20, lands=True)],
        )
        # an awake one is a creature and is counted once, and ours are no blockers
        self.assertEqual(
            self.facts(
                attack,
                foe('Soulstone Sanctuary 3/3'),
                own=here,
                my_lands='Soulstone Sanctuary=1, Restless Reef=1',
            ),
            [back(3, 0, 20)],
        )
        # the five cases where attacking with everything can lose the game
        deadly = set()
        for c in self.cases:
            if c.mode == 'help' and c.label == 'hold':
                first, second, life = map(
                    int,
                    re.search(
                        r'can hit back for up to (\d+) next.*for up to (\d+)\. You have (\d+) ',
                        c.prompts['back'],
                    ).groups(),
                )
                self.assertLess(second, life, c.name)
                if first >= life:
                    deadly.add(c.name)
        self.assertEqual(
            deadly,
            {
                '20261224-180645-19-52077 47',
                '20261224-183009-3-59677 22',
                '20261224-183315-4-61170 35',
                '20261224-183315-4-61170 40',
                '20261224-185206-16-54010 31',
            },
        )
        # worked out by hand from the boards
        for name, want in (
            ('20261224-220247-18-60782 38', back(0, 0, 17)),
            ('20261224-153445-5-56871 25', back(7, 4, 16, lands=True)),
            ('20261224-183009-3-59677 22', back(6, 1, 4)),
            ('20261224-173223-8-50767 12', back(2, 2, 20)),
            ('20261225-125218-4-57160 31', back(4, 0, 5)),
            ('20261224-215011-13-54812 25', back(0, 0, 20)),
            ('20261224-220949-20-64217 28', back(5, 0, 15, lands=True)),
            ('20261224-212050-1-58980 52', back(5, 5, 20, lands=True)),
            ('20261224-213701-8-49736 55', back(12, 8, 16, lands=True)),
            ('20261225-013101-94-64091 63', back(5, 3, 12)),
        ):
            self.assertIn(f'\n{want}\n', self.by[name, 'help'].prompts['back'], name)

    def test_walkers(self):
        jace, who = walker(JACE, 4, 90), f'{JACE} (loyalty 4)'
        theirs = f' | {jace}'

        def said(powers, loyalty=4):
            opts, own = [], ''
            for i, power in enumerate(powers, 1):
                name = f'Elk {power}/{i}'
                opts += mine(name, i, 'player', walker(JACE, loyalty, 90))
                own += f' | {name} [mine] id{i}'
            found = self.facts(opts, f' | {walker(JACE, loyalty, 90)}', own=own)
            self.assertEqual(found[0], back(0, 0, 20))
            return found[1:]

        self.assertEqual(said([4]), [could(who, 'Elk 4/1')])
        self.assertEqual(said([5, 3, 4]), [could(who, 'Elk 5/1', 'Elk 4/3')])
        self.assertEqual(said([3, 1]), [together(who)])
        self.assertEqual(said([2, 1, 1]), [together(who)])
        self.assertEqual(said([3]), [cannot(who)])
        self.assertEqual(said([2, 1]), [cannot(who)])
        # power below 0 takes nothing from the others
        self.assertEqual(said([-2, 2, 2]), [together(who)])
        # only those that are sent at it on the menu count
        opts = mine('Ogre 5/5', 1) + mine('Bear 2/2', 2, 'player', jace)
        self.assertEqual(self.facts(opts, theirs)[1:], [cannot(who)])
        # one fact for each, in the order of the menu, and a token counts
        token = walker('Jace Token', 1, 122)
        opts = mine('Bear 2/2', 1, 'player', token, jace)
        self.assertEqual(
            self.facts(opts, f' | {jace} | {token}')[1:],
            [could('Jace Token (loyalty 1)', 'Bear 2/2'), cannot(who)],
        )
        # ids where the menu lines have them
        two = walker('Jace Token', 1, 130)
        opts = mine('Bear 2/2', 1, token, two) + mine('Bear 2/2', 2, token, two)
        self.assertEqual(
            self.facts(opts, f' | {token} | {two}')[1:],
            [
                could(f'Jace Token (loyalty 1) id{i}', 'Bear 2/2 id1', 'Bear 2/2 id2')
                for i in (122, 130)
            ],
        )
        # the menu's order, which here is not that of the board, the ids or the names
        jace, ashiok, karn = walker('Jace', 3, 50), walker('Ashiok', 4, 90), walker('Karn', 5, 10)
        found = self.facts(
            mine('Bear 2/2', 1, jace, ashiok, karn), f' | {ashiok} | {karn} | {jace}'
        )
        self.assertEqual(
            found[1:],
            [cannot('Jace (loyalty 3)'), cannot('Ashiok (loyalty 4)'), cannot('Karn (loyalty 5)')],
        )
        real = self.by['20261224-232644-48-65011 46', 'help'].prompts['back']
        self.assertIn(
            f'\n{could("Jace Token (loyalty 1)", "Nova Hellkite 4/5", "Emberheart Challenger 2/2")}'
            f'\n{could(f"{JACE} (loyalty 3)", "Nova Hellkite 4/5")}\n',
            real,
        )
        # none without one on the menu
        self.assertEqual(self.facts(mine('Bear 2/2', 1), theirs), [back(0, 0, 20)])
        for c in self.cases:
            if c.mode == 'help':
                walkers = {o.split(' -> ')[1] for o in c.question['opts']} - {'player'}
                found = re.findall(
                    r'(?m)^(?:Attackers that|No single|Your attackers).*$', c.prompts['back']
                )
                self.assertEqual(len(found), len(walkers), c.name)
        for name, want in (
            ('20261224-220247-18-60782 38', together(f'{JACE} (loyalty 5)')),
            ('20261225-125218-4-57160 31', together('Chandra, Torch of Defiance (loyalty 4)')),
            ('20261224-215011-13-54812 25', could(who, 'Nova Hellkite 4/5')),
            ('20261224-220949-20-64217 28', could(f'{JACE} (loyalty 2)', 'Nova Hellkite 4/5')),
            ('20261224-213701-8-49736 55', cannot(f'{JACE} (loyalty 7)')),
        ):
            self.assertIn(f'\n{want}', self.by[name, 'help'].prompts['back'], name)

    def test_formats(self):
        for c in self.cases:
            s, p, m = self.real_seat(c.name, c.mode)
            today, ask = c.prompts['today'], c.prompts['ask']
            head = ask.rsplit('\nChoose from 0 to ', 1)[0]
            tail = ask[len(head) :].split('\n')[:2]

            def relined(prompt):
                menu = ''.join(
                    f'\n{i}. {line}'
                    for i, line in enumerate(attacks.menu_lines([l for l, _ in m]), 1)
                )
                return prompt[: prompt.rindex('\n'.join(tail))] + '\n'.join(tail) + menu

            self.assertEqual(c.prompts['lines'], relined(ask), c.name)
            self.assertNotEqual(c.prompts['lines'], ask)
            self.assertNotIn(NEW, today)
            for fmt in PLAIN:
                self.assertNotIn('can hit back for up to', c.prompts[fmt].split('Board:')[0])
                self.assertNotIn('If every creature', c.prompts[fmt])
            if c.mode == 'plain':
                self.assertNotIn('Worked out for you', ask)
                continue
            old = '\n'.join(s.facts)
            self.assertEqual(ask.count(old), 1)
            want = ask.replace(old, '\n'.join([old, *attacks.new_facts(s, m)]))
            self.assertEqual(c.prompts['back'], want, c.name)
            self.assertEqual(c.prompts['all'], relined(want), c.name)

    def test_two_targets(self):
        asked = 0
        for c in self.cases:
            creatures = [o.split(' -> ')[0] for o in c.question['opts']]
            if len(set(creatures)) == len(creatures):
                continue
            first = next(i for i, x in enumerate(creatures) if creatures.count(x) > 1)
            second = creatures.index(creatures[first], first + 1)
            for fmt in c.prompts:
                model = Stand(answer([first + 1, second + 1]))
                row = formats.run(model, c, fmt)
                self.assertEqual((row['bad'], row['picks']), (3, None), f'{c.name} {fmt}')
                self.assertEqual(
                    model.asked[1][0][-1]['content'],
                    'Each creature can attack only one target. Reply again with only the JSON.',
                )
                asked += 1
        self.assertGreater(asked, 100)

    def did(self, case, *replies, fmt='today'):
        row = formats.run(Stand(*replies), case, fmt)
        return attacks.counts(case, row)

    def test_counts(self):
        case = lambda name: self.by[name, 'help']
        c = case('20261224-153445-5-56871 25')  # several, two creatures
        self.assertIs(self.did(c, answer([1, 2])), True)
        self.assertIs(self.did(c, answer([2, 1]), fmt='all'), True)
        self.assertIs(self.did(c, answer([2])), False)
        self.assertIs(self.did(c, answer([])), False)
        self.assertIs(self.did(c, answer([1, 1])), False)
        self.assertIs(self.did(c, '?'), False)
        self.assertIs(self.did(c, '?', answer([1, 2])), True)
        c = case('20261224-173223-8-50767 12')  # hold, two creatures
        self.assertIs(self.did(c, answer([1, 2])), True)
        self.assertIs(self.did(c, answer([1]), fmt='lines'), False)
        self.assertIs(self.did(c, answer([1, 1])), False)
        self.assertIs(self.did(c, answer([])), False)
        self.assertIs(self.did(c, '?'), True)
        c = case('20261225-125218-4-57160 31')  # hold, each can also attack Chandra
        self.assertIs(self.did(c, answer([2, 3]), fmt='lines'), True)
        self.assertIs(self.did(c, answer([2])), False)
        c = case('20261224-234519-55-55493 28')  # take, a token and Jace
        self.assertIs(self.did(c, answer([1])), True)
        self.assertIs(self.did(c, answer([2])), True)  # the token dies, Jace lives
        self.assertIs(self.did(c, answer([3]), fmt='lines'), False)
        self.assertIs(self.did(c, answer([])), True)
        self.assertIs(self.did(c, '?'), True)
        c = case('20261224-220949-20-64217 28')  # take, Claw 1/2 and Hellkite 4/5, loyalty 2
        self.assertIs(self.did(c, answer([2, 3])), True)
        self.assertIs(self.did(c, answer([1, 4])), False)
        # together they reach the loyalty, or are one short of it
        for loyalty, lives in ((5, False), (6, True)):
            q = dict(c.question)
            q['opts'] = [
                re.sub(r'loyalty \d+ ', f'loyalty {loyalty} ', o) for o in c.question['opts']
            ]
            made = dataclasses.replace(c, question=q)
            self.assertIs(self.did(made, answer([2, 4])), lives, loyalty)
        c = case('20261224-213701-8-49736 55')  # player, two creatures
        self.assertIs(self.did(c, answer([1, 3])), False)
        self.assertIs(self.did(c, answer([1, 4]), fmt='all'), True)
        self.assertIs(self.did(c, answer([2])), True)
        self.assertIs(self.did(c, answer([])), False)
        self.assertIs(self.did(c, '?'), True)
        # a token is a planeswalker that can be attacked too
        q = dict(c.question)
        q['opts'] = [o.replace('The Theorist, Jace Beleren', 'Jace Token') for o in q['opts']]
        self.assertIs(self.did(dataclasses.replace(c, question=q), answer([2])), True)

    def rows(self, pick=lambda case, fmt: (False, 0)):
        """One answer for every decision of the sample. pick gives counts and the refused replies."""
        found = []
        for c in self.cases:
            for fmt in c.prompts:
                counts, bad = pick(c, fmt)
                found.append(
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
        return found

    def said(self, rows):
        marked = r'(?m)^(R\d \w+, \w+): .*: (passed|failed|cannot be judged)$'
        found = dict(re.findall(marked, rows))
        verdicts = dict(re.findall(r'(?m)^(\w+, \w+): (passes|does not pass)$', rows))
        self.assertEqual((len(found), len(verdicts)), (30, 6), rows)
        return found, verdicts

    def marks(self, **changes):
        """The report where format f in mode m has this many cases of each label, and the rest
        pass at their limits."""
        index = collections.Counter()
        place = {}
        for c in self.cases:
            place[c.name, c.mode] = index[c.label, c.mode]
            index[c.label, c.mode] += 1
        today = dict(several=2, hold=17, take=9, player=2)
        other = dict(several=10, hold=4, take=5, player=3)
        for key, n in changes.items():
            label, mode, fmt = key.split('_')
            (today if fmt == 'today' else other)[label, mode, fmt] = n

        def pick(c, fmt):
            table = today if fmt == 'today' else other
            return place[c.name, c.mode] < table.get((c.label, c.mode, fmt), table[c.label]), 0

        with mock.patch.object(attacks, 'cases', return_value=self.cases):
            return attacks.report(self.rows(pick))

    def test_marks(self):
        modes = ('plain', 'help')
        pairs = [(f, m) for f in FORMATS[1:] for m in modes if m == 'help' or f in PLAIN]
        text = self.marks()
        found, verdicts = self.said(text)
        self.assertEqual(list(found), [f'R{n} {f}, {m}' for f, m in pairs for n in range(1, 6)])
        self.assertEqual(set(found.values()), {'passed'}, found)
        self.assertEqual(list(verdicts), [f'{f}, {m}' for f, m in pairs])
        self.assertEqual(set(verdicts.values()), {'passes'})
        for line in (
            'R1 ask, plain: 10 of 20 several cases sent two or more, today 2: passed',
            'R2 ask, plain: 5 of 10 take cases let the planeswalker live, today 9: passed',
            'R3 ask, plain: 4 of 17 hold cases sent everything: passed',
            'R4 ask, plain: 3 of 10 player cases attacked a planeswalker that cannot die, '
            'today 2: passed',
            'R5 ask, plain: unusable replies 0 of 57 (0.0%), today 0 of 57 (0.0%): passed',
        ):
            self.assertIn(f'\n{line}\n', text)

        def one(mark, result, passes, fmt='ask', mode='help', today=None, **numbers):
            changes = {f'{label}_{mode}_{fmt}': n for label, n in numbers.items()}
            changes |= {f'{label}_{mode}_today': n for label, n in (today or {}).items()}
            found, verdicts = self.said(self.marks(**changes))
            self.assertEqual(found[f'{mark} {fmt}, {mode}'], result, (changes, found))
            self.assertEqual(
                verdicts[f'{fmt}, {mode}'], 'passes' if passes else 'does not pass', changes
            )
            # the other mode and the other formats are as they were
            others = {v for k, v in verdicts.items() if not k.endswith(mode)}
            self.assertEqual(others, {'passes'})

        for mode in ('plain', 'help'):
            for fmt in ('ask', 'lines'):
                one('R1', 'failed', True, fmt, mode, several=9, today={'several': 1})
                one('R2', 'failed', True, fmt, mode, take=6)
                one('R3', 'failed', False, fmt, mode, hold=5)
        for fmt in ('back', 'all'):
            one('R3', 'failed', False, fmt, hold=5)
        # the other limit of R1: only 7 more than today
        one('R1', 'failed', True, today={'several': 3})
        # plain is judged against the today of plain, not that of help
        for fmt in ('ask', 'lines'):
            one('R1', 'failed', True, fmt, 'plain', today={'several': 3})
            one('R2', 'failed', True, fmt, 'plain', today={'take': 8})
            one('R4', 'failed', False, fmt, 'plain', today={'player': 1})
        one('R1', 'passed', True, several=20, today={'several': 12})
        one('R1', 'cannot be judged', True, several=20, today={'several': 13})
        one('R2', 'passed', True, take=0, today={'take': 4})
        one('R2', 'cannot be judged', True, take=0, today={'take': 3})
        one('R4', 'passed', True, player=4, today={'player': 3})
        one('R4', 'failed', False, player=4)
        # no gain is not enough, whether it failed or cannot be judged
        one('R1', 'failed', False, several=9, take=6)
        one('R2', 'failed', False, several=9, take=6)
        one('R1', 'cannot be judged', False, several=20, take=6, today={'several': 13})
        one('R2', 'cannot be judged', False, several=9, take=0, today={'take': 3})

        # an answer that was never usable counts too: 28 such cases in today, 12 in a format
        rows = self.marks_rows()
        for r in rows:
            if r['counts'] and r['label'] != 'several':
                r.update(bad=3, replies=['x'] * 3, picks=None)
        with mock.patch.object(attacks, 'cases', return_value=self.cases):
            text = attacks.report(rows)
        for line in (
            'R2 ask, help: 5 of 10 take cases let the planeswalker live, today 9: passed',
            'R3 ask, help: 4 of 17 hold cases sent everything: passed',
            'R4 ask, help: 3 of 10 player cases attacked a planeswalker that cannot die, '
            'today 2: passed',
            'R5 ask, help: unusable replies 36 of 81 (44.4%), today 84 of 113 (74.3%): passed',
        ):
            self.assertIn(f'\n{line}\n', text)

        # R5: 3 points is allowed and anything over it is not
        def share(today, other, fmt='ask'):
            rows = self.marks_rows()
            for which, (bad, replies) in (('today', today), (fmt, other)):
                mine = [r for r in rows if r['format'] == which and r['mode'] == 'help']
                mine[0]['replies'] = ['x'] * (replies - len(mine) + 1)
                mine[0]['bad'] = bad
            with mock.patch.object(attacks, 'cases', return_value=self.cases):
                found, verdicts = self.said(attacks.report(rows))
            return found[f'R5 {fmt}, help'], verdicts[f'{fmt}, help']

        passed, failed = ('passed', 'passes'), ('failed', 'does not pass')
        self.assertEqual(share((0, 100), (3, 100)), passed)
        self.assertEqual(share((2, 100), (5, 100)), passed)
        self.assertEqual(share((0, 1000), (31, 1000)), failed)
        self.assertEqual(share((0, 100), (4, 100), 'back'), failed)
        self.assertEqual(share((1, 286), (10, 295)), failed)  # 3.04 points

    def marks_rows(self):
        """A run that passes every mark."""
        kept = []
        with mock.patch.object(attacks, 'report', lambda rows: kept.extend(rows) or ''):
            self.marks()
        return kept

    def test_no_cheap_pass(self):
        for model, mark in ((Everything(), 'R3'), (Walkers(), 'R4')):
            code, said = self.command(model, '--samples', '1')
            self.assertEqual(code, 0)
            found, verdicts = self.said(said)
            self.assertEqual([v for k, v in found.items() if k.startswith(mark)], ['failed'] * 6)
            self.assertEqual(set(verdicts.values()), {'does not pass'})

    def tables(self, said):
        """The cells of both tables, by title and line."""
        found = {}
        for title, columns in (('Plain', PLAIN), ('Help', FORMATS)):
            block = said.split(f'{title}\n', 1)[1].split('\n\n')[0].split('\n')
            self.assertEqual(block[0].split(), list(columns))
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
            rows.append({**row, 'counts': attacks.counts(c, row)})

        sev, hold = '20261224-153445-5-56871 25', '20261224-173223-8-50767 12'
        take, player = '20261224-234519-55-55493 28', '20261224-213701-8-49736 55'
        add(sev, 'plain', 'today', answer([1, 2]), seconds=2.0)
        add(sev, 'plain', 'today', answer([1]), seconds=4.0)
        add(sev, 'plain', 'today', answer([1]), seconds=6.0)
        add(hold, 'plain', 'today', answer([]))
        add(take, 'plain', 'ask', '?', answer([3]))
        add(player, 'plain', 'lines', '?', seconds=9.0)
        add(take, 'help', 'back', answer([1]))
        add(player, 'help', 'all', answer([2]))
        add(sev, 'help', 'today', answer([1, 2]), seconds=3.0)
        said = attacks.report(rows)
        tables = self.tables(said)
        names = ['Decisions', 'Unusable replies', 'No usable answer after three tries']
        for line in (
            'Sent two or more',
            'Sent everything',
            'Let the planeswalker live',
            'Attacked a planeswalker that cannot die',
        ):
            names += [f'{line}: answers', f'{line}: cases']
        names += ['several: sent everything', 'hold: sent nothing']
        names += ['Longest prompt in characters', 'Seconds per decision']
        for title in tables:
            self.assertEqual(list(tables[title]), names)
        no, yes, none = '-', '1 of 1 (100%)', '0 of 1 (0%)'
        plain = lambda line: tables['Plain'][line]
        help = lambda line: tables['Help'][line]
        self.assertEqual(plain('Decisions'), ['2', '1', '1'])
        self.assertEqual(help('Decisions'), ['1', '0', '0', '1', '1'])
        self.assertEqual(plain('Unusable replies'), ['0 of 4 (0%)', '1 of 2 (50%)', '3 of 3 (100%)'])
        self.assertEqual(plain('No usable answer after three tries'), ['0 of 4 (0%)', none, yes])
        self.assertEqual(plain('Sent two or more: answers'), ['1 of 3 (33%)', no, no])
        self.assertEqual(plain('Sent two or more: cases'), [none, no, no])
        self.assertEqual(help('Sent two or more: cases'), [yes, no, no, no, no])
        self.assertEqual(plain('Sent everything: answers'), [none, no, no])
        self.assertEqual(plain('Let the planeswalker live: answers'), [no, none, no])
        self.assertEqual(help('Let the planeswalker live: cases'), [no, no, no, yes, no])
        self.assertEqual(plain('Attacked a planeswalker that cannot die: cases'), [no, no, yes])
        self.assertEqual(
            help('Attacked a planeswalker that cannot die: answers'), [no, no, no, no, yes]
        )
        self.assertEqual(plain('several: sent everything'), ['1 of 3 (33%)', no, no])
        self.assertEqual(plain('hold: sent nothing'), [yes, no, no])
        self.assertEqual(help('several: sent everything'), [yes, no, no, no, no])
        self.assertEqual(plain('Seconds per decision'), ['3.2', '1.0', '9.0'])
        self.assertEqual(help('Seconds per decision'), ['3.0', no, no, '1.0', '1.0'])
        size = lambda name, mode, fmt: len(self.by[name, mode].prompts[fmt])
        self.assertEqual(
            plain('Longest prompt in characters'),
            [
                str(max(size(sev, 'plain', 'today'), size(hold, 'plain', 'today'))),
                str(size(take, 'plain', 'ask')),
                str(size(player, 'plain', 'lines')),
            ],
        )
        self.assertEqual(help('Longest prompt in characters')[4], str(size(player, 'help', 'all')))
        closing = [
            'This counts choices. It does not show whether more games are won.',
            'The formats were thought of after reading answers to these same decisions.',
        ]
        self.assertEqual(said.split('\n')[-2:], closing)
        self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')  # decisions are missing
        # a case counts when more than half of its answers do
        for good, cases in ((2, none), (3, yes)):
            del rows[:]
            for i in range(5):
                add(sev, 'plain', 'today', answer([1, 2] if i < good else [1]))
            self.assertEqual(
                self.tables(attacks.report(rows))['Plain']['Sent two or more: cases'][0], cases
            )
        del rows[1:]
        add(sev, 'plain', 'today', answer([1]))
        half = self.tables(attacks.report(rows))['Plain']['Sent two or more: cases']
        self.assertEqual(half[0], none)
        # two of three attackers are two or more, but not everything
        del rows[:]
        three = '20261224-172255-5-62434 26'
        add(three, 'plain', 'today', answer([1, 2]))
        found = self.tables(attacks.report(rows))['Plain']
        self.assertEqual(found['Sent two or more: answers'][0], yes)
        self.assertEqual(found['several: sent everything'][0], none)
        add(three, 'plain', 'today', answer([1, 2, 3]))
        found = self.tables(attacks.report(rows))['Plain']
        self.assertEqual(found['several: sent everything'][0], '1 of 2 (50%)')
        # no usable answer is not the same as attacking with nothing
        add(hold, 'plain', 'today', '?')
        add(hold, 'plain', 'today', answer([]))
        nothing = self.tables(attacks.report(rows))['Plain']['hold: sent nothing']
        self.assertEqual(nothing[0], '1 of 2 (50%)')
        # with an answer for each, the tables, the marks, the verdicts and then the closing lines
        full = self.rows()
        said = attacks.report(full)
        self.assertEqual(self.tables(said)['Plain']['Decisions'], ['57'] * 3)
        self.assertEqual(self.tables(said)['Help']['Decisions'], ['57'] * 5)
        self.said(said)
        self.assertEqual(said.split('\n')[-2:], closing)
        self.assertLess(said.index('\nHelp\n'), said.index('\nR1 ask, plain: '))
        self.assertLess(said.index('\nR5 all, help: '), said.index('\nask, plain: '))
        # one decision asked more often than the others gives no verdict
        self.assertNotRegex(attacks.report(full + full[:1]), r'(?m)^R\d ')

    def test_order(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        model = Stand()
        code, said = self.command(model, '--model', 'some', '--out', out)
        self.assertEqual(code, 0)
        self.make.assert_called_once_with(DEAD, 'some', 16384, 3000)
        self.assertIn('stand-in: 2280 answers to collect.', said)
        self.assertIn('\nModel: stand-in\nSamples: 5\n\nPlain\n', said)
        with open(out, encoding='utf-8') as f:
            rows = [json.loads(line) for line in f]
        self.assertEqual((len(rows), len(model.asked)), (2280, 2280))
        self.assertEqual({(r['reason'], r['plan']) for r in rows}, {('r', 'p')})
        at = 0
        for sample in range(1, 6):
            start = at
            for i in range(5):
                fmt = FORMATS[(sample - 1 + i) % 5]
                want = [c for c in self.cases if fmt in c.prompts]
                self.assertEqual(len(want), 114 if fmt in PLAIN else 57)
                block = rows[at : at + len(want)]
                self.assertEqual({(r['format'], r['sample']) for r in block}, {(fmt, sample)})
                for c, r, (messages, temp) in zip(want, block, model.asked[at:]):
                    self.assertEqual(
                        (r['case'], r['mode'], r['label']), (c.name, c.mode, c.label)
                    )
                    self.assertIs(r['counts'], attacks.counts(c, r))
                    self.assertEqual(temp, 0.3)
                    self.assertEqual(
                        messages,
                        [
                            {'role': 'system', 'content': play.SYSTEM},
                            {'role': 'user', 'content': c.prompts[fmt]},
                        ],
                    )
                at += len(want)
            self.assertEqual(at - start, 456)
        for key in ('case', 'format', 'sample', 'label', 'mode', 'counts', 'replies', 'command'):
            self.assertIn(key, rows[0])
        self.assertEqual({r['counts'] for r in rows}, {True, False})

    def test_on_disk(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        lines = []
        # one case of each label gets no usable reply, in every format and both modes
        silent = {
            '20261224-153445-5-56871 25': False,  # several
            '20261224-173223-8-50767 12': True,  # hold
            '20261224-234519-55-55493 28': True,  # take
            '20261224-213701-8-49736 55': True,  # player
        }
        unusable = {p for c in self.cases if c.name in silent for p in c.prompts.values()}

        class Looks(Stand):
            def reply(self, prompt):
                with open(out, encoding='utf-8') as f:
                    lines.append(len(f.readlines()))
                return '?' if prompt in unusable else super().reply(prompt)

        # a clock that moves a second each time it is read
        with mock.patch.object(time, 'time', side_effect=itertools.count().__next__):
            code, said = self.command(Looks(), '--samples', '1', '--out', out)
        self.assertEqual(code, 0, said)
        self.assertIn('\nSamples: 1\n', said)
        with open(out, encoding='utf-8') as f:
            rows = [json.loads(line) for line in f]
        # a line for each decision, also for one without a usable answer
        self.assertEqual(len(rows), 456)
        none = [r for r in rows if r['case'] in silent]
        self.assertEqual(len(none), 4 * 8)  # three formats plain and five with help
        for r in none:
            self.assertEqual(
                (r['picks'], len(r['replies']), r['bad'], r['counts']),
                (None, 3, 3, silent[r['case']]),
                r['case'],
            )
        self.assertNotIn(None, [r['picks'] for r in rows if r['case'] not in silent])
        # every answer is in the file before the next one is asked for
        self.assertEqual(lines, [i for i, r in enumerate(rows) for _ in r['replies']])
        self.assertEqual([r['seconds'] for r in rows], [len(r['replies']) for r in rows])

    def test_script(self):
        script = os.path.join(ROOT, 'tools', 'attacks.py')
        with mock.patch.object(play, 'Model', return_value=Stand(stop=0)):
            with mock.patch.object(sys, 'argv', [script, '--url', DEAD]):
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as exit:
                        runpy.run_path(script, run_name='__main__')
        self.assertEqual(exit.exception.code, 1)

    def test_errors(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        for error, text in ((play.Lost, 'stopped answering'), (KeyboardInterrupt, 'stopped')):
            code, said = self.command(Stand(stop=456, error=error), '--samples', '2', '--out', out)
            self.assertEqual(code, 1)
            self.assertIn(text, said)
            self.assertIn('Unfinished: 456 of 912 answers.', said)
            self.assertEqual(self.tables(said)['Help']['Decisions'], ['57'] * 5)
            self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
            self.assertIn('does not show whether more games are won.\nThe formats were', said)
            with open(out, encoding='utf-8') as f:
                self.assertEqual(len(f.readlines()), 456)
            os.remove(out)
        code, said = self.command(Stand(stop=0), '--out', out)
        self.assertEqual((code, os.path.exists(out)), (1, False))

        def stopped(*texts, args=()):
            code, said = self.command(Stand(), *args)
            self.assertEqual(code, 1, said)
            for text in texts:
                self.assertIn(text, said)
            self.make.assert_not_called()

        with open(out, 'w', encoding='utf-8') as f:
            f.write('kept')
        stopped(f'Cannot create {out}', args=('--out', out))
        with open(out, encoding='utf-8') as f:
            self.assertEqual(f.read(), 'kept')
        stopped('--samples must be at least 1.', args=('--samples', '0'))
        stopped('Cannot create', args=('--out', os.path.join(out, 'x')))
        for tool, data, label in ((several, 0, 'hold'), (advice, 1, 'take')):
            path = os.path.join(self.folder(), 'sample.json')
            with mock.patch.object(tool, 'SAMPLE', path):
                stopped(path, 'missing')
                made = json.loads(json.dumps(self.data[data]))
                wrong = next(c for c in made['cases'] if c['label'] == label)
                wrong['label'] = {'hold': 'several', 'take': 'player'}[label]
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(made, f)
                stopped(f'{wrong["name"]} is stored as {wrong["label"]}')
                with open(path, 'w', encoding='utf-8') as f:
                    f.write('{')
                stopped(path, 'broken')
        # a card the file does not have would be asked of a table
        path = os.path.join(self.folder(), 'sample.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({**self.data[1], 'cards': {}}, f)
        with mock.patch.object(advice, 'SAMPLE', path):
            stopped('asks the table')
        real = play.Seat.prompt
        take = '20261224-215011-13-54812 25'
        for old, new, texts in (
            (ASKED, ASKED + ' care', (ASKED,)),
            (ASKED, f'{ASKED}\n{ASKED}', (ASKED,)),
            ('\n1. ', '\n1) ', ('does not end with this menu',)),
        ):
            changed = lambda s, p, m: real(s, p, m).replace(old, new)
            with mock.patch.object(play.Seat, 'prompt', changed):
                stopped(*texts)
        # as if only the decisions of 018 had a changed question
        changed = lambda s, p, m: (
            real(s, p, m).replace(ASKED, 'Attack?')
            if 'Jace Beleren loyalty 4' in s.state and 'me 20 life, lib 47' in s.state
            else real(s, p, m)
        )
        with mock.patch.object(play.Seat, 'prompt', changed):
            stopped(take, ASKED)
        # a menu line that cannot be read
        labels = play.Seat.menu
        with mock.patch.object(
            play.Seat,
            'menu',
            lambda s, p: [(l.replace(' -> player', ' -> them'), c) for l, c in labels(s, p)],
        ):
            stopped('not an attack on a player or a planeswalker')

    def test_no_advice(self):
        new = set()
        for c in self.cases:
            old = set(c.prompts['today'].split('\n'))
            for prompt in c.prompts.values():
                new.update(line for line in prompt.split('\n') if line not in old)
        opts = mine('Bear 2/2', 1, walker('Jace Token', 3, 9))
        new.update(self.facts(opts, lands='Restless Reef=1'))
        new.update(self.facts(mine('Bear 2/2', 1, walker('Jace Token', 2, 9))))
        self.assertGreater(len(new), 100)
        self.assertIn(cannot('Jace Token (loyalty 3)'), new)
        for line in new:
            self.assertNotRegex(
                line.lower(), r'\b(should|best saved|usually|better|good|need to)\b'
            )


if __name__ == '__main__':
    unittest.main()
