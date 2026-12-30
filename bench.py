#!/usr/bin/env python3
"""Saved benchmark results, one small file for each run.

python3 bench.py                list every run
python3 bench.py FILE           plain against with help, in one run
python3 bench.py FILE FILE      the first run against the second"""

from __future__ import annotations

import glob, hashlib, json, math, os, re, sys, time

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
    return re.sub(r'^(local|cloud):', '', rec['pilots'][('Ada', 'Ben').index(arm['seat'])])


def _unheated(r, a):
    """Whether the arm's model is a cloud model that was asked without a temperature."""
    cloud = r.get('cloud')
    names = cloud.get('no_temperature') if isinstance(cloud, dict) else None
    pilot = r['pilots'][('Ada', 'Ben').index(a['seat'])]
    return isinstance(names, list) and pilot.startswith('cloud:') and _model(r, a) in names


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


def _read(path):
    with open(path, encoding='utf-8') as f:
        r = json.load(f)
    if not (isinstance(r, dict) and r.get('schema') == 1 and isinstance(r.get('arms'), list)):
        raise ValueError('not a benchmark record')
    return r


def load(folder: str) -> list[dict]:
    """Every readable record, oldest first. Skips files it cannot read, with a warning."""
    found = []
    # shorter names first, so that "-2" follows the file it was added to
    for path in sorted(glob.glob(os.path.join(glob.escape(folder), '*.json')), key=len):
        try:
            r = _read(path)
        except (OSError, ValueError, RecursionError) as e:
            print(f'Skipped {path}: {e}', file=sys.stderr)
            continue
        found.append(r)
    return sorted(found, key=lambda r: str(r.get('date')))


def _arm(r, a, decks=''):
    """What was run: the start of a line in the listing, and of a comparison."""
    return (
        f"{r['date'][:10]} {r['date'][11:16]}  "
        f"{(r['commit'] + ('+' if r['dirty'] else '')) or 'no-git'}  {decks}"
        f"{_model(r, a)} ({a['seat']})  "
        f"{'with help' if a['help'] else 'plain'}, votes {a['votes']}"
        + (', target first' if 'target_first' in a else '')
        + (', no temperature' if _unheated(r, a) else '')
    )


def _printable(text):
    return re.sub(r'[\x00-\x1f\x7f-\x9f]+', ' ', text)


def _line(r, a):
    seat = ('Ada', 'Ben').index(a['seat'])
    wins = [a['ada'], a['ben']]
    return _printable(
        _arm(r, a, f"{r['decks'][0]} vs {r['decks'][1]}  ")
        + f": {wins[seat]}-{wins[1 - seat]}, {a['draw']} draws, {a['void']} void, "
        f"{a['rate']:.0%} ({a['low']:.0%} to {a['high']:.0%})"
        + (f", deals {r['deals']}" if r.get('deals') else '')
        + ('' if r['finished'] else ', unfinished')
    )


_BLUNDERS = (
    ('own_side', 'own side'),
    ('ended', 'ended turn with castable creature'),
    ('wasted', 'Firebrand wasted'),
)


def blunders(b: dict | None) -> str:
    """The counts as one line. '' if there are none, or if they cannot be read."""
    try:
        games, skipped = b['games'], b['skipped']
        if not (type(games) is type(skipped) is int and games > 0 and skipped >= 0):
            return ''
        parts = []
        for key, words in _BLUNDERS:
            count = 'not counted'
            if b[key] is not None:
                n, of = b[key]
                if not (type(n) is type(of) is int and 0 <= n <= of):
                    return ''
                count = f'{n} of {of}' + (f' ({n / of:.0%})' if of else '')
            parts.append(f'{words} {count}')
        more = f', {skipped} skipped' if skipped else ''
        return f'blunders in {games} games{more}: ' + ', '.join(parts)
    except (TypeError, KeyError, ValueError, OverflowError):
        return ''


def _listed(r):
    """The lines of the listing for one run."""
    lines = []
    for a in r['arms']:
        lines.append(_line(r, a))
        counts = blunders(a.get('blunders'))
        if counts:
            lines.append('    ' + counts)
    return lines


