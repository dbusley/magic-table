// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import forge.card.mana.ManaAtom;
import forge.game.card.Card;
import forge.game.player.Player;
import forge.game.spellability.SpellAbility;
import forge.game.zone.ZoneType;
import java.util.*;
import java.util.regex.MatchResult;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** Mana abilities that choose something first and make their mana in a sub-ability. */
@Timeout(20)
class ManaAbilityTest {
  /** A board with two Mountains and this card, which makes its mana after a choice. */
  private static Board with(boolean person, String name) {
    Board b = new Board(person);
    b.yours("Mountain");
    b.yours("Mountain");
    b.yours(name);
    return b;
  }

  /** The menu's lines that tap this card. */
  private static List<String> taps(Board b, String name) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "mana", "pass");
    return Pattern.compile("tap " + Pattern.quote(name) + " for \\w+")
        .matcher(b.text())
        .results()
        .map(MatchResult::group)
        .toList();
  }

  private static void tap(Board b, String line, String... answers) {
    // The menu is only asked for with something to do.
    if (b.you.getCardsIn(ZoneType.Hand).isEmpty()) b.inHand("Mountain");
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), line).get(0);
    b.ask(p -> p.playChosenSpellAbility(sa), answers);
  }

  private static int pool(Player p, int color) {
    return p.getManaPool().getAmountOfColor((byte) color);
  }

  private static List<String> lines(String name, String... colors) {
    return Arrays.stream(colors).map(c -> "tap " + name + " for " + c).toList();
  }

  @Test
  void theMenuIsBuiltWithEachOfThem() {
    for (String name :
        new String[] {"Nykthos, Shrine to Nyx", "Victory Chimes", "Nyx Lotus", "Rhystic Cave"}) {
      Board b = new Board();
      b.yours(name);
      b.inHand("Mountain");
      b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    }
  }

  @Test
  void theyAreOfferedLikeOtherMana() {
    String[] all = {"W", "U", "B", "R", "G"};
    for (String name :
        new String[] {
          "Nyx Lotus",
          "Rhystic Cave",
          "Spectral Searchlight",
          "Empowered Autogenerator",
          "Foraging Wickermaw"
        }) {
      Board b = with(false, name);
      b.inHand("Mountain");
      assertEquals(lines(name, all), taps(b, name), b.text());
    }
    Board chimes = with(false, "Victory Chimes");
    chimes.inHand("Mountain");
    assertEquals(lines("Victory Chimes", "C"), taps(chimes, "Victory Chimes"));
    Board valley = with(false, "Valleymaker");
    valley.yours("Forest");
    valley.inHand("Mountain");
    assertTrue(taps(valley, "Valleymaker").contains("tap Valleymaker for G"), valley.text());
  }

  @Test
  void notOfferedWhenItsManaCannotBePaid() {
    Board b = new Board();
    b.yours("Mountain");
    b.yours("Nykthos, Shrine to Nyx");
    b.inHand("Mountain");
    assertEquals(lines("Nykthos, Shrine to Nyx", "C"), taps(b, "Nykthos, Shrine to Nyx"));
  }

  @Test
  void revealingAndChanceAreNotOffered() {
    for (String name :
        new String[] {
          "Metalworker",
          "Rosheen, Roaring Prophet",
          "Sacellum Godspeaker",
          "Mana Screw",
          "Jack-in-the-Mox"
        }) {
      Board b = with(false, name);
      b.inHand("Mountain");
      assertEquals(List.of(), taps(b, name), b.text());
    }
  }

  /** Devotion of three to red, and more green cards than red ones, which Forge would choose. */
  private static void nykthos(boolean person) {
    Board b = with(person, "Nykthos, Shrine to Nyx");
    b.yours("Goblin Chainwhirler");
    b.yours("Grizzly Bears");
    b.yours("Llanowar Elves");
    tap(b, "tap Nykthos, Shrine to Nyx for R");
    assertEquals(3, pool(b.you, ManaAtom.RED), b.text());
    assertEquals(3, b.you.getManaPool().totalMana(), b.text());
  }

  @Test
  void nykthosForAPilot() {
    nykthos(false);
  }

  @Test
  void nykthosForAPerson() {
    nykthos(true);
  }

  @Test
  void theColorTappedForIsMade() {
    Board lotus = with(false, "Nyx Lotus");
    lotus.yours("Goblin Chainwhirler");
    lotus.yours("Nyx Lotus").setTapped(true);
    tap(lotus, "tap Nyx Lotus for R");
    assertEquals(3, pool(lotus.you, ManaAtom.RED), lotus.text());

    Board counter = with(true, "Empowered Autogenerator");
    tap(counter, "tap Empowered Autogenerator for U");
    assertEquals(1, pool(counter.you, ManaAtom.BLUE), counter.text());

    Board wicker = with(true, "Foraging Wickermaw");
    tap(wicker, "tap Foraging Wickermaw for B");
    assertEquals(1, pool(wicker.you, ManaAtom.BLACK), wicker.text());
  }

  @Test
  void theChosenPlayerGetsTheMana() {
    for (boolean person : new boolean[] {false, true}) {
      Board mine = with(person, "Victory Chimes");
      tap(mine, "tap Victory Chimes for C", "You");
      assertEquals(1, pool(mine.you, ManaAtom.COLORLESS), mine.text());
      assertTrue(mine.text().contains("? Victory Chimes: Choose a player"), mine.text());

      Board theirs = with(person, "Victory Chimes");
      tap(theirs, "tap Victory Chimes for C", "Them");
      assertEquals(1, pool(theirs.them, ManaAtom.COLORLESS), theirs.text());
      assertEquals(0, theirs.you.getManaPool().totalMana(), theirs.text());
    }
    Board light = with(true, "Spectral Searchlight");
    tap(light, "tap Spectral Searchlight for G", "You");
    assertEquals(1, pool(light.you, ManaAtom.GREEN), light.text());

    Board given = with(true, "Spectral Searchlight");
    tap(given, "tap Spectral Searchlight for G", "Them");
    assertEquals(1, given.them.getManaPool().totalMana(), given.text());

    Board valley = with(false, "Valleymaker");
    valley.yours("Forest");
    tap(valley, "tap Valleymaker for G", "You");
    assertEquals(3, pool(valley.you, ManaAtom.GREEN), valley.text());
  }

  @Test
  void rhysticCaveAsksForTheOne() {
    Board b = with(true, "Rhystic Cave");
    tap(b, "tap Rhystic Cave for U", "no");
    assertTrue(b.text().contains("Pay {1} for Rhystic Cave"), b.text());
    assertEquals(1, pool(b.you, ManaAtom.BLUE), b.text());
  }

  /** Casts the spell, which pays by itself. No question but the targets has an answer ready. */
  private static void castByItself(Board b, String spell, String... answers) {
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "cast " + spell).get(0);
    b.ask(p -> p.playChosenSpellAbility(sa), answers);
    assertEquals(spell, b.game.getStack().peekAbility().getHostCard().getName(), b.text());
    assertFalse(b.text().contains("Choose a player"), b.text());
  }

  @Test
  void payingByItselfUsesThem() {
    // Three red mana from two lands: only Nykthos's devotion gets there.
    Board shrine = new Board(true);
    shrine.yours("Mountain");
    shrine.yours("Mountain");
    shrine.yours("Nykthos, Shrine to Nyx");
    shrine.yours("Goblin Chainwhirler");
    shrine.inHand("Goblin Chainwhirler");
    castByItself(shrine, "Goblin Chainwhirler");

    Board chimes = new Board(true);
    chimes.yours("Victory Chimes");
    chimes.inHand("Mind Stone");
    chimes.yours("Mountain");
    castByItself(chimes, "Mind Stone");

    Board lotus = new Board(true);
    lotus.yours("Nyx Lotus");
    lotus.yours("Goblin Chainwhirler");
    lotus.inHand("Goblin Chainwhirler");
    castByItself(lotus, "Goblin Chainwhirler");
  }

  @Test
  void payingAfterATapOfItsOwnDoesNotAsk() {
    Board b = new Board(true);
    var chimes = b.yours("Victory Chimes");
    tap(b, "tap Victory Chimes for C", "You");
    b.you.getManaPool().clearPool(false);
    chimes.setTapped(false);
    b.yours("Mountain");
    b.inHand("Mind Stone");
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "cast Mind Stone").get(0);
    int asked = b.text().split("Choose a player", -1).length;
    b.ask(p -> p.playChosenSpellAbility(sa));
    assertEquals("Mind Stone", b.game.getStack().peekAbility().getHostCard().getName(), b.text());
    assertEquals(asked, b.text().split("Choose a player", -1).length, b.text());
  }

  @Test
  void anOpponentWhoIsChosenPicksTheirOwnColor() {
    Board b = with(true, "Spectral Searchlight");
    tap(b, "tap Spectral Searchlight for G", "Them");
    assertEquals(1, b.them.getManaPool().totalMana(), b.text());
    // Forge picks for this opponent, and with these cards it does not pick green.
    assertEquals(
        0, pool(b.them, ManaAtom.GREEN), "the line's color was forced on them\n" + b.text());
  }

  @Test
  void otherManaWithACostIsOfferedAsBefore() {
    Board b = new Board(true);
    b.yours("Izzet Signet");
    b.ask(p -> p.chooseSpellAbilityToPlay(), "mana", "pass");
    assertTrue(b.text().contains("tap Izzet Signet for U R"), "no Signet line\n" + b.text());
  }

  @Test
  void aPlayerIsStillAskedForOutsideManaAbilities() {
    Board b = new Board(true);
    Card doll = b.ask(p -> b.enters("Stuffy Doll"), "Them");
    assertEquals(b.them, doll.getChosenPlayer(), b.text());
    assertEquals(2, b.text().split("Choose a player", -1).length, "not asked once\n" + b.text());
  }
}
