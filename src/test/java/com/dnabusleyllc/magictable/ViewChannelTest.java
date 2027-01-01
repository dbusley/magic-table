// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import java.io.*;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;

/** A seat that asks for its view over its channel. */
@Timeout(40)
class ViewChannelTest {
  private static final long LONG = 10_000;

  private static Board board() {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    b.theirs("Hill Giant");
    return b;
  }

  /** Two questions of what to do, one after the other. */
  private static Future<?> twice(Board b) {
    return b.start(
        p -> {
          p.chooseSpellAbilityToPlay();
          return p.chooseSpellAbilityToPlay();
        });
  }

  private static String ask(Board b, String... command) throws InterruptedException {
    return b.seat.requestView(List.of(command), LONG);
  }

  private static String open(Board b, int decision, int view) {
    return "{\"decision\":" + decision + ",\"view\":" + b.views().get(view) + "}\n";
  }

  private static String rejected(Board b, String why, int decision, int view) {
    return "{\"rejected\":\"" + why + "\"," + open(b, decision, view).substring(1);
  }

  @Test
  void asksAndAnswers() throws Exception {
    Board b = board();
    Future<?> game = twice(b);
    String first = ask(b);
    assertEquals(open(b, 1, 0), first);
    assertEquals(first, ask(b));
    assertEquals(first, b.seat.requestView(List.of(), 0));
    String second = ask(b, "d1", "pass");
    assertEquals(open(b, 2, 1), second);
    assertNotEquals(b.views().get(0), b.views().get(1));
    // An answer that the game refuses is not rejected: it gives a new question that says why.
    Future<String> third = run(() -> ask(b, "D2", "nonsense"));
    String reply = third.get(10, TimeUnit.SECONDS);
    assertEquals(open(b, 3, 2), reply);
    assertTrue(b.views().get(2).contains("no option matches 'nonsense'"));
    assertEquals("{\"waiting\":true}\n", b.seat.requestView(List.of("D3", "pass"), 0));
    game.get(10, TimeUnit.SECONDS);
    assertTrue(b.text().contains("  > pass\n"));
  }

  private static <T> Future<T> run(Callable<T> call) {
    FutureTask<T> task = new FutureTask<>(call);
    Thread thread = new Thread(task);
    thread.setDaemon(true);
    thread.start();
    return task;
  }

  /** A command that only asks for text takes a number and makes no view. */
  @Test
  void theNumberIsTheOneToAnswerWith() throws Exception {
    Board b = board();
    Future<?> game = twice(b);
    ask(b);
    b.seat.request(List.of("D1", "facts"), LONG);
    String reply = ask(b);
    assertEquals(open(b, 2, 0), reply);
    String next = ask(b, "D" + num(map(Json.read(reply)), "decision"), "pass");
    assertEquals(open(b, 3, 1), next);
    b.seat.requestView(List.of("D3", "pass"), 0);
    game.get(10, TimeUnit.SECONDS);
  }

  @Test
  void refusesWhatIsNoAnswer() throws Exception {
    Board b = board();
    assertEquals(
        "{\"rejected\":\"not the current decision\"}\n",
        b.seat.requestView(List.of("D0", "pass"), 0));
    Future<?> game = twice(b);
    ask(b);
    String told = b.text();
    Map<List<String>, String> refused = new LinkedHashMap<>();
    refused.put(List.of("D2", "pass"), "not the current decision");
    refused.put(List.of("pass"), "not the current decision");
    refused.put(List.of("D0"), "not the current decision");
    refused.put(List.of("D1"), "send one answer");
    refused.put(List.of("D1", "pass", "pass"), "send one answer");
    // Duel leaves blank lines out, so this is only for other callers.
    refused.put(List.of("D1", " "), "send one answer");
    for (String command : List.of("deck", "view", "facts", "mana", "flip", "VIEW", "card Shock"))
      refused.put(List.of("D1", command), "not an answer: " + command);
    refused.put(List.of("D1", " Facts "), "not an answer: Facts");
    refused.put(
        List.of("D1", "card \"a\\\t\u0001b\""), "not an answer: card \\\"a\\\\\\t\\u0001b\\\"");
    for (var e : refused.entrySet()) {
      String reply = b.seat.requestView(e.getKey(), 0);
      assertEquals(rejected(b, e.getValue(), 1, 0), reply, e.getKey().toString());
      Json.read(reply);
    }
    // And the one before there was a question.
    assertEquals(refused.size() + 1, b.seat.rejected);
    // Nothing reached the game.
    assertEquals(told, b.text());
    assertEquals(1, b.views().size());
    assertTrue(b.seat.in.isEmpty());
    ask(b, "D1", "pass");
    b.seat.requestView(List.of("D2", "pass"), 0);
    game.get(10, TimeUnit.SECONDS);
    // Answered, and no other question yet.
    assertEquals(
        "{\"rejected\":\"not the current decision\"}\n",
        b.seat.requestView(List.of("D2", "pass"), 0));
  }

