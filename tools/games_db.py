#!/usr/bin/env python3
"""Read the saved games into one SQLite file, with a row for each game and for each turn.

  python3 tools/games_db.py [--games FOLDER] [--db FILE]

The files of the games stay the original: the database can be deleted at any time, and every run
makes it again from the start. It only reads FOLDER. Spec 047 has the columns."""

from __future__ import annotations

import argparse, contextlib, errno, fcntl, gzip, json, os, pathlib, re, sqlite3, stat, sys, zlib

_H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(_H, 'build', 'games.sqlite')

# Ada is a and Ben is b, and seat1.txt is Ada's
_SEATS = (('a', 'Ada', 'seat1.txt'), ('b', 'Ben', 'seat2.txt'))
_EARLY = ('UNTAP', 'UPKEEP', 'DRAW')
_NO_PILOT_HELP = ("Forge's AI", 'you')
_JSON = ('board', 'hand_cards')


def _columns():
    """The columns of both tables, with their types."""
    games = dict(id='TEXT NOT NULL', label='TEXT NOT NULL', round='INTEGER NOT NULL')
    both = dict(deck='TEXT NOT NULL', pilot='TEXT NOT NULL', help='INTEGER', coach='TEXT')
    for name, kind in both.items():
        games.update({f'{name}_{side}': kind for side, _, _ in _SEATS})
    games.update(seed='BIGINT', starter='TEXT', winner='TEXT NOT NULL')
    games.update(turns='INTEGER NOT NULL', detail='TEXT NOT NULL')
    turns = dict(game='TEXT NOT NULL REFERENCES games(id)', turn='INTEGER NOT NULL')
    turns.update(phase='TEXT NOT NULL', active='TEXT NOT NULL')
    numbers = 'life library hand graveyard exile lands creatures walkers power'.split()
    for name in (*numbers, *_JSON):
        kind = 'TEXT NOT NULL' if name in _JSON else 'INTEGER NOT NULL'
        turns.update({f'{name}_{side}': kind for side, _, _ in _SEATS})
    return games, turns


def _table(name, columns, key):
    body = ', '.join(f'{column} {kind}' for column, kind in columns.items())
    return f'CREATE TABLE {name} ({body}, PRIMARY KEY ({key}))'


class _Bad(Exception):
    """Why a game cannot be read. It holds no path."""


def _number(value, what, least=-(2**63)):
    # true is an int in Python, and SQLite holds 64 bits
    if type(value) is not int or not least <= value < 2**63:
        raise _Bad(f'{what} is missing or wrong')
    return value


def _text(value, what):
    # JSON can hold half a character, which no database can
    try:
        if isinstance(value, str):
            value.encode('utf-8')
            return value
    except UnicodeEncodeError:
        pass
    raise _Bad(f'{what} is missing or wrong')


def _get(table, key, where):
    if not isinstance(table, dict) or key not in table:
        raise _Bad(f'{where}: {key} is missing or wrong')
    return table[key]


def _list(value, what):
    if not isinstance(value, list):
        raise _Bad(f'{what} is missing or wrong')
    return value


@contextlib.contextmanager
def _file(folder, name):
    """The open file, or None if there is none."""
    path = os.path.join(folder, name)
    try:
        # opening a pipe would wait for ever
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise _Bad(f'{name} is not a file')
        with open(path, 'rb') as f:
            yield f
    except FileNotFoundError:
        yield None
    except (EOFError, zlib.error):
        raise _Bad(f'{name} is cut off') from None
    except OSError as e:
        raise _Bad(f'{name} cannot be read ({e.strerror or e})') from None


def _json(folder, name):
    with _file(folder, name) as f:
        if f is None:
            raise _Bad(f'{name} is missing')
        data = gzip.GzipFile(fileobj=f).read() if name.endswith('.gz') else f.read()
    try:
        return json.loads(data.decode('utf-8'))
    except (ValueError, RecursionError):
        raise _Bad(f'{name} is not JSON') from None


def _lines(folder, name):
    """A text file's lines as bytes, so that no byte in it can stop the read. None without it."""
    with _file(folder, name) as f:
        return None if f is None else f.read().splitlines()


def _seed(folder):
    lines = _lines(folder, 'result.txt')
    found = lines and re.fullmatch(rb'seed (-?[0-9]{1,19})', lines[0])
    return int(found[1]) if found and -(2**63) <= int(found[1]) < 2**63 else None


def _starter(folder):
    for line in _lines(folder, 'gamelog.txt') or []:
        found = re.fullmatch(rb'Turn: Turn 1 \((Ada|Ben)\)', line)
        if found:
            return found[1].decode()
    return None


def _help(folder, transcript, label, pilot):
    if pilot in _NO_PILOT_HELP:
        return None
    if label.endswith((', plain', ', with help')):
        return int(label.endswith(', with help'))
    lines = _lines(folder, transcript)
    return None if lines is None else int(b'  > facts' in lines)


