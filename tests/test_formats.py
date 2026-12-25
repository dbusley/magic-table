"""The answer formats of spec 009, with a stand-in for the model."""

import contextlib, io, json, os, re, shutil, sys, tempfile, unittest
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
    """Always gives the same number, and the text that goes with it."""

    def ask(self, messages, temp=0.3):
        super().ask(messages, temp)
        label = re.findall(r'(?m)^1\. (.*)$', messages[1]['content'])[-1]
        return json.dumps({'reason': 'r', 'move': [label], 'choice': [1], 'plan': ''})


def answer(choice, move=None, reason='r'):
    d = {'reason': reason, 'choice': choice, 'plan': 'p'}
    return json.dumps(d if move is None else {**d, 'move': move})


class Formats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = formats.cases(prompts.FOLDER)
        cls.by = {c.name: c for c in cls.cases}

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
        text = prompts.read(os.path.join(prompts.FOLDER, 'red-long.plain.txt'))
        automatic = int(re.search(r'=== (\d+)\nmenu:\n(?:\d.*\n)+asked: no', text)[1])
        for number in (automatic, 17000):
            with mock.patch.object(formats, 'SAMPLE', {'red-long': (number,)}):
                with self.assertRaisesRegex(
                    ValueError, f'^red-long {number} is not a decision the model is asked$'
                ):
                    formats.cases(prompts.FOLDER)

    def test_today_is_todays_prompt(self):
        self.assertEqual(formats.system('today'), play.SYSTEM)
        for c in self.cases:
            name, number = c.name.split()
            text = prompts.read(os.path.join(prompts.FOLDER, name + '.plain.txt'))
            part = re.search(rf'(?ms)^=== {number}\n(.*?)\n\n=== ', text)[1]
            saved = part.split('\nprompt:\n', 1)[1]
            saved = re.sub(r'(?m)^Your plan from last time: plan \d+\n\n', '', saved)
            self.assertEqual(c.prompts['today'], saved, c.name)

    def test_named(self):
        marker = 'Reply with only this JSON:'
        today, named = formats.system('today'), formats.system('named')
        self.assertEqual(named.split(marker)[0], today.split(marker)[0])
        self.assertIn('"move": ["the text of your choice"], "choice": [number]', named)
        for fmt in ('targets', 'words'):
            self.assertEqual(formats.system(fmt), named)
        for c in self.cases:
            self.assertEqual(c.prompts['named'], c.prompts['today'])
            self.assertEqual(c.menus['named'], c.menus['today'])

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
        self.assertTrue(c.prompts['targets'].endswith('Choose exactly 1.\n' + shown))
        # Plasma Bolt has two amounts, and the engine says which one counts
        self.assertIn('deal 2 damage to yourself', self.labels('red-mirror 22', 'targets'))
        for c in self.cases:
            if c.damage:
                self.assertEqual(sorted(c.menus['words']), sorted(c.menus['targets']))
                self.assertEqual(
                    [cmd for _, cmd in c.menus['words']], [cmd for _, cmd in c.menus['today']]
                )
                self.assertEqual(c.menus['words'][0][0][-8:], 'yourself')
            else:
                self.assertEqual(c.prompts['targets'], c.prompts['named'])
                self.assertEqual(c.menus['targets'], c.menus['named'])
                self.assertNotIn('words', c.menus)
                self.assertNotIn('words', c.prompts)

    def test_read_named(self):
        read = formats.read_named
        self.assertEqual(
            read(answer([1], ['cast Hired Claw {{R}}'], 'why')),
            ([1], ['cast Hired Claw {{R}}'], 'why'),
        )
        self.assertEqual(read('{"move": "end the turn", "choice": 3}'), ([3], ['end the turn'], ''))
        self.assertEqual(read('{"move": [], "choice": "2"}'), ([2], [], ''))
        self.assertEqual(
            read(
                '<think>{"choice": [9]}</think>Not {this}, but:\n```json\n'
                '{"move": ["a {1}"], "choice": [1]}\n```\nor {"move": ["b"], "choice": [2]} {so}'
            ),
            ([2], ['b'], ''),
        )
        for move in ('', '"move": null, ', '"move": {"a": 1}, ', '"move": [["a"]], '):
            self.assertEqual(read('{' + move + '"choice": [1]}'), ([1], [], ''))
        for text in (
            '',
            'choice: 2',
            '2',
            '{"move": ["a"]}',
            '{"choice": "all"}',
            '{"choice": null}',
            '{"choice": [Infinity]}',
            '<think>{"choice": [1]}',
            '{"a":' * 3000,  # deeper than Python's stack
        ):
            self.assertIsNone(read(text), text[:40])

    def test_agrees(self):
        c = self.by['red-mirror 15']  # Strike, Firebrand, Challenger, combat, end the turn
        yes = lambda picks, moves, fmt='named', c=c: self.assertTrue(
            formats.agrees(c, fmt, picks, moves), moves
        )
        no = lambda picks, moves, fmt='named', c=c: self.assertFalse(
            formats.agrees(c, fmt, picks, moves), moves
        )
        yes([0], ['cast Lightning Strike {{1}{R}}'])
        yes([0], ['1. Cast lightning strike'])
        yes([0], ['Lightning Strike'])
        yes([4], ['end the turn now'])
        no([1], ['cast Lightning Strike {{1}{R}}'])
        no([0], ['cast Test Bolt'])
        no([0], [''])
        no([0], [])
        no([0], ['Lightning Strike', 'Fanatical Firebrand'])
        yes([], [])
        c = self.by['red-short 10']
        target = lambda f, *a: f(*a, c=c)
        target(yes, [4], ["Hired Claw 1/2 [opponent's] id77"], 'named')
        target(yes, [5], ["Hired Claw 1/2 [opponent's,sick]"], 'named')
        target(no, [2], ["Hired Claw 1/2 [opponent's]"], 'named')
        for i in (2, 4, 5):
            target(yes, [i], ['Hired Claw'], 'named')
        target(no, [3], ['Hired Claw'], 'named')
        target(yes, [1], ['opponent'], 'named')
        target(no, [0], ['opponent'], 'named')
        target(yes, [0], ['deal 1 damage to your opponent'], 'targets')
        target(no, [1], ['deal 1 damage to your opponent'], 'targets')
        c = self.by['red-blocks 27']  # an attack with two creatures
        both = ['Emberheart Challenger', 'Tersa Lightshatter']
        target(yes, [0, 1], both)
        target(no, [1, 0], both)

    def test_asked_again(self):
        c = self.by['red-mirror 15']
        wrong = answer([1], ['Fanatical Firebrand'])
        model = Stand(wrong, answer([2], ['Fanatical Firebrand']))
        row = formats.run(model, c, 'named')
        self.assertEqual((row['picks'], row['differ'], row['bad']), ([2], 1, 0))
        self.assertEqual(row['command'], [c.menus['named'][1][1]])
        self.assertEqual(row['replies'], list(model.replies))
        first, second = (messages for messages, _ in model.asked)
        self.assertEqual(second[:2], first)
        self.assertEqual(second[2], {'role': 'assistant', 'content': wrong})
        self.assertEqual(
            second[3]['content'],
            'Your move and your number do not match. You wrote "Fanatical Firebrand", but your '
            'number stands for "cast Lightning Strike {{1}{R}}". Reply again with only the JSON.',
        )
        self.assertEqual({temp for _, temp in model.asked}, {0.3})

        model = Stand(wrong, wrong, answer([3], ['Fanatical Firebrand'], 'last'))
        row = formats.run(model, c, 'named')
        self.assertEqual((row['picks'], row['differ'], row['reason']), ([3], 3, 'last'))
        self.assertEqual(len(model.asked), 3)

        # the last usable numbers count, also when later replies cannot be used
        row = formats.run(Stand(wrong, 'no idea'), c, 'named')
        self.assertEqual((row['picks'], row['differ'], row['bad']), ([1], 1, 2))

        # no move, two numbers, and none at all
        model = Stand(answer([1, 2]), answer([], ['Tersa Lightshatter']), answer([], []))
        row = formats.run(model, self.by['red-blocks 27'], 'named')
        self.assertEqual((row['picks'], row['command'], row['differ']), ([], [], 2))
        self.assertIn('You wrote "nothing"', model.asked[1][0][3]['content'])
        self.assertIn(
            '"Emberheart Challenger 2/2 [yours] id8 -> opponent; '
            'Tersa Lightshatter 3/3 [yours] id57 -> opponent"',
            model.asked[1][0][3]['content'],
        )
        self.assertIn('stands for "nothing"', model.asked[2][0][3]['content'])

    def test_unusable(self):
        # what a real seat says after the same replies
        c = self.by['red-blocks 29']  # one creature can block one of two
        replies = ('x' * 600, answer([1, 2]), answer([7]))
        for fmt in ('today', 'named'):
            seat = play.Seat(0, '', 'Ada', Stand(*replies), False, False)
            seat.decktext = ''
            seat.decide(c.question, list(c.menus['today']))
            model = Stand(*replies)
            row = formats.run(model, c, fmt)
            follow = lambda asked: [messages[2:] for messages, _ in asked]
            self.assertEqual(follow(model.asked), follow(seat.model.asked))
            self.assertEqual(len(model.asked), 3)
            self.assertEqual(row['bad'], 3)
            for key in ('picks', 'command', 'strays', 'own_side', 'ended'):
                self.assertIsNone(row[key])
        # today has no move, so a reason that backs another card is not questioned
        model = Stand(answer([1], ['Fanatical Firebrand'], 'Playing Fanatical Firebrand'))
        row = formats.run(model, self.by['red-mirror 15'], 'today')
        self.assertEqual((len(model.asked), row['differ'], row['strays']), (1, None, True))

    def test_strays(self):
        c = self.by['red-mirror 15']
        strays = lambda picks, reason, c=c: formats.strays(c, 'named', picks, reason)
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

    def test_always_one(self):
        rows = [
            formats.run(Follows(), c, fmt) for fmt in formats.FORMATS for c in self.cases if c.damage
        ]
        for fmt, own in (('today', DAMAGE), ('words', DAMAGE), ('targets', 0)):
            mine = [r for r in rows if r['format'] == fmt]
            self.assertEqual(sum(r['own_side'] for r in mine), own, fmt)
            self.assertEqual([r['picks'] for r in mine], [[1]] * DAMAGE)
            self.assertEqual({r['differ'] for r in mine}, {None if fmt == 'today' else 0})
        text = formats.report(rows)
        self.assertRegex(text, r'Damage at its own side +17 of 17 \(100%\) .* 0 of 17 \(0%\) ')
        self.assertEqual(text.count('17 of 17 (100%)'), 3 + 4)

    def test_report(self):
        c = self.by['red-mirror 15']
        wrong = answer([1], ['Fanatical Firebrand'], 'Playing Fanatical Firebrand')
        right = answer([2], ['Fanatical Firebrand'], 'Playing Fanatical Firebrand')
        rows = [
            formats.run(Stand(*replies), c, 'named')
            for replies in ((right,), ('?', wrong, right), (wrong,), ('?',))
        ]
        rows.append(formats.run(Stand(answer([5])), c, 'today'))
        rows.append(formats.run(Follows(), self.by['red-short 10'], 'words'))
        lines = formats.report(rows).split('\n')
        self.assertEqual(lines[0].split(), list(formats.FORMATS))
        cells = {re.split(r'\s{2,}', l)[0]: re.split(r'\s{2,}', l)[1:] for l in lines[1:11]}
        want = {  # today, named, targets, words
            'Decisions': ['1', '1', '0', '1'],
            'Unusable replies': ['0 of 1 (0%)', '4 of 10 (40%)', '-', '0 of 1 (0%)'],
            'No usable answer after three tries': [
                '0 of 1 (0%)',
                '1 of 4 (25%)',
                '-',
                '0 of 1 (0%)',
            ],
            'Name and number differ, first usable reply': [
                '-',
                '2 of 3 (67%)',
                '-',
                '0 of 1 (0%)',
            ],
            'Name and number still differ at the end': ['-', '1 of 3 (33%)', '-', '0 of 1 (0%)'],
            'Reason backs another card': ['-', '1 of 3 (33%)', '-', '-'],
            'Damage at its own side': ['-', '-', '-', '1 of 1 (100%)'],
            'Picked option 1': ['-', '-', '-', '1 of 1 (100%)'],
            'Ended the turn with a castable creature': ['1 of 1 (100%)', '0 of 3 (0%)', '-', '-'],
            'Seconds per decision': ['0.0', '0.0', '-', '0.0'],
        }
        self.assertEqual(cells, want)
        self.assertEqual(
            lines[-4:],
            [
                'This measures whether answers are consistent, not whether the play is good.',
                'Several samples of one decision are not independent, so small differences mean nothing.',
                'named and targets differ only in the damage decisions. Any other gap between them is chance.',
                'words was asked only the damage decisions. Compare it only on the two damage rows.',
            ],
        )

    def test_order(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        code, said = self.command(Follows(), '--out', out)
        self.assertEqual(code, 0)
        with open(out, encoding='utf-8') as f:
            rows = [json.loads(line) for line in f]
        self.assertEqual(len(rows), 760)
        at = 0
        for sample in range(1, 6):
            for i in range(4):
                fmt = formats.FORMATS[(sample - 1 + i) % 4]
                size = DAMAGE if fmt == 'words' else DAMAGE + OTHERS
                block = rows[at : at + size]
                self.assertEqual({(r['format'], r['sample']) for r in block}, {(fmt, sample)})
                self.assertEqual(len({r['case'] for r in block}), size)
                at += size
        self.assertEqual(
            list(rows[0]),
            'case format sample replies bad differ picks command reason strays own_side ended '
            'seconds'.split(),
        )
        self.assertEqual(len(re.findall(r'(?m)^sample \d of 5, ', said)), 20)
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
            self.assertIn('Unfinished: 50 of 304 answers.', said)
            self.assertLess(said.index('Unfinished'), said.index('Unusable replies'))
            self.assertRegex(said, r'Decisions +45 +5 +0 +0\n')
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
