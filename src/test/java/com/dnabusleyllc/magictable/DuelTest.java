// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import org.junit.jupiter.api.Test;

class DuelTest {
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
