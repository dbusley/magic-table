#!/usr/bin/env python3
"""Ask a local model the saved attacks of 033 in another order or in several small questions, and
count what it chooses.

  python3 tools/steps.py --model google/gemma-3-4b --out /tmp/steps.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line
--key-env, --key-file, --max-calls    ask a cloud model, see README.md

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 034 has the formats, and spec 033 the rules for counting and the pass marks."""

from __future__ import annotations

import argparse, collections, dataclasses, json, os, re, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'tools'))
import attacks, formats, play, several

FORMATS = ('today', 'order', 'target', 'each')

_ASKED = 'You decide: ATTACK with'
_WHO = (
    'You decide: who to attack this turn. You choose the creatures after this, and can still '
    'choose none.'
)
# what `asked` keeps of each question
_KEPT = ('replies', 'bad', 'picks', 'reason', 'plan', 'seconds')


@dataclasses.dataclass
class Case(attacks.Case):
    """One saved attack in one mode, asked in all of FORMATS."""

    head: str  # today's prompt without its last part, the question and its menu
    targets: list[str]  # as the questions name them, the opponent first
    facts: list[str]  # what the first question says about the planeswalkers. Empty in plain.
    options: dict[tuple[str, str], int]  # (target, creature) -> its number on today's menu, from 1


def _numbered(texts):
    return [f'{i}. {text}' for i, text in enumerate(texts, 1)]


def _creatures(case, target):
    """Those that can attack this target, in the order of today's menu."""
    return [creature for t, creature in case.options if t == target]


def _prompt(case, *lines):
    return case.head + '\n\n' + '\n'.join(lines)


def target_prompt(case: Case) -> str:
    """The prompt that asks who to attack."""
    return _prompt(case, _WHO, *case.facts, 'Choose exactly 1.', *_numbered(case.targets))


def creatures_prompt(case: Case, target: str) -> str:
    """The prompt that asks which creatures attack this target."""
    creatures = _creatures(case, target)
    return _prompt(
        case,
        f'You decide: which creatures attack {target}.',
        f'Choose from 0 to {len(creatures)} (use [] for none).',
        *_numbered(creatures),
    )


def creature_prompt(case: Case, target: str, creature: str, decided: dict[str, bool]) -> str:
    """The prompt that asks whether one creature attacks this target.
    decided has the creatures asked about before it, and whether they attack."""
    creatures = _creatures(case, target)
    parts = (
        ('Attacking so far', [c for c in creatures if decided.get(c) is True]),
        ('Staying at home so far', [c for c in creatures if decided.get(c) is False]),
        ('Asked after this', creatures[creatures.index(creature) + 1 :]),
    )
    so_far = ' '.join(f'{text}: {", ".join(names)}.' for text, names in parts if names)
    return _prompt(
        case,
        f'You decide: does {creature} attack {target}?',
        *([so_far] if so_far else []),
        'Choose exactly 1.',
        *_numbered(('yes', 'no')),
    )


def _case(old):
    menu = old.menus['today']
    head, question = old.prompts['today'].rsplit('\n\n', 1)
    asked = question.split('\n')
    if (
        asked[0] != _ASKED
        or asked[1] != f"Choose from 0 to {old.question['hi']} (use [] for none)."
        or asked[2:] != _numbered(label for label, _ in menu)
    ):
        raise ValueError("the prompt does not end with today's question and menu")
    life = re.findall(r'\| opponent (-?\d+) life', old.prompts['today'])
    if len(life) != 1:
        raise ValueError("the prompt does not show the opponent's life once")
    read = attacks._read([label for label, _ in menu])
    them = f'your opponent ({life[0]} life)'
    options = {
        (walker[1] if walker else them, creature[1]): number
        for number, (creature, walker) in enumerate(read, 1)
    }
    # walkers first. The sort keeps the order within each group.
    order = [option for _, option in sorted(zip(read, menu), key=lambda x: x[0][1] is None)]
    case = Case(
        name=old.name,
        question=old.question,
        menus={f: list(order if f == 'order' else menu) for f in FORMATS},
        prompts={},
        creature=False,
        damage=False,
        theirs=set(),
        _own=set(),
        label=old.label,
        mode=old.mode,
        head=head,
        targets=[them, *dict.fromkeys(walker[1] for _, walker in read if walker)],
        facts=(attacks.walker_facts([label for label, _ in menu]) if old.mode == 'help' else []),
        options=options,
    )
    first = target_prompt(case) if len(case.targets) > 1 else None
    case.prompts = {
        'today': old.prompts['today'],
        'order': _prompt(case, *asked[:2], *_numbered(label for label, _ in order)),
        'target': first or creatures_prompt(case, them),
        'each': first or creature_prompt(case, them, _creatures(case, them)[0], {}),
    }
    return case


def cases() -> list[Case]:
    """Those of attacks.cases(), in its order. ValueError as there, or if a prompt is not as
    expected."""
    result = []
    for old in attacks.cases():
        try:
            result.append(_case(old))
        except ValueError as e:
            raise ValueError(f'{old.name}: {e}') from None
    return result


