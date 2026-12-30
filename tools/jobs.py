#!/usr/bin/env python3
"""Say which measurement that an open pull request waits for would run now.

  python3 tools/jobs.py wake    one round of the queue

It starts nothing and writes nothing to GitHub. What it keeps is in ~/.magic-table-jobs.
Spec 021 has the rules."""

from __future__ import annotations

import contextlib, datetime, fcntl, json, os, re, subprocess, sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, 'tools'))
import measure, speccheck

HOME = os.path.expanduser('~/.magic-table-jobs')
NIGHT = (23, 7)  # hours, local time

_KINDS = {'format-test': 'format test', 'benchmark': 'benchmark'}
_FIELDS = (
    'number,state,title,body,author,baseRefName,headRefName,headRefOid,'
    'isCrossRepository,statusCheckRollup,comments'
)
_BRANCH = r'spec/([0-9]{3}-[a-z0-9-]+)'
# A ref of the queue's own, that no ordinary fetch writes. Not under refs/remotes/: on a disk
# that ignores case, a fetch of a branch `Main` would write the file of origin/main.
_MAIN = 'refs/magic-table/main'
# A program and its script, or a Java and the table. A shell that only names them does not match:
# nothing between the start and the program's name may look like an argument.
_PROGRAM = r'^(?:/(?:(?! [-/]).)*/)?'
# every tool that asks the model. A new one has to be added. `pilot.py models` only lists them.
_TOOLS = (
    r'(?:(?:play|formats|several|advice|attacks|steps|walkers|target_first)\.py'
    r'|pilot\.py (?:seat|load))'
)
_GAME = (
    _PROGRAM
    + r'[Pp]ython[\d.]*(?: -\S+)* (?:[^\s-](?:(?!\.py | -).)*/)?'
    + _TOOLS
    + r'(?: |$)',
    # this also finds it behind Engine$Guard, where the table is an argument
    _PROGRAM + r'java (?:.* )?com\.dnabusleyllc\.magictable\.Duel(?: |$)',
)
_EMPTY = dict(waiting=[], looked=0, notified='')


class _Gone(Exception):
    """A program did not do what was asked."""


def blocked(pr: dict, pushes: list, spec: dict | None, owner: str) -> str:
    """Why this pull request cannot have a job, or ''. `pr` is from gh, `pushes` from GitHub's activity list, newest first, `spec` is the frontmatter on origin/main."""
    branch, commit = pr.get('headRefName') or '', pr.get('headRefOid')
    login = lambda x, key: (x.get(key) or {}).get('login')
    checks = pr.get('statusCheckRollup') or []
    if pr.get('state') != 'OPEN':
        return 'it is not open'
    if pr.get('baseRefName') != 'main':
        return 'it is not against main'
    if not owner or login(pr, 'author') != owner:
        return 'someone else opened it'
    if any((pr.get(k) or '').lstrip().startswith('BLOCKED') for k in ('title', 'body')):
        return 'it is BLOCKED'
    if pr.get('isCrossRepository') is not False:
        return 'its branch is in a fork'
    named = re.fullmatch(_BRANCH, branch)
    if not named:
        return 'its branch is not named spec/ID'
    if not re.fullmatch(r'[0-9a-f]{40}', commit or ''):
        return 'its commit is not known'
    if not pushes or login(pushes[0], 'actor') != owner or pushes[0].get('after') != commit:
        return 'the last push was not by the owner, or left another commit'
    if not spec or spec.get('id') != named[1]:
        return 'its spec is not on main'
    if spec.get('status') != 'approved':
        return 'its spec is not approved'
    if not spec.get('jobs'):
        return 'its spec names no job'
    # a check run has a conclusion, a commit status has a state
    passed = lambda c: (
        c.get('state') == 'SUCCESS'
        or (c.get('status'), c.get('conclusion')) == ('COMPLETED', 'SUCCESS')
    )
    if not checks or not all(map(passed, checks)):
        return 'its checks have not all passed'
    if not any(
        login(c, 'author') == owner and (c.get('body') or '').strip() == f'Reviewed: {commit}'
        for c in pr.get('comments') or []
    ):
        return 'it has no review mark for this commit'
    return ''


