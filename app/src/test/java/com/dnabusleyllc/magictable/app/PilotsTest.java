// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.TableTest.alive;
import static com.dnabusleyllc.magictable.app.TableTest.tell;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.File;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Predicate;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledOnOs;
import org.junit.jupiter.api.condition.OS;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.Execution;
import org.junit.jupiter.api.parallel.ExecutionMode;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * Python's side of the app, and what the other tests of it need. Every test folder has a pilot.py
 * that runs the real one, but leads the two model servers of this computer to a stand-in, as GUARD
 * in tests/test_pilot.py does. So no test reaches a real model server.
 */
@Execution(ExecutionMode.CONCURRENT)
class PilotsTest {
  static final String MODEL = "stand-in/tiny";

  @TempDir Path temp;

  // Files in the folder of decks tell it what to do, and it leaves notes there. It never loads a
  // model: the stand-in server knows no way to, and warm() is replaced besides.
  private static final String GUARD =
      """
      import glob, json, os, sys, time, types
      sys.dont_write_bytecode = True
      sys.path.insert(0, ROOT)
      import pilot, play

      decks = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'decks')
      path = lambda name: os.path.join(decks, name)
      has = lambda name: os.path.exists(path(name))

      def read(name):
          with open(path(name), encoding='utf-8') as f:
              return f.read()

      def once(name):
          text = read(name)
          os.remove(path(name))
          return text

      def note(name, text, mode='w'):
          os.makedirs(decks, exist_ok=True)
          if mode == 'a':
              with open(path(name), 'a') as f:
                  f.write(text)
              return
          with open(path(name + '.part'), 'w', encoding='utf-8') as f:
              f.write(text)
          os.replace(path(name + '.part'), path(name))

      note('process-%d' % os.getpid(), json.dumps(
          dict(pid=os.getpid(), what=sys.argv[1], argv=sys.argv, env=dict(os.environ))))
      port = read('server').strip() if has('server') else '9'
      real = play.fetch

      def fetch(req, timeout):
          url = req if isinstance(req, str) else req.full_url
          for own in ('1234', '11434'):
              if url.startswith('http://127.0.0.1:%s/' % own):
                  url = url.replace(own, port, 1)
                  if isinstance(req, str):
                      req = url
                  else:
                      req.full_url = url
          return real(req, timeout)

      play.fetch = fetch
      play.time = types.SimpleNamespace(sleep=lambda s: None, time=time.time)

      def warm(self):
          note('loaded', self.name + '\\n', 'a')
          while has('hold-load'):
              time.sleep(0.02)

      play.Model.warm = warm
      listed = play.Model.available

      def available(url=None):
          if has('die-models'):
              os._exit(3)
          while has('hang-models'):
              time.sleep(0.02)
          return listed(url)

      play.Model.available = staticmethod(available)
      request = pilot._request

      def asked(line, *names):
          values = request(line, *names)
          note('stdin-%d' % os.getpid(), line.decode())
          if 'key' not in names:
              if has('die-load'):
                  os._exit(3)
              if has('vanish-load'):
                  values[names.index('model')] = 'nothing-like-it'
              return values
          name = values[names.index('name')]
          if has('die-' + name):
              once('die-' + name)
              os._exit(3)
          if has('mute-' + name):
              time.sleep(60)
              os._exit(3)
          if has('shout'):
              sys.stderr.write('pilot of %s says why\\n' % name)
              sys.stderr.flush()
          if has('after-result-' + name):  # its last line waits for the table's result
              ended, games = pilot._Out.end, os.path.join(os.path.dirname(decks), 'games')

              def later(out, last=None):
                  while not glob.glob(os.path.join(games, '*', 'result.txt')):
                      time.sleep(0.02)
                  ended(out, last)

              pilot._Out.end = later
          if has('noise-' + name):
              os.write(1, once('noise-' + name).encode())
          if has('late-' + name):  # a problem that shows only when the pilot ends
              problem, end = once('late-' + name), pilot._Out.end

              def ending(out, last=None):
                  def with_problem():
                      said = last()
                      said['end']['problem'] = problem
                      return said

                  end(out, last and with_problem)

              pilot._Out.end = ending
          return values

      pilot._request = asked
      pilot.main()
      """;

  static void guard(Path folder) throws IOException {
    String root = Games.JSON.writeValueAsString(WebTest.REPOSITORY.toString());
    Files.writeString(folder.resolve("pilot.py"), GUARD.replace("ROOT", root));
  }

