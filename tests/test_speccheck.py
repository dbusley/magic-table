"""The checker has to fail when it should. One that always passes is worse than none."""

import os, sys, tempfile, unittest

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
    def run_on(self, text=GOOD, name='001-thing', more=()):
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
                with open(os.path.join(d, f), 'w', encoding='utf-8') as h:
                    h.write(x)
            return speccheck.check(d)[0]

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
            ['001-thing: is approved, but 002-other is not implemented'],
        )
        self.assertEqual(
            self.run_on(needs, more=more),
            ['001-thing: is implemented, but 002-other is not implemented'],
        )
        draft = needs.replace('status: implemented', 'status: draft')
        self.assertEqual(self.run_on(draft, more=more), [])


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
