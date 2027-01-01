// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.TableTest.alive;
import static com.dnabusleyllc.magictable.app.TableTest.game;
import static com.dnabusleyllc.magictable.app.TableTest.tell;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static com.dnabusleyllc.magictable.app.WebTest.ask;
import static com.dnabusleyllc.magictable.app.WebTest.get;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.BufferedReader;
import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.lang.management.ThreadInfo;
import java.lang.management.ThreadMXBean;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutionException;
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

/**
 * The coach of a person's seat. Every test folder has a coach.py that is a stand-in, but for one
 * that runs the real one against a stand-in for the model server.
 */
// Every test waits for a game, so they run side by side.
@Execution(ExecutionMode.CONCURRENT)
class CoachTest {
  static final String LOCAL = "local:" + PilotsTest.MODEL;
  private static final String STOPPED = "The coach stopped.";
  private static final String UNUSABLE = "The coach gave no usable answer.";

  // Files in the folder of decks tell it what to do, and it leaves a note of what it was given.
  private static final String COACH =
      """
      import json, os, subprocess, sys, threading, time
      decks = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'decks')
      path = lambda name: os.path.join(decks, name)
      has = lambda name: os.path.exists(path(name))

      def read(name):
          with open(path(name), encoding='utf-8') as f:
              return f.read()

      def note(name, text):
          with open(path(name + '.part'), 'w', encoding='utf-8') as f:
              f.write(text)
          os.replace(path(name + '.part'), path(name))

      mode = sys.argv[1]
      line = sys.stdin.buffer.readline()
      q = json.loads(line)
      note('ran-%d' % os.getpid(), json.dumps(dict(
          pid=os.getpid(), what=mode, argv=sys.argv, env=dict(os.environ), stdin=line.decode())))

      def work():
          if mode == 'load':
              if has('coach-child'):
                  note('child', str(subprocess.Popen(['sleep', '60']).pid))
              while has('hold-coach-load'):
                  time.sleep(0.02)
              text = read('coach-load') if has('coach-load') else json.dumps(
                  dict(model=q['model'], url='http://127.0.0.1:9', measured='Measured.'))
          else:
              text = read('coach-ask') if has('coach-ask') else 'ok'
              while has('hold-coach-ask'):
                  time.sleep(0.02)
              if text == 'ok':
                  choices = q['view']['question']['choices']
                  first = [c['id'] for c in choices if c['kind'] != 'tap'][0]
                  text = json.dumps(dict(picks=[first], why='Because.'))
          if text == 'hang':
              return
          if text == 'die':
              os._exit(3)
          os.write(1, (text + '\\n').encode())  # nothing after this: it is killed at once

      threading.Thread(target=work, daemon=True).start()
      while os.read(0, 4096):
          pass
      os._exit(0)
      """;

  @TempDir Path temp;

  static void standIn(Path folder) throws IOException {
    Files.writeString(folder.resolve("coach.py"), COACH);
  }

  /** What every coach.py of this folder was started with. */
  static List<JsonNode> runs(Path folder) throws IOException {
    List<JsonNode> all = new ArrayList<>();
    for (Path note : PilotsTest.notes(folder, "ran-")) {
      all.add(Games.JSON.readTree(Files.readString(note)));
    }
    return all;
  }

  private static List<JsonNode> runs(Path folder, String what) throws IOException {
    return runs(folder).stream().filter(r -> r.get("what").asString().equals(what)).toList();
  }

  private static JsonNode line(JsonNode run) {
    return Games.JSON.readTree(run.get("stdin").asString());
  }

  static void assertNoCoach(Path folder) throws Exception {
    for (JsonNode run : runs(folder)) {
      long pid = run.get("pid").asLong();
      until("the end of coach.py " + run.get("what"), () -> !alive(pid));
    }
  }

  /** A card to play or a text to choose. `label` is the table's. */
  private static ObjectNode choice(String id, String kind, String label) {
    return Games.JSON.createObjectNode().put("id", id).put("kind", kind).put("label", label);
  }

  private static String view(String kind, boolean mine, int min, int max, ObjectNode... choices) {
    ObjectNode view = PersonTest.object("{\"turn\":3,\"phase\":\"MAIN1\"}");
    view.put("yourTurn", mine);
    view.putObject("you").put("name", "Ada");
    view.putObject("them").put("name", "Ben");
    ObjectNode question = view.putObject("question").put("kind", kind);
    if (!kind.equals("priority")) {
      question.put("title", "Choose a type");
    }
    question.put("min", min).put("max", max);
    ArrayNode all = question.putArray("choices");
    for (ObjectNode choice : choices) {
      all.add(choice);
    }
    view.putObject("cards");
    return view.toString();
  }

  /** A question that the person really has. */
  private static String type() {
    return view("choose", true, 1, 1, choice("#0", "text", "Goblin"), choice("#1", "text", "Elf"));
  }

  private static String priority(boolean mine) {
    return view(
        "priority",
        mine,
        1,
        1,
        choice("#0", "play", "play Mountain  id116"),
        choice("#1", "play", "play Mountain  id104"),
        choice("pass", "pass", "pass"),
        choice("next", "next", "next"));
  }

  private static String two(String kind, int min) {
    return view(
        kind,
        true,
        min,
        2,
        choice("#0", "text", "Goblin"),
        choice("#1", "text", "Elf"),
        choice("#2", "text", "Bear"));
  }

  /** A folder in which the person is asked these. */
  private static Path folder(Path folder, String... views) throws IOException {
    PersonTest.asks(folder, views);
    standIn(folder);
    return folder;
  }

  private static Table table(Path folder, Pilots pilots, String coach) {
    Table table = PersonTest.table(folder, "me", "ai").with(pilots, Map.of(), 1, true);
    return coach.isEmpty() ? table : table.coach(coach);
  }

  private static Pilots pilots(Path folder) {
    return new Pilots(folder, "http://127.0.0.1:9");
  }

  private static PersonTest.Game play(Path folder, Table table) {
    ExecutorService pool = Executors.newCachedThreadPool();
    return new PersonTest.Game(
        folder, table, pool, pool.submit(() -> TableTest.play(table, folder)));
  }

  private static PersonTest.Game play(Path folder, String coach) {
    return play(folder, table(folder, pilots(folder), coach));
  }

