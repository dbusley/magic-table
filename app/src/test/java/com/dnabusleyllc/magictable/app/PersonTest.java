// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.TableTest.alive;
import static com.dnabusleyllc.magictable.app.TableTest.game;
import static com.dnabusleyllc.magictable.app.TableTest.tell;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static com.dnabusleyllc.magictable.app.TableTest.untilFile;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.lang.reflect.Field;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.Execution;
import org.junit.jupiter.api.parallel.ExecutionMode;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

// Every test waits for a game, so they run side by side.
@Execution(ExecutionMode.CONCURRENT)
class PersonTest {
  static final String NO_SEAT = "You have no seat in a game that is on.";
  static final String GONE = "That question is no longer open.";
  static final String UNFIT = "That is not an answer to this question.";
  static final String LOST = "Ada: lost the table";
  static final String UNREADABLE =
      "Ada: the table cannot show its questions. Its archive may be older than the app.";

  // Views of a person's seat and pictures, from a saved game. The card texts are cut.
  static final String KEEP =
      """
      {"line":3,"you":{"name":"Ada","life":20,"library":53,"handSize":7},\
      "them":{"name":"Ben","life":20,"library":53,"handSize":7},"hand":[{"id":28,\
      "name":"Mountain","zone":"Hand","mine":true,"type":"Basic Land - Mountain",\
      "land":true},{"id":7,"name":"Emberheart Challenger","zone":"Hand","mine":true,\
      "type":"Creature - Mouse Warrior","creature":true,"power":2,"toughness":2}],\
      "question":{"kind":"choose","title":"KEEP? (on the play) bottom 0","min":1,"max":1,\
      "choices":[{"id":"#0","kind":"text","label":"yes"},{"id":"#1","kind":"text",\
      "label":"no"}]},"cards":{"Mountain":{"type":"Basic Land - Mountain",\
      "text":"({T}: Add {R}.)","colors":"C"}}}\
      """;
  static final String PRIORITY =
      """
      {"line":50,"turn":1,"phase":"MAIN1","yourTurn":true,"you":{"name":"Ada","life":20,\
      "library":53,"handSize":5,"battlefield":[{"id":47,"name":"Rockface Village",\
      "zone":"Battlefield","mine":true,"type":"Land","land":true,"tapped":true},{"id":18,\
      "name":"Hired Claw","zone":"Battlefield","mine":true,\
      "type":"Creature - Lizard Mercenary","creature":true,"power":1,"toughness":2,\
      "sick":true}]},"them":{"name":"Ben","life":20,"library":53,"handSize":7},\
      "hand":[{"id":28,"name":"Mountain","zone":"Hand","mine":true,\
      "type":"Basic Land - Mountain","land":true},{"id":7,"name":"Emberheart Challenger",\
      "zone":"Hand","mine":true,"type":"Creature - Mouse Warrior","creature":true,\
      "power":2,"toughness":2}],"said":[{"kind":"log",\
      "text":"Add To Stack: Ada cast Hired Claw"}],"question":{"kind":"priority","min":1,\
      "max":1,"choices":[{"id":"pass","kind":"pass","label":"pass"},{"id":"next",\
      "kind":"next","label":"next"},{"id":"turn","kind":"turn","label":"turn"}]},\
      "cards":{"Mountain":{"type":"Basic Land - Mountain","text":"({T}: Add {R}.)",\
      "colors":"C"}}}\
      """;
  static final String ATTACK =
      """
      {"line":114,"turn":3,"phase":"COMBAT_DECLARE_ATTACKERS","yourTurn":true,\
      "you":{"name":"Ada","life":20,"library":52,"handSize":5,"battlefield":[{"id":47,\
      "name":"Rockface Village","zone":"Battlefield","mine":true,"type":"Land",\
      "land":true,"tapped":true},{"id":18,"name":"Hired Claw","zone":"Battlefield",\
      "mine":true,"type":"Creature - Lizard Mercenary","creature":true,"power":2,\
      "toughness":2,"keywords":["Haste"]},{"id":28,"name":"Mountain","zone":"Battlefield",\
      "mine":true,"type":"Basic Land - Mountain","land":true,"tapped":true}]},\
      "them":{"name":"Ben","life":20,"library":52,"handSize":6,"battlefield":[{"id":85,\
      "name":"Mountain","zone":"Battlefield","type":"Basic Land - Mountain","land":true,\
      "tapped":true},{"id":74,"name":"Fanatical Firebrand","zone":"Battlefield",\
      "type":"Creature - Goblin Pirate","creature":true,"power":1,"toughness":1,\
      "keywords":["Haste"]}]},"hand":[{"id":7,"name":"Emberheart Challenger",\
      "zone":"Hand","mine":true,"type":"Creature - Mouse Warrior","creature":true,\
      "power":2,"toughness":2},{"id":42,"name":"Nova Hellkite","zone":"Hand","mine":true,\
      "type":"Creature - Dragon","creature":true,"power":4,"toughness":5}],\
      "question":{"kind":"attack","title":"ATTACK with","max":1,"choices":[{"id":"#0",\
      "kind":"attack","label":"Hired Claw 2/2 [mine] id18 -> player","card":{"id":18,\
      "name":"Hired Claw","zone":"Battlefield","mine":true,\
      "type":"Creature - Lizard Mercenary","creature":true,"power":2,"toughness":2,\
      "keywords":["Haste"]}}]},"cards":{"Mountain":{"type":"Basic Land - Mountain",\
      "text":"({T}: Add {R}.)","colors":"C"}}}\
      """;
  static final String EARLY =
      """
      {"turn":4,"phase":"MAIN1","active":"Ben","players":[{"name":"Ada","life":20,\
      "lib":52,"hand":[{"i":7,"n":"Emberheart Challenger"},{"i":42,"n":"Nova Hellkite"},\
      {"i":3,"n":"Burst Lightning"},{"i":24,"n":"Mountain"},{"i":23,"n":"Mountain"}],\
      "gy":[{"i":18,"n":"Hired Claw"}],"ex":[],"bf":[{"i":47,"n":"Rockface Village","l":1,\
      "t":1},{"i":28,"n":"Mountain","l":1,"t":1}]},{"name":"Ben","life":17,"lib":51,\
      "hand":[{"i":75,"n":"Hired Claw"},{"i":111,"n":"Soulstone Sanctuary"},{"i":102,\
      "n":"Nova Hellkite"},{"i":103,"n":"Nova Hellkite"},{"i":101,"n":"Nova Hellkite"}],\
      "gy":[{"i":63,"n":"Burst Lightning"}],"ex":[],"bf":[{"i":85,"n":"Mountain","l":1,\
      "t":1},{"i":74,"n":"Fanatical Firebrand","pt":"1/1"},{"i":86,"n":"Mountain",\
      "l":1}]}],"stack":[],"nlog":75,\
      "log":["Add To Stack: Ben cast Burst Lightning targeting [Hired Claw (18)]",\
      "Damage: Burst Lightning (63) deals 2 damage to Hired Claw (18).",\
      "Resolve Stack: Burst Lightning (63) - Burst Lightning (63) deals 2 damage to Hired \
      Claw (18).","Zone Change: Hired Claw (18) was put into Graveyard from Battlefield."]\
      ,"at":13.8,"cards":{"Burst Lightning":{"cost":"{R}","type":"Instant",\
      "text":"Text of Burst Lightning","col":"R"},\
      "Emberheart Challenger":{"cost":"{1}{R}","type":"Creature - Mouse Warrior",\
      "text":"Text of Emberheart Challenger","col":"R"},\
      "Fanatical Firebrand":{"cost":"{R}","type":"Creature - Goblin Pirate",\
      "text":"Text of Fanatical Firebrand","col":"R"},"Hired Claw":{"cost":"{R}",\
      "type":"Creature - Lizard Mercenary","text":"Text of Hired Claw","col":"R"},\
      "Mountain":{"cost":"","type":"Basic Land - Mountain","text":"Text of Mountain",\
      "col":"C"},"Nova Hellkite":{"cost":"{3}{R}{R}","type":"Creature - Dragon",\
      "text":"Text of Nova Hellkite","col":"R"},"Rockface Village":{"cost":"",\
      "type":"Land","text":"Text of Rockface Village","col":"C"},\
      "Soulstone Sanctuary":{"cost":"","type":"Creature Land - (All)",\
      "text":"Text of Soulstone Sanctuary","col":"C"}}}\
      """;
  static final String LATE =
      """
      {"turn":6,"phase":"COMBAT_DECLARE_ATTACKERS","active":"Ben",\
      "players":[{"name":"Ada","life":19,"lib":51,"hand":[{"i":7,\
      "n":"Emberheart Challenger"},{"i":42,"n":"Nova Hellkite"},{"i":3,\
      "n":"Burst Lightning"},{"i":23,"n":"Mountain"},{"i":6,"n":"Chandra,\
       Torch of Defiance"}],"gy":[{"i":18,"n":"Hired Claw"}],"ex":[],"bf":[{"i":47,\
      "n":"Rockface Village","l":1},{"i":28,"n":"Mountain","l":1},{"i":24,"n":"Mountain",\
      "l":1}]},{"name":"Ben","life":17,"lib":50,"hand":[{"i":102,"n":"Nova Hellkite"},\
      {"i":103,"n":"Nova Hellkite"},{"i":101,"n":"Nova Hellkite"},{"i":90,\
      "n":"Mountain"}],"gy":[{"i":63,"n":"Burst Lightning"}],"ex":[],"bf":[{"i":85,\
      "n":"Mountain","l":1},{"i":74,"n":"Fanatical Firebrand","pt":"1/1","t":1,"a":"Ada"},\
      {"i":86,"n":"Mountain","l":1},{"i":75,"n":"Hired Claw","pt":"1/2","t":1,"a":"Ada"},\
      {"i":111,"n":"Soulstone Sanctuary","l":1}]}],"stack":[{"n":"Hired Claw","by":"Ben",\
      "d":"Whenever you attack with one or more Lizards,\
       Hired Claw deals 1 damage to target opponent. (Targeting: [[Ada]]) [Number Attacker\
      s: [Hired Claw (75)]]"}],"nlog":116,\
      "log":["Combat: Ben assigned Fanatical Firebrand (74) and Hired Claw (75) to attack \
      Ada.","Add To Stack: Ben triggered Hired Claw targeting [Ada]"],"at":21.3,\
      "cards":{"Burst Lightning":{"cost":"{R}","type":"Instant",\
      "text":"Text of Burst Lightning","col":"R"},"Chandra,\
       Torch of Defiance":{"cost":"{2}{R}{R}","type":"Legendary Planeswalker - Chandra",\
      "text":"Text of Chandra, Torch of Defiance","col":"R"},\
      "Emberheart Challenger":{"cost":"{1}{R}","type":"Creature - Mouse Warrior",\
      "text":"Text of Emberheart Challenger","col":"R"},\
      "Fanatical Firebrand":{"cost":"{R}","type":"Creature - Goblin Pirate",\
      "text":"Text of Fanatical Firebrand","col":"R"},"Hired Claw":{"cost":"{R}",\
      "type":"Creature - Lizard Mercenary","text":"Text of Hired Claw","col":"R"},\
      "Mountain":{"cost":"","type":"Basic Land - Mountain","text":"Text of Mountain",\
      "col":"C"},"Nova Hellkite":{"cost":"{3}{R}{R}","type":"Creature - Dragon",\
      "text":"Text of Nova Hellkite","col":"R"},"Rockface Village":{"cost":"",\
      "type":"Land","text":"Text of Rockface Village","col":"C"},\
      "Soulstone Sanctuary":{"cost":"","type":"Creature Land - (All)",\
      "text":"Text of Soulstone Sanctuary","col":"C"}}}\
      """;

