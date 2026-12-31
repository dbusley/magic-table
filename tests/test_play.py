"""Fast checks with no network and no Java. Run: python3 -m unittest discover tests"""

import contextlib, gzip, io, json, os, sys, tempfile, time, types, unittest, warnings
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import formats, play, prompts

# invented cards, in the format the table prints them
CARDS = {
    'Test Bear': 'Test Bear | {1}{G} | Creature - Bear | 2/2 | ',
    'Test Wizard': 'Test Wizard | {1}{U} | Creature - Human Wizard | 1/3 | ',
    'Test Bolt': 'Test Bolt | {R} | Instant | Sample rules text.',
    'Test Blast': 'Test Blast | {X}{R} | Sorcery | Sample rules text.',
    'Test Field': 'Test Field | no cost | Basic Land - Forest | ',
}


def seat(coach=True, state='', name='Ada'):
    s = play.Seat(0, 'key', name, object(), False, coach)
    s.cards = dict(CARDS)
    s.deck = list(CARDS)
    s.count = {n: 4 for n in CARDS}
    s.state = state
    s.send = lambda *c: ''
    return s


def ask(q='', kind='pick', lo=1, hi=1, opts=('x',), harm=False, good=False):
    return dict(kind=kind, q=q, opts=list(opts), lo=lo, hi=hi, harm=harm, good=good)


MAIN1 = '== Turn 3 (MINE) MAIN1 | me 20 life, lib 50 | them 20 life, hand 5 | pool 0\n  THEIRS {}\n  MINE {Test Field=3}'


class Replies(unittest.TestCase):
    def test_plain_json(self):
        self.assertEqual(
            play.read_choice('{"reason": "r", "choice": [2], "plan": "p"}'), ([2], 'p', 'r')
        )

    def test_chatter_and_thinking(self):
        self.assertEqual(
            play.read_choice(
                '<think>{"choice":[9]}</think>Sure:\n```json\n{"choice": [1, 3]}\n```'
            )[0],
            [1, 3],
        )

    def test_single_number(self):
        self.assertEqual(play.read_choice('{"choice": 4}')[0], [4])
        self.assertEqual(play.read_choice(' 7. ')[0], [7])

    def test_empty_list_is_an_answer(self):
        self.assertEqual(play.read_choice('{"choice": []}')[0], [])

    def test_no_answer(self):
        for t in ('', 'I would attack.', '{"choice":"all"}', '<think>{"choice":[1]}'):
            self.assertIsNone(play.read_choice(t), t)

    def test_control_characters_removed(self):
        self.assertNotIn(
            '\x1b', play.read_choice('{"choice":[1],"reason":"\\u001b]0;hi\\u0007 ok"}')[2]
        )


    def test_partial_reveal_is_remembered(self):
        s = seat()
        line = 'REVEALED (their Hand, 3 of 7): Shock, Mountain, Lava Spike'
        s.parse(f'  {line}\n? DISCARD from Ben  [choose 1..1]\n    #0 Shock\n>>> DECISION D4')
        self.assertEqual(s.events, [line])


class Menus(unittest.TestCase):
    def test_parse_prompt(self):
        p = seat().parse(
            '? TARGET for something  [choose 1..2]\n  HARMFUL\n    #0 one\n    #1 two\n>>> DECISION D4'
        )
        self.assertIsNone(play.re.search(r'choose', p['q']))
        self.assertEqual((p['lo'], p['hi'], p['opts']), (1, 2, ['one', 'two']))

    def test_land_drop_comes_first(self):
        s = seat(state=MAIN1)
        m = s.menu(ask(kind='act', opts=['play Test Field id1', 'cast Test Bear {1}{G}  id2']))
        self.assertEqual([x[1] for x in s.guard(ask(kind='act'), m)], ['play Test Field id1'])

    def test_plain_mode_keeps_everything(self):
        s = seat(coach=False, state=MAIN1)
        m = s.menu(ask(kind='act', opts=['play Test Field id1']))
        self.assertEqual(s.guard(ask(kind='act'), m), m)

    def test_lethal_goes_to_combat(self):
        s = seat(state=MAIN1)
        s.lethal = {'id5'}
        m = s.menu(ask(kind='act', opts=['cast Test Bear {1}{G}  id2']))
        self.assertEqual([x[1] for x in s.guard(ask(kind='act'), m)], ['next'])

    def test_removal_never_targets_own_side(self):
        s = seat()
        m = [
            ('Test Bear 2/2 [mine] id1', '#0'),
            ('Test Bear 2/2 [theirs] id2', '#1'),
            ('Ada', '#2'),
            ('Ben', '#3'),
        ]
        self.assertEqual([x[1] for x in s.guard(ask('TARGET for t', harm=True), m)], ['#1', '#3'])
        self.assertEqual([x[1] for x in s.guard(ask('TARGET for t', good=True), m)], ['#0', '#2'])

    def test_x_is_affordable_and_not_zero(self):
        s = seat(state=MAIN1)
        p = ask('X for Test Blast', opts=[str(i) for i in range(11)])
        self.assertEqual([x[1] for x in s.guard(p, s.menu(p))], ['#1', '#2'])

    def test_an_x_list_without_zero_keeps_its_first(self):
        s = seat(state=MAIN1)
        p = ask('X for Test Blast', opts=['1', '2'])  # a card forbids zero
        self.assertEqual([x[1] for x in s.guard(p, s.menu(p))], ['#0', '#1'])

    def test_opening_hands(self):
        s = seat()
        yn = [('yes', '#0'), ('no', '#1')]
        q = 'KEEP? (on the play) bottom 0 | '
        self.assertEqual(
            s.guard(ask(q + ', '.join(['Test Field'] * 3 + ['Test Bear'] * 4) + ', '), yn), yn[:1]
        )
        self.assertEqual(s.guard(ask(q + ', '.join(['Test Field'] * 7) + ', '), yn), yn[1:])
        # the limits. The Lantern needs no color, so only the number of lands can send a hand back.
        s.cards = {
            'Mountain': 'Mountain | no cost | Basic Land - Mountain | ({T}: Add {R}.)',
            'Hired Claw': 'Hired Claw | {R} | Creature - Lizard Mercenary | 1/2 | Sample rules text.',
            'Test Lantern': 'Test Lantern | {1} | Artifact | Sample rules text.',
        }
        s.deck = list(s.cards)
        for size in (6, 7):
            for land, want in ((0, 1), (1, 1), (2, 0), (5, 0), (6, 1)):
                spells = (['Test Lantern'] + ['Hired Claw'] * 6)[: size - land]
                hand = ['Mountain'] * land + spells
                self.assertTrue(s.castable(hand), hand)
                self.assertEqual(s.guard(ask(q + ', '.join(hand) + ', '), yn), [yn[want]], hand)

    def test_check_rejects_bad_picks(self):
        s = seat()
        m = [
            ('A 1/1 id1 blocks C 3/3 id3 (needs 2 blockers)', '#0'),
            ('B 1/1 id2 blocks C 3/3 id3 (needs 2 blockers)', '#1'),
        ]
        p = ask('BLOCKS', lo=0, hi=2)
        self.assertTrue(s.check(p, m, [5]))
        self.assertTrue(s.check(p, m, [0]))
        self.assertIsNone(s.check(p, m, [0, 1]))
        self.assertIsNone(s.check(p, m, []))


