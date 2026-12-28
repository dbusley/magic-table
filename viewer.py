#!/usr/bin/env python3
"""Watch Magic games in your browser. play.py opens this by itself.
To look back at finished games:   python3 viewer.py"""

import base64, glob, gzip, hashlib, json, os, re, socket, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

H = os.path.dirname(os.path.abspath(__file__))


NAMES = {
    'control': 'Dimir Control',
    'control_lantern': 'Dimir Control with Lanterns',
    'dimir': 'Dimir Deceit',
    'red': 'Mono-Red',
    'azorius': 'Azorius Control',
    'reanimator': '4-Color Reanimator',
    'auras': 'Mono-White Auras',
}


def title(path):
    """A deck's display name."""
    n = os.path.basename(path)
    n = n[:-4] if n.endswith('.txt') else n
    return NAMES.get(n) or n.replace('_', ' ')


# a line of Forge's log that begins a turn, as it is in gamelog.txt or in a seat's transcript
TURN = r'(?:  \| )?Turn: Turn ([1-9][0-9]{0,3}) \((Ada|Ben)\)'


def turn_owners(log):
    """Whose turn each was, from Forge's log or a seat's transcript: {7: 'Ben'}."""
    found = (re.fullmatch(TURN, line) for line in re.split(r'\r\n?|\n', log))
    return {int(m[1]): m[2] for m in found if m}


def own_turn(owners, n):
    """Forge's turn n as that player counts it, "Ben's turn 4", or '' if a turn up to n is missing."""
    if n < 1 or any(k not in owners for k in range(1, n + 1)):
        return ''
    own = sum(owners[k] == owners[n] for k in range(1, n + 1))
    return f"{owners[n]}'s turn {own}"


def last_turn(folder):
    """The last turn of the game in this folder, "Ben's turn 5", from its gamelog.txt, or ''."""
    try:
        with open(os.path.join(folder, 'gamelog.txt'), encoding='utf-8', errors='replace') as f:
            owners = turn_owners(f.read())
    except OSError:
        return ''
    return own_turn(owners, max(owners, default=0))


def final(wins, games):
    """The sentence that ends a set, or '' if no game was finished."""
    played = sum(sum(w.values()) for w in wins.values())
    if played == sum(w['void'] for w in wins.values()):
        return ''
    score = '; '.join(
        (f'{arm}: ' if arm else '')
        + f"Ada {w['Ada']}, Ben {w['Ben']}"
        + (f", draws {w['draw']}" if w['draw'] else '')
        + (f", not counted {w['void']}" if w['void'] else '')
        for arm, w in wins.items()
    )
    how = 'Stopped early' if played < games else 'Finished'
    return f'{how}: {played} of {games} games. Final score: {score}.'


class Show:
    """The game being recorded, plus finished ones on disk."""

    def __init__(self):
        self.live = None
        self.stop = False
        self.launcher = None
        self.record = ''
        self.over = ''
        self.lock = threading.Lock()

    def games(self):
        r = []
        for f in sorted(glob.glob(glob.escape(H) + '/games/*/replay.json.gz'), reverse=True)[:200]:
            d = os.path.dirname(f)
            try:
                s = json.load(open(d + '/summary.json'))
            except (OSError, ValueError):
                s = {}
            r.append(
                dict(
                    id=os.path.basename(d),
                    winner=s.get('winner', '?'),
                    turns=s.get('turns', 0),
                    label=s.get('label', ''),
                    on='' if s.get('winner') == 'void' else last_turn(d),
                )
            )
        return r

    def fetch(self, gid, frm, feed_from):
        L = self.live
        if L and (gid == 'live' or gid == L.id and not L.done):
            with L.lock:
                return dict(
                    L.meta,
                    id=L.id,
                    live=not L.done,
                    frames=L.frames[frm:],
                    feed=L.shown_feed[feed_from:],
                    cards=L.cards,
                    record=self.record,
                    over=self.over,
                )
        if not re.fullmatch(r'[\w-]+', gid) or gid == 'live':
            return dict(id='', frames=[], feed=[], cards={}, live=False)
        try:
            with gzip.open(f'{H}/games/{gid}/replay.json.gz', 'rt') as f:
                d = json.load(f)
        except (OSError, ValueError, EOFError):
            return dict(id='', frames=[], feed=[], cards={}, live=False)
        d['frames'] = d['frames'][frm:]
        d['feed'] = d['feed'][feed_from:]
        return dict(d, live=False)