  private static final String BOARD =
      "== Turn 3 (MINE) %s | me 20 life, lib 50 | them 2 life, hand 5 | pool 0\n"
          + "  THEIRS {Test Ogre=1}\n  MINE {Swamp=2, Test Bear=1}\n  MY HAND {Test Bolt=1}\n";
  // The printouts of a short game, as in tests/test_pilot.py.
  static final String PRINTOUTS =
      String.join(
          "====\n",
          "? KEEP? bottom 0 | Swamp, Swamp, Swamp, Test Bear, Test Bear,  [choose 1]\n"
              + "    #0 yes\n    #1 no\n>>> DECISION D1\n",
          "  | Turn: Turn 3 (Ada)\n"
              + BOARD.formatted("MAIN1")
              + "    #0 play Swamp id1\n    #1 cast Test Bear {1}{B} id2\n>>> DECISION D2\n",
          BOARD.formatted("ATTACK")
              + "? ATTACK with which? [choose 0..2]\n    #0 Test Bear 2/2 id3 -> player\n"
              + "    #1 Test Imp 1/1 id4 -> player\n>>> DECISION D3\n",
          BOARD.formatted("MAIN2")
              + "? TARGET for Test Bolt: CARDNAME deals 2 damage to any target. [choose 1]\n"
              + "  HARMFUL\n    #0 Ben\n    #1 Test Ogre 3/3 [theirs] id9\n    #2 Ada\n"
              + ">>> DECISION D4\n",
          BOARD.formatted("MAIN2")
              + "    #0 cast Test Bear {1}{B} id2\n    #1 cast Test Bolt {B} id5\n"
              + ">>> DECISION D5\n");

  /** Makes these seats those of models, which the stand-in asks. */
  static void asks(Path folder, String... seats) throws IOException {
    for (String seat : seats) {
      tell(folder, "printouts-" + seat, PRINTOUTS);
    }
  }

  /** A stand-in for LM Studio. It gives some replies that cannot be used, and reasons by number. */
  static final class ModelServer implements AutoCloseable {
    final List<String> names = new CopyOnWriteArrayList<>();
    final AtomicInteger calls = new AtomicInteger();
    // Calls from this number on are not answered while it stays.
    volatile int hold = Integer.MAX_VALUE;
    volatile boolean gone;
    // Each reason begins so.
    volatile String reason = "reason";
    private volatile boolean closed;
    private final HttpServer server;
    private final ExecutorService pool =
        Executors.newCachedThreadPool(
            task -> {
              Thread thread = new Thread(task, "model server");
              thread.setDaemon(true);
              return thread;
            });

    /** `folder`, a test folder or null, is led here. */
    ModelServer(Path folder, String... models) throws IOException {
      names.addAll(List.of(models));
      server = HttpServer.create(new InetSocketAddress(ViewerApp.here(), 0), 0);
      server.setExecutor(pool);
      server.createContext("/", this::answer);
      server.start();
      if (folder != null) {
        Files.createDirectories(folder.resolve("decks"));
        tell(folder, "server", "" + server.getAddress().getPort());
      }
    }

    String url() {
      return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    private void answer(HttpExchange exchange) throws IOException {
      String path = exchange.getRequestURI().getPath();
      exchange.getRequestBody().readAllBytes();
      ObjectNode said = Games.JSON.createObjectNode();
      int status = 200;
      if (path.equals("/v1/models")) {
        var data = said.putArray("data");
        names.forEach(n -> data.addObject().put("id", n));
      } else if (path.equals("/v1/chat/completions")) {
        int n = calls.getAndIncrement();
        while (n >= hold && !closed) {
          try {
            Thread.sleep(20);
          } catch (InterruptedException e) {
            break;
          }
        }
        status = gone ? 500 : 200;
        said.putArray("choices").addObject().putObject("message").put("content", reply(n));
      } else {
        status = 404;
      }
      byte[] body = said.toString().getBytes(StandardCharsets.UTF_8);
      try (exchange) {
        exchange.sendResponseHeaders(status, body.length);
        exchange.getResponseBody().write(body);
      } catch (IOException e) {
        // The pilot has ended.
      }
    }

    private String reply(int n) {
      if (n % 5 == 1) {
        return "no idea";
      }
      ObjectNode reply = Games.JSON.createObjectNode().put("reason", reason + " " + n);
      reply.putArray("choice").add(n % 5 == 2 ? 2 : n % 5 == 4 ? 9 : 1);
      return reply.put("plan", "attack next turn").toString();
    }

    @Override
    public void close() {
      closed = true;
      server.stop(0);
      pool.shutdownNow();
    }
  }

