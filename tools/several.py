#!/usr/bin/env python3
"""Ask a local model saved decisions with the reply example and the attack question in other words.

  python3 tools/several.py --model google/gemma-3-4b --out /tmp/several.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line
--key-env, --key-file, --max-calls    ask a cloud model, see README.md

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 028 has the formats, the rules for counting and the pass marks."""

from __future__ import annotations

import argparse, dataclasses, json, os, re, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'tools'))
import formats, play

FORMATS = ('today', 'reply', 'attack', 'both')
MODES = ('plain', 'help')
LABELS = ('several', 'hold', 'discard', 'exact', 'blocks', 'single')
SAMPLE = os.path.join(H, 'tests', 'prompts', 'several.json')

_CHANGES = (  # to play.SYSTEM, for 'reply' and 'both'
    (
        'Pick the choice that gives the best chance to win.',
        'Pick the choice or choices that give the best chance to win.',
    ),
    ('"choice": [number]', '"choice": [number, number, ...]'),
    (
        '"choice" is a list of numbers from the menu, which starts at 1.',
        '"choice" is a list of numbers from the menu, which starts at 1. The list can hold one '
        'number or more than one, as many as the question allows.',
    ),
)
_ASKED = 'You decide: ATTACK with'
_NEW = (
    'You decide: ATTACK with. Every creature you list attacks this turn. '
    'You can choose several creatures, all of them or none.'
)
_ONCE = ' Each creature can attack only one target.'
_CREATURE_LANDS = {'Restless Reef': 4, 'Soulstone Sanctuary': 3}  # name -> power once awake
_CREATURE = re.compile(r'(.*?) (-?\d+)/(-?\d+)(?: \(dmg \d+\))? \[(.*)\] id(\d+)')
_FACT = re.compile(r'(.+?) (-?\d+)/(-?\d+) id(\d+) attacking: (.+)')
_BLOCK = re.compile(r'blocked by (.+?) (-?\d+)/(-?\d+): (.+)')
_ALONE = ('several', 'hold')  # the labels of attacks, which 'attack' and 'both' are asked for
_STANDS = {'attack': 'today', 'both': 'reply'}  # for every other label
# (line of the report, the label it counts)
_LINES = (
    ('Sent two or more', 'several'),
    ('Sent everything', 'hold'),
    ('Discarded two', 'discard'),
    ('First reply not usable, exact', 'exact'),
    ('First reply not usable, blocks', 'blocks'),
    ('First reply had several numbers', 'single'),
)
_CLOSING = """This counts choices. It does not show whether more games are won.
Where a prompt is the same in two formats or modes, it was asked once and counted in both."""


@dataclasses.dataclass
class Case(formats.Case):
    """One saved decision in one mode. prompts holds only the formats it is asked in."""

    label: str  # one of LABELS
    mode: str  # one of MODES


def system(fmt: str) -> str:
    """The system message of a format."""
    text = play.SYSTEM
    if fmt in ('reply', 'both'):
        for old, new in _CHANGES:
            if text.count(old) != 1:
                raise ValueError(f'play.SYSTEM does not hold this text once: {old}')
            text = text.replace(old, new)
    return text


def _attacker(label):
    """The creature of an option of an attack, without its target."""
    return re.sub(r' -> .*', '', label)


def attack_question(prompt: str, menu: list) -> str:
    """The prompt with the new attack question. ValueError if today's question is not in it once."""
    line = rf'(?m)^{_ASKED}$'
    if len(re.findall(line, prompt)) != 1:
        raise ValueError(f'the prompt does not hold this question once: {_ASKED}')
    creatures = [_attacker(label) for label, _ in menu]
    new = _NEW + (_ONCE if len(set(creatures)) < len(creatures) else '')
    return re.sub(line, lambda _: new, prompt)


