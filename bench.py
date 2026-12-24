#!/usr/bin/env python3
"""Saved benchmark results, one small file for each run.   python3 bench.py"""

import glob, json, os, re, sys, time

H = os.path.dirname(os.path.abspath(__file__))


def interval(won: int, played: int) -> tuple[float, float]:
    """The 95% Wilson interval for a win rate. (0.0, 1.0) when nothing was played."""
    if not played:
        return 0.0, 1.0
    q, t, z = won / played, played, 1.96
    c = (q + z * z / (2 * t)) / (1 + z * z / t)
    d = z * ((q * (1 - q) / t + z * z / (4 * t * t)) ** 0.5) / (1 + z * z / t)
    return max(0.0, c - d), min(1.0, c + d)


def _pilot(p):
    # some servers name a model by the file it was loaded from, and a record holds no paths
    kind, _, name = p.partition(':')
    if re.match(r'[/\\~.]|[A-Za-z]:', name):
        name = re.split(r'[/\\]', name)[-1]
    return f'{kind}:{name}' if name else kind


def record(
    args, pilots: list[str], commit: str, dirty: bool, finished: bool, arms: list[dict]
) -> dict:
    """The run as plain data, in the format below."""
    return dict(
        schema=1,
        date=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        commit=commit,
        dirty=dirty,
        decks=[re.sub(r'\.txt$', '', os.path.basename(d)) for d in (args.deck_a, args.deck_b)],
        pilots=[_pilot(p) for p in pilots],
        context=args.context,
        max_tokens=args.max_tokens,
        finished=finished,
        arms=arms,
    )


def _model(rec, arm):
    """The name of the model in the seat an arm reports."""
    return rec['pilots'][('Ada', 'Ben').index(arm['seat'])].removeprefix('local:')


def save(rec: dict, folder: str) -> str:
    """Write one new file and return its path. Never overwrites."""
    os.makedirs(folder, exist_ok=True)
    when = re.sub(r'[-:Z]', '', rec['date']).replace('T', '-')
    stem = f"{when}-{re.sub(r'[^A-Za-z0-9.-]', '-', _model(rec, rec['arms'][0]))}"
    n = 1
    while True:
        path = os.path.join(folder, stem + (f'-{n}' if n > 1 else '') + '.json')
        try:
            with open(path, 'x', encoding='utf-8') as f:
                json.dump(rec, f)
                f.write('\n')
            return path
        except FileExistsError:
            n += 1


def load(folder: str) -> list[dict]:
    """Every readable record, oldest first. Skips files it cannot read, with a warning."""
    found = []
    # shorter names first, so that "-2" follows the file it was added to
    for path in sorted(glob.glob(os.path.join(glob.escape(folder), '*.json')), key=len):
        try:
            with open(path, encoding='utf-8') as f:
                r = json.load(f)
            if not (
                isinstance(r, dict) and r.get('schema') == 1 and isinstance(r.get('arms'), list)
            ):
                raise ValueError('not a benchmark record')
        except (OSError, ValueError, RecursionError) as e:
            print(f'Skipped {path}: {e}', file=sys.stderr)
            continue
        found.append(r)
    return sorted(found, key=lambda r: str(r.get('date')))


def _line(r, a):
    seat = ('Ada', 'Ben').index(a['seat'])
    wins = [a['ada'], a['ben']]
    text = (
        f"{r['date'][:10]} {r['date'][11:16]}  "
        f"{(r['commit'] + ('+' if r['dirty'] else '')) or 'no-git'}  "
        f"{r['decks'][0]} vs {r['decks'][1]}  {_model(r, a)} ({a['seat']})  "
        f"{'with help' if a['help'] else 'plain'}, votes {a['votes']}: "
        f"{wins[seat]}-{wins[1 - seat]}, {a['draw']} draws, {a['void']} void, "
        f"{a['rate']:.0%} ({a['low']:.0%} to {a['high']:.0%})"
        + ('' if r['finished'] else ', unfinished')
    )
    return re.sub(r'[\x00-\x1f\x7f-\x9f]+', ' ', text)


if __name__ == '__main__':
    lines = [_line(r, a) for r in load(os.path.join(H, 'benchmarks')) for a in r['arms']]
    print('\n'.join(lines) or 'No saved runs.')
