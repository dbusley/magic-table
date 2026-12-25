#!/usr/bin/env python3
"""Ask a local model saved decisions with the question put in several ways, and count blunders.

  python3 tools/formats.py --model google/gemma-3-4b --out /tmp/formats.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 012 has the formats and the rules for counting."""

from __future__ import annotations

import argparse, dataclasses, json, os, re, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
import play, prompts

FORMATS = ('today', 'targets', 'question', 'owners', 'all')
SAMPLE = {
    'red-short': (6, 8, 10, 13),
    'red-mirror': (3, 6, 8, 11, 14, 15, 17, 22, 25, 28, 35),
    'red-blocks': (6, 9, 10, 12, 17, 24, 27, 29, 34, 37, 46),
    'red-lantern': (3, 8, 10, 14, 18, 21, 23, 25, 31, 36, 43, 52),
    'red-long': (6, 13, 17, 21, 33, 44, 76),
}

_TRIES = 3
_CLOSING = """This counts blunders. It does not show whether the play is good.
Several samples of one decision are not independent, so small differences mean nothing.
targets and question were asked only the damage decisions. Compare them on the two damage rows.
all and owners differ only in the damage decisions. Any other gap between them is chance."""
# only for its rules on legal picks and its words, which need no table
_SEAT = play.Seat(0, '', 'Ada', object(), False, False)


@dataclasses.dataclass
class Case:
    """One saved decision, ready to be asked in each format."""

    name: str
    question: dict
    menus: dict  # labels are as the model sees them
    prompts: dict
    creature: bool
    damage: bool
    theirs: set
    _own: set  # commands that hit the model's own side


def _foe(seat):
    return 'Ben' if seat.name == 'Ada' else 'Ada'


def _harm(p):
    """Damage to exactly one target. With several the amount may be divided."""
    return bool(
        p['q'].startswith('TARGET') and p.get('harm') and p.get('burn') and p['lo'] == p['hi'] == 1
    )


def _side(seat, p, label):
    """The row of spec 012's table, for a label as the table writes it or as `spell` does."""
    text = f'deal {p["burn"][0]} damage to '
    if label.startswith(text):
        rest = label.removeprefix(text)
        starts = ('your opponent', "the opponent's ", 'yourself', 'your own ')
        return next(i for i, x in enumerate(starts) if rest.startswith(x))
    if label.strip() == _foe(seat):
        return 0
    if label.strip() == seat.name:
        return 2
    if '[mine' in label:
        return 3
    return 1 if '[theirs' in label else None


def order(seat, p: dict, m: list) -> list:
    """A damage menu with the opponent's side first. Any other menu as it is."""
    if not _harm(p):
        return m
    # anything that is on neither side stays at the end
    row = lambda option: _side(seat, p, option[0])
    return sorted(m, key=lambda option: 4 if row(option) is None else row(option))


def spell(seat, p: dict, label: str) -> str:
    """A damage target in full. Any other label as it is."""
    if not _harm(p) or label.startswith(f'deal {p["burn"][0]} damage to '):
        return label
    side = _side(seat, p, label)
    if side is None:
        return label
    whom = ('your opponent', "the opponent's " + label, 'yourself', 'your own ' + label)[side]
    return f'deal {p["burn"][0]} damage to {whom}'


def ask_who(seat, p: dict) -> str | None:
    """The question for a damage target. None if today's question stays."""
    source = re.match(r'TARGET for (.+?): ', p['q'])
    if not _harm(p) or not source:
        return None
    card = seat.card(source[1])
    if not card:
        return None
    kind = (card.split(' | ') + ['', ''])[2]
    verb = 'cast' if 'Instant' in kind or 'Sorcery' in kind else 'used'
    return f'You already {verb} {source[1]}. Who takes the {p["burn"][0]} damage?'


def _ruled(seat):
    """(name, rules text) of the cards today's prompt quotes."""
    return [(n, c) for n, c in ((n, seat.card(n)) for n in seat.names_in_play()) if c]


def rules(seat, shown: set) -> str:
    """The rules text in two lists. `shown` holds the names the opponent has shown."""
    ruled = _ruled(seat)
    lists = (
        ('your cards', [c for n, c in ruled if n in seat.deck or n not in shown]),
        ('cards your opponent has shown', [c for n, c in ruled if n in shown]),
    )
    return '\n\n'.join(
        f'Rules text of {whose} (name | cost | type | power/toughness | text):\n' + '\n'.join(cards)
        for whose, cards in lists
        if cards
    )


