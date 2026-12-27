#!/usr/bin/env python3
"""Run the measurements that open pull requests wait for, unattended, on a Mac.

  python3 tools/jobs.py install | uninstall | status | pause | resume | stop
  python3 tools/jobs.py again PR KIND     let a job that had its turn run once more
  python3 tools/jobs.py turn build NNN    ask for the turn to build spec NNN
  python3 tools/jobs.py turn done NNN     give it back
  python3 tools/jobs.py wake              one round of the queue, which launchd runs

Everything it keeps is in ~/.magic-table-jobs. It runs the code of the owner's pull request with
the owner's rights, and the only thing it writes to GitHub is a comment. Spec 021 has the rules."""

from __future__ import annotations

import contextlib, datetime, fcntl, json, os, plistlib, re, shutil, signal, subprocess, sys, time

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, 'tools'))
import measure, speccheck

HOME = os.path.expanduser('~/.magic-table-jobs')
NIGHT = (23, 7)  # hours, local time
FORMAT_HOURS = 3  # the longest a format test may take
BUILD_HOURS = 2  # how long a turn to build lasts without being renewed

_LABEL = 'com.dnabusleyllc.magic-table-jobs'
_POLL, _GRACE, _SOON = 1, 60, 15 * 60  # seconds
_KINDS = {'format-test': 'format test', 'benchmark': 'benchmark'}
_FIELDS = (
    'number,state,title,body,author,baseRefName,headRefName,headRefOid,'
    'isCrossRepository,statusCheckRollup,comments'
)
# A program and its script, or a Java and the table. A shell that only names them does not match:
# nothing between the start and the program's name may look like an argument.
_PROGRAM = r'^(?:/(?:(?! [-/]).)*/)?'
_GAME = (
    _PROGRAM
    + r'[Pp]ython[\d.]*(?: -\S+)* (?:[^\s-](?:(?!\.py | -).)*/)?(?:play|formats)\.py(?: |$)',
    _PROGRAM + r'java (?:.* )?com\.dnabusleyllc\.magictable\.Duel(?: |$)',
)
_EMPTY = dict(
    paused=False, running=None, done={}, unposted=[], turns={}, waiting=[], last=[],
    next=None, looked=0, woke=0, notified='',
)  # fmt: skip


class _Gone(Exception):
    """git or gh did not do what was asked."""


def blocked(pr: dict, pushes: list, spec: dict | None, owner: str) -> str:
    """Why this pull request cannot have a job, or ''. `pr` is from gh, `pushes` from GitHub's activity list, newest first, `spec` is the frontmatter on origin/main."""
    branch, commit = pr.get('headRefName') or '', pr.get('headRefOid')
    login = lambda x, key: (x.get(key) or {}).get('login')
    checks = pr.get('statusCheckRollup') or []
    mark = f'Reviewed: {commit}'
    if pr.get('state') != 'OPEN':
        return 'it is not open'
    if pr.get('baseRefName') != 'main':
        return 'it is not against main'
    if login(pr, 'author') != owner:
        return 'someone else opened it'
    if any((pr.get(k) or '').lstrip().startswith('BLOCKED') for k in ('title', 'body')):
        return 'it is BLOCKED'
    if pr.get('isCrossRepository') is not False:
        return 'its branch is in a fork'
    if not re.fullmatch(r'spec/\d{3}-[a-z0-9-]+', branch):
        return 'its branch is not named spec/ID'
    if not pushes or login(pushes[0], 'actor') != owner or pushes[0].get('after') != commit:
        return 'the last push was not by the owner, or left another commit'
    if not spec or spec.get('id') != branch[5:]:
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
        login(c, 'author') == owner and (c.get('body') or '').strip() == mark
        for c in pr.get('comments') or []
    ):
        return 'it has no review mark for this commit'
    return ''


def _morning(now):
    end = now.replace(hour=NIGHT[1], minute=0, second=0, microsecond=0)
    return end if end > now else end + datetime.timedelta(days=1)


