// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.zip.GZIPInputStream;
import org.junit.jupiter.api.Test;

/**
 * Whole games in which both seats answer at random. SEATVIEW_GAMES says how many, 2 without it. How
 * often each kind of question and choice came up is in build/random-games.txt.
 */
class RandomGamesTest {
  private static final List<String> QUESTIONS =
      List.of("priority", "attack", "block", "choose", "name");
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
          "player",
          "text");

  private final Map<String, Integer> came = new ConcurrentHashMap<>();
  private final Set<Process> running = ConcurrentHashMap.newKeySet();

  @Test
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
        all.add(
            pool.submit(
                () -> {
                  play(a, b);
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

  private void play(String deckA, String deckB) throws Exception {
    Path dir = Files.createTempDirectory("seatview");
    // Given, so that a game that never ends can still say how it was dealt.
    long seed = ThreadLocalRandom.current().nextLong();
    String where = deckA + " against " + deckB + ", seed " + seed + ", files kept in " + dir;
    run(dir, seed, "Ada a " + deckA, "Ben b " + deckB, where);
    Path result = dir.resolve("result.txt");
    if (!Files.exists(result))
      fail("no result: " + where + "\n" + Files.readString(dir.resolve("err.log")));
    String told = Files.readString(result);
    if (!told.contains("GAME OVER")) fail("the game failed: " + where + "\n" + told);
    for (int seat = 1; seat <= 2; seat++) compare(dir, seat, where + "\n" + told);
    delete(dir);
  }

  /** Plays one game in a process of its own. */
  private void run(Path dir, long seed, String seat1, String seat2, String where) throws Exception {
    // Port 0 is any free one.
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
                "-Dport=0",
                "-Dseed=" + seed,
                "-Ddir=" + dir,
                "-Dres=" + System.getProperty("res"),
                "-Dempty=" + System.getProperty("empty"),
                "-cp",
                System.getProperty("java.class.path"),
                Duel.class.getName())
            .redirectOutput(dir.resolve("out.log").toFile())
            .redirectError(dir.resolve("err.log").toFile());
    // Again if the port was taken. Port 0 is picked by the system, so that is not expected.
    for (int again = 3; ; again--) {
      Process p = command.start();
      running.add(p);
      try {
        try (var in = p.getOutputStream()) {
          in.write((seat1 + "\n" + seat2 + "\nadmin\n").getBytes(StandardCharsets.UTF_8));
        }
        // Before Gradle gives up on the tests, which would not say which game it was.
        if (!p.waitFor(40, TimeUnit.SECONDS)) fail("the game did not end: " + where);
      } finally {
        p.destroyForcibly();
        running.remove(p);
      }
      Path said = dir.resolve("err.log");
      if (again == 0
          || Files.exists(dir.resolve("result.txt"))
          || !new String(Files.readAllBytes(said), StandardCharsets.UTF_8)
              .contains("java.net.BindException: Address already in use")) return;
    }
  }

  /** Forge's AI has one seat, and no view file is written for it. */
  private void playAgainstForgesAi(int ai) throws Exception {
    Path dir = Files.createTempDirectory("seatview");
    // Lands alone, so the game is soon over: a player runs out of cards.
    Path deck = Files.writeString(dir.resolve("lands.txt"), "7 Island\n");
    String where = "Forge's AI in seat " + ai + ", files kept in " + dir;
    String seat1 = (ai == 1 ? "Ada AI " : "Ada a ") + deck;
    run(dir, 1, seat1, (ai == 2 ? "Ben AI " : "Ben b ") + deck, where);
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

  private void compare(Path dir, int seat, String where) throws IOException {
    List<String> views;
    try (var in =
        new BufferedReader(
            new InputStreamReader(
                new GZIPInputStream(Files.newInputStream(dir.resolve("seat" + seat + ".jsonl.gz"))),
                StandardCharsets.UTF_8))) {
      views = in.lines().toList();
    }
    assertFalse(views.isEmpty(), "no views: " + where);
    String transcript = Files.readString(dir.resolve("seat" + seat + ".txt"));
    int from = SeatText.check(transcript, views, where + "\nseat " + seat);
    for (String view : views) {
      Map<String, Object> q = SeatText.map(SeatText.map(Json.read(view)).get("question"));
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
