"""The checker has to fail when it should. One that always passes is worse than none."""

import os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import speccheck, sync_patch

GOOD = '''---
id: "001-thing"
title: "Thing"
version: 1
status: implemented
depends_on: []
produces:
  - "thing.py"
touches: []
---

# Spec

## 1. Purpose
x
## 2. Non-goals
x
## 3. Interfaces
x
## 4. Behavior
x
## 5. Acceptance criteria

- **AC-1** It works.
  Check: tests/test_x.py::T.test_ok
- **AC-2** It looks right.
  Check: manual: open it and look at the title

## 6. Context files
x
## 7. Open questions

None
'''


class Checker(unittest.TestCase):
    def run_on(self, text=GOOD, name='001-thing', more=(), building='', command=None):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + '/specs')
            os.makedirs(d + '/tests')
            files = {
                'thing.py': '',
                'tests/test_x.py': 'class T:\n    def test_ok(self): pass\n',
                f'specs/{name}.md': text,
            }
            files.update(more)
            for f, x in files.items():
                os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
                with open(os.path.join(d, f), 'w', encoding='utf-8') as h:
                    h.write(x)
            if command is None:
                return speccheck.check(d, building)[0]
            # As make spec runs it, on a branch that the test names.
            done = subprocess.run(
                [sys.executable, os.path.join(ROOT, 'tools', 'speccheck.py'), d],
                env=dict(os.environ, GITHUB_HEAD_REF=command),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding='utf-8',
            )
            return done.returncode, done.stdout.splitlines()

    def broken(self, a, b, expect, **k):
        self.assertIn(a, GOOD)
        bad = self.run_on(GOOD.replace(a, b), **k)
        self.assertTrue(any(expect in x for x in bad), (expect, bad))

    def test_good_spec_passes(self):
        self.assertEqual(self.run_on(), [])

    def test_this_repository_passes(self):
        self.assertEqual(speccheck.check(ROOT)[0], [])

    def test_missing_test(self):
        self.broken('T.test_ok', 'T.test_gone', 'no such test')

    def test_missing_file(self):
        self.broken('thing.py', 'gone.py', 'does not exist')

    def test_criterion_without_check(self):
        self.broken('  Check: tests/test_x.py::T.test_ok\n', '', 'has no Check line')

    def test_gap_in_numbers(self):
        self.broken('AC-2', 'AC-3', 'must run AC-1')

    def test_open_question_blocks_approval(self):
        self.broken('\nNone\n', '\n1. Which colour?\n', 'open questions')

    def test_wrong_id(self):
        self.broken('id: "001-thing"', 'id: "002-thing"', 'must match')

    def test_unknown_status(self):
        self.broken('status: implemented', 'status: done', 'unknown status')

    def test_missing_field(self):
        self.broken('version: 1\n', '', 'version')

    def test_missing_section(self):
        self.broken('## 2. Non-goals\nx\n', '', 'sections')

    def test_unknown_dependency(self):
        self.broken('depends_on: []', 'depends_on:\n  - "009-gone"', 'does not exist')

    def test_loop(self):
        self.broken('depends_on: []', 'depends_on:\n  - "001-thing"', 'depends on itself')

    def test_draft_may_name_future_tests(self):
        self.assertEqual(
            self.run_on(
                GOOD.replace('status: implemented', 'status: draft')
                .replace('test_ok', 'test_later')
                .replace('\nNone\n', '\n1. Which?\n')
            ),
            [],
        )

    def test_dropped(self):
        dropped = (
            GOOD.replace('status: implemented', 'status: dropped\ndropped_because: "No use."')
            .replace('test_ok', 'test_later')
            .replace('\nNone\n', '\n1. Which?\n')
        )
        self.assertEqual(self.run_on(dropped), [])
        wrong = 'dropped_because goes with status dropped, and only with it'
        for why in ('', 'dropped_because:\n', 'dropped_because: ""\n', 'dropped_because: "  "\n'):
            with self.subTest(why=why):
                bad = self.run_on(dropped.replace('dropped_because: "No use."\n', why))
                self.assertEqual(bad, ['001-thing: ' + wrong])
        for why in ('dropped_because: "No use."', 'dropped_because: ""'):
            with self.subTest(draft=why):
                self.broken('status: implemented', 'status: draft\n' + why, wrong)

    def test_dropped_and_others(self):
        other = GOOD.replace('001-thing', '002-other').replace('status: implemented', 'status: dropped')
        other = other.replace('depends_on: []', 'dropped_because: "No use."\ndepends_on: []')
        more = {'specs/002-other.md': other}
        needs = GOOD.replace('depends_on: []', 'depends_on:\n  - "002-other"')
        # Both specs produce thing.py, and one of them is dropped.
        self.assertEqual(self.run_on(more=more), [])
        approved = needs.replace('status: implemented', 'status: approved')
        self.assertEqual(
            self.run_on(approved, more=more),
            ['001-thing: is approved, but 002-other is dropped'],
        )
        self.assertEqual(
            self.run_on(needs, more=more),
            ['001-thing: is implemented, but 002-other is not implemented'],
        )
        draft = needs.replace('status: implemented', 'status: draft')
        self.assertEqual(self.run_on(draft, more=more), [])


    def needing(self, status, of):
        """The problems of a spec with this status, whose one dependency has that one."""
        other = GOOD.replace('001-thing', '002-other')
        other = other.replace('status: implemented', f'status: {of}')
        extra = {
            'superseded': 'superseded_by: "001-thing"\n',
            'dropped': 'dropped_because: "No use."\n',
        }
        other = other.replace('depends_on: []', extra.get(of, '') + 'depends_on: []')
        other = other.replace('thing.py', 'other.py')
        needs = GOOD.replace('depends_on: []', 'depends_on:\n  - "002-other"')
        needs = needs.replace('status: implemented', f'status: {status}')
        return self.run_on(needs, more={'specs/002-other.md': other, 'other.py': ''})

    def test_approved_may_wait(self):
        for of in ('approved', 'implemented'):
            with self.subTest(of):
                self.assertEqual(self.needing('approved', of), [])
        for of in ('draft', 'dropped', 'superseded'):
            with self.subTest(of):
                self.assertEqual(
                    self.needing('approved', of), [f'001-thing: is approved, but 002-other is {of}']
                )

    def test_implemented_after_its_dependencies(self):
        for of in ('implemented', 'superseded'):
            with self.subTest(of):
                self.assertEqual(self.needing('implemented', of), [])
        for of in ('draft', 'approved', 'dropped'):
            with self.subTest(of):
                self.assertEqual(
                    self.needing('implemented', of),
                    ['001-thing: is implemented, but 002-other is not implemented'],
                )

    def test_jobs(self):
        good = 'benchmark ada=red ben=no_such_deck games=1 hours=1 help-above=46'
        other = 'format-test samples=1 format=no_such_format row=ended below=1'

        def jobs(value, status='implemented'):
            text = GOOD.replace('depends_on: []', f'jobs:{value}\ndepends_on: []')
            return self.run_on(text.replace('status: implemented', f'status: {status}'))

        def listed(*lines):
            return ''.join(f'\n  - "{x}"' for x in lines)

        self.assertNotIn('jobs', GOOD)
        self.assertEqual(self.run_on(), [])
        for status in ('draft', 'approved', 'implemented', 'superseded', 'dropped'):
            extra = {
                'superseded': '\nsuperseded_by: "x"',
                'dropped': '\ndropped_because: "y"',
            }.get(status, '')
            with self.subTest(status=status):
                self.assertEqual(jobs(listed(good, other) + extra, status), [])
                self.assertEqual(
                    jobs(listed('benchmark ada=red') + extra, status),
                    ["001-thing: job 'benchmark ada=red': ben is missing"],
                )
                self.assertEqual(
                    jobs(listed(good, other, good.replace('46', '47')) + extra, status),
                    ['001-thing: two jobs of kind benchmark'],
                )
        self.assertEqual(jobs(' []'), [])
        for value in (' "benchmark"', ' 3'):
            self.assertEqual(jobs(value), ['001-thing: jobs must be a list'])
        # the job is checked even when the rest of the spec is in a bad way
        text = GOOD.replace('depends_on: []', 'jobs:\n  - "x"\ndepends_on: []')
        bad = self.run_on(text.replace('## 2. Non-goals\nx\n', ''))
        self.assertIn("001-thing: job 'x': unknown kind 'x'", bad)

    def test_java_checks(self):
        def found(java, path='src/test/java/p/CombatTest.java', method='adds'):
            text = GOOD.replace('tests/test_x.py::T.test_ok', f'{path}::{method}')
            bad = self.run_on(text, more={} if java is None else {path: java})
            wrong = f'001-thing: AC-1: no such test: {path}::{method}'
            self.assertIn(bad, ([], [wrong]))
            return not bad

        test = 'class CombatTest {\n  @Test\n  void adds() {}\n}\n'
        self.assertTrue(found(test))
        self.assertTrue(found(test, path='app/src/test/java/p/CombatTest.java'))
        others = (
            '@Test\n  @Timeout(value = 20, unit = TimeUnit.SECONDS)\n'
            '  public void adds() throws Exception {',
            '@DisplayName("a) {b;") @org.junit.jupiter.api.Test void adds() throws a.B, C {',
            '@SuppressWarnings({"x", "y"})\n  @Test // why\n  void adds()\n  {',
        )
        for head in others:
            with self.subTest(head=head):
                self.assertTrue(found('class CombatTest {\n  ' + head + '}\n}\n'))

        self.assertFalse(found(None))
        self.assertFalse(found(test, method='subtracts'))
        self.assertFalse(found(test, method='add'))
        self.assertFalse(found(test, path='src/main/java/p/CombatTest.java'))
        for java in (
            'class CombatTest {\n  void adds() {}\n}\n',
            'class CombatTest {\n  @Test void other() {}\n  void adds() {}\n}\n',
            'class CombatTest {\n  @TestFactory void adds() {}\n}\n',
            'class CombatTest {\n  // @Test void adds() {}\n}\n',
            'class CombatTest {\n  /* \n  @Test void adds() {}\n  */\n}\n',
            'class CombatTest {\n  String s = "@Test void adds() {}";\n}\n',
            'class CombatTest {\n  String s = """\n  @Test void adds() {}\n  """;\n}\n',
            '@Disabled\n' + test,
            test.replace('}\n}\n', '}\n  @Test @Disabled("later") void other() {}\n}\n'),
        ):
            with self.subTest(java=java):
                self.assertFalse(found(java))
        self.assertTrue(found('// @Disabled\nclass X { String s = "@Disabled"; }\n' + test))


    def test_branch_of_a_spec(self):
        unbuilt = GOOD.replace('T.test_ok', 'T.test_gone').replace('thing.py', 'gone.py')
        missing = [
            '001-thing: AC-1: no such test: tests/test_x.py::T.test_gone',
            '001-thing: gone.py does not exist',
        ]
        for status in ('draft', 'approved', 'implemented'):
            text = unbuilt.replace('status: implemented', f'status: {status}')
            with self.subTest(status):
                self.assertEqual(self.run_on(text, building='001-thing'), missing)
                self.assertEqual(
                    self.run_on(text, command='spec/001-thing'),
                    (1, ['spec: ' + x for x in missing]),
                )
            # On main, on another spec's branch, on a docs/ branch and on one that names no spec.
            for branch in ('main', 'spec/002-other', 'docs/001-thing', 'spec/001', 'spec/001-thin'):
                with self.subTest(status=status, branch=branch):
                    code, out = self.run_on(text, command=branch)
                    if status == 'implemented':
                        self.assertEqual((code, out), (1, ['spec: ' + x for x in missing]))
                    else:
                        self.assertEqual((code, out), (0, [f'specs: 001-thing ({status})']))
        extra = {'superseded': 'superseded_by: "x"\n', 'dropped': 'dropped_because: "y"\n'}
        for status, why in extra.items():
            text = unbuilt.replace('status: implemented', f'status: {status}\n{why}'.strip())
            with self.subTest(status):
                self.assertEqual(
                    self.run_on(text, command='spec/001-thing'), (0, [f'specs: 001-thing ({status})'])
                )

        def line(n):
            return f'specs: 001-thing is being built here, and its {n}'

        two = GOOD.replace('manual: open it and look at the title', 'tests/test_x.py::T.test_ok')
        for text, told in ((GOOD, line('1 test exists')), (two, line('2 tests exist'))):
            self.assertEqual(
                self.run_on(text, command='spec/001-thing'),
                (0, ['specs: 001-thing (implemented)', told]),
            )
        # Only the files were there to check.
        self.assertEqual(
            self.run_on(
                GOOD.replace('tests/test_x.py::T.test_ok', 'manual: open it and look at the title'),
                command='spec/001-thing',
            ),
            (0, ['specs: 001-thing (implemented)', line('0 tests exist')]),
        )
        # Nothing was checked: no test is named and no file is produced.
        none = GOOD.replace('tests/test_x.py::T.test_ok', 'manual: open it and look at the title')
        none = none.replace('produces:\n  - "thing.py"', 'produces: []')
        self.assertEqual(
            self.run_on(none, command='spec/001-thing'), (0, ['specs: 001-thing (implemented)'])
        )
        # Not a line of success when something else is wrong.
        code, out = self.run_on(GOOD.replace('None\n', 'Which?\n'), command='spec/001-thing')
        self.assertEqual((code, len(out)), (1, 1), out)

    def test_building(self):
        def built(env, root):
            return speccheck.building(root, env)

        with tempfile.TemporaryDirectory() as d:
            # Nothing of the user's, and no GIT_DIR that would point git at another repository.
            env = {k: v for k, v in os.environ.items() if not k.startswith('GIT')}
            env.update(
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_CONFIG_NOSYSTEM='1',
                GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(d)),
            )
            self.assertEqual(built(env, d), '', 'not a repository')

            def git(*args):
                who = ['-c', 'user.name=Test', '-c', 'user.email=test@example.invalid']
                subprocess.run(['git', *who, *args], cwd=d, env=env, check=True)

            git('init', '-q')
            for branch, want in (
                ('spec/055-x', '055-x'),
                ('main', ''),
                ('docs/spec-055', ''),
                ('spec', ''),
                ('a/spec/055-x', ''),
            ):
                with self.subTest(branch):
                    git('symbolic-ref', 'HEAD', 'refs/heads/' + branch)
                    self.assertEqual(built(env, d), want)
            git('symbolic-ref', 'HEAD', 'refs/heads/spec/055-x')
            self.assertEqual(built(dict(env, GITHUB_HEAD_REF=''), d), '055-x', 'empty is not set')
            self.assertEqual(built(dict(env, GITHUB_HEAD_REF='spec/056-y'), d), '056-y')
            self.assertEqual(built(dict(env, GITHUB_HEAD_REF='docs/spec-055'), d), '')
            self.assertEqual(built(dict(env, GITHUB_HEAD_REF='spec/'), d), '')
            self.assertEqual(built(dict(env, PATH=d), d), '', 'no git')
            self.assertEqual(built(dict(env, PATH=d, GITHUB_HEAD_REF='spec/056-y'), d), '056-y')
            git('commit', '-q', '--allow-empty', '-m', 'one')
            git('checkout', '-q', '--detach')
            self.assertEqual(built(env, d), '', 'no branch checked out')

    def test_java_parameters(self):
        path = 'src/test/java/p/CombatTest.java'
        text = GOOD.replace('tests/test_x.py::T.test_ok', f'{path}::adds')

        def found(head, before=''):
            java = before + 'class CombatTest {\n  ' + head + ' {}\n}\n'
            return not self.run_on(text, more={path: java})

        for head in (
            '@Test\n  void adds(@TempDir Path folder)',
            '@Test void adds(\n      @TempDir(cleanup = CleanupMode.NEVER) Path a, TestInfo b) throws E',
            '@ParameterizedTest\n  @ValueSource(strings = {"a)", "("})\n  void adds(String x)',
            '@ParameterizedTest(name = "{0} (of {1})")\n  @CsvSource("1,2")\n  void adds(int a, int b)',
            '@org.junit.jupiter.params.ParameterizedTest\n  void adds(List<String> x)',
            '@ParameterizedTest\n  void adds(@ConvertWith(value = To.class) @Named(of(1)) int x)',
        ):
            with self.subTest(head=head):
                self.assertTrue(found(head))
                self.assertFalse(found(head, before='@Disabled\n'))
        for head in (
            'void adds(int a)',
            '@ValueSource(ints = 1) void adds(int a)',
            '@ParameterizedTestish void adds(int a)',
            '@ParameterizedTest.Other void adds(int a)',
            '@Test void other(int a) {}\n  void adds(int b)',
        ):
            with self.subTest(head=head):
                self.assertFalse(found(head))


class Patch(unittest.TestCase):
    def test_controller_section_is_replaced(self):
        old = 'diff --git a/x b/x\n@@ -1 +1 @@\n-a\n+b\ndiff --git a/ClaudeController.java b/ClaudeController.java\nnew file mode 100644\nindex 000..111\n--- /dev/null\n+++ b/ClaudeController.java\n@@ -0,0 +1,1 @@\n+old\n'
        new = sync_patch.sync(old, 'one\ntwo\n')
        self.assertTrue(new.startswith('diff --git a/x b/x\n@@ -1 +1 @@\n-a\n+b\n'))
        self.assertTrue(new.endswith('@@ -0,0 +1,2 @@\n+one\n+two\n'))
        self.assertNotIn('+old', new)

    def test_already_in_step(self):
        with open(ROOT + '/src/forge-changes.patch', encoding='utf-8') as f:
            p = f.read()
        with open(ROOT + '/src/main/java/com/dnabusleyllc/magictable/ClaudeController.java', encoding='utf-8') as f:
            self.assertEqual(sync_patch.sync(p, f.read()), p)


if __name__ == '__main__':
    unittest.main()
