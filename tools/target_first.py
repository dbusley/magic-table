#!/usr/bin/env python3
"""Ask a local model the saved attacks of 050 as today, and with the question for the target first,
and count what it chooses.

  python3 tools/target_first.py --model google/gemma-3-12b --out /tmp/target.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 057 has the formats, and spec 050 the rules for counting and the pass marks."""

from __future__ import annotations

import argparse, collections, dataclasses, json, os, sys, time, types

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'tools'))
import attacks, formats, play, steps, walkers

FORMATS = ('today', 'target')

_ASKED_IN = {f: attacks.MODES for f in FORMATS}
_CLOSING = """This counts choices. It does not show whether more games are won.
With help, the question for the target says which planeswalker can be killed."""


@dataclasses.dataclass
class Case:
    """One saved attack in one mode."""

    steps: steps.Case  # what steps.ask needs
    new: bool  # one of the 30 of spec 050


def cases() -> list[Case]:
    """Those of walkers.cases(), in its order. ValueError as there, or if a prompt is not as
    steps expects it."""
    result = []
    for old in walkers.cases():
        try:
            result.append(Case(steps._case(old), old.new))
        except ValueError as e:
            raise ValueError(f'{old.name}: {e}') from None
    return result


class _Readable:
    """The model. A reply that stops play.read_choice with an error, such as a number without end,
    is one that cannot be used, and not the end of a run of hours."""

    def __init__(self, model):
        self.model = model

    def ask(self, messages, temp=0.3):
        reply = self.model.ask(messages, temp)
        try:
            play.read_choice(reply)
        except Exception:
            return '(a reply that cannot be read)'
        return reply


def ask(model, case: Case, fmt: str) -> dict:
    """Ask one decision once, with all its questions. Returns one line of the --out file,
    without sample."""
    row = steps.ask(_Readable(model), case.steps, fmt)
    row['new'] = case.new
    row['counts'] = walkers.counts(case.steps, row)
    # the target is chosen in the first question, so its reason and plan count
    first = row['asked'][0]
    return row | walkers._others(case.steps, row | {k: first[k] for k in ('reason', 'plan')})


def _questions(rows):
    """The table on the questions: how many, and what the first one chose."""
    names, columns = [''], [[f] for f in FORMATS]
    for new in (False, True):
        for mode, said in zip(attacks.MODES, ('plain', 'with help')):
            labels = ('take', 'player', 'win') if new else ('take', 'player')
            lines = ['questions asked', 'questions per decision']
            lines += [f'{x}: chose a planeswalker first' for x in labels]
            lines += [
                f'{x}: the right kind of target first, but nothing sent' for x in ('take', 'player')
            ]
            names += [f'{"New" if new else "Old"}, {said}, {line}' for line in lines]
            for column in columns:
                mine = [
                    r for r in rows if (r['new'], r['mode'], r['format']) == (new, mode, column[0])
                ]
                column += _numbers(mine, labels)
    return '\n'.join(['Questions'] + walkers._aligned([names] + columns))


def _numbers(rows, labels):
    """One format's cells in one mode and sample, in the order of the lines of _questions."""
    asked = sum(len(r['asked']) for r in rows)

    def first(label):
        """(line, whether a planeswalker was chosen) where the first question asked for a target."""
        return [
            (r, r['asked'][0]['picks'] not in (None, [1]))
            for r in rows
            if r['label'] == label and r['asked'][0]['about'] == 'target'
        ]

    def left(label):
        """Out of those with the right kind of target, how many then sent nothing."""
        right = [
            r
            for r, walker in first(label)
            if r['asked'][0]['picks'] is not None and walker == (label == 'take')
        ]
        return formats._share(r['command'] == [] for r in right)

    return [
        str(asked),
        f'{asked / len(rows):.1f}' if rows else '-',
        *(formats._share(walker for _, walker in first(x)) for x in labels),
        left('take'),
        left('player'),
    ]


def _report(rows, finished, sample):
    flat = [types.SimpleNamespace(**vars(c.steps), new=c.new) for c in sample]
    have = collections.Counter((r['case'], r['mode'], r['format']) for r in rows)
    asked = [have[c.name, c.mode, f] for c in flat for f in FORMATS]
    parts = [walkers._table(rows, flat, _ASKED_IN), _questions(rows)]
    # a verdict needs every decision, each as often as the others
    if finished and min(asked) == max(asked) > 0:
        parts.append(walkers._marks(rows, flat, _ASKED_IN))
    return '\n\n'.join(parts + [_CLOSING])


def report(rows: list[dict]) -> str:
    """The tables and the verdicts for the terminal."""
    # a line of the --out file does not hold its menu, so the sample is read again
    return _report(rows, True, cases())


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
    a = parser.parse_args(args)
    if a.samples < 1:
        sys.exit('--samples must be at least 1.')
    try:
        sample = cases()
    except ValueError as e:
        sys.exit(str(e))
    out = None
    if a.out:
        try:
            out = open(a.out, 'x', encoding='utf-8')
        except OSError as e:
            sys.exit(f'Cannot create {a.out}: {e.strerror}. --out needs a new file.')
    passes = list(_passes(a.samples))
    total = len(passes) * len(sample)
    rows, stopped = [], None
    try:
        model = play.Model(a.url, a.model, 16384, 3000)
        print(f'{model.name}: {total} answers to collect.', flush=True)
        try:
            for n, fmt in passes:
                t0 = time.time()
                for case in sample:
                    row = {**ask(model, case, fmt), 'sample': n}
                    if out:
                        out.write(json.dumps(row) + '\n')
                        out.flush()
                    rows.append(row)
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
            # an empty file would only be in the way of the next try
            if not os.path.getsize(a.out):
                os.remove(a.out)
    if stopped:
        print(f'\n{stopped}\nUnfinished: {len(rows)} of {total} answers.')
    # the sample as it was asked: a file may have changed in the hours since
    told = _report(rows, not stopped, sample)
    print(f'\nModel: {model.name}\nSamples: {a.samples}\n\n{told}')
    return 1 if stopped else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
