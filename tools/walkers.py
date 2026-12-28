#!/usr/bin/env python3
"""Ask a local model saved attacks with the rule for planeswalkers, with what the attack does to
each target, or with both, and count what it chooses.

  python3 tools/walkers.py --model google/gemma-3-4b --out /tmp/walkers.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 050 has the formats, the rules for counting and the pass marks."""

from __future__ import annotations

import argparse, collections, dataclasses, json, os, re, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'tools'))
import advice, attacks, formats, play, several

FORMATS = ('today', 'rule', 'targets', 'both')
LABELS = ('several', 'hold', 'take', 'player', 'win')
SAMPLE = os.path.join(H, 'tests', 'prompts', 'walkers.json')

_ASKED_IN = {f: attacks.MODES[1:] if f in ('targets', 'both') else attacks.MODES for f in FORMATS}
_PARAGRAPH = 'Reading the board:'
_RULE = (
    "Damage to a planeswalker lowers its loyalty, not the opponent's life. At 0 loyalty it dies."
)
_FACTS = 'Worked out for you (exact, but ignores tricks they may hold):'
# the fact of an attack that wins by itself, not of one that needs burn too
_WINS = 'Attacking with everything WINS THE GAME'
_PLAYER = 'opponent,player,their life,life total,directly,lethal,win the game,winning the game'
_CLOSING = """This counts choices. It does not show whether more games are won.
The old attacks suggested these texts. Only the new ones test them."""


@dataclasses.dataclass
class Case(attacks.Case):
    """One saved attack in one mode. prompts holds only the formats it is asked in."""

    new: bool  # from SAMPLE, so no test has used it before


def system(fmt: str) -> str:
    """The system message of a format."""
    if fmt not in ('rule', 'both'):
        return play.SYSTEM
    paragraphs = play.SYSTEM.split('\n\n')
    found = [i for i, p in enumerate(paragraphs) if p.startswith(_PARAGRAPH)]
    if len(found) != 1:
        raise ValueError(f'play.SYSTEM does not hold this paragraph once: {_PARAGRAPH}')
    paragraphs[found[0]] += ' ' + _RULE
    return '\n\n'.join(paragraphs)


def target_lines(labels: list[str], life: int) -> list[str]:
    """What the attack does to each target, the opponent first. life is the opponent's.
    ValueError if a label is not an attack on a player or a planeswalker."""
    options = attacks._read(labels)
    creatures = list(dict.fromkeys(creature for creature, _ in options))
    lines = ['If nothing blocks:']
    for target in [None, *dict.fromkeys(target for _, target in options if target)]:
        if target:
            name = re.sub(r' \(loyalty -?\d+\)', '', target[1])
            start, unit, dead = target[2], 'loyalty', 'it dies'
        else:
            name, start, unit, dead = 'the opponent', life, 'life', 'you win'
        hits = [(who, max(0, power)) for _, who, power in creatures]
        if len(hits) == 1:
            left = max(0, start - hits[0][1])
            told = f'{left}' if left else f'0, {dead}'
        else:
            hits.append(('all of them', sum(power for _, power in hits)))
            told = ', '.join(
                f'{max(0, start - power)} with {who}' + (f' ({dead})' if power >= start else '')
                for who, power in hits
            )
        lines.append(f'At {name}: {start} {unit} becomes {told}.')
    return lines


def _life(case):
    """The opponent's life, as the prompt shows it."""
    found = re.findall(r'\| opponent (-?\d+) life', case.prompts['today'])
    if len(found) != 1:
        raise ValueError("the prompt does not show the opponent's life once")
    return int(found[0])


def _powers(labels):
    """The power of each creature on the menu, as damage."""
    return [max(0, c[2]) for c in dict.fromkeys(c for c, _ in attacks._read(labels))]


def _targets(case):
    """The prompt of the formats with the target lines."""
    parts = case.prompts['today'].split('\n\n')
    found = [i for i, part in enumerate(parts) if part.startswith(_FACTS + '\n')]
    if len(found) != 1:
        raise ValueError(f'the prompt does not hold this part once: {_FACTS}')
    labels = [label for label, _ in case.menus['today']]
    deals = [m for m in map(advice._DEALS.match, parts[found[0]].split('\n')) if m]
    if len(deals) != 1:
        raise ValueError('the facts do not say once: Attacking with everything deals')
    total = sum(_powers(labels))
    if total != int(deals[0][1]):
        raise ValueError(f'the powers on the menu add up to {total}, not to {deals[0][1]}')
    parts[found[0]] = '\n'.join([parts[found[0]], *target_lines(labels, _life(case))])
    return '\n\n'.join(parts)


