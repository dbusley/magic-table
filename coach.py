#!/usr/bin/env python3
"""A model says which move it would make in a person's seat, and why (spec 065).

python3 coach.py load   find a model, load it, and say how it did as a pilot
python3 coach.py ask    advice on one question

Each reads one line of JSON from stdin and prints one line of JSON. It ends when stdin closes.
It has no way to reach a table."""

from __future__ import annotations

import json, os, re, signal, sys, threading, unicodedata
import bench, pilot, play

_COACH = """A person plays this seat, and you are their coach. Choose the move you would make and tell them why.

Reply with only this JSON:
{"reason": "one or two short sentences to the person, naming the cards that matter", "choice": [number]}
"choice" is a list of numbers from the menu, which starts at 1. Use [] only when the question allows choosing zero."""
SYSTEM = play.SYSTEM.split('Reply with only this JSON:')[0] + _COACH

_PRINTED = ('play', 'cast', 'activate')  # of a priority question's choices, as taps are on no menu
_NOTHING = 'There is nothing to advise on.'
_NO_MATH = 'There is no combat math for this question.'
_UNREADABLE = 'The question could not be read.'
_NO_MODEL = 'No local model found.'
_NO_ANSWER = 'The model gave no usable answer.'


# ---------- the question, as the table prints it ----------
def _desc(c):
    """A card as a choice or on the battlefield."""
    b = c.get('name', '')
    if c.get('creature'):
        b += f" {c.get('power', 0)}/{c.get('toughness', 0)}"
        if c.get('damage', 0) > 0:
            b += f" (dmg {c['damage']})"
    if c.get('planeswalker'):
        b += f" loyalty {c.get('loyalty', 0)}"
    zone = c.get('zone', '')
    if zone == 'Battlefield':
        b += ' [mine' if c.get('mine') else ' [theirs'
        b += ',tapped' if c.get('tapped') else ''
        b += ',sick' if c.get('creature') and c.get('sick') else ''
        counters = [f'{k} x {n}' if n > 1 else k for k, n in c.get('counters', {}).items()]
        b += f",[{', '.join(counters)}]]" if counters else ']'
    elif zone:
        b += f' ({zone})'
    return f"{b} id{c.get('id', 0)}"


def _find(view, id):
    for side in ('you', 'them'):
        for c in view[side].get('battlefield', []):
            if c.get('id', 0) == id:
                return c
    raise ValueError('a card is not on the battlefield')


def _label(view, c):
    kind = c.get('kind')
    if kind in ('player', 'text'):
        return c.get('label', '')
    card = c['card']
    name, id, other = card.get('name', ''), card.get('id', 0), c.get('other', 0)
    if kind == 'play':
        return f'play {name}  id{id}'
    if kind == 'cast':
        return f"cast {name} {{{c.get('cost', '')}}}  id{id}"
    if kind == 'activate':
        return f"activate {name} {{{c.get('cost', '')}}} {c.get('text', '')} id{id}"
    if kind == 'card':
        return _desc(card)
    if kind == 'trigger':
        return f"{name}: {c.get('text', '')}"
    if kind == 'attack':
        return f"{_desc(card)} -> {'player' if other == 0 else _desc(_find(view, other))}"
    if kind == 'block':
        needs = c.get('needs', 0)
        more = f' (needs {needs} blockers)' if needs > 1 else ''
        return f'{_desc(card)} blocks {_desc(_find(view, other))}{more}'
    raise ValueError('a choice of an unknown kind')


def _told(s):
    """The line of one thing that happened."""
    kind, text = s.get('kind'), s.get('text', '')
    if kind == 'log':
        return '  | ' + text
    if kind == 'error':
        return '!! ' + text
    if kind == 'note':
        return text
    if kind != 'revealed':
        raise ValueError('something said of an unknown kind')
    of, zone, names = s.get('of', 0), s.get('zone', ''), []
    for c in s.get('cards', []):
        name, id = c.get('name', ''), c.get('id', 0)
        if of > 0:
            names.append(name)
        elif id >= 1_000_000:  # face down, and Forge's text has its hidden number only
            names.append(f"{name or 'Face-down card'} (H{id - 1_000_000})")
        else:
            names.append(f'{name} ({id})')
    if of > 0 or not names:
        return f"  REVEALED (their {zone}, {len(names)} of {of}): {', '.join(names)}"
    return f"  REVEALED (their {zone}): [{', '.join(names)}]"


