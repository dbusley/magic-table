#!/usr/bin/env python3
"""A table of how the cards of a deck did in the saved games (spec 084).

  python3 tools/deck_report.py DECK [--against DECK] [--pilot TEXT] [--label TEXT] [--games FOLDER]

It only reads the games."""

from __future__ import annotations

import argparse, collections, math, os, re, stat, sys

import games_db

_H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SEATS = ('Ada', 'Ben')
# what comes after "targeting" can run over many lines
_CAST = re.compile(r'Add To Stack: (Ada|Ben) cast (.+?)(?: targeting .*)?', re.DOTALL)
_LAND = re.compile(r'Land: (Ada|Ben) played (.+) \(\d+\)')
_MULLIGAN = re.compile(r'Mulligan: (Ada|Ben) has mulliganed down to ')
_ENOUGH = 30
_SENTENCES = (
    'A long game shows more cards, so a card can look good or bad because of when games end, '
    'not because of what it does.',
    'With this many cards, one or two differences beyond their margin are normal by chance.',
)


def _of(value, kind):
    if not isinstance(value, kind):
        raise ValueError('the game is not as expected')
    return value


def _hands(frame):
    """Both hands of a picture, as (name, number) pairs."""
    hands = {}
    for player in _of(frame['players'], list):
        hands[player['name']] = [
            (_of(card['n'], str), _of(card['i'], int)) for card in _of(player['hand'], list)
        ]
    return [hands[name] for name in _SEATS]


def _casts(lines):
    """How often each seat cast or played each name, by the lines of a log."""
    casts = (collections.Counter(), collections.Counter())
    for line in lines:
        found = _CAST.fullmatch(_of(line, str)) or _LAND.fullmatch(line)
        if found:
            casts[_SEATS.index(found[1])][found[2]] += 1
    return casts


def _whole_log(folder):
    """The casts from gamelog.txt, or None without a whole one that can be read."""
    path = os.path.join(folder, 'gamelog.txt')
    try:
        # a link can lead anywhere, and opening a pipe would wait for ever
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        with open(path, 'rb') as f:
            lines = f.read().decode('utf-8').split('\n')
    except (OSError, UnicodeDecodeError):
        return None
    # the table ends every entry with a newline, and the last one of a game is the match result
    if len(lines) < 2 or not lines[-2].startswith('Match Result: '):
        return None
    # an entry can run over several lines, and the name is on its first one
    return _casts(line.rstrip('\r') for line in lines)


def _replay(folder):
    """What the report needs of one replay. It raises if the replay cannot be used."""
    replay = games_db._json(folder, 'replay.json.gz')
    decks, pilots = ([_of(x, str) for x in _of(replay[key], list)] for key in ('decks', 'pilots'))
    label = _of(replay['label'], str)
    frames = _of(replay['frames'], list)
    if len(decks) != 2 or len(pilots) != 2 or not frames:
        raise ValueError('the game is not as expected')
    hands, lines, kept = [], [], [0, 0]
    for number, frame in enumerate(frames):
        hands.append(_hands(frame))
        for line in _of(frame['log'], list):
            lines.append(line)
            found = _MULLIGAN.match(_of(line, str))
            if found:
                # the pictures from before show a hand that was thrown away
                kept[_SEATS.index(found[1])] = number
    seats, casts = [], _casts(lines)
    for seat in (0, 1):
        drawn = collections.defaultdict(set)
        for picture in hands[kept[seat] :]:
            for name, number in picture[seat]:
                drawn[name].add(number)
        last = {number for _, number in hands[-1][seat]}
        seats.append((drawn, last, casts[seat]))
    return dict(decks=decks, pilots=pilots, label=label, seats=seats)


def _winner(folder):
    winner = games_db._json(folder, 'summary.json')['winner']
    return winner if winner in (*_SEATS, 'draw') else None


def _try(read, folder):
    try:
        return read(folder)
    except Exception:  # one bad game never stops the run
        return None


def _margin(row):
    """The difference of the two shares and its 95% margin, or None with too few games."""
    n1, n2 = row['games_with'], row['games_without']
    if min(n1, n2) < _ENOUGH:
        return None
    p1, p2 = row['won_with'] / n1, row['won_without'] / n2
    return p1 - p2, 1.96 * math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)


def _order(row):
    found = _margin(row)
    return (found is None, -found[0] if found else 0, row['name'])


def _difference(row):
    found = _margin(row)
    if found is None:
        return 'too few games'
    return f'{round(found[0] * 100):+d} (+-{round(found[1] * 100)})'


