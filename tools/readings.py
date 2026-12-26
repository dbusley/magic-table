#!/usr/bin/env python3
"""Measure what reading.py says about the opponent's deck, on saved games and on dealt hands.

  python3 tools/readings.py [--games FOLDER]

FOLDER is games/ by default. It prints a report and writes no file. It exits with 0 when it
printed one, also when marks are missed. Spec 019 has the counts and the marks."""

from __future__ import annotations

import argparse, collections, json, math, os, random, re, statistics, sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [H, os.path.join(H, 'tools')]
import play, prompts, reading, viewer

_DECKS = os.path.join(H, 'decks')
_CARDS = os.path.join(H, 'tests', 'readings', 'cards.txt')
_WAYS = ('by_library', 'by_cards', 'read')
_TURNS = (1, 2, 3, 4, 6)
_SEED = 19
_FULL, _LEFT = 'full library', 'deck left out'


def turns(text: str, name: str) -> list:
    """What the opponent had shown on each of their turns, as sets of names. text is one seat's transcript, name is that seat's player."""
    game = prompts.Transcript(text)
    seat = play.Seat(0, '', name, object(), False)
    hands, begun = [], set()

    def look(answer):
        """The question in one answer, after counting the turns of theirs that began in it."""
        for number, who in re.findall(r'(?m)^  \| Turn: Turn (\d+) \((.+)\)$', answer):
            if who != name and number not in begun:
                begun.add(number)
                # until we decide something, this turn has the answer of the one before
                hands.append(set(hands[-1]) if hands else set())
        # the game stops reading here
        if any(over in answer for over in ('THE GAME IS OVER', 'GAME OVER', 'GAME CRASHED')):
            return True, None
        return False, seat.parse(answer)

    for i, answer in enumerate([game.first] + [a for _, a in game.moves]):
        over, question = look(answer)
        if question is None and not over:
            _, question = look(game.looked[i].get('view', ''))
        if question is not None:
            seat.notice()
            if hands:
                hands[-1] = set(seat.shown)
    return hands


def _cost(line):
    """The mana a card's line costs when colors are ignored and X is 0."""
    symbols = re.findall(r'\{([^{}]*)\}', line.split(' | ')[1].lower())
    return sum(int(s) if s.isdigit() else 0 if s == 'x' else 1 for s in symbols)


def _land(line):
    return 'land' in line.split(' | ')[2].lower().split()


def deals(deck: reading.Known, cards: dict, count: int = 200) -> list:
    """count dealt hands of this deck, each a list like that of turns."""
    shuffle = random.Random(_SEED).shuffle
    whole = [name for name, copies in sorted(deck.cards.items()) for _ in range(copies)]
    dealt = []
    for _ in range(count):
        pile = whole[:]
        shuffle(pile)
        hand, pile = pile[:7], pile[7:]
        lands, played, hands = 0, set(), []
        for turn in range(1, 7):
            if turn > 1 and pile:
                hand.append(pile.pop(0))
            land = next((n for n in hand if _land(cards[n])), None)
            if land:
                hand.remove(land)
                played.add(land)
                lands += 1
            mana = lands
            while True:
                can = [n for n in hand if not _land(cards[n]) and _cost(cards[n]) <= mana]
                if not can:
                    break
                best = min(can, key=lambda n: (-_cost(cards[n]), n))
                hand.remove(best)
                played.add(best)
                mana -= _cost(cards[best])
            hands.append(set(played))
        dealt.append(hands)
    return dealt


def apart(deck: reading.Known, known: list) -> list:
    """known without this deck and without any that shares 45 or more cards with it, counting copies."""
    return [
        d
        for d in known
        if d.name != deck.name
        and sum(min(n, d.cards.get(c, 0)) for c, n in deck.cards.items()) < 45
    ]


def score(readings: list, kind: str | None) -> dict:
    """One game: first right turn or None, wrong turns, sure and wrong turns, changes of mind, and returns to not sure yet."""
    got = dict(first=None, wrong=0, sure_wrong=0, changes=0, back=0)
    held = before = None  # the last kind given, and the answer of the turn before
    for turn, r in enumerate(readings, 1):
        if r.kind == kind and got['first'] is None:
            got['first'] = turn
        if r.kind is not None:
            if r.kind != kind:
                got['wrong'] += 1
                got['sure_wrong'] += r.sure >= reading.SURE
            got['changes'] += held not in (None, r.kind)
            held = r.kind
        elif before is not None:
            got['back'] += 1
        before = r.kind
    return got


def _readings(hands, known, cards, made=None):
    """The answers of the three ways for each turn. made keeps answers that are asked for again."""
    made = {} if made is None else made
    library = tuple(d.name for d in known)
    answers = {way: [] for way in _WAYS}
    for hand in hands:
        # a name without a line is ignored, as a token is
        shown = {n: cards[n] for n in sorted(hand) if n in cards}
        for way in _WAYS:
            key = way, tuple(shown), None if way == 'by_cards' else library
            if key not in made:
                made[key] = getattr(reading, way)(shown, *([] if way == 'by_cards' else [known]))
            answers[way].append(made[key])
    return answers


