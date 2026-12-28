// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.zip.GZIPOutputStream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;

class WebTest {
  /** The repository. Gradle runs the tests in app/. */
  static final Path REPOSITORY = Path.of("..").toAbsolutePath().normalize();

  static final List<String> SIX =
      List.of(
          "Cache-Control",
          "Content-Security-Policy",
          "Cross-Origin-Resource-Policy",
          "Referrer-Policy",
          "X-Content-Type-Options",
          "X-Frame-Options");

  @TempDir Path temp;

  /** One answer as it came over the wire. Each header name has all its values. */
  record Answer(int status, Map<String, List<String>> headers, byte[] body) {
    String header(String name) {
      return headers.containsKey(name) ? String.join(",", headers.get(name)) : null;
    }

    String text() {
      return new String(body, StandardCharsets.UTF_8);
    }
  }

  record Running(ConfigurableApplicationContext app, int port) implements AutoCloseable {
    Answer ask(String request) throws IOException {
      return WebTest.ask(port, request);
    }

    @Override
    public void close() {
      app.close();
    }
  }

  /** A socket, because Java's HTTP client sends no malformed path and no missing Host. */
  static Answer ask(int port, String request) throws IOException {
    return ask(port, request.replace("%PORT%", "" + port).getBytes(StandardCharsets.UTF_8));
  }

  static Answer ask(int port, byte[] request) throws IOException {
    byte[] all;
    try (Socket socket = new Socket("127.0.0.1", port)) {
      socket.setSoTimeout(5000);
      socket.getOutputStream().write(request);
      all = socket.getInputStream().readAllBytes();
    }
    String text = new String(all, StandardCharsets.ISO_8859_1);
    int end = text.indexOf("\r\n\r\n");
    if (!text.startsWith("HTTP/") || end < 0) {
      return new Answer(0, Map.of(), all);
    }
    String[] lines = text.substring(0, end).split("\r\n");
    Map<String, List<String>> headers = new TreeMap<>();
    for (String line : Arrays.asList(lines).subList(1, lines.length)) {
      String[] pair = line.split(":", 2);
      headers.computeIfAbsent(pair[0], name -> new ArrayList<>()).add(pair[1].strip());
    }
    return new Answer(
        Integer.parseInt(lines[0].split(" ")[1]),
        headers,
        Arrays.copyOfRange(all, end + 4, all.length));
  }

  static String request(String line, String... headers) {
    StringBuilder request = new StringBuilder(line).append(" HTTP/1.1\r\n");
    if (Arrays.stream(headers).noneMatch(h -> h.startsWith("Host:"))) {
      request.append("Host: 127.0.0.1\r\n");
    }
    for (String header : headers) {
      if (!header.equals("Host:none")) {
        request.append(header).append("\r\n");
      }
    }
    return request.append("Connection: close\r\n\r\n").toString();
  }

  static String get(String target, String... headers) {
    return request("GET " + target, headers);
  }

  /** A POST with these headers, and a body of the length that they say. */
  static String post(String path, String body, List<String> headers) {
    List<String> all = new ArrayList<>(headers);
    all.add("Content-Length: " + body.getBytes(StandardCharsets.UTF_8).length);
    return request("POST " + path, all.toArray(String[]::new)) + body;
  }

  /** What the page sends. */
  static final List<String> PAGE =
      List.of(
          "Host: 127.0.0.1:%PORT%",
          "X-Magic-Table: 1",
          "Origin: http://127.0.0.1:%PORT%",
          "Sec-Fetch-Site: same-origin",
          "Content-Type: application/json");

  static String post(String path, String body) {
    return post(path, body, PAGE);
  }

  /** The page's headers, with one of them changed. Without a value the header is left out. */
  private static List<String> but(String name, String value) {
    List<String> headers = new ArrayList<>(PAGE);
    headers.removeIf(h -> h.startsWith(name + ":"));
    if (value != null) {
      headers.add(name + ": " + value);
    }
    return headers;
  }