def tonight(now: datetime.datetime, hours: int) -> bool:
    """Is it night, and will `hours` more still be night?"""
    night = now.hour >= NIGHT[0] or now.hour < NIGHT[1]
    # timestamps, so that a night on which the clocks change has its real length
    return night and _morning(now).timestamp() - now.timestamp() >= hours * 3600


def _processes(ps):
    """(process group, whether it is a game or a format test, command) for each line of ps."""
    for line in ps.splitlines():
        m = re.match(r'\s*\d+\s+(\d+)\s+(.*)', line)
        if m:
            yield int(m[1]), any(re.search(p, m[2]) for p in _GAME), m[2]


def games(ps: str, ours: int | None) -> bool:
    """Does this output of `ps -axo pid=,pgid=,command=` show a game or a format test? Skips the process group `ours`, the queue's own job."""
    return any(game and group != ours for group, game, _ in _processes(ps))


def _ours(ps):
    """The process groups of the queue's job. They are known by the work folder on their command
    line and not by a saved number, which another program may have been given since."""
    work = _at('work') + os.sep
    found = {group for group, game, command in _processes(ps) if game and work in command}
    return sorted(g for g in found if g > 1 and g != os.getpgrp())


def comment(
    number: str, kind: str, commit: str, line: str, run: str, verdict: str, body: str
) -> str:
    """The text to post. `number` is the spec's, `body` the table or the reason, `run` is like '5-benchmark 20261226-230512', with the pull request first. `verdict` is 'no result' when there is none."""
    if verdict == 'no result':
        body += ' It will not be run again by itself.'
    return (
        f'<!-- magic-table-job {run} -->\n'
        f'**{_KINDS[kind].capitalize()} for spec {number}: {verdict}**\n\n{body}\n\n'
        f'Commit {commit}. Job: `{line}`\n'
        'Run by tools/jobs.py. It does not merge or approve. The owner decides.'
    )


def agent() -> dict:
    """The launchd agent, as plistlib writes it."""
    log = _at('queue.log')
    env = {'PATH': os.environ.get('PATH') or os.defpath}
    if os.environ.get('JAVA'):
        env['JAVA'] = os.environ['JAVA']
    return {
        'Label': _LABEL,
        'ProgramArguments': [sys.executable, os.path.abspath(__file__), 'wake'],
        'StartInterval': 300,
        'ProcessType': 'Interactive',  # or macOS slows the job, and Forge's AI plays by a clock
        'EnvironmentVariables': env,
        'StandardOutPath': log,
        'StandardErrorPath': log,
    }


def _now():
    return datetime.datetime.now()


def _time():
    return _now().timestamp()


def _at(*parts):
    return os.path.join(HOME, *parts)


def _load():
    try:
        with open(_at('state.json'), encoding='utf-8') as f:
            found = json.load(f)
        return {**json.loads(json.dumps(_EMPTY)), **found}
    except FileNotFoundError:
        return json.loads(json.dumps(_EMPTY))
    except (OSError, ValueError, TypeError):
        # Starting afresh would run and post every job again.
        sys.exit('state.json in ~/.magic-table-jobs cannot be read. Move it away to start afresh.')