def _load(path):
    with open(path, encoding='utf-8') as f:
        return {line.split(' | ')[0]: line for line in f.read().split('\n') if line}


def _read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def _opponent(label, us, known):
    """The deck in the label that is not ours, or None if it is not in the library. The label has
    Ada's deck first, and may say more after the second."""
    first, second = label.split(' vs ', 1)
    if us == 'Ben':
        return next((d for d in known if viewer.title(d.name) == first), None)
    fits = [
        d
        for d in known
        if second == viewer.title(d.name) or second.startswith(viewer.title(d.name) + ', ')
    ]
    return max(fits, key=lambda d: len(viewer.title(d.name)), default=None)


def _games(folder, known, cards):
    """The saved games that can be used, how many were skipped and why, and the names without a line."""
    games, skipped, unknown = [], collections.Counter(), collections.Counter()
    made = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        path = os.path.join(folder, name)
        summary = os.path.join(path, 'summary.json')
        seats = [
            (os.path.join(path, f), who)
            for f, who in (('seat1.txt', 'Ada'), ('seat2.txt', 'Ben'))
            if os.path.isfile(os.path.join(path, f))
        ]
        if not os.path.isfile(summary) or not seats:
            continue
        unreadable = (OSError, ValueError, LookupError, TypeError, AttributeError)
        try:
            for transcript, us in seats:
                hands = turns(_read(transcript), us)
                if hands:
                    break
            else:
                continue  # the opponent had no turn
        except unreadable:
            skipped['cannot be read'] += 1
            continue
        # every reading is made before anything says which deck it was. A fault in them is ours,
        # so it is not counted as a game that cannot be read
        full = _readings(hands, known, cards, made)
        left = {d.name: _readings(hands, apart(d, known), cards, made) for d in known}
        try:
            deck = _opponent(json.loads(_read(summary))['label'], us, known)
        except unreadable:
            skipped['cannot be read'] += 1
            continue
        if deck is None:
            skipped["the opponent's deck is not in kinds.json"] += 1
            continue
        unknown.update({n for hand in hands for n in hand if n not in cards})
        games.append((name, deck, hands, {_FULL: full, _LEFT: left[deck.name]}))
    return games, skipped, unknown


def _share(n, of, none='no games'):
    return f'{100 * n / of:.0f}% ({n} of {of})' if of else none


def _rows(answers, kind, colors):
    """The counts of one way over some games, as (what, text). answers: the readings of each game."""
    scores = [score(a, kind) for a in answers]
    games, all_turns = len(answers), sum(len(a) for a in answers)
    first = statistics.median(s['first'] or math.inf for s in scores)
    yield 'first right, median turn', 'never' if first == math.inf else f'{first:g}'

    def got_to(turn):
        return [(a, s) for a, s in zip(answers, scores) if len(a) >= turn]

    for t in _TURNS:
        there = got_to(t)
        right = sum(1 for _, s in there if s['first'] and s['first'] <= t)
        yield f'first right by turn {t}', _share(right, len(there))
    for key, what in (('wrong', 'a wrong answer'), ('sure_wrong', 'a sure and wrong answer')):
        yield f'games with {what}', _share(sum(1 for s in scores if s[key]), games)
        yield f'turns with {what}', _share(sum(s[key] for s in scores), all_turns)
    for key, what, each in (
        ('changes', 'change from one kind to another', 'changes of kind'),
        ('back', 'go back to not sure yet', 'returns to not sure yet'),
    ):
        yield f'games that {what}', _share(sum(1 for s in scores if s[key]), games)
        yield f'{each} per game', f'{sum(s[key] for s in scores) / games:.2f}'
    for t in _TURNS:
        there = got_to(t)
        # colors only ever add up, so the answer of this turn has all that were found by now
        found = sum(1 for a, _ in there if set(colors) <= set(a[t - 1].colors))
        yield f'every color found by turn {t}', _share(found, len(there))


def _table(answers, kind, colors):
    """The three ways side by side. answers: for each game, the readings of each way."""
    columns = [list(_rows([a[way] for a in answers], kind, colors)) for way in _WAYS]
    lines = [f'  {"":<44}' + ''.join(f'{way:>26}' for way in _WAYS)]
    for cells in zip(*columns):
        lines.append(f'  {cells[0][0]:<44}' + ''.join(f'{text:>26}' for _, text in cells))
    return lines


