"""Saved games, replayed through the pilot. A difference means the prompts changed."""

import glob, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import play, prompts

FOLDER = os.path.join(ROOT, 'tests', 'prompts')

DECK = '''4 Test Bear | {1}{G} | Creature - Bear | 2/2 |
4 Test Bolt | {R} | Instant | Sample rules text.
4 Test Field | no cost | Basic Land - Forest |
'''


def state(hand, *options, phase='MAIN1'):
    """What the table prints when the seat may act."""
    return (
        f'== Turn 1 (MINE) {phase} | me 20 life, lib 50 | them 20 life, hand 5 | pool 0\n'
        '  THEIRS {}\n  MINE {Test Field=2}\n  MY GY {}\n  THEIR GY {}\n'
        f'  MY HAND: {hand}, \n' + ''.join(f'    #{i} {o}\n' for i, o in enumerate(options))
    )


def game(*parts):
    """A transcript: the first question, then (command, answer) pairs."""
    first, *rest = parts
    return first + ''.join(f'  > {command}\n{answer}' for command, answer in rest)


def start(question, *rest):
    return game(question, ('deck', DECK), *rest)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def transcripts():
    return {name: read(os.path.join(FOLDER, name)) for name in prompts.transcripts(FOLDER)}


class Prompts(unittest.TestCase):
    def copy(self):
        """A copy of what the command needs, so that it can be changed."""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for f in ('play.py', 'bench.py', 'runtime.py', 'viewer.py'):
            shutil.copy(os.path.join(ROOT, f), d)
        os.mkdir(os.path.join(d, 'tools'))
        shutil.copy(os.path.join(ROOT, 'tools', 'prompts.py'), os.path.join(d, 'tools'))
        shutil.copytree(FOLDER, os.path.join(d, 'tests', 'prompts'))
        return d

    def command(self, d, *args):
        return subprocess.run(
            [sys.executable, os.path.join(d, 'tools', 'prompts.py'), *args],
            capture_output=True,
            text=True,
            encoding='utf-8',
        )

    def test_saved_prompts(self):
        want = prompts.expected(FOLDER)
        have = {
            os.path.basename(p)
            for p in glob.glob(os.path.join(FOLDER, '*'))
            if p.endswith(('.plain.txt', '.help.txt')) or p.endswith('system.txt')
        }
        self.assertEqual(have, set(want))
        for name, text in want.items():
            with open(os.path.join(FOLDER, name), 'rb') as f:
                same = f.read() == text.encode('utf-8')
            self.assertTrue(same, f'{name} differs. See: python3 tools/prompts.py')

    def test_same_text_in_every_process(self):
        code = (
            'import hashlib, sys; sys.path.insert(0, sys.argv[1]); import prompts\n'
            'for n, t in sorted(prompts.expected(sys.argv[2]).items()):\n'
            '    print(n, hashlib.sha256(t.encode()).hexdigest())'
        )
        out = [
            subprocess.run(
                [sys.executable, '-c', code, os.path.join(ROOT, 'tools'), FOLDER],
                env=dict(os.environ, PYTHONHASHSEED=seed),
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            for seed in ('1', '2')
        ]
        self.assertIn('.plain.txt', out[0])
        self.assertEqual(out[0], out[1])

    def test_order_of_names(self):
        s = play.Seat(0, 'key', 'Ada', object(), False)
        names = ['Test Elk', 'Test Cat', 'Test Ape', 'Test Wizard', 'Test Fox', 'Test Owl']
        s.deck = names
        s.state = ' '.join(names)
        self.assertEqual(
            s.names_in_play(),
            ['Test Wizard', 'Test Ape', 'Test Cat', 'Test Elk', 'Test Fox', 'Test Owl'],
        )

    def test_every_kind_of_question(self):
        text = '\n'.join(transcripts().values())
        for kind in (
            r'^  > tap id\d+ for \w$',
            r'^    mana: ',
            r'Cavern of Souls<',
            r'^\? X for .+  \[choose 1\]\n(    #\d+ \d+\n){11}',
            r'^\? NAME a card for [^\n\[]+\n  > ',
            r'^\? Cavern of Souls: choose Creature  \[choose 1\]\n'
            r'    \((4[6-9]|[5-9]\d|\d{3,}) options; type the name\)$',
            r'^\? MODE for ',
            r'^\? (?!KEEP\?).*\n    #0 yes\n    #1 no$',
            r'\(needs 2 blockers\)',
            r'^  HELPFUL$',
            r'^  HARMFUL\n  BURN ',
            r'^  LETHAL ',
            r'^  WINCAST ',
            r'^!! ',
            r'^\? KEEP\?',
            r'^\? BOTTOM',
            r'^\? DISCARD',
            r'^\? SACRIFICE',
            r'^\? ATTACK',
            r'^\? BLOCKS',
            r'^\? TARGET',
            r'^  STACK: ',
            r'REVEALED',
        ):
            self.assertTrue(re.search(kind, text, re.M), kind)

    def test_missing_lookup(self):
        lost = start(
            state('Test Bolt', 'cast Test Bolt {{R}}  id1').replace(
                'THEIRS {}', 'THEIRS {} | Test Ogre 3/3 [theirs] id9'
            ),
            ('turn', 'GAME OVER.\n'),
        )
        with self.assertRaises(ValueError) as e:
            prompts.replay(lost, False)
        self.assertEqual(
            str(e.exception), 'decision 1 needs "card Test Ogre", which is not in the transcript'
        )
        d = self.copy()
        folder = os.path.join(d, 'tests', 'prompts')
        write(os.path.join(folder, 'lost.txt'), lost)
        write(os.path.join(folder, 'system.txt'), 'old\n')
        before = sorted(os.listdir(folder))
        r = self.command(d, '--write')
        self.assertEqual(r.returncode, 1)
        self.assertIn('lost.txt: decision 1 needs "card Test Ogre"', r.stdout)
        self.assertEqual(sorted(os.listdir(folder)), before)
        self.assertEqual(read(os.path.join(folder, 'system.txt')), 'old\n')

    def test_choice_no_longer_offered(self):
        hand = 'Test Field, Test Bolt'
        land, bolt = 'play Test Field  id2', 'cast Test Bolt {{R}}  id1'
        text = start(
            state(hand, land, bolt),
            ('facts', ''),
            ('turn', state(hand, land, bolt)),
            ('facts', ''),
            (land, 'GAME OVER.\n'),
        )
        out = prompts.replay(text, True)
        first, second, end = out.split('\n=== ')
        self.assertIn('chosen: not on the menu: turn\n', first)
        self.assertIn('chosen: 1\n', second)
        self.assertTrue(end.startswith('end\ndecisions: 2\n'))

    def test_tap_and_move(self):
        bear = 'cast Test Bear {{1}{G}}  id4'
        first = state('Test Bear', bear).replace('Test Field=2', 'Cavern of Souls<Bear>=1, Test Field=1')
        mana = first + '    mana: #1 tap Cavern of Souls for G id9; #2 tap Test Field for G id8;\n'
        after = state('Test Bolt', 'cast Test Bolt {{R}}  id1')
        text = start(
            first,
            ('card Cavern of Souls', 'Cavern of Souls | no cost | Land | Sample rules text.\n'),
            ('mana', mana),
            ('tap id9 for G', '  | Mana: an event between the two\n'),
            (bear, after),
            ('turn', 'GAME OVER.\n'),
        )
        second = prompts.replay(text, False).split('\n=== ')[1]
        self.assertIn('an event between the two', second)

    def test_nothing_private(self):
        paths = sorted(glob.glob(os.path.join(FOLDER, '*')))
        self.assertTrue(paths)
        for p in paths:
            found = re.search(
                r'/Users/|/home/|[A-Z]:\\Users|~/|https?://|www\.|\b[0-9a-f]{16}\b', read(p)
            )
            self.assertIsNone(found, f'{os.path.basename(p)}: {found and found[0]}')

    def test_command(self):
        d = self.copy()
        folder = os.path.join(d, 'tests', 'prompts')
        write(os.path.join(folder, 'system.txt'), 'old\n')
        write(os.path.join(folder, 'gone.plain.txt'), 'left over\n')
        r = self.command(d)
        self.assertEqual(r.returncode, 1)
        self.assertIn('-old', r.stdout)
        self.assertIn('-left over', r.stdout)
        self.assertEqual(self.command(d, '--write').returncode, 0)
        r = self.command(d)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, '', ''))


if __name__ == '__main__':
    unittest.main()
