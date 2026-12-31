// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import forge.game.card.Card;
import forge.game.card.CounterEnumType;
import forge.game.spellability.SpellAbility;
import forge.game.zone.ZoneType;
import java.nio.file.Path;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** The archive holds older copies of our classes, and testing those would prove nothing. */
@Timeout(20)
class EngineTest {
  @Test
  void testsTheSourceNotTheArchive() throws Exception {
    Path from =
        Path.of(ClaudeController.class.getProtectionDomain().getCodeSource().getLocation().toURI());
    assertTrue(from.endsWith(Path.of("build", "classes", "java", "main")), from.toString());
  }

  /** A board with this card in your hand and Mountains to pay for it. */
  private static Board holding(String name, int mountains) {
    Board b = new Board();
    for (int i = 0; i < mountains; i++) b.yours("Mountain");
    b.inHand(name);
    return b;
  }

  /** Picks the action and answers what it asks. The spell is then on the stack. */
  private static void cast(Board b, String action, String... answers) {
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), action).get(0);
    b.ask(p -> p.playChosenSpellAbility(sa), answers);
  }

  private static void resolve(Board b) {
    assertFalse(b.game.getStack().isEmpty(), b.text());
    b.game.getStack().resolveStack();
    assertTrue(b.game.getStack().isEmpty(), b.text());
  }

  /** The questions that start with this, each with its range and its options. */
  private static List<String> asked(Board b, String start) {
    List<String> r = new ArrayList<>();
    boolean in = false;
    for (String line : b.text().split("\n")) {
      if (line.startsWith("? ")) {
        in = line.startsWith("? " + start);
        if (in) r.add(line.substring(2));
      } else if (in && line.startsWith("    #")) {
        r.set(r.size() - 1, r.get(r.size() - 1) + " |" + line.substring(line.indexOf(' ', 4)));
      } else in = false;
    }
    return r;
  }

  private static int counters(Card c) {
    return c.getCounters(CounterEnumType.P1P1);
  }

  @Test
  void oneTargetGetsEverything() {
    Board b = holding("Forked Bolt", 1);
    Card dreadmaw = b.theirs("Colossal Dreadmaw");
    cast(b, "cast Forked Bolt", "Dreadmaw");
    resolve(b);
    assertEquals(2, dreadmaw.getDamage(), b.text());
    assertEquals(List.of(), asked(b, "SHARE"));
  }

  @Test
  void oneEachIsNotAsked() {
    Board b = holding("Forked Bolt", 1);
    Card dreadmaw = b.theirs("Colossal Dreadmaw");
    cast(b, "cast Forked Bolt", "Dreadmaw;Them");
    resolve(b);
    assertEquals(1, dreadmaw.getDamage(), b.text());
    assertEquals(19, b.them.getLife());
    assertEquals(List.of(), asked(b, "SHARE"));
  }

  @Test
  void theShareIsAsked() {
    for (int share = 1; share <= 2; share++) {
      Board b = holding("Arc Lightning", 3);
      Card dreadmaw = b.theirs("Colossal Dreadmaw");
      cast(b, "cast Arc Lightning", "Dreadmaw;Them", "#" + (share - 1));
      resolve(b);
      assertEquals(
          List.of(
              "SHARE for Arc Lightning: damage to Colossal Dreadmaw 6/6 [theirs] id"
                  + dreadmaw.getId()
                  + ", 3 left  [choose 1] | 1 | 2"),
          asked(b, "SHARE"));
      assertEquals(share, dreadmaw.getDamage(), b.text());
      assertEquals(20 - (3 - share), b.them.getLife());
    }
  }

  @Test
  void everyTargetGetsAtLeastOne() {
    // Five to divide. After 1 for the first, the second may have up to 3, and after 2 the last has
    // 2.
    Board b = holding("Rolling Thunder", 7);
    Card first = b.theirs("Colossal Dreadmaw"), second = b.yours("Colossal Dreadmaw");
    cast(
        b,
        "cast Rolling Thunder",
        "5",
        "id" + first.getId() + ";id" + second.getId() + ";Them",
        "1",
        "2");
    resolve(b);
    List<String> shares = asked(b, "SHARE");
    assertEquals(2, shares.size(), b.text());
    assertTrue(shares.get(0).endsWith(", 5 left  [choose 1] | 1 | 2 | 3"), shares.get(0));
    assertTrue(shares.get(1).endsWith(", 4 left  [choose 1] | 1 | 2 | 3"), shares.get(1));
    assertEquals(
        List.of(1, 2, 18), List.of(first.getDamage(), second.getDamage(), b.them.getLife()));
    // After 3 for the first, only 1 is possible for each of the others, so nothing more is asked.
    b = holding("Rolling Thunder", 7);
    first = b.theirs("Colossal Dreadmaw");
    second = b.yours("Colossal Dreadmaw");
    cast(
        b,
        "cast Rolling Thunder",
        "5",
        "id" + first.getId() + ";id" + second.getId() + ";Them",
        "3");
    resolve(b);
    assertEquals(1, asked(b, "SHARE").size(), b.text());
    assertEquals(
        List.of(3, 1, 19), List.of(first.getDamage(), second.getDamage(), b.them.getLife()));
  }

  @Test
  void noMoreTargetsThanDamage() {
    // Five creatures and two players, and 3 to divide.
    Board b = holding("Rolling Thunder", 5);
    for (int i = 0; i < 5; i++) b.theirs("Colossal Dreadmaw");
    cast(b, "cast Rolling Thunder", "3", "Them");
    assertEquals(1, asked(b, "TARGET").size(), b.text());
    assertTrue(asked(b, "TARGET").get(0).contains("[choose 0..3]"), b.text());
    resolve(b);
    assertEquals(17, b.them.getLife());
    b = holding("Rolling Thunder", 2);
    b.theirs("Colossal Dreadmaw");
    cast(b, "cast Rolling Thunder", "0");
    resolve(b);
    assertEquals(List.of(), asked(b, "TARGET"), b.text());
    assertEquals(1, b.you.getCardsIn(ZoneType.Graveyard).size(), b.text());
    assertEquals(20, b.them.getLife());
    // Nine targets cannot each get one of 8 damage.
    b = holding("Meteor Swarm", 12);
    for (int i = 0; i < 9; i++) b.theirs("Colossal Dreadmaw");
    cast(b, "cast Meteor Swarm", "9");
    assertTrue(b.game.getStack().isEmpty(), b.text());
    assertEquals(1, b.you.getCardsIn(ZoneType.Hand).size(), b.text());
    assertEquals(List.of(), asked(b, "TARGET"), b.text());
  }

  @Test
  void triggersAndCountersToo() {
    Board titan = new Board();
    Card dreadmaw = titan.theirs("Colossal Dreadmaw");
    titan.enters("Inferno Titan");
    titan.ask(p -> titan.stackTriggers(), "Dreadmaw;Them", "2");
    resolve(titan);
    assertTrue(asked(titan, "SHARE").get(0).startsWith("SHARE for Inferno Titan: damage to "));
    assertEquals(2, dreadmaw.getDamage(), titan.text());
    assertEquals(19, titan.them.getLife());

    Board forger = new Board();
    Card bears = forger.yours("Grizzly Bears"), giant = forger.yours("Hill Giant");
    forger.enters("Wurmskin Forger");
    forger.ask(p -> forger.stackTriggers(), "Grizzly;Hill", "2");
    resolve(forger);
    assertTrue(asked(forger, "SHARE").get(0).startsWith("SHARE for Wurmskin Forger: counters to "));
    assertEquals(List.of(2, 1), List.of(counters(bears), counters(giant)), forger.text());

    // The kicked part has targets of its own.
    Board fire = holding("Fight with Fire", 9);
    Card big = fire.theirs("Colossal Dreadmaw");
    cast(fire, "{7}{R}{R}", "Dreadmaw;Them", "4");
    resolve(fire);
    assertTrue(
        asked(fire, "SHARE")
            .get(0)
            .endsWith(", 10 left  [choose 1] | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9"),
        fire.text());
    assertEquals(4, big.getDamage(), fire.text());
    assertEquals(14, fire.them.getLife());

    Board remedy = new Board();
    for (int i = 0; i < 2; i++) remedy.yours("Plains");
    remedy.inHand("Remedy");
    remedy.yours("Grizzly Bears");
    cast(remedy, "cast Remedy", "Grizzly;You", "3");
    resolve(remedy);
    assertTrue(asked(remedy, "SHARE").get(0).startsWith("SHARE for Remedy: prevention to "));
  }

  @Test
  void aWrongShareIsAskedAgain() throws Exception {
    Board b = holding("Arc Lightning", 3);
    Card dreadmaw = b.theirs("Colossal Dreadmaw");
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "cast Arc Lightning").get(0);
    b.talk(p -> p.playChosenSpellAbility(sa), "Dreadmaw;Them", "3", "#2", "none", "1;2", "2");
    resolve(b);
    assertEquals(5, asked(b, "SHARE").size(), b.text());
    assertEquals(4, b.text().lines().filter(l -> l.startsWith("!! ")).count(), b.text());
    assertEquals(2, dreadmaw.getDamage(), b.text());
    assertEquals(19, b.them.getLife());
  }
}