def _counts(names):
    return '{' + ', '.join(f'{n}={names.count(n)}' for n in sorted(set(names))) + '}'


def _table(view):
    you, them = view['you'], view['them']
    lines = [
        f"== Turn {view.get('turn', 0)} ({'MINE' if view.get('yourTurn') else 'THEIRS'}) "
        f"{view.get('phase') or 'null'} | me {you.get('life', 0)} life, lib {you.get('library', 0)}"
        f" | them {them.get('life', 0)} life, hand {them.get('handSize', 0)}"
        f" | pool {sum(view.get('pool', {}).values())}"
    ]
    for side in (them, you):
        lands, other = [], ''
        for c in side.get('battlefield', []):
            if c.get('land') and not c.get('creature'):
                of = c.get('chosenType')
                tapped = '(T)' if c.get('tapped') else ''
                lands.append(c.get('name', '') + (f'<{of}>' if of else '') + tapped)
            else:
                other += ' | ' + _desc(c)
        lines.append(f"  {'MINE' if side is you else 'THEIRS'} {_counts(lands)}{other}")
    for whose, side in (('MY', you), ('THEIR', them)):
        gy = [c.get('name', '') for c in side.get('graveyard', [])]
        lines.append(f'  {whose} GY {_counts(gy)}')
    lines.append('  MY HAND: ' + ''.join(c.get('name', '') + ', ' for c in view.get('hand', [])))
    for s in view.get('stack', []):
        lines.append(f"  STACK: {s.get('name', '')} by {s.get('by', '')} - {s.get('text', '')}")
    return lines


def _attackers(view):
    fights = []
    for f in view.get('combat', []):
        at = f.get('attacked', 0)
        if at == 0:
            whom = view['you'].get('name', '')
        else:
            whom = '<Nothing>' if at < 0 else f"{_find(view, at).get('name', '')} ({at})"
        fights.append(f"{_desc(_find(view, f.get('attacker', 0)))} -> {whom}")
    return f"  ATTACKERS: [{', '.join(fights)}]"


def text(view: dict) -> str:
    """The question as the table prints it for a pilot, without the tap choices."""
    return _written(view, False)


def _written(view, board):
    """As `text`. With board, a choose or order question has the board too, once the game has
    begun. A pilot remembers the last one it was shown, and the coach has no memory."""
    q = view['question']
    kind, choices = q['kind'], q.get('choices', [])
    lines = [_told(s) for s in view.get('said', [])]
    if kind == 'priority':
        lines += _table(view)
        lines += [f"    {c['id']} {_label(view, c)}" for c in choices if c['kind'] in _PRINTED]
    elif kind == 'name':
        lines.append(f"? {q.get('title', '')}")
    elif kind in ('attack', 'block', 'choose', 'order'):
        if kind in ('attack', 'block') or board and view.get('turn', 0) > 0:
            lines += _table(view)
        if kind == 'block':
            lines.append(_attackers(view))
        lo, hi = q.get('min', 0), q.get('max', 0)
        count = f'{lo}..{hi}' if hi != lo else f'{lo}'
        lines.append(f"? {q.get('title', '')}  [choose {count}]")
        if len(choices) > 45:
            lines.append(f'    ({len(choices)} options; type the name)')
        else:
            lines += [f"    {c['id']} {_label(view, c)}" for c in choices]
    else:
        raise ValueError('a question of an unknown kind')
    return ''.join(line + '\n' for line in lines)


# ---------- the pilot's own code ----------
def _no_table(*cmds):
    raise RuntimeError('the coach has no table')


