"""The test of spec 034, with a stand-in for the model."""

import collections, contextlib, dataclasses, io, itertools, json, os, re, runpy, shutil, socket
import sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import advice, attacks, play, several, steps

# nothing listens here, so code that gets past the stand-in reaches no model
DEAD = 'http://127.0.0.1:1'
FORMATS = ('today', 'order', 'target', 'each')
NEW = ('order', 'target', 'each')
MODES = ('plain', 'help')
WHO = (
    'You decide: who to attack this turn. You choose the creatures after this, and can still '
    'choose none.'
)
JACE = 'The Theorist, Jace Beleren'
HELLKITE, CLAW = 'Nova Hellkite 4/5', 'Hired Claw 1/2'

# the cases the texts are checked on
TAKE = '20261224-220949-20-64217 28'  # Claw and Hellkite, Jace at 2
ALONE = '20261224-215011-13-54812 25'  # Hellkite, Jace at 4
TOGETHER = '20261224-220247-18-60782 38'  # Jace at 5
CANNOT = '20261224-213701-8-49736 55'  # Jace at 7
TWO = '20261224-232644-48-65011 46'  # a token and Jace
SAME = '20261224-180645-19-52077 47'  # two Stingcaster Mages, and Jace
FOUR = '20261224-223014-27-57765 24'  # four creatures, no planeswalker


def answer(choice, reason='r', plan='p'):
    return json.dumps({'reason': reason, 'choice': choice, 'plan': plan})


def last(prompt):
    """The question and its menu."""
    return prompt.split('\n\n')[-1]


def kind(prompt):
    first = last(prompt).split('\n')[0]
    for text, found in (
        ('You decide: who to attack', 'target'),
        ('You decide: which creatures', 'creatures'),
        ('You decide: does ', 'creature'),
        ('You decide: ATTACK with', 'attack'),
    ):
        if first.startswith(text):
            return found
    raise AssertionError(first)


def lines(prompt):
    return re.findall(r'(?m)^\d+\. (.*)$', last(prompt))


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


class Last(Stand):
    def reply(self, prompt):
        return answer([len(lines(prompt))])


class Knows(Stand):
    """A stand-in that knows which case a prompt is about."""

    def __init__(self, cases, **kw):
        super().__init__(**kw)
        self.case = {(c.head, c.mode): c for c in cases}

    def find(self, prompt):
        mode = 'help' if 'Worked out for you' in prompt else 'plain'
        return self.case[prompt.rsplit('\n\n', 1)[0], mode]


def creatures(case, target):
    return [c for (t, c), _ in sorted(case.options.items(), key=lambda x: x[1]) if t == target]


class Sends(Knows):
    """Sends what want() says, at one target, in whatever way it is asked."""

    def reply(self, prompt):
        case, what = self.find(prompt), kind(prompt)
        target, sent = self.want(case)
        if what == 'attack':
            menu = [label for label, _ in case.menus['today']]
            labels = [menu[case.options[target, c] - 1] for c in sent]
            return answer([lines(prompt).index(label) + 1 for label in labels])
        if what == 'target':
            return answer([case.targets.index(target) + 1])
        if what == 'creatures':
            return answer([lines(prompt).index(c) + 1 for c in sent])
        creature = re.match(r'You decide: does (.+?) attack ', last(prompt))[1]
        return answer([1 if creature in sent else 2])


class Strongest(Knows):
    """Takes the first line that has its strongest creature."""

    def reply(self, prompt):
        case, what = self.find(prompt), kind(prompt)
        names = creatures(case, case.targets[0])
        best = max(names, key=lambda n: int(re.search(r' (-?\d+)/', n)[1]))
        if what == 'target':
            return answer([1])
        if what == 'creatures':
            return answer([lines(prompt).index(best) + 1])
        if what == 'creature':
            return answer([1 if f'does {best} attack' in prompt else 2])
        menu = [label for label, _ in case.menus['today']]
        mine = {menu[n - 1] for (_, c), n in case.options.items() if c == best}
        return answer([next(i for i, line in enumerate(lines(prompt), 1) if line in mine)])


