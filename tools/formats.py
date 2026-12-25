#!/usr/bin/env python3
"""Ask a local model saved decisions in several answer formats, and count replies that contradict themselves.

  python3 tools/formats.py --model google/gemma-3-4b --out /tmp/formats.jsonl

--model NAME    part of the model's name (default: the loaded model)
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer
--samples N     how often each decision is asked in each format (default 5)
--out FILE      a new file for every reply, one JSON object on each line

Load the model with 16,384 tokens of context first. Do not run this next to a benchmark: both would
share the model, and both would report wrong times. No game is played and nothing is saved to
benchmarks/. Spec 009 has the formats and the rules for counting."""

from __future__ import annotations

import argparse, dataclasses, json, os, re, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
import play, prompts

FORMATS = ('today', 'named', 'targets', 'words')
SAMPLE = {
    'red-short': (6, 8, 10, 13),
    'red-mirror': (3, 6, 8, 11, 14, 15, 17, 22, 25, 28, 35),
    'red-blocks': (6, 9, 10, 12, 17, 24, 27, 29, 34, 37, 46),
    'red-lantern': (3, 8, 10, 14, 18, 21, 23, 25, 31, 36, 43, 52),
    'red-long': (6, 13, 17, 21, 33, 44, 76),
}

_TRIES = 3
_JSON = 'Reply with only this JSON:'
_NAMED = (
    _JSON
    + """
{"reason": "under 30 words", "move": ["the text of your choice"], "choice": [number], "plan": "under 25 words, what you intend next"}
"move" is a list with the text of each choice, copied from the menu. "choice" is a list of their numbers, in the same order. The menu starts at 1. Use [] for both only when the question allows choosing zero."""
)
_CLOSING = """This measures whether answers are consistent, not whether the play is good.
Several samples of one decision are not independent, so small differences mean nothing.
named and targets differ only in the damage decisions. Any other gap between them is chance.
words was asked only the damage decisions. Compare it only on the two damage rows."""
# only for its rules on legal picks, which need no table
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
    _own: set  # commands that hit the model's own side


def _case(name, seat, p, m):
    """Build a case from a seat that is at this decision, with an empty plan."""
    own = {cmd for label, cmd in m if '[mine' in label or label.strip() == seat.name}
    damage = bool(
        p['q'].startswith('TARGET') and p.get('harm') and p.get('burn') and 0 < len(own) < len(m)
    )
    spells = [x[1] for x in (re.match(r'cast (.+?) \{', label) for label, _ in m) if x]
    creature = any(cmd == 'turn' for _, cmd in m) and any(
        'Creature' in (seat.card(n).split(' | ') + ['', ''])[2] for n in spells
    )
    menus = {'today': m, 'named': m, 'targets': m}
    if damage:
        rows = []
        for label, cmd in m:
            player = '[' not in label
            if cmd in own:
                rank, whom = (2, 'yourself') if player else (3, 'your own ' + label)
            else:
                rank, whom = (0, 'your opponent') if player else (1, "the opponent's " + label)
            rows.append((rank, (f'deal {p["burn"][0]} damage to {whom}', cmd)))
        menus['words'] = [option for _, option in rows]
        menus['targets'] = [option for _, option in sorted(rows, key=lambda r: r[0])]
    return Case(
        name=name,
        question=p,
        menus={f: [(seat.you(label), cmd) for label, cmd in x] for f, x in menus.items()},
        prompts={f: seat.prompt(p, x) for f, x in menus.items()},
        creature=creature,
        damage=damage,
        _own=own,
    )


class _Collect(prompts.Replay):
    """Replays a game and keeps the wanted decisions."""

    def __init__(self, text, name, wanted):
        super().__init__(text, False)
        self.name, self.wanted, self.found = name, wanted, {}

    def decide(self, p, m):
        number = len(self.parts) + 1
        self.seat.plan = ''  # the replay's plan is a placeholder
        if number in self.wanted and self.seat.automatic(p, m) is None:
            # a copy, because the replay may add to the menu
            self.found[number] = _case(f'{self.name} {number}', self.seat, p, list(m))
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


def system(fmt: str) -> str:
    """The system message for a format."""
    return play.SYSTEM if fmt == 'today' else play.SYSTEM.partition(_JSON)[0] + _NAMED


def read_named(text: str) -> tuple[list[int], list[str], str] | None:
    """Numbers, moves and reason from a reply in any format but today. None if there is no answer."""
    text = re.sub(r'(?s)<think>.*?(</think>|$)', '', text)
    listed = lambda x: [x] if isinstance(x, (int, float, str)) else x
    for start in reversed([m.start() for m in re.finditer(r'\{', text)]):
        try:
            d = json.JSONDecoder().raw_decode(text, start)[0]
            numbers = [int(x) for x in listed(d.get('choice'))]
        except (TypeError, ValueError, OverflowError, RecursionError):
            continue
        moves = listed(d.get('move'))
        if not isinstance(moves, list) or not all(isinstance(x, (int, float, str)) for x in moves):
            moves = []
        return numbers, [play.clean(str(x)) for x in moves], play.clean(d.get('reason'))
    return None


