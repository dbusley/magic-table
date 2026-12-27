"""make finish, make approve and make drop, on throwaway repositories. Run: python3 -m unittest discover tests"""

import os, pty, select, shutil, signal, subprocess, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID = '007-thing'
SPEC = f'specs/{ID}.md'
BRANCH = f'spec/{ID}'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import finish

MAKEFILE = f"""verify:
\t@grep -m1 '^status:' {SPEC}
\t@test ! -e ../fail
\t@if test -e ../during; then sh ../during; fi
\t@if test -e ../slow; then touch ../started; sleep 30; fi
"""


def git_path():
    """PATH with git's own folder first, when it has the git binary.

    /usr/bin/git on macOS is a launcher that looks up the real git on every call. That is most of
    the cost of a short git command, and these tests run a few thousand of them."""
    own = subprocess.run(
        ['git', '--exec-path'], check=True, stdout=subprocess.PIPE, text=True
    ).stdout.strip()
    path = os.environ['PATH']
    return own + os.pathsep + path if shutil.which('git', path=own) else path


PATH = git_path()
GIT = shutil.which('git', path=PATH)


def spec_text(status):
    # The body repeats the line, so a careless replace shows.
    return f'---\nid: "{ID}"\nstatus: {status}\n---\n\n# Spec\n\nstatus: approved\n'