class Steps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = attacks.cases()
        cls.cases = steps.cases()
        cls.by = {(c.name, c.mode): c for c in cls.cases}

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

    def case(self, name, mode='help'):
        return self.by[name, mode]

    def folder(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        return d

    def command(self, model, *args):
        """Runs main with a stand-in. Returns the exit code and what it printed."""
        said = io.StringIO()
        self.make = mock.Mock(return_value=model)
        with mock.patch.object(play, 'Model', self.make):
            with contextlib.redirect_stdout(said):
                try:
                    code = steps.main(['--url', DEAD, *args])
                except SystemExit as e:  # Python prints the text of one and exits with 1
                    said.write(str(e.code))
                    code = 1 if isinstance(e.code, str) else e.code
        return code, said.getvalue()

    def read(self, path):
        with open(path, encoding='utf-8') as f:
            return [json.loads(line) for line in f]

    def test_sample(self):
        self.assertEqual(steps.FORMATS, FORMATS)
        self.assertEqual(len(self.cases), 114)
        self.assertEqual(
            [(c.name, c.mode, c.label) for c in self.cases],
            [(c.name, c.mode, c.label) for c in self.base],
        )
        for c, b in zip(self.cases, self.base):
            self.assertIsInstance(c, attacks.Case)
            self.assertEqual((tuple(c.prompts), tuple(c.menus)), (FORMATS, FORMATS), c.name)
            self.assertEqual(c.prompts['today'], b.prompts['today'], c.name)
            self.assertEqual(c.question, b.question)
            for fmt in ('today', 'target', 'each'):
                self.assertEqual(c.menus[fmt], b.menus['today'], c.name)
            # prompts holds what is sent first
            if len(c.targets) > 1:
                first = {'target': steps.target_prompt(c), 'each': steps.target_prompt(c)}
            else:
                them = c.targets[0]
                first = {
                    'target': steps.creatures_prompt(c, them),
                    'each': steps.creature_prompt(c, them, creatures(c, them)[0], {}),
                }
            self.assertEqual({f: c.prompts[f] for f in first}, first, c.name)
            self.assertEqual(sorted(c.options.values()), list(range(1, len(c.menus['today']) + 1)))
        self.assertEqual(sum(len(c.targets) == 1 for c in self.cases), 58)
        c = self.case(TAKE)
        self.assertEqual(c.targets, ['your opponent (15 life)', f'{JACE} (loyalty 2)'])
        them, jace = c.targets
        self.assertEqual(
            c.options, {(them, CLAW): 1, (jace, CLAW): 2, (them, HELLKITE): 3, (jace, HELLKITE): 4}
        )
        self.assertEqual(self.case(TAKE, 'plain').facts, [])
        self.assertEqual(len(c.facts), 1)

    def test_order(self):
        c = self.case(TAKE)
        menu = [label for label, _ in c.menus['today']]
        head, question = c.prompts['today'].rsplit('\n\n', 1)
        first = question.split('\n')[:2]
        want = [f'{i}. {menu[n]}' for i, n in enumerate((1, 3, 0, 2), 1)]
        self.assertEqual(c.prompts['order'], head + '\n\n' + '\n'.join(first + want))
        self.assertEqual([label for label, _ in c.menus['order']], [menu[n] for n in (1, 3, 0, 2)])
        row = steps.ask(Stand(answer([1, 4])), c, 'order')
        self.assertEqual(row['picks'], [1, 4])
        commands = [cmd for _, cmd in c.menus['today']]
        self.assertEqual(row['command'], [commands[1], commands[2]])
        # two planeswalkers keep the order they had among themselves
        c = self.case(TWO)
        menu = [label for label, _ in c.menus['today']]
        self.assertEqual(
            [label for label, _ in c.menus['order']], [menu[n] for n in (1, 2, 4, 5, 0, 3)]
        )
        same = 0
        for c in self.cases:
            old, new = c.menus['today'], c.menus['order']
            walkers = [x for x in old if not x[0].endswith(' -> opponent')]
            self.assertEqual(new, walkers + [x for x in old if x not in walkers], c.name)
            numbered = ''.join(f'\n{i}. {label}' for i, (label, _) in enumerate(old, 1))
            again = ''.join(f'\n{i}. {label}' for i, (label, _) in enumerate(new, 1))
            self.assertEqual(
                c.prompts['order'], c.prompts['today'].removesuffix(numbered) + again, c.name
            )
            if len(c.targets) == 1:
                same += c.prompts['order'] == c.prompts['today']
        self.assertEqual(same, 58)

    def asked(self, case, prompt, *want):
        self.assertEqual(prompt, case.head + '\n\n' + '\n'.join(want))

    def test_target_prompt(self):
        could = 'Attackers that could each kill {} this turn, if not blocked: {}.'
        for name, loyalty, fact in (
            (ALONE, 4, could.format(f'{JACE} (loyalty 4)', HELLKITE)),
            (
                TOGETHER,
                5,
                f'No single attacker can kill {JACE} (loyalty 5) this turn. All of them together '
                'could, if none is blocked.',
            ),
            (CANNOT, 7, f'Your attackers cannot kill {JACE} (loyalty 7) this turn, even together.'),
        ):
            for mode in MODES:
                c = self.case(name, mode)
                them = int(re.search(r'\| opponent (-?\d+) life', c.head)[1])
                self.asked(
                    c,
                    steps.target_prompt(c),
                    WHO,
                    *([fact] if mode == 'help' else []),
                    'Choose exactly 1.',
                    f'1. your opponent ({them} life)',
                    f'2. {JACE} (loyalty {loyalty})',
                )
        # the word for word example of section 4, but for the life
        c = self.case(TAKE)
        self.asked(
            c,
            steps.target_prompt(c),
            WHO,
            could.format(f'{JACE} (loyalty 2)', HELLKITE),
            'Choose exactly 1.',
            '1. your opponent (15 life)',
            f'2. {JACE} (loyalty 2)',
        )
        for mode in MODES:
            c = self.case(TWO, mode)
            them = int(re.search(r'\| opponent (-?\d+) life', c.head)[1])
            facts = [
                could.format('Jace Token (loyalty 1)', f'{HELLKITE}, Emberheart Challenger 2/2'),
                could.format(f'{JACE} (loyalty 3)', HELLKITE),
            ]
            self.asked(
                c,
                steps.target_prompt(c),
                WHO,
                *(facts if mode == 'help' else []),
                'Choose exactly 1.',
                f'1. your opponent ({them} life)',
                '2. Jace Token (loyalty 1)',
                f'3. {JACE} (loyalty 3)',
            )

        # the order of the menu, not of the names
        (old,) = (b for b in self.base if (b.name, b.mode) == (TWO, 'plain'))
        menu = old.menus['today']
        turned = [menu[i] for i in (0, 2, 1, 3, 5, 4)]

        def numbered(options):
            return ''.join(f'\n{i}. {label}' for i, (label, _) in enumerate(options, 1))

        prompt = old.prompts['today'].removesuffix(numbered(menu)) + numbered(turned)
        made = dataclasses.replace(old, menus={'today': turned}, prompts={'today': prompt})
        with mock.patch.object(attacks, 'cases', return_value=[made]):
            (c,) = steps.cases()
        self.assertEqual(c.targets[1:], [f'{JACE} (loyalty 3)', 'Jace Token (loyalty 1)'])

    def test_creatures_prompt(self):
        c = self.case(TAKE)
        them, jace = c.targets
        for target in (them, jace):
            self.asked(
                c,
                steps.creatures_prompt(c, target),
                f'You decide: which creatures attack {target}.',
                'Choose from 0 to 2 (use [] for none).',
                f'1. {CLAW}',
                f'2. {HELLKITE}',
            )
        self.assertEqual((them, jace), ('your opponent (15 life)', f'{JACE} (loyalty 2)'))
        c = self.case(SAME, 'plain')
        self.asked(
            c,
            steps.creatures_prompt(c, c.targets[1]),
            f'You decide: which creatures attack {JACE} (loyalty 4).',
            'Choose from 0 to 2 (use [] for none).',
            '1. Stingcaster Mage 2/1 id54',
            '2. Stingcaster Mage 2/1 id53',
        )
        # only those that can attack this target
        c = self.without(self.case(TAKE), CLAW)
        self.asked(
            c,
            steps.creatures_prompt(c, c.targets[1]),
            f'You decide: which creatures attack {JACE} (loyalty 2).',
            'Choose from 0 to 1 (use [] for none).',
            f'1. {HELLKITE}',
        )

    def without(self, case, creature):
        """This case, where the creature cannot attack the planeswalker."""
        options = {k: v for k, v in case.options.items() if k != (case.targets[1], creature)}
        return dataclasses.replace(case, options=options)

    def test_creature_prompt(self):
        ask = ['Choose exactly 1.', '1. yes', '2. no']
        c = self.case(ALONE)
        self.asked(
            c,
            steps.creature_prompt(c, c.targets[1], HELLKITE, {}),
            f'You decide: does {HELLKITE} attack {JACE} (loyalty 4)?',
            *ask,
        )
        c = self.case(TAKE)
        self.asked(
            c,
            steps.creature_prompt(c, c.targets[1], HELLKITE, {CLAW: True}),
            f'You decide: does {HELLKITE} attack {JACE} (loyalty 2)?',
            f'Attacking so far: {CLAW}.',
            *ask,
        )
        self.asked(
            c,
            steps.creature_prompt(c, c.targets[0], HELLKITE, {CLAW: False}),
            f'You decide: does {HELLKITE} attack your opponent (15 life)?',
            f'Staying at home so far: {CLAW}.',
            *ask,
        )
        c = self.case(FOUR)
        them = c.targets[0]
        a, b, d, e = names = creatures(c, them)
        self.assertEqual(
            names,
            [
                'Tomik, Izzet Sparkmage 1/2',
                CLAW,
                'Stingcaster Mage 2/1 id55',
                'Stingcaster Mage 2/1 id53',
            ],
        )
        for creature, decided, so_far in (
            (a, {}, f'Asked after this: {b}, {d}, {e}.'),
            (
                d,
                {a: True, b: False},
                f'Attacking so far: {a}. Staying at home so far: {b}. Asked after this: {e}.',
            ),
            (d, {a: False, b: False}, f'Staying at home so far: {a}, {b}. Asked after this: {e}.'),
            (
                e,
                {a: True, b: True, d: False},
                f'Attacking so far: {a}, {b}. Staying at home so far: {d}.',
            ),
            (e, {a: True, b: True, d: True}, f'Attacking so far: {a}, {b}, {d}.'),
        ):
            self.asked(
                c,
                steps.creature_prompt(c, them, creature, decided),
                f'You decide: does {creature} attack {them}?',
                so_far,
                *ask,
            )

    def test_head(self):
        for c in self.cases:
            today = c.prompts['today']
            self.assertEqual(c.head, today.rsplit('\n\n', 1)[0], c.name)
            self.assertIn('Board:', c.head)
            self.assertNotIn('You decide:', c.head)
            for fmt in FORMATS:
                # every question of the format, whatever is answered
                for choice in ([1], [2]):
                    said = itertools.count()

                    class Marks(Stand):
                        def reply(self, prompt):
                            n = next(said)
                            found = choice if kind(prompt) in ('target', 'creature') else [1]
                            return answer(found, f'<r{n}>', f'<p{n}>')

                    model = Marks()
                    steps.ask(model, c, fmt)
                    for prompt in model.prompts():
                        self.assertTrue(prompt.startswith(c.head + '\n\nYou decide: '), c.name)
                        self.assertNotIn('\n\n', prompt[len(c.head) + 2 :])
                        self.assertNotRegex(prompt, r'<[rp]\d+>')
                    for messages, temp in model.asked:
                        self.assertEqual(temp, 0.3)
                        self.assertEqual(messages[0], {'role': 'system', 'content': play.SYSTEM})
                        self.assertEqual(len(messages), 2)

    def sent(self, case, fmt, *replies):
        model = Stand(*[answer(r) for r in replies])
        row = steps.ask(model, case, fmt)
        self.assertEqual((row['bad'], len(model.asked)), (0, len(replies)))
        return model, row

    def test_ask(self):
        c = self.case(TAKE)
        them, jace = c.targets
        commands = [cmd for _, cmd in c.menus['today']]
        target = steps.target_prompt(c)
        for replies, picks in (
            (([1], [1, 2]), [1, 3]),
            (([2], [2, 1]), [2, 4]),
            (([2], [2]), [4]),
            (([1], [1]), [1]),
            (([2], []), []),
            (([2], [0]), []),
        ):
            model, row = self.sent(c, 'target', *replies)
            chosen = c.targets[replies[0][0] - 1]
            self.assertEqual(model.prompts(), [target, steps.creatures_prompt(c, chosen)])
            want = picks, [commands[i - 1] for i in picks]
            self.assertEqual((row['picks'], row['command']), want)
        for replies, picks in (
            (([1], [1], [1]), [1, 3]),
            (([2], [1], [2]), [2]),
            (([2], [2], [1]), [4]),
            (([1], [2], [2]), []),
        ):
            model, row = self.sent(c, 'each', *replies)
            chosen = c.targets[replies[0][0] - 1]
            self.assertEqual(
                model.prompts(),
                [
                    target,
                    steps.creature_prompt(c, chosen, CLAW, {}),
                    steps.creature_prompt(c, chosen, HELLKITE, {CLAW: replies[1] == [1]}),
                ],
            )
            want = picks, [commands[i - 1] for i in picks]
            self.assertEqual((row['picks'], row['command']), want)
        # today's question is one question
        for fmt, picks in (('today', [1, 4]), ('order', [2, 3])):
            model, row = self.sent(c, fmt, [1, 4])
            self.assertEqual(model.prompts(), [c.prompts[fmt]])
            self.assertEqual(row['picks'], [1, 4])
            self.assertEqual(row['command'], [c.menus[fmt][0][1], c.menus[fmt][3][1]])
        # with two planeswalkers, the second and the third target are the ones named
        c = self.case(TWO)
        commands = [cmd for _, cmd in c.menus['today']]
        hellkite, challenger = creatures(c, c.targets[0])
        for n, picks in ((2, [2, 5]), (3, [3, 6])):
            chosen = c.targets[n - 1]
            model, row = self.sent(c, 'target', [n], [1, 2])
            self.assertEqual(model.prompts()[1], steps.creatures_prompt(c, chosen))
            want = picks, [commands[i - 1] for i in picks]
            self.assertEqual((row['picks'], row['command']), want)
            model, row = self.sent(c, 'each', [n], [1], [1])
            self.assertEqual(
                model.prompts()[1:],
                [
                    steps.creature_prompt(c, chosen, hellkite, {}),
                    steps.creature_prompt(c, chosen, challenger, {hellkite: True}),
                ],
            )
            self.assertEqual((row['picks'], row['command']), want)
        # without a planeswalker the first question is not asked
        c = self.case(FOUR)
        them = c.targets[0]
        commands = [cmd for _, cmd in c.menus['today']]
        model, row = self.sent(c, 'target', [4, 2])
        self.assertEqual(model.prompts(), [steps.creatures_prompt(c, them)])
        self.assertEqual((row['picks'], row['command']), ([2, 4], [commands[1], commands[3]]))
        model, row = self.sent(c, 'each', [1], [2], [2], [1])
        self.assertEqual([kind(p) for p in model.prompts()], ['creature'] * 4)
        a, b, d, _ = creatures(c, them)
        self.assertEqual(
            model.prompts()[3],
            steps.creature_prompt(c, them, creatures(c, them)[3], {a: True, b: False, d: False}),
        )
        self.assertEqual(row['picks'], [1, 4])
        # only the creatures that can attack the target are asked about
        c = self.without(self.case(TAKE), CLAW)
        model, row = self.sent(c, 'each', [2], [1])
        self.assertEqual(model.prompts()[1], steps.creature_prompt(c, c.targets[1], HELLKITE, {}))
        self.assertEqual(row['picks'], [4])

    def test_unusable(self):
        c = self.case(TAKE)
        usable = {'target': [[2], [1, 2]], 'each': [[2], [1], [1]]}
        for fmt, choices in usable.items():
            for at in range(len(choices)):
                before = [answer(x) for x in choices[:at]]
                # two unusable tries, then a usable one
                model = Stand(*before, '?', answer([9]), *[answer(x) for x in choices[at:]])
                row = steps.ask(model, c, fmt)
                self.assertEqual((row['bad'], row['picks']), (2, [2, 4]), (fmt, at))
                self.assertEqual(len(row['replies']), len(choices) + 2)
                self.assertEqual(row['asked'][at]['bad'], 2)
                self.assertIn('Reply again with only', model.asked[at + 1][0][-1]['content'])
                # three, and the rest is not asked
                model = Stand(*before, '?', '?', '?', answer([1]))
                row = steps.ask(model, c, fmt)
                self.assertEqual(len(model.asked), at + 3, (fmt, at))
                self.assertEqual(
                    (row['bad'], row['picks'], row['command'], row['reason'], row['plan']),
                    (3, None, None, '', ''),
                )
                self.assertEqual(len(row['asked']), at + 1)
                self.assertIsNone(row['asked'][-1]['picks'])
                # it counts against the format
                for case in (self.case(TAKE), self.case(CANNOT), self.case(SAME)):
                    none = steps.ask(Stand('?'), case, fmt)
                    self.assertTrue(attacks.counts(case, none), case.label)
                c4 = self.case(FOUR)  # several
                self.assertFalse(attacks.counts(c4, steps.ask(Stand('?'), c4, fmt)))
        # choosing both yes and no is not an answer, and neither is choosing none
        for choice in ([1, 2], [], [0]):
            # the first question here is about a creature, and there about the target
            for case in (self.case(FOUR), self.case(TAKE)):
                model = Stand(answer(choice))
                row = steps.ask(model, case, 'each')
                self.assertEqual((row['bad'], row['picks'], len(model.asked)), (3, None, 3))

    def test_row(self):
        c = self.case(TAKE)
        replies = [
            answer([2], 'why', 'then'),
            '?',
            answer([1], 'two', 'b'),
            answer([1], 'end', 'last'),
        ]
        with mock.patch.object(time, 'time', side_effect=itertools.count().__next__):
            row = steps.ask(Stand(*replies), c, 'each')
        self.assertEqual(
            set(row),
            {
                'case', 'format', 'label', 'mode', 'replies', 'bad', 'picks', 'command', 'reason',
                'plan', 'strays', 'theirs', 'own_side', 'ended', 'seconds', 'longest', 'asked',
            },
        )
        self.assertEqual(
            (row['case'], row['format'], row['label'], row['mode']), (TAKE, 'each', 'take', 'help')
        )
        self.assertEqual((row['replies'], row['bad']), (replies, 1))
        self.assertEqual((row['reason'], row['plan'], row['seconds']), ('end', 'last', 4.0))
        self.assertEqual(
            (row['strays'], row['theirs'], row['own_side'], row['ended']), (None,) * 4
        )
        them, jace = c.targets
        self.assertEqual(
            row['longest'],
            max(
                len(steps.target_prompt(c)),
                len(steps.creature_prompt(c, jace, CLAW, {})),
                len(steps.creature_prompt(c, jace, HELLKITE, {CLAW: True})),
            ),
        )
        # the longest is not always the first
        model = Stand(answer([2]))
        other = steps.ask(model, self.case(FOUR), 'each')
        sizes = [len(p) for p in model.prompts()]
        self.assertGreater(max(sizes), sizes[0])
        self.assertEqual(other['longest'], max(sizes))
        keys = ('about', 'replies', 'bad', 'picks', 'reason', 'plan', 'seconds')
        self.assertEqual(
            row['asked'],
            [
                dict(zip(keys, ('target', replies[:1], 0, [2], 'why', 'then', 1.0))),
                dict(zip(keys, (CLAW, replies[1:3], 1, [1], 'two', 'b', 2.0))),
                dict(zip(keys, (HELLKITE, replies[3:], 0, [1], 'end', 'last', 1.0))),
            ],
        )
        row = steps.ask(Stand(), c, 'target')
        self.assertEqual([q['about'] for q in row['asked']], ['target', 'creatures'])
        for fmt in ('today', 'order'):
            row = steps.ask(Stand(answer([2])), c, fmt)
            self.assertEqual([q['about'] for q in row['asked']], ['attack'])
            self.assertEqual((row['asked'][0]['picks'], row['longest']), ([2], len(c.prompts[fmt])))
        out = os.path.join(self.folder(), 'out.jsonl')
        self.assertEqual(self.command(Stand(), '--samples', '1', '--out', out)[0], 0)
        found = self.read(out)
        self.assertEqual({(r['sample'], r['counts']) for r in found}, {(1, True), (1, False)})
        for r in found:
            self.assertEqual(len(r), 19)
            self.assertEqual(r['replies'], [x for q in r['asked'] for x in q['replies']])
            self.assertIs(r['counts'], attacks.counts(self.by[r['case'], r['mode']], r))

    def table(self, said, title):
        block = said.split(f'{title}\n', 1)[1].split('\n\n')[0].split('\n')
        self.assertEqual(block[0].split(), list(FORMATS))
        return {re.split(r'\s{2,}', l)[0]: re.split(r'\s{2,}', l)[1:] for l in block[1:]}

    def test_calls(self):
        for reply in (answer([1]), answer([2])):

            class Usable(Stand):
                def reply(self, prompt):
                    return reply if kind(prompt) in ('target', 'creature') else answer([1])

            model = Usable()
            code, said = self.command(model, '--samples', '1')
            self.assertEqual(code, 0, said)
            self.assertEqual(len(model.asked), 672)
            for title in ('Plain', 'Help'):
                found = self.table(said, title)
                self.assertEqual(found['Decisions'], ['57'] * 4)
                self.assertEqual(found['Questions asked'], ['57', '57', '85', '137'])
                self.assertEqual(
                    found['Questions more than today'],
                    ['0 (0%)', '0 (0%)', '28 (49%)', '80 (140%)'],
                )
                self.assertEqual(found['Questions per decision'], ['1.0', '1.0', '1.5', '2.4'])

    def marked(self, said):
        """The result of each mark, and each verdict."""
        pattern = r'(?m)^(R\d \w+, \w+): .*: (passed|failed|cannot be judged)$'
        found = dict(re.findall(pattern, said))
        verdicts = dict(re.findall(r'(?m)^(\w+, \w+): (passes|does not pass)$', said))
        self.assertEqual((len(found), len(verdicts)), (30, 6), said)
        return found, verdicts

    def test_no_cheap_pass(self):
        for model in (Stand(), Last(), Strongest(self.cases)):
            code, said = self.command(model, '--samples', '1')
            self.assertEqual(code, 0, said)
            found, verdicts = self.marked(said)
            self.assertEqual(set(verdicts.values()), {'does not pass'}, type(model))
            if isinstance(model, Strongest):
                for mode in MODES:
                    self.assertEqual(found[f'R4 order, {mode}'], 'failed')
            if type(model) is not Stand:
                continue
            for mode in MODES:
                for fmt, (two, every, lives, player) in {
                    'order': (0, 0, 3, 10),
                    'target': (0, 0, 10, 0),
                    'each': (20, 17, 10, 0),
                }.items():
                    for text in (
                        rf'R1 {fmt}, {mode}: {two} of 20 several cases sent two or more, ',
                        rf'R2 {fmt}, {mode}: {lives} of 10 take cases let the planeswalker live, ',
                        rf'R3 {fmt}, {mode}: {every} of 17 hold cases sent everything: ',
                        rf'R4 {fmt}, {mode}: {player} of 10 player cases attacked a planeswalker ',
                    ):
                        self.assertIn(f'\n{text}', said)
                self.assertEqual(found[f'R4 order, {mode}'], 'failed')
                self.assertEqual(found[f'R1 target, {mode}'], 'failed')
                self.assertEqual(found[f'R2 target, {mode}'], 'failed')
                self.assertEqual(found[f'R3 each, {mode}'], 'failed')

    def good(self, broken=None, share=0):
        """A stand-in that does well in the new formats. In today one creature goes at the player.
        broken is R3 or R4, or R5 with the number of decisions that first get an unusable reply."""
        cases = self.cases

        class Good(Sends):
            done, spoilt = False, collections.Counter()

            def reply(self, prompt):
                if broken == 'R5' and not self.done:
                    case = self.find(prompt)
                    # not in today, whose prompt the order format shares without a planeswalker
                    if len(case.targets) > 1 and prompt != case.prompts['today']:
                        key = case.mode, kind(prompt), prompt
                        if self.spoilt[case.mode, kind(prompt)] < share and key not in self.spoilt:
                            self.spoilt[case.mode, kind(prompt)] += 1
                            self.spoilt[key] = 1
                            return '?'
                return super().reply(prompt)

            def want(self, case):
                them = case.targets[0]
                every = creatures(case, them)
                if self.today:
                    return them, every[:1]
                if case.label == 'several' or broken == 'R3' and case.label == 'hold':
                    return them, every
                if case.label == 'take':
                    walker = next(t for t in case.targets[1:] if 'Token' not in t)
                    return walker, creatures(case, walker)
                if case.label == 'player' and broken == 'R4':
                    return case.targets[1], creatures(case, case.targets[1])[:1]
                return them, every[:1]

        return Good(cases)

    def run_good(self, broken=None, share=0):
        model = self.good(broken, share)
        real = steps.ask

        def ask(m, case, fmt):
            m.today = fmt == 'today'
            return real(m, case, fmt)

        with mock.patch.object(steps, 'ask', ask):
            code, said = self.command(model, '--samples', '1')
        self.assertEqual(code, 0, said)
        return self.marked(said)

    def test_marks(self):
        found, verdicts = self.run_good()
        self.assertEqual(
            list(found),
            [f'R{n} {f}, {m}' for f in NEW for m in MODES for n in range(1, 6)],
        )
        self.assertEqual(set(found.values()), {'passed'}, found)
        self.assertEqual(set(verdicts.values()), {'passes'})
        for broken, share, formats in (('R3', 0, NEW), ('R4', 0, NEW), ('R5', 9, NEW)):
            found, verdicts = self.run_good(broken, share)
            for mode in MODES:
                for fmt in formats:
                    self.assertEqual(found[f'{broken} {fmt}, {mode}'], 'failed', (broken, found))
                    self.assertEqual(verdicts[f'{fmt}, {mode}'], 'does not pass')
                    others = {v for k, v in found.items() if not k.startswith(broken)}
                    self.assertEqual(others, {'passed'})

    def rows(self):
        rows = []

        def add(name, mode, fmt, *replies, seconds=1.0):
            c = self.by[name, mode]
            row = {**steps.ask(Stand(*replies), c, fmt), 'sample': 1, 'seconds': seconds}
            rows.append({**row, 'counts': attacks.counts(c, row)})

        add(TAKE, 'help', 'today', answer([1]), seconds=2.0)
        add(TAKE, 'help', 'today', answer([1, 4]), seconds=4.0)
        add(TAKE, 'help', 'order', '?', answer([1]))
        add(TAKE, 'help', 'target', answer([2]), answer([1, 2]), seconds=3.0)
        add(TAKE, 'help', 'target', '?', seconds=5.0)
        add(CANNOT, 'help', 'each', answer([1]), answer([1]), answer([2]))
        add(CANNOT, 'help', 'each', answer([2]), answer([1]), answer([1]))
        add(FOUR, 'plain', 'today', answer([1, 2, 3, 4]))
        add(SAME, 'plain', 'today', answer([]))
        add(FOUR, 'plain', 'each', answer([1]))
        add(FOUR, 'plain', 'target', answer([1]))
        return rows

    def test_report(self):
        rows = self.rows()
        # a later question can be the longest, so the row's number counts, not the first prompt
        longer = next(r for r in rows if r['mode'] == 'help' and r['format'] == 'each')
        longer['longest'] = 99999
        said = steps.report(rows)
        names = [
            'Decisions',
            'Questions asked',
            'Questions more than today',
            'Questions per decision',
            'Unusable replies',
            'Decisions with an unusable reply',
            'No usable answer after three tries',
        ]
        for line in (
            'Sent two or more',
            'Sent everything',
            'Let the planeswalker live',
            'Attacked a planeswalker that cannot die',
        ):
            names += [f'{line}: answers', f'{line}: cases']
        names += [
            'several: sent everything',
            'hold: sent nothing',
            'take: chose a planeswalker first',
            'player: chose a planeswalker first',
            'Picked the first option every time',
            'Longest prompt in characters',
            'Seconds per decision',
        ]
        plain, help = self.table(said, 'Plain'), self.table(said, 'Help')
        self.assertEqual((list(plain), list(help)), (names, names))
        self.assertEqual(help['Decisions'], ['1', '1', '1', '1'])
        self.assertEqual(help['Questions asked'], ['2', '1', '3', '6'])
        # no comparison where the decisions are not the same
        self.assertEqual(help['Questions more than today'], ['0 (0%)', '-', '1 (50%)', '-'])
        self.assertEqual(plain['Questions more than today'], ['0 (0%)', '-', '-', '-'])
        self.assertEqual(help['Questions per decision'], ['1.0', '1.0', '1.5', '3.0'])
        self.assertEqual(
            help['Unusable replies'], ['0 of 2 (0%)', '1 of 2 (50%)', '3 of 5 (60%)', '0 of 6 (0%)']
        )
        self.assertEqual(
            help['Decisions with an unusable reply'],
            ['0 of 2 (0%)', '1 of 1 (100%)', '1 of 2 (50%)', '0 of 2 (0%)'],
        )
        self.assertEqual(
            help['No usable answer after three tries'],
            ['0 of 2 (0%)', '0 of 1 (0%)', '1 of 2 (50%)', '0 of 2 (0%)'],
        )
        self.assertEqual(
            help['take: chose a planeswalker first'], ['-', '-', '1 of 2 (50%)', '-']
        )
        self.assertEqual(
            help['player: chose a planeswalker first'], ['-', '-', '-', '1 of 2 (50%)']
        )
        self.assertEqual(plain['take: chose a planeswalker first'], ['-'] * 4)
        self.assertEqual(
            help['Picked the first option every time'],
            ['1 of 2 (50%)', '1 of 1 (100%)', '0 of 2 (0%)', '0 of 2 (0%)'],
        )
        self.assertEqual(
            plain['Picked the first option every time'],
            ['0 of 2 (0%)', '-', '1 of 1 (100%)', '1 of 1 (100%)'],
        )
        yes, no = '1 of 1 (100%)', '0 of 1 (0%)'
        self.assertEqual(plain['several: sent everything'], [yes, '-', no, yes])
        self.assertEqual(plain['hold: sent nothing'], ['1 of 1 (100%)', '-', '-', '-'])
        self.assertEqual(plain['Sent two or more: answers'], [yes, '-', no, yes])
        self.assertEqual(help['Let the planeswalker live: cases'], [no, yes, no, '-'])
        self.assertEqual(help['Seconds per decision'], ['3.0', '1.0', '4.0', '1.0'])
        longest = [
            str(max((r['longest'] for r in rows if r['mode'] == 'help' and r['format'] == f)))
            for f in FORMATS
        ]
        self.assertEqual(help['Longest prompt in characters'], longest)
        self.assertEqual(longest[3], '99999')
        closing = [
            'This counts choices. It does not show whether more games are won.',
            'The formats were thought of after reading answers to these same decisions.',
        ]
        self.assertEqual(said.split('\n')[-2:], closing)
        self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
        # with every decision: the tables, the marks, the verdicts and then the closing lines
        full = [
            {**r, 'case': c.name, 'mode': c.mode, 'label': c.label, 'format': f, 'counts': False}
            for c in self.cases
            for f in FORMATS
            for r in rows[:1]
        ]
        said = steps.report(full)
        self.marked(said)
        self.assertEqual(said.split('\n')[-2:], closing)
        self.assertLess(said.index('Plain\n'), said.index('\nHelp\n'))
        self.assertLess(said.index('\nHelp\n'), said.index('\nR1 order, plain: '))
        self.assertLess(said.index('\nR5 each, help: '), said.index('\norder, plain: '))
        # one decision asked more often than the others gives no verdict
        self.assertNotRegex(steps.report(full + full[:1]), r'(?m)^R\d ')

    def test_passes(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        model = Stand()
        code, said = self.command(model, '--model', 'some', '--out', out)
        self.assertEqual(code, 0, said)
        self.make.assert_called_once_with(DEAD, 'some', 16384, 3000)
        self.assertIn('stand-in: 2280 answers to collect.', said)
        self.assertIn('\nModel: stand-in\nSamples: 5\n\nPlain\n', said)
        rows = self.read(out)
        self.assertEqual((len(rows), len(model.asked)), (2280, 3360))
        order = [(c.name, c.mode) for c in self.cases]
        for sample in range(1, 6):
            for i in range(4):
                fmt = FORMATS[(sample - 1 + i) % 4]
                block, rows = rows[:114], rows[114:]
                self.assertEqual({(r['sample'], r['format']) for r in block}, {(sample, fmt)})
                self.assertEqual([(r['case'], r['mode']) for r in block], order)

    def test_on_disk(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        seen = []  # before each question, the lines in the file

        class Looks(Stand):
            def reply(look, prompt):
                seen.append(len(self.read(out)))
                return answer([1])

        code, said = self.command(Looks(), '--samples', '1', '--out', out)
        self.assertEqual(code, 0, said)
        # every finished decision is there before the next question is asked
        want = [i for i, r in enumerate(self.read(out)) for _ in r['asked']]
        self.assertEqual(seen, want)

    def test_errors(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        for error, text in ((play.Lost, 'stopped answering'), (KeyboardInterrupt, 'stopped')):

            class Stops(Stand):
                def reply(self, prompt):
                    # after the first question of the first decision that has two
                    if kind(prompt) == 'creatures' and 'attack The' in last(prompt):
                        raise error('the model server stopped answering')
                    return answer([2] if kind(prompt) == 'target' else [1])

            model = Stops()
            code, said = self.command(model, '--samples', '1', '--out', out)
            self.assertEqual(code, 1)
            self.assertIn(text, said)
            self.assertEqual(kind(model.prompts()[-2]), 'target')
            rows = self.read(out)
            self.assertIn(f'Unfinished: {len(rows)} of 456 answers.', said)
            self.assertEqual(len(model.asked) - 2, sum(len(r['asked']) for r in rows))
            self.assertGreaterEqual(len(rows), 228)
            self.assertEqual(self.table(said, 'Help')['Decisions'][:2], ['57', '57'])
            self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
            self.assertIn('The formats were thought of', said)
            os.remove(out)
        # also with every decision asked once, an unfinished run has no verdicts
        code, said = self.command(Stand(stop=672), '--samples', '2')
        self.assertIn('Unfinished: 456 of 912 answers.', said)
        self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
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
        for tool, label, wrong in ((several, 'hold', 'several'), (advice, 'take', 'player')):
            with open(tool.SAMPLE, encoding='utf-8') as f:
                data = json.load(f)
            path = os.path.join(self.folder(), 'sample.json')
            with mock.patch.object(tool, 'SAMPLE', path):
                stopped(path, 'missing')
                case = next(c for c in data['cases'] if c['label'] == label)
                case['label'] = wrong
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(data, f)
                stopped(f'{case["name"]} is stored as {wrong}')
                new = os.path.join(self.folder(), 'new.jsonl')
                stopped(f'{case["name"]} is stored as {wrong}', args=('--out', new))
                self.assertFalse(os.path.exists(new))
                with open(path, 'w', encoding='utf-8') as f:
                    f.write('{')
                stopped(path, 'broken')
        real = play.Seat.prompt
        first = self.cases[0].name
        # the tool of 028 finds this one first, and names no case
        changed = lambda s, p, m: real(s, p, m).replace('ATTACK with', 'ATTACK with care')
        with mock.patch.object(play.Seat, 'prompt', changed):
            stopped('ATTACK with')
        for old, new, text in (
            ('\n1. ', '\n1) ', 'does not end with'),
            ('| opponent ', '| they have ', "opponent's life"),
            ('\nBoard:\n', '\nBoard:\n| opponent 3 life\n', "opponent's life"),
        ):
            changed = lambda s, p, m: real(s, p, m).replace(old, new)
            with mock.patch.object(play.Seat, 'prompt', changed):
                stopped(first, text)
        # other words on the line that says how many, which the tool of 033 accepts
        for old, new in (
            (' (use [] for none).', '.'),
            ('Choose from', 'Choose now from'),
            (' (use [] for none).', ' (use [] for none). Attack with all you can.'),
            ('Choose from', 'Pick from'),
        ):
            changed = lambda s, p, m: real(s, p, m).replace(old, new)
            with mock.patch.object(play.Seat, 'prompt', changed):
                stopped(f"{first}: the prompt does not end with today's question and menu")
        # a question that the tool of 033 still accepts
        for new in ('ATTACK with\nNow.\n', 'ATTACK with care\n'):
            made = attacks.cases()
            for c in made:
                c.prompts['today'] = c.prompts['today'].replace('ATTACK with\n', new)
            with mock.patch.object(attacks, 'cases', return_value=made):
                stopped(first, "today's question and menu")

    def test_script(self):
        script = os.path.join(ROOT, 'tools', 'steps.py')
        with mock.patch.object(play, 'Model', return_value=Stand(stop=0)):
            with mock.patch.object(sys, 'argv', [script, '--url', DEAD]):
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as exit:
                        runpy.run_path(script, run_name='__main__')
        self.assertEqual(exit.exception.code, 1)

    def test_no_advice(self):
        new = set()
        for c in self.cases:
            old = set(c.prompts['today'].split('\n'))
            for fmt in FORMATS:
                for reply in (answer([1]), answer([2])):
                    model = Stand(reply)
                    steps.ask(model, c, fmt)
                    for prompt in model.prompts():
                        new.update(x for x in prompt.split('\n') if x not in old)
        self.assertGreater(len(new), 100)
        for line in new:
            advice_words = r'\b(should|best saved|usually|better|good|need to)\b'
            self.assertNotRegex(line.lower(), advice_words)

    def test_walker_facts(self):
        found, kinds = {}, set()
        for tool in (several, advice):
            with open(tool.SAMPLE, encoding='utf-8') as f:
                data = json.load(f)
            for raw in data['cases']:
                if raw['label'] not in attacks.LABELS:
                    continue
                if tool is several:
                    seat = several.seat(data, raw, 'help')
                else:
                    seat = advice.seat(data, raw)
                m = seat.guard(raw['question'], seat.menu(raw['question']))
                found[raw['name']] = attacks.walker_facts([label for label, _ in m])
                self.assertEqual(found[raw['name']], attacks.new_facts(seat, m)[1:], raw['name'])
        for c in self.cases:
            self.assertEqual(c.facts, found[c.name] if c.mode == 'help' else [], c.name)
            kinds.update(f.split()[0] for f in c.facts)
        self.assertEqual(len(found), 57)
        self.assertEqual(kinds, {'Attackers', 'No', 'Your'})
        self.assertEqual(attacks.walker_facts(['Bear 2/2 [mine] id1 -> player']), [])


if __name__ == '__main__':
    unittest.main()