def seat(view: dict) -> play.Seat:
    """A Seat that knows this view and no table. Its send raises RuntimeError."""
    you = view['you']
    s = play.Seat(0, '', you.get('name', ''), True, False)  # True: a model, so it has help
    s.send = _no_table
    cards = {}
    for name, info in view.get('cards', {}).items():
        rules = re.sub(r'[\r\n]+', r'\\n', info.get('text', ''))  # one line, as the table has it
        cards[name] = ' | '.join([name, info.get('cost', ''), info.get('type', ''), rules])
    s.cards = cards
    s.card = lambda name: cards.get(name, '')

    choices = view['question'].get('choices', [])
    shown = list(view.get('hand', []))
    for zone in ('battlefield', 'graveyard', 'exile', 'command'):
        shown += you.get(zone, [])
    shown += [c['card'] for c in choices if c.get('card', {}).get('mine')]
    own = [c.get('name') for c in shown]
    own += [x.get('name') for x in view.get('stack', []) if x.get('by') == s.name]
    s.deck, s.count = sorted({n for n in own if n}), {}
    s.decktext = ''

    worked = view.get('worked') or {}
    s.facts = list(worked.get('facts', []))
    s.lethal = {f'id{i}' for i in worked.get('lethal', [])}  # as Seat.study keeps them
    wins = [_label(view, c) for c in choices if c.get('id') == worked.get('win')]
    s.win = wins[0].split('\n')[0].strip() if wins else None
    return s


def _old_marks(view):
    """Whether HARMFUL, HELPFUL or BURN may be of another target question. The table writes them
    before it asks, and picks an only target without asking, so they stay for the next one."""
    said = [x.get('text', '') for x in view.get('said', [])]
    source = re.match(r'TARGET for (.*?): ', view['question'].get('title', ''))
    card = view.get('cards', {}).get(source[1] if source else None, {})  # an emblem has none
    rules = re.sub(r'\([^()]*\)', '', card.get('text', ''))
    # A line is an ability, but some cards have two of their lines ask. The rules have a
    # literal backslash and n between lines.
    several = re.search(r'Spree|Entwine|Escalate|hoose (one or|two|three|up to two)', rules)
    parts = [rules] if several else rules.split('\\n')
    # "any target" first in its line is never picked by the table, as both players are one.
    parts = [re.sub(r'^(?:(?!target).)*?any (other )?target', '', x, flags=re.I) for x in parts]
    # Kept all the same: one old mark of another trigger, where this question has none of its own.
    return (
        sum(x in ('  HARMFUL', '  HELPFUL') for x in said) > 1
        or sum(x.startswith('  BURN ') for x in said) > 1
        or any(len(re.findall('target', part, re.I)) > 1 for part in parts)
    )


def _question(view):
    """The seat, the parsed question, the shorter menu and the choice id of each of its lines."""
    s = seat(view)
    p = s.parse(_written(view, True))
    s.notice()
    if p['q'].startswith('TARGET') and _old_marks(view):
        p.update(harm=False, good=False, burn=None)
    choices = view['question']['choices']
    if p['kind'] == 'name':  # too many choices for the table to print
        p.update(kind='pick', opts=[_label(view, c) for c in choices])
    act = p['kind'] == 'act'
    by = {}
    if not act:  # a title of two lines hides how many it takes from a reader of the text
        p['lo'], p['hi'] = view['question'].get('min', 0), view['question'].get('max', 0)
    if act:
        for c in choices:
            if c['kind'] in _PRINTED:
                by.setdefault(_label(view, c).split('\n')[0], c['id'])
            else:
                by[c['id']] = c['id']  # pass, ok, next and turn are their own commands
        # Seat.menu calls the way out `ok` whenever something is on the stack. Over an own spell
        # the table offers only `pass`.
        if 'pass' in by:
            by.setdefault('ok', 'pass')
        # one line of the menu may stand for several choices: the winning one goes before them
        opts = p['opts']
        if s.win in (o.strip() for o in opts):
            plain = [re.sub(r'\s+id\d+$', '', o) for o in opts]
            win = [o.strip() for o in opts].index(s.win)
            opts.insert(plain.index(plain[win]), opts.pop(win))
        if s.win:  # also where two choices read the same
            by[s.win] = view['worked']['win']
    else:
        by = {f'#{i}': c['id'] for i, c in enumerate(choices)}
    card_of = {c['id']: c.get('card', {}).get('id') for c in choices}
    refused = set()
    for x in view.get('said', []):
        hit = re.match(r'engine could not play .*?\((\d+)\)', x.get('text', ''))
        if x.get('kind') == 'error' and hit:
            refused.add(int(hit[1]))

    def menu(without):  # only a spell or ability is refused, so only a priority question changes
        opts = [o for o in p['opts'] if not (act and card_of.get(by.get(o)) in without)]
        return [x for x in s.menu(dict(p, opts=opts)) if x[1] in by]

    full = menu(refused) or menu(set())
    m = s.guard(p, full)
    if len(m) < p['lo']:  # BURN leaves one target also where the spell takes two
        m = s.guard(dict(p, burn=None), full)
    return s, p, m, [by[x[1]] for x in m]


