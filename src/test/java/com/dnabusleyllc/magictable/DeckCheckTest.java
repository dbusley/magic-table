// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import com.dnabusleyllc.magictable.DeckCheck.Entry;
import com.dnabusleyllc.magictable.DeckCheck.Problem;
import com.dnabusleyllc.magictable.DeckCheck.Read;
import forge.game.GameType;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;

@Timeout(20)
class DeckCheckTest {
  private static final String DANITHA = "Danitha Capashen, Paragon";

  /** The example of the spec without its commander. */
  private static final String BURN =
      """
      About
      Name Burn

      Companion
      1 Lurrus of the Dream-Den (IKO) 226

      Deck
      4 Lightning Strike (DMU) 137
      20 Mountain

      Sideboard
      2 Shock
      """;

  @TempDir Path temp;

  @BeforeAll
  static void cards() {
    new Board();
  }

  private static Read constructed(String text) {
    return DeckCheck.read(text, GameType.Constructed);
  }

  private static Entry entry(
      int line, String section, int count, String name, String printing, String card) {
    return new Entry(line, section, count, name, printing, card);
  }

  private static Entry plain(int line, String section, int count, String name) {
    return new Entry(line, section, count, name, "", name);
  }

  @Test
  void readsArenasFormat() {
    String lurrus = "Lurrus of the Dream-Den", strike = "Lightning Strike";
    List<Entry> all =
        List.of(
            entry(5, "Companion", 1, lurrus, "(IKO) 226", lurrus),
            entry(8, "Deck", 4, strike, "(DMU) 137", strike),
            plain(9, "Deck", 20, "Mountain"),
            plain(12, "Sideboard", 2, "Shock"));
    Read read = constructed(BURN);
    assertEquals("Burn", read.name());
    assertEquals(List.of(), read.problems());
    assertEquals(all, read.entries());
    // A byte order mark, Windows line ends and spaces around the lines.
    String windows = "\uFEFF  " + BURN.replace("\n", "  \r\n\t ");
    assertEquals(read, constructed(windows));
    // Before the first heading is the deck. A set may come without a number.
    Read other = constructed("4x Shock (M19)\n  2 Mountain  \n");
    assertEquals(
        List.of(entry(1, "Deck", 4, "Shock", "(M19)", "Shock"), plain(2, "Deck", 2, "Mountain")),
        other.entries());
    assertEquals("", other.name());
    assertEquals(List.of(), other.problems());
  }

  private static Problem odd(int line, String text) {
    return new Problem(line, "is not understood: " + text);
  }

  private static Problem unknown(int line, String name) {
    return new Problem(line, "there is no card \"" + name + "\"");
  }

  @Test
  void reportsEveryLine() {
    Read read =
        constructed(
            "Commander\n1 Shock\nDeck\n4 Lightnig Strike\nLands\n4 Nope (M19) 5\nName x\ndeck\n"
                + "4X Shock\n99999 Plains\n4  Shock\n-1 Shock\n4\tShock\n\uFEFF4 Shock\n4 \n4x4\n");
    assertEquals(
        List.of(
            odd(1, "Commander"),
            unknown(4, "Lightnig Strike"),
            odd(5, "Lands"),
            unknown(6, "Nope"),
            odd(7, "Name x"),
            odd(8, "deck"),
            odd(9, "4X Shock"),
            odd(10, "99999 Plains"),
            unknown(11, " Shock"),
            odd(12, "-1 Shock"),
            odd(13, "4\tShock"),
            odd(14, "\uFEFF4 Shock"),
            odd(15, "4"),
            odd(16, "4x4")),
        read.problems());
    // What is under a refused heading is read all the same. An unknown card is not counted.
    assertEquals(List.of(plain(2, "Commander", 1, "Shock")), read.entries());

    for (GameType type : List.of(GameType.Brawl, GameType.Commander)) {
      Read with =
          DeckCheck.read(
              "Commander\n1 Shock\nAbout\nName x\nSideboard\n2 Shock\nCompanion\n1 Shock\n", type);
      assertEquals(List.of(odd(5, "Sideboard"), odd(7, "Companion")), with.problems());
      assertEquals("x", with.name());
      assertEquals(
          List.of("Commander", "Sideboard", "Companion"),
          with.entries().stream().map(Entry::section).toList());
    }
    // Outside About a line with Name names nothing.
    assertEquals("", read.name());
    // Only the spaces that a text file always had are cut off a line.
    assertEquals(
        List.of(odd(1, "4 Shock\u2028")),
        DeckCheck.read("4 Shock\u2028\n", GameType.Brawl).problems());
    // About lasts until a heading, and only there does Name count.
    Read about = constructed("About\n4 Shock\nwhatever\nName\nName  a b \nDeck\n4 Shock\n");
    assertEquals("a b", about.name());
    assertEquals(List.of(), about.problems());
    assertEquals(List.of(plain(7, "Deck", 4, "Shock")), about.entries());
  }