  @TempDir Path temp;

  static ObjectNode object(String text) {
    return (ObjectNode) Games.JSON.readTree(text);
  }

  /** A stand-in that asks these, one after the other. */
  static Path asks(Path folder, String... views) throws IOException {
    TableTest.standIn(folder);
    tell(folder, "views", String.join("\n", views) + "\n");
    tell(folder, "pictures", EARLY + "\n" + LATE + "\n");
    return folder;
  }

  static Table table(Path folder, String ada, String ben) {
    return new Table(
        folder,
        1,
        new Table.Player("Ada", ada, "red"),
        new Table.Player("Ben", ben, "auras"),
        null);
  }

  /** A game that is being played. Closing it stops it. */
  record Game(Path folder, Table table, ExecutorService pool, Future<ObjectNode> playing)
      implements AutoCloseable {
    String id() {
      return table.shown("live", 0, 0).get("id").asString();
    }

    ObjectNode shown() {
      return table.shown("live", 0, 0, "Ada", 0);
    }

    JsonNode seat() {
      ObjectNode shown = shown();
      return shown == null ? Games.JSON.createObjectNode() : shown.path("seat");
    }

    JsonNode waitFor(int decision) throws InterruptedException {
      until("question " + decision, () -> seat().path("decision").asInt() == decision);
      return seat();
    }

    String answer(int decision, String answer) {
      return table.answer("Ada", id(), decision, answer);
    }

    ObjectNode end() throws Exception {
      return playing.get(30, TimeUnit.SECONDS);
    }

    @Override
    public void close() throws InterruptedException {
      table.stop();
      pool.shutdown();
      // The game writes its files, and the temporary folder is deleted next.
      assertTrue(pool.awaitTermination(30, TimeUnit.SECONDS), "the game did not end");
    }
  }