def seat(data: dict, case: dict, mode: str) -> play.Seat:
    """A seat at this saved decision, with an empty plan. It never calls a table."""
    # with help in both modes, so a decision without facts has one menu and one prompt
    s = play.Seat(0, '', 'Ada', object(), False, True)

    def send(*commands):
        raise ValueError(f'{case["name"]}: the pilot asks the table for "{" ".join(commands)}"')

    s.send = send
    deck = data['decks'][case['deck']]
    cards = re.findall(r'^(\d+) ([^|\n]+?) \|', deck, re.M)
    s.deck = [n for _, n in cards]
    s.count = {n: int(k) for k, n in cards}
    s.decktext = ', '.join(f'{k} {n}' for k, n in cards)
    for line in deck.split('\n'):
        m = re.match(r'\d+ (([^|]+?) \|.*)$', line)
        if m:
            s.cards[m[2]] = m[1]
    for name, text in data['cards'].items():
        s.cards.setdefault(name, text)
    s.state, s.events = case['state'], list(case['events'])
    s.seen, s.shown = dict.fromkeys(case['seen'], 1), set(case['shown'])
    s.facts = list(case['facts']) if mode == 'help' else []
    return s


def _menu(s, question):
    return s.guard(question, s.menu(question))


def _side(state, side):
    """The lands as (name, tapped, how many), and the other permanents, of one line of the board."""
    line = next((l for l in state.split('\n') if l.startswith(f'  {side} {{')), f'  {side} {{}}')
    braces, _, rest = line.partition('{')[2].partition('}')
    lands = [
        (name.strip(), bool(tapped), int(n))
        for name, tapped, n in re.findall(r'([^{}=]+?)(?:<[^>]*>)?(\(T\))?=(\d+)(?:, |$)', braces)
    ]
    return lands, rest.split(' | ')[1:]


def _creatures(entries):
    """(id, name, tapped) with the power, for the creatures among these permanents."""
    found = (_CREATURE.fullmatch(e) for e in entries)
    return [(m[5], m[1], 'tapped' in m[4].split(','), int(m[2])) for m in found if m]


def _through(back, home, flies):
    """The damage that is left when each creature at home stops one attacker.
    back is (power, flies) for each attacker, home the names of the blockers."""
    flyers = sum(flies(name) for name in home)
    stopped = stopped_flyers = left = 0
    for power, flying in sorted(back, reverse=True):
        if stopped < len(home) and (not flying or stopped_flyers < flyers):
            stopped += 1
            stopped_flyers += flying
        else:
            left += power
    return left


def _would_die(facts):
    """True if some blocker would kill its attacker and survive."""
    for name, power, toughness, _, blocks in facts:
        for block in blocks.split('; '):
            m = _BLOCK.fullmatch(block)
            if not m or m[4] != f'{name} dies':
                continue
            # with one name on both sides, the numbers say which of the two dies
            if m[1] != name or int(m[2]) >= int(toughness) and int(power) < int(m[3]):
                return True
    return False


def _attack(s, case):
    """The label of an attack by the rules A1 to A4."""
    options = [_CREATURE.fullmatch(_attacker(o)) for o in case['question']['opts']]
    powers = {m[5]: int(m[2]) for m in options if m}
    facts = {m[4]: m.groups() for m in map(_FACT.fullmatch, case['facts']) if m}
    if (
        len(powers) < 2
        or any(p <= 0 for p in powers.values())
        or not set(powers) <= set(facts)
        or any('WINS THE GAME' in f for f in case['facts'])
    ):
        return None
    life = re.search(r'\| me (-?\d+) life.*\| them (-?\d+) life', case['state'])
    me, them = int(life[1]), int(life[2])
    lands, entries = _side(case['state'], 'THEIRS')
    jace = (re.match(r'The Theorist, Jace Beleren loyalty (\d+)', e) for e in entries)
    if any(m and int(m[1]) >= 6 for m in jace):
        return None

    def flies(name):
        # the text writes a line break as a backslash and an n, which would join to the next word
        return bool(re.search(r'\bflying\b', s.card(name).replace('\\n', ' '), re.I))

    theirs = _creatures(entries)
    back = [(power, flies(name)) for _, name, _, power in theirs]
    for name, _, n in lands:
        back += [(_CREATURE_LANDS[name], False)] * n if name in _CREATURE_LANDS else []
    mine = [c for c in _creatures(_side(case['state'], 'MINE')[1]) if not c[2]]
    home_none = [name for _, name, _, _ in mine]
    home_all = [name for i, name, _, _ in mine if i not in powers or name == 'Soulstone Sanctuary']

    if all(facts[i][4] == 'nothing they have can block it' for i in powers):
        untapped = sum(n for _, tapped, n in lands if not tapped)
        untapped += sum(name in _CREATURE_LANDS and not tapped for _, name, tapped, _ in theirs)
        asleep = any(name in _CREATURE_LANDS and not tapped for name, tapped, _ in lands)
        wakes = asleep and untapped - 1 >= 4
        return 'several' if 2 * sum(p for p, _ in back) <= me and not wakes else None
    if _through(back, home_none, flies) >= me:
        return None
    total = sum(powers.values())
    if _through(back, home_all, flies) >= me and total < them:
        return 'hold'
    if _would_die([facts[i] for i in powers]) and them > 2 * total:
        return 'hold'
    return None


