// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import forge.game.card.Card;
import forge.game.spellability.SpellAbility;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** What a person is asked and a pilot is not. */
@Timeout(20)
class PersonTest {
  /** Five Mountains and a kicker to pay, and two creatures with something to say about a third. */
  private static void kickerAndTwoTriggers(Board b) {
    for (int i = 0; i < 5; i++) b.yours("Mountain");
    b.yours("Soul Warden");
    b.yours("Impact Tremors");
    b.inHand("Burst Lightning");
  }

  private static SpellAbility fromAnEffect(Board b, String name) {
    SpellAbility sa = b.yourExile(name).getFirstSpellAbility();
    sa.setActivatingPlayer(b.you);
    return sa.copyWithNoManaCost();
  }

  @Test
  void othersAreAskedNothingNew() {
    Board b = new Board();
    kickerAndTwoTriggers(b);
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    b.enters("Grizzly Bears");
    assertEquals(List.of("Impact Tremors", "Soul Warden"), b.stackTriggers());
    b.game.getStack().clear();
    SpellAbility free = fromAnEffect(b, "Burst Lightning");
    b.ask(p -> p.playSaFromPlayEffect(free), "#1", "#1");
    assertEquals(
        """
== Turn 3 (MINE) MAIN1 | me 20 life, lib 0 | them 20 life, hand 0 | pool 0
  THEIRS {}
  MINE {Mountain=5} | Soul Warden 1/1 [mine] id6 | Impact Tremors [mine] id7
  MY GY {}
  THEIR GY {}
  MY HAND: Burst Lightning,\s
    #0 cast Burst Lightning {{4}{R}}  id8
    #1 cast Burst Lightning {{R}}  id8
  > pass
  | Add To Stack: You triggered Soul Warden
  | Add To Stack: You triggered Impact Tremors
? Pay optional cost [Kicker – {4}] for Burst Lightning (10)?  [choose 1]
    #0 yes
    #1 no
  > #1
  HARMFUL
  BURN 2 1 20
? TARGET for Burst Lightning: CARDNAME deals 2 damage to any target. If CARDNAME was kicked, it deals 4 damage instead. (without paying its mana cost)  [choose 1]
    #0 You
    #1 Them
    #2 Soul Warden 1/1 [mine] id6
    #3 Grizzly Bears 2/2 [mine,sick] id9
  > #1
""",
        b.text());
    // As they were, with no text on a spell and nothing about an order.
    assertEquals(
        List.of(
            "#0 cast cast Burst Lightning {{4}{R}}  id8 {4}{R} ",
            "#1 cast cast Burst Lightning {{R}}  id8 {R} "),
        choices(b, 0).stream().limit(2).map(PersonTest::brief).toList());
    assertEquals(
        List.of("cast", "cast", "tap", "tap", "tap", "tap", "tap", "pass", "next", "turn"),
        choices(b, 0).stream().map(c -> str(c, "kind")).toList());
    assertEquals(
        Json.read(
            "{\"kind\":\"choose\",\"title\":\"Pay optional cost [Kicker – {4}] for Burst Lightning (" +
        "10)?\",\"min\":1,\"max\":1,\"choices\":[{\"id\":\"#0\",\"kind\":\"text\",\"label\":\"yes\"},{\"id\":\"" +
        "#1\",\"kind\":\"text\",\"label\":\"no\"}]}"),
        question(b, 1));
    assertEquals(List.of("player", "player", "card", "card"), kinds(b, 2));
  }

  private static Map<String, Object> view(Board b, int i) {
    return map(Json.read(b.views().get(i)));
  }

  private static Map<String, Object> question(Board b, int i) {
    return map(view(b, i).get("question"));
  }

  private static List<Map<String, Object>> choices(Board b, int i) {
    return list(question(b, i), "choices").stream().map(SeatText::map).toList();
  }

  private static List<String> kinds(Board b, int i) {
    return choices(b, i).stream().map(c -> str(c, "kind")).toList();
  }

  private static String brief(Map<String, Object> c) {
    return String.join(
        " ", str(c, "id"), str(c, "kind"), str(c, "label"), str(c, "cost"), str(c, "text"));
  }
}
