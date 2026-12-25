"""Unpacks runtime.zip (the compiled engine and its card data) into runtime/ the first time it is needed."""

import hashlib, os, re, shutil, stat, sys, tempfile, zipfile

H = os.path.dirname(os.path.abspath(__file__))
LIMIT = 1 << 30  # refuse to unpack more than 1 GB


def check(z):
    """Refuse an archive that could write outside its folder. Returns the entries to unpack."""
    seen, total = set(), 0
    for i in z.infolist():
        n = i.filename
        parts = n.rstrip('/').split('/')
        if (
            not n
            or re.search(r'[\\:\x00-\x1f]', n)
            or i.orig_filename != n
            or any(p in ('', '.', '..') for p in parts)
        ):
            raise ValueError(f'unsafe name in archive: {n!r}')
        kind = stat.S_IFMT(i.external_attr >> 16)
        if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise ValueError(f'not a plain file: {n!r}')
        if n.lower() in seen:
            raise ValueError(f'duplicate name in archive: {n!r}')
        seen.add(n.lower())
        total += i.file_size
        if total > LIMIT:
            raise ValueError('archive is too large')
    return z.infolist()


def unpack(archive, target):
    """Unpack next to the target, then rename, so a half-finished folder is never used."""
    h = hashlib.sha256()
    with open(archive, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    mark = h.hexdigest()
    stamp = os.path.join(target, '.stamp')

    def current():
        try:
            with open(stamp) as f:
                return f.read().strip() == mark
        except OSError:
            return False

    if current():
        return target
    print(
        'Unpacking the card data (first run only, up to a minute)...', file=sys.stderr, flush=True
    )
    parent = os.path.dirname(os.path.abspath(target))
    tmp = tempfile.mkdtemp(prefix='runtime.tmp-', dir=parent)
    new = os.path.join(tmp, 'new')
    old = os.path.join(tmp, 'old')
    try:
        os.mkdir(new)
        with zipfile.ZipFile(archive) as z:
            for i in check(z):
                p = os.path.join(new, *i.filename.rstrip('/').split('/'))
                if i.is_dir():
                    os.makedirs(p, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with z.open(i) as a, open(p, 'wb') as b:
                    shutil.copyfileobj(a, b)
        with open(os.path.join(new, '.stamp'), 'w') as f:
            f.write(mark + '\n')
        if not current():  # another copy of the program may have finished first
            if os.path.lexists(target):
                os.rename(target, old)
            try:
                os.rename(new, target)
            except OSError:
                if not current():
                    raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return target


def ready():
    """The runtime folder, unpacked if it is missing or runtime.zip has changed."""
    z, t = os.path.join(H, 'runtime.zip'), os.path.join(H, 'runtime')
    if not os.path.isfile(z):
        if os.path.isdir(os.path.join(t, 'app')):
            return t
        sys.exit('runtime.zip is missing. Download the whole repository again.')
    try:
        return unpack(z, t)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        sys.exit(f'Could not unpack runtime.zip: {e}')


def command(out, port, *extra):
    """The command line that starts the table. No keys are on it: they go in through stdin."""
    r = ready()
    lib = os.path.join(r, 'lib')
    cp = os.pathsep.join(
        [os.path.join(r, 'app')]
        + [os.path.join(lib, j) for j in sorted(os.listdir(lib)) if j.endswith('.jar')]
    )
    return [
        os.environ.get('JAVA') or 'java',
        '-Xmx3g',
        '-Dstdout.encoding=UTF-8',
        f'-Dport={port}',
        f'-Ddir={out}',
        f'-Dres={r}/res',
        f'-Dempty={r}/empty',
        *extra,
        '-cp',
        cp,
        'com.dnabusleyllc.magictable.Duel',
    ]
