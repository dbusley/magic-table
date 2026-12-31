// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import forge.deck.Deck;
import forge.deck.DeckSection;
import forge.game.card.Card;
import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.TreeMap;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class DuelTest {
  @TempDir Path temp;

  @BeforeAll
  static void cards() {
    new Board();
  }

  private String deck(String text) throws IOException {
    return Files.writeString(temp.resolve("my.txt"), text).toString();
  }

  @Test
  void unknownCardIsRefused() throws Exception {
    // Of two, the first is named.
    String two = deck("4 Shock\n4 Lightnig Strike\n4 Serra Angle\n");
    assertEquals(
        "my.txt: there is no card \"Lightnig Strike\"",
        assertThrows(Duel.Refused.class, () -> Duel.load(two)).getMessage());
    // Other letters and one half of a split card are fine.
    Deck d = Duel.load(deck("4 lightning STRIKE\n2 Fire\n3 Ice\n20 Mountain\n"));
    assertEquals(29, d.getMain().countAll());
  }

  @Test
  void everyDeckLoads() throws Exception {
    int decks = 0;
    try (DirectoryStream<Path> all = Files.newDirectoryStream(Path.of("decks"), "*.txt")) {
      for (Path file : all) {
        Map<String, Integer> lines = new TreeMap<>(), cards = new TreeMap<>();
        for (String line : Files.readAllLines(file))
          if (!line.isBlank()) {
            String[] words = line.strip().split(" ", 2);
            lines.merge(words[1], Integer.parseInt(words[0]), Integer::sum);
          }
        Deck d = Duel.load(file.toString());
        for (var card : d.getMain())
          cards.merge(card.getKey().getName(), card.getValue(), Integer::sum);
        assertEquals(lines, cards, file.toString());
        assertNull(d.get(DeckSection.Sideboard), file.toString());
        decks++;
      }
    }
    assertTrue(decks > 0);
  }

  private String refusal(String text) throws IOException {
    String file = deck(text);
    return assertThrows(Duel.Refused.class, () -> Duel.load(file), text).getMessage();
  }

  @Test
  void arenaDeckLoads() throws Exception {
    Deck d =
        Duel.load(
            deck(
                "\uFEFFAbout\r\n"
                    + "Name Burn\r\n\r\n"
                    + "Companion\r\n"
                    + "1 Lurrus of the Dream-Den (IKO) 226\r\n"
                    + "\r\n"
                    + "Deck\r\n"
                    + "4 Lightning Strike (DMU) 137\r\n"
                    + "20x Mountain\r\n"
                    + "2 Bonecrusher Giant // Stomp\r\n\r\n"
                    + "Sideboard\r\n"
                    + "2 Shock\r\n"));
    assertEquals("my", d.getName());
    assertEquals(26, d.getMain().countAll());
    assertEquals(4, d.getMain().countByName("Lightning Strike"));
    assertEquals(2, d.getMain().countByName("Bonecrusher Giant"));
    // Nothing but the deck is in the game.
    for (var section : d) assertEquals(DeckSection.Main, section.getKey());

    assertEquals("my.txt: line 3 is not understood: Lands", refusal("Deck\n4 Shock\nLands\n"));
    // The first problem is the refusal.
    assertEquals(
        "my.txt: there is no card \"Nope\"", refusal("4 Nope (M19) 5\nLands\nCommander\n"));
    String commander = "my.txt has a commander. It needs the format brawl or commander.";
    assertEquals(commander, refusal("Commander\n1 Nope\n"));
    assertEquals(commander, refusal("4 Shock\n\uFEFFCommander\n"));
    assertEquals(commander, refusal("\uFEFF\uFEFFCommander\n"));
    assertEquals(
        "my.txt: line 1 is not understood: \uFEFF4 Shock", refusal("\uFEFF\uFEFF4 Shock\n"));
    Files.write(temp.resolve("my.txt"), new byte[] {'4', ' ', (byte) 0xff, '\n'});
    String file = temp.resolve("my.txt").toString();
    assertEquals(
        "my.txt is not a text file in UTF-8.",
        assertThrows(Duel.Refused.class, () -> Duel.load(file)).getMessage());
    String none = temp.resolve("none.txt").toString();
    assertEquals(
        "none.txt cannot be read.",
        assertThrows(Duel.Refused.class, () -> Duel.load(none)).getMessage());
    // Size and copies are not checked here.
    assertEquals(9, Duel.load(deck("9 Shock\n")).getMain().countAll());
  }

  /** As SeatViewTest's board, but for whoever watches: it attacks, or blocks. */
  private static String pictures(String hidden, int thrownAway, boolean attacks) {
    Board b = new Board();
    Card aura = b.yours("Pacifism"), bears = b.yours("Grizzly Bears");
    for (int i = 0; i < thrownAway; i++) b.nowhere(b.them, "Island");
    Card down = b.faceDown(b.theirs(hidden));
    aura.attachToEntity(down, null);
    if (attacks) b.theyAttack(down).addBlocker(down, bears);
    else b.youAttackWith(bears).addBlocker(bears, down);
    return Duel.spectate(b.game);
  }

  @Test
  void picturesOfAFaceDownCard() {
    for (boolean attacks : new boolean[] {true, false}) {
      String one = pictures("Grizzly Bears", 0, attacks);
      assertEquals(one, pictures("Serra Angel", 3, attacks));
      assertTrue(one.contains("{\"i\":1000001,"), one);
      assertTrue(one.contains("\"on\":1000001"), one);
      assertTrue(one.contains(attacks ? "\"b\":[1000001]" : "\"a\":"), one);
    }
  }

  @Test
  void seedComesFromTheProperty() throws InterruptedException {
    String before = System.getProperty("seed");
    try {
      System.clearProperty("seed");
      long first = Duel.seed();
      Thread.sleep(2);
      assertNotEquals(first, Duel.seed());
      System.setProperty("seed", "7");
      assertEquals(7, Duel.seed());
      // A seed is a long.
      System.setProperty("seed", "7000000000");
      assertEquals(7_000_000_000L, Duel.seed());
      System.setProperty("seed", "x");
      assertThrows(NumberFormatException.class, Duel::seed);
    } finally {
      if (before == null) System.clearProperty("seed");
      else System.setProperty("seed", before);
    }
  }
}
