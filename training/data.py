"""The saved games as examples for win probability, and how they are split (spec 048).

The rows come from tools/games_db.py. A View holds only what that player can see."""

from __future__ import annotations

import collections, hashlib, os, sys
from typing import NamedTuple

_H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_H, 'tools'))
import games_db

HELD_OUT = ('Mono-Red', 'Mono-Red')  # the two decks, sorted

_COUNTS = 'life library hand graveyard exile lands creatures walkers power'.split()


class View(NamedTuple):  # what one player can see at one turn. A model gets this and nothing else.
    turn: int  # Forge's number, which counts the turns of both players
    my_turn: bool
    i_started: bool
    my_deck: str
    my_pilot: str  # such as "google/gemma-3-4b, with help" or "Forge's AI"
    their_pilot: str
    my_life: int
    their_life: int
    my_library: int  # from here to exile: how many
    their_library: int
    my_hand: int
    their_hand: int
    my_graveyard: int
    their_graveyard: int
    my_exile: int
    their_exile: int
    my_lands: int
    their_lands: int
    my_creatures: int
    their_creatures: int
    my_power: int
    their_power: int
    my_walkers: int
    their_walkers: int
    my_board: tuple  # names, sorted
    their_board: tuple
    my_hand_cards: tuple


class Example(NamedTuple):
    view: View
    won: int  # 1 if this player won the game, 0 if not
    weight: float  # 1 / how many examples this player has from this game
    game: str
    deal: int  # the seed
    matchup: tuple  # the two decks, sorted


class Split(NamedTuple):
    train: list
    test: list
    held_out: list
    dropped: int  # games left out because their deal is in held_out


def _usable(game):
    return (
        game['winner'] in ('Ada', 'Ben')
        and game['seed'] is not None
        and game['starter'] is not None
        and not {game['pilot_a'], game['pilot_b']} & {'you', 'stand-in'}
        # a coached game is not its pilot's own play. A database from before spec 067 has no columns
        and not (game.get('coach_a') or game.get('coach_b'))
    )


def _pilot(game, side):
    helped = game[f'help_{side}']
    return game[f'pilot_{side}'] + (
        '' if helped is None else ', with help' if helped else ', plain'
    )


def _view(game, row, name, mine, theirs):
    counts = {f'my_{key}': row[f'{key}_{mine}'] for key in _COUNTS}
    counts.update({f'their_{key}': row[f'{key}_{theirs}'] for key in _COUNTS})
    return View(
        turn=row['turn'],
        my_turn=row['active'] == name,
        i_started=game['starter'] == name,
        my_deck=game[f'deck_{mine}'],
        my_pilot=_pilot(game, mine),
        their_pilot=_pilot(game, theirs),
        my_board=tuple(sorted(row[f'board_{mine}'])),
        their_board=tuple(sorted(row[f'board_{theirs}'])),
        my_hand_cards=tuple(sorted(row[f'hand_cards_{mine}'])),
        **counts,
    )


def load(db: str) -> list[Example]:
    """Every turn of every usable game, once for each player."""
    games, turns = games_db.read(db)
    of = collections.defaultdict(list)
    for row in turns:
        # with a player at 0 or less, the picture is from after the end
        if row['life_a'] > 0 and row['life_b'] > 0:
            of[row['game']].append(row)
    examples = []
    for game in filter(_usable, games):
        kept = of.get(game['id'], [])
        matchup = tuple(sorted((game['deck_a'], game['deck_b'])))
        for row in kept:
            for name, mine, theirs in (('Ada', 'a', 'b'), ('Ben', 'b', 'a')):
                view = _view(game, row, name, mine, theirs)
                won = int(game['winner'] == name)
                examples.append(
                    Example(view, won, 1 / len(kept), game['id'], game['seed'], matchup)
                )
    return examples


def _hashed(text):
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:6], 'big')


def split(examples: list[Example], held_out: tuple = HELD_OUT) -> Split:
    """By deal, so that games that start with the same hands stay together."""
    held_out = tuple(sorted(held_out))
    held = [e for e in examples if e.matchup == held_out]
    deals = {e.deal for e in held}
    train, test, dropped = [], [], set()
    for e in examples:
        if e.matchup == held_out:
            continue
        if e.deal in deals:
            dropped.add(e.game)
        elif 5 * _hashed(f'048:{e.deal}') < 2**48:
            test.append(e)
        else:
            train.append(e)
    return Split(train, test, held, len(dropped))


def folds(examples: list[Example], k: int = 5) -> list[tuple[list, list]]:
    """(learn, check), k times. No deal is on both sides."""
    of = [_hashed(f'048:fold:{e.deal}') % k for e in examples]
    return [
        (
            [e for e, fold in zip(examples, of) if fold != i],
            [e for e, fold in zip(examples, of) if fold == i],
        )
        for i in range(k)
    ]