  /** Every process of pilot.py that was started for this folder: pid, what, argv and env. */
  static List<JsonNode> processes(Path folder) throws IOException {
    List<JsonNode> all = new ArrayList<>();
    for (Path note : notes(folder, "process-")) {
      all.add(Games.JSON.readTree(Files.readString(note)));
    }
    return all;
  }

  static List<Long> pids(Path folder, String what) throws IOException {
    return processes(folder).stream()
        .filter(p -> p.get("what").asString().equals(what))
        .map(p -> p.get("pid").asLong())
        .toList();
  }

  static List<Path> notes(Path folder, String start) throws IOException {
    try (Stream<Path> all = Files.list(folder.resolve("decks"))) {
      return all.filter(f -> f.getFileName().toString().startsWith(start))
          .filter(f -> !f.toString().endsWith(".part"))
          .sorted()
          .toList();
    }
  }

  /** The pilots of this folder are all gone: those that play and those that load. */
  static void assertNoPilot(Path folder) throws IOException {
    for (JsonNode process : processes(folder)) {
      if (!process.get("what").asString().equals("models")) {
        assertTrue(!alive(process.get("pid").asLong()), "left behind: " + process.get("argv"));
      }
    }
  }

  /**
   * A program that stands where Python does, and runs `script`. A shell writes it. If this JVM had
   * the file open, a program that another thread starts at that moment would hold it open too, and
   * Linux does not start a file that is open for writing ("Text file busy").
   */
  static Path program(Path file, String script) throws IOException {
    Files.createDirectories(file.getParent());
    Process shell =
        new ProcessBuilder(
                "/bin/sh", "-c", "cat > \"$1\" && chmod +x \"$1\"", "sh", file.toString())
            .redirectError(ProcessBuilder.Redirect.INHERIT)
            .start();
    try (var in = shell.getOutputStream()) {
      in.write(("#!/bin/sh\n" + script + "\n").getBytes(StandardCharsets.UTF_8));
    }
    assertEquals(0, shell.onExit().join().exitValue());
    return file;
  }

  @Test
  @EnabledOnOs({OS.MAC, OS.LINUX})
  void noModelsOnWindows() throws Exception {
    Path bin = Files.createDirectories(temp.resolve("bin"));
    Path looked = temp.resolve("looked");
    for (String name : List.of("python3", "python")) {
      Path python = Files.writeString(bin.resolve(name), "#!/bin/sh\n: >'" + looked + "'\n");
      assertTrue(python.toFile().setExecutable(true));
    }
    Files.writeString(temp.resolve("pilot.py"), "");
    Map<String, String> environment = Map.of("PATH", bin.toString());
    for (String os : List.of("Windows 11", "Windows Server 2022")) {
      Pilots windows = new Pilots(temp, null, environment, os);
      assertEquals(
          "Local models do not work on Windows yet. Forge's AI plays without them.",
          windows.missing());
      assertEquals(List.of(), windows.models());
      assertTrue(Files.notExists(looked), "a program was started on " + os);
    }
    for (String os : List.of("Mac OS X", "Linux")) {
      Files.deleteIfExists(looked);
      assertEquals("", new Pilots(temp, null, environment, os).missing(), os);
      assertTrue(Files.exists(looked), os);
    }
  }

  /** Only Linux refuses to start such a file, so elsewhere this could not fail. */
  @Test
  @EnabledOnOs(OS.LINUX)
  void aNewProgramStartsWhileOthersDo() throws Exception {
    AtomicBoolean over = new AtomicBoolean();
    ExecutorService pool = Executors.newFixedThreadPool(4);
    try {
      List<Future<?>> others = new ArrayList<>();
      for (int i = 0; i < 4; i++) {
        others.add(
            pool.submit(
                () -> {
                  while (!over.get()) {
                    new ProcessBuilder("true").start().waitFor();
                  }
                  return null;
                }));
      }
      for (int i = 0; i < 200; i++) {
        Path file = program(temp.resolve("new/" + i), "exit 0");
        assertEquals(0, new ProcessBuilder(file.toString()).start().waitFor());
      }
      over.set(true);
      for (Future<?> other : others) {
        other.get(30, TimeUnit.SECONDS);
      }
    } finally {
      over.set(true);
      pool.shutdownNow();
    }
  }