  @Test
  void findsNames() {
    for (String split : List.of("Fire // Ice", "Fire /// Ice", "Fire", "Ice"))
      assertEquals("Fire // Ice", DeckCheck.card(split), split);
    for (String adventure :
        List.of("Bonecrusher Giant // Stomp", "Bonecrusher Giant /// Stomp", "Bonecrusher Giant"))
      assertEquals("Bonecrusher Giant", DeckCheck.card(adventure), adventure);
    // The other slashes are tried before the first half, which here is another card too.
    assertEquals("Start // Fire", DeckCheck.card("Start /// Fire"));
    assertEquals("Lightning Strike", DeckCheck.card("lightning strike"));
    assertEquals("Séance", DeckCheck.card("Seance"));
    // A card and also the half of another is the card itself.
    assertEquals("Ancestral Recall", DeckCheck.card("Ancestral Recall"));
    // The part before the slashes is taken when the whole is not known.
    assertEquals("Shock", DeckCheck.card("Shock // Nope // Never"));
    for (String not :
        List.of("Lightnig Strike", "Lightning Strike+", "Sol Ring|C21", "Nope // Shock", "", "4"))
      assertNull(DeckCheck.card(not), not);
    // A second name that Forge knows, and of which it would make an empty card.
    String second = DeckCheck.card("Count Dracula");
    assertEquals("Sorin the Mirthless", second);
    var made = constructed("4 Count Dracula\n").deck("x").getMain().toFlatList().get(0);
    assertEquals(second, made.getName());
    assertTrue(made.getRules().getType().isPlaneswalker());
  }

  private static List<String> cardsOf(Read read) {
    return read.entries().stream()
        .map(e -> e.section() + ": " + e.count() + " " + e.name() + " " + e.printing() + e.card())
        .sorted()
        .toList();
  }

  private static void same(String text, GameType type) {
    Read read = DeckCheck.read(text, type);
    assertEquals(List.of(), read.problems(), text);
    Read again = DeckCheck.read(read.text(), type);
    assertEquals(List.of(), again.problems(), read.text());
    assertEquals(cardsOf(read), cardsOf(again));
    assertEquals(read.text(), again.text());
  }

  @Test
  void tidyTextIsTheSameDeck() throws IOException {
    Read read =
        constructed(
            "About\nName x\nSideboard\n2 Shock\nDeck\n4x Shock (M19) 5\nCompanion\n1 shock (zz9)\n"
                + "Commander\n1 Fire /// Ice\nDeck\n04 Shock\n  0 Mountain (A B) 1\n");
    assertEquals(List.of(odd(9, "Commander"), unknown(13, "Mountain (A B) 1")), read.problems());
    assertEquals(
        "Commander\n1 Fire /// Ice\n\nCompanion\n1 shock (zz9)\n\n"
            + "Deck\n4 Shock (M19) 5\n4 Shock\n\nSideboard\n2 Shock\n",
        read.text());
    assertEquals("Deck\n\nSideboard\n1 Shock\n", constructed("Sideboard\n1 Shock\n").text());
    assertEquals("Deck\n", constructed("").text());

    same(BURN, GameType.Constructed);
    same("4 lightning STRIKE (zzz) ★12\n3 seance\n", GameType.Constructed);
    int decks = 0;
    for (var folder :
        Map.of(
                "decks", GameType.Constructed,
                "decks/brawl", GameType.Brawl,
                "decks/commander", GameType.Commander)
            .entrySet())
      try (var all = Files.newDirectoryStream(Path.of(folder.getKey()), "*.txt")) {
        for (Path file : all) {
          same(Files.readString(file), folder.getValue());
          decks++;
        }
      }
    assertTrue(decks > 2);
  }

  private static List<Problem> check(String text, String format) {
    Read read =
        DeckCheck.read(
            text,
            format.equals("brawl")
                ? GameType.Brawl
                : format.equals("commander") ? GameType.Commander : GameType.Constructed);
    assertEquals(List.of(), read.problems());
    return DeckCheck.check(read, format);
  }

