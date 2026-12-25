#!/usr/bin/env python3
"""Mark a merged spec implemented, then delete its branch and worktree.   make finish SPEC=NNN

It is the owner's command. Spec 010 has the rules."""

import glob, os, re, subprocess, sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, 'tools'))
from speccheck import frontmatter

# Ignored files that can be made again. Git deletes every ignored file with a worktree.
_REMAKEABLE = {'__pycache__', '.DS_Store', '.gradle', '.ruff_cache', 'build', 'runtime'}


class _Refusal(Exception):
    pass


def _say(line):
    # Flushed, so that our lines stay in order with what make prints.
    print(line, flush=True)


def _git(root, *args):
    return subprocess.run(
        ['git', '-C', root, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding='utf-8',
        errors='replace',
    )


def _out(root, *args):
    r = _git(root, *args)
    if r.returncode:
        raise _Refusal(f'git {args[0]} failed: {r.stderr.strip()}')
    return r.stdout


def _find(root, spec):
    if not spec:
        raise _Refusal('say which spec: make finish SPEC=NNN')
    names = [os.path.basename(p)[:-3] for p in glob.glob(os.path.join(root, 'specs', '[0-9]*.md'))]
    found = sorted(n for n in names if spec in (n, n.split('-')[0]))
    if not found:
        raise _Refusal(f'no spec called {spec} in specs/')
    if len(found) > 1:
        raise _Refusal(f'{spec} matches more than one spec: {", ".join(found)}')
    return found[0]


def _merged(root, tip):
    merges = _out(root, 'rev-list', '--merges', '--parents', 'refs/heads/main')
    return any(tip in line.split()[2:] for line in merges.splitlines())


def _worktree(root, branch):
    """The path of the branch's worktree and whether it is locked, or None."""
    for block in _out(root, 'worktree', 'list', '--porcelain').split('\n\n'):
        d = dict(line.partition(' ')[::2] for line in block.split('\n'))
        if d.get('branch') == 'refs/heads/' + branch:
            return d['worktree'], 'locked' in d
    return None


def _in_the_way(tree):
    """Changed, untracked and ignored files that must not be lost."""
    found = _out(
        tree, 'status', '--porcelain', '-z', '--ignored=matching', '--untracked-files=all'
    ).split('\0')
    bad, entries = [], iter(found)
    for e in entries:
        if not e:
            continue
        kind, path = e[:2], e[3:]
        if kind[0] in 'RC':
            next(entries)
        if kind != '!!' or not _REMAKEABLE.intersection(path.split('/')):
            bad.append(path)
    return bad


def _mark(root, rel, nnn):
    """Set the status, run the gate and commit. On failure the spec file is put back."""
    path = os.path.join(root, rel)
    with open(path, 'rb') as f:
        before = f.read()
    text = before.decode('utf-8')
    head = re.match(r'---\n.*?\n---\n', text, re.S)[0]
    new, n = re.subn(r'(?m)^(status:[ \t]*"?)approved\b', r'\g<1>implemented', head)
    if n != 1:
        raise _Refusal(f'cannot find the status line in {rel}')
    others = _out(root, 'status', '--porcelain', '--untracked-files=normal')
    start = _out(root, 'rev-parse', 'HEAD')
    try:
        with open(path, 'wb') as f:
            f.write((new + text[len(head) :]).encode('utf-8'))
        _say(f'{rel}: status is now implemented')
        if others:
            _say('Other files have uncommitted changes, so make verify includes them.')
        _say('Running make verify.')
        # Flags such as -i or -k on the outer make must not let a failed check through.
        env = {k: v for k, v in os.environ.items() if k not in ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL')}
        if subprocess.call(['make', 'verify'], cwd=root, env=env):
            raise _Refusal('make verify failed')
        r = _git(root, 'commit', '-q', '-m', f'Mark spec {nnn} implemented', '--', rel)
        if r.returncode:
            sys.stderr.write(r.stdout + r.stderr)
            sys.stderr.flush()
            raise _Refusal('the commit failed')
    except BaseException as e:
        why = 'stopped' if isinstance(e, KeyboardInterrupt) else str(e)
        if _out(root, 'rev-parse', 'HEAD') != start:
            raise _Refusal(f'{why} after the commit, which stays. Run it again to finish')
        with open(path, 'wb') as f:
            f.write(before)
        _git(root, 'reset', '-q', 'HEAD', '--', rel)
        raise _Refusal(f'{why}. {rel} is as it was, and nothing was deleted')
    _say(f'Committed: Mark spec {nnn} implemented')


def _finish(root, spec):
    name = _find(root, spec)
    nnn, rel, branch = name.split('-')[0], f'specs/{name}.md', f'spec/{name}'
    if _git(root, 'symbolic-ref', '-q', 'HEAD').stdout.strip() != 'refs/heads/main':
        raise _Refusal('this checkout is not on main')
    try:
        with open(os.path.join(root, rel), encoding='utf-8') as f:
            status = frontmatter(f.read())[0].get('status')
    except ValueError as e:
        raise _Refusal(f'{rel}: {e}')
    if status not in ('approved', 'implemented'):
        raise _Refusal(f'{rel} is {status}, not approved')
    if _out(root, 'status', '--porcelain', '--untracked-files=all', '--', rel):
        raise _Refusal(f'{rel} has uncommitted changes')

    found = _git(root, 'rev-parse', '-q', '--verify', f'refs/heads/{branch}^{{commit}}')
    if found.returncode:
        if status == 'implemented':
            _say(f'Spec {nnn} is implemented and {branch} is gone: nothing to do.')
            return 0
        raise _Refusal(f'there is no branch {branch} on this computer')
    if not _merged(root, found.stdout.strip()):
        raise _Refusal(
            f'{branch} is not merged into main. Run git pull first. '
            'A squash or a rebase cannot be recognised'
        )
    tree = _worktree(root, branch)
    if tree and tree[1]:
        raise _Refusal(f'the worktree {tree[0]} is locked')
    # A folder that was deleted by hand has nothing to lose.
    if tree and os.path.isdir(tree[0]):
        bad = _in_the_way(tree[0])
        if bad:
            raise _Refusal(f'the worktree {tree[0]} still has: {", ".join(bad)}')

    if status == 'approved':
        _mark(root, rel, nnn)
    else:
        _say(f'{rel} already says implemented.')

    if tree:
        r = _git(root, 'worktree', 'remove', tree[0])
        if r.returncode:
            raise _Refusal(
                f'could not remove the worktree {tree[0]}: {r.stderr.strip()}. '
                f'The commit stays. Left: that worktree and {branch}. Run it again'
            )
        _say(f'Removed the worktree {tree[0]}')
    # -D, because -d compares with the upstream branch. The merge into main was checked above.
    r = _git(root, 'branch', '-q', '-D', branch)
    if r.returncode:
        raise _Refusal(
            f'could not delete {branch}: {r.stderr.strip()}. '
            'The commit stays. Left: that branch. Run it again'
        )
    _say(f'Deleted the branch {branch}')

    _say('Left for you: git push origin main')
    _say(f'And if the branch is still on GitHub: git push origin --delete {branch}')
    return 0


def finish(root: str, spec: str) -> int:
    """Mark a merged spec implemented, then delete its branch and worktree. The exit code."""
    try:
        return _finish(root, spec)
    except _Refusal as e:
        _say('finish: ' + ' '.join(str(e).split()))
        return 1


if __name__ == '__main__':
    sys.exit(finish(H, sys.argv[1] if len(sys.argv) > 1 else ''))