  private static final String VERSION = "import sys; sys.exit(sys.version_info < (3, 9))";

  private static final class Works implements Predicate<List<String>> {
    final List<String> asked = new ArrayList<>();
    final Predicate<List<String>> answer;

    Works(Predicate<List<String>> answer) {
      this.answer = answer;
    }

    @Override
    public boolean test(List<String> command) {
      asked.add(command.get(0));
      if (!command.get(0).equals("xcode-select")) {
        assertEquals(List.of(command.get(0), "-c", VERSION), command);
      } else {
        assertEquals(List.of("xcode-select", "-p"), command);
      }
      return answer.test(command);
    }
  }

  @Test
  void findsPython() throws Exception {
    Path first = temp.resolve("first");
    Path second = temp.resolve("second");
    String python3 = program(first.resolve("python3"), "").toString();
    String python = program(second.resolve("python"), "").toString();
    program(second.resolve("python3"), "");
    String path = first + File.pathSeparator + File.pathSeparator + second;
    Map<String, String> plain = Map.of("PATH", path);

    Works all = new Works(c -> true);
    assertEquals(python3, Pilots.python(plain, false, all));
    assertEquals(List.of(python3), all.asked);
    // The first one of each name, and `python` only if `python3` is too old.
    Works old = new Works(c -> !c.get(0).endsWith("python3"));
    assertEquals(python, Pilots.python(plain, false, old));
    assertEquals(List.of(python3, python), old.asked);
    assertNull(Pilots.python(plain, false, new Works(c -> false)));
    assertNull(Pilots.python(Map.of("PATH", ""), false, all));
    assertNull(Pilots.python(Map.of(), false, all));

    // PYTHON comes first, and nothing else is tried in its place.
    Works set = new Works(c -> true);
    assertEquals("/x/py", Pilots.python(Map.of("PATH", path, "PYTHON", "/x/py"), false, set));
    assertEquals(List.of("/x/py"), set.asked);
    Works bad = new Works(c -> !c.get(0).equals("/x/py"));
    assertNull(Pilots.python(Map.of("PATH", path, "PYTHON", "/x/py"), false, bad));
    assertEquals(List.of("/x/py"), bad.asked);
    // A bare name is looked for on the PATH, and an empty value is no value.
    assertEquals(python, Pilots.python(Map.of("PATH", path, "PYTHON", "python"), false, all));
    assertEquals(python3, Pilots.python(Map.of("PATH", path, "PYTHON", ""), false, all));

    Map<String, String> apple = Map.of("PYTHON", "/usr/bin/python3");
    Works without = new Works(c -> !c.get(0).equals("xcode-select"));
    assertNull(Pilots.python(apple, true, without));
    assertEquals(List.of("xcode-select"), without.asked);
    Works with = new Works(c -> true);
    assertEquals("/usr/bin/python3", Pilots.python(apple, true, with));
    assertEquals(List.of("xcode-select", "/usr/bin/python3"), with.asked);
    Works linux = new Works(c -> true);
    assertEquals("/usr/bin/python3", Pilots.python(apple, false, linux));
    assertEquals(List.of("/usr/bin/python3"), linux.asked);

    // One that does not answer in 5 seconds is no Python.
    Path hangs = program(temp.resolve("hangs/python"), "exec sleep 60");
    long from = System.nanoTime();
    Pilots waiting = new Pilots(temp, null, Map.of("PYTHON", hangs.toString()));
    assertTrue(waiting.missing().startsWith("Local models need Python"));
    assertTrue(seconds(from) < 30, "it waited " + seconds(from) + " s");

    // It is looked for once, however often it is asked.
    Path folder = TableTest.standIn(temp.resolve("folder"));
    try (ModelServer server = new ModelServer(folder, MODEL)) {
      Path log = temp.resolve("log");
      Path logged =
          program(
              temp.resolve("logged/python"), "echo \"$1\" >> '" + log + "'\nexec python3 \"$@\"");
      Pilots pilots = new Pilots(folder, server.url(), Map.of("PYTHON", logged.toString()));
      Launcher launcher = new Launcher(folder, pilots);
      try {
        // A game without a model starts no Python.
        assertEquals("", launcher.start(LauncherTest.asked(1)));
        assertTrue(!Files.exists(log), "Python was started");
        launcher.stop();
        until("the set is over", () -> !launcher.options().get("running").asBoolean());
        for (int i = 0; i < 5; i++) {
          assertEquals("[\"" + MODEL + "\"]", launcher.options().get("models").toString());
        }
        assertEquals(1, Files.readAllLines(log).stream().filter("-c"::equals).count());
      } finally {
        launcher.close();
      }
    }
  }

