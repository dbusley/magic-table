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


if __name__ == '__main__':
    unittest.main()