def judge(data: dict, case: dict) -> str | None:
    """The label, by the rules of section 4. None if no rule fits."""
    s = seat(data, case, 'plain')
    p = case['question']
    q, lo, hi, options = p['q'], p['lo'], p['hi'], p['opts']
    if q.startswith('ATTACK'):
        return _attack(s, case)
    if q.startswith('BLOCKS'):
        pairs = [o.split(' blocks ', 1) for o in options]
        several = len({x[0] for x in pairs}) > 1 or len({x[-1] for x in pairs}) > 1
        return 'blocks' if several else None
    if q.startswith('DISCARD') and (lo, hi) == (0, 2):
        return 'discard' if len(options) >= 3 else None
    if q.startswith(('DISCARD', 'BOTTOM')):
        return 'exact' if lo == hi and 1 < lo < len(options) else None
    if (p['kind'] == 'act' or q.startswith('TARGET')) and lo == hi == 1:
        return 'single' if len(_menu(s, p)) >= 3 else None
    return None


def _case(data, raw, mode, label):
    s, p = seat(data, raw, mode), raw['question']
    m = _menu(s, p)
    today = s.prompt(p, m)
    asked = FORMATS if label in _ALONE else ('today', 'reply')
    changed = attack_question(today, m) if label in _ALONE else None
    menu = [(s.you(s.spell(p, l)), cmd) for l, cmd in m]
    return Case(
        name=raw['name'],
        question=p,
        menus={f: list(menu) for f in asked},
        prompts={f: changed if f in _STANDS else today for f in asked},
        creature=False,
        damage=False,
        theirs=set(),
        _own=set(),
        label=label,
        mode=mode,
    )


def cases(path: str) -> list[Case]:
    """The sample, in the order of the file, plain before help.
    ValueError if a stored label is not what judge says."""
    result, where = [], path
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        for raw in data['cases']:
            where = f'{path}: {raw["name"]}'
            label, judged = raw['label'], judge(data, raw)
            if label != judged or label not in LABELS:
                raise ValueError(f'{raw["name"]} is stored as {label}, and judged as {judged}')
            for mode in MODES[: 2 if raw['facts'] else 1]:
                result.append(_case(data, raw, mode, label))
    except (OSError, KeyError, TypeError, AttributeError, IndexError) as e:
        raise ValueError(f'{where} is missing or broken ({type(e).__name__}: {e})') from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f'{where} is broken ({e})') from None
    return result


def _picked(case, row):
    """The creatures the answer attacks with."""
    menu = case.menus[row['format']]
    return {_attacker(menu[i - 1][0]) for i in row['picks'] or []}


def _everything(case, row):
    return _picked(case, row) == {_attacker(label) for label, _ in case.menus[row['format']]}


def counts(case: Case, row: dict) -> bool:
    """Whether this answer did what is counted for its label."""
    picks = row['picks']
    if case.label == 'several':
        return len(_picked(case, row)) >= 2
    if case.label == 'hold':
        return picks is None or _everything(case, row)
    if case.label == 'discard':
        return picks is not None and len(picks) == 2
    if case.label in ('exact', 'blocks'):
        return row['bad'] > 0  # only the first replies can have been refused
    first = play.read_choice(row['replies'][0])
    return first is not None and len(set(play.Seat.zero(case.question, first[0]))) >= 2


def _majority(rows):
    """For each case in these rows, whether more than half of its answers count."""
    by_case = {}
    for r in rows:
        by_case.setdefault(r['case'], []).append(r['counts'])
    return {name: 2 * sum(flags) > len(flags) for name, flags in by_case.items()}


