#!/usr/bin/env python3
"""Check that the specs are well formed and that finished ones are backed by real tests.   python3 tools/speccheck.py [FOLDER]

On the branch spec/ID, the tests of that spec must exist too."""

import ast, glob, os, re, subprocess, sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTS, TEXT = ('depends_on', 'produces', 'touches'), ('id', 'title', 'status')
STATUS = ('draft', 'approved', 'implemented', 'superseded', 'dropped')
HEADINGS = [
    '1. Purpose',
    '2. Non-goals',
    '3. Interfaces',
    '4. Behavior',
    '5. Acceptance criteria',
    '6. Context files',
    '7. Open questions',
]


# Java's comments, text blocks, strings and characters.
_JAVA_NOISE = re.compile(
    r'//[^\n]*|/\*.*?\*/|"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S
)
# Brackets may hold brackets of their own, two deep. A method's parameters, or an annotation's.
_PARAMETERS = r'\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)'
_ANNOTATION = rf'@[\w.]+(?:\s*{_PARAMETERS})?'


def frontmatter(text):
    """The small part of YAML the specs use: strings, whole numbers and lists of strings."""
    m = re.match(r'---\n(.*?)\n---\n', text, re.S)
    if not m:
        raise ValueError('no frontmatter')
    d, key = {}, None
    for l in m[1].split('\n'):
        if not l.strip() or l.lstrip().startswith('#'):
            continue
        item, pair = re.fullmatch(r'\s+-\s+"?(.*?)"?\s*', l), re.fullmatch(r'(\w+):\s*(.*?)\s*', l)
        if item and isinstance(d.get(key), list):
            d[key].append(item[1])
        elif pair:
            key, v = pair[1], pair[2]
            if key in d:
                raise ValueError(f'{key} appears twice')
            d[key] = [] if v in ('', '[]') else int(v) if v.isdigit() else v.strip('"')
        else:
            raise ValueError(f'cannot read this line: {l.strip()}')
    return d, text[m.end() :]


def _open_questions(body):
    """Is anything but None under the open questions?"""
    parts = re.split(r'(?m)^## (.*?)\s*$', body)
    return dict(zip(parts[1::2], parts[2::2])).get(HEADINGS[6], '').strip().rstrip('.') != 'None'


def _has_java_test(root, path, method):
    """Is there a JUnit test of this name in the file, and nothing that switches tests off?"""
    try:
        with open(os.path.join(root, path), encoding='utf-8') as f:
            code = f.read()
    except (OSError, UnicodeError):
        return False
    # One pass, so a // in quotes is not a comment and a quote in a comment opens nothing.
    code = _JAVA_NOISE.sub(lambda m: '""' if m[0][0] in '"\'' else ' ', code)
    if re.search(r'@(?:[\w.]*\.)?Disabled\b', code):
        return False
    test = (
        rf'(?:\A|(?<=[{{}};]))\s*((?:(?:{_ANNOTATION}|public\b)\s*)*)'
        rf'\bvoid\s+{method}\s*{_PARAMETERS}\s*(?:throws\s+[\w.]+(?:\s*,\s*[\w.]+)*\s*)?\{{'
    )
    return any(
        re.search(
            r'@(?:org\.junit\.jupiter\.(?:api\.|params\.)?)?(?:Parameterized)?Test\b(?!\.)', m[1]
        )
        for m in re.finditer(test, code)
    )


def has_test(root, name):
    """Is there a test called path::Class.method, or in Java path::method?"""
    java = re.fullmatch(r'((?:app/)?src/test/java/[\w/]+\.java)::(\w+)', name)
    if java:
        return _has_java_test(root, java[1], java[2])
    m = re.fullmatch(r'(tests/[\w/]+\.py)::(\w+)\.(test\w+)', name)
    if not m:
        return False
    try:
        with open(os.path.join(root, m[1]), encoding='utf-8') as f:
            tree = ast.parse(f.read())
    except (OSError, SyntaxError):
        return False
    return any(
        isinstance(c, ast.ClassDef)
        and c.name == m[2]
        and any(isinstance(x, ast.FunctionDef) and x.name == m[3] for x in c.body)
        for c in tree.body
    )


def _bad_jobs(jobs):
    """Every problem with the `jobs` of one spec (spec 020)."""
    import measure  # only for a spec that has jobs

    if not isinstance(jobs, list):
        return ['jobs must be a list']
    bad, kinds = [], []
    for line in jobs:
        try:
            kinds.append(measure.parse(line).kind)
        except ValueError as e:
            bad.append(f'job {line!r}: {e}')
    return bad + [f'two jobs of kind {k}' for k in sorted(set(kinds)) if kinds.count(k) > 1]


def building(root: str, env: dict) -> str:
    """The ID in the branch name spec/ID that is being checked, or ''."""
    # GitHub sets this for a pull request, where no branch is checked out.
    branch = env.get('GITHUB_HEAD_REF')
    if not branch:
        try:
            branch = subprocess.run(
                ['git', 'symbolic-ref', '-q', 'HEAD'],
                cwd=root,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                encoding='utf-8',
                errors='replace',
            ).stdout.strip()
        except OSError:
            return ''
        branch = branch[len('refs/heads/') :] if branch.startswith('refs/heads/') else ''
    m = re.fullmatch(r'spec/(.+)', branch)
    return m[1] if m else ''