  /** What another website, or another page on this computer, can get a browser to send. */
  private static List<List<String>> otherSites() {
    List<List<String>> all = new ArrayList<>();
    all.add(but("X-Magic-Table", null));
    for (String value : List.of("0", "11", "true", "1, 1", "")) {
      all.add(but("X-Magic-Table", value));
    }
    for (String origin :
        List.of(
            "http://evil.example",
            "null",
            "",
            "https://127.0.0.1:%PORT%",
            "http://127.0.0.1:1",
            "http://127.0.0.1",
            "http://localhost:%PORT%",
            "http://127.0.0.1:%PORT%/",
            "http://127.0.0.1:%PORT%.evil.example")) {
      all.add(but("Origin", origin));
    }
    for (String site : List.of("cross-site", "same-site", "none", "")) {
      all.add(but("Sec-Fetch-Site", site));
    }
    List<String> rebound = new ArrayList<>(but("Origin", "http://evil.example:%PORT%"));
    rebound.set(0, "Host: evil.example:%PORT%");
    all.add(rebound);
    return all;
  }

  private static final String SET =
      "{\"deck_a\": \"red\", \"deck_b\": \"auras\", \"ada\": \"ai\", \"ben\": \"ai\", \"games\": 3,"
          + " \"votes\": 5, \"help\": true}";

  private static void assertNoPermission(Answer answer, int status, String about) {
    assertEquals(status, answer.status(), about);
    for (String name : SIX) {
      assertEquals(1, answer.headers().getOrDefault(name, List.of()).size(), about + " " + name);
    }
    for (String name : answer.headers().keySet()) {
      assertFalse(name.toLowerCase().startsWith("access-control-"), about + " " + name);
    }
  }

  private static void assertAllRefused(Running server) throws IOException {
    for (List<String> headers : otherSites()) {
      for (String path : List.of("/start", "/stop")) {
        Answer answer = server.ask(post(path, SET, headers));
        assertNoPermission(answer, 403, path + " " + headers);
        assertEquals("Forbidden.", answer.text());
      }
    }
  }

  private static String options(Running server) throws IOException {
    return server.ask(get("/options")).text();
  }

  /** A server with the menu, on the stand-in, that waits in its first game. */
  private static void untilWaiting(Running server, Path folder) throws Exception {
    Answer started = server.ask(post("/start", SET));
    assertNoPermission(started, 200, "start");
    assertEquals("{\"error\":\"\"}", started.text());
    TableTest.untilFile(folder, "waiting");
  }