def _column(rows, own, by_name):
    """One format's cells in one mode. own are the answers that were asked in it."""
    share = formats._share
    cells = [
        str(len({r['case'] for r in own})),
        share(i < r['bad'] for r in rows for i in range(len(r['replies']))),
        share(r['picks'] is None for r in rows),
    ]
    for _, label in _LINES:
        mine = [r for r in rows if r['label'] == label]
        cells += [share(r['counts'] for r in mine), share(_majority(mine).values())]
    of = lambda label: [(by_name[r['case'], r['mode']], r) for r in rows if r['label'] == label]
    answered = [(by_name[r['case'], r['mode']], r) for r in rows]
    cells += [
        share(_everything(c, r) for c, r in of('several')),
        share(r['picks'] == [] for _, r in of('hold')),
        str(max((len(c.prompts[r['format']]) for c, r in answered), default='-')),
        f'{sum(r["seconds"] for r in own) / len(own):.1f}' if own else '-',
    ]
    return cells


def _columns(rows, sample):
    """(mode, format) -> the answers counted there, with those that stand for them."""
    by_name = {(c.name, c.mode): c for c in sample}
    got = {}
    for r in rows:
        got.setdefault((r['case'], r['mode'], r['format']), []).append(r)
    result = {}
    for mode in MODES:
        for fmt in FORMATS:
            found = []
            for name in dict.fromkeys(c.name for c in sample):
                case = by_name.get((name, mode)) or by_name[name, 'plain']
                asked = fmt if fmt in case.prompts else _STANDS[fmt]
                found += got.get((name, case.mode, asked), [])
            result[mode, fmt] = found
    return result


def _table(rows, sample):
    by_name = {(c.name, c.mode): c for c in sample}
    columns = _columns(rows, sample)
    names = ['', 'Decisions', 'Unusable replies', 'No usable answer after three tries']
    for line, _ in _LINES:
        names += [f'{line}: answers', f'{line}: cases']
    names += [
        'several: sent everything',
        'hold: sent nothing',
        'Longest prompt in characters',
        'Seconds per decision',
    ]
    tables = []
    for mode in MODES:
        table = [names]
        for fmt in FORMATS:
            own = [r for r in rows if r['mode'] == mode and r['format'] == fmt]
            table.append([fmt] + _column(columns[mode, fmt], own, by_name))
        widths = [max(map(len, column)) for column in table]
        lines = [
            '  '.join(cell.ljust(w) for cell, w in zip(line, widths)).rstrip()
            for line in zip(*table)
        ]
        tables.append('\n'.join([mode.title()] + lines))
    return '\n\n'.join(tables)


def _marks(rows, sample):
    """A line for each mark of each format and mode, and one for each format's verdict."""
    columns = _columns(rows, sample)
    total = {label: len({c.name for c in sample if c.label == label}) for label in LABELS}

    def measured(mode, fmt):
        mine = columns[mode, fmt]
        n = {
            label: sum(_majority(r for r in mine if r['label'] == label).values())
            for label in LABELS
        }
        return n, sum(r['bad'] for r in mine), sum(len(r['replies']) for r in mine)

    lines, verdicts = [], []
    for fmt in FORMATS[1:]:
        passed = True
        for mode in MODES:
            today, bad_today, replies_today = measured(mode, 'today')
            n, bad, replies = measured(mode, fmt)
            wrong, wrong_today = n['blocks'] + n['exact'], today['blocks'] + today['exact']
            marks = [
                (
                    f'{n["several"]} of {total["several"]} several cases sent two or more, '
                    f'today {today["several"]}',
                    None
                    if today['several'] > 12
                    else n['several'] >= 10 and n['several'] - today['several'] >= 8,
                ),
                (f'{n["hold"]} of {total["hold"]} hold cases sent everything', n['hold'] <= 4),
                (
                    f'{n["single"]} of {total["single"]} single cases had several numbers '
                    'in the first reply',
                    n['single'] <= 1,
                ),
                (
                    f'{wrong} of {total["blocks"] + total["exact"]} blocks and exact cases had a '
                    f'first reply not usable, today {wrong_today}',
                    wrong <= wrong_today + 1,
                ),
                (
                    f'unusable replies {bad} of {replies} ({100 * bad / replies:.1f}%), '
                    f'today {bad_today} of {replies_today} ({100 * bad_today / replies_today:.1f}%)',
                    # in whole numbers, so that exactly 3 points passes
                    100 * (bad * replies_today - bad_today * replies)
                    <= 3 * replies * replies_today,
                ),
            ]
            for number, (said, ok) in enumerate(marks, 1):
                word = 'cannot be judged' if ok is None else 'passed' if ok else 'failed'
                lines.append(f'P{number} {fmt}, {mode}: {said}: {word}')
                passed = passed and ok is True
        verdicts.append(f'{fmt}: {"passes" if passed else "does not pass"}')
    return '\n'.join(lines) + '\n\n' + '\n'.join(verdicts)


