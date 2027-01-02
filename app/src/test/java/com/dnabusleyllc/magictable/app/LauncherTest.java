// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.TableTest.alive;
import static com.dnabusleyllc.magictable.app.TableTest.games;
import static com.dnabusleyllc.magictable.app.TableTest.tell;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static com.dnabusleyllc.magictable.app.TableTest.untilFile;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.io.OutputStream;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.LockSupport;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.Execution;
import org.junit.jupiter.api.parallel.ExecutionMode;
import org.junit.jupiter.api.parallel.ResourceLock;
import org.junit.jupiter.api.parallel.Resources;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

// Most tests wait for the games of a set, so they run side by side.
@Execution(ExecutionMode.CONCURRENT)
class LauncherTest {
  private static final String DECKS = "Pick a deck for both players.";
  private static final String PILOTS =
      "That pilot is not available. If it is a local model, check that its server is running.";
  private static final String GAMES = "Choose between 1 and 100 games.";
  private static final String VOTES = "Choose 1, 3 or 5 votes.";
  private static final String BUSY = "A game is already running. Stop it first.";

  @TempDir Path temp;

  private interface Scenario {
    void run(Path folder, Launcher launcher) throws Exception;
  }

  /** Again, if another process took a game's port. Tests run side by side, so that can happen. */
  private void with(Scenario scenario) throws Exception {
    with("folder", scenario);
  }

  private void with(String name, Scenario scenario) throws Exception {
    for (int again = 3; ; again--) {
      Path folder = TableTest.standIn(temp.resolve(name + again));
      Launcher launcher = new Launcher(folder);
      try {
        scenario.run(folder, launcher);
        return;
      } catch (Exception | AssertionError e) {
        if (again == 0 || !TableTest.portTaken(text(launcher, "error"))) {
          throw e;
        }
      } finally {
        launcher.close();
      }
    }
  }

  static JsonNode json(String text) {
    return Games.JSON.readTree(text);
  }

  /** What the page sends, for a set of so many games. */
  static ObjectNode asked(int games) {
    return (ObjectNode)
        json(
            "{\"deck_a\": \"red\", \"deck_b\": \"auras\", \"ada\": \"ai\", \"ben\": \"ai\","
                + " \"games\": "
                + games
                + ", \"votes\": 5, \"help\": true}");
  }

  private static String text(Launcher launcher, String field) {
    return launcher.options().get(field).asString();
  }

  private static boolean running(Launcher launcher) {
    return launcher.options().get("running").asBoolean();
  }

  private static void untilOver(Launcher launcher) throws InterruptedException {
    until("the end of the set", () -> !running(launcher));
  }

  private static ObjectNode live(Launcher launcher) {
    return launcher.shown("live", 0, 0);
  }

  /** While its first game waits, the set stays as it is. */
  private static void startWaiting(Path folder, Launcher launcher, int games) throws Exception {
    assertEquals("", launcher.start(asked(games)));
    untilFile(folder, "waiting-1");
  }

  private static long pid(Path folder, int game) throws IOException {
    return Long.parseLong(Files.readString(folder.resolve("decks/pid-" + game)));
  }

  /** The folders of the games, in the order of their numbers. */
  private static List<Path> numbered(Path folder) throws IOException {
    return games(folder).stream()
        .sorted(Comparator.comparing(g -> g.getFileName().toString().split("-")[2]))
        .toList();
  }

  /** The `n`th game that was made. */
  private static JsonNode summary(Path folder, int n) throws IOException {
    return TableTest.summary(numbered(folder).get(n - 1));
  }

  private static String mismatch(Path folder) {
    return "The card data is not unpacked, or does not match runtime.zip. In "
        + folder
        + ", run: python3 -c \"import runtime; runtime.ready()\"";
  }

  private static void refused(Launcher launcher, String message, String field, String... values) {
    for (String value : values) {
      ObjectNode asked = asked(3);
      if (value == null) {
        asked.remove(field);
      } else {
        asked.set(field, json(value));
      }
      assertEquals(message, launcher.start(asked), field + " " + value);
    }
  }

  @Test
  void wrongValues() throws Exception {
    with(
        (folder, launcher) -> {
          for (String body : List.of("[]", "[\"red\"]", "1", "null", "\"red\"", "true", "{}")) {
            assertEquals(DECKS, launcher.start(json(body)), body);
          }
          for (String deck : List.of("deck_a", "deck_b")) {
            refused(
                launcher,
                DECKS,
                deck,
                null,
                "null",
                "1",
                "\"\"",
                "\"Red\"",
                "\"red.txt\"",
                "\"../decks/red\"",
                "[\"red\"]",
                "{\"red\": 1}");
          }
          for (String pilot : List.of("ada", "ben")) {
            refused(
                launcher,
                PILOTS,
                pilot,
                null,
                "null",
                "1",
                "\"\"",
                "\"AI\"",
                "\"ME\"",
                "\"local:tiny\"",
                "[\"ai\"]",
                "{\"ai\": 1}");
          }
          refused(
              launcher,
              GAMES,
              "games",
              null,
              "null",
              "0",
              "101",
              "-1",
              "1.0",
              "1e0",
              "2.5",
              "\"1\"",
              "true",
              "4294967297",
              "99999999999999999999");
          refused(
              launcher,
              VOTES,
              "votes",
              null,
              "null",
              "0",
              "2",
              "4",
              "6",
              "7",
              "1.0",
              "true",
              "\"1\"",
              "4294967297");
          // The first wrong one decides.
          ObjectNode all = asked(0).put("votes", 2).put("ada", "local:x").put("deck_a", "x");
          assertEquals(DECKS, launcher.start(all));
          assertEquals(PILOTS, launcher.start(all.put("deck_a", "red")));
          assertEquals(GAMES, launcher.start(all.put("ada", "ai")));
          Files.writeString(folder.resolve("runtime/.stamp"), "old\n");
          assertEquals(VOTES, launcher.start(all.put("games", 1)));
          assertEquals(mismatch(folder), launcher.start(all.put("votes", 1)));
          assertFalse(running(launcher));
          assertEquals("", text(launcher, "note"));
          assertEquals("", text(launcher, "error"));
          assertFalse(Files.exists(folder.resolve("games")));
          Files.writeString(
              folder.resolve("runtime/.stamp"), TableTest.sha256("a small archive") + "\n");
          // Both ends of each limit start a set, and help is not checked.
          tell(folder, "silent", "");
          for (String fine :
              List.of(
                  "{\"games\": 1, \"votes\": 1}",
                  "{\"games\": 100, \"votes\": 3, \"help\": \"x\"}")) {
            ObjectNode asked = asked(3);
            asked.remove("help");
            asked.setAll((ObjectNode) json(fine));
            assertEquals("", launcher.start(asked), fine);
            assertTrue(running(launcher));
            // Once the table is made, it looks at the card data no more.
            untilFile(folder, "pid-1");
            // A wrong value and the card data come before the set that is running.
            assertEquals(GAMES, launcher.start(asked(0)));
            Files.writeString(folder.resolve("runtime/.stamp"), "old\n");
            assertEquals(mismatch(folder), launcher.start(asked(1)));
            Files.writeString(
                folder.resolve("runtime/.stamp"), TableTest.sha256("a small archive") + "\n");
            assertEquals(BUSY, launcher.start(asked(1)));
            launcher.stop();
            untilOver(launcher);
            Files.delete(folder.resolve("decks/pid-1"));
          }
        });
  }

