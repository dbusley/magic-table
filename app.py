#!/usr/bin/env python3
"""Start Magic Table and set up games from a menu in the browser.   python3 app.py"""

import argparse, os, signal, sys, threading, time, types
import play, runtime, viewer

H = os.path.dirname(os.path.abspath(__file__))


class Launcher:
    """Runs one set of games at a time, as asked by the menu."""

    def __init__(self, show, url=None):
        self.show, self.url = show, url
        self.thread = None
        self.note = self.error = ''
        self.lock = threading.Lock()

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def options(self):
        decks = sorted(f[:-4] for f in os.listdir(H + '/decks') if f.endswith('.txt'))
        return dict(
            launch=True,
            running=self.running(),
            note=self.note,
            error=self.error,
            decks=[dict(id=d, name=viewer.title(d)) for d in decks],
            models=play.Model.available(self.url),
        )

    def start(self, q):
        """Every value is checked against a known list. Returns a problem to show, or ''."""
        o = self.options()
        decks = {d['id'] for d in o['decks']}
        pilots = {'ai'} | {'local:' + m for m in o['models']}
        if not isinstance(q, dict) or q.get('deck_a') not in decks or q.get('deck_b') not in decks:
            return 'Pick a deck for both players.'
        if q.get('ada') not in pilots or q.get('ben') not in pilots:
            return 'That pilot is not available. If it is a local model, check that its server is running.'
        games, votes = q.get('games'), q.get('votes')
        if type(games) is not int or not 1 <= games <= 100:
            return 'Choose between 1 and 100 games.'
        if votes not in (1, 3, 5):
            return 'Choose 1, 3 or 5 votes.'
        a = types.SimpleNamespace(
            deck_a=f"{H}/decks/{q['deck_a']}.txt",
            deck_b=f"{H}/decks/{q['deck_b']}.txt",
            ada=q['ada'],
            ben=q['ben'],
            games=games,
            votes=votes,
            minutes=None,
            plain=q.get('help') is False,
            show=False,
            url=self.url,
            context=16384,
            max_tokens=3000,
        )
        with self.lock:
            if self.running():
                return 'A game is already running. Stop it first.'
            self.error = ''
            self.note = 'Getting ready'
            self.show.stop = False
            self.show.record = ''
            self.show.over = ''
            self.thread = threading.Thread(target=self.work, args=(a,), daemon=True)
            self.thread.start()
        return ''

    def stop(self):
        self.show.stop = True
        self.note = 'Stopping' if self.running() else ''
        return ''

    def work(self, a):
        wins = {'Ada': 0, 'Ben': 0, 'draw': 0, 'void': 0}
        try:
            self.note = 'Unpacking the card data (first time only, up to a minute)'
            runtime.ready()
            models = {}
            for w in {a.ada, a.ben} - {'ai'}:
                self.note = 'Loading ' + w[6:]
                models[w] = play.Model(a.url, w[6:], a.context, a.max_tokens)
                models[w].warm()
            for k in range(1, a.games + 1):
                if self.show.stop:
                    break
                self.note = f'Game {k} of {a.games}'
                r = play.one_game(a, k, models, self.show)
                cut = r['winner'] == 'void' and self.show.stop  # by the Stop button
                if not cut:
                    wins[r['winner']] = wins.get(r['winner'], 0) + 1
                if r['winner'] not in ('Ada', 'Ben') and not self.show.stop:
                    self.error = f"Game {k} was not finished: {r['detail']}"
                if not self.show.stop:
                    folder = os.path.join(play.H, 'games', r.get('folder', ''))
                    last = '' if r['winner'] == 'void' else viewer.last_turn(folder)
                    on = ', ' + last if last else ''
                    print(f"Game {k}: {r['winner']}{on} ({r['detail']})", flush=True)
                self.show.record = f"Ada {wins['Ada']}, Ben {wins['Ben']}"
                if r['winner'] == 'void' and 'server stopped' in r['detail']:
                    break
        except SystemExit as e:
            self.error = str(e)
        except Exception as e:
            self.error = f'Something went wrong: {e}'
        finally:
            self.show.over = viewer.final({'': wins}, a.games)
            self.note = ''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', help='model server, if not LM Studio or Ollama on this computer')
    p.add_argument('--no-browser', action='store_true')
    a = p.parse_args()
    show = viewer.Show()
    show.launcher = Launcher(show, a.url)
    if not viewer.serve(show, open_browser=not a.no_browser):
        sys.exit(1)

    def leave(*_):
        raise KeyboardInterrupt

    for name in ('SIGTERM', 'SIGHUP'):  # closing the window must not leave a game running
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), leave)
    print('Leave this window open while you play. Press Ctrl+C to quit.', flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        show.stop = True
        if show.launcher.thread:
            show.launcher.thread.join(5)


if __name__ == '__main__':
    main()
