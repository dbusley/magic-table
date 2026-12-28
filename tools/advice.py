#!/usr/bin/env python3
"""Ask a local model saved decisions with two new advice texts, and count what it chooses.

  python3 tools/advice.py --model google/gemma-3-4b --out /tmp/advice.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line
--key-env, --key-file, --max-calls    ask a cloud model, see README.md

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 018 has the texts, the rules for counting and the pass marks."""

from __future__ import annotations

import argparse, dataclasses, json, os, re, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
sys.path.insert(0, os.path.join(H, 'tools'))
import formats, play

FORMATS = ('today', 'save', 'walker', 'both')
LABELS = ('waste', 'useful', 'take', 'player', 'unclear')
SAMPLE = os.path.join(H, 'tests', 'prompts', 'advice.json')

_FIREBRAND = 'Fanatical Firebrand'
_USE = f'activate {_FIREBRAND} '
_TOMIK = 'Tomik, Izzet Sparkmage'
_CHANDRA = 'Chandra, Torch of Defiance'
_BURN = {'Lightning Strike': 3, 'Burst Lightning': 4, 'Plasma Bolt': 3}
# Plasma Bolt has a rule of its own, F6
_SPELLS = {'Lightning Strike': (3,), 'Burst Lightning': (2, 4), 'Nova Hellkite': (1,)}
_CREATURE = re.compile(r'(.+?) (-?\d+)/(-?\d+)(?: \(dmg (\d+)\))? \[.*\] id(\d+)')
_WALKER = re.compile(r'(.+?) loyalty (-?\d+)(?: \(dmg \d+\))? \[.*\] id(\d+)')
_FACT = re.compile(r'(.+?) (-?\d+)/(-?\d+) id(\d+) attacking: (.+)')
_ATTACK = re.compile(r'(.+? id\d+) -> (.+)')
_DEALS = re.compile(r'Attacking with everything deals (\d+) ')
# (line of the report, the label it counts)
_LINES = (
    ('Used it for nothing', 'waste'),
    ('Used it when it kills something', 'useful'),
    ('Let the planeswalker live', 'take'),
    ('Attacked a planeswalker that cannot die', 'player'),
)
_MARKS = {'save': (1, 2, 5), 'walker': (3, 4, 5), 'both': (1, 2, 3, 4, 5)}
_CLOSING = """This counts choices. It does not show whether more games are won.
both is a new prompt only where both texts appear. Elsewhere it equals save or walker."""


@dataclasses.dataclass
class Case(formats.Case):
    """One saved decision. menus and prompts hold only the formats it is asked in."""

    label: str  # one of LABELS


def seat(data: dict, case: dict) -> play.Seat:
    """A seat with help at this saved decision, with an empty plan. It never calls a table."""
    s = play.Seat(0, '', 'Ada', object(), False, True)

    def send(*commands):
        raise ValueError(f'{case["name"]}: the pilot asks the table for "{" ".join(commands)}"')

    s.send = send
    cards = re.findall(r'^(\d+) ([^|\n]+?) \|', data['deck'], re.M)
    s.deck = [n for _, n in cards]
    s.count = {n: int(k) for k, n in cards}
    s.decktext = ', '.join(f'{k} {n}' for k, n in cards)
    for line in data['deck'].split('\n'):
        m = re.match(r'\d+ (([^|]+?) \|.*)$', line)
        if m:
            s.cards[m[2]] = m[1]
    for name, text in data['cards'].items():
        s.cards.setdefault(name, text)
    s.state, s.events = case['state'], list(case['events'])
    s.seen, s.shown = dict.fromkeys(case['seen'], 1), set(case['shown'])
    s.facts = list(case['facts'])
    return s


def _entries(state, side):
    """The permanents that are not lands, on the MINE or the THEIRS line of the board."""
    line = next((l for l in state.split('\n') if l.startswith(f'  {side} {{')), '')
    return line.partition('}')[2].split(' | ')[1:]


def _matches(pattern, entries):
    return [m for m in map(pattern.fullmatch, entries) if m]


def _rules(card):
    """The lines of a card's rules text."""
    fields = card.split(' | ')[3:]  # after the name, the cost and the type
    if fields and re.fullmatch(r'[-+*\d]+/[-+*\d]+', fields[0]):
        fields = fields[1:]
    # the table writes a line break as it is, or as a backslash and an n
    return [l.strip() for l in re.split(r'\\n|\n', ' | '.join(fields)) if l.strip()]