class OpeningHands(unittest.TestCase):
    "With help, a hand is kept only if its lands make the colors of a cheap card."

    # as the table prints them, with a literal \n between the lines
    RED = {
        'Mountain': 'Mountain | no cost | Basic Land - Mountain | ({T}: Add {R}.)',
        'Soulstone Sanctuary': 'Soulstone Sanctuary | no cost | Land | {T}: Add {C}.\\n'
        "{4}: This land becomes a 3/3 creature with vigilance. It's still a land.",
        'Rockface Village': 'Rockface Village | no cost | Land | {T}: Add {C}.\\n'
        '{T}: Add {R}. Spend this mana only to cast a creature spell.\\n'
        '{R}, {T}: Target Lizard gets +1/+0.',
        'Hired Claw': 'Hired Claw | {R} | Creature - Lizard Mercenary | 1/2 | Sample rules text.',
        'Burst Lightning': 'Burst Lightning | {R} | Instant | Sample rules text.',
        'Nova Hellkite': 'Nova Hellkite | {3}{R}{R} | Creature - Dragon | 4/5 | Flying',
    }
    YN = [('yes', '#0'), ('no', '#1')]
    SOUL, MOUNTAIN, VILLAGE = 'Soulstone Sanctuary', 'Mountain', 'Rockface Village'

    def table(self, cards=None):
        s = seat()
        s.cards = dict(cards or self.RED)
        s.deck = list(s.cards)
        return s

    def answer(self, s, hand, bottom=0):
        q = f'KEEP? (on the play) bottom {bottom} | ' + ''.join(n + ', ' for n in hand)
        return [x[0] for x in s.guard(ask(q), self.YN)]

    def can(self, cost, *lands, kind='Instant'):
        "castable() of one invented card and lands given as 'type line | rules text'."
        cards = {f'Land {i}': f'Land {i} | no cost | {x}'.strip() for i, x in enumerate(lands)}
        cards['Spell'] = f'Spell | {cost} | {kind} | Sample rules text.'
        return self.table(cards).castable(list(cards))

    def test_examples(self):
        soul, mountain, village = self.SOUL, self.MOUNTAIN, self.VILLAGE
        for lands, spells, want in (
            ([soul, soul], ['Hired Claw', 'Burst Lightning'], 'no'),
            ([soul, mountain], ['Burst Lightning'], 'yes'),
            ([soul, village], ['Hired Claw'], 'yes'),
            ([soul, village], ['Burst Lightning'], 'no'),
            ([soul, soul], ['Nova Hellkite'], 'yes'),
        ):
            hand = lands + (spells * 5)[:5]
            self.assertEqual(self.answer(self.table(), hand), [want], hand)

    def test_two_colors(self):
        dual = 'Land | {T}: Add {U} or {B}.'
        island, swamp = 'Basic Land - Island |', 'Basic Land - Swamp |'
        waste = 'Land | {T}: Add {C}.'
        self.assertFalse(self.can('{U}{B}', dual, waste))
        self.assertTrue(self.can('{U/B}', dual, waste))
        self.assertTrue(self.can('{U}{B}', dual, dual))
        self.assertTrue(self.can('{U}{B}', island, swamp))
        self.assertFalse(self.can('{U}{B}', island, island))
        self.assertFalse(self.can('{U}{U}', island, swamp))
        self.assertTrue(self.can('{U}{U}', island, dual))
        self.assertFalse(self.can('{U/B}', 'Basic Land - Mountain |', waste))
        self.assertTrue(self.can('{U/B}', island, waste))  # one of the two colors is enough
        self.assertTrue(self.can('{U/B}', swamp, waste))
        # the two-color land must be left for the symbol that only it can pay
        for lands in ((dual, island), (island, dual)):
            self.assertTrue(self.can('{U}{B}', *lands), lands)
            self.assertTrue(self.can('{B}{U}', *lands), lands)
        # and here two lands have to change places
        wu, ub = 'Land | {T}: Add {W} or {U}.', dual
        self.assertTrue(self.can('{W}{U}{B}', wu, ub, 'Basic Land - Plains |'))
        self.assertFalse(self.can('{W}{U}{B}', wu, ub))

    def test_cheap_cards(self):
        waste = 'Land | {T}: Add {C}.'
        red = 'Basic Land - Mountain |'
        for cost in ('{R}', '{2}{R}', '{X}{2}{R}', '{X}{R}{R}', '{1}{R/G}{R/G}'):
            self.assertFalse(self.can(cost, waste, waste), cost)
        for cost in ('{3}{R}', '{2}{C}{R}', '{4}{U/B}{U/B}', '{10}{R}'):  # not cheap
            self.assertTrue(self.can(cost, waste, waste), cost)
        for cost in ('{1}', '{X}', '{C}', '{0}'):  # no colors
            self.assertTrue(self.can(cost, waste, waste), cost)
        self.assertTrue(self.can('{X}{C}{R}', red, waste))
        # one card that can be cast is enough
        s = self.table()
        self.assertTrue(s.castable([self.MOUNTAIN, self.SOUL, 'Nova Hellkite', 'Hired Claw']))
        cards = dict(self.RED, Bear='Bear | {G} | Creature - Bear | 2/2 | ')
        s = self.table(cards)
        self.assertTrue(s.castable([self.MOUNTAIN, 'Bear', 'Burst Lightning']))
        self.assertTrue(s.castable([self.MOUNTAIN, 'Burst Lightning', 'Bear']))
        self.assertFalse(s.castable([self.SOUL, 'Bear', 'Burst Lightning']))

    def test_lands(self):
        for kind, color in zip(('Plains', 'Island', 'Swamp', 'Mountain', 'Forest'), 'WUBRG'):
            for other in 'WUBRG':
                got = self.can(f'{{{other}}}', f'Basic Land - {kind} |')
                self.assertEqual(got, other == color, (kind, other))
        two = 'Land - Island Swamp | Sample rules text.'
        self.assertTrue(self.can('{U}', two))
        self.assertTrue(self.can('{B}', two))
        self.assertFalse(self.can('{R}', two))
        # Add sentences, and nothing else in the text
        adds = 'Land | {T}: Add {C}.\\n{T}: Add {W}. Activate only as a sorcery.\\n{2}{U}: Draw.'
        self.assertTrue(self.can('{W}', adds))
        self.assertFalse(self.can('{U}', adds))
        self.assertFalse(self.can('{R}', 'Land | {T}: Add {C}.\\n{R}, {T}: Target gets +1/+0.'))
        self.assertFalse(self.can('{R}', 'Land | Sample rules text.'))
        both = 'Land | Enters tapped.\\n{T}: Add {U} or {B}.'
        self.assertTrue(self.can('{B}', both))
        line = 'Land | {T}: Add {U}. {W}: Scry 1. {T}: Add {B}.'  # two Add sentences on one line
        for color, got in (('U', True), ('B', True), ('W', False)):
            self.assertEqual(self.can(f'{{{color}}}', line), got, color)
        # all five
        for text in ('{T}: Add one mana of any color.', 'Choose a basic land type.'):
            for color in 'WUBRG':
                self.assertTrue(self.can(f'{{{color}}}', f'Land | {text}'), (text, color))
        self.assertFalse(self.can('{R}', 'Land | Search for a basic land card.'))
        # creature spells only, line by line
        for newline in ('\\n', '\n'):
            village = newline.join(
                (
                    'Land | {T}: Add {G}.',
                    '{T}: Add {R}. Spend this mana only to cast a creature spell.',
                )
            )
            self.assertTrue(self.can('{R}', village, kind='Artifact Creature - Golem'))
            self.assertFalse(self.can('{R}', village))
            self.assertTrue(self.can('{G}', village))
            self.assertTrue(self.can('{G}', village, kind='Creature - Elf'))
        cavern = (
            'Land | {T}: Add {C}.\\n{T}: Add one mana of any color. Spend this mana only to cast'
            ' a creature spell of the chosen type.'
        )
        self.assertTrue(self.can('{B}', cavern, kind='Creature - Elf'))
        self.assertFalse(self.can('{B}', cavern))
        # no basic land type and no rules text: keep when in doubt
        for color in 'WUBRG':
            self.assertTrue(self.can(f'{{{color}}}', 'Land |'), color)
        self.assertFalse(self.can('{R}', 'Basic Land - Forest |'))

    def test_small_hands(self):
        s = self.table()
        soul, claw = self.SOUL, 'Hired Claw'
        for hand in ([soul], [soul, soul], [self.MOUNTAIN]):
            for size in range(len(hand), 6):
                cards = hand + [claw] * (size - len(hand))
                self.assertEqual(self.answer(s, cards), ['yes'], cards)
        self.assertEqual(self.answer(s, [soul] * 5), ['yes'])  # five cards, five lands
        for size in (1, 4, 5):
            self.assertEqual(self.answer(s, [claw] * size), ['no'], size)
        self.assertEqual(self.answer(s, [soul, soul] + [claw] * 4), ['no'])
        self.assertEqual(self.answer(s, [soul] + [claw] * 5), ['no'])
        self.assertEqual(self.answer(s, [self.MOUNTAIN, soul] + [claw] * 4), ['yes'])
        # a table that shows seven cards and says how many go back
        self.assertEqual(self.answer(s, [soul, soul] + [claw] * 5, bottom=2), ['yes'])
        self.assertEqual(self.answer(s, [soul] + [claw] * 6, bottom=2), ['yes'])
        self.assertEqual(self.answer(s, [soul, soul] + [claw] * 5, bottom=1), ['no'])

    def test_no_help(self):
        person = play.Seat(0, 'key', 'Ada', None, False, True)
        for s in (seat(coach=False), person):
            s.cards, s.deck = dict(self.RED), list(self.RED)
            for hand in (
                [self.SOUL] * 2 + ['Hired Claw'] * 5,
                ['Mountain'] * 3 + ['Hired Claw'] * 4,
            ):
                self.assertEqual(self.answer(s, hand), ['yes', 'no'])


class Cavern(unittest.TestCase):
    """Creature spells of the chosen type are paid for with Cavern of Souls when that works."""

    MANA = '    mana: #1 tap Cavern of Souls for C id9; #2 tap Cavern of Souls for G id9; #3 tap Cavern of Souls for U id9; #4 tap Test Field for G id8;'

    def table(self, chosen, mana=MANA):
        s = seat(
            state='== Turn 4 (MINE) MAIN1\n  MINE {Cavern of Souls<' + chosen + '>=1, Test Field=1}'
        )
        s.send = lambda *c: mana
        return s

    def test_generic_part(self):
        self.assertRegex(
            self.table('Bear').cavern('cast Test Bear {{1}{G}}'), r'^tap id9 for [UG]$'
        )

    def test_coloured_part_only_cavern_can_make(self):
        self.assertEqual(self.table('Wizard').cavern('cast Test Wizard {{1}{U}}'), 'tap id9 for U')

    def test_wrong_type(self):
        self.assertIsNone(self.table('Elf').cavern('cast Test Bear {{1}{G}}'))

    def test_not_a_creature(self):
        self.assertIsNone(self.table('Bear').cavern('cast Test Bolt {{R}}'))

    def test_tapped(self):
        self.assertIsNone(
            self.table('Bear', '    mana: #4 tap Test Field for G id8;').cavern(
                'cast Test Bear {{1}{G}}'
            )
        )