  // Spec 086, AC-4
  @Test
  void namesOnlyWithTheirQuestion() throws Exception {
    Board b = new Board(true);
    var sa = b.yours("Petrified Hamlet").getSpellAbilities().get(0);
    var land = forge.card.CardFacePredicates.valid("Land");
    // Something to do at the next question, so that there is one.
    b.yours("Mountain");
    b.inHand("Shock");
    b.theirs("Hill Giant");
    Future<?> game =
        b.start(
            p -> {
              p.chooseCardName(sa, land, "Land", "");
              return p.chooseSpellAbilityToPlay();
            });
    assertTrue(ask(b).contains(",\"names\":{\"all\":["));
    // The same question again, after either kind of refusal: by the table, and by the game.
    String unsent = ask(b, "D1", "deck");
    assertTrue(unsent.startsWith("{\"rejected\""), unsent);
    assertTrue(unsent.contains(",\"names\":{\"all\":["));
    String asked = ask(b, "D1", "No Such Card");
    assertTrue(asked.startsWith("{\"decision\":2,"), asked);
    assertTrue(asked.contains(",\"names\":{\"all\":["));
    String next = ask(b, "D2", "Island");
    assertEquals(open(b, 3, 2), next);
    assertFalse(next.contains("\"names\""), next);
    assertFalse(b.views().toString().contains("\"names\""));
    b.seat.requestView(List.of("D3", "pass"), 0);
    game.get(10, TimeUnit.SECONDS);

    // A seat without a person: no list is made.
    Board other = new Board();
    var theirs = other.yours("Petrified Hamlet").getSpellAbilities().get(0);
    Future<?> model = other.start(p -> p.chooseCardName(theirs, land, "Land", ""));
    String plain = ask(other);
    assertEquals(open(other, 1, 0), plain);
    assertEquals("", other.seat.names);
    other.seat.requestView(List.of("D1", "Island"), 0);
    model.get(10, TimeUnit.SECONDS);

    // A list that cannot be made: the question comes without it, and is answered as ever.
    Board broken = new Board(true);
    var its = broken.yours("Petrified Hamlet").getSpellAbilities().get(0);
    Future<String> named =
        broken.start(
            p ->
                p.chooseCardName(
                    its,
                    face -> {
                      if (face.getName().equals("Shock")) throw new StackOverflowError();
                      return true;
                    },
                    "Land",
                    ""));
    String without = ask(broken);
    assertEquals(open(broken, 1, 0), without);
    broken.seat.requestView(List.of("D1", "Island"), 0);
    assertEquals("Island", named.get(10, TimeUnit.SECONDS));
  }

  @Test
  void waitsAndEnds() throws Exception {
    Board b = board();
    assertEquals("{\"waiting\":true}\n", b.seat.requestView(List.of(), 10));
    Future<String> first = run(() -> ask(b)), second = run(() -> ask(b));
    Thread.sleep(50);
    Future<?> game = twice(b);
    // Both get the same question, and of two answers only the first counts.
    assertEquals(first.get(10, TimeUnit.SECONDS), second.get(10, TimeUnit.SECONDS));
    Future<String> one = run(() -> ask(b, "D1", "pass")), other = run(() -> ask(b, "D1", "pass"));
    List<String> replies =
        new ArrayList<>(List.of(one.get(10, TimeUnit.SECONDS), other.get(10, TimeUnit.SECONDS)));
    Collections.sort(replies);
    assertEquals(open(b, 2, 1), replies.get(0));
    assertTrue(replies.get(1).startsWith("{\"rejected\":\"not the current decision\""));
    b.seat.requestView(List.of("D2", "pass"), 0);
    game.get(10, TimeUnit.SECONDS);
    // The game ends while a request waits.
    Future<String> waits = run(() -> ask(b));
    Thread.sleep(50);
    b.seat.finish("GAME OVER. Winner: \"You\" on turn 3");
    String over = "{\"over\":\"GAME OVER. Winner: \\\"You\\\" on turn 3\"}\n";
    assertEquals(over, waits.get(10, TimeUnit.SECONDS));
    assertEquals(over, ask(b));
    assertEquals(over, ask(b, "D2", "pass"));
    assertEquals(over, ask(b, "D9"));
  }