def seed(deals: int, k: int) -> int:
    """The seed of round k in a list: the first 6 bytes, big-endian, of the SHA-256 of f'{deals}:{k}'."""
    # hashed, because Java's Random starts out alike for seeds that are close together
    return int.from_bytes(hashlib.sha256(f'{deals}:{k}'.encode()).digest()[:6], 'big')


def pairs(first: dict, second: dict) -> dict:
    """Two arms, matched by seed: both, neither, first, second, dropped, same."""
    one, two = ({g['seed']: g['winner'] for g in a['games']} for a in (first, second))
    n = dict.fromkeys(('both', 'neither', 'first', 'second', 'dropped'), 0)
    for s in one.keys() & two.keys():
        if one[s] not in ('Ada', 'Ben') or two[s] not in ('Ada', 'Ben'):
            n['dropped'] += 1
            continue
        x, y = one[s] == first['seat'], two[s] == second['seat']
        n['both' if x and y else 'first' if x else 'second' if y else 'neither'] += 1
    return dict(n, same=n['both'] + n['neither'])


def chance(first: int, second: int) -> float:
    """The exact two-sided sign test (McNemar): how likely a split at least this uneven is by chance. 1.0 for 0 and 0."""
    n = first + second
    tail = sum(math.comb(n, i) for i in range(min(first, second) + 1))
    return min(1.0, 2 * tail / 2**n)


def _opponent(r, a):
    return r['pilots'][1 - ('Ada', 'Ben').index(a['seat'])]


def compare(a: dict, b: dict | None = None) -> list[str]:
    """The lines to print for one run, or for two. ValueError says why they cannot be compared."""
    if any('games' not in x for r in (a, b) if r for x in r['arms']):
        raise ValueError('A run without saved games cannot be compared.')
    if b is None:
        if len(a['arms']) < 2:
            raise ValueError('This run has one arm, so give a second run to compare it with.')
        b = a
        matched = [(x, y) for x in a['arms'] for y in a['arms'] if not x['help'] and y['help']]
    else:
        if a['decks'] != b['decks']:
            raise ValueError('The two runs have different decks.')
        alone = len(a['arms']) == len(b['arms']) == 1
        matched = [(x, y) for x in a['arms'] for y in b['arms'] if alone or x['help'] == y['help']]
        for x, y in matched:
            if x['seat'] != y['seat']:
                raise ValueError('The two runs report different seats.')
            if _opponent(a, x) != _opponent(b, y):
                raise ValueError('The two runs have different opponents.')
    if not matched:
        raise ValueError('The two runs have no plain arm or arm with help in common.')
    lines = []
    for x, y in matched:
        q = pairs(x, y)
        n = q['same'] + q['first'] + q['second']
        if not n:
            raise ValueError('No deal is left to compare.')
        for label, r, arm in (('First:  ', a, x), ('Second: ', b, y)):
            end = '' if r['finished'] else ', unfinished'
            lines.append(_printable(label + _arm(r, arm) + end))
        p = chance(q['first'], q['second'])
        word = 'More than chance' if p < 0.05 else 'Could be chance'
        share = 'less than 1%' if p < 0.01 else f'{p:.0%}'
        won, too = q['both'] + q['first'], q['both'] + q['second']
        unrelated = round((won * too + (n - won) * (n - too)) / n)
        lines += [
            f"{n} deals. Won by both {q['both']}, by neither {q['neither']}, "
            f"only by the first {q['first']}, only by the second {q['second']}. "
            f"{q['dropped']} left out.",
            f'{word}: a split this uneven comes up {share} of the time by chance.',
            f"Same winner in {q['same']} of {n} deals. Unrelated deals would give about {unrelated}.",
        ]
    return lines


if __name__ == '__main__':
    paths, records = sys.argv[1:], []
    if len(paths) > 2:
        sys.exit('Usage: python3 bench.py [FILE [FILE]]')
    for path in paths:
        try:
            records.append(_read(path))
        except (OSError, ValueError, RecursionError):
            sys.exit(f'Cannot read {path}.')
    if records:
        try:
            print('\n'.join(compare(*records)))
        except ValueError as e:
            sys.exit(str(e))
    else:
        lines = [line for r in load(os.path.join(H, 'benchmarks')) for line in _listed(r)]
        print('\n'.join(lines) or 'No saved runs.')
