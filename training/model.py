"""The owner's model for win probability: how likely a player is to win, from what they can see.

Logistic regression: it gives each line of features() a weight, adds them up, and turns the sum
into a chance. evaluate.py trains and scores it."""

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BLUE_BLACK_LANDS = {
    'Island',
    'Swamp',
    'Watery Grave',
    'Gloomlake Verge',
    'Shipwreck Marsh',
    'Restless Reef',
}
REANIMATOR_LANDS = {'Blooming Marsh', 'Cavern of Souls', 'Breeding Pool', 'Botanical Sanctum'}


def features(view):
    """What might matter, as numbers. True counts as 1 and False as 0."""
    i_am_red = view.my_deck == 'Mono-Red'
    vs_red = 'Mountain' in view.their_board
    i_am_reanimator = view.my_deck == '4-Color Reanimator'
    vs_reanimator = bool(REANIMATOR_LANDS & set(view.their_board))
    # Reanimator plays some blue-black lands too
    vs_blue_black = not vs_reanimator and bool(BLUE_BLACK_LANDS & set(view.their_board))
    return [
        # who is ahead
        view.my_life - view.their_life,
        view.my_hand - view.their_hand,
        view.my_power - view.their_power,
        view.my_creatures - view.their_creatures,
        view.my_walkers - view.their_walkers,
        view.my_lands - view.their_lands,
        max(0, 4 - view.my_lands),  # short on lands
        # low enough for burn or one attack to finish it
        view.their_life <= 5,
        view.my_life <= 5,
        # Gemma plays the blue-black decks worse
        view.my_pilot != "Forge's AI" and not i_am_red,
        view.their_pilot != "Forge's AI" and vs_blue_black,
        # whose turn it is, and who went first
        view.my_turn,
        view.i_started,
        # who is playing
        view.my_pilot == "Forge's AI",
        view.their_pilot == "Forge's AI",
        'with help' in view.my_pilot,
        # the matchup. The opponent's deck is hidden, so this goes by the lands they have played
        i_am_red,
        view.my_deck == 'Dimir Deceit',
        i_am_red and vs_blue_black,
        not i_am_red and vs_red,
        i_am_reanimator,
        vs_reanimator,
    ]


class WinChance:
    def fit(self, views, won, weights):
        # the scaler puts every feature on the same scale, so their weights can be compared
        self._model = make_pipeline(StandardScaler(), LogisticRegression())
        rows = [features(view) for view in views]
        self._model.fit(rows, won, logisticregression__sample_weight=weights)

    def chances(self, views):
        return self._model.predict_proba([features(view) for view in views])[:, 1]


def make():
    return WinChance()