  /** What a view that could not be made leaves can be answered. */
  @Test
  void aFailedViewIsStillAQuestion() throws Exception {
    Board b = board();
    Future<String> game =
        b.start(
            p -> {
              p.show(
                  () -> {
                    throw new IllegalStateException("no");
                  });
              return p.next();
            });
    String reply = ask(b);
    assertEquals(open(b, 1, 0), reply);
    assertTrue(str(map(map(Json.read(reply)).get("view")), "error").contains("IllegalState"));
    b.seat.requestView(List.of("D1", "#0"), 0);
    assertEquals("#0", game.get(10, TimeUnit.SECONDS));
  }

  private static void untilAsked(Board b) throws InterruptedException {
    synchronized (b.seat) {
      while (!b.seat.waiting) b.seat.wait();
    }
  }

  @Test
  void textIsNotUsedUp() throws Exception {
    List<String> read = new ArrayList<>();
    for (boolean json : List.of(false, true)) {
      Board b = board();
      Future<?> game = twice(b);
      // Wait for the question without reading the text.
      untilAsked(b);
      if (json) {
        ask(b);
        ask(b);
        ask(b, "D1", "nonsense");
        ask(b);
        ask(b, "D9", "pass");
      } else {
        b.seat.request(List.of("D1", "nonsense"), 0);
        untilAsked(b);
      }
      read.add(b.seat.request(List.of(), LONG));
      // An answer sent either way counts for both.
      b.seat.request(List.of("D2", "pass"), 0);
      String next = ask(b);
      assertEquals(open(b, 3, 2), next);
      b.seat.requestView(List.of("D3", "pass"), 0);
      b.seat.finish("GAME OVER.");
      game.get(10, TimeUnit.SECONDS);
    }
    assertTrue(read.get(0).contains("no option matches 'nonsense'"), read.get(0));
    assertTrue(read.get(0).startsWith("== Turn 3"), read.get(0));
    assertEquals(read.get(0), read.get(1));
  }

  @Test
  void thirdLineNamesThePeople() {
    // Both kinds of request wait this long, a little less than a pilot's tool gives a command.
    assertEquals(560_000, Duel.WAIT);
    assertArrayEquals(new boolean[] {false, false}, Duel.people("KEY"));
    assertArrayEquals(new boolean[] {false, false}, Duel.people("KEY "));
    assertArrayEquals(new boolean[] {true, false}, Duel.people("KEY 1"));
    assertArrayEquals(new boolean[] {false, true}, Duel.people("KEY 2"));
    assertArrayEquals(new boolean[] {true, true}, Duel.people("KEY 1 2"));
    for (String bad : List.of("KEY 3", "KEY x", "KEY 0", "KEY 12", "KEY 1  2", "KEY 1 x"))
      assertThrows(IllegalArgumentException.class, () -> Duel.people(bad), bad);
  }

  private static final Set<Process> running = ConcurrentHashMap.newKeySet();

  // A field: tools/speccheck.py finds only tests without parameters.
  @TempDir Path folder;

  /** The game's process, as the programs that play start it. */
  private static Process start(Path dir, int port, String lines) throws IOException {
    Process p =
        new ProcessBuilder(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-Xmx1g",
                "-XX:TieredStopAtLevel=1",
                "-Dstdout.encoding=UTF-8",
                "-Dfile.encoding=UTF-8",
                "-Dport=" + port,
                "-Dseed=3",
                "-Ddir=" + dir,
                "-Dres=" + System.getProperty("res"),
                "-Dempty=" + System.getProperty("empty"),
                "-cp",
                System.getProperty("java.class.path"),
                Duel.class.getName())
            .redirectError(dir.resolve("err.txt").toFile())
            .start();
    running.add(p);
    try (var in = p.getOutputStream()) {
      in.write(lines.getBytes(StandardCharsets.UTF_8));
    }
    return p;
  }

