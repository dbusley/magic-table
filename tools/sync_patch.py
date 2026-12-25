#!/usr/bin/env python3
"""Copy our ClaudeController.java into src/forge-changes.patch, which must hold the same text."""

import os, re, sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = 'src/main/java/com/dnabusleyllc/magictable/ClaudeController.java'


def sync(patch, source):
    """The patch text with its controller section replaced by source."""
    parts = re.split(r'(?m)^(?=diff --git )', patch)
    lines = source.rstrip('\n').split('\n')
    hits = 0
    for i, x in enumerate(parts):
        if x.startswith('diff --git ') and 'ClaudeController.java' in x.split('\n')[0]:
            head = re.sub(r'(?m)^index .*\n', '', x[: x.index('@@')])
            hits += 1
            parts[i] = (
                head + f'@@ -0,0 +1,{len(lines)} @@\n' + '\n'.join('+' + l for l in lines) + '\n'
            )
    if hits != 1:
        raise ValueError(f'expected one controller section in the patch, found {hits}')
    return ''.join(parts)


if __name__ == '__main__':
    p = os.path.join(H, 'src', 'forge-changes.patch')
    with open(p, encoding='utf-8') as f:
        old = f.read()
    with open(os.path.join(H, SOURCE), encoding='utf-8') as f:
        new = sync(old, f.read())
    if new == old:
        print('The patch is up to date.')
        sys.exit()
    with open(p, 'w', encoding='utf-8') as f:
        f.write(new)
    print('Updated src/forge-changes.patch')