def _collect(folder, deck, against, pilot, label):
    """What report returns, the deck's name as the replays have it, every deck with a game, and
    how many games had no whole log."""
    with os.scandir(folder) as entries:
        paths = sorted(entry.path for entry in entries if games_db._is_folder(entry))
    games = won = left_out = from_replay = 0
    name, decks = deck, set()
    pilots, others = collections.Counter(), collections.Counter()
    cards = collections.defaultdict(collections.Counter)
    for path in paths:
        replay = _try(_replay, path)
        if replay is None:
            left_out += 1
            continue
        winner = _try(_winner, path)
        if winner:
            decks.update(replay['decks'])
        seats = [
            seat
            for seat in (0, 1)
            if replay['decks'][seat].lower() == deck.lower()
            and (not against or replay['decks'][1 - seat].lower() == against.lower())
            and pilot in replay['pilots'][seat]
            and label in replay['label']
        ]
        if seats and not winner:
            left_out += 1
            continue
        log = _whole_log(path) if seats else None
        for seat in seats:
            drawn, last, casts = replay['seats'][seat]
            if log is not None:
                casts = log[seat]
            else:
                from_replay += 1
            name = replay['decks'][seat]
            win = winner == _SEATS[seat]
            games += 1
            won += win
            pilots[replay['pilots'][seat]] += 1
            for card, numbers in drawn.items():
                cards[card].update(
                    drawn=len(numbers),
                    played=min(casts[card], len(numbers)),
                    left=len(numbers & last),
                    games_with=1,
                    won_with=int(win),
                )
            others.update(casts)
    keys = ('drawn', 'played', 'left', 'games_with', 'won_with')
    rows = []
    for card, counts in cards.items():
        row = dict(name=card, **{key: counts[key] for key in keys})
        row['games_without'] = games - row['games_with']
        row['won_without'] = won - row['won_with']
        rows.append(row)
    said = dict(
        games=games,
        won=won,
        left_out=left_out,
        pilots=dict(pilots),
        cards=sorted(rows, key=_order),
        other_names={card: times for card, times in others.items() if card not in cards},
    )
    return said, name, decks, from_replay


def report(folder, deck, against='', pilot='', label='') -> dict:
    """The counts for one deck over the games in `folder`."""
    return _collect(folder, deck, against, pilot, label)[0]


def _shown(text):
    """A replay can come from somewhere else: nothing in it may steer the terminal."""
    return ''.join(c for c in text if c.isprintable())


def _share(part, whole):
    return f'{part / whole:.0%}' if whole else '-'


def _most(counts):
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def _lines(said, deck, from_replay):
    games, left_out = said['games'], said['left_out']
    pilots = ', '.join(f'{_shown(name)} {number}' for name, number in _most(said['pilots']))
    won, plural = said['won'], 's' * (games != 1)
    yield f'{_shown(deck)}: {games} game{plural}, {won} won ({_share(won, games)})'
    yield f'Pilots: {pilots}'
    if len(said['pilots']) > 1:
        yield 'These games have several pilots. Use --pilot for one of them.'
    are = 'game that is' if left_out == 1 else 'games that are'
    yield f'Left out: {left_out} {are} void, not finished or cannot be read'
    if from_replay:
        plural = 's' * (from_replay != 1)
        yield f'From the replay, where some casts can be missing: {from_replay} game{plural}'
    yield ''
    rows = [(_shown(row['name']), row) for row in said['cards']]
    width = max([len('Card'), *(len(name) for name, _ in rows)])
    yield (
        f'{"Card":<{width}}  Drawn  Played  In hand at the end  Won with it  Won without it  '
        'Difference'
    )
    hardly = []
    for name, row in rows:
        drawn, played = row['drawn'], row['played']
        start = f'{name:<{width}}  {drawn:>5}  {_share(played, drawn):>6}'
        yield (
            f'{start}  {_share(row["left"], drawn):>18}  '
            f'{_share(row["won_with"], row["games_with"]):>11}  '
            f'{_share(row["won_without"], row["games_without"]):>14}  {_difference(row)}'
        )
        if drawn >= 20 and played * 2 < drawn:
            hardly.append(start)
    if hardly:
        yield ''
        yield 'Hardly ever played: look at the pilot first, not at the card'
        yield from hardly
    yield ''
    yield from _SENTENCES
    if said['other_names']:
        names = ', '.join(f'{_shown(name)} {times}' for name, times in _most(said['other_names']))
        yield ''
        yield f'Also cast, under a name that no hand showed: {names}'


def main(args):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('deck', metavar='DECK', help="the deck's name, as it is in the replays")
    parser.add_argument('--against', metavar='DECK', default='', help='only games against it')
    parser.add_argument('--pilot', metavar='TEXT', default='', help="only this seat's pilot")
    parser.add_argument('--label', metavar='TEXT', default='', help='only games with this label')
    parser.add_argument('--games', metavar='FOLDER', help='where the games are, games/ by default')
    a = parser.parse_args(args)
    folder = os.path.join(_H, 'games') if a.games is None else a.games
    shown = _shown('games' if a.games is None else a.games)
    try:
        said, deck, decks, from_replay = _collect(folder, a.deck, a.against, a.pilot, a.label)
    except (FileNotFoundError, NotADirectoryError):
        print(f'No such folder: {shown}', file=sys.stderr)
        return 1
    except OSError as e:
        print(f'Cannot read {shown}: {e.strerror}', file=sys.stderr)
        return 1
    if not said['games']:
        why = f'No finished game with the deck {_shown(a.deck)}'
        if a.deck.lower() in {name.lower() for name in decks}:
            why += ' that fits the other choices.'
        else:
            names = ', '.join(sorted({_shown(name) for name in decks})) or 'none'
            why += f'. These decks have games: {names}'
        print(why, file=sys.stderr)
        return 1
    print(*_lines(said, deck, from_replay), sep='\n')
    return 0


if __name__ == '__main__':
    # a name outside the terminal's character set must not end the run
    sys.stdout.reconfigure(errors='backslashreplace')
    sys.stderr.reconfigure(errors='backslashreplace')
    sys.exit(main(sys.argv[1:]))
