#!/usr/bin/env python3
"""Ask a local model saved attacks with clearer menu lines and more facts, and count what it chooses.

  python3 tools/attacks.py --model google/gemma-3-4b --out /tmp/attacks.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line
--key-env, --key-file, --max-calls    ask a cloud model, see README.md

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 033 has the formats, the rules for counting and the pass marks."""

from __future__ import annotations

import argparse, dataclasses, json, os, re, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'tools'))
import advice, formats, play, several

FORMATS = ('today', 'ask', 'lines', 'back', 'all')
MODES = ('plain', 'help')
LABELS = ('several', 'hold', 'take', 'player')

_ASKED_IN = {f: MODES[1:] if f in ('back', 'all') else MODES for f in FORMATS}
# (line of the report, the label it counts)
_LINES = (
    ('Sent two or more', 'several'),
    ('Sent everything', 'hold'),
    ('Let the planeswalker live', 'take'),
    ('Attacked a planeswalker that cannot die', 'player'),
)
_CLOSING = """This counts choices. It does not show whether more games are won.
The formats were thought of after reading answers to these same decisions."""


@dataclasses.dataclass
class Case(formats.Case):
    """One saved attack in one mode. prompts holds only the formats it is asked in."""

    label: str  # one of LABELS
    mode: str  # one of MODES


def _read(labels):
    """For each option (id and name of the creature, id and name of the planeswalker, their numbers).
    The names are those of the format `lines`. The planeswalker's parts are None for the player."""
    found = []
    for label in labels:
        m = advice._ATTACK.fullmatch(label)
        who = m and advice._CREATURE.fullmatch(m[1])
        walker = m and advice._WALKER.fullmatch(m[2])
        if not who or not (walker or m[2] in ('player', 'opponent')):
            raise ValueError(f'not an attack on a player or a planeswalker: {label}')
        found.append((who, walker))
    # ids of those that look the same, which keep their id
    creatures, walkers = {}, {}
    for who, walker in found:
        creatures.setdefault(who.group(1, 2, 3, 4), set()).add(who[5])
        if walker:
            walkers.setdefault(walker.group(1, 2), set()).add(walker[3])
    result = []
    for who, walker in found:
        name = f'{who[1]} {who[2]}/{who[3]}' + (f' (dmg {who[4]})' if who[4] else '')
        if len(creatures[who.group(1, 2, 3, 4)]) > 1:
            name += f' id{who[5]}'
        creature = who[5], name, int(who[2])
        target = None
        if walker:
            name = f'{walker[1]} (loyalty {walker[2]})'
            if len(walkers[walker.group(1, 2)]) > 1:
                name += f' id{walker[3]}'
            target = walker[3], name, int(walker[2])
        result.append((creature, target))
    return result


def menu_lines(labels: list[str]) -> list[str]:
    """The lines of the format `lines`, for the options of one attack as play.py offers them.
    ValueError if one is not an attack on a player or a planeswalker."""
    return [
        f'attack {target[1] if target else "your opponent"} with {creature[1]}'
        for creature, target in _read(labels)
    ]


def _back_fact(seat, attackers):
    """What gets through of the attack back, if all of the attackers attack and if none does."""
    lands, entries = several._side(seat.state, 'THEIRS')

    def flies(name):
        # the text writes a line break as a backslash and an n, which would join to the next word
        return bool(re.search(r'\bflying\b', seat.card(name).replace('\\n', ' '), re.I))

    back = [(power, flies(name)) for _, name, _, power in several._creatures(entries)]
    asleep = [(name, n) for name, _, n in lands if name in several._CREATURE_LANDS]
    for name, n in asleep:
        back += [(several._CREATURE_LANDS[name], False)] * n
    mine = several._creatures(several._side(seat.state, 'MINE')[1])
    home_none = [name for _, name, tapped, _ in mine if not tapped]
    home_all = [
        name
        for i, name, tapped, _ in mine
        if not tapped and (i not in attackers or name == 'Soulstone Sanctuary')
    ]
    life = re.search(r'\| me (-?\d+) life', seat.state)[1]
    fact = (
        'If every creature on the menu attacks, what your opponent has on the board can hit back '
        f'for up to {several._through(back, home_all, flies)} next turn, after your best blocks. '
        f'If none attacks, for up to {several._through(back, home_none, flies)}. '
        f'You have {life} life.'
    )
    return fact + (' This counts lands they can turn into creatures.' if asleep else '')


