#!/usr/bin/env python3
"""The steps of a spec that change its status.

make finish SPEC=NNN marks a merged spec implemented, then deletes its branch and worktree.
Only for a spec whose pull request the owner has merged. It sees a merge, not who made it.
Spec 010 has the rules.

make approve SPEC=NNN and make drop SPEC=NNN BECAUSE='...' set a draft's status on main,
commit and push. Only for the owner. Spec 015 has the rules.
approve also merges the draft's docs/ branch and asks about its open questions. Spec 022."""

import contextlib, glob, os, re, shutil, signal, subprocess, sys, tempfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, 'tools'))
from speccheck import HEADINGS, _open_questions, frontmatter

# Ignored files that can be made again. Git deletes every ignored file with a worktree.
_REMAKEABLE = {'__pycache__', '.DS_Store', '.gradle', '.ruff_cache', 'build', 'runtime'}

# The files that only make verify-text reads, or nothing at all. * does not cross a folder.
_TEXT = re.compile(r'(specs|specs/blocked|docs|docs/adr)/[^/]*\.md|README\.md|INTENT\.md')


class _Refusal(Exception):
    pass


def _visible(text):
    """The text with what a terminal would act on, or not show, written as its escape.

    A draft could otherwise erase, hide or reorder what the owner says yes to."""
    return ''.join(
        c if c.isprintable() or c in '\n\t' else c.encode('unicode_escape').decode('ascii')
        for c in text
    )


def _say(line):
    # Flushed, so that our lines stay in order with what make prints.
    print(_visible(line), flush=True)