class Winning(unittest.TestCase):
    """The win on board is never missed: burn plus an attack that cannot be stopped."""

    def test_numbers_start_at_one_and_zero_means_none(self):
        self.assertEqual(play.Seat.zero(dict(lo=0), [0]), [])
        self.assertEqual(play.Seat.zero(dict(lo=0), [1]), [0])
        self.assertEqual(play.Seat.zero(dict(lo=1), [0]), [-1])

    def test_burn_goes_to_the_face_when_it_wins(self):
        s = seat()
        m = [('Test Bear 2/2 [theirs] id2', '#0'), ('Ada', '#1'), ('Ben', '#2')]
        p = dict(
            kind='pick',
            q='TARGET for Burst',
            lo=1,
            hi=1,
            opts=[],
            harm=True,
            good=False,
            burn=[4, 4, 6],
        )
        self.assertEqual(s.guard(p, m), [('Ben', '#2')])

    def test_burn_is_a_free_choice_when_it_does_not_win(self):
        s = seat()
        m = [('Test Bear 2/2 [theirs] id2', '#0'), ('Ada', '#1'), ('Ben', '#2')]
        p = dict(
            kind='pick',
            q='TARGET for Burst',
            lo=1,
            hi=1,
            opts=[],
            harm=True,
            good=False,
            burn=[2, 0, 6],
        )
        self.assertEqual(s.guard(p, m), [m[0], m[2]])


# fixtures for spec 005, copied from recorded games; rules text shortened
BLOCK = '''  | Add To Stack: Ben triggered Nova Hellkite targeting [Stingcaster Mage (55)]
  | Combat: Ben assigned Nova Hellkite (104) and Tersa Lightshatter (117) to attack Ada.
== Turn 12 (THEIRS) COMBAT_DECLARE_BLOCKERS | me 10 life, lib 48 | them 12 life, hand 3 | pool 0
  THEIRS {Mountain(T)=4} | Tersa Lightshatter 3/3 [theirs,tapped] id117 | Nova Hellkite 4/5 [theirs,tapped] id104 | Hired Claw 1/2 [theirs,sick] id76
  MINE {Mountain(T)=2, Rockface Village(T)=1} | Hired Claw 1/2 [mine,sick] id18
  MY GY {Emberheart Challenger=1, Fanatical Firebrand=3, Lightning Strike=1, Plasma Bolt=1, Stingcaster Mage=1}
  THEIR GY {Burst Lightning=1, Lightning Strike=1, Tomik, Izzet Sparkmage=1}
  MY HAND: Chandra, Torch of Defiance, 
  ATTACKERS: [Nova Hellkite 4/5 [theirs,tapped] id104 -> Ada, Tersa Lightshatter 3/3 [theirs,tapped] id117 -> Ada]
? BLOCKS  [choose 0..1]
    #0 Hired Claw 1/2 [mine,sick] id18 blocks Tersa Lightshatter 3/3 [theirs,tapped] id117
>>> DECISION D12'''

TARGET = '''? TARGET for Burst Lightning: CARDNAME deals 2 damage to any target. If CARDNAME was kicked, it deals 4 damage instead.  [choose 1]
    #0 Ada
    #1 Ben
    #2 Hired Claw 1/2 [theirs,tapped] id75
>>> DECISION D5'''

STACK = '  STACK: Hired Claw by Ben - Whenever you attack with one or more Lizards, Hired Claw deals 1 damage to target opponent. (Targeting: [[Ada]]) [Number Attackers: [Hired Claw (75)]]'