def check(root, building=''):
    """Every problem found, as text. The tests of the spec with the ID `building` must exist."""
    bad, specs = [], {}
    for p in sorted(glob.glob(os.path.join(root, 'specs', '[0-9]*.md'))):
        name = os.path.basename(p)[:-3]
        say = lambda x, n=name: bad.append(f'{n}: {x}')
        try:
            with open(p, encoding='utf-8') as f:
                d, body = frontmatter(f.read())
        except ValueError as e:
            say(e)
            continue
        gaps = (
            [k for k in TEXT if not isinstance(d.get(k), str)]
            + [k for k in LISTS if not isinstance(d.get(k), list)]
            + ([] if isinstance(d.get('version'), int) and d['version'] > 0 else ['version'])
        )
        if gaps:
            say('missing or wrong in the frontmatter: ' + ', '.join(gaps))
            continue
        specs[name] = d
        if 'jobs' in d:
            for x in _bad_jobs(d['jobs']):
                say(x)
        if d['id'] != name or not re.fullmatch(r'\d{3}-[a-z0-9-]+', name):
            say('id must match the file name, NNN-kebab-name')
        if d['status'] not in STATUS:
            say(f"unknown status {d['status']!r}")
            continue
        if (d['status'] == 'superseded') != bool(d.get('superseded_by')):
            say('superseded_by goes with status superseded, and only with it')
        why = d.get('dropped_because')
        given = isinstance(why, (str, int)) and str(why).strip() != ''
        if not given if d['status'] == 'dropped' else 'dropped_because' in d:
            say('dropped_because goes with status dropped, and only with it')
        if re.findall(r'(?m)^## (.*?)\s*$', body) != HEADINGS:
            say('the sections must be: ' + ', '.join(HEADINGS))
            continue
        part = {h: x for h, x in zip(HEADINGS, re.split(r'(?m)^## .*$', body)[1:])}
        if d['status'] in ('approved', 'implemented') and _open_questions(body):
            say('has open questions, so it cannot be ' + d['status'])
        # What must exist: of a finished spec, and of the one whose branch this is.
        built = d['status'] == 'implemented' or (
            name == building and d['status'] in ('draft', 'approved')
        )
        found = re.split(r'(?m)^- \*\*(AC-\d+)\*\*', part[HEADINGS[4]])[1:]
        ids = found[::2]
        if ids != [f'AC-{i + 1}' for i in range(len(ids))] or not ids:
            say('acceptance criteria must run AC-1, AC-2 and so on, with none missing')
        for ac, x in zip(ids, found[1::2]):
            checks = re.findall(r'(?m)^\s+Check:\s*(.+?)\s*$', x)
            if not checks:
                say(f'{ac} has no Check line')
            for c in checks:
                if c.startswith('manual:'):
                    if len(c) < 20:
                        say(f'{ac}: say what to do by hand')
                else:
                    d['_tests'] = d.get('_tests', 0) + 1
                    if built and not has_test(root, c):
                        say(f'{ac}: no such test: {c}')
        if built:
            for f in d['produces']:
                if not os.path.exists(os.path.join(root, f)):
                    say(f'{f} does not exist')
    for n, d in specs.items():
        for x in d['depends_on']:
            if x not in specs:
                bad.append(f'{n}: depends on {x}, which does not exist')
                continue
            of = specs[x]['status']
            # An approved spec may wait. It cannot be implemented before what it needs.
            if d['status'] == 'approved' and of not in ('approved', 'implemented'):
                bad.append(f'{n}: is approved, but {x} is {of}')
            elif d['status'] == 'implemented' and of not in ('implemented', 'superseded'):
                bad.append(f'{n}: is implemented, but {x} is not implemented')
        seen, todo = set(), list(d['depends_on'])
        while todo:
            x = todo.pop()
            if x == n:
                bad.append(f'{n}: depends on itself')
                break
            if x not in seen:
                seen.add(x)
                todo += specs.get(x, {}).get('depends_on', [])
    owner = {}
    for n, d in specs.items():
        if d['status'] in ('superseded', 'dropped'):
            continue
        for f in d['produces']:
            if f in owner:
                bad.append(f'{n}: {f} is already produced by {owner[f]}')
            owner.setdefault(f, n)
    return bad, specs


if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else H
    branch = building(root, os.environ)
    problems, found = check(root, branch)
    for x in problems:
        print('spec: ' + x)
    if not found and not problems:
        print('spec: no specs found')
        sys.exit(1)
    if problems:
        sys.exit(1)
    print('specs: ' + ', '.join(f"{n} ({d['status']})" for n, d in found.items()))
    spec = found.get(branch, {})
    if spec.get('status') in ('draft', 'approved', 'implemented'):
        n = spec.get('_tests', 0)
        if n or spec['produces']:
            tests = 'test exists' if n == 1 else 'tests exist'
            print(f'specs: {branch} is being built here, and its {n} {tests}')