def messages(view: dict) -> tuple[list[dict], list[str]]:
    """What the model is asked, and the choice id behind each number of the shorter menu."""
    s, p, m, ids = _question(view)
    return _messages(s, p, m), ids


def _messages(s, p, m):
    asked = s.prompt(p, m).split('\n\n', 1)[1]  # without "Your deck:"
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': asked}]


def _problem(view):
    """Why there is no advice on this view, or None."""
    q = view.get('question')
    if not q or q.get('kind') == 'name' or not q.get('choices'):
        return _NOTHING
    if q['kind'] in ('priority', 'attack', 'block'):
        worked = view.get('worked')
        if worked is None or worked.get('failed'):
            return _NO_MATH
    return None


def alone(view: dict) -> dict | None:
    """The advice without a model, if the guardrails leave one move. Otherwise None."""
    if _problem(view) or view['question']['kind'] == 'order':  # a person does order their triggers
        return None
    s, p, m, ids = _question(view)
    picks = s.automatic(p, m) if m else None
    if picks is None or len(m) < p['lo'] or s.check(p, m, picks):
        return None
    label, command = m[picks[0]] if picks else ('', '')
    foe = 'Ben' if s.name == 'Ada' else 'Ada'
    burn = p.get('burn')
    if p['q'].startswith('KEEP?') and label in ('yes', 'no'):
        bottom = int((re.search(r'bottom (\d+)', p['q']) or [0, 0])[1])
        if label == 'no':
            why = 'It has too few or too many lands, or they cannot pay for the cheap cards.'
        elif len(view.get('hand', [])) - bottom > 5:
            why = 'The number of lands is right, and their colors fit.'
        else:
            why = 'It has a land, and another mulligan would cost more.'
    elif s.lethal and (p['q'].startswith('ATTACK') or command == 'next'):
        why = 'Attacking with everything wins the game unless they have a trick.'
    elif (p['kind'] == 'act' and s.win and command.strip() == s.win) or (
        p['q'].startswith('TARGET')
        and len(picks) == 1  # with two targets, no move was taken off
        and burn
        and burn[0] + burn[1] >= burn[2]
        and label == foe
    ):
        why = 'This can win the game this turn, unless they have a trick.'
    elif p['kind'] == 'act' and label.startswith('play '):
        why = 'Play a land first. You can do the rest afterwards.'
    else:
        why = "This is the only move left after the table's checks."
    return {'picks': [ids[i] for i in picks], 'why': why}


def _plain(x):
    """One line of at most 300 characters, without anything that moves or turns the text."""
    hidden = ('Cc', 'Cf', 'Cs', 'Zl', 'Zp')
    x = ''.join(' ' if unicodedata.category(c) in hidden else c for c in str(x))
    return ' '.join(x.split())[:300].strip()


def advise(model, view: dict) -> dict:
    """What `ask` prints."""
    try:
        problem = _problem(view)
        if problem:
            return {'problem': problem}
        known = alone(view)
        if known:
            return known
        s, p, m, ids = _question(view)
        if not ids or len(ids) < p['lo']:
            return {'problem': _NOTHING}
        base = _messages(s, p, m)
    except Exception:  # its text is not printed, as it may hold a name
        return {'problem': _UNREADABLE}
    msgs = base
    for _ in range(2):
        try:
            reply = str(model.ask(msgs, 0.3))
        except play.Lost as e:
            return {'problem': _plain(e)}
        try:
            picks, _, why = play.read_choice(reply)
            picks = s.zero(p, picks)
            wrong = s.check(p, m, picks)
        except Exception:  # no answer at all, or numbers that are none
            wrong = 'No JSON answer found.'
        if not wrong:
            return {'picks': [ids[i] for i in dict.fromkeys(picks)], 'why': _plain(why)}
        msgs = base + [
            {'role': 'assistant', 'content': reply[-500:] or '(empty)'},
            {'role': 'user', 'content': s.you(wrong) + ' Reply again with only the JSON.'},
        ]
    return {'problem': _NO_ANSWER}