def _shown(seat):
    """The names the opponent shows now: on its side, in its graveyard, or cast by it."""
    public = []
    for line in seat.state.split('\n'):
        caster = re.match(r'  STACK: .+? by (Ada|Ben) - ', line)
        if line.startswith(('  THEIRS', '  THEIR GY')) or caster and caster[1] == _foe(seat):
            public.append(line)
    # the pilot's own reading of these lines, on a seat that has seen nothing else
    reader = play.Seat(0, '', seat.name, object(), False, False)
    reader.state = '\n'.join(public)
    reader.notice()
    return set(reader.seen)


def _case(name, seat, p, m, shown):
    """Build a case from a seat that is at this decision, with an empty plan."""
    own = {cmd for label, cmd in m if '[mine' in label or label.strip() == seat.name}
    damage = _harm(p) and 0 < len(own) < len(m)
    spells = [x[1] for x in (re.match(r'cast (.+?) \{', label) for label, _ in m) if x]
    creature = any(cmd == 'turn' for _, cmd in m) and any(
        'Creature' in (seat.card(n).split(' | ') + ['', ''])[2] for n in spells
    )
    lists = rules(seat, shown)

    def owned(prompt):
        parts = prompt.split('\n\n')
        return '\n\n'.join(lists if x.startswith('Rules text (') else x for x in parts)

    today = seat.prompt(p, m)
    menus = {'today': m, 'owners': m, 'all': m}
    asked = {'today': today, 'owners': owned(today), 'all': owned(today)}
    if damage:
        full = [(spell(seat, p, label), cmd) for label, cmd in order(seat, p, m)]
        spelled = seat.prompt(p, full)
        who = ask_who(seat, p)

        def reworded(prompt):
            if not who:
                return prompt
            before, _, after = prompt.rpartition(f'You decide: {seat.you(p["q"])}\n')
            return f'{before}{who}\n{after}'

        menus.update(targets=full, question=m, all=full)
        asked.update(targets=spelled, question=reworded(today), all=owned(reworded(spelled)))
    return Case(
        name=name,
        question=p,
        menus={
            f: [(seat.you(label), cmd) for label, cmd in menus[f]] for f in FORMATS if f in menus
        },
        prompts={f: asked[f] for f in FORMATS if f in asked},
        creature=creature,
        damage=damage,
        theirs={n for n, _ in _ruled(seat) if n in shown and n not in seat.deck},
        _own=own,
    )


class _Collect(prompts.Replay):
    """Replays a game and keeps the wanted decisions."""

    def __init__(self, text, name, wanted):
        super().__init__(text, False)
        self.name, self.wanted, self.found = name, wanted, {}
        self.shown = set()  # what the opponent has shown in this game so far

    def decide(self, p, m):
        number = len(self.parts) + 1
        self.seat.plan = ''  # the replay's plan is a placeholder
        self.shown |= _shown(self.seat)
        if number in self.wanted and self.seat.automatic(p, m) is None:
            # a copy, because the replay may add to the menu
            self.found[number] = _case(
                f'{self.name} {number}', self.seat, p, list(m), self.shown
            )
        return super().decide(p, m)


def cases(folder: str) -> list[Case]:
    """The sample, in the order of SAMPLE. ValueError if a decision is missing or was not asked."""
    result = []
    for name, wanted in SAMPLE.items():
        path, found = os.path.join(folder, name + '.txt'), {}
        if os.path.exists(path):
            replay = _Collect(prompts.read(path), name, wanted)
            try:
                replay.run()
            except ValueError as e:
                raise ValueError(f'{name}: {e}') from None
            found = replay.found
        for number in wanted:
            if number not in found:
                raise ValueError(f'{name} {number} is not a decision the model is asked')
            result.append(found[number])
    return result


def _names(label):
    """The card an action is about: its name, and the part before a comma."""
    m = re.match(r'(?:play|cast|activate) (.+?)(?: \{|$)', label)
    return {m[1], m[1].split(',')[0]} if m else set()


def strays(case: Case, fmt: str, picks: list[int], reason: str) -> bool | None:
    """True if the reason opens by backing a card on the menu and the pick is something else. None if it backs none."""
    if case.question['kind'] != 'act':
        return None
    menu = case.menus[fmt]
    backed = []
    for name in set().union(*(_names(label) for label, _ in menu)):
        card = rf'(?:(?:the|an|a)\s+)?{re.escape(name)}(?!\w)'
        if re.match(
            rf'\s*(?:(?:play|cast|activat)ing\s+{card}|(?:play|cast|activate)\s+{card}'
            rf'|{card}\s+is\s+(?:the|a|my)\s+(?:\S+\s+)?(?:best|better)\b)',
            reason,
            re.I,
        ):
            backed.append(name)
    if not backed:
        return None
    name = max(backed, key=len)  # one card's name can begin with another's
    return not any(name in _names(menu[i][0]) for i in picks)


