// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import forge.deck.Deck;
import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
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
        int cards = 0;
        for (String line : Files.readAllLines(file))
          if (!line.isBlank()) cards += Integer.parseInt(line.strip().split(" ")[0]);
        assertEquals(cards, Duel.load(file.toString()).getMain().countAll(), file.toString());
        decks++;
      }
    }
    assertTrue(decks > 0);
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