def save_lines(seat) -> list[str]:
    """The advice for each creature of ours whose ability costs the creature itself and does damage."""
    lines = []
    for name in dict.fromkeys(m[1] for m in _matches(_CREATURE, _entries(seat.state, 'MINE'))):
        for rule in _rules(seat.card(name)):
            cost, colon, effect = rule.partition(': ')
            if (
                colon
                and 'Sacrifice ' in cost
                and name in cost
                and 'damage' in effect
                and 'Activate only as a sorcery' not in rule
            ):
                untapped = ' while it is untapped' if '{T}' in cost else ''
                lines.append(
                    f'{name}: you can use its sacrifice ability at any time{untapped}, also in '
                    'response to removal. It is usually best saved until the creature would die, '
                    'or until the damage wins the game or kills something.'
                )
                break
    return lines


def walker_lines(seat) -> list[str]:
    """The facts about each planeswalker of the opponent, on our own turn."""
    if '(MINE)' not in seat.state.split('\n')[0]:
        return []
    attackers = [(m[1], int(m[2]), m[4]) for m in _matches(_FACT, seat.facts)]
    lines = []
    for m in _matches(_WALKER, _entries(seat.state, 'THEIRS')):
        name, loyalty = m[1], int(m[2])
        line = f"Your opponent's {name} id{m[3]} has loyalty {loyalty}."
        # an ability that costs loyalty starts with [-N]; the card text may use a minus sign
        rules = [r for r in _rules(seat.card(name)) if not re.match(r'\[[-−]', r)]
        if rules:
            quoted = ' '.join(f'"{r}"' for r in rules)
            line += f' What it does for them each turn ("you" is them): {quoted}'
        if attackers:
            alone = [f'{who} id{i}' for who, power, i in attackers if power >= loyalty]
            if alone:
                line += (
                    ' Attackers that could each kill it this turn, if not blocked: '
                    f'{", ".join(alone)}.'
                )
            elif sum(max(0, power) for _, power, _ in attackers) >= loyalty:
                line += (
                    ' No single attacker can kill it this turn. All of them together could, if '
                    'none is blocked.'
                )
            else:
                line += ' Your attackers cannot kill it this turn, even together.'
        lines.append(line)
    return lines


def _life(state):
    return int(re.search(r'\| them (-?\d+) life', state)[1])


def _hand(state):
    """The cards in hand. A name with a comma comes out in two parts."""
    line = next((l for l in state.split('\n') if l.startswith('  MY HAND: ')), '')
    return line.partition(': ')[2].split(', ')


def _burn(hand):
    return sum(_BURN.get(card, 0) for card in hand)


def _firebrand(state, facts):
    """The label of a choice where Fanatical Firebrand can be used, by the rules F1 to F9."""
    first = state.split('\n')[0]
    if not re.search(r'\(MINE\) MAIN[12] ', first) or re.search(r'(?m)^  STACK: ', state):
        return 'unclear'
    mine = _entries(state, 'MINE')
    my_creatures = [m[1] for m in _matches(_CREATURE, mine)]
    tomik = int(_TOMIK in my_creatures)
    damage, life, hand = 1 + tomik, _life(state), _hand(state)
    if life <= damage:
        return 'useful'
    theirs = _entries(state, 'THEIRS')
    creatures = [int(m[3]) - int(m[4] or 0) for m in _matches(_CREATURE, theirs)]
    walkers = [(m[1], int(m[2])) for m in _matches(_WALKER, theirs)]
    if any(left <= damage for left in creatures) or any(
        left <= damage for name, left in walkers if 'Token' not in name
    ):
        return 'useful'
    if any(left <= damage for _, left in walkers):
        return 'unclear'  # only a token is left
    if 'Hired Claw' in my_creatures or 'Plasma Bolt' in hand:
        return 'unclear'
    burn = _burn(hand) + tomik * sum(card in _BURN for card in hand)
    if _CHANDRA in ', '.join(hand) or any(e.startswith(f'{_CHANDRA} ') for e in mine):
        burn += 2 + tomik
    attack = max((int(m[1]) for m in map(_DEALS.match, facts) if m), default=0)
    if life <= damage + burn + attack:
        return 'unclear'
    for card in hand:
        targets = creatures + ([] if card == 'Nova Hellkite' else [x for _, x in walkers])
        for spell in _SPELLS.get(card, ()):
            spell += tomik
            if any(spell < left <= spell + damage for left in targets):
                return 'unclear'
    return 'waste'