  private static long seconds(long from) {
    return TimeUnit.NANOSECONDS.toSeconds(System.nanoTime() - from);
  }

  @Test
  void oneProcessForTheList() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    ExecutorService pool = Executors.newCachedThreadPool();
    try (ModelServer server = new ModelServer(folder, MODEL)) {
      Pilots pilots = new Pilots(folder, server.url());
      Launcher launcher = new Launcher(folder, pilots);
      try {
        List<Future<List<String>>> asked = new ArrayList<>();
        for (int i = 0; i < 20; i++) {
          asked.add(pool.submit(pilots::models));
        }
        for (Future<List<String>> each : asked) {
          assertEquals(List.of(MODEL), each.get(30, TimeUnit.SECONDS));
        }
        for (int i = 0; i < 20; i++) {
          assertEquals("[\"" + MODEL + "\"]", launcher.options().get("models").toString());
        }
        // "Look again" finds a model that was loaded meanwhile.
        server.names.add("later/model");
        assertEquals(List.of(MODEL, "later/model"), pilots.models());
        assertEquals(
            "[\"" + MODEL + "\",\"later/model\"]", launcher.options().get("models").toString());
        server.names.remove("later/model");
        assertEquals(1, pids(folder, "models").size());
        long first = pids(folder, "models").get(0);

        tell(folder, "hang-models", "");
        long from = System.nanoTime();
        Future<List<String>> one = pool.submit(pilots::models);
        Future<List<String>> two = pool.submit(() -> pilots.models());
        Future<ObjectNode> options = pool.submit(launcher::options);
        Thread.sleep(500); // For them to be waiting.
        // Nothing that Start, Stop or /game needs is held meanwhile.
        Future<String> others =
            pool.submit(
                () -> {
                  launcher.stop();
                  launcher.shown("live", 0, 0);
                  return launcher.start(LauncherTest.asked(1).put("deck_a", "none"));
                });
        assertEquals("Pick a deck for both players.", others.get(5, TimeUnit.SECONDS));
        assertTrue(!one.isDone(), "it did not hang");
        assertEquals(List.of(), one.get(40, TimeUnit.SECONDS));
        assertTrue(seconds(from) >= 11, "it did not wait 12 seconds");
        // Whoever waited beside it does not wait 12 seconds more.
        assertEquals(List.of(), two.get(5, TimeUnit.SECONDS));
        assertEquals("[]", options.get(5, TimeUnit.SECONDS).get("models").toString());
        until("the end of the one that hung", () -> !alive(first));
        assertEquals("", pilots.missing());

        Files.delete(folder.resolve("decks/hang-models"));
        assertEquals(List.of(MODEL), pilots.models());
        assertEquals(2, pids(folder, "models").size());

        tell(folder, "die-models", "");
        assertEquals(List.of(), pilots.models());
        String gone =
            "Python could not look for local models. The window that Magic Table runs in says why.";
        assertEquals(gone, pilots.missing());
        Files.delete(folder.resolve("decks/die-models"));
        assertEquals(List.of(), pilots.models());
        ObjectNode after = launcher.options();
        assertEquals(gone, after.get("nomodel").asString());
        assertEquals(
            List.of("nomodel", "builder", "formats", "coach"),
            List.copyOf(after.propertyNames()).subList(after.size() - 4, after.size()));
        assertEquals(gone, launcher.start(LauncherTest.asked(1).put("ada", "local:" + MODEL)));
        assertEquals(2, pids(folder, "models").size());
      } finally {
        launcher.close();
      }
      // close() ends the process.
      Pilots closed = new Pilots(folder, server.url());
      closed.models();
      long last =
          pids(folder, "models").stream().filter(TableTest::alive).findFirst().orElseThrow();
      closed.close();
      until("the end of the models process", () -> !alive(last));
      assertEquals(List.of(), closed.models());
      assertEquals("", closed.missing());
      for (long each : pids(folder, "models")) {
        until("no models process is left", () -> !alive(each));
      }
      // Nothing is started after close(), also by one that never had a process.
      Pilots never = new Pilots(folder, server.url());
      never.close();
      assertEquals(List.of(), never.models());
      for (long each : pids(folder, "models")) {
        until("no models process is left", () -> !alive(each));
      }
    } finally {
      pool.shutdownNow();
    }
  }
}