  static Game play(Path folder, String ada, String ben) {
    Table table = table(folder, ada, ben);
    ExecutorService pool = Executors.newCachedThreadPool();
    return new Game(folder, table, pool, pool.submit(() -> TableTest.play(table, folder)));
  }

  static Game play(Path folder) {
    return play(folder, "me", "ai");
  }

  static String answers(Path folder) throws IOException {
    Path file = folder.resolve("decks/answers");
    return Files.exists(file) ? Files.readString(file) : "";
  }

  private static List<Thread> seatThreads(String id) {
    return Thread.getAllStackTraces().keySet().stream()
        .filter(t -> t.getName().equals("seat Ada " + id))
        .toList();
  }

  /** At once: the game has waited for it. */
  private static void assertNoSeatThread(String id) {
    assertEquals(List.of(), seatThreads(id));
  }

  // Spec 088, AC-1
  @Test
  void theFirstHandCanBeRead() throws Exception {
    // The first picture of a game: nothing is on a battlefield, and Ben has not been asked yet.
    Path folder = asks(temp.resolve("game"));
    ObjectNode first = object(EARLY);
    for (JsonNode player : first.get("players")) {
      ((ObjectNode) player).putArray("bf");
    }
    tell(folder, "pictures", first + "\n");
    tell(folder, "views-Ada", KEEP + "\n");
    Files.delete(folder.resolve("decks/views"));
    try (Game game = play(folder, "me", "me")) {
      until("Ada's question and Ben's picture", () -> game.seat().path("decision").asInt() == 1);
      JsonNode theirs = game.table().shown("live", 0, 0, "Ben", 0);
      JsonNode hand = theirs.at("/frames/0/players/1/hand");
      assertFalse(hand.isEmpty(), theirs.toString());
      for (JsonNode card : hand) {
        String name = card.get("n").asString();
        JsonNode text = theirs.get("cards").path(name);
        JsonNode printed = first.get("cards").get(name);
        for (String field : List.of("cost", "type", "text", "col")) {
          assertEquals(printed.get(field), text.get(field), name + " " + field);
        }
      }
    }
  }

