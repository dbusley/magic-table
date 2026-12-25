#!/usr/bin/env python3
"""Replay saved games through the pilot and compare every menu and prompt with a committed file.

  python3 tools/prompts.py            compare, and show what differs
  python3 tools/prompts.py --write    write the expected files again

The rules are in tests/prompts/README.md."""

import difflib, glob, os, re, sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
import play

FOLDER = os.path.join(H, 'tests', 'prompts')
MADE = ('.plain.txt', '.help.txt')
LOOKUPS = ('deck', 'facts', 'mana', 'view')


class Transcript:
    """What one seat was shown, cut at the commands it sent."""

    def __init__(self, text):
        first, shown = [], []
        for line in text.removesuffix('\n').split('\n'):
            if line.startswith('  > ') and not line.endswith(' (only choice)'):
                shown.append((line[4:], []))
            else:
                (shown[-1][1] if shown else first).append(line)
        answer = lambda lines: ''.join(l + '\n' for l in lines)
        self.first = answer(first)
        self.moves, self.cards, self.looked = [], {}, [{}]
        tap = ''
        for command, lines in shown:
            if command.startswith('card '):
                self.cards[command] = answer(lines)
            elif command in LOOKUPS:
                self.looked[-1].setdefault(command, answer(lines))
            elif re.fullmatch(r'tap id\d+ for \w', command):
                tap += answer(lines)
            else:
                self.moves.append((command, tap + answer(lines)))
                self.looked.append({})
                tap = ''


class Replay:
    """Stands in for the table and the model of one seat."""

    def __init__(self, text, coach):
        self.game = Transcript(text)
        self.moved, self.parts = 0, []
        self.seat = play.Seat(0, '', 'Ada', object(), False, coach)
        self.seat.send, self.seat.decide = self.send, self.decide

    def missing(self, what):
        return ValueError(
            f'decision {len(self.parts) + 1} needs "{what}", which is not in the transcript'
        )

    def send(self, *commands):
        if not commands:
            return self.game.first
        last = commands[-1]
        if last.startswith('card ') or last in LOOKUPS:
            found = self.game.cards if last.startswith('card ') else self.game.looked[self.moved]
            if last not in found:
                raise self.missing(last)
            return found[last]
        if self.moved == len(self.game.moves):
            raise self.missing('a move')
        self.moved += 1
        return self.game.moves[self.moved - 1][1]

    def decide(self, p, m):
        if self.moved == len(self.game.moves):
            raise self.missing('a move')
        command = self.game.moves[self.moved][0]
        number = len(self.parts) + 1
        part = [f'=== {number}', 'menu:']
        part += [f'{i}. {label} => {cmd}' for i, (label, cmd) in enumerate(m, 1)]
        automatic = self.seat.automatic(p, m)
        if automatic is None:
            part.append('asked: yes')
            prompt = ['prompt:', self.seat.prompt(p, m)]
        else:
            part.append('asked: no, ' + (' '.join(str(i + 1) for i in automatic) or 'none'))
            prompt = []
        if command == 'none':
            wanted = []
        else:
            wanted = [command] if p['kind'] == 'act' else command.split(';')
        offered = [cmd.strip() for _, cmd in m]
        gone = [w for w in wanted if w.strip() not in offered]
        if gone:
            chosen = 'not on the menu: ' + command
            # the game went on with it, so the pilot gets it too
            m += [(re.sub(r'\s+id\d+$', '', w), w) for w in gone]
            offered += [w.strip() for w in gone]
        picks = [offered.index(w.strip()) for w in wanted]
        if not gone:
            chosen = ' '.join(str(i + 1) for i in picks) or 'none'
        self.parts.append('\n'.join(part + [f'chosen: {chosen}'] + prompt))
        self.seat.plan = f'plan {number}'
        return picks, 'replay'

    def run(self):
        self.seat.play()
        end = f'=== end\ndecisions: {len(self.parts)}\nhelped: {self.seat.n["helped"]}'
        return '\n\n'.join(self.parts + [end]) + '\n'


def replay(text: str, coach: bool) -> str:
    """The expected file for one transcript of Ada's seat. ValueError if the transcript cannot answer something the pilot asks."""
    return Replay(text, coach).run()


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def transcripts(folder):
    names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(folder, '*.txt')))
    return [n for n in names if n != 'system.txt' and not n.endswith(MADE)]


def expected(folder: str) -> dict[str, str]:
    """File name to text, for system.txt and every transcript in the folder."""
    files = {'system.txt': play.SYSTEM + '\n'}
    for name in transcripts(folder):
        text = read(os.path.join(folder, name))
        stem = name.removesuffix('.txt')
        try:
            files[stem + '.plain.txt'] = replay(text, False)
            if '  > facts' in text.split('\n'):
                files[stem + '.help.txt'] = replay(text, True)
        except ValueError as e:
            raise ValueError(f'{name}: {e}') from None
    return files


def main(args):
    if args not in ([], ['--write']):
        sys.exit('use: python3 tools/prompts.py [--write]')
    try:
        files = expected(FOLDER)
    except ValueError as e:
        print(e)
        return 1
    there = {os.path.basename(p) for p in glob.glob(os.path.join(FOLDER, '*.txt'))}
    stale = {n for n in there if n.endswith(MADE)} - set(files)
    different = 0
    for name in sorted(set(files) | stale):
        path = os.path.join(FOLDER, name)
        old, new = read(path) if name in there else '', files.get(name, '')
        if old == new:
            continue
        different = 1
        if not args:
            sys.stdout.writelines(
                difflib.unified_diff(
                    old.splitlines(True), new.splitlines(True), name, name + ' now'
                )
            )
        elif name in stale:
            os.remove(path)
        else:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(new)
    return 0 if args else different


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