  /** Waits until the coach says this of question `decision`, and returns what it says. */
  private static JsonNode said(PersonTest.Game game, int decision, String state) throws Exception {
    try {
      game.waitFor(decision);
      until(
          state + " at question " + decision,
          () -> game.seat().path("coach").path("state").asString("").equals(state));
    } catch (AssertionError e) {
      throw new AssertionError(e.getMessage() + doing(game), e);
    }
    return game.seat().get("coach");
  }

  /** Whether this game still goes on, or how it ended: a game that ends takes its coach along. */
  private static String ended(PersonTest.Game game) throws IOException {
    StringBuilder all = new StringBuilder();
    if (!game.playing().isDone()) {
      all.append("goes on, or writes its files");
    } else {
      try {
        ObjectNode summary = game.playing().get();
        all.append("ended: ");
        all.append(
            summary == null
                ? "before the table was ready"
                : summary.path("winner") + ", " + summary.path("detail"));
      } catch (ExecutionException e) {
        all.append("failed: ").append(e.getCause());
      } catch (InterruptedException e) {
        Thread.currentThread().interrupt();
      }
    }
    for (Path folder : TableTest.games(game.folder())) {
      for (String name : List.of("result.txt", "err.txt")) {
        Path file = folder.resolve(name);
        if (Files.exists(file)) {
          all.append("\n").append(name).append(": ").append(Files.readString(file).strip());
        }
      }
    }
    return all.toString();
  }

  /**
   * What the coach of this game is doing, for a wait that ran out. It takes no lock, because one
   * that is held may be the reason, and it leaves out the environment and what the seat was told.
   */
  private static String doing(PersonTest.Game game) {
    StringBuilder all = new StringBuilder();
    try {
      Object coach = PersonTest.field(game.table(), "coach");
      Process process = (Process) PersonTest.field(coach, "running");
      all.append("\nfound: ").append(PersonTest.field(coach, "found"));
      all.append(", trouble: ").append(PersonTest.field(coach, "trouble"));
      all.append(", advice: ").append(PersonTest.field(coach, "advice"));
      all.append("\nrunning: ").append(process == null ? "nothing" : process);
      for (JsonNode run : runs(game.folder())) {
        long pid = run.get("pid").asLong();
        all.append("\nhas read its line: coach.py ").append(run.get("what").asString());
        all.append(", pid ").append(pid).append(alive(pid) ? ", alive" : ", gone");
      }
      // Threads that read a process or wait for its line. Those of other games may be here too.
      Thread.getAllStackTraces()
          .forEach(
              (thread, stack) -> {
                String name = thread.getName();
                if (name.startsWith("coach.py")
                    || process != null && name.equals("pilot.py " + process.pid())) {
                  all.append("\nthread ").append(name).append(": ").append(thread.getState());
                  for (StackTraceElement at : stack) {
                    all.append("\n    ").append(at);
                  }
                }
              });
      // With its exit value: 3 is the stand-in for the table, which ends itself after a while.
      all.append("\ntable: ").append(PersonTest.field(game.table(), "process"));
      all.append("\ngame: ").append(ended(game));
    } catch (ReflectiveOperationException | IOException | RuntimeException e) {
      all.append("\nno more is known: ").append(e);
    }
    return all.toString();
  }

  /** The thread of an `ask` that has its line and waits for the lock that this thread holds. */
  private static Thread held() {
    ThreadMXBean threads = ManagementFactory.getThreadMXBean();
    for (Thread thread : Thread.getAllStackTraces().keySet()) {
      ThreadInfo info = threads.getThreadInfo(thread.threadId());
      if (thread.getName().equals("coach.py ask")
          && info != null
          && info.getLockOwnerId() == Thread.currentThread().threadId()) {
        return thread;
      }
    }
    return null;
  }

  /** Whether the coach of this game has taken in advice on question `decision`. No page asks. */
  private static boolean advised(Table table, int decision) {
    try {
      Object coach = PersonTest.field(table, "coach");
      synchronized (coach) {
        return PersonTest.field(coach, "decision").equals(decision)
            && PersonTest.field(coach, "advice") != null;
      }
    } catch (ReflectiveOperationException e) {
      throw new AssertionError(e);
    }
  }