  @Test
  void playsAGame() throws Exception {
    ObjectNode kept = object(PRIORITY);
    kept.withArray("said")
        .addObject()
        .put("kind", "log")
        .put("text", "Zone Change: Duress (9) was put into Hand from Library.");
    kept.withArray("said").addObject().put("kind", "note").put("text", "a hint");
    kept.withArray("said").addObject().put("kind", "error").put("text", "illegal attack");
    Path folder = asks(temp.resolve("game"), KEEP, kept.toString(), ATTACK);
    try (Game game = play(folder)) {
      JsonNode seat = game.waitFor(1);
      assertEquals("Ada", seat.get("name").asString());
      assertEquals(object(KEEP), seat.get("view"));
      assertEquals("", seat.get("problem").asString());
      assertEquals("[]", seat.get("revealed").toString());
      assertEquals("", game.answer(1, "#0"));
      // The log line about a card that is hidden again is all that is missing.
      ObjectNode expected = kept.deepCopy();
      expected.withArray("said").remove(1);
      assertEquals(expected, game.waitFor(2).get("view"));
      assertEquals("", game.answer(2, "pass"));
      assertEquals(object(ATTACK), game.waitFor(3).get("view"));
      assertEquals("", game.answer(3, "none"));
      ObjectNode summary = game.end();
      assertEquals("Ada", summary.get("winner").asString());
      assertEquals("1 #0\n2 pass\n3 none\n", answers(folder));
      assertFalse(Files.exists(folder.resolve("decks/again")), "not asked after the game was over");
      assertFalse(alive(TableTest.pid(folder)));
      assertNoSeatThread(summary.get("folder").asString());
      String[] stdin = Files.readString(folder.resolve("decks/stdin")).split("\n");
      assertTrue(stdin[0].matches("Ada [0-9a-f]{16} .*red\\.txt"), stdin[0]);
      assertTrue(stdin[1].startsWith("Ben AI "), stdin[1]);
      assertTrue(stdin[2].matches("[0-9a-f]{16} 1"), stdin[2]);
      assertFalse(stdin[0].contains(stdin[2].split(" ")[0]), "the two keys differ");
      JsonNode replay = TableTest.replayOf(game(folder));
      assertEquals("[\"you\",\"Forge's AI\"]", replay.get("pilots").toString());
      assertEquals("[\"Ada\"]", replay.get("people").toString());
    }
  }

  private static JsonNode question(String view) {
    return object(view).get("question");
  }

  @Test
  void fitsTheQuestion() {
    JsonNode attack = question(ATTACK); // At most one, and none.
    JsonNode pass = question(PRIORITY); // Exactly one.
    JsonNode some =
        object(
            "{\"kind\":\"choose\",\"min\":2,\"max\":3,\"choices\":[{\"id\":\"#0\"},{\"id\":\"#1\"},"
                + "{\"id\":\"#2\"},{\"id\":\"#3\"}]}");
    JsonNode order =
        object(
            "{\"kind\":\"order\",\"min\":3,\"max\":3,\"choices\":[{\"id\":\"#0\"},{\"id\":\"#1\"},"
                + "{\"id\":\"#2\"}]}");
    JsonNode name = object("{\"kind\":\"name\",\"min\":1,\"max\":1}");
    assertTrue(Person.fits(attack, "#0"));
    assertTrue(Person.fits(attack, "none"));
    assertTrue(Person.fits(pass, "turn"));
    assertTrue(Person.fits(some, "#3;#0"));
    assertTrue(Person.fits(some, "#0;#1;#2"));
    assertTrue(Person.fits(order, "#2;#0;#1"));
    assertTrue(Person.fits(name, "Lightning Strike"));
    assertTrue(Person.fits(name, "x".repeat(200)));
    assertTrue(Person.fits(name, "\ud83d\ude00".repeat(200)));
    // Unknown.
    assertFalse(Person.fits(pass, "#0"));
    assertFalse(Person.fits(pass, "deck"));
    assertFalse(Person.fits(pass, "pass "));
    assertFalse(Person.fits(some, "#0;#9"));
    assertFalse(Person.fits(some, "#0;#1;"));
    // Twice.
    assertFalse(Person.fits(some, "#0;#0"));
    // Too few and too many.
    assertFalse(Person.fits(some, "#0"));
    assertFalse(Person.fits(some, "#0;#1;#2;#3"));
    assertFalse(Person.fits(attack, "#0;#0"));
    // none without min 0.
    assertFalse(Person.fits(pass, "none"));
    assertFalse(Person.fits(some, "none"));
    // One of an order is missing.
    assertFalse(Person.fits(order, "#2;#0"));
    // Spec 116: what stays on top follows `top`, for scry and surveil alone. The table says whether
    // the order is complete.
    for (String title : List.of("GRAVEYARD", "BOTTOM")) {
      JsonNode piles =
          object(
              "{\"question\":{\"kind\":\"choose\",\"title\":\"Put into "
                  + title
                  + " (rest stays on top)\",\"min\":0,\"max\":3,\"choices\":[{\"id\":\"#0\"},"
                  + "{\"id\":\"#1\"},{\"id\":\"#2\"}]}}")
              .get("question");
      for (String answer :
          List.of("none", "#2", "#2;top;#1;#0", "top;#1;#0;#2", "top;#1", "#2;top;#0")) {
        assertTrue(Person.fits(piles, answer), title + " " + answer);
      }
      // A card on both sides or twice, unknown, two `top`, `top` with nothing after it, and more
      // than there are.
      for (String answer :
          List.of(
              "#1;top;#1;#0",
              "top;#0;#0",
              "top;#0;#9",
              "#9;top;#0",
              "top;#0;top;#1",
              "top",
              "#0;top",
              "top;",
              "#0;top;#1;#2;#2")) {
        assertFalse(Person.fits(piles, answer), title + " " + answer);
      }
    }
    // For no other question.
    assertFalse(Person.fits(some, "top;#0;#1"));
    assertFalse(Person.fits(order, "top;#0;#1;#2"));
    assertFalse(Person.fits(attack, "top;#0"));
    // Names.
    assertFalse(Person.fits(name, "Lightning\nStrike"));
    assertFalse(Person.fits(name, "Lightning\rStrike"));
    assertFalse(Person.fits(name, "a\u0004"));
    assertFalse(Person.fits(name, "a\u007f"));
    assertFalse(Person.fits(name, "a\u0085b"));
    assertFalse(Person.fits(name, "a\u009f"));
    assertFalse(Person.fits(name, "x".repeat(201)));
    assertFalse(Person.fits(name, ""));
    // Empty, and nothing.
    assertFalse(Person.fits(attack, ""));
    assertFalse(Person.fits(pass, ""));
    assertFalse(Person.fits(pass, null));
    assertFalse(Person.fits(null, "pass"));
    assertFalse(Person.fits(object("{}").path("question"), "none"));
  }