  private static String send(int port, String... lines) throws IOException {
    try (Socket s = new Socket(InetAddress.getLoopbackAddress(), port)) {
      s.setSoTimeout(30_000);
      s.getOutputStream()
          .write((String.join("\n", lines) + "\n\u0004\n").getBytes(StandardCharsets.UTF_8));
      s.getOutputStream().flush();
      return new String(s.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
    }
  }

  /** A bad third line ends the process before it says it is ready. */
  private static Void badSeat(Path dir) throws Exception {
    Path deck = Files.writeString(dir.resolve("lands.txt"), "7 Island\n");
    Process p = start(dir, 0, "Ada a " + deck + "\nBen b " + deck + "\nadmin 3\n");
    try {
      assertTrue(p.waitFor(30, TimeUnit.SECONDS), "still running");
      assertNotEquals(0, p.exitValue());
      assertFalse(new String(p.getInputStream().readAllBytes()).contains("ready"));
      String why = Files.readString(dir.resolve("err.txt"));
      assertTrue(why.contains("a person's seat is 1 or 2, not '3'"), why);
      return null;
    } finally {
      p.destroyForcibly();
    }
  }

  /** Once in each seat against Forge's AI, at the same time. */
  @Test
  void playsAWholeGame() throws Exception {
    Path first = Files.createDirectory(folder.resolve("first")),
        second = Files.createDirectory(folder.resolve("second")),
        bad = Files.createDirectory(folder.resolve("bad"));
    // A game that fails must not leave the others behind, also if this JVM is told to stop.
    Runnable end = () -> running.forEach(Process::destroyForcibly);
    Thread stop = new Thread(end);
    Runtime.getRuntime().addShutdownHook(stop);
    try {
      Future<?> one = run(() -> play(first, 1)), refused = run(() -> badSeat(bad));
      play(second, 2);
      one.get(30, TimeUnit.SECONDS);
      refused.get(30, TimeUnit.SECONDS);
    } finally {
      end.run();
      Runtime.getRuntime().removeShutdownHook(stop);
    }
  }

  private static Void play(Path dir, int seat) throws Exception {
    Path deck = Files.writeString(dir.resolve("deck.txt"), "12 Mountain\n12 Goblin Bushwhacker\n");
    String person = (seat == 1 ? "Ada a " : "Ben b ") + deck,
        ai = (seat == 1 ? "Ben AI " : "Ada AI ") + deck,
        lines = (seat == 1 ? person + "\n" + ai : ai + "\n" + person) + "\nadmin " + seat + "\n";
    String key = seat == 1 ? "a" : "b";
    for (int attempt = 1; ; attempt++) {
      int port;
      try (ServerSocket any = new ServerSocket(0, 1, InetAddress.getLoopbackAddress())) {
        port = any.getLocalPort();
      }
      Process p = start(dir, port, lines);
      try {
        var out = new BufferedReader(new InputStreamReader(p.getInputStream()));
        String line;
        do line = out.readLine();
        while (line != null && !line.equals("ready"));
        if (line == null) {
          String why = Files.readString(dir.resolve("err.txt"));
          if (attempt < 3 && why.contains("BindException")) continue;
          fail(why);
        }
        playOver(port, key);
        return null;
      } finally {
        p.destroyForcibly();
        p.waitFor();
      }
    }
  }

  private static void playOver(int port, String key) throws IOException {
    String reply = send(port, key, "json");
    // The referee's key and a key that is no one's, in a game with a person.
    assertTrue(send(port, "admin").startsWith("turn "));
    assertEquals("bad key\n", send(port, "nobody"));
    assertEquals("bad key\n", send(port, "nobody", "json"));
    // The text of the same seat, over the same channel.
    assertTrue(send(port, key).contains(">>> DECISION D"));
    // The route to the seat, with a number that is not the current one.
    assertTrue(send(port, key, "json", "D0", "pass").startsWith("{\"rejected\":"));
    int asked = 0;
    Set<String> texts = new HashSet<>();
    while (true) {
      Map<String, Object> r = map(Json.read(reply));
      if (r.containsKey("over")) break;
      assertFalse(r.containsKey("rejected") || r.containsKey("waiting"), reply);
      assertTrue(++asked < 500, "the game does not end: " + reply);
      Map<String, Object> q = map(map(r.get("view")).get("question"));
      for (Object c : list(q, "choices"))
        if (str(map(c), "kind").equals("cast")) texts.add(str(map(c), "text"));
      reply = send(port, key, "json", "D" + num(r, "decision"), answer(q));
    }
    assertTrue(str(map(Json.read(reply)), "over").startsWith("GAME OVER. Winner: "), reply);
    assertTrue(asked > 5, "only " + asked);
    // Only a person is offered both.
    assertTrue(texts.containsAll(Set.of("", "Kicker – {R}")), texts.toString());
  }

  /** Cast or play what comes first, attack with everything, and else the least there is. */
  private static String answer(Map<String, Object> q) {
    List<Object> choices = list(q, "choices");
    String kind = str(q, "kind");
    if (kind.equals("priority")) {
      Map<String, Object> first = map(choices.get(0));
      if (List.of("play", "cast").contains(str(first, "kind"))) return str(first, "id");
      for (Object c : choices)
        if (List.of("pass", "ok").contains(str(map(c), "kind"))) return str(map(c), "id");
      throw new AssertionError("no way to go on: " + q);
    }
    int n = kind.equals("attack") ? Math.min(num(q, "max"), choices.size()) : num(q, "min");
    List<String> ids = new ArrayList<>();
    for (Object c : choices.subList(0, n)) ids.add(str(map(c), "id"));
    return ids.isEmpty() ? "none" : String.join(";", ids);
  }
}