def _mark(who, what, most, limit, n, of):
    """One mark with its number. It holds at most, or else at least, limit percent."""
    met = bool(of) and (n * 100 <= limit * of if most else n * 100 >= limit * of)
    number = f'{100 * n / of:.1f}% ({n} of {of})' if of else 'no game got that far'
    return f'  {who}: {what}, at {"most" if most else "least"} {limit}%: {number}, {"pass" if met else "fail"}'


def _marks(games, kind):
    """The marks of the saved games against one deck."""
    lines = []
    for who, setting, way, turn, least in (
        ('read, full library', _FULL, 'read', 4, 70),
        ('read, deck left out', _LEFT, 'read', None, None),
        ('by_cards', _FULL, 'by_cards', 6, 60),
    ):
        answers = [a[setting][way] for _, _, _, a in games]
        scores = [score(a, kind) for a in answers]
        for key, limit, what in (
            ('sure_wrong', 5, 'games with a sure and wrong answer'),
            ('wrong', 20, 'games with any wrong answer'),
            ('changes', 10, 'games that change from one kind to another'),
        ):
            n = sum(1 for s in scores if s[key])
            lines.append(_mark(who, what, True, limit, n, len(scores)))
        if turn:
            there = [s for a, s in zip(answers, scores) if len(a) >= turn]
            n = sum(1 for s in there if s['first'] and s['first'] <= turn)
            what = f'first right by their turn {turn}'
            lines.append(_mark(who, what, False, least, n, len(there)))
    return lines


def _sure_wrong(games):
    """A line for each saved game, and library, with a sure and wrong answer from read."""
    lines = []
    for name, deck, _, answers in games:
        for setting in (_FULL, _LEFT):
            for turn, r in enumerate(answers[setting]['read'], 1):
                if r.kind not in (None, deck.kind) and r.sure >= reading.SURE:
                    because = ', '.join(r.because)
                    lines.append(
                        f'  {name}  {setting}  turn {turn}  {r.kind} {r.sure:.2f}  because of {because}'
                    )
                    break
    return lines


def _count(n, what):
    return f'{n} {what}' if n == 1 else f'{n} {what}s'


def report(folder: str) -> str:
    known = reading.library(_DECKS)
    cards = _load(_CARDS)
    missing = sorted({n for d in known for n in d.cards} - set(cards))
    if missing:
        raise ValueError(f'No line in {_CARDS} for: {"; ".join(missing)}')
    games, skipped, unknown = _games(folder, known, cards)
    colors = {d.name: reading.by_cards({n: cards[n] for n in d.cards}).colors for d in known}
    kinds = {d.name: d.kind or 'none of the three' for d in known}

    out = ["Readings of the opponent's deck (spec 019)", '']
    out.append(f'Saved games used: {len(games)}. Skipped: {sum(skipped.values())}.')
    out += [f'  {n}: {why}' for why, n in sorted(skipped.items())]
    if not games:
        out.append('No saved game could be used, so there are only the dealt hands.')
    for deck in known:
        mine = [g for g in games if g[1].name == deck.name]
        if not mine:
            continue
        out += [
            '',
            f'== Saved games against {deck.name} ({kinds[deck.name]}): {_count(len(mine), "game")}',
        ]
        for setting, heading in (
            (_FULL, 'Full library'),
            (_LEFT, f'With {deck.name} and its near copies left out'),
        ):
            out += ['', heading + ':']
            out += _table([a[setting] for _, _, _, a in mine], deck.kind, colors[deck.name])
        out.append('')
        if len(mine) < 20:
            out.append('Fewer than 20 saved games, so no marks.')
        else:
            out += ['Marks:'] + _marks(mine, deck.kind)

    made = {}
    out += [
        '',
        'Dealt hands: each deck is played alone for six turns, with the deck left out of the',
    ]
    out += ['library. They check decks that were never an opponent. They are not games.']
    for deck in known:
        left = apart(deck, known)
        answers = [_readings(h, left, cards, made) for h in deals(deck, cards)]
        out += [
            '',
            f'== Dealt hands of {deck.name} ({kinds[deck.name]}): {_count(len(answers), "hand")}',
        ]
        if not answers:
            continue
        out += _table(answers, deck.kind, colors[deck.name])
        n = sum(1 for a in answers if score(a['read'], deck.kind)['sure_wrong'])
        what = 'hands with a sure and wrong answer'
        out += ['', 'Marks:', _mark('read, deck left out', what, True, 5, n, len(answers))]

    out += ['', '== Saved games with a sure and wrong answer from read (the first such turn)']
    out += _sure_wrong(games) or ['  none']
    out += ['', 'Shown names without a line in cards.txt, ignored:']
    out += [f'  {n} (in {_count(k, "game")})' for n, k in sorted(unknown.items())] or ['  none']
    return '\n'.join(out)


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        prog='readings.py',
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('--games', default=os.path.join(H, 'games'))
    try:
        a = parser.parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    try:
        text = report(a.games)
    except (OSError, ValueError) as e:
        print(e)
        return 1
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
