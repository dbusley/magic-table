#!/usr/bin/env python3
"""Count three blunders in saved games: damage at its own side, turns ended with a castable
creature, and Fanatical Firebrand sacrificed for nothing.

  python3 tools/blunders.py FIRST [LAST] [--games DIR]

FIRST and LAST are names of folders in DIR (default: games/ of this repository). It counts those
two and every folder whose name sorts between them. Without LAST it counts one game. It starts no
game, asks no model and writes no file. Spec 025 has the rules."""

from __future__ import annotations

import argparse, json, os, re, sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'tools'))
import advice, bench, formats, play, prompts

COUNTS = ('own_side', 'ended', 'wasted')

_FILES = {'Ada': 'seat1.txt', 'Ben': 'seat2.txt'}
# moves that the model was not asked for, or gave no usable answer to, as the log ends their line
_NOT_ASKED = ('  [automatic]', '  [FALLBACK: no usable answer]')
# the cards with damage in their text that advice.judge knows
_KNOWN = {
    'Burst Lightning',
    'Chandra, Torch of Defiance',
    'Hired Claw',
    'Lightning Strike',
    'Nova Hellkite',
    'Plasma Bolt',
    'Tomik, Izzet Sparkmage',
}
_CLOSING = """These counts describe. They do not say whether the play was good, and they change no verdict.
With help, damage at its own side has no chances. Fanatical Firebrand is judged only with help.
The menus are worked out with today's play.py. Compare only games played by similar code."""


def _judged(seat):
    """Whether advice.judge knows every card of this deck that matters to it."""
    firebrand = advice._FIREBRAND
    return firebrand in seat.deck and all(
        name in _KNOWN or 'damage' not in ' '.join(advice._rules(seat.card(name))).lower()
        for name in seat.deck
        if name != firebrand
    )


class _Replay(prompts.Replay):
    """Replays one game and counts at each decision the model answered."""

    def __init__(self, text, name, coach, asked):
        super().__init__(text, coach)
        self.seat.name = name
        self.asked = asked  # for each line of the log: did the model answer it?
        self.viewed = set()
        self.own, self.waste = [0, 0], [0, 0]
        self.turns, self.ended = set(), set()

    def send(self, *commands):
        # the same view would be answered the same way, for ever
        if commands and commands[-1] == 'view':
            if self.moved in self.viewed:
                raise ValueError('the replay goes round without reaching a question')
            self.viewed.add(self.moved)
        return super().send(*commands)

    def decide(self, p, m):
        number, size = len(self.parts), len(m)
        picks, why = super().decide(p, m)
        # the replay adds a pick that is not there to the menu
        if len(m) > size:
            command = self.game.moves[number][0]
            raise ValueError(
                f'decision {number + 1}: the pick is not on the replayed menu: {command}'
            )
        if number < len(self.asked) and self.asked[number]:
            self.count_one(p, m, [m[i] for i in picks])
        return picks, why

    def count_one(self, p, m, chosen):
        seat = self.seat
        own = formats.own_side(seat, p, m)
        if own is not None:
            self.own[0] += any(command in own for _, command in chosen)
            self.own[1] += 1
        if p['kind'] != 'act':
            return
        turn = re.match(r'== Turn (\d+) \(MINE\) MAIN[12] ', seat.state)
        if turn and not re.search(r'(?m)^  STACK: ', seat.state) and formats.castable(seat, m):
            self.turns.add(turn[1])
            if any(command == 'turn' for _, command in chosen):
                self.ended.add(turn[1])
        usable = lambda options: any(label.startswith(advice._USE) for label, _ in options)
        if seat.coach and usable(m) and _judged(seat):
            if advice.judge(seat.state, seat.facts, p, m) == 'waste':
                self.waste[0] += usable(chosen)
                self.waste[1] += 1

    def counts(self):
        self.run()
        if len(self.parts) != len(self.asked):
            raise ValueError(
                f'the replay has {len(self.parts)} decisions and the decisions file has '
                f'{len(self.asked)}'
            )
        return dict(
            own_side=self.own,
            ended=[len(self.ended), len(self.turns)],
            wasted=self.waste if self.seat.coach and _judged(self.seat) else None,
        )