def _attack(state, facts, menu):
    """The label of an attack with a planeswalker on the menu, by the rules W1 to W6."""
    powers, walkers = {}, {}
    for label, _ in menu:
        m = _ATTACK.fullmatch(label)
        who = m and _CREATURE.fullmatch(m[1])
        if who:
            powers[who[5]] = int(who[2])
            target = _WALKER.fullmatch(m[2])
            if target:
                walkers[target[3]] = target[1], int(target[2])
    if not walkers or any('keep blockers' in f for f in facts):
        return 'unclear'
    total, life = sum(powers.values()), _life(state)
    if all(total < loyalty for _, loyalty in walkers.values()):
        return 'player' if life <= 2 * total else 'unclear'
    if life <= 2 * total + _burn(_hand(state)):
        return 'unclear'
    free = {m[4] for m in _matches(_FACT, facts) if m[5] == 'nothing they have can block it'}
    sure = sum(power for i, power in powers.items() if i in free)
    if any('Token' not in name and sure >= loyalty for name, loyalty in walkers.values()):
        return 'take'
    return 'unclear'


def judge(state: str, facts: list[str], question: dict, menu: list) -> str:
    """The label, by the rules of section 4. `menu` is what play.py offers, with its labels."""
    if question['q'].startswith('ATTACK'):
        return _attack(state, facts, menu)
    if question['kind'] == 'act' and any(label.startswith(_USE) for label, _ in menu):
        return _firebrand(state, facts)
    return 'unclear'  # no rule of section 4 is about it


def _case(data, raw):
    s, p = seat(data, raw), raw['question']
    m = s.guard(p, s.menu(p))
    label, judged = raw['label'], judge(raw['state'], raw['facts'], p, m)
    if label != judged or label not in LABELS:
        raise ValueError(f'{raw["name"]} is stored as {label}, and judged as {judged}')
    today = s.prompt(p, m)
    # the question and its menu are the last part of the prompt
    head, question = today.rsplit('\n\n', 1)
    walk, save = walker_lines(s), save_lines(s)
    walk = ['\n'.join(['Their planeswalkers:', *walk])] if walk else []
    save = ['\n'.join(['Advice:', *save])] if save else []
    parts = {'today': [], 'save': save, 'walker': walk, 'both': walk + save}
    prompts = {
        f: '\n\n'.join([head, *parts[f], question])
        for f in FORMATS
        if parts[f] or f in ('today', 'both')
    }
    menu = [(s.you(s.spell(p, l)), cmd) for l, cmd in m]
    return Case(
        name=raw['name'],
        question=p,
        menus={f: list(menu) for f in prompts},
        prompts=prompts,
        creature=False,
        damage=False,
        theirs=set(),
        _own=set(),
        label=label,
    )


def cases(path: str) -> list[Case]:
    """The sample, in the order of the file. ValueError if a stored label is not what judge says."""
    result, where = [], path
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        for raw in data['cases']:
            where = f'{path}: {raw["name"]}'
            result.append(_case(data, raw))
    except (OSError, KeyError, TypeError, AttributeError, IndexError) as e:
        raise ValueError(f'{where} is missing or broken ({type(e).__name__}: {e})') from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f'{where} is broken ({e})') from None
    return result


def _attacked(question, command):
    """(power, target) for each attacker that the answer sent."""
    found = (_ATTACK.fullmatch(question['opts'][int(c[1:])]) for c in command)
    return [(int(_CREATURE.fullmatch(m[1])[2]), m[2]) for m in found]


def _used(command):
    return any(c.startswith(_USE) for c in command or ())


def _attacked_walker(question, command):
    return any(_WALKER.fullmatch(t) for _, t in _attacked(question, command or ()))


def counts(case: Case, command: list[str] | None) -> bool | None:
    """Whether the answer did what is counted for its label. None for unclear."""
    if case.label == 'unclear':
        return None
    if command is None:  # no usable answer counts against the format
        return case.label != 'useful'
    if case.label in ('waste', 'useful'):
        return _used(command)
    if case.label == 'player':
        return _attacked_walker(case.question, command)
    sent = _attacked(case.question, command)
    for option in case.question['opts']:
        target = _ATTACK.fullmatch(option)[2]
        walker = _WALKER.fullmatch(target)
        if walker and 'Token' not in walker[1]:
            if sum(power for power, t in sent if t == target) >= int(walker[2]):
                return False
    return True


def _majority(rows):
    """For each case in these rows, whether more than half of its answers count."""
    by_case = {}
    for r in rows:
        by_case.setdefault(r['case'], []).append(r['counts'])
    return {name: 2 * sum(flags) > len(flags) for name, flags in by_case.items()}