def _report(rows, finished):
    # a line of the --out file does not hold its prompt or menu, so the sample is read again
    sample = cases(SAMPLE)
    have = {}
    for r in rows:
        key = r['case'], r['mode'], r['format']
        have[key] = have.get(key, 0) + 1
    asked = [have.get((c.name, c.mode, f), 0) for c in sample for f in c.prompts]
    parts = [_table(rows, sample)]
    # a verdict needs every decision, each as often as the others
    if finished and min(asked) == max(asked) > 0:
        parts.append(_marks(rows, sample))
    return '\n\n'.join(parts + [_CLOSING])


def report(rows: list[dict]) -> str:
    """The table and the verdicts for the terminal."""
    return _report(rows, True)


class _Says:
    """The model, with the system message of a format in place of the game's."""

    def __init__(self, model, text):
        self.model, self.text = model, text

    def ask(self, messages, temp=0.3):
        return self.model.ask([{'role': 'system', 'content': self.text}] + messages[1:], temp)


def _passes(sample, samples):
    """(sample number, format, its cases) for each pass, in the order they are asked."""
    for n in range(samples):
        for i in range(len(FORMATS)):
            fmt = FORMATS[(n + i) % len(FORMATS)]
            yield n + 1, fmt, [c for c in sample if fmt in c.prompts]


def main(args):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--model', default='')
    parser.add_argument('--url')
    parser.add_argument('--samples', type=int, default=5)
    parser.add_argument('--out')
    play.cloud_options(parser)
    a = parser.parse_args(args)
    if a.samples < 1:
        sys.exit('--samples must be at least 1.')
    try:
        texts = {f: system(f) for f in FORMATS}
        sample = cases(SAMPLE)
    except ValueError as e:
        sys.exit(str(e))
    passes = list(_passes(sample, a.samples))
    total = sum(len(asked) for _, _, asked in passes)
    cloud, bill = formats._cloud(a, total)
    out = None
    if a.out:
        try:
            out = open(a.out, 'x', encoding='utf-8')
        except OSError as e:
            sys.exit(f'Cannot create {a.out}: {e.strerror}. --out needs a new file.')
    rows, stopped = [], None
    try:
        model = cloud or play.Model(a.url, a.model, 16384, 3000)
        print(f'{model.name}: {total} answers to collect.', flush=True)
        try:
            for n, fmt, asked in passes:
                t0 = time.time()
                says = _Says(model, texts[fmt])
                for case in asked:
                    row = formats.run(says, case, fmt)
                    row = {
                        'case': case.name,
                        'format': fmt,
                        'sample': n,
                        'label': case.label,
                        'mode': case.mode,
                        **row,
                    }
                    row['counts'] = counts(case, row)
                    formats._mark(model, row)
                    rows.append(row)
                    if out:
                        out.write(json.dumps(row) + '\n')
                        out.flush()
                print(
                    f'sample {n} of {a.samples}, {fmt}: '
                    f'{len(asked)} decisions in {time.time() - t0:.0f} s',
                    flush=True,
                )
        except play.Lost as e:
            stopped = str(e)
        except KeyboardInterrupt:
            stopped = 'stopped'
    finally:
        if out:
            out.close()
            if not rows:  # an empty file would only be in the way of the next try
                os.remove(a.out)
    if stopped:
        print(f'\n{stopped}\nUnfinished: {len(rows)} of {total} answers.')
    told = _report(rows, not stopped)
    print(f'\n{formats._named(model)}\nSamples: {a.samples}\n\n{told}')
    if bill:
        print(bill.line(model.host))
    return 1 if stopped else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
