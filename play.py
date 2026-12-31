#!/usr/bin/env python3
"""Play Magic games between any two of: a local model, Forge's built-in AI, or you.

  python3 play.py decks/control_lantern.txt decks/reanimator.txt --ada local --ben ai --games 5
  python3 play.py DECK DECK --ada cloud:NAME --url https://api.example.com/v1 --key-env EXAMPLE_KEY

--ada / --ben   who pilots each deck (Ada has the first deck, Ben the second):
                  local         the model loaded in LM Studio or Ollama
                  local:NAME    a specific local model
                  cloud:NAME    the model with exactly that name at --url, with your own API key
                  ai            Forge's built-in AI
                  me            you, typing move numbers
--games N       how many games (default 1). Who goes first is part of the deal.
--seed N        deal from this seed, 0 to 9223372036854775807. Only with --games 1.
                result.txt has the seed of a finished game.
--deals N       deal from list N, 1 or more. With --save the default is 1.
--url URL       model server, if not LM Studio (:1234) or Ollama (:11434) on this computer.
                With a cloud: seat it is that service's address, and a local seat looks here.
--key-env NAME  the environment variable that holds the key of a cloud: seat
--key-file PATH a file outside this folder that holds only that key
--max-calls N   at most N calls to the cloud service in this run (default 300)
--context N     context size to ask Ollama for (default 16384). In LM Studio, set it when loading the model.
--max-tokens N  longest reply per decision (default 3000; raise it for models that think a lot)
--votes N       ask N times per decision and take the most common answer (default 1; try 5 for small models)
--minutes N     time limit for each game, a whole number, 0 for none (default 30 for each vote; none if you play)
--plain         turn off the help given to the model (combat arithmetic and basic guardrails)
--target-first  with a planeswalker to attack, ask the model for the target first, then for the
                creatures. A trial, spec 079. Needs a model, and help.
--compare       play each game twice, once plain and once with help, with the same --votes, and compare
--save          write the results to a new file in benchmarks/ (needs a local or cloud model; list them with bench.py)
--show          print each decision as it happens (never the opponent's, if you are playing)
--no-view       don't open the browser viewer (games are still recorded for viewer.py)
Nothing leaves this computer and nothing costs money, unless you use a cloud:NAME seat or --url
points somewhere else."""

from __future__ import annotations

import argparse, ipaddress, json, os, re, secrets, shutil, signal, socket, ssl, subprocess, sys, threading, time, types, urllib.error, urllib.parse, urllib.request
import bench, runtime, viewer

H = os.path.dirname(os.path.abspath(__file__))
SYSTEM = """You are a strong Magic: The Gathering player in a best-of-one game. You see the board, your hand, the rules text of the cards involved, and a numbered list of legal choices. Pick the choice that gives the best chance to win.

Habits that win games:
- Play a land every turn if you can, usually before casting spells. Use your mana each turn when it is worth it.
- Read the rules text given. Do not rely on memory for what a card does.
- Hold counterspells and instant-speed removal for threats that matter. Do not waste them on tokens or small creatures unless you are dying.
- Before attacking, compare your attackers with their untapped creatures, and check you survive the attack back. Attack when it is good for you, and always when it is lethal.
- Before ending a turn, check for a land drop, a useful spell or a good attack you have missed.
- On the opponent's turn, usually do nothing unless acting now is clearly better than later.

Reading the board: "you" is the player you are playing and "opponent" is the other one. The YOU line is your side of the board, the OPPONENT line is theirs. In a card's rules text, "you" means the player who controls that card. (T) means tapped. "sick" creatures cannot attack yet. "2/3" is power/toughness. Numbers after = are how many copies. A type in <> is the creature type chosen for that land.

Reply with only this JSON:
{"reason": "under 30 words", "choice": [number], "plan": "under 25 words, what you intend next"}
"choice" is a list of numbers from the menu, which starts at 1. Use [] only when the question allows choosing zero."""

REPEATS = 3  # how often the same answer to the same question may lead nowhere
_TYPES = set('Artifact Battle Creature Enchantment Instant Land Planeswalker Sorcery'.split())
_BASIC = dict(Plains='W', Island='U', Swamp='B', Mountain='R', Forest='G')
# what follows the card name on a menu
_AFTER_NAME = (
    r'(?: -?\d+/-?\d+(?: \(dmg \d+\))?| loyalty -?\d+)?(?: \[[^\]]*\]| \(\w+\))? id\d+$'
)


def _cards(n):
    return f'{n} card' if n == 1 else f'{n} cards'


class Lost(Exception):
    """The model server went away; the game is void rather than played badly."""


class _Ended(Lost):
    """A seat of a game that has ended asked a cloud model. Nothing is wrong with the model."""


# ---------- talking to the model ----------
def fetch(req, timeout):
    """Open a URL. A model on this computer is always called directly, never through a proxy from the settings."""
    host = urllib.parse.urlparse(req if isinstance(req, str) else req.full_url).hostname or ''
    if host == 'localhost' or host == '::1' or host.startswith('127.'):
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            req, timeout=timeout
        )
    return urllib.request.urlopen(req, timeout=timeout)


def clean(s):
    """One line of plain text: control characters from a model must not reach the terminal."""
    return re.sub(r'[\x00-\x1f\x7f-\x9f]+', ' ', str(s or '')).strip()