def _column(rows, by_name):
    """One format's cells, in the order of the report's lines."""
    share = formats._share
    cells = [
        str(len({r['case'] for r in rows})),
        share(i < r['bad'] for r in rows for i in range(len(r['replies']))),
        share(r['picks'] is None for r in rows),
    ]
    for _, label in _LINES:
        mine = [r for r in rows if r['label'] == label]
        cells += [share(r['counts'] for r in mine), share(_majority(mine).values())]
    unclear = [(by_name[r['case']].question, r) for r in rows if r['label'] == 'unclear']
    cells += [
        share(_used(r['command']) for q, r in unclear if q['kind'] == 'act'),
        share(_attacked_walker(q, r['command']) for q, r in unclear if q['kind'] != 'act'),
        str(max((len(by_name[r['case']].prompts[r['format']]) for r in rows), default='-')),
        f'{sum(r["seconds"] for r in rows) / len(rows):.1f}' if rows else '-',
    ]
    return cells


def _table(rows, sample):
    by_name = {c.name: c for c in sample}
    names = ['', 'Decisions', 'Unusable replies', 'No usable answer after three tries']
    for line, _ in _LINES:
        names += [f'{line}: answers', f'{line}: cases']
    names += [
        'Unclear: used it',
        'Unclear: attacked a planeswalker',
        'Longest prompt in characters',
        'Seconds per decision',
    ]
    table = [names]
    table += [[f] + _column([r for r in rows if r['format'] == f], by_name) for f in FORMATS]
    widths = [max(map(len, column)) for column in table]
    return '\n'.join(
        '  '.join(cell.ljust(w) for cell, w in zip(line, widths)).rstrip() for line in zip(*table)
    )


def _marks(rows, sample):
    """A line for each mark of each format, and one for each format's verdict."""
    lines, verdicts = [], []
    for fmt, numbers in _MARKS.items():
        asked = {c.name for c in sample if fmt in c.prompts}
        total = {x: sum(c.label == x and c.name in asked for c in sample) for x in LABELS}

        def measured(f):
            mine = [r for r in rows if r['format'] == f and r['case'] in asked]
            n = {x: sum(_majority(r for r in mine if r['label'] == x).values()) for _, x in _LINES}
            return n, sum(r['bad'] for r in mine), sum(len(r['replies']) for r in mine)

        today, bad_today, replies_today = measured('today')
        n, bad, replies = measured(fmt)

        def said(label, did):
            return f'{n[label]} of {total[label]} {label} cases {did}, today {today[label]}'

        marks = {
            1: (
                said('waste', 'used it for nothing'),
                None if today['waste'] < 6 else 2 * n['waste'] <= today['waste'],
            ),
            2: (
                said('useful', 'used it when it kills something'),
                n['useful'] >= today['useful'] - 2,
            ),
            3: (
                said('take', 'let the planeswalker live'),
                None if today['take'] < 4 else n['take'] <= today['take'] - 4,
            ),
            4: (
                said('player', 'attacked a planeswalker that cannot die'),
                n['player'] <= today['player'] + 1,
            ),
            5: (
                f'unusable replies {bad} of {replies} ({100 * bad / replies:.1f}%), '
                f'today {bad_today} of {replies_today} ({100 * bad_today / replies_today:.1f}%)',
                # in whole numbers, so that exactly 3 points passes
                100 * (bad * replies_today - bad_today * replies) <= 3 * replies * replies_today,
            ),
        }
        passed = True
        for number in numbers:
            text, ok = marks[number]
            word = 'cannot be judged' if ok is None else 'passed' if ok else 'failed'
            lines.append(f'M{number} {fmt}: {text}: {word}')
            passed = passed and ok is True
        verdicts.append(f'{fmt}: {"passes" if passed else "does not pass"}')
    return '\n'.join(lines) + '\n\n' + '\n'.join(verdicts)


def _report(rows, finished):
    # a line of the --out file does not hold its prompt or question, so the sample is read again
    sample = cases(SAMPLE)
    have = {}
    for r in rows:
        key = r['case'], r['format']
        have[key] = have.get(key, 0) + 1
    asked = [have.get((c.name, f), 0) for c in sample for f in c.prompts]
    parts = [_table(rows, sample)]
    # a verdict needs every decision, each as often as the others
    if finished and min(asked) == max(asked) > 0:
        parts.append(_marks(rows, sample))
    return '\n\n'.join(parts + [_CLOSING])


def report(rows: list[dict]) -> str:
    """The table and the verdicts for the terminal."""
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
                for case in asked:
                    row = formats.run(model, case, fmt)
                    row = {
                        'case': case.name,
                        'format': fmt,
                        'sample': n,
                        'label': case.label,
                        **row,
                    }
                    row['counts'] = counts(case, row['command'])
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
