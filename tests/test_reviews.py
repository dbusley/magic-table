"""The workflow and the review skill, read as text. Run: python3 -m unittest discover tests"""

import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Each job of the workflow, whole: a step, a limit or a version cannot change unseen.
PYTHON = """    runs-on: ubuntu-24.04
    timeout-minutes: 15
    strategy:
      fail-fast: false
      matrix:
        python: ['3.9', '3.13']
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: ${{ matrix.python }}
      - uses: actions/setup-node@v7
        with:
          node-version: lts/*
      - run: node --version
      - run: make verify-python
      - run: test ! -e runtime
"""

JAVA = """    runs-on: ubuntu-24.04
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: '3.9'
      - uses: actions/setup-java@v6
        with:
          distribution: temurin
          java-version: '21'
          cache: gradle
      - run: ./gradlew testClasses
      - run: make java-test
      - run: test ! -e runtime
"""


def read(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return f.read()


def block(text, key):
    """The lines under one top-level key."""
    found = re.findall(rf'(?m)^{key}:\n((?:[ \t]+.*\n|\n)+)', text)
    assert len(found) == 1, f'{key} must appear once'
    return [l for l in found[0].split('\n') if l.strip()]


class Workflow(unittest.TestCase):
    def setUp(self):
        self.text = read('.github', 'workflows', 'verify.yml')

    def test_when_and_what(self):
        self.assertEqual(
            block(self.text, 'on'), ['  pull_request:', '  push:', '    branches: [main]']
        )
        head, jobs = self.text.split('\njobs:\n')
        self.assertTrue(head.startswith('name: verify\n'))
        parts = re.split(r'(?m)^  ([\w-]+):\n', jobs)
        self.assertEqual(parts[0], '')
        self.assertEqual(dict(zip(parts[1::2], parts[2::2])), {'python': PYTHON, 'java': JAVA})
        self.assertEqual(parts[1::2], ['python', 'java'])
        self.assertNotRegex(
            self.text, r'(?m)^\s+(- )?(needs|if|continue-on-error|exclude|include):'
        )

    def test_read_only(self):
        self.assertEqual(block(self.text, 'permissions'), ['  contents: read'])
        self.assertEqual(len(re.findall(r'permissions', self.text)), 1)
        self.assertNotRegex(self.text, r'(?i)secrets|token|pull_request_target')
        used = re.findall(r'uses:\s*(\S+)', self.text)
        self.assertEqual(
            set(used),
            {
                'actions/checkout@v7',
                'actions/setup-java@v6',
                'actions/setup-node@v7',
                'actions/setup-python@v7',
            },
        )
        self.assertEqual(
            self.text.count('persist-credentials: false\n'), used.count('actions/checkout@v7')
        )

    def test_jobs_run_all_of_verify(self):
        make = read('Makefile')

        def steps(target):
            found = re.findall(rf'(?m)^{target}:(.*)$', make)
            self.assertEqual(len(found), 1, target)
            return found[0].split()

        self.assertEqual(steps('verify'), ['compile', 'shell', 'spec', 'test', 'java-test'])
        self.assertEqual(steps('verify-python'), [s for s in steps('verify') if s != 'java-test'])
        self.assertIn('verify-python', steps(r'\.PHONY'))

        # What the jobs run with make, with the steps of a target that only gathers others.
        ran = set()
        for target in re.findall(r'(?m)^\s+(?:- )?run: make (\S+)$', self.text):
            ran |= set(steps(target)) if target == 'verify-python' else {target}
        self.assertEqual(ran, set(steps('verify')))


class Skill(unittest.TestCase):
    def test_frontmatter(self):
        text = read('.claude', 'skills', 'review-spec', 'SKILL.md')
        head = re.match(r'---\n(.*?)\n---\n', text, re.S)
        self.assertEqual(
            head[1].split('\n'),
            [
                'name: review-spec',
                'description: Review a built branch against its spec in Magic Table, '
                'without changing anything. Use when the owner asks for a review of a '
                "spec's branch.",
                'context: fork',
                'agent: general-purpose',
                'background: false',
                'disallowed-tools: Edit, Write, NotebookEdit',
            ],
        )


class Rules(unittest.TestCase):
    def test_who_may_finish(self):
        rules = dict(re.findall(r'(?m)^(\d+)\. (.*)$', read('AGENT_PROTOCOL.md')))
        for said in (
            'Only the owner changes `status` to `approved`.',
            'After that, an agent may run `make finish` for that spec',
            'Check on GitHub first that the owner merged the pull request.',
            'Never run it for one that the owner has not merged.',
        ):
            self.assertIn(said, rules['2'])
        self.assertIn('you may push the one status commit it made to `main`', rules['10'])
        self.assertIn('Do not merge, push anything else to `main`', rules['10'])

        loop = read('specs', 'README.md').split('## The loop\n')[1].split('\n## ')[0]
        steps = dict(re.findall(r'(?m)^(\d+)\. (.*)$', loop))
        self.assertIn('an agent once the owner has merged the pull request', steps['7'])
        line = re.search(r'(?m)^ +make finish .*$', read('CLAUDE.md'))[0]
        self.assertIn("only after the owner merged the spec's pull request", line)
        skill = read('.claude', 'skills', 'review-spec', 'SKILL.md')
        self.assertIn('never run `make finish`', skill)

        # the spec quotes the rules, and both must say the same
        spec = read('specs', '010-pull-request-checks.md')
        self.assertIn(f'> 2. {rules["2"]}\n', spec)
        self.assertIn(f'> 10. {rules["10"]}\n', spec)
        self.assertIn(f'> 7. {steps["7"]}\n', spec)

    def test_who_may_approve(self):
        rules = dict(re.findall(r'(?m)^(\d+)\. (.*)$', read('AGENT_PROTOCOL.md')))
        self.assertEqual(
            rules.get('11'),
            '**Never run `make approve` or `make drop`.** Only the owner runs them, because '
            "approving and dropping a spec are the owner's decisions. Do not set `dropped` by "
            'hand either.',
        )
        loop = read('specs', 'README.md').split('## The loop\n')[1].split('\n## ')[0]
        steps = dict(re.findall(r'(?m)^(\d+)\. (.*)$', loop))
        self.assertEqual(
            steps['2'],
            '**Approve or drop.** The owner reads the draft and runs `make approve SPEC=NNN`. It '
            'takes the spec from `main`, or merges the `docs/` branch on GitHub that has it. If '
            'there are open questions, it asks once whether to accept their suggestions. To decide '
            'one differently, the owner has the draft changed first. For a spec that is on `main` '
            "and will not be built, the owner runs `make drop SPEC=NNN BECAUSE='...'`. Both commit "
            'to `main` and push. An agent never runs them. *Human gate.*',
        )
        build = read('.claude', 'skills', 'build-spec', 'SKILL.md')
        self.assertIn(
            '\n1. Open `specs/` and find it. If `status` is not `approved`, stop and say so. Do not '
            'approve it yourself. If a spec in its `depends_on` is not `implemented`, stop and name '
            'it: the spec has to wait.\n',
            build,
        )
        new = read('.claude', 'skills', 'new-spec', 'SKILL.md')
        self.assertIn(
            '\n4. Put anything undecided under Open questions, as a numbered list. Give every '
            'question a suggestion in the same item: `1. **Question?** Why it matters. Suggestion: '
            'what to do.` Write the rest of the spec as if every suggestion were accepted, so that '
            'approving only has to replace the questions with `None`. Do not hide a guess in the '
            'text: if it was a choice, it is a question. If you cannot suggest an answer, ask the '
            'owner before you write.\n',
            new,
        )
        self.assertIn(
            '\n6. Run `make verify`, commit, and show the owner the open questions with their '
            'suggestions. If the owner decides one differently, change the whole text to fit and '
            'remove the question. Only the owner approves.\n',
            new,
        )
        # No list of specs: every draft added a row, and the next branch then conflicted.
        self.assertNotRegex(read('specs', 'README.md'), r'(?m)^(\| *\[?|[-*] +\[?)\d{3}\b')
        # the spec quotes both, and must say the same
        spec = read('specs', '015-approve-and-drop.md')
        self.assertIn(f'> 11. {rules["11"]}\n', spec)
        self.assertIn(f'> 2. {steps["2"]}\n', spec)
        for command in ('make approve', 'make drop'):
            line = re.search(rf'(?m)^ +{command} .*$', read('CLAUDE.md'))
            self.assertIsNotNone(line, command)
            self.assertIn('Only the owner runs it', line[0])


if __name__ == '__main__':
    unittest.main()
