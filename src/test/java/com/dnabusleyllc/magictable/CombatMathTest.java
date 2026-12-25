// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import forge.game.card.Card;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** Each board's answer is worked out by hand, and facts has to give the same. */
@Timeout(20)
class CombatMathTest {
  private static String attack(int total, int sure, int life) {
    return "  FACT Attacking with everything deals "
        + total
        + " if nothing blocks, and at least "
        + sure
        + " even against their best blocks. They have "
        + life
        + " life.";
  }

  private static String attacker(Card c, String pt, String blocks) {
    return "  FACT " + c.getName() + " " + pt + " id" + c.getId() + " attacking: " + blocks;
  }

  private static String hitBack(int n) {
    return "  FACT Their creatures on the board can hit back for up to "
        + n
        + " next turn. You have 20 life.";
  }

  private static String block(Card b, String pt, Card a, String apt, String result, int saves) {
    return "  FACT Your "
        + b.getName()
        + " "
        + pt
        + " id"
        + b.getId()
        + " blocking "
        + a.getName()
        + " "
        + apt
        + " id"
        + a.getId()
        + ": "
        + result
        + ", saves you "
        + saves;
  }

  private static boolean has(List<String> lines, String start) {
    return lines.stream().anyMatch(l -> l.startsWith(start));
  }

  @Test
  void oneBlockerStopsTheBiggestAttacker() {
    Board b = new Board();
    // The smaller one first, so the answer is right only if facts puts the biggest first.
    Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
    b.theirs("Grizzly Bears");
    assertEquals(
        List.of(
            attack(5, 2, 20),
            attacker(giant, "3/3", "blocked by Grizzly Bears 2/2: Grizzly Bears dies"),
            attacker(bears, "2/2", "blocked by Grizzly Bears 2/2: both die"),
            hitBack(2)),
        b.facts());
  }

  @Test
  void flyerWinsPastGroundBlocker() {
    Board b = new Board();
    Card drake = b.yours("Wind Drake");
    b.theirs("Hill Giant");
    b.theirLife(2);
    assertEquals(
        List.of(
            attack(2, 2, 2),
            "  FACT Attacking with everything WINS THE GAME unless they have a trick.",
            "  LETHAL id" + drake.getId(),
            attacker(drake, "2/2", "nothing they have can block it"),
            hitBack(3)),
        b.facts());

    Board alive = new Board();
    alive.yours("Wind Drake");
    alive.theirs("Hill Giant");
    alive.theirLife(3);
    List<String> lines = alive.facts();
    assertTrue(has(lines, attack(2, 2, 3)), lines.toString());
    assertFalse(has(lines, "  LETHAL"), lines.toString());
  }

  @Test
  void doubleStrikeCountsTwice() {
    Board b = new Board();
    Card ace = b.yours("Fencing Ace");
    assertEquals(
        List.of(attack(2, 2, 20), attacker(ace, "1/1", "nothing they have can block it")),
        b.facts());
  }

  @Test
  void firstStrikeKillsFirst() {
    Board b = new Board();
    Card knight = b.yours("Youthful Knight");
    b.theirs("Grizzly Bears");
    assertEquals(
        List.of(
            attack(2, 0, 20),
            attacker(knight, "2/1", "blocked by Grizzly Bears 2/2: Grizzly Bears dies"),
            hitBack(2)),
        b.facts());
  }

  @Test
  void deathtouchKillsAnything() {
    Board b = new Board();
    Card rats = b.yours("Typhoid Rats");
    b.theirs("Craw Wurm");
    assertEquals(
        List.of(
            attack(1, 0, 20),
            attacker(rats, "1/1", "blocked by Craw Wurm 6/4: both die"),
            hitBack(6)),
        b.facts());
  }

  @Test
  void indestructibleSurvives() {
    Board b = new Board();
    Card wurm = b.yours("Craw Wurm");
    b.theirs("Darksteel Myr");
    assertEquals(
        List.of(
            attack(6, 0, 20),
            attacker(wurm, "6/4", "blocked by Darksteel Myr 0/1: nothing dies")),
        b.facts());
  }

  @Test
  void damageWithoutABlock() {
    Board b = new Board();
    Card bears = b.yours("Grizzly Bears"), giant = b.theirs("Hill Giant");
    b.theyAttack(giant);
    assertEquals(
        List.of(
            "  FACT If you block nothing you take 3 and go to 17.",
            block(bears, "2/2", giant, "3/3", "Grizzly Bears dies", 3)),
        b.facts());

    Board low = new Board();
    low.yours("Grizzly Bears");
    Card killer = low.theirs("Hill Giant");
    low.yourLife(3);
    low.theyAttack(killer);
    assertEquals(
        "  FACT If you block nothing you take 3 and go to 0. THAT KILLS YOU, so you must block or"
            + " respond.",
        low.facts().get(0));
  }

  @Test
  void menaceNeedsTwoBlockers() {
    String open = "  FACT If you block nothing you take 3 and go to 17.";
    Board one = new Board();
    one.yours("Grizzly Bears");
    one.theyAttack(one.theirs("Boggart Brute"));
    assertEquals(List.of(open), one.facts());

    Board two = new Board();
    Card bears = two.yours("Grizzly Bears"), giant = two.yours("Hill Giant");
    Card brute = two.theirs("Boggart Brute");
    two.theyAttack(brute);
    assertEquals(
        List.of(
            open,
            block(bears, "2/2", brute, "3/2", "both die", 3),
            block(giant, "3/3", brute, "3/2", "both die", 3)),
        two.facts());
  }

  private static List<String> boltBoard(int theirLife) {
    Board b = new Board();
    b.yours("Goblin Piker");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirLife(theirLife);
    return b.factsWithSpells();
  }

  @Test
  void burnPlusAttackWins() {
    List<String> wins = boltBoard(5);
    assertTrue(has(wins, "  WINCAST cast Lightning Bolt "), wins.toString());
    assertTrue(
        wins.contains(
            "  FACT Lightning Bolt aimed at the opponent does 3 and your attack does at least 2."
                + " They have 5 life. THAT WINS THE GAME unless they have a trick."),
        wins.toString());

    List<String> notYet = boltBoard(6);
    assertTrue(has(notYet, attack(2, 2, 6)), notYet.toString());
    assertFalse(has(notYet, "  WINCAST"), notYet.toString());
  }
}