  private static List<Problem> whole(String text) {
    return List.of(new Problem(0, text));
  }

  @Test
  void deckRules() {
    assertEquals(whole("should have at least 60 cards"), check("59 Mountain\n", "any"));
    assertEquals(List.of(), check("60 Mountain\n", "any"));
    assertEquals(
        whole("must have a sideboard of 0 to 15 cards or no sideboard at all"),
        check("60 Mountain\nSideboard\n16 Mountain\n", "any"));
    assertEquals(List.of(), check("60 Mountain\nSideboard\n15 Mountain\n", "any"));
    String four = "4 Shock\n56 Mountain\n";
    assertEquals(
        List.of(new Problem(2, "5 copies of Shock, and 4 are allowed")),
        check(four + "Sideboard\n1 Shock\n", "standard"));
    // A companion is not part of the deck.
    assertEquals(List.of(), check(four + "Companion\n1 Shock\n", "any"));
    assertEquals(List.of(), check("20 Relentless Rats\n40 Swamp\n", "any"));
    Read read = constructed("60 Mountain\n");
    assertThrows(IllegalArgumentException.class, () -> DeckCheck.check(read, "vintage"));
    assertEquals(
        List.of("standard", "pioneer", "modern", "historic", "any", "brawl", "commander"),
        DeckCheck.FORMATS);
  }

  @Test
  void eachCardWithTooManyCopies() {
    Read read =
        constructed(
            "Deck\n4 Lightning Strike\n3 Hired Claw\n5 Shock\n20 Forest\n30 Relentless Rats\n"
                + "\nSideboard\n2 Hired Claw\n");
    // The lines are those of the tidy text, where the first copy of Hired Claw is the third.
    assertEquals(
        List.of(
            new Problem(3, "5 copies of Hired Claw, and 4 are allowed"),
            new Problem(4, "5 copies of Shock, and 4 are allowed")),
        DeckCheck.check(read, "any"));
    // Forge's other problem with the whole deck stays.
    assertEquals(
        List.of(
            new Problem(0, "should have at least 60 cards"),
            new Problem(2, "5 copies of Shock, and 4 are allowed")),
        DeckCheck.check(constructed("5 Shock\n"), "any"));
    // A deck of one copy each, and a card that allows seven.
    assertEquals(
        List.of(new Problem(6, "2 copies of Shock, and 1 is allowed")),
        DeckCheck.check(
                DeckCheck.read(
                    "Commander\n1 Torbran, Thane of Red Fell\n\nDeck\n50 Mountain\n2 Shock\n"
                        + "7 Seven Dwarves\n",
                    GameType.Brawl),
                "brawl")
            .stream()
            .filter(p -> p.text().contains("cop"))
            .toList());
  }

  @Test
  void legalCards() {
    String deck = "About\n\n4 Screaming Nemesis\n4 Lightning Bolt\n52 Mountain\n";
    Problem nemesis = new Problem(2, "Screaming Nemesis is banned in Standard");
    Problem bolt = new Problem(3, "Lightning Bolt is not legal in Standard");
    // About is not in the tidy text, so the lines are counted there.
    assertEquals(List.of(nemesis, bolt), check("Deck\n" + deck.substring(7), "standard"));
    assertEquals(List.of(), check(deck.substring(7), "any"));
    // No list allows this one, so none may be looked at.
    assertEquals(List.of(), check("4 Black Lotus\n56 Mountain\n", "any"));
    assertEquals(
        List.of(new Problem(5, "Screaming Nemesis is banned in Standard")),
        check("Sideboard\n1 Screaming Nemesis\nDeck\n60 Mountain\n", "standard"));
    // A companion is not looked at, and the lines below it still count.
    assertEquals(
        List.of(new Problem(8, "Screaming Nemesis is banned in Standard")),
        check(
            "Companion\n1 Lightning Bolt\nDeck\n60 Mountain\nSideboard\n1 Screaming Nemesis\n",
            "standard"));
    String old = "4 Lightning Bolt\n56 Mountain\n";
    assertEquals(
        List.of(new Problem(2, "Lightning Bolt is not legal in Pioneer")), check(old, "pioneer"));
    assertEquals(List.of(), check(old, "modern"));
    assertEquals(
        List.of(new Problem(2, "Black Lotus is not legal in Historic")),
        check("1 Black Lotus\n59 Mountain\n", "historic"));
    // Both kinds of problem at once.
    assertEquals(
        List.of(new Problem(0, "should have at least 60 cards"), new Problem(2, bolt.text())),
        check("1 Lightning Bolt\n", "standard"));
  }