def _words(text):
    """What is compared of a move or a label."""
    text = re.sub(r'^\s*\d+[.):]\s*', '', text.lower())
    text = re.sub(r'\bid\d+\b', ' ', text)
    return {w for w in (x.strip("'") for x in re.findall(r"(?:[^\W_]|')+", text)) if w}


def agrees(case: Case, fmt: str, picks: list[int], moves: list[str]) -> bool:
    """Do the moves name the options with these numbers? Picks count from 0."""
    if len(picks) != len(moves):
        return False
    options = [_words(label) for label, _ in case.menus[fmt]]
    for pick, move in zip(picks, moves):
        w = _words(move)
        if not w:
            return False
        named = [i for i, o in enumerate(options) if o == w]
        named = named or [i for i, o in enumerate(options) if w <= o or o <= w]
        if pick not in named:
            return False
    return True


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


def run(model, case: Case, fmt: str) -> dict:
    """Ask one decision once, with its second and third tries. Returns one line of the --out file."""
    p, menu = case.question, case.menus[fmt]
    base = [
        {'role': 'system', 'content': system(fmt)},
        {'role': 'user', 'content': case.prompts[fmt]},
    ]
    msgs, replies, bad, differ, answer, seconds = base, [], 0, 0, None, 0.0
    while len(replies) < _TRIES:
        t0 = time.time()
        reply = model.ask(msgs, 0.3)
        seconds += time.time() - t0
        replies.append(reply)
        if fmt == 'today':
            r = play.read_choice(reply)
            r = r and (r[0], [], r[2])
        else:
            r = read_named(reply)
        if r is None:
            error = 'No JSON answer found.'
        else:
            picks, moves, reason = _SEAT.zero(p, r[0]), r[1], r[2]
            error = _SEAT.check(p, menu, picks)
        if error:
            bad += 1
        else:
            answer = (sorted(set(picks)), reason)  # as a game would send them
            if fmt == 'today' or agrees(case, fmt, picks, moves):
                break
            differ += 1
            wrote = '; '.join(moves) or 'nothing'
            stands = '; '.join(menu[i][0] for i in picks) or 'nothing'
            error = (
                f'Your move and your number do not match. You wrote "{wrote}", '
                f'but your number stands for "{stands}".'
            )
        msgs = base + [
            {'role': 'assistant', 'content': reply[-500:] or '(empty)'},
            {'role': 'user', 'content': error + ' Reply again with only the JSON.'},
        ]
    picks, reason = answer or (None, '')
    command = None if picks is None else [menu[i][1] for i in picks]
    return {
        'case': case.name,
        'format': fmt,
        'replies': replies,
        'bad': bad,
        'differ': None if fmt == 'today' else differ,
        'picks': None if picks is None else [i + 1 for i in picks],
        'command': command,
        'reason': reason,
        'strays': None if picks is None else strays(case, fmt, picks, reason),
        'own_side': any(c in case._own for c in command) if case.damage and command else None,
        'ended': 'turn' in command if case.creature and command else None,
        'seconds': round(seconds, 1),
    }


def _share(flags):
    """Counts the true ones, leaving out None. '-' if nothing is left."""
    flags = [bool(f) for f in flags if f is not None]
    n, of = sum(flags), len(flags)
    return f'{n} of {of} ({100 * n / of:.0f}%)' if of else '-'


def _column(rows):
    """One format's cells, in the order of the report's lines."""
    # without a usable reply there is no name or number to compare
    named = [r for r in rows if r['differ'] is not None and r['picks'] is not None]
    return [
        str(len({r['case'] for r in rows})),
        _share(i < r['bad'] for r in rows for i in range(len(r['replies']))),
        _share(r['picks'] is None for r in rows),
        _share(r['differ'] > 0 for r in named),
        # a reply that agrees is the last one, so then not every usable reply differs
        _share(r['differ'] == len(r['replies']) - r['bad'] for r in named),
        _share(r['strays'] for r in rows),
        _share(r['own_side'] for r in rows),
        _share(r['picks'] == [1] for r in rows if r['own_side'] is not None),
        _share(r['ended'] for r in rows),
        f'{sum(r["seconds"] for r in rows) / len(rows):.1f}' if rows else '-',
    ]


def report(rows: list[dict]) -> str:
    """The table for the terminal."""
    table = [
        [
            '',
            'Decisions',
            'Unusable replies',
            'No usable answer after three tries',
            'Name and number differ, first usable reply',
            'Name and number still differ at the end',
            'Reason backs another card',
            'Damage at its own side',
            'Picked option 1',
            'Ended the turn with a castable creature',
            'Seconds per decision',
        ]
    ]
    table += [[f] + _column([r for r in rows if r['format'] == f]) for f in FORMATS]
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