class Repo(unittest.TestCase):
    """A throwaway repository and ways to run things in it. It has no tests of its own."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = os.path.realpath(tmp.name)
        self.repo = os.path.join(self.base, 'repo')
        self.tree = os.path.join(self.base, 'tree')
        # Nothing of the user's: no identity, signing, hooks or branch name from their settings,
        # and no GIT_DIR that would point git at another repository.
        drop = ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL', 'XDG_CONFIG_HOME', 'SPEC', 'BECAUSE')
        self.env = {
            k: v for k, v in os.environ.items() if not k.startswith('GIT_') and k not in drop
        }
        self.env.update(
            HOME=self.base,
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM='1',
            GIT_AUTHOR_NAME='Test',
            GIT_AUTHOR_EMAIL='test@example.invalid',
            GIT_COMMITTER_NAME='Test',
            GIT_COMMITTER_EMAIL='test@example.invalid',
            PYTHONDONTWRITEBYTECODE='1',
            GIT_ALLOW_PROTOCOL='file',
            GIT_CEILING_DIRECTORIES=self.base,
            PATH=PATH,
        )
        os.makedirs(os.path.join(self.repo, 'tools'))
        self.git('init', '-q')
        self.git('symbolic-ref', 'HEAD', 'refs/heads/main')
        for f in ('finish.py', 'speccheck.py'):
            shutil.copy(os.path.join(ROOT, 'tools', f), os.path.join(self.repo, 'tools', f))
        self.write('Makefile', MAKEFILE)
        self.write('.gitignore', 'games/\nruntime/\n__pycache__/\n')
        self.write(SPEC, spec_text('approved'))
        self.write('code.py', 'one\n')
        self.commit('start')

    def git(self, *args, at=None):
        return subprocess.run(
            ['git', *args],
            cwd=at or self.repo,
            env=self.env,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ).stdout

    def write(self, path, text, at=None):
        p = os.path.join(at or self.repo, path)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(text)

    def read(self, path):
        with open(os.path.join(self.repo, path), encoding='utf-8', newline='') as f:
            return f.read()

    def commit(self, message, at=None):
        self.git('add', '-A', at=at)
        self.git('commit', '-q', '-m', message, at=at)

    def build(self, merge=True, tree=True):
        """A branch with one commit, in its own worktree, merged into main."""
        if tree:
            self.git('worktree', 'add', '-q', '-b', BRANCH, self.tree)
            at = self.tree
        else:
            self.git('switch', '-q', '-c', BRANCH)
            at = self.repo
        self.write('code.py', 'two\n', at=at)
        self.commit('build', at=at)
        if not tree:
            self.git('switch', '-q', 'main')
        if merge:
            self.git('merge', '-q', '--no-ff', '-m', 'merge', BRANCH)

    def hook(self, name, script):
        path = os.path.join(self.repo, '.git', 'hooks', name)
        self.write(path, '#!/bin/sh\n' + script + '\n')
        os.chmod(path, 0o755)

    def wrap_git(self, when, script):
        """A git on the PATH that first runs a script for some commands."""
        path = os.path.join(self.base, 'bin', 'git')
        case = f'case "$*" in *"{when}"*) {script} ;; esac'
        self.write(path, f'#!/bin/sh\n{case}\nexec "{GIT}" "$@"\n')
        os.chmod(path, 0o755)
        self.env['PATH'] = os.path.dirname(path) + os.pathsep + PATH

    def interrupted(self, *markers, args=('007',)):
        """Run tools/finish.py and press Ctrl-C as each marker file appears, as from a terminal."""
        start = (
            'import runpy, signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler); '
            'sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")'
        )
        p = subprocess.Popen(
            [sys.executable, '-c', start, os.path.join(self.repo, 'tools', 'finish.py'), *args],
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        for marker in markers:
            for _ in range(600):
                if os.path.exists(os.path.join(self.base, marker)):
                    break
                time.sleep(0.05)
            self.assertTrue(os.path.exists(os.path.join(self.base, marker)))
            os.killpg(p.pid, signal.SIGINT)
        out = p.communicate(timeout=60)[0]
        return p.returncode, out

    def finish(self, spec='007', at=None):
        r = subprocess.run(
            [sys.executable, os.path.join(at or self.repo, 'tools', 'finish.py'), spec],
            cwd=at or self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        return r.returncode, r.stdout

    def branches(self):
        return self.git('for-each-ref', '--format=%(refname:short)', 'refs/heads').split()


class Finish(Repo):
    def state(self):
        """Everything finish could change."""
        status = ('status', '--porcelain', '--ignored', '--untracked-files=all')
        return (
            self.read(SPEC),
            self.git('for-each-ref'),
            self.git('worktree', 'list', '--porcelain'),
            self.git(*status),
            self.git(*status, at=self.tree) if os.path.isdir(self.tree) else '',
        )

    def refused(self, spec='007', *words):
        before = self.state()
        code, out = self.finish(spec)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertTrue(out.startswith('finish: '), out)
        for w in words:
            self.assertIn(w, out)
        self.assertEqual(self.state(), before)

    def assert_finished(self):
        self.assertEqual(self.read(SPEC), spec_text('implemented'))
        self.assertEqual(self.git('log', '-1', '--format=%s').strip(), 'Mark spec 007 implemented')
        self.assertEqual(self.git('show', '--name-only', '--format=', 'HEAD').split(), [SPEC])
        self.assertEqual(self.branches(), ['main'])
        self.assertFalse(os.path.exists(self.tree))
        self.assertEqual(self.git('worktree', 'list').count('\n'), 1)

    def test_after_a_merge(self):
        for tree, spec in ((True, '007'), (False, ID)):
            with self.subTest(tree=tree):
                if not tree:
                    self.doCleanups()
                    self.setUp()
                self.build(tree=tree)
                asked = os.path.join(self.base, 'removal')
                self.wrap_git('worktree remove', f'echo "$*" > "{asked}"')
                code, out = self.finish(spec)
                self.assertEqual(code, 0, out)
                self.assertIn('status: implemented', out)  # the output of make verify
                self.assertIn('Running make verify.\n', out)  # all of it, not only for text
                self.assertNotIn('verify-text', out)
                self.assertIn('git push origin main\n', out)
                self.assertIn(f'git push origin --delete {BRANCH}', out)
                self.assertNotIn('uncommitted', out)
                self.assertEqual(self.git('status', '--porcelain'), '')
                self.assert_finished()
                if tree:  # without --force
                    with open(asked, encoding='utf-8') as f:
                        self.assertEqual(f.read(), f'-C {self.repo} worktree remove {self.tree}\n')

    def test_staged_files_stay(self):
        self.build()
        self.write('code.py', 'staged\n')
        self.git('add', 'code.py')
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertLess(out.index('uncommitted'), out.index('status: implemented\n'), out)
        self.assertEqual(self.git('diff', '--cached', '--name-only').split(), ['code.py'])
        self.assert_finished()

    def assert_failed_cleanly(self, before, code, out):
        self.assertEqual(code, 1, out)
        self.assertTrue(out.splitlines()[-1].startswith('finish: '), out)
        self.assertEqual(self.state(), before)

    def test_failure_changes_nothing(self):
        self.build()
        before = self.state()
        self.write('fail', '', at=self.base)
        self.assert_failed_cleanly(before, *self.finish())
        os.remove(os.path.join(self.base, 'fail'))
        self.hook('pre-commit', 'exit 1')
        self.assert_failed_cleanly(before, *self.finish())
        os.remove(os.path.join(self.repo, '.git', 'hooks', 'pre-commit'))

        # Ctrl-C while make verify runs.
        self.write('slow', '', at=self.base)
        self.assert_failed_cleanly(before, *self.interrupted('started'))

    def test_second_interrupt_while_restoring(self):
        self.build()
        before = self.state()
        self.write('slow', '', at=self.base)
        self.wrap_git('log --format', f'touch "{self.base}/restoring"; sleep 1')
        code, out = self.interrupted('started', 'restoring')
        self.assertNotIn('Traceback', out)
        self.assert_failed_cleanly(before, code, out)

    def test_spec_edited_during_verify(self):
        for result in (0, 1):
            with self.subTest(verify_exit=result):
                if result:
                    self.doCleanups()
                    self.setUp()
                self.build()
                head = self.git('rev-parse', 'HEAD')
                self.write('during', f'echo edit >> {SPEC}; exit {result}\n', at=self.base)
                code, out = self.finish()
                self.assertEqual(code, 1, out)
                last = out.splitlines()[-1]
                self.assertTrue(last.startswith('finish: '), out)
                self.assertIn('may still say implemented', last)
                self.assertEqual(self.read(SPEC), spec_text('implemented') + 'edit\n')
                self.assertEqual(self.git('rev-parse', 'HEAD'), head)
                self.assertIn(BRANCH, self.branches())
                self.assertTrue(os.path.isdir(self.tree))

    def test_commit_by_another_during_verify(self):
        self.build()
        self.write('during', 'git commit -q --allow-empty -m other; exit 1\n', at=self.base)
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertIn('as it was', out.splitlines()[-1])
        self.assertEqual(self.read(SPEC), spec_text('approved'))
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.git('log', '-1', '--format=%s').strip(), 'other')
        self.assertIn(BRANCH, self.branches())

    def test_switched_away_during_verify(self):
        self.build()
        main = self.git('rev-parse', 'main')
        self.write('during', 'git switch -q -c elsewhere\n', at=self.base)
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertIn('main', out.splitlines()[-1])
        self.assertEqual(self.read(SPEC), spec_text('approved'))
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.git('rev-parse', 'main', 'elsewhere'), main * 2)
        self.assertTrue(os.path.isdir(self.tree))

    def test_new_work_during_verify(self):
        for what, script, word in (
            ('commit', 'git -C ../tree commit -q --allow-empty -m late', 'changed'),
            ('games', 'mkdir ../tree/games && touch ../tree/games/g', 'games/'),
        ):
            with self.subTest(what):
                if what == 'games':
                    self.doCleanups()
                    self.setUp()
                self.build()
                self.write('during', script + '\n', at=self.base)
                code, out = self.finish()
                self.assertEqual(code, 1, out)
                last = out.splitlines()[-1]
                self.assertTrue(last.startswith('finish: '), out)
                for w in (word, 'nothing was deleted', BRANCH):
                    self.assertIn(w, last)
                self.assertEqual(self.read(SPEC), spec_text('implemented'))
                self.assertEqual(self.git('status', '--porcelain'), '')
                self.assertIn(BRANCH, self.branches())
                self.assertTrue(os.path.isdir(self.tree))

    def test_interrupt_during_cleanup(self):
        for when in ('worktree remove', 'branch -q -D'):
            with self.subTest(when):
                if when != 'worktree remove':
                    self.doCleanups()
                    self.setUp()
                self.build()
                self.wrap_git(when, f'touch "{self.base}/cleaning"; sleep 1')
                code, out = self.interrupted('cleaning')
                self.assertEqual(code, 0, out)
                self.assertNotIn('Traceback', out)
                self.assert_finished()

    def test_branch_in_use(self):
        """Refused before anything changes: git could not delete the branch at the end."""
        for what in ('rebase', 'bisect'):
            with self.subTest(what):
                if what == 'bisect':
                    self.doCleanups()
                    self.setUp()
                self.build()
                if what == 'rebase':
                    with self.assertRaises(subprocess.CalledProcessError):
                        self.git('rebase', '--exec', 'false', 'HEAD~1', at=self.tree)
                else:
                    self.git('bisect', 'start', at=self.tree)
                    self.git('switch', '-q', '--detach', at=self.tree)
                self.refused('007', 'rebase or bisect', BRANCH)

    def test_branch_in_the_main_folder(self):
        # main is in a linked worktree, and git cannot remove the main folder.
        self.build(tree=False)
        self.git('switch', '-q', BRANCH)
        self.git('worktree', 'add', '-q', self.tree, 'main')
        head = self.git('rev-parse', 'main')
        code, out = self.finish(at=self.tree)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertIn('main folder', out)
        self.assertEqual(self.git('rev-parse', 'main'), head)
        self.assertEqual(self.git('status', '--porcelain', at=self.tree), '')

    def test_refuses(self):
        self.build()
        self.refused('', 'SPEC')
        self.refused('099', '099')
        self.refused('7', '7')
        self.git('switch', '-q', '-c', 'other')
        self.refused('007', 'main')
        self.git('switch', '-q', 'main')
        self.git('branch', '-q', '-D', 'other')
        self.write(SPEC, spec_text('approved') + 'more\n')
        self.refused('007', 'uncommitted')
        self.git('add', SPEC)
        self.refused('007', 'uncommitted')
        self.git('reset', '-q', '--hard')
        self.write(SPEC, spec_text('draft'))
        self.commit('draft')
        self.refused('007', 'draft')
        self.write('specs/007-twin.md', spec_text('approved'))
        self.commit('twin')
        self.refused('007', 'more than one')

    def test_not_merged(self):
        self.refused('007', 'no branch')
        self.git('branch', BRANCH)
        self.refused('007', 'not merged', 'git pull', 'squash', 'rebase')
        self.git('branch', '-q', '-D', BRANCH)
        # An empty branch at a commit that a merge has as its first parent only.
        self.git('switch', '-q', '-c', 'other')
        self.git('commit', '-q', '--allow-empty', '-m', 'other')
        self.git('switch', '-q', 'main')
        self.git('merge', '-q', '--no-ff', '-m', 'merge other', 'other')
        self.git('branch', BRANCH, 'HEAD^1')
        self.refused('007', 'not merged')
        self.git('branch', '-q', '-D', BRANCH, 'other')
        self.build(merge=False)
        self.refused('007', 'not merged', 'git pull')
        self.git('merge', '-q', '--squash', BRANCH)
        self.git('commit', '-q', '-m', 'squashed')
        self.refused('007', 'not merged', 'squash')

    def test_worktree_with_work_in_it(self):
        self.build()
        self.write('code.py', 'changed\n', at=self.tree)
        self.refused('007', 'code.py')
        self.git('checkout', '-q', 'code.py', at=self.tree)
        self.write('new.txt', 'x\n', at=self.tree)
        self.refused('007', 'new.txt')
        os.remove(os.path.join(self.tree, 'new.txt'))
        self.write('games/one/summary.json', '{}', at=self.tree)
        self.refused('007', 'games/')
        shutil.rmtree(os.path.join(self.tree, 'games'))
        self.git('worktree', 'lock', self.tree)
        self.refused('007', 'locked')
        self.git('worktree', 'unlock', self.tree)
        self.write('runtime/x.jar', 'x', at=self.tree)
        self.write('tools/__pycache__/x.pyc', 'x', at=self.tree)
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assert_finished()

    def test_run_again(self):
        # The worktree cannot be removed.
        self.build()
        self.wrap_git('worktree remove', 'exit 1')
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.splitlines()[-1].startswith('finish: '), out)
        self.assertIn(BRANCH, out.splitlines()[-1])
        self.assertIn(BRANCH, self.branches())
        self.assertTrue(os.path.isdir(self.tree))
        self.wrap_git('nothing like this', ':')
        # Now the branch cannot be deleted: git finds its lock taken.
        lock = os.path.join(self.repo, '.git', 'refs', 'heads', BRANCH + '.lock')
        self.write(lock, '')
        made = self.git('rev-parse', 'HEAD')
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertIn(BRANCH, out.splitlines()[-1])
        self.assertIn(BRANCH, self.branches())
        os.remove(lock)
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.git('rev-parse', 'HEAD'), made)
        self.assert_finished()
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertIn('nothing to do', out)
        self.assertEqual(self.git('rev-parse', 'HEAD'), made)

    def test_make_finish(self):
        with open(os.path.join(ROOT, 'Makefile'), encoding='utf-8') as f:
            lines = f.read().split('\n')
        self.assertEqual(lines[lines.index('finish:') + 1], '\t@$(PY) tools/finish.py "$(SPEC)"')
        for start, word in (('.PHONY:', 'finish'), ('SOURCES =', 'tools/finish.py')):
            self.assertIn(word, next(l for l in lines if l.startswith(start)).split())


DRAFT = f"""---
id: "{ID}"
status: draft
depends_on: []
---