class Fake:
    """A stand-in model that records what it was sent and gives the replies it was told to."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def ask(self, messages, temp=0.3):
        self.sent.append(messages)
        return self.replies.pop(0)


class Names(unittest.TestCase):
    """The model reads "you" and "opponent". Everything else keeps the names."""

    def table(self, printout=BLOCK, coach=True, name='Ada'):
        s = seat(coach=coach, name=name)
        s.decktext = '4 Test Bear'
        p = s.parse(printout)
        return s, p, s.menu(p)

    def test_prompt_has_no_names(self):
        for coach in (True, False):
            s, p, m = self.table(coach=coach)
            text = s.prompt(p, m)
            for word in ('Ada', 'Ben', 'MINE', 'THEIRS', '[mine', '[theirs'):
                self.assertNotIn(word, text)
            self.assertIn("(OPPONENT'S TURN)", text)
            self.assertIn('\nBoard:\n', text)
            self.assertIn('\nYou decide: BLOCKS', text)
        self.assertIn('The YOU line is your side', play.SYSTEM)

    def test_every_replacement(self):
        rows = [
            ('Ada has 3 cards. Ada discards Shock.', 'you have 3 cards. you discard Shock.'),
            ("Ada's Bear. Ben's Bear.", "your Bear. opponent's Bear."),
            ('Ben attacks Ada. Benalish Adan', 'opponent attacks you. Benalish Adan'),
            (
                '== Turn 2 (MINE) MAIN1 | me 20 life, lib 50 | them 18 life, hand 5 | pool 0',
                "== Turn 2 (YOUR TURN) MAIN1 | you 20 life, lib 50 | opponent 18 life, hand 5 | pool 0",
            ),
            ('== Turn 2 (THEIRS) MAIN1', "== Turn 2 (OPPONENT'S TURN) MAIN1"),
            ('  MINE {}\n  THEIRS {}', '  YOU {}\n  OPPONENT {}'),
            (
                '  MY GY {}\n  THEIR GY {}\n  MY HAND: ',
                '  YOUR GY {}\n  OPPONENT GY {}\n  YOUR HAND: ',
            ),
            ('X [mine,sick] Y [theirs]', "X [yours,sick] Y [opponent's]"),
            ('Test Bear 2/2 id1 -> player', 'Test Bear 2/2 id1 -> opponent'),
            ('REVEALED (their Hand, 1 of 2): Shock', "REVEALED (opponent's Hand, 1 of 2): Shock"),
        ]
        for before, after in rows:
            self.assertEqual(seat().you(before), after)
        self.assertEqual(
            seat(name='Ben').you("Ben has Ada's card. Ada discards. Ben discards."),
            "you have opponent's card. opponent discards. you discard.",
        )
        self.assertIn('(Targeting: [[you]])', seat().you(STACK))
        self.assertIn('by opponent - ', seat().you(STACK))
        self.assertEqual(seat().you(''), '')

    def test_log_and_commands_keep_the_names(self):
        s = seat()
        s.model = Fake('{"choice": [2]}')
        sent = []

        def send(*cmds):
            sent.append(cmds)
            if cmds == ('deck',):
                return '4 Test Bolt | {R} | Instant | Sample rules text.'
            if cmds and cmds[0].startswith('card '):
                return ''
            return TARGET if not cmds else 'GAME OVER'

        s.send = send
        s.coach = False
        s.play()
        text = s.model.sent[0][1]['content']
        self.assertIn('\n1. you\n2. opponent\n', text)
        self.assertEqual(sent[-1], ('#1',))
        self.assertIn('-> Ben  [', s.log[-1])

    def test_nothing_else_changes(self):
        s, p, m = self.table()
        before = (s.state, list(s.events), list(m), dict(p, opts=list(p['opts'])))
        s.prompt(p, m)
        self.assertEqual((s.state, s.events, m, p), before)
        self.assertEqual(s.n['helped'], 0)

    def test_card_names_survive(self):
        for where in ('deck', 'seen', 'cards'):
            s = seat()
            name = 'Ben-Ben, Akki Hermit'
            if where == 'deck':
                s.deck.append(name)
            else:
                getattr(s, where)[name] = ''
            self.assertEqual(s.you(f'Ben cast {name}.'), f'opponent cast {name}.', where)

    def test_retry_message(self):
        s = seat()
        s.decktext = '4 Test Bear'
        blocker = 'A 1/1 [mine] id1 blocks C 3/3 [theirs,tapped] id3 (needs 2 blockers)'
        m = [(blocker, '#0'), (blocker.replace('A 1/1 [mine] id1', 'B 1/1 [mine] id2'), '#1')]
        s.model = Fake('{"choice": [1]}', '{"choice": []}')
        s.decide(ask('BLOCKS', lo=0, hi=2, opts=[x for x, _ in m]), m)
        retry = s.model.sent[1][-1]['content']
        self.assertIn('2 creatures together', retry)
        self.assertNotIn('[theirs', retry)

    def test_rules_and_facts_unchanged(self):
        s, p, m = self.table()
        rule = 'Test Bolt | {R} | Instant | Ada, Ben, MINE and [theirs stay.'
        fact = 'If you do not block, they deal 7.'
        s.cards['Test Bolt'] = rule
        s.events.append('Ben cast Test Bolt.')
        s.facts = [fact]
        s.decktext = '4 Ben Test Card'
        s.plan = 'Hold up mana against Ben.'
        text = s.prompt(p, m)
        for kept in (rule, fact, 'Your deck: 4 Ben Test Card', s.plan):
            self.assertIn(kept, text)


# fixtures for spec 014: questions as the table prints them, rules text shortened
DECK_014 = '''4 Swamp | no cost | Basic Land - Swamp | ({T}: Add {B}.)
4 Requiting Hex | {B} | Instant | Sample rules text.
2 Multiversal Passage | no cost | Land | Sample rules text.
2 Stock Up | {2}{U} | Sorcery | Sample rules text.
2 Bitter Triumph | {1}{B} | Instant | Sample rules text.
4 Superior Spider-Man | {2}{U}{B} | Legendary Creature - Spider Human Hero | 4/4 | Sample rules text.
4 Seasoned Cryomancer | {1}{U}{U} | Creature - Human Wizard | 2/2 | Sample rules text.
'''
HAND = [
    'Swamp (Hand) id46',
    'Requiting Hex (Hand) id22',
    'Multiversal Passage (Hand) id30',
    'Stock Up (Hand) id12',
]
CREATURE_HAND = ['Superior Spider-Man 4/4 (Hand) id42', 'Bitter Triumph (Hand) id2', HAND[0]]
NAME_LAND = '? NAME a card for Petrified Hamlet: Land\n>>> DECISION D3'
APPLY = '? Apply? copy a creature with Spider-Man  [choose 1]\n    #0 yes\n    #1 no\n>>> DECISION D4'
COPY = '''? Superior Spider-Man: Choose a card   [choose 1]
    #0 Seasoned Cryomancer 2/2 (Graveyard) id35
    #1 Superior Spider-Man 4/4 (Graveyard) id43
>>> DECISION D5'''


def discard(opts, num=2, kind='Creature'):
    lines = ''.join(f'    #{i} {o}\n' for i, o in enumerate(opts))
    return f'? DISCARD {num}, or 1 of type {kind}  [choose 1..{num}]\n{lines}>>> DECISION D2'


class Table:
    '''A stand-in for the table: answer(command) gives the next printout.'''

    def __init__(self, first, answer=lambda c: 'GAME OVER.'):
        self.first, self.answer, self.sent = first, answer, []

    def __call__(self, *cmds):
        if not cmds:
            return self.first
        if cmds == ('deck',):
            return DECK_014
        if cmds[0].startswith('card ') or cmds[0] in ('facts', 'mana', 'view'):
            return ''
        self.sent.append(';'.join(cmds))
        if len(self.sent) > 40:  # a loop must fail the test, not hang it
            return 'GAME OVER.'
        return self.answer(self.sent[-1])


class Picker:
    '''A stand-in model that always picks the same things: by menu label where it can.'''

    def __init__(self, *wanted):
        self.wanted, self.sent = wanted, []

    def ask(self, messages, temp=0.3):
        self.sent.append(messages)
        menu = play.re.findall(r'(?m)^(\d+)\. (.*)$', messages[1]['content'])
        picks = [int(i) for i, label in menu if label in self.wanted]
        return '{"choice": %s}' % picks


class FakeProcess:
    '''A stand-in for the table's Java process. It runs until it is killed.'''

    def __init__(self, stdout, result='', late=False, slow=False):
        self.out, self.result, self.late, self.killed = stdout.name, result, late, False
        self.stdin = io.BytesIO()
        stdout.close()
        if not slow:
            self.load()
        if result and not late:
            self.finish()

    def load(self):
        with open(self.out, 'w') as f:
            f.write('ready\n')

    def finish(self):
        folder = os.path.dirname(self.out)
        with open(os.path.join(folder, 'result.txt'), 'w') as f:
            f.write(self.result)

    def poll(self):
        if self.late:  # the result appears just as the time runs out
            self.finish()
        return 0 if self.killed else None

    def kill(self):
        self.killed = True


class FakeRecorder:
    def __init__(self, show, port, admin, out, meta, hide=None):
        self.meta = meta

    def start(self):
        pass

    def finish(self, result):
        pass


WIN = 'GAME OVER. Winner: Ada on turn 5 | Ben lost'


@contextlib.contextmanager
def stand_in_games(*games, limits=(), naps=None):
    '''Run one_game without Java. games: FakeProcess arguments, one for each game.'''
    procs, todo, limit = [], list(games), list(limits)

    def popen(cmd, stdin, stdout, stderr):
        stderr.close()
        procs.append(FakeProcess(stdout, **todo.pop(0)))
        return procs[-1]

    nap = time.sleep

    def sleep(s):
        if naps is not None:
            naps.append(s)
        nap(min(s, 0.01))

    with tempfile.TemporaryDirectory() as d, warnings.catch_warnings():
        warnings.simplefilter('ignore', ResourceWarning)
        with contextlib.ExitStack() as stack:
            for patch in (
                mock.patch.object(play, 'H', d),
                mock.patch.object(play.runtime, 'ready', lambda: None),
                mock.patch.object(play.runtime, 'command', lambda *a: ['stand-in']),
                mock.patch.object(play.subprocess, 'Popen', popen),
                mock.patch.object(play.viewer, 'Recorder', FakeRecorder),
                mock.patch.object(play.time, 'sleep', sleep),
                mock.patch.object(play, 'minutes', lambda a: limit.pop(0)),
            ):
                stack.enter_context(patch)
            yield procs


class NoVoid(unittest.TestCase):
    def seat(self, coach, model=None):
        s = play.Seat(0, 'key', 'Ada', model or Picker(), False, coach)
        for line in DECK_014.strip().split('\n'):
            rules = line.split(' ', 1)[1]
            s.cards[rules.split(' | ')[0]] = rules
        s.deck = list(s.cards)
        s.decktext = 'a deck'
        s.send = lambda *c: ''
        return s

    def question(self, s, printout):
        p = s.parse(printout)
        return p, s.menu(p)

    def test_discard_without_creature(self):
        for coach in (True, False):
            with self.subTest(coach=coach):
                model = Fake('{"choice": [2]}', '{"choice": [1, 2]}')
                s = self.seat(coach, model)
                s.send = table = Table(discard(HAND))
                s.play()
                self.assertEqual(table.sent, ['#0;#1'])
                text = model.sent[0][1]['content']
                self.assertIn(
                    'Discard 2 cards. You have no Creature card, so 1 card is not enough.\n'
                    'Choose exactly 2.\n1. ',
                    text,
                )
                self.assertNotIn('DISCARD', text)
                self.assertNotIn('enough alone', text)
                self.assertTrue(
                    model.sent[1][-1]['content'].startswith(
                        'You chose 1 card. Discard 2 cards: you have no Creature card.'
                    )
                )
                self.assertEqual(s.n['bad'], 1)

    def test_discard_with_creature(self):
        for coach in (True, False):
            with self.subTest(coach=coach):
                s = self.seat(coach)
                p, m = self.question(s, discard(CREATURE_HAND))
                self.assertIsNone(s.check(p, m, [0]))
                self.assertEqual(
                    s.check(p, m, [1]),
                    'Bitter Triumph is not a Creature card. Discard 2 cards, or 1 Creature card.',
                )
                for two in ([0, 1], [1, 2], [0, 2]):
                    self.assertIsNone(s.check(p, m, two))
                self.assertTrue(s.check(p, m, [0, 1, 2]))
                self.assertTrue(s.check(p, m, []))
                text = s.prompt(p, m)
                self.assertIn(
                    'Discard 2 cards, or just 1 Creature card.\nChoose from 1 to 2.\n'
                    '1. Superior Spider-Man 4/4 (Hand) id42 (Creature, enough alone)\n'
                    '2. Bitter Triumph (Hand) id2\n'
                    '3. Swamp (Hand) id46',
                    text,
                )

    def test_discard_never_loops(self):
        for coach in (True, False):
            with self.subTest(coach=coach):
                model = Fake(*['{"choice": [2]}'] * 3)
                s = self.seat(coach, model)
                s.send = table = Table(discard(HAND))
                s.play()
                self.assertEqual(table.sent, ['#0;#1'])
                self.assertEqual((s.n['fallback'], s.n['bad']), (1, 3))

    def test_discard_edges(self):
        for coach in (True, False):
            with self.subTest(coach=coach):
                s = self.seat(coach)
                p, m = self.question(s, discard(HAND[:1]))
                self.assertIsNone(s.check(p, m, [0]))
                self.assertEqual(s.unless(p, m), (1, 'Creature', []))
                self.assertIn('Discard 1 card.\nChoose exactly 1.', s.prompt(p, m))

                p, m = self.question(s, discard(HAND, kind='Goblin'))
                self.assertIsNone(s.unless(p, m))
                self.assertIsNone(s.check(p, m, [1]))
                self.assertEqual(s.fallback(p, m), [0])
                self.assertIn('You decide: DISCARD 2, or 1 of type Goblin\nChoose from 1 to 2.', s.prompt(p, m))

                p, m = self.question(s, discard(HAND, kind='Creature/Land'))
                self.assertEqual(s.unless(p, m), (2, 'Creature/Land', [0, 2]))
                p, m = self.question(s, APPLY)
                self.assertIsNone(s.unless(p, m))

    def test_name_a_land(self):
        for coach in (True, False):
            with self.subTest(coach=coach):
                s = self.seat(coach)
                s.cards['Test Field'] = CARDS['Test Field']  # seen, and not in its deck
                s.seen = {'Bitter Triumph': 1, 'Test Field': 1}
                p, m = self.question(s, NAME_LAND)
                self.assertEqual([x[1] for x in m], ['Test Field', 'Swamp', 'Multiversal Passage'])
                for i in range(len(m)):
                    s.model = Fake('{"choice": [%d]}' % (i + 1))
                    s.send = table = Table(NAME_LAND)
                    s.seen = {'Bitter Triumph': 1, 'Test Field': 1}
                    s.play()
                    self.assertEqual(table.sent, [m[i][1]])
                self.assertEqual(
                    s.check(p, m, [3]), '[4] is not on the menu. Use numbers from 1 to 3.'
                )

    def test_name_edges(self):
        basics = ['Plains', 'Island', 'Swamp', 'Mountain', 'Forest']
        for coach in (True, False):
            with self.subTest(coach=coach):
                s = self.seat(coach)
                for i in range(45):
                    s.seen[f'Test Spell {i}'] = 1
                    s.cards[f'Test Spell {i}'] = f'Test Spell {i} | {{R}} | Instant | x'
                _, m = self.question(s, NAME_LAND)
                self.assertEqual([x[0] for x in m], ['Swamp', 'Multiversal Passage'])
                _, other = self.question(s, NAME_LAND.replace(': Land', ': Card'))
                self.assertEqual([x[0] for x in other], [f'Test Spell {i}' for i in range(40)])
                s.deck = ['Bitter Triumph']
                _, m = self.question(s, NAME_LAND)
                self.assertEqual(m, [(n, n) for n in basics])

    def spider_man(self, s):
        def answer(command):
            if command == '#0':  # yes
                return COPY
            if command == '#1' and len(s.send.sent) % 2 == 0:  # the Spider-Man card
                return APPLY
            return 'GAME OVER.'

        s.send = Table(APPLY, answer)
        return s.send

    def test_spider_man_loop(self):
        for coach in (True, False):
            with self.subTest(coach=coach):
                model = Picker('yes', 'Superior Spider-Man 4/4 (Graveyard) id43')
                s = self.seat(coach, model)
                table = self.spider_man(s)
                s.play()
                self.assertEqual(table.sent, ['#0', '#1'] * 3 + ['#1'])
                self.assertEqual(len(model.sent), 6)  # 'no' is taken without asking
                self.assertEqual(
                    s.log[-2:],
                    [
                        '   off the menu, chosen 3 times and nothing changed: yes',
                        'T0 Ada: Apply? copy a creature with Spider-Man -> no  [automatic]',
                    ],
                )

    def answered(self, s, printout, *picks, times=3):
        '''The seat gives the same answer to the same question, through play().'''
        for _ in range(times):
            s.model = Picker(*picks)
            s.send = Table(printout)
            s.play()

    def left(self, s, printout):
        p, m = self.question(s, printout)
        return [x[0] for x in s.fresh(p, s.guard(p, m))]

    def test_counts_start_again(self):
        board = MAIN1 + '\n' + APPLY
        changes = (
            MAIN1.replace('20 life', '19 life') + '\n' + APPLY,
            '  | Life: Ada 20 > 18\n' + APPLY,
        )
        for coach in (True, False):
            with self.subTest(coach=coach):
                for changed in changes:
                    s = self.seat(coach)
                    s.parse(board)
                    self.answered(s, APPLY, 'yes')
                    self.assertEqual(self.left(s, board), ['no'])  # the same board again
                    self.assertEqual(self.left(s, changed), ['yes', 'no'])
                # a change between two rounds starts the count again
                s = self.seat(coach)
                for printout in (APPLY, APPLY, changes[1], APPLY):
                    self.answered(s, printout, 'yes', times=1)
                self.assertEqual(self.left(s, APPLY), ['yes', 'no'])
                # another question, and another answer, have their own counts
                s = self.seat(coach)
                other = APPLY.replace('with Spider-Man', 'twice')
                self.answered(s, APPLY, 'yes', times=2)
                self.answered(s, other, 'yes', times=2)
                self.answered(s, APPLY, 'no', times=2)
                self.assertEqual(self.left(s, APPLY), ['yes', 'no'])
                self.answered(s, APPLY, 'yes', times=1)
                self.assertEqual(self.left(s, APPLY), ['no'])
                self.assertEqual(self.left(s, other), ['yes', 'no'])  # still at 2
                # an answer taken without asking the model counts too
                s = self.seat(coach)
                one = '? TARGET for Test  [choose 1]\n    #0 A\n>>> DECISION D7'
                self.answered(s, one)
                self.assertTrue(s.log[-1].endswith('A  [automatic]'), s.log[-1])
                self.assertEqual(self.left(s, one.replace('#0 A', '#0 A\n    #1 B')), ['B'])

    def test_never_an_empty_menu(self):
        two = '''? TARGET for Test  [choose 2]
    #0 A
    #1 B
    #2 C
>>> DECISION D6'''
        for coach in (True, False):
            with self.subTest(coach=coach):
                s = self.seat(coach)
                self.answered(s, APPLY, 'yes')
                self.answered(s, APPLY, 'no')  # 'yes' is gone, so this is the only one left
                self.assertEqual(self.left(s, APPLY), ['no'])

                s = self.seat(coach)
                self.answered(s, two, 'A', 'B')
                self.assertEqual(self.left(s, two), ['A', 'B', 'C'])
                any_two = two.replace('for Test  [choose 2]', 'for Other  [choose 0..2]')
                self.answered(s, any_two, 'A')
                self.assertEqual(self.left(s, any_two), ['B', 'C'])

                none = two.replace('[choose 2]', '[choose 0..1]')
                s = self.seat(coach)
                self.answered(s, none)  # an empty answer
                self.assertEqual(self.left(s, none), ['A', 'B', 'C'])

                only = '? TARGET for Test  [choose 0..1]\n    #0 A\n>>> DECISION D6'
                s = self.seat(coach)
                self.answered(s, only, 'A')
                self.assertEqual(self.left(s, only), ['A'])

        # help first leaves only their card. It then stays: 'fresh' must not run before
        # help and take it off, which would leave the pilot's own card as the only target.
        harm = '''? TARGET for Test  [choose 1]
  HARMFUL
    #0 A [mine] id1
    #1 B [theirs] id2
>>> DECISION D7'''
        s = self.seat(True)
        self.answered(s, harm)
        s.send = table = Table(harm)
        s.play()
        self.assertEqual(table.sent, ['#1'])

        s = self.seat(True)
        s.model = None
        s.send = table = Table(APPLY, lambda c: APPLY if len(table.sent) < 5 else 'GAME OVER.')
        with mock.patch('builtins.input', lambda p: '1'), contextlib.redirect_stdout(io.StringIO()):
            s.play()
        self.assertEqual(table.sent, ['#0'] * 5)
        self.assertEqual(self.left(s, APPLY), ['yes', 'no'])

    def args(self, **kw):
        a = dict(minutes=None, votes=1, ada='local', ben='ai')
        a.update(kw)
        return types.SimpleNamespace(**a)

    def main(self, *options):
        decks = [os.path.join(os.path.dirname(play.__file__), 'decks', 'red.txt')] * 2
        argv = ['play.py', *decks, '--ada', 'ai', '--no-view', *options]
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out):
            with mock.patch.object(sys.stdin, 'isatty', lambda: False):
                play.main()
        return out.getvalue()

    def test_minutes(self):
        self.assertEqual(play.minutes(self.args()), 30)
        self.assertEqual(play.minutes(self.args(votes=5)), 150)
        self.assertEqual(play.minutes(self.args(ada='me')), 0)
        self.assertEqual(play.minutes(self.args(ben='me', votes=5)), 0)
        self.assertEqual(play.minutes(self.args(ada='me', minutes=7)), 7)
        self.assertEqual(play.minutes(self.args(votes=5, minutes=0)), 0)
        for bad in ('-1', '1.5', 'ten', ''):
            with mock.patch.object(play, 'one_game') as game:
                with self.assertRaises(SystemExit) as e:
                    self.main('--minutes', bad)
            self.assertEqual(str(e.exception), '--minutes must be a whole number, 0 or more.')
            game.assert_not_called()
        for options, want in ((['--minutes', '7'], 7), (['--minutes', '0'], 0), ([], None)):
            got = []

            def one_game(a, *rest):
                got.append(a.minutes)
                return dict(winner='void', turns=0, detail='x', seats={})

            with mock.patch.object(play, 'one_game', one_game):
                with mock.patch.object(play.runtime, 'ready', lambda: None):
                    self.main(*options)
            self.assertEqual(got, [want], options)

    def play_one(self, limit, naps=None, **process):
        a = self.args(ada='ai', deck_a='red.txt', deck_b='red.txt', plain=False, show=False)
        with stand_in_games(process, limits=[limit], naps=naps) as procs:
            r = play.one_game(a, 1, {}, play.viewer.Show())
        self.assertTrue(procs[0].killed)
        return r

    def test_time_limit(self):
        r = self.play_one(0.002)
        self.assertEqual(r['winner'], 'void')
        self.assertTrue(r['detail'].startswith('time limit of 0.002 minutes'), r['detail'])
        naps = []  # a limit that is over on the first pass, when the result has just appeared
        r = self.play_one(1e-9, naps, result=WIN, late=True)
        self.assertNotIn(0.5, naps)  # the limit ended the wait, not the result
        self.assertEqual((r['winner'], r['turns'], r['detail']), ('Ada', 5, 'Ben lost'))

        # a fake clock: the table takes 40 minutes to load, then each look is a minute later
        clock, looks = [0], []

        def sleep(seconds):
            if seconds == 0.3:  # waiting for the table
                clock[0] += 40 * 60
                procs[0].load()
            elif seconds == 0.5:  # waiting for the game
                clock[0] += 60
                self.assertLess(len(looks), 100, 'the game was never stopped')

        def poll():
            looks.append(clock[0])

        a = self.args(ada='ai', deck_a='red.txt', deck_b='red.txt', plain=False, show=False)
        with stand_in_games(dict(slow=True), limits=[30]) as procs:
            with mock.patch.object(play.time, 'sleep', sleep):
                with mock.patch.object(play.time, 'monotonic', lambda: clock[0]):
                    with mock.patch.object(FakeProcess, 'poll', lambda self: poll()):
                        r = play.one_game(a, 1, {}, play.viewer.Show())
        self.assertEqual(r['detail'], 'time limit of 30 minutes')
        # one look while loading, then one a minute from 0 to 30: still running at 29
        self.assertEqual(looks[1:], [40 * 60 + 60 * m for m in range(31)])

    def test_next_game_starts(self):
        with stand_in_games({}, dict(result=WIN), limits=[0.002, 30]) as procs:
            out = self.main('--games', '2')
        self.assertEqual(len(procs), 2)
        self.assertIn('Game 1: void: time limit of 0.002 minutes', out)
        self.assertIn('Game 2: Ada won (Ben lost)', out)
        self.assertRegex(out, r'\(ai\): 1 .*\(ai\): 0 +not counted: 1')


# fixtures for spec 013: invented cards, printed as the table prints them
RULES_013 = {
    n: f'{n} | {cost} | {kind} | {text}'
    for n, cost, kind, text in (
        ('Test Bolt', '{R}', 'Instant', 'Sample rules text.'),
        ('Test Imp', '{R}', 'Creature - Imp', '1/1 | Sample rules text.'),
        ('Test Ogre', '{2}{R}', 'Creature - Ogre', '3/3 | Sample rules text.'),
        ('Test Hex', '{B}', 'Instant', 'Sample rules text.'),
        ('Test Held', '{R}', 'Instant', 'Sample rules text.'),
        ('Test Mine', '{R}', 'Instant', 'Sample rules text.'),
        ('Test Told', '{R}', 'Instant', 'Sample rules text.'),
    )
}
YOURS = 'Rules text of your cards (name | cost | type | power/toughness | text):'
SHOWN = 'Rules text of cards your opponent has shown (name | cost | type | power/toughness | text):'
TODAY = 'You decide: TARGET for Test Bolt: CARDNAME deals 2 damage to any target.'
ASKED = 'You already cast Test Bolt. Who takes the 2 damage?'


def board(theirs=' | Test Ogre 3/3 [theirs] id9', gy='Test Hex=1', stack=''):
    return (
        '== Turn 5 (MINE) MAIN1 | me 20 life, lib 50 | them 20 life, hand 5 | pool 0\n'
        f'  THEIRS {{}}{theirs}\n  MINE {{}} | Test Imp 1/1 [mine] id4\n  MY GY {{}}\n'
        f'  THEIR GY {{{gy}}}\n  MY HAND: Test Bolt, \n{stack}'
    )


def burn(*opts, source='Test Bolt'):
    opts = opts or ('Ada', 'Ben', 'Test Imp 1/1 [mine] id4', 'Test Ogre 3/3 [theirs] id9')
    return (
        f'  HARMFUL\n  BURN 2 1 20\n? TARGET for {source}: CARDNAME deals 2 damage to any target.'
        '  [choose 1]\n'
        + ''.join(f'    #{i} {o}\n' for i, o in enumerate(opts))
        + '>>> DECISION D7'
    )


class Burner:
    '''A stand-in table: each printout in turn, then the end. Keeps the commands.'''

    def __init__(self, *printouts, deck=('Test Bolt', 'Test Imp'), rules=RULES_013):
        self.todo, self.deck, self.rules, self.sent = list(printouts), deck, rules, []

    def __call__(self, *cmds):
        if not cmds:
            return self.todo.pop(0)
        if cmds == ('deck',):
            return ''.join(f'4 {self.rules.get(n) or n + " | {R}"}\n' for n in self.deck)
        if cmds[0].startswith('card '):
            return self.rules.get(cmds[0][5:], '')
        if cmds[0] in ('facts', 'mana', 'view'):
            return ''
        self.sent.append(';'.join(cmds))
        return self.todo.pop(0) if self.todo else 'GAME OVER.'


class Questions(unittest.TestCase):
    def game(self, table, model, coach, name='Ada'):
        s = play.Seat(0, 'key', name, model, False, coach)
        s.send = table
        s.play()
        return s

    def prompts(self, model):
        return [messages[1]['content'] for messages in model.sent]

    def lists(self, text):
        found = {}
        for part in text.split('\n\n'):
            if part.startswith('Rules text'):
                heading, *lines = part.split('\n')
                found[heading] = {line.split(' | ')[0] for line in lines}
        return found

    def test_wordings(self):
        plain = (
            '1. deal 2 damage to your opponent\n'
            "2. deal 2 damage to the opponent's Test Ogre 3/3 [opponent's] id9\n"
            '3. deal 2 damage to yourself\n'
            '4. deal 2 damage to your own Test Imp 1/1 [yours] id4'
        )
        helped = plain.split('\n3. ')[0]
        # the menu number that hits the first thing on the model's side, or the Ogre
        for coach, options, pick, command, logged in (
            (False, plain, 3, '#0', 'Ada'),
            (True, helped, 2, '#3', 'Test Ogre 3/3 [theirs] id9'),
        ):
            with self.subTest(coach=coach):
                model = Fake('{"choice": [%d]}' % pick)
                table = Burner(board() + burn())
                s = self.game(table, model, coach)
                (text,) = self.prompts(model)
                self.assertEqual(
                    text.split('\n\n')[-1], f'{ASKED}\nChoose exactly 1.\n{options}'
                )
                self.assertEqual(
                    self.lists(text),
                    {YOURS: {'Test Bolt', 'Test Imp'}, SHOWN: {'Test Ogre', 'Test Hex'}},
                )
                self.assertNotIn('You decide', text)
                self.assertEqual(table.sent, [command])
                self.assertIn(f' -> {logged}  [', s.log[-1])
                self.assertNotIn('deal 2 damage to', '\n'.join(s.log))

                # the rules are in two lists in every prompt, not only for damage
                model = Fake('{"choice": [1]}')
                self.game(Burner(board() + '    #0 cast Test Bolt {{R}}  id1\n'), model, coach)
                (text,) = self.prompts(model)
                self.assertIn('What do you do now?', text)
                self.assertEqual(set(self.lists(text)), {YOURS, SHOWN})

    def test_question_needs_targets(self):
        asked = 0
        for path in sorted(os.listdir(prompts.FOLDER)):
            if not path.endswith(prompts.MADE):
                continue
            lines = prompts.read(os.path.join(prompts.FOLDER, path)).split('\n')
            for i, line in enumerate(lines):
                found = play.re.search(r'Who takes the (\d+) damage\?$', line)
                if not found:
                    continue
                asked += 1
                self.assertTrue(lines[i + 1].startswith('Choose '), path)
                options = []
                for option in lines[i + 2 :]:
                    if not play.re.match(r'\d+\. ', option):
                        break
                    options.append(option.split('. ', 1)[1])
                self.assertTrue(options, path)
                for option in options:
                    self.assertTrue(
                        option.startswith(f'deal {found[1]} damage to '), f'{path}: {option}'
                    )
        self.assertGreater(asked, 0)

        neither = 'Test Thing (Graveyard) id8'
        for coach in (True, False):
            with self.subTest(coach=coach):
                model = Fake('{"choice": [1]}')
                self.game(Burner(board() + burn('Ada', 'Ben', neither)), model, coach)
                (text,) = self.prompts(model)
                self.assertNotIn('Who takes', text)
                self.assertIn(f'{TODAY}\nChoose exactly 1.\n1. deal 2 damage to your opponent', text)
                self.assertTrue(text.endswith(neither), text)

        for case in formats.cases(prompts.FOLDER):
            for fmt, text in case.prompts.items():
                found = play.re.search(r'Who takes the (\d+) damage\?\nChoose exactly 1\.\n', text)
                if found:
                    for label, _ in case.menus[fmt]:
                        self.assertTrue(
                            label.startswith(f'deal {found[1]} damage to '), f'{case.name} {fmt}'
                        )

    def test_targets_without_question(self):
        # a card the table has no rules text for, then a question with no name before ": "
        nameless = burn().replace('TARGET for Test Bolt: ', 'TARGET for Test Bolt ')
        for printout in (burn(source='Test Token'), nameless):
            for coach in (True, False):
                with self.subTest(printout=printout, coach=coach):
                    model = Fake('{"choice": [1]}')
                    self.game(Burner(board() + printout), model, coach)
                    (text,) = self.prompts(model)
                    self.assertNotIn('Who takes', text)
                    self.assertRegex(text, r'\nYou decide: TARGET for Test (Token|Bolt)')
                    self.assertIn(
                        'Choose exactly 1.\n1. deal 2 damage to your opponent\n'
                        "2. deal 2 damage to the opponent's Test Ogre",
                        text,
                    )

    def test_owners_hides(self):
        # a mirror: the opponent could have any card of the deck, and has not shown most
        deck = ('Test Bolt', 'Test Imp', 'Test Held', 'Test Mine', 'Test Told')
        stack = (
            '  STACK: Test Mine by Ada - Test Mine deals damage.\n'
            '  STACK: Test Hex by Ben - Test Hex does something.\n'
        )
        first = board(gy='', stack=stack).replace('MY HAND: Test Bolt', 'MY HAND: Test Held')
        told = 'REVEALED (their Hand): Test Told'
        for coach in (True, False):
            for name, foe in (('Ada', 'Ben'), ('Ben', 'Ada')):
                with self.subTest(coach=coach, name=name):
                    mine = first.replace('by Ada', 'by ?').replace('by Ben', f'by {foe}')
                    mine = mine.replace('by ?', f'by {name}')
                    act = '    #0 cast Test Bolt {{R}}  id1\n    #1 cast Test Held {{R}}  id2\n'
                    gone = '  | Zone Change: Test Ogre (9) was put into Exile from Battlefield.\n'
                    later = gone + board(theirs='', gy='') + act
                    model = Fake('{"choice": [1]}', '{"choice": [1]}')
                    table = Burner(f'  {told}\n{mine}{act}', later, deck=deck)
                    s = self.game(table, model, coach, name=name)
                    one, two = self.prompts(model)
                    self.assertEqual(self.lists(one)[SHOWN], {'Test Ogre', 'Test Hex'})
                    # it has left the board, and it was shown
                    self.assertEqual(self.lists(two)[SHOWN], {'Test Ogre'})
                    self.assertEqual(s.shown, {'Test Ogre', 'Test Hex'})
                    # the card only on a REVEALED line is quoted, but as one of the model's
                    self.assertIn('Test Told', self.lists(one)[YOURS])
                    self.assertLessEqual(
                        {'Test Imp', 'Test Held', 'Test Mine'}, self.lists(one)[YOURS]
                    )

        s = play.Seat(0, 'key', 'Ada', object(), False)
        s.state = board(theirs='', gy='Test Told=1', stack='  STACK: Taken by Test by Ben - x\n')
        s.state = s.state.replace('MY GY {}', 'MY GY {Test Mine=1}')  # not the opponent's
        self.assertIn('  MY GY {Test Mine=1}\n', s.state)
        s.notice()
        self.assertEqual(s.shown, {'Test Told', 'Taken by Test'})

    def test_person(self):
        table, said = Burner(board() + burn()), io.StringIO()
        with mock.patch('builtins.input', lambda _: '1'), contextlib.redirect_stdout(said):
            self.game(table, None, True)
        self.assertIn(
            '\nTARGET for Test Bolt: CARDNAME deals 2 damage to any target.  (choose 1 to 1, '
            'separated by spaces; blank for none)\n'
            '  1. Ben\n  2. Test Ogre 3/3 [theirs] id9\n  3. Ada\n  4. Test Imp 1/1 [mine] id4\n',
            said.getvalue(),
        )
        for word in ('deal 2 damage to your', 'Who takes'):
            self.assertNotIn(word, said.getvalue())
        self.assertEqual(table.sent, ['#1'])

    def test_fallback(self):
        for coach in (True, False):
            for name, command in (('Ada', '#1'), ('Ben', '#0')):
                with self.subTest(coach=coach, name=name):
                    table = Burner(board() + burn())
                    s = self.game(table, Fake(*['?'] * 3), coach, name=name)
                    self.assertEqual(table.sent, [command])
                    self.assertEqual(s.n['fallback'], 1)


class ChosenModel(unittest.TestCase):
    """A model with exactly the chosen name comes first, on either server (spec 042)."""

    def pick(self, name, first, second=None, url=None):
        """The address and the model that are taken, what was asked, and what was printed.
        first and second are the models of the two servers, None for one that is down."""
        servers = {'1234': first, '11434': second, '9': first}
        asked, said = [], io.StringIO()

        def fetch(req, timeout):
            port, path = play.re.fullmatch(r'http://127\.0\.0\.1:(\d+)(/.*)', req).groups()
            asked.append((port, path))
            if servers[port] is None or path != '/v1/models':
                raise OSError('down')
            return io.BytesIO(json.dumps({'data': [{'id': i} for i in servers[port]]}).encode())

        with mock.patch.object(play, 'fetch', fetch), contextlib.redirect_stdout(said):
            try:
                m = play.Model(url, name, 1, 1)
                found = (m.url.rsplit(':', 1)[1], m.name)
            except SystemExit:
                found = None
        lists = [port for port, path in asked if path == '/v1/models']
        return found, lists, said.getvalue()

    def test_exact_name_first(self):
        both = ['1234', '11434']
        for args, found, lists in (
            # one server
            (('tiny', ['tiny-it', 'tiny']), ('1234', 'tiny'), ['1234']),
            (('tiny', ['tiny-it', 'tiny'], None, 'http://127.0.0.1:9/v1/'), ('9', 'tiny'), ['9']),
            # two servers
            (('tiny', ['tiny-it'], ['tiny']), ('11434', 'tiny'), both),
            (('tiny', ['other'], ['tiny-it', 'tiny']), ('11434', 'tiny'), both),
            (('tiny', ['tiny'], ['tiny']), ('1234', 'tiny'), ['1234']),
            (('tiny', None, ['tiny-it', 'tiny']), ('11434', 'tiny'), both),
            # a part of a name: the first model that contains it, on the first server with one
            (('in', ['tiny-it', 'tiny'], ['tin']), ('1234', 'tiny-it'), both),
            (('TINY', ['other', 'tiny-it', 'tiny']), ('1234', 'tiny-it'), both),
            (('tiny', ['tiny-it'], None), ('1234', 'tiny-it'), both),
            (('tiny', ['tiny-it'], ['tiny-2']), ('1234', 'tiny-it'), both),
            (('tiny', ['other'], ['tiny-2', 'tiny-3']), ('11434', 'tiny-2'), both),
            # no name: the first model
            ((None, ['tiny-it', 'tiny'], ['other']), ('1234', 'tiny-it'), ['1234']),
            (('', [], ['other', 'tiny']), ('11434', 'other'), both),
            # an embedding model is not taken, even by its whole name
            (('embed', ['embed'], ['embed-2']), None, both),
        ):
            with self.subTest(args=args):
                self.assertEqual(self.pick(*args)[:2], (found, lists))

    def test_notes(self):
        note = '  http://127.0.0.1:{} is running, but has no model matching "tiny". It has: {}\n'
        for first, second, want in (
            (['other'], ['tiny'], note.format(1234, 'other')),
            (['tiny-it'], ['other'], ''),  # a model is found, so the other server is no news
            (['tiny-it'], [], ''),
            (['tiny-it'], ['tiny'], ''),
            (['a'], ['b'], note.format(1234, 'a') + note.format(11434, 'b')),
        ):
            with self.subTest(first=first, second=second):
                self.assertEqual(self.pick('tiny', first, second)[2], want)


class EndOfSet(unittest.TestCase):
    '''play.py tells the page the final score. Stand-in games and a stand-in viewer.'''

    def main(self, games, *options, viewing=True, terminal=False, naps=None):
        '''games: a winner, a result or an exception for each. Returns the Show.'''
        deck = os.path.join(ROOT, 'decks', 'red.txt')
        argv = ['play.py', deck, deck, '--ada', 'ai', *options]
        shows, todo = [], list(games)

        class Show(play.viewer.Show):
            def __init__(self):
                super().__init__()
                shows.append(self)

        def one_game(*a):
            r = todo.pop(0)
            if isinstance(r, BaseException):
                raise r
            r = dict(winner=r) if isinstance(r, str) else r
            return dict(dict(turns=1, detail='x', seats={}), **r)

        def sleep(s):
            if naps is not None:
                naps.append((s, shows[0].over))

        with contextlib.ExitStack() as stack:
            for patch in (
                mock.patch.object(sys, 'argv', argv + ([] if viewing else ['--no-view'])),
                mock.patch.object(sys.stdin, 'isatty', lambda: terminal),
                mock.patch.object(play, 'one_game', one_game),
                mock.patch.object(play, 'Model'),
                mock.patch.object(play.runtime, 'ready', lambda: None),
                mock.patch.object(play.viewer, 'Show', Show),
                mock.patch.object(play.viewer, 'serve', lambda show: object()),
                mock.patch.object(play.time, 'sleep', sleep),
                mock.patch('builtins.input', lambda _: ''),
            ):
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            play.main()
        self.assertEqual(todo, [])
        return shows[0]

    def test_over_is_set(self):
        full = self.main(['Ada', 'Ben', 'draw', 'void'], '--games', '4')
        self.assertEqual(
            full.over,
            'Finished: 4 of 4 games. Final score: Ada 1, Ben 1, draws 1, not counted 1.',
        )
        cut = self.main(['Ben', KeyboardInterrupt()], '--games', '3')
        self.assertEqual(cut.over, 'Stopped early: 1 of 3 games. Final score: Ada 0, Ben 1.')
        self.assertEqual(self.main([KeyboardInterrupt()]).over, '')
        self.assertEqual(self.main(['void']).over, '')
        self.assertEqual(
            self.main(['draw']).over,
            'Finished: 1 of 1 games. Final score: Ada 0, Ben 0, draws 1.',
        )
        gone = dict(winner='void', detail='the model server stopped answering')
        self.assertEqual(
            self.main(['Ada', gone], '--games', '3').over,
            'Stopped early: 2 of 3 games. Final score: Ada 1, Ben 0, not counted 1.',
        )
        games = ['Ada', 'Ben', 'Ben', 'Ben']
        both = self.main(games, '--games', '2', '--compare', '--ada', 'local')
        self.assertEqual(
            both.over,
            'Finished: 4 of 4 games. Final score: plain: Ada 1, Ben 1; with help: Ada 0, Ben 2.',
        )

    def test_waits_for_the_page(self):
        over = 'Finished: 1 of 1 games. Final score: Ada 1, Ben 0.'
        for options, want in (
            (dict(), [(2, over)]),
            (dict(viewing=False), []),
            (dict(terminal=True), []),
        ):
            naps = []
            self.main(['Ada'], naps=naps, **options)
            self.assertEqual(naps, want, options)


def turn_lines(*owners, start=1):
    return ''.join(f'  | Turn: Turn {n} ({who})\n' for n, who in enumerate(owners, start))


def act_printout(n, side, events=''):
    return (
        f'{events}== Turn {n} ({side}) MAIN1 | me 20 life, lib 50 | them 20 life, hand 5 | pool 0\n'
        '  THEIRS {}\n  MINE {}\n    #0 play Test Field id1\n>>> DECISION D1'
    )


class OwnTurns(unittest.TestCase):
    def person(self, name='Ada'):
        s = seat(coach=False, name=name)
        s.model = None
        s.decktext = 'a deck'
        return s

    def read(self, s, printout):
        """What a person reads for this printout, and the question."""
        p = s.parse(printout)
        m = s.menu(p)
        out = io.StringIO()
        with mock.patch('builtins.input', lambda _: '1'), contextlib.redirect_stdout(out):
            s.decide(p, m)
        return out.getvalue(), p, m

    def test_person_reads_own_turns(self):
        s = self.person()
        # Ben takes turns 3 and 4: the second is an extra one
        s.parse(turn_lines('Ben', 'Ada') + '>>> DECISION D1')
        out, p, m = self.read(s, act_printout(4, 'THEIRS', turn_lines('Ben', 'Ben', start=3)))
        self.assertIn("\nBen's turn 1\nAda's turn 1\nBen's turn 2\nBen's turn 3\n", out)
        self.assertIn("== Ben's turn 3 (THEIRS) MAIN1 | me 20 life", out)
        out, p, m = self.read(s, act_printout(5, 'MINE', turn_lines('Ada', start=5)))
        self.assertIn("\nAda's turn 2\n", out)
        self.assertIn("== Ada's turn 2 (MINE) MAIN1 | me 20 life", out)
        self.assertNotRegex(out, r'Turn:? \d')
        # what the program and a model read keeps Forge's number
        self.assertTrue(s.state.startswith('== Turn 5 (MINE)'))
        s.events = ['Turn: Turn 5 (Ada)']
        text = s.prompt(p, m)
        self.assertIn('== Turn 5 (YOUR TURN) MAIN1', text)
        self.assertIn('Turn: Turn 5 (you)', text)
        # a question, and a turn whose count is not known
        for name, side, whose in (
            ('Ada', 'MINE', 'Ada'),
            ('Ada', 'THEIRS', 'Ben'),
            ('Ben', 'MINE', 'Ben'),
            ('Ben', 'THEIRS', 'Ada'),
        ):
            out, _, _ = self.read(
                self.person(name), act_printout(9, side, turn_lines('Ben', start=9))
            )
            self.assertIn(f"== {whose}'s turn ({side}) MAIN1", out)
            self.assertIn("\nBen's turn\n", out)
            self.assertNotRegex(out, r'[Tt]urn:? \d')
        asked = turn_lines('Ada') + '== Turn 1 (MINE) MAIN1 | me 20 life\n'
        asked += '? Pick  [choose 1]\n    #0 a\n    #1 b'
        out, _, _ = self.read(self.person(), asked)
        self.assertIn("== Ada's turn 1 (MINE) MAIN1", out)

    def show(self, n, events=''):
        """One move of a seat with --show: what is printed, and the seat's own log."""
        s = play.Seat(0, 'key', 'Ada', Picker('play Test Field'), True, False)
        s.send = Table(act_printout(n, 'MINE', events))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            s.play()
        return out.getvalue(), s.log

    def test_show(self):
        out, log = self.show(3, turn_lines('Ada', 'Ben', 'Ada'))
        self.assertTrue(out.startswith("Ada's turn 2, Ada: play Test Field  ["), out)
        self.assertEqual([l[:25] for l in log], ['T3 Ada: play Test Field  '])
        for n, events in ((0, ''), (3, ''), (3, turn_lines('Ada', start=3))):
            out, log = self.show(n, events)
            self.assertTrue(out.startswith('Ada: play Test Field  ['), out)
            self.assertTrue(log[0].startswith(f'T{n} Ada: play Test Field  ['), log)

    def test_result_line(self):
        deck = os.path.join(ROOT, 'decks', 'red.txt')
        log = ''.join(l[4:] + '\n' for l in turn_lines('Ada', 'Ben', 'Ben').splitlines())
        games = [
            ('Ben', 'won', log),
            ('Ben', 'lost', None),
            ('draw', 'drawn', log),
            ('void', 'void', log),
        ]
        results = []

        def one_game(*a):
            winner, folder, _ = games[len(results)]
            results.append(winner)
            return dict(winner=winner, turns=3, detail='x', seats={}, folder=folder)

        out = io.StringIO()
        with tempfile.TemporaryDirectory() as root:
            for _, folder, text in games:
                os.makedirs(os.path.join(root, 'games', folder))
                if text:
                    with open(os.path.join(root, 'games', folder, 'gamelog.txt'), 'w') as f:
                        f.write(text)
            with (
                mock.patch.object(
                    sys, 'argv', ['play.py', deck, deck, '--ada', 'ai', '--no-view', '--games', '4']
                ),
                mock.patch.object(sys.stdin, 'isatty', lambda: False),
                mock.patch.object(play, 'H', root),
                mock.patch.object(play, 'one_game', one_game),
                mock.patch.object(play.runtime, 'ready', lambda: None),
                contextlib.redirect_stdout(out),
            ):
                play.main()
        lines = [l.rsplit(',', 1)[0] for l in out.getvalue().splitlines() if l.startswith('Game ')]
        self.assertEqual(
            lines,
            [
                "Game 1: Ben won on Ben's turn 2 (x)",
                'Game 2: Ben won (x)',
                'Game 3: draw: x',
                'Game 4: void: x',
            ],
        )

    def test_saved_files_keep_forges_number(self):
        real = play.viewer.Recorder
        a = types.SimpleNamespace(
            ada='ai', ben='ai', deck_a='red.txt', deck_b='red.txt', plain=False, show=False, votes=1
        )
        owners = ('Ada', 'Ben', 'Ada', 'Ben', 'Ada')
        log = ''.join(f'Turn: Turn {n} ({who})\n' for n, who in enumerate(owners, 1))
        with stand_in_games(dict(result=WIN), limits=[30]):
            start = play.subprocess.Popen

            def popen(cmd, stdin, stdout, stderr):
                with open(os.path.join(os.path.dirname(stdout.name), 'gamelog.txt'), 'w') as f:
                    f.write(log)
                return start(cmd, stdin, stdout, stderr)

            with mock.patch.object(play.subprocess, 'Popen', popen):
                with mock.patch.object(play.viewer, 'Recorder', real):
                    r = play.one_game(a, 1, {}, play.viewer.Show())
            folder = os.path.join(play.H, 'games', r['folder'])
            self.assertEqual(play.viewer.last_turn(folder), "Ada's turn 3")
            with open(os.path.join(folder, 'summary.json')) as f:
                self.assertEqual(json.load(f)['turns'], 5)
            with gzip.open(os.path.join(folder, 'replay.json.gz'), 'rt') as f:
                self.assertEqual(json.load(f)['result'], 'Ada wins on turn 5')


if __name__ == '__main__':
    unittest.main()