def _git(root, *args, exact=False):
    """Run git. With exact, a carriage return in its output does not turn into a new line."""
    r = subprocess.run(
        ['git', '-C', root, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        # While Ctrl-C is ignored, git also gets its own group: it would stop for it anyway.
        start_new_session=signal.getsignal(signal.SIGINT) == signal.SIG_IGN,
    )
    r.stdout, r.stderr = (b.decode('utf-8', 'replace') for b in (r.stdout, r.stderr))
    if not exact:
        r.stdout, r.stderr = (
            t.replace('\r\n', '\n').replace('\r', '\n') for t in (r.stdout, r.stderr)
        )
    return r


def _out(root, *args, exact=False):
    r = _git(root, *args, exact=exact)
    if r.returncode:
        raise _Refusal(f'git {args[0]} failed: {r.stderr.strip()}')
    return r.stdout


def _find(root, spec):
    if not spec:
        raise _Refusal('say which spec: make finish SPEC=NNN')
    names = [os.path.basename(p)[:-3] for p in glob.glob(os.path.join(root, 'specs', '[0-9]*.md'))]
    return _match(names, spec)


def _match(names, spec):
    """The one spec that SPEC means."""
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


def _spec_at(root, commit, name):
    """The frontmatter and body of a spec, as they are in a commit."""
    try:
        return frontmatter(_out(root, 'show', f'{commit}:specs/{name}.md'))
    except ValueError as e:
        raise _Refusal(f'specs/{name}.md: {e}')


def _folder_on_main(root):
    """The folder that has main checked out, or None."""
    tree = _worktree(root, 'main')
    # A folder that was deleted by hand is no folder. A locked one may only be out of reach.
    if tree and (tree[1] or os.path.isdir(tree[0])):
        return tree[0]
    return None


def _picking(folder):
    """Is a cherry-pick under way? Between the commits of a series only its list says so."""
    if _git(folder, 'rev-parse', '-q', '--verify', 'CHERRY_PICK_HEAD').returncode == 0:
        return True
    todo = os.path.join(folder, _out(folder, 'rev-parse', '--git-path', 'sequencer/todo').strip())
    return (_read(todo) or b'').startswith(b'pick')


def _remote_main(root):
    """The commit of main on GitHub, '' when it has none, None when it does not answer."""
    r = _git(root, 'ls-remote', 'origin', 'refs/heads/main')
    if r.returncode:
        return None
    found = [line.split() for line in r.stdout.splitlines()]
    return next((sha for sha, ref in found if ref == 'refs/heads/main'), '')


def _check_folders(root, rel):
    """Refuse when a folder is in the way, or main is not level. The folder on main, or None."""
    tree = _folder_on_main(root)
    for folder in dict.fromkeys(f for f in (root, tree) if f):
        if _out(folder, 'status', '--porcelain', '--untracked-files=all', '--', rel):
            raise _Refusal(f'{rel} has uncommitted changes in {folder}')
    _check_state(root, tree)

    here, there = _tip(root, 'main'), _on_github(root)
    if here != there:
        raise _not_level(root, here, there)
    return tree


def _check_state(root, tree):
    """Refuse when something is half done on main."""
    if tree:
        if _git(tree, 'rev-parse', '-q', '--verify', 'MERGE_HEAD').returncode == 0:
            raise _Refusal(f'a merge is under way in {tree}. Finish or abort it')
        if _picking(tree):
            raise _Refusal(f'a cherry-pick is under way in {tree}. Finish or abort it')
    if _under_way(root, 'main'):
        raise _Refusal('a rebase or bisect of main is under way. Finish or abort it')


def _on_github(root):
    """The commit of main on GitHub, which must answer and have one."""
    there = _remote_main(root)
    if there is None:
        raise _Refusal('GitHub cannot be reached: git ls-remote origin failed')
    if not there:
        raise _Refusal('there is no main on GitHub')
    return there


def _not_level(root, here, there):
    if _git(root, 'merge-base', '--is-ancestor', there, here).returncode == 0:
        return _Refusal('the local main is ahead of GitHub. Run git push origin main')
    return _Refusal('the local main and main on GitHub differ. Run git pull on main')


def _text_only(work, there):
    """Is the change from the commit there to the files in work text only?

    A new test that reads a file on the list belongs in test_reviews.py or test_speccheck.py.
    Otherwise the file comes off the list."""
    raw = _out(
        work,
        'diff',
        '--raw',
        '-z',
        '--no-renames',
        '--ignore-submodules=none',
        there,
        '--',
        exact=True,
    ).split('\0')
    for modes, path in zip(raw[::2], raw[1::2]):
        old, new = modes[1:].split()[:2]
        # 000000 is a side where the file is missing. Links and executables have other modes.
        if not {old, new} <= {'000000', '100644'} or not _TEXT.fullmatch(path):
            return False
    return True


def _commit(work, rel, base, there, status, because, message, settle=False):
    """Set the status in the temporary worktree, run the gate and commit.

    The new commit, and whether only the checks for text ran. there is GitHub's main, where the
    change starts. With settle, the open questions become None."""
    path = os.path.join(work, rel)
    text = _read(path).decode('utf-8')
    head = re.match(r'---\n.*?\n---\n', text, re.S)[0]
    reason = f'\ndropped_because: "{because}"' if because else ''
    new, n = re.subn(
        r'(?m)^(status:[ \t]*"?)draft\b(.*)$', lambda m: m[1] + status + m[2] + reason, head
    )
    if n != 1:
        raise _Refusal(f'cannot find the status line in {rel}')
    body = text[len(head) :]
    if settle:
        body = re.sub(
            rf'(?ms)^(## {re.escape(HEADINGS[6])}[ \t]*\n).*?(?=^## |\Z)',
            lambda m: m[1] + '\nNone\n' + ('\n' if m.end() < len(m.string) else ''),
            body,
        )
    after = (new + body).encode('utf-8')
    with open(path, 'wb') as f:
        f.write(after)
    _say(f'{rel}: status is now {status}')
    text_only = _text_only(work, there)
    target = 'verify-text' if text_only else 'verify'
    lead = 'Only text changes, so running' if text_only else 'Running'
    _say(f'{lead} make {target} on main as it will be.')
    # The outer make's flags, such as -i, must not let a failed check through.
    ours = ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL', 'GNUMAKEFLAGS', 'BECAUSE')
    env = {k: v for k, v in os.environ.items() if k not in ours}
    if subprocess.call(['make', target], cwd=work, env=env):
        raise _Refusal(f'make {target} failed')
    if _read(path) != after or _out(work, 'rev-parse', 'HEAD').strip() != base:
        raise _Refusal(f'make {target} changed {rel} or committed')
    r = _git(work, 'commit', '-q', '-m', message, '--', rel)
    if r.returncode:
        sys.stderr.write(_visible(r.stdout + r.stderr))
        sys.stderr.flush()
        raise _Refusal('the commit failed')
    _say(f'Committed: {message}')
    return _out(work, 'rev-parse', 'HEAD').strip(), text_only


def _say_pushed(message, new, text_only):
    _say(f'Pushed "{message}" to main on GitHub ({new[:7]}).')
    if text_only:
        _say(
            'Only the checks for text ran here. GitHub now runs all of make verify on main: '
            'look at the result there.'
        )


def _push(root, new):
    """Push the commit to main on GitHub. Ctrl-C is ignored once it has arrived."""
    try:
        r = _git(root, 'push', '-q', '--no-follow-tags', 'origin', f'{new}:refs/heads/main')
        if not r.returncode:
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            return
        why = f'the push failed: {r.stderr.strip()}'
    except KeyboardInterrupt:
        why = 'the push was stopped'
    try:
        there = _remote_main(root)
    except KeyboardInterrupt:
        there = None
    if there == new:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        return
    if there is None:
        raise _Refusal(
            f'{why}. GitHub does not answer, so the push may have arrived. '
            'Look at main on GitHub before trying again'
        )
    raise _Refusal(f'{why}. Nothing was changed')


def _move_main(root, tree, new, old):
    """Move the local main to what GitHub now has."""
    if tree:
        # A fast-forward leaves other work alone. An autostash would not.
        r = _git(tree, 'merge', '-q', '--ff-only', '--no-autostash', new)
    else:
        r = _git(root, 'update-ref', 'refs/heads/main', new, old)
    if r.returncode:
        raise _Refusal(
            'the change is on GitHub, but the local main could not be moved. '
            f'Run git pull on main. git said: {r.stderr.strip()}'
        )
    _say('Moved the local main to the same commit.')


def _remove_temporary(root, tmp, work):
    before = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        r = _git(root, 'worktree', 'remove', '--force', work)
        if r.returncode and os.path.exists(work):
            _say(f'Could not remove the temporary worktree {work}: {" ".join(r.stderr.split())}')
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    finally:
        signal.signal(signal.SIGINT, before)


@contextlib.contextmanager
def _temporary(root, commit):
    """A worktree of the commit, which is removed at the end."""
    tmp = tempfile.mkdtemp(prefix='magic-table-')
    work = os.path.join(tmp, 'main')
    handler = signal.getsignal(signal.SIGINT)
    try:
        _out(root, 'worktree', 'add', '-q', '--detach', work, commit)
        yield work
    finally:
        _remove_temporary(root, tmp, work)
        signal.signal(signal.SIGINT, handler)


def _specs(root, commit):
    """The names of the specs in a commit."""
    files = _out(root, 'ls-tree', '--name-only', commit, 'specs/').splitlines()
    return [f[6:-3] for f in files if re.fullmatch(r'specs/[0-9].*\.md', f)]


def _fetch(root, here):
    """Fetch main and the docs/ branches. GitHub's main, which has all of the local one."""
    _on_github(root)
    r = _git(
        root,
        'fetch',
        '-q',
        '--prune',
        '--no-tags',
        '--no-recurse-submodules',
        'origin',
        '+refs/heads/main:refs/remotes/origin/main',
        '+refs/heads/docs/*:refs/remotes/origin/docs/*',
    )
    if r.returncode:
        raise _Refusal(f'git fetch failed: {r.stderr.strip()}')
    there = _out(root, 'rev-parse', 'refs/remotes/origin/main').strip()
    if _git(root, 'merge-base', '--is-ancestor', here, there).returncode:
        raise _not_level(root, here, there)
    return there


def _having(root, spec, under):
    """The docs/ branches under a ref folder that have the spec, with its names on each."""
    found = {}
    for ref in _out(root, 'for-each-ref', '--format=%(refname)', under + 'docs/').splitlines():
        names = [n for n in _specs(root, ref) if spec in (n, n.split('-')[0])]
        if names:
            found[ref[len(under) :]] = names
    return found


def _on_branch(root, spec):
    """The one docs/ branch on GitHub that has the spec, and the spec's name there."""
    found = _having(root, spec, 'refs/remotes/origin/')
    if len(found) > 1:
        raise _Refusal(f'more than one branch has {spec}: {", ".join(found)}')
    if not found:
        local = _having(root, spec, 'refs/heads/')
        if local:
            raise _Refusal(
                f'no spec called {spec} on main or on GitHub. Only this computer has it, '
                f'on {", ".join(local)}: push it'
            )
        raise _Refusal(
            f'no spec called {spec} on main or on a docs/ branch on GitHub. '
            'A branch that is only on this computer does not count: push it'
        )
    ((branch, names),) = found.items()
    return branch, _match(names, spec)


def _merge(work, there, branch, name):
    """Merge a docs/ branch from GitHub in the temporary worktree. The files that it changes."""
    rel = f'specs/{name}.md'
    r = _git(
        work, 'merge', '-q', '--no-ff', '--commit', '-m', f'Merge {branch}', f'origin/{branch}'
    )
    if r.returncode:
        unmerged = _out(work, 'diff', '--name-only', '-z', '--diff-filter=U', exact=True)
        clash = [f for f in unmerged.split('\0') if f]
        if clash:
            raise _Refusal(
                f'merging {branch} has a conflict in {", ".join(clash)}. '
                'Merge main into that branch and push it'
            )
        raise _Refusal(f'merging {branch} failed: {(r.stderr + r.stdout).strip()}')
    diff = _out(work, 'diff', '--name-only', '-z', '--no-renames', there, 'HEAD', exact=True)
    changed = [f for f in diff.split('\0') if f]
    old, new = _specs(work, there), _specs(work, 'HEAD')
    if name not in new:
        raise _Refusal(f'merging {branch} does not bring {rel}')

    numbers = {}
    for n in new:
        numbers.setdefault(n.split('-')[0], []).append(n)
    for twins in numbers.values():
        if len(twins) > 1 and not set(twins) <= set(old):
            raise _Refusal(f'two specs would have the same number: {", ".join(sorted(twins))}')

    for f in changed:
        m = re.fullmatch(r'specs/([0-9][^/]*)\.md', f)
        if not m or f == rel:
            continue
        other = m[1]
        was = _spec_at(work, there, other)[0].get('status') if other in old else None
        now = _spec_at(work, 'HEAD', other)[0].get('status') if other in new else 'gone'
        if was is None and now not in ('draft', 'gone'):
            raise _Refusal(f'{branch} adds {other} as {now}. Only drafts may come along')
        if was is not None and was != now:
            raise _Refusal(f'{branch} changes {other} from {was} to {now}')
    return changed


def _waits_for(work, commit, name, d):
    """The dependencies that are approved and not built. Refuses when one is neither."""
    names = _specs(work, commit)
    waits, stops = [], []
    for other in d.get('depends_on', []):
        status = _spec_at(work, commit, other)[0].get('status') if other in names else 'missing'
        if status == 'approved':
            waits.append(f'{other} ({status})')
        elif status != 'implemented':
            stops.append(f'{other} ({status})')
    if stops:
        raise _Refusal(f'{name} cannot wait for {", ".join(stops)}')
    return waits


def _questions(rel, body):
    """The open questions, each with its suggestion. None of them when the section says None."""
    if not _open_questions(body):
        return []
    parts = re.split(r'(?m)^## (.*?)\s*$', body)
    section = dict(zip(parts[1::2], parts[2::2])).get(HEADINGS[6], '').strip('\n')
    before, *items = re.split(r'(?m)^(?=\d+\. )', section)
    if before.strip() or not items:
        raise _Refusal(f'{rel} has text before the first open question, or no numbered question')
    for q in items:
        rest = re.split(r'Suggestion[*_]*:', q, maxsplit=1)
        if len(rest) < 2 or not rest[1].strip(' \t\n*_'):
            raise _Refusal(f'{rel}: open question {q.split(".")[0]} has no suggestion')
    return [q.rstrip(' \t\n') for q in items]


def _ask(rel, questions):
    _say(f'Open questions in {rel}:')
    for q in questions:
        _say(q)
    try:
        answer = input('Approve with these suggestions? [y/N] ')
    except (EOFError, UnicodeError):
        _say('')
        answer = ''
    except KeyboardInterrupt:
        _say('')
        raise
    if answer.lower() not in ('y', 'yes'):
        raise _Refusal('you said no. Nothing was changed')


def _on_disk(tree, path):
    """What writing path in the folder would run into, by the name it has there, or None.

    That name can differ in case, on a disk that ignores case. A link or a file where path needs
    a folder counts too, also a link to a folder or to nothing."""
    found, folder = [], tree
    for part in path.split('/'):
        at = os.path.join(folder, part)
        if not os.path.lexists(at):
            return None
        names = os.listdir(folder)
        if part not in names:
            same = os.lstat(at)
            part = next(n for n in names if os.path.samestat(same, os.lstat(f'{folder}/{n}')))
        found.append(part)
        folder = os.path.join(folder, part)
        if os.path.islink(folder) or not os.path.isdir(folder):
            break
    return '/'.join(found)


def _check_files(root, rel, here, new):
    """Refuse when a folder is in the way of moving main to new. The folder on main, or None."""
    tree = _folder_on_main(root)
    _check_state(root, tree)
    if tree:
        # Step 8 comes after the push, so whatever would stop it has to be found now.
        diff = _out(root, 'diff', '--name-only', '-z', '--no-renames', here, new, exact=True)
        paths = {rel, *(f for f in diff.split('\0') if f)}
        # git status judges what is there: it says nothing about a file that git can handle.
        paths.update([real for p in paths if (real := _on_disk(tree, p))])
        found = _out(
            tree,
            'status',
            '--porcelain',
            '-z',
            '--no-renames',
            '--untracked-files=all',
            '--ignored=matching',
            '--',
            *(f':(literal){p}' for p in sorted(paths)),
            exact=True,
        )
        bad = [e[3:] for e in found.split('\0') if e]
        if bad:
            raise _Refusal(f'uncommitted changes in {tree} are in the way: {", ".join(bad)}')
    if _out(root, 'status', '--porcelain', '--untracked-files=all', '--', rel):
        raise _Refusal(f'{rel} has uncommitted changes in {root}')
    return tree


def _approve(root, spec):
    if not spec:
        raise _Refusal('say which spec: make approve SPEC=NNN')
    here = _tip(root, 'main')
    if not here:
        raise _Refusal('there is no local branch main')
    there = _fetch(root, here)
    _check_state(root, _folder_on_main(root))
    names, branch = _specs(root, there), None
    if any(spec in (n, n.split('-')[0]) for n in names):
        name = _match(names, spec)
    else:
        branch, name = _on_branch(root, spec)
    nnn, rel = name.split('-')[0], f'specs/{name}.md'

    with _temporary(root, there) as work:
        changed = _merge(work, there, branch, name) if branch else []
        merged = _out(work, 'rev-parse', 'HEAD').strip()
        # From the file, which has the text as it is. What git prints loses carriage returns.
        try:
            d, body = frontmatter(_read(os.path.join(work, rel)).decode('utf-8'))
        except ValueError as e:
            raise _Refusal(f'{rel}: {e}')
        if d.get('status') != 'draft':
            raise _Refusal(f'{rel} is {d.get("status")}, not draft')
        waits = _waits_for(work, merged, name, d)
        questions = _questions(rel, body)
        if questions and not (sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()):
            raise _Refusal(f'{rel} has open questions. Run it in a terminal, to answer them')
        _check_files(root, rel, here, merged)
        # Said only now, so that a refusal up to here is one line.
        if branch:
            _say(f'Merged {branch} from GitHub. It changes:')
            for f in changed:
                _say(f'  {f}')
        if questions:
            _ask(rel, questions)

        message = f'Approve spec {nnn}'
        new, text_only = _commit(
            work, rel, merged, there, 'approved', None, message, settle=bool(questions)
        )
        # make verify took a while. What was checked must still hold.
        tree = _check_files(root, rel, here, new)
        if _on_github(root) != there:
            raise _Refusal(
                'main on GitHub moved while this ran. Run it again: it does its own git pull'
            )
        if _tip(root, 'main') != here:
            raise _Refusal('main moved while this ran. Run it again')
        _push(root, new)
        _say_pushed(message, new, text_only)
        _move_main(root, tree, new, here)
    if waits:
        _say(f'{name} is approved and waits for {", ".join(waits)}')
    return 0


def _drop(root, spec, because):
    if not spec:
        raise _Refusal("say which spec: make drop SPEC=NNN BECAUSE='...'")
    because = ' '.join(because.split())
    if not because:
        raise _Refusal("say why: make drop SPEC=NNN BECAUSE='...'")
    if '"' in because or '\\' in because:
        raise _Refusal(
            'the reason has a double quote or a backslash, '
            'and the frontmatter has no escapes for them'
        )
    base = _tip(root, 'main')
    if not base:
        raise _Refusal('there is no local branch main')
    name = _match(_specs(root, base), spec)
    nnn, rel = name.split('-')[0], f'specs/{name}.md'
    d = _spec_at(root, base, name)[0]
    if d.get('status') != 'draft':
        raise _Refusal(f'{rel} is {d.get("status")}, not draft')
    _check_folders(root, rel)

    message = f'Drop spec {nnn}'
    with _temporary(root, base) as work:
        new, text_only = _commit(work, rel, base, base, 'dropped', because, message)
        # make verify took a while. Level with GitHub must still mean level with what we tested.
        tree = _check_folders(root, rel)
        if _tip(root, 'main') != base:
            raise _Refusal('main moved while this ran. Run it again')
        _push(root, new)
        _say_pushed(message, new, text_only)
        _move_main(root, tree, new, base)
    return 0


def _run(verb, step, *args):
    try:
        return step(*args)
    except (_Refusal, OSError) as e:
        why = str(e)
    except KeyboardInterrupt:
        why = 'stopped. Nothing was changed'
    # Escaped before the split, which would take a carriage return for a space.
    _say(f'{verb}: ' + ' '.join(_visible(why).split()))
    return 1


def approve(root: str, spec: str) -> int:
    """Set a draft to approved on main, commit and push. Only for the owner. The exit code."""
    return _run('approve', _approve, root, spec)


def drop(root: str, spec: str, because: str) -> int:
    """Set a draft to dropped on main with the reason, commit and push. Only for the owner. The exit code."""
    return _run('drop', _drop, root, spec, because)


def finish(root: str, spec: str) -> int:
    """Mark a merged spec implemented, then delete its branch and worktree. The exit code."""
    try:
        return _finish(root, spec)
    except _Refusal as e:
        _say('finish: ' + ' '.join(str(e).split()))
        return 1


if __name__ == '__main__':
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == 'approve':
        sys.exit(approve(H, args[1]))
    if len(args) == 2 and args[0] == 'drop':
        sys.exit(drop(H, args[1], os.environ.get('BECAUSE', '')))
    sys.exit(finish(H, args[0] if args else ''))
