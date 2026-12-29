// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import java.io.*;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.zip.GZIPInputStream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.parallel.Execution;
import org.junit.jupiter.api.parallel.ExecutionMode;

/**
 * Whole games in which both seats answer at random. SEATVIEW_GAMES says how many, 2 without it. In
 * every second one a person has both seats. How often each kind of question and choice came up is
 * in build/random-games.txt.
 */
class RandomGamesTest {
  private static final List<String> QUESTIONS =
      List.of("priority", "attack", "block", "choose", "order", "name");
  private static final List<String> CHOICES =
      List.of(
          "play",
          "cast",
          "activate",
          "tap",
          "pass",
          "ok",
          "next",
          "turn",
          "attack",
          "block",
          "card",
          "trigger",
          "player",
          "text");

  private final Map<String, Integer> came = new ConcurrentHashMap<>();
  private final Set<Process> running = ConcurrentHashMap.newKeySet();

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void viewsSayWhatTheTextSays() throws Exception {
    int games = Integer.parseInt(System.getenv().getOrDefault("SEATVIEW_GAMES", "2"));
    List<String> decks = new ArrayList<>();
    try (var files = Files.newDirectoryStream(Path.of("decks"), "*.txt")) {
      for (Path f : files) decks.add(f.toString());
    }
    Collections.sort(decks);
    Collections.shuffle(decks);
    // If this JVM is told to stop, no game is left behind.
    Thread stop = new Thread(() -> running.forEach(Process::destroyForcibly));
    Runtime.getRuntime().addShutdownHook(stop);
    // Two more than the random games at a time, for the games against Forge's AI.
    var pool = Executors.newFixedThreadPool(4);
    List<String> failed = new ArrayList<>();
    try {
      List<Future<?>> all = new ArrayList<>();
      for (int seat = 1; seat <= 2; seat++) {
        int ai = seat;
        all.add(
            pool.submit(
                () -> {
                  playAgainstForgesAi(ai);
                  return null;
                }));
      }
      for (int i = 0; i < games; i++) {
        String a = decks.get(2 * i % decks.size()), b = decks.get((2 * i + 1) % decks.size());
        boolean people = i % 2 == 1;
        all.add(
            pool.submit(
                () -> {
                  play(a, b, people);
                  return null;
                }));
      }
      for (Future<?> game : all)
        try {
          game.get();
        } catch (ExecutionException e) {
          failed.add(e.getCause().getMessage());
        }
    } finally {
      pool.shutdownNow();
      running.forEach(Process::destroyForcibly);
      Runtime.getRuntime().removeShutdownHook(stop);
      report(games);
    }
    assertEquals("", String.join("\n\n", failed));
  }

  /** A game in each format, with people in both seats and the decks of this repository. */
  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void gamesWithACommander() throws Exception {
    Thread stop = new Thread(() -> running.forEach(Process::destroyForcibly));
    Runtime.getRuntime().addShutdownHook(stop);
    var pool = Executors.newFixedThreadPool(2);
    try {
      List<Future<?>> all = new ArrayList<>();
      for (String mine : List.of("brawl torbran", "commander danitha"))
        all.add(
            pool.submit(
                () -> {
                  playWithACommander(mine.split(" ")[0], mine.split(" ")[1]);
                  return null;
                }));
      for (Future<?> game : all) game.get();
    } finally {
      pool.shutdownNow();
      running.forEach(Process::destroyForcibly);
      Runtime.getRuntime().removeShutdownHook(stop);
    }
  }

