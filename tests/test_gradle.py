"""The Gradle build, read as text. No Java, Gradle or network. Run: python3 -m unittest discover tests"""

import os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import build_runtime

JARS = {
    'com.google.guava:guava:32.0.1-jre',
    'com.google.guava:failureaccess:1.0.1',
    'org.apache.commons:commons-lang3:3.18.0',
    'org.apache.commons:commons-text:1.11.0',
    'org.apache.commons:commons-math3:3.6.1',
}
COORDINATES = r'\b((?:com|org|io|net)\.[\w.]+:[\w.-]+:\d[\w.-]*)'


def read(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return f.read()


def dry_run(*args):
    """What make would run. Settings from an outer make or the shell are left out."""
    env = {k: v for k, v in os.environ.items() if k not in ('MAKEFLAGS', 'MFLAGS', 'FORGE')}
    return subprocess.run(
        ['make', '-n', *args], cwd=ROOT, env=env, check=True, stdout=subprocess.PIPE, text=True
    ).stdout


class Build(unittest.TestCase):
    def test_jars_are_pinned_and_listed(self):
        gradle = read('build.gradle.kts')
        self.assertEqual(set(re.findall(COORDINATES, gradle)), JARS)
        self.assertEqual(gradle.count('isTransitive = false'), len(JARS))
        self.assertEqual(set(re.findall(COORDINATES, read('THIRD-PARTY.md'))), JARS)

    def test_archive_takes_the_same_jars(self):
        names = [x.split(':')[1] + '.jar' for x in re.findall(COORDINATES, read('build.gradle.kts'))]
        self.assertEqual(sorted(build_runtime.JARS), sorted(names))

    def test_wrapper_is_pinned(self):
        p = read('gradle', 'wrapper', 'gradle-wrapper.properties')
        self.assertIn('/distributions/gradle-9.9.4-bin.zip', p)
        self.assertIn(
            'distributionSha256Sum=b2e9488498a2495d12f499d55c9a16fc48b1961ef051d384e13276e333de9f9b',
            p.split('\n'),
        )

    def test_players_do_not_need_gradle(self):
        self.assertNotRegex(dry_run('verify'), r'(?i)gradle|\bjavac?\b')
        for f in ('app.py', 'play.py', 'viewer.py', 'runtime.py', 'table.py', 'seat.py'):
            self.assertNotIn('gradle', read(f).lower(), f)

    def test_stubs(self):
        stubs = os.path.join(ROOT, 'stubs')
        for f in ('io/sentry/Sentry.java', 'io/sentry/Breadcrumb.java', 'forge/util/RSSReader.java'):
            self.assertTrue(os.path.isfile(os.path.join(stubs, f)), f)
        self.assertNotIn('io.sentry:', read('build.gradle.kts'))
        self.assertFalse(os.path.exists(os.path.join(stubs, 'org/apache/commons/lang3/Strings.java')))

    def test_missing_jar_is_explained(self):
        with tempfile.TemporaryDirectory() as lib:
            for j in build_runtime.JARS[1:]:
                open(os.path.join(lib, j), 'w').close()
            r = subprocess.run(
                [sys.executable, os.path.join(ROOT, 'tools', 'build_runtime.py')]
                + [os.path.join(lib, 'no-forge'), '--lib', lib, '--out', os.path.join(lib, 'out')],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        self.assertEqual(r.returncode, 1)
        self.assertEqual(
            r.stderr.strip(),
            f'No {build_runtime.JARS[0]} in {lib}. Run ./gradlew libs first.',
        )
        self.assertEqual(r.stdout, '')


class Forge(unittest.TestCase):
    def test_commit_is_set_once(self):
        found = re.findall(r"(?m)^COMMIT = '([0-9a-f]{40})'$", read('tools', 'build_runtime.py'))
        self.assertEqual(len(found), 1)
        for f in ('build.gradle.kts', 'Makefile'):
            self.assertNotRegex(read(f), r'\b[0-9a-f]{40}\b', f)
        self.assertEqual(set(re.findall(r'\b[0-9a-f]{40}\b', read('THIRD-PARTY.md'))), set(found))

    def test_make_runtime(self):
        plain = dry_run('runtime')
        steps = [plain.index(x) for x in (' libs', 'fetchForge', 'build_runtime.py "build/forge"')]
        self.assertEqual(steps, sorted(steps))
        given = dry_run('runtime', 'FORGE=/some/where')
        self.assertIn(' libs', given)
        self.assertNotIn('fetchForge', given)
        self.assertIn('build_runtime.py "/some/where"', given)

    def test_nothing_else_fetches(self):
        for target in ('java', 'verify'):
            self.assertNotIn('fetchForge', dry_run(target))
        gradle = read('build.gradle.kts')
        self.assertEqual(gradle.count('"fetchForge"'), 1)
        self.assertIn('tasks.register<FetchForge>("fetchForge")', gradle)
        self.assertNotRegex(gradle, r'(dependsOn|finalizedBy|mustRunAfter)\b.*[Ff]etchForge')


if __name__ == '__main__':
    unittest.main()
