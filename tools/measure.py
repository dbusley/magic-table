#!/usr/bin/env python3
"""Run a measurement that a spec names, and judge it against its mark.   python3 tools/measure.py NNN KIND

A spec names its measurements under `jobs` in its frontmatter (spec 020). KIND is format-test or
benchmark. It runs the job in this folder with Gemma 3 4B in LM Studio, which has to be loaded
already with 16,384 tokens of context, and prints a table and a verdict."""

from __future__ import annotations

import dataclasses, glob, json, os, re, subprocess, sys, tempfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
import bench

MODEL = 'google/gemma-3-4b'
SERVER = 'http://127.0.0.1:1234'
CONTEXT = 16384

_ROWS = ('own_side', 'theirs', 'strays', 'ended', 'no_answer')
_NAME = 'name'
# each setting's value: a range of whole numbers, a list of words, or a name
_SETTINGS = {
    'format-test': {'samples': (1, 10), 'format': _NAME, 'row': _ROWS, 'below': (1, 99)},
    'benchmark': {
        'ada': _NAME,
        'ben': _NAME,
        'games': (1, 150),
        'hours': (1, 7),
        'plain-above': (1, 99),
        'help-above': (1, 99),
    },
}
_MARKS = ('plain-above', 'help-above')
_UNREAD = 'The result could not be read.'


@dataclasses.dataclass
class Job:
    kind: str  # 'format-test' or 'benchmark'
    settings: dict  # name -> int, or str for format, row, ada and ben


class _Refused(Exception):
    """Why a run cannot be judged."""


def _value(name, rule, text):
    if rule == _NAME:
        if re.fullmatch(r'[a-z0-9_-]+', text):
            return text
        raise ValueError(f'{name} must be lower-case letters, digits, _ and -')
    if isinstance(rule[0], str):
        if text in rule:
            return text
        raise ValueError(f'{name} must be one of {", ".join(rule)}')
    low, high = rule
    # no more digits than a range here needs, so a long one is not turned into a number
    if re.fullmatch(r'[0-9]{1,4}', text) and low <= int(text) <= high:
        return int(text)
    raise ValueError(f'{name} must be a whole number from {low} to {high}')


def parse(line: str) -> Job:
    """Read one job. ValueError says what is wrong with it."""
    kind, *parts = line.split(' ')
    if kind not in _SETTINGS:
        raise ValueError(f'unknown kind {kind!r}')
    rules, settings = _SETTINGS[kind], {}
    for part in parts:
        name, equals, text = part.partition('=')
        if not equals:
            raise ValueError('settings are name=value, separated by single spaces')
        if name not in rules:
            raise ValueError(f'unknown setting {name!r}')
        if name in settings:
            raise ValueError(f'{name} appears twice')
        settings[name] = _value(name, rules[name], text)
    for name in rules:
        if name not in settings and name not in _MARKS:
            raise ValueError(f'{name} is missing')
    if kind == 'benchmark' and not any(m in settings for m in _MARKS):
        raise ValueError('a benchmark needs plain-above or help-above')
    return Job(kind, settings)


