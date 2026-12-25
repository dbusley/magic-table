#!/usr/bin/env python3
"""Mark a merged spec implemented, then delete its branch and worktree.   make finish SPEC=NNN

Only for a spec whose pull request the owner has merged. It sees a merge, not who made it.
Spec 010 has the rules."""

import glob, os, re, signal, subprocess, sys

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
        # While Ctrl-C is ignored, git also gets its own group: it would stop for it anyway.
        start_new_session=signal.getsignal(signal.SIGINT) == signal.SIG_IGN,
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


def _on_main(root):
    return _git(root, 'symbolic-ref', '-q', 'HEAD').stdout.strip() == 'refs/heads/main'


def _tip(root, branch):
    """The commit of the branch, or '' when there is no such branch."""
    ref = f'refs/heads/{branch}^{{commit}}'
    return _git(root, 'rev-parse', '-q', '--verify', ref).stdout.strip()


def _merged(root, tip):
    merges = _out(root, 'rev-list', '--merges', '--parents', 'refs/heads/main')
    return any(tip in line.split()[2:] for line in merges.splitlines())


def _worktree(root, branch):
    """The path of the branch's worktree, whether it is locked and whether it is the main folder."""
    for i, block in enumerate(_out(root, 'worktree', 'list', '--porcelain').split('\n\n')):
        d = dict(line.partition(' ')[::2] for line in block.split('\n'))
        if d.get('branch') == 'refs/heads/' + branch:
            return d['worktree'], 'locked' in d, i == 0
    return None


def _under_way(root, branch):
    """Is a worktree rebasing or bisecting the branch? Git then lists it as detached."""
    common = os.path.join(root, _out(root, 'rev-parse', '--git-common-dir').strip())
    ref = 'refs/heads/' + branch
    marks = {'rebase-merge/head-name': ref, 'rebase-apply/head-name': ref, 'BISECT_START': branch}
    for d in [common] + glob.glob(os.path.join(glob.escape(common), 'worktrees', '*')):
        for mark, value in marks.items():
            try:
                with open(os.path.join(d, mark), encoding='utf-8', errors='replace') as f:
                    if f.read().strip() == value:
                        return True
            except OSError:
                pass
    return False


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


def _worktree_to_remove(root, branch):
    """The branch's worktree or None. Refuses when the cleanup would fail or lose work."""
    if _under_way(root, branch):
        raise _Refusal(f'a rebase or bisect of {branch} is under way. Finish or abort it')
    tree = _worktree(root, branch)
    if not tree:
        return None
    path, locked, main_folder = tree
    if main_folder:
        raise _Refusal(f'the main folder {path} has {branch} checked out. Switch it away first')
    if locked:
        raise _Refusal(f'the worktree {path} is locked')
    # A folder that was deleted by hand has nothing to lose.
    if os.path.isdir(path):
        bad = _in_the_way(path)
        if bad:
            raise _Refusal(f'the worktree {path} still has: {", ".join(bad)}')
    return path


def _read(path):
    """The bytes of a file, or None when it is gone."""
    try:
        with open(path, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def _mark(root, rel, nnn):
    """Set the status, run the gate and commit. On failure the spec file is put back."""
    path = os.path.join(root, rel)
    before = _read(path)
    text = before.decode('utf-8')
    head = re.match(r'---\n.*?\n---\n', text, re.S)[0]
    new, n = re.subn(r'(?m)^(status:[ \t]*"?)approved\b', r'\g<1>implemented', head)
    if n != 1:
        raise _Refusal(f'cannot find the status line in {rel}')
    others = _out(root, 'status', '--porcelain', '--untracked-files=normal')
    start = _out(root, 'rev-parse', 'HEAD').strip()
    message = f'Mark spec {nnn} implemented'
    after, written = (new + text[len(head) :]).encode('utf-8'), None
    handler = signal.getsignal(signal.SIGINT)
    try:
        with open(path, 'wb') as f:
            f.write(after)
        written = after
        _say(f'{rel}: status is now implemented')
        if others:
            _say('Other files have uncommitted changes, so make verify includes them.')
        _say('Running make verify.')
        # Flags such as -i or -k on the outer make must not let a failed check through.
        env = {k: v for k, v in os.environ.items() if k not in ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL')}
        if subprocess.call(['make', 'verify'], cwd=root, env=env):
            raise _Refusal('make verify failed')
        if not _on_main(root):
            raise _Refusal('the checkout is no longer on main')
        if _read(path) != written:
            raise _Refusal('stopped before the commit')
        r = _git(root, 'commit', '-q', '-m', message, '--', rel)
        if r.returncode:
            sys.stderr.write(r.stdout + r.stderr)
            sys.stderr.flush()
            raise _Refusal('the commit failed')
    except BaseException as e:
        # A second Ctrl-C must not stop the restoring.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        why = 'stopped' if isinstance(e, KeyboardInterrupt) else str(e)
        # Others may have committed meanwhile. Only our own commit counts.
        if message in _out(root, 'log', '--format=%s', f'{start}..HEAD', '--', rel).splitlines():
            raise _Refusal(f'{why} after the commit, which stays. Run it again to finish')
        if written and _read(path) != written:
            raise _Refusal(
                f'{why}. {rel} was changed while this ran, so it was left alone, and its status '
                'line may still say implemented. Nothing was committed or deleted'
            )
        with open(path, 'wb') as f:
            f.write(before)
        _git(root, 'reset', '-q', 'HEAD', '--', rel)
        raise _Refusal(f'{why}. {rel} is as it was, and nothing was deleted')
    finally:
        signal.signal(signal.SIGINT, handler)
    _say(f'Committed: {message}')


def _clean_up(root, branch, tip):
    """Remove the worktree and the branch, if they are still as they were checked."""
    try:
        if _tip(root, branch) != tip:
            raise _Refusal(f'{branch} has changed since it was checked')
        tree = _worktree_to_remove(root, branch)
    except _Refusal as e:
        raise _Refusal(
            f'{e}. The commit stays, and nothing was deleted. Left: {branch} and its worktree'
        )
    if tree:
        r = _git(root, 'worktree', 'remove', tree)
        if r.returncode:
            raise _Refusal(
                f'could not remove the worktree {tree}: {r.stderr.strip()}. '
                f'The commit stays. Left: that worktree and {branch}. Run it again'
            )
        _say(f'Removed the worktree {tree}')
    # -D, because -d compares with the upstream branch. The merge into main was checked above.
    r = _git(root, 'branch', '-q', '-D', branch)
    if r.returncode:
        raise _Refusal(
            f'could not delete {branch}: {r.stderr.strip()}. '
            'The commit stays. Left: that branch. Run it again'
        )
    _say(f'Deleted the branch {branch}')


def _finish(root, spec):
    name = _find(root, spec)
    nnn, rel, branch = name.split('-')[0], f'specs/{name}.md', f'spec/{name}'
    if not _on_main(root):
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

    tip = _tip(root, branch)
    if not tip:
        if status == 'implemented':
            _say(f'Spec {nnn} is implemented and {branch} is gone: nothing to do.')
            return 0
        raise _Refusal(f'there is no branch {branch} on this computer')
    if not _merged(root, tip):
        raise _Refusal(
            f'{branch} is not merged into main. Run git pull first. '
            'A squash or a rebase cannot be recognised'
        )
    _worktree_to_remove(root, branch)

    if status == 'approved':
        _mark(root, rel, nnn)
    else:
        _say(f'{rel} already says implemented.')

    # A cleanup step that has started must finish: half a worktree would block every later run.
    before = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        _clean_up(root, branch, tip)
    finally:
        signal.signal(signal.SIGINT, before)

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
