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
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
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
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import tools.jackson.core.json.JsonReadFeature;
import tools.jackson.core.json.JsonWriteFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

/**
 * viewer.py and the app on the same folder. Only the differences in section 4 of spec 024 are
 * allowed.
 */
class SameAsPythonTest {
  // viewer.py on a port of its own, until its stdin closes.
  private static final String VIEWER =
      """
      import contextlib, io, sys
      sys.path.insert(0, sys.argv[1])
      import viewer
      viewer.H = sys.argv[2]
      Server = viewer.ThreadingHTTPServer
      viewer.ThreadingHTTPServer = lambda address, handler: Server((address[0], 0), handler)
      with contextlib.redirect_stdout(io.StringIO()):
          server = viewer.serve(viewer.Show(), False)
      print(server.server_port, flush=True)
      sys.stdin.read()
      """;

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
    ProcessBuilder builder =
        new ProcessBuilder(
                "python3", "-c", VIEWER, WebTest.REPOSITORY.toString(), folder.toString())
            .redirectError(ProcessBuilder.Redirect.DISCARD);
    builder.environment().put("PYTHONDONTWRITEBYTECODE", "1");
    Process process = builder.start();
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
      assertEquals(
          PLAIN.writeValueAsString(PLAIN.readTree(theirs.text())),
          PLAIN.writeValueAsString(PLAIN.readTree(ours.text())),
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
          refused(403, request("POST /start", "X-Magic-Table: 1", "Content-Length: 0"));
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
          differs(414, get("/" + "a".repeat(70_000)));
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
          assertEquals(200, PLAIN.readTree(ask(app, get("/games")).text()).size());
          for (String id : ids) {
            String encoded = java.net.URLEncoder.encode(id, StandardCharsets.UTF_8);
            same(get("/game?id=" + encoded));
            same(get("/game?from=1&feed=1&id=" + encoded));
          }
        });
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
      sys.argv = ['play.py', *decks, '--ada', 'ai', '--ben', 'ai']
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

  private static Process playPy(Path folder, String view) throws IOException {
    ProcessBuilder builder =
        new ProcessBuilder(
                "python3", "-c", PLAY, WebTest.REPOSITORY.toString(), folder.toString(), view)
            .redirectError(ProcessBuilder.Redirect.INHERIT);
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
    try (BufferedReader out = reader(process);
        var app = ViewerApp.start(java, table, first, first + 2)) {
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

  private static void summary(Path folder, String id, String json) throws IOException {
    Files.writeString(folder.resolve("games").resolve(id).resolve("summary.json"), json);
  }
}