def tonight(now: datetime.datetime, hours: int) -> bool:
    """Is it night, and will `hours` more still be night?"""
    end = now.replace(hour=NIGHT[1], minute=0, second=0, microsecond=0)
    if end <= now:
        end += datetime.timedelta(days=1)
    night = now.hour >= NIGHT[0] or now.hour < NIGHT[1]
    # timestamps, so that a night on which the clocks change has its real length
    return night and end.timestamp() - now.timestamp() >= hours * 3600


def games(ps: str, ours: int | None) -> bool:
    """Does this output of `ps -A -ww -o pid=,pgid=,command=` show a game or a test that asks the model? Skips the process group `ours`, the queue's own job."""
    for line in ps.split('\n'):
        m = re.match(r'\s*\d+\s+(\d+)\s+(.*)', line)
        if m and int(m[1]) != ours and any(re.search(p, m[2]) for p in _GAME):
            return True
    return False


def _now():
    return datetime.datetime.now()


def _at(name):
    return os.path.join(HOME, name)


def _load():
    try:
        with open(_at('state.json'), encoding='utf-8') as f:
            found = json.load(f)
        if not isinstance(found, dict):
            raise ValueError('not an object')
    except FileNotFoundError:
        found = {}
    except (OSError, ValueError, RecursionError):
        # Starting afresh would, once jobs run, run and post every one again.
        sys.exit('state.json in ~/.magic-table-jobs cannot be read. Move it away to start afresh.')
    return {**_EMPTY, **found}


@contextlib.contextmanager
def _locked(name, how):
    """A lock that goes away with its process. Yields whether it was got."""
    os.makedirs(HOME, exist_ok=True)
    with open(_at(name), 'a') as f:
        try:
            fcntl.flock(f, how)
        except BlockingIOError:
            yield False
        else:
            yield True


