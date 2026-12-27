// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import forge.game.card.Card;
import forge.game.combat.Combat;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

@Timeout(20)
class SeatViewTest {
  @Test
  void textIsAsBefore() {
    Board b = new Board();
    b.yours("Mountain");
    Card bears = b.yours("Grizzly Bears");
    b.theirs("Hill Giant");
    Card shock = b.inHand("Shock");
    b.theirHand("Grizzly Bears");
    b.inHand("Mountain");
    var sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "cast Shock").get(0);
    b.ask(p -> p.askTargets(sa), "#1");
    Combat attack = b.attacking();
    b.ask(
        p -> {
          p.declareAttackers(attack.getAttackingPlayer(), attack);
          return null;
        },
        "none");
    Card giant = b.theirs("Hill Giant");
    Combat block = b.theyAttack(giant);
    b.ask(
        p -> {
          p.declareBlockers(block.getDefendingPlayers().get(0), block);
          return null;
        },
        "none");
    b.ask(p -> p.chooseCardsToDiscardToMaximumHandSize(1), "#1");
    assertEquals(
        """
== Turn 3 (MINE) MAIN1 | me 20 life, lib 0 | them 20 life, hand 1 | pool 0
  THEIRS {} | Hill Giant 3/3 [theirs] id3
  MINE {Mountain=1} | Grizzly Bears 2/2 [mine] id2
  MY GY {}
  THEIR GY {}
  MY HAND: Shock, Mountain,\s
    #0 play Mountain  id6
    #1 cast Shock {{R}}  id4
  > cast Shock
  HARMFUL
  BURN 2 0 20
? TARGET for Shock: CARDNAME deals 2 damage to any target.  [choose 1]
    #0 You
    #1 Them
    #2 Grizzly Bears 2/2 [mine] id2
    #3 Hill Giant 3/3 [theirs] id3
  > #1
== Turn 3 (MINE) COMBAT_DECLARE_ATTACKERS | me 20 life, lib 0 | them 20 life, hand 1 | pool 0
  THEIRS {} | Hill Giant 3/3 [theirs] id3
  MINE {Mountain=1} | Grizzly Bears 2/2 [mine] id2
  MY GY {}
  THEIR GY {}
  MY HAND: Shock, Mountain,\s
? ATTACK with  [choose 0..1]
    #0 Grizzly Bears 2/2 [mine] id2 -> player
  > none
== Turn 4 (THEIRS) COMBAT_DECLARE_ATTACKERS | me 20 life, lib 0 | them 20 life, hand 1 | pool 0
  THEIRS {} | Hill Giant 3/3 [theirs] id3 | Hill Giant 3/3 [theirs] id7
  MINE {Mountain=1} | Grizzly Bears 2/2 [mine] id2
  MY GY {}
  THEIR GY {}
  MY HAND: Shock, Mountain,\s
  ATTACKERS: [Hill Giant 3/3 [theirs] id7 -> You]
? BLOCKS  [choose 0..1]
    #0 Grizzly Bears 2/2 [mine] id2 blocks Hill Giant 3/3 [theirs] id7
  > none
? DISCARD to hand size  [choose 1]
    #0 Shock (Hand) id4
    #1 Mountain (Hand) id6
  > #1
""",
        b.text());
  }
}