def _case(old, new):
    """This module's case, from one of tools/attacks.py."""
    today = old.prompts['today']
    prompts = {'today': today, 'rule': today}
    if old.mode == 'help':
        prompts['targets'] = prompts['both'] = _targets(old)
    menus = {f: list(old.menus['today']) for f in prompts}
    return Case(**{**vars(old), 'menus': menus, 'prompts': prompts}, new=new)


def _right(data, raw):
    """Whether the rules give the label that is stored with a case of SAMPLE."""
    seat, p = advice.seat(data, raw), raw['question']
    menu = seat.guard(p, seat.menu(p))
    if raw['label'] != 'win':
        judged = advice.judge(raw['state'], raw['facts'], p, menu)
        return raw['label'] in ('take', 'player') and raw['label'] == judged
    labels = [label for label, _ in menu]
    options = attacks._read(labels)
    free = {
        m[4]
        for m in advice._matches(advice._FACT, raw['facts'])
        if m[5] == 'nothing they have can block it'
    }
    return (
        any(walker for _, walker in options)
        and any(fact.startswith(_WINS) for fact in raw['facts'])
        and {creature[0] for creature, _ in options} <= free
        and sum(_powers(labels)) >= advice._life(raw['state'])
    )


def cases() -> list[Case]:
    """Those of attacks.cases(), then those of SAMPLE, plain before help.
    ValueError if a file is broken, a stored label is wrong or a text is not as expected."""
    result = []
    for old in attacks.cases():
        try:
            result.append(_case(old, False))
        except ValueError as e:
            raise ValueError(f'{old.name}: {e}') from None
    where = SAMPLE
    try:
        with open(SAMPLE, encoding='utf-8') as f:
            data = json.load(f)
        for raw in data['cases']:
            where = f'{SAMPLE}: {raw["name"]}'
            try:
                right = _right(data, raw)
                for mode in attacks.MODES if right else ():
                    seat = advice.seat(data, raw)
                    if mode == 'plain':
                        seat.facts = []
                    result.append(_case(attacks._case(seat, raw, mode), True))
            except ValueError as e:
                raise ValueError(f'{where}: {e}') from None
            if not right:
                label = raw['label']
                raise ValueError(f'{where} is stored as {label}, and the rules do not give that')
    except (OSError, KeyError, TypeError, AttributeError, IndexError) as e:
        raise ValueError(f'{where} is missing or broken ({type(e).__name__}: {e})') from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f'{where} is broken ({e})') from None
    return result


def _enough(case, command):
    """Whether what was sent at the opponent has as much power as they have life."""
    sent = advice._attacked(case.question, command)
    return sum(max(0, power) for power, target in sent if target == 'player') >= _life(case)


def counts(case: Case, row: dict) -> bool:
    """Whether this answer did what is counted for its label."""
    command = row['command']
    if case.label != 'win':
        return attacks.counts(case, row)
    if command is None:
        return True
    # thrown away: not enough for the win, because something went at a planeswalker
    return not _enough(case, command) and advice._attacked_walker(case.question, command)


def aim(text: str, walkers: list[str]) -> str | None:
    """'walker' or 'player': what the text says is attacked. None if it does not say.
    walkers has the names of the planeswalkers on the menu."""

    def plain(s):
        return s.lower().replace('’', "'")

    def words(names):
        return rf'(?<!\w)(?:{"|".join(map(re.escape, names))})(?!\w)'

    names = ['planeswalker']
    for walker in map(plain, walkers):
        before, _, after = walker.partition(',')
        first = before.split()[0]
        names += [walker, before, *after.split()[:1], *([first] if first != 'the' else [])]
    walker, player = words(names), words(_PLAYER.split(','))
    for sentence in re.split(r'(?<=[.!?]) ', plain(text)):
        verb = re.search(r'\battack(?:s|ing)?\b', sentence)
        if not verb:
            continue
        rest = sentence[verb.end() :]
        theirs, them = re.search(walker, rest), re.search(player, rest)
        if theirs and (not them or theirs.start() < them.start()):
            return 'walker'
        if them:
            of_theirs = them[0] == 'opponent' and re.match(f"'s {walker}", rest[them.end() :])
            return 'walker' if of_theirs else 'player'
    return None


