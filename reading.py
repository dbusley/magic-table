"""What kind of deck the opponent has, from the cards they have shown (spec 019).

Nothing in a game calls this yet. It is told only what was shown: never a deck, a name or a hand."""

from __future__ import annotations

import json, os, re
from fractions import Fraction
from typing import NamedTuple

KINDS = ('aggro', 'midrange', 'control')
LIKELY, SURE = 0.6, 0.9
# fewer cards than this are not enough to be sure, and this is then the most that is given. One way
# alone is not enough either
_ENOUGH, _UNSURE = 3, 0.85


class Reading(NamedTuple):
    kind: str | None  # one of KINDS. None is "not sure yet".
    colors: str  # letters from WUBRG, in that order. '' if none has been seen.
    sure: (
        float  # 0 to 1: the share of the strongest kind, after the limits. 0 if the ways disagree.
    )
    because: list  # up to three card names. Empty when kind is None.


class Known(NamedTuple):
    name: str  # 'red', the file name without .txt
    kind: str | None  # None for a deck that is none of the three
    cards: dict  # card name -> copies


def library(folder: str) -> list:
    """The decks named in folder/kinds.json, as Known, sorted by name. ValueError if one cannot be used."""
    path = os.path.join(folder, 'kinds.json')
    try:
        with open(path, encoding='utf-8') as f:
            kinds = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f'{path}: {e}') from None
    if not isinstance(kinds, dict):
        raise ValueError(f'{path}: it does not give decks with their kinds')
    known = []
    for name, kind in sorted(kinds.items()):
        if kind is not None and kind not in KINDS:
            raise ValueError(f'{path}: {name}: {kind!r} is not a kind')
        deck = os.path.join(folder, name + '.txt')
        try:
            with open(deck, encoding='utf-8') as f:
                lines = f.read().split('\n')
        except (OSError, ValueError) as e:
            raise ValueError(f'{path}: {name}: cannot read {deck}: {e}') from None
        cards = {}
        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            entry = re.fullmatch(r'\s*(\d+)\s+(\S.*?)\s*', line)
            if not entry:
                raise ValueError(f'{deck} line {number}: not a number and a name: {line!r}')
            cards[entry[2]] = cards.get(entry[2], 0) + int(entry[1])
        known.append(Known(name, kind, cards))
    return known


def _parts(text):
    """Cost, the words of the type line and the rest of one card's rules text. The rest of a
    creature begins with its power and toughness."""
    f = [s.strip() for s in text.split('|', 3)] + ['', '', '']
    return f[1].lower(), f[2].lower().split(), f[3].lower()


def _cards(shown):
    """The shown names that have rules text, each with its parts. A token has none."""
    return {name: _parts(text) for name, text in shown.items() if text}


def _colors(cards):
    found = set()
    for cost, types, rules in cards.values():
        if 'land' in types:
            # the table prints a line break as \n
            for line in re.split(r'\\n|\n', rules):
                added = ' '.join(re.findall(r'\badd\b[^.]*', line))
                found |= set(re.findall(r'\{([^{}]*)\}', added))
        else:
            found |= set(re.findall(r'\{([^{}]*)\}', cost))
    return ''.join(c for c in 'WUBRG' if c.lower() in found)


def _points(cost, types, rules):
    """What a nonland card says for aggro, midrange and control: the first line that fits."""
    symbols = re.findall(r'\{([^{}]*)\}', cost)
    spell = 'instant' in types or 'sorcery' in types
    creature = 'creature' in types
    if creature and 'x' in symbols:
        return 1, 1, 1
    if spell and (
        'counter target' in rules or 'all creatures' in rules or 'each creature' in rules
    ):
        return 1, 2, 6
    if 'planeswalker' in types:
        return 1, 2, 2
    if creature:
        value = sum(int(s) if s.isdigit() else 1 for s in symbols)
        if value <= 1:
            return 6, 2, 1
        return {2: (4, 3, 1), 3: (2, 3, 2)}.get(value, (1, 3, 2))
    if 'aura' in types or 'equipment' in types:
        return 4, 2, 1
    if spell:
        if 'damage to any target' in rules:
            return 4, 2, 1
        if 'draw' in rules or 'into your hand' in rules:
            return 1, 2, 3
        return 1, 2, 2
    return 1, 1, 1


def _answer(shares, counted, colors, because):
    """shares: a number for each of KINDS, out of 1. because: the names for the kind, if there is one."""
    best = max(range(len(KINDS)), key=lambda i: shares[i])
    sure = float(shares[best])
    if counted < _ENOUGH:
        sure = min(sure, _UNSURE)
    if sure < LIKELY:
        return Reading(None, colors, sure, [])
    return Reading(KINDS[best], colors, sure, because(best)[:3])


def by_library(shown: dict, known: list) -> Reading:
    """Compare the cards shown with known decks."""
    cards = _cards(shown)
    counted = [n for n, (_, types, _) in cards.items() if not {'basic', 'land'} <= set(types)]
    # a sixth for each kind and for none of the three, the rest for a deck that is not known
    share, unknown = {}, Fraction(1, 3)
    for kind in (*KINDS, None):
        decks = [d for d in known if d.kind == kind]
        for d in decks:
            share[d.name] = Fraction(1, 6 * len(decks))
        if not decks:
            unknown += Fraction(1, 6)
    for name in counted:
        for d in known:
            share[d.name] *= Fraction(d.cards[name], 60) if d.cards.get(name) else Fraction(1, 600)
        unknown *= Fraction(1, 60)
    total = sum(share.values()) + unknown

    def because(best):
        decks = [d for d in known if d.kind == KINDS[best]]
        strongest = min(decks, key=lambda d: (-share[d.name], d.name))
        return sorted(
            (n for n in counted if strongest.cards.get(n)),
            key=lambda n: (sum(1 for d in known if d.cards.get(n)), n),
        )

    kinds = [sum(share[d.name] for d in known if d.kind == k) / total for k in KINDS]
    return _answer(kinds, len(counted), _colors(cards), because)


def by_cards(shown: dict) -> Reading:
    """Judge the cards themselves by cost, type and text."""
    cards = _cards(shown)
    points = {n: _points(*parts) for n, parts in cards.items() if 'land' not in parts[1]}
    products = [1, 1, 1]
    for card in points.values():
        products = [a * b for a, b in zip(products, card)]

    def because(best):
        ratios = []
        for name, card in points.items():
            others = card[(best + 1) % 3] * card[(best + 2) % 3]
            if card[best] ** 2 > others:
                ratios.append((-Fraction(card[best] ** 2, others), name))
        return [name for _, name in sorted(ratios)]

    total = sum(products)
    return _answer([Fraction(p, total) for p in products], len(points), _colors(cards), because)


def read(shown: dict, known: list) -> Reading:
    """Both ways together. This is the answer to use."""
    decks, cards = by_library(shown, known), by_cards(shown)
    # the cards themselves come first, so their reasons are given when both are equally sure
    higher = max(cards, decks, key=lambda r: r.sure)
    if cards.kind and decks.kind:
        if cards.kind != decks.kind:
            return Reading(None, cards.colors, 0.0, [])
        return higher
    if cards.kind or decks.kind:
        only = cards if cards.kind else decks
        return only._replace(sure=min(only.sure, _UNSURE))
    return higher
