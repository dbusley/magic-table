#!/usr/bin/env python3
"""Judge the chances to win that a model states for saved games (spec 048).

  python3 training/evaluate.py [--test] [--db FILE]

Without --test it learns and checks on the training set alone. With --test it learns on all of
it and reports on the test set and on the held out matchup. The model is make() in
training/model.py. Without that file the report has the baseline alone."""

from __future__ import annotations

import argparse, collections, hashlib, importlib.util, math, numbers, os, random, sys
from typing import NamedTuple, Protocol

_H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(_H, 'training'), _H]
import bench, data
from data import Example, View

_EDGES = (0.2, 0.4, 0.6, 0.8)
_ENOUGH = 30  # deals, to judge a matchup
_DRAWS, _SEED = 1000, 48
_NO_INDEX = 'There is no index of the games. Make it with: python3 tools/games_db.py'
_NO_MODEL = 'There is no training/model.py, so this is only the baseline.'
_ONCE = 'Each look at these numbers that leads to a change of the model makes them worth less.'
_INSTALL = """    python3 -m venv build/training
    build/training/bin/pip install -r training/requirements.txt"""


class Model(Protocol):
    def fit(self, views: list[View], won: list[int], weights: list[float]) -> None: ...
    def chances(self, views: list[View]) -> list[float]: ...  # one for each view, 0 to 1


def _share(pairs):
    """The weighted mean of (value, weight) pairs. fsum gives the same on every Python."""
    pairs = list(pairs)
    return math.fsum(v * w for v, w in pairs) / math.fsum(w for _, w in pairs)


class Baseline:  # a Model
    """Knows the player's pilot, and who has more life."""

    def fit(self, views: list[View], won: list[int], weights: list[float]) -> None:
        seen = collections.defaultdict(list)
        for view, result, weight in zip(views, won, weights):
            ahead = _ahead(view)
            for key in ((view.my_pilot, ahead), (None, ahead)):
                seen[key].append((result, weight))
        self._pilots = {view.my_pilot for view in views}
        self._shares = {
            key: (math.fsum(r * w for r, w in some) + 1) / (math.fsum(w for _, w in some) + 2)
            for key, some in seen.items()
        }

    def chances(self, views: list[View]) -> list[float]:
        said = []
        for view in views:
            pilot = view.my_pilot if view.my_pilot in self._pilots else None
            # 0.5 for a pilot that never had this much life against the other
            said.append(self._shares.get((pilot, _ahead(view)), 0.5))
        return said


def _ahead(view):
    return (view.my_life > view.their_life) - (view.my_life < view.their_life)


class Bin(NamedTuple):
    low: float
    high: float
    deals: int
    said: float  # the mean stated chance
    won: float  # the share that won
    range: tuple  # 95% range of won


def _order(examples):
    """The order in which a model gets them. It depends on what the views hold and nothing else,
    so it cannot tell which belong to one game, or how that game went on."""
    keys = [hashlib.sha256(repr(e.view).encode()).digest() for e in examples]
    return sorted(range(len(examples)), key=keys.__getitem__)


def _fit(model, train):
    some = [train[i] for i in _order(train)]
    model.fit([e.view for e in some], [e.won for e in some], [e.weight for e in some])


def _ask(model, on):
    order = _order(on)
    said = list(model.chances([on[i].view for i in order]))
    if len(said) != len(on):
        raise ValueError(f'chances gave {len(said)} values for {len(on)} views.')
    chances = [0.0] * len(on)
    for n, (i, value) in enumerate(zip(order, said), 1):
        # not isinstance(value, float): numpy has numbers of its own. True is no chance.
        number = isinstance(value, numbers.Real) and not isinstance(value, bool)
        if not number or not 0 <= value <= 1:
            raise ValueError(
                f'Value {n} of {len(on)} from chances is not a number from 0 to 1: {value!r}'
            )
        chances[i] = float(value)
    return chances


def predict(model: Model, train: list[Example], on: list[Example]) -> list[float]:
    """Let the model learn from train, and give its chance for each of on."""
    _fit(model, train)
    return _ask(model, on)


def brier(chances: list[float], examples: list[Example]) -> float:
    return _share(((p - e.won) ** 2, e.weight) for p, e in zip(chances, examples))


def gain(
    chances: list[float], base: list[float], examples: list[Example]
) -> tuple[float, float, float]:
    """The Brier score of base minus that of chances: middle, low, high of its 95% range."""
    deals = collections.defaultdict(list)
    for p, b, e in zip(chances, base, examples):
        deals[e.deal].append((e.weight * ((b - e.won) ** 2 - (p - e.won) ** 2), e.weight))
    sums = [tuple(map(math.fsum, zip(*deals[deal]))) for deal in sorted(deals)]
    # only random() is promised to give the same numbers on every Python
    draw = random.Random(_SEED).random
    drawn = []
    for _ in range(_DRAWS):
        gained, weighed = zip(*[sums[int(draw() * len(sums))] for _ in sums])
        drawn.append(math.fsum(gained) / math.fsum(weighed))
    drawn.sort()
    cut = _DRAWS // 40  # 2.5% at each end
    return brier(base, examples) - brier(chances, examples), drawn[cut], drawn[-cut - 1]