def _java_ok():
    try:
        r = subprocess.run(
            [os.environ.get('JAVA') or 'java', '-version'],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    m = re.search(rb'version "(\d+)', r.stdout)
    return r.returncode == 0 and bool(m) and int(m[1]) >= 21


def ready() -> str:
    """The first thing that is wrong on this computer, or ''."""
    import play  # here, so that `make spec` does not load the game

    if not _java_ok():
        return 'Java 21 or newer was not found.'
    try:
        with play.fetch(SERVER + '/api/v0/models', 5) as r:
            listed = json.loads(r.read())['data']
        if not isinstance(listed, list):
            raise ValueError('not a list')
    except Exception as e:  # whatever went wrong, there is no good answer
        getattr(e, 'close', lambda: None)()  # an HTTP error holds its connection open
        return 'LM Studio does not answer at 127.0.0.1:1234.'
    model = next((m for m in listed if isinstance(m, dict) and m.get('id') == MODEL), {})
    if model.get('state') != 'loaded':
        return f'{MODEL} is not loaded in LM Studio.'
    context = model.get('loaded_context_length')
    if type(context) is not int:
        context = 'unknown'
    if context == 'unknown' or context < CONTEXT:
        return f'{MODEL} is loaded with a context of {context} tokens. It needs {CONTEXT}.'
    return ''


def command(job: Job, out: str) -> list[str]:
    """The command to run in the folder of the code being tested. `out` is a new file for a format test."""
    s = job.settings
    if job.kind == 'format-test':
        rest = ['tools/formats.py', '--model', MODEL, '--url', SERVER]
        return [sys.executable, *rest, '--samples', str(s['samples']), '--out', out]
    decks = [f'decks/{s[seat]}.txt' for seat in ('ada', 'ben')]
    rest = ['--ada', f'local:{MODEL}', '--ben', 'ai', '--url', SERVER, '--compare']
    rest += ['--games', str(s['games']), '--save', '--no-view']
    return [sys.executable, 'play.py', *decks, *rest]


def saved(folder: str, before: set) -> str:
    """The path of the one file in folder/benchmarks that is not in `before`, a set of names. ValueError('The run saved no result.') if there is not exactly one."""
    results = os.path.join(folder, 'benchmarks')
    new = set(os.listdir(results)) - before if os.path.isdir(results) else set()
    if len(new) != 1:
        raise ValueError('The run saved no result.')
    return os.path.join(results, new.pop())


def verdict(low: float, high: float, mark: int, above: bool) -> str:
    """'pass', 'fail' or 'too close to call'."""
    over, under = low > mark / 100, high < mark / 100
    if over if above else under:
        return 'pass'
    if under if above else over:
        return 'fail'
    return 'too close to call'


def _is(kind, x):
    """x, if it is exactly of this type, and for a number not below 0."""
    if type(x) is not kind or (kind is int and x < 0):
        raise TypeError('not as expected')
    return x


def _range(low, high):
    return f'{low:.0%} to {high:.0%}'


def _table(head, rows):
    lines = [head, ['---'] * len(head), *rows]
    # an empty first heading gives `| |`
    return '\n'.join('| ' + ' | '.join(x).lstrip() + ' |' for x in lines)


def _benchmark(settings, text):
    record = json.loads(text)
    if not _is(bool, record['finished']):
        raise _Refused('The run did not finish.')
    if _is(bool, record['dirty']):
        raise _Refused('The code had changes that were not committed.')
    arms = {_is(bool, a['help']): a for a in record['arms']}
    if len(record['arms']) != 2 or len(arms) != 2:
        raise _Refused(_UNREAD)
    rows, verdicts = [], []
    for helped, name, key in ((False, 'Plain', 'plain-above'), (True, 'With help', 'help-above')):
        counts = ('ada', 'ben', 'draw', 'void', 'bad', 'calls')
        won, lost, draws, void, bad, calls = (_is(int, arms[helped][k]) for k in counts)
        low, high = bench.interval(won, won + lost)
        mark, judged = '-', '-'
        if key in settings:
            if void * 10 > won + lost + draws + void:
                raise _Refused('More than a tenth of the games were void.')
            mark = f'above {settings[key]}%'
            judged = verdict(low, high, settings[key], True)
            verdicts.append(judged)
        rate = f'{won / (won + lost):.0%}' if won + lost else '-'
        rows.append(
            [name, f'{won}-{lost}', rate, _range(low, high), str(draws), str(void)]
            + [f'{bad} of {calls} calls', mark, judged]
        )
    head = ['', 'Won-lost', 'Win rate', '95% range', 'Draws', 'Void', 'Unusable replies']
    if 'fail' in verdicts:
        overall = 'fail'
    elif all(v == 'pass' for v in verdicts):
        overall = 'pass'
    else:
        overall = 'too close to call'
    return overall, _table(head + ['Mark', 'Verdict'], rows)


def _format_test(settings, text):
    fmt, row, mark = settings['format'], settings['row'], settings['below']
    asked, flags = False, {}  # decision -> the answers that count
    for line in text.splitlines():
        answer = json.loads(line)
        if _is(str, answer['format']) != fmt:
            continue
        asked = True
        if row == 'no_answer':
            flag = answer['picks'] is None
        else:
            flag = answer[row] if answer[row] is None else _is(bool, answer[row])
        found = flags.setdefault(_is(str, answer['case']), [])
        if flag is not None:
            found.append(flag)
    if not asked:
        raise _Refused('There are no answers for this format.')
    counted = [f for f in flags.values() if f]
    # several answers to one decision are not independent, so each decision counts once
    shares = sum(sum(f) / len(f) for f in counted)
    low, high = bench.interval(shares, len(counted))
    judged = verdict(low, high, mark, False)
    cells = [
        fmt,
        str(len(counted)),
        f'{sum(map(sum, counted))} of {sum(map(len, counted))}',
        f'{shares / len(counted):.0%}' if counted else '-',
        _range(low, high),
        f'below {mark}%',
        judged,
    ]
    head = ['Format', 'Decisions', 'Answers', 'Share', '95% range', 'Mark', 'Verdict']
    return judged, _table(head, [cells])


def judge(job: Job, path: str) -> tuple[str, str]:
    """The verdict for the whole job, and its table in Markdown. ValueError if the run cannot be judged."""
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
        read = _benchmark if job.kind == 'benchmark' else _format_test
        return read(job.settings, text)
    except _Refused as e:
        raise ValueError(str(e)) from None
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        raise ValueError(_UNREAD) from None


def _job(number, kind):
    """The job of this kind in spec NNN. ValueError says what is wrong."""
    import speccheck  # here, because speccheck reads jobs with this file

    found = glob.glob(os.path.join(glob.escape(H), 'specs', glob.escape(number) + '-*.md'))
    if not re.fullmatch(r'\d{3}', number) or len(found) != 1:
        raise ValueError(f'There is no spec {number}.')
    try:
        with open(found[0], encoding='utf-8') as f:
            lines = speccheck.frontmatter(f.read())[0].get('jobs', [])
        if not isinstance(lines, list):
            raise ValueError('jobs must be a list')
        jobs = {}
        for job in map(parse, lines):
            if job.kind in jobs:
                raise ValueError(f'two jobs of kind {job.kind}')
            jobs[job.kind] = job
    except (OSError, ValueError) as e:
        raise ValueError(f'Spec {number}: {e}') from None
    if kind not in jobs:
        raise ValueError(f'Spec {number} has no job of kind {kind}.')
    return jobs[kind]


def _clean():
    """Stops unless every change in this folder is committed, so the result names its code."""
    try:
        status = subprocess.run(
            ['git', '-C', H, 'status', '--porcelain'],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError('git status failed, so the folder cannot be checked.') from None
    if status:
        raise ValueError('There are changes that are not committed. Commit them first.')


def _run(args):
    """The exit code. Ctrl+C reaches the program too, which gets the time to save what it has."""
    with subprocess.Popen(args, cwd=H) as proc:
        try:
            return proc.wait()
        except KeyboardInterrupt:
            return proc.wait()


def main(args):
    try:
        if len(args) != 2:
            raise ValueError('Usage: python3 tools/measure.py NNN KIND')
        job = _job(*args)
        wrong = ready()
        if wrong:
            raise ValueError(wrong)
        _clean()
        out = ''
        if job.kind == 'format-test':
            out = os.path.join(tempfile.mkdtemp(), 'answers.jsonl')
            print(f'Answers go to {out}', flush=True)
        results = os.path.join(H, 'benchmarks')
        before = set(os.listdir(results)) if os.path.isdir(results) else set()
        code = _run(command(job, out))
        if code:
            raise ValueError(f'The run ended with exit code {code}.')
        judged, table = judge(job, out or saved(H, before))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f'{table}\n\nVerdict: {judged}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