  /** Spec 092: the page answers the question about the order itself, with the choices as they are. */
  @Test
  void theOrderAsItStandsIsAnAnswer() throws Exception {
    ObjectNode order = object(KEEP);
    ((ObjectNode) order.get("question"))
        .setAll(
            object(
                "{\"kind\":\"order\",\"title\":\"ORDER your triggers\",\"min\":3,\"max\":3,"
                    + "\"choices\":[{\"id\":\"#0\"},{\"id\":\"#1\"},{\"id\":\"#2\"}]}"));
    Path folder = asks(temp.resolve("as-it-stands"), order.toString(), KEEP);
    try (Game game = play(folder)) {
      game.waitFor(1);
      assertEquals("", game.answer(1, "#0;#1;#2"));
      game.waitFor(2);
      assertEquals("", game.answer(2, "#0"));
      game.end();
      assertEquals("1 #0;#1;#2\n2 #0\n", answers(folder));
    }
  }

  /** Spec 096: `Go back` is none, and the table takes it although a cost has a minimum. */
  @Test
  void aCostCanBeTakenBack() throws Exception {
    ObjectNode cost = object(KEEP);
    ((ObjectNode) cost.get("question")).put("title", "COST for Village Rites: Sacrifice a creature");
    Path folder = asks(temp.resolve("cost"), cost.toString(), cost.toString(), KEEP);
    try (Game game = play(folder)) {
      game.waitFor(1);
      for (String answer : new String[] {null, "", "#9", "#0;#1", "#0;none", "none;none", "None"}) {
        assertEquals(UNFIT, game.answer(1, answer), answer);
      }
      assertEquals("", game.answer(1, "none"));
      game.waitFor(2);
      assertEquals("", game.answer(2, "#1"), "and it can still be paid");
      game.waitFor(3);
      assertEquals(UNFIT, game.answer(3, "none"), "no cost");
      assertEquals("", game.answer(3, "#0"));
      game.end();
      assertEquals("1 none\n2 #1\n3 #0\n", answers(folder));
    }
    // The coach has no such answer.
    assertFalse(Person.fits(cost.get("question"), "none"));
  }

  /** Spec 114: none at the question of an extra cost takes the spell back. */
  @Test
  void anExtraCostIsTakenBack() throws Exception {
    ObjectNode yesOrNo = object(KEEP), number = object(KEEP), other = object(KEEP);
    ((ObjectNode) yesOrNo.get("question")).put("title", "EXTRA for Rob the Archives: Casualty 1");
    ((ObjectNode) number.get("question")).put("title", "EXTRA for Honour Guard: Squad {2}");
    ((ObjectNode) other.get("question")).put("title", "MODE for Extra for: ");
    Path folder =
        asks(temp.resolve("extra"), yesOrNo.toString(), number.toString(), other.toString());
    try (Game game = play(folder)) {
      for (int decision : new int[] {1, 2}) {
        game.waitFor(decision);
        assertEquals(UNFIT, game.answer(decision, "None"));
        assertEquals("", game.answer(decision, "none"));
      }
      game.waitFor(3);
      assertEquals(UNFIT, game.answer(3, "none"));
      assertEquals("", game.answer(3, "#0"));
      game.end();
      assertEquals("1 none\n2 none\n3 #0\n", answers(folder));
    }
    // The coach has no such answer.
    assertFalse(Person.fits(yesOrNo.get("question"), "none"));
  }

  @Test
  void refusesWrongRequests() throws Exception {
    Path folder = asks(temp.resolve("wrong"), KEEP, PRIORITY);
    try (Game game = play(folder)) {
      Table other = table(folder, "me", "ai");
      assertEquals(NO_SEAT, other.answer("Ada", "20260101-000000-1-1", 1, "#0"));
      assertEquals(NO_SEAT, other.concede("Ada", "20260101-000000-1-1"));
      assertEquals(NO_SEAT, other.answer("Ada", null, 1, "#0"));
      game.waitFor(1);
      String id = game.id();
      for (String[] who :
          new String[][] {
            {"Ben", id},
            {"Nobody", id},
            {"", id},
            {null, id},
            {"Ada", "20260101-000000-1-1"},
            {"Ada", "live"},
            {"Ada", ""}
          }) {
        String about = who[0] + " " + who[1];
        assertEquals(NO_SEAT, game.table().answer(who[0], who[1], 1, "#0"), about);
        assertEquals(NO_SEAT, game.table().concede(who[0], who[1]), about);
        // The seat comes first, then the number.
        assertEquals(NO_SEAT, game.table().answer(who[0], who[1], 7, "#9"), about);
      }
      for (int decision : new int[] {0, -1, 2, Integer.MAX_VALUE}) {
        assertEquals(GONE, game.answer(decision, "#0"), "" + decision);
        assertEquals(GONE, game.answer(decision, "#9"), "" + decision);
      }
      for (String answer : new String[] {null, "", "#9", "#0;#1", "none", "deck", "#0\n#1"}) {
        assertEquals(UNFIT, game.answer(1, answer), answer);
      }
      assertEquals("", answers(folder), "the table got nothing");
      // Twenty at the same moment.
      ExecutorService pool = Executors.newFixedThreadPool(20);
      try {
        CountDownLatch ready = new CountDownLatch(20);
        List<Callable<String>> all = new ArrayList<>();
        for (int i = 0; i < 20; i++) {
          all.add(
              () -> {
                ready.countDown();
                ready.await();
                return game.table().answer("Ada", id, 1, "#1");
              });
        }
        List<String> said = new ArrayList<>();
        for (Future<String> each : pool.invokeAll(all, 30, TimeUnit.SECONDS)) {
          said.add(each.get());
        }
        assertEquals(1, said.stream().filter(""::equals).count(), said.toString());
        assertEquals(19, said.stream().filter(GONE::equals).count(), said.toString());
      } finally {
        pool.shutdownNow();
      }
      game.waitFor(2);
      assertEquals("1 #1\n", answers(folder), "one was sent");
      assertEquals(GONE, game.answer(1, "#1"), "answered already");
      assertEquals("", game.answer(2, "pass"));
      game.end();
      assertEquals(NO_SEAT, game.table().answer("Ada", id, 2, "pass"));
      assertEquals(NO_SEAT, game.table().concede("Ada", id));
      assertEquals("1 #1\n2 pass\n", answers(folder));
    }
  }

