#!/usr/bin/env python3
"""Run every test in tests/, several at a time: the Python tests of make verify (spec 032).

python3 -m unittest still runs them one after the other, and one file or one test alone."""

import collections, multiprocessing, os, signal, sys, tempfile, time, traceback, unittest
from concurrent import futures
from concurrent.futures.process import BrokenProcessPool

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The tests by their names, in a test process.
_tests = {}


def _find():
    """The tests as `python3 -m unittest discover -s tests` finds them."""

    def each(suite):
        for t in suite:
            if isinstance(t, unittest.TestSuite):
                yield from each(t)
            else:
                yield t

    return list(each(unittest.TestLoader().discover(os.path.join(H, 'tests'))))


def _start():
    """Set up a test process."""
    # Ctrl-C ends it at once. With Python's own handler it would take the next test.
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    # Nothing outside a test reaches the terminal.
    with open(os.devnull, 'w') as null:
        os.dup2(null.fileno(), 1)
        os.dup2(null.fileno(), 2)
    _tests.update((t.id(), t) for t in _find())


def _one(name):
    """Run one test. Whether it failed or was skipped, and all that was printed meanwhile."""
    with tempfile.TemporaryFile() as caught:
        # On the file descriptors, so that the programs a test starts are caught too.
        os.dup2(caught.fileno(), 1)
        os.dup2(caught.fileno(), 2)
        before = sys.stdout, sys.stderr
        out = open(1, 'w', encoding='utf-8', errors='backslashreplace', closefd=False)
        # Every write goes out at once, so it stays in order with what programs write.
        out.reconfigure(write_through=True)
        sys.stdout = sys.stderr = out
        try:
            failed, skipped, ran = False, False, 0
            if name in _tests:
                runner = unittest.TextTestRunner(
                    stream=out, warnings=None if sys.warnoptions else 'default'
                )
                try:
                    r = runner.run(unittest.TestSuite([_tests[name]]))
                except KeyboardInterrupt:
                    raise
                except BaseException:
                    # unittest lets a SystemExit of a class or module fixture through. It would
                    # end the whole run, with its own exit code and without a report.
                    traceback.print_exc()
                    failed, ran = True, 1
                else:
                    failed = bool(r.failures or r.errors or r.unexpectedSuccesses)
                    skipped = bool(r.skipped)
                    ran = r.testsRun
                    # A class or module that fails or skips as a whole runs none of its tests.
                    if not ran and (failed or skipped):
                        ran = 1
            if ran != 1:
                failed = True
                print(f'It ran {ran} times, not once.')
        finally:
            for stream in (out, sys.__stdout__, sys.__stderr__):
                stream.flush()
            sys.stdout, sys.stderr = before
        caught.seek(0)
        return failed, skipped, caught.read().decode('utf-8', 'replace')


def _report(results, lost, total, seconds, at):
    """Print the outcome. The exit code."""
    failed = sorted(name for name, (bad, _, _) in results if bad)
    text = {name: said for name, (bad, _, said) in results if bad}
    for name in failed:
        print(f'==== {name}\n{text[name].rstrip()}\n')
    if failed:
        print('Failed:', *(f'  {n}' for n in failed), sep='\n')
    if lost:
        print('No result:', *(f'  {n}' for n in sorted(lost)), sep='\n')
        print('tests: a test process died')
        return 1
    if failed:
        print(f'tests: {len(failed)} of {total} failed in {seconds} s, {at} at a time')
        return 1
    skipped = sum(skip for _, (_, skip, _) in results)
    more = f', {skipped} skipped' if skipped else ''
    print(f'tests: {total - skipped} passed in {seconds} s, {at} at a time{more}')
    return 0


def main() -> int:
    """Run every test in tests/, several at a time. The exit code."""
    start = time.monotonic()
    # Tests can import from the top folder, as with python3 -m.
    sys.path[0] = H
    sys.stdout.reconfigure(errors='backslashreplace')
    # test_finish goes first, because its tests are the slowest.
    names = sorted((t.id() for t in _find()), key=lambda n: n.split('.')[0] != 'test_finish')
    if not names:
        print('tests: no test was found')
        return 1
    # A test is handed out by its name, so of two with one name only one would run.
    twice = sorted(n for n, count in collections.Counter(names).items() if count > 1)
    if twice:
        print(f'tests: two tests have the same name: {", ".join(twice)}')
        return 1
    at = min(8, os.cpu_count() or 1)
    results, lost = [], []
    pool = futures.ProcessPoolExecutor(
        at, mp_context=multiprocessing.get_context('spawn'), initializer=_start
    )
    try:
        running = {}
        for name in names:
            try:
                running[pool.submit(_one, name)] = name
            except BrokenProcessPool:
                lost.append(name)
        for done in futures.as_completed(running):
            try:
                results.append((running[done], done.result()))
            except BrokenProcessPool:
                lost.append(running[done])
        pool.shutdown()
    except KeyboardInterrupt:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        # Ctrl-C from a terminal has ended them already. A signal to this process alone has not.
        for process in multiprocessing.active_children():
            process.kill()
        pool.shutdown()
        print('tests: stopped')
        return 130
    return _report(results, lost, len(names), round(time.monotonic() - start), at)


if __name__ == '__main__':
    sys.exit(main())