@contextlib.contextmanager
def _state():
    """The state, to change. Everything that changes it takes this one short lock."""
    with _locked('state.lock', fcntl.LOCK_EX):
        state = _load()
        yield state
        # written beside it and moved over it, so that a crash leaves the old state or the new
        with open(_at('state.tmp'), 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(_at('state.tmp'), _at('state.json'))


def _call(args, seconds=60):
    """The output of a program. _Gone when it fails or hangs, which would stop every later round."""
    env = dict(os.environ, GH_PROMPT_DISABLED='1', GIT_TERMINAL_PROMPT='0')
    env.update(GIT_ASKPASS='', SSH_ASKPASS_REQUIRE='never', GIT_NO_REPLACE_OBJECTS='1')
    try:
        # a session of its own has no terminal, so ssh cannot ask there either
        r = subprocess.run(
            args, cwd=H, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=seconds, encoding='utf-8', errors='replace', start_new_session=True,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError) as e:
        raise _Gone(f'{args[0]}: {e}') from None
    if r.returncode:
        raise _Gone(f'{args[0]} failed: {r.stderr}')
    return r.stdout


def _git(*args):
    return _call(['git', *args], 300)


def _gh(*args):
    return json.loads(_call(['gh', *args]))


def _ps():
    # -ww, because the table's name comes at the end of a very long command line
    return _call(['ps', '-A', '-ww', '-o', 'pid=,pgid=,command='])


def _plain(error):
    """One line that cannot steer a terminal. A server has a say in what git and gh print."""
    return ''.join(c for c in ' '.join(str(error).split()) if c.isprintable())


def _named(job):
    return f"{_KINDS[job['kind']]} for spec {job['number']} (pull request {job['pr']})"


def _spec(name):
    """The frontmatter of a spec on main, as this round fetched it, or None."""
    try:
        return speccheck.frontmatter(_git('show', f'{_MAIN}:specs/{name}.md'))[0]
    except (_Gone, ValueError):
        return None


def _look():
    """The jobs that the open pull requests can have now. Prints why the others cannot."""
    owner = _gh('repo', 'view', '--json', 'owner')['owner']['login']
    prs = _gh('pr', 'list', '--state', 'open', '--limit', '100', '--json', _FIELDS)
    # For a main that is gone, git would take a branch or a tag that is named refs/heads/main.
    if '\trefs/heads/main\n' not in _git('ls-remote', 'origin', 'refs/heads/main'):
        raise _Gone('origin has no main')
    # nothing but main, whatever the fetch settings say
    only = ('--no-tags', '--no-recurse-submodules', '--refmap=')
    _git('fetch', '-q', *only, 'origin', f'+refs/heads/main:{_MAIN}')
    jobs = []
    for pr in prs:
        # only a name of this shape goes into a path or a question
        m = re.fullmatch(_BRANCH, pr['headRefName'])
        spec = m and _spec(m[1])
        lines = spec.get('jobs') if spec else None
        if not isinstance(lines, list) or not lines:
            continue
        ref = f'repos/{{owner}}/{{repo}}/activity?ref=refs/heads/{m[0]}&per_page=1'
        why = blocked(pr, _gh('api', ref), spec, owner)
        for line in lines:
            try:
                parsed = measure.parse(line)
            except ValueError:
                continue
            job = dict(pr=int(pr['number']), number=m[1][:3])
            job.update(kind=parsed.kind, settings=parsed.settings)
            if why:
                print(f'{_named(job)}: {why}')
            else:
                jobs.append(job)
    return jobs


def _notify(text):
    # the text is an argument of the script and never part of it
    script = 'display notification (item 1 of argv) with title "Magic Table"'
    with contextlib.suppress(_Gone):
        _call(['osascript', '-e', 'on run argv', '-e', script, '-e', 'end run', text])


def _choose(jobs, wrong, ps):
    """Write down what each job waits for. Then say the first that nothing stops."""
    now, playing = _now(), games(ps, None)
    waiting, chosen = [], None
    for job in sorted(jobs, key=lambda j: (j['kind'] != 'format-test', j['pr'])):
        why = wrong
        if not why and playing:
            why = 'a game or a test is running that the queue did not start'
        if not why and job['kind'] == 'benchmark':
            hours = job['settings']['hours']
            if not tonight(now, hours):
                why = f'it runs at night, and needs {hours} hours before {NIGHT[1]:02}:00'
        if not why and not chosen:
            chosen = job
        else:
            waiting.append(f'{_named(job)}: {why or "one job at a time"}')
    with _state() as state:
        news = wrong != state['notified']
        # with no job nobody asked what is wrong, so what was said last still counts
        if jobs:
            state['notified'] = wrong
        state.update(waiting=waiting, looked=now.timestamp())
    for line in waiting:
        print(f'Waiting: {line}')
    if news and wrong:
        _notify(wrong)
    if chosen:
        print(f'Would run: {_named(chosen)}')


def _round():
    _load()  # a state that cannot be read stops the round before GitHub is asked
    try:
        jobs = _look()
    except (_Gone, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as e:
        print(f'GitHub does not answer. {_plain(e)}')
        return
    try:
        ps = _ps() if jobs else ''
    except _Gone as e:
        # without it, a game that is going would not be seen
        print(f'ps does not answer. {_plain(e)}')
        return
    _choose(jobs, measure.ready() if jobs else '', ps)


def _main(args):
    if args != ['wake']:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        with _locked('wake.lock', fcntl.LOCK_EX | fcntl.LOCK_NB) as got:
            if got:
                _round()
    except OSError as e:  # without the path, which names this computer
        sys.exit(f'The files in ~/.magic-table-jobs cannot be used: {e.strerror}.')
    return 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv[1:]))
