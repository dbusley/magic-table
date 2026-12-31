// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.map;
import static com.dnabusleyllc.magictable.SeatText.str;
import static org.junit.jupiter.api.Assertions.*;

import forge.deck.Deck;
import forge.deck.DeckSection;
import forge.game.card.Card;
import forge.game.zone.ZoneType;
import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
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

  // Spec 085, AC-19

  @Test
  void aCardOutOfPlayIsAsPrinted() {
    String bears = "Grizzly Bears", split = "Fire // Ice";
    Board with = changed(bears);
    Board without = changed("Gray Ogre");
    // The effects work: your cards in hand are Goblins and white, and theirs are not.
    for (var card : with.you.getCardsIn(ZoneType.Hand)) {
      assertTrue(card.getColor().hasWhite(), card.getName());
    }
    assertTrue(card(with, bears).getType().hasSubtype("Goblin"));
    Map<String, Object> text = text(with, bears);
    assertEquals("Creature - Bear", text.get("type"));
    assertEquals("G", text.get("col"));
    assertEquals(text(without, bears), text);
    // A card with two names has no face of its own: its own rules say what is printed.
    Map<String, Object> two = text(with, split);
    assertEquals("Instant", two.get("type"));
    assertEquals("UR", two.get("col"));
    assertTrue(str(two, "text").contains("Draw a card"), two.toString());

    // A graveyard and exile are out of play too.
    for (ZoneType zone : List.of(ZoneType.Graveyard, ZoneType.Exile)) {
      Board b = new Board();
      b.yours("Arcane Adaptation").setChosenType("Goblin");
      b.yours("Celestial Dawn");
      var giant =
          zone == ZoneType.Exile ? b.yourExile("Hill Giant") : b.yourGraveyard("Hill Giant");
      var both = zone == ZoneType.Exile ? b.yourExile(split) : b.yourGraveyard(split);
      b.game.getAction().checkStaticAbilities();
      assertTrue(giant.getType().hasSubtype("Goblin"), zone.toString());
      assertTrue(both.getColor().hasWhite(), zone.toString());
      assertEquals("Creature - Giant", text(b, "Hill Giant").get("type"), zone.toString());
      assertEquals("R", text(b, "Hill Giant").get("col"), zone.toString());
      assertEquals("UR", text(b, split).get("col"), zone.toString());
    }

    // In play they are as they are now, also when a card of that name in a hand comes first.
    with.yours(bears);
    Map<String, Object> played = text(with, bears);
    assertTrue(str(played, "type").contains("Goblin"), played.toString());
    assertEquals("W", played.get("col"));

    // Also when the permanent is the second player's and the card in hand the first one's.
    Board b = new Board();
    b.theirs("Arcane Adaptation").setChosenType("Goblin");
    b.theirs("Celestial Dawn");
    b.inHand(bears);
    b.theirs(bears);
    b.game.getAction().checkStaticAbilities();
    Map<String, Object> other = text(b, bears);
    assertTrue(str(other, "type").contains("Goblin"), other.toString());
    assertEquals("W", other.get("col"));
  }

  /**
   * Your cards are Goblins and white wherever they are. In both hands is a Grizzly Bears, and in
   * yours, which a picture has first, `yours` stands for it.
   */
  private static Board changed(String yours) {
    Board b = new Board();
    b.yours("Arcane Adaptation").setChosenType("Goblin");
    b.yours("Celestial Dawn");
    b.inHand(yours);
    b.inHand("Fire // Ice");
    b.theirHand("Grizzly Bears");
    b.game.getAction().checkStaticAbilities();
    return b;
  }

  private static forge.game.card.Card card(Board b, String name) {
    return b.you.getCardsIn(ZoneType.Hand).stream()
        .filter(c -> c.getName().equals(name))
        .findFirst()
        .orElseThrow();
  }

  /** What the picture says of this name. */
  private static Map<String, Object> text(Board b, String name) {
    return map(map(map(Json.read(Duel.spectate(b.game))).get("cards")).get(name));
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

  /** A face-down card in play and in exile, on each side. */
  private static String facedDown(String hidden, int thrownAway) {
    Board b = new Board();
    for (int i = 0; i < thrownAway; i++) b.nowhere(b.them, "Island");
    b.faceDown(b.yours(hidden));
    b.faceDown(b.theirs(hidden));
    b.faceDown(b.yourExile(hidden));
    b.faceDown(b.theirExile(hidden));
    return Duel.spectate(b.game);
  }

  /** Face-down cards in exile and none in play, so that exile gives their text. */
  private static String facedDownInExile(int thrownAway, String... hidden) {
    Board b = new Board();
    for (int i = 0; i < thrownAway; i++) b.nowhere(b.them, "Island");
    b.faceDown(b.yourExile(hidden[0]));
    for (String name : hidden) b.faceDown(b.theirExile(name));
    return Duel.spectate(b.game);
  }

  @Test
  void aFaceDownCardOnlyInExileSaysNothingInThePicture() {
    String one = facedDownInExile(0, "Grizzly Bears", "Hill Giant");
    assertEquals(one, facedDownInExile(3, "Serra Angel", "Fire // Ice"));
    assertEquals(one, facedDownInExile(3, "Fire // Ice", "Sheoldred, the Apocalypse"));
  }

  // A player's pictures, a friend's and the onlooker's are cut from this one.
  @Test
  void aFaceDownCardInPlayOrExileSaysNothingInThePicture() {
    String one = facedDown("Grizzly Bears", 0);
    for (String other : new String[] {"Serra Angel", "Fire // Ice", "Sheoldred, the Apocalypse"})
      assertEquals(one, facedDown(other, 3), other);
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
