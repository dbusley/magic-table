"""The download for Windows (spec 069): the Gradle tasks and the workflow, read as text, and
tools/check_app.py against a stand-in app. No Java, Windows or network.
Run: python3 -m unittest discover tests"""

import contextlib, glob, io, os, re, socket, subprocess, sys, tempfile, threading, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import check_app

NOT_WINDOWS = 'The Windows download can only be built on Windows.'
NO_VERSION = 'Give the version as -PappVersion=1.0.0.'


def read(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return f.read()


def block(start):
    """The top-level statement of app/build.gradle.kts that begins with `start`."""
    text = re.sub(r'(?m)^\s*//.*\n', '', read('app', 'build.gradle.kts'))
    got = re.findall(r'(?ms)^' + re.escape(start) + r'[^\n]*\{\n.*?^\}', text)
    if len(got) != 1:
        raise AssertionError(f'{len(got)} blocks begin with {start}')
    return got[0]


def matches(pattern, path):
    """Gradle's include patterns: ** is any folders, * stays within one."""
    regex = re.escape(pattern).replace(r'\*\*', '.*').replace(r'\*', '[^/]*')
    return re.fullmatch(regex, path) is not None


class Build(unittest.TestCase):
    def test_tasks_and_version(self):
        check = block('val checkWindows')
        self.assertRegex(
            check,
            r'if \(!System\.getProperty\("os\.name"\)\.startsWith\("Windows"\)\) \{\s+'
            r'throw GradleException\("' + re.escape(NOT_WINDOWS) + '"',
        )
        self.assertRegex(
            check,
            r'if \(!versionForm\.matches\(appVersion\.orNull \?: ""\)\) \{\s+'
            r'throw GradleException\("' + re.escape(NO_VERSION) + '"',
        )
        self.assertIn('providers.gradleProperty("appVersion")', read('app', 'build.gradle.kts'))
        number, form = re.search(
            r'val number = """(.*)"""\nval versionForm = Regex\("""(.*)"""\)',
            read('app', 'build.gradle.kts'),
        ).groups()
        form = form.replace('$number', number)
        for good in ('1.0.0', '0.0.1', '255.255.255', '10.20.199'):
            self.assertIsNotNone(re.fullmatch(form, good), good)
        for bad in (
            '',
            '1.0',
            '1.0.0.0',
            '256.0.0',
            '1.0.256',
            '1.0.a',
            '1,0,0',
            'v1.0.0',
            '-1.0.0',
        ):
            self.assertIsNone(re.fullmatch(form, bad), bad)

        # Neither task can run without the check.
        self.assertIn('dependsOn(checkWindows)', block('val windowsFiles'))
        self.assertIn('dependsOn(windowsFiles)', block('val windowsApp'))
        installer = block('tasks.register<Exec>("windowsInstaller")')
        self.assertIn('dependsOn(windowsApp)', installer)
        self.assertIn('tasks.register<Exec>("windowsApp")', block('val windowsApp'))

        gradle = read('app', 'build.gradle.kts')
        self.assertIn(
            '\nval upgradeUuid = "4b0f7e2a-9d35-4c1b-8a6e-2f71c5d0b9a4"\n',
            gradle,
            'The upgrade id must never change: Windows would no longer see a newer installer as an '
            'update, and would install it beside the old one.',
        )
        for option in (
            '"--win-upgrade-uuid", upgradeUuid',
            '"--win-per-user-install"',
            '"--win-menu"',
            '"--win-menu-group", "Magic Table"',
            '"--win-shortcut"',
            '"Magic-Table-${appVersion.get()}-windows.exe"',
        ):
            self.assertIn(option, installer)
        app = block('val windowsApp')
        for option in ('"--arguments", "--from=\\$APPDIR"', '"--win-console"'):
            self.assertIn(option, app)
        # Without --strip-native-commands, or there is no java.exe to start a game with.
        self.assertRegex(
            app, r'"--jlink-options",\s+"--strip-debug --no-man-pages --no-header-files"'
        )
        self.assertNotIn('--strip-native-commands', gradle)

    def test_the_libraries_are_in_the_list_of_licences(self):
        boot = re.search(r'spring-boot-dependencies:([\d.]+)"', read('app', 'build.gradle.kts'))
        # An upgrade changes most of the other versions in the list too.
        self.assertIn(f'| `spring-boot*.jar` | {boot[1]} |', read('THIRD-PARTY.md'))

    def test_what_is_in_it(self):
        files = block('val windowsFiles')
        self.assertIn('from(tasks.jar)', files)
        self.assertIn('from(configurations.runtimeClasspath)', files)
        root = re.search(r'from\(rootDir\) \{\s+include\((.*?)\)\s+\}', files, re.S)
        patterns = re.findall(r'"([^"]*)"', root[1])
        # Nothing else comes in: the jars, those files of the repository, and SOURCE.txt.
        self.assertEqual(files.count('from('), 4)
        self.assertIn('from(sourceNote)', files)
        self.assertNotRegex(files, r'exclude|include\([^)]*\)[\s\S]*include\(')

        def shipped(path):
            return any(matches(p, path) for p in patterns)

        wanted = ['runtime.zip', 'viewer.html', 'ada.svg', 'ben.svg', 'LICENSE', 'THIRD-PARTY.md']
        for folder, pattern in (
            ('decks', '*.txt'),
            ('decks/brawl', '*.txt'),
            ('decks/commander', '*.txt'),
            ('licenses', '*'),
        ):
            found = glob.glob(os.path.join(ROOT, folder, pattern))
            self.assertTrue(found, folder)
            wanted += [folder + '/' + os.path.basename(f) for f in found]
        for path in wanted:
            self.assertTrue(shipped(path), path)
        for path in (
            'runtime/app/Duel.class',
            'runtime/.stamp',
            'games/1/summary.json',
            'games/1/replay.json.gz',
            'pictures/abc.jpg',
            'pictures/off',
            'decks/mine/any/Own.txt',
            'decks/mine/brawl/Own.txt',
            'decks/mine/Own.txt',
            'app.py',
            'tools/check_app.py',
            'training/model.py',
            'licenses/x.py',
            '.env',
        ):
            self.assertFalse(shipped(path), path)

        note = block('val sourceNote')
        self.assertIn('outputs.file(note)', note)
        self.assertIn('SOURCE.txt', note)
        self.assertIn('https://github.com/dbusley/magic-table', note)
        self.assertIn('"git", "rev-parse", "HEAD"', note)
        self.assertIn('zipTree(rootProject.file("runtime.zip"))', note)
        self.assertIn('THIRD-PARTY.md', note)


class Workflow(unittest.TestCase):
    def test_only_the_release_job_may_write(self):
        text = re.sub(r'(?m)^\s*#.*\n', '', read('.github', 'workflows', 'windows.yml'))
        head, jobs = text.split('\njobs:\n')
        on = re.search(r'(?ms)^on:\n(.*?)^(?=\S)', head)[1]
        self.assertEqual(re.findall(r'(?m)^  (\w+):', on), ['workflow_dispatch', 'push'])
        self.assertRegex(on, r"(?m)^  push:\n    tags: \['v\*'\]$")
        self.assertNotIn('pull_request', text)
        self.assertRegex(head, r'(?m)^permissions:\n  contents: read\n?(?!\s)')

        parts = re.split(r'(?m)^  ([\w-]+):\n', jobs)
        jobs = dict(zip(parts[1::2], parts[2::2]))
        self.assertEqual(sorted(jobs), ['release', 'windows'])
        release = jobs['release']
        self.assertEqual(len(re.findall(r'\bwrite(-all)?\b', text)), 1)
        self.assertIn('    permissions:\n      contents: write\n', release)
        self.assertNotIn('permissions', jobs['windows'])
        self.assertIn(
            "if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')", release
        )
        self.assertIn('needs: windows\n', release)

        # The job that may write runs no code of the project.
        self.assertNotRegex(release, r'checkout|gradle|python|tools/|\./|setup-')
        self.assertEqual(re.findall(r'uses: ([^@\s]+)@', release), ['actions/download-artifact'])
        commands = re.findall(r'(?m)^ +(?:- )?run: *(.*)$', release)
        self.assertEqual(len(commands), 1)
        self.assertTrue(commands[0].startswith('gh release create "$GITHUB_REF_NAME" --draft '))
        self.assertNotRegex(commands[0], r'[;&|`]|\$\(')

        uses = set(re.findall(r'uses: (\S+)', text))
        known = set(re.findall(r'uses: (\S+)', read('.github', 'workflows', 'verify.yml')))
        for action in uses - known:
            self.assertRegex(action, r'^actions/(upload|download)-artifact@v\d+$')
        self.assertIn('persist-credentials: false', jobs['windows'])
        # Nothing that a person typed is put into a script by GitHub.
        for script in re.findall(r'(?m)^( +)(?:- )?run: \|\n((?:\1 .*\n|\n)+)', text):
            self.assertNotIn('${{', script[1])
        self.assertNotRegex(text, r'run:[^\n|]*\$\{\{')


STAND_IN = """#!%s
import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, 'mode')) as f:
    mode, port, friends = f.read().split()
with open(os.path.join(here, 'argv'), 'w') as f:
    f.write('\\n'.join(sys.argv[1:]))
folder = [a for a in sys.argv if a.startswith('--folder=')][0][len('--folder='):]


def game():
    wait = 'import time; time.sleep(60)'
    return subprocess.Popen([sys.executable, '-c', wait, '-Ddir=' + folder + '/games/1'])


def end(winner, child):
    if mode != 'stays':
        child.kill()
        child.wait()
    with open(os.path.join(folder, 'games', '1', 'summary.json'), 'w') as f:
        json.dump(dict(winner=winner, detail='said by the stand-in'), f)


def serve_friends():
    # As the app does: the address is read from friends.txt, and no other Host gets the page.
    with open(os.path.join(folder, 'friends.txt'), encoding='utf-8') as f:
        address = f.read()
    with open(os.path.join(here, 'friends.txt'), 'w') as f:
        f.write(address)
    named = address.strip()[len('https://') :]

    class Friends(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            right = self.headers['Host'] == named and mode != 'shut'
            code = 200 if right or mode == 'open' else 403
            self.send_response(code)
            self.send_header('Content-Length', '0')
            self.end_headers()

    server = HTTPServer(('127.0.0.1', int(friends)), Friends)
    threading.Thread(target=server.serve_forever, daemon=True).start()


class Web(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, value):
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer(dict(running=False, error=''))

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        with open(os.path.join(here, 'asked'), 'w') as f:
            json.dump([self.path, self.headers['X-Magic-Table'], asked], f)
        if mode == 'refuses':
            return self.answer(dict(error='Pick a deck for both players.'))
        os.makedirs(os.path.join(folder, 'games', '1'))
        end({'void': 'void', 'draw': 'draw', 'ben': 'Ben'}.get(mode, 'Ada'), game())
        self.answer(dict(error=''))


if mode == 'ends':
    game()
    print('Something went wrong: the stand-in ends here')
    sys.exit(3)
if mode == 'silent':
    game()
    time.sleep(60)
if mode != 'nofriends':
    serve_friends()
HTTPServer(('127.0.0.1', int(port)), Web).serve_forever()
"""


class CheckApp(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.here = os.path.realpath(temp.name)
        self.exe = os.path.join(self.here, 'Magic Table')
        with open(self.exe, 'w') as f:
            f.write(STAND_IN % sys.executable)
        os.chmod(self.exe, 0o755)
        names = ('PORTS', 'FRIENDS', 'START', 'GAME', 'GONE')
        saved = {n: getattr(check_app, n) for n in names}
        self.addCleanup(vars(check_app).update, saved)

    def left(self):
        """The processes of the stand-in that are still there."""
        out = subprocess.run(
            ['ps', '-A', '-ww', '-o', 'pid=,args='], stdout=subprocess.PIPE, text=True, check=True
        ).stdout
        with open(os.path.join(self.here, 'argv')) as f:
            folder = re.search(r'--folder=(.*)', f.read())[1]
        return [l for l in out.splitlines() if os.path.basename(folder) in l], folder

    def run_check(self, mode, start=20):
        with socket.socket() as s, socket.socket() as t:
            s.bind(('127.0.0.1', 0))
            t.bind(('127.0.0.1', 0))
            port, friends = s.getsockname()[1], t.getsockname()[1]
        with open(os.path.join(self.here, 'mode'), 'w') as f:
            f.write(f'{mode} {port} {friends}')
        check_app.FRIENDS = friends
        check_app.PORTS, check_app.START, check_app.GAME, check_app.GONE = [port], start, 20, 2
        said = io.StringIO()
        began = time.monotonic()
        with contextlib.redirect_stdout(said):
            code = check_app.main([self.exe])
        self.assertLess(time.monotonic() - began, 30, mode)
        left, folder = self.left()
        self.assertEqual(left, [], mode)
        self.assertFalse(os.path.exists(folder), mode)
        lines = said.getvalue().splitlines()
        self.assertEqual(len(lines), 1, said.getvalue())
        return code, lines[0]

    @unittest.skipIf(os.name == 'nt', 'the stand-in is started by its first line')
    def test_verdicts(self):
        self.assertEqual(self.run_check('win'), (0, 'The app works: Ada won.'))
        with open(os.path.join(self.here, 'argv')) as f:
            args = f.read().split('\n')
        self.assertEqual(args[0], '--from=' + os.path.join(self.here, 'app'))
        self.assertTrue(args[1].startswith('--folder='))
        self.assertEqual(args[2:], ['--no-browser', '--pictures=no'])
        with open(os.path.join(self.here, 'asked')) as f:
            self.assertEqual(
                f.read(),
                '["/start", "1", {"deck_a": "red", "deck_b": "auras", "ada": "ai", "ben": "ai", '
                '"games": 1, "votes": 1}]',
            )
        self.assertEqual(self.run_check('ben'), (0, 'The app works: Ben won.'))
        self.assertEqual(
            self.run_check('void'), (1, 'The game had no winner: void, said by the stand-in')
        )
        self.assertEqual(
            self.run_check('draw'), (1, 'The game had no winner: draw, said by the stand-in')
        )
        self.assertEqual(
            self.run_check('refuses'),
            (1, 'The app did not start the game: Pick a deck for both players.'),
        )
        self.assertEqual(
            self.run_check('ends'),
            (1, 'The app ended with code 3: Something went wrong: the stand-in ends here'),
        )
        self.assertEqual(
            self.run_check('silent', start=2), (1, 'The app did not answer within 2 seconds.')
        )
        self.assertEqual(
            self.run_check('stays'),
            (1, 'A process of the game was still there 2 seconds after the app was stopped.'),
        )

    @unittest.skipIf(os.name == 'nt', 'the stand-in is started by its first line')
    def test_friends(self):
        self.assertEqual(self.run_check('win'), (0, 'The app works: Ada won.'))
        with open(os.path.join(self.here, 'friends.txt')) as f:
            self.assertEqual(f.read(), 'https://magic-table-check.tail1234.ts.net\n')
        code, said = self.run_check('nofriends')
        self.assertEqual(code, 1)
        self.assertEqual(said, f'The app has no port for friends at {check_app.FRIENDS}.')
        code, said = self.run_check('open')
        self.assertEqual(code, 1)
        self.assertEqual(said, "The friends' port answered 200 to Host other.tail1234.ts.net.")
        code, said = self.run_check('shut')
        self.assertEqual(code, 1)
        self.assertEqual(
            said,
            "The friends' port answered 403 to Host magic-table-check.tail1234.ts.net.",
        )


if __name__ == '__main__':
    unittest.main()