  private void playWithACommander(String format, String deck) throws Exception {
    String file = "decks/" + format + "/" + deck + ".txt";
    // The deal and the answers have the same seed on every run, so the game is not long by chance
    // one day. It may still differ, above all on another computer, because Forge also depends on
    // Java's object hashes. SEATVIEW_SEED plays with another seed.
    long seed =
        Long.parseLong(
            System.getenv().getOrDefault("SEATVIEW_SEED", format.equals("brawl") ? "7" : "6"));
    for (int again = 3; ; again--) {
      Path dir = Files.createTempDirectory("seatview");
      String where = format + ", seed " + seed + ", files kept in " + dir;
      int port;
      try (var any = new ServerSocket(0, 1, InetAddress.getLoopbackAddress())) {
        port = any.getLocalPort();
      }
      List<String> frames = new ArrayList<>();
      String referee = "admin " + format + " 1 2";
      run(dir, seed, "Ada a " + file, "Ben b " + file, referee, where, port, frames);
      // Another program took the port between the two.
      if (again > 0 && Files.readString(dir.resolve("err.log")).contains("Address already in use"))
        continue;
      Path result = dir.resolve("result.txt");
      if (!Files.exists(result))
        fail("no result: " + where + "\n" + Files.readString(dir.resolve("err.log")));
      String told = Files.readString(result);
      if (!told.contains("GAME OVER")) fail("the game failed: " + where + "\n" + told);
      for (int seat = 1; seat <= 2; seat++) compare(dir, seat, true, where + "\n" + told);
      // The first question of the game is whether to keep the hand.
      Map<String, Object> you =
          SeatText.map(SeatText.map(Json.read(views(dir, 1).get(0))).get("you"));
      assertEquals(format.equals("brawl") ? 25 : 40, you.get("life"), where);
      assertEquals(1, SeatText.list(you, "command").size(), where + "\n" + you);
      assertEquals(1, SeatText.list(you, "commanders").size(), where + "\n" + you);
      assertFalse(frames.isEmpty(), "no frame: " + where);
      Set<Integer> costed = new HashSet<>();
      for (String frame : frames) {
        List<Object> players = SeatText.list(SeatText.map(Json.read(frame)), "players");
        assertEquals(2, players.size(), where + "\n" + frame);
        for (int i = 0; i < players.size(); i++) {
          Map<String, Object> player = SeatText.map(players.get(i));
          assertTrue(player.keySet().containsAll(List.of("cz", "cmd", "cd")), where + "\n" + frame);
          for (Object commander : SeatText.list(player, "cmd"))
            if (!"".equals(SeatText.map(commander).get("cost"))) costed.add(i);
        }
      }
      assertEquals(Set.of(0, 1), costed, "a cost was never shown: " + where);
      delete(dir);
      return;
    }
  }