class Model:
    def __init__(self, url, name, context, max_tokens):
        self.context, self.max_tokens = context, max_tokens
        found = None
        for u in [url] if url else ['http://127.0.0.1:1234', 'http://127.0.0.1:11434']:
            u = re.sub(r'/v1/?$', '', u.rstrip('/'))
            try:
                ids = [m['id'] for m in self._get(u + '/v1/models').get('data') or []]
            except Exception:
                continue
            ids = [i for i in ids if 'embed' not in i.lower()]
            hit = [i for i in ids if name and name.lower() in i.lower()]
            # a model with exactly this name comes first, on either server
            if ids and (name in ids or not name):
                found = (u, name or ids[0])
                break
            if hit:
                found = found or (u, hit[0])
            elif not found:
                print(
                    f'  {u} is running, but '
                    + (
                        f'has no model matching "{name}". It has: {", ".join(ids)}'
                        if ids
                        else 'has no model loaded.'
                    )
                )
        if not found:
            sys.exit(
                'No local model found. Start the server in LM Studio (Developer tab, Start Server) with a model loaded,\nor run Ollama with a model pulled, then try again. Use --url if it runs somewhere else.'
            )
        self.url, self.name = found
        try:
            self._get(self.url + '/api/version')
            self.ollama = True
        except Exception:
            self.ollama = False

    @staticmethod
    def _get(u):
        with fetch(u, 5) as r:
            d = json.loads(r.read())
        if not isinstance(d, dict) or 'error' in d:
            raise ValueError('not available')
        return d

    @staticmethod
    def available(url=None):
        """Names of the local models that can be used right now."""
        r = []
        for u in [url] if url else ['http://127.0.0.1:1234', 'http://127.0.0.1:11434']:
            try:
                r += [
                    m['id']
                    for m in Model._get(re.sub(r'/v1/?$', '', u.rstrip('/')) + '/v1/models').get(
                        'data'
                    )
                    or []
                    if 'embed' not in m['id'].lower()
                ]
            except Exception:
                continue
        return list(dict.fromkeys(r))

    def warm(self):
        """LM Studio loads models on demand, but with a small context. Ask for a big enough one if we can."""
        if self.ollama:
            return
        try:
            m = next(
                x for x in self._get(self.url + '/api/v0/models')['data'] if x['id'] == self.name
            )
        except Exception:
            return
        if m.get('state') == 'loaded' and (m.get('loaded_context_length') or self.context) >= 12000:
            return
        lms = shutil.which('lms') or os.path.expanduser('~/.lmstudio/bin/lms')
        if not os.access(lms, os.X_OK) or self.name.startswith('-'):
            return
        try:
            if m.get('state') == 'loaded':
                subprocess.run(
                    [lms, 'unload', self.name],
                    timeout=60,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            subprocess.run(
                [lms, 'load', self.name, '--context-length', str(self.context), '-y'],
                timeout=300,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    def ask(self, messages, temp=0.3):
        if self.ollama:  # the native call is the only one that lets us set the context size
            u, body = (
                self.url + '/api/chat',
                {
                    'model': self.name,
                    'messages': messages,
                    'stream': False,
                    'options': {
                        'num_ctx': self.context,
                        'num_predict': self.max_tokens,
                        'temperature': temp,
                    },
                },
            )
        else:
            u, body = (
                self.url + '/v1/chat/completions',
                {
                    'model': self.name,
                    'messages': messages,
                    'stream': False,
                    'max_tokens': self.max_tokens,
                    'temperature': temp,
                },
            )
        err = ''
        for wait in (0, 5, 20):
            time.sleep(wait)
            try:
                q = urllib.request.Request(
                    u, json.dumps(body).encode(), {'Content-Type': 'application/json'}
                )
                with fetch(q, 900) as r:
                    d = json.loads(r.read())
                m = d['message'] if self.ollama else d['choices'][0]['message']
                return m.get('content') or ''
            except urllib.error.HTTPError as e:
                err = f'HTTP {e.code}: {e.read()[:300].decode(errors="replace")}'
            except Exception as e:
                err = str(e)
        raise Lost(f'the model server stopped answering ({err})')


# ---------- a model behind an API key ----------
_HERE = 'a server on this computer'
_WAITS = (5, 20, 60)
_NO_CREDIT = ('quota', 'billing', 'credit', 'spend_limit', 'usage_limit')
_UNREADABLE = 'the answer was not in the expected format'
_KEY_FILE = 1 << 16  # a longer file holds something else than a key


def _calls(text):
    # argparse quotes a value that it cannot read, unless this error is raised. It may be the key.
    if not re.fullmatch(r'[0-9]{1,9}', text) or not int(text):
        raise argparse.ArgumentTypeError('must be a whole number, 1 or more')
    return int(text)


def cloud_options(parser) -> None:
    """Adds --key-env, --key-file and --max-calls."""
    parser.add_argument('--key-env', metavar='NAME')
    parser.add_argument('--key-file', metavar='PATH')
    parser.add_argument('--max-calls', type=_calls, metavar='N')


def _inside(folder):
    while not os.path.samefile(folder, H):  # names differ in capitals on some disks
        up = os.path.dirname(folder)
        if up == folder:
            return False
        folder = up
    return True


def cloud_key(env, path) -> str:
    """The key, from a variable or a file. Leaves with a message that never quotes env, path or the
    key."""
    if env is not None:
        key = os.environ.pop(env, None)  # so that Java and git do not get it
        if key is None:
            sys.exit('The variable named by --key-env is not set.')
    else:
        try:
            # where the file is, and where a link to it is
            places = (os.path.realpath(path), os.path.realpath(os.path.dirname(path) or '.'))
            if _inside(os.path.dirname(places[0])) or _inside(places[1]):
                sys.exit(
                    'The file given with --key-file is in this folder. Keep the key outside it.'
                )
            with open(path, 'rb') as f:
                data = f.read(_KEY_FILE + 1)
        except (OSError, ValueError):
            sys.exit('The file given with --key-file cannot be read.')
        key = '' if len(data) > _KEY_FILE else data.decode('utf-8', 'replace')
    key = key.strip()
    if len(key) < 8 or not all('!' <= c <= '~' for c in key):
        sys.exit(
            'That is not a key: it needs at least 8 characters, '
            'all printable ASCII and without spaces.'
        )
    return key


def _unescaped(text, spans):
    """The text with one level of JSON escapes read, and where each character of it came from."""
    out, at, last = [], [], 0
    for m in re.finditer(r'\\(u[0-9a-fA-F]{4}|["\\/bfnrt])', text):
        e = m[1]
        # a key has no white space, so any white space stands for \n and the like
        c = chr(int(e[1:], 16)) if len(e) > 1 else ' ' if e in 'bfnrt' else e
        out += [text[last : m.start()], c]
        at += spans[last : m.start()] + [(spans[m.start()][0], spans[m.end() - 1][1])]
        last = m.end()
    return ''.join(out) + text[last:], at + spans[last:]


def _hide(text: str, key: str) -> str:
    """Every stretch of 8 or more characters that is also in the key becomes [key]. That counts in
    other letters, escaped as JSON or by repr, and across a <think> block, which read_choice takes
    out."""
    parts = {key[i : i + 8].lower() for i in range(len(key) - 7)}
    whole = (text, [(i, i + 1) for i in range(len(text))])
    thought = set()
    for m in re.finditer(r'(?s)<think>.*?(</think>|$)', text):
        thought.update(range(*m.span()))
    kept = [i for i in range(len(text)) if i not in thought]
    views = [whole, (''.join(text[i] for i in kept), [whole[1][i] for i in kept])]
    for view in views[:]:
        while True:
            read = _unescaped(*view)
            if read[0] == view[0]:
                break
            views.append(read)
            view = read
    shown = [(x, i) for i, c in enumerate(text) for x in repr(c)[1:-1]]  # as the log writes it
    views.append((''.join(x for x, _ in shown), [(i, i + 1) for _, i in shown]))
    hidden = bytearray(len(text))
    for view, at in views:
        for i in range(len(view) - 7):
            if view[i : i + 8].lower() in parts:
                a, b = at[i][0], at[i + 7][1]
                hidden[a:b] = b'\1' * (b - a)
    out, i = [], 0
    while i < len(text):
        j = i
        while j < len(text) and hidden[j] == hidden[i]:
            j += 1
        out.append('[key]' if hidden[i] else text[i:j])
        i = j
    return ''.join(out)


def _address(url):
    """Where the calls go, the host for people, and whether it is this computer. Leaves with a
    message if a key could not be sent there safely."""
    bad = '--url must be https, unless the server is on this computer.'
    try:
        u = urllib.parse.urlsplit(url)
        if '?' in url or '#' in url or '@' in u.netloc:
            sys.exit('--url must not have a user name, a password, a ? or a #.')
        host, _ = u.hostname, u.port  # a port that is no number raises
    except ValueError:
        sys.exit(bad)
    # urllib reads % escapes in a host, and urlsplit drops tabs:
    # what is checked must be what is called
    if any(c <= ' ' or '\x7f' <= c <= '\x9f' for c in url) or not re.fullmatch(
        r'(\[[0-9A-Fa-f:.]+\]|[^\[\]:%\\]+)(:[0-9]*)?', u.netloc
    ):
        sys.exit(bad)
    try:
        here = host == 'localhost' or ipaddress.ip_address(host).is_loopback
    except ValueError:
        here = False
    if u.scheme != 'https' and not (here and u.scheme == 'http'):
        sys.exit(bad)
    base = url.rstrip('/') + ('' if u.path.strip('/') else '/v1')
    return base + '/chat/completions', _HERE if here else host, here


class _Stays(urllib.request.HTTPRedirectHandler):
    """No redirect is followed: another address must never get the key."""

    def _stay(self, *a):
        return None

    http_error_301 = http_error_302 = http_error_303 = http_error_307 = http_error_308 = _stay


def _opener(local):
    direct = [urllib.request.ProxyHandler({})] if local else []
    return urllib.request.build_opener(_Stays, *direct)


def _game_over():
    """Whether this thread is a seat of a game that has ended. See _end."""
    return getattr(threading.current_thread(), '_game_over', False)


class Bill:
    """What the cloud calls of one run may use, and have used. Both seats share it."""

    def __init__(self, limit: int):
        self.calls = 0  # requests sent, also refused and repeated ones
        self._limit = limit
        self._sent = self._received = self._unknown = self._cut = 0
        self._stopped = ''  # why nothing more may be sent
        self._lock = threading.Lock()

    def take(self) -> None:
        """Counts one request before it is sent. Lost if the limit is reached."""
        with self._lock:
            if _game_over():
                raise _Ended('the game is over')
            if self._stopped:
                raise Lost(self._stopped)
            if self.calls >= self._limit:
                raise Lost(f'the limit of {self._limit} calls is reached. --max-calls allows more')
            self.calls += 1

    def _stop(self, why):
        with self._lock:
            self._stopped = self._stopped or why

    def add(self, usage, cut: bool) -> None:
        """The `usage` of an answer, and whether --max-tokens cut it off."""
        usage = usage if isinstance(usage, dict) else {}
        n = [usage.get('prompt_tokens'), usage.get('completion_tokens')]
        with self._lock:
            if all(type(x) is int and x >= 0 for x in n):
                self._sent += n[0]
                self._received += n[1]
            else:
                self._unknown += 1
            self._cut += bool(cut)

    def _counts(self):
        return dict(
            calls=self.calls,
            sent=self._sent,
            received=self._received,
            unknown=self._unknown,
            cut=self._cut,
        )

    def line(self, host: str) -> str:
        """For the end of a run."""
        calls = f'{self.calls} call' + ('' if self.calls == 1 else 's')
        s = f'Cloud: {calls} to {host}, at most {self._limit}.'
        if self._sent or self._received:
            s += f' {self._sent:,} tokens sent, {self._received:,} received.'
        if self._cut:
            were = 'reply was' if self._cut == 1 else 'replies were'
            s += f' {self._cut} {were} cut off by --max-tokens.'
        if self._unknown:
            one = self._unknown == 1
            s += (
                f' {self._unknown} answer{"" if one else "s"} did not say how many tokens '
                f'{"it" if one else "they"} used.'
            )
        return s


def _refusal(body):
    """The message of an error from a service, and its type and codes."""
    try:
        d = json.loads(body)
        d = d[0] if isinstance(d, list) else d
        e = d['error'] if isinstance(d.get('error'), dict) else d
        details = e.get('details')
        codes = [e.get('type'), e.get('code')]
        codes.append(details.get('error_code') if isinstance(details, dict) else None)
        text = e.get('message')
        return text if isinstance(text, str) else '', [str(c).lower() for c in codes]
    except Exception:
        return '', []


class Cloud:
    """A model behind an API key. Used in place of a Model."""

    ollama = False

    def __init__(self, url: str, name: str, key: str, max_tokens: int, bill: Bill):
        self._url, self.host, local = _address(url)
        self.name, self._key, self._max_tokens, self._bill = name, key, max_tokens, bill
        self.temperature = True  # False once the service has refused one
        self.problem = ''  # why it gave up, or ''
        self._field = 'max_tokens'
        self._open = _opener(local).open
        self._lock = threading.Lock()

    def _plain(self, text):
        """A text of the service or of an exception, fit to be shown: one line, without the key."""
        text = _hide(str(text), self._key).encode('utf-8', 'replace').decode()
        return ' '.join(clean(text).splitlines())[:200]

    def _give_up(self, why):
        self.problem = why
        self._bill._stop(why)

    def _refused(self, e):
        """For an HTTP error: the message, whether to try again, the wait that was asked for, and
        the error text if it may be about a field of the request."""
        try:
            body = e.read()
        except Exception:
            body = b''
        e.close()
        status = e.code
        text, codes = _refusal(body)
        said = self._plain(text)
        said = f': {said}' if said else ''
        low, wait = text.lower(), None
        if (
            status == 402
            or any(w in c for c in codes for w in _NO_CREDIT)
            or status == 400
            and ('credit balance' in low or 'spend limit' in low)
        ):
            message = 'says that this key has no credit left, or has reached its spending limit'
        elif status in (401, 403):
            message = f'refused the key (HTTP {status})'
        elif status == 404 or 'model_not_found' in codes:
            message = f'has no model named {self.name}, or --url is not its address (HTTP {status})'
        elif status == 429:
            asked = (e.headers.get('Retry-After') or '').strip()
            if re.fullmatch(r'[0-9]+(\.[0-9]+)?', asked):
                wait = float(asked)
            message = 'limits how fast this key may ask, and waiting did not help'
            return f'{self.host} {message}', True, wait, ''
        elif 300 <= status < 400:
            message = 'sent the call to another address, which is never followed. Check --url'
        elif 400 <= status < 500 and status != 408:
            about = low if status in (400, 422) else ''
            return f'{self.host} refused the call (HTTP {status}){said}', False, None, about
        else:
            return f'the model server stopped answering (HTTP {status}{said})', True, None, ''
        return f'{self.host} {message}', False, None, ''

    def _send(self, body):
        """One request. The reply and None, or None and what _refused gives."""
        q = urllib.request.Request(
            self._url,
            json.dumps(body).encode(),
            {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + self._key,
                'User-Agent': 'magic-table',
            },
        )

        def stopped(why):
            return None, (f'the model server stopped answering ({why})', True, None, '')

        try:
            with self._open(q, timeout=300) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            return None, self._refused(e)
        except OSError as e:  # urllib's URLError is one
            reason = getattr(e, 'reason', e)
            if isinstance(reason, ssl.SSLCertVerificationError):
                message = (
                    f'the certificate of {self.host} could not be checked. With Python from '
                    'python.org, run "Install Certificates.command" once'
                )
                return None, (message, False, None, '')
            if isinstance(reason, socket.timeout):
                return stopped('no answer in time')
            return stopped(self._plain(reason))
        except Exception:  # its text can quote what was sent or received
            return stopped(_UNREADABLE)
        d = choice = reply = None
        try:
            d = json.loads(raw)
            choice = d['choices'][0]
            reply = choice['message'].get('content') or ''
        except Exception:
            pass
        d, choice = (x if isinstance(x, dict) else {} for x in (d, choice))
        self._bill.add(d.get('usage'), choice.get('finish_reason') == 'length')
        if not isinstance(reply, str):
            return stopped(_UNREADABLE)
        # hidden here, before anything cuts or logs it
        return _hide(reply, self._key).encode('utf-8', 'replace').decode(), None

    def ask(self, messages, temp=0.3):
        tries = 0
        while True:
            try:
                self._bill.take()
            except Lost as e:
                if not _game_over():
                    self._give_up(str(e))
                raise
            field, warm = self._field, self.temperature
            body = {'model': self.name, 'messages': messages, 'stream': False}
            body[field] = self._max_tokens
            if warm:
                body['temperature'] = temp
            reply, trouble = self._send(body)
            if trouble is None:
                return reply
            message, again, wait, about = trouble
            changed = False
            with self._lock:
                if warm and 'temperature' in about:
                    if self.temperature:
                        self.temperature = False
                        print(
                            f'{clean(self.name)} does not take a temperature, so it is left out. '
                            'Its answers may vary more or less than those of other models.',
                            flush=True,
                        )
                    changed = True
                if field == 'max_tokens' and 'max_completion_tokens' in about:
                    self._field = 'max_completion_tokens'
                    changed = True
            if changed:
                continue
            if again and tries < len(_WAITS) and (wait is None or wait <= 60):
                time.sleep(_WAITS[tries] if wait is None else wait)
                tries += 1
                continue
            self._give_up(message)
            raise Lost(message)


def read_choice(text):
    """Pull the picks and plan out of a reply, tolerating chatter around the JSON. None if there is no answer."""
    text = re.sub(r'(?s)<think>.*?(</think>|$)', '', text).strip()
    for m in reversed(list(re.finditer(r'(?s)\{[^{}]*\}', text))):
        try:
            d = json.loads(m[0])
        except ValueError:
            continue
        c = d.get('choice')
        if isinstance(c, (int, str)):
            c = [c]
        try:
            return [int(x) for x in c], clean(d.get('plan')), clean(d.get('reason'))
        except (TypeError, ValueError):
            continue
    m = re.search(r'"?choice"?\s*[:=]\s*(\[[\d,\s]*\]|\d+)', text) or re.fullmatch(
        r'\W*(\d+)\W*', text
    )
    return ([int(x) for x in re.findall(r'\d+', m[1])], '', '') if m else None


# ---------- one seat ----------
class Seat:
    def __init__(self, port, key, name, model, show, coach=True, votes=1, target_first=False):
        self.port, self.key, self.name, self.model, self.show, self.coach, self.votes = (
            port,
            key,
            name,
            model,
            show,
            coach and model is not None,
            votes,
        )
        self.target_first = target_first
        self.plan, self.events, self.state, self.cards, self.seen = '', [], '', {}, {}
        self.shown = set()  # names the opponent has shown in this game
        self.facts, self.lethal, self.win = [], set(), None
        self.turns = {}  # as viewer.turn_owners gives
        self.n = dict(decisions=0, asked=0, bad=0, fallback=0, helped=0)
        if target_first:  # only then, so that no other summary.json changes
            self.n['target_first'] = dict(attacks=0, walker=0, failed=0)
        self.t = 0.0
        self.log = []
        self.d = 'D0'
        self.deck = []
        self.rec = None
        self._given = {}  # (question, labels picked) -> times given since the board changed

    def send(self, *cmds):
        while True:
            s = socket.create_connection(('127.0.0.1', self.port), timeout=600)
            s.sendall(
                ('\n'.join([self.key, *([self.d, *cmds] if cmds else [])]) + '\n\x04\n').encode()
            )
            b = b''
            while True:
                x = s.recv(65536)
                if not x:
                    break
                b += x
            s.close()
            t = b.decode(errors='replace')
            m = re.findall(r'>>> DECISION (D\d+)', t)
            if m:
                self.d = m[-1]
            if t.startswith('(still waiting'):
                cmds = ()
                continue
            return t

    def card(self, name):
        """Rules text of a card, looked up once."""
        if name not in self.cards:
            t = self.send('card ' + name)
            m = [l for l in t.split('\n') if ' | ' in l and not l.startswith('  ')]
            self.cards[name] = m[0].strip() if m else ''
        return self.cards[name]

    def parse(self, t):
        """Split a server printout into events, board and the question being asked."""
        self.turns.update(viewer.turn_owners(t))
        lines = [l for l in t.split('\n') if not l.startswith('>>>')]
        if any(l.startswith('  | ') for l in lines):  # something happened
            self._given.clear()
        self.events += [
            l[4:] if l.startswith('  | ') else l.strip()
            for l in lines
            if l.startswith('  | ') or 'REVEALED' in l
        ]
        self.events = self.events[-30:]
        heads = [i for i, l in enumerate(lines) if l.startswith('== Turn') or l.startswith('? ')]
        if not heads:
            return None
        for i, l in enumerate(lines):
            if l.startswith('== Turn'):
                j = i + 1
                while (
                    j < len(lines)
                    and re.match(r'  \S', lines[j])
                    and not lines[j].startswith('  | ')
                    and not lines[j].startswith('  > ')
                ):
                    j += 1
                board = '\n'.join(lines[i:j])
                if board != self.state:
                    self._given.clear()
                self.state = board
        h = heads[-1]
        opts = [m[1] for m in (re.match(r'    #\d+ (.*)$', l) for l in lines[h:]) if m]
        if lines[h].startswith('== Turn'):
            return dict(kind='act', q='', opts=opts, lo=1, hi=1)
        title = lines[h][2:]
        m = re.search(r'\[choose (\d+)(?:\.\.(\d+))?\]\s*$', title)
        lo = int(m[1]) if m else 1
        hi = int(m[2] or m[1]) if m else 1
        return dict(
            kind='pick' if opts else 'name',
            q=re.sub(r'\s*\[choose [\d.]+\]\s*$', '', title),
            opts=opts,
            lo=lo,
            hi=hi,
            harm='  HARMFUL' in lines,
            good='  HELPFUL' in lines,
            burn=next(
                ([int(x) for x in l.split()[1:]] for l in lines if l.startswith('  BURN ')), None
            ),
        )

    def own(self, text):
        """The text as a person reads it: turns are the players' own."""
        foe = 'Ben' if self.name == 'Ada' else 'Ada'

        def line(m):
            return viewer.own_turn(self.turns, int(m[1])) or f"{m[2]}'s turn"

        def board(m):
            whose = self.name if m[2] == 'MINE' else foe
            on = viewer.own_turn(self.turns, int(m[1])) or f"{whose}'s turn"
            return f'== {on} ({m[2]})'

        text = re.sub(f'(?m)^{viewer.TURN}$', line, text)
        return re.sub(r'(?m)^== Turn ([0-9]+) \((MINE|THEIRS)\)', board, text)

    def _has_type(self, name, types):
        """Whether the type line of the card's rules text has one of these types."""
        f = self.card(name).split(' | ')
        return len(f) > 2 and not set(types).isdisjoint(f[2].split())

    def unless(self, p: dict, m: list) -> tuple[int, str, list[int]] | None:
        """For a discard of N cards or 1 of a type: how many cards, the type, and which options have it.
        None for any other question."""
        q = re.fullmatch(r'DISCARD (\d+), or 1 of type (\S+)', p['q'])
        types = q[2].split('/') if q else []
        if not q or not _TYPES.issuperset(types):
            return None
        have = [
            i for i, (l, _) in enumerate(m) if self._has_type(re.sub(_AFTER_NAME, '', l), types)
        ]
        return min(int(q[1]), len(m)), q[2], have

    def castable(self, hand: list[str]) -> bool:
        """Whether the lands in this hand make the colors of at least one of its cheap cards. True if it has none."""
        lands, cheap = [], []  # per land: its colors, and its colors for a creature spell
        for n in hand:
            cost, kind, text = (f.strip() for f in (self.card(n).split('|', 3) + ['', '', ''])[1:4])
            symbols = re.findall(r'\{([^{}]*)\}', cost)
            if 'Land' in kind.split():
                basic = {c for t, c in _BASIC.items() if t in kind.split()}
                if not basic and not text:  # when in doubt, the hand is kept
                    basic = set('WUBRG')
                other, creature = set(basic), set(basic)
                for line in re.split(r'\\n|\n', text):  # the table prints a line break as \n
                    if re.search('any color|basic land type', line):
                        made = set('WUBRG')
                    else:
                        adds = ' '.join(re.findall(r'\bAdd\b[^.]*', line))
                        made = set('WUBRG') & set(''.join(re.findall(r'\{([^{}]*)\}', adds)))
                    creature |= made
                    if 'only to cast a creature spell' not in line:
                        other |= made
                lands.append((other, creature))
                continue
            value = 0  # the mana value, with X as 0
            for s in symbols:
                first = s.split('/')[0]
                value += 0 if s == 'X' else int(first) if first.isdigit() else 1
            if value <= 3:
                colors = [set(s) & set('WUBRG') for s in symbols]
                cheap.append(([c for c in colors if c], 'Creature' in kind.split()))

        def pays(i, cost, creature, paid, tried):
            """Find a land for symbol i, moving the symbols that have one to other lands if needed."""
            for j, land in enumerate(lands):
                if j not in tried and cost[i] & land[creature]:
                    tried.add(j)
                    if j not in paid or pays(paid[j], cost, creature, paid, tried):
                        paid[j] = i
                        return True
            return False

        for cost, creature in cheap:
            paid = {}  # land -> the symbol it pays for
            if all(pays(i, cost, creature, paid, set()) for i in range(len(cost))):
                return True
        return not cheap

    def x_for(self, card):
        """The largest X we can pay for."""
        f = (card.split(' | ') + ['', ''])[1]
        mine = next((l for l in self.state.split('\n') if l.startswith('  MINE')), '')
        have = sum(
            int(n) for l, n in re.findall(r'([^{},]+)=(\d+)', mine.split('}')[0]) if '(T)' not in l
        ) + int((re.search(r'pool (\d+)', self.state) or [0, 0])[1])
        fixed = sum(
            int(z) if z.isdigit() else 1 for z in re.findall(r'\{([^{}]+)\}', f) if z != 'X'
        )
        return max(0, (have - fixed) // max(1, f.count('{X}')))

    def names_in_play(self):
        """Every card name mentioned on the board, in hand, on the stack or in graveyards."""
        s, r = self.state, []
        known = set(self.deck) | {k for k in self.seen}
        for n in sorted(known, key=lambda n: (-len(n), n)):
            if n in s or any(n in e for e in self.events[-8:]):
                r.append(n)
        return r

    def notice(self):
        """Learn the names of opponent cards from the public record."""
        for l in self.state.split('\n'):
            if l.startswith(('  THEIRS', '  THEIR GY')):
                names = re.findall(r'[{,] ?([^{}=]+?)(?:<[^>]*>)?(?:\(T\))?=\d+', l)
                names += re.findall(
                    r'(?:\||;|\],? ?|id\d+,?) ?([A-Z][^|\[\]{}=]*?) (?:-?\d+/-?\d+|loyalty \d+|\[)',
                    l,
                )
                for x in names:
                    self.seen.setdefault(x.strip(), 1)
                    self.shown.add(x.strip())
            if l.startswith('  STACK: ') and ' by ' in l:
                self.seen.setdefault(l[9:].split(' by ')[0], 1)
                # the stack also holds our own cards, and a card's name can have " by " in it
                cast = re.match(r'  STACK: (.+?) by (Ada|Ben) - ', l)
                if cast and cast[2] != self.name:
                    self.shown.add(cast[1])

    def _harm(self, p):
        """Damage to exactly one target. With several the amount may be divided."""
        return bool(
            p['q'].startswith('TARGET')
            and p.get('harm')
            and p.get('burn')
            and p['lo'] == p['hi'] == 1
        )

    def _side(self, p, label):
        """Whose a damage target is, as the table writes it or as `spell` does: 0 the opponent,
        1 something of theirs, 2 this player, 3 something of ours. None for anything else."""
        text = f'deal {p["burn"][0]} damage to '
        if label.startswith(text):
            rest = label.removeprefix(text)
            starts = ('your opponent', "the opponent's ", 'yourself', 'your own ')
            return next(i for i, x in enumerate(starts) if rest.startswith(x))
        if label.strip() == ('Ben' if self.name == 'Ada' else 'Ada'):
            return 0
        if label.strip() == self.name:
            return 2
        if '[mine' in label:
            return 3
        return 1 if '[theirs' in label else None

    def order(self, p: dict, m: list) -> list:
        """A damage menu with the opponent's side first. Any other menu as it is."""
        if not self._harm(p):
            return m
        # anything that is on neither side stays at the end
        row = lambda option: self._side(p, option[0])
        return sorted(m, key=lambda option: 4 if row(option) is None else row(option))

    def spell(self, p: dict, label: str) -> str:
        """A damage target in full. Any other label as it is."""
        if not self._harm(p) or label.startswith(f'deal {p["burn"][0]} damage to '):
            return label
        side = self._side(p, label)
        if side is None:
            return label
        whom = ('your opponent', "the opponent's " + label, 'yourself', 'your own ' + label)[side]
        return f'deal {p["burn"][0]} damage to {whom}'

    def ask_who(self, p: dict, m: list) -> str | None:
        """The question for a damage target. None if today's question stays, also when `spell` cannot spell out every option of m."""
        source = re.match(r'TARGET for (.+?): ', p['q'])
        if not self._harm(p) or not source:
            return None
        # "you" on the menu under this question gets "you" for an answer
        full = f'deal {p["burn"][0]} damage to '
        if not all(self.spell(p, label).startswith(full) for label, _ in m):
            return None
        card = self.card(source[1])
        if not card:
            return None
        kind = (card.split(' | ') + ['', ''])[2]
        verb = 'cast' if 'Instant' in kind or 'Sorcery' in kind else 'used'
        return f'You already {verb} {source[1]}. Who takes the {p["burn"][0]} damage?'

    def rules(self) -> str:
        """The rules text in two lists, split by self.shown."""
        ruled = [(n, c) for n, c in ((n, self.card(n)) for n in self.names_in_play()) if c]
        lists = (
            ('your cards', [c for n, c in ruled if n in self.deck or n not in self.shown]),
            ('cards your opponent has shown', [c for n, c in ruled if n in self.shown]),
        )
        return '\n\n'.join(
            f'Rules text of {whose} (name | cost | type | power/toughness | text):\n'
            + '\n'.join(cards)
            for whose, cards in lists
            if cards
        )

    def menu(self, p):
        """Numbered (label, command) pairs. The model only ever picks numbers."""
        if p['kind'] == 'act':
            phase = re.search(r'\((MINE|THEIRS)\) (\w+)', self.state)
            mine = phase and phase[1] == 'MINE'
            step = phase[2] if phase else ''
            stack = [l for l in self.state.split('\n') if l.startswith('  STACK: ')]
            m, dup = [], set()
            for o in p['opts']:
                plain = re.sub(r'\s+id\d+$', '', o)
                if plain in dup:
                    continue
                dup.add(plain)
                m.append((plain, o))
            if stack:
                m.append(('do not respond, let it resolve', 'ok'))
            elif mine and step == 'MAIN1':
                m += [
                    ('done here, go to combat (you can still cast spells after combat)', 'next'),
                    ('end the turn now without attacking', 'turn'),
                ]
            elif mine and step == 'MAIN2':
                m.append(('end the turn', 'turn'))
            elif mine:
                m.append(('continue without playing anything', 'pass'))
            else:
                m += [
                    ('do nothing now', 'pass'),
                    ('do nothing for the rest of their turn unless they cast something', 'next'),
                ]
            return m
        if p['kind'] == 'pick' and p['q'].startswith(
            'X for '
        ):  # only offer X values we can pay for
            top = self.x_for(self.card(p['q'][6:].strip()))
            return [(f'X = {o}', f'#{i}') for i, o in enumerate(p['opts']) if int(o) <= top]
        if p['kind'] == 'pick':
            return self.order(p, [(o, f'#{i}') for i, o in enumerate(p['opts'])])
        if (
            'creature' in p['q'].lower() and 'name' not in p['q'].lower()
        ):  # a creature type: offer the types in our own deck
            c = {}
            for n in self.deck:
                t = self.card(n).split(' | ')
                t = next((x for x in t if 'Creature' in x), '')
                for x in re.split(r'\s+', t.split(' - ')[-1].strip()) if ' - ' in t else []:
                    c[x] = c.get(x, 0) + self.count.get(n, 1)
            return [(x, x) for x in sorted(c, key=c.get, reverse=True)[:12]] or [('Human', 'Human')]
        r = [x for x in self.seen if 'Token' not in x] + self.deck
        if p['q'].startswith('NAME a card') and p['q'].endswith(': Land'):
            r = [x for x in r if self._has_type(x, ['Land'])]
            r = r or ['Plains', 'Island', 'Swamp', 'Mountain', 'Forest']
        return [(x, x) for x in dict.fromkeys(r)][:40]

    def study(self, p):
        """Ask the table for combat arithmetic when a fight is possible."""
        self.facts, self.lethal, self.win = [], set(), None
        if not self.coach or not (p['kind'] == 'act' or p['q'].startswith(('ATTACK', 'BLOCKS'))):
            return
        for l in self.send('facts').split('\n'):
            if l.startswith('  FACT '):
                self.facts.append(l[7:])
            if l.startswith('  LETHAL'):
                self.lethal = set(l.split()[1:])
            if l.startswith('  WINCAST ') and not self.win:
                self.win = l[10:].strip()

    def guard(self, p, m):
        """Remove choices that are almost never right. Returns the shorter menu."""
        if not self.coach:
            return m
        if (
            p['q'].startswith('KEEP?') and len(m) == 2
        ):  # sensible hands are kept, hopeless ones are not
            rest = p['q'].split('|', 1)[-1].strip().rstrip(',') + ','
            hand = []
            for n in sorted(self.deck, key=len, reverse=True):
                k = rest.count(n + ',')
                hand += [n] * k
                rest = rest.replace(n + ',', '')
            land = sum(
                ' | Land' in self.card(n) or 'Land |' in self.card(n) or 'Land -' in self.card(n)
                for n in hand
            )
            # after a mulligan the table already shows the smaller hand, and says bottom 0
            size = len(hand) - int((re.search(r'bottom (\d+)', p['q']) or [0, 0])[1])
            if hand:
                self.n['helped'] += 1
                # a small hand is kept for one land: another mulligan costs more than a wrong color
                keep = land if size <= 5 else 2 <= land <= 5 and self.castable(hand)
                return [x for x in m if x[0] == ('yes' if keep else 'no')] or m
        full = m
        mine = '(MINE)' in self.state.split('\n')[0]
        if p['kind'] == 'act' and mine and 'STACK:' not in self.state:
            land = [x for x in m if x[0].startswith('play ')]
            if self.lethal and 'MAIN1' in self.state.split('\n')[0]:
                m = [x for x in m if x[1] == 'next']  # go and win
            elif land:
                m = land  # always make the land drop, and make it first
            else:
                m = [
                    x for x in m if x[1] != 'turn' or 'MAIN1' not in self.state.split('\n')[0]
                ]  # never skip the attack step by accident
        elif p['q'].startswith('ATTACK'):
            m = [x for x in m if not re.search(r' 0/\d+ ', x[0].split(' -> ')[0] + ' ')]
            if self.lethal:
                m = [
                    x
                    for x in m
                    if x[0].endswith('-> player')
                    and any(re.search(rf'{i}\b', x[0]) for i in self.lethal)
                ]
        elif p['q'].startswith('X for ') and len(m) > 1:
            m = [x for x in m if x[0] != 'X = 0']  # it wastes the card
        elif p['q'].startswith('TARGET') and (p['harm'] or p['good']):
            own = lambda x: '[mine' in x[0] or x[0].strip() == self.name
            keep = [x for x in m if own(x) != p['harm']]  # hurt theirs, help ours
            if len(keep) >= max(1, p['lo']):
                m = keep
        if p['kind'] == 'act':  # an X spell for X = 0 wastes the card
            m = [
                x
                for x in m
                if not (
                    x[0].startswith('cast ')
                    and '{X}' in x[0]
                    and self.x_for(self.card(re.match(r'cast (.+?) \{', x[0])[1])) < 1
                )
            ]
        if p['kind'] == 'act' and self.win and not self.lethal:
            m = [x for x in full if x[1].strip() == self.win] or m  # burn them out
        if (
            p['q'].startswith('TARGET')
            and p.get('burn')
            and p['burn'][0] + p['burn'][1] >= p['burn'][2]
        ):
            m = [x for x in full if x[0].strip() == ('Ben' if self.name == 'Ada' else 'Ada')] or m
        if not m:
            m = full
        if len(m) < len(full):
            self.n['helped'] += 1
        return m

    def fresh(self, p: dict, m: list) -> list:
        """The menu without answers that have led nowhere REPEATS times."""
        if p['kind'] == 'act' or self.model is None:
            return m
        worn = [a for (q, a), k in self._given.items() if q == p['q'] and k >= REPEATS]
        if not worn:
            return m
        u = self.unless(p, m)
        typed = {m[i][0] for i in u[2]} if u else set()
        for answer in worn:
            rest = [x for x in m if x[0] not in answer]
            if u:  # without a card of the type, it takes N cards
                need = 1 if any(x[0] in typed for x in rest) else u[0]
            else:
                need = max(1, min(p['lo'], len(m)))
            if len(rest) < need:
                continue
            self.log += [
                f'   off the menu, chosen {REPEATS} times and nothing changed: {l}'
                for l, _ in m
                if l in answer
            ]
            m = rest
        return m

    def fallback(self, p, m):
        """The safest legal answer when the model cannot give one."""
        if p['kind'] == 'act':
            return [
                next(
                    (i for i, x in enumerate(m) if x[1] in ('ok', 'next', 'pass', 'turn')),
                    len(m) - 1,
                )
            ]
        u = self.unless(p, m)
        return list(range(u[0] if u else min(p['lo'], len(m))))

    def automatic(self, p, m):
        """Answers that need no thought, to save time."""
        if p['kind'] == 'act' and not p['opts']:
            return [0]
        if p['kind'] == 'act' and self.coach and len(m) == 1:
            return [0]
        if self.coach and p['q'].startswith('KEEP?') and len(m) == 1:
            return [0]
        if self.coach and self.lethal and p['q'].startswith('ATTACK'):
            return list(range(len(m)))
        if p['kind'] != 'act' and p['lo'] == p['hi'] and len(m) <= p['lo']:
            return list(range(len(m)))
        return None

    def you(self, text):
        """The text as this seat's model reads it: "you" and "opponent" in place of names and sides."""
        foe = 'Ben' if self.name == 'Ada' else 'Ada'
        # card names that hold a player's name are set aside, so nothing below touches them
        cards = sorted(
            (
                n
                for n in {*self.deck, *self.seen, *self.cards}
                if re.search(r'\b(Ada|Ben)\b', n)
            ),
            key=len,
            reverse=True,
        )
        for i, n in enumerate(cards):
            text = text.replace(n, f'\x00{i}\x00')
        text = re.sub(
            r'(?m)^== Turn.*$',
            lambda t: t[0]
            .replace('(MINE)', '(YOUR TURN)')
            .replace('(THEIRS)', "(OPPONENT'S TURN)")
            .replace('| me ', '| you ')
            .replace('| them ', '| opponent '),
            text,
        )
        sides = {
            'MINE {': 'YOU {',
            'THEIRS {': 'OPPONENT {',
            'MY GY': 'YOUR GY',
            'THEIR GY': 'OPPONENT GY',
            'MY HAND': 'YOUR HAND',
        }
        text = re.sub(
            r'(?m)^  (MINE \{|THEIRS \{|MY GY|THEIR GY|MY HAND)', lambda t: '  ' + sides[t[1]], text
        )
        text = text.replace('[mine', '[yours').replace('[theirs', "[opponent's")
        text = re.sub(r'(?m)-> player$', '-> opponent', text)
        text = text.replace('REVEALED (their', "REVEALED (opponent's")
        for old, new in (
            (rf'{self.name} has', 'you have'),
            (rf'{self.name} discards', 'you discard'),
            (rf"{self.name}'s", 'your'),
            (rf"{foe}'s", "opponent's"),
            (self.name, 'you'),
            (foe, 'opponent'),
        ):
            text = re.sub(rf'\b{old}\b', new, text)
        for i, n in enumerate(cards):
            text = text.replace(f'\x00{i}\x00', n)
        return text

    def prompt(self, p, m):
        x = [f'Your deck: {self.decktext}']
        rules = self.rules()
        if rules:
            x.append(rules)
        if self.events:
            x.append('Recent events, oldest first:\n' + self.you('\n'.join(self.events[-18:])))
        x.append('Board:\n' + self.you(self.state))
        if self.facts:
            x.append(
                'Worked out for you (exact, but ignores tricks they may hold):\n'
                + '\n'.join(self.facts)
            )
        if self.plan:
            x.append('Your plan from last time: ' + self.plan)
        u = self.unless(p, m)
        marks = {}
        if p['kind'] == 'act':
            q = 'What do you do now? Choose exactly one.'
        elif u:
            n, kind, have = u
            marks = {i: f' ({kind}, enough alone)' for i in have}
            if have:
                q = f'Discard {_cards(n)}, or just 1 {kind} card.\nChoose ' + (
                    f'from 1 to {n}.' if n > 1 else 'exactly 1.'
                )
            else:
                short = f' You have no {kind} card, so 1 card is not enough.' if n > 1 else ''
                q = f'Discard {_cards(n)}.{short}\nChoose exactly {n}.'
        else:
            asked = self.ask_who(p, m) or f"You decide: {self.you(p['q'])}"
            q = f'{asked}\nChoose ' + (
                f"exactly {p['lo']}."
                if p['lo'] == p['hi']
                else f"from {p['lo']} to {p['hi']}"
                + (' (use [] for none).' if p['lo'] == 0 else '.')
            )
        menu = (
            f'{i + 1}. {self.you(self.spell(p, l))}{marks.get(i, "")}' for i, (l, _) in enumerate(m)
        )
        x.append(q + '\n' + '\n'.join(menu))
        return '\n\n'.join(x)

    @staticmethod
    def zero(p, c):
        """Menus are numbered from 1 for the pilot. 0 means none where none is allowed."""
        return [] if p['lo'] == 0 and c == [0] else [i - 1 for i in c]

    def check(self, p, m, c):
        c = list(dict.fromkeys(c))
        lo, hi = min(p['lo'], len(m)), min(p['hi'], len(m))
        if any(i < 0 or i >= len(m) for i in c):
            return f'{[i + 1 for i in c]} is not on the menu. Use numbers from 1 to {len(m)}.'
        u = self.unless(p, m)
        if u:  # say what the table would refuse, before it is sent
            n, kind, have = u
            if len(c) == n or len(c) == 1 and c[0] in have:
                return None
            if have:
                rule = f'Discard {_cards(n)}, or 1 {kind} card.'
            else:
                rule = f'Discard {_cards(n)}: you have no {kind} card.'
            if have and len(c) == 1:
                return f'{re.sub(_AFTER_NAME, "", m[c[0]][0])} is not a {kind} card. {rule}'
            return f'You chose {_cards(len(c))}. {rule}'
        if not lo <= len(c) <= hi:
            return f'You chose {len(c)} options, but must choose ' + (
                f'exactly {lo}.' if lo == hi else f'{lo} to {hi}.'
            )
        if p['q'].startswith('ATTACK'):
            ids = [re.sub(r' -> .*', '', m[i][0]) for i in c]
            if len(set(ids)) < len(ids):
                return 'Each creature can attack only one target.'
        if p['q'].startswith('BLOCKS') and c:
            pairs = [m[i][0].split(' blocks ', 1) for i in c]
            who = [x[0] for x in pairs]
            if len(set(who)) < len(who):
                return 'Each creature can block only one attacker.'
            for _, a in pairs:
                need = re.search(r'\(needs (\d+) blockers\)', a)
                if need and sum(x[1] == a for x in pairs) < int(need[1]):
                    return f"{a.split(' id')[0]} can only be blocked by {need[1]} creatures together. Pick {need[1]} for it, or do not block it."
        return None

    def decide(self, p, m):
        a = self.automatic(p, m)
        if a is not None:
            return a, 'automatic'
        text = self.prompt(p, m)
        if self.model is None:  # a person
            print('\n' + self.own('\n'.join(self.events[-10:]) + '\n\n' + self.state))
            self.events = []
            print(
                '\n'
                + (p['q'] or 'Your move')
                + (
                    f"  (choose {p['lo']} to {p['hi']}, separated by spaces; blank for none)"
                    if p['kind'] != 'act'
                    else '  (or: card NAME)'
                )
            )
            for i, (l, _) in enumerate(m, 1):
                print(f'  {i}. {l}')
            while True:
                s = input('> ').strip()
                if s.lower().startswith('card '):
                    print(self.card(s[5:].strip()) or 'no such card')
                    continue
                if re.search(r'[^\d\s,]', s):
                    print('Type the numbers of your choices.')
                    continue
                c = self.zero(p, [int(z) for z in re.findall(r'\d+', s)])
                e = self.check(p, m, c)
                if e:
                    print(e)
                    continue
                return c, 'you'
        answered = None
        if (
            self.target_first
            and self.coach
            and p['q'].startswith('ATTACK')
            and any(' -> ' in l and not l.endswith('-> player') for l, _ in m)
        ):
            answered = self._ask_target_first(p, m, text)
        answered = answered or self._vote(p, m, text)
        if answered[0] is None:
            self.n['fallback'] += 1
            return self.fallback(p, m), 'FALLBACK: no usable answer'
        picks, why, self.plan = answered
        return picks, why

    def _vote(self, p, m, text):
        """One question, with its votes and retries: the picks, the reason and the plan. The
        picks are None if no reply could be used."""
        base = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': text}]
        msgs = base
        tally = {}
        votes = max(1, self.votes)
        good = 0
        for k in range(votes + 2):
            self.n['asked'] += 1
            t0 = time.time()
            reply = self.model.ask(msgs, 0.3 if votes == 1 else 0.8)
            self.t += time.time() - t0
            r = read_choice(reply)
            r = r and (self.zero(p, r[0]), *r[1:])
            e = 'No JSON answer found.' if r is None else self.check(p, m, r[0])
            if e:
                self.n['bad'] += 1
                self.log.append(f'   bad reply ({e}): {reply[-300:]!r}')
                msgs = base + [
                    {'role': 'assistant', 'content': reply[-500:] or '(empty)'},
                    {'role': 'user', 'content': self.you(e) + ' Reply again with only the JSON.'},
                ]
                continue
            msgs = base
            good += 1
            key = tuple(sorted(set(r[0])))
            v = tally.setdefault(key, [0, r])
            v[0] += 1
            ranked = sorted((x[0] for x in tally.values()), reverse=True) + [0]
            if good >= votes or ranked[0] > ranked[1] + votes - good:
                break  # nobody can catch up
        if tally:
            key, (n, r) = max(tally.items(), key=lambda x: x[1][0])
            why = (f'{n} of {good} votes: ' if votes > 1 else '') + r[2][:300]
            return list(key), why, r[1][:300]
        return None, '', ''

    def _ask_target_first(self, p, m, text):
        """An attack as two questions (spec 079), answered as `_vote` would answer it on today's
        menu. None if it is to be asked as today."""
        menu = [(self.you(self.spell(p, l)), cmd) for l, cmd in m]
        old = types.SimpleNamespace(
            name='',
            label='',
            mode='help',
            question=p,
            menus={'today': menu},
            prompts={'today': text},
        )
        steps = _steps()
        try:
            case = steps._case(old)
        except ValueError as e:
            self.log.append(f'   target first: not asked ({e})')
            return None

        def ask(prompt, labels, lo, hi):
            question = dict(kind='pick', q='', lo=lo, hi=hi)
            return self._vote(question, [(x, x) for x in labels], prompt)

        counts = self.n['target_first']
        picks, why, _ = ask(steps.target_prompt(case), case.targets, 1, 1)
        sent = None
        if picks is not None:
            target = case.targets[picks[0]]
            creatures = steps._creatures(case, target)
            prompt = steps.creatures_prompt(case, target)
            sent, why_sent, plan = ask(prompt, creatures, 0, len(creatures))
            counts['walker'] += picks != [0]
        counts['attacks'] += 1
        if sent is None:
            counts['failed'] += 1
            return None, '', ''
        chosen = sorted(case.options[target, creatures[i]] - 1 for i in sent)
        return chosen, f'target: {why} | creatures: {why_sent}', plan

    def cavern(self, label):
        """If this creature can be paid for with Cavern of Souls, return the tap that makes it uncounterable."""
        c = re.match(r'cast (.+?) \{(.*)\}$', label)
        types = re.findall(
            r'Cavern of Souls<([^>]+)>=',
            next((l for l in self.state.split('\n') if l.startswith('  MINE')), ''),
        )
        if not c or not types:
            return None
        ty = next((x for x in self.card(c[1]).split(' | ') if 'Creature' in x), '')
        if not any(re.search(r'\b' + re.escape(t) + r'\b', ty) for t in types):
            return None
        src = {}
        for n, col, i in re.findall(r'tap ([^;]+?) for (\w)\s+id(\d+)', self.send('mana')):
            src.setdefault((i, n), set()).add(col)
        cav = [k for k in src if k[1].startswith('Cavern')]
        rest = lambda k: [v for q, v in src.items() if q != k]
        if not cav:
            return None
        cost = c[2].split(',')[0]
        pips = [
            set(re.findall('[WUBRG]', x))
            for x in re.findall(r'\{([^{}]*)\}', cost)
            if re.search('[WUBRG]', x)
        ]
        gen = sum(int(x) for x in re.findall(r'\{(\d+)\}', cost))

        def pays(pp, ls, g):
            return (
                len(ls) >= g
                if not pp
                else any(
                    pays(pp[1:], ls[:i] + ls[i + 1 :], g) for i, l in enumerate(ls) if l & pp[0]
                )
            )

        for i, x in enumerate(pips):
            if pays(pips[:i] + pips[i + 1 :], rest(cav[0]), gen):
                return f'tap id{cav[0][0]} for {sorted(x & src[cav[0]] or x)[0]}'
        if gen and pays(pips, rest(cav[0]), gen - 1):
            return f'tap id{cav[0][0]} for ' + (sorted(src[cav[0]] - {'C'}) or ['U'])[0]
        return None

    def play(self):
        t = self.send()
        out = []
        tries = {}
        first = self.send('deck')
        d = re.findall(r'^(\d+) ([^|\n]+?) \|', first, re.M)
        self.deck = [n for _, n in d]
        self.count = {n: int(k) for k, n in d}
        self.decktext = ', '.join(f'{k} {n}' for k, n in d)
        for l in first.split('\n'):
            m = re.match(r'\d+ (([^|]+?) \|.*)$', l)
            if m:
                self.cards[m[2]] = m[1]
        while 'THE GAME IS OVER' not in t and 'GAME OVER' not in t and 'GAME CRASHED' not in t:
            p = self.parse(t)
            if p is None:
                t = self.send('view')
                continue
            self.notice()
            self.study(p)
            m = self.fresh(p, self.guard(p, self.menu(p)))  # after guard, so it stays off
            turn = (re.search(r'== Turn (\d+)', self.state) or [0, '0'])[1]
            if p['kind'] == 'act':  # stop endless repeats of the same action
                m = [
                    x
                    for x in m
                    if tries.get((turn, x[1]), 0) < 3 or x[1] in ('ok', 'pass', 'next', 'turn')
                ]
            if self.facts and self.show and p['kind'] != 'act':
                print('   ' + self.facts[0], flush=True)
            c, why = self.decide(p, m)
            self.n['decisions'] += 1
            if p['kind'] != 'act':
                k = (p['q'], tuple(sorted(m[i][0] for i in c)))
                self._given[k] = self._given.get(k, 0) + 1
            what = '; '.join(m[i][0] for i in c) or 'none'
            done = f"{self.name}: {(p['q'][:60] + ' -> ') if p['q'] else ''}{what}  [{why}]"
            self.log.append(f'T{turn} {done}')
            if self.show and why != 'automatic':
                on = viewer.own_turn(self.turns, int(turn))
                print(f'{on}, {done}' if on else done, flush=True)
            if (
                self.rec
                and why not in ('automatic', 'you')
                or self.rec
                and (self.lethal or self.win)
            ):
                self.rec.say(
                    who=self.name,
                    q='' if p['kind'] == 'act' else p['q'][:140],
                    pick=re.sub(
                        r' id\d+| ?\[(?:mine|theirs)[^\]]*\]+| loyalty 0| \(Hand\)', '', what
                    )
                    .replace('{{', '{')
                    .replace('}}', '}')
                    .replace('CARDNAME', 'this')[:200],
                    why=why if why != 'automatic' else 'Guaranteed win, taken automatically.',
                )
            if p['kind'] == 'act':
                cmd = m[c[0]][1]
                tries[(turn, cmd)] = tries.get((turn, cmd), 0) + 1
                tap = self.cavern(m[c[0]][0]) if cmd.startswith('cast ') else None
                if tap:
                    self.log.append('   paying with Cavern of Souls: ' + tap)
                t = self.send(tap, cmd) if tap else self.send(cmd)
                if cmd == 'pass' and 'use ok' in t:
                    t = self.send('ok')
            else:
                t = self.send(';'.join(m[i][1] for i in c) or 'none')
            err = [l for l in t.split('\n') if l.startswith('!!')]
            if err:
                self.log.append('   table said: ' + err[0])
                k = (turn, 'err', p['q'])
                tries[k] = tries.get(k, 0) + 1
                if p['kind'] == 'act':
                    tries[(turn, cmd)] = 99  # the engine refused it, so stop offering it this turn
                if tries[k] > 1 and p['q'].startswith('BLOCKS'):
                    t = self.send('none')
                if tries[k] > 12:
                    raise RuntimeError('stuck: ' + err[0])


# ---------- running games ----------
def _git():
    """The commit the code is at, and whether tracked files differ from it."""
    if not os.path.exists(os.path.join(H, '.git')):  # not a repository further up
        return '', False

    def git(*c):
        return subprocess.run(
            ['git', '-C', H, *c], capture_output=True, text=True, check=True, timeout=30
        ).stdout.strip()

    try:
        commit = git('rev-parse', '--short', 'HEAD')
        return commit, bool(git('status', '--porcelain', '--untracked-files=no'))
    except (OSError, subprocess.SubprocessError):
        return '', False


def _counter():
    """tools/blunders.py, or why it cannot be loaded. It is loaded before the first game, so that a
    change to the files during a long run cannot change the counts."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
        import blunders

        return blunders
    except (Exception, SystemExit) as e:
        return e


def _steps():
    """tools/steps.py, which words the questions of --target-first. Loaded before the first game."""
    tools = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import steps

    return steps


def minutes(a) -> int:
    """The time limit of a game in minutes, 0 for none. `a` has minutes (None for the default), votes, ada and ben."""
    if a.minutes is not None:
        return a.minutes
    return 0 if 'me' in (a.ada, a.ben) else 30 * a.votes


def _end(seats):
    """A seat still waiting for a cloud model sends nothing more for a game that has ended."""
    for x in seats:
        x._game_over = True


def one_game(a, k, models, show, label='', seed=None):
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    out = os.path.join(H, 'games', time.strftime('%Y%m%d-%H%M%S') + f'-{k}-{port}')
    os.makedirs(out)
    seeded = [] if seed is None else [f'-Dseed={seed}']
    cmd = runtime.command(out, port, '-Dlinger=5', *seeded)
    who = [('Ada', a.ada, a.deck_a), ('Ben', a.ben, a.deck_b)]
    keys = ['AI' if w == 'ai' else secrets.token_hex(8) for _, w, _ in who]
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=open(out + '/out.txt', 'w'),
            stderr=open(out + '/err.txt', 'w'),
        )
    except FileNotFoundError:
        sys.exit('Java was not found. Install it with: brew install openjdk@21')
    seats, fail, rec, admin = [], [], None, secrets.token_hex(8)
    th = []
    try:
        proc.stdin.write(
            (
                ''.join(f'{n} {key} {os.path.abspath(d)}\n' for (n, _, d), key in zip(who, keys))
                + admin
                + '\n'
            ).encode()
        )
        proc.stdin.close()
        while 'ready' not in open(out + '/out.txt').read():
            if proc.poll() is not None:
                sys.exit('The table did not start:\n' + open(out + '/err.txt').read()[-1500:])
            time.sleep(0.3)
        nice = viewer.title
        what = lambda w: (
            {'ai': "Forge's AI", 'me': 'you'}.get(w) or (models[w].name if w in models else w)
        )
        meta = dict(
            label=f"{nice(a.deck_a)} vs {nice(a.deck_b)}" + (f', {label}' if label else ''),
            decks=[nice(a.deck_a), nice(a.deck_b)],
            pilots=[what(a.ada), what(a.ben)],
            result='',
        )
        rec = viewer.Recorder(
            show,
            port,
            admin,
            out,
            meta,
            hide=[n for n, w, _ in who if w != 'me'] if 'me' in (a.ada, a.ben) else None,
        )
        rec.start()

        def run(x):
            try:
                x.play()
            except _Ended:
                pass
            except (ConnectionError, socket.timeout) as e:
                if not os.path.exists(out + '/result.txt'):
                    fail.append(f'{x.name}: lost the table ({e})')
            except Exception as e:
                fail.append(f'{x.name}: {e}')

        for (n, w, _), key in zip(who, keys):
            if key != 'AI':
                seats.append(
                    Seat(
                        port,
                        key,
                        n,
                        models.get(w),
                        a.show and (w == 'me' or 'me' not in (a.ada, a.ben)),
                        not a.plain,
                        a.votes,
                        getattr(a, 'target_first', False),  # app.py does not have the switch
                    )
                )
        th = [threading.Thread(target=run, args=(x,), daemon=True) for x in seats]
        for x in seats:
            x.rec = rec
        for x in th:
            x.start()
        limit = minutes(a)
        end = time.monotonic() + limit * 60 if limit else None
        while (
            not os.path.exists(out + '/result.txt')
            and not fail
            and proc.poll() is None
            and not show.stop
        ):
            if end and time.monotonic() >= end:
                fail.insert(0, f'time limit of {limit} minutes')
                break
            time.sleep(0.5)
        if show.stop:
            fail.append('stopped')
        _end(th)
        time.sleep(1)
    finally:
        _end(th)  # also after Ctrl+C
        res = open(out + '/result.txt').read() if os.path.exists(out + '/result.txt') else ''
        m = re.search(r'Winner: (\w+) on turn (\d+)', res)
        if rec:
            rec.finish(f'{m[1]} wins on turn {m[2]}' if m else 'Game not finished')
        proc.kill()
        for x in seats:
            open(f'{out}/decisions-{x.name}.txt', 'w').write('\n'.join(x.log) + '\n')
    res = open(out + '/result.txt').read() if os.path.exists(out + '/result.txt') else ''
    m = re.search(r'GAME OVER\. Winner: (\w+) on turn (\d+)(.*)', res)
    r = dict(
        label=rec.meta['label'] if rec else '',
        game=k,
        winner=m[1] if m else 'void',
        turns=int(m[2]) if m else 0,
        # result.txt starts with the seed, which is never shown
        detail=(
            m[3].strip(' |')
            if m
            else '; '.join(fail) or re.sub(r'^seed .*\n', '', res)[:200] or 'the table stopped'
        ),
        folder=os.path.basename(out),
        seats={
            x.name: dict(x.n, model=x.model.name if x.model else 'you', seconds=round(x.t))
            for x in seats
        },
    )
    for x in seats:
        if isinstance(x.model, Cloud):
            r['seats'][x.name]['temperature'] = 'sent' if x.model.temperature else 'left out'
    json.dump(r, open(out + '/summary.json', 'w'), indent=1)
    return r


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument('deck_a')
    p.add_argument('deck_b')
    p.add_argument('--ada', default='local')
    p.add_argument('--ben', default='ai')
    p.add_argument('--games', type=int, default=1)
    p.add_argument('--seed')
    p.add_argument('--deals')
    p.add_argument('--url')
    cloud_options(p)
    p.add_argument('--context', type=int, default=16384)
    p.add_argument('--max-tokens', type=int, default=3000)
    p.add_argument('--votes', type=int, default=1)
    p.add_argument('--minutes')
    p.add_argument('--plain', action='store_true')
    p.add_argument('--compare', action='store_true')
    p.add_argument('--target-first', action='store_true')
    p.add_argument('--save', action='store_true')
    p.add_argument('--no-view', action='store_true')
    p.add_argument('--show', action='store_true')
    a = p.parse_args()
    if a.minutes is not None:
        if not re.fullmatch(r'\d+', a.minutes):
            sys.exit('--minutes must be a whole number, 0 or more.')
        a.minutes = int(a.minutes)
    if a.seed is not None:
        if not re.fullmatch(r'[0-9]{1,19}', a.seed) or int(a.seed) >= 2**63:
            sys.exit('--seed must be a whole number from 0 to 9223372036854775807.')
        a.seed = int(a.seed)
        if a.save:
            sys.exit('--seed cannot be used with --save.')
        if a.deals is not None:
            sys.exit('--seed cannot be used with --deals.')
        if a.games != 1:
            sys.exit('--seed only works with one game, so use --games 1.')
    if a.deals is not None:
        if not re.fullmatch(r'[0-9]+', a.deals) or not int(a.deals):
            sys.exit('--deals must be a whole number, 1 or more.')
        a.deals = int(a.deals)
    elif a.save:
        a.deals = 1
    for d in (a.deck_a, a.deck_b):
        if not os.path.isfile(d):
            sys.exit(f'No such deck file: {d}')
    kind = lambda w: w.split(':')[0]
    if a.target_first:
        if a.plain:
            sys.exit('--target-first needs help, so it cannot be used with --plain.')
        if a.compare:
            sys.exit(
                '--target-first cannot be used with --compare. '
                'Play two runs and compare them with bench.py.'
            )
        if not {kind(a.ada), kind(a.ben)} & {'local', 'cloud'}:
            sys.exit('--target-first needs a model in one of the seats.')
        try:
            _steps()
        except (Exception, SystemExit) as e:
            sys.exit(f'tools/steps.py cannot be loaded ({type(e).__name__}: {e}).')
    cloud = [(n, w) for n, w in (('Ada', a.ada), ('Ben', a.ben)) if kind(w) == 'cloud']
    keyed = [x for x in (a.key_env, a.key_file) if x is not None]
    key = bill = None
    if cloud:
        if not all(w.partition(':')[2].strip() for _, w in cloud):
            sys.exit(
                "Name the model, for example --ada cloud:NAME. The service's website lists them."
            )
        if not a.url:
            sys.exit('A cloud: seat needs --url, the address of the service.')
        if len(keyed) != 1:
            sys.exit('A cloud: seat needs the key, with --key-env or --key-file, not both.')
        _address(a.url)
        key = cloud_key(a.key_env, a.key_file)
        bill = Bill(a.max_calls or 300)
    elif keyed or a.max_calls:
        sys.exit('--key-env, --key-file and --max-calls are only for a cloud: seat.')
    runtime.ready()
    models = {}
    for w in {a.ada, a.ben}:
        if kind(w) == 'local':
            # with a cloud seat, --url is the service's, and it gets nothing for a local one
            url = None if cloud else a.url
            models[w] = Model(url, w.partition(':')[2], a.context, a.max_tokens)
            print(f'{w}: {models[w].name} at {models[w].url}')
        elif kind(w) == 'cloud':
            models[w] = Cloud(a.url, w.partition(':')[2], key, a.max_tokens, bill)
        elif w not in ('ai', 'me'):
            sys.exit(f'Unknown pilot "{w}": use local, local:NAME, ai or me.')
    clouds = [models[w] for _, w in cloud]
    for n, w in cloud:
        host = models[w].host + (', which may pass it on' if models[w].host == _HERE else '')
        print(
            f'{n}: {clean(models[w].name)}. Every prompt of this seat leaves this computer and goes '
            f"to {host}: the board, {n}'s hand and {n}'s deck. At most {bill._limit} calls "
            'in this run.',
            flush=True,
        )
    if a.ada == a.ben == 'me':
        sys.exit('Only one seat can be you.')
    show = viewer.Show()
    srv = None if a.no_view else viewer.serve(show)
    modelled = [w for w in (a.ada, a.ben) if kind(w) in ('local', 'cloud')]
    if a.compare and not modelled:
        sys.exit('--compare needs a local model in one of the seats.')
    if a.save and not modelled:
        sys.exit('--save needs a local model in one of the seats.')
    sets = (
        [('plain', True, a.votes), ('with help', False, a.votes)]
        if a.compare
        else [('', a.plain, a.votes)]
    )
    wins = {n: {'Ada': 0, 'Ben': 0, 'draw': 0, 'void': 0} for n, _, _ in sets}
    stop, finished = False, True
    # the seat whose results are saved: a model's, or Ada if both are
    seat = 'Ada' if kind(a.ada) in ('local', 'cloud') else 'Ben'
    counted = ('decisions', 'asked', 'bad', 'fallback', 'helped', 'seconds')
    totals = {n: dict.fromkeys(counted, 0) for n, _, _ in sets}
    played = {n: [] for n, _, _ in sets}
    asked_first = dict(attacks=0, walker=0, failed=0)  # --target-first allows only one arm
    commit, dirty = _git() if a.save else ('', False)
    counter = _counter() if a.save else None
    ended = {n: [] for n, _, _ in sets}  # the folders of the games with a winner or a draw
    short = lambda d: os.path.basename(d).rsplit('.', 1)[0]

    def report():
        for n, _, _ in sets:
            w = wins[n]
            t = w['Ada'] + w['Ben']
            print(
                (f'{n:10s} ' if n else '')
                + f"Ada, {short(a.deck_a)} ({a.ada}): {w['Ada']}   Ben, {short(a.deck_b)} ({a.ben}): {w['Ben']}"
                + (f"   draws: {w['draw']}" if w['draw'] else '')
                + (f"   not counted: {w['void']}" if w['void'] else '')
            )
            if t > 1:
                low, high = bench.interval(w['Ada'], t)
                print(
                    f"{'':10s} Ada won {w['Ada'] / t:.0%}. With {t} games, the true rate could be anywhere from {low:.0%} to {high:.0%}."
                )

    def save():
        pilot = a.ada if seat == 'Ada' else a.ben
        if not models[pilot].ollama:
            a.context = None  # only Ollama is told the context size
        arms = []
        for n, plain, votes in sets:
            w, q = wins[n], totals[n]
            t = w['Ada'] + w['Ben']
            low, high = bench.interval(w[seat], t)
            arms.append(
                dict(
                    name=n,
                    help=not plain,
                    votes=votes,
                    seat=seat,
                    ada=w['Ada'],
                    ben=w['Ben'],
                    draw=w['draw'],
                    void=w['void'],
                    rate=round(w[seat] / t, 2) if t else 0,
                    low=round(low, 2),
                    high=round(high, 2),
                    decisions=q['decisions'],
                    calls=q['asked'],
                    bad=q['bad'],
                    fallback=q['fallback'],
                    helped=q['helped'],
                    seconds=q['seconds'],
                    games=played[n],
                )
            )
            if a.target_first:
                arms[-1]['target_first'] = asked_first
        pilots = [f'{kind(x)}:{models[x].name}' if x in models else x for x in (a.ada, a.ben)]
        ctrl_c = signal.getsignal(signal.SIGINT)

        def once(*_):
            signal.signal(signal.SIGINT, signal.SIG_IGN)  # nor may a second one cost the record
            raise KeyboardInterrupt

        try:
            # counting never costs a result, however it fails
            failed = ''
            try:
                try:
                    if ctrl_c not in (None, signal.SIG_IGN):
                        signal.signal(signal.SIGINT, once)
                    if isinstance(counter, BaseException):
                        raise counter
                    counts = [
                        counter.arm(
                            [os.path.join(H, 'games', f) for f in ended[n]], seat, not plain
                        )
                        for n, plain, _ in sets
                    ]
                    counts = json.loads(json.dumps(counts))  # what cannot be written fails here
                finally:
                    # only the file is left to write, and a press just before this is still caught
                    signal.signal(signal.SIGINT, signal.SIG_IGN)
            except BaseException as e:
                counts, failed = [None] * len(sets), f' ({type(e).__name__})'
            for arm, count in zip(arms, counts):
                arm['blunders'] = count
            rec = bench.record(a, pilots, commit, dirty, finished, arms)
            rec['deals'] = a.deals
            if clouds:
                # the names as the pilots have them, so that no record holds a path
                refused = {bench._pilot('cloud:' + m.name)[6:] for m in clouds if not m.temperature}
                rec['cloud'] = dict(bill._counts(), no_temperature=sorted(refused))
            path = bench.save(rec, os.path.join(H, 'benchmarks'))
        finally:
            if ctrl_c is not None:
                signal.signal(signal.SIGINT, ctrl_c)
        if failed or any(c is None and ended[n] for c, (n, _, _) in zip(counts, sets)):
            print(f'Blunders could not be counted{failed}, so the record has null for them.')
        print('Saved: ' + path)
        print('\n'.join(bench._listed(rec)))

    try:
        for k in range(1, a.games + 1):
            seed = a.seed if a.deals is None else bench.seed(a.deals, k)
            for n, plain, votes in sets:
                a.plain, a.votes = plain, votes
                t0 = time.time()
                r = one_game(a, k, models, show, n, seed)
                last = viewer.last_turn(os.path.join(H, 'games', r.get('folder', '')))
                wins[n][r['winner']] = wins[n].get(r['winner'], 0) + 1
                played[n].append(dict(seed=seed, winner=r['winner']))
                if r['winner'] != 'void':
                    ended[n].append(r.get('folder', ''))
                for x in counted:
                    totals[n][x] += r['seats'].get(seat, {}).get(x, 0)
                for x, count in r['seats'].get(seat, {}).get('target_first', {}).items():
                    asked_first[x] += count
                print(
                    f"Game {k}"
                    + (f' ({n})' if n else '')
                    + ': '
                    + (
                        f"{r['winner']} won{' on ' + last if last else ''} ({r['detail']})"
                        if r['winner'] not in ('void', 'draw')
                        else f"{r['winner']}: {r['detail']}"
                    )
                    + f", {(time.time() - t0) / 60:.1f} min",
                    flush=True,
                )
                for x, q in r['seats'].items():
                    if q['asked']:
                        print(
                            f"   {x}: {q['decisions']} decisions, {q['asked']} model calls averaging {q['seconds'] / q['asked']:.1f}s, {q['bad']} unusable replies, {q['fallback']} moves made for it",
                            flush=True,
                        )
                show.record = '   '.join(
                    (f'{q}: ' if q else '') + f"Ada {w['Ada']}, Ben {w['Ben']}"
                    for q, w in wins.items()
                )
                problem = next((m.problem for m in clouds if m.problem), '')
                if problem or r['winner'] == 'void' and 'server stopped' in r['detail']:
                    print(f'Stopping: {problem or "the model server is not answering."}')
                    stop, finished = True, False
                    break
            if stop:
                break
    except KeyboardInterrupt:
        if bill:
            bill._stop('stopped early')
        finished = False
        print('\nStopped early.')
    show.over = viewer.final(wins, a.games * len(sets))
    print()
    report()
    if bill:
        print(bill.line(clouds[0].host))
    print(f'Logs: {H}/games')
    if a.save:
        save()
    if srv:
        try:
            if sys.stdin.isatty():
                input('The viewer stays open so you can replay the games. Press Enter to finish. ')
            else:
                time.sleep(2)  # the page asks twice a second: let it hear the final score
        except (EOFError, KeyboardInterrupt):
            pass


if __name__ == '__main__':
    main()