def _coaches(summary):
    """The models that coached each seat (spec 066), by the seat's name."""
    if 'coach' not in summary:
        return {}
    wrong, where = 'summary.json: coach is missing or wrong', 'summary.json: coach'
    coach = summary['coach']
    if not isinstance(coach, dict) or not coach or not set(coach) <= {'Ada', 'Ben'}:
        raise _Bad(wrong)
    found = {}
    for name, seat in coach.items():
        models = _list(_get(seat, 'models', where), where)
        for key in ('decisions', 'advised', 'followed'):
            _number(_get(seat, key, where), where, 0)
        if not models or not all(_text(m, where) for m in models):
            raise _Bad(wrong)
        found[name] = ', '.join(models)
    return found


def _side(player):
    """The columns of one player in a picture, without the side."""
    get = lambda key: _get(player, key, 'a player')
    zones = {key: _list(get(key), key) for key in ('hand', 'gy', 'ex', 'bf')}
    if not all(isinstance(card, dict) for zone in zones.values() for card in zone):
        raise _Bad('a card is wrong')
    names = lambda key: json.dumps(
        sorted(_text(_get(card, 'n', 'a card'), 'a card name') for card in zones[key]),
        ensure_ascii=False,
    )
    power = 0
    for card in zones['bf']:
        if 'pt' in card:
            found = re.fullmatch(r'(-?[0-9]+)/-?[0-9]+', _text(card['pt'], 'pt'))
            if not found:
                raise _Bad('pt is missing or wrong')
            power += max(0, int(found[1]))
    count = lambda letter: sum(letter in card for card in zones['bf'])
    return dict(
        life=_number(get('life'), 'life'),
        library=_number(get('lib'), 'lib', 0),
        hand=len(zones['hand']),
        graveyard=len(zones['gy']),
        exile=len(zones['ex']),
        lands=count('l'),
        creatures=count('pt'),
        walkers=count('lo'),
        power=_number(power, 'the power'),
        board=names('bf'),
        hand_cards=names('hand'),
    )


def _turns(frames):
    """A row for each turn that has a picture, from the first one after the draw."""
    chosen = {}
    for frame in _list(frames, 'frames'):
        turn = _number(_get(frame, 'turn', 'a picture'), 'turn', 0)
        if not turn:
            continue
        phase = _text(_get(frame, 'phase', 'a picture'), 'phase')
        # an early one is replaced by every later one, until one is after the draw
        if turn not in chosen or chosen[turn]['phase'] in _EARLY:
            chosen[turn] = frame
    for turn, frame in chosen.items():
        active = _get(frame, 'active', 'a picture')
        if active not in ('Ada', 'Ben'):
            raise _Bad('active is missing or wrong')
        players = _list(_get(frame, 'players', 'a picture'), 'players')
        named = {_text(_get(p, 'name', 'a player'), 'name'): p for p in players}
        if len(players) != 2 or set(named) != {'Ada', 'Ben'}:
            raise _Bad('players is missing or wrong')
        row = dict(turn=turn, phase=frame['phase'], active=active)
        for side, name, _ in _SEATS:
            row.update({f'{key}_{side}': value for key, value in _side(named[name]).items()})
        yield row


def _game(folder, game):
    """The row of one game and the rows of its turns. _Bad says why there are none."""
    summary = _json(folder, 'summary.json')
    replay = _json(folder, 'replay.json.gz')
    of = lambda key: _get(summary, key, 'summary.json')
    row = dict(
        id=_text(game, 'the name of the folder'),
        label=_text(of('label'), 'summary.json: label'),
        round=_number(of('game'), 'summary.json: game'),
        winner=of('winner'),
        turns=_number(of('turns'), 'summary.json: turns', 0),
        detail=_text(of('detail'), 'summary.json: detail'),
        seed=_seed(folder),
        starter=_starter(folder),
    )
    if row['winner'] not in ('Ada', 'Ben', 'draw', 'void'):
        raise _Bad('summary.json: winner is missing or wrong')
    for column, key in (('deck', 'decks'), ('pilot', 'pilots')):
        both = _list(_get(replay, key, 'replay.json.gz'), f'replay.json.gz: {key}')
        if len(both) != 2:
            raise _Bad(f'replay.json.gz: {key} is missing or wrong')
        for (side, _, _), value in zip(_SEATS, both):
            row[f'{column}_{side}'] = _text(value, f'replay.json.gz: {key}')
    coaches = _coaches(summary)
    for side, name, transcript in _SEATS:
        row[f'coach_{side}'] = coaches.get(name)
        row[f'help_{side}'] = _help(folder, transcript, row['label'], row[f'pilot_{side}'])
    turns = _turns(_get(replay, 'frames', 'replay.json.gz'))
    return row, [dict(turn, game=game) for turn in turns]


def _add(con, table, row):
    marks = ', '.join('?' * len(row))
    con.execute(f'INSERT INTO {table} ({", ".join(row)}) VALUES ({marks})', list(row.values()))