  @Test
  void formatsWithACommander() throws IOException {
    String torbran = Files.readString(Path.of("decks/brawl/torbran.txt"));
    String danitha = Files.readString(Path.of("decks/commander/danitha.txt"));
    assertEquals(List.of(), check(torbran, "brawl"));
    assertEquals(List.of(), check(danitha, "commander"));

    String chalice = torbran.replace("38 Mountain", "37 Mountain\n1 Chalice of the Void");
    Read read = DeckCheck.read(chalice, GameType.Brawl);
    int at = read.text().lines().toList().indexOf("1 Chalice of the Void") + 1;
    assertEquals(
        List.of(new Problem(at, "Chalice of the Void is banned in Brawl")),
        check(chalice, "brawl"));
    String lotus = danitha.replace("37 Plains", "36 Plains\n1 Black Lotus");
    read = DeckCheck.read(lotus, GameType.Commander);
    at = read.text().lines().toList().indexOf("1 Black Lotus") + 1;
    assertEquals(
        List.of(new Problem(at, "Black Lotus is banned in Commander")), check(lotus, "commander"));
    // The commander is looked at too.
    assertEquals(
        List.of(
            new Problem(0, "has an illegal commander"),
            new Problem(2, "Black Lotus is banned in Commander")),
        check("Commander\n1 Black Lotus\nDeck\n99 Plains\n", "commander"));
    assertEquals(
        whole("should have at least 99 cards besides the commander"),
        check("Commander\n1 " + DANITHA + "\nDeck\n98 Plains\n", "commander"));
    assertEquals(
        whole(
            "contains one or more cards that do not match the commanders color identity:"
                + " Lightning Strike, Shock"),
        check(
            "Commander\n1 " + DANITHA + "\nDeck\n1 Shock\n1 Lightning Strike\n97 Plains\n",
            "commander"));
  }

  /** What the program said: its exit code, then stdout and stderr. */
  private record Said(int code, String out, String err) {}

  /** The program, started with this input. Its output goes to files in a folder of its own. */
  private record Started(Process process, Path dir, String in) {
    Said said() throws Exception {
      try {
        assertTrue(process.waitFor(15, TimeUnit.SECONDS), "still running: " + in);
      } finally {
        process.destroyForcibly();
      }
      return new Said(
          process.exitValue(),
          Files.readString(dir.resolve("out.txt")),
          Files.readString(dir.resolve("err.txt")));
    }
  }

  private Started program(String in, String res) throws Exception {
    Path dir = Files.createTempDirectory(temp, "p");
    Process p =
        new ProcessBuilder(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-Xmx512m",
                "-XX:TieredStopAtLevel=1",
                "-Dres=" + res,
                "-Dempty=" + System.getProperty("empty"),
                "-cp",
                System.getProperty("java.class.path"),
                DeckCheck.class.getName())
            .redirectOutput(dir.resolve("out.txt").toFile())
            .redirectError(dir.resolve("err.txt").toFile())
            .start();
    try (var to = p.getOutputStream()) {
      to.write(in.getBytes(StandardCharsets.UTF_8));
    }
    return new Started(p, dir, in);
  }

  /** What answers says to this input, which it must give up on for this reason, or not at all. */
  private static String answers(String in, String why) throws Exception {
    var out = new ByteArrayOutputStream();
    // What is not flushed does not arrive, and a caller may wait for it.
    var held = new BufferedOutputStream(out, 1 << 24);
    String start = in.substring(0, Math.min(40, in.length()));
    try {
      DeckCheck.answers(new StringReader(in), held);
      assertNull(why, start);
    } catch (DeckCheck.Unreadable e) {
      assertEquals(why, e.getMessage(), start);
    }
    return out.toString(StandardCharsets.UTF_8);
  }

  private static String answered(
      boolean usable,
      String name,
      String text,
      int deck,
      int side,
      int commander,
      String problems) {
    return "{\"usable\":"
        + usable
        + ",\"name\":\""
        + name
        + "\",\"text\":\""
        + text
        + "\",\"deck\":"
        + deck
        + ",\"sideboard\":"
        + side
        + ",\"commander\":"
        + commander
        + ",\"problems\":["
        + problems
        + "]}\n";
  }