class Recorder(threading.Thread):
    """Takes a picture of the table whenever it changes."""

    def __init__(self, show, port, admin, folder, meta, hide=None):
        super().__init__(daemon=True)
        self.port, self.admin, self.folder, self.meta, self.hide = port, admin, folder, meta, hide
        self.id = os.path.basename(folder)
        self.frames, self.full, self.feed, self.shown_feed, self.cards = [], [], [], [], {}
        self.lock = threading.Lock()
        self.done = False
        self.t0 = time.time()
        show.live = self

    def snap(self):
        s = socket.create_connection(('127.0.0.1', self.port), timeout=5)
        s.sendall(f'{self.admin}\nspectate\n\x04\n'.encode())
        b = b''
        while True:
            x = s.recv(65536)
            if not x:
                break
            b += x
        s.close()
        d = json.loads(b.decode(errors='replace'))
        if 'players' not in d:
            return
        cards = d.pop('cards')
        new = d['nlog'] - (self.full[-1]['nlog'] if self.full else 0)
        d['log'] = (
            [l for l in d['log'][-min(new, 40) :] if not l.startswith(('Phase:', 'Mana:'))]
            if new > 0
            else []
        )
        old = self.full[-1] if self.full else None
        if (
            old
            and all(old[k] == d[k] for k in ('turn', 'phase', 'active', 'players', 'stack'))
            and not d['log']
        ):
            return
        d['at'] = round(time.time() - self.t0, 1)
        shown = d
        if self.hide:  # a person is playing: don't show them the opponent's hand
            shown = dict(
                d,
                players=[
                    dict(p, hand=[dict(i=0, n='') for _ in p['hand']])
                    if p['name'] in self.hide
                    else p
                    for p in d['players']
                ],
            )
            seen = {
                c['n'] for p in shown['players'] for z in ('hand', 'gy', 'ex', 'bf') for c in p[z]
            } | {x['n'] for x in d['stack']}
            cards = {k: v for k, v in cards.items() if k in seen}
        with self.lock:
            self.cards.update(cards)
            self.full.append(d)
            self.frames.append(shown)

    def say(self, **x):
        x = dict(x, at=round(time.time() - self.t0, 1))
        with self.lock:
            self.feed.append(x)
            if not self.hide or x.get('who') not in self.hide:
                self.shown_feed.append(x)  # an opponent's thoughts name the cards in its hand

    def run(self):
        while not self.done:
            try:
                self.snap()
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.2)

    def finish(self, result):
        try:
            self.snap()
        except (OSError, ValueError, KeyError):
            pass
        with self.lock:
            self.meta['result'] = result
            self.done = True
        with gzip.open(self.folder + '/replay.json.gz', 'wt') as f:
            json.dump(
                dict(self.meta, id=self.id, frames=self.full, feed=self.feed, cards=self.cards), f
            )


def serve(show, open_browser=True, gid='live'):
    with open(H + '/viewer.html', 'rb') as f:
        page = f.read()
    code = re.search(rb'(?s)<script>(.*?)</script>', page)[1]
    mark = base64.b64encode(hashlib.sha256(code).digest()).decode()
    guard = {
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
        'Cross-Origin-Resource-Policy': 'same-origin',
        'Referrer-Policy': 'no-referrer',
        'X-Frame-Options': 'DENY',
        'Content-Security-Policy': f"default-src 'none'; script-src 'sha256-{mark}'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    }

    class S(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost'):
                self.send_error(403)
                return
            if self.headers.get('Sec-Fetch-Site') == 'cross-site' and u.path != '/':
                self.send_error(403)
                return
            if u.path == '/':
                body, kind = page, 'text/html; charset=utf-8'
            elif u.path in ('/ada.svg', '/ben.svg'):
                body, kind = open(H + u.path, 'rb').read(), 'image/svg+xml'
            elif u.path == '/options':
                body, kind = (
                    json.dumps(
                        show.launcher.options() if show.launcher else dict(launch=False)
                    ).encode(),
                    'application/json',
                )
            elif u.path == '/games':
                body, kind = json.dumps(show.games()).encode(), 'application/json'
            elif u.path == '/game':
                n = lambda k: int(q.get(k, ['0'])[0]) if q.get(k, ['0'])[0].isdecimal() else 0
                body, kind = (
                    json.dumps(show.fetch(q.get('id', ['live'])[0], n('from'), n('feed'))).encode(),
                    'application/json',
                )
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', kind)
            [self.send_header(k, v) for k, v in guard.items()]
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

        def do_POST(self):
            """Start or stop games. Only the viewer's own page may ask: other sites cannot send this header without permission."""
            host = self.headers.get('Host', '')
            size = self.headers.get('Content-Length', '')
            ok = (
                host.split(':')[0] in ('127.0.0.1', 'localhost')
                and self.headers.get('X-Magic-Table') == '1'
                and self.headers.get('Origin', 'http://' + host) == 'http://' + host
                and self.headers.get('Sec-Fetch-Site', 'same-origin') == 'same-origin'
            )
            if not ok or not show.launcher:
                self.send_error(403)
                return
            if not size.isdecimal() or int(size) > 4096:
                self.send_error(413)
                return
            raw = self.rfile.read(int(size))
            try:
                q = json.loads(raw or b'{}')
            except ValueError:
                self.send_error(400)
                return
            if self.path == '/start':
                e = show.launcher.start(q)
            elif self.path == '/stop':
                e = show.launcher.stop()
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            [self.send_header(k, v) for k, v in guard.items()]
            self.end_headers()
            self.wfile.write(json.dumps(dict(error=e)).encode())

    for port in range(8777, 8797):
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', port), S)
            break
        except OSError:
            continue
    else:
        print('Could not start the viewer.')
        return None
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{port}/' + ('' if gid == 'live' else '#' + gid)
    print('Watch it here: ' + url, flush=True)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    return srv


if __name__ == '__main__':
    s = Show()
    g = s.games()
    if not g:
        sys.exit('No recorded games yet. Play one with play.py first.')
    serve(s, gid=g[0]['id'])
    print('Press Ctrl+C to stop.')
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