def _lacks(folder):
    """Is summary.json or replay.json.gz not there? Any other trouble is found when reading."""
    for name in ('summary.json', 'replay.json.gz'):
        try:
            os.stat(os.path.join(folder, name))
        except FileNotFoundError:
            return True
        except OSError:
            pass
    return False


def _is_folder(entry):
    # a link that leads nowhere it can follow raises, and must not stop the run
    try:
        return entry.is_dir()
    except OSError:
        return False


def _fill(con, games):
    """Write the tables and every game into an empty database. What build returns."""
    of_games, of_turns = _columns()
    con.execute(_table('games', of_games, 'id'))
    con.execute(_table('turns', of_turns, 'game, turn'))
    said = dict(games=0, turns=0, missing=0, unreadable=[])
    with os.scandir(games) as entries:
        names = sorted(entry.name for entry in entries if _is_folder(entry))
    for name in names:
        folder = os.path.join(games, name)
        if _lacks(folder):
            said['missing'] += 1
            continue
        try:
            row, turns = _game(folder, name)
        except _Bad as e:
            said['unreadable'].append((name, str(e)))
            continue
        except Exception as e:  # one bad game never stops the run
            said['unreadable'].append((name, f'it cannot be read ({type(e).__name__})'))
            continue
        _add(con, 'games', row)
        for turn in turns:
            _add(con, 'turns', turn)
        said['games'] += 1
        said['turns'] += len(turns)
    return said


def _remove(path):
    with contextlib.suppress(FileNotFoundError):
        os.remove(path)


@contextlib.contextmanager
def _alone(folder):
    """Only one run at a time writes into this folder. The system lets go when a run dies."""
    fd = os.open(folder, os.O_RDONLY)
    try:
        # on the folder, so that no file is left over
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def build(games: str, db: str) -> dict:
    """Read every game in `games` into a new database, which then takes the place of `db`."""
    os.listdir(games)  # without the folder, nothing is made
    part = db + '.part'
    folder = os.path.dirname(os.path.abspath(db))
    os.makedirs(folder, exist_ok=True)
    # runs share the name of the new file: one could put another's unfinished file in place
    with _alone(folder):
        _remove(part)  # a killed run leaves one behind
        try:
            with contextlib.closing(sqlite3.connect(part)) as con:
                with con:
                    said = _fill(con, games)
            os.replace(part, db)
        except BaseException:
            with contextlib.suppress(OSError):
                _remove(part)
            raise
    return said


def read(db: str) -> tuple[list[dict], list[dict]]:
    """Every row of games and of turns, by column name."""
    # sqlite3 would make a file that is not there
    if not os.path.isfile(db):
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), db)
    uri = pathlib.Path(os.path.abspath(db)).as_uri() + '?mode=ro'
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as con:
        con.row_factory = sqlite3.Row
        games = [dict(row) for row in con.execute('SELECT * FROM games ORDER BY id')]
        turns = [dict(row) for row in con.execute('SELECT * FROM turns ORDER BY game, turn')]
    for row in turns:
        for name in _JSON:
            for side, _, _ in _SEATS:
                row[f'{name}_{side}'] = json.loads(row[f'{name}_{side}'])
    return games, turns


def _shown(text):
    """A folder's name may hold anything: nothing in it may reach the terminal as it is."""
    return ''.join(c if c.isprintable() else c.encode('unicode_escape').decode() for c in text)


def _main(args):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--games', help='the folder with the games, games/ by default')
    parser.add_argument('--db', help='the file to write, build/games.sqlite by default')
    a = parser.parse_args(args)
    games = os.path.join(_H, 'games') if a.games is None else a.games
    db, shown = (DB, 'build/games.sqlite') if a.db is None else (a.db, a.db)
    try:
        os.listdir(games)
    except (FileNotFoundError, NotADirectoryError):
        print(f'There is no folder {_shown(games)}.', file=sys.stderr)
        return 1
    except OSError as e:
        print(f'Cannot read {_shown(games)}: {e.strerror}', file=sys.stderr)
        return 1
    try:
        said = build(games, db)
    except (OSError, sqlite3.Error) as e:
        why = getattr(e, 'strerror', None) or e
        print(f'Cannot write {_shown(shown)}: {why}', file=sys.stderr)
        return 1
    missing, unreadable = said['missing'], said['unreadable']
    print(f'{said["games"]} games and {said["turns"]} turns in {_shown(shown)}.')
    print(
        f'Left out {missing + len(unreadable)} folders: {missing} without summary.json or '
        f'replay.json.gz, {len(unreadable)} that cannot be read.'
    )
    for name, reason in unreadable:
        print(f'Cannot read {_shown(name)}: {reason}')
    return 0


if __name__ == '__main__':
    # a name outside the terminal's character set must not end the run
    sys.stdout.reconfigure(errors='backslashreplace')
    sys.stderr.reconfigure(errors='backslashreplace')
    sys.exit(_main(sys.argv[1:]))