def _read(folder, name, errors='strict'):
    try:
        with open(os.path.join(folder, name), encoding='utf-8', errors=errors) as f:
            return f.read()
    except OSError as e:
        raise ValueError(f'cannot read {name} ({e.strerror})') from None
    except UnicodeDecodeError:
        raise ValueError(f'cannot read {name} (it is not UTF-8)') from None


def game(folder: str, seat: str, coach: bool) -> dict:
    """The three counts of one ended game, for 'Ada' or 'Ben'. ValueError says why it cannot be counted."""
    if seat not in _FILES:
        raise ValueError(f'there is no seat "{seat}"')
    transcript = _read(folder, _FILES[seat])
    # a reason from a model may hold anything, and only the start and the end of a line matter
    log = _read(folder, f'decisions-{seat}.txt', 'replace')
    lines = [l for l in log.split('\n') if re.match(rf'T\d+ {seat}: ', l)]
    try:
        asked = [not l.endswith(_NOT_ASKED) for l in lines]
        return _Replay(transcript, seat, coach, asked).counts()
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f'the replay failed ({type(e).__name__}: {e})') from None


def _field(done, skipped):
    """The `blunders` field for the counts of these games. None if there are none."""
    if not done:
        return None
    field = dict(games=len(done), skipped=skipped)
    for count in COUNTS:
        values = [g[count] for g in done]
        field[count] = (
            None if None in values else [sum(v[0] for v in values), sum(v[1] for v in values)]
        )
    return field


def arm(folders: list[str], seat: str, coach: bool) -> dict | None:
    """The `blunders` field for these ended games. Never raises for a game it cannot read."""
    done, skipped = [], 0
    for folder in folders:
        try:
            done.append(game(folder, seat, coach))
        except ValueError:
            skipped += 1
    return _field(done, skipped)


def _summary(folder):
    """The label, the winner and the model of each seat of one game."""
    text = _read(folder, 'summary.json')
    try:
        s = json.loads(text)
        label, winner = s['label'], s['winner']
        models = {name: q['model'] for name, q in s['seats'].items() if name in _FILES}
        if not all(isinstance(x, str) for x in (label, winner, *models.values())):
            raise TypeError
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise ValueError('summary.json is broken') from None
    return label, winner, models


def _helped(folder, seat, label):
    if label.endswith((', plain', ', with help')):
        return label.endswith(', with help')
    try:
        return '  > facts' in _read(folder, _FILES[seat]).split('\n')
    except ValueError:
        return False  # game() will say why it cannot be read


def main(args):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('first')
    parser.add_argument('last', nargs='?')
    parser.add_argument('--games', default=os.path.join(H, 'games'))
    a = parser.parse_args(args)
    last = a.first if a.last is None else a.last
    try:
        there = {n for n in os.listdir(a.games) if os.path.isdir(os.path.join(a.games, n))}
    except OSError:
        there = set()
    for name in (a.first, last):
        if name not in there:
            print(f'There is no folder {name} in {a.games}.')
            return 1
    if last < a.first:
        print(f'{last} sorts before {a.first}.')
        return 1
    blocks, skipped, void = {}, [], 0
    for name in sorted(n for n in there if a.first <= n <= last):
        folder = os.path.join(a.games, name)
        try:
            label, winner, models = _summary(folder)
        except ValueError as e:
            skipped.append(f'Skipped {name}: {e}')
            continue
        if winner == 'void':
            void += 1
            continue
        local = [(seat, model) for seat, model in models.items() if model != 'you']
        for seat, model in local:
            coach = _helped(folder, seat, label)
            done, missed = blocks.setdefault((label, seat, model, coach), ([], []))
            try:
                done.append(game(folder, seat, coach))
            except ValueError as e:
                missed.append(name)
                who = f' ({seat})' if len(local) > 1 else ''
                skipped.append(f'Skipped {name}{who}: {e}')
    for (label, seat, model, coach), (done, missed) in blocks.items():
        help_ = 'with help' if coach else 'plain'
        print(play.clean(f'{label} | {seat} | {model} | {help_}'))
        print('    ' + (bench.blunders(_field(done, len(missed))) or 'no game could be counted'))
    for line in skipped:
        print(play.clean(line))
    print(f'Void games left out: {void}')
    print(_CLOSING)
    if not any(done for done, _ in blocks.values()):
        print('No game could be counted.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