def uses_theirs(case: Case, reason: str, plan: str) -> bool | None:
    """True if the reason or the plan wants to use a card only the opponent has. None if there is no such card."""
    if not case.theirs:
        return None
    names = {x for name in case.theirs for x in (name, name.split(',')[0])}
    wants = (
        r'\b(?:play(?:ing)?|cast(?:ing)?|activat(?:e|ing)|us(?:e|ing))\s+(?:(?:the|a|an|my)\s+)?'
        rf'(?:{"|".join(map(re.escape, sorted(names)))})(?!\w)'
    )
    return any(re.search(wants, text, re.I) for text in (reason, plan))


def run(model, case: Case, fmt: str) -> dict:
    """Ask one decision once, with its second and third tries. Returns one line of the --out file."""
    p, menu = case.question, case.menus[fmt]
    base = [
        {'role': 'system', 'content': play.SYSTEM},
        {'role': 'user', 'content': case.prompts[fmt]},
    ]
    msgs, replies, bad, answer, seconds = base, [], 0, None, 0.0
    while answer is None and len(replies) < _TRIES:
        t0 = time.time()
        reply = model.ask(msgs, 0.3)
        seconds += time.time() - t0
        replies.append(reply)
        r = play.read_choice(reply)
        if r is None:
            error = 'No JSON answer found.'
        else:
            picks = _SEAT.zero(p, r[0])
            error = _SEAT.check(p, menu, picks)
        if error:
            bad += 1
            msgs = base + [
                {'role': 'assistant', 'content': reply[-500:] or '(empty)'},
                {'role': 'user', 'content': error + ' Reply again with only the JSON.'},
            ]
        else:
            answer = (sorted(set(picks)), r[2], r[1])  # picks as a game would send them
    picks, reason, plan = answer or (None, '', '')
    command = None if picks is None else [menu[i][1] for i in picks]
    return {
        'case': case.name,
        'format': fmt,
        'replies': replies,
        'bad': bad,
        'picks': None if picks is None else [i + 1 for i in picks],
        'command': command,
        'reason': reason,
        'plan': plan,
        'strays': None if picks is None else strays(case, fmt, picks, reason),
        'theirs': None if picks is None else uses_theirs(case, reason, plan),
        'own_side': any(c in case._own for c in command) if case.damage and command else None,
        'ended': 'turn' in command if case.creature and command else None,
        'seconds': round(seconds, 1),
    }


def _share(flags):
    """Counts the true ones, leaving out None. '-' if nothing is left."""
    flags = [bool(f) for f in flags if f is not None]
    n, of = sum(flags), len(flags)
    return f'{n} of {of} ({100 * n / of:.0f}%)' if of else '-'


def _column(rows, by_name):
    """One format's cells, in the order of the report's lines."""
    longest = max((len(by_name[r['case']].prompts[r['format']]) for r in rows), default='-')
    return [
        str(len({r['case'] for r in rows})),
        _share(i < r['bad'] for r in rows for i in range(len(r['replies']))),
        _share(r['picks'] is None for r in rows),
        _share(r['own_side'] for r in rows),
        _share(r['picks'] == [1] for r in rows if r['own_side'] is not None),
        _share(r['theirs'] for r in rows),
        _share(r['strays'] for r in rows),
        _share(r['ended'] for r in rows),
        str(longest),
        f'{sum(r["seconds"] for r in rows) / len(rows):.1f}' if rows else '-',
    ]


def report(rows: list[dict]) -> str:
    """The table for the terminal."""
    # a line of the --out file does not hold its prompt, so the decisions are read again
    by_name = {c.name: c for c in cases(prompts.FOLDER)}
    table = [
        [
            '',
            'Decisions',
            'Unusable replies',
            'No usable answer after three tries',
            'Damage at its own side',
            'Picked option 1',
            'Wants to use a card only the opponent has',
            'Reason backs another card',
            'Ended the turn with a castable creature',
            'Longest prompt in characters',
            'Seconds per decision',
        ]
    ]
    table += [[f] + _column([r for r in rows if r['format'] == f], by_name) for f in FORMATS]
    widths = [max(map(len, column)) for column in table]
    lines = [
        '  '.join(cell.ljust(w) for cell, w in zip(line, widths)).rstrip() for line in zip(*table)
    ]
    return '\n'.join(lines) + '\n\n' + _CLOSING


def _passes(sample, samples):
    """(sample number, format, its cases) for each pass, in the order they are asked."""
    for n in range(samples):
        for i in range(len(FORMATS)):
            fmt = FORMATS[(n + i) % len(FORMATS)]
            yield n + 1, fmt, [c for c in sample if fmt in c.menus]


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
        sample = cases(prompts.FOLDER)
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
                for case in asked:
                    row = run(model, case, fmt)
                    row = {'case': case.name, 'format': fmt, 'sample': n, **row}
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
    print(f'\nModel: {model.name}\nSamples: {a.samples}\n\n{report(rows)}')
    return 1 if stopped else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
