"""The test of spec 057, with a stand-in for the model."""

import collections, contextlib, io, json, os, re, runpy, shutil, socket, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import attacks, play, steps, target_first, walkers

# nothing listens here, so code that gets past the stand-in reaches no model
DEAD = 'http://127.0.0.1:1'
JACE = 'The Theorist, Jace Beleren'
MODES = ('plain', 'help')
CLOSING = [
    'This counts choices. It does not show whether more games are won.',
    'With help, the question for the target says which planeswalker can be killed.',
]


def answer(choice, reason='r', plan='p'):
    return json.dumps({'reason': reason, 'choice': choice, 'plan': plan})


def last(prompt):
    return prompt.rsplit('\n\n', 1)[1]


def kind(prompt):
    asked = last(prompt).split('\n')[0]
    if asked == 'You decide: ATTACK with':
        return 'attack'
    return 'target' if asked.startswith('You decide: who to attack') else 'creatures'


def lines(prompt):
    return re.findall(r'(?m)^\d+\. (.*)$', last(prompt))


def creatures(case, target):
    """Those that can attack this target."""
    return [c for t, c in case.options if t == target]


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

    def prompts(self):
        return [messages[1]['content'] for messages, _ in self.asked]


class Cheap(Stand):
    """One of the pilots of section 4 in `target`. In `today` it attacks the opponent with
    everything."""

    def __init__(self, cases, how):
        super().__init__()
        self.how = how
        self.case = {(c.steps.head, c.steps.mode): c.steps for c in cases}

    def reply(self, prompt):
        mode = 'help' if 'Worked out for you' in prompt else 'plain'
        case, what = self.case[prompt.rsplit('\n\n', 1)[0], mode], kind(prompt)
        if what == 'attack':
            menu = [label for label, _ in case.menus['today']]
            return answer([i for i, x in enumerate(menu, 1) if x.endswith('-> opponent')])
        if what == 'target':
            target = 0
            if self.how == 'last':
                target = len(case.targets) - 1
            if self.how == 'fact':
                facts = attacks.walker_facts([label for label, _ in case.menus['today']])
                killed = [
                    i
                    for i, name in enumerate(case.targets[1:], 1)
                    if any(f' kill {name} this turn' in f and 'cannot' not in f for f in facts)
                    and not any(f'Your attackers cannot kill {name}' in f for f in facts)
                ]
                target = killed[0] if killed else 0
            return answer([target + 1])
        every = list(range(1, len(lines(prompt)) + 1))
        return answer(every[:1] if self.how == 'first' else every)