# ---------- how the model did as a pilot ----------
def measured(folder: str, name: str) -> str:
    """How this model did as a pilot against Forge's AI, from the records in folder."""
    name = bench._pilot('local:' + name).partition(':')[2]  # as a record writes it
    best = {}  # help -> (games, what to say of them)
    for r in bench.load(folder):  # the oldest first
        for a in r['arms']:
            try:
                seat = ('Ada', 'Ben').index(a['seat'])
                model, other = r['pilots'][seat], r['pilots'][1 - seat]
                games = a['ada'] + a['ben'] + a['draw']  # without the void ones
                if r['finished'] is not True or other != 'ai' or ':' not in model:
                    continue
                # a later record with as many games takes the place
                if bench._model(r, a) != name or games < best.get(bool(a['help']), (1,))[0]:
                    continue
                mine, theirs = _plain(r['decks'][seat]), _plain(r['decks'][1 - seat])
                best[bool(a['help'])] = games, (
                    f"{a[('ada', 'ben')[seat]]} of {games} games",
                    f"({a['low']:.0%} to {a['high']:.0%}, {mine} against {theirs})",
                )
            except (KeyError, TypeError, ValueError, IndexError):
                continue
    if not best:
        return "This model has not been measured against Forge's AI, and neither has its advice."
    parts = []
    for helped, words in ((True, 'with help'), (False, 'without')):
        if helped in best:
            won, more = best[helped][1]
            if parts:
                won = won.removesuffix(' games')
            elif not helped:
                words = 'without help'
            parts.append(f'{won} {words} {more}')
    said = f"As a pilot against Forge's AI it won {' and '.join(parts)}. "
    if len(parts) > 1:
        said += 'The coach has nearly the same help, so the first number is closer.'
    elif True in best:
        said += 'The coach has nearly the same help.'
    else:
        said += 'The coach has help that these games did not have.'
    return said + ' Its advice has not been measured.'


# ---------- the program ----------
class _Model:
    """play.Model, looked for only when it is first asked. Many questions need no model."""

    def __init__(self, url, name):
        self.url, self.name, self.model = url, name, None

    def ask(self, messages, temp):
        if not self.model:
            try:
                self.model = play.Model(self.url, self.name, pilot.CONTEXT, pilot.MAX_TOKENS)
            except SystemExit:  # Model exits when there is none
                raise play.Lost(_NO_MODEL) from None
        return self.model.ask(messages, temp)


def _load(url, name):
    try:
        m = play.Model(url, name, pilot.CONTEXT, pilot.MAX_TOKENS)
        m.warm()
    except SystemExit:
        return {'problem': _NO_MODEL}
    except Exception as e:
        return {'problem': _plain(e)}
    records = os.path.join(play.H, 'benchmarks')
    return {'model': m.name, 'url': m.url, 'measured': measured(records, m.name)}


def _ask(url, name, view):
    return advise(_Model(url, name), view)


def _work(mode, q, out):
    try:
        said = _load(*q) if mode == 'load' else _ask(*q)
    except BaseException:
        said = {'problem': _UNREADABLE}
    line = (json.dumps(said) + '\n').encode()
    try:
        while line:
            line = line[os.write(out, line) :]
    except OSError:
        pass  # nobody reads it
    os._exit(0)


def main():
    # They reach every program in the terminal. The one that started this closes stdin instead.
    for s in (signal.SIGINT, signal.SIGHUP):
        signal.signal(s, signal.SIG_IGN)
    # A socket must not get the number of a closed stdin, stdout or stderr.
    while (fd := os.open(os.devnull, os.O_RDWR)) <= 2:
        pass
    os.close(fd)
    sys.stdout = sys.stderr  # play.py prints notes, and stdout is for JSON only
    mode = sys.argv[1] if len(sys.argv) == 2 else ''
    if mode not in ('load', 'ask'):
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    names = ('url', 'model') if mode == 'load' else ('url', 'model', 'view')
    q = pilot._request(open(0, 'rb', closefd=False).readline(), *names)
    if not all(x is None or isinstance(x, str) for x in q[:2]):
        sys.exit(2)
    # The work is done beside this thread, which only waits for stdin to close.
    threading.Thread(target=_work, args=(mode, q, 1), daemon=True).start()
    try:
        while os.read(0, 4096):
            pass
    except OSError:
        pass
    os._exit(0)  # a call to the model may still be open


if __name__ == '__main__':
    main()