def calibration(chances: list[float], examples: list[Example]) -> list[Bin]:
    bins = [[] for _ in range(len(_EDGES) + 1)]
    for p, e in zip(chances, examples):
        bins[sum(p >= edge for edge in _EDGES)].append((p, e))
    found = []
    for i, inside in enumerate(bins):
        if not inside:
            continue
        deals = len({e.deal for _, e in inside})
        won = _share((e.won, e.weight) for _, e in inside)
        found.append(
            Bin(
                i / len(bins),
                (i + 1) / len(bins),
                deals,
                _share((p, e.weight) for p, e in inside),
                won,
                bench.interval(won * deals, deals),
            )
        )
    return found


def _counts(examples):
    return len({e.game for e in examples}), len({e.deal for e in examples})


def _line(name, examples, base, chances, matchup):
    games, deals = _counts(examples)
    line = f'{name}: {games} games, {deals} deals. Brier: baseline {brier(base, examples):.3f}'
    if chances is not None:
        line += f', model {brier(chances, examples):.3f}'
    line += '.'
    if matchup and deals < _ENOUGH:
        return line + ' too few deals to judge'
    if chances is not None:
        middle, low, high = gain(chances, base, examples)
        line += f' Gain {middle:+.3f} ({low:+.3f} to {high:+.3f}).'
    return line


def report(
    title: str, examples: list[Example], base: list[float], chances: list[float] | None
) -> list[str]:
    if not examples:
        return [title, 'No games.']
    lines = [title, _line('All games', examples, base, chances, False)]
    groups = collections.defaultdict(list)
    for i, e in enumerate(examples):
        groups[e.matchup, e.view.my_pilot].append(i)
    for (matchup, pilot), at in sorted(groups.items()):
        some = [examples[i] for i in at]
        of_base = [base[i] for i in at]
        of_model = None if chances is None else [chances[i] for i in at]
        name = f'{" / ".join(matchup)}, seen by {pilot}'
        lines.append(_line(name, some, of_base, of_model, True))
        if _counts(some)[1] < _ENOUGH:
            continue
        for who, said in (('model', of_model), ('baseline', of_base)):
            if said is None:
                continue
            lines.append(f'  Calibration of the {who}:')
            for b in calibration(said, some):
                low, high = b.range
                lines.append(
                    f'    {b.low:.0%} to {b.high:.0%}: {b.deals} deals, said {b.said:.0%}, '
                    f'won {b.won:.0%} (range {low:.0%} to {high:.0%})'
                )
    return lines


def _cross(make, train):
    """Each fifth of the training set, predicted by what learned from the other four."""
    on, base, chances = [], [], None if make is None else []
    for learn, check in data.folds(train):
        if not check:
            continue
        on += check
        base += predict(Baseline(), learn, check)
        if make is not None:
            chances += predict(make(), learn, check)
    return report('Cross-validation on the training set', on, base, chances)


def _final(make, parts):
    """Learn once on the whole training set, for the test set and the held out matchup."""
    baseline, model = Baseline(), None if make is None else make()
    for learner in (baseline, model):
        if learner is not None:
            _fit(learner, parts.train)
    lines = []
    held = f'Held out, {" / ".join(data.HELD_OUT)}'
    for title, on in (('Test set', parts.test), (held, parts.held_out)):
        base = _ask(baseline, on) if on else []
        chances = None if model is None else _ask(model, on) if on else []
        lines += ['', *report(title, on, base, chances)]
    return lines[1:]


def _run(test, db):
    try:
        examples = data.load(db)
    except FileNotFoundError:
        print(_NO_INDEX, file=sys.stderr)
        return 1
    parts = data.split(examples)
    if not parts.train:
        where = 'the training set' if examples else 'the index'
        print(f'There is no usable game in {where}.', file=sys.stderr)
        return 1
    make = None
    if os.path.isfile(os.path.join(_H, 'training', 'model.py')):
        import model

        make = model.make
    if test:
        print(_ONCE)
    if make is None:
        print(_NO_MODEL)
    named = (
        ('Training set', parts.train),
        ('Test set', parts.test),
        (f'Held out, {" / ".join(data.HELD_OUT)}', parts.held_out),
    )
    for name, some in named:
        games, deals = _counts(some)
        # without --test nothing but the number of games is told about the other two
        more = f', {deals} deals' if test or name == 'Training set' else ''
        print(f'{name}: {games} games{more}.')
    if parts.dropped:
        print(f'{parts.dropped} games left out because their deal is in the held out matchup.')
    print()
    print('\n'.join(_final(make, parts) if test else _cross(make, parts.train)))
    return 0


def _main(args):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--test', action='store_true', help='report on the test set')
    parser.add_argument('--db', default=data.games_db.DB, help='build/games.sqlite by default')
    a = parser.parse_args(args)
    try:
        return _run(a.test, a.db)
    except ModuleNotFoundError as e:
        name = (e.name or '').split('.')[0]
        # a part that an installed package lacks is a fault like any other
        if not name or importlib.util.find_spec(name):
            raise
        print(f'The package {name} is missing. Install the packages with:', file=sys.stderr)
        print(_INSTALL, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.stdout.reconfigure(errors='backslashreplace')
    sys.exit(_main(sys.argv[1:]))