  @Test
  void pictureComesFirst() throws Exception {
    Path folder = asks(temp.resolve("picture"), KEEP, PRIORITY, ATTACK);
    tell(folder, "pictures", EARLY + "\n");
    tell(folder, "block", "2");
    tell(folder, "blind", "3");
    try (Game game = play(folder)) {
      JsonNode first = game.waitFor(1);
      assertEquals(1, first.get("pictures").asInt());
      assertEquals(1, game.shown().get("frames").size());
      assertEquals("", game.answer(1, "#0"));
      // The second question has come, and the picture after it has not.
      untilFile(folder, "blocked");
      assertEquals(0, game.seat().get("decision").asInt());
      assertFalse(game.seat().has("view"));
      assertEquals(GONE, game.answer(2, "pass"), "not shown yet");
      // What the table looks like when the question is asked.
      tell(folder, "now", LATE);
      Files.delete(folder.resolve("decks/block"));
      JsonNode second = game.waitFor(2);
      assertEquals(2, second.get("pictures").asInt());
      assertEquals(6, game.shown().get("frames").get(1).get("turn").asInt());
      // A picture that fails: the question is shown all the same.
      assertEquals("", game.answer(2, "pass"));
      JsonNode third = game.waitFor(3);
      assertEquals(2, third.get("pictures").asInt());
      assertEquals(object(ATTACK), third.get("view"));
    }
    // A question that comes while a picture is on its way has to wait for the next one.
    Path late = asks(temp.resolve("late"), KEEP, PRIORITY);
    tell(late, "pictures", EARLY + "\n");
    try (Game game = play(late)) {
      game.waitFor(1);
      tell(late, "late", "");
      untilFile(late, "held");
      tell(late, "now", LATE);
      assertEquals("", game.answer(1, "#0"));
      untilFile(late, "asked-2");
      String id = game.id();
      until(
          "the seat to wait for its answer",
          () -> seatThreads(id).stream().anyMatch(t -> t.getState() == Thread.State.WAITING));
      Files.delete(late.resolve("decks/late"));
      assertEquals(2, game.waitFor(2).get("pictures").asInt());
    }
  }

  private static ObjectNode revealing(String view, String zone, int of, String... names) {
    ObjectNode with = object(view);
    ObjectNode said = with.withArray("said").addObject().put("kind", "revealed").put("zone", zone);
    ArrayNode cards = said.putArray("cards");
    for (String name : names) {
      cards.addObject().put("id", 9).put("name", name);
    }
    if (of > 0) {
      said.put("of", of);
    }
    return with;
  }

  /** A view of the stand-in, and after it the card names that the table sends with it. */
  static String named(String view, String mark) {
    return view + ",\"names\":{\"all\":[\"" + mark + "\"],\"mine\":[],\"about\":[\"Land\"]}";
  }

  // Spec 086, AC-5
  @Test
  void namesComeWithTheQuestion() throws Exception {
    Path folder = asks(temp.resolve("names"), KEEP);
    tell(
        folder,
        "views-Ada",
        named(KEEP, "Zzname") + "\nREJECT not an answer: deck\n" + PRIORITY + "\n");
    tell(folder, "views-Ben", KEEP + "\n");
    try (Game game = play(folder, "me", "me")) {
      JsonNode seat = game.waitFor(1);
      assertEquals("[\"Zzname\"]", seat.get("names").get("all").toString());
      assertEquals("[\"Land\"]", seat.get("names").get("about").toString());
      assertTrue(seat.has("view"));
      assertFalse(seat.get("view").has("names"));
      // A page that has the question already, the other seat and a page that watches.
      assertFalse(game.table().shown("live", 0, 0, "Ada", 1).toString().contains("Zzname"));
      until(
          "Ben's question",
          () ->
              game.table().shown("live", 0, 0, "Ben", 0).path("seat").path("decision").asInt()
                  == 1);
      assertFalse(game.table().shown("live", 0, 0, "Ben", 0).toString().contains("Zzname"));
      assertFalse(game.table().shown("live", 0, 0).toString().contains("Zzname"));
      // Refused: the same question is open again, and has its names.
      assertEquals("", game.answer(1, "#0"));
      until("the reason", () -> !game.seat().get("problem").asString().isEmpty());
      assertEquals("[\"Zzname\"]", game.waitFor(1).get("names").get("all").toString());
      assertEquals("", game.answer(1, "#0"));
      // The next question has none.
      JsonNode next = game.waitFor(2);
      assertTrue(next.has("view"));
      assertFalse(next.has("names"));
    }
  }