  @Test
  void otherSitesCannotStartOrStop() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    TableTest.tell(folder, "wait", "2");
    try (Running server = start(folder)) {
      assertAllRefused(server);
      assertTrue(options(server).contains("\"running\":false,\"note\":\"\""), options(server));
      assertFalse(Files.exists(folder.resolve("games")));
      untilWaiting(server, folder);
      assertAllRefused(server);
      assertTrue(
          options(server).contains("\"running\":true,\"note\":\"Game 1 of 3\""), options(server));
      assertTrue(TableTest.alive(TableTest.pid(folder)));
      assertEquals(1, TableTest.games(folder).size());
      // Without the headers that a browser adds by itself, and by the other name of this computer.
      List<String> bare = List.of("Host: localhost:%PORT%", "X-Magic-Table: 1");
      List<String> local = new ArrayList<>(bare);
      local.add("Origin: http://localhost:%PORT%");
      for (List<String> headers : List.of(bare, local)) {
        Answer answer = server.ask(post("/stop", "{}", headers));
        assertNoPermission(answer, 200, headers.toString());
        assertEquals("{\"error\":\"\"}", answer.text());
      }
      TableTest.until(
          "the end of the set",
          () -> {
            try {
              return options(server).contains("\"running\":false");
            } catch (IOException e) {
              return false;
            }
          });
      assertFalse(TableTest.alive(TableTest.pid(folder)));
    }
  }

  @Test
  void noPermissionForOtherSites() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    try (Running server = start(folder)) {
      for (String path : List.of("/start", "/stop", "/options")) {
        Answer answer =
            server.ask(
                request(
                    "OPTIONS " + path,
                    "Host: 127.0.0.1:%PORT%",
                    "Origin: http://evil.example",
                    "Access-Control-Request-Method: POST",
                    "Access-Control-Request-Headers: x-magic-table"));
        assertNoPermission(answer, 501, path);
      }
      assertAllRefused(server);
      assertNoPermission(server.ask(post("/stop", "{}")), 200, "stop");
      assertNoPermission(server.ask(get("/options", "Origin: http://evil.example")), 200, "get");
    }
  }

  @Test
  void refusedWithoutReadingTheBody() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    try (Running server = start(folder)) {
      // No body comes. A server that asked for it would not answer before the test gives up.
      String waits = "Expect: 100-continue";
      Answer forbidden = server.ask(request("POST /start", "Content-Length: 100", waits));
      assertEquals(403, forbidden.status());
      Answer large =
          server.ask(request("POST /start", "X-Magic-Table: 1", "Content-Length: 4097", waits));
      assertEquals(413, large.status());
      assertEquals("Too large.", large.text());
    }
  }

  /** The page, the pictures and one game. */
  static Path folder(Path folder) throws IOException {
    Files.createDirectories(folder);
    for (String name : List.of("viewer.html", "ada.svg", "ben.svg")) {
      Files.copy(REPOSITORY.resolve(name), folder.resolve(name));
    }
    replay(
        folder,
        "g1",
        "{\"id\": \"g1\", \"frames\": [1, 2, 3], \"feed\": [4, 5, 6], \"cards\": {}}");
    return folder;
  }

  static void replay(Path folder, String id, String json) throws IOException {
    Path game = Files.createDirectories(folder.resolve("games").resolve(id));
    try (var out = new GZIPOutputStream(Files.newOutputStream(game.resolve("replay.json.gz")))) {
      out.write(json.getBytes(StandardCharsets.UTF_8));
    }
  }

  /** The first of so many free ports in a row, away from the ones the owner's viewers use. */
  static int freePorts(int count) throws IOException {
    InetAddress here = InetAddress.getByName("127.0.0.1");
    while (true) {
      int first;
      try (ServerSocket any = new ServerSocket(0, 1, here)) {
        first = any.getLocalPort();
      }
      if (first + count > 65535 || first <= 8796 && first + count > 8777) {
        continue;
      }
      try {
        for (int port = first; port < first + count; port++) {
          new ServerSocket(port, 1, here).close();
        }
        return first;
      } catch (IOException taken) {
        // Look elsewhere.
      }
    }
  }

  // One at a time: Spring cannot start two servers at once in one Java.
  static synchronized Running start(Path folder, String... args) throws IOException {
    int first = freePorts(3);
    ConfigurableApplicationContext app = ViewerApp.start(folder, first, first + 2, args);
    return new Running(app, ((WebServerApplicationContext) app).getWebServer().getPort());
  }

  @Test
  void headersOnEveryAnswer() throws IOException {
    Path folder = folder(temp);
    Files.delete(folder.resolve("ben.svg"));
    try (Running server = start(folder)) {
      Map<String, Integer> requests = new TreeMap<>();
      requests.put(get("/"), 200);
      requests.put(get("/games"), 200);
      requests.put(get("/game?id=g1"), 200);
      requests.put(get("/|"), 400);
      requests.put(get("/", "Host:none"), 400);
      requests.put(get("/", "Host: evil.example"), 403);
      requests.put(request("POST /games"), 403);
      requests.put(get("/nothing"), 404);
      requests.put(get("/" + "a".repeat(70_000)), 414);
      requests.put(get("/ben.svg"), 500);
      requests.put(request("PUT /"), 501);
      requests.put(request("TRACE /"), 501);
      // Tomcat answers these by itself.
      requests.put(request("OPTIONS *"), 501);
      requests.put(request("CONNECT a:1"), 501);
      requests.put(get("/", "Expect: nothing"), 417);
      for (var each : requests.entrySet()) {
        String about = each.getKey().lines().findFirst().orElseThrow();
        Answer answer = server.ask(each.getKey());
        assertEquals(each.getValue(), answer.status(), about);
        for (String name : SIX) {
          assertEquals(
              1, answer.headers().getOrDefault(name, List.of()).size(), about + " " + name);
        }
        assertEquals("no-store", answer.header("Cache-Control"), about);
        assertEquals("nosniff", answer.header("X-Content-Type-Options"), about);
        assertEquals("same-origin", answer.header("Cross-Origin-Resource-Policy"), about);
        assertEquals("no-referrer", answer.header("Referrer-Policy"), about);
        assertEquals("DENY", answer.header("X-Frame-Options"), about);
        assertTrue(
            answer.header("Content-Security-Policy").startsWith("default-src 'none'; "), about);
        assertFalse(answer.headers().containsKey("Access-Control-Allow-Origin"), about);
      }
      // A browser that asks to keep the connection gets no header for it.
      Answer kept =
          server.ask(
              "GET /games HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: keep-alive\r\n\r\n"
                  + get("/options"));
      assertEquals(200, kept.status());
      assertFalse(kept.headers().containsKey("Keep-Alive"));
      // No 100 Continue without headers before the refusal.
      Answer body =
          server.ask(request("POST /", "Content-Length: 2", "Expect: 100-continue") + "{}");
      assertEquals(403, body.status());
    }
  }

  private static String policy(String script) throws Exception {
    byte[] hash =
        MessageDigest.getInstance("SHA-256").digest(script.getBytes(StandardCharsets.UTF_8));
    return "default-src 'none'; script-src 'sha256-"
        + Base64.getEncoder().encodeToString(hash)
        + "'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none';"
        + " form-action 'none'; frame-ancestors 'none'";
  }

  @Test
  void scriptIsPinned() throws Exception {
    Path folder = folder(temp);
    String page = Files.readString(folder.resolve("viewer.html"));
    String script = page.substring(page.indexOf("<script>") + 8, page.indexOf("</script>"));
    try (Running server = start(folder)) {
      Answer answer = server.ask(get("/"));
      assertArrayEquals(Files.readAllBytes(folder.resolve("viewer.html")), answer.body());
      assertEquals(policy(script), answer.header("Content-Security-Policy"));
    }
    // Accents and a second script: the hash is of the first one's bytes.
    String other = "<p>é</p><script>let a = 'é—';\r\n</script><script>b</script>";
    Files.writeString(folder.resolve("viewer.html"), other);
    try (Running server = start(folder)) {
      // Changed after the start: the page that was pinned is still the one served.
      Files.writeString(folder.resolve("viewer.html"), "<script>evil</script>");
      Answer answer = server.ask(get("/"));
      assertArrayEquals(other.getBytes(StandardCharsets.UTF_8), answer.body());
      assertEquals(policy("let a = 'é—';\r\n"), answer.header("Content-Security-Policy"));
      assertNotEquals(policy(script), answer.header("Content-Security-Policy"));
    }
  }

  @Test
  void refusalsSayLittle() throws IOException {
    Path folder = folder(temp);
    Files.delete(folder.resolve("ben.svg"));
    try (Running server = start(folder)) {
      Answer missing = server.ask(get("/sesame?sesame=sesame", "X-Sesame: sesame"));
      assertEquals(404, missing.status());
      assertEquals("Not found.", missing.text());
      Answer broken = server.ask(get("/ben.svg?sesame", "X-Sesame: sesame"));
      assertEquals(500, broken.status());
      assertEquals("Something went wrong.", broken.text());
      // Each kind of refusal by our checks: its own text and nothing from the request.
      Map<String, String> refusals = new TreeMap<>();
      refusals.put(get("/sesame", "Host: sesame.example"), "403 Forbidden.");
      refusals.put(request("POST /sesame", "X-Sesame: sesame"), "403 Forbidden.");
      refusals.put(get("/sesame?sesame", "Sec-Fetch-Site: cross-site"), "403 Forbidden.");
      refusals.put(request("SESAME /sesame"), "501 Not supported.");
      refusals.put(request("OPTIONS *", "X-Sesame: sesame"), "501 Not supported.");
      for (var each : refusals.entrySet()) {
        Answer answer = server.ask(each.getKey());
        assertEquals(each.getValue(), answer.status() + " " + answer.text(), each.getKey());
      }
      // Tomcat's own pages.
      for (String request :
          List.of(
              get("/sesame|"),
              get("/sesame%2f"),
              get("/?sesame={"),
              get("/", "Host: sesame_"),
              get("/", "Content-Length: sesame"),
              get("/", "Expect: sesame"),
              get("/", "Transfer-Encoding: sesame"),
              request("SESAME( /"))) {
        Answer answer = server.ask(request);
        assertTrue(answer.status() >= 400, request);
        String text = answer.text().toLowerCase();
        for (String word : List.of("sesame", "exception", "java", "org.", "tomcat/", "stack")) {
          assertFalse(text.contains(word), word + " in the answer to " + request);
        }
      }
    }
  }

  @Test
  void liveGameIsGuarded() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    replay(folder, "old", "{\"frames\": [7], \"feed\": []}");
    TableTest.tell(folder, "wait", "2");
    Table table = TableTest.table(folder, TableTest.LONG);
    ExecutorService pool = Executors.newSingleThreadExecutor();
    int first = freePorts(3);
    try (ConfigurableApplicationContext app = ViewerApp.start(folder, table, first, first + 2)) {
      int port = ((WebServerApplicationContext) app).getWebServer().getPort();
      Future<?> playing = pool.submit(() -> TableTest.play(table, folder));
      TableTest.untilFile(folder, "waiting");
      for (String path : List.of("/start", "/stop")) {
        String post =
            request(
                    "POST " + path,
                    "Host: 127.0.0.1:%PORT%",
                    "X-Magic-Table: 1",
                    "Origin: http://127.0.0.1:%PORT%",
                    "Sec-Fetch-Site: same-origin",
                    "Content-Type: application/json",
                    "Content-Length: 2")
                + "{}";
        assertEquals(403, ask(port, post).status(), path);
        // And nothing to get there.
        assertEquals(404, ask(port, get(path)).status(), path);
      }
      String id;
      try (var games = Files.list(folder.resolve("games"))) {
        id =
            games
                .map(g -> g.getFileName().toString())
                .filter(n -> !n.equals("old"))
                .findFirst()
                .orElseThrow();
      }
      assertRefused(port, id);
      assertRefused(port, "live");
      assertEquals("{\"launch\":false}", ask(port, get("/options")).text());
      // The game goes on, and the live answer is there for the page alone.
      assertFalse(playing.isDone());
      assertTrue(TableTest.alive(TableTest.pid(folder)));
      for (String path : List.of("/game", "/game?id=live", "/game?id=" + id)) {
        Answer answer = ask(port, get(path, "Sec-Fetch-Site: same-origin"));
        assertEquals(200, answer.status(), path);
        assertTrue(answer.text().contains("\"live\":true"), answer.text());
      }
      // Another game is its saved file, also now.
      assertTrue(ask(port, get("/game?id=old")).text().contains("\"frames\":[7]"));
      TableTest.tell(folder, "go", "");
      playing.get(30, TimeUnit.SECONDS);
      assertTrue(ask(port, get("/game?id=" + id)).text().contains("\"live\":false"));
      assertFalse(ask(port, get("/game?id=" + id)).text().contains("\"record\""));
      assertTrue(ask(port, get("/game?id=live")).text().contains("\"record\":\"Ada 1, Ben 0\""));
    } finally {
      table.stop();
      pool.shutdown();
    }
  }

  private static void assertRefused(int port, String id) throws IOException {
    assertEquals(403, ask(port, get("/game?id=" + id, "Sec-Fetch-Site: cross-site")).status());
    assertEquals(403, ask(port, get("/game?id=" + id, "Host: evil.example")).status());
  }
}