  @Test
  void oneSetAtATime() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "silent", "");
          ExecutorService pool = Executors.newFixedThreadPool(20);
          try {
            List<Future<String>> all = new ArrayList<>();
            CountDownLatch ready = new CountDownLatch(20);
            // While this holds the lock, none of them can see whether a set is running.
            synchronized (launcher) {
              for (int i = 0; i < 20; i++) {
                all.add(
                    pool.submit(
                        () -> {
                          ready.countDown();
                          ready.await();
                          return launcher.start(asked(1));
                        }));
              }
              assertTrue(ready.await(20, TimeUnit.SECONDS));
              Thread.sleep(500);
              assertEquals(
                  0, all.stream().filter(Future::isDone).count(), "a start did not wait for it");
            }
            List<String> answers = new ArrayList<>();
            for (Future<String> each : all) {
              answers.add(each.get(30, TimeUnit.SECONDS));
            }
            assertEquals(1, answers.stream().filter(""::equals).count(), answers.toString());
            assertEquals(19, answers.stream().filter(BUSY::equals).count(), answers.toString());
          } finally {
            pool.shutdownNow();
          }
          untilFile(folder, "pid");
          assertEquals(1, games(folder).size());
          // Its thread does not keep the app from ending. Other tests run beside this one and have
          // threads of their own in the launcher, so only those with its name count.
          List<Thread> sets =
              Thread.getAllStackTraces().keySet().stream()
                  .filter(t -> t.getName().equals("games"))
                  .toList();
          assertFalse(sets.isEmpty());
          assertTrue(sets.stream().allMatch(Thread::isDaemon));
        });
  }

  @Test
  void setOfGames() throws Exception {
    with(
        (folder, launcher) -> {
          assertEquals(
              "{\"launch\":true,\"running\":false,\"note\":\"\",\"error\":\"\",\"decks\":[{\"id\":\"auras\",\"name\":\"Mono-White"
                  + " Auras\"},{\"id\":\"control\",\"name\":\"Dimir"
                  + " Control\"},{\"id\":\"my_deck\",\"name\":\"my deck\"},"
                  + "{\"id\":\"red\",\"name\":\"Mono-Red\"}],\"models\":[],\"person\":true,\"builder\":true,"
                  + "\"formats\":[{\"id\":\"brawl\",\"name\":\"Brawl\",\"decks\":[]},"
                  + "{\"id\":\"commander\",\"name\":\"Commander\",\"decks\":[]}],\"coach\":true}",
              launcher.options().toString());
          assertNull(live(launcher));
          tell(folder, "wait", "2");
          tell(folder, "result-2", "seed 1\nGAME OVER. Winner: draw on turn 30 | Ada life 1\n");
          tell(folder, "result-3", "seed 1\nGAME CRASHED: boom");
          tell(folder, "hold-1", "");
          assertEquals("", launcher.start(asked(3)));
          assertTrue(running(launcher));
          String[] records = {"", "Ada 1, Ben 0", "Ada 1, Ben 0"};
          String[] errors = {"", "", "Game 2 was not finished: Ada life 1"};
          for (int k = 1; k <= 3; k++) {
            untilFile(folder, "pid-" + k);
            assertEquals("Game " + k + " of 3", text(launcher, "note"));
            Files.deleteIfExists(folder.resolve("decks/hold-1"));
            untilFile(folder, "waiting-" + k);
            assertEquals("Game " + k + " of 3", text(launcher, "note"));
            assertTrue(running(launcher));
            assertEquals(errors[k - 1], text(launcher, "error"));
            assertEquals(records[k - 1], live(launcher).get("record").asString(), "game " + k);
            assertEquals("", live(launcher).get("over").asString());
            tell(folder, "go-" + k, "");
          }
          untilOver(launcher);
          assertEquals("", text(launcher, "note"));
          assertEquals("Game 3 was not finished: GAME CRASHED: boom", text(launcher, "error"));
          assertEquals("Ada 1, Ben 0", live(launcher).get("record").asString());
          assertEquals(
              "Finished: 3 of 3 games. Final score: Ada 1, Ben 0, draws 1, not counted 1.",
              live(launcher).get("over").asString());
          assertEquals(3, games(folder).size());
          for (int k = 1; k <= 3; k++) {
            assertEquals(k, summary(folder, k).get("game").asInt());
            assertFalse(alive(pid(folder, k)));
          }
          // Too long to wait for, so read from the source.
          assertTrue(
              Files.readString(
                      Path.of("src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"))
                  .contains("Duration.ofMinutes(30)"),
              "a game has 30 minutes");
          // The next set begins with nothing of this one.
          tell(folder, "hold", "");
          assertEquals("", launcher.start(asked(2)));
          assertEquals("", text(launcher, "error"));
          assertEquals("", live(launcher).get("record").asString());
          assertEquals("", live(launcher).get("over").asString());
          launcher.stop();
          untilOver(launcher);
          assertEquals("", live(launcher).get("over").asString());
        });
  }

  @Test
  void newestGameIsLive() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "wait", "2");
          tell(folder, "hold-2", "");
          startWaiting(folder, launcher, 2);
          String first = live(launcher).get("id").asString();
          assertTrue(live(launcher).get("live").asBoolean());
          assertEquals(first, launcher.shown(first, 0, 0).get("id").asString());
          assertNull(launcher.shown("nothing", 0, 0));
          tell(folder, "go-1", "");
          untilFile(folder, "pid-2");
          assertEquals(first, live(launcher).get("id").asString());
          assertFalse(live(launcher).get("live").asBoolean());
          assertEquals("Ada 1, Ben 0", live(launcher).get("record").asString());
          assertNull(launcher.shown(first, 0, 0), "it means the saved file");
          Files.delete(folder.resolve("decks/hold-2"));
          untilFile(folder, "waiting-2");
          String second = live(launcher).get("id").asString();
          assertNotEquals(first, second);
          assertTrue(live(launcher).get("live").asBoolean());
          assertNull(launcher.shown(first, 0, 0));
          assertEquals(second, launcher.shown(second, 0, 0).get("id").asString());
          assertEquals(1, launcher.shown("live", 1, 0).get("frames").size());
          tell(folder, "go-2", "");
          untilOver(launcher);
          assertEquals(second, live(launcher).get("id").asString());
          assertFalse(live(launcher).get("live").asBoolean());
          assertNull(launcher.shown(second, 0, 0));
          assertEquals(
              List.of(
                  "label", "decks", "pilots", "help", "result", "ended", "id",
                  "live", "frames", "feed",
                  "cards", "record", "over"),
              List.copyOf(live(launcher).propertyNames()));
          // A set that follows another behaves the same.
          Files.delete(folder.resolve("decks/go-1"));
          tell(folder, "hold-1", "");
          assertEquals("", launcher.start(asked(1)));
          assertEquals(second, live(launcher).get("id").asString());
          assertFalse(live(launcher).get("live").asBoolean());
          assertEquals("", live(launcher).get("record").asString());
          assertEquals("", live(launcher).get("over").asString());
          Files.delete(folder.resolve("decks/waiting-1"));
          Files.delete(folder.resolve("decks/hold-1"));
          untilFile(folder, "waiting-1");
          assertNotEquals(second, live(launcher).get("id").asString());
          assertTrue(live(launcher).get("live").asBoolean());
        });
  }

  /** The set of three has ended after its first game, and the next Start works. */
  private static void assertBroken(Path folder, Launcher launcher, String error) throws Exception {
    untilOver(launcher);
    assertEquals(error, text(launcher, "error"));
    assertEquals("", text(launcher, "note"));
    assertEquals(
        "Stopped early: 1 of 3 games. Final score: Ada 1, Ben 0.",
        live(launcher).get("over").asString());
  }

  private static void assertWorks(Path folder, Launcher launcher) throws Exception {
    assertEquals("", launcher.start(asked(1)));
    assertEquals("", text(launcher, "error"));
    untilOver(launcher);
    assertEquals("", text(launcher, "error"));
    assertEquals(
        "Finished: 1 of 1 games. Final score: Ada 1, Ben 0.",
        live(launcher).get("over").asString());
  }

  @Test
  void brokenTableEndsTheSet() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "early-2", "no cards\n");
          assertEquals("", launcher.start(asked(3)));
          assertBroken(folder, launcher, "The table did not start:\nno cards\n");
          // The second game never began, so the first is still the newest.
          assertEquals(
              games(folder).stream()
                  .map(g -> g.getFileName().toString())
                  .filter(n -> n.split("-")[2].equals("1"))
                  .findFirst()
                  .orElseThrow(),
              live(launcher).get("id").asString());
          assertEquals(2, games(folder).size());
          Files.delete(folder.resolve("decks/early-2"));
          assertWorks(folder, launcher);
        });
  }

  @Test
  void refusedTableEndsTheSet() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "wait-1", "2");
          startWaiting(folder, launcher, 3);
          Path deck = folder.resolve("decks/auras.txt");
          Files.delete(deck);
          tell(folder, "go-1", "");
          assertBroken(
              folder,
              launcher,
              "Pick a deck for both players, with --deck-a=NAME and --deck-b=NAME. There are:"
                  + " control, my_deck, red.");
          Files.writeString(deck, "60 Plains\n");
          Files.delete(folder.resolve("decks/go-1"));
          Files.delete(folder.resolve("decks/waiting-1"));
          startWaiting(folder, launcher, 3);
          Files.writeString(folder.resolve("runtime/.stamp"), "old\n");
          tell(folder, "go-1", "");
          assertBroken(folder, launcher, mismatch(folder));
        });
  }

  @Test
  void otherFailuresEndTheSet() throws Exception {
    with(
        (folder, launcher) -> {
          // A turn that is no int: a failure nobody planned for.
          tell(folder, "result-2", "GAME OVER. Winner: Ada on turn 99999999999999999999\n");
          assertEquals("", launcher.start(asked(3)));
          untilOver(launcher);
          String error = text(launcher, "error");
          assertTrue(
              error.startsWith("Something went wrong: java.lang.NumberFormatException"), error);
          assertEquals(
              "Stopped early: 1 of 3 games. Final score: Ada 1, Ben 0.",
              live(launcher).get("over").asString());
          Files.delete(folder.resolve("decks/result-2"));
          assertWorks(folder, launcher);
          // No folder for the games.
          TableTest.deleteNewGames(folder, List.of());
          Files.delete(folder.resolve("games"));
          Files.writeString(folder.resolve("games"), "a file where the folder should be");
          assertEquals("", launcher.start(asked(3)));
          untilOver(launcher);
          assertTrue(text(launcher, "error").startsWith("Something went wrong: "));
          assertEquals("", text(launcher, "note"));
          Files.delete(folder.resolve("games"));
          assertWorks(folder, launcher);
        });
  }

  @Test
  void unwritableFiles() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "wait", "2");
          startWaiting(folder, launcher, 1);
          Path summary = games(folder).get(0).resolve("summary.json");
          // A pipe: the summary is not written until it is read.
          assertEquals(0, new ProcessBuilder("mkfifo", summary.toString()).start().waitFor());
          tell(folder, "go", "");
          until(
              "the replay",
              () -> Files.exists(summary.resolveSibling("replay.json.gz")) || !running(launcher));
          Thread.sleep(300);
          assertTrue(live(launcher).get("live").asBoolean(), "before the files are there");
          Files.readAllBytes(summary);
          untilOver(launcher);
          assertFalse(live(launcher).get("live").asBoolean());
          // A folder: it cannot be written at all.
          TableTest.deleteNewGames(folder, List.of());
          Files.delete(folder.resolve("decks/go"));
          Files.delete(folder.resolve("decks/waiting-1"));
          startWaiting(folder, launcher, 3);
          Files.createDirectories(games(folder).get(0).resolve("summary.json"));
          tell(folder, "go", "");
          untilOver(launcher);
          String error = text(launcher, "error");
          assertTrue(error.startsWith("Something went wrong: "), error);
          assertTrue(error.contains("summary.json"), error);
          assertEquals("", live(launcher).get("over").asString());
          // While the next game is prepared, the page still has the one that failed.
          String failed = live(launcher).get("id").asString();
          Files.delete(folder.resolve("decks/pid-1"));
          tell(folder, "hold-1", "");
          assertEquals("", launcher.start(asked(1)));
          untilFile(folder, "pid-1");
          assertEquals(failed, live(launcher).get("id").asString());
          launcher.stop();
          untilOver(launcher);
          Files.delete(folder.resolve("decks/hold-1"));
          TableTest.deleteNewGames(folder, List.of());
          assertWorks(folder, launcher);
        });
  }

  /** Not only exceptions: an Error too is said, and the next Start works. */
  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void anErrorEndsTheSet() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "result", "GAME OVER. Winner: Ada on turn 9 | break here\n");
          PrintStream out = System.out;
          // Only the line of this test's game: others print beside it.
          System.setOut(
              new PrintStream(out, true) {
                @Override
                public void println(String line) {
                  if (line.contains("break here")) {
                    throw new AssertionError("broken");
                  }
                  super.println(line);
                }
              });
          try {
            assertEquals("", launcher.start(asked(3)));
            untilOver(launcher);
          } finally {
            System.setOut(out);
          }
          assertEquals(
              "Something went wrong: java.lang.AssertionError: broken", text(launcher, "error"));
          Files.delete(folder.resolve("decks/result"));
          assertWorks(folder, launcher);
        });
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void printsThePlayersOwnTurn() throws Exception {
    with(
        (folder, launcher) -> {
          // The detail marks the lines of this test's games: others print beside them.
          tell(folder, "result-1", "GAME OVER. Winner: Ben on turn 13 | own turns |\n");
          // Ada takes an extra turn, so only the log can tell that this is Ada's third.
          tell(folder, "result-2", "GAME OVER. Winner: Ben on turn 3 | own turns |\n");
          tell(folder, "gamelog-2", "Turn: Turn 1 (Ada)\nTurn: Turn 2 (Ada)\nTurn: Turn 3 (Ada)\n");
          // No turns in the log.
          tell(folder, "result-3", "GAME OVER. Winner: Ada on turn 8 | own turns |\n");
          tell(folder, "gamelog-3", "");
          List<String> lines =
              printed(
                  () -> {
                    assertEquals("", launcher.start(asked(3)));
                    untilOver(launcher);
                  });
          assertEquals(
              List.of(
                  "Game 1: Ben, Ben's turn 7 (own turns)",
                  "Game 2: Ben, Ada's turn 3 (own turns)",
                  "Game 3: Ada (own turns)"),
              lines);
          assertEquals(
              "Finished: 3 of 3 games. Final score: Ada 1, Ben 2.",
              live(launcher).get("over").asString());
        });
  }

  private interface Act {
    void run() throws Exception;
  }

  /** The lines that are printed meanwhile and contain "own turns". */
  private static List<String> printed(Act act) throws Exception {
    List<String> lines = new CopyOnWriteArrayList<>();
    PrintStream out = System.out;
    System.setOut(
        new PrintStream(out, true) {
          @Override
          public void println(String line) {
            if (line.contains("own turns")) {
              lines.add(line);
            }
            super.println(line);
          }
        });
    try {
      act.run();
    } finally {
      System.setOut(out);
    }
    return lines;
  }

  /** Stop while the log of a game that is over is being read: the game counts, without a line. */
  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void noLineAfterStopWhileTheLogIsRead() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "wait", "2");
          tell(folder, "result", "GAME OVER. Winner: Ben on turn 4 | own turns |\n");
          ExecutorService pool = Executors.newSingleThreadExecutor();
          try {
            List<String> lines =
                printed(
                    () -> {
                      startWaiting(folder, launcher, 3);
                      // A pipe: whoever reads the log waits until it is written.
                      Path log = games(folder).get(0).resolve("gamelog.txt");
                      assertEquals(
                          0, new ProcessBuilder("mkfifo", log.toString()).start().waitFor());
                      tell(folder, "go", "");
                      // Opens when the log is being read.
                      try (OutputStream pipe =
                          pool.submit(() -> Files.newOutputStream(log)).get(20, TimeUnit.SECONDS)) {
                        pool.submit(launcher::stop).get(20, TimeUnit.SECONDS);
                        pipe.write("Turn: Turn 1 (Ben)\n".getBytes(StandardCharsets.UTF_8));
                      }
                      untilOver(launcher);
                    });
            assertEquals(List.of(), lines);
          } finally {
            pool.shutdownNow();
          }
          assertEquals(
              "Stopped early: 1 of 3 games. Final score: Ada 0, Ben 1.",
              live(launcher).get("over").asString());
          assertEquals(1, games(folder).size());
        });
  }

  @Test
  void stopEndsTheSet() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "wait", "2");
          startWaiting(folder, launcher, 3);
          // While this holds the lock, the set cannot go on.
          synchronized (launcher) {
            // Stop takes this lock, as making the next table known does. So does each poll of the
            // page, so that it never sees half of a change.
            List<Thread> others =
                List.of(
                    new Thread(launcher::stop),
                    new Thread(launcher::options),
                    new Thread(() -> launcher.shown("live", 0, 0)));
            others.forEach(Thread::start);
            for (Thread other : others) {
              other.join(100);
              assertTrue(other.isAlive(), "it does not take the lock");
            }
            assertEquals("", launcher.stop());
            assertEquals("Stopping", text(launcher, "note"));
            assertTrue(running(launcher));
            assertEquals(BUSY, launcher.start(asked(1)));
          }
          untilOver(launcher);
          assertEquals("void", summary(folder, 1).get("winner").asString());
          assertEquals("stopped", summary(folder, 1).get("detail").asString());
          assertFalse(alive(pid(folder, 1)));
          assertEquals(1, games(folder).size());
          assertEquals("", text(launcher, "note"));
          assertEquals("", text(launcher, "error"));
          assertEquals("Ada 0, Ben 0", live(launcher).get("record").asString());
          assertEquals("", live(launcher).get("over").asString());
          Files.delete(folder.resolve("decks/wait"));
          assertWorks(folder, launcher);
          // During the second game.
          Path other = TableTest.standIn(folder.resolveSibling(folder.getFileName() + "-second"));
          Launcher second = new Launcher(other);
          try {
            tell(other, "wait-2", "2");
            assertEquals("", second.start(asked(3)));
            untilFile(other, "waiting-2");
            second.stop();
            untilOver(second);
            assertEquals(
                "Stopped early: 1 of 3 games. Final score: Ada 1, Ben 0.",
                live(second).get("over").asString());
            assertEquals("", text(second, "error"));
            assertEquals(2, games(other).size());
            assertFalse(alive(pid(other, 2)));
          } finally {
            second.close();
          }
        });
  }

  @Test
  void stopBetweenTwoGames() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "wait", "2");
          startWaiting(folder, launcher, 3);
          synchronized (launcher) {
            tell(folder, "go-1", "");
            until(
                "the first game",
                () -> {
                  try {
                    return Files.exists(numbered(folder).get(0).resolve("summary.json"));
                  } catch (IOException e) {
                    return false;
                  }
                });
            launcher.stop();
            // A pipe: a table that is made now would wait for it for ever.
            Path stamp = folder.resolve("runtime/.stamp");
            Files.delete(stamp);
            assertEquals(0, new ProcessBuilder("mkfifo", stamp.toString()).start().waitFor());
          }
          untilOver(launcher);
          assertEquals(
              "Stopped early: 1 of 3 games. Final score: Ada 1, Ben 0.",
              live(launcher).get("over").asString());
          assertEquals("", text(launcher, "note"));
          assertEquals(1, games(folder).size());
        });
  }

  /** Stop while the next table is being made, and not yet known. */
  @Test
  void stopWhileATableIsMade() throws Exception {
    with(
        (folder, launcher) -> {
          Path stamp = folder.resolve("runtime/.stamp");
          synchronized (launcher) {
            assertEquals("", launcher.start(asked(3)));
            assertEquals("Getting ready", text(launcher, "note"));
            assertTrue(running(launcher));
            // A pipe: the table's look at the card data waits until something is written.
            Files.delete(stamp);
            assertEquals(0, new ProcessBuilder("mkfifo", stamp.toString()).start().waitFor());
          }
          ExecutorService pool = Executors.newSingleThreadExecutor();
          try {
            // Opens when the other end does.
            try (OutputStream pipe =
                pool.submit(() -> Files.newOutputStream(stamp)).get(20, TimeUnit.SECONDS)) {
              launcher.stop();
              pipe.write(TableTest.sha256("a small archive").getBytes(StandardCharsets.UTF_8));
            }
            untilOver(launcher);
          } finally {
            pool.shutdownNow();
          }
          assertEquals("", text(launcher, "error"));
          assertFalse(Files.exists(folder.resolve("games")));
          assertFalse(Files.exists(folder.resolve("decks/pid")));
        });
  }

  @Test
  void stopEarlyLateAndForNothing() throws Exception {
    with(
        (folder, launcher) -> {
          String before = launcher.options().toString();
          assertEquals("", launcher.stop());
          assertEquals(before, launcher.options().toString());
          assertNull(live(launcher));
          // Before the table is ready.
          tell(folder, "silent", "");
          assertEquals("", launcher.start(asked(3)));
          untilFile(folder, "pid-1");
          launcher.stop();
          untilOver(launcher);
          assertEquals("", text(launcher, "error"));
          assertEquals(1, games(folder).size());
          assertFalse(Files.exists(games(folder).get(0).resolve("replay.json.gz")));
          assertFalse(Files.exists(games(folder).get(0).resolve("summary.json")));
          assertFalse(alive(pid(folder, 1)));
          assertNull(live(launcher));
          // Without a set, it changes nothing.
          Files.delete(folder.resolve("decks/silent"));
          assertEquals("", launcher.stop());
          assertEquals("", text(launcher, "note"));
          assertWorks(folder, launcher);
          String said = live(launcher).toString();
          assertEquals("", launcher.stop());
          assertEquals("", text(launcher, "note"));
          assertEquals(said, live(launcher).toString());
          // The result is written already.
          TableTest.deleteNewGames(folder, List.of());
          Files.delete(folder.resolve("decks/pid-1"));
          tell(folder, "wait", "2");
          tell(folder, "first", "");
          tell(folder, "result", "GAME OVER. Winner: Ben on turn 4 | Ada life 0 | Ben life 3 |\n");
          startWaiting(folder, launcher, 3);
          launcher.stop();
          untilOver(launcher);
          assertEquals("Ben", summary(folder, 1).get("winner").asString());
          assertEquals("Ada 0, Ben 1", live(launcher).get("record").asString());
          assertEquals(
              "Stopped early: 1 of 3 games. Final score: Ada 0, Ben 1.",
              live(launcher).get("over").asString());
        });
  }

  @Test
  void closeWaitsForTheFiles() throws Exception {
    with(
        (folder, launcher) -> {
          launcher.close(); // Without a set.
          tell(folder, "wait", "2");
          startWaiting(folder, launcher, 3);
          launcher.close();
          assertFalse(running(launcher));
          assertEquals("stopped", summary(folder, 1).get("detail").asString());
          assertFalse(alive(pid(folder, 1)));
          assertEquals(1, games(folder).size());
        });
  }

  @Test
  void closeKillsAGameThatDoesNotEnd() throws Exception {
    with(
        (folder, launcher) -> {
          tell(folder, "silent", "");
          assertEquals("", launcher.start(asked(1)));
          untilFile(folder, "pid-1");
          // A pipe that is never written to holds play() where it cannot be told to stop.
          Path said = games(folder).get(0).resolve("out.txt");
          Files.delete(said);
          assertEquals(0, new ProcessBuilder("mkfifo", said.toString()).start().waitFor());
          ExecutorService pool = Executors.newSingleThreadExecutor();
          try {
            try (OutputStream pipe =
                pool.submit(() -> Files.newOutputStream(said)).get(20, TimeUnit.SECONDS)) {
              long from = System.nanoTime();
              launcher.close();
              long waited = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - from);
              assertTrue(waited >= 4900 && waited < 9000, "waited " + waited);
              assertFalse(alive(pid(folder, 1)));
              assertTrue(running(launcher));
            }
            untilOver(launcher);
          } finally {
            pool.shutdownNow();
          }
        });
  }

  private static ObjectNode person(String ada, String ben) {
    ObjectNode asked = asked(1);
    asked.put("ada", ada).put("ben", ben);
    return asked;
  }

  private static final String ONE_SEAT = "Only one seat can be yours for now.";
  private static final String ONE_GAME = "With a person in a seat, play one game at a time.";

  private static String[] stdin(Path folder) throws IOException {
    return Files.readString(folder.resolve("decks/stdin")).split("\n");
  }

  @Test
  void startsWithAPerson() throws Exception {
    with(
        (folder, launcher) -> {
          assertTrue(launcher.options().get("person").asBoolean());
          assertEquals(
              List.of(
                  "launch",
                  "running",
                  "note",
                  "error",
                  "decks",
                  "models",
                  "person",
                  "builder",
                  "formats",
                  "coach"),
              List.copyOf(launcher.options().propertyNames()));
          // The order of the checks.
          ObjectNode both = person("me", "me").put("games", 2);
          assertEquals(ONE_SEAT, launcher.start(both));
          assertEquals(PILOTS, launcher.start(both.deepCopy().put("ben", "x")));
          assertEquals(PILOTS, launcher.start(person("mine", "ai")));
          assertEquals(PILOTS, launcher.start(person("ai", "mine")));
          assertEquals(ONE_SEAT, launcher.start(both.deepCopy().put("games", 0)));
          assertEquals(ONE_SEAT, launcher.start(person("me", "me")));
          assertEquals(ONE_GAME, launcher.start(person("me", "ai").put("games", 2)));
          assertEquals(ONE_GAME, launcher.start(person("ai", "me").put("games", 100)));
          assertEquals(
              ONE_GAME, launcher.start(person("ai", "me").put("games", 2).put("votes", 2)));
          assertEquals(GAMES, launcher.start(person("me", "ai").put("games", 0)));
          assertEquals(GAMES, launcher.start(person("me", "ai").put("games", 101)));
          assertEquals(VOTES, launcher.start(person("me", "ai").put("votes", 2)));
          assertFalse(Files.exists(folder.resolve("games")));
          tell(folder, "views", PersonTest.KEEP + "\n");
          for (String[] each :
              new String[][] {{"me", "ai", " 1"}, {"ai", "me", " 2"}, {"ai", "ai", ""}}) {
            assertEquals("", launcher.start(person(each[0], each[1])));
            if (!each[2].isEmpty()) {
              String mine = each[0].equals("me") ? "Ada" : "Ben";
              until(
                  "the question",
                  () -> {
                    ObjectNode shown = launcher.shown("live", 0, 0, mine, 0);
                    return shown != null && shown.path("seat").path("decision").asInt() == 1;
                  });
              assertEquals("", launcher.answer(mine, live(launcher).get("id").asString(), 1, "#0"));
            }
            untilOver(launcher);
            String[] lines = stdin(folder);
            assertEquals(3, lines.length);
            assertTrue(lines[2].matches("[0-9a-f]{16}" + each[2]), lines[2]);
            for (int seat = 0; seat < 2; seat++) {
              String key = each[seat].equals("me") ? "[0-9a-f]{16}" : "AI";
              String name = seat == 0 ? "Ada " : "Ben ";
              assertTrue(lines[seat].matches(name + key + " .*\\.txt"), lines[seat]);
            }
            ObjectNode live = live(launcher);
            assertEquals(!each[2].isEmpty(), live.has("people"));
            assertEquals(
                "["
                    + (each[0].equals("me") ? "\"you\"" : "\"Forge's AI\"")
                    + ","
                    + (each[1].equals("me") ? "\"you\"" : "\"Forge's AI\"")
                    + "]",
                live.get("pilots").toString());
            assertEquals("", text(launcher, "error"));
            Files.deleteIfExists(folder.resolve("decks/answers"));
          }
        });
  }

  private static final String FORMAT = "Pick a format.";

  private static String only(String format) {
    return "Only you and Forge's AI can play " + format + " for now.";
  }

  /** Two decks of the repository for each format with a commander. */
  private static void commanderDecks(Path folder) throws IOException {
    for (String deck :
        List.of("brawl/torbran", "brawl/red", "commander/danitha", "commander/other")) {
      Path file = folder.resolve("decks/" + deck + ".txt");
      Files.createDirectories(file.getParent());
      Files.writeString(file, "Commander\n1 Mountain\n");
    }
  }

  private static ObjectNode format(String format, String a, String b, String ada, String ben) {
    ObjectNode asked = person(ada, ben);
    return asked.put("format", format).put("deck_a", a).put("deck_b", b);
  }

  /** A folder and a launcher of its own, with a deck of each kind, for a part of startsAFormat. */
  private void withDecks(String name, Scenario scenario) throws Exception {
    with(
        name,
        (folder, launcher) -> {
          commanderDecks(folder);
          own(folder, "brawl/Mice", "60 Mountain\n");
          // The stand-in reads and writes beside Ada's deck.
          for (String dir : List.of("", "brawl/", "commander/", "mine/brawl/")) {
            tell(folder, dir + "views", PersonTest.KEEP + "\n");
          }
          scenario.run(folder, launcher);
        });
  }

  @Test
  void startsAFormat() throws Exception {
    String[][] sets = {
      {"brawl", "torbran", "red"},
      {"commander", "danitha", "other"},
      {"brawl", "mine/brawl/Mice", "torbran"},
      {"", "red", "auras"},
      {null, "red", "auras"}
    };
    Map<String, TableTest.Part> parts = new LinkedHashMap<>();
    for (int n = 0; n < sets.length; n++) {
      String[] set = sets[n];
      String folders = "set" + n + "-";
      String format = set[0] == null ? "no format field" : "format \"" + set[0] + "\"";
      parts.put(
          format + ", " + set[1] + " against " + set[2],
          () ->
              withDecks(
                  folders,
                  (folder, launcher) -> {
                    for (String[] each :
                        new String[][] {{"me", "ai", " 1"}, {"ai", "me", " 2"}, {"ai", "ai", ""}}) {
                      ObjectNode asked = format(set[0], set[1], set[2], each[0], each[1]);
                      if (set[0] == null) {
                        asked.remove("format");
                      }
                      assertEquals("", launcher.start(asked), asked.toString());
                      if (!each[2].isEmpty()) {
                        String mine = each[0].equals("me") ? "Ada" : "Ben";
                        until(
                            "the question",
                            () -> {
                              ObjectNode shown = launcher.shown("live", 0, 0, mine, 0);
                              return shown != null
                                  && shown.path("seat").path("decision").asInt() == 1;
                            });
                        assertEquals(
                            "",
                            launcher.answer(mine, live(launcher).get("id").asString(), 1, "#0"));
                      }
                      untilOver(launcher);
                      boolean constructed = set[0] == null || set[0].isEmpty();
                      String beside =
                          constructed
                              ? ""
                              : set[1].startsWith("mine/") ? "mine/brawl/" : set[0] + "/";
                      String[] lines =
                          Files.readString(folder.resolve("decks/" + beside + "stdin")).split("\n");
                      String third = (constructed ? "" : " " + set[0]) + each[2];
                      assertTrue(lines[2].matches("[0-9a-f]{16}" + third), lines[2]);
                      for (int seat = 0; seat < 2; seat++) {
                        String deck = set[1 + seat];
                        String file =
                            deck.startsWith("mine/") || constructed ? deck : set[0] + "/" + deck;
                        assertTrue(lines[seat].endsWith("/decks/" + file + ".txt"), lines[seat]);
                      }
                      assertEquals("", text(launcher, "error"));
                      Files.deleteIfExists(folder.resolve("decks/" + beside + "answers"));
                    }
                  }));
    }
    parts.put(
        "the set of two games",
        () ->
            withDecks(
                "two-",
                (folder, launcher) -> {
                  // A set of games between two of Forge's AIs.
                  assertEquals(
                      "",
                      launcher.start(
                          format("commander", "danitha", "danitha", "ai", "ai").put("games", 2)));
                  untilOver(launcher);
                  String told = Files.readString(folder.resolve("decks/commander/stdin")).strip();
                  assertTrue(told.endsWith(" commander"), told);
                }));
    TableTest.parts(parts);
  }

  /** For the app with friends: the friend's address. */
  private static final String FRIENDS = "https://test.tail1234.ts.net";

  // Spec 097, AC-1

  @Test
  void aFriendPlaysAFormat() throws Exception {
    for (String format : List.of("brawl", "commander")) {
      String deck = format.equals("brawl") ? "torbran" : "danitha";
      for (String[] pilots : new String[][] {{"me", "friend"}, {"friend", "me"}}) {
        Path folder = TableTest.standIn(temp.resolve(format + pilots[0]));
        commanderDecks(folder);
        for (String seat : List.of("Ada", "Ben")) {
          tell(folder, format + "/views-" + seat, PersonTest.KEEP + "\n");
        }
        tell(folder, format + "/pictures", PersonTest.EARLY + "\n");
        Launcher launcher = new Launcher(folder, new Pilots(folder, null), FRIENDS);
        try {
          assertEquals("", launcher.start(format(format, deck, deck, pilots[0], pilots[1])));
          String link = launcher.options().get("link").asString();
          String secret = link.substring(link.indexOf('=') + 1);
          until(
              "the friend's picture, or an error",
              () ->
                  !text(launcher, "error").isEmpty()
                      || launcher.shownToFriend(secret, 0, 0).path("frames").size() > 0);
          ObjectNode theirs = launcher.shownToFriend(secret, 0, 0);
          assertEquals("", text(launcher, "error"));
          assertEquals(format, theirs.path("format").asString(), theirs.toString());
          assertEquals(
              pilots[0].equals("friend") ? "Ada" : "Ben", theirs.at("/seat/name").asString());
          launcher.stop();
          untilOver(launcher);
        } finally {
          launcher.close();
        }
      }
    }
  }

  // Spec 097, AC-2

  @Test
  void whoMayPlayAFormat() throws Exception {
    String unseen = "A friend can only play against you for now.";
    List<String> pilots = List.of("me", "ai", "friend", "local:tiny", "", "AI");
    for (String friends : new String[] {null, FRIENDS}) {
      Path folder = TableTest.standIn(temp.resolve("who" + (friends != null)));
      commanderDecks(folder);
      Launcher launcher = new Launcher(folder, new Pilots(folder, null), friends);
      try {
        for (String format : List.of("brawl", "commander")) {
          String deck = format.equals("brawl") ? "torbran" : "danitha";
          String name = format.equals("brawl") ? "Brawl" : "Commander";
          for (String ada : pilots) {
            for (String ben : pilots) {
              String why = null;
              List<String> may =
                  friends == null ? List.of("me", "ai") : List.of("me", "ai", "friend");
              if (!may.contains(ada) || !may.contains(ben)) {
                why =
                    friends == null
                        ? only(name)
                        : "Only you, a friend and Forge's AI can play " + name + " for now.";
              } else if (ada.equals("friend") && !ben.equals("me")
                  || ben.equals("friend") && !ada.equals("me")) {
                why = unseen;
              } else if (ada.equals("me") && ben.equals("me")) {
                why = ONE_SEAT;
              }
              // The pairs that start are in startsAFormat and aFriendPlaysAFormat.
              if (why != null) {
                ObjectNode asked = format(format, deck, deck, ada, ben);
                assertEquals(why, launcher.start(asked), friends + " " + asked);
              }
            }
          }
        }
        assertFalse(running(launcher));
        assertNull(launcher.options().get("link"));
        assertFalse(Files.exists(folder.resolve("games")));
      } finally {
        launcher.close();
      }
    }
  }

  @Test
  void refusesWhatDoesNotFitTheFormat() throws Exception {
    with(
        "unfit",
        (folder, launcher) -> {
          commanderDecks(folder);
          own(folder, "brawl/Mice", "1 Black Lotus\n");
          own(folder, "standard/Burn", "Deck\n60 Mountain\n");
          ObjectNode good = format("brawl", "torbran", "torbran", "ai", "ai");
          for (String value :
              List.of("\"modern\"", "\"Brawl\"", "\" brawl\"", "1", "null", "true", "[\"brawl\"]",
                  "{\"brawl\": 1}")) {
            ObjectNode asked = good.deepCopy();
            asked.set("format", json(value));
            assertEquals(FORMAT, launcher.start(asked), value);
            // Before the decks and the pilots.
            assertEquals(FORMAT, launcher.start(asked.put("deck_a", "x").put("ada", "x")), value);
          }
          for (String deck : List.of("deck_a", "deck_b")) {
            for (String id :
                List.of("auras", "danitha", "brawl/torbran", "../red", "../brawl/torbran",
                    "mine/standard/Burn", "mine/brawl/../brawl/Mice", "")) {
              assertEquals(DECKS, launcher.start(good.deepCopy().put(deck, id)), deck + " " + id);
            }
            // A Brawl deck in Commander and in Constructed.
            ObjectNode commander = format("commander", "danitha", "danitha", "ai", "ai");
            assertEquals(DECKS, launcher.start(commander.put(deck, "torbran")));
            assertEquals(DECKS, launcher.start(person("ai", "ai").put(deck, "torbran")));
            assertEquals(DECKS, launcher.start(person("ai", "ai").put(deck, "mine/brawl/Mice")));
          }
          // Before the pilots.
          assertEquals(DECKS, launcher.start(good.deepCopy().put("deck_a", "x").put("ada", "x")));
          for (String seat : List.of("ada", "ben")) {
            for (String pilot : List.of("local:tiny", "friend", "", "AI")) {
              ObjectNode brawl = good.deepCopy().put(seat, pilot);
              assertEquals(only("Brawl"), launcher.start(brawl), seat + pilot);
              // And before what is checked for every game.
              assertEquals(only("Brawl"), launcher.start(brawl.put("games", 0)), seat + pilot);
              ObjectNode commander = format("commander", "danitha", "danitha", "ai", "ai");
              assertEquals(only("Commander"), launcher.start(commander.put(seat, pilot)));
            }
          }
          // The checks of today come after.
          assertEquals(ONE_SEAT, launcher.start(good.deepCopy().put("ada", "me").put("ben", "me")));
          assertEquals(GAMES, launcher.start(good.deepCopy().put("games", 0)));
          assertEquals(VOTES, launcher.start(good.deepCopy().put("votes", 2)));
          ObjectNode unfit = good.deepCopy().put("deck_b", "mine/brawl/Mice");
          String why = startAside(launcher, unfit);
          assertTrue(why.startsWith("Mice does not fit Brawl: "), why);
          assertFalse(Files.exists(folder.resolve("games")));
          assertFalse(running(launcher));
        });
  }

  /** For PersonTest.noTimeLimit: the limit of the table that plays. */
  void onlyAPersonHasNoLimit(Path at) throws Exception {
    temp = at;
    with(
        (folder, launcher) -> {
          for (String mine : List.of("Ada", "Ben")) {
            startAsking(folder, launcher, mine, PersonTest.KEEP);
            assertNull(PersonTest.field(PersonTest.field(launcher, "playing"), "limit"), mine);
            launcher.stop();
            untilOver(launcher);
          }
          assertEquals("", launcher.start(person("ai", "ai")));
          untilOver(launcher);
          assertEquals(
              Duration.ofMinutes(30),
              PersonTest.field(PersonTest.field(launcher, "before"), "limit"));
        });
  }

  /** Starts a game with a person and waits for the first question. Returns the game's id. */
  private static String startAsking(Path folder, Launcher launcher, String name, String... views)
      throws Exception {
    tell(folder, "views", String.join("\n", views) + "\n");
    tell(folder, "pictures", PersonTest.EARLY + "\n");
    Files.deleteIfExists(folder.resolve("decks/asked-1"));
    String ada = name.equals("Ada") ? "me" : "ai";
    assertEquals("", launcher.start(person(ada, ada.equals("me") ? "ai" : "me")));
    until(
        "the question",
        () -> {
          ObjectNode shown = launcher.shown("live", 0, 0, name, 0);
          return shown != null && shown.path("seat").path("decision").asInt() == 1;
        });
    return live(launcher).get("id").asString();
  }

  private static void assertConceded(
      Path folder, Launcher launcher, String id, String winner, String loser) throws Exception {
    untilOver(launcher);
    Path game = folder.resolve("games").resolve(id);
    JsonNode summary = TableTest.summary(game);
    assertEquals(winner, summary.get("winner").asString(), summary.toString());
    assertEquals(loser + " conceded", summary.get("detail").asString());
    assertEquals(4, summary.get("turns").asInt());
    JsonNode replay = TableTest.replayOf(game);
    assertEquals(winner + " wins on turn 4", replay.get("result").asString());
    assertEquals(winner + " wins on turn 4", live(launcher).get("result").asString());
    String score = winner.equals("Ada") ? "Ada 1, Ben 0" : "Ada 0, Ben 1";
    assertEquals(score, live(launcher).get("record").asString());
    assertEquals(
        "Finished: 1 of 1 games. Final score: " + score + ".",
        live(launcher).get("over").asString());
    assertEquals("", text(launcher, "error"));
    assertFalse(alive(Long.parseLong(Files.readString(folder.resolve("decks/pid")))));
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void concedeIsALoss() throws Exception {
    // Three games that have nothing to do with each other, side by side.
    Scenario conceded =
        (folder, launcher) -> {
          assertEquals(PersonTest.NO_SEAT, launcher.concede("Ada", "x"));
          assertEquals(PersonTest.NO_SEAT, launcher.answer("Ada", "x", 1, "#0"));
          PrintStream out = System.out;
          List<String> lines = new CopyOnWriteArrayList<>();
          System.setOut(
              new PrintStream(out, true) {
                @Override
                public void println(String line) {
                  if (line.contains("conceded")) {
                    lines.add(line);
                  }
                  super.println(line);
                }
              });
          try {
            // During a question.
            String id = startAsking(folder, launcher, "Ada", PersonTest.KEEP);
            assertEquals(PersonTest.NO_SEAT, launcher.concede("Ben", id));
            assertEquals(PersonTest.NO_SEAT, launcher.concede("Ada", "x"));
            assertEquals("", launcher.concede("Ada", id));
            assertEquals(PersonTest.NO_SEAT, launcher.concede("Ada", id));
            assertEquals(PersonTest.NO_SEAT, launcher.answer("Ada", id, 1, "#0"));
            assertConceded(folder, launcher, id, "Ben", "Ada");
            assertEquals(PersonTest.NO_SEAT, launcher.concede("Ada", id));
            // While the opponent thinks, and in the other seat. The next Start works.
            id = startAsking(folder, launcher, "Ben", PersonTest.KEEP, PersonTest.PRIORITY);
            tell(folder, "think", "");
            assertEquals("", launcher.answer("Ben", id, 1, "#0"));
            until("the answer", () -> Files.exists(folder.resolve("decks/answers")));
            assertEquals("", launcher.concede("Ben", id));
            assertConceded(folder, launcher, id, "Ada", "Ben");
            assertEquals(
                List.of("Game 1: Ben (Ada conceded)", "Game 1: Ada (Ben conceded)"), lines);
          } finally {
            System.setOut(out);
          }
        };
    Scenario stopped =
        (folder, launcher) -> {
          // Stop came first: the game is thrown out.
          String id = startAsking(folder, launcher, "Ada", PersonTest.KEEP);
          synchronized (launcher) {
            launcher.stop();
            assertEquals(PersonTest.NO_SEAT, launcher.concede("Ada", id));
            assertEquals(PersonTest.NO_SEAT, launcher.answer("Ada", id, 1, "#0"));
          }
          untilOver(launcher);
          assertEquals(
              "stopped",
              TableTest.summary(folder.resolve("games").resolve(id)).get("detail").asString());
        };
    // The game had its result before Concede came. The table stands still meanwhile.
    Scenario finished =
        (folder, launcher) -> {
          tell(folder, "block", "1");
          String id = startAsking(folder, launcher, "Ada", PersonTest.KEEP);
          untilFile(folder, "blocked");
          Files.writeString(
              folder.resolve("games").resolve(id).resolve("result.txt"),
              "seed 1\nGAME OVER. Winner: Ada on turn 7 | Ada life 3 | Ben life 0\n");
          assertEquals("", launcher.concede("Ada", id));
          untilOver(launcher);
          JsonNode summary = TableTest.summary(folder.resolve("games").resolve(id));
          assertEquals("Ada", summary.get("winner").asString(), summary.toString());
          assertEquals("Ada life 3 | Ben life 0", summary.get("detail").asString());
          assertEquals("Ada 1, Ben 0", live(launcher).get("record").asString());
        };
    ExecutorService pool = Executors.newFixedThreadPool(3);
    try {
      List<Future<Void>> all = new ArrayList<>();
      for (var each : List.of(conceded, stopped, finished)) {
        String name = "folder" + all.size() + "-";
        all.add(
            pool.submit(
                () -> {
                  with(name, each);
                  return null;
                }));
      }
      for (Future<Void> each : all) {
        each.get(60, TimeUnit.SECONDS);
      }
    } finally {
      pool.shutdownNow();
      // After a failure the others end their sets before the folders are deleted.
      pool.awaitTermination(30, TimeUnit.SECONDS);
    }
  }

  @Test
  void stopWhileAPersonThinks() throws Exception {
    with(
        (folder, launcher) -> {
          String id = startAsking(folder, launcher, "Ada", PersonTest.KEEP);
          long pid = Long.parseLong(Files.readString(folder.resolve("decks/pid")));
          long from = System.nanoTime();
          launcher.stop();
          untilOver(launcher);
          assertTrue(System.nanoTime() - from < TimeUnit.SECONDS.toNanos(5));
          JsonNode summary = TableTest.summary(folder.resolve("games").resolve(id));
          assertEquals("void", summary.get("winner").asString());
          assertEquals("stopped", summary.get("detail").asString());
          assertEquals("Ada 0, Ben 0", live(launcher).get("record").asString());
          assertEquals("", text(launcher, "error"));
          assertFalse(alive(pid));
          until(
              "the end of the seat's thread",
              () ->
                  Thread.getAllStackTraces().keySet().stream()
                      .noneMatch(t -> t.getName().equals("seat Ada " + id)));
        });
  }

  private static final String LOCAL = "local:" + PilotsTest.MODEL;
  private static final String NOT_LOADED =
      "Python could not load the model. The window that Magic Table runs in says why.";

  private interface Modelled {
    void run(Path folder, PilotsTest.ModelServer server, Pilots pilots, Launcher launcher)
        throws Exception;
  }

  /**
   * A launcher on the stand-in, with a model server that has these models. Like with(), it starts
   * again if another process took a game's port.
   */
  private void modelled(Modelled scenario, String... models) throws Exception {
    for (int again = 3; ; again--) {
      Path folder = TableTest.standIn(temp.resolve("models" + again));
      try (var server = new PilotsTest.ModelServer(folder, models)) {
        Pilots pilots = new Pilots(folder, server.url());
        Launcher launcher = new Launcher(folder, pilots);
        try {
          scenario.run(folder, server, pilots, launcher);
        } catch (Exception | AssertionError e) {
          if (again == 0 || !TableTest.portTaken(text(launcher, "error"))) {
            throw e;
          }
          continue;
        } finally {
          launcher.close();
        }
        PilotsTest.assertNoPilot(folder);
        return;
      }
    }
  }

  private static Object limit(Launcher launcher) throws ReflectiveOperationException {
    return PersonTest.field(PersonTest.field(launcher, "playing"), "limit");
  }

  private static String loaded(Path folder) {
    try {
      Path file = folder.resolve("decks/loaded");
      return Files.exists(file) ? Files.readString(file) : "";
    } catch (IOException e) {
      throw new AssertionError(e);
    }
  }

  @Test
  void loadsEachModelOnce() throws Exception {
    modelled(
        (folder, server, pilots, launcher) -> {
          PilotsTest.asks(folder, "Ada", "Ben");
          // One model in both seats.
          tell(folder, "hold-load", "");
          tell(folder, "wait-1", "2");
          assertEquals(
              "", launcher.start(asked(2).put("ada", LOCAL).put("ben", LOCAL).put("votes", 3)));
          until("the model loads", () -> !loaded(folder).isEmpty());
          assertEquals("Loading " + PilotsTest.MODEL, text(launcher, "note"));
          assertFalse(Files.exists(folder.resolve("games")));
          Files.delete(folder.resolve("decks/hold-load"));
          untilFile(folder, "waiting-1");
          assertEquals("Game 1 of 2", text(launcher, "note"));
          assertEquals(Duration.ofMinutes(90), limit(launcher));
          tell(folder, "go-1", "");
          untilOver(launcher);
          assertEquals("", text(launcher, "error"));
          assertEquals(2, games(folder).size());
          assertEquals(PilotsTest.MODEL + "\n", loaded(folder));
          assertEquals(1, PilotsTest.pids(folder, "load").size());
          assertEquals(List.of("3 true", "3 true", "3 true", "3 true"), votesAndHelp(folder));

          // Two models: Ada's first, although Ben's comes first in the alphabet.
          Files.delete(folder.resolve("decks/loaded"));
          Files.delete(folder.resolve("decks/waiting-1"));
          Files.delete(folder.resolve("decks/go-1"));
          assertEquals(
              "",
              launcher.start(
                  asked(1)
                      .put("ada", "local:z/model")
                      .put("ben", "local:a/model")
                      .put("help", false)));
          untilFile(folder, "waiting-1");
          assertEquals("z/model\na/model\n", loaded(folder));
          assertEquals(Duration.ofMinutes(150), limit(launcher));
          assertEquals("[\"z/model\",\"a/model\"]", live(launcher).get("pilots").toString());
          tell(folder, "go-1", "");
          untilOver(launcher);
          assertEquals(2, votesAndHelp(folder).stream().filter("5 false"::equals).count());

          // Without a model the votes change nothing.
          Files.delete(folder.resolve("decks/waiting-1"));
          Files.delete(folder.resolve("decks/go-1"));
          assertEquals("", launcher.start(asked(1)));
          untilFile(folder, "waiting-1");
          assertEquals(Duration.ofMinutes(30), limit(launcher));
          tell(folder, "go-1", "");
          untilOver(launcher);
        },
        PilotsTest.MODEL,
        "a/model",
        "z/model");
  }

  /** The votes and help that each pilot of a seat was started with. */
  private static List<String> votesAndHelp(Path folder) throws IOException {
    List<String> all = new ArrayList<>();
    for (Path note : PilotsTest.notes(folder, "stdin-")) {
      JsonNode line = Games.JSON.readTree(Files.readString(note));
      if (line.has("votes")) {
        all.add(line.get("votes").asInt() + " " + line.get("help").asBoolean());
      }
    }
    return all;
  }

  private static void assertNotLoaded(Path folder, Launcher launcher, String error)
      throws Exception {
    assertEquals("", launcher.start(asked(2).put("ada", LOCAL)));
    untilOver(launcher);
    String said = text(launcher, "error");
    assertTrue(said.startsWith(error), said);
    assertEquals("", text(launcher, "note"));
    assertNull(live(launcher));
    assertFalse(Files.exists(folder.resolve("games")));
  }

  @Test
  void loadingFailsOrIsStopped() throws Exception {
    modelled(
        (folder, server, pilots, launcher) -> {
          tell(folder, "vanish-load", "");
          assertNotLoaded(folder, launcher, "No local model found.");
          Files.delete(folder.resolve("decks/vanish-load"));
          tell(folder, "die-load", "");
          assertNotLoaded(folder, launcher, NOT_LOADED);
          Files.delete(folder.resolve("decks/die-load"));
          // Python is gone after the models were listed, so it cannot be started.
          Path python = PilotsTest.program(folder.resolve("bin/python"), "exec python3 \"$@\"");
          Launcher other =
              new Launcher(
                  folder, new Pilots(folder, server.url(), Map.of("PYTHON", python.toString())));
          try {
            assertEquals(
                "[\"" + PilotsTest.MODEL + "\"]", other.options().get("models").toString());
            Files.delete(python);
            assertNotLoaded(folder, other, NOT_LOADED);
          } finally {
            other.close();
          }

          tell(folder, "hold-load", "");
          assertEquals("", launcher.start(asked(2).put("ada", LOCAL)));
          until("the model loads", () -> loaded(folder).contains(PilotsTest.MODEL));
          long from = System.nanoTime();
          launcher.stop();
          untilOver(launcher);
          long waited = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - from);
          assertTrue(waited < 2000, "Stop took " + waited + " ms");
          assertEquals("", text(launcher, "error"));
          assertNull(live(launcher));
          assertFalse(Files.exists(folder.resolve("games")));
          PilotsTest.assertNoPilot(folder);

          Files.delete(folder.resolve("decks/hold-load"));
          PilotsTest.asks(folder, "Ada");
          assertEquals("", launcher.start(asked(1).put("ada", LOCAL)));
          untilOver(launcher);
          assertEquals("", text(launcher, "error"));
          assertEquals("Finished: 1 of 1 games. Final score: Ada 1, Ben 0.", over(launcher));
        },
        PilotsTest.MODEL);
  }

  @Test
  void personAgainstAModelHasNoTimeLimit() throws Exception {
    modelled(
        (folder, server, pilots, launcher) -> {
          tell(folder, "views", PersonTest.KEEP + "\n"); // The person never answers.
          String before = "";
          for (String[] seats : new String[][] {{"me", LOCAL}, {LOCAL, "me"}}) {
            assertEquals("", launcher.start(asked(1).put("ada", seats[0]).put("ben", seats[1])));
            String old = before;
            until(
                "the game",
                () -> live(launcher) != null && !live(launcher).get("id").asString().equals(old));
            before = live(launcher).get("id").asString();
            assertNull(limit(launcher), seats[0] + " against " + seats[1]);
            launcher.stop();
            untilOver(launcher);
          }
        },
        PilotsTest.MODEL);
  }

  private static String over(Launcher launcher) {
    return live(launcher).get("over").asString();
  }

  @Test
  void lostServerEndsTheSet() throws Exception {
    modelled(
        (folder, server, pilots, launcher) -> {
          PilotsTest.asks(folder, "Ada");
          server.gone = true;
          assertEquals("", launcher.start(asked(3).put("ada", LOCAL)));
          untilOver(launcher);
          String error = text(launcher, "error");
          assertTrue(
              error.startsWith(
                  "Game 1 was not finished: Ada: the model server stopped answering ("),
              error);
          assertEquals(1, games(folder).size());

          // Another problem ends its game only.
          server.gone = false;
          tell(folder, "noise-Ada", "{\"end\": {\"problem\": \"stuck: once\"}}\n");
          assertEquals("", launcher.start(asked(3).put("ada", LOCAL)));
          untilOver(launcher);
          assertEquals("Game 1 was not finished: Ada: stuck: once", text(launcher, "error"));
          assertEquals(4, games(folder).size());
          assertEquals(
              "Finished: 3 of 3 games. Final score: Ada 2, Ben 0, not counted 1.", over(launcher));
        },
        PilotsTest.MODEL);
  }

  private static final String ONLY_YOU = "A friend can only play against you for now.";

  private static Launcher friendly(Path folder) {
    return new Launcher(folder, new Pilots(folder, null), FriendTest.ADDRESS);
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void aLinkForEachGame() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("links"));
    tell(folder, "views", PersonTest.KEEP + "\n");
    Launcher launcher = friendly(folder);
    try {
      ObjectNode options = launcher.options();
      assertTrue(options.get("friends").asBoolean());
      assertNull(options.get("link"));
      List<String> links = new ArrayList<>();
      for (int game = 0; game < 2; game++) {
        assertEquals("", launcher.start(person("me", "friend")));
        options = launcher.options();
        String link = options.get("link").asString();
        assertTrue(link.matches(FriendTest.ADDRESS + "/#seat=[A-Za-z0-9_-]{43}"), link);
        assertEquals(
            List.of("link", "friends", "builder", "formats", "coach"),
            List.copyOf(options.propertyNames()).subList(options.size() - 5, options.size()));
        links.add(link);
        launcher.stop();
        untilOver(launcher);
      }
      assertEquals(links.get(0), links.get(1), "one link for every game");
      assertEquals("", launcher.start(asked(1)));
      assertEquals(links.get(0), launcher.options().get("link").asString());
      assertTrue(launcher.options().get("friends").asBoolean());
      untilOver(launcher);
    } finally {
      launcher.close();
    }
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void startsWithAFriend() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("friends"));
    tell(folder, "views", PersonTest.KEEP + "\n");
    Launcher off = new Launcher(folder);
    try {
      for (String[] seats : new String[][] {{"friend", "me"}, {"me", "friend"}, {"friend", "ai"}}) {
        assertEquals(PILOTS, off.start(person(seats[0], seats[1])));
      }
      assertNull(off.options().get("friends"));
    } finally {
      off.close();
    }
    Launcher launcher = friendly(folder);
    try {
      for (String[] seats :
          new String[][] {{"friend", "ai"}, {"ai", "friend"}, {"friend", "friend"}}) {
        assertEquals(ONLY_YOU, launcher.start(person(seats[0], seats[1])));
        assertEquals(ONLY_YOU, launcher.start(person(seats[0], seats[1]).put("games", 3)));
      }
      assertEquals(ONE_GAME, launcher.start(person("me", "friend").put("games", 3)));
      assertEquals(ONE_GAME, launcher.start(person("friend", "me").put("games", 2)));
      // Today's checks come first.
      assertEquals(VOTES, launcher.start(person("ai", "friend").put("votes", 2)));
      assertEquals(PILOTS, launcher.start(person("friend", "nobody")));
      assertNull(launcher.options().get("link"));
      assertFalse(Files.exists(folder.resolve("games")));
      for (String[] seats : new String[][] {{"friend", "me"}, {"me", "friend"}}) {
        Files.deleteIfExists(folder.resolve("decks/stdin"));
        tell(folder, "slow", "1500");
        assertEquals("", launcher.start(person(seats[0], seats[1])));
        String link = launcher.options().get("link").asString();
        String secret = link.substring(link.indexOf('=') + 1);
        // Before the table is ready there is nothing to see.
        ObjectNode waiting = launcher.shownToFriend(secret, 0, 0);
        String pilots = seats[0].equals("friend") ? "\"you\",\"a friend\"" : "\"a friend\",\"you\"";
        assertEquals(
            "{\"id\":\"\",\"live\":true,\"result\":\"\",\"ended\":\"\",\"pilots\":["
                + pilots
                + "],\"frames\":[],\"feed\":[],\"cards\":{}}",
            waiting.toString());
        assertEquals(Table.NO_SEAT, launcher.answerFriend(secret, "friend-1", 1, "#0"));
        assertEquals(Table.NO_SEAT, launcher.concedeFriend(secret, "friend-1"));
        untilFile(folder, "stdin");
        String[] lines = stdin(folder);
        assertTrue(lines[2].matches("[0-9a-f]{16} 1 2"), lines[2]);
        launcher.stop();
        untilOver(launcher);
      }
    } finally {
      launcher.close();
    }
  }

  @Test
  void playsWithoutPython() throws Exception {
    String none =
        "Local models need Python 3.9 or newer, and none was found. Install it from python.org and"
            + " start Magic Table again. Forge's AI plays without it.";
    for (String without : List.of("none", "old", "pilot")) {
      Path folder = TableTest.standIn(temp.resolve(without));
      Map<String, String> environment = System.getenv();
      String text = none;
      if (without.equals("none")) {
        environment = Map.of("PYTHON", "/nowhere", "PATH", System.getenv("PATH"));
      } else if (without.equals("old")) {
        Path old = PilotsTest.program(folder.resolve("bin/python3"), "exit 1");
        environment = Map.of("PATH", old.getParent().toString());
      } else {
        Files.delete(folder.resolve("pilot.py"));
        text =
            "Local models need pilot.py, and it is not in "
                + folder.toAbsolutePath()
                + ". Forge's AI plays without it.";
      }
      Launcher launcher = new Launcher(folder, new Pilots(folder, null, environment));
      try {
        ObjectNode options = launcher.options();
        assertEquals("[]", options.get("models").toString(), without);
        assertEquals(text, options.get("nomodel").asString(), without);
        assertEquals(
            List.of(
                "launch", "running", "note", "error", "decks", "models", "person", "nomodel",
                "builder", "formats", "coach"),
            List.copyOf(options.propertyNames()));
        assertEquals(text, launcher.start(asked(1).put("ada", LOCAL)), without);
        assertEquals(text, launcher.start(asked(1).put("ben", "local:x")), without);
        assertEquals("", launcher.start(asked(1)));
        untilOver(launcher);
        assertEquals("", text(launcher, "error"), without);
        assertEquals("Finished: 1 of 1 games. Final score: Ada 1, Ben 0.", over(launcher));
        assertEquals(List.of(), PilotsTest.processes(folder), without);
      } finally {
        launcher.close();
      }
    }
  }

  private static void own(Path folder, String path, String text) throws IOException {
    Path file = folder.resolve("decks/mine/" + path + ".txt");
    Files.createDirectories(file.getParent());
    Files.writeString(file, text);
  }

  /**
   * The first answer of the app, which must come within a second on one of three tries, as a busy
   * computer may miss one. A lock that is held fails them all.
   */
  private static String soon(WebTest.Running server, String request) throws IOException {
    String first = null;
    for (int tries = 1; ; tries++) {
      long from = System.nanoTime();
      WebTest.Answer answer = server.ask(request);
      boolean soon = System.nanoTime() - from < 1e9;
      assertEquals(200, answer.status(), request);
      // The first one, as a second Start would be told of the first.
      first = first == null ? answer.text() : first;
      if (soon) {
        return first;
      }
      assertTrue(tries < 3, request);
    }
  }

  private static void untilChecking(Path folder, int runs) throws InterruptedException {
    until("check " + runs, () -> DecksTest.runs(folder, "in").size() == runs);
  }

  @Test
  void aCheckHoldsNothingUp() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("held"));
    own(folder, "standard/Burn", "Deck\n60 Mountain\n");
    tell(folder, "wait", "2");
    ExecutorService pool = Executors.newCachedThreadPool();
    List<Future<?>> held = new ArrayList<>();
    try (WebTest.Running server = WebTest.start(folder)) {
      try {
        assertEquals(
            "{\"error\":\"\"}", server.ask(WebTest.post("/start", asked(1).toString())).text());
        untilFile(folder, "waiting");
        Files.writeString(folder.resolve("runtime/busy"), "");
        Future<?> check =
            pool.submit(
                () ->
                    patient(
                        server,
                        WebTest.post("/check", "{\"format\":\"any\",\"text\":\"60 Mountain\"}")));
        held.add(check);
        untilChecking(folder, 1);
        assertTrue(soon(server, WebTest.get("/game")).contains("\"live\":true"));
        assertTrue(soon(server, WebTest.get("/options")).contains("\"running\":true"));
        assertTrue(soon(server, WebTest.get("/decks")).contains("mine/standard/Burn"));
        assertTrue(soon(server, WebTest.get("/deck?id=red")).contains("\"text\""));
        assertEquals("{\"error\":\"\"}", soon(server, WebTest.post("/stop", "{}")));
        Files.delete(folder.resolve("runtime/busy"));
        check.get(30, TimeUnit.SECONDS);
        until(
            "the end of the set",
            () -> {
              try {
                return soon(server, WebTest.get("/options")).contains("\"running\":false");
              } catch (IOException e) {
                return false;
              }
            });

        // The same while a game is about to start with a deck of one's own. Another one starts.
        Files.delete(folder.resolve("decks/wait"));
        Files.writeString(folder.resolve("runtime/busy"), "");
        ObjectNode mine = asked(1).put("deck_a", "mine/standard/Burn");
        Future<WebTest.Answer> start =
            pool.submit(() -> patient(server, WebTest.post("/start", mine.toString())));
        held.add(start);
        untilChecking(folder, 2);
        assertTrue(soon(server, WebTest.get("/options")).contains("\"running\":false"));
        assertEquals("{\"error\":\"\"}", soon(server, WebTest.post("/stop", "{}")));
        tell(folder, "wait", "2");
        assertEquals("{\"error\":\"\"}", soon(server, WebTest.post("/start", asked(1).toString())));
        assertTrue(soon(server, WebTest.get("/options")).contains("\"running\":true"));
        Files.delete(folder.resolve("runtime/busy"));
        // Asked after the check.
        assertEquals(
            Games.JSON.createObjectNode().put("error", BUSY).toString(),
            start.get(30, TimeUnit.SECONDS).text());
      } finally {
        // No check and no set may be left, also after a failure: the folder is deleted next.
        DecksTest.release(folder, held);
        Files.deleteIfExists(folder.resolve("decks/wait"));
        server.ask(WebTest.post("/stop", "{}"));
        until(
            "no set",
            () -> {
              // Not so often: each look is a new connection.
              LockSupport.parkNanos(TimeUnit.MILLISECONDS.toNanos(200));
              try {
                return server.ask(WebTest.get("/options")).text().contains("\"running\":false");
              } catch (IOException e) {
                return false;
              }
            });
      }
    } finally {
      pool.shutdownNow();
    }
  }

  /** For a request that a held check holds back: longer than the usual 5 seconds. */
  private static WebTest.Answer patient(WebTest.Running server, String request) throws IOException {
    byte[] bytes = request.replace("%PORT%", "" + server.port()).getBytes(StandardCharsets.UTF_8);
    return WebTest.ask(server.port(), bytes, 60_000);
  }

  /**
   * On a daemon thread, as a request's is. A check takes long, and oneSetAtATime() looks for other
   * threads inside Launcher.
   */
  private static String startAside(Launcher launcher, JsonNode asked) throws Exception {
    FutureTask<String> start = new FutureTask<>(() -> launcher.start(asked));
    Thread thread = new Thread(start);
    thread.setDaemon(true);
    thread.start();
    return start.get(60, TimeUnit.SECONDS);
  }

  @Test
  void checksOwnDecksBeforeAGame() throws Exception {
    with(
        "checked",
        (folder, launcher) -> {
          own(folder, "standard/Burn", "Deck\n1 Black Lotus\n59 Mountain\n");
          own(folder, "modern/Two", "Deck\n1 Black Lotus\n1 Black Lotus\n58 Mountain\n");
          own(folder, "any/Few", "1 Mountain\n");
          own(folder, "historic/Five", "1 Black Lotus\n".repeat(5) + "55 Mountain\n");
          own(folder, "pioneer/Good", "60 Mountain\n");
          own(folder, "any/Lotus", "1 Black Lotus\n59 Mountain\n");
          Map<String, String> refused =
              Map.of(
                  "mine/standard/Burn",
                  "Burn does not fit Standard: line 2: Black Lotus is not legal in Standard.",
                  "mine/modern/Two",
                  "Two does not fit Modern: line 2: Black Lotus is not legal in Modern. There is 1"
                      + " more problem.",
                  "mine/historic/Five",
                  "Five does not fit Historic: line 2: Black Lotus is not legal in Historic. There"
                      + " are 4 more problems.",
                  "mine/any/Few",
                  "Few cannot be played: should have at least 60 cards.");
          for (var each : refused.entrySet()) {
            for (String seat : List.of("deck_a", "deck_b")) {
              assertEquals(
                  each.getValue(),
                  startAside(launcher, asked(1).put(seat, each.getKey())),
                  seat + each.getKey());
            }
          }
          assertFalse(Files.exists(folder.resolve("games")));
          assertFalse(running(launcher));

          // Both in one run, and the same one once. Only a player's own are sent.
          Map<Long, String> before = DecksTest.runs(folder, "in");
          assertEquals(
              "Burn does not fit Standard: line 2: Black Lotus is not legal in Standard.",
              startAside(
                  launcher,
                  asked(1).put("deck_a", "mine/pioneer/Good").put("deck_b", "mine/standard/Burn")));
          assertEquals(
              "Few cannot be played: should have at least 60 cards.",
              startAside(
                  launcher, asked(1).put("deck_a", "mine/any/Few").put("deck_b", "mine/any/Few")));
          Map<Long, String> after = DecksTest.runs(folder, "in");
          before.keySet().forEach(after::remove);
          assertEquals(
              Set.of(
                  "pioneer 1\n60 Mountain\nstandard 3\nDeck\n1 Black Lotus\n59 Mountain\n",
                  "any 1\n1 Mountain\n"),
              Set.copyOf(after.values()));

          // The checks of today come first, and then whether the engine is there.
          int runs = DecksTest.runs(folder, "pid").size();
          ObjectNode bad = asked(1).put("deck_a", "mine/standard/Burn");
          assertEquals(VOTES, startAside(launcher, bad.deepCopy().put("votes", 2)));
          assertEquals(
              DECKS, startAside(launcher, bad.deepCopy().put("deck_b", "mine/brawl/Burn")));
          Files.writeString(folder.resolve("runtime.zip"), "a newer archive");
          assertEquals(mismatch(folder), startAside(launcher, bad));
          Files.writeString(folder.resolve("runtime.zip"), "a small archive");
          // With two decks of the repository nothing is started.
          assertEquals("", startAside(launcher, asked(1)));
          untilOver(launcher);
          assertEquals(runs, DecksTest.runs(folder, "pid").size());

          // One check at a time, also the page's and a game's.
          Files.writeString(folder.resolve("runtime/busy"), "");
          int checks = DecksTest.runs(folder, "in").size();
          List<CompletableFuture<?>> held = new ArrayList<>();
          try {
            var page = CompletableFuture.supplyAsync(() -> launcher.decks.check("any", "1 Island"));
            held.add(page);
            untilChecking(folder, checks + 1);
            var game =
                CompletableFuture.supplyAsync(
                    () -> launcher.start(asked(1).put("deck_a", "mine/any/Few")));
            held.add(game);
            Thread.sleep(1000);
            assertEquals(checks + 1, DecksTest.runs(folder, "pid").size());
            Files.delete(folder.resolve("runtime/busy"));
            page.get(30, TimeUnit.SECONDS);
            assertEquals(
                "Few cannot be played: should have at least 60 cards.",
                game.get(30, TimeUnit.SECONDS));
          } finally {
            DecksTest.release(folder, held);
          }

          // An answer for one of two decks is no answer.
          own(folder, "any/Quiet", "QUIET\n");
          int made = games(folder).size();
          assertEquals(
              "The deck could not be checked. The window that Magic Table runs in says why.",
              startAside(
                  launcher,
                  asked(1).put("deck_a", "mine/pioneer/Good").put("deck_b", "mine/any/Quiet")));
          assertEquals(made, games(folder).size());
          assertFalse(running(launcher));

          // A check that cannot be made.
          Files.writeString(folder.resolve("decks/mine/any/Few.txt"), "FAIL\n");
          assertEquals(
              "The deck could not be checked. The window that Magic Table runs in says why.",
              startAside(launcher, asked(1).put("deck_a", "mine/any/Few")));
          // One that fits plays.
          assertEquals("", startAside(launcher, asked(1).put("deck_a", "mine/any/Lotus")));
          untilOver(launcher);
          assertEquals("", text(launcher, "error"));
          assertEquals("Finished: 1 of 1 games. Final score: Ada 1, Ben 0.", over(launcher));
        });
  }

  private static final String NO_COACH =
      "A coach is only for a game against Forge's AI or a model.";
  private static final String NO_COACH_MODEL =
      "That coach is not available. Check that its model server is running.";

  private static Table.Player player(String pilot) {
    return new Table.Player("Ada", pilot, "red");
  }

  /** One reference, to find where the fields of an object begin. */
  private static final class One {
    String only;
  }

  /**
   * A player of a kind of pilot that does not exist yet, which the constructor refuses to make. It
   * finds where a record keeps the pilot's text, and puts another there.
   */
  @SuppressWarnings({"deprecation", "removal"})
  private static Table.Player unknown(String pilot) throws Exception {
    var field = sun.misc.Unsafe.class.getDeclaredField("theUnsafe");
    field.setAccessible(true);
    var memory = (sun.misc.Unsafe) field.get(null);
    String there = new String("ai");
    Table.Player real = new Table.Player("Ada", there, "red");
    Table.Player made = (Table.Player) memory.allocateInstance(Table.Player.class);
    // Unsafe does not say where the fields of a record are. They begin where those of any object
    // do, one reference apart. What is before them is not a reference, and must not be read as one.
    long first = memory.objectFieldOffset(One.class.getDeclaredField("only"));
    long apart = memory.arrayIndexScale(Object[].class);
    for (long at = first; at < first + 3 * apart; at += apart) {
      if (memory.getObject(real, at) == there) {
        memory.putObject(made, at, pilot);
        assertEquals(pilot, made.pilot());
        return made;
      }
    }
    throw new AssertionError("the pilot of a player was not found");
  }

  @Test
  void coachOnlyAgainstAnAi() throws Exception {
    for (String ai : List.of("ai", CoachTest.LOCAL)) {
      assertTrue(Coach.allowed(player("me"), player(ai)), ai);
      assertTrue(Coach.allowed(player(ai), player("me")), ai);
    }
    for (String[] each :
        new String[][] {
          {"me", "me"},
          {"me", "friend"},
          {"friend", "me"},
          {"ai", "ai"},
          {"ai", CoachTest.LOCAL},
          {"friend", "ai"}
        }) {
      assertFalse(Coach.allowed(player(each[0]), player(each[1])), each[0] + " " + each[1]);
    }
    for (String other : List.of("", "x", "cloud:x", "local:", "AI")) {
      assertFalse(Coach.allowed(player("me"), unknown(other)), "me " + other);
      assertFalse(Coach.allowed(unknown(other), player("me")), other + " me");
    }
    modelled(
        (folder, server, pilots, launcher) -> {
          ObjectNode both = person("me", "me").put("coach", CoachTest.LOCAL);
          assertEquals(NO_COACH, launcher.start(both));
          assertEquals(NO_COACH, launcher.start(both.deepCopy().put("coach", "x")));
          assertEquals(ONE_SEAT, launcher.start(both.deepCopy().put("coach", "")));
          assertEquals(NO_COACH, launcher.start(person("ai", "ai").put("coach", CoachTest.LOCAL)));
          for (String model : List.of("local:nothing", "local:", "tiny", PilotsTest.MODEL)) {
            assertEquals(
                NO_COACH_MODEL, launcher.start(person("me", "ai").put("coach", model)), model);
          }
          assertEquals(NO_COACH_MODEL, launcher.start(person("me", "ai").put("coach", 1)));
          assertFalse(Files.exists(folder.resolve("games")));
        },
        PilotsTest.MODEL);
  }

  @Test
  void coachIsOffByDefault() throws Exception {
    modelled(
        (folder, server, pilots, launcher) -> {
          CoachTest.standIn(folder);
          for (ObjectNode asked :
              List.of(person("me", "ai"), person("me", "ai").put("coach", ""))) {
            tell(folder, "views", PersonTest.KEEP + "\n");
            assertEquals("", launcher.start(asked));
            until(
                "the question",
                () -> {
                  ObjectNode shown = launcher.shown("live", 0, 0, "Ada", 0);
                  return shown != null && shown.path("seat").path("decision").asInt() == 1;
                });
            JsonNode coach = launcher.shown("live", 0, 0, "Ada", 0).at("/seat/coach");
            assertEquals(
                "{\"state\":\"off\",\"model\":\"\",\"measured\":\"\",\"decision\":0,"
                    + "\"picks\":[],\"why\":\"\",\"problem\":\"\"}",
                coach.toString());
            assertEquals("", launcher.answer("Ada", live(launcher).get("id").asString(), 1, "#0"));
            untilOver(launcher);
            assertEquals(List.of(), CoachTest.runs(folder));
            Path game = numbered(folder).get(games(folder).size() - 1);
            assertFalse(TableTest.summary(game).has("coach"));
            assertFalse(TableTest.replayOf(game).has("coach"));
            assertFalse(live(launcher).has("coach"));
            Files.deleteIfExists(folder.resolve("decks/answers"));
            Files.deleteIfExists(folder.resolve("decks/asked-1"));
          }
        },
        PilotsTest.MODEL);
  }
}
