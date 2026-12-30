#!/usr/bin/env python3
"""Rebuild runtime.zip from source.

  make runtime                          # fetches Forge's source first
  make runtime FORGE=/path/to/forge     # uses your own checkout

Takes Forge at the commit below, applies src/forge-changes.patch, compiles it with the
stubs in stubs/ and our Java in src/main/java, adds the card data and the jars, and packs the
result. Needs git and a JDK 21 (javac). The jars come from build/lib, where ./gradlew libs puts
them, or from --lib FOLDER."""

import argparse, io, os, shutil, subprocess, sys, tarfile, tempfile, zipfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMIT = '49801847bf95ebd80bab5fb749c935770ac73bbe'
MODULES = ['forge-core', 'forge-game', 'forge-ai']
DATA = ['ai', 'blockdata', 'cardsfolder', 'editions', 'setlookup', 'tokenscripts']
FILES = [
    'languages/en-US.properties',
    'lists/TypeLists.txt',
    'lists/NonStackingKWList.txt',
    'formats/Sanctioned/Standard.txt',
    'formats/Sanctioned/Pioneer.txt',
    'formats/Sanctioned/Modern.txt',
    'formats/Sanctioned/Historic.txt',
    'formats/Casual/Brawl.txt',
    'formats/Casual/Commander.txt',
]  # the other lists are image and deck links that this project does not use
JARS = [
    'commons-lang3.jar',
    'commons-math3.jar',
    'commons-text.jar',
    'failureaccess.jar',
    'guava.jar',
]
OURS = [  # our Java that is not in the patch
    'src/main/java/com/dnabusleyllc/magictable/Duel.java',
    'src/main/java/com/dnabusleyllc/magictable/SeatView.java',
    'src/main/java/com/dnabusleyllc/magictable/OpenLog.java',
    'src/main/java/com/dnabusleyllc/magictable/DeckCheck.java',
]
REPLACED = 'forge-core/src/main/java/forge/util/RSSReader.java'  # stubs/ has a version that never goes online


def export(repo, commit, paths, to):
    data = subprocess.run(
        ['git', '-C', repo, 'archive', '--format=tar', commit, *paths],
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for m in t:
            p = os.path.join(to, *m.name.split('/'))
            if m.isdir():
                os.makedirs(p, exist_ok=True)
            elif m.isfile():
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, 'wb') as f:
                    shutil.copyfileobj(t.extractfile(m), f)


def java_files(folder):
    return sorted(
        os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs if f.endswith('.java')
    )


def pack(folder, archive):
    """Same input, same archive: sorted names, one fixed date, no owner details."""
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(
            os.path.relpath(os.path.join(d, x), folder).replace(os.sep, '/')
            for d, _, fs in os.walk(folder)
            for x in fs
        ):
            i = zipfile.ZipInfo(f, (2020, 1, 1, 0, 0, 0))
            i.compress_type = zipfile.ZIP_DEFLATED
            i.create_system = 3
            i.external_attr = 0o100644 << 16
            with open(os.path.join(folder, *f.split('/')), 'rb') as h:
                z.writestr(i, h.read())
        i = zipfile.ZipInfo('empty/custom/editions/', (2020, 1, 1, 0, 0, 0))
        i.create_system = 3
        i.external_attr = 0o40755 << 16
        z.writestr(i, b'')


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument('forge', help='a git checkout of Forge that has the commit')
    p.add_argument('--commit', default=COMMIT)
    p.add_argument('--lib', default=os.path.join(H, 'build', 'lib'), help='folder with the jars')
    p.add_argument('--out', default=os.path.join(H, 'runtime.zip'))
    a = p.parse_args()
    lib = a.lib
    for j in JARS:
        if not os.path.isfile(os.path.join(lib, j)):
            sys.exit(f'No {j} in {lib}. Run ./gradlew libs first.')
    with tempfile.TemporaryDirectory() as w:
        src, new = os.path.join(w, 'src'), os.path.join(w, 'new')
        app = os.path.join(new, 'app')
        os.makedirs(src)
        os.makedirs(app)
        print('Exporting Forge source...')
        export(a.forge, a.commit, MODULES, src)
        subprocess.run(['git', 'init', '-q', src], check=True)
        subprocess.run(
            ['git', '-C', src, 'apply', os.path.join(H, 'src', 'forge-changes.patch')], check=True
        )
        os.remove(os.path.join(src, *REPLACED.split('/')))
        files = (
            [f for m in MODULES for f in java_files(os.path.join(src, m, 'src', 'main', 'java'))]
            + java_files(os.path.join(H, 'stubs'))
            + [os.path.join(H, *f.split('/')) for f in OURS]
        )
        with open(os.path.join(w, 'files'), 'w', encoding='utf-8') as f:
            f.write('\n'.join('"' + x.replace('\\', '/') + '"' for x in files))
        print(f'Compiling {len(files)} files...')
        cp = os.pathsep.join(os.path.join(lib, j) for j in JARS)
        subprocess.run(
            [
                'javac',
                '--release',
                '21',
                '-nowarn',
                '-encoding',
                'UTF-8',
                '-d',
                app,
                '-cp',
                cp,
                '@' + os.path.join(w, 'files'),
            ],
            check=True,
        )
        print('Adding card data...')
        raw = os.path.join(w, 'raw')
        export(a.forge, a.commit, ['forge-gui/res/' + x for x in DATA + FILES], raw)
        shutil.move(os.path.join(raw, 'forge-gui', 'res'), os.path.join(new, 'res'))
        for junk in ('.gitattributes', 'mkzip.sh', os.path.join('upcoming', '.gitkeep')):
            j = os.path.join(new, 'res', 'cardsfolder', junk)
            if os.path.exists(j):
                os.remove(j)
        os.mkdir(os.path.join(new, 'lib'))
        for j in JARS:
            shutil.copyfile(os.path.join(lib, j), os.path.join(new, 'lib', j))
        for f in ('LICENSE', 'THIRD-PARTY.md'):
            shutil.copyfile(os.path.join(H, f), os.path.join(new, f))
        shutil.copytree(os.path.join(H, 'licenses'), os.path.join(new, 'licenses'))
        tmp = a.out + '.part'
        print('Packing...')
        pack(new, tmp)
        os.replace(tmp, a.out)
    print(f'Wrote {a.out}, {os.path.getsize(a.out) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
