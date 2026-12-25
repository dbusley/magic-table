"""Fast checks with no network and no Java. Run: python3 -m unittest discover tests"""

import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import play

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

    def test_opening_hands(self):
        s = seat()
        yn = [('yes', '#0'), ('no', '#1')]
        q = 'KEEP? (on the play) bottom 0 | '
        self.assertEqual(
            s.guard(ask(q + ', '.join(['Test Field'] * 3 + ['Test Bear'] * 4) + ', '), yn), yn[:1]
        )
        self.assertEqual(s.guard(ask(q + ', '.join(['Test Field'] * 7) + ', '), yn), yn[1:])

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


if __name__ == '__main__':
    unittest.main()