def ask(model, case: Case, fmt: str) -> dict:
    """Ask one decision once, with all its questions. Returns one line of the --out file,
    without sample and counts."""
    asked, lengths, last = [], [], {}

    def put(about, question):
        """Asks one question, a case of its own for formats.run. Its picks from 1, or None."""
        last.update(formats.run(model, question, fmt))
        lengths.append(len(question.prompts[fmt]))
        asked.append({'about': about, **{key: last[key] for key in _KEPT}})
        return last['picks']

    def small(about, prompt, labels, lo, hi):
        # no 'ATTACK' in q, so that only the number of picks is checked
        return put(
            about,
            formats.Case(
                name=case.name,
                question={'kind': 'pick', 'q': '', 'lo': lo, 'hi': hi},
                menus={fmt: [(label, label) for label in labels]},
                prompts={fmt: prompt},
                creature=False,
                damage=False,
                theirs=set(),
                _own=set(),
            ),
        )

    def steps():
        """The numbers on today's menu that the answers come to, or None."""
        target = case.targets[0]
        if len(case.targets) > 1:
            picks = small('target', target_prompt(case), case.targets, 1, 1)
            if picks is None:
                return None
            target = case.targets[picks[0] - 1]
        creatures = _creatures(case, target)
        if fmt == 'target':
            prompt = creatures_prompt(case, target)
            picks = small('creatures', prompt, creatures, 0, len(creatures))
            if picks is None:
                return None
            sent = [creatures[i - 1] for i in picks]
        else:
            decided = {}
            for creature in creatures:
                prompt = creature_prompt(case, target, creature, decided)
                picks = small(creature, prompt, ('yes', 'no'), 1, 1)
                if picks is None:
                    return None
                decided[creature] = picks == [1]
            sent = [creature for creature in creatures if decided[creature]]
        return sorted(case.options[target, creature] for creature in sent)

    if fmt in ('today', 'order'):
        picks = put('attack', case)
    else:
        picks = steps()
    return {
        **last,
        'case': case.name,
        'format': fmt,
        'label': case.label,
        'mode': case.mode,
        'replies': [reply for q in asked for reply in q['replies']],
        'bad': sum(q['bad'] for q in asked),
        'picks': picks,
        'command': None if picks is None else [case.menus[fmt][i - 1][1] for i in picks],
        'seconds': round(sum(q['seconds'] for q in asked), 1),
        'longest': max(lengths),
        'asked': asked,
    }


def _column(rows, today, by_name):
    """One format's cells in one mode, in the order of the report's lines. today are the rows of
    today's format in this mode."""
    share = formats._share
    # the lines that 033 has too, in its order
    old = attacks._column(rows, by_name)
    questions = sum(len(r['asked']) for r in rows)
    before = sum(len(r['asked']) for r in today)
    more = '-'
    # an unfinished run has not asked every format the same decisions
    if rows and collections.Counter(r['case'] for r in rows) == collections.Counter(
        r['case'] for r in today
    ):
        more = f'{questions - before} ({100 * (questions - before) / before:.0f}%)'

    def walker_first(label):
        return share(
            r['asked'][0]['picks'] not in (None, [1])
            for r in rows
            if r['label'] == label and r['asked'][0]['about'] == 'target'
        )

    return [
        old[0],
        str(questions),
        more,
        f'{questions / len(rows):.1f}' if rows else '-',
        old[1],
        share(r['bad'] > 0 for r in rows),
        *old[2:13],
        walker_first('take'),
        walker_first('player'),
        share(all(q['picks'] == [1] for q in r['asked']) for r in rows),
        str(max((r['longest'] for r in rows), default='-')),
        old[14],
    ]


def _table(rows, sample):
    by_name = {(c.name, c.mode): c for c in sample}
    names = [
        '',
        'Decisions',
        'Questions asked',
        'Questions more than today',
        'Questions per decision',
        'Unusable replies',
        'Decisions with an unusable reply',
        'No usable answer after three tries',
    ]
    for line, _ in attacks._LINES:
        names += [f'{line}: answers', f'{line}: cases']
    names += [
        'several: sent everything',
        'hold: sent nothing',
        'take: chose a planeswalker first',
        'player: chose a planeswalker first',
        'Picked the first option every time',
        'Longest prompt in characters',
        'Seconds per decision',
    ]
    tables = []
    for mode in attacks.MODES:
        of = {f: [r for r in rows if r['mode'] == mode and r['format'] == f] for f in FORMATS}
        table = [names] + [[f] + _column(of[f], of['today'], by_name) for f in FORMATS]
        widths = [max(map(len, column)) for column in table]
        lines = [
            '  '.join(cell.ljust(w) for cell, w in zip(line, widths)).rstrip()
            for line in zip(*table)
        ]
        tables.append('\n'.join([mode.title()] + lines))
    return '\n\n'.join(tables)


def _report(rows, finished):
    # a line of the --out file does not hold its menu, so the sample is read again
    sample = cases()
    have = collections.Counter((r['case'], r['mode'], r['format']) for r in rows)
    asked = [have[c.name, c.mode, f] for c in sample for f in FORMATS]
    parts = [_table(rows, sample)]
    # a verdict needs every decision, each as often as the others
    if finished and min(asked) == max(asked) > 0:
        parts.append(attacks._marks(rows, sample, FORMATS))
    return '\n\n'.join(parts + [attacks._CLOSING])


def report(rows: list[dict]) -> str:
    """The tables and the verdicts for the terminal."""
    return _report(rows, True)


def _passes(samples):
    """(sample number, format) for each pass, in the order they are asked."""
    for n in range(samples):
        for i in range(len(FORMATS)):
            yield n + 1, FORMATS[(n + i) % len(FORMATS)]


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
    passes = list(_passes(a.samples))
    total = len(passes) * len(sample)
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
            for n, fmt in passes:
                t0 = time.time()
                for case in sample:
                    row = {**ask(model, case, fmt), 'sample': n}
                    row['counts'] = attacks.counts(case, row)
                    formats._mark(model, row)
                    rows.append(row)
                    if out:
                        out.write(json.dumps(row) + '\n')
                        out.flush()
                print(
                    f'sample {n} of {a.samples}, {fmt}: '
                    f'{len(sample)} decisions in {time.time() - t0:.0f} s',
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