  @Test
  @Timeout(40)
  void theProgram() throws Exception {
    String res = System.getProperty("res");
    Started good =
        program(
            "standard 3\nDeck\n4 Lightnig Strike\n56 Mountain\n"
                + "any 6\r\n\uFEFFAbout\r\nName \"Jötun\" \\ 𝔘\r\nDeck\r\n60 Mountain\r\n"
                + "Sideboard\r\n2 seance\r\n",
            res);
    Started number = program("modern x\n", res);
    // The answers before a line that it cannot read are given.
    Started format = program("any 1\n60 Mountain\nvintage 1\n4 Shock\n", res);

    Said two = good.said();
    assertEquals(0, two.code(), two.err());
    assertEquals(
        answered(
                false,
                "",
                "",
                56,
                0,
                0,
                "{\"line\":2,\"text\":\"there is no card \\\"Lightnig Strike\\\"\"}")
            + answered(
                true,
                "\\\"Jötun\\\" \\\\ 𝔘",
                "Deck\\n60 Mountain\\n\\nSideboard\\n2 seance\\n",
                60,
                2,
                0,
                ""),
        two.out());
    for (String line : two.out().split("\n")) map(Json.read(line));
    Said x = number.said(), vintage = format.said();
    assertEquals(1, x.code(), x.err());
    assertEquals("", x.out());
    assertTrue(x.err().contains("DeckCheck: this first line"), x.err());
    assertEquals(1, vintage.code(), vintage.err());
    assertEquals(1, vintage.out().lines().count(), vintage.out());

    // A deck with a commander, and one with no lines, which needs no end of line.
    List<String> lines =
        answers("commander 2\nCommander\n1 " + DANITHA + "\nmodern 0", null).lines().toList();
    assertEquals(2, lines.size(), lines.toString());
    assertEquals(1, num(map(Json.read(lines.get(0))), "commander"));
    assertEquals(
        answered(
            true,
            "",
            "Deck\\n",
            0,
            0,
            0,
            "{\"line\":0,\"text\":\"should have at least 60 cards\"}"),
        lines.get(1) + "\n");
    assertEquals("", answers("", null));

    String first = "this first line is not a format and a number of lines";
    for (String bad :
        List.of(
            "\n",
            "standard\n",
            "standard -1\n",
            "standard  1\nDeck\n",
            "standard 1 1\nDeck\n",
            "Standard 1\nDeck\n",
            "standard 999999999999\n")) assertEquals("", answers(bad, first), bad);
    String ended = "the input ended inside a deck", much = "the deck is too long";
    assertEquals("", answers("standard 999999\nDeck\n", ended));
    assertEquals("", answers("standard 2\nDeck\n", ended));
    assertEquals("", answers("standard 1\n" + "x".repeat(200_000) + "\n", much));
    assertEquals("", answers("x".repeat(200_000), much));
    assertEquals("", answers("standard 100000\n" + "4 Shock\n".repeat(100_000), much));
    // As much as there is room for is still read, and one more character is not.
    String most = "x".repeat(99_999);
    assertTrue(answers("any 1\n" + most + "\n", null).startsWith("{\"usable\":false"));
    assertEquals("", answers("any 1\n" + most + "x\n", much));
    assertEquals("", answers("any 2\n" + most + "\n\n", much));
  }

  /** A card data folder without one of the lists. */
  @Test
  @Timeout(30)
  void aMissingListEndsTheProgram() throws Exception {
    Path res = Path.of(System.getProperty("res")).toAbsolutePath();
    Path copy = Files.createDirectory(temp.resolve("res"));
    try (var all = Files.list(res)) {
      for (Path p : all.toList())
        if (!p.getFileName().toString().equals("formats"))
          Files.createSymbolicLink(copy.resolve(p.getFileName()), p);
    }
    Said without = program("any 1\n60 Mountain\n", copy.toString()).said();
    assertEquals(1, without.code(), without.err());
    assertEquals("", without.out());
    assertTrue(without.err().contains("DeckCheck: there is no list for"), without.err());
    // It writes no file.
    assertFalse(Files.exists(copy.resolve("formats")));

    for (String list : List.of("Sanctioned/Standard", "Sanctioned/Pioneer", "Sanctioned/Modern")) {
      Path to = copy.resolve("formats").resolve(list + ".txt");
      Files.createDirectories(to.getParent());
      Files.createSymbolicLink(to, res.resolve("formats").resolve(list + ".txt"));
    }
    without = program("any 1\n60 Mountain\n", copy.toString()).said();
    assertEquals(1, without.code(), without.err());
    assertTrue(without.err().contains("there is no list for historic"), without.err());
  }
}
