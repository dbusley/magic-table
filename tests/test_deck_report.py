import contextlib, gzip, io, json, os, sys, tempfile, unittest

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, 'tools'))
import deck_report

SENTENCES = (
    'A long game shows more cards, so a card can look good or bad because of when games end, '
    'not because of what it does.',
    'With this many cards, one or two differences beyond their margin are normal by chance.',
)


def hand(*cards):
    """Cards as 'Name 3', the name and its number."""
    return [dict(n=c.rsplit(' ', 1)[0], i=int(c.rsplit(' ', 1)[1])) for c in cards]


def picture(ada=(), ben=(), log=()):
    players = [dict(name='Ada', hand=hand(*ada)), dict(name='Ben', hand=hand(*ben))]
    return dict(players=players, log=list(log))


def write(path, data):
    with open(path, 'wb') as f:
        f.write(data)


class Games(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.number = 0

    def game(
        self,
        frames=None,
        winner='Ada',
        decks=('Red', 'Blue'),
        pilots=("Forge's AI", 'gemma'),
        label='',
    ):
        self.number += 1
        path = os.path.join(self.folder, f'g{self.number:03}')
        os.mkdir(path)
        frames = [picture(['Bolt 1'], ['Opt 101'])] if frames is None else frames
        replay = dict(decks=list(decks), pilots=list(pilots), label=label, frames=frames)
        write(path + '/replay.json.gz', gzip.compress(json.dumps(replay).encode()))
        write(path + '/summary.json', json.dumps(dict(winner=winner, label=label)).encode())
        return path

    def cards(self, deck='Red', **kwargs):
        said = deck_report.report(self.folder, deck, **kwargs)
        return said, {c.pop('name'): c for c in said['cards']}


def card(drawn, played, left, games_with, won_with, games_without, won_without):
    return dict(
        drawn=drawn,
        played=played,
        left=left,
        games_with=games_with,
        won_with=won_with,
        games_without=games_without,
        won_without=won_without,
    )


class Report(Games):
    def test_counts(self):
        self.game(
            [
                picture(['Bolt 1', 'Bolt 2', 'Mountain 3'], ['Opt 101', 'Island 102']),
                picture(
                    ['Bolt 2'],
                    ['Opt 101'],
                    [
                        'Land: Ada played Mountain (3)',
                        'Add To Stack: Ada cast Bolt targeting [Ben]',
                        'Land: Ben played Island (102)',
                        'Add To Stack: Ada triggered Bolt',
                    ],
                ),
            ],
            winner='Ada',
        )
        self.game([picture(['Mountain 3'], ['Opt 101'])], winner='Ben')
        self.game([picture(['Bolt 1'], [])], winner='draw')

        said, cards = self.cards('rED')
        self.assertEqual((said['games'], said['won'], said['left_out']), (3, 1, 0))
        self.assertEqual(said['pilots'], {"Forge's AI": 3})
        self.assertEqual(said['other_names'], {})
        self.assertEqual(
            cards,
            {'Bolt': card(3, 1, 2, 2, 1, 1, 0), 'Mountain': card(2, 1, 1, 2, 1, 1, 0)},
        )
        said, cards = self.cards('Blue')
        self.assertEqual((said['games'], said['won']), (3, 1))
        self.assertEqual(said['pilots'], {'gemma': 3})
        self.assertEqual(
            cards,
            {'Opt': card(2, 0, 2, 2, 1, 1, 0), 'Island': card(1, 1, 0, 1, 0, 2, 1)},
        )

    def test_what_counts_as_played(self):
        cast = 'Add To Stack: Ada cast Twice'
        self.game(
            [
                # thrown away twice: Ada saw both hands, and then took a new one
                picture(['Gone 9', 'Twice 1']),
                picture(
                    ['Also 8', 'Twice 1'], log=['Mulligan: Ada has mulliganed down to 6 cards.']
                ),
                picture(
                    ['Twice 1', 'Forest 2', 'Junk 3', 'Modal 4'],
                    log=['Mulligan: Ada has mulliganed down to 5 cards.'],
                ),
                picture(['Forest 2', 'Junk 3'], log=[cast]),
                # targets can run over several lines
                picture(
                    ['Forest 2', 'Junk 3'],
                    log=['Add To Stack: Ada cast Modal targeting [Choose one \n• This.\n• That.]'],
                ),
                picture(
                    [], log=[cast, 'Land: Ada played Forest (2)', 'Discard: Ada discards Junk.']
                ),
                # Ben's lines are not Ada's
                picture([], log=['Add To Stack: Ben cast Junk']),
            ]
        )
        # Ben did not take a new hand, so every picture counts for Ben
        self.game(
            [
                picture(ben=['Early 5']),
                picture(ada=['Kept 6'], log=['Mulligan: Ada has mulliganed down to 6 cards.']),
            ],
            decks=('Red', 'Red'),
        )
        _, cards = self.cards()
        self.assertEqual(cards['Twice'], card(1, 1, 0, 1, 1, 2, 1))
        self.assertEqual(cards['Forest'], card(1, 1, 0, 1, 1, 2, 1))
        self.assertEqual(cards['Junk'], card(1, 0, 0, 1, 1, 2, 1))
        self.assertEqual(cards['Modal'], card(1, 1, 0, 1, 1, 2, 1))
        self.assertNotIn('Gone', cards)
        self.assertNotIn('Also', cards)
        self.assertEqual(cards['Early'], card(1, 0, 0, 1, 0, 2, 2))

    def test_which_games(self):
        self.game(decks=('Red', 'Blue'), pilots=('gemma-3', 'ai'), label='monday, plain')
        self.game(decks=('Green', 'Red'), pilots=('gemma-3', 'qwen'), label='tuesday')
        self.game(decks=('Red', 'Red'), pilots=('qwen', 'gemma-4'), label='monday')
        self.game(decks=('Blue', 'Green'), pilots=('gemma-3', 'ai'), label='monday')

        def count(**kwargs):
            return deck_report.report(self.folder, 'red', **kwargs)['games']

        self.assertEqual(count(), 4)
        self.assertEqual(count(against='BLUE'), 1)
        self.assertEqual(count(against='Green'), 1)
        self.assertEqual(count(against='Red'), 2)
        # the pilot is the one in this seat
        self.assertEqual(count(pilot='gemma'), 2)
        self.assertEqual(count(pilot='qwen'), 2)
        self.assertEqual(count(label='monday'), 3)
        self.assertEqual(count(pilot='gemma', label='monday'), 2)
        self.assertEqual(count(pilot='gemma', label='monday', against='red'), 1)
        said = deck_report.report(self.folder, 'Red')
        self.assertEqual(said['won'], 2)
        self.assertEqual(said['pilots'], {'gemma-3': 1, 'qwen': 2, 'gemma-4': 1})
        self.game(decks=('Red', 'Blue Skies'))
        self.assertEqual(count(against='Blue'), 1)
        self.assertEqual(count(against='Blue Skies'), 1)

    def test_games_that_cannot_be_used(self):
        self.game()
        self.game(winner='void')
        cut = self.game() + '/replay.json.gz'
        with open(cut, 'rb') as f:
            data = f.read()
        write(cut, data[: len(data) // 2])
        write(self.game() + '/summary.json', b'not JSON')
        self.game(frames=[])
        os.remove(self.game() + '/summary.json')
        self.game(frames=[dict(players='?', log=[])])
        self.game(winner=None)
        said, cards = self.cards()
        self.assertEqual((said['games'], said['won'], said['left_out']), (1, 1, 7))
        self.assertEqual(cards['Bolt']['drawn'], 1)
        # a game that is known to be of other decks is not this report's
        self.game(winner='void', decks=('Green', 'Blue'))
        self.assertEqual(self.cards()[0]['left_out'], 7)

    def test_difference(self):
        def games(number, won, name):
            for n in range(number):
                self.game([picture([f'{name} 1'])], winner='Ada' if n < won else 'Ben')

        # 30 with A, 20 won. 40 without, 10 won.
        games(30, 20, 'A')
        games(40, 10, 'B')
        said = deck_report.report(self.folder, 'Red')
        self.assertEqual([c['name'] for c in said['cards']], ['A', 'B'])
        a, b = said['cards']
        # 2/3 - 1/4 = .41667 and 1.96 * sqrt(2/9/30 + 3/16/40) = .21529
        self.assertEqual(deck_report._difference(a), '+42 (+-22)')
        self.assertEqual(deck_report._difference(b), '-42 (+-22)')
        for n in (29, 30):
            row = card(0, 0, 0, n, 10, 100 - n, 10)
            self.assertEqual(deck_report._difference(row) == 'too few games', n < 30)
            row = card(0, 0, 0, 100 - n, 10, n, 10)
            self.assertEqual(deck_report._difference(row) == 'too few games', n < 30)

    def test_the_whole_log(self):
        names = [f'Card{n}' for n in range(60)]
        casts = [f'Add To Stack: Ada cast {name}' for name in names]
        casts[0] += ' targeting [Choose one \n• This.\n• That.]'
        casts.append('Add To Stack: Ada cast Half')
        # lines that only the whole log has, of both seats
        early = [
            'Land: Ada played Mountain (60)',
            'Add To Stack: Ada cast Half',
            'Land: Ben played Island (101)',
            'Add To Stack: Ben cast Opt',
        ]
        hand = [f'{name} {n}' for n, name in enumerate(names)] + ['Mountain 60']
        # a picture keeps only the 40 newest lines
        folder = self.game([picture(hand, ['Island 101', 'Opt 102']), picture(log=casts[-40:])])
        path = os.path.join(folder, 'gamelog.txt')
        lines = [*early, *casts, 'Match Result: Ada: 1 Ben: 0 ']
        whole = ''.join(line + '\n' for line in lines).encode()

        def check(played, half, blue, from_replay):
            said = deck_report.report(self.folder, 'Red')
            self.assertEqual(said['games'], 1)
            self.assertEqual(sum(c['played'] for c in said['cards']), played)
            self.assertEqual(said['other_names'], {'Half': half})
            other = deck_report.report(self.folder, 'Blue')
            self.assertEqual({c['name']: c['played'] for c in other['cards']}, blue)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(deck_report.main(['Red', '--games', self.folder]), 0)
            line = 'From the replay, where some casts can be missing: 1 game'
            said = [x for x in out.getvalue().split('\n') if x.startswith('From the replay')]
            self.assertEqual(said, [line] if from_replay else [])

        def from_replay():
            check(39, 1, {'Island': 0, 'Opt': 0}, True)

        from_replay()
        write(path, whole)
        check(61, 2, {'Island': 1, 'Opt': 1}, False)
        # cut in the middle of a line, at the end of one, and inside the last one
        at_a_line = whole[: whole.index(b'Match Result')]
        for bad in (b'', whole[: len(whole) // 2], at_a_line, whole[:-3], b'\xff\n' + whole):
            write(path, bad)
            from_replay()
        os.remove(path)
        os.mkdir(path)
        from_replay()
        os.rmdir(path)
        elsewhere = os.path.join(folder, 'elsewhere.txt')
        write(elsewhere, whole)
        os.symlink(elsewhere, path)
        from_replay()
        # with the deck in both seats, one game from the replay is two
        self.game(decks=('Red', 'Red'))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            deck_report.main(['Red', '--games', self.folder])
        self.assertIn('some casts can be missing: 3 games\n', out.getvalue())


class Command(Games):
    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = deck_report.main([*args])
        return code, out.getvalue(), err.getvalue()

    def test_output(self):
        for n in range(60):
            first = ['Zed 1', 'Unused 3'] if n < 30 else ['Abel 2']
            log = ['Add To Stack: Ada cast Zed'] if n < 30 else []
            log += ['Add To Stack: Ada cast Other\x1b[2J Half'] * 2 if n == 0 else []
            self.game(
                [picture(first + (['Rare 4'] if n == 0 else [])), picture(log=log)],
                winner='Ada' if n < 18 else 'Ben',
                pilots=('gem\x07ma' if n else 'ai', 'x'),
            )
        self.game(winner='void')
        code, out, err = self.run_it('red', '--games', self.folder)
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(
            out.split('\n'),
            [
                'Red: 60 games, 18 won (30%)',
                'Pilots: gemma 59, ai 1',
                'These games have several pilots. Use --pilot for one of them.',
                'Left out: 1 game that is void, not finished or cannot be read',
                'From the replay, where some casts can be missing: 60 games',
                '',
                'Card    Drawn  Played  In hand at the end  Won with it  Won without it  Difference',
                'Unused     30      0%                  0%          60%              0%  +60 (+-18)',
                'Zed        30    100%                  0%          60%              0%  +60 (+-18)',
                'Abel       30      0%                  0%           0%             60%  -60 (+-18)',
                'Rare        1      0%                  0%         100%             29%  too few games',
                '',
                'Hardly ever played: look at the pilot first, not at the card',
                'Unused     30      0%',
                'Abel       30      0%',
                '',
                *SENTENCES,
                '',
                'Also cast, under a name that no hand showed: Other[2J Half 2',
                '',
            ],
        )

        # listed: at least 20 copies drawn, and less than half of them played
        drawn = {'Nine': 20, 'Half': 20, 'Short': 19}
        played = {'Nine': 9, 'Half': 10, 'Short': 0}
        number = iter(range(100))
        cards = [f'{name} {next(number)}' for name, times in drawn.items() for _ in range(times)]
        log = [f'Add To Stack: Ada cast {name}' for name, n in played.items() for _ in range(n)]
        self.game([picture(cards), picture(log=log)], decks=('Green', 'Blue'))
        lines = self.run_it('Green', '--games', self.folder)[1].split('\n')
        start = lines.index('Hardly ever played: look at the pilot first, not at the card') + 1
        hardly = lines[start : lines.index('', start)]
        self.assertEqual([line.split() for line in hardly], [['Nine', '20', '45%']])

        # control characters in the deck's name and a card's, and only one pilot
        self.game([picture(['Fo\x1bg 1'])], decks=('Mi\x1bst', 'Blue'))
        lines = self.run_it('mi\x1bst', '--games', self.folder)[1].split('\n')
        self.assertEqual(lines[0], 'Mist: 1 game, 1 won (100%)')
        row = next(n for n, line in enumerate(lines) if line.startswith('Card ')) + 1
        self.assertEqual(lines[row].split()[0], 'Fog')
        self.assertNotIn('These games have several pilots. Use --pilot for one of them.', lines)

    def test_errors(self):
        self.game(decks=('Red', 'Bl\x1bue'))
        self.game(decks=('Green', 'Red'), winner='void')
        code, out, err = self.run_it('Bla\x1bck', '--games', self.folder)
        self.assertEqual((code, out), (1, ''))
        self.assertEqual(
            err, 'No finished game with the deck Black. These decks have games: Blue, Red\n'
        )
        code, out, err = self.run_it('Red', '--label', 'none such', '--games', self.folder)
        self.assertEqual((code, out), (1, ''))
        self.assertEqual(err, 'No finished game with the deck Red that fits the other choices.\n')
        missing = os.path.join(self.folder, 'no\x1bwhere')
        code, out, err = self.run_it('Red', '--games', missing)
        shown = os.path.join(self.folder, 'nowhere')
        self.assertEqual((code, out, err), (1, '', f'No such folder: {shown}\n'))

    def test_only_reads(self):
        self.game()
        self.game(winner='void')
        os.mkdir(os.path.join(self.folder, 'empty'))

        def everything():
            found = {}
            for where, folders, files in os.walk(self.folder):
                found[where] = os.stat(where).st_mtime_ns
                for name in files:
                    path = os.path.join(where, name)
                    with open(path, 'rb') as f:
                        found[path] = (os.stat(path).st_mtime_ns, f.read())
            return found

        before = everything()
        self.assertEqual(self.run_it('Red', '--games', self.folder)[0], 0)
        self.assertEqual(everything(), before)


if __name__ == '__main__':
    unittest.main()
