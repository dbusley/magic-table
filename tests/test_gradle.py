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
TEST_LINES = [
    'testImplementation(files("build/engine/app"))',
    'testImplementation(platform("org.junit:junit-bom:6.1.3"))',
    'testImplementation("org.junit.jupiter:junit-jupiter")',
    'testRuntimeOnly("org.junit.platform:junit-platform-launcher")',
]
APP_LINES = [
    'implementation(platform("org.springframework.boot:spring-boot-dependencies:4.2.1"))',
    'implementation("org.springframework.boot:spring-boot-starter-webmvc")',
    'testImplementation(platform("org.junit:junit-bom:6.1.3"))',
    'testImplementation("org.junit.jupiter:junit-jupiter")',
    'testRuntimeOnly("org.junit.platform:junit-platform-launcher")',
]
COORDINATES = r'\b((?:com|org|io|net)\.[\w.]+:[\w.-]+:\d[\w.-]*)'


def read(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return f.read()


def shipped():
    """The coordinates of the jars that go into the archive."""
    return re.findall(r'(?m)^ +implementation\("' + COORDINATES[2:], read('build.gradle.kts'))


def blocks(gradle):
    """The top-level statements of the build file, without comments."""
    text = re.sub(r'(?m)^\s*//.*\n', '', gradle)
    return re.findall(r'(?m)^(?![\s})])(?:.*\{\n(?:(?:[ \t].*)?\n)*\}.*|.*)$', text)


def dry_run(*args):
    """What make would run. Settings from an outer make or the shell are left out."""
    env = {k: v for k, v in os.environ.items() if k not in ('MAKEFLAGS', 'MFLAGS', 'FORGE')}
    return subprocess.run(
        ['make', '-n', *args], cwd=ROOT, env=env, check=True, stdout=subprocess.PIPE, text=True
    ).stdout


class Build(unittest.TestCase):
    def test_jars_are_pinned_and_listed(self):
        gradle = read('build.gradle.kts')
        self.assertEqual(sorted(shipped()), sorted(JARS))
        self.assertEqual(set(re.findall(COORDINATES, gradle)), JARS | {'org.junit:junit-bom:6.1.3'})
        self.assertEqual(gradle.count('isTransitive = false'), len(JARS))
        tests = re.findall(r'(?m)^ +(test[A-Z]\w*\(.*)$', gradle)
        self.assertEqual(tests, TEST_LINES)
        libs = [b for b in blocks(gradle) if 'tasks.register<Sync>("libs")' in b]
        self.assertEqual(len(libs), 1)
        self.assertIn('from(configurations.runtimeClasspath)\n', libs[0])
        self.assertNotRegex(libs[0], r'(?i)test|junit')
        self.assertEqual(set(re.findall(COORDINATES, read('THIRD-PARTY.md'))), JARS)

    def test_archive_takes_the_same_jars(self):
        names = [x.split(':')[1] + '.jar' for x in shipped()]
        self.assertEqual(sorted(build_runtime.JARS), sorted(names))

    def test_wrapper_is_pinned(self):
        p = read('gradle', 'wrapper', 'gradle-wrapper.properties')
        self.assertIn('/distributions/gradle-9.9.4-bin.zip', p)
        self.assertIn(
            'distributionSha256Sum=b2e9488498a2495d12f499d55c9a16fc48b1961ef051d384e13276e333de9f9b',
            p.split('\n'),
        )

    def test_tests_leave_runtime_alone(self):
        found = blocks(read('build.gradle.kts'))

        def block(start):
            got = [b for b in found if b.startswith(start)]
            self.assertEqual(len(got), 1, start)
            return got[0]

        unpack = block('val unpackRuntime')
        install = block('tasks.register<Copy>("installClasses")')
        compiled = block('tasks.compileJava')
        self.assertIn('dependsOn(unpackEngine)', compiled)
        self.assertNotIn('unpackRuntime', compiled)
        self.assertIn('dependsOn(unpackRuntime)', install)
        named = [b for b in found if re.search(r'\bunpackRuntime\b', b)]
        self.assertEqual(named, [unpack, install])

        # runtime as a whole part of a quoted path, so not runtime.zip or the module's name.
        folder = r'runtime\.ready|(?<=["\'/])runtime(?=["\'/])'
        uses = [b for b in found if re.search(folder, b) and not b.startswith('idea ')]
        self.assertEqual(uses, [unpack, install])

        engine = block('val unpackEngine')
        self.assertEqual(
            sorted(set(re.findall(r'\bruntime\b(?:\.\w+)?', engine))),
            ['runtime', 'runtime.unpack', 'runtime.zip'],
        )
        self.assertNotRegex(engine, folder)

    def test_players_do_not_need_gradle(self):
        self.assertIn('tools/java_tests.py', dry_run('verify'))
        self.assertNotRegex(dry_run('verify'), r'(?i)gradle|\bjavac?\b')
        for f in ('app.py', 'play.py', 'viewer.py', 'runtime.py', 'table.py', 'seat.py'):
            self.assertNotIn('gradle', read(f).lower(), f)

    def test_stubs(self):
        stubs = os.path.join(ROOT, 'stubs')
        for f in (
            'io/sentry/Sentry.java',
            'io/sentry/Breadcrumb.java',
            'forge/util/RSSReader.java',
        ):
            self.assertTrue(os.path.isfile(os.path.join(stubs, f)), f)
        self.assertNotIn('io.sentry:', read('build.gradle.kts'))
        self.assertFalse(
            os.path.exists(os.path.join(stubs, 'org/apache/commons/lang3/Strings.java'))
        )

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


class App(unittest.TestCase):
    def test_libraries_and_inputs(self):
        gradle = read('app', 'build.gradle.kts')
        found = blocks(gradle)
        deps = [b for b in found if b.startswith('dependencies')]
        self.assertEqual(len(deps), 1)
        self.assertEqual([x.strip() for x in deps[0].strip().split('\n')[1:-1]], APP_LINES)
        # No other way in: not a second block, not one inside a task, not the main project.
        self.assertEqual(len(re.findall(r'(?<![-\w])dependencies\b', gradle)), 1)
        self.assertEqual([b for b in found if b.startswith('plugins')], ['plugins { application }'])
        self.assertNotRegex(gradle, r'project\(|[Ss]ourceSets|\bfiles\(|build/engine')
        # runtime.zip goes into the Windows download as a file (spec 069), and nowhere else.
        named = [b.split('=')[0].strip() for b in blocks(gradle) if 'runtime.zip' in b]
        self.assertEqual(named, ['val sourceNote', 'val windowsFiles'])
        tests = [b for b in found if b.startswith('tasks.test ')]
        self.assertEqual(len(tests), 1)
        self.assertRegex(
            tests[0],
            r'listOf\(\s*"app\.py",\s*"viewer\.py",\s*"viewer\.html",\s*"ada\.svg",\s*"ben\.svg",'
            r'\s*"play\.py",\s*"bench\.py",\s*"runtime\.py",\s*"pilot\.py",\s*"coach\.py",?\s*\)\s*\.forEach \{\s+'
            r'inputs\.file\(rootProject\.file\(it\)\)',
        )
        self.assertEqual(
            re.findall(r'(?m)^include\((.*)\)$', read('settings.gradle.kts')), ['"app"']
        )


class JavaTests(unittest.TestCase):
    def test_time_limit(self):
        for path, seconds in ((('build.gradle.kts',), 180), (('app', 'build.gradle.kts'), 300)):
            # Strings are kept, so that "**/*Test.class" does not start a comment.
            code = re.sub(
                r'("(?:\\.|[^"\\\n])*")|//[^\n]*|/\*(?s:.*?)\*/', lambda m: m[1] or '', read(*path)
            )
            tests = [b for b in blocks(code) if b.startswith('tasks.test ')]
            self.assertEqual(len(tests), 1, path)
            # Four spaces: the task's own setting, not one of a block inside it.
            self.assertRegex(tests[0], rf'(?m)^ {{4}}timeout *= *Duration\.ofSeconds\({seconds}\) *$')
            self.assertEqual(len(re.findall(r'(?i)\b(?:set)?timeout\b', code)), 1, path)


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
