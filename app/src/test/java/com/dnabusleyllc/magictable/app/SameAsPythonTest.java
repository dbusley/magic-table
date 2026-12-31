// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.WebTest.SIX;
import static com.dnabusleyllc.magictable.app.WebTest.ask;
import static com.dnabusleyllc.magictable.app.WebTest.folder;
import static com.dnabusleyllc.magictable.app.WebTest.get;
import static com.dnabusleyllc.magictable.app.WebTest.replay;
import static com.dnabusleyllc.magictable.app.WebTest.request;
import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.function.Predicate;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.Execution;
import org.junit.jupiter.api.parallel.ExecutionMode;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import tools.jackson.core.json.JsonReadFeature;
import tools.jackson.core.json.JsonWriteFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * viewer.py, with the launcher of app.py, and the app on the same folder. Only the differences in
 * section 4 of specs 024 and 037 are allowed.
 */
// Most tests wait for Python and for games, so they run side by side.
@Execution(ExecutionMode.CONCURRENT)
class SameAsPythonTest {
  // viewer.py with app.py's menu, on a port of its own, until its stdin closes. A game is played
  // with the stand-in, or only waits for Stop.
  private static final String VIEWER =
      """
      import contextlib, io, os, shutil, sys, time
      sys.path.insert(0, sys.argv[1])
      import app, play, runtime, viewer
      app.H = play.H = runtime.H = viewer.H = folder = sys.argv[2]
      # A test never reaches a model server, also when it is wrong.
      # With the address of a stand-in as the fourth argument, its models are listed.
      url = sys.argv[4] if len(sys.argv) > 4 else 'http://127.0.0.1:9'
      if len(sys.argv) == 4:
          play.Model.available = staticmethod(lambda url=None: [])
          play.Model._get = None
      play.Model.__init__ = None
      def idle(self, a):
          while not self.show.stop:
              time.sleep(0.01)
          self.note = ''
      if sys.argv[3] == 'idle':
          app.Launcher.work = idle
      # Another process may take a port between play.py finding it free and the table binding it.
      one_game = play.one_game
      def again_if_taken(*args, **kwargs):
          games = folder + '/games'
          made = lambda: set(os.listdir(games)) if os.path.isdir(games) else set()
          for again in (True, True, True, False):
              before = made()
              try:
                  return one_game(*args, **kwargs)
              except SystemExit as e:
                  said = str(e.code)
                  if not (again and said.startswith('The table did not start:')
                          and 'java.net.BindException: Address already in use' in said):
                      raise
                  for game in made() - before:
                      shutil.rmtree(games + '/' + game)
      play.one_game = again_if_taken
      show = viewer.Show()
      show.launcher = app.Launcher(show, url)
      Server = viewer.ThreadingHTTPServer
      viewer.ThreadingHTTPServer = lambda address, handler: Server((address[0], 0), handler)
      with contextlib.redirect_stdout(io.StringIO()):
          server = viewer.serve(show, False)
      print(server.server_port, flush=True)
      sys.stdout = io.StringIO()
      sys.stdin.read()
      """;