@contextlib.contextmanager
def _state():
    """The state, to change. Everything that changes it takes this one short lock."""
    os.makedirs(HOME, exist_ok=True)
    with open(_at('state.lock'), 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = _load()
        yield state
        # written beside it and moved over it, so that a crash leaves the old state or the new
        with open(_at('state.tmp'), 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(_at('state.tmp'), _at('state.json'))


@contextlib.contextmanager
def _lock(tries=10):
    """The lock of a round. Yields whether it was free. With tries=None it waits."""
    os.makedirs(HOME, exist_ok=True)
    with open(_at('wake.lock'), 'a') as f:
        got = tries is None
        if got:
            fcntl.flock(f, fcntl.LOCK_EX)
        while not got and tries:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
            except BlockingIOError:
                tries -= 1
                time.sleep(0.1 if tries else 0)
        yield got


def _call(args, seconds=60, **more):
    """The output of a program. _Gone when it fails or hangs, which would stop every later round."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GH_PROMPT_DISABLED='1')
    try:
        r = subprocess.run(
            args, cwd=H, env=env, capture_output=True, timeout=seconds,
            encoding='utf-8', errors='replace', **more,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError) as e:
        raise _Gone(f'{args[0]}: {e}') from None
    if r.returncode:
        raise _Gone(f'{args[0]} failed: {r.stderr.strip()}')
    return r.stdout


def _git(*args):
    return _call(['git', *args], 300)


def _gh(*args, **more):
    return _call(['gh', *args], **more)


def _ps():
    # -ww, because the table's name comes at the end of a very long command line
    return _call(['ps', '-A', '-ww', '-o', 'pid=,pgid=,command='])


def _named(job):
    return f"{_KINDS[job['kind']]} for spec {job['number']} (pull request {job['pr']})"


def _key(job):
    return f"{job['pr']}-{job['kind']}"


def _spec(name):
    """The frontmatter of a spec on origin/main, or None."""
    try:
        return speccheck.frontmatter(_git('show', f'origin/main:specs/{name}.md'))[0]
    except (_Gone, ValueError):
        return None


def _look():
    """The jobs of the open pull requests, asked from GitHub."""
    owner = json.loads(_gh('repo', 'view', '--json', 'owner'))['owner']['login']
    prs = json.loads(_gh('pr', 'list', '--state', 'open', '--limit', '100', '--json', _FIELDS))
    _git('fetch', '-q', 'origin', '+refs/heads/main:refs/remotes/origin/main')
    done, jobs = _load()['done'], []
    for pr in prs:
        branch = pr['headRefName']
        m = re.fullmatch(r'spec/(\d{3}-[a-z0-9-]+)', branch)
        spec = m and _spec(m[1])
        lines = spec.get('jobs') if spec else None
        for line in lines if isinstance(lines, list) else []:
            try:
                parsed = measure.parse(line)
            except ValueError:
                continue
            job = dict(pr=int(pr['number']), kind=parsed.kind, settings=parsed.settings, line=line)
            job.update(number=m[1][:3], branch=branch, commit=pr['headRefOid'])
            if _key(job) in done:
                continue
            ref = f'repos/{{owner}}/{{repo}}/activity?ref=refs/heads/{branch}&per_page=1'
            why = blocked(pr, json.loads(_gh('api', ref)), spec, owner)
            if why:
                print(f'{_named(job)}: {why}', flush=True)
            else:
                jobs.append(job)
    return jobs


def _turns(state):
    """The specs that have the turn to build."""
    now = _time()
    return sorted(k for k, at in state['turns'].items() if abs(now - at) < BUILD_HOURS * 3600)


def _is_next(state):
    """Did the last round find a benchmark that only a turn to build was stopping?"""
    found = state['next']
    if not found or state['paused']:
        return False
    if found['ended'] is not None:
        return abs(_time() - found['ended']) < _SOON
    with _lock(tries=1) as free:
        return not free  # that round is still going


def _choose(jobs, wrong, ps):
    """Write down what each job waits for, and take the first that nothing stops."""
    with _state() as state:
        if state['paused']:
            return None
        now, building = _now(), _turns(state)
        waiting, chosen, ahead = [], None, False
        for job in sorted(jobs, key=lambda j: (j['kind'] != 'format-test', j['pr'])):
            if _key(job) in state['done']:
                continue
            why = wrong
            if not why and games(ps, None):
                why = 'a game or a format test is running that the queue did not start'
            if not why and job['kind'] == 'benchmark':
                hours = job['settings']['hours']
                if not tonight(now, hours):
                    why = f'it runs at night, and needs {hours} hours before {NIGHT[1]:02}:00'
                elif building:
                    why, ahead = f'spec {", ".join(building)} has the turn to build', True
            if not why and not chosen:
                chosen = job
                continue
            waiting.append(f'{_named(job)}: {why or "one job at a time"}')
        if waiting != state['waiting']:
            print(*(f'Waiting: {w}' for w in waiting), sep='\n', flush=True)
        state.update(waiting=waiting, looked=_time(), next={'ended': None} if ahead else None)
        notify = bool(jobs) and wrong != state['notified']
        if jobs:
            state['notified'] = wrong
        if chosen:
            run = f'{_key(chosen)} {now:%Y%m%d-%H%M%S}'
            state['running'] = dict(chosen, run=run, since=_time(), stop=False)
            chosen = state['running']
    if notify and wrong:
        script = 'display notification (item 1 of argv) with title "Magic Table"'
        with contextlib.suppress(_Gone):
            _call(['osascript', '-e', 'on run argv', '-e', script, '-e', 'end run', wrong])
    return chosen


def _log(job):
    return _at('logs', job['run'].replace(' ', '-') + '.log')


def _signal(group, number):
    """Signal a process group. False when there is none."""
    try:
        os.killpg(group, number)
    except OSError:
        return False
    return True


def _end(groups, proc=None):
    """Interrupt them, as Ctrl+C does, so they save. Kill what is left. False if some survive."""
    for number, seconds in ((signal.SIGINT, _GRACE), (signal.SIGKILL, 10)):
        for group in groups:
            _signal(group, number)
        end = time.monotonic() + seconds
        while groups:
            if proc:
                proc.poll()  # reaps it, or its group would seem to live on
            groups = [g for g in groups if _signal(g, 0)]
            if time.monotonic() >= end:
                break
            if groups:
                time.sleep(_POLL)
    return not groups


def _free(folder, name):
    """A path in the folder that nothing has yet, so that nothing is written over."""
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 1
    while os.path.lexists(path):
        n += 1
        path = os.path.join(folder, f'{stem}-{n}{ext}')
    return path


def _collect():
    """Save the records and games of work/, then remove it."""
    work = _at('work')
    if not os.path.isdir(work):
        return
    try:
        new = _git('-C', work, 'ls-files', '-z', '--others', '--', 'benchmarks')
        for rel in filter(None, new.split('\0')):
            shutil.copy2(os.path.join(work, rel), _free(_at('results'), os.path.basename(rel)))
        played = os.path.join(work, 'games')
        for name in os.listdir(played) if os.path.isdir(played) else []:
            shutil.move(os.path.join(played, name), _free(os.path.join(H, 'games'), name))
        _git('worktree', 'remove', '--force', work)
    except (OSError, shutil.Error, _Gone) as e:
        kept = _free(HOME, 'kept')
        os.rename(work, kept)  # it may hold what was not saved
        print(f'{e}. The folder is kept as {kept}.', flush=True)


def _finish(job, verdict, body):
    """Put the result in the state, from where it is posted."""
    text = comment(
        job['number'], job['kind'], job['commit'], job['line'], job['run'], verdict, body
    )
    with _state() as state:
        state['running'] = None
        state['done'][_key(job)] = verdict
        state['unposted'].append([job['pr'], text])
        state['last'] = [f'{_named(job)}: {verdict}'] + state['last'][:2]


def _wait(job, proc):
    """Wait for the job. The reason if the queue ends it, else ''."""
    start = datetime.datetime.fromtimestamp(job['since'])
    if job['kind'] == 'benchmark':
        end, late = _morning(start).timestamp(), f'It was still running at {NIGHT[1]:02}:00.'
    else:
        end = job['since'] + FORMAT_HOURS * 3600
        late = f'It ran longer than {FORMAT_HOURS} hours.'
    while proc.poll() is None:
        # the clock on the wall, which also counts the time the Mac slept
        if _load()['running']['stop']:
            return 'The owner stopped it.'
        if _time() >= end:
            return late
        time.sleep(_POLL)
    return ''


def _run(job):
    work, log = _at('work'), _log(job)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    os.makedirs(_at('results'), exist_ok=True)
    out = ''
    if job['kind'] == 'format-test':
        out = _at('results', job['run'].replace(' ', '-') + '.jsonl')
    results = os.path.join(work, 'benchmarks')
    parsed = measure.Job(job['kind'], job['settings'])
    try:
        _git('fetch', '-q', 'origin', f"refs/heads/{job['branch']}")
        # --force, for a work/ that is still listed but whose folder is gone
        _git('worktree', 'add', '-q', '--force', '--detach', work, job['commit'])
        before = set(os.listdir(results)) if os.path.isdir(results) else set()
        args = measure.command(parsed, out)
        args[1] = os.path.join(work, args[1])  # the work folder on the command line marks our job
        env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8')
        with open(log, 'ab') as f:
            proc = subprocess.Popen(
                args, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=f,
                stderr=subprocess.STDOUT, start_new_session=True,
            )  # fmt: skip
    except (_Gone, OSError) as e:
        print(e, flush=True)
        _finish(job, 'no result', 'The code could not be checked out.')
        return _collect()
    try:
        awake = subprocess.Popen(['caffeinate', '-i', '-w', str(proc.pid)])
    except OSError as e:
        awake = print(e, flush=True)
    why = _wait(job, proc)
    # Also after a normal end: a Java that was left behind would go on playing.
    if not _end([proc.pid], proc):
        return  # the state still says that it runs, so the next round tries again
    if awake:
        try:
            awake.wait(10)  # it ends by itself with the process it watches
        except subprocess.TimeoutExpired:
            awake.kill()
            awake.wait()
    verdict = 'no result'
    if why:
        body = why
    elif proc.wait():
        body = 'The program ended with an error.'
    else:
        try:
            verdict, body = measure.judge(parsed, out or measure.saved(work, before))
        except ValueError as e:
            body = str(e)
    _finish(job, verdict, body)
    _collect()


def _cut_short(job):
    """End what is left of a job whose round is gone. False if it will not end."""
    if not _end(_ours(_ps())):
        return False
    if job['stop']:
        _finish(job, 'no result', 'The owner stopped it.')
    else:
        _finish(job, 'no result', 'The computer or the queue stopped while it ran.')
    _collect()
    return True


def _post():
    """Post the results that are not posted yet. Called with the lock of a round."""
    for pr, text in _load()['unposted']:
        first = text.split('\n')[0]
        try:
            there = json.loads(_gh('pr', 'view', str(pr), '--json', 'comments'))['comments']
            # An earlier try may have arrived although it seemed to fail.
            if not any((c.get('body') or '').split('\n')[0].strip() == first for c in there):
                _gh('pr', 'comment', str(pr), '--body-file', '-', input=text)
        except (_Gone, ValueError, KeyError, TypeError) as e:
            print(f'Not posted on pull request {pr}: {e}', flush=True)
            continue
        with _state() as state:
            state['unposted'].remove([pr, text])


def _round():
    running = _load()['running']
    if running and not _cut_short(running):
        return
    _collect()
    _post()
    if _load()['paused']:
        return
    try:
        jobs = _look()
    except (_Gone, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f'GitHub does not answer. {e}', flush=True)
        return
    job = _choose(jobs, measure.ready() if jobs else '', _ps() if jobs else '')
    if job:
        _run(job)
        _post()


def _wake():
    # A job starts with Ctrl+C working, also when this was started in the background.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    with _lock() as got:
        if not got:
            return 0
        with _state() as state:
            state['woke'] = _time()
        try:
            _round()
        finally:
            with _state() as state:
                state['woke'] = _time()
                if state['next'] and state['next']['ended'] is None:
                    state['next']['ended'] = _time()
    return 0


def _stop():
    with _state() as state:
        state['paused'] = True
        if state['running']:
            state['running']['stop'] = True
    # A round that is going sees the flag. Without one, this does its work.
    with _lock() as got:
        if got and _load()['running']:
            _cut_short(_load()['running'])
            _post()
    return 0


def _plist():
    return os.path.expanduser(f'~/Library/LaunchAgents/{_LABEL}.plist')


def _launchctl(*args):
    return _call(['launchctl', *args])


def _install():
    # A linked worktree goes away with its spec, and its games/ with it.
    if not os.path.isdir(os.path.join(H, '.git')):
        sys.exit('Run install from the main folder.')
    path, domain = _plist(), f'gui/{os.getuid()}'
    new = plistlib.dumps(agent())
    try:
        with open(path, 'rb') as f:
            same = f.read() == new
        _launchctl('print', f'{domain}/{_LABEL}')
    except (OSError, _Gone):
        same = False
    if not same:
        # unloading ends a round that is going, so wait for none
        with _lock() as got:
            if not got:
                sys.exit('A round is going. Run install again when it is over, or stop it first.')
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(new)
            with contextlib.suppress(_Gone):
                _launchctl('bootout', f'{domain}/{_LABEL}')
            try:
                _launchctl('bootstrap', domain, path)
            except _Gone as e:
                sys.exit(f'{e}. Run install again.')
    with _state() as state:
        state['paused'] = False
    print('Installed. It wakes every 5 minutes.')
    return 0


def _uninstall():
    _stop()
    with _lock(tries=None):
        with contextlib.suppress(_Gone):
            _launchctl('bootout', f'gui/{os.getuid()}/{_LABEL}')
        with contextlib.suppress(FileNotFoundError):
            os.remove(_plist())
    print('Removed. The results are kept in ~/.magic-table-jobs.')
    return 0


def _pause(paused):
    with _state() as state:
        state['paused'] = paused
        if paused:
            state['next'] = None
    return 0


def _again(pr, kind):
    with _state() as state:
        if state['done'].pop(f'{int(pr)}-{kind}', None) is None:
            print('That job has no result yet.')
            return 1
    return 0


def _turn(what, number):
    with _state() as state:
        held = _turns(state)
        state['turns'] = {k: state['turns'][k] for k in held}
        if what == 'done':
            state['turns'].pop(number, None)
            return 0
        if number not in held:
            ps, why = _ps(), ''
            if state['running'] and state['running']['kind'] == 'benchmark':
                why = 'a benchmark is running'
            elif games(ps, next(iter(_ours(ps)), None)):
                why = 'a game is running that the queue did not start'
            elif _is_next(state):
                why = 'a benchmark is next'
            if why:
                print('wait: ' + why)
                return 1
        state['turns'][number] = _time()
    print('yes')
    return 0


def _last_line(job):
    """The last line of the job's log that is not indented."""
    try:
        with open(_log(job), 'rb') as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 4000))
            lines = f.read().decode('utf-8', 'replace').split('\n')
    except OSError:
        return ''
    found = next((x for x in reversed(lines) if x.strip() and not x[0].isspace()), '')
    return ''.join(c for c in found if c.isprintable())


