"""Spec 019. Made-up decks and games, but for the checks of rules that name the real ones.

Nothing here may show how a reading does against the pass marks, so the report never runs on the
seven decks."""

import contextlib, io, json, os, re, shutil, socket, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import reading, readings
from reading import Known, Reading

DECKS = os.path.join(ROOT, 'decks')
PROMPTS = os.path.join(ROOT, 'tests', 'prompts')
CARDS_FILE = os.path.join(ROOT, 'tests', 'readings', 'cards.txt')
NOT_SURE = 'not sure'


def read_file(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def write_file(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


REAL = {l.split(' | ')[0]: l for l in read_file(CARDS_FILE).splitlines()}


def card(name, cost, kind, text='', body=None):
    if body is None and 'Creature' in kind:
        body = '1/1'
    return ' | '.join([name, cost, kind] + ([body] if body else []) + [text])


def shown(*lines):
    return {l.split(' | ')[0]: l for l in lines}


def real(*names):
    return {n: REAL[n] for n in names}


def creature(name, cost='{R}'):
    return card(name, cost, 'Creature - Test')


def counter(name, cost='{U}'):
    return card(name, cost, 'Instant', 'Counter target spell.')


def basic(name='Peak', color='R'):
    return card(name, 'no cost', f'Basic Land - {name}', f'({{T}}: Add {{{color}}}.)')


class Temp(unittest.TestCase):
    def folder(self):
        path = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, path)
        return path


class Cards(unittest.TestCase):
    def test_points(self):
        rows = [
            # cost, type, text, points
            ('{X}{U}', 'Legendary Creature - Bird', 'Counter target spell.', (1, 1, 1)),
            ('{x}{U}', 'creature - bird', '', (1, 1, 1)),
            ('{U}', 'Instant', 'Counter target spell. Draw a card.', (1, 2, 6)),
            ('{U}', 'SORCERY', 'COUNTER TARGET spell.', (1, 2, 6)),
            ('{B}', 'Sorcery', 'Destroy all creatures.', (1, 2, 6)),
            ('{X}{B}{B}', 'Sorcery', 'Each creature gets -1/-1. Draw a card.', (1, 2, 6)),
            ('{R}', 'Instant', 'Deals 1 damage to any target and to each creature.', (1, 2, 6)),
            ('{2}{U}', 'Legendary Planeswalker - Jace', 'Draw a card. All creatures.', (1, 2, 2)),
            ('no cost', 'Creature - Test', '', (6, 2, 1)),
            ('{0}', 'Artifact Creature - Test', '', (6, 2, 1)),
            ('{R}', 'Creature - Test', 'Counter target spell. Draw a card.', (6, 2, 1)),
            ('{2/W}', 'Creature - Test', '', (6, 2, 1)),
            ('{1}{R}', 'Creature - Test', '', (4, 3, 1)),
            ('{U/B}{U/B}', 'Creature - Test', '', (4, 3, 1)),
            ('{2}{R}', 'Enchantment Creature - Avatar', '', (2, 3, 2)),
            ('{3}{R}', 'Creature - Test', '', (1, 3, 2)),
            ('{10}', 'Creature - Test', '', (1, 3, 2)),
            ('{1}', 'Creature - Construct Equipment', '', (6, 2, 1)),
            ('{W}', 'Enchantment - Aura', 'When it enters, draw a card.', (4, 2, 1)),
            ('{3}', 'Artifact - Equipment', '', (4, 2, 1)),
            ('{R}', 'Instant', 'Deals 2 damage to any target. Draw a card.', (4, 2, 1)),
            ('{R}', 'Sorcery', 'Deals 2 Damage To Any Target.', (4, 2, 1)),
            ('{U}', 'Instant', 'Draw two cards.', (1, 2, 3)),
            ('{G}', 'Sorcery', 'Put a card into your hand.', (1, 2, 3)),
            ('{B}', 'Instant', 'Destroy target creature.', (1, 2, 2)),
            ('{X}', 'Sorcery', 'Gain X life.', (1, 2, 2)),
            ('{B}', 'Instant', 'Put a +1/+1 counter on target creature.', (1, 2, 2)),
            ('{2}{U}', 'Instant', 'Put eight loyalty counters on a token.', (1, 2, 2)),
            ('{B}', 'Sorcery', 'Target player sacrifices two creatures.', (1, 2, 2)),
            ('{B}', 'Sorcery', 'Target opponent reveals their hand.', (1, 2, 2)),
            ('{1}', 'Artifact', 'Draw a card. Counter target spell. All creatures.', (1, 1, 1)),
            ('{W}', 'Enchantment', 'Exile target permanent.', (1, 1, 1)),
        ]
        for cost, kind, text, points in rows:
            line = card('A', cost, kind, text)
            with self.subTest(line=line):
                self.assertEqual(points, reading._points(*reading._parts(line)))

        def check(lines, kind, sure):
            got = reading.by_cards(shown(*lines))
            self.assertEqual(kind, got.kind)
            self.assertAlmostEqual(sure, got.sure)

        # one card: the products divided by their sum
        check([creature('A')], 'aggro', 6 / 9)
        check([counter('A')], 'control', 6 / 9)
        check([card('A', '{2}{R}', 'Creature - Test')], None, 3 / 7)
        check([card('A', '{3}{R}', 'Creature - Test')], None, 3 / 6)
        # exactly 0.6 is likely: (6, 2, 1) with (2, 3, 2) is (12, 6, 2)
        check([creature('A'), card('B', '{2}{R}', 'Creature - Test')], 'aggro', 12 / 20)
        check([creature('A'), card('B', '{B}', 'Instant', 'x')], None, 6 / 12)
        # the cards multiply
        check([creature('A'), creature('B'), creature('C')], 'aggro', 216 / 225)
        # a name without rules text is no card
        self.assertEqual(reading.by_cards({}), reading.by_cards({'Goblin Token': ''}))
        check([creature('A'), card('B', 'no cost', 'Land', '{T}: Add {R}.')], 'aggro', 6 / 9)
        # a creature with an empty text, and a line break of either sort
        check(['A | {R} | Creature - Test | 1/1 |'], 'aggro', 6 / 9)
        check(
            [card('A', '{U}', 'Instant', 'Choose one\\n• Counter target spell.')], 'control', 6 / 9
        )
        check(
            [card('A', '{U}', 'Instant', 'Choose one\n• Counter target spell.')], 'control', 6 / 9
        )

    def test_colors(self):
        def colors(*lines):
            got = reading.by_cards(shown(*lines))
            self.assertEqual(got.colors, reading.by_library(shown(*lines), []).colors)
            self.assertEqual(got.colors, reading.read(shown(*lines), []).colors)
            return got.colors

        self.assertEqual('', colors())
        self.assertEqual('WU', colors(creature('A', '{2}{U}{W}')))
        self.assertEqual(
            'WUBRG', colors(*[creature(c, '{%s}' % c) for c in ('G', 'R', 'B', 'U', 'W')])
        )
        self.assertEqual('R', colors(creature('A', '{r}')))
        self.assertEqual('', colors(creature('A', '{U/B}{2/W}{G/P}{X}{C}{3}')))
        self.assertEqual('G', colors(creature('A', '{G}{U/B}')))

        def land(text, kind='Land'):
            return card('L', 'no cost', kind, text)

        self.assertEqual('UB', colors(land('{T}: Add {B} or {U}.')))
        self.assertEqual('R', colors(basic()))
        self.assertEqual('', colors(land('{T}: Add one mana of any color.')))
        self.assertEqual('', colors(land('{T}: Add {C}.')))
        # only the sentences with Add, and in them only what is added
        self.assertEqual('', colors(land('{R}, {T}: Target creature gets +1/+0.')))
        self.assertEqual('R', colors(land('{T}: Add {C}.\\n{G}, {T}: Add {R}. Pay {W}.')))
        for end in ('\\n', '\n'):
            self.assertEqual('G', colors(land(f'{{T}}: Add {{G}}{end}{{W}}: Gain 1 life')))
        # a creature that makes mana says nothing with its text
        self.assertEqual('G', colors(card('A', '{G}', 'Creature - Elf', '{T}: Add {B}.')))
        self.assertEqual('', colors(card('A', '{3}', 'Artifact', 'Add {B}.')))
        # a land creature is a land
        self.assertEqual(
            'G', colors(card('A', 'no cost', 'Land Creature - Dryad', '{T}: Add {G}.'))
        )


class Library(Temp):
    def decks(self, kinds, **files):
        path = self.folder()
        write_file(
            os.path.join(path, 'kinds.json'), kinds if isinstance(kinds, str) else json.dumps(kinds)
        )
        for name, text in files.items():
            write_file(os.path.join(path, name + '.txt'), text)
        return path

    def test_load(self):
        known = reading.library(DECKS)
        self.assertEqual(
            [
                ('auras', 'aggro'),
                ('azorius', 'control'),
                ('control', 'control'),
                ('control_lantern', 'control'),
                ('dimir', 'midrange'),
                ('reanimator', None),
                ('red', 'aggro'),
            ],
            [(d.name, d.kind) for d in known],
        )
        self.assertEqual([60] * 7, [sum(d.cards.values()) for d in known])
        self.assertEqual(19, known[6].cards['Mountain'])

        path = self.decks(
            {'b': None, 'a': 'aggro'}, a='4 Rat\n\n2 Sea Rat, the Old\n', b='1 Cat\n', c='x'
        )
        self.assertEqual(
            [Known('a', 'aggro', {'Rat': 4, 'Sea Rat, the Old': 2}), Known('b', None, {'Cat': 1})],
            reading.library(path),
        )
        self.assertEqual([], reading.library(self.decks({})))

        bad = [
            (self.folder(), 'kinds.json'),
            (self.decks('{not json'), 'kinds.json'),
            (self.decks('["a"]'), 'kinds.json'),
            (self.decks({'gone': 'aggro'}), 'gone'),
            (self.decks({'a': 'combo'}, a='4 Rat\n'), 'combo'),
            (self.decks({'a': ['aggro']}, a='4 Rat\n'), 'a'),
            (self.decks({'a': 'aggro'}, a='4 Rat\nCat\n'), 'Cat'),
            (self.decks({'a': 'aggro'}, a='four Rat\n'), 'four Rat'),
            (self.decks({'a': 'aggro'}, a='4\n'), 'a.txt'),
        ]
        for path, names in bad:
            with self.subTest(names=names):
                with self.assertRaises(ValueError) as raised:
                    reading.library(path)
                self.assertIn(names, str(raised.exception))
                self.assertIn(path, str(raised.exception))

    def test_shares(self):
        known = [
            Known('a', 'aggro', {'A': 4, 'B': 2, 'Isle': 4}),
            Known('m', 'midrange', {'C': 3}),
            Known('n', None, {'A': 1, 'N': 4}),
        ]
        a, b, c, n, z = (card(x, '{5}', 'Artifact') for x in 'ABCNZ')

        def check(lines, kind, sure, because=()):
            got = reading.by_library(shown(*lines), known)
            self.assertEqual((kind, list(because)), (got.kind, got.because))
            self.assertAlmostEqual(sure, got.sure)

        check([], None, 1 / 6)
        # no control deck, so the unknown deck starts with 1/2. In 1/3600: a 40, m 1, n 10, unknown 30
        check([a], None, 40 / 81)
        # in 1/600: a 40 * 2 * 20 / 60 = 800 / 600, m 1/600, n 1/60, unknown 1/2
        check([a, b], 'aggro', 800 / 1111, ['B', 'A'])
        # in 1/3600: m 1/6 * 3/60 = 30, a 1, n 1, unknown 30
        check([c], None, 30 / (30 + 1 + 1 + 30))
        # nobody has Z twice over, so the unknown deck takes it all
        got = reading.by_library(shown(z, card('Y', '{1}', 'Artifact')), known)
        self.assertIsNone(got.kind)
        self.assertLess(got.sure, 0.02)
        # a deck of kind None counts for no kind: in 1/3600, a 1, m 1, n 40, unknown 30
        check([n], None, 1 / 72)
        # basic lands and names without rules text change nothing
        lands = shown(a, b, basic('Peak'), basic('Isle', 'U'))
        lands['Token'] = ''
        with_lands = reading.by_library(lands, known)
        without = reading.by_library(shown(a, b), known)
        self.assertEqual(without, with_lands._replace(colors=''))
        self.assertEqual('UR', with_lands.colors)
        # any other land counts, as a card that no deck has or as one that a deck has
        other = card('Isle', 'no cost', 'Land', '{T}: Add {U}.')
        self.assertGreater(reading.by_library(shown(a, b, other), known).sure, 800 / 1111)

        empty = reading.by_library(shown(a, b), [])
        self.assertEqual(Reading(None, '', 0.0, []), empty)

    def test_leave_out(self):
        known = reading.library(DECKS)
        for deck in known:
            gone = {d.name for d in known} - {d.name for d in readings.apart(deck, known)}
            twins = {'control', 'control_lantern'}
            self.assertEqual(twins if deck.name in twins else {deck.name}, gone, deck.name)
        self.assertEqual(7, len(known))

        deck = Known('a', 'aggro', {'A': 40, 'B': 20})
        near = Known('near', 'aggro', {'A': 25, 'B': 30, 'C': 5})  # 25 + 20 = 45
        far = Known('far', 'aggro', {'A': 24, 'B': 30, 'C': 6})  # 24 + 20 = 44
        self.assertEqual([far], readings.apart(deck, [deck, far, near]))

        # by_cards has no library to leave a deck out of
        hands = [{'Hired Claw'}, {'Hired Claw', 'Fanatical Firebrand'}]
        expected = [reading.by_cards(real(*h)) for h in hands]
        for deck in known:
            left = readings._readings(hands, readings.apart(deck, known), REAL)
            self.assertEqual(expected, left['by_cards'])

    def test_cards_file(self):
        lines = read_file(CARDS_FILE).splitlines()
        names = [l.split(' | ')[0] for l in lines]
        wanted = set()
        for deck in reading.library(DECKS):
            wanted |= set(deck.cards)
        self.assertEqual(sorted(wanted), names)
        for line in lines:
            self.assertGreaterEqual(line.count(' | '), 3, line)


class Both(unittest.TestCase):
    def assertReading(self, got, kind, sure, colors, because):
        self.assertEqual((kind, colors, because), (got.kind, got.colors, got.because))
        self.assertAlmostEqual(sure, got.sure, 2)

    def test_limits(self):
        self.assertEqual((0.6, 0.9), (reading.LIKELY, reading.SURE))
        aura = card('A', '{W}', 'Enchantment - Aura')
        other = card('B', '{W}', 'Enchantment - Aura')
        draw = card('C', '{U}', 'Instant', 'Draw a card.')
        # (4, 2, 1) twice with (1, 2, 3) is (16, 8, 3): 16/27 is just under likely
        under = reading.by_cards(shown(aura, other, draw))
        self.assertEqual((None, []), (under.kind, under.because))
        self.assertAlmostEqual(16 / 27, under.sure)
        # (6, 2, 1) with (2, 3, 2) is (12, 6, 2): 12/20 is likely
        at = reading.by_cards(shown(creature('A'), card('B', '{2}{R}', 'Creature - Test')))
        self.assertEqual(('aggro', 0.6), (at.kind, at.sure))

    def test_first_turn(self):
        known = reading.library(DECKS)
        first = real('Mountain', 'Hired Claw')
        for library in (known, []):
            got = reading.read(first, library)
            self.assertReading(got, 'aggro', 6 / 9, 'R', ['Hired Claw'])
            self.assertTrue(reading.LIKELY <= got.sure < reading.SURE)
            self.assertReading(reading.read(real('Mountain'), library), None, 1 / 3, 'R', [])
            empty = reading.read({}, library)
            self.assertEqual((None, ''), (empty.kind, empty.colors))

        # the worked examples of the spec
        self.assertReading(reading.by_library(real('Mountain'), known), None, 1 / 6, 'R', [])
        self.assertReading(reading.by_cards(real('Mountain')), None, 1 / 3, 'R', [])
        self.assertReading(reading.by_library(first, known), None, 41 / 87, 'R', [])
        self.assertReading(reading.by_cards(first), 'aggro', 6 / 9, 'R', ['Hired Claw'])
        second = real('Mountain', 'Hired Claw', 'Fanatical Firebrand')
        both = ['Fanatical Firebrand', 'Hired Claw']
        self.assertReading(reading.by_library(second, known), 'aggro', 0.80, 'R', both)
        self.assertReading(reading.by_cards(second), 'aggro', 0.85, 'R', both)
        self.assertReading(reading.read(second, known), 'aggro', 0.85, 'R', both)
        third = real('Island', 'Countersculpt')
        self.assertReading(
            reading.by_library(third, known), 'control', 40 / 63, 'U', ['Countersculpt']
        )
        self.assertReading(reading.by_cards(third), 'control', 6 / 9, 'U', ['Countersculpt'])
        self.assertReading(reading.read(third, known), 'control', 6 / 9, 'U', ['Countersculpt'])

    def test_together(self):
        def together(library, cards):
            with mock.patch.object(reading, 'by_library', lambda s, k: library):
                with mock.patch.object(reading, 'by_cards', lambda s: cards):
                    return reading.read({}, [])

        def of(kind, sure, because='L'):
            return Reading(kind, 'R', sure, [because] if kind else [])

        rows = [
            # library, cards, then the answer
            (('aggro', 0.95), ('aggro', 0.7), ('aggro', 0.95, ['L'])),
            (('aggro', 0.7), ('aggro', 0.95), ('aggro', 0.95, ['C'])),
            (('aggro', 0.7), ('aggro', 0.7), ('aggro', 0.7, ['C'])),
            (('control', 0.95), (None, 0.5), ('control', 0.85, ['L'])),
            ((None, 0.5), ('midrange', 0.95), ('midrange', 0.85, ['C'])),
            ((None, 0.5), ('midrange', 0.7), ('midrange', 0.7, ['C'])),
            (('control', 0.7), (None, 0.5), ('control', 0.7, ['L'])),
            ((None, 0.5), (None, 0.4), (None, 0.5, [])),
            ((None, 0.3), (None, 0.4), (None, 0.4, [])),
            (('aggro', 0.95), ('control', 0.95), (None, 0, [])),
        ]
        for library, cards, (kind, sure, because) in rows:
            with self.subTest(library=library, cards=cards):
                got = together(of(*library), of(*cards, 'C'))
                self.assertEqual(Reading(kind, 'R', sure, because), got)

        known = [Known('a', 'aggro', {n: 20 for n in ('A', 'B', 'C', 'L')})]
        a, b, c = (creature(x) for x in 'ABC')
        peak = basic()
        fort = card('L', 'no cost', 'Land', '{T}: Add {R}.')
        for way in (lambda s: reading.by_library(s, known), reading.by_cards):
            self.assertEqual(0.85, way(shown(a, b)).sure)
            self.assertEqual(0.85, way(shown(a, b, peak)).sure)
            self.assertGreaterEqual(way(shown(a, b, c)).sure, reading.SURE)
        # a land that is not basic counts for the library only
        self.assertEqual(0.85, reading.by_cards(shown(a, b, fort)).sure)
        self.assertGreaterEqual(reading.by_library(shown(a, b, fort), known).sure, reading.SURE)
        for lines in ([], [a], [a, b], [a, peak, b]):
            self.assertLess(reading.read(shown(*lines), known).sure, reading.SURE)

    def test_because(self):
        # aggro: D and B have 18, E has 8, C has 16/3, A (2, 3, 2) does not fit
        mixed = shown(
            card('A', '{2}{R}', 'Creature - Test'),
            creature('D'),
            creature('B'),
            card('E', '{R}', 'Enchantment - Aura'),
            card('C', '{1}{R}', 'Creature - Test'),
            card('F', '{1}', 'Artifact'),
            basic(),
        )
        self.assertEqual(['B', 'D', 'E'], reading.by_cards(mixed).because)
        # F is (1, 1, 1): its points squared are no more than the product, so it is no reason
        fewer = {n: mixed[n] for n in 'AECF'}
        self.assertEqual(['E', 'C'], reading.by_cards(fewer).because)
        # control: (1, 2, 6) has 18, (1, 2, 3) has 9/2, (1, 2, 2) has 2
        control = shown(
            card('A', '{B}', 'Instant', 'Destroy it.'),
            card('B', '{U}', 'Instant', 'Draw a card.'),
            counter('C'),
        )
        self.assertEqual(['C', 'B', 'A'], reading.by_cards(control).because)

        # library: cards in fewer decks first, then by name, and only from the strongest deck
        known = [
            Known('a', 'aggro', {'A': 4, 'B': 4, 'C': 4, 'D': 4}),
            Known('b', 'aggro', {'A': 1, 'E': 4}),
            Known('c', 'control', {'B': 1, 'A': 1}),
        ]
        lines = shown(*[creature(n) for n in 'ABCDE'])
        got = reading.by_library({n: lines[n] for n in 'ABCD'}, known)
        self.assertEqual(('aggro', ['C', 'D', 'B']), (got.kind, got.because))

        # E is only in the other aggro deck, so it is no reason
        self.assertEqual(['C', 'D', 'B'], reading.by_library(lines, known).because)

        for answer in (
            reading.read(shown(basic()), known),
            reading.by_cards(shown(basic())),
            reading.by_library(shown(basic()), known),
        ):
            self.assertEqual((None, []), (answer.kind, answer.because))
        for way in (reading.by_library(mixed, known), reading.read(mixed, known)):
            self.assertLessEqual(len(way.because), 3)
            self.assertLessEqual(set(way.because), set(mixed))


class Hidden(Temp):
    def test_pure(self):
        known = reading.library(DECKS)
        names = ['Mountain', 'Hired Claw', 'Countersculpt', 'Duress', 'Island', 'Seam Rip']
        forward = real(*names)
        back = real(*names[::-1])

        def answers(hand, library):
            return [
                reading.by_library(hand, library),
                reading.by_cards(hand),
                reading.read(hand, library),
            ]

        expected = answers(forward, known)

        def no(*a, **k):
            raise AssertionError('used something other than its arguments')

        with mock.patch('builtins.open', no), mock.patch('io.open', no), mock.patch('os.open', no):
            with mock.patch('socket.socket', no), mock.patch('socket.create_connection', no):
                with mock.patch('os.listdir', no), mock.patch('os.scandir', no):
                    with mock.patch('time.time', no), mock.patch('random.random', no):
                        got = [answers(h, l) for h, l in ((forward, known), (back, known[::-1]))]
                        with self.assertRaises(AssertionError):
                            socket.socket()
        self.assertEqual([expected, expected], got)
        self.assertEqual(real(*names), forward)

    def test_not_the_opponents_list(self):
        transcripts = [
            'blackmail',
            'red-blocks',
            'red-lantern',
            'red-long',
            'red-mirror',
            'red-short',
        ]
        known = reading.library(DECKS)
        hidden = ['The Theorist, Jace Beleren', 'Nova Hellkite', 'Day of Judgment']
        changed_lines = 0

        def answers(text):
            out = []
            for names in readings.turns(text, 'Ada'):
                hand = {n: REAL[n] for n in names if n in REAL}
                out.append(
                    (
                        names,
                        reading.by_library(hand, known),
                        reading.by_cards(hand),
                        reading.read(hand, known),
                    )
                )
            return out

        for name in transcripts:
            with self.subTest(name=name):
                text = read_file(os.path.join(PROMPTS, name + '.txt'))
                before = answers(text)
                self.assertTrue(before)
                # cards that are nowhere else in this transcript
                unseen = [n for n in hidden if n not in text]
                if 'REVEALED' not in text:
                    continue
                self.assertTrue(unseen)
                other, count = re.subn(
                    r'(?m)^(.*REVEALED .*?: ).*$', lambda m: m[1] + ', '.join(unseen), text
                )
                changed_lines += count
                after = answers(other)
                self.assertEqual(before, after)
                for turn in after:
                    for got in turn[1:]:
                        self.assertFalse(set(unseen) & set(got.because))
        self.assertGreater(changed_lines, 0)

        # the label: the same readings are made whatever it says. No dealt hands here, so that
        # no mark of the seven decks is worked out
        games = self.folder()
        calls = []

        def record(way):
            real_way = getattr(reading, way)

            def called(hand, *library):
                calls.append((way, sorted(hand), [d.name for d in library[0]] if library else None))
                return real_way(hand, *library)

            return mock.patch.object(reading, way, called)

        made = []
        for label in (
            'Mono-Red vs Dimir Deceit',
            'Mono-Red vs Mono-White Auras, plain',
            'nonsense',
        ):
            for name in transcripts:
                write_file(
                    os.path.join(games, name, 'seat1.txt'),
                    read_file(os.path.join(PROMPTS, name + '.txt')),
                )
                write_file(os.path.join(games, name, 'summary.json'), json.dumps({'label': label}))
            calls.clear()
            with record('by_library'), record('by_cards'), record('read'):
                with mock.patch.object(readings, 'deals', lambda *a: []):
                    readings.report(games)
            made.append(list(calls))
        self.assertTrue(made[0])
        self.assertEqual(made[0], made[1])
        self.assertEqual(made[0], made[2])


def answer(turns=(), lands='', board='', graveyard='', end='', stack=()):
    """What the table prints: events, then the board and a question."""
    lines = [f'  | Turn: Turn {n} ({who})' for n, who in turns]
    if end:
        return '\n'.join(lines + [end]) + '\n'
    lines += [
        '== Turn 9 (MINE) MAIN1 | me 20 life, lib 50 | them 20 life, hand 5 | pool 0',
        f'  THEIRS {{{lands}}}' + board,
        '  MINE {}',
        '  MY GY {}',
        f'  THEIR GY {{{graveyard}}}',
        *[f'  STACK: {name} by {who} - it resolves' for name, who in stack],
        '    #0 play Mountain  id32',
    ]
    return '\n'.join(lines) + '\n'


def transcript(*answers):
    return '  > pass\n'.join(answers)


class Measure(Temp):
    def test_turns(self):
        rat = ' | Rat 1/1 [theirs] id1'
        we_begin = transcript(
            # before their first turn: it is the answer of no turn
            answer([(1, 'Ada')], graveyard='Early=1'),
            answer([(2, 'Ben')], lands='Peak=1'),
            answer([(3, 'Ada')], lands='Peak=1', board=rat),
            # turn 4 of the game passes without a decision of ours
            answer(
                [(4, 'Ben'), (5, 'Ada'), (6, 'Ben')], lands='Peak=2', board=rat, graveyard='Bolt=1'
            ),
            answer(
                [(7, 'Ada'), (8, 'Ben')], lands='Late=1', end='GAME OVER. Winner: Ben on turn 8'
            ),
        )
        first = {'Early', 'Peak', 'Rat'}
        third = first | {'Bolt'}
        self.assertEqual([first, first, third, third], readings.turns(we_begin, 'Ada'))

        they_begin = transcript(
            answer([(1, 'Ben'), (2, 'Ada')], lands='Peak=1'),
            answer([(3, 'Ben')], lands='Peak=2', board=rat),
        )
        self.assertEqual([{'Peak'}, {'Peak', 'Rat'}], readings.turns(they_begin, 'Ada'))
        # seen from the other seat, Ada is the opponent
        self.assertEqual([{'Peak', 'Rat'}], readings.turns(they_begin, 'Ben'))

        no_first = transcript(answer([(1, 'Ben'), (2, 'Ada'), (3, 'Ben')], lands='Peak=1'))
        self.assertEqual([set(), {'Peak'}], readings.turns(no_first, 'Ada'))
        # what was seen before their first turn is not the answer of a turn we decided nothing in
        early = transcript(
            answer([(1, 'Ada')], graveyard='Early=1'),
            answer([(2, 'Ben'), (3, 'Ada'), (4, 'Ben')], lands='Peak=1'),
        )
        self.assertEqual([set(), {'Early', 'Peak'}], readings.turns(early, 'Ada'))
        # an answer without a question is followed by "view", and nothing is read after the end
        looked = (
            '  | Turn: Turn 1 (Ben)\n  > view\n'
            + answer(lands='Peak=1')
            + '  > pass\n'
            + answer(lands='Late=1')
            + 'GAME OVER. Winner: Ada on turn 1\n'
        )
        self.assertEqual([{'Peak'}], readings.turns(looked, 'Ada'))
        closed = transcript(
            answer([(1, 'Ben')], lands='Peak=1'),
            answer(lands='Late=1') + 'THE GAME IS OVER.\n',
        )
        self.assertEqual([{'Peak'}], readings.turns(closed, 'Ada'))
        crashed = transcript(
            answer([(1, 'Ben')], lands='Peak=1'), answer(lands='Late=1') + 'GAME CRASHED: x\n'
        )
        self.assertEqual([{'Peak'}], readings.turns(crashed, 'Ada'))
        # the stack holds our own cards too, and they are not theirs
        cast = answer([(1, 'Ben')], stack=[('Theirs', 'Ben'), ('Ours', 'Ada')])
        self.assertEqual([{'Theirs'}], readings.turns(cast, 'Ada'))
        self.assertEqual([], readings.turns(answer([(1, 'Ada')]), 'Ada'))
        self.assertEqual([], readings.turns('', 'Ada'))

    def test_score(self):
        def run(kind, *answers):
            made = []
            for a in answers:
                k, sure = (None, 0.3) if a == NOT_SURE else a
                made.append(Reading(k, '', sure, []))
            got = readings.score(made, kind)
            return tuple(got[x] for x in ('first', 'wrong', 'sure_wrong', 'changes', 'back'))

        a, m, c = ('aggro', 0.7), ('midrange', 0.7), ('control', 0.7)
        self.assertEqual((None, 0, 0, 0, 0), run('aggro', NOT_SURE, NOT_SURE))
        self.assertEqual(
            (3, 0, 0, 0, 1), run('aggro', NOT_SURE, NOT_SURE, a, a, NOT_SURE, NOT_SURE, a)
        )
        self.assertEqual((3, 2, 1, 1, 0), run('aggro', c, ('control', 0.9), a))
        self.assertEqual((1, 1, 0, 1, 0), run('aggro', a, ('control', 0.89)))
        # "not sure yet" between two kinds is still a change, and between one kind is none
        self.assertEqual((1, 1, 0, 1, 1), run('aggro', a, NOT_SURE, c))
        self.assertEqual((None, 4, 0, 2, 2), run('aggro', m, NOT_SURE, c, NOT_SURE, m, m))
        self.assertEqual((None, 0, 0, 0, 0), run('aggro'))
        # for a deck of no kind, "not sure yet" is right and any kind is wrong
        self.assertEqual((1, 0, 0, 0, 0), run(None, NOT_SURE, NOT_SURE))
        self.assertEqual((2, 2, 1, 1, 1), run(None, ('aggro', 0.95), NOT_SURE, c))
        self.assertEqual(
            {'first', 'wrong', 'sure_wrong', 'changes', 'back'}, set(readings.score([], 'aggro'))
        )

    def test_deals(self):
        costs = ['{R}', '{1}{R}', '{2}{R}', '{3}{R}', '{U/B}{U/B}', '{X}{R}{R}', '{2/W}', 'no cost']
        price = dict(zip(costs, (1, 2, 3, 4, 2, 2, 1, 0)))
        cards, deck = {}, {}
        for i in range(12):
            cards[f'L{i}'] = card(f'L{i}', 'no cost', 'Land', '{T}: Add {G}.')
            deck[f'L{i}'] = 1
        for i, cost in enumerate(costs * 2):
            cards[f'S{i}'] = card(f'S{i}', cost, 'Sorcery')
            deck[f'S{i}'] = 1
        known = Known('t', None, deck)
        hands = readings.deals(known, cards)
        self.assertEqual(200, len(hands))
        self.assertEqual(hands, readings.deals(known, cards))
        self.assertEqual(hands[:5], readings.deals(known, cards, 5))
        # the order of the list changes nothing
        backwards = Known('t', None, dict(reversed(list(deck.items()))))
        self.assertEqual(hands, readings.deals(backwards, cards))
        self.assertGreater(len({frozenset(h[5]) for h in hands}), 150)
        cast = set()
        for hand in hands:
            self.assertEqual(6, len(hand))
            before = set()
            for turn in hand:
                self.assertLessEqual(before, turn)
                new = turn - before
                lands = sum(n.startswith('L') for n in turn)
                self.assertLessEqual(sum(n.startswith('L') for n in new), 1)
                self.assertLessEqual(
                    sum(price[cards[n].split(' | ')[1]] for n in new if n[0] == 'S'), lands
                )
                before = turn
            cast |= before
        self.assertEqual(set(deck), cast)

        # seven cards, so all are in the first hand whatever the shuffle
        def made(*pairs):
            lines = {n: card(n, c, k) for n, c, k in pairs}
            return readings.deals(Known('t', None, {n: 1 for n in lines}), lines, 20)

        for hand in made(
            ('L', 'no cost', 'Land'),
            ('M', 'no cost', 'Basic Land - Peak'),
            ('B', '{1}{R}', 'Sorcery'),
            ('A', '{1}{R}', 'Sorcery'),
            ('C', '{R}', 'Sorcery'),
            ('X', '{X}', 'Sorcery'),
            ('F', '{9}', 'Sorcery'),
        ):
            # the dearest first, then by name
            self.assertEqual({'C', 'X'}, hand[0] - {'L', 'M'})
            self.assertEqual({'C', 'X', 'A'}, hand[1] - {'L', 'M'})
            self.assertEqual({'C', 'X', 'A', 'B'}, hand[2] - {'L', 'M'})
            self.assertEqual(hand[2], hand[5])
            self.assertEqual([1, 2], [len(h & {'L', 'M'}) for h in hand[:2]])
        # the dearest that can be paid, not the first: {2} before two of {1}
        for hand in made(
            ('L', 'no cost', 'Land'),
            ('M', 'no cost', 'Land'),
            ('A', '{1}', 'Sorcery'),
            ('B', '{1}', 'Sorcery'),
            ('Z', '{2}', 'Sorcery'),
        ):
            self.assertEqual({'A'}, hand[0] - {'L', 'M'})
            self.assertEqual({'A', 'Z'}, hand[1] - {'L', 'M'})
            self.assertEqual({'A', 'Z', 'B'}, hand[2] - {'L', 'M'})
        # no draw on turn 1: of 13 free cards, 7 and then one more each turn
        lines = {f'Z{i}': card(f'Z{i}', '{0}', 'Artifact') for i in range(13)}
        for hand in readings.deals(Known('z', None, {n: 1 for n in lines}), lines, 10):
            self.assertEqual([7, 8, 9, 10, 11, 12], [len(h) for h in hand])

    # ---- the report, on made-up decks ----

    CARDS = [
        creature('Rat'),
        creature('Cat'),
        creature('Dog'),
        counter('Snub'),
        counter('Veto'),
        counter('Stop'),
        card('Rock', '{3}', 'Artifact'),
        basic('Peak'),
        basic('Isle', 'U'),
    ]
    KINDS = {'alpha': 'aggro', 'beta': 'control', 'gamma': None}
    LISTS = {
        'alpha': '20 Rat\n20 Cat\n10 Dog\n10 Peak\n',
        'beta': '20 Snub\n20 Veto\n10 Stop\n10 Isle\n',
        'gamma': '40 Rock\n20 Peak\n',
    }

    def made_up(self):
        root = self.folder()
        decks, cards = os.path.join(root, 'decks'), os.path.join(root, 'cards.txt')
        write_file(os.path.join(decks, 'kinds.json'), json.dumps(self.KINDS))
        for name, text in self.LISTS.items():
            write_file(os.path.join(decks, name + '.txt'), text)
        write_file(cards, ''.join(l + '\n' for l in sorted(self.CARDS)))
        for patch in (
            mock.patch.object(readings, '_DECKS', decks),
            mock.patch.object(readings, '_CARDS', cards),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        return root

    def game(self, games, name, label, turns, seat='seat1.txt', us='Ada'):
        """turns: what is in their graveyard on each of their turns."""
        them = 'Ben' if us == 'Ada' else 'Ada'
        answers = [
            answer(
                [(2 * i + 1, them), (2 * i + 2, us)], graveyard=', '.join(f'{n}=1' for n in names)
            )
            for i, names in enumerate(turns)
        ]
        write_file(os.path.join(games, name, seat), transcript(*answers))
        write_file(os.path.join(games, name, 'summary.json'), json.dumps({'label': label}))

    AGGRO = ['Rat', 'Cat', 'Dog']
    CONTROL = ['Snub', 'Veto', 'Stop']

    def games(self, right=20, wrong=0, silent=0, late=0, name='games'):
        """Games against alpha with six turns each. Silent ones show a basic land only, and late
        ones nothing else until their turn 4."""
        games = os.path.join(self.root, name)
        os.makedirs(games)
        kinds = [self.AGGRO] * right + [self.CONTROL] * wrong + [['Peak']] * silent
        played = [[names] * 6 for names in kinds]
        played += [[['Peak']] * 3 + [self.AGGRO] * 3] * late
        for i, hands in enumerate(played):
            self.game(games, f'g{i:02}', 'beta vs alpha, with help', hands)
        return games

    def part(self, text, heading):
        """The report from a heading to the next one."""
        start = text.index(heading)
        end = text.find('\n== ', start + 1)
        return text[start : end if end > 0 else len(text)]

    def marks(self, text):
        return [
            tuple(m)
            for m in re.findall(
                r'(?m)^  (read[^:]*|by_cards): (.*?), (at \w+ \d+)%: .*?, (pass|fail)$', text
            )
        ]

    ROWS = [
        'first right, median turn',
        *[f'first right by turn {t}' for t in (1, 2, 3, 4, 6)],
        'games with a wrong answer',
        'turns with a wrong answer',
        'games with a sure and wrong answer',
        'turns with a sure and wrong answer',
        'games that change from one kind to another',
        'changes of kind per game',
        'games that go back to not sure yet',
        'returns to not sure yet per game',
        *[f'every color found by turn {t}' for t in (1, 2, 3, 4, 6)],
    ]

    def row(self, part, name):
        line = next(l for l in part.split('\n') if l.startswith(f'  {name}  '))
        return re.split(r'  +', line.strip())[1:]

    def test_report(self):
        self.root = self.made_up()
        games = self.games(right=18, wrong=1, silent=1)
        # against beta: a right one, and one that looks like alpha and changes its mind
        self.game(games, 'h-right', 'alpha vs beta', [self.CONTROL] * 2)
        self.game(games, 'h-wrong', 'alpha vs beta', [['Peak'], self.AGGRO + ['Goblin Token']])
        # Ben's seat: Ada's deck is the opponent's. Ada was the game's own AI
        token = ['Peak', 'Goblin Token']
        self.game(games, 'i-ben', 'gamma vs alpha', [token] * 2, 'seat2.txt', 'Ben')
        write_file(os.path.join(games, 'i-ben', 'seat1.txt'), 'GAME OVER. Winner: Ben on turn 2\n')
        self.game(games, 's-label', 'nonsense', [self.AGGRO])
        self.game(games, 's-json', '', [self.AGGRO])
        write_file(os.path.join(games, 's-json', 'summary.json'), '{')
        self.game(games, 's-deck', 'alpha vs delta', [self.AGGRO])
        self.game(games, 's-bytes', 'beta vs alpha', [self.AGGRO])
        with open(os.path.join(games, 's-bytes', 'seat1.txt'), 'wb') as f:
            f.write(b'\xff')
        # these are not games: no turn of theirs, no summary, no transcript
        self.game(games, 'n-turn', 'alpha vs beta', [])
        write_file(os.path.join(games, 'n-summary', 'seat1.txt'), answer([(1, 'Ben')]))
        write_file(os.path.join(games, 'n-seat', 'summary.json'), '{}')

        text = readings.report(games)
        self.assertIn('Saved games used: 23. Skipped: 4.', text)
        self.assertIn('  3: cannot be read', text)
        self.assertIn("  1: the opponent's deck is not in kinds.json", text)
        # once for each game, however many of its turns had it
        self.assertIn('Goblin Token (in 2 games)', text)
        self.assertIn('They are not games.', text)

        alpha = self.part(text, '== Saved games against alpha (aggro): 20 games')
        beta = self.part(text, '== Saved games against beta (control): 2 games')
        gamma = self.part(text, '== Saved games against gamma (none of the three): 1 game\n')
        dealt = [self.part(text, f'== Dealt hands of {n} (') for n in ('alpha', 'beta', 'gamma')]
        for part, tables in [(alpha, 2), (beta, 2), (gamma, 2)] + [(d, 1) for d in dealt]:
            for row in self.ROWS:
                found = re.findall(rf'(?m)^  {re.escape(row)}  ', part)
                self.assertEqual(tables, len(found), (row, part))
            self.assertEqual(tables, len(re.findall(r'by_library +by_cards +read\n', part)))
        self.assertNotIn('Total', text)

        full, left = alpha.split('With alpha and its near copies left out')
        self.assertEqual(['1', '1', '1'], self.row(full, 'first right, median turn'))
        self.assertEqual(['90% (18 of 20)'] * 3, self.row(full, 'first right by turn 4'))
        self.assertEqual(['5% (1 of 20)'] * 3, self.row(full, 'games with a wrong answer'))
        self.assertEqual(
            ['5% (6 of 120)'] * 3, self.row(full, 'turns with a sure and wrong answer')
        )
        self.assertEqual(['95% (19 of 20)'] * 3, self.row(full, 'every color found by turn 1'))
        # without alpha the library knows no aggro deck, and by_cards is as before
        self.assertEqual(['never', '1', '1'], self.row(left, 'first right, median turn'))
        self.assertEqual(
            ['0% (0 of 20)', '90% (18 of 20)', '90% (18 of 20)'],
            self.row(left, 'first right by turn 6'),
        )
        # the game that shows control cards is still sure and wrong, and no other
        self.assertEqual('5% (1 of 20)', self.row(left, 'games with a sure and wrong answer')[2])
        # a game that only got to turn 1 or 2 is in no share for turn 3
        self.assertEqual(['no games'] * 3, self.row(beta, 'first right by turn 3'))

        both = [
            'games with a sure and wrong answer',
            'games with any wrong answer',
            'games that change from one kind to another',
        ]
        most = ['at most 5', 'at most 20', 'at most 10']
        wanted = [('read, full library', w, m, 'pass') for w, m in zip(both, most)]
        wanted += [('read, full library', 'first right by their turn 4', 'at least 70', 'pass')]
        wanted += [('read, deck left out', w, m, 'pass') for w, m in zip(both, most)]
        wanted += [('by_cards', w, m, 'pass') for w, m in zip(both, most)]
        wanted += [('by_cards', 'first right by their turn 6', 'at least 60', 'pass')]
        self.assertEqual(wanted, self.marks(alpha))
        self.assertEqual([], self.marks(beta))
        self.assertEqual([], self.marks(gamma))
        for part in dealt:
            self.assertEqual(
                [('read, deck left out', 'hands with a sure and wrong answer', 'at most 5')],
                [m[:3] for m in self.marks(part)],
            )

        listed = text[text.index('== Saved games with a sure and wrong answer from read') :]
        lines = [l for l in listed.split('\n') if re.match(r'  [gh]', l)]
        self.assertIn(
            '  g18  full library  turn 1  control 1.00  because of Snub, Stop, Veto', lines
        )
        self.assertIn(
            '  h-wrong  full library  turn 2  aggro 1.00  because of Cat, Dog, Rat', lines
        )
        self.assertEqual(
            [
                ('g18', 'full library'),
                ('g18', 'deck left out'),
                ('h-wrong', 'full library'),
                ('h-wrong', 'deck left out'),
            ],
            [tuple(l.split('  ')[1:3]) for l in lines],
        )

        # no games: the dealt hands alone
        for folder in (os.path.join(self.root, 'none'), self.folder()):
            empty = readings.report(folder)
            self.assertIn('No saved game could be used', empty)
            self.assertNotIn('== Saved games against', empty)
            self.assertIn('== Dealt hands of gamma', empty)

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(0, readings.main(['--games', games]))
        self.assertEqual(text + '\n', out.getvalue())
        self.fails(
            games,
            'Rat',
            lambda: write_file(
                readings._CARDS, ''.join(l + '\n' for l in self.CARDS if not l.startswith('Rat '))
            ),
        )
        self.fails(
            games, 'kinds.json', lambda: os.remove(os.path.join(readings._DECKS, 'kinds.json'))
        )

    def fails(self, games, names, spoil):
        spoil()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(1, readings.main(['--games', games]))
        self.assertIn(names, out.getvalue())

    def test_report_marks(self):
        """Each mark on both sides of its limit, and marks from 20 games."""
        self.root = self.made_up()
        hands = mock.patch.object(readings, 'deals', lambda *a: [])
        hands.start()
        self.addCleanup(hands.stop)

        def judged(**games):
            text = readings.report(self.games(name=str(sorted(games.items())), **games))
            return {m[:2]: m[3] for m in self.marks(text)}

        full = 'read, full library'
        sure = 'games with a sure and wrong answer'
        any_wrong = 'games with any wrong answer'
        four = (full, 'first right by their turn 4')
        six = ('by_cards', 'first right by their turn 6')
        self.assertEqual('pass', judged(right=19, wrong=1)[full, sure])
        self.assertEqual('fail', judged(right=18, wrong=2)[full, sure])
        self.assertEqual('pass', judged(right=16, wrong=4)[full, any_wrong])
        self.assertEqual('fail', judged(right=15, wrong=5)[full, any_wrong])
        self.assertEqual('pass', judged(right=14, silent=6)[four])
        self.assertEqual('fail', judged(right=13, silent=7)[four])
        self.assertEqual('pass', judged(right=12, silent=8)[six])
        self.assertEqual('fail', judged(right=11, silent=9)[six])
        self.assertEqual({}, judged(right=19))
        # "by their turn 4" has turn 4 in it
        self.assertEqual('pass', judged(right=0, late=14, silent=6)[four])
        self.assertEqual('pass', judged(right=0, late=12, silent=8)[six])
        text = readings.report(self.games(right=0, late=14, silent=6, name='rows'))
        section = self.part(text, '== Saved games against alpha').split('With alpha')[0]
        self.assertEqual('0% (0 of 20)', self.row(section, 'first right by turn 3')[2])
        self.assertEqual('70% (14 of 20)', self.row(section, 'first right by turn 4')[2])
        self.assertEqual(['4'] * 3, self.row(section, 'first right, median turn'))

        for changed, result in ((2, 'pass'), (3, 'fail')):
            games = self.games(right=20 - changed, name=f'change{changed}')
            for i in range(changed):
                # control after one counter, then aggro
                self.game(games, f'x{i}', 'beta vs alpha', [['Snub']] + [['Snub'] + self.AGGRO] * 5)
            text = readings.report(games)
            got = {m[:2]: m[3] for m in self.marks(text)}
            alpha = self.part(text, '== Saved games against alpha')
            changes = self.row(alpha, 'games that change from one kind to another')[2]
            self.assertTrue(changes.endswith(f'({changed} of 20)'), changes)
            self.assertEqual(result, got[full, 'games that change from one kind to another'])

    def test_report_readings(self):
        """Each mark of the saved games comes from its own way and library, and the marks by a
        turn count only the games that got to it."""
        # games 0 to 13 have six turns, 14 and 15 have four, 16 to 19 have two
        lengths = [6] * 14 + [4] * 2 + [2] * 4

        def made(sure, wrong, changes, right):
            """The first games are sure and wrong, up to `wrong` they are wrong, and the first
            `changes` of those that are not sure go from the right kind to a wrong one. The next
            `right` games are right and the rest say nothing."""
            games = []
            for i, length in enumerate(lengths):
                if i < sure:
                    kinds = [('control', 0.95)] * length
                elif i < sure + changes:
                    kinds = [('aggro', 0.7)] + [('control', 0.7)] * (length - 1)
                elif i < wrong:
                    kinds = [('control', 0.7)] * length
                elif i < wrong + right:
                    kinds = [('aggro', 0.7)] * length
                else:
                    kinds = [(None, 0.3)] * length
                games.append([Reading(k, '', s, []) for k, s in kinds])
            return games

        by_cards = made(3, 7, 4, 5)
        full = dict(by_library=made(4, 9, 5, 2), by_cards=by_cards, read=made(1, 3, 1, 8))
        left = dict(by_library=made(5, 11, 6, 0), by_cards=by_cards, read=made(2, 5, 3, 8))
        games = [
            (
                f'g{i}',
                None,
                [],
                {
                    setting: {way: answers[way][i] for way in answers}
                    for setting, answers in (('full library', full), ('deck left out', left))
                },
            )
            for i in range(20)
        ]

        def line(who, what, limit, number, result):
            return f'  {who}: {what}, at {limit}%: {number}, {result}'

        sure = 'games with a sure and wrong answer'
        wrong = 'games with any wrong answer'
        change = 'games that change from one kind to another'
        a, b, c = 'read, full library', 'read, deck left out', 'by_cards'
        self.assertEqual(
            [
                line(a, sure, 'most 5', '5.0% (1 of 20)', 'pass'),
                line(a, wrong, 'most 20', '15.0% (3 of 20)', 'pass'),
                line(a, change, 'most 10', '5.0% (1 of 20)', 'pass'),
                # 8 right and the one that changes, of the 16 that got to turn 4
                line(a, 'first right by their turn 4', 'least 70', '56.2% (9 of 16)', 'fail'),
                line(b, sure, 'most 5', '10.0% (2 of 20)', 'fail'),
                line(b, wrong, 'most 20', '25.0% (5 of 20)', 'fail'),
                line(b, change, 'most 10', '15.0% (3 of 20)', 'fail'),
                line(c, sure, 'most 5', '15.0% (3 of 20)', 'fail'),
                line(c, wrong, 'most 20', '35.0% (7 of 20)', 'fail'),
                line(c, change, 'most 10', '20.0% (4 of 20)', 'fail'),
                # 5 right and 4 that change, of the 14 that got to turn 6
                line(c, 'first right by their turn 6', 'least 60', '64.3% (9 of 14)', 'pass'),
            ],
            readings._marks(games, 'aggro'),
        )

    def test_report_dealt_mark(self):
        """The mark of the dealt hands counts sure and wrong answers, with the deck left out."""
        # twin is none of the three and has alpha's creatures. With both in the library the
        # creatures may be either. Without twin they are surely alpha, which is wrong for twin
        self.KINDS = {'alpha': 'aggro', 'twin': None}
        creatures = '10 Rat\n10 Cat\n10 Dog\n'
        self.LISTS = {'alpha': creatures + '30 Peak\n', 'twin': creatures + '30 Rock\n'}
        self.root = self.made_up()
        # three creatures are sure, two are not, and a basic land says nothing
        hands = [set(self.AGGRO)] * 2 + [{'Rat', 'Cat'}] * 3 + [{'Peak'}] * 15
        dealt = dict(alpha=[[{'Peak'}] * 6] * 20, twin=[[h] * 6 for h in hands])
        with mock.patch.object(readings, 'deals', lambda deck, cards: dealt[deck.name]):
            text = readings.report(os.path.join(self.root, 'none'))
        part = self.part(text, '== Dealt hands of twin (')
        self.assertIn(
            '\n  read, deck left out: hands with a sure and wrong answer, at most 5%: '
            '10.0% (2 of 20), fail\n',
            part,
        )
        self.assertEqual('25% (5 of 20)', self.row(part, 'games with a wrong answer')[2])

    def test_report_counts(self):
        """Every color of a deck, the median, and columns that stay apart."""

        def game(*colors, right=1):
            return [
                Reading('aggro' if turn >= right else None, c, 0.7, [])
                for turn, c in enumerate(colors, 1)
            ]

        games = [
            game('', 'R', 'R', 'UR', 'UR', 'UR'),
            game('U', 'U', 'UR', 'UR', 'UR', 'UR', right=4),
            game('R', 'R', 'R'),
            game('R', right=1),
        ]
        rows = dict(readings._rows(games, 'aggro', 'UR'))
        found = [rows[f'every color found by turn {t}'] for t in (1, 2, 3, 4, 6)]
        self.assertEqual(
            ['0% (0 of 4)', '0% (0 of 3)', '33% (1 of 3)', '100% (2 of 2)', '100% (2 of 2)'], found
        )
        # first right on turns 1 and 4: the median of two is between them
        self.assertEqual(
            '2.5', dict(readings._rows(games[:2], 'aggro', 'UR'))['first right, median turn']
        )

        many = [{way: game('R') for way in ('by_library', 'by_cards', 'read')}] * 12000
        for line in readings._table(many, 'aggro', 'R')[1:]:
            self.assertEqual(4, len(re.split(r'  +', line.strip())), line)

    def test_report_labels(self):
        """A deck whose name begins like another's is not taken for it, from either seat."""
        known = [Known(n, 'control', {}) for n in ('control', 'control_lantern', 'dimir', 'red')]
        rows = [
            ('Mono-Red vs Dimir Control', 'Ada', 'control'),
            ('Mono-Red vs Dimir Control with Lanterns', 'Ada', 'control_lantern'),
            ('Mono-Red vs Dimir Control, with help', 'Ada', 'control'),
            ('Mono-Red vs Dimir Control with Lanterns, with help', 'Ada', 'control_lantern'),
            ('Dimir Control vs Mono-Red', 'Ben', 'control'),
            ('Dimir Control with Lanterns vs Mono-Red, plain', 'Ben', 'control_lantern'),
        ]
        for label, us, name in rows:
            with self.subTest(label=label, us=us):
                self.assertEqual(name, readings._opponent(label, us, known).name)


WHOLE_REPORT = """\
Readings of the opponent's deck (spec 019)

Saved games used: 44. Skipped: 2.
  1: cannot be read
  1: the opponent's deck is not in kinds.json

== Saved games against alpha (aggro): 20 games

Full library:
                                                              by_library                  by_cards                      read
  first right, median turn                                             5                         4                       3.5
  first right by turn 1                                    10% (2 of 20)             20% (4 of 20)             15% (3 of 20)
  first right by turn 2                                    22% (4 of 18)             33% (6 of 18)             28% (5 of 18)
  first right by turn 3                                    38% (6 of 16)             44% (7 of 16)             50% (8 of 16)
  first right by turn 4                                    54% (7 of 13)             62% (8 of 13)             69% (9 of 13)
  first right by turn 6                                     62% (5 of 8)              75% (6 of 8)             100% (8 of 8)
  games with a wrong answer                                45% (9 of 20)             25% (5 of 20)             40% (8 of 20)
  turns with a wrong answer                               30% (27 of 91)            20% (18 of 91)            19% (17 of 91)
  games with a sure and wrong answer                       25% (5 of 20)             15% (3 of 20)             20% (4 of 20)
  turns with a sure and wrong answer                      14% (13 of 91)            11% (10 of 91)              9% (8 of 91)
  games that change from one kind to another               15% (3 of 20)             10% (2 of 20)             20% (4 of 20)
  changes of kind per game                                          0.40                      0.20                      0.30
  games that go back to not sure yet                       25% (5 of 20)             20% (4 of 20)             30% (6 of 20)
  returns to not sure yet per game                                  0.35                      0.25                      0.40
  every color found by turn 1                              20% (4 of 20)             20% (4 of 20)             20% (4 of 20)
  every color found by turn 2                              33% (6 of 18)             33% (6 of 18)             33% (6 of 18)
  every color found by turn 3                              56% (9 of 16)             56% (9 of 16)             56% (9 of 16)
  every color found by turn 4                             77% (10 of 13)            77% (10 of 13)            77% (10 of 13)
  every color found by turn 6                               75% (6 of 8)              75% (6 of 8)              75% (6 of 8)

With alpha and its near copies left out:
                                                              by_library                  by_cards                      read
  first right, median turn                                         never                         4                       5.5
  first right by turn 1                                    25% (5 of 20)             20% (4 of 20)              5% (1 of 20)
  first right by turn 2                                    33% (6 of 18)             33% (6 of 18)             33% (6 of 18)
  first right by turn 3                                    38% (6 of 16)             44% (7 of 16)             38% (6 of 16)
  first right by turn 4                                    46% (6 of 13)             62% (8 of 13)             38% (5 of 13)
  first right by turn 6                                     50% (4 of 8)              75% (6 of 8)              62% (5 of 8)
  games with a wrong answer                               50% (10 of 20)             25% (5 of 20)             35% (7 of 20)
  turns with a wrong answer                               31% (28 of 91)            20% (18 of 91)            14% (13 of 91)
  games with a sure and wrong answer                       35% (7 of 20)             15% (3 of 20)              5% (1 of 20)
  turns with a sure and wrong answer                      24% (22 of 91)            11% (10 of 91)              1% (1 of 91)
  games that change from one kind to another                5% (1 of 20)             10% (2 of 20)             25% (5 of 20)
  changes of kind per game                                          0.15                      0.20                      0.35
  games that go back to not sure yet                       45% (9 of 20)             20% (4 of 20)             10% (2 of 20)
  returns to not sure yet per game                                  0.50                      0.25                      0.15
  every color found by turn 1                              20% (4 of 20)             20% (4 of 20)             20% (4 of 20)
  every color found by turn 2                              33% (6 of 18)             33% (6 of 18)             33% (6 of 18)
  every color found by turn 3                              56% (9 of 16)             56% (9 of 16)             56% (9 of 16)
  every color found by turn 4                             77% (10 of 13)            77% (10 of 13)            77% (10 of 13)
  every color found by turn 6                               75% (6 of 8)              75% (6 of 8)              75% (6 of 8)

Marks:
  read, full library: games with a sure and wrong answer, at most 5%: 20.0% (4 of 20), fail
  read, full library: games with any wrong answer, at most 20%: 40.0% (8 of 20), fail
  read, full library: games that change from one kind to another, at most 10%: 20.0% (4 of 20), fail
  read, full library: first right by their turn 4, at least 70%: 69.2% (9 of 13), fail
  read, deck left out: games with a sure and wrong answer, at most 5%: 5.0% (1 of 20), pass
  read, deck left out: games with any wrong answer, at most 20%: 35.0% (7 of 20), fail
  read, deck left out: games that change from one kind to another, at most 10%: 25.0% (5 of 20), fail
  by_cards: games with a sure and wrong answer, at most 5%: 15.0% (3 of 20), fail
  by_cards: games with any wrong answer, at most 20%: 25.0% (5 of 20), fail
  by_cards: games that change from one kind to another, at most 10%: 10.0% (2 of 20), pass
  by_cards: first right by their turn 6, at least 60%: 75.0% (6 of 8), pass

== Saved games against beta (aggro): 3 games

Full library:
                                                              by_library                  by_cards                      read
  first right, median turn                                         never                         2                     never
  first right by turn 1                                     33% (1 of 3)              33% (1 of 3)              33% (1 of 3)
  first right by turn 2                                     50% (1 of 2)             100% (2 of 2)              50% (1 of 2)
  first right by turn 3                                         no games                  no games                  no games
  first right by turn 4                                         no games                  no games                  no games
  first right by turn 6                                         no games                  no games                  no games
  games with a wrong answer                                 67% (2 of 3)               0% (0 of 3)              67% (2 of 3)
  turns with a wrong answer                                 40% (2 of 5)               0% (0 of 5)              40% (2 of 5)
  games with a sure and wrong answer                        33% (1 of 3)               0% (0 of 3)              33% (1 of 3)
  turns with a sure and wrong answer                        20% (1 of 5)               0% (0 of 5)              20% (1 of 5)
  games that change from one kind to another                 0% (0 of 3)               0% (0 of 3)               0% (0 of 3)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                         0% (0 of 3)               0% (0 of 3)               0% (0 of 3)
  returns to not sure yet per game                                  0.00                      0.00                      0.00
  every color found by turn 1                               33% (1 of 3)              33% (1 of 3)              33% (1 of 3)
  every color found by turn 2                              100% (2 of 2)             100% (2 of 2)             100% (2 of 2)
  every color found by turn 3                                   no games                  no games                  no games
  every color found by turn 4                                   no games                  no games                  no games
  every color found by turn 6                                   no games                  no games                  no games

With beta and its near copies left out:
                                                              by_library                  by_cards                      read
  first right, median turn                                         never                         2                     never
  first right by turn 1                                      0% (0 of 3)              33% (1 of 3)               0% (0 of 3)
  first right by turn 2                                      0% (0 of 2)             100% (2 of 2)               0% (0 of 2)
  first right by turn 3                                         no games                  no games                  no games
  first right by turn 4                                         no games                  no games                  no games
  first right by turn 6                                         no games                  no games                  no games
  games with a wrong answer                                  0% (0 of 3)               0% (0 of 3)               0% (0 of 3)
  turns with a wrong answer                                  0% (0 of 5)               0% (0 of 5)               0% (0 of 5)
  games with a sure and wrong answer                         0% (0 of 3)               0% (0 of 3)               0% (0 of 3)
  turns with a sure and wrong answer                         0% (0 of 5)               0% (0 of 5)               0% (0 of 5)
  games that change from one kind to another                 0% (0 of 3)               0% (0 of 3)               0% (0 of 3)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                         0% (0 of 3)               0% (0 of 3)               0% (0 of 3)
  returns to not sure yet per game                                  0.00                      0.00                      0.00
  every color found by turn 1                               33% (1 of 3)              33% (1 of 3)              33% (1 of 3)
  every color found by turn 2                              100% (2 of 2)             100% (2 of 2)             100% (2 of 2)
  every color found by turn 3                                   no games                  no games                  no games
  every color found by turn 4                                   no games                  no games                  no games
  every color found by turn 6                                   no games                  no games                  no games

Fewer than 20 saved games, so no marks.

== Saved games against nil (none of the three): 21 games

Full library:
                                                              by_library                  by_cards                      read
  first right, median turn                                             1                         1                         1
  first right by turn 1                                   86% (18 of 21)            86% (18 of 21)            86% (18 of 21)
  first right by turn 2                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 3                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 4                                         no games                  no games                  no games
  first right by turn 6                                         no games                  no games                  no games
  games with a wrong answer                                19% (4 of 21)             19% (4 of 21)             19% (4 of 21)
  turns with a wrong answer                                17% (4 of 23)             17% (4 of 23)             17% (4 of 23)
  games with a sure and wrong answer                       10% (2 of 21)             10% (2 of 21)             10% (2 of 21)
  turns with a sure and wrong answer                        9% (2 of 23)              9% (2 of 23)              9% (2 of 23)
  games that change from one kind to another                0% (0 of 21)              0% (0 of 21)              0% (0 of 21)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                        5% (1 of 21)              5% (1 of 21)              5% (1 of 21)
  returns to not sure yet per game                                  0.05                      0.05                      0.05
  every color found by turn 1                            100% (21 of 21)           100% (21 of 21)           100% (21 of 21)
  every color found by turn 2                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 3                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 4                                   no games                  no games                  no games
  every color found by turn 6                                   no games                  no games                  no games

With nil and its near copies left out:
                                                              by_library                  by_cards                      read
  first right, median turn                                             1                         1                         1
  first right by turn 1                                  100% (21 of 21)            86% (18 of 21)           100% (21 of 21)
  first right by turn 2                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 3                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 4                                         no games                  no games                  no games
  first right by turn 6                                         no games                  no games                  no games
  games with a wrong answer                                 0% (0 of 21)             19% (4 of 21)              0% (0 of 21)
  turns with a wrong answer                                 0% (0 of 23)             17% (4 of 23)              0% (0 of 23)
  games with a sure and wrong answer                        0% (0 of 21)             10% (2 of 21)              0% (0 of 21)
  turns with a sure and wrong answer                        0% (0 of 23)              9% (2 of 23)              0% (0 of 23)
  games that change from one kind to another                0% (0 of 21)              0% (0 of 21)              0% (0 of 21)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                        0% (0 of 21)              5% (1 of 21)              0% (0 of 21)
  returns to not sure yet per game                                  0.00                      0.05                      0.00
  every color found by turn 1                            100% (21 of 21)           100% (21 of 21)           100% (21 of 21)
  every color found by turn 2                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 3                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 4                                   no games                  no games                  no games
  every color found by turn 6                                   no games                  no games                  no games

Marks:
  read, full library: games with a sure and wrong answer, at most 5%: 9.5% (2 of 21), fail
  read, full library: games with any wrong answer, at most 20%: 19.0% (4 of 21), pass
  read, full library: games that change from one kind to another, at most 10%: 0.0% (0 of 21), pass
  read, full library: first right by their turn 4, at least 70%: no game got that far, fail
  read, deck left out: games with a sure and wrong answer, at most 5%: 0.0% (0 of 21), pass
  read, deck left out: games with any wrong answer, at most 20%: 0.0% (0 of 21), pass
  read, deck left out: games that change from one kind to another, at most 10%: 0.0% (0 of 21), pass
  by_cards: games with a sure and wrong answer, at most 5%: 9.5% (2 of 21), fail
  by_cards: games with any wrong answer, at most 20%: 19.0% (4 of 21), pass
  by_cards: games that change from one kind to another, at most 10%: 0.0% (0 of 21), pass
  by_cards: first right by their turn 6, at least 60%: no game got that far, fail

Dealt hands: each deck is played alone for six turns, with the deck left out of the
library. They check decks that were never an opponent. They are not games.

== Dealt hands of alpha (aggro): 4 hands
                                                              by_library                  by_cards                      read
  first right, median turn                                         never                     never                     never
  first right by turn 1                                      0% (0 of 4)               0% (0 of 4)               0% (0 of 4)
  first right by turn 2                                      0% (0 of 4)               0% (0 of 4)               0% (0 of 4)
  first right by turn 3                                      0% (0 of 4)               0% (0 of 4)               0% (0 of 4)
  first right by turn 4                                      0% (0 of 4)               0% (0 of 4)               0% (0 of 4)
  first right by turn 6                                      0% (0 of 4)               0% (0 of 4)               0% (0 of 4)
  games with a wrong answer                                 75% (3 of 4)              50% (2 of 4)              50% (2 of 4)
  turns with a wrong answer                                12% (3 of 24)              8% (2 of 24)              8% (2 of 24)
  games with a sure and wrong answer                        75% (3 of 4)              50% (2 of 4)              25% (1 of 4)
  turns with a sure and wrong answer                       12% (3 of 24)              8% (2 of 24)              4% (1 of 24)
  games that change from one kind to another                 0% (0 of 4)               0% (0 of 4)               0% (0 of 4)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                        75% (3 of 4)              50% (2 of 4)              50% (2 of 4)
  returns to not sure yet per game                                  0.75                      0.50                      0.50
  every color found by turn 1                               75% (3 of 4)              75% (3 of 4)              75% (3 of 4)
  every color found by turn 2                               75% (3 of 4)              75% (3 of 4)              75% (3 of 4)
  every color found by turn 3                               75% (3 of 4)              75% (3 of 4)              75% (3 of 4)
  every color found by turn 4                               75% (3 of 4)              75% (3 of 4)              75% (3 of 4)
  every color found by turn 6                               75% (3 of 4)              75% (3 of 4)              75% (3 of 4)

Marks:
  read, deck left out: hands with a sure and wrong answer, at most 5%: 25.0% (1 of 4), fail

== Dealt hands of beta (aggro): 2 hands
                                                              by_library                  by_cards                      read
  first right, median turn                                         never                     never                     never
  first right by turn 1                                     50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  first right by turn 2                                     50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  first right by turn 3                                     50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  first right by turn 4                                     50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  first right by turn 6                                     50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  games with a wrong answer                                  0% (0 of 2)               0% (0 of 2)               0% (0 of 2)
  turns with a wrong answer                                 0% (0 of 12)              0% (0 of 12)              0% (0 of 12)
  games with a sure and wrong answer                         0% (0 of 2)               0% (0 of 2)               0% (0 of 2)
  turns with a sure and wrong answer                        0% (0 of 12)              0% (0 of 12)              0% (0 of 12)
  games that change from one kind to another                 0% (0 of 2)               0% (0 of 2)               0% (0 of 2)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                         0% (0 of 2)               0% (0 of 2)               0% (0 of 2)
  returns to not sure yet per game                                  0.00                      0.00                      0.00
  every color found by turn 1                               50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  every color found by turn 2                               50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  every color found by turn 3                               50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  every color found by turn 4                               50% (1 of 2)              50% (1 of 2)              50% (1 of 2)
  every color found by turn 6                               50% (1 of 2)              50% (1 of 2)              50% (1 of 2)

Marks:
  read, deck left out: hands with a sure and wrong answer, at most 5%: 0.0% (0 of 2), pass

== Dealt hands of copy (control): 1 hand
                                                              by_library                  by_cards                      read
  first right, median turn                                             1                         1                         1
  first right by turn 1                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 2                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 3                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 4                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  first right by turn 6                                    100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  games with a wrong answer                                  0% (0 of 1)               0% (0 of 1)               0% (0 of 1)
  turns with a wrong answer                                  0% (0 of 6)               0% (0 of 6)               0% (0 of 6)
  games with a sure and wrong answer                         0% (0 of 1)               0% (0 of 1)               0% (0 of 1)
  turns with a sure and wrong answer                         0% (0 of 6)               0% (0 of 6)               0% (0 of 6)
  games that change from one kind to another                 0% (0 of 1)               0% (0 of 1)               0% (0 of 1)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                         0% (0 of 1)               0% (0 of 1)               0% (0 of 1)
  returns to not sure yet per game                                  0.00                      0.00                      0.00
  every color found by turn 1                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 2                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 3                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 4                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)
  every color found by turn 6                              100% (1 of 1)             100% (1 of 1)             100% (1 of 1)

Marks:
  read, deck left out: hands with a sure and wrong answer, at most 5%: 0.0% (0 of 1), pass

== Dealt hands of nil (none of the three): 3 hands
                                                              by_library                  by_cards                      read
  first right, median turn                                             1                         1                         1
  first right by turn 1                                    100% (3 of 3)             100% (3 of 3)              67% (2 of 3)
  first right by turn 2                                    100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  first right by turn 3                                    100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  first right by turn 4                                    100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  first right by turn 6                                    100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  games with a wrong answer                                  0% (0 of 3)               0% (0 of 3)              33% (1 of 3)
  turns with a wrong answer                                 0% (0 of 18)              0% (0 of 18)              6% (1 of 18)
  games with a sure and wrong answer                         0% (0 of 3)               0% (0 of 3)              33% (1 of 3)
  turns with a sure and wrong answer                        0% (0 of 18)              0% (0 of 18)              6% (1 of 18)
  games that change from one kind to another                 0% (0 of 3)               0% (0 of 3)               0% (0 of 3)
  changes of kind per game                                          0.00                      0.00                      0.00
  games that go back to not sure yet                         0% (0 of 3)               0% (0 of 3)              33% (1 of 3)
  returns to not sure yet per game                                  0.00                      0.00                      0.33
  every color found by turn 1                              100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  every color found by turn 2                              100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  every color found by turn 3                              100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  every color found by turn 4                              100% (3 of 3)             100% (3 of 3)             100% (3 of 3)
  every color found by turn 6                              100% (3 of 3)             100% (3 of 3)             100% (3 of 3)

Marks:
  read, deck left out: hands with a sure and wrong answer, at most 5%: 33.3% (1 of 3), fail

== Saved games with a sure and wrong answer from read (the first such turn)
  a05  full library  turn 1  control 0.90  because of Mk a05 1, Ant
  a07  deck left out  turn 6  control 0.90  because of Mk a07 6, Ant
  a10  full library  turn 1  control 0.90  because of Mk a10 1, Ant
  a14  full library  turn 2  control 0.90  because of Mk a14 2, Ant
  a19  full library  turn 1  control 0.90  because of Mk a19 1, Ant
  b1  full library  turn 2  control 0.90  because of Mk b1 2, Ant
  n01  full library  turn 1  control 0.90  because of Mk n01 1, Ant
  n02  full library  turn 1  control 0.90  because of Mk n02 1, Ant

Shown names without a line in cards.txt, ignored:
  Ape Token (in 1 game)
  Goblin Token (in 2 games)"""


class Whole(Temp):
    """The whole report, on readings that are made up, so that every number in it is its own.

    reading.py is replaced for the cards named "Mk game turn": each has an answer written out
    below for every way and library. A letter is one turn of theirs: "." is not sure yet, "r"
    the right kind and sure, "a", "w" and "m" aggro, control and midrange at 0.89, and "W"
    control at 0.90."""

    # by_library and read with the full library, by_cards, then the two with the deck left out.
    # The colors are those of each turn so far
    ALPHA = """
    a00 ..rrrrr .rrrrrr rrrrrrr WWWWWWW ......r UR,UR,UR,UR,UR,UR,UR
    a01 ...rrrr rrrrrrr .rrrrrr WWWWWWW .....rr U,UR,UR,UR,UR,UR,UR
    a02 .....r. r...... ..rrrrr w...... ....rrr R,R,UR,UR,UR,UR,UR
    a03 mmrrrrr ..r.rrr ...r.rr ....rrr ...rrrr -,U,U,UR,UR,UR,UR
    a04 WWWW... ...rrrr .....rr .r..... ..rrrrr -,-,-,-,-,UR,UR
    a05 wmwmwww .....rr WWWrrrr r...... .rrrrrr U,U,U,U,U,U,UR
    a06 ....... WWWWWWW w.r.w.. r...... w.w.www R,R,R,R,R,R,R
    a07 .r.r.r. wwwwwwr ..rrrrr ....... .....W. UR,UR,UR,UR,UR,UR,UR
    a08 ..rr .rrr r... r.r. wrwr -,UR,UR,UR
    a09 WWWW ...r .ww. r... .rww U,U,UR,UR
    a10 ...r WrWr W.Wr r... .... -,-,-,UR
    a11 rwrw w.w. .... .... .... U,U,U,UR
    a12 .... .... wmww mwmw .... R,R,UR,UR
    a13 www ..r .rr WWW ..r UR,UR,UR
    a14 .r. W.. .WW W.. .rw -,R,UR
    a15 W.W ... ..r ... ... U,U,U
    a16 WW rr .r W. wr R,UR
    a17 .r .. w. WW rw -,-
    a18 r . r w . UR
    a19 W r W W . U
    """
    BETA = """
    b0 rr .r rr .. .. G,G
    b1 .W rr .W .. .. -,G
    b2 w . w . . -
    """
    # games 4 to 20 are alike
    NIL = """
    n00 .w. .w. .w. ... ... -,-,-
    n01 W W W . . -
    n02 W W W . . -
    n03 a a a . . -
    """ + ''.join(f"n{i:02} . . . . . -\n    " for i in range(4, 21))
    # dealt hands have only the answers with the deck left out: by_library, by_cards, read
    DEALT = {
        'alpha': [
            'W..... W..... W.....',
            'W..... W..... w.....',
            'W..... ...... ......',
            '...... ...... ......',
        ],
        'beta': ['rrrrrr rrrrrr rrrrrr', '...... ...... ......'],
        'copy': ['rrrrrr rrrrrr rrrrrr'],
        'nil': ['...... ...... W.....', '...... ...... ......', '...... ...... ......'],
    }
    DEALT_COLORS = {
        'alpha': ['UR', 'UR', 'UR', 'U'],
        'beta': ['G', '-'],
        'copy': ['UR'],
        'nil': ['-', '-', '-'],
    }
    KINDS = {'alpha': 'aggro', 'beta': 'aggro', 'copy': 'control', 'nil': None}
    # copy shares 55 cards with alpha, so it is left out with it
    LISTS = {
        'alpha': '20 Ant\n20 Bee\n20 Rock\n',
        'beta': '60 Cow\n',
        'copy': '20 Ant\n20 Bee\n15 Rock\n5 Elk\n',
        'nil': '60 Gem\n',
    }
    CARDS = [
        creature('Ant', '{U}'),
        creature('Bee', '{R}'),
        creature('Cow', '{G}'),
        card('Elk', '{1}', 'Artifact'),
        card('Gem', '{1}', 'Artifact'),
        card('Rock', '{3}', 'Artifact'),
    ]

    def setUp(self):
        self.root = self.folder()
        self.decks = os.path.join(self.root, 'decks')
        self.cards = os.path.join(self.root, 'cards.txt')
        write_file(os.path.join(self.decks, 'kinds.json'), json.dumps(self.KINDS))
        for name, text in self.LISTS.items():
            write_file(os.path.join(self.decks, name + '.txt'), text)

        # each marker's deck, answers by column, and colors
        self.answers = {}
        for deck, rows in (('alpha', self.ALPHA), ('beta', self.BETA), ('nil', self.NIL)):
            for line in rows.split('\n'):
                if line.strip():
                    game, *columns, colors = line.split()
                    names = ('library', 'cards', 'read', 'library left', 'read left')
                    self.answers[game] = deck, dict(zip(names, columns)), colors.split(',')
        hands = {}
        for deck, rows in self.DEALT.items():
            hands[deck] = []
            for i, (row, colors) in enumerate(zip(rows, self.DEALT_COLORS[deck])):
                game = f'd{deck}{i}'
                columns = dict(zip(('library left', 'cards', 'read left'), row.split()))
                self.answers[game] = deck, columns, [colors] * 6
                hands[deck].append(
                    [{f'Mk {game} {t}' for t in range(1, n + 1)} for n in range(1, 7)]
                )

        markers = [
            card(f'Mk {game} {t}', '{1}', 'Artifact')
            for game, (_, _, colors) in self.answers.items()
            for t in range(1, len(colors) + 1)
        ]
        write_file(self.cards, ''.join(l + '\n' for l in self.CARDS + markers))
        for target, name, value in (
            (readings, '_DECKS', self.decks),
            (readings, '_CARDS', self.cards),
            (readings, 'deals', lambda deck, cards: hands[deck.name]),
            (reading, 'by_library', self.made('library', reading.by_library)),
            (reading, 'by_cards', self.made('cards', reading.by_cards)),
            (reading, 'read', self.made('read', reading.read)),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def made(self, way, real_way):
        kinds = {
            '.': (None, 0.3),
            'a': ('aggro', 0.89),
            'w': ('control', 0.89),
            'm': ('midrange', 0.89),
            'W': ('control', 0.9),
        }

        def answers(shown, *known):
            marks = [n.split()[1:] for n in shown if n.startswith('Mk ')]
            if not marks:
                return real_way(shown, *known)  # the colors of a whole deck
            game, turn = max(marks, key=lambda m: int(m[1]))
            turn = int(turn)
            deck, columns, colors = self.answers[game]
            column = way
            if known:
                there = {d.name for d in known[0]}
                left = deck not in there
                # a deck that is left out takes its near copy with it
                if left and deck == 'alpha' and 'copy' in there:
                    column = None
                elif left:
                    column += ' left'
            if column not in columns:
                return Reading('midrange', '', 0.99, ['Junk'])
            letter = columns[column][turn - 1]
            kind, sure = kinds.get(letter, (self.KINDS[deck], 0.95))
            found = colors[turn - 1].replace('-', '')
            return Reading(kind, found, sure, [f'Mk {game} {turn}', 'Ant'] if kind else [])

        return answers

    def test_whole_report(self):
        games = os.path.join(self.root, 'games')
        extra = {'a05': {1: 'Goblin Token'}, 'b0': {2: 'Goblin Token'}, 'n00': {2: 'Ape Token'}}

        def game(name, label, turns):
            answers = [
                answer(
                    [(2 * t - 1, 'Ben'), (2 * t, 'Ada')],
                    # the games that are skipped show nothing
                    graveyard=', '.join(
                        f'{n}=1'
                        for n in [f'Mk {name} {t}', extra.get(name, {}).get(t)]
                        if n and not name.startswith('s-')
                    ),
                )
                for t in range(1, turns + 1)
            ]
            write_file(os.path.join(games, name, 'seat1.txt'), transcript(*answers))
            write_file(os.path.join(games, name, 'summary.json'), json.dumps({'label': label}))

        for name, (deck, _, colors) in self.answers.items():
            if not name.startswith('d'):
                game(name, f'beta vs {deck}', len(colors))
        game('s-json', '', 1)
        write_file(os.path.join(games, 's-json', 'summary.json'), '{')
        game('s-deck', 'alpha vs delta', 1)

        self.maxDiff = None
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            # marks are missed, and that is not a failure
            self.assertEqual(0, readings.main(['--games', games]))
        self.assertEqual(WHOLE_REPORT + '\n', out.getvalue())

        # a missing line is found for every deck, not only the first
        lines = read_file(self.cards).split('\n')
        write_file(self.cards, '\n'.join(l for l in lines if not l.startswith('Cow ')))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(1, readings.main(['--games', games]))
        self.assertIn('Cow', out.getvalue())


if __name__ == '__main__':
    unittest.main()
