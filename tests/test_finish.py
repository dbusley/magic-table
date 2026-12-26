"""make finish, make approve and make drop, on throwaway repositories. Run: python3 -m unittest discover tests"""

import os, shutil, signal, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID = '007-thing'
SPEC = f'specs/{ID}.md'
BRANCH = f'spec/{ID}'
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


class Decide(Repo):
    """make approve and make drop. GitHub is a second repository on disk."""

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
            'verify:\n'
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
            for n in names:
                if n != '.git':
                    with open(os.path.join(d, n), 'rb') as f:
                        files[os.path.relpath(os.path.join(d, n), at)] = f.read()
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
        said = ', '.join(f'{n} ({s})' for n, s in zip(names[:4], statuses))
        self.refused(self.approve, f'approve: {ID} is waiting for {said}\n')

        self.put({f'specs/{n}.md': dependency(n, 'implemented') for n in names[:4]})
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
        self.both_refuse('git pull')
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


if __name__ == '__main__':
    unittest.main()