def _status():
    state = _load()
    clock = lambda t: datetime.datetime.fromtimestamp(t).strftime('%H:%M')
    if not os.path.exists(_plist()):
        print('Not installed.')
    if state['paused']:
        print('Paused.')
    job = state['running']
    if job:
        where = f"pull request {job['pr']}, {job['commit'][:7]}"
        what = f"{_KINDS[job['kind']]} for spec {job['number']} ({where})"
        print(f"Running: {what} since {clock(job['since'])}. {_last_line(job)}".rstrip())
    for line in state['waiting']:
        print('Waiting: ' + line)
    for line in state['last']:
        print('Last: ' + line)
    looked, woke = state['looked'], state['woke']
    print('Last looked at GitHub: ' + (clock(looked) if looked else 'never'))
    if not job and woke and _time() - woke > _SOON:
        print(f'The queue has not woken since {clock(woke)}.')
    return 0


def _main(args):
    plain = dict(
        install=_install, uninstall=_uninstall, status=_status, stop=_stop, wake=_wake,
        pause=lambda: _pause(True), resume=lambda: _pause(False),
    )  # fmt: skip
    line = ' '.join(args)
    if line in plain:
        return plain[line]()
    if re.fullmatch(r'again [0-9]+ (format-test|benchmark)', line):
        return _again(*args[1:])
    if re.fullmatch(r'turn (build|done) \d{3}', line):
        return _turn(*args[1:])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(_main(sys.argv[1:]))