def walker_facts(labels: list[str]) -> list[str]:
    """One fact for each planeswalker on this attack menu, in the order of the menu."""
    options = _read(labels)
    facts = []
    for walker in dict.fromkeys(target for _, target in options if target):
        _, name, loyalty = walker
        attackers = [creature for creature, target in options if target == walker]
        alone = [who for _, who, power in attackers if power >= loyalty]
        if alone:
            facts.append(
                f'Attackers that could each kill {name} this turn, if not blocked: '
                f'{", ".join(alone)}.'
            )
        elif sum(max(0, power) for _, _, power in attackers) >= loyalty:
            facts.append(
                f'No single attacker can kill {name} this turn. All of them together could, if '
                'none is blocked.'
            )
        else:
            facts.append(f'Your attackers cannot kill {name} this turn, even together.')
    return facts


def new_facts(seat: play.Seat, menu: list) -> list[str]:
    """The facts of the format `back`: the attack back, then one for each planeswalker."""
    labels = [label for label, _ in menu]
    attackers = {creature[0] for creature, _ in _read(labels)}
    return [_back_fact(seat, attackers), *walker_facts(labels)]


def _relabel(prompt, menu, labels):
    """The prompt with the menu lines of `lines` in place of those of `menu`, which ends it."""

    def numbered(texts):
        return ''.join(f'\n{i}. {text}' for i, text in enumerate(texts, 1))

    today = numbered(label for label, _ in menu)
    if not prompt.endswith(today):
        raise ValueError(f'the prompt does not end with this menu:{today}')
    return prompt.removesuffix(today) + numbered(menu_lines(labels))


def _case(seat, raw, mode):
    p = raw['question']
    m = seat.guard(p, seat.menu(p))
    menu = [(seat.you(seat.spell(p, l)), cmd) for l, cmd in m]
    labels = [l for l, _ in m]
    today = seat.prompt(p, m)
    ask = several.attack_question(today, m)
    prompts = {'today': today, 'ask': ask, 'lines': _relabel(ask, menu, labels)}
    if mode == 'help':
        seat.facts = seat.facts + new_facts(seat, m)
        back = several.attack_question(seat.prompt(p, m), m)
        prompts |= {'back': back, 'all': _relabel(back, menu, labels)}
    return Case(
        name=raw['name'],
        question=p,
        menus={f: list(menu) for f in prompts},
        prompts=prompts,
        creature=False,
        damage=False,
        theirs=set(),
        _own=set(),
        label=raw['label'],
        mode=mode,
    )


def cases() -> list[Case]:
    """Those of several.SAMPLE and then of advice.SAMPLE that have one of LABELS, plain before help.
    ValueError if a file is broken or a stored label is wrong."""
    result = []
    for tool in (several, advice):
        tool.cases(tool.SAMPLE)  # for its checks of the file and of every stored label
        with open(tool.SAMPLE, encoding='utf-8') as f:
            data = json.load(f)
        for raw in data['cases']:
            if raw['label'] not in LABELS:
                continue
            for mode in MODES:
                if tool is several:
                    seat = several.seat(data, raw, mode)
                else:
                    seat = advice.seat(data, raw)
                    if mode == 'plain':
                        seat.facts = []
                try:
                    result.append(_case(seat, raw, mode))
                except ValueError as e:
                    raise ValueError(f'{raw["name"]}: {e}') from None
    return result


def counts(case: Case, row: dict) -> bool:
    """Whether this answer did what is counted for its label."""
    if case.label in ('several', 'hold'):
        return several.counts(case, row)
    return advice.counts(case, row['command'])