  @Test
  void reloadComesBack() throws Exception {
    String hand = revealing(PRIORITY, "Hand", 4, "Duress").toString();
    String library = revealing(ATTACK, "Library", 0, "Island", "Swamp").toString();
    String name =
        "{\"line\":1,\"question\":{\"kind\":\"name\",\"title\":\"NAME a"
            + " card\",\"min\":1,\"max\":1}}";
    Path folder =
        asks(temp.resolve("reload"), KEEP, hand, "REJECT not an answer: deck", library, name);
    try (Game game = play(folder)) {
      game.waitFor(1);
      assertEquals("", game.answer(1, "#0"));
      JsonNode second = game.waitFor(2);
      String told =
          "[{\"pictures\":"
              + second.get("pictures").asInt()
              + ",\"zone\":\"Hand\",\"cards\":[\"Duress\"],\"of\":4}]";
      assertEquals(told, second.get("revealed").toString());
      // What is handed out is a copy.
      ((ArrayNode) second.get("revealed")).removeAll();
      assertEquals(told, game.seat().get("revealed").toString());
      // A page that has the question gets no view of it.
      assertFalse(game.table().shown("live", 0, 0, "Ada", 2).get("seat").has("view"));
      assertTrue(game.table().shown("live", 0, 0, "Ada", 1).get("seat").has("view"));
      assertEquals(
          2, game.table().shown("live", 0, 0, "Ada", 2).get("seat").get("decision").asInt());
      // Refused without a new question: the same one is open again, and why is said.
      assertEquals("", game.answer(2, "pass"));
      until("the reason", () -> !game.seat().get("problem").asString().isEmpty());
      JsonNode again = game.waitFor(2);
      assertEquals("not an answer: deck", again.get("problem").asString());
      assertEquals(told, again.get("revealed").toString(), "not told twice");
      assertEquals("", answers(folder).replace("1 #0\n", ""));
      // The reason goes with the next answer, also while no new question has come.
      tell(folder, "think", "");
      assertEquals("", game.answer(2, "pass"));
      assertEquals("", game.seat().get("problem").asString());
      Files.delete(folder.resolve("decks/think"));
      JsonNode third = game.waitFor(3);
      assertEquals("", third.get("problem").asString());
      // A page that starts from nothing has all of it.
      ObjectNode reloaded = game.table().shown("live", 0, 0, "Ada", 0);
      assertEquals(third.get("pictures").asInt(), reloaded.get("frames").size());
      assertEquals(object(library), reloaded.get("seat").get("view"));
      assertEquals(
          "[{\"pictures\":"
              + second.get("pictures").asInt()
              + ",\"zone\":\"Hand\",\"cards\":[\"Duress\"],\"of\":4},{\"pictures\":"
              + third.get("pictures").asInt()
              + ",\"zone\":\"Library\",\"cards\":[\"Island\",\"Swamp\"],\"of\":0}]",
          reloaded.get("seat").get("revealed").toString());
      assertEquals("", game.answer(3, "none"));
      game.waitFor(4);
      // Sent as UTF-8.
      assertEquals("", game.answer(4, "\u00c6ther Vial"));
      game.end();
      assertEquals("1 #0\n2 pass\n3 none\n4 \u00c6ther Vial\n", answers(folder));
    }
  }

  @Test
  void noTimeLimit() throws Exception {
    Path folder = asks(temp.resolve("slow"), "WAIT", "WAIT", "WAIT", KEEP);
    try (Game game = play(folder)) {
      game.waitFor(1);
      assertTrue(Files.exists(folder.resolve("decks/waited")));
      assertEquals("", game.answer(1, "#0"));
      assertEquals("Ada", game.end().get("winner").asString());
      assertEquals("1 #0\n", answers(folder));
    }
    // The menu gives a person's game no limit either.
    new LauncherTest().onlyAPersonHasNoLimit(temp.resolve("limit"));
  }

  private static ObjectNode voided(Path folder, String detail) throws Exception {
    try (Game game = play(folder)) {
      ObjectNode summary = game.end();
      assertEquals("void", summary.get("winner").asString(), summary.toString());
      assertEquals(detail, summary.get("detail").asString());
      assertFalse(alive(TableTest.pid(folder)));
      assertNoSeatThread(summary.get("folder").asString());
      return summary;
    }
  }

  static Object field(Object of, String name) throws ReflectiveOperationException {
    Field field = of.getClass().getDeclaredField(name);
    field.setAccessible(true);
    return field.get(of);
  }

  @Test
  void concedeCountsBeforeTheGameStops() throws Exception {
    Path folder = asks(temp.resolve("order"), KEEP);
    tell(folder, "block", "1");
    try (Game game = play(folder)) {
      untilFile(folder, "blocked");
      // A socket in the place of the one that waits for a picture. Stopping closes it, and by then
      // the game may end at once: here it has, before the close returns.
      Socket held =
          new Socket() {
            @Override
            public void close() throws IOException {
              Files.delete(folder.resolve("decks/block"));
              try {
                game.end();
              } catch (Exception e) {
                throw new IOException(e);
              }
            }
          };
      Field asking = Table.class.getDeclaredField("asking");
      asking.setAccessible(true);
      asking.set(game.table(), held);
      assertEquals("", game.table().concede("Ada", game.id()));
      assertEquals("Ada conceded", game.end().get("detail").asString());
    }
  }

