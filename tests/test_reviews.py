"""The workflow and the review skill, read as text. Run: python3 -m unittest discover tests"""

import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
        self.assertIn("        python: ['3.9', '3.13']\n", self.text)
        self.assertIn('python-version: ${{ matrix.python }}\n', self.text)
        runs = re.findall(r'(?m)^\s+(?:- )?run:\s*(.*)$', self.text)
        self.assertEqual(runs, ['node --version', 'make verify'])
        self.assertNotRegex(self.text, r'(?m)^\s+(- )?(if|continue-on-error|exclude|include):')

    def test_read_only(self):
        self.assertEqual(block(self.text, 'permissions'), ['  contents: read'])
        self.assertEqual(len(re.findall(r'permissions', self.text)), 1)
        self.assertNotRegex(self.text, r'(?i)secrets|token|pull_request_target')
        self.assertEqual(
            sorted(re.findall(r'uses:\s*(\S+)', self.text)),
            ['actions/checkout@v7', 'actions/setup-node@v7', 'actions/setup-python@v7'],
        )
        self.assertIn('persist-credentials: false\n', self.text)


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


if __name__ == '__main__':
    unittest.main()