  private static Process viewerPy(Path folder, String games, String... url) throws IOException {
    List<String> command =
        new ArrayList<>(
            List.of(
                "python3", "-c", VIEWER, WebTest.REPOSITORY.toString(), folder.toString(), games));
    command.addAll(List.of(url));
    ProcessBuilder builder =
        new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.DISCARD);
    builder.environment().put("PYTHONDONTWRITEBYTECODE", "1");
    builder
        .environment()
        .put("JAVA", Path.of(System.getProperty("java.home"), "bin", "java").toString());
    return builder.start();
  }

  // Reads the Infinity that both send for a huge number, and keeps it apart from the text.
  private static final JsonMapper PLAIN =
      JsonMapper.builder()
          .enable(JsonReadFeature.ALLOW_NON_NUMERIC_NUMBERS)
          .disable(JsonWriteFeature.WRITE_NAN_AS_STRINGS)
          .build();

  @TempDir Path temp;

  private int python;
  private int app;

  private interface Comparison {
    void run() throws IOException;
  }

  private void against(Path folder, Comparison comparison) throws IOException {
    against(folder, null, comparison);
  }

  /** The same, with app.py asking the model server at `url`, if it is not null. */
  private void against(Path folder, String url, Comparison comparison) throws IOException {
    Path decks = Files.createDirectories(folder.resolve("decks"));
    for (String deck : List.of("red", "my_deck")) {
      if (!Files.exists(decks.resolve(deck + ".txt"))) {
        Files.writeString(decks.resolve(deck + ".txt"), "60 Mountain\n");
      }
    }
    Process process = url == null ? viewerPy(folder, "idle") : viewerPy(folder, "idle", url);
    try (WebTest.Running server = WebTest.start(folder);
        BufferedReader out =
            new BufferedReader(
                new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
      String port = out.readLine();
      assertNotNull(port, "viewer.py did not start");
      python = Integer.parseInt(port);
      app = server.port();
      comparison.run();
    } finally {
      process.destroyForcibly();
    }
  }

  private static String about(String request) {
    String line = request.lines().findFirst().orElse("");
    return request.substring(0, Math.min(200, request.length())).replace("\r\n", " | ")
        + " "
        + line.length();
  }

  private static Set<String> ownHeaders(WebTest.Answer answer) {
    Set<String> names = new HashSet<>(answer.headers().keySet());
    names.removeAll(
        Set.of(
            "Server", "Date", "Connection", "Content-Length", "Transfer-Encoding", "Content-Type"));
    return names;
  }

  /** The same status, Content-Type, headers and body. */
  private void same(String request) throws IOException {
    WebTest.Answer theirs = ask(python, request);
    WebTest.Answer ours = ask(app, request);
    String about = about(request);
    assertEquals(200, theirs.status(), about);
    assertEquals(200, ours.status(), about);
    // "The space in text/html; charset=utf-8 may differ."
    assertEquals(
        theirs.header("Content-Type").replace("; ", ";"),
        ours.header("Content-Type").replace("; ", ";"),
        about);
    assertEquals(Set.copyOf(SIX), ownHeaders(theirs), about);
    assertEquals(Set.copyOf(SIX), ownHeaders(ours), about);
    for (String name : SIX) {
      assertEquals(theirs.headers().get(name), ours.headers().get(name), about);
    }
    if (ours.header("Content-Type").equals("application/json")) {
      // Parsed, and written again in the order of the fields.
      JsonNode mine = PLAIN.readTree(ours.text());
      if (request.startsWith("GET /options")) {
        // Only this app says that a person can have a seat.
        assertTrue(((ObjectNode) mine).remove("person").asBoolean(), about);
        assertTrue(((ObjectNode) mine).remove("builder").asBoolean(), about);
        assertEquals(2, ((ObjectNode) mine).remove("formats").size(), about);
        assertTrue(((ObjectNode) mine).remove("coach").asBoolean(), about);
      }
      assertEquals(
          PLAIN.writeValueAsString(PLAIN.readTree(theirs.text())),
          PLAIN.writeValueAsString(mine),
          about);
      assertTrue(ours.text().chars().allMatch(c -> c < 128), about);
    } else {
      assertArrayEquals(theirs.body(), ours.body(), about);
    }
  }

  /** Both refuse with one status. Only the headers and the text differ. */
  private void refused(int status, String request) throws IOException {
    WebTest.Answer theirs = ask(python, request);
    assertEquals(status, theirs.status(), about(request));
    assertEquals("text/html;charset=utf-8", theirs.header("Content-Type"), about(request));
    assertEquals(Set.of(), ownHeaders(theirs), about(request));
    differs(status, request);
  }

  /** A row of the table: what the app answers there, whatever viewer.py does. */
  private void differs(int status, String request) throws IOException {
    WebTest.Answer ours = ask(app, request);
    assertEquals(status, ours.status(), about(request));
    assertEquals(
        Set.copyOf(SIX), new HashSet<>(ownHeaders(ours).stream().filter(SIX::contains).toList()));
    if (status == 400 || status == 414) {
      // Tomcat's own small page, which says what language it is in.
      assertEquals("text/html;charset=utf-8", ours.header("Content-Type"), about(request));
      Set<String> names = ownHeaders(ours);
      names.remove("Content-Language");
      assertEquals(Set.copyOf(SIX), names, about(request));
    } else {
      assertEquals("text/plain;charset=utf-8", ours.header("Content-Type"), about(request));
      String text = Map.of(403, "Forbidden.", 404, "Not found.", 501, "Not supported.").get(status);
      assertEquals(text, ours.text(), about(request));
      assertEquals(Set.copyOf(SIX), ownHeaders(ours), about(request));
    }
  }

  private static final String NONE =
      "{\"id\":\"\",\"frames\":[],\"feed\":[],\"cards\":{},\"live\":false}";

  private void empty(String id) throws IOException {
    WebTest.Answer ours = ask(app, get("/game?id=" + id));
    assertEquals(200, ours.status(), id);
    assertEquals(NONE, ours.text(), id);
    assertEquals("application/json", ours.header("Content-Type"), id);
    assertEquals(Set.copyOf(SIX), ownHeaders(ours), id);
  }

  @Test
  void sameAnswers() throws IOException {
    Path folder = folder(temp);
    replay(folder, "café", "{\"frames\": [], \"feed\": [], \"id\": \"café\"}");
    replay(folder, "g 1", "{\"frames\": [], \"feed\": []}");
    replay(folder, "live", "{\"frames\": [], \"feed\": []}");
    // Left out of the list. It shows only while the list is not full.
    replay(folder, ".hidden", "{\"frames\": [], \"feed\": []}");
    // Too large for a double: both send Infinity.
    replay(folder, "huge", "{\"frames\": [1e400, -1e400], \"feed\": [], \"x\": {\"y\": 1e400}}");
    summary(folder, "huge", "{\"winner\": 1e400, \"turns\": -1e400, \"label\": [1e400]}");
    replay(folder, "noframes", "{\"feed\": []}");
    replay(folder, "nan", "{\"frames\": [], \"feed\": [], \"x\": NaN}");
    replay(folder, "broken", "{\"frames\": [], \"feed\": []}");
    Path broken = folder.resolve("games/broken/replay.json.gz");
    byte[] bytes = Files.readAllBytes(broken);
    Arrays.fill(bytes, 10, bytes.length - 8, (byte) 0xff);
    Files.write(broken, bytes);
    against(
        folder,
        () -> {
          for (String path : List.of("/", "/ada.svg", "/ben.svg", "/options", "/games", "/game")) {
            same(get(path));
            same(get(path + "?x=1&from=1"));
          }
          List<String> queries = new ArrayList<>();
          for (String key : List.of("from", "feed")) {
            for (String value :
                List.of(
                    "1",
                    "3",
                    "4",
                    "99",
                    "2147483648",
                    "99999999999999999999999",
                    "0001",
                    "-1",
                    "+1",
                    "1.5",
                    "x",
                    "",
                    "%31",
                    "%D9%A2",
                    "%F0%9D%9F%90",
                    "%C2%B2",
                    "%zz",
                    "%ff")) {
              queries.add("id=g1&" + key + "=" + value);
            }
            queries.add("id=g1&" + key + "=&" + key + "=2");
            queries.add("id=g1&" + key + "=1&" + key + "=2");
            queries.add("id=g1&" + key + "&" + key + "=2");
          }
          queries.addAll(
              List.of(
                  "id=g1&from=1&feed=2",
                  "id=g1",
                  "%69d=g1",
                  "id=g%31",
                  "id=huge",
                  "id=.hidden",
                  "id=caf%C3%A9",
                  "id=g+1",
                  "id=g%201",
                  "id=",
                  "id",
                  "id=&id=g1",
                  "id=g1&id=nothing",
                  "id=nothing&id=g1",
                  "&&id=g1&",
                  "ID=g1",
                  "id=%zz",
                  "id=%",
                  "id=%4",
                  "id=g1%",
                  "id=../..",
                  "id=..%2f..%2fdecks",
                  "id=/etc",
                  "id=%00",
                  "id=%ff",
                  "id=%ED%A0%80",
                  "id=live",
                  "id=nothing",
                  "id=g1;from=1",
                  "id=g1=2",
                  "id==g1",
                  "",
                  "from=1"));
          for (String query : queries) {
            same(get("/game?" + query));
          }
          same(get("/games", "Host: localhost"));
          same(get("/games", "Host: localhost:8"));
          same(get("/games", "Sec-Fetch-Site: same-origin"));
          same(get("/games", "Sec-Fetch-Site: none"));
          same(get("/", "Sec-Fetch-Site: cross-site"));
          same(get("http://127.0.0.1:%PORT%/games", "Host: 127.0.0.1:%PORT%"));
          same(get("/games", "Origin: http://evil.example"));

          // In the order of the table: each request would also fail a later check.
          for (String method :
              List.of("PUT", "DELETE", "OPTIONS", "TRACE", "PATCH", "get", "SPAM")) {
            refused(501, request(method + " /games"));
            refused(
                501,
                request(method + " /nothing", "Host: evil.example", "Sec-Fetch-Site: cross-site"));
          }
          refused(501, request("OPTIONS *"));
          refused(501, request("OPTIONS *", "Host: evil.example"));
          assertEquals(501, ask(python, request("HEAD /")).status());
          assertEquals(501, ask(app, request("HEAD /")).status());
          assertEquals(501, ask(python, request("CONNECT a:1")).status());
          assertEquals(501, ask(app, request("CONNECT a:1")).status());
          for (String host :
              List.of("evil.example", "LOCALHOST", "127.0.0.1.evil.example", "[::1]", "")) {
            refused(403, get("/games", "Host: " + host));
            refused(403, get("/nothing", "Host: " + host));
            refused(403, request("POST /games", "Host: " + host));
          }
          refused(403, request("POST /nothing", "Sec-Fetch-Site: cross-site"));
          refused(403, get("/games", "Sec-Fetch-Site: cross-site"));
          refused(403, get("/nothing", "Sec-Fetch-Site: cross-site"));
          for (String path :
              List.of(
                  "/nothing",
                  "/viewer.html",
                  "/play.py",
                  "/games/",
                  "/GAMES",
                  "/g%61mes",
                  "/%2F",
                  "/games/g1/replay.json.gz",
                  "/game/",
                  "/ada.svg/")) {
            refused(404, get(path.equals("/%2F") ? "/%41" : path));
          }

          // The table of differences.
          for (String path :
              List.of("/../play.py", "/%2e%2e/play.py", "/a%2fb", "/|", "/#a", "/games#a")) {
            differs(400, get(path));
          }
          differs(400, get("/games", "Host:none"));
          differs(400, get("/games", "Host: a_b"));
          differs(400, get("/games", "Host: 127.0.0.1", "Host: 127.0.0.1"));
          differs(400, get("/games", "Content-Length: x"));
          for (String raw : List.of("|", "\"", "{", "[", "\\", "é")) {
            differs(400, get("/game?id=" + raw));
          }
          // Longer than Tomcat's buffer (73,728). A shorter one gets 400 if it arrives in parts.
          differs(414, get("/" + "a".repeat(80_000)));
          refused(404, get("//games", "Sec-Fetch-Site: none").replace("//games", "/nothing"));
          differs(404, get("//games"));
          differs(404, get("/games;x=1"));
          differs(400, get("/games", "Host: 127.0.0.1:x"));
          differs(400, get("/games", "Host: localhost:1:2"));
          differs(400, get("http://evil.example/games"));
          for (String id : List.of("broken", "noframes", "nan")) {
            empty(id);
          }
        });
  }

  @Test
  void sameGames() throws IOException {
    Path folder = folder(temp);
    String reason = "Caf\\u00e9 \\u2014 \\ud83d\\ude00, half: \\ud83d, raw: é —";
    replay(
        folder,
        "20261225-000001",
        "{\"zzz\": {\"b\": 1.0, \"a\": [null, true, 116.6, 1e-7, 1e22, -0.0,"
            + " 123456789012345678901234567890]}, \"id\": \"20261225-000001\", \"result\": null,"
            + " \"frames\": [{\"at\": 1.0, \"turn\": 1}, {\"at\": 116.6}], \"feed\": [{\"why\": \""
            + reason
            + "\", \"at\": 1.0}], \"cards\": {\"Zed\": \"z\", \"Abe\": \"a\", \"Caf\\u00e9"
            + " \\ud83d\\ude00\": \"\"}, \"live\": true, \"last\": 1}");
    summary(
        folder,
        "20261225-000001",
        "{\"winner\": \"" + reason + "\", \"turns\": 7.0, \"label\": null," + " \"more\": 1}");
    String game = "{\"frames\": [1], \"feed\": [], \"cards\": {}}";
    replay(folder, "no-summary", game);
    replay(folder, "bad-summary", game);
    summary(folder, "bad-summary", "{\"winner\": ");
    replay(folder, "part-summary", game);
    summary(folder, "part-summary", "{\"turns\": 3}");
    replay(folder, "damaged", game);
    Files.writeString(folder.resolve("games/damaged/replay.json.gz"), "not gzip at all");
    replay(folder, "cut-off", game);
    Path cut = folder.resolve("games/cut-off/replay.json.gz");
    Files.write(cut, Arrays.copyOf(Files.readAllBytes(cut), 20));
    replay(folder, "not-json", "{\"frames\": [");
    // Bytes that are not UTF-8.
    replay(folder, "latin-1", game);
    try (var out =
        new java.util.zip.GZIPOutputStream(
            Files.newOutputStream(folder.resolve("games/latin-1/replay.json.gz")))) {
      out.write("{\"frames\": [\"é\"], \"feed\": []}".getBytes(StandardCharsets.ISO_8859_1));
    }
    // The player's own last turn, from logs that are plain and logs that are odd.
    String three = "Turn: Turn 1 (Ada)\nTurn: Turn 2 (Ben)\nTurn: Turn 3 (Ben)\n";
    Map<String, String> turns = new LinkedHashMap<>();
    turns.put(logged(folder, "plain", "Ben", three), "Ben's turn 2");
    turns.put(logged(folder, "extra", "Ada", three + "Turn: Turn 4 (Ada)\n"), "Ada's turn 2");
    turns.put(logged(folder, "gap", "Ben", three.replace("Turn 2", "Turn 4")), "");
    turns.put(logged(folder, "void", "void", three), "");
    turns.put(logged(folder, "windows", "draw", three.replace("\n", "\r\n")), "Ben's turn 2");
    turns.put(logged(folder, "old-mac", "Ben", three.replace("\n", "\r")), "Ben's turn 2");
    turns.put(
        logged(folder, "digits", "Ben", three.replace("Turn 3", "Turn \u0663")), "Ben's turn 1");
    turns.put(logged(folder, "mark", "Ben", "\ufeff" + three), "");
    turns.put(
        logged(folder, "huge-log", "Ben", "x".repeat(3_000_000) + "\n" + three), "Ben's turn 2");
    turns.put(logged(folder, "other-breaks", "Ben", three.replace("\n", "\u2028")), "");
    // Each sequence is damage that is replaced, also in a line that begins a turn.
    String damaged = logged(folder, "not-utf-8", "Ben", "");
    var bytes = new ByteArrayOutputStream();
    for (int[] bad :
        new int[][] {{0xff, 0xfe}, {0xed, 0xa0, 0x80}, {0xc0, 0xaf}, {0xf0, 0x9f}, {0xc3}}) {
      for (int b : bad) {
        bytes.write(b);
      }
      bytes.write('\n');
      bytes.writeBytes("Turn: Turn 4 (Ada".getBytes(StandardCharsets.US_ASCII));
      bytes.write(bad[0]);
      bytes.writeBytes(")\n".getBytes(StandardCharsets.US_ASCII));
    }
    bytes.writeBytes(three.getBytes(StandardCharsets.US_ASCII));
    Files.write(folder.resolve("games/" + damaged + "/gamelog.txt"), bytes.toByteArray());
    turns.put(damaged, "Ben's turn 2");
    String nested = logged(folder, "folder-log", "Ben", "");
    Files.delete(folder.resolve("games/" + nested + "/gamelog.txt"));
    Files.createDirectory(folder.resolve("games/" + nested + "/gamelog.txt"));
    turns.put(nested, "");
    turns.put("no-summary", "");
    // Their order differs by name alone, by name with a slash, and by UTF-16 unit.
    for (String id : List.of("z", "z-1", "zＡ", "z𝐀")) {
      replay(folder, id, game);
    }
    Files.createDirectories(folder.resolve("games/unfinished"));
    Files.writeString(folder.resolve("games/a-file"), "");
    List<String> ids = new ArrayList<>();
    try (var all = Files.list(folder.resolve("games"))) {
      all.forEach(path -> ids.add(path.getFileName().toString()));
    }
    // More than the list holds.
    for (int i = 0; i < 205; i++) {
      replay(folder, "20261224-" + (1000 + i), game);
      summary(folder, "20261224-" + (1000 + i), "{\"winner\": \"Ada\", \"turns\": " + i + "}");
    }
    ids.addAll(List.of("20261224-1000", "20261224-1204"));
    against(
        folder,
        () -> {
          same(get("/games"));
          JsonNode listed = PLAIN.readTree(ask(app, get("/games")).text());
          assertEquals(200, listed.size());
          Map<String, String> on = new LinkedHashMap<>();
          for (JsonNode one : listed) {
            on.put(one.get("id").asString(), one.get("on").asString());
          }
          turns.forEach((id, want) -> assertEquals(want, on.get(id), id));
          for (String id : ids) {
            String encoded = java.net.URLEncoder.encode(id, StandardCharsets.UTF_8);
            same(get("/game?id=" + encoded));
            same(get("/game?from=1&feed=1&id=" + encoded));
          }
        });
  }

  /** A finished game with this winner and log. */
  private static String logged(Path folder, String name, String winner, String log)
      throws IOException {
    String id = "20261225-" + name;
    replay(folder, id, "{\"frames\": [], \"feed\": []}");
    summary(folder, id, "{\"winner\": \"" + winner + "\", \"turns\": 3}");
    Files.writeString(folder.resolve("games/" + id + "/gamelog.txt"), log);
    return id;
  }

  // play.py itself, in a folder with the stand-in. It serves only if asked, until its stdin closes.
  private static final String PLAY =
      """
      import io, sys
      repository, folder, view = sys.argv[1], sys.argv[2], sys.argv[3]
      sys.path.insert(0, repository)
      import play, runtime, viewer
      play.H = runtime.H = viewer.H = folder
      out = sys.stdout
      Server = viewer.ThreadingHTTPServer
      viewer.ThreadingHTTPServer = lambda address, handler: Server((address[0], 0), handler)
      serve = viewer.serve
      def served(show):
          server = serve(show, False)
          print(server.server_port, file=out, flush=True)
          return server
      viewer.serve = served
      decks = [folder + '/decks/red.txt', folder + '/decks/auras.txt']
      more = sys.argv[4:] or ['--ada', 'ai', '--ben', 'ai']
      sys.argv = ['play.py', *decks, *more]
      if view != 'view':
          sys.argv.append('--no-view')
      # Another process may take a port between play.py finding it free and the table binding it.
      import os, shutil
      one_game = play.one_game
      def again_if_taken(*args, **kwargs):
          games = folder + '/games'
          made = lambda: set(os.listdir(games)) if os.path.isdir(games) else set()
          for again in (True, True, True, False):
              before = made()
              try:
                  return one_game(*args, **kwargs)
              except SystemExit as e:
                  said = str(e.code)
                  if not (again and said.startswith('The table did not start:')
                          and 'java.net.BindException: Address already in use' in said):
                      raise
                  for game in made() - before:
                      shutil.rmtree(games + '/' + game)
      play.one_game = again_if_taken
      sys.stdout = io.StringIO()
      play.main()
      print('done', file=out, flush=True)
      sys.stdin.read()
      """;

  private static Process playPy(Path folder, String view, String... more) throws IOException {
    List<String> command =
        new ArrayList<>(
            List.of("python3", "-c", PLAY, WebTest.REPOSITORY.toString(), folder.toString(), view));
    command.addAll(List.of(more));
    ProcessBuilder builder =
        new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT);
    builder.environment().put("PYTHONDONTWRITEBYTECODE", "1");
    builder
        .environment()
        .put("JAVA", Path.of(System.getProperty("java.home"), "bin", "java").toString());
    return builder.start();
  }

  private static BufferedReader reader(Process process) {
    return new BufferedReader(
        new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8));
  }

  /** The game that play.py's one_game made of the stand-in's pictures. */
  private static Path pythonsGame(Path folder) throws Exception {
    Process process = playPy(folder, "no-view");
    try (BufferedReader out = reader(process)) {
      assertEquals("done", out.readLine(), "play.py did not finish its game");
      return TableTest.game(folder);
    } finally {
      process.destroyForcibly();
    }
  }

  private static final String CARD =
      "{\"cost\":\"{1}\",\"type\":\"Land\",\"text\":\"%s\",\"col\":\"\"}";

  /** A picture as the engine sends it, with `nlog` lines of log so far and `lines` of them here. */
  private static String picture(
      int turn,
      String phase,
      String active,
      int life,
      String stack,
      int nlog,
      int lines,
      String... cards) {
    StringBuilder log = new StringBuilder();
    for (int i = nlog - lines; i < nlog; i++) {
      String kind = i % 7 == 3 ? "Phase: " : i % 7 == 5 ? "Mana: " : "Add to stack: ";
      log.append(log.isEmpty() ? "" : ",").append('"' + kind + i + " \u00e9 é\"");
    }
    return "{\"turn\":%d,\"phase\":\"%s\",\"active\":\"%s\",\"players\":[{\"name\":\"Ada\",\"life\":%d,"
            .formatted(turn, phase, active, life)
        + "\"hand\":[{\"i\":1,\"n\":\"Île\"}]}],\"stack\":[%s],\"nlog\":%d,\"log\":[%s],\"cards\":{%s}}"
            .formatted(stack, nlog, log, String.join(",", cards));
  }

  private static String card(String name, String text) {
    return "\"" + name + "\":" + CARD.formatted(text);
  }

  /** The number of pictures that are kept of those below, up to the wait and in all. */
  private static final int KEPT_BEFORE_WAIT = 3;

  private static final int KEPT = 9;

  private static String pictures() {
    String stack = "{\"n\":\"Shock\",\"by\":\"Ada\",\"d\":\"Shock (1)\"}";
    return String.join(
        "\n",
        // Kept: the first one.
        picture(1, "MAIN1", "Ada", 20, "", 3, 3, card("Île", "one"), card("Shock", "two")),
        // The same again, with a card that must not be taken in.
        picture(1, "MAIN1", "Ada", 20, "", 3, 3, card("Ghost", "never")),
        // Kept: only the log changed.
        picture(1, "MAIN1", "Ada", 20, "", 5, 5),
        // Only a line that is left out is new, so nothing has changed.
        picture(1, "MAIN1", "Ada", 20, "", 6, 6),
        "oops {not JSON",
        "{\"error\": \"no players\", \"nlog\": 90}",
        "DROP",
        // Kept: more than 40 new lines, of which the last 40 are looked at.
        picture(1, "MAIN1", "Ada", 20, "", 61, 50),
        // Each of these differs in one thing: turn, phase, active, players and stack.
        picture(2, "MAIN1", "Ada", 20, "", 61, 5, card("Île", "changed"), card("Zed", "z")),
        picture(2, "DRAW", "Ada", 20, "", 61, 5),
        picture(2, "DRAW", "Ben", 20, "", 61, 5),
        picture(2, "DRAW", "Ben", 17, "", 61, 5),
        picture(2, "DRAW", "Ben", 17, stack, 61, 5),
        picture(2, "DRAW", "Ben", 17, stack, 63, 5));
  }

  private static ObjectNode withoutTimes(JsonNode replay) {
    ObjectNode copy = (ObjectNode) replay.deepCopy();
    copy.put("id", "");
    copy.remove("help"); // Only the app tells it (spec 072).
    copy.remove("ended"); // And this (spec 085).
    double last = 0;
    for (JsonNode frame : copy.get("frames")) {
      double at = frame.get("at").asDouble();
      assertTrue(at >= last && at < 60, "at " + at);
      last = at;
      ((ObjectNode) frame).put("at", 0);
    }
    return copy;
  }

  private static String text(JsonNode node) {
    return PLAIN.writeValueAsString(node);
  }

  @Test
  void sameRecording() throws Exception {
    List<String> results =
        List.of(
            "seed 1\nGAME OVER. Winner: Ben on turn 12 | Ada life -1 | Ben life 4 |\nseconds 3\n",
            "seed 1\nGAME OVER. Winner: draw on turn 30 | Ada life 0 | Ben life 0\n",
            "seed 1\nGAME CRASHED: java.lang.StackOverflowError é | Ada life 3\nseconds 3\n",
            // Nothing but the seed, which is never shown.
            "seed 1\n",
            "");
    ExecutorService pool = Executors.newCachedThreadPool();
    try {
      List<Future<Void>> games = new ArrayList<>();
      for (int i = 0; i < results.size(); i++) {
        String result = results.get(i);
        Path at = temp.resolve("case" + i);
        games.add(pool.submit(() -> sameRecording(at, pool, result)));
      }
      for (Future<Void> game : games) {
        game.get(40, TimeUnit.SECONDS);
      }
    } finally {
      pool.shutdownNow();
    }
    // Every display name, as viewer.py has it.
    Process names =
        new ProcessBuilder(
                "python3",
                "-c",
                "import json, sys; sys.path.insert(0, sys.argv[1]); import viewer;"
                    + " print(json.dumps({n: viewer.title(n + '.txt') for n in"
                    + " [*viewer.NAMES, 'a_b_c', 'plain']}))",
                WebTest.REPOSITORY.toString())
            .start();
    JsonNode titles = PLAIN.readTree(names.getInputStream().readAllBytes());
    assertTrue(titles.size() > 5, titles.toString());
    for (String name : titles.propertyNames()) {
      assertEquals(titles.get(name).asString(), Table.title(name), name);
    }
  }

  /**
   * play.py's game and the app's, played at once. Each has a folder of its own, because the
   * stand-in leaves notes in it. Returns theirs and ours.
   */
  private static Path[] both(
      Path at, ExecutorService pool, String pictures, String name, String text) throws Exception {
    Path python = TableTest.standIn(at.resolve("python"));
    Path java = TableTest.standIn(at.resolve("java"));
    for (Path folder : List.of(python, java)) {
      if (!pictures.isEmpty()) {
        TableTest.tell(folder, "pictures", pictures);
      }
      TableTest.tell(folder, name, text);
    }
    Future<Path> theirs = pool.submit(() -> pythonsGame(python));
    long from = System.nanoTime();
    TableTest.play(TableTest.table(java, TableTest.LONG), java);
    double seconds = (System.nanoTime() - from) / 1e9;
    for (JsonNode frame : TableTest.replayOf(TableTest.game(java)).get("frames")) {
      assertTrue(frame.get("at").asDouble() <= seconds, "`at` is in seconds: " + frame.get("at"));
    }
    return new Path[] {theirs.get(40, TimeUnit.SECONDS), TableTest.game(java)};
  }

  /** An empty result: the table goes without writing one. */
  private Void sameRecording(Path at, ExecutorService pool, String result) throws Exception {
    String name = result.isEmpty() ? "noresult" : "result";
    Path[] games = both(at, pool, pictures() + "\n", name, result);
    Path theirs = games[0];
    Path ours = games[1];
    JsonNode replay = TableTest.replayOf(ours);
    assertEquals(KEPT, replay.get("frames").size(), replay.toString());
    // Thirteen questions, 0.2 seconds apart.
    assertTrue(replay.get("frames").get(KEPT - 1).get("at").asDouble() >= 1.5, replay.toString());
    // 56 lines are new, and the last 40 are looked at: 21 to 60, less the Phase and Mana ones.
    assertEquals("[null,null]", replay.get("help").toString());
    JsonNode log = replay.get("frames").get(2).get("log");
    assertTrue(log.get(0).asString().startsWith("Add to stack: 21 "), log.toString());
    assertEquals(
        text(withoutTimes(TableTest.replayOf(theirs))), text(withoutTimes(replay)), result);
    ObjectNode summary = (ObjectNode) TableTest.summary(ours);
    ObjectNode other = (ObjectNode) TableTest.summary(theirs);
    assertEquals(ours.getFileName().toString(), summary.get("folder").asString());
    summary.put("folder", "");
    other.put("folder", "");
    assertEquals(text(other), text(summary), result);
    return null;
  }

  @Test
  void eachOpensTheOthersGame() throws Exception {
    ExecutorService pool = Executors.newSingleThreadExecutor();
    Path[] games;
    try {
      // The stand-in's own two pictures: what is compared is the reading, not the recording.
      games = both(temp, pool, "", "result", "GAME OVER. Winner: Ben on turn 2 | é\n");
    } finally {
      pool.shutdownNow();
    }
    // Side by side in one folder. Two games can have the same second, but not the same port.
    Path folder = temp.resolve("java");
    String theirs = games[0].getFileName().toString();
    String ours = games[1].getFileName().toString();
    Files.move(games[0], folder.resolve("games").resolve(theirs));
    against(
        folder,
        () -> {
          same(get("/games"));
          assertEquals(2, PLAIN.readTree(ask(app, get("/games")).text()).size());
          for (String id : List.of(theirs, ours)) {
            same(get("/game?id=" + id));
            same(get("/game?from=2&id=" + id));
            assertEquals(
                2, PLAIN.readTree(ask(app, get("/game?id=" + id)).text()).get("frames").size());
          }
        });
  }

  /** A live answer without what may differ. */
  private static String live(int port, String query) throws IOException {
    ObjectNode answer = (ObjectNode) PLAIN.readTree(ask(port, get("/game" + query)).text());
    answer.put("id", "");
    answer.remove("help"); // Only the app tells it (spec 072).
    answer.remove("ended"); // And this (spec 085).
    for (JsonNode frame : answer.get("frames")) {
      ((ObjectNode) frame).put("at", 0);
    }
    return text(answer);
  }

  private static void untilAnswer(int port, Predicate<JsonNode> done) throws Exception {
    TableTest.until(
        "the live game",
        () -> {
          try {
            return done.test(PLAIN.readTree(ask(port, get("/game?id=live")).text()));
          } catch (IOException e) {
            return false;
          }
        });
  }

  private static void sameLive(int theirs, int ours) throws IOException {
    for (String query :
        List.of(
            "",
            "?id=live",
            "?id=live&from=2",
            "?from=1&feed=1",
            "?id=live&from=" + KEPT_BEFORE_WAIT,
            "?id=live&from=99&feed=99")) {
      assertEquals(live(theirs, query), live(ours, query), query);
    }
  }

  @Test
  void sameLiveGame() throws Exception {
    Path python = TableTest.standIn(temp.resolve("python"));
    Path java = TableTest.standIn(temp.resolve("java"));
    for (Path folder : List.of(python, java)) {
      TableTest.tell(folder, "pictures", pictures() + "\n");
      // After the third picture that is kept.
      TableTest.tell(folder, "wait", "8");
    }
    Process process = playPy(python, "view");
    ExecutorService pool = Executors.newSingleThreadExecutor();
    Table table = TableTest.table(java, TableTest.LONG);
    int first = WebTest.freePorts(3);
    ConfigurableApplicationContext started;
    synchronized (WebTest.class) {
      started = ViewerApp.start(java, table, first, first + 2);
    }
    try (BufferedReader out = reader(process);
        var app = started) {
      int theirs = Integer.parseInt(out.readLine());
      int ours = ((WebServerApplicationContext) app).getWebServer().getPort();
      Future<?> playing = pool.submit(() -> TableTest.play(table, java));
      TableTest.untilFile(python, "waiting");
      TableTest.untilFile(java, "waiting");
      for (int port : new int[] {theirs, ours}) {
        untilAnswer(port, a -> a.get("frames").size() == KEPT_BEFORE_WAIT);
      }
      sameLive(theirs, ours);
      assertTrue(live(ours, "").contains("\"live\":true"));
      // Its own id means the live game until it has ended.
      String id = PLAIN.readTree(ask(ours, get("/game")).text()).get("id").asString();
      assertEquals(TableTest.game(java).getFileName().toString(), id);
      assertEquals(live(ours, ""), live(ours, "?id=" + id));
      TableTest.tell(python, "go", "");
      TableTest.tell(java, "go", "");
      playing.get(30, TimeUnit.SECONDS);
      for (int port : new int[] {theirs, ours}) {
        untilAnswer(port, a -> !a.path("record").asString("").isEmpty());
      }
      sameLive(theirs, ours);
      assertTrue(live(ours, "").contains("\"live\":false"));
      assertTrue(live(ours, "").contains("Finished: 1 of 1 games."));
    } finally {
      table.stop();
      pool.shutdown();
      process.destroyForcibly();
    }
  }

  private static final String SET =
      "{\"deck_a\": \"red\", \"deck_b\": \"auras\", \"ada\": \"ai\", \"ben\": \"ai\", \"games\": 1,"
          + " \"votes\": 5, \"help\": true}";

  /** SET with these fields changed. A field without a value is left out. */
  private static String set(String field, String value) {
    ObjectNode set = (ObjectNode) PLAIN.readTree(SET);
    set.remove(field);
    String rest = PLAIN.writeValueAsString(set);
    return value == null
        ? rest
        : rest.substring(0, rest.length() - 1) + ",\"" + field + "\":" + value + "}";
  }

  private String body(int port, String request) throws IOException {
    return ask(port, request).text();
  }

  private void untilIdle(int port) throws Exception {
    TableTest.until(
        "the end of the set",
        () -> {
          try {
            return !PLAIN.readTree(body(port, get("/options"))).get("running").asBoolean();
          } catch (IOException e) {
            return false;
          }
        });
  }

  private void stopBoth() throws IOException {
    same(WebTest.post("/stop", "{}"));
    try {
      untilIdle(python);
      untilIdle(app);
    } catch (Exception e) {
      throw new AssertionError(e);
    }
  }

  /** Both start a set, which is stopped. */
  private void starts(String start) throws IOException {
    same(start);
    assertTrue(body(app, get("/options")).contains("\"running\":true"), start);
    stopBoth();
  }

  /** Both refuse with this status. Python gets no body, which it would not read. */
  private void bothRefuse(int status, String theirs, String ours) throws IOException {
    assertEquals(status, ask(python, theirs).status(), about(theirs));
    ownRefusal(status, ours);
  }

  private void ownRefusal(int status, String request) throws IOException {
    ownRefusal(status, ask(app, request), about(request));
  }

  private static void ownRefusal(int status, WebTest.Answer ours, String about) {
    assertEquals(status, ours.status(), about);
    assertTrue(ownHeaders(ours).containsAll(SIX), about);
    String text =
        Map.of(403, "Forbidden.", 404, "Not found.", 413, "Too large.", 501, "Not supported.")
            .getOrDefault(status, "Bad request.");
    assertEquals(text, ours.text(), about);
    assertEquals("text/plain;charset=utf-8", ours.header("Content-Type"), about);
  }

  // With Expect, so that Tomcat does not wait for a body that never comes. Python ignores it here.
  private static String headersOnly(String path, List<String> headers, String size) {
    List<String> all = new ArrayList<>(headers);
    if (size != null) {
      all.add("Content-Length: " + size);
      all.add("Expect: 100-continue");
    }
    return request("POST " + path, all.toArray(String[]::new));
  }

  private static List<String> but(String name, String value) {
    List<String> headers = new ArrayList<>(WebTest.PAGE);
    headers.removeIf(h -> h.startsWith(name + ":"));
    if (value != null) {
      headers.add(name + ": " + value);
    }
    return headers;
  }

  /** The bytes of a POST from the page, with a body that need not be UTF-8. */
  private static byte[] bytes(int port, String path, byte[] body) {
    List<String> headers = new ArrayList<>(WebTest.PAGE);
    headers.add("Content-Length: " + body.length);
    byte[] head =
        request("POST " + path, headers.toArray(String[]::new))
            .replace("%PORT%", "" + port)
            .getBytes(StandardCharsets.UTF_8);
    byte[] all = Arrays.copyOf(head, head.length + body.length);
    System.arraycopy(body, 0, all, head.length, body.length);
    return all;
  }

  private static final String NOT_AVAILABLE =
      "{\"error\":\"That pilot is not available. If it is a local model, check that its server is"
          + " running.\"}";

  @Test
  void sameMenu() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    // The app's games never get ready, so each set lasts until it is stopped.
    TableTest.tell(folder, "silent", "");
    against(
        folder,
        () -> {
          same(get("/options"));
          same(get("/options?x=1"));
          assertTrue(body(app, get("/options")).startsWith("{\"launch\":true"));
          // Who may ask, row by row.
          for (String path : List.of("/start", "/stop")) {
            for (List<String> headers :
                List.of(
                    but("X-Magic-Table", null),
                    but("X-Magic-Table", "0"),
                    but("X-Magic-Table", "1, 1"),
                    but("X-Magic-Table", ""),
                    but("Origin", "http://evil.example"),
                    but("Origin", "null"),
                    but("Origin", ""),
                    but("Origin", "https://127.0.0.1:%PORT%"),
                    but("Origin", "http://127.0.0.1:1"),
                    but("Origin", "http://localhost:%PORT%"),
                    but("Origin", "http://127.0.0.1:%PORT%/"),
                    but("Sec-Fetch-Site", "cross-site"),
                    but("Sec-Fetch-Site", "same-site"),
                    but("Sec-Fetch-Site", "none"),
                    but("Sec-Fetch-Site", ""),
                    but("Host", "evil.example"))) {
              bothRefuse(403, headersOnly(path, headers, "0"), WebTest.post(path, SET, headers));
            }
            // Refused before the length is looked at.
            for (String size : new String[] {null, "4097"}) {
              List<String> headers = but("X-Magic-Table", null);
              bothRefuse(403, headersOnly(path, headers, size), headersOnly(path, headers, size));
            }
            for (String size : new String[] {null, "4097", "0004097", "999999999"}) {
              String request = headersOnly(path, WebTest.PAGE, size);
              bothRefuse(413, request, request);
            }
          }
          bothRefuse(
              413,
              headersOnly("/nothing", WebTest.PAGE, "4097"),
              WebTest.post("/nothing", "x".repeat(4097)));
          // Tomcat's own refusals, as in spec 024.
          for (String size : List.of("x", "-1", "+1", "1.5", "99999999999999999999")) {
            differs(400, headersOnly("/start", WebTest.PAGE, size));
          }
          bothRefuse(501, request("PUT /start"), request("PUT /start"));
          for (String path : List.of("/start", "/stop")) {
            refused(404, get(path));
          }
          // The body, then the path.
          for (String body : List.of(" ", "  \n ", "{", "x", "{} x", "{}{}", "{},", "'a'")) {
            for (String path : List.of("/start", "/stop", "/nothing")) {
              assertEquals(400, ask(python, WebTest.post(path, body)).status(), body);
              ownRefusal(400, WebTest.post(path, body));
            }
          }
          for (byte[] body :
              new byte[][] {
                "{\"x\": \"é\"}".getBytes(StandardCharsets.ISO_8859_1), {(byte) 0xc0}
              }) {
            assertEquals(400, ask(python, bytes(python, "/start", body)).status());
            ownRefusal(400, ask(app, bytes(app, "/start", body)), "not UTF-8");
          }
          for (String path :
              List.of(
                  "/nothing",
                  "/",
                  "/options",
                  "/game",
                  "/start/",
                  "/start?x=1",
                  "/start?",
                  "/stop?x",
                  "/STOP",
                  "/st%61rt")) {
            assertEquals(404, ask(python, WebTest.post(path, SET)).status(), path);
            ownRefusal(404, WebTest.post(path, SET));
          }
          for (String body : List.of("null", "1", "[]", "[1]", "\"red\"", "true", "{}", "")) {
            same(WebTest.post("/start", body));
            same(WebTest.post("/stop", body));
          }
          for (String encoding : List.of("UTF-16", "UTF-16LE", "UTF-32BE")) {
            byte[] body =
                SET.replace("red", "x").getBytes(java.nio.charset.Charset.forName(encoding));
            assertEquals(
                ask(python, bytes(python, "/start", body)).text().replace(" ", ""),
                ask(app, bytes(app, "/start", body)).text().replace(" ", ""),
                encoding);
          }
          same(WebTest.post("/start", "\ufeff{}"));
          same(WebTest.post("/start", "[".repeat(500) + "]".repeat(500)));
          // The values, in the order of the second table.
          for (String deck : List.of("deck_a", "deck_b")) {
            for (String value :
                new String[] {null, "null", "1", "\"\"", "\"Red\"", "\"../decks/red\""}) {
              same(WebTest.post("/start", set(deck, value)));
            }
          }
          for (String field : List.of("games", "votes")) {
            for (String value :
                new String[] {null, "null", "0", "-1", "101", "4294967297", "\"1\"", "[1]", "{}"}) {
              same(WebTest.post("/start", set(field, value)));
            }
          }
          for (String value : List.of("1.0", "true", "2.5")) {
            same(WebTest.post("/start", set("games", value)));
          }
          for (String value : List.of("2", "4", "6", "7")) {
            same(WebTest.post("/start", set("votes", value)));
          }
          same(
              WebTest.post(
                  "/start", "{\"deck_a\": \"x\", \"ada\": \"me\", \"games\": 0, \"votes\": 2}"));
          same(
              WebTest.post(
                  "/start",
                  "{\"deck_a\": \"red\", \"deck_b\": \"red\", \"ada\": \"ai\", \"ben\": \"ai\","
                      + " \"games\": 0, \"votes\": 2}"));
          // Both ends of each limit, a body of 4096 bytes, and nothing to stop.
          String full = SET + " ".repeat(4096 - SET.length());
          for (String start :
              List.of(
                  SET,
                  full,
                  set("games", "100"),
                  set("votes", "1"),
                  set("votes", "3"),
                  set("help", null),
                  set("help", "\"x\""))) {
            starts(WebTest.post("/start", start));
          }
          bothRefuse(
              413, headersOnly("/start", WebTest.PAGE, "4097"), WebTest.post("/start", full + " "));
          same(WebTest.post("/stop", "{}"));
          // No set is running, and it comes last.
          same(WebTest.post("/start", SET));
          same(WebTest.post("/start", SET));
          assertTrue(body(app, WebTest.post("/start", SET)).contains("Stop it first."));
          same(WebTest.post("/start", set("games", "0")));
          stopBoth();

          // A pilot that is not there.
          for (String pilot : List.of("ada", "ben")) {
            for (String value :
                new String[] {null, "\"ME\"", "\"local:tiny\"", "\"local:\"", "1"}) {
              same(WebTest.post("/start", set(pilot, value)));
            }
          }
          // A list or an object for a deck or a pilot: Python drops the connection.
          for (String field : List.of("deck_a", "deck_b", "ada", "ben")) {
            for (String value : List.of("[\"red\"]", "{}")) {
              String request = WebTest.post("/start", set(field, value));
              assertEquals(0, ask(python, request).status(), request);
              assertEquals(
                  field.startsWith("deck")
                      ? "{\"error\":\"Pick a deck for both players.\"}"
                      : NOT_AVAILABLE,
                  body(app, request),
                  request);
            }
          }
          // votes as 1.0 or true: Python takes it as 1.
          for (String value : List.of("1.0", "true")) {
            String request = WebTest.post("/start", set("votes", value));
            assertEquals("{\"error\": \"\"}", body(python, request), request);
            assertEquals("{\"error\":\"Choose 1, 3 or 5 votes.\"}", body(app, request), request);
            stopBoth();
          }
          // NaN, and deeper than 500.
          for (String body : List.of("{\"x\": NaN}", "[".repeat(501) + "]".repeat(501))) {
            assertEquals(200, ask(python, WebTest.post("/start", body)).status(), body);
            ownRefusal(400, WebTest.post("/start", body));
          }
        });
  }

  @Test
  void sameSet() throws Exception {
    for (int again = 3; portTakenInSet(temp.resolve("set-" + again)); again--) {
      assertTrue(again > 0, "a port was taken in every set");
    }
  }

  /**
   * Compares one set. Another process can take the port of a game: true then, and no comparison.
   */
  private boolean portTakenInSet(Path folders) throws Exception {
    Path python = TableTest.standIn(folders.resolve("python"));
    Path java = TableTest.standIn(folders.resolve("java"));
    for (Path folder : List.of(python, java)) {
      TableTest.tell(folder, "wait-1", "2");
      TableTest.tell(folder, "result-2", "GAME OVER. Winner: draw on turn 30 | Ada life 1\n");
    }
    Process process = viewerPy(python, "play");
    try (BufferedReader out = reader(process);
        var server = WebTest.start(java)) {
      int theirs = Integer.parseInt(out.readLine());
      int ours = server.port();
      String start = WebTest.post("/start", set("games", "2"));
      for (int port : new int[] {theirs, ours}) {
        assertTrue(body(port, start).replace(" ", "").equals("{\"error\":\"\"}"));
      }
      TableTest.until(
          "the first game on both sides, or a port that was taken",
          () ->
              portTaken(theirs, ours)
                  || Files.exists(python.resolve("decks/waiting-1"))
                      && Files.exists(java.resolve("decks/waiting-1")));
      if (portTaken(theirs, ours)) {
        TableTest.tell(python, "go-1", "");
        TableTest.tell(java, "go-1", "");
        return true;
      }
      String during = options(ours);
      assertEquals(options(theirs), during);
      assertTrue(during.contains("\"running\":true,\"note\":\"Game 1 of 2\""), during);
      TableTest.tell(python, "go-1", "");
      TableTest.tell(java, "go-1", "");
      untilIdle(theirs);
      untilIdle(ours);
      if (portTaken(theirs, ours)) {
        return true;
      }
      String after = options(ours);
      assertEquals(options(theirs), after);
      assertTrue(after.contains("Game 2 was not finished: Ada life 1"), after);
      sameLive(theirs, ours);
      String last = live(ours, "");
      assertTrue(
          last.contains(
              "\"record\":\"Ada 1, Ben 0\",\"over\":\"Finished: 2 of 2 games. Final score: Ada 1,"
                  + " Ben 0, draws 1.\""),
          last);
      return false;
    } finally {
      process.destroyForcibly();
    }
  }

  private boolean portTaken(int theirs, int ours) {
    try {
      return TableTest.portTaken(options(theirs)) || TableTest.portTaken(options(ours));
    } catch (IOException e) {
      return false;
    }
  }

  /** Only this app says that a person can have a seat. */
  private String options(int port) throws IOException {
    ObjectNode options = (ObjectNode) PLAIN.readTree(body(port, get("/options")));
    options.remove("person");
    options.remove("builder");
    options.remove("formats");
    options.remove("coach");
    return text(options);
  }

  @Test
  void sameFinalScore() throws IOException {
    Process python =
        new ProcessBuilder(
                "python3",
                "-c",
                """
                import itertools, json, sys
                sys.path.insert(0, sys.argv[1])
                import viewer
                r = []
                for a, b, d, v, more in itertools.product(*[range(3)] * 4, range(2)):
                    games = a + b + d + v + more
                    wins = {'': dict(Ada=a, Ben=b, draw=d, void=v)}
                    r.append([a, b, d, v, games, viewer.final(wins, games)])
                print(json.dumps(r))
                """,
                WebTest.REPOSITORY.toString())
            .redirectError(ProcessBuilder.Redirect.INHERIT)
            .start();
    JsonNode all = PLAIN.readTree(python.getInputStream().readAllBytes());
    assertEquals(162, all.size());
    List<String> names = List.of("Ada", "Ben", "draw", "void");
    for (JsonNode each : all) {
      Map<String, Integer> wins = new java.util.HashMap<>();
      for (int i = 0; i < 4; i++) {
        if (each.get(i).asInt() > 0) {
          wins.put(names.get(i), each.get(i).asInt());
        }
      }
      assertEquals(
          each.get(5).asString(), Launcher.over(wins, each.get(4).asInt()), each.toString());
    }
  }

  private static void summary(Path folder, String id, String json) throws IOException {
    Files.writeString(folder.resolve("games").resolve(id).resolve("summary.json"), json);
  }

  /** What each seat sent to the stand-in's table, by the seat's name. */
  private static Map<String, List<String>> sent(Path folder) throws IOException {
    Map<String, String> names = new LinkedHashMap<>();
    for (String line : Files.readAllLines(folder.resolve("decks/stdin")).subList(0, 2)) {
      names.put(line.split(" ")[1], line.split(" ")[0]);
    }
    Map<String, List<String>> sent = new LinkedHashMap<>();
    for (String line : Files.readAllLines(folder.resolve("decks/sent"))) {
      String[] request = line.split(" ", 2);
      sent.computeIfAbsent(names.get(request[0]), name -> new ArrayList<>()).add(request[1]);
    }
    return sent;
  }

  /** A game's files, without what differs between two runs. The order of the fields stays. */
  private static Map<String, String> files(Path game) throws IOException {
    ObjectNode replay = (ObjectNode) TableTest.replayOf(game);
    replay.put("id", "");
    replay.remove("help"); // Only the app tells it (spec 072).
    replay.remove("ended"); // And this (spec 085).
    replay.get("frames").forEach(frame -> ((ObjectNode) frame).put("at", 0));
    replay.get("feed").forEach(entry -> ((ObjectNode) entry).put("at", 0));
    // Two models may answer at the same moment, so only the order of each one's answers counts.
    ArrayNode feed = PLAIN.createArrayNode();
    for (String seat : List.of("Ada", "Ben")) {
      for (JsonNode entry : replay.get("feed")) {
        if (entry.get("who").asString().equals(seat)) {
          feed.add(entry);
        }
      }
    }
    assertEquals(replay.get("feed").size(), feed.size(), "an answer of nobody");
    replay.set("feed", feed);
    ObjectNode summary = (ObjectNode) TableTest.summary(game);
    summary.put("folder", "");
    summary.get("seats").forEach(seat -> ((ObjectNode) seat).put("seconds", 0));
    Map<String, String> files = new LinkedHashMap<>();
    files.put("replay", text(replay));
    files.put("summary", text(summary));
    for (String seat : List.of("Ada", "Ben")) {
      Path log = game.resolve("decisions-" + seat + ".txt");
      if (Files.exists(log)) {
        files.put(seat, Files.readString(log));
      }
    }
    return files;
  }

  private void sameGame(Path at, ExecutorService pool, String ada, String ben, int votes)
      throws Exception {
    String about = ada + " against " + ben + ", votes " + votes;
    Path python = TableTest.standIn(at.resolve("python"));
    Path java = TableTest.standIn(at.resolve("java"));
    for (Path folder : List.of(python, java)) {
      for (int seat = 0; seat < 2; seat++) {
        if (!List.of(ada, ben).get(seat).equals("ai")) {
          PilotsTest.asks(folder, List.of("Ada", "Ben").get(seat));
        }
      }
    }
    // A server for each, so that both get the same replies.
    try (var theirs = new PilotsTest.ModelServer(python, PilotsTest.MODEL);
        var ours = new PilotsTest.ModelServer(java, PilotsTest.MODEL)) {
      Future<?> played =
          pool.submit(
              () -> {
                Process process =
                    playPy(
                        python,
                        "no-view",
                        "--ada",
                        ada,
                        "--ben",
                        ben,
                        "--votes",
                        "" + votes,
                        "--url",
                        theirs.url());
                try (BufferedReader out = reader(process)) {
                  assertEquals("done", out.readLine(), "play.py did not finish: " + about);
                } finally {
                  process.destroyForcibly();
                }
                return null;
              });
      String local = "local:" + PilotsTest.MODEL;
      Table table =
          new Table(
              java,
              1,
              new Table.Player("Ada", ada, "red"),
              new Table.Player("Ben", ben, "auras"),
              TableTest.LONG);
      table.with(
          new Pilots(java, ours.url()),
          Map.of(local, new Pilots.Model(PilotsTest.MODEL, ours.url())),
          votes,
          true);
      TableTest.play(table, java);
      played.get(60, TimeUnit.SECONDS);
    }
    assertEquals(
        "[%s,%s]".formatted(ada.equals("ai") ? null : true, ben.equals("ai") ? null : true),
        TableTest.replayOf(TableTest.game(java)).get("help").toString(),
        about);
    Map<String, String> expected = files(TableTest.game(python));
    assertEquals(expected, files(TableTest.game(java)), about);
    assertEquals(sent(python), sent(java), about);
    // No coach was turned on, so no file says anything of one.
    assertFalse(TableTest.replayOf(TableTest.game(java)).has("coach"), about);
    assertFalse(TableTest.summary(TableTest.game(java)).has("coach"), about);
    // It did play: a model was asked, gave reasons and could not always be understood.
    assertTrue(expected.get("replay").contains("reason "), about);
    assertTrue(expected.values().stream().anyMatch(f -> f.contains("bad reply")), about);
    assertEquals(ada.equals("ai") || ben.equals("ai") ? 1 : 2, sent(java).size(), about);
  }

  @Test
  void sameGameWithModels() throws Exception {
    String local = "local:" + PilotsTest.MODEL;
    ExecutorService pool = Executors.newCachedThreadPool();
    try {
      List<Future<Void>> games = new ArrayList<>();
      for (int votes : new int[] {1, 5}) {
        for (List<String> seats :
            List.of(List.of(local, "ai"), List.of("ai", local), List.of(local, local))) {
          Path at = temp.resolve("case" + games.size());
          games.add(
              pool.submit(
                  () -> {
                    sameGame(at, pool, seats.get(0), seats.get(1), votes);
                    return null;
                  }));
        }
      }
      for (Future<Void> game : games) {
        game.get(90, TimeUnit.SECONDS);
      }
    } finally {
      pool.shutdownNow();
    }
  }

  @Test
  void sameMenuWithModels() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    // The app's games never get ready, and app.py's set only waits for Stop.
    TableTest.tell(folder, "silent", "");
    String model = "local:" + PilotsTest.MODEL;
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL, "other", "text-embed")) {
      against(
          folder,
          server.url(),
          () -> {
            JsonNode theirs = PLAIN.readTree(body(python, get("/options")));
            ObjectNode ours = (ObjectNode) PLAIN.readTree(body(app, get("/options")));
            assertTrue(ours.remove("person").asBoolean());
            assertTrue(ours.remove("builder").asBoolean());
            assertTrue(ours.remove("coach").asBoolean());
            assertEquals("formats", List.copyOf(ours.propertyNames()).get(ours.size() - 1));
            assertEquals(
                "[{\"id\":\"brawl\",\"name\":\"Brawl\",\"decks\":[]},"
                    + "{\"id\":\"commander\",\"name\":\"Commander\",\"decks\":[]}]",
                text(ours.remove("formats")));
            assertEquals("[\"" + PilotsTest.MODEL + "\",\"other\"]", text(theirs.get("models")));
            assertEquals(text(theirs), text(ours));
            for (String seat : List.of("ada", "ben")) {
              for (String value : List.of("local:nothing", "local:", "local:text-embed")) {
                same(WebTest.post("/start", set(seat, "\"" + value + "\"")));
              }
              String request = WebTest.post("/start", set(seat, "\"" + model + "\""));
              assertTrue(body(app, request).contains("\"error\":\"\""), request);
              assertEquals("{\"error\": \"\"}", body(python, request), request);
              stopBoth();
            }
            ownDecksComeLast();
          });
    }
  }

  /** app.py knows no decks in mine/. The app puts the Constructed ones after those of both. */
  private void ownDecksComeLast() throws IOException {
    List<String> both = shownDecks(app);
    for (String path :
        List.of("mine/modern/Zoo", "mine/any/apes", "mine/brawl/Mice", "mine/commander/Big")) {
      Path file = temp.resolve("folder/decks/" + path + ".txt");
      Files.createDirectories(file.getParent());
      Files.writeString(file, "60 Mountain\n");
    }
    assertEquals(both, shownDecks(python));
    List<String> more = new ArrayList<>(both);
    more.add("mine/any/apes=apes (Any cards)");
    more.add("mine/modern/Zoo=Zoo (Modern)");
    assertEquals(more, shownDecks(app));
    // The decks of the repository come first, and a player's own are named with the format.
    for (String path : List.of("brawl/torbran", "brawl/red", "commander/danitha")) {
      Path file = temp.resolve("folder/decks/" + path + ".txt");
      Files.createDirectories(file.getParent());
      Files.writeString(file, "Commander\n1 Mountain\n");
    }
    assertEquals(more, shownDecks(app));
    JsonNode options = PLAIN.readTree(body(app, get("/options")));
    assertEquals(
        "[{\"id\":\"brawl\",\"name\":\"Brawl\",\"decks\":[{\"id\":\"red\",\"name\":\"Mono-Red\"},"
            + "{\"id\":\"torbran\",\"name\":\"torbran\"},"
            + "{\"id\":\"mine/brawl/Mice\",\"name\":\"Mice (Brawl)\"}]},"
            + "{\"id\":\"commander\",\"name\":\"Commander\",\"decks\":["
            + "{\"id\":\"danitha\",\"name\":\"danitha\"},"
            + "{\"id\":\"mine/commander/Big\",\"name\":\"Big (Commander)\"}]}]",
        text(options.get("formats")));
  }

  private List<String> shownDecks(int port) throws IOException {
    List<String> shown = new ArrayList<>();
    for (JsonNode deck : PLAIN.readTree(body(port, get("/options"))).get("decks")) {
      shown.add(deck.get("id").asString() + "=" + deck.get("name").asString());
    }
    return shown;
  }
}