class TargetFirst(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = target_first.cases()

    def setUp(self):
        # no test may reach a server on this computer, whatever the code does
        for target, name in (
            (play, 'fetch'),
            (socket, 'create_connection'),
            (socket.socket, 'connect'),
        ):
            patch = mock.patch.object(target, name, side_effect=AssertionError('the network'))
            patch.start()
            self.addCleanup(patch.stop)

    def folder(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        return d

    def built(self):
        """The cases as already built: building them for every command is slow."""
        return mock.patch.object(target_first, 'cases', return_value=self.cases)

    def command(self, model, *args):
        """Runs main with a stand-in. Returns the exit code and what it printed."""
        said = io.StringIO()
        self.make = mock.Mock(return_value=model)
        with mock.patch.object(play, 'Model', self.make):
            with contextlib.redirect_stdout(said):
                try:
                    code = target_first.main(['--url', DEAD, *args])
                except SystemExit as e:  # Python prints the text of one and exits with 1
                    said.write(str(e.code))
                    code = 1 if isinstance(e.code, str) else e.code
        return code, said.getvalue()

    def read(self, path):
        with open(path, encoding='utf-8') as f:
            return [json.loads(line) for line in f]

    def find(self, **want):
        """The first case with these values. walkers is the number of planeswalkers."""
        for c in self.cases:
            have = {'walkers': len(c.steps.targets) - 1, 'new': c.new, **vars(c.steps)}
            if all(have[k] == v for k, v in want.items()):
                return c
        self.fail(f'no case with {want}')

    def test_samples(self):
        self.assertEqual(target_first.FORMATS, ('today', 'target'))
        old = walkers.cases()
        self.assertEqual(len(self.cases), 174)
        self.assertEqual(sum(c.new for c in self.cases), 60)
        for c, w in zip(self.cases, old):
            s = c.steps
            self.assertEqual(
                (s.name, s.label, s.mode, c.new, s.question),
                (w.name, w.label, w.mode, w.new, w.question),
            )
            self.assertEqual(s.prompts['today'], w.prompts['today'], s.name)
            self.assertEqual(s.menus['today'], w.menus['today'], s.name)

    def questions(self, case, asks, target):
        """The messages sent for one decision, when the pilot picks this target."""
        replies = [answer([target + 1])] if len(case.targets) > 1 else []
        model = Stand(*replies, answer([1]))
        asks(model)
        return [m for m, _ in model.asked]

    def test_questions(self):
        theirs = steps.cases()
        old = [c for c in self.cases if not c.new]
        self.assertEqual(len(old), len(theirs))
        for mine, their in zip(old, theirs):
            for target in range(len(their.targets)):
                self.assertEqual(
                    self.questions(
                        mine.steps, lambda m: target_first.ask(m, mine, 'target'), target
                    ),
                    self.questions(their, lambda m: steps.ask(m, their, 'target'), target),
                    their.name,
                )
        who = 'You decide: who to attack this turn. You choose the creatures after this, and can '
        for c in (c for c in self.cases if c.new):
            s = c.steps
            labels = [label for label, _ in s.menus['today']]
            names = [
                f'{m[1]} (loyalty {m[2]})'
                for label in labels
                for m in [re.search(r' -> (.+?) loyalty (\d+) ', label)]
                if m
            ]
            them = re.search(r'\| opponent (-?\d+) life', s.head)[1]
            targets = [f'your opponent ({them} life)', *dict.fromkeys(names)]
            facts = attacks.walker_facts(labels) if s.mode == 'help' else []
            model = Stand(answer([2]), answer([1]))
            target_first.ask(model, c, 'target')
            first, second = model.prompts()
            want = [who + 'still choose none.', *facts, 'Choose exactly 1.']
            want += [f'{i}. {t}' for i, t in enumerate(targets, 1)]
            self.assertEqual(first, s.head + '\n\n' + '\n'.join(want), s.name)
            self.assertEqual(second, steps.creatures_prompt(s, s.targets[1]), s.name)
            self.assertIn(f'You decide: which creatures attack {targets[1]}.', second)

    def sends(self, case, target, picks):
        """The row, and the menu labels of what it sends."""
        row = target_first.ask(Stand(answer([target]), answer(picks)), case, 'target')
        back = {cmd: label for label, cmd in case.steps.menus['today']}
        return row, [back[c] for c in row['command']]

    def test_answers(self):
        for walkers_, target in ((1, 2), (2, 2), (2, 3), (1, 1)):
            c = self.find(walkers=walkers_)
            s = c.steps
            name = s.targets[target - 1]
            every = creatures(s, name)
            row, sent = self.sends(c, target, list(range(1, len(every) + 1)))
            menu = [label for label, _ in s.menus['today']]
            self.assertEqual(sorted(sent), sorted(menu[s.options[name, x] - 1] for x in every))
            for label in sent:
                self.assertEqual(label.endswith('-> opponent'), target == 1, label)
                if target > 1:
                    self.assertIn(f' loyalty {re.search(r"loyalty (-?[0-9]+)", name)[1]} ', label)
            self.assertEqual(len(row['asked']), 2)
            row, sent = self.sends(c, target, [])
            self.assertEqual((row['command'], sent), ([], []))
        c = self.find(walkers=0)
        row = target_first.ask(Stand(answer([1])), c, 'target')
        self.assertEqual([q['about'] for q in row['asked']], ['creatures'])
        self.assertEqual(len(row['command']), 1)
        # one question without a usable answer, the first or the second: no attack
        win = self.find(label='win', mode='help')
        endless = '{"choice": [1e999]}', 'choice: ' + '9' * 5000, ''
        for replies, asked in (
            (('?',), 1),
            ((answer([2]), '?'), 2),
            *(((x,), 1) for x in endless),
        ):
            row = target_first.ask(Stand(*replies), win, 'target')
            self.assertEqual((row['picks'], row['command'], row['counts']), (None, None, True))
            self.assertEqual((len(row['asked']), row['bad']), (asked, 3), replies)
        # the line has each reply whole
        long = 'x' * 900 + answer([1])
        row = target_first.ask(Stand(long), win, 'today')
        self.assertEqual(row['replies'], [long])
        # and a second try that can be read is taken
        row = target_first.ask(Stand(endless[0], answer([1]), answer([1])), win, 'target')
        self.assertEqual((row['bad'], len(row['command'])), (1, 1))

    def test_other_target(self):
        c = self.find(walkers=1, mode='help')
        jace, face = 'attack Jace', 'attack the opponent'
        self.assertIn(JACE, c.steps.targets[1])

        def said(fmt, *replies):
            row = target_first.ask(Stand(*replies), c, fmt)
            return row['reason_other'], row['plan_other']

        at_jace = answer([2], jace, face)
        self.assertEqual(said('target', at_jace, answer([1], face, jace)), (False, True))
        at_them = answer([1], jace, face)
        self.assertEqual(said('target', at_them, answer([1], face, jace)), (True, False))
        # the first line of the menu is at the opponent or at Jace
        label = c.steps.menus['today'][0][0]
        other = not label.endswith('-> opponent')
        self.assertEqual(said('today', answer([1], jace, face)), (not other, other))
        self.assertEqual(said('target', at_jace, answer([])), (None, None))

    def rows(self, numbers, bad=None):
        """A row for each decision. numbers has, for (new, label, mode, format), how many cases
        count. bad has the unusable replies for (new, mode, format)."""
        rows, seen, spoilt = [], collections.Counter(), collections.Counter()
        for c in self.cases:
            for fmt in target_first.FORMATS:
                s = c.steps
                key = c.new, s.label, s.mode, fmt
                flag = seen[key] < numbers.get(key, 0)
                seen[key] += 1
                where = c.new, s.mode, fmt
                extra = min(1, (bad or {}).get(where, 0) - spoilt[where])
                spoilt[where] += extra
                rows.append(
                    {
                        'case': s.name,
                        'format': fmt,
                        'sample': 1,
                        'label': s.label,
                        'mode': s.mode,
                        'new': c.new,
                        'replies': ['x'] * (extra + 1),
                        'bad': extra,
                        'picks': [1],
                        'command': ['#0'],
                        'counts': flag,
                        'seconds': 1.0,
                        'longest': 1,
                        'asked': [{'about': 'attack', 'picks': [1]}],
                        'reason_other': None,
                        'plan_other': None,
                    }
                )
        return rows

    def numbers(self, *changes):
        """today is wrong in 5 take and 5 player cases, target in 1 and 5: 4 cases gained. changes
        are (new, label, today, target)."""
        found = {}
        for new in (False, True):
            all_ = [(new, 'take', 5, 1), (new, 'player', 5, 5)]
            all_ += [x for x in changes if x[0] == new]
            for _, label, today, target in all_:
                for mode in MODES:
                    found[new, label, mode, 'today'] = today
                    found[new, label, mode, 'target'] = target
        return found

    def judged(self, numbers, bad=None, rows=None):
        """The marks of `target` that did not pass, as (mark, mode, sample) -> word, and the
        verdicts."""
        with self.built():
            said = target_first.report(self.rows(numbers, bad) if rows is None else rows)
        pattern = r'(?m)^(R\d) target, (\w+), (old|new): .*: (passed|failed|cannot be judged)$'
        marks = {m[:3]: m[3] for m in re.findall(pattern, said)}
        verdicts = dict(re.findall(r'(?m)^target, (\w+): (passes|does not pass)$', said))
        # R1 and R2 are shown only
        return (
            {k: v for k, v in marks.items() if v != 'passed' and k[0] not in ('R1', 'R2')},
            verdicts,
            len(marks),
        )

    def test_verdicts(self):
        passes = dict.fromkeys(MODES, 'passes')
        fails = dict.fromkeys(MODES, 'does not pass')
        self.assertEqual(self.judged(self.numbers()), ({}, passes, 26))

        def broken(mark, sample, word='failed'):
            return {(mark, mode, sample): word for mode in MODES}

        for new, sample in ((False, 'old'), (True, 'new')):
            for changes, mark, word in (
                ([(new, 'take', 5, 2)], 'R6', 'failed'),
                ([(new, 'take', 3, 0), (new, 'player', 0, 0)], 'R6', 'cannot be judged'),
                ([(new, 'take', 8, 0), (new, 'player', 3, 5)], 'R4', 'failed'),
                ([(new, 'take', 3, 5), (new, 'player', 8, 0)], 'R7', 'failed'),
            ):
                found = self.judged(self.numbers(*changes))
                self.assertEqual(found[:2], (broken(mark, sample, word), fails), changes)
        found = self.judged(self.numbers((False, 'hold', 0, 5)))
        self.assertEqual(found[:2], (broken('R3', 'old'), fails))
        found = self.judged(self.numbers((True, 'win', 0, 1)))
        self.assertEqual(found[:2], (broken('R8', 'new'), fails))
        for new, mode, sample in ((False, 'help', 'old'), (True, 'plain', 'new')):
            found = self.judged(self.numbers(), {(new, mode, 'target'): 2})
            self.assertEqual(found[0], {('R5', mode, sample): 'failed'})
            self.assertEqual(found[1], passes | {mode: 'does not pass'})
        # a missing answer, or a format without any: no verdict
        rows = self.rows(self.numbers())
        for some in (rows[1:], rows[:-1], [r for r in rows if r['format'] == 'today'], []):
            self.assertEqual(self.judged(None, rows=some), ({}, {}, 0))
        # also when each decision has an answer, but not all have equally many
        two = rows + [r | {'sample': 2} for r in rows]
        self.assertEqual(self.judged(None, rows=two)[1], passes)
        for some in (two[1:], two[:-1]):
            self.assertEqual(self.judged(None, rows=some), ({}, {}, 0))

    def test_no_cheap_pass(self):
        # wrong in old and new, wins thrown away, everything sent in hold
        for how, old, new, thrown, hold in (
            ('first', 10, 10, 0, 0),
            ('all', 10, 10, 0, 17),
            ('last', 10, 11, 10, 17),
            ('fact', 1, 1, 8, 17),
        ):
            with self.built():
                code, said = self.command(Cheap(self.cases, how), '--samples', '1')
            self.assertEqual(code, 0, said)
            for sample, wrong in (('old', old), ('new', new)):
                self.assertIn(
                    f'\nR6 target, help, {sample}: {wrong} of 20 take and player cases had the '
                    'wrong target, today 10: ',
                    said,
                )
            self.assertIn(
                f'\nR8 target, help, new: {thrown} of 10 win cases threw away a certain win, '
                'today 0: ',
                said,
                how,
            )
            self.assertIn(
                f'\nR3 target, help, old: {hold} of 17 hold cases sent everything, today ',
                said,
                how,
            )
            for mode in MODES:
                self.assertIn(f'\ntarget, {mode}: does not pass', said, how)

    def table(self, said, title):
        block = said.split(f'\n{title}\n', 1)[1].split('\n\n')[0].split('\n')
        self.assertEqual(block[0].split(), ['today', 'target'])
        return {re.split(r'\s{2,}', l)[0]: re.split(r'\s{2,}', l)[1:] for l in block[1:]}

    def test_report(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        with self.built():
            code, said = self.command(Cheap(self.cases, 'fact'), '--samples', '1', '--out', out)
            self.assertEqual(code, 0, said)
            rows = self.read(out)
            again = target_first.report(rows)
        self.assertIn('\nModel: stand-in\nSamples: 1\n\n' + again + '\n', said)
        titles = ['Old, plain', 'Old, with help', 'New, plain', 'New, with help', 'Questions']
        at = [said.index(f'\n{t}\n') for t in titles]
        self.assertEqual(at, sorted(at))
        self.assertLess(at[-1], said.index('\nR1 target, plain, old: '))
        self.assertLess(said.index('\nR8 target, help, new: '), said.index('\ntarget, plain: '))
        self.assertEqual(said.rstrip('\n').split('\n')[-2:], CLOSING)
        for title, mode, new in zip(titles, MODES * 2, (False, False, True, True)):
            found = self.table(said, title)
            self.assertEqual(list(found), walkers._names(new)[1:])
            self.assertEqual(found['Decisions'], ['30' if new else '57'] * 2)
            # the longest of all its questions, not only of the first
            mine = [r for r in rows if (r['new'], r['mode']) == (new, mode)]
            self.assertEqual(
                found['Longest prompt in characters'],
                [
                    str(max(r['longest'] for r in mine if r['format'] == f))
                    for f in target_first.FORMATS
                ],
            )
        found = self.table(said, 'Questions')
        names = []
        for title in ('Old, plain', 'Old, with help', 'New, plain', 'New, with help'):
            labels = ['take', 'player', *(['win'] if title.startswith('New') else [])]
            names += [f'{title}, questions asked', f'{title}, questions per decision']
            names += [f'{title}, {x}: chose a planeswalker first' for x in labels]
            names += [
                f'{title}, {x}: the right kind of target first, but nothing sent'
                for x in ('take', 'player')
            ]
        self.assertEqual(list(found), names)
        first = lambda name: found[f'New, with help, {name}']
        self.assertEqual(first('questions asked'), ['30', '60'])
        self.assertEqual(first('questions per decision'), ['1.0', '2.0'])
        self.assertEqual(first('take: chose a planeswalker first'), ['-', '10 of 10 (100%)'])
        self.assertEqual(first('player: chose a planeswalker first'), ['-', '0 of 10 (0%)'])
        self.assertEqual(first('win: chose a planeswalker first'), ['-', '8 of 10 (80%)'])
        nothing = 'the right kind of target first, but nothing sent'
        self.assertEqual(first(f'take: {nothing}'), ['-', '0 of 10 (0%)'])
        # out of those with the right kind first: here some send nothing, some have no answer
        rows = self.rows({})
        picks = {'take': [[2], [2], [2], [1], None], 'player': [[1], [1], [1], [2], None]}
        commands = {'take': [[], ['#0'], None, [], None], 'player': [[], [], ['#0'], [], None]}
        # a later question of one decision is the longest of all
        next(r for r in rows if (r['new'], r['format']) == (True, 'target'))['longest'] = 99999
        for label in picks:
            mine = [
                r
                for r in rows
                if (r['new'], r['mode'], r['format'], r['label']) == (True, 'help', 'target', label)
            ]
            for r, pick, command in zip(mine, picks[label], commands[label]):
                r['asked'] = [{'about': 'target', 'picks': pick}]
                r['command'] = command
        with self.built():
            said = target_first.report(rows)
        found = self.table(said, 'New, plain')
        self.assertEqual(found['Longest prompt in characters'], ['1', '99999'])
        found = self.table(said, 'Questions')
        self.assertEqual(first('take: chose a planeswalker first'), ['-', '3 of 5 (60%)'])
        self.assertEqual(first('player: chose a planeswalker first'), ['-', '1 of 5 (20%)'])
        self.assertEqual(first(f'take: {nothing}'), ['-', '1 of 3 (33%)'])
        self.assertEqual(first(f'player: {nothing}'), ['-', '2 of 3 (67%)'])

    def test_order(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        seen = []  # before each question of the first decisions, the lines in the file

        class Looks(Stand):
            def reply(look, prompt):
                if len(look.asked) <= 100:
                    seen.append(len(self.read(out)))
                return answer([1])

        model = Looks()
        with self.built():
            code, said = self.command(model, '--model', 'some', '--out', out)
        self.assertEqual(code, 0, said)
        self.make.assert_called_once_with(DEAD, 'some', 16384, 3000)
        self.assertIn('stand-in: 1740 answers to collect.', said)
        self.assertEqual(seen, list(range(100)))
        rows = self.read(out)
        self.assertEqual((len(rows), len(model.asked)), (1740, 2320))
        self.assertEqual({temp for _, temp in model.asked}, {0.3})
        # the report that was printed covers every line of the file, of all 5 samples
        with self.built():
            self.assertIn('\n\n' + target_first.report(rows) + '\n', said)
        found = self.table(said, 'Questions')
        for new, mode, title in (
            (False, 'plain', 'Old, plain'),
            (False, 'help', 'Old, with help'),
            (True, 'plain', 'New, plain'),
            (True, 'help', 'New, with help'),
        ):
            self.assertEqual(
                found[f'{title}, questions asked'],
                [
                    str(
                        sum(
                            len(r['asked'])
                            for r in rows
                            if (r['new'], r['mode'], r['format']) == (new, mode, f)
                        )
                    )
                    for f in target_first.FORMATS
                ],
            )
        self.assertEqual({m[0]['content'] for m, _ in model.asked}, {play.SYSTEM})
        for sample, formats_ in enumerate(
            (('today', 'target'), ('target', 'today')) * 2 + (('today', 'target'),), 1
        ):
            for fmt in formats_:
                block, rows = rows[:174], rows[174:]
                self.assertEqual({(r['sample'], r['format']) for r in block}, {(sample, fmt)})
                self.assertEqual(
                    [(r['case'], r['mode'], r['new']) for r in block],
                    [(c.steps.name, c.steps.mode, c.new) for c in self.cases],
                )
        self.assertEqual(rows, [])
        line = self.read(out)[0]
        theirs = steps.ask(Stand(), self.cases[0].steps, 'today')
        more = {'sample', 'counts', 'new', 'reason_other', 'plan_other'}
        self.assertEqual(set(line), set(theirs) | more)

    def test_errors(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        for error, text in ((play.Lost, 'stopped answering'), (KeyboardInterrupt, 'stopped')):
            for question in ('target', 'creatures'):

                class Stops(Stand):
                    def reply(self, prompt):
                        # in the first or the second question of a decision with a planeswalker
                        if kind(prompt) == question and (
                            question == 'target' or 'attack The' in last(prompt)
                        ):
                            raise error('the model server stopped answering')
                        return answer([2] if kind(prompt) == 'target' else [1])

                model = Stops()
                with self.built():
                    code, said = self.command(model, '--samples', '1', '--out', out)
                self.assertEqual(code, 1, said)
                self.assertIn(text, said)
                rows = self.read(out)
                self.assertIn(f'Unfinished: {len(rows)} of 348 answers.', said)
                lost = (
                    1 if question == 'target' else 2
                )  # questions of the decision that was cut off
                self.assertEqual(len(model.asked) - lost, sum(len(r['asked']) for r in rows))
                self.assertGreaterEqual(len(rows), 174)
                self.assertEqual(self.table(said, 'Old, with help')['Decisions'][0], '57')
                self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
                self.assertEqual(said.rstrip('\n').split('\n')[-2:], CLOSING)
                os.remove(out)
        # stopped between two samples: each decision has as many answers as the others, and it is
        # still not the run that was asked for
        with self.built():
            code, said = self.command(Stand(stop=464), '--samples', '2')
        self.assertEqual(code, 1, said)
        self.assertIn('Unfinished: 348 of 696 answers.', said)
        self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
        # nothing answered: no file is in the way of the next try, and the report still comes
        with self.built():
            code, said = self.command(Stand(stop=0), '--out', out)
        self.assertEqual((code, os.path.exists(out)), (1, False), said)
        self.assertIn('Unfinished: 0 of 1740 answers.', said)
        # the sample is not read again after hours of asking
        with mock.patch.object(target_first, 'cases', side_effect=[self.cases]):
            code, said = self.command(Stand(), '--samples', '1')
        self.assertEqual(code, 0, said)
        self.assertIn('\ntarget, help: ', said)

        def stopped(*texts, args=()):
            code, said = self.command(Stand(), *args)
            self.assertEqual(code, 1, said)
            for text in texts:
                self.assertIn(text, said)
            self.make.assert_not_called()

        with open(out, 'w', encoding='utf-8') as f:
            f.write('kept')
        with self.built():
            stopped(f'Cannot create {out}', args=('--out', out))
        with open(out, encoding='utf-8') as f:
            self.assertEqual(f.read(), 'kept')
        stopped('--samples must be at least 1.', args=('--samples', '0'))
        new = os.path.join(self.folder(), 'new.jsonl')
        with mock.patch.object(walkers, 'SAMPLE', os.path.join(self.folder(), 'gone.json')):
            stopped('gone.json is missing', args=('--out', new))
        name = walkers.cases()[0].name
        with mock.patch.object(steps, '_case', side_effect=ValueError('not as expected')):
            stopped(f'{name}: not as expected', args=('--out', new))
        self.assertFalse(os.path.exists(new))
        script = os.path.join(ROOT, 'tools', 'target_first.py')
        with mock.patch.object(play, 'Model', return_value=Stand(stop=0)):
            with mock.patch.object(sys, 'argv', [script, '--url', DEAD]):
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as exit:
                        runpy.run_path(script, run_name='__main__')
        self.assertEqual(exit.exception.code, 1)


if __name__ == '__main__':
    unittest.main()