  /** The table as the referee sees it now, or nothing if it does not answer. */
  private static Optional<String> spectate(int port) {
    try (var socket = new Socket(InetAddress.getLoopbackAddress(), port)) {
      socket.setSoTimeout(2000);
      socket.getOutputStream().write("admin\nspectate\n\u0004\n".getBytes(StandardCharsets.UTF_8));
      String answer = new String(socket.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
      // {} is a table that was changing while it was read.
      return Optional.of(answer).filter(a -> a.startsWith("{\"turn\"") && a.endsWith("}}"));
    } catch (IOException e) {
      return Optional.empty();
    }
  }

  private void report(int games) throws IOException {
    StringBuilder b = new StringBuilder(games + " random games\n");
    for (String k : QUESTIONS)
      b.append("question ")
          .append(k)
          .append(' ')
          .append(came.getOrDefault("q" + k, 0))
          .append('\n');
    for (String k : CHOICES)
      b.append("choice ").append(k).append(' ').append(came.getOrDefault("c" + k, 0)).append('\n');
    Files.createDirectories(Path.of("build"));
    Files.writeString(Path.of("build", "random-games.txt"), b.toString());
  }

  private void play(String deckA, String deckB, boolean people) throws Exception {
    Path dir = Files.createTempDirectory("seatview");
    // Given, so that a game that never ends can still say how it was dealt.
    long seed = ThreadLocalRandom.current().nextLong();
    String where =
        deckA
            + " against "
            + deckB
            + (people ? ", played by people" : "")
            + ", seed "
            + seed
            + ", files kept in "
            + dir;
    run(dir, seed, "Ada a " + deckA, "Ben b " + deckB, people ? "admin 1 2" : "admin", where);
    Path result = dir.resolve("result.txt");
    if (!Files.exists(result))
      fail("no result: " + where + "\n" + Files.readString(dir.resolve("err.log")));
    String told = Files.readString(result);
    if (!told.contains("GAME OVER")) fail("the game failed: " + where + "\n" + told);
    for (int seat = 1; seat <= 2; seat++) compare(dir, seat, people, where + "\n" + told);
    delete(dir);
  }

  /** Plays one game in a process of its own. */
  private void run(Path dir, long seed, String seat1, String seat2, String referee, String where)
      throws Exception {
    // Port 0 is any free one.
    run(dir, seed, seat1, seat2, referee, where, 0, new ArrayList<>());
  }

  /** With a port, the table is looked at while the game runs. */
  private void run(
      Path dir,
      long seed,
      String seat1,
      String seat2,
      String referee,
      String where,
      int port,
      List<String> frames)
      throws Exception {
    ProcessBuilder command =
        new ProcessBuilder(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-Xmx1g",
                // A game is over before the second compiler pays for itself. Without it each takes
                // about half the processor time, which counts on a machine with two cores.
                "-XX:TieredStopAtLevel=1",
                "-Dfuzz=true",
                "-Dstdout.encoding=UTF-8",
                "-Dfile.encoding=UTF-8",
                "-Dport=" + port,
                "-Dseed=" + seed,
                "-Ddir=" + dir,
                "-Dres=" + System.getProperty("res"),
                "-Dempty=" + System.getProperty("empty"),
                "-cp",
                System.getProperty("java.class.path"),
                Seeded.class.getName())
            .redirectOutput(dir.resolve("out.log").toFile())
            .redirectError(dir.resolve("err.log").toFile());
    Process p = command.start();
    running.add(p);
    try {
      try (var in = p.getOutputStream()) {
        in.write((seat1 + "\n" + seat2 + "\n" + referee + "\n").getBytes(StandardCharsets.UTF_8));
      }
      // Before Gradle gives up on the tests, which would not say which game it was. Two control
      // decks take up to 18 seconds on a Mac, and more than 40 on GitHub's computers.
      long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(80);
      while (!p.waitFor(100, TimeUnit.MILLISECONDS)) {
        // With what every thread was doing, to tell a long game from one that hangs.
        if (System.nanoTime() > end) fail("the game did not end: " + where + "\n" + threads(p));
        if (port != 0) spectate(port).ifPresent(frames::add);
      }
    } finally {
      p.destroyForcibly();
      running.remove(p);
    }
  }

  private static String threads(Process p) throws Exception {
    Path out = Files.createTempFile("threads", ".txt");
    Process jstack =
        new ProcessBuilder(
                Path.of(System.getProperty("java.home"), "bin", "jstack").toString(),
                Long.toString(p.pid()))
            .redirectErrorStream(true)
            .redirectOutput(out.toFile())
            .start();
    if (!jstack.waitFor(5, TimeUnit.SECONDS)) jstack.destroyForcibly();
    String all = Files.readString(out);
    Files.delete(out);
    return all;
  }

  /** The game, with random answers that the seed decides too. */
  static final class Seeded {
    public static void main(String[] a) throws Exception {
      ClaudeController.RND.setSeed(Long.getLong("seed"));
      Duel.main(a);
    }
  }

  /** Forge's AI has one seat, and no view file is written for it. */
  private void playAgainstForgesAi(int ai) throws Exception {
    Path dir = Files.createTempDirectory("seatview");
    // Lands alone, so the game is soon over: a player runs out of cards.
    Path deck = Files.writeString(dir.resolve("lands.txt"), "7 Island\n");
    String where = "Forge's AI in seat " + ai + ", files kept in " + dir;
    String seat1 = (ai == 1 ? "Ada AI " : "Ada a ") + deck;
    // Both seats are named as people's, and Forge's AI stays Forge's AI.
    run(dir, 1, seat1, (ai == 2 ? "Ben AI " : "Ben b ") + deck, "admin 1 2", where);
    assertTrue(Files.exists(dir.resolve("seat" + (3 - ai) + ".jsonl.gz")), "no views: " + where);
    assertFalse(Files.exists(dir.resolve("seat" + ai + ".jsonl.gz")), "views of an AI: " + where);
    delete(dir);
  }

  private static void delete(Path dir) throws IOException {
    try (var files = Files.newDirectoryStream(dir)) {
      for (Path f : files) Files.delete(f);
    }
    Files.delete(dir);
  }

  private static List<String> views(Path dir, int seat) throws IOException {
    try (var in =
        new BufferedReader(
            new InputStreamReader(
                new GZIPInputStream(Files.newInputStream(dir.resolve("seat" + seat + ".jsonl.gz"))),
                StandardCharsets.UTF_8))) {
      return in.lines().toList();
    }
  }

  private void compare(Path dir, int seat, boolean person, String where) throws IOException {
    List<String> views = views(dir, seat);
    assertFalse(views.isEmpty(), "no views: " + where);
    String transcript = Files.readString(dir.resolve("seat" + seat + ".txt"));
    int from = SeatText.check(transcript, views, where + "\nseat " + seat);
    for (String view : views) {
      Map<String, Object> read = SeatText.map(Json.read(view));
      Map<String, Object> q = SeatText.map(read.get("question"));
      // The table's numbers, for a person who is asked what a pilot would ask facts for.
      boolean asked = person && List.of("priority", "attack", "block").contains(q.get("kind"));
      assertEquals(asked, read.containsKey("worked"), where + "\nseat " + seat + ": " + view);
      if (asked)
        assertFalse(
            SeatText.map(read.get("worked")).containsKey("failed"),
            where + "\nseat " + seat + ": " + view);
      came.merge("q" + q.get("kind"), 1, Integer::sum);
      for (Object c : SeatText.list(q, "choices"))
        came.merge("c" + SeatText.map(c).get("kind"), 1, Integer::sum);
    }
    List<String> text = List.of(transcript.split("\n"));
    for (String line : text.subList(from, text.size()))
      assertFalse(
          line.startsWith("? ") || line.startsWith("== "),
          "a question without a view: " + where + "\nseat " + seat + ": " + line);
  }
}