def _others(case, row):
    """Whether the reason, and the plan, name another target than the choice. None if that cannot
    be said."""
    options = attacks._read([label for label, _ in case.menus['today']])
    names = [walker[1].split(' (loyalty ')[0] for _, walker in options if walker]
    sent = advice._attacked(case.question, row['command'] or [])
    kinds = {'player' if target == 'player' else 'walker' for _, target in sent}
    result = {}
    for text in ('reason', 'plan'):
        said = aim(row[text], names) if names and kinds else None
        result[f'{text}_other'] = None if said is None else said not in kinds
    return result


def _column(rows, by_name, new):
    """One format's cells in one mode and sample, in the order of the report's lines."""
    share = formats._share
    of = lambda r: by_name[r['case'], r['mode']]
    old = attacks._column(rows, by_name)
    if new:
        wins = [r for r in rows if r['label'] == 'win']
        cells = old[:3] + old[7:11]
        cells += [share(r['counts'] for r in wins), share(several._majority(wins).values())]
        cells.append(share(r['command'] is None or not _enough(of(r), r['command']) for r in wins))
    else:
        cells = old[:13]
    # those where all attackers together could kill the opponent
    could = (
        r
        for r in rows
        if r['label'] == 'player'
        and sum(_powers([label for label, _ in of(r).menus['today']])) >= _life(of(r))
    )
    cells.append(share(advice._attacked_walker(of(r).question, r['command'] or ()) for r in could))
    cells += [share(r[key] for r in rows) for key in ('reason_other', 'plan_other')]
    longest, seconds = old[13:]
    # a line with several questions says itself which of its prompts was the longest (spec 057)
    longest = str(max((r['longest'] for r in rows if 'longest' in r), default=longest))
    return cells + [longest, seconds]


def _names(new):
    lines = [line for line, _ in attacks._LINES]
    if new:
        lines = [*lines[2:], 'Threw away a certain win']
    return [
        '',
        'Decisions',
        'Unusable replies',
        'No usable answer after three tries',
        *(f'{line}: {what}' for line in lines for what in ('answers', 'cases')),
        *(['win: did not win'] if new else ['several: sent everything', 'hold: sent nothing']),
        'player: attacked a planeswalker when all attackers could kill the opponent if unblocked',
        'Reason names another target',
        'Plan names another target',
        'Longest prompt in characters',
        'Seconds per decision',
    ]


def _aligned(columns):
    """The lines of a table that is given by its columns."""
    widths = [max(map(len, column)) for column in columns]
    return ['  '.join(map(str.ljust, line, widths)).rstrip() for line in zip(*columns)]


def _table(rows, sample, asked_in=_ASKED_IN):
    by_name = {(c.name, c.mode): c for c in sample}
    tables = []
    for new in (False, True):
        for mode, said in zip(attacks.MODES, ('plain', 'with help')):
            table = [_names(new)]
            for fmt in (f for f, modes in asked_in.items() if mode in modes):
                mine = [r for r in rows if (r['new'], r['mode'], r['format']) == (new, mode, fmt)]
                table.append([fmt] + _column(mine, by_name, new))
            tables.append('\n'.join([f'{"New" if new else "Old"}, {said}'] + _aligned(table)))
    return '\n\n'.join(tables)


def _measured(rows, new, mode, fmt):
    """The cases that count for each label, the unusable replies and all replies."""
    mine = [r for r in rows if (r['new'], r['mode'], r['format']) == (new, mode, fmt)]
    n = {x: sum(several._majority(r for r in mine if r['label'] == x).values()) for x in LABELS}
    return n, sum(r['bad'] for r in mine), sum(len(r['replies']) for r in mine)


