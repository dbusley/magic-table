"""make finish, on throwaway repositories. Run: python3 -m unittest discover tests"""

import os, shutil, signal, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID = '007-thing'
SPEC = f'specs/{ID}.md'
BRANCH = f'spec/{ID}'
MAKEFILE = f"""verify:
\t@grep -m1 '^status:' {SPEC}
\t@test ! -e ../fail
\t@if test -e ../slow; then touch ../started; sleep 30; fi
"""


def spec_text(status):
    # The body repeats the line, so a careless replace shows.
    return f'---\nid: "{ID}"\nstatus: {status}\n---\n\n# Spec\n\nstatus: approved\n'


class Finish(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = os.path.realpath(tmp.name)
        self.repo = os.path.join(self.base, 'repo')
        self.tree = os.path.join(self.base, 'tree')
        # Nothing of the user's: no identity, signing, hooks or branch name from their settings,
        # and no GIT_DIR that would point git at another repository.
        drop = ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL', 'XDG_CONFIG_HOME')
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

    def finish(self, spec='007'):
        r = subprocess.run(
            [sys.executable, os.path.join(self.repo, 'tools', 'finish.py'), spec],
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )
        return r.returncode, r.stdout

    def branches(self):
        return self.git('for-each-ref', '--format=%(refname:short)', 'refs/heads').split()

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
                code, out = self.finish(spec)
                self.assertEqual(code, 0, out)
                self.assertIn('status: implemented', out)  # the output of make verify
                self.assertIn('git push origin main\n', out)
                self.assertIn(f'git push origin --delete {BRANCH}', out)
                self.assertNotIn('uncommitted', out)
                self.assertEqual(self.git('status', '--porcelain'), '')
                self.assert_finished()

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

        # Ctrl-C while make verify runs. It reaches the whole group, as from a terminal.
        self.write('slow', '', at=self.base)
        start = (
            'import runpy, signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler); '
            'sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")'
        )
        p = subprocess.Popen(
            [sys.executable, '-c', start, os.path.join(self.repo, 'tools', 'finish.py'), '007'],
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        for _ in range(600):
            if os.path.exists(os.path.join(self.base, 'started')):
                break
            time.sleep(0.05)
        os.killpg(p.pid, signal.SIGINT)
        out = p.communicate(timeout=60)[0]
        self.assert_failed_cleanly(before, p.returncode, out)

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
        # The worktree cannot be removed: something appears in it after the checks.
        self.build()
        self.hook('post-commit', f'touch "{self.tree}/late.txt"')
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.splitlines()[-1].startswith('finish: '), out)
        self.assertIn(BRANCH, out.splitlines()[-1])
        self.assertIn(BRANCH, self.branches())
        self.assertTrue(os.path.isdir(self.tree))
        os.remove(os.path.join(self.repo, '.git', 'hooks', 'post-commit'))
        os.remove(os.path.join(self.tree, 'late.txt'))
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


if __name__ == '__main__':
    unittest.main()
