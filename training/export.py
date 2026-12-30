#!/usr/bin/env python3
"""Put the model for the chance to win into the page (spec 072).

  build/training/bin/python training/export.py [--db FILE]

It learns on the training set alone, writes the line `const CHANCE=` in viewer.html, and writes
tests/chances.json, on which a test compares the page with Python."""

from __future__ import annotations

import argparse, hashlib, importlib.util, json, os, random, sys

_H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_H, 'training'))
import data, evaluate

_START = 'const CHANCE='
_NOT_THAT = 'The model is not a scaler followed by a logistic regression, so nothing was written.'
# card names for made-up views: the lands that features() knows, and some that it does not
_CARDS = (
    'Mountain', 'Island', 'Swamp', 'Watery Grave', 'Gloomlake Verge', 'Shipwreck Marsh',
    'Restless Reef', 'Blooming Marsh', 'Cavern of Souls', 'Breeding Pool', 'Botanical Sanctum',
    'Forest', 'Plains', 'Hired Claw', 'Fanatical Firebrand', 'Llanowar Elves',
)  # fmt: skip
_DECKS = ('Mono-Red', 'Dimir Deceit', '4-Color Reanimator', 'Mono-White Auras')
_PILOTS = ("Forge's AI", 'google/gemma-3-4b, with help', 'google/gemma-3-4b, plain')


def line(model, source: bytes, decks: list[str]) -> str:
    """The line for viewer.html, without a line break. The scaler is worked into the numbers."""
    # model.py keeps its scaler and regression in _model
    steps = getattr(getattr(model, '_model', model), 'steps', [])
    scaler, regression = (step for _, step in steps) if len(steps) == 2 else (None, None)
    if not (
        all(hasattr(scaler, name) for name in ('mean_', 'scale_'))
        and all(hasattr(regression, name) for name in ('coef_', 'intercept_', 'predict_proba'))
        and len(regression.coef_) == 1
    ):
        raise ValueError(_NOT_THAT)
    weights = [float(c) / float(s) for c, s in zip(regression.coef_[0], scaler.scale_)]
    bias = float(regression.intercept_[0]) - sum(w * float(m) for w, m in zip(weights, scaler.mean_))
    # no name in the page's script may end it
    names = json.dumps(decks, separators=(',', ':')).replace('<', '\\u003c')
    return '%s{"model":"%s","known":%s,"bias":%.6f,"weights":[%s]};' % (
        _START,
        hashlib.sha256(source).hexdigest()[:12],
        names,
        bias,
        ','.join('%.6f' % w for w in weights),
    )


def _view(rng):
    cards = lambda least, most: tuple(
        sorted(rng.choice(_CARDS) for _ in range(rng.randint(least, most)))
    )
    counts = {}
    for who in ('my', 'their'):
        counts.update(
            {
                f'{who}_life': rng.randint(1, 25),
                f'{who}_library': rng.randint(0, 53),
                f'{who}_hand': rng.randint(0, 7),
                f'{who}_graveyard': rng.randint(0, 9),
                f'{who}_exile': rng.randint(0, 3),
                f'{who}_lands': rng.randint(0, 7),
                f'{who}_creatures': rng.randint(0, 5),
                f'{who}_walkers': rng.randint(0, 2),
                f'{who}_power': rng.randint(0, 12),
            }
        )
    return data.View(
        turn=rng.randint(1, 30),
        my_turn=rng.random() < 0.5,
        i_started=rng.random() < 0.5,
        my_deck=rng.choice(_DECKS),
        my_pilot=rng.choice(_PILOTS),
        their_pilot=rng.choice(_PILOTS),
        my_board=cards(0, 6),
        their_board=cards(0, 4),
        my_hand_cards=cards(0, 7),
        **counts,
    )


def examples(model) -> list[dict]:
    """What tests/chances.json holds: made-up views, and the chance that Python gives for each."""
    rng = random.Random(72)
    views = [_view(rng) for _ in range(200)]
    return [
        dict(view=view._asdict(), chance=round(float(chance), 6))
        for view, chance in zip(views, model.chances(views))
    ]


def _write(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def _run(db):
    try:
        train = data.split(data.load(db)).train
    except FileNotFoundError:
        return evaluate._NO_INDEX
    if not train:
        return 'There is no usable game in the training set.'
    path = os.path.join(_H, 'training', 'model.py')
    if not os.path.isfile(path):
        return 'There is no training/model.py, so there is nothing to export. Write it first.'
    page = os.path.join(_H, 'viewer.html')
    with open(page, encoding='utf-8', newline='') as f:
        lines = f.read().splitlines(keepends=True)
    at = [i for i, text in enumerate(lines) if text.startswith(_START)]
    if len(at) != 1:
        return f'viewer.html needs exactly one line that starts with {_START}, and has {len(at)}.'
    with open(path, 'rb') as f:
        source = f.read()
    spec = importlib.util.spec_from_file_location('model', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    model = module.make()
    # as evaluate.py --test does it, so the page has the model that it judges
    evaluate._fit(model, train)
    decks = sorted({deck for e in train for deck in e.matchup})
    try:
        new = line(model, source, decks)
    except ValueError as e:
        return str(e)
    made = ',\n'.join(json.dumps(x, separators=(',', ':')) for x in examples(model))
    end = lines[at[0]][len(lines[at[0]].rstrip('\r\n')) :]
    lines[at[0]] = new + end
    _write(page, ''.join(lines))
    _write(os.path.join(_H, 'tests', 'chances.json'), f'[\n{made}\n]\n')
    print(f'viewer.html has the model, learned from {len({e.game for e in train})} games.')
    return None


def _main(args):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--db', default=data.games_db.DB, help='build/games.sqlite by default')
    a = parser.parse_args(args)
    try:
        wrong = _run(a.db)
    except ModuleNotFoundError as e:
        name = (e.name or '').split('.')[0]
        # a part that an installed package lacks is a fault like any other
        if not name or importlib.util.find_spec(name):
            raise
        wrong = f'The package {name} is missing. Install the packages with:\n{evaluate._INSTALL}'
    if wrong:
        print(wrong, file=sys.stderr)
    return 1 if wrong else 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv[1:]))