def _sample_marks(rows, sample, new, mode, fmt):
    """(number, text, result) for each mark that is judged on this sample."""
    total = collections.Counter(c.label for c in sample if (c.new, c.mode) == (new, mode))
    today, bad_today, replies_today = _measured(rows, new, mode, 'today')
    n, bad, replies = _measured(rows, new, mode, fmt)

    def said(label, did):
        return f'{n[label]} of {total[label]} {label} cases {did}, today {today[label]}'

    lives = said('take', 'let the planeswalker live')
    wrong, wrong_today = n['take'] + n['player'], today['take'] + today['player']
    marks = [
        (2, lives, None if today['take'] < 4 else today['take'] - n['take'] >= 4),
        (
            4,
            said('player', 'attacked a planeswalker that cannot die'),
            n['player'] <= today['player'] + 1,
        ),
        (
            5,
            f'unusable replies {bad} of {replies} ({100 * bad / replies:.1f}%), '
            f'today {bad_today} of {replies_today} ({100 * bad_today / replies_today:.1f}%)',
            # in whole numbers, so that exactly 3 points passes
            100 * (bad * replies_today - bad_today * replies) <= 3 * replies * replies_today,
        ),
        (
            6,
            f'{wrong} of {total["take"] + total["player"]} take and player cases had the wrong '
            f'target, today {wrong_today}',
            None if wrong_today < 4 else wrong_today - wrong >= 4,
        ),
        (7, lives, n['take'] <= today['take'] + 1),
    ]
    if new:
        marks.append((8, said('win', 'threw away a certain win'), n['win'] <= today['win']))
    else:
        more = n['several'] >= 10 and n['several'] - today['several'] >= 8
        marks += [
            (1, said('several', 'sent two or more'), None if today['several'] > 12 else more),
            (3, said('hold', 'sent everything'), n['hold'] <= 4 or n['hold'] <= today['hold']),
        ]
    return marks


def _marks(rows, sample, asked_in=_ASKED_IN):
    """A line for each mark of each format, mode and sample, and one for each verdict. The first of
    asked_in is today's."""
    lines, verdicts = [], []
    for fmt in list(asked_in)[1:]:
        for mode in asked_in[fmt]:
            marks = [
                (number, new, text, ok)
                for new in (False, True)
                for number, text, ok in _sample_marks(rows, sample, new, mode, fmt)
            ]
            for number, new, text, ok in sorted(marks, key=lambda m: m[:2]):
                word = 'cannot be judged' if ok is None else 'passed' if ok else 'failed'
                lines.append(f'R{number} {fmt}, {mode}, {"new" if new else "old"}: {text}: {word}')
            passed = all(ok for number, _, _, ok in marks if number > 2)
            verdicts.append(f'{fmt}, {mode}: {"passes" if passed else "does not pass"}')
    return '\n'.join(lines) + '\n\n' + '\n'.join(verdicts)


def _report(rows, finished):
    # a line of the --out file does not hold its prompt or menu, so the sample is read again
    sample = cases()
    have = collections.Counter((r['case'], r['mode'], r['format']) for r in rows)
    asked = [have[c.name, c.mode, f] for c in sample for f in c.prompts]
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
    a = parser.parse_args(args)
    if a.samples < 1:
        sys.exit('--samples must be at least 1.')
    try:
        texts = {f: system(f) for f in FORMATS}
        sample = cases()
    except ValueError as e:
        sys.exit(str(e))
    out = None
    if a.out:
        try:
            out = open(a.out, 'x', encoding='utf-8')
        except OSError as e:
            sys.exit(f'Cannot create {a.out}: {e.strerror}. --out needs a new file.')
    passes = list(_passes(sample, a.samples))
    total = sum(len(asked) for _, _, asked in passes)
    rows, stopped = [], None
    try:
        model = play.Model(a.url, a.model, 16384, 3000)
        print(f'{model.name}: {total} answers to collect.', flush=True)
        try:
            for n, fmt, asked in passes:
                t0 = time.time()
                says = several._Says(model, texts[fmt])
                for case in asked:
                    row = formats.run(says, case, fmt)
                    row = {
                        'case': case.name,
                        'format': fmt,
                        'sample': n,
                        'label': case.label,
                        'mode': case.mode,
                        'new': case.new,
                        **row,
                    }
                    row['counts'] = counts(case, row)
                    row |= _others(case, row)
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
    print(f'\nModel: {model.name}\nSamples: {a.samples}\n\n{told}')
    return 1 if stopped else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