  @Test
  void seesWhatThePageSees() throws Exception {
    ObjectNode first = PersonTest.object(type());
    first
        .putArray("said")
        .addObject()
        .put("kind", "log")
        .put("text", "Zone Change: Secretduress (9) was put into Hand from Library.");
    first.withObject("/them").put("handSize", 1).putArray("battlefield").addObject().put("id", 5);
    Path folder = folder(temp.resolve("folder"), first.toString());
    tell(folder, "auras.txt", "60 Secretdeckcard\n");
    ObjectNode picture = PersonTest.object(PersonTest.EARLY);
    ((ObjectNode) picture.get("players").get(1))
        .putArray("hand")
        .addObject()
        .put("i", 9)
        .put("n", "Secrethandcard");
    ((ObjectNode) picture.get("players").get(1))
        .putArray("ex")
        .addObject()
        .put("i", 8)
        .put("n", "");
    tell(folder, "pictures", picture + "\n" + PersonTest.LATE + "\n");
    PilotsTest.asks(folder, "Ben");
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      server.reason = "Zyzzyva";
      Pilots pilots = new Pilots(folder, server.url());
      Table table =
          new Table(
                  folder,
                  1,
                  new Table.Player("Ada", "me", "red"),
                  new Table.Player("Ben", LOCAL, "auras"),
                  null)
              .with(
                  pilots, Map.of(LOCAL, new Pilots.Model(PilotsTest.MODEL, server.url())), 1, true)
              .coach(LOCAL);
      try (var game = play(folder, table)) {
        said(game, 1, "ready");
        until("a reason", () -> server.calls.get() > 2);
        JsonNode page = game.seat().get("view");
        List<JsonNode> asks = runs(folder, "ask");
        assertEquals(1, asks.size());
        JsonNode line = line(asks.get(0));
        assertEquals(List.of("url", "model", "view"), List.copyOf(line.propertyNames()));
        assertEquals(page, line.get("view"));
        assertEquals("", game.answer(1, "#0"));
        assertEquals("Ada", game.end().get("winner").asString());
      }
      String replay = TableTest.replayOf(game(folder)).toString();
      assertTrue(replay.contains("Secrethandcard"), replay);
      assertTrue(replay.contains("Zyzzyva"), replay);
      for (JsonNode run : runs(folder)) {
        assertFalse(run.toString().contains("Secret"), run.toString());
        assertFalse(run.toString().contains("Zyzzyva"), run.toString());
      }
    }
  }

  /** What the opponent's pilot got and sent, and what /game held while it played. */
  private static List<String> opponent(Path folder, String coach) throws Exception {
    folder(folder, type(), type());
    PilotsTest.asks(folder, "Ben");
    List<String> got = new ArrayList<>();
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Pilots pilots = new Pilots(folder, server.url());
      Table table =
          new Table(
                  folder,
                  1,
                  new Table.Player("Ada", "me", "red"),
                  new Table.Player("Ben", LOCAL, "auras"),
                  null)
              .with(
                  pilots, Map.of(LOCAL, new Pilots.Model(PilotsTest.MODEL, server.url())), 1, true);
      if (!coach.isEmpty()) {
        table.coach(coach);
      }
      try (var game = play(folder, table)) {
        game.waitFor(1);
        until("the model has given reasons", () -> server.calls.get() > 2);
        String live = game.shown().toString();
        assertFalse(live.contains("reason "), live);
        assertEquals("", game.answer(1, "#0"));
        game.waitFor(2);
        live = game.shown().toString();
        assertFalse(live.contains("reason "), live);
        assertEquals("", game.answer(2, "#0"));
        game.end();
      }
    }
    for (Path note : PilotsTest.notes(folder, "stdin-")) {
      ObjectNode line = PersonTest.object(Files.readString(note));
      // The port and the key are new in each game, and so is the stand-in's address.
      line.remove(List.of("port", "key", "url"));
      got.add(line.toString());
    }
    for (String sent : Files.readString(folder.resolve("decks/sent")).split("\n")) {
      got.add(sent.substring(sent.indexOf(' ') + 1));
    }
    assertTrue(TableTest.replayOf(game(folder)).toString().contains("reason "));
    return got;
  }

  @Test
  void theOpponentIsNotAffected() throws Exception {
    List<String> without = opponent(temp.resolve("without"), "");
    assertEquals(without, opponent(temp.resolve("with"), LOCAL));
    assertTrue(without.stream().anyMatch(l -> l.contains("\"help\":true")), without.toString());
  }

  @Test
  void getsNoKey() throws Exception {
    Path folder = folder(temp.resolve("folder"), type());
    String id;
    try (var game = play(folder, LOCAL)) {
      said(game, 1, "ready");
      id = game.id();
      assertEquals("", game.answer(1, "#0"));
      game.end();
    }
    String[] stdin = Files.readString(folder.resolve("decks/stdin")).split("\n");
    List<String> secret = List.of(stdin[0].split(" ")[1], stdin[2].split(" ")[0], id.split("-")[3]);
    assertEquals(2, runs(folder).size());
    for (JsonNode run : runs(folder)) {
      String what = run.get("what").asString();
      assertEquals(2, run.get("argv").size(), run.toString());
      assertEquals(what, run.get("argv").get(1).asString());
      assertEquals(
          what.equals("load") ? Set.of("url", "model") : Set.of("url", "model", "view"),
          Set.copyOf(line(run).propertyNames()));
      for (String each : secret) {
        assertFalse(run.toString().contains(each), each + " is in " + run);
      }
    }
  }

  @Test
  void playsNothing() throws Exception {
    Path folder = folder(temp.resolve("folder"), type(), type());
    String acts = "D1\n#1\n{\"answer\": \"#1\"}\n{\"command\": \"turn\"}";
    tell(folder, "coach-ask", "{\"picks\": [\"#0\"], \"why\": \"ok\"}\n" + acts);
    try (var game = play(folder, LOCAL)) {
      said(game, 1, "ready");
      tell(folder, "coach-ask", acts);
      Thread.sleep(500);
      game.seat();
      assertEquals("", PersonTest.answers(folder));
      assertEquals("", game.answer(1, "#0"));
      assertEquals(UNUSABLE, said(game, 2, "failed").get("problem").asString());
      Thread.sleep(500);
      assertEquals("1 #0\n", PersonTest.answers(folder));
      assertEquals("", game.answer(2, "#0"));
      game.end();
      assertEquals("1 #0\n2 #0\n", PersonTest.answers(folder));
    }
  }

  @Test
  void aSlowCoachHoldsUpNothing() throws Exception {
    Path folder =
        folder(temp.resolve("folder"), type(), priority(true), type(), two("order", 2), type());
    tell(folder, "coach-ask", "hang");
    try (var game = play(folder, LOCAL)) {
      String[] answers = {"#0", "pass", "#1", "#0;#1", "#0"};
      List<Long> took = new ArrayList<>();
      Set<Long> earlier = new HashSet<>();
      for (int decision = 1; decision <= 5; decision++) {
        said(game, decision, "thinking");
        int asked = decision;
        until(
            "coach.py is asked",
            () -> {
              try {
                return runs(folder, "ask").size() == asked;
              } catch (IOException e) {
                return false;
              }
            });
        // One at a time: those of the earlier questions have ended, or are ending, as killed ones
        // do. One that was left running never would, as this coach never answers.
        for (long pid : earlier) {
          until("the end of an earlier coach.py ask", () -> !alive(pid));
        }
        for (JsonNode run : runs(folder, "ask")) {
          earlier.add(run.get("pid").asLong());
        }
        long from = System.nanoTime();
        assertEquals("", game.answer(decision, answers[decision - 1]));
        took.add(System.nanoTime() - from);
      }
      // The middle one, so that one pause of a busy machine does not count.
      Collections.sort(took);
      assertTrue(took.get(2) < TimeUnit.SECONDS.toNanos(1), "it waited: " + took);
      assertTrue(took.get(4) < TimeUnit.SECONDS.toNanos(5), "it waited: " + took);
      assertEquals("Ada", game.end().get("winner").asString());
    }
    assertNoCoach(folder);
    listHoldsUpNothing(temp.resolve("list"));
  }

  /** While /coach waits for the list of models, the game is shown, played and stopped. */
  private static void listHoldsUpNothing(Path folder) throws Exception {
    folder(folder, type(), type());
    ExecutorService pool = Executors.newSingleThreadExecutor();
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Launcher launcher = new Launcher(folder, new Pilots(folder, server.url()));
      try {
        assertEquals("", launcher.start(LauncherTest.asked(1).put("ada", "me")));
        until("question 1", () -> open(launcher) == 1);
        String id = launcher.shown("live", 0, 0).get("id").asString();
        tell(folder, "hang-models", "");
        Future<String> turning = pool.submit(() -> launcher.coach("Ada", id, LOCAL));
        until(
            "the list is asked for",
            () -> {
              try {
                return !PilotsTest.pids(folder, "models").isEmpty();
              } catch (IOException e) {
                return false;
              }
            });
        // The list is given up after 12 seconds. None of these waits for that.
        long from = System.nanoTime();
        assertEquals(1, open(launcher));
        assertEquals("", launcher.answer("Ada", id, 1, "#0"));
        assertEquals("", launcher.stop());
        assertTrue(System.nanoTime() - from < TimeUnit.SECONDS.toNanos(8), "it waited");
        assertFalse(turning.isDone(), "the list did not take long");
        Files.delete(folder.resolve("decks/hang-models"));
        assertEquals(PersonTest.NO_SEAT, turning.get(30, TimeUnit.SECONDS));
      } finally {
        Files.deleteIfExists(folder.resolve("decks/hang-models"));
        launcher.close();
      }
    } finally {
      pool.shutdownNow();
    }
    assertEquals(List.of(), runs(folder));
  }

  /** The number of the question that the page is told, or 0. */
  private static int open(Launcher launcher) {
    ObjectNode shown = launcher.shown("live", 0, 0, "Ada", 0);
    return shown == null ? 0 : shown.path("seat").path("decision").asInt(0);
  }

  @Test
  void lateAdviceIsThrownAway() throws Exception {
    Path folder = folder(temp.resolve("folder"), type(), type());
    Coach coach = new Coach(pilots(folder), Duration.ofSeconds(30));
    try {
      coach.use(LOCAL);
      until("loaded", () -> coach.shown(0).get("state").asString().equals("idle"));
      tell(folder, "coach-ask", "{\"picks\": [\"#0\"], \"why\": \"old\"}");
      tell(folder, "hold-coach-ask", "");
      coach.ask(1, PersonTest.object(type()));
      until(
          "coach.py is asked",
          () -> {
            try {
              return runs(folder, "ask").size() == 1;
            } catch (IOException e) {
              return false;
            }
          });
      Thread old;
      synchronized (coach) {
        // The line is written and read while the question is still open, and not yet taken in.
        Files.delete(folder.resolve("decks/hold-coach-ask"));
        until("the line is read", () -> held() != null);
        old = held();
        tell(folder, "coach-ask", "hang");
        coach.answered();
        coach.ask(2, PersonTest.object(type()));
      }
      old.join(Duration.ofSeconds(30));
      assertFalse(old.isAlive());
      JsonNode shown = coach.shown(2);
      assertEquals("thinking", shown.get("state").asString(), shown.toString());
      assertEquals(2, shown.get("decision").asInt());
      assertEquals("", shown.get("why").asString());
      // Of another question, or of none, nothing is told.
      for (int open : new int[] {0, 1, 3}) {
        assertEquals(0, coach.shown(open).get("decision").asInt());
        assertEquals("idle", coach.shown(open).get("state").asString());
      }
    } finally {
      coach.close();
    }

    // And in a game: the number is always that of the open question, or 0.
    Files.delete(folder.resolve("decks/coach-ask"));
    try (var game = play(folder, LOCAL)) {
      for (int decision = 1; decision <= 2; decision++) {
        said(game, decision, "ready");
        if (decision == 1) {
          tell(folder, "think", "");
        }
        assertEquals("", game.answer(decision, "#0"));
        for (int look = 0; look < 20; look++) {
          JsonNode seat = game.seat();
          if (seat.has("coach")) {
            int number = seat.get("coach").get("decision").asInt();
            assertTrue(number == 0 || number == seat.get("decision").asInt(), seat.toString());
          }
          Thread.sleep(10);
        }
        if (decision == 1) {
          assertEquals("idle", game.seat().at("/coach/state").asString());
          Files.delete(folder.resolve("decks/think"));
        }
      }
      game.end();
    }
  }

  private static ObjectNode question(String kind, int min, int max, ObjectNode... choices) {
    return (ObjectNode) PersonTest.object(view(kind, true, min, max, choices)).get("question");
  }

  @Test
  void forcedChoicesGetNoAdvice() throws Exception {
    JsonNode saved =
        Games.JSON.readTree(Files.readString(WebTest.REPOSITORY.resolve("tests/seat_views.json")));
    List<String> forced = new ArrayList<>();
    for (var each : saved.properties()) {
      for (JsonNode view : each.getValue()) {
        if (view.has("question") && !Coach.real(view.get("question"))) {
          forced.add(each.getKey());
        }
      }
    }
    assertEquals(Set.of("name", "counter", "chosen"), Set.copyOf(forced), forced.toString());

    ObjectNode goblin = choice("#0", "text", "Goblin");
    ObjectNode elf = choice("#1", "text", "Elf");
    ObjectNode pass = choice("pass", "pass", "pass");
    ObjectNode ok = choice("ok", "ok", "ok");
    ObjectNode tap = choice("#2", "tap", "tap Mountain for R id4");
    ObjectNode one = choice("#3", "card", "Shock (Hand) id61");
    ObjectNode other = choice("#4", "card", "Shock (Hand) id63");
    List<ObjectNode> no =
        List.of(
            question("name", 1, 1, goblin, elf),
            question("choose", 1, 1, goblin),
            question("choose", 0, 1, goblin),
            question("choose", 1, 1, goblin, tap),
            question("priority", 1, 1, pass, ok, tap),
            question("priority", 1, 1, pass, choice("next", "next", "next")),
            question("choose", 2, 2, goblin, elf),
            question("attack", 2, 2, goblin, elf),
            question("choose", 1, 1, one, other),
            question("order", 2, 2, one, other));
    no.forEach(q -> assertFalse(Coach.real(q), q.toString()));
    List<ObjectNode> yes =
        List.of(
            question("order", 2, 2, goblin, elf),
            question("choose", 0, 1, one, other),
            question("choose", 0, 1, goblin, elf),
            question("priority", 1, 1, pass, choice("#0", "cast", "cast Shock {R}  id36")));
    yes.forEach(q -> assertTrue(Coach.real(q), q.toString()));
    assertFalse(Coach.real(null));

    String forcedView = view("choose", true, 2, 2, goblin, elf);
    Path folder = folder(temp.resolve("folder"), forcedView, type());
    try (var game = play(folder, LOCAL)) {
      until("loaded", () -> game.seat().at("/coach/state").asString("").equals("idle"));
      assertEquals(1, game.waitFor(1).at("/decision").asInt());
      assertEquals("idle", game.seat().at("/coach/state").asString());
      assertEquals(0, game.seat().at("/coach/decision").asInt());
      Thread.sleep(300);
      assertEquals(List.of(), runs(folder, "ask"));
      assertEquals("", game.answer(1, "#0;#1"));
      said(game, 2, "ready");
      assertEquals("", game.answer(2, "#0"));
      game.end();
    }
    assertEquals(1, runs(folder, "ask").size());
    // Nothing is saved of the forced one.
    JsonNode entries = TableTest.replayOf(game(folder)).at("/coach/Ada/decisions");
    assertEquals(1, entries.size(), entries.toString());
    assertEquals(2, entries.get(0).get("decision").asInt());
    assertEquals(1, TableTest.summary(game(folder)).at("/coach/Ada/decisions").asInt());
    // A view that could not be made.
    Coach coach = new Coach(pilots(folder), Duration.ofSeconds(30));
    try {
      coach.use(LOCAL);
      until("loaded", () -> coach.shown(0).get("state").asString().equals("idle"));
      coach.ask(1, PersonTest.object(type()).put("error", "no view"));
      assertEquals("idle", coach.shown(1).get("state").asString());
    } finally {
      coach.close();
    }
  }

  @Test
  void onAndOffDuringTheGame() throws Exception {
    Path folder = folder(temp.resolve("folder"), type(), type());
    tell(folder, "hold-coach-load", "");
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL, "other/model")) {
      Pilots pilots = new Pilots(folder, server.url());
      try (var game = play(folder, table(folder, pilots, LOCAL))) {
        // The game has begun, and the model is not loaded yet.
        assertEquals(PilotsTest.MODEL, said(game, 1, "loading").get("model").asString());
        assertEquals(0, game.seat().at("/coach/decision").asInt());
        Files.delete(folder.resolve("decks/hold-coach-load"));
        assertEquals(1, said(game, 1, "ready").get("decision").asInt());

        assertEquals("", game.table().coach("Ada", game.id(), ""));
        assertEquals("off", game.seat().at("/coach/state").asString());
        assertEquals("", game.seat().at("/coach/model").asString());
        assertNoCoach(folder);

        // Turned on during a question, it asks about that question.
        tell(folder, "coach-ask", "hang");
        assertEquals("", game.table().coach("Ada", game.id(), LOCAL));
        said(game, 1, "thinking");
        Files.delete(folder.resolve("decks/coach-ask"));
        assertEquals("", game.table().coach("Ada", game.id(), "local:other/model"));
        assertEquals("other/model", said(game, 1, "ready").get("model").asString());
        assertTrue(
            runs(folder, "load").stream()
                .anyMatch(r -> line(r).get("model").asString().equals("other/model")));

        assertEquals("", game.table().coach("Ada", game.id(), ""));
        assertNoCoach(folder);
        // What a load started goes with it.
        tell(folder, "hold-coach-load", "");
        tell(folder, "coach-child", "");
        assertEquals("", game.table().coach("Ada", game.id(), LOCAL));
        TableTest.untilFile(folder, "child");
        long child = Long.parseLong(Files.readString(folder.resolve("decks/child")));
        assertEquals("", game.table().coach("Ada", game.id(), ""));
        until("the end of what the load started", () -> !alive(child));
        assertNoCoach(folder);

        // Turned off with a model that is loaded, it stays off at the next question: nothing is
        // asked, and nothing is saved.
        Files.delete(folder.resolve("decks/hold-coach-load"));
        Files.delete(folder.resolve("decks/coach-child"));
        assertEquals("", game.table().coach("Ada", game.id(), LOCAL));
        said(game, 1, "ready");
        assertEquals("", game.table().coach("Ada", game.id(), ""));
        assertNoCoach(folder);
        int asked = runs(folder, "ask").size();
        assertEquals("", game.answer(1, "#0"));
        game.waitFor(2);
        Thread.sleep(1500);
        assertEquals(asked, runs(folder, "ask").size());
        assertEquals("off", game.seat().at("/coach/state").asString());
        assertEquals("", game.answer(2, "#0"));
        game.end();
      }
    }
    JsonNode replay = TableTest.replayOf(game(folder));
    assertEquals(0, replay.at("/coach/Ada/decisions").size(), replay.path("coach").toString());
  }

  /** Waits for the failure of question `decision`, answers it, and returns the problem. */
  private static String failed(PersonTest.Game game, int decision) throws Exception {
    String problem = said(game, decision, "failed").get("problem").asString();
    assertEquals("", game.answer(decision, "#0"));
    return problem;
  }

  private static void ready(PersonTest.Game game, int decision) throws Exception {
    said(game, decision, "ready");
    assertEquals("", game.answer(decision, "#0"));
  }

  private static void won(PersonTest.Game game, Path folder) throws Exception {
    assertEquals("Ada", game.end().get("winner").asString());
    assertNoCoach(folder);
  }

  /** A load that fails in this way is not tried again until the coach is turned on again. */
  private void loadFails(Path folder, String how, String problem) throws Exception {
    folder(folder, type(), type(), type());
    tell(folder, "coach-load", how);
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Pilots pilots = new Pilots(folder, server.url());
      try (var game = play(folder, table(folder, pilots, LOCAL))) {
        JsonNode said = said(game, 1, "failed");
        assertEquals(problem, said.get("problem").asString());
        assertEquals(0, said.get("decision").asInt());
        assertEquals("", game.answer(1, "#0"));
        assertEquals(problem, said(game, 2, "failed").get("problem").asString());
        assertEquals(1, runs(folder).size());
        Files.delete(folder.resolve("decks/coach-load"));
        assertEquals("", game.table().coach("Ada", game.id(), LOCAL));
        ready(game, 2);
        ready(game, 3);
        won(game, folder);
      }
    }
  }

  @Test
  void aFailureSaysHowTheGameEnded() throws Exception {
    Path folder = folder(temp, type(), type());
    try (var game = play(folder, LOCAL)) {
      said(game, 1, "ready");
      assertTrue(doing(game).contains("\ngame: goes on"), doing(game));
      game.table().stop();
      game.end();
      assertTrue(doing(game).contains("\ngame: ended: \"void\", \"stopped\""), doing(game));
      assertTrue(doing(game).matches("(?s).*\\ntable: .*exitValue=\\d+].*"), doing(game));
    }
  }

  @Test
  void theGameGoesOnWithoutIt() throws Exception {
    loadFails(temp.resolve("load"), "{\"problem\": \"Out of memory.\"}", "Out of memory.");
    loadFails(temp.resolve("load-dies"), "die", STOPPED);

    // Every way in which one question fails. It is asked again at the next one.
    String[][] ways = {
      {"die", STOPPED},
      {"{\"problem\": \"The server stopped answering.\"}", "The server stopped answering."},
      {"hang", "The coach took too long."},
      {"{\"picks\": [\"#7\"], \"why\": \"\"}", UNUSABLE},
      {"{\"picks\": [], \"why\": \"\"}", UNUSABLE},
      {"{\"picks\": [\"#0\", \"#1\"], \"why\": \"\"}", UNUSABLE},
      {"{\"picks\": [\"#0;#1\"]}", UNUSABLE},
      {"{\"picks\": \"#0\"}", UNUSABLE},
      {"not JSON", UNUSABLE},
    };
    String[] views = new String[ways.length + 3];
    for (int i = 0; i < views.length; i++) {
      views[i] = type();
    }
    Path folder = folder(temp.resolve("ask"), views);
    // A Python that a test can take away.
    Path python = folder.resolve("bin/python");
    PilotsTest.program(python, "exec python3 \"$@\"");
    Pilots pilots = new Pilots(folder, "http://127.0.0.1:9", Map.of("PYTHON", python.toString()));
    Table table = table(folder, pilots, LOCAL);
    var field = Table.class.getDeclaredField("coach");
    field.setAccessible(true);
    var limit = Coach.class.getDeclaredField("limit");
    limit.setAccessible(true);
    assertEquals(Duration.ofSeconds(60), limit.get(field.get(table)));
    // The same with a limit that a test can wait for.
    field.set(table, new Coach(pilots, Duration.ofSeconds(3)));
    tell(folder, "coach-ask", ways[0][0]);
    try (var game = play(folder, table)) {
      for (int i = 0; i < ways.length; i++) {
        assertEquals(ways[i][1], said(game, i + 1, "failed").get("problem").asString(), ways[i][0]);
        assertEquals(i + 1, game.seat().at("/coach/decision").asInt());
        if (ways[i][0].equals("hang")) {
          assertNoCoach(folder);
        }
        tell(folder, "coach-ask", i + 1 < ways.length ? ways[i + 1][0] : "ok");
        assertEquals("", game.answer(i + 1, "#0"));
      }
      int next = ways.length + 1;
      said(game, next, "ready");
      // It cannot be started.
      Files.move(python, python.resolveSibling("away"));
      assertEquals("", game.answer(next, "#0"));
      assertEquals(STOPPED, failed(game, next + 1));
      Files.move(python.resolveSibling("away"), python);
      ready(game, next + 2);
      won(game, folder);
    }

    // Without Python there is no model to choose.
    Path none = folder(temp.resolve("none"));
    Pilots without = new Pilots(none, null, Map.of("PYTHON", "/nowhere/python"));
    Launcher launcher = new Launcher(none, without);
    try {
      assertEquals("[]", launcher.options().get("models").toString());
    } finally {
      launcher.close();
    }

    // Every end of a game while its question is open and something of the coach runs.
    cutOff(temp.resolve("stop"), "ask", (game, where) -> game.table().stop(), "void");
    cutOff(
        temp.resolve("concede"),
        "ask",
        (game, where) -> assertEquals("", game.table().concede("Ada", game.id())),
        "Ben");
    Cut over =
        (game, where) ->
            Files.writeString(
                game(where).resolve("result.txt"), "GAME OVER. Winner: Ben on turn 3\n");
    cutOff(temp.resolve("over"), "ask", over, "Ben");
    cutOff(temp.resolve("loading"), "load", over, "Ben");
    killed(temp.resolve("killed"));
  }

  private interface Cut {
    void cut(PersonTest.Game game, Path folder) throws Exception;
  }

  /** Ends a game while its first question is open and `coach.py what` runs. */
  private static void cutOff(Path folder, String what, Cut how, String winner) throws Exception {
    folder(folder, type());
    tell(folder, what.equals("load") ? "hold-coach-load" : "coach-ask", "hang");
    try (var game = play(folder, LOCAL)) {
      said(game, 1, what.equals("load") ? "loading" : "thinking");
      until(
          "coach.py " + what + " runs",
          () -> {
            try {
              return runs(folder, what).size() == 1;
            } catch (IOException e) {
              return false;
            }
          });
      assertTrue(alive(runs(folder, what).get(0).get("pid").asLong()));
      long from = System.nanoTime();
      how.cut(game, folder);
      assertEquals(winner, game.end().get("winner").asString());
      assertTrue(System.nanoTime() - from < TimeUnit.SECONDS.toNanos(5), "it waited");
      assertNoCoach(folder);
    }
  }

  /** The app is gone, as after kill -9. */
  private static void killed(Path folder) throws Exception {
    folder(folder, type());
    tell(folder, "coach-ask", "hang");
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Process app = ViewerAppTest.listening(folder, Map.of(), "--folder=" + folder);
      try (BufferedReader out = ViewerAppTest.lines(app)) {
        int port = ViewerAppTest.port(out, new StringBuilder());
        String set = LauncherTest.asked(1).put("ada", "me").put("coach", LOCAL).toString();
        assertEquals("{\"error\":\"\"}", WebTest.ask(port, WebTest.post("/start", set)).text());
        until(
            "coach.py is asked",
            () -> {
              try {
                return ask(port, get("/game?id=live&as=Ada")).status() == 200
                    && runs(folder, "ask").size() == 1;
              } catch (IOException e) {
                return false;
              }
            });
        long pid = runs(folder, "ask").get(0).get("pid").asLong();
        assertTrue(alive(pid));
        app.destroyForcibly().waitFor();
        assertNoCoach(folder);
      } finally {
        app.destroyForcibly();
      }
    }
  }

  private static JsonNode entry(JsonNode replay, int decision) {
    for (JsonNode entry : replay.at("/coach/Ada/decisions")) {
      if (entry.get("decision").asInt() == decision) {
        return entry;
      }
    }
    throw new AssertionError("no entry " + decision + " in " + replay.get("coach"));
  }

  private static String picks(String... ids) {
    ObjectNode said = Games.JSON.createObjectNode();
    ArrayNode picks = said.putArray("picks");
    for (String id : ids) {
      picks.add(id);
    }
    return said.put("why", "Why.").toString();
  }

  // Spec 088: in the other player's end step the page has no Pass until my turn, so Pass is that.
  @Test
  void passStandsForNextInTheirEndStep() throws Exception {
    Path folder =
        folder(
            temp.resolve("folder"),
            priority(false).replace("MAIN1", "END_OF_TURN"),
            priority(false),
            type());
    tell(folder, "coach-ask", picks("next"));
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Table table = table(folder, new Pilots(folder, server.url()), LOCAL);
      try (var game = play(folder, table)) {
        for (int decision = 1; decision <= 2; decision++) {
          game.waitFor(decision);
          said(game, decision, "ready");
          assertEquals("", game.answer(decision, "pass"));
        }
        game.waitFor(3);
        assertEquals("", game.answer(3, "#0"));
        game.end();
      }
    }
    JsonNode replay = TableTest.replayOf(game(folder));
    assertTrue(entry(replay, 1).get("followed").asBoolean(), entry(replay, 1).toString());
    assertFalse(entry(replay, 2).get("followed").asBoolean(), entry(replay, 2).toString());
  }

  @Test
  void savesWhatWasSaidAndDone() throws Exception {
    Path folder =
        folder(
            temp.resolve("folder"),
            type(),
            type(),
            type(),
            type(),
            type(),
            priority(true),
            priority(true),
            priority(false),
            two("order", 2),
            two("choose", 0),
            view(
                "choose",
                true,
                0,
                1,
                choice("#0", "card", "Shock (Hand) id61"),
                choice("#1", "card", "Shock (Hand) id63")),
            type());
    // The advice, the answer, what state is saved, and whether it was followed.
    String[][] each = {
      {picks("#0"), "#0", "ready", "true"},
      {picks("#0"), "#1", "ready", "false"},
      {"hang", "#0", "thinking", "false"},
      {"{\"problem\": \"No.\"}", "#0", "failed", "false"},
      {picks("#0"), "#0", "ready", "false"},
      {picks("#0"), "#1", "ready", "true"},
      {picks("next"), "pass", "ready", "true"},
      {picks("next"), "pass", "ready", "false"},
      {picks("#0", "#1"), "#1;#0", "ready", "false"},
      {picks("#0", "#1"), "#1;#0", "ready", "true"},
      // Two that read the same are one move at a priority question only.
      {picks("#0"), "#1", "ready", "false"},
    };
    tell(folder, "coach-ask", each[0][0]);
    String id;
    ObjectNode summary;
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Table table = table(folder, new Pilots(folder, server.url()), LOCAL);
      try (var game = play(folder, table)) {
        game.waitFor(1);
        id = game.id();
        for (int i = 0; i < each.length; i++) {
          int decision = i + 1;
          if (i == 4) {
            // Ready, and no page has asked.
            until("advice on question 5", () -> advised(table, 5));
          } else {
            said(game, decision, each[i][2]);
          }
          JsonNode live = table.shown("live", 0, 0);
          assertFalse(live.has("coach"), live.toString());
          tell(folder, "coach-ask", decision < each.length ? each[decision][0] : "ok");
          if (i == 0) {
            // Refused, so nothing of it is saved.
            assertEquals(PersonTest.UNFIT, game.answer(decision, "#9"));
          }
          assertEquals("", game.answer(decision, each[i][1]), "question " + decision);
        }
        said(game, 12, "ready");
        assertEquals("", table.coach("Ada", id, ""));
        assertEquals("", game.answer(12, "#0"));
        summary = game.end();
      }
    }
    JsonNode replay = TableTest.replayOf(game(folder));
    for (int i = 0; i < each.length; i++) {
      JsonNode entry = entry(replay, i + 1);
      assertEquals(each[i][2], entry.get("state").asString(), entry.toString());
      assertEquals(each[i][3], entry.get("followed").asString(), entry.toString());
      assertEquals(each[i][1], entry.get("answer").asString());
      assertEquals(i != 4 && each[i][2].equals("ready"), entry.get("seen").asBoolean());
    }
    assertEquals(11, replay.at("/coach/Ada/decisions").size());
    ObjectNode first = (ObjectNode) entry(replay, 1);
    assertTrue(first.get("seconds").asDouble() >= 0 && first.get("seconds").asDouble() < 30);
    first.remove("seconds");
    assertTrue(first.get("pictures").asInt() >= 0);
    first.remove("pictures");
    assertEquals(
        "{\"decision\":1,\"turn\":3,\"phase\":\"MAIN1\",\"question\":\"Choose a type\","
            + "\"model\":\"stand-in/tiny\",\"state\":\"ready\",\"seen\":true,"
            + "\"picks\":[\"#0\"],\"suggested\":[\"Goblin\"],\"why\":\"Why.\",\"problem\":\"\","
            + "\"answer\":\"#0\",\"did\":[\"Goblin\"],\"followed\":true}",
        first.toString());
    assertEquals("No.", entry(replay, 4).get("problem").asString());
    assertEquals("[]", entry(replay, 3).get("suggested").toString());
    assertEquals("", entry(replay, 6).get("question").asString());
    assertEquals("[\"play Mountain  id104\"]", entry(replay, 6).get("did").toString());

    JsonNode changes = replay.at("/coach/Ada/changes");
    assertEquals(2, changes.size(), changes.toString());
    assertEquals(PilotsTest.MODEL, changes.get(0).get("model").asString());
    assertEquals("", changes.get(1).get("model").asString());
    for (JsonNode change : changes) {
      assertEquals(List.of("at", "pictures", "model"), List.copyOf(change.propertyNames()));
    }
    assertEquals("coach", List.copyOf(replay.propertyNames()).get(replay.size() - 1));
    JsonNode saved = TableTest.summary(game(folder));
    assertEquals(saved.toString(), summary.toString());
    assertEquals("coach", List.copyOf(saved.propertyNames()).get(saved.size() - 1));
    assertEquals(
        "{\"Ada\":{\"models\":[\"stand-in/tiny\"],\"decisions\":11,\"advised\":8,"
            + "\"followed\":4}}",
        saved.get("coach").toString());

    timed(temp.resolve("timed"));
    conceded(temp.resolve("conceded"), true);
    conceded(temp.resolve("stopped"), false);
  }

  private static double seconds(long nanos) {
    return nanos / 1e9;
  }

  /**
   * The saved times and numbers of pictures. Question 1 stays open for a second. The advice on
   * question 2 is held for a second, and answered 2 seconds after it came. Question 3 is answered
   * after a second, before its advice. Each bound holds however slow the machine is.
   */
  private static void timed(Path folder) throws Exception {
    folder(folder, type(), type(), type(), type());
    Table table = table(folder, pilots(folder), LOCAL);
    long early;
    long waited;
    long answered;
    int pictures;
    long before;
    long known;
    long released;
    long came;
    try (var game = play(folder, table)) {
      said(game, 1, "ready");
      Thread.sleep(1000);
      tell(folder, "hold-coach-ask", "");
      before = System.nanoTime();
      assertEquals("", game.answer(1, "#0"));
      said(game, 2, "thinking");
      known = System.nanoTime();
      pictures = game.seat().get("pictures").asInt();
      Thread.sleep(1000);
      released = System.nanoTime();
      Files.delete(folder.resolve("decks/hold-coach-ask"));
      until("advice on question 2", () -> advised(table, 2));
      came = System.nanoTime();
      Thread.sleep(2000);
      tell(folder, "hold-coach-ask", "");
      early = System.nanoTime();
      assertEquals("", game.answer(2, "#0"));
      said(game, 3, "thinking");
      waited = System.nanoTime();
      Thread.sleep(1000);
      waited = System.nanoTime() - waited;
      assertEquals("", game.answer(3, "#0"));
      answered = System.nanoTime();
      Files.delete(folder.resolve("decks/hold-coach-ask"));
      said(game, 4, "ready");
      assertEquals("", table.coach("Ada", game.id(), ""));
      assertEquals("", game.answer(4, "#0"));
      game.end();
    }
    JsonNode replay = TableTest.replayOf(game(folder));
    double saved = entry(replay, 2).get("seconds").asDouble();
    // To a tenth. From the question to the advice, and not to the answer 2 seconds later.
    assertTrue(saved >= seconds(released - known) - 0.06, "" + saved);
    assertTrue(saved <= seconds(came - before) + 0.06, saved + " of " + seconds(came - before));
    // With no advice yet, to the answer.
    assertEquals("thinking", entry(replay, 3).get("state").asString());
    double unadvised = entry(replay, 3).get("seconds").asDouble();
    assertTrue(unadvised >= seconds(waited) - 0.06, "" + unadvised);
    assertTrue(
        unadvised <= seconds(answered - early) + 0.06,
        unadvised + " of " + seconds(answered - early));
    assertTrue(pictures > 0);
    assertEquals(pictures, entry(replay, 2).get("pictures").asInt());
    JsonNode off = replay.at("/coach/Ada/changes").get(1);
    assertTrue(off.get("at").asDouble() >= 3, off.toString());
    assertEquals(pictures, off.get("pictures").asInt(), off.toString());
  }

  /** One question answered and the next one open, and then the game is cut off. */
  private static void conceded(Path folder, boolean concede) throws Exception {
    folder(folder, type(), type());
    Table table = table(folder, pilots(folder), LOCAL);
    String id;
    try (var game = play(folder, table)) {
      said(game, 1, "ready");
      id = game.id();
      assertEquals("", game.answer(1, "#0"));
      said(game, 2, "ready");
      if (concede) {
        assertEquals("", table.concede("Ada", id));
      } else {
        table.stop();
      }
      game.end();
    }
    JsonNode saved = TableTest.summary(game(folder));
    assertEquals(
        "{\"Ada\":{\"models\":[\"stand-in/tiny\"],\"decisions\":1,\"advised\":1,"
            + "\"followed\":1}}",
        saved.get("coach").toString());
    JsonNode replay = TableTest.replayOf(game(folder));
    assertEquals(1, replay.at("/coach/Ada/decisions").size());
    // When the game is over, /game has it, under live and under its id.
    assertEquals(replay.get("coach"), table.shown("live", 0, 0, "Ada", 0).get("coach"));
    assertEquals(replay.get("coach"), new Games(folder).game(id, 0, 0).get("coach"));
    assertNoCoach(folder);
  }

  // The real coach.py, led to the stand-in: it loads nothing, and reaches no other server.
  private static final String REAL =
      """
      import os, sys
      sys.dont_write_bytecode = True
      sys.path.insert(0, ROOT)
      import play, coach

      with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'decks', 'server')) as f:
          ours = 'http://127.0.0.1:%s/' % f.read().strip()
      real = play.fetch

      def fetch(req, timeout):
          url = req if isinstance(req, str) else req.full_url
          if not url.startswith(ours):
              raise OSError('not the stand-in')
          return real(req, timeout)

      play.fetch = fetch
      play.Model.warm = lambda self: None
      coach.main()
      """;

  @Test
  void asksTheRealProgram() throws Exception {
    Path folder = folder(temp.resolve("folder"), type());
    String root = Games.JSON.writeValueAsString(WebTest.REPOSITORY.toString());
    Files.writeString(folder.resolve("coach.py"), REAL.replace("ROOT", root));
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Table table = table(folder, new Pilots(folder, server.url()), LOCAL);
      try (var game = play(folder, table)) {
        JsonNode said = said(game, 1, "ready");
        assertEquals("[\"#0\"]", said.get("picks").toString());
        assertEquals("reason 0", said.get("why").asString());
        assertEquals(PilotsTest.MODEL, said.get("model").asString());
        assertTrue(said.get("measured").asString().contains("measured"), said.toString());
        assertEquals(1, server.calls.get());
        assertEquals("", game.answer(1, "#0"));
        game.end();
      }
    }
  }
}