  @Test
  void asksNoMoreWhenTheGameIsOver() throws Exception {
    try (ServerSocket table = new ServerSocket(0, 1, ViewerApp.here())) {
      Person person = new Person("Ada", table.getLocalPort(), "key");
      Thread talking = new Thread(() -> person.run(() -> {}));
      talking.start();
      try (Socket asked = table.accept()) {
        BufferedReader request =
            new BufferedReader(
                new InputStreamReader(asked.getInputStream(), StandardCharsets.UTF_8));
        while (!"\u0004".equals(request.readLine())) {
          // The whole request, or closing would break the connection.
        }
        asked.getOutputStream().write("{\"over\":\"x\"}\n".getBytes(StandardCharsets.UTF_8));
      }
      talking.join(10_000);
      boolean ended = !talking.isAlive();
      person.close();
      assertTrue(ended);
      assertEquals("", person.problem());
    }
  }

  private interface Row {
    void run() throws Exception;
  }

  @Test
  void whenTheTableGoesWrong() throws Exception {
    // A connection that breaks is tried again, also with an answer.
    Row breaks =
        () -> {
          Path folder =
              asks(temp.resolve("breaks"), "CUT {\"decision\":1", "DROP", KEEP, "DROP", PRIORITY);
          try (Game game = play(folder)) {
            game.waitFor(1);
            // What broke before is forgotten: the 10 seconds start anew with the next break.
            Object sitter = ((Map<?, ?>) field(game.table(), "sitters")).get("Ada");
            assertEquals(0L, field(field(sitter, "person"), "broken"));
            assertEquals("", game.answer(1, "#0"));
            game.waitFor(2);
            assertEquals("", game.seat().get("problem").asString());
            assertEquals("", game.answer(2, "pass"));
            assertEquals("Ada", game.end().get("winner").asString());
            assertEquals("1 #0\n2 pass\n", answers(folder));
          }
        };
    // For 10 seconds: nine of them are taken as gone by, and it still waits for the tenth.
    Row gone =
        () -> {
          Path folder = asks(temp.resolve("gone"), "DROPPING");
          try (Game game = play(folder)) {
            untilFile(folder, "dropping");
            Object sitter = ((Map<?, ?>) field(game.table(), "sitters")).get("Ada");
            Person person = (Person) field(sitter, "person");
            Field broken = Person.class.getDeclaredField("broken");
            broken.setAccessible(true);
            long from = 0;
            while (from == 0) {
              // Under the lock that the thread of the seat takes between two tries.
              synchronized (person) {
                from = broken.getLong(person);
                if (from != 0) {
                  broken.setLong(person, from - TimeUnit.SECONDS.toNanos(9));
                }
              }
              Thread.sleep(5);
            }
            until("the loss", () -> !person.problem().isEmpty());
            assertTrue(System.nanoTime() - from >= TimeUnit.SECONDS.toNanos(1));
            assertEquals(LOST, game.end().get("detail").asString());
          }
        };
    // The process ends without a result.
    Row exit = () -> voided(asks(temp.resolve("exit"), "EXIT"), "the table stopped");
    // A view that could not be made. The question stays, and no answer fits it.
    Row failed =
        () -> {
          Path folder = asks(temp.resolve("failed"), "{\"line\":3,\"error\":\"it broke\"}");
          try (Game game = play(folder)) {
            JsonNode seat = game.waitFor(1);
            assertEquals("{\"line\":3,\"error\":\"it broke\"}", seat.get("view").toString());
            for (String answer : new String[] {"#0", "none", "pass", "Island"}) {
              assertEquals(UNFIT, game.answer(1, answer));
            }
            assertEquals(1, game.seat().get("decision").asInt());
            assertFalse(game.playing().isDone());
            assertEquals("", game.table().concede("Ada", game.id()));
            assertEquals("Ben", game.end().get("winner").asString());
          }
        };
    // A refusal that comes with another question is not about that one.
    Row moved =
        () -> {
          String next = "RAW {\"rejected\":\"stale\",\"decision\":9,\"view\":" + PRIORITY + "}";
          // One without a view is asked about again.
          Path folder = asks(temp.resolve("moved"), KEEP, "RAW {\"rejected\":\"stale\"}", next);
          try (Game game = play(folder)) {
            game.waitFor(1);
            assertEquals("", game.answer(1, "#0"));
            assertEquals("", game.waitFor(9).get("problem").asString());
          }
        };
    List<Row> rows = new ArrayList<>(List.of(breaks, gone, exit, failed, moved));
    // What the old archive answers, and other answers that are no question.
    List<String> not =
        List.of(
            "RAW REJECTED, nothing was sent: that is not the current decision number.",
            "RAW bad key",
            "RAW {}",
            "RAW []",
            "RAW {\"decision\":1}",
            "RAW {\"decision\":\"1\",\"view\":{}}",
            "RAW {\"decision\":1,\"view\":\"x\"}");
    for (int i = 0; i < not.size(); i++) {
      String answer = not.get(i);
      Path folder = asks(temp.resolve("old" + i), answer);
      rows.add(() -> voided(folder, UNREADABLE));
    }
    // Side by side: each waits for a game of its own.
    ExecutorService pool = Executors.newFixedThreadPool(rows.size());
    try {
      List<Callable<Void>> all = new ArrayList<>();
      for (Row row : rows) {
        all.add(
            () -> {
              row.run();
              return null;
            });
      }
      for (Future<Void> each : pool.invokeAll(all, 50, TimeUnit.SECONDS)) {
        each.get();
      }
    } finally {
      pool.shutdownNow();
    }
  }
}