# Spec

status: draft

## 7. Open questions

None
"""
APPROVED = DRAFT.replace('status: draft\ndepends', 'status: approved\ndepends')
WHY = 'No use.'
DROPPED = DRAFT.replace('status: draft\ndepends', f'status: dropped\ndropped_because: "{WHY}"\ndepends')


def dependency(name, status):
    return f'---\nid: "{name}"\nstatus: {status}\n---\n'


class GitHub(Repo):
    """make approve and make drop. GitHub is a second repository on disk. No tests of its own."""

    def setUp(self):
        super().setUp()
        self.github = os.path.join(self.base, 'github.git')
        tmp = os.path.join(self.base, 'tmp')
        os.mkdir(tmp)
        self.env['TMPDIR'] = tmp
        # Absolute paths, because make verify runs in a temporary worktree.
        at = self.base
        self.write(
            'Makefile',
            # make verify-text fails, waits and hands over in the same ways as make verify.
            'verify verify-text:\n'
            f"\t@grep -m1 '^status:' {SPEC}\n"
            '\t@test -z "$$BECAUSE"\n'
            f'\t@test ! -e "{at}/fail"\n'
            f'\t@if test -e "{at}/during"; then sh "{at}/during"; fi\n'
            f'\t@if test -e "{at}/slow"; then touch "{at}/started"; sleep 30; fi\n',
        )
        self.write(SPEC, DRAFT)
        self.commit('draft')
        self.git('init', '-q', '--bare', self.github)
        self.git('remote', 'add', 'origin', self.github)
        self.git('push', '-q', 'origin', 'main')

    def decide(self, *args):
        return self.finish_args(args)

    def finish_args(self, args):
        r = subprocess.run(
            [sys.executable, os.path.join(self.repo, 'tools', 'finish.py'), *args],
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        return r.returncode, r.stdout

    def approve(self, spec='007'):
        return self.decide('approve', spec)

    def drop(self, spec='007', because=WHY):
        self.env['BECAUSE'] = because
        return self.decide('drop', spec)

    def there(self, *args):
        return self.git('--git-dir', self.github, *args)

    def mains(self):
        """The commit of the local main and of main on GitHub."""
        return (
            self.git('rev-parse', 'refs/heads/main').strip(),
            self.there('rev-parse', 'refs/heads/main').strip(),
        )

    def folder(self, at):
        """The branch, git status and the files of one folder."""
        if not os.path.isdir(at):
            return None
        files = {}
        for d, dirs, names in os.walk(at):
            dirs[:] = [x for x in dirs if x != '.git']
            for n in names + [x for x in dirs if os.path.islink(os.path.join(d, x))]:
                if n != '.git':
                    path = os.path.join(d, n)
                    if os.path.islink(path):
                        files[os.path.relpath(path, at)] = os.readlink(path)
                        continue
                    with open(path, 'rb') as f:
                        files[os.path.relpath(path, at)] = f.read()
        return (
            self.git('rev-parse', '--abbrev-ref', 'HEAD', at=at),
            self.git('status', '--porcelain', '--untracked-files=all', at=at),
            files,
        )

    def left(self):
        """Temporary worktrees that were not removed."""
        return os.listdir(os.path.join(self.base, 'tmp'))

    def state(self):
        return (
            self.mains(),
            self.folder(self.repo),
            self.folder(self.tree),
            self.git('worktree', 'list', '--porcelain'),
            self.left(),
        )

    def refused(self, run, *words):
        before = self.state()
        code, out = run()
        self.assertEqual(code, 1, out)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertRegex(out, '^(approve|drop): ')
        for w in words:
            self.assertIn(w, out)
        self.assertEqual(self.state(), before)

    def both_refuse(self, *words, spec='007'):
        self.refused(lambda: self.approve(spec), 'approve: ', *words)
        self.refused(lambda: self.drop(spec), 'drop: ', *words)

    def failed(self, before, code, out):
        self.assertEqual(code, 1, out)
        self.assertRegex(out.splitlines()[-1], '^(approve|drop): ')
        self.assertNotIn('Traceback', out)
        self.assertEqual(self.state(), before)

    def put(self, files, push=True):
        """Commit files on main, and put them on GitHub."""
        for path, text in files.items():
            self.write(path, text)
            self.git('add', path)
        self.git('commit', '-q', '-m', 'put')
        if push:
            self.git('push', '-q', 'origin', 'main')

    def again(self):
        self.doCleanups()
        self.setUp()

    def busy(self):
        """Staged, unstaged and untracked work in other files."""
        self.write('staged.py', 'staged\n')
        self.git('add', 'staged.py')
        self.write('code.py', 'unstaged\n')
        self.write('untracked.txt', 'untracked\n')

    def decided(self, before, text, message):
        """One commit with only the spec file, on both mains."""
        here, there = self.mains()
        self.assertEqual(here, there)
        self.assertEqual(self.git('rev-parse', 'main^').strip(), before)
        self.assertEqual(self.git('log', '-1', '--format=%s', 'main').strip(), message)
        self.assertEqual(self.git('show', '--name-only', '--format=', 'main').split(), [SPEC])
        self.assertEqual(self.git('show', f'main:{SPEC}'), text)
        self.assertEqual(self.left(), [])


class Decide(GitHub):
    def test_approve_from_another_branch(self):
        self.git('switch', '-q', '-c', 'other')
        self.busy()
        before, folder, main = self.folder(self.repo), self.repo, self.mains()[0]
        code, out = self.approve()
        self.assertEqual(code, 0, out)
        self.assertIn('status: approved', out)  # the output of make verify
        self.assertIn('Approve spec 007', out)
        self.decided(main, APPROVED, 'Approve spec 007')
        self.assertEqual(self.folder(folder), before)
        self.assertEqual(self.git('worktree', 'list').count('\n'), 1)

    def test_approve_on_main(self):
        # The folder on main is the one the command runs in, or another worktree.
        for where in ('here', 'worktree'):
            with self.subTest(where):
                if where == 'worktree':
                    self.again()
                    self.git('switch', '-q', '-c', 'other')
                    self.git('worktree', 'add', '-q', self.tree, 'main')
                at = self.repo if where == 'here' else self.tree
                # An autostash would bring code.py back with nothing staged.
                self.git('config', 'merge.autoStash', 'true')
                self.write('code.py', 'staged\n', at=at)
                self.git('add', 'code.py', at=at)
                self.write('code.py', 'unstaged\n', at=at)
                self.write('untracked.txt', 'untracked\n', at=at)
                before, main = self.folder(at), self.mains()[0]
                code, out = self.approve(ID)
                self.assertEqual(code, 0, out)
                self.decided(main, APPROVED, 'Approve spec 007')
                before[2][os.path.normpath(SPEC)] = APPROVED.encode()
                self.assertEqual(self.folder(at), before)

    def test_refuses(self):
        self.both_refuse('SPEC', spec='')
        self.both_refuse('099', spec='099')
        self.both_refuse('7', spec='7')

        # The spec file has uncommitted changes, where the command runs.
        self.write(SPEC, DRAFT + 'more\n')
        self.both_refuse('uncommitted')
        self.git('add', SPEC)
        self.both_refuse('uncommitted')
        self.git('reset', '-q', '--hard')
        # On another branch, and in the folder on main.
        self.git('switch', '-q', '-c', 'other')
        self.write(SPEC, DRAFT + 'more\n')
        self.both_refuse('uncommitted')
        self.git('checkout', '-q', SPEC)
        self.git('worktree', 'add', '-q', self.tree, 'main')
        self.write(SPEC, DRAFT + 'more\n', at=self.tree)
        self.both_refuse('uncommitted', self.tree)
        self.git('checkout', '-q', SPEC, at=self.tree)

        # A merge and a cherry-pick in the folder on main.
        self.git('commit', '-q', '--allow-empty', '-m', 'side')
        self.write('code.py', 'side\n')
        self.commit('side')
        self.git('merge', '-q', '--no-ff', '--no-commit', 'other', at=self.tree)
        self.both_refuse('merge')
        self.git('merge', '--abort', at=self.tree)
        self.write('code.py', 'main\n', at=self.tree)
        self.git('commit', '-q', '-a', '-m', 'main side', at=self.tree)
        self.git('push', '-q', 'origin', 'main')
        with self.assertRaises(subprocess.CalledProcessError):
            self.git('cherry-pick', 'other', at=self.tree)
        self.both_refuse('cherry-pick')
        self.git('cherry-pick', '--abort', at=self.tree)

        # A rebase and a bisect of main.
        with self.assertRaises(subprocess.CalledProcessError):
            self.git('rebase', '--exec', 'false', 'HEAD~1', at=self.tree)
        self.both_refuse('rebase')
        self.git('rebase', '--abort', at=self.tree)
        self.git('bisect', 'start', at=self.tree)
        self.git('switch', '-q', '--detach', at=self.tree)
        self.both_refuse('bisect')

        # Every status but draft, read from main and not from the folder.
        self.again()
        for status in ('approved', 'implemented', 'superseded', 'dropped'):
            with self.subTest(status):
                self.put({SPEC: DRAFT.replace('status: draft\ndepends', f'status: {status}\ndepends')})
                self.both_refuse(status)
        self.git('switch', '-q', '-c', 'other')
        self.put({SPEC: DRAFT}, push=False)
        self.both_refuse('dropped')

        self.git('switch', '-q', 'main')
        self.put({'specs/007-twin.md': dependency('007-twin', 'draft')})
        self.both_refuse('more than one')

    def test_open_question(self):
        asking = DRAFT.replace('\nNone\n', '\n1. Which colour?\n')
        self.put({SPEC: asking})
        self.refused(self.approve, 'open question')
        main = self.mains()[0]
        code, out = self.drop()
        self.assertEqual(code, 0, out)
        dropped = DROPPED.replace('\nNone\n', '\n1. Which colour?\n')
        self.decided(main, dropped, 'Drop spec 007')

    def test_waiting_for(self):
        statuses = ('draft', 'approved', 'superseded', 'dropped', 'implemented')
        names = [f'00{i}-{s}' for i, s in enumerate(statuses, 1)]
        needs = DRAFT.replace(
            'depends_on: []', 'depends_on:\n' + '\n'.join(f'  - "{n}"' for n in names)
        )
        files = {f'specs/{n}.md': dependency(n, s) for n, s in zip(names, statuses)}
        self.put({**files, SPEC: needs})
        stopping = [names[0], names[2], names[3]]
        said = ', '.join(f'{n} ({n[4:]})' for n in stopping)
        self.refused(self.approve, f'approve: {ID} cannot wait for {said}\n')

        self.put({f'specs/{n}.md': dependency(n, 'implemented') for n in stopping})
        main = self.mains()[0]
        code, out = self.approve()
        self.assertEqual(code, 0, out)
        approved = needs.replace('status: draft\ndepends', 'status: approved\ndepends')
        self.decided(main, approved, 'Approve spec 007')

    def test_not_level(self):
        start = self.mains()[0]
        self.git('commit', '-q', '--allow-empty', '-m', 'ahead')
        self.both_refuse('git push origin main')
        self.git('push', '-q', 'origin', 'main')
        self.git('reset', '-q', '--hard', start)
        # approve catches up by itself: OneStep.test_pulls.
        self.refused(self.drop, 'drop: ', 'git pull')
        self.git('commit', '-q', '--allow-empty', '-m', 'and ahead')
        self.both_refuse('git pull')
        self.git('remote', 'set-url', 'origin', os.path.join(self.base, 'gone.git'))
        self.both_refuse('GitHub cannot be reached')

    def test_failure_changes_nothing(self):
        self.busy()
        before = self.state()
        flag = os.path.join(self.base, 'fail')
        self.write('fail', '', at=self.base)
        self.failed(before, *self.approve())
        self.failed(before, *self.drop())
        os.remove(flag)

        self.hook('pre-commit', 'exit 1')
        self.failed(before, *self.approve())
        os.remove(os.path.join(self.repo, '.git', 'hooks', 'pre-commit'))

        refuse = os.path.join(self.github, 'hooks', 'pre-receive')
        self.write(refuse, '#!/bin/sh\nexit 1\n')
        os.chmod(refuse, 0o755)
        code, out = self.approve()
        self.assertIn('push', out.splitlines()[-1])
        self.failed(before, code, out)
        os.remove(refuse)

        # Ctrl-C while make verify runs, and again while the temporary worktree is removed.
        self.write('slow', '', at=self.base)
        self.wrap_git('worktree remove', f'touch "{self.base}/removing"; sleep 1')
        self.failed(before, *self.interrupted('started', 'removing', args=('approve', '007')))

    def test_changes_during_verify(self):
        """The checks are made again before the push, because make verify takes a while."""
        clone = os.path.join(self.base, 'clone')
        self.git('clone', '-q', '-b', 'main', self.github, clone)
        for what, script, word in (
            ('edit', f'echo edit >> "{self.repo}/{SPEC}"', 'uncommitted'),
            (
                'github',
                f'git -C "{clone}" commit -q --allow-empty -m other && git -C "{clone}" push -q',
                'git pull',
            ),
        ):
            with self.subTest(what):
                self.write('during', script + '\n', at=self.base)
                here = self.mains()[0]
                code, out = self.approve()
                self.assertEqual(code, 1, out)
                self.assertIn(word, out.splitlines()[-1])
                self.assertEqual(self.mains()[0], here)
                self.assertNotIn('Approve', self.there('log', '--format=%s', 'main'))
                self.assertEqual(self.left(), [])
                self.git('checkout', '-q', SPEC)

    def test_push_is_not_forced(self):
        """Somebody pushes after the last check. Their commit stays on GitHub."""
        clone = os.path.join(self.base, 'clone')
        self.git('clone', '-q', '-b', 'main', self.github, clone)
        self.git('commit', '-q', '--allow-empty', '-m', 'other', at=clone)
        theirs = self.git('rev-parse', 'HEAD', at=clone).strip()
        self.wrap_git(' push ', f'"{GIT}" -C "{clone}" push -q')
        before = self.state()
        code, out = self.approve()
        self.assertEqual(code, 1, out)
        self.assertIn('push failed', out.splitlines()[-1])
        here = before[0][0]
        self.assertEqual(self.state(), ((here, theirs), *before[1:]))

    def test_push_in_doubt(self):
        real = GIT
        # The push arrives, and git says that it failed.
        self.wrap_git(' push ', f'"{real}" "$@"; exit 1')
        main = self.mains()[0]
        code, out = self.approve()
        self.assertEqual(code, 0, out)
        self.decided(main, APPROVED, 'Approve spec 007')

        # GitHub stops answering after a push that did not arrive.
        self.again()
        lost = f'"{self.base}/lost"'
        self.wrap_git('', f'case "$*" in *" push "*) touch {lost}; exit 1 ;; '
                      f'*ls-remote*) test ! -e {lost} || exit 128 ;; esac')
        before = self.mains()
        code, out = self.approve()
        self.assertEqual(code, 1, out)
        self.assertIn('may have arrived', out.splitlines()[-1])
        self.assertEqual(self.mains(), before)
        self.assertEqual(self.left(), [])

        # Ctrl-C during the push, after it arrived and before.
        for arrived in (True, False):
            with self.subTest(arrived=arrived):
                self.again()
                push = f'"{real}" "$@"; ' if arrived else ''
                self.wrap_git(' push ', f'{push}touch "{self.base}/pushing"; sleep 30')
                main, before = self.mains()[0], self.state()
                code, out = self.interrupted('pushing', args=('approve', '007'))
                if arrived:
                    self.assertEqual(code, 0, out)
                    self.decided(main, APPROVED, 'Approve spec 007')
                else:
                    self.failed(before, code, out)

    def test_local_main_stuck(self):
        for where in ('folder', 'no folder'):
            with self.subTest(where):
                if where == 'no folder':
                    self.again()
                    self.git('switch', '-q', '-c', 'other')
                self.write('during', f'touch "{self.repo}/.git/refs/heads/main.lock"\n', at=self.base)
                main = self.mains()[0]
                code, out = self.approve()
                self.assertEqual(code, 1, out)
                last = out.splitlines()[-1]
                for w in ('approve: ', 'on GitHub', 'git pull'):
                    self.assertIn(w, last)
                here, there = self.mains()
                self.assertEqual(here, main)
                self.assertEqual(self.there('rev-parse', 'main^').strip(), main)
                self.assertEqual(self.left(), [])

    def test_interrupt_after_the_push(self):
        for when in ('--ff-only', 'worktree remove'):
            with self.subTest(when):
                if when == 'worktree remove':
                    self.again()
                self.wrap_git(when, f'touch "{self.base}/late"; sleep 1')
                main = self.mains()[0]
                code, out = self.interrupted('late', args=('approve', '007'))
                self.assertEqual(code, 0, out)
                self.assertNotIn('Traceback', out)
                self.decided(main, APPROVED, 'Approve spec 007')

    def test_temporary_worktree_stays(self):
        self.wrap_git('worktree remove', 'exit 1')
        code, out = self.approve()
        self.assertEqual(code, 0, out)
        (left,) = self.left()
        self.assertIn(os.path.join(self.base, 'tmp', left), out.splitlines()[-1])

    def test_drop(self):
        self.git('switch', '-q', '-c', 'other')
        self.busy()
        before, main = self.folder(self.repo), self.mains()[0]
        code, out = self.drop()
        self.assertEqual(code, 0, out)
        self.assertIn('status: dropped', out)
        self.decided(main, DROPPED, 'Drop spec 007')
        self.assertEqual(self.folder(self.repo), before)

    def text_only(self, there):
        """What finish.py says about the change from there to the files in the folder."""
        with mock.patch.dict(os.environ, self.env, clear=True):
            return finish._text_only(self.repo, there)

    def change(self, there, *steps):
        """Go back to there, make the changes, and put them in the index."""
        self.git('reset', '-q', '--hard', there)
        self.git('clean', '-q', '-f', '-d', '-x')
        for step, *args in steps:
            if step == 'write':
                self.write(args[0], 'new\n')
            elif step == 'delete':
                self.git('rm', '-q', '--', args[0])
            elif step == 'move':
                os.makedirs(os.path.dirname(os.path.join(self.repo, args[1])), exist_ok=True)
                self.git('mv', '--', *args)
            elif step == 'link':
                path = os.path.join(self.repo, args[0])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                if os.path.lexists(path):
                    os.remove(path)
                os.symlink('code.py', path)
            elif step == 'mode':
                os.chmod(os.path.join(self.repo, args[0]), int(args[1], 8))
        self.git('add', '-A')

    def test_text_only(self):
        listed = (
            'specs/a.md',
            'specs/blocked/a.md',
            'docs/a.md',
            'docs/adr/a.md',
            'README.md',
            'INTENT.md',
        )
        others = (
            'CLAUDE.md',
            'AGENT_PROTOCOL.md',
            'AGENTS.md',
            'PILOT.md',
            '.claude/settings.json',
            '.claude/skills/a/SKILL.md',
            'THIRD-PARTY.md',
            'LICENSE',
            'licenses/a.txt',
            'tests/prompts/README.md',
            'tests/test_a.py',
            'decks/a.txt',
            'benchmarks/a.json',
            'docs/viewer.png',
            '.gitattributes',
            '.gitignore',
            'notes.md',
            'new/a.md',
            'specs/new/x.md',
            'specs/blocked/new/x.md',
            'docs/new/a.md',
            'docs/adr/new/a.md',
            'tools/a.md',
            'xdocs/a.md',
            'sub/README.md',
            'sub/specs/a.md',
            'README.md.orig',
            'specs/a.mdx',
            'specs/a.txt',
            # A .md in every other folder that is named, and in some that a change could add.
            'decks/a.md',
            'benchmarks/a.md',
            'licenses/a.md',
            'tests/a.md',
            '.claude/a.md',
            '.github/a.md',
            'src/a.md',
            'app/a.md',
            'stubs/a.md',
            'gradle/a.md',
            # The dot of .md is a dot.
            'docs/amd',
            'specs/amd',
            'READMEamd',
            'INTENTamd',
        )
        start = self.git('rev-parse', 'HEAD').strip()

        # Upper and lower case matter. From a commit that has none of the names, because a Mac
        # takes two that differ only there for one file.
        for path in ('readme.md', 'Intent.md', 'Docs/a.md', 'specs/a.MD', 'docs/a.Md'):
            with self.subTest(path):
                self.change(start, ('write', path))
                self.assertFalse(self.text_only(start))
        self.change(start)

        for path in listed + others:
            if path != '.gitignore':
                self.write(path, 'old\n')
        for path in ('specs/run.md', 'specs/tool.md'):
            self.write(path, 'old\n')
        os.chmod(os.path.join(self.repo, 'specs/run.md'), 0o755)
        os.symlink('../code.py', os.path.join(self.repo, 'specs', 'link.md'))
        self.commit('every kind of file')
        there = self.git('rev-parse', 'HEAD').strip()
        self.assertTrue(self.git('ls-files', '-s', 'specs/run.md').startswith('100755'))

        for path in listed:
            new = os.path.join(os.path.dirname(path), 'b.md') if '/' in path else None
            for steps in ([('write', path)], [('delete', path)]):
                with self.subTest(path=path, step=steps[0][0]):
                    self.change(there, *steps)
                    self.assertTrue(self.text_only(there))
            with self.subTest(path=path, step='new'):
                if new:
                    self.change(there, ('write', new))
                    self.assertTrue(self.text_only(there))
                else:
                    self.change(there, ('delete', path))
                    self.commit('without it')
                    without = self.git('rev-parse', 'HEAD').strip()
                    self.write(path, 'new\n')
                    self.git('add', '-A')
                    self.assertTrue(self.text_only(without))

        odd = ('specs/with space.md', 'specs/-x.md', 'docs/"q".md', 'docs/adr/n\nl.md')
        for path in odd + ('specs/\u00e9t\u00e9.md', 'docs/a\\b.md', 'docs/a\rb.md'):
            with self.subTest(path):
                self.change(there, ('write', path))
                self.assertTrue(self.text_only(there))
        for path in ('spe cs/a.md', 'docs/a.md ', 'docs/a.md\n', 'docs/a\n/b.md'):
            with self.subTest(path):
                self.change(there, ('write', path))
                self.assertFalse(self.text_only(there))

        for path in others:
            with self.subTest(path):
                self.change(there, ('write', path))
                self.assertFalse(self.text_only(there))
                # With a text file before it and after it in the order of git.
                self.change(
                    there, ('write', '.claude.md'), ('write', 'README.md'), ('write', path),
                    ('write', 'specs/zz.md'),
                )
                self.assertFalse(self.text_only(there))
            with self.subTest(path=path, step='delete'):
                self.change(there, ('delete', path), ('write', 'README.md'))
                self.assertFalse(self.text_only(there))

        for what, yes, steps in (
            ('several', True, [('write', p) for p in listed]),
            ('renamed', True, [('move', 'specs/a.md', 'docs/c.md')]),
            ('from another', False, [('move', 'code.py', 'docs/code.md')]),
            ('to another', False, [('move', 'docs/a.md', 'docs/a.txt')]),
            ('new link', False, [('link', 'specs/new.md')]),
            ('file to link', False, [('link', 'specs/a.md')]),
            ('link to file', False, [('delete', 'specs/link.md'), ('write', 'specs/link.md')]),
            ('link deleted', False, [('delete', 'specs/link.md')]),
            ('made executable', False, [('mode', 'specs/tool.md', '755')]),
            ('new executable', False, [('write', 'docs/x.md'), ('mode', 'docs/x.md', '755')]),
            ('executable changed', False, [('write', 'specs/run.md')]),
            ('not executable any more', False, [('mode', 'specs/run.md', '644')]),
            ('executable deleted', False, [('delete', 'specs/run.md')]),
        ):
            with self.subTest(what):
                self.change(there, *steps)
                self.assertEqual(self.text_only(there), yes)

        # A submodule, also when git was told not to show them.
        self.change(there)
        os.mkdir(os.path.join(self.repo, 'docs', 'sub.md'))
        self.git('update-index', '--add', '--cacheinfo', f'160000,{there},docs/sub.md')
        self.git('config', 'diff.ignoreSubmodules', 'all')
        self.assertFalse(self.text_only(there))
        self.git('config', '--unset', 'diff.ignoreSubmodules')

        # As make approve has it: the merge committed, and the status only in the file.
        self.change(there, ('write', 'code.py'))
        self.commit('merge')
        self.write(SPEC, APPROVED)
        self.assertFalse(self.text_only(there))
        self.assertTrue(self.text_only('HEAD'))
        self.write('code.py', 'not committed\n')
        self.assertFalse(self.text_only('HEAD'))

        with self.assertRaisesRegex(finish._Refusal, '^git diff failed: '):
            self.text_only('0' * 40)

    def make(self, *args):
        """This repository's Makefile, run in the throwaway repository."""
        r = subprocess.run(
            ['make', '-f', os.path.join(ROOT, 'Makefile'), f'PY={sys.executable}', *args],
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        return r.returncode, r.stdout

    def test_make(self):
        before = self.state()
        for why, said in (
            (None, 'BECAUSE'),
            ('', 'BECAUSE'),
            (' \n ', 'BECAUSE'),
            ('say "no"', 'double quote'),
            ('a\\b', 'backslash'),
        ):
            with self.subTest(why=why):
                given = [] if why is None else [f'BECAUSE={why}']
                code, out = self.make('drop', 'SPEC=007', *given)
                self.assertNotEqual(code, 0, out)
                self.assertRegex(out, '(?m)^drop: .*' + said)
                self.assertEqual(self.state(), before)

        main = self.mains()[0]
        code, out = self.make('drop', 'SPEC=007', "BECAUSE=It's  $5,\n`no` # really $(HOME)")
        self.assertEqual(code, 0, out)
        reason = "It's $5, `no` # really $(HOME)"
        self.decided(main, DROPPED.replace(WHY, reason), 'Drop spec 007')

        self.again()
        main = self.mains()[0]
        code, out = self.make('approve', 'SPEC=007')
        self.assertEqual(code, 0, out)
        self.decided(main, APPROVED, 'Approve spec 007')


# What make drop and make approve say when only text changes, and when more does.
TEXT_RUN = 'Only text changes, so running make verify-text on main as it will be.'
FULL_RUN = 'Running make verify on main as it will be.'
LOOK = (
    'Only the checks for text ran here. GitHub now runs all of make verify on main: '
    'look at the result there.'
)

NEW = '008-new'
NEW_SPEC = f'specs/{NEW}.md'
BRANCH_OF_DRAFT = 'docs/spec-008'
QUESTIONS = (
    '1. **First question?** Why it matters. Suggestion: yes.',
    '2. **Second question?** Why it matters,\n   on two lines. *Suggestion:* no.',
)


def asking(text, *questions):
    """The text of a draft, with open questions where it says None."""
    return text.replace('\nNone\n', '\n' + '\n'.join(questions or QUESTIONS) + '\n')


def approved(text):
    return text.replace('status: draft\ndepends', 'status: approved\ndepends')


def new_spec(name=NEW, status='draft'):
    text = DRAFT.replace(f'id: "{ID}"', f'id: "{name}"')
    return text.replace('status: draft\ndepends', f'status: {status}\ndepends')


class OneStep(GitHub):
    """make approve from the pull to the push."""

    def elsewhere(self):
        """A second clone, to change GitHub without the repository knowing."""
        clone = os.path.join(self.base, 'clone')
        if not os.path.isdir(clone):
            self.git('clone', '-q', '-b', 'main', self.github, clone)
        return clone

    def on_github(self, files, branch='main'):
        """Commit files on a branch of GitHub. A branch that is new starts at main."""
        clone = self.elsewhere()
        self.git('fetch', '-q', 'origin', at=clone)
        if self.there('for-each-ref', f'refs/heads/{branch}'):
            self.git('switch', '-q', '--detach', f'origin/{branch}', at=clone)
        else:
            self.git('switch', '-q', '--detach', 'origin/main', at=clone)
        for path, text in files.items():
            self.write(path, text, at=clone)
        self.commit('on GitHub', at=clone)
        self.git('push', '-q', 'origin', f'HEAD:refs/heads/{branch}', at=clone)
        return self.git('rev-parse', 'HEAD', at=clone).strip()

    def local_branch(self, files, branch=BRANCH_OF_DRAFT):
        self.git('switch', '-q', '-c', branch)
        for path, text in files.items():
            self.write(path, text)
        self.commit('local draft')
        self.git('switch', '-q', 'main')

    def on_terminal(self, keys=None, args=('approve', '007')):
        """Run tools/finish.py on a pseudo-terminal, and type the keys once it asks."""
        start = (
            'import runpy, signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler); '
            'sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")'
        )
        script = os.path.join(self.repo, 'tools', 'finish.py')
        pid, terminal = pty.fork()
        if not pid:
            try:
                os.chdir(self.repo)
                os.execve(sys.executable, [sys.executable, '-c', start, script, *args], self.env)
            finally:
                os._exit(127)
        out, status = b'', None
        try:
            end = time.monotonic() + 60
            while True:
                left = end - time.monotonic()
                self.assertGreater(left, 0, out)
                if select.select([terminal], [], [], left)[0]:
                    try:
                        read = os.read(terminal, 4096)
                    except OSError:  # Linux says this when the other side is closed
                        read = b''
                    if not read:
                        break
                    out += read
                if keys is not None and b'[y/N] ' in out:
                    if keys == b'\x03':
                        time.sleep(0.2)  # a Ctrl-C must find Python already reading
                    os.write(terminal, keys)
                    keys = None
            status = os.waitpid(pid, 0)[1]
        finally:
            os.close(terminal)
            if status is None:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
        code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
        return code, out.decode('utf-8').replace('\r\n', '\n')

    def piped(self, **kwargs):
        r = subprocess.run(
            [sys.executable, os.path.join(self.repo, 'tools', 'finish.py'), 'approve', '007'],
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
            **kwargs,
        )
        return r.returncode, r.stdout

    def test_pulls(self):
        for where in ('another branch', 'main'):
            with self.subTest(where):
                if where == 'main':
                    self.again()
                theirs = self.on_github({'theirs.py': 'theirs\n'})
                if where != 'main':
                    self.git('switch', '-q', '-c', 'other')
                self.busy()
                before = self.folder(self.repo)
                code, out = self.approve()
                self.assertEqual(code, 0, out)
                self.decided(theirs, APPROVED, 'Approve spec 007')
                if where == 'main':  # the folder follows
                    before[2][os.path.normpath(SPEC)] = APPROVED.encode()
                    before[2]['theirs.py'] = b'theirs\n'
                self.assertEqual(self.folder(self.repo), before)

        self.again()
        start = self.mains()[0]
        self.git('commit', '-q', '--allow-empty', '-m', 'mine')
        self.refused(self.approve, 'approve: ', 'git push origin main')
        self.on_github({'theirs.py': 'theirs\n'})
        self.assertNotEqual(self.mains()[1], start)
        self.refused(self.approve, 'approve: ', 'differ', 'git pull')

    def test_merges_the_branch(self):
        for where in ('main', 'another branch'):
            with self.subTest(where):
                if where != 'main':
                    self.again()
                    self.git('switch', '-q', '-c', 'other')
                main = self.mains()[0]
                other = new_spec('009-other')
                tip = self.on_github(
                    {NEW_SPEC: new_spec(), 'specs/009-other.md': other}, BRANCH_OF_DRAFT
                )
                pushes = os.path.join(self.base, 'pushes')
                self.wrap_git(' push ', f'echo push >> "{pushes}"')
                code, out = self.approve('008')
                self.assertEqual(code, 0, out)
                for said in (BRANCH_OF_DRAFT, f'  {NEW_SPEC}\n', '  specs/009-other.md\n'):
                    self.assertIn(said, out)
                with open(pushes, encoding='utf-8') as f:
                    self.assertEqual(f.read(), 'push\n')
                here, there = self.mains()
                self.assertEqual(here, there)
                parents = self.git('rev-list', '--parents', '-n', '1', 'main^').split()[1:]
                self.assertEqual(parents, [main, tip])
                subject = self.git('log', '-1', '--format=%s', 'main').strip()
                self.assertEqual(subject, 'Approve spec 008')
                changed = self.git('show', '--name-only', '--format=', 'main').split()
                self.assertEqual(changed, [NEW_SPEC])
                self.assertEqual(self.git('show', f'main:{NEW_SPEC}'), approved(new_spec()))
                self.assertEqual(self.git('show', 'main:specs/009-other.md'), other)
                self.assertEqual(self.left(), [])
                if where == 'main':
                    self.assertEqual(self.read(NEW_SPEC), approved(new_spec()))
                    self.assertEqual(self.git('status', '--porcelain'), '')

    def test_refuses_the_branch(self):
        def refused(*words, spec='008'):
            self.refused(lambda: self.approve(spec), 'approve: ', *words)

        refused('008', 'push')
        self.local_branch({NEW_SPEC: new_spec()})
        refused(BRANCH_OF_DRAFT, 'push')

        self.again()
        self.on_github({NEW_SPEC: new_spec()}, BRANCH_OF_DRAFT)
        self.on_github({NEW_SPEC: new_spec()}, 'docs/another')
        refused('more than one', BRANCH_OF_DRAFT, 'docs/another')

        self.again()
        self.on_github({NEW_SPEC: new_spec()}, BRANCH_OF_DRAFT)
        self.git('fetch', '-q', 'origin')
        self.there('branch', '-q', '-D', BRANCH_OF_DRAFT)
        refused('008')

        twin = {NEW_SPEC: new_spec(), 'specs/007-twin.md': new_spec('007-twin')}
        other_status = {NEW_SPEC: new_spec(), SPEC: APPROVED}
        new_approved = {
            NEW_SPEC: new_spec(),
            'specs/009-other.md': new_spec('009-other', 'approved'),
        }
        for what, files, words in (
            ('number', twin, ('same number', '007-thing', '007-twin')),
            ('status', other_status, (ID, 'approved')),
            ('new', new_approved, ('009-other', 'approved')),
        ):
            with self.subTest(what):
                self.again()
                self.on_github(files, BRANCH_OF_DRAFT)
                refused(*words)

        for what, command in (
            ('deleted', ('rm', '-q', SPEC)),
            ('renamed', ('mv', SPEC, 'specs/007-renamed.md')),
        ):
            with self.subTest(what):
                self.again()
                self.on_github({NEW_SPEC: new_spec()}, BRANCH_OF_DRAFT)
                clone = self.elsewhere()
                self.git(*command, at=clone)
                self.commit(what, at=clone)
                self.git('push', '-q', 'origin', f'HEAD:{BRANCH_OF_DRAFT}', at=clone)
                refused(f'changes {ID} from draft to gone')

    def test_yes(self):
        for keys in (b'y\n', b'YeS\n'):
            with self.subTest(keys=keys):
                if keys != b'y\n':
                    self.again()
                self.put({SPEC: asking(DRAFT)})
                main = self.mains()[0]
                code, out = self.on_terminal(keys)
                self.assertEqual(code, 0, out)
                shown = '\n'.join(
                    [f'Open questions in {SPEC}:', *QUESTIONS]
                    + ['Approve with these suggestions? [y/N]']
                )
                self.assertIn(shown, out)
                self.assertEqual(out.count('[y/N]'), 1, out)
                self.decided(main, APPROVED, 'Approve spec 007')

    def test_no(self):
        self.put({SPEC: asking(DRAFT)})
        self.busy()
        before = self.state()
        said_no = 'approve: you said no. Nothing was changed'
        for keys, last in (
            (b'n\n', said_no),
            (b'\n', said_no),
            (b'sure\n', said_no),
            (b'\x04', said_no),
            (b'\x03', 'approve: stopped. Nothing was changed'),
        ):
            with self.subTest(keys=keys):
                code, out = self.on_terminal(keys)
                self.assertEqual(code, 1, out)
                self.assertEqual(out.splitlines()[-1], last, out)
                self.assertNotIn('Traceback', out)
                self.assertEqual(self.state(), before)

    def test_no_suggestion(self):
        good = QUESTIONS[0]
        for what, questions, words in (
            ('none', ('1. Which colour?',), ('question 1', 'suggestion')),
            ('empty', ('1. Which colour? Suggestion:',), ('question 1', 'suggestion')),
            ('empty italics', ('1. Which colour? *Suggestion:*  ',), ('question 1', 'suggestion')),
            ('second', (good, '2. Which size?'), ('question 2', 'suggestion')),
            ('before', ('Some words.', good), ('before the first',)),
            ('no list', ('Which colour? Suggestion: red.',), ('before the first',)),
        ):
            with self.subTest(what):
                # The title tells the cases apart, so each one has something to commit.
                self.put({SPEC: asking(DRAFT.replace('# Spec', f'# Spec, {what}'), *questions)})
                before = self.state()
                code, out = self.on_terminal()
                self.assertEqual(code, 1, out)
                self.assertEqual(len(out.splitlines()), 1, out)
                self.assertTrue(out.startswith('approve: '), out)
                for w in words:
                    self.assertIn(w, out)
                self.assertEqual(self.state(), before)

    def test_no_terminal(self):
        self.put({SPEC: asking(DRAFT)})
        self.refused(lambda: self.piped(input='y\n'), 'approve: ', 'terminal')
        # Only the input is a terminal.
        ours, theirs = pty.openpty()
        self.addCleanup(os.close, ours)
        self.addCleanup(os.close, theirs)
        os.write(ours, b'y\n')
        self.refused(lambda: self.piped(stdin=theirs), 'approve: ', 'terminal')

        self.put({SPEC: DRAFT})
        main = self.mains()[0]
        code, out = self.piped(stdin=subprocess.DEVNULL)
        self.assertEqual(code, 0, out)
        self.assertNotIn('[y/N]', out)
        self.decided(main, APPROVED, 'Approve spec 007')

    def test_failure_changes_nothing(self):
        self.on_github({NEW_SPEC: new_spec(), 'code.py': 'theirs\n'}, 'docs/spec-008')
        self.put({'code.py': 'mine\n'})
        self.busy()
        before = self.state()
        code, out = self.approve('008')
        self.assertIn('code.py', out.splitlines()[-1])
        self.assertIn('conflict', out.splitlines()[-1])
        self.failed(before, code, out)

        self.there('branch', '-q', '-D', 'docs/spec-008')
        # With a change that is not text, so that all of make verify runs.
        self.on_github({NEW_SPEC: new_spec(), 'other.py': 'x\n'}, 'docs/clean')
        self.write('fail', '', at=self.base)
        code, out = self.approve('008')
        self.assertIn('make verify failed', out.splitlines()[-1])
        self.failed(before, code, out)
        os.remove(os.path.join(self.base, 'fail'))

        refuse = os.path.join(self.github, 'hooks', 'pre-receive')
        self.write(refuse, '#!/bin/sh\nexit 1\n')
        os.chmod(refuse, 0o755)
        code, out = self.approve('008')
        self.assertIn('push failed', out.splitlines()[-1])
        self.failed(before, code, out)

    def test_control_characters(self):
        """Nothing from a branch can erase, hide or reorder what the terminal shows."""
        question = '1. Caf\u00e9\x1b[2K\x1b[8m\u202e\rna\u00efve? Suggestion: yes.'
        files = {NEW_SPEC: asking(new_spec(), question), 'odd\x1b[8m\r.txt': 'x\n'}
        self.on_github(files, BRANCH_OF_DRAFT)

        def visible(out, *shown):
            for raw in ('\x1b', '\u202e', '\r'):
                self.assertNotIn(raw, out)
            for text in shown:
                self.assertIn(text, out)

        code, out = self.on_terminal(b'n\n', args=('approve', '008'))
        self.assertEqual(code, 1, out)
        shown = '1. Caf\u00e9\\x1b[2K\\x1b[8m\\u202e\\rna\u00efve? Suggestion: yes.'
        visible(out, shown, '  odd\\x1b[8m\\r.txt')
        # A refusal that quotes a branch name.
        self.on_github({NEW_SPEC: new_spec()}, 'docs/odd\u202e')
        code, out = self.on_terminal(args=('approve', '008'))
        self.assertEqual(code, 1, out)
        visible(out, 'more than one', 'docs/odd\\u202e')

    def test_local_main_moves(self):
        """A commit on the local main while make verify runs: nothing is pushed."""
        self.write('during', f'git -C "{self.repo}" commit -q --allow-empty -m mine\n', at=self.base)
        start = self.mains()[1]
        code, out = self.approve()
        self.assertEqual(code, 1, out)
        self.assertIn('main moved', out.splitlines()[-1])
        self.assertEqual(self.mains()[1], start)
        self.assertEqual(self.git('log', '-1', '--format=%s', 'main').strip(), 'mine')
        self.assertEqual(self.git('rev-parse', 'main^').strip(), start)

    def other_names_in_the_way(self):
        """Part of AC-9: a name that differs in case, or a link where the merge needs a folder."""
        self.write('CaseProbe', '', at=self.base)
        # On a Mac the two names are one file. Where they are two, nothing is in the way.
        one_file = os.path.exists(os.path.join(self.base, 'caseprobe'))
        files = {NEW_SPEC: asking(new_spec()), 'notes.txt': 'theirs\n', 'sub/inside.py': 'x\n'}
        elsewhere = os.path.join(self.base, 'elsewhere')

        def start():
            self.on_github(files, BRANCH_OF_DRAFT)
            os.makedirs(elsewhere, exist_ok=True)

        start()
        for what, path, target, ignored, in_the_way in (
            ('case', 'Notes.txt', None, False, one_file),
            ('case, ignored', 'Notes.txt', None, True, one_file),
            ('case of a folder', 'Sub/inside.py', None, False, one_file),
            ('case of a link', 'Sub', elsewhere, True, one_file),
            ('link', 'sub', elsewhere, False, True),
            ('link, ignored', 'sub', elsewhere, True, True),
            ('broken link', 'sub', elsewhere + '-gone', True, True),
        ):
            with self.subTest(what):
                self.write('.git/info/exclude', path + '\n' if ignored else '')
                at = os.path.join(self.repo, path)
                if target:
                    os.symlink(target, at)
                else:
                    self.write(path, 'mine\n')
                before = self.state()
                code, out = self.on_terminal(b'y\n', args=('approve', '008'))
                self.assertEqual(code, 0 if not in_the_way else 1, out)
                if target:
                    self.assertEqual(os.readlink(at), target)
                    self.assertEqual(os.listdir(elsewhere), [])
                else:
                    self.assertEqual(self.read(path), 'mine\n')
                if in_the_way:
                    self.assertNotIn('[y/N]', out)
                    self.assertRegex(out, rf'^approve: .*in the way: {path.split("/")[0]}')
                    self.assertEqual(self.state(), before)
                    os.remove(at)
                    if '/' in path:
                        os.rmdir(os.path.dirname(at))
                else:
                    self.again()
                    start()

    def test_file_in_the_way(self):
        files = {NEW_SPEC: asking(new_spec()), 'code.py': 'theirs\n', 'new.txt': 'theirs\n'}
        self.on_github({**files, 'notes.txt': 'theirs\n'}, BRANCH_OF_DRAFT)
        # Git would overwrite an ignored file without a word.
        self.write('.git/info/exclude', 'notes.txt\n')
        for what, path in (
            ('uncommitted', 'code.py'),
            ('untracked', 'new.txt'),
            ('ignored', 'notes.txt'),
        ):
            for where in ('here', 'worktree'):
                with self.subTest(what=what, where=where):
                    at = self.repo
                    if where == 'worktree':
                        self.git('switch', '-q', '-c', 'other')
                        self.git('worktree', 'add', '-q', self.tree, 'main')
                        at = self.tree
                    self.write(path, 'mine\n', at=at)
                    before = self.state()
                    code, out = self.on_terminal(args=('approve', '008'))
                    self.assertEqual(code, 1, out)
                    self.assertEqual(len(out.splitlines()), 1, out)
                    self.assertTrue(out.startswith('approve: '), out)
                    self.assertIn(path, out)
                    self.assertIn(at, out)
                    self.assertEqual(self.state(), before)
                    with open(os.path.join(at, path), encoding='utf-8') as f:
                        self.assertEqual(f.read(), 'mine\n')
                    if where == 'worktree':
                        self.git('worktree', 'remove', '--force', self.tree)
                        self.git('switch', '-q', 'main')
                        self.git('branch', '-q', '-D', 'other')
                    elif what == 'uncommitted':
                        self.git('checkout', '-q', path)
                    else:
                        os.remove(os.path.join(at, path))

        # A file where the merge needs a folder.
        self.on_github({'sub/inside.py': 'theirs\n'}, BRANCH_OF_DRAFT)
        self.write('sub', 'mine\n')
        before = self.state()
        code, out = self.on_terminal(args=('approve', '008'))
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r'^approve: uncommitted .*\bsub\n$')
        self.assertEqual(self.state(), before)
        os.remove(os.path.join(self.repo, 'sub'))

        # A file that turns up while make verify runs is found before the push.
        self.write('during', f'echo mine > "{self.repo}/new.txt"\n', at=self.base)
        main = self.mains()
        code, out = self.on_terminal(b'y\n', args=('approve', '008'))
        self.assertEqual(code, 1, out)
        self.assertIn('new.txt', out.splitlines()[-1])
        self.assertEqual(self.mains(), main)

        self.again()
        self.other_names_in_the_way()

    def test_names_that_git_can_handle(self):
        """A clean folder, and files beside those that the merge writes: not refused."""
        self.on_github({NEW_SPEC: new_spec(), 'sub/inside.py': 'x\n'}, BRANCH_OF_DRAFT)
        clone = self.elsewhere()
        self.git('mv', '-f', 'code.py', 'Code.py', at=clone)
        self.write('.gitignore', 'games/\n', at=clone)
        self.commit('rename by case, and change a file', at=clone)
        self.git('push', '-q', 'origin', f'HEAD:{BRANCH_OF_DRAFT}', at=clone)
        self.write('Sub/mine', 'mine\n')
        code, out = self.approve('008')
        self.assertEqual(code, 0, out)
        here, there = self.mains()
        self.assertEqual(here, there)
        self.assertIn('Code.py', os.listdir(self.repo))
        self.assertEqual(self.read('Sub/mine'), 'mine\n')

    def test_which_checks(self):
        makefile = 'verify verify-text:\n\t@echo "$@ runs"\n'
        for what, words, changes_code in (
            ('on main', ('approve', '007'), False),
            ('a branch with text', ('approve', '008'), False),
            ('drop', ('drop', '007'), False),
            ('a branch with code', ('approve', '008'), True),
        ):
            with self.subTest(what):
                self.again()
                self.put({'Makefile': makefile})
                files = {NEW_SPEC: new_spec(), 'docs/how.md': 'x\n'}
                if changes_code:
                    files['code.py'] = 'theirs\n'
                self.on_github(files, BRANCH_OF_DRAFT)
                self.env['BECAUSE'] = WHY
                code, out = self.decide(*words)
                self.assertEqual(code, 0, out)
                lines = out.splitlines()
                target = 'verify' if changes_code else 'verify-text'
                self.assertEqual([x for x in lines if x.endswith(' runs')], [f'{target} runs'])
                before = lines[lines.index(f'{target} runs') - 1]
                self.assertEqual(before, FULL_RUN if changes_code else TEXT_RUN)
                self.assertNotIn(TEXT_RUN if changes_code else FULL_RUN, lines)
                pushed = next(i for i, x in enumerate(lines) if x.startswith('Pushed "'))
                if changes_code:
                    self.assertNotIn(LOOK, lines)
                else:
                    self.assertEqual(lines[pushed + 1], LOOK, out)
                    self.assertEqual(lines.count(LOOK), 1)

    def test_text_checks_fail(self):
        self.on_github({NEW_SPEC: new_spec()}, BRANCH_OF_DRAFT)
        self.busy()
        before = self.state()
        self.write('fail', '', at=self.base)
        for verb, run in (
            ('approve', self.approve),
            ('approve', lambda: self.approve('008')),
            ('drop', self.drop),
        ):
            code, out = run()
            self.assertEqual(out.splitlines()[-1], f'{verb}: make verify-text failed', out)
            self.assertNotIn('Pushed', out)
            self.assertNotIn(LOOK, out)
            self.failed(before, code, out)

    def test_waits(self):
        names = ('001-first', '002-second')
        needs = DRAFT.replace(
            'depends_on: []', 'depends_on:\n' + ''.join(f'  - "{n}"\n' for n in names)[:-1]
        )
        for second in ('approved', 'implemented'):
            with self.subTest(first_two=second):
                if second == 'implemented':
                    self.again()
                statuses = ('implemented' if second == 'implemented' else 'approved', 'implemented')
                files = {f'specs/{n}.md': dependency(n, s) for n, s in zip(names, statuses)}
                self.put({**files, SPEC: needs})
                main = self.mains()[0]
                code, out = self.approve()
                self.assertEqual(code, 0, out)
                self.decided(main, approved(needs), 'Approve spec 007')
                if second == 'approved':
                    last = f'{ID} is approved and waits for 001-first (approved)'
                    self.assertEqual(out.splitlines()[-1], last, out)
                else:
                    self.assertNotIn('waits', out)

    def test_finish_waits(self):
        def spec(name, status, depends):
            heads = ('1. Purpose', '2. Non-goals', '3. Interfaces', '4. Behavior')
            body = ''.join(f'## {h}\n\nx\n\n' for h in heads)
            return (
                f'---\nid: "{name}"\ntitle: "T"\nversion: 1\nstatus: {status}\n'
                f'depends_on: {depends}\nproduces: []\ntouches: []\n---\n\n{body}'
                '## 5. Acceptance criteria\n\n- **AC-1** It works.\n'
                '  Check: manual: look at it and see that it works\n\n'
                '## 6. Context files\n\nx\n\n## 7. Open questions\n\nNone\n'
            )

        waiting = spec(ID, 'approved', '\n  - "006-dep"')
        self.write('Makefile', f'verify:\n\t@"{sys.executable}" tools/speccheck.py\n')
        self.write(SPEC, waiting)
        self.write('specs/006-dep.md', spec('006-dep', 'approved', '[]'))
        self.commit('a spec that waits')
        self.build()
        head = self.git('rev-parse', 'HEAD')
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertIn(f'{ID}: is implemented, but 006-dep is not implemented', out)
        self.assertIn('make verify failed', out.splitlines()[-1])
        self.assertEqual(self.read(SPEC), waiting)
        self.assertEqual(self.git('rev-parse', 'HEAD'), head)
        self.assertIn(BRANCH, self.branches())

        # Once the other one is implemented, nothing else stands in the way.
        self.write('specs/006-dep.md', spec('006-dep', 'implemented', '[]'))
        self.commit('the other one is built')
        code, out = self.finish()
        self.assertEqual(code, 0, out)


if __name__ == '__main__':
    unittest.main()