def _column(rows, by_name):
    """One format's cells in one mode, in the order of the report's lines."""
    share = formats._share
    cells = [
        str(len({r['case'] for r in rows})),
        share(i < r['bad'] for r in rows for i in range(len(r['replies']))),
        share(r['picks'] is None for r in rows),
    ]
    for _, label in _LINES:
        mine = [r for r in rows if r['label'] == label]
        cells += [share(r['counts'] for r in mine), share(several._majority(mine).values())]
    cells += [
        share(
            several._everything(by_name[r['case'], r['mode']], r)
            for r in rows
            if r['label'] == 'several'
        ),
        share(r['picks'] == [] for r in rows if r['label'] == 'hold'),
        str(
            max(
                (len(by_name[r['case'], r['mode']].prompts[r['format']]) for r in rows), default='-'
            )
        ),
        f'{sum(r["seconds"] for r in rows) / len(rows):.1f}' if rows else '-',
    ]
    return cells


def _table(rows, sample):
    by_name = {(c.name, c.mode): c for c in sample}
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
        for fmt in (f for f in FORMATS if mode in _ASKED_IN[f]):
            mine = [r for r in rows if r['mode'] == mode and r['format'] == fmt]
            table.append([fmt] + _column(mine, by_name))
        widths = [max(map(len, column)) for column in table]
        lines = [
            '  '.join(cell.ljust(w) for cell, w in zip(line, widths)).rstrip()
            for line in zip(*table)
        ]
        tables.append('\n'.join([mode.title()] + lines))
    return '\n\n'.join(tables)


def _marks(rows, sample, names=FORMATS):
    """A line for each mark of each format and mode, and one for each verdict. The first of names
    is today's."""
    total = {label: len({c.name for c in sample if c.label == label}) for label in LABELS}

    def measured(mode, fmt):
        mine = [r for r in rows if r['mode'] == mode and r['format'] == fmt]
        n = {
            label: sum(several._majority(r for r in mine if r['label'] == label).values())
            for label in LABELS
        }
        return n, sum(r['bad'] for r in mine), sum(len(r['replies']) for r in mine)

    lines, verdicts = [], []
    for fmt in names[1:]:
        for mode in _ASKED_IN.get(fmt, MODES):
            today, bad_today, replies_today = measured(mode, names[0])
            n, bad, replies = measured(mode, fmt)

            def said(label, did):
                return f'{n[label]} of {total[label]} {label} cases {did}'

            marks = [
                (
                    f'{said("several", "sent two or more")}, today {today["several"]}',
                    None
                    if today['several'] > 12
                    else n['several'] >= 10 and n['several'] - today['several'] >= 8,
                ),
                (
                    f'{said("take", "let the planeswalker live")}, today {today["take"]}',
                    None if today['take'] < 4 else today['take'] - n['take'] >= 4,
                ),
                (said('hold', 'sent everything'), n['hold'] <= 4),
                (
                    f'{said("player", "attacked a planeswalker that cannot die")}, '
                    f'today {today["player"]}',
                    n['player'] <= today['player'] + 1,
                ),
                (
                    f'unusable replies {bad} of {replies} ({100 * bad / replies:.1f}%), '
                    f'today {bad_today} of {replies_today} ({100 * bad_today / replies_today:.1f}%)',
                    # in whole numbers, so that exactly 3 points passes
                    100 * (bad * replies_today - bad_today * replies)
                    <= 3 * replies * replies_today,
                ),
            ]
            for number, (text, ok) in enumerate(marks, 1):
                word = 'cannot be judged' if ok is None else 'passed' if ok else 'failed'
                lines.append(f'R{number} {fmt}, {mode}: {text}: {word}')
            gain, unbroken = marks[:2], marks[2:]
            passed = any(ok is True for _, ok in gain) and all(ok for _, ok in unbroken)
            verdicts.append(f'{fmt}, {mode}: {"passes" if passed else "does not pass"}')
    return '\n'.join(lines) + '\n\n' + '\n'.join(verdicts)


def _report(rows, finished):
    # a line of the --out file does not hold its prompt or menu, so the sample is read again
    sample = cases()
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
    """The tables and the verdicts for the terminal."""
    return _report(rows, True)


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
        sample = cases()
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
                for case in asked:
                    row = formats.run(model, case, fmt)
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
