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
import java.time.Clock;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.zip.GZIPOutputStream;
import org.apache.catalina.connector.Connector;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.ResourceLock;
import org.junit.jupiter.api.parallel.Resources;
import org.springframework.boot.tomcat.TomcatWebServer;
import org.springframework.boot.web.server.WebServer;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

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

  record Running(ConfigurableApplicationContext app, Launcher launcher, int port)
      implements AutoCloseable {
    Answer ask(String request) throws IOException {
      return WebTest.ask(port, request);
    }

    @Override
    public void close() {
      try {
        end(launcher, app);
      } catch (InterruptedException e) {
        Thread.currentThread().interrupt();
      }
    }
  }

  /**
   * The end of the app. The set is over before the server closes, so that no game writes into a
   * folder that JUnit deletes next. A failure here does not hide the failure of the test.
   */
  static void end(Launcher launcher, ConfigurableApplicationContext app)
      throws InterruptedException {
    try {
      launcher.close();
      // After 5 seconds close() kills the game and does not wait for the set.
      Thread set = (Thread) PersonTest.field(launcher, "set");
      assertTrue(set == null || set.join(Duration.ofSeconds(30)), "the set is not over");
    } catch (ReflectiveOperationException e) {
      throw new AssertionError(e);
    } finally {
      app.close();
    }
  }

  /** A socket, because Java's HTTP client sends no malformed path and no missing Host. */
  static Answer ask(int port, String request) throws IOException {
    return ask(port, request.replace("%PORT%", "" + port).getBytes(StandardCharsets.UTF_8));
  }

  static Answer ask(int port, byte[] request) throws IOException {
    return ask(port, request, 5000);
  }

  /** The same, waiting so many milliseconds for an answer that is held back. */
  static Answer ask(int port, byte[] request, int patience) throws IOException {
    byte[] all;
    try (Socket socket = new Socket("127.0.0.1", port)) {
      socket.setSoTimeout(patience);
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
    PilotsTest.guard(folder);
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
    Launcher launcher = new Launcher(folder);
    ConfigurableApplicationContext app = ViewerApp.start(folder, launcher, first, first + 2, args);
    return new Running(app, launcher, ((WebServerApplicationContext) app).getWebServer().getPort());
  }

  /** The app's routes with these pictures. ViewerApp's own start makes them from its options. */
  record Served(WebServer server, int port) implements AutoCloseable {
    Answer ask(String request) throws IOException {
      return WebTest.ask(port, request);
    }

    @Override
    public void close() {
      server.stop();
      server.destroy();
    }
  }

  static synchronized Served serve(Path folder, Launcher launcher, Pictures pictures)
      throws IOException {
    int port = freePorts(1);
    WebServer server = new Web(folder, null, launcher, pictures).server(port).getWebServer();
    server.start();
    return new Served(server, port);
  }

  private static ObjectNode game(Served server, String query) throws IOException {
    return (ObjectNode) Games.JSON.readTree(server.ask(get("/game" + query)).text());
  }

  private static List<String> names(JsonNode object) {
    return object.properties().stream().map(Map.Entry::getKey).sorted().toList();
  }

  private static Answer untilNot202(Served server, String key) throws Exception {
    Answer[] answer = new Answer[1];
    TableTest.until(
        "a picture or none",
        () -> {
          try {
            answer[0] = server.ask(get("/picture/" + key));
          } catch (IOException e) {
            return false;
          }
          return answer[0].status() != 202;
        });
    return answer[0];
  }

  @Test
  void picturesByKey() throws Exception {
    Path folder = folder(temp);
    replay(
        folder,
        "p1",
        "{\"frames\": [], \"feed\": [], \"cards\": {\"Shock\": {}, \"Nothing\": {}}}");
    PicturesTest.Scryfall net = new PicturesTest.Scryfall();
    net.knows("Shock");
    net.hold = new CountDownLatch(1);
    try (Pictures pictures = new Pictures(folder, net, Clock.systemUTC(), 0);
        Served server = serve(folder, null, pictures)) {
      JsonNode keys = game(server, "?id=p1").get("pictures");
      assertEquals(List.of("Nothing", "Shock"), names(keys));
      assertEquals(keys, game(server, "?id=p1").get("pictures"));
      assertEquals(0, game(server, "?id=none").get("pictures").size());
      String key = keys.get("Shock").asString();
      assertTrue(key.matches("[0-9a-f]{32}"), key);
      Answer waiting = server.ask(get("/picture/" + key));
      assertEquals(202, waiting.status());
      assertEquals("0", waiting.header("Content-Length"));
      assertEquals(0, waiting.body().length);
      assertEquals("no-store", waiting.header("Cache-Control"));
      net.hold.countDown();
      Answer picture = untilNot202(server, key);
      assertEquals(200, picture.status());
      assertEquals("image/webp", picture.header("Content-Type"));
      assertEquals("private, max-age=86400", picture.header("Cache-Control"));
      for (String name : SIX) {
        assertEquals(1, picture.headers().getOrDefault(name, List.of()).size(), name);
      }
      assertArrayEquals(
          PicturesTest.webp("https://cards.scryfall.io/grid/Shock.webp"), picture.body());
      Answer none = untilNot202(server, keys.get("Nothing").asString());
      assertEquals(404, none.status());
      assertEquals("no-store", none.header("Cache-Control"));
      int asked = net.asked.size();
      for (String other :
          List.of(
              "/picture/Shock",
              "/picture/..",
              "/picture/%2e%2e",
              "/picture/../viewer.html",
              "/picture/",
              "/picture",
              "/picture/" + "0".repeat(32),
              "/picture/" + key + "0",
              "/picture/" + key.toUpperCase())) {
        Answer answer = server.ask(get(other));
        assertEquals(404, answer.status(), other);
        assertEquals("Not found.", answer.text(), other);
        assertEquals("no-store", answer.header("Cache-Control"), other);
      }
      assertEquals(asked, net.asked.size());
      // The checks of every other GET, also for a picture that is there.
      String path = "/picture/" + key;
      assertEquals(403, server.ask(get(path, "Host: evil.example")).status());
      assertEquals(400, server.ask(get(path, "Host:none")).status());
      assertEquals(403, server.ask(get(path, "Sec-Fetch-Site: cross-site")).status());
      assertEquals(200, server.ask(get(path, "Sec-Fetch-Site: same-origin")).status());
      assertEquals(200, server.ask(get(path, "Host: localhost")).status());
      assertEquals(403, server.ask(request("POST " + path)).status());
    }
    try (Served server = serve(folder, null, null)) {
      assertFalse(game(server, "?id=p1").has("pictures"));
      assertEquals(404, server.ask(get("/picture/" + "0".repeat(32))).status());
    }
  }

  /** The pictures that are saved, or nothing. */
  private static List<String> saved(Path folder) throws IOException {
    if (!Files.isDirectory(folder.resolve("pictures"))) {
      return List.of();
    }
    try (var files = Files.list(folder.resolve("pictures"))) {
      return files.map(f -> f.getFileName().toString()).toList();
    }
  }

  @Test
  void noPictureOfAHiddenCard() throws Exception {
    Path folder = personFolder(temp.resolve("folder"), 1, PersonTest.KEEP, PersonTest.PRIORITY);
    PicturesTest.Scryfall net = new PicturesTest.Scryfall();
    // Ben's alone: two cards of the hand, a spell that went back, and a card that was drawn.
    List<String> theirs =
        List.of("Xyzzy One", "Xyzzy Two", "Xyzzy Spell", "Xyzzy Card", "Soulstone Sanctuary");
    theirs.forEach(net::knows);
    Launcher launcher = new Launcher(folder);
    try (Pictures pictures = new Pictures(folder, net, Clock.systemUTC(), 0);
        Served server = serve(folder, launcher, pictures)) {
      assertEquals(error(""), server.ask(post("/start", set("me", "ai"))).text());
      Set<String> shown = new TreeSet<>();
      String id = null;
      for (int decision = 1; decision <= 2; decision++) {
        int wanted = decision;
        TableTest.until(
            "question " + wanted,
            () -> {
              try {
                ObjectNode live = game(server, "?id=live&as=Ada");
                return live.path("seat").path("decision").asInt() == wanted
                    && live.get("frames").size() == 2;
              } catch (IOException e) {
                return false;
              }
            });
        // Nothing was fetched for a card that the page has not asked for.
        if (decision == 1) {
          assertEquals(List.of(), net.asked);
          assertEquals(List.of(), saved(folder));
        }
        // The page asks for all that it is given, in every way that it can ask for the game.
        for (String as : List.of("Ada", "Ben", "", "Nobody")) {
          ObjectNode live = game(server, "?id=live&as=" + as);
          id = live.get("id").asString();
          assertEquals(names(live.get("cards")), names(live.get("pictures")), as);
          for (var each : live.get("pictures").properties()) {
            assertFalse(theirs.contains(each.getKey()), each.getKey() + " for " + as);
            untilNot202(server, each.getValue().asString());
          }
          shown.addAll(names(live.get("cards")));
        }
        if (decision == 1) {
          assertEquals(error(""), answer(server.port(), "Ada", id, decision, "#0"));
        }
      }
      assertTrue(shown.contains("Chandra, Torch of Defiance") || shown.contains("Mountain"));
      Set<String> asked = new TreeSet<>();
      net.api().forEach(a -> asked.addAll(a.names()));
      assertEquals(shown, asked);
      // Scryfall knows no card here but theirs, so nothing was saved.
      assertEquals(List.of(), saved(folder));
    } finally {
      launcher.close();
    }
  }

  @Test
  void headersOnEveryAnswer() throws Exception {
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
      requests.put(get("/picture/" + "0".repeat(32)), 404);
      // Longer than Tomcat's buffer (73,728). A shorter one gets 400 if it arrives in parts.
      requests.put(get("/" + "a".repeat(80_000)), 414);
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
        // Word for word the policy from before the pictures, but for the hash of the script.
        assertEquals(script(folder), answer.header("Content-Security-Policy"), about);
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

  private static String script(Path folder) throws Exception {
    String page = Files.readString(folder.resolve("viewer.html"));
    return policy(page.substring(page.indexOf("<script>") + 8, page.indexOf("</script>")));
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
      // Also after a failure: the game writes its files before the folder is deleted.
      pool.awaitTermination(30, TimeUnit.SECONDS);
    }
  }

  // What only the opponent knows: names, ids, texts, a type chosen in secret and a reason.
  private static final List<String> SECRETS =
      List.of(
          "Xyzzy",
          "900100100",
          "900100101",
          "900100102",
          "900100103",
          "900100104",
          "SECRETTEXT",
          "SECRETTYPE",
          "SECRETREASON");

  /**
   * A picture from a saved game, with a hand, a face-down card in exile, a type chosen in secret
   * and a spell that went back to the hand, all of them named like nothing else. `whose` is the
   * seat that gets them, 0 or 1.
   */
  private static String secret(String picture, int whose) {
    ObjectNode all = PersonTest.object(picture);
    ObjectNode other = (ObjectNode) all.get("players").get(whose);
    ArrayNode hand = other.putArray("hand");
    hand.addObject().put("i", 900100100).put("n", "Xyzzy One");
    hand.addObject().put("i", 900100101).put("n", "Xyzzy Two");
    other.withArray("ex").addObject().put("i", 900100102).put("n", "");
    ((ObjectNode) other.get("bf").get(0)).put("secretly", "SECRETTYPE");
    other.put("why", "SECRETREASON");
    all.putArray("feed").add("SECRETREASON");
    all.withArray("log")
        .add(
            "Add To Stack: Xyzzy Spell (900100103) - returned to Hand (could not be put on the"
                + " stack)")
        .add("Zone Change: Xyzzy Card (900100104) was put into Hand from Library.");
    all.put("nlog", all.get("nlog").asInt() + 2);
    ObjectNode cards = (ObjectNode) all.get("cards");
    for (String name : List.of("Xyzzy One", "Xyzzy Two", "Xyzzy Spell", "")) {
      cards.putObject(name).put("type", "SECRETTYPE").put("text", "SECRETTEXT");
    }
    return all.toString();
  }

  /** A server with the menu on a stand-in that asks `views`, with secrets in this seat. */
  private static Path personFolder(Path folder, int secretSeat, String... views)
      throws IOException {
    PersonTest.asks(folder, views);
    TableTest.tell(
        folder,
        "pictures",
        secret(PersonTest.EARLY, secretSeat) + "\n" + secret(PersonTest.LATE, secretSeat) + "\n");
    replay(folder, "g1", "{\"id\": \"g1\", \"frames\": [1], \"feed\": [], \"cards\": {}}");
    return folder;
  }

  private static String set(String ada, String ben) {
    return "{\"deck_a\": \"red\", \"deck_b\": \"auras\", \"ada\": \""
        + ada
        + "\", \"ben\": \""
        + ben
        + "\", \"games\": 1, \"votes\": 5, \"help\": true}";
  }

  private static JsonNode live(Running server, String query) throws IOException {
    return Games.JSON.readTree(server.ask(get("/game?id=live" + query)).text());
  }

  /** Waits for the question, and returns the answer that shows it. */
  private static JsonNode untilAsked(Running server, String as, int decision) throws Exception {
    TableTest.until(
        "question " + decision,
        () -> {
          try {
            JsonNode live = live(server, "&as=" + as);
            return live.path("seat").path("decision").asInt() == decision
                && live.get("frames").size() == 2;
          } catch (IOException e) {
            return false;
          }
        });
    return live(server, "&as=" + as);
  }

  private static String answer(Running server, String as, String game, int decision, String answer)
      throws IOException {
    return answer(server.port(), as, game, decision, answer);
  }

  private static String answer(int port, String as, String game, int decision, String answer)
      throws IOException {
    ObjectNode body =
        Games.JSON.createObjectNode().put("as", as).put("game", game).put("decision", decision);
    body.put("answer", answer);
    return ask(port, post("/answer", body.toString())).text();
  }

  private static String concede(Running server, String as, String game) throws IOException {
    ObjectNode body = Games.JSON.createObjectNode().put("as", as).put("game", game);
    return server.ask(post("/concede", body.toString())).text();
  }

  private static String error(String text) {
    return Games.JSON.createObjectNode().put("error", text).toString();
  }

  private static List<String> keys(Path folder) throws IOException {
    List<String> keys = new ArrayList<>();
    String[] lines = Files.readString(folder.resolve("decks/stdin")).split("\n");
    for (int seat = 0; seat < 2; seat++) {
      if (!lines[seat].split(" ")[1].equals("AI")) {
        keys.add(lines[seat].split(" ")[1]);
      }
    }
    keys.add(lines[2].split(" ")[0]);
    assertEquals(2, keys.size());
    return keys;
  }

  private static final String OFF_COACH =
      "\"coach\":{\"state\":\"off\",\"model\":\"\",\"measured\":\"\",\"decision\":0,"
          + "\"picks\":[],\"why\":\"\",\"problem\":\"\"}";

  /** Every request goes through here: nothing of the answer may hold one of these. */
  private static Answer checked(Running server, List<String> hidden, String request)
      throws IOException {
    Answer answer;
    try {
      answer = server.ask(request);
    } catch (IOException e) {
      throw new IOException(request, e);
    }
    String all = answer.status() + " " + answer.headers() + " " + answer.text();
    // A seat with no coach has a field "why" of its own (spec 066). Only that exact one, empty.
    all = all.replace(OFF_COACH, "");
    String about = request.lines().findFirst().orElseThrow();
    for (String each : hidden) {
      assertFalse(all.contains(each), each + " in the answer to " + about + ": " + all);
    }
    return answer;
  }

  /** Every request the app knows, but for those that would end the game. */
  private static void searchAll(Running server, List<String> hidden, String id) throws IOException {
    searchAll(server, hidden, id, "Ada", "Ben");
  }

  /** `mine` is the seat of the person, whose answers and concession here are wrong ones. */
  private static void searchAll(
      Running server, List<String> hidden, String id, String mine, String other)
      throws IOException {
    for (String path : List.of("/", "/ada.svg", "/ben.svg", "/options", "/games")) {
      assertEquals(200, checked(server, hidden, get(path)).status(), path);
    }
    for (String game : List.of("live", id, "g1", "nothing", "..%2F..", "")) {
      for (String as : List.of("Ada", "Ben", "", "Nobody", "ada")) {
        for (String from : List.of("0", "1", "2", "1000000", "x")) {
          for (String feed : List.of("0", "3")) {
            String query = "?id=" + game + "&from=" + from + "&feed=" + feed + "&as=" + as;
            checked(server, hidden, get("/game" + query));
            checked(server, hidden, get("/game" + query + "&decision=1"));
          }
        }
      }
    }
    checked(server, hidden, get("/game"));
    checked(server, hidden, get("/game?as=%zz&decision=%"));
    // All that is refused.
    for (String request :
        List.of(
            get("/nothing"),
            get("/answer"),
            get("/concede"),
            get("/game", "Host: evil.example"),
            get("/game?as=Ada", "Sec-Fetch-Site: cross-site"),
            get("/game", "Host:none"),
            get("/game|"),
            get("/game?as=Ada&x=" + "a".repeat(70_000)),
            get("/game", "Expect: nothing"),
            request("PUT /game"),
            request("TRACE /game"),
            request("OPTIONS *"),
            request("OPTIONS /answer"),
            request("CONNECT a:1"),
            request("POST /answer"),
            request(
                "POST /concede",
                "X-Magic-Table: 1",
                "Content-Length: 4097",
                "Expect: 100-continue"),
            post("/game", "{}"),
            post("/answer", "{"),
            post("/concede", "["),
            post("/answer?as=Ada", "{}"),
            post("/concede?game=" + id, "{}"),
            post("/answer", "{}"),
            post("/answer", "[]"),
            post("/concede", "{}"),
            post("/start", set("me", "ai")),
            post("/start", set("me", "me")),
            post("/start", "{}"),
            post("/stop", "{}", but("X-Magic-Table", "0")))) {
      checked(server, hidden, request);
    }
    for (String[] wrong :
        new String[][] {
          {other, id, "1", "#0"},
          {mine, "g1", "1", "#0"},
          {mine, id, "99", "#0"},
          {mine, id, "1", "#99"}
        }) {
      String body =
          Games.JSON
              .createObjectNode()
              .put("as", wrong[0])
              .put("game", wrong[1])
              .put("decision", Integer.parseInt(wrong[2]))
              .put("answer", wrong[3])
              .toString();
      checked(server, hidden, post("/answer", body));
    }
    checked(
        server, hidden, post("/concede", "{\"as\": \"" + other + "\", \"game\": \"" + id + "\"}"));
    checked(server, hidden, post("/concede", "{\"as\": \"" + mine + "\", \"game\": \"g1\"}"));
  }

  @Test
  void personSeesNoHiddenCard() throws Exception {
    Path folder = personFolder(temp.resolve("folder"), 1, PersonTest.KEEP, PersonTest.PRIORITY);
    try (Running server = start(folder)) {
      assertEquals(error(""), server.ask(post("/start", set("me", "ai"))).text());
      JsonNode shown = untilAsked(server, "Ada", 1);
      String id = shown.get("id").asString();
      List<String> hidden = new ArrayList<>(SECRETS);
      hidden.addAll(keys(folder));
      // The person's own hand and view are there.
      assertTrue(shown.toString().contains("Chandra, Torch of Defiance"), shown.toString());
      assertEquals("Ada", shown.get("seat").get("name").asString());
      searchAll(server, hidden, id);
      assertEquals(error(""), answer(server, "Ada", id, 1, "#0"));
      untilAsked(server, "Ada", 2);
      searchAll(server, hidden, id);
    }
  }

  private static List<String> hand(JsonNode live, int seat) {
    List<String> names = new ArrayList<>();
    for (JsonNode picture : live.get("frames")) {
      for (JsonNode card : picture.get("players").get(seat).get("hand")) {
        names.add(card.get("n").asString());
      }
    }
    return names;
  }

  @Test
  void eitherSeatIsHidden() throws Exception {
    for (int seat = 0; seat < 2; seat++) {
      String name = seat == 0 ? "Ada" : "Ben";
      String other = seat == 0 ? "Ben" : "Ada";
      Path folder = personFolder(temp.resolve(name), 1 - seat, PersonTest.KEEP);
      try (Running server = start(folder)) {
        String set = set(seat == 0 ? "me" : "ai", seat == 0 ? "ai" : "me");
        assertEquals(error(""), server.ask(post("/start", set)).text());
        JsonNode mine = untilAsked(server, name, 1);
        assertEquals(name, mine.get("seat").get("name").asString());
        assertEquals(
            List.of(name), mine.get("people").valueStream().map(JsonNode::asString).toList());
        List<String> own = hand(mine, seat);
        assertTrue(own.size() > 3 && own.stream().noneMatch(""::equals), own.toString());
        assertTrue(hand(mine, 1 - seat).stream().allMatch(""::equals), mine.toString());
        for (String secret : SECRETS) {
          assertFalse(mine.toString().contains(secret), secret);
        }
        for (String as : List.of("", "&as=", "&as=" + other, "&as=Nobody", "&as=" + name + "x")) {
          JsonNode nobody = live(server, as);
          assertFalse(nobody.has("seat"), as);
          assertEquals(name, nobody.get("people").get(0).asString());
          assertEquals(own.size(), hand(nobody, seat).size(), as);
          assertTrue(hand(nobody, 0).stream().allMatch(""::equals), as);
          assertTrue(hand(nobody, 1).stream().allMatch(""::equals), as);
          for (String card : own) {
            // A card that is nowhere but in the hand.
            if (card.equals("Chandra, Torch of Defiance")) {
              assertFalse(nobody.toString().contains(card), as);
            }
          }
        }
        String id = mine.get("id").asString();
        assertEquals(error(PersonTest.NO_SEAT), answer(server, other, id, 1, "#0"));
        assertEquals(error(""), answer(server, name, id, 1, "#0"));
      }
    }
  }

  private enum Ending {
    WIN,
    STOP,
    CONCEDE
  }

  @Test
  void everythingIsShownAtTheEnd() throws Exception {
    for (Ending ending : Ending.values()) {
      Path folder = personFolder(temp.resolve(ending.name()), 1, PersonTest.KEEP);
      try (Running server = start(folder)) {
        assertEquals(error(""), server.ask(post("/start", set("me", "ai"))).text());
        JsonNode shown = untilAsked(server, "Ada", 1);
        String id = shown.get("id").asString();
        List<String> hidden = new ArrayList<>(SECRETS);
        hidden.addAll(keys(folder));
        Path summary = folder.resolve("games").resolve(id).resolve("summary.json");
        // A pipe: the summary is not written until it is read, and so the files are not complete.
        assertEquals(0, new ProcessBuilder("mkfifo", summary.toString()).start().waitFor());
        switch (ending) {
          case WIN -> assertEquals(error(""), answer(server, "Ada", id, 1, "#0"));
          case STOP -> assertEquals(error(""), server.ask(post("/stop", "{}")).text());
          case CONCEDE -> assertEquals(error(""), concede(server, "Ada", id));
        }
        TableTest.until("the replay", () -> Files.exists(summary.resolveSibling("replay.json.gz")));
        for (String game : List.of("live", id)) {
          for (String as : List.of("Ada", "Ben", "")) {
            Answer during = checked(server, hidden, get("/game?id=" + game + "&from=0&as=" + as));
            assertTrue(during.text().contains("\"live\":true"), during.text());
          }
        }
        Files.readAllBytes(summary);
        TableTest.until(
            "the end",
            () -> {
              try {
                return !live(server, "").get("live").asBoolean();
              } catch (IOException e) {
                return false;
              }
            });
        for (String game : List.of("live", id)) {
          String all = server.ask(get("/game?id=" + game + "&from=0&feed=0&as=Ada")).text();
          JsonNode over = Games.JSON.readTree(all);
          assertFalse(over.get("live").asBoolean(), all);
          assertFalse(over.has("seat"), all);
          assertEquals(2, over.get("frames").size(), ending.name());
          assertTrue(hand(over, 0).contains("Chandra, Torch of Defiance"), all);
          assertTrue(hand(over, 1).contains("Xyzzy Two"), all);
          for (String each : SECRETS) {
            // What a picture or the feed could hold beside the cards is in none of the files.
            if (!each.equals("SECRETREASON") && !each.equals("900100104")) {
              assertTrue(all.contains(each), ending + " " + each);
            }
          }
          assertEquals("SECRETTEXT", over.get("cards").get("Xyzzy One").get("text").asString());
          assertEquals("[]", over.get("feed").toString());
          for (String key : keys(folder)) {
            assertFalse(all.contains(key), "a key");
          }
        }
      }
    }
  }

  @Test
  void personSeesNoReasons() throws Exception {
    Path folder = personFolder(temp.resolve("folder"), 1, PersonTest.KEEP);
    try (Running server = start(folder)) {
      assertEquals(error(""), server.ask(post("/start", set("me", "ai"))).text());
      String id = untilAsked(server, "Ada", 1).get("id").asString();
      for (String game : List.of("live", id)) {
        for (String as : List.of("Ada", "Ben", "")) {
          for (String feed : List.of("0", "1", "5", "-1", "x", "99999999999")) {
            Answer answer =
                checked(
                    server,
                    List.of("SECRETREASON", "\"why\""),
                    get("/game?id=" + game + "&feed=" + feed + "&as=" + as));
            assertEquals("[]", Games.JSON.readTree(answer.text()).get("feed").toString());
          }
        }
      }
    }
  }

  @Test
  void otherSitesCannotAnswer() throws Exception {
    String card = "{\"line\":9,\"question\":{\"kind\":\"name\",\"min\":1,\"max\":1}}";
    Path folder = personFolder(temp.resolve("folder"), 1, PersonTest.KEEP, card);
    try (Running server = start(folder)) {
      assertEquals(error(""), server.ask(post("/start", set("me", "ai"))).text());
      String id = untilAsked(server, "Ada", 1).get("id").asString();
      String answer =
          "{\"as\": \"Ada\", \"game\": \"" + id + "\", \"decision\": 1, \"answer\": \"#0\"}";
      String concede = "{\"as\": \"Ada\", \"game\": \"" + id + "\"}";
      for (List<String> headers : otherSites()) {
        for (String[] each : new String[][] {{"/answer", answer}, {"/concede", concede}}) {
          Answer refused = server.ask(post(each[0], each[1], headers));
          assertNoPermission(refused, 403, each[0] + " " + headers);
          assertEquals("Forbidden.", refused.text());
        }
      }
      // An address with a query is none of them.
      for (String[] each : new String[][] {{"/answer", answer}, {"/concede", concede}}) {
        assertEquals(404, server.ask(post(each[0] + "?as=Ada", each[1])).status(), each[0]);
      }
      // Without a seat in the body, nobody's is meant.
      for (String[] each : new String[][] {{"/answer", answer}, {"/concede", concede}}) {
        String unnamed = each[1].replace("\"as\": \"Ada\", ", "");
        assertEquals(error(PersonTest.NO_SEAT), server.ask(post(each[0], unnamed)).text(), each[0]);
      }
      assertEquals("", PersonTest.answers(folder));
      assertEquals(1, live(server, "&as=Ada").get("seat").get("decision").asInt());
      assertTrue(live(server, "&as=Ada").get("seat").has("view"));
      assertFalse(live(server, "&as=Ada&decision=1").get("seat").has("view"));
      // What is not a text or a number is not taken for one.
      for (String body :
          List.of(
              answer.replace("\"#0\"", "[\"#0\"]"),
              answer.replace("\"#0\"", "0"),
              answer.replace(", \"answer\": \"#0\"", ""))) {
        assertEquals(error(PersonTest.UNFIT), server.ask(post("/answer", body)).text(), body);
      }
      for (String body :
          List.of(
              answer.replace(": 1,", ": \"1\","),
              answer.replace(": 1,", ": 1.0,"),
              answer.replace(": 1,", ": 4294967297,"),
              answer.replace("\"decision\": 1, ", ""))) {
        assertEquals(error(PersonTest.GONE), server.ask(post("/answer", body)).text(), body);
      }
      Answer taken = server.ask(post("/answer", answer));
      assertNoPermission(taken, 200, "answer");
      assertEquals(error(""), taken.text());
      TableTest.until("the answer", () -> Files.exists(folder.resolve("decks/answers")));
      assertEquals("1 #0\n", PersonTest.answers(folder));
      // A card's name is a text: a number is not one.
      TableTest.until(
          "the question",
          () -> {
            try {
              return live(server, "&as=Ada").path("seat").path("decision").asInt() == 2;
            } catch (IOException e) {
              return false;
            }
          });
      String number = answer.replace(": 1,", ": 2,").replace("\"#0\"", "7");
      assertEquals(error(PersonTest.UNFIT), server.ask(post("/answer", number)).text());
    }
    // Without a menu, nobody has a seat to answer for.
    Path plain = TableTest.standIn(temp.resolve("plain"));
    Table table = TableTest.table(plain, TableTest.LONG);
    int first = freePorts(3);
    try (ConfigurableApplicationContext app = ViewerApp.start(plain, table, first, first + 2)) {
      int port = ((WebServerApplicationContext) app).getWebServer().getPort();
      for (String path : List.of("/answer", "/concede")) {
        assertEquals(403, ask(port, post(path, "{}").replace("%PORT%", "" + port)).status(), path);
      }
    }
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void fullControl() throws Exception {
    Path folder = personFolder(temp.resolve("folder"), 1, PersonTest.KEEP);
    try (Running server = start(folder)) {
      assertEquals(error(""), server.ask(post("/start", set("me", "ai"))).text());
      String id = untilAsked(server, "Ada", 1).get("id").asString();
      String on = "{\"as\": \"Ada\", \"game\": \"" + id + "\", \"on\": true}";
      Path switched = folder.resolve("decks/control");
      // Another game, a seat without a person, and no seat.
      for (String body :
          List.of(
              on.replace(id, "g1"),
              on.replace("Ada", "Ben"),
              on.replace("\"as\": \"Ada\", ", ""))) {
        assertEquals(error(PersonTest.NO_SEAT), server.ask(post("/control", body)).text(), body);
      }
      for (List<String> headers : otherSites()) {
        Answer refused = server.ask(post("/control", on, headers));
        assertNoPermission(refused, 403, "/control " + headers);
        assertEquals("Forbidden.", refused.text());
      }
      for (String none :
          List.of("[", "", "{}", on.replace("true", "1"), on.replace(", \"on\": true", ""))) {
        assertEquals(400, server.ask(post("/control", none)).status(), none);
      }
      assertEquals(404, server.ask(post("/control?as=Ada", on)).status());
      assertEquals(404, server.ask(get("/control")).status());
      assertFalse(Files.exists(switched));
      assertFalse(live(server, "&as=Ada").get("seat").get("fullControl").asBoolean(true));

      Answer taken = server.ask(post("/control", on));
      assertNoPermission(taken, 200, "control");
      assertEquals(error(""), taken.text());
      assertEquals("control on\n", Files.readString(switched));
      // The question stays, and a page that has it is told of the switch too.
      JsonNode seat = live(server, "&as=Ada&decision=1").get("seat");
      assertEquals(1, seat.get("decision").asInt());
      assertTrue(seat.get("fullControl").asBoolean(false));
      assertEquals("", PersonTest.answers(folder));
      assertEquals(error(""), server.ask(post("/control", on.replace("true", "false"))).text());
      assertEquals("control on\ncontrol off\n", Files.readString(switched));
      assertFalse(live(server, "&as=Ada").get("seat").get("fullControl").asBoolean(true));
    }
  }

  /** A friend game in which both have been asked. */
  private static FriendTest.Servers friendGame(Path folder, String address) throws Exception {
    FriendTest.friendly(folder);
    FriendTest.Servers servers = FriendTest.serve(folder, address);
    try {
      FriendTest.startFriend(servers, 1);
    } catch (Exception | AssertionError e) {
      servers.close();
      throw e;
    }
    return servers;
  }

  private static Answer theirGet(FriendTest.Servers servers, String path, List<String> headers)
      throws IOException {
    return servers.friend(get(path, headers.toArray(String[]::new)));
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void ownersPortIsAsStrictAsBefore() throws Exception {
    try (FriendTest.Servers servers = friendGame(temp.resolve("folder"), FriendTest.ADDRESS)) {
      int games = TableTest.games(temp.resolve("folder")).size();
      String secret = servers.secret();
      String id = Games.JSON.readTree(servers.ask(get("/game")).text()).get("id").asString();
      String answer =
          "{\"as\": \"Ada\", \"game\": \"" + id + "\", \"decision\": 1, \"answer\": \"#0\"}";
      String concede = "{\"as\": \"Ada\", \"game\": \"" + id + "\"}";
      String[][] posts = {
        {"/start", SET}, {"/stop", "{}"}, {"/answer", answer}, {"/concede", concede}
      };
      for (List<String> headers : otherSites()) {
        for (String[] each : posts) {
          Answer refused = servers.ask(post(each[0], each[1], headers));
          assertNoPermission(refused, 403, each[0] + " " + headers);
          assertEquals("Forbidden.", refused.text());
        }
      }
      // The name of the setting is the friends', also with a link that works.
      for (String seat : new String[] {null, "X-Magic-Seat: " + secret}) {
        List<String> gets = new ArrayList<>(List.of("Host: " + FriendTest.HOST));
        if (seat != null) {
          gets.add(seat);
        }
        for (String path : List.of("/", "/ada.svg", "/game", "/options", "/games", "/nothing")) {
          Answer refused = servers.ask(get(path, gets.toArray(String[]::new)));
          assertNoPermission(refused, 403, path);
          assertEquals("Forbidden.", refused.text());
        }
        List<String> posted = FriendTest.friendsHeaders(seat == null ? null : secret);
        for (String[] each : posts) {
          Answer refused = servers.ask(post(each[0], each[1], posted));
          assertNoPermission(refused, 403, each[0]);
          assertEquals("Forbidden.", refused.text());
        }
      }
      // And https is not the owner's page.
      for (String[] each : posts) {
        List<String> headers = but("Origin", "https://127.0.0.1:%PORT%");
        headers.add("X-Magic-Seat: " + secret);
        assertEquals(403, servers.ask(post(each[0], each[1], headers)).status(), each[0]);
      }
      assertTrue(servers.options().get("running").asBoolean());
      assertEquals(games, TableTest.games(temp.resolve("folder")).size());
      assertFalse(Files.exists(temp.resolve("folder/decks/answers-Ada")));
    }
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void friendsPortIsAsStrict() throws Exception {
    for (String address : List.of(FriendTest.ADDRESS, "https://test.tail1234.ts.net:8443")) {
      String host = address.substring("https://".length());
      Path folder = temp.resolve(host.replace(':', '_'));
      try (FriendTest.Servers servers = friendGame(folder, address)) {
        String secret = servers.secret();
        List<String> right =
            with(with(FriendTest.friendsHeaders(secret), "Host", host), "Origin", address);
        // What a friend's browser sends is accepted, also without the two that it may leave out.
        String stale = FriendTest.body(99, "#0");
        for (List<String> headers :
            List.of(
                right,
                without(right, "Origin"),
                without(right, "Sec-Fetch-Site"),
                without(without(right, "Origin"), "Sec-Fetch-Site"))) {
          Answer answer = servers.friend(post("/answer", stale, headers));
          assertNoPermission(answer, 200, headers.toString());
          assertEquals(FriendTest.error(PersonTest.GONE), answer.text());
          assertEquals(200, theirGet(servers, "/game", headers).status(), "" + headers);
        }
        for (String site : List.of("same-origin", "same-site", "none")) {
          assertEquals(
              200, theirGet(servers, "/game", with(right, "Sec-Fetch-Site", site)).status(), site);
        }
        for (String path : List.of("/game", "/ada.svg", "/nothing", "/options")) {
          Answer refused = theirGet(servers, path, with(right, "Sec-Fetch-Site", "cross-site"));
          assertNoPermission(refused, 403, path);
          assertEquals("Forbidden.", refused.text());
        }
        assertEquals(
            200, theirGet(servers, "/", with(right, "Sec-Fetch-Site", "cross-site")).status());

        String name = FriendTest.HOST;
        List<String> hosts =
            new ArrayList<>(
                List.of(
                    "127.0.0.1",
                    "127.0.0.1:" + servers.friendPort(),
                    "127.0.0.1:" + servers.port(),
                    "localhost",
                    "localhost:" + servers.friendPort(),
                    name + ":443",
                    name + ":1",
                    name + ".",
                    name + ".evil.example",
                    "evil." + name,
                    "evil.example",
                    name.toUpperCase(),
                    host + "0",
                    host + " ."));
        if (host.contains(":")) {
          hosts.add(name);
        }
        for (String wrong : hosts) {
          List<String> headers = with(right, "Host", wrong);
          headers.removeIf(h -> h.startsWith("Origin:"));
          headers.add("Origin: https://" + wrong);
          for (Answer refused :
              List.of(
                  theirGet(servers, "/game", headers),
                  theirGet(servers, "/", headers),
                  servers.friend(post("/answer", stale, headers)),
                  servers.friend(post("/concede", "{}", headers)))) {
            assertTrue(
                refused.status() == 403 || refused.status() == 400, wrong + refused.status());
            assertNoPermission(refused, refused.status(), wrong);
            if (refused.status() == 403) {
              assertEquals("Forbidden.", refused.text(), wrong);
            }
          }
        }
        // No Host at all, or an empty one: Tomcat may answer before the filter does.
        List<String> none = without(right, "Host");
        none.add("Host:none");
        for (List<String> headers : List.of(none, with(right, "Host", ""))) {
          assertNotEquals(200, theirGet(servers, "/game", headers).status(), "" + headers);
        }
        // Every case of the owner's port, as it looks here.
        List<List<String>> others = new ArrayList<>();
        for (String value : new String[] {null, "0", "11", "true", "1, 1", ""}) {
          others.add(with(right, "X-Magic-Table", value));
        }
        for (String origin :
            List.of(
                "http://" + host,
                "http://evil.example",
                "null",
                "",
                "https://evil.example",
                "https://127.0.0.1:" + servers.friendPort(),
                "https://" + host + "/",
                "https://" + host + ".evil.example",
                "https://" + host + ":443",
                host)) {
          others.add(with(right, "Origin", origin));
        }
        for (String site : List.of("cross-site", "same-site", "none", "")) {
          others.add(with(right, "Sec-Fetch-Site", site));
        }
        for (List<String> headers : others) {
          for (String[] each :
              new String[][] {{"/answer", FriendTest.body(1, "#0")}, {"/concede", "{}"}}) {
            Answer refused = servers.friend(post(each[0], each[1], headers));
            assertNoPermission(refused, 403, each[0] + " " + headers);
            assertEquals("Forbidden.", refused.text(), "" + headers);
          }
        }
        assertTrue(servers.options().get("running").asBoolean());
        assertFalse(Files.exists(folder.resolve("decks/answers-Ben")));
      }
    }
  }

  private static List<String> with(List<String> headers, String name, String value) {
    List<String> changed = without(headers, name);
    if (value != null) {
      changed.add(name + ": " + value);
    }
    return changed;
  }

  private static List<String> without(List<String> headers, String name) {
    List<String> changed = new ArrayList<>(headers);
    changed.removeIf(h -> h.startsWith(name + ":"));
    return changed;
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void funnelIsRefused() throws Exception {
    try (FriendTest.Servers servers = friendGame(temp.resolve("folder"), FriendTest.ADDRESS)) {
      String secret = servers.secret();
      for (String funnel :
          List.of(
              "Tailscale-Funnel-Request: ?1",
              "Tailscale-Funnel-Request: ",
              "tailscale-funnel-request: 0")) {
        List<String> headers = FriendTest.friendsHeaders(secret);
        headers.add(funnel);
        for (String path :
            List.of("/", "/ada.svg", "/ben.svg", "/game", "/options", "/answer", "/nothing")) {
          Answer refused = theirGet(servers, path, headers);
          assertNoPermission(refused, 403, funnel + path);
          assertEquals("Forbidden.", refused.text(), path);
        }
        for (String path : List.of("/answer", "/concede", "/coach", "/start")) {
          Answer refused = servers.friend(post(path, FriendTest.body(1, "#0"), headers));
          assertNoPermission(refused, 403, funnel + path);
          assertEquals("Forbidden.", refused.text(), path);
        }
      }
      assertTrue(servers.options().get("running").asBoolean());
      assertFalse(Files.exists(temp.resolve("folder/decks/answers-Ben")));
      // The owner's port does not look at it.
      assertEquals(200, servers.ask(get("/game", "Tailscale-Funnel-Request: ?1")).status());
    }
  }

  @Test
  @ResourceLock(Resources.SYSTEM_OUT)
  void friendsPortHasTheSameHeaders() throws Exception {
    try (FriendTest.Servers servers = friendGame(temp.resolve("folder"), FriendTest.ADDRESS)) {
      String secret = servers.secret();
      String host = "Host: " + FriendTest.HOST;
      Map<String, Integer> requests = new LinkedHashMap<>();
      requests.put(get("/", host), 200);
      requests.put(FriendTest.fget("/game", secret), 200);
      requests.put(get("/game", host), 403);
      requests.put(get("/nothing", host), 404);
      requests.put(get("/|", host), 400);
      requests.put(get("/", "Host:none"), 400);
      requests.put(get("/", "Host: evil.example"), 403);
      // Longer than Tomcat's buffer (73,728). A shorter one gets 400 if it arrives in parts.
      requests.put(get("/" + "a".repeat(80_000), host), 414);
      // A long header line, such as the cookies of other local pages, is taken.
      requests.put(get("/", host, "Cookie: a=" + "b".repeat(60_000)), 200);
      requests.put(request("PUT /", host), 501);
      requests.put(request("TRACE /", host), 501);
      requests.put(request("OPTIONS *", host), 501);
      requests.put(request("OPTIONS /game", host), 501);
      requests.put(request("CONNECT a:1", host), 501);
      requests.put(get("/", host, "Expect: nothing"), 417);
      // Refused before the body, so it is not asked for.
      requests.put(
          request("POST /answer", host, "Content-Length: 100", "Expect: 100-continue"), 403);
      List<String> right = FriendTest.friendsHeaders("x".repeat(43));
      right.add("Content-Length: 100");
      right.add("Expect: 100-continue");
      requests.put(request("POST /answer", right.toArray(String[]::new)), 403);
      for (var each : requests.entrySet()) {
        String about = each.getKey().lines().findFirst().orElseThrow();
        Answer answer = servers.friend(each.getKey());
        assertNoPermission(answer, each.getValue(), about);
        assertEquals("no-store", answer.header("Cache-Control"), about);
        assertFalse(answer.text().toLowerCase().contains("exception"), about);
        assertEquals(null, answer.header("Server"), about);
        assertEquals(null, answer.header("Keep-Alive"), about);
      }
      assertEquals(
          servers.ask(get("/")).header("Content-Security-Policy"),
          servers.friend(get("/", host)).header("Content-Security-Policy"));
      // The settings of the first connector, and the address.
      Connector[] both =
          ((TomcatWebServer) ((WebServerApplicationContext) servers.app()).getWebServer())
              .getTomcat()
              .getService()
              .findConnectors();
      assertEquals(2, both.length);
      for (Connector connector : both) {
        assertTrue(connector.getAllowTrace());
        assertEquals("false", "" + connector.getProperty("useKeepAliveResponseHeader"));
        assertEquals("onRead", "" + connector.getProperty("continueResponseTiming"));
        assertEquals("65536", "" + connector.getProperty("maxHttpRequestHeaderSize"));
        assertEquals("/127.0.0.1", "" + connector.getProperty("address"));
      }
      // A friends' port taken meanwhile is an error, not a server without it.
      assertTrue(both[1].getThrowOnFailure());
      assertEquals(both[0].getURIEncoding(), both[1].getURIEncoding());
      assertEquals(both[0].getProtocolHandlerClassName(), both[1].getProtocolHandlerClassName());
      assertEquals(both[0].getMaxPostSize(), both[1].getMaxPostSize());
    }
  }

  private static void assertRefused(int port, String id) throws IOException {
    assertEquals(403, ask(port, get("/game?id=" + id, "Sec-Fetch-Site: cross-site")).status());
    assertEquals(403, ask(port, get("/game?id=" + id, "Host: evil.example")).status());
  }

  /** Spec 043: a reason names cards of the model's hand, so none is told while the game is on. */
  @Test
  void noReasonReachesThePerson() throws Exception {
    noReasonReaches(0, "Ada", "Ben");
    noReasonReaches(1, "Ben", "Ada");
  }

  private void noReasonReaches(int seat, String mine, String theirs) throws Exception {
    Path folder = personFolder(temp.resolve(mine), 1 - seat, PersonTest.KEEP, PersonTest.PRIORITY);
    PilotsTest.asks(folder, theirs);
    try (var model = new PilotsTest.ModelServer(folder, PilotsTest.MODEL);
        Running server = start(folder)) {
      model.reason = "SECRETWHY";
      String local = "local:" + PilotsTest.MODEL;
      assertEquals(
          error(""),
          server
              .ask(post("/start", set(seat == 0 ? "me" : local, seat == 0 ? local : "me")))
              .text());
      JsonNode shown = untilAsked(server, mine, 1);
      String id = shown.get("id").asString();
      TableTest.untilSent(folder, theirs);
      // The pilot has played all it had, and ends. So the app has its reasons.
      TableTest.until(
          "the end of the pilot",
          () -> {
            try {
              List<Long> pilots = PilotsTest.pids(folder, "seat");
              return !pilots.isEmpty() && !TableTest.alive(pilots.get(0));
            } catch (IOException e) {
              return false;
            }
          });
      // What the model said, the cards it picked and its plan, beside the keys and its own cards.
      List<String> hidden = new ArrayList<>(SECRETS);
      hidden.addAll(List.of("SECRETWHY", "Test Bear", "Test Bolt", "attack next turn"));
      for (String line : Files.readString(folder.resolve("decks/stdin")).split("\n")) {
        for (String word : line.split(" ")) {
          if (word.matches("[0-9a-f]{16}")) {
            hidden.add(word);
          }
        }
      }
      searchAll(server, hidden, id, mine, theirs);
      assertEquals(error(""), answer(server, mine, id, 1, "#0"));
      untilAsked(server, mine, 2);
      searchAll(server, hidden, id, mine, theirs);
      assertEquals(error(""), answer(server, mine, id, 2, "pass"));
      TableTest.until(
          "the end of the game",
          () -> {
            try {
              return !live(server, "").get("live").asBoolean();
            } catch (IOException e) {
              return false;
            }
          });
      // Now it is all there, from the number of entries that the page had: none.
      JsonNode feed = live(server, "&as=" + mine).get("feed");
      assertTrue(feed.size() > 0, "no reasons");
      assertTrue(feed.toString().contains("SECRETWHY 0"), feed.toString());
      assertEquals(feed, Games.JSON.readTree(server.ask(get("/game?id=" + id)).text()).get("feed"));
    }
  }

  @Test
  void onlyDecksCanBeRead() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    Files.writeString(folder.resolve("README"), "not a deck\n");
    Files.writeString(folder.resolve("README.txt"), "not a deck\n");
    Files.createDirectories(folder.resolve("decks/mine/standard"));
    Files.writeString(folder.resolve("decks/mine/standard/Burn.txt"), "60 Mountain\n");
    Files.createDirectories(folder.resolve("decks/brawl"));
    Files.writeString(folder.resolve("decks/brawl/torbran.txt"), "60 Mountain\n");
    try (Running server = start(folder)) {
      JsonNode list = Games.JSON.readTree(server.ask(get("/decks")).text()).get("list");
      assertEquals(6, list.size());
      for (JsonNode each : list) {
        String id = each.get("id").asString();
        Answer answer = server.ask(get("/deck?id=" + id.replace("/", "%2F")));
        assertEquals(200, answer.status(), id);
        assertEquals("application/json", answer.header("Content-Type"), id);
        assertEquals("60 Mountain\n", Games.JSON.readTree(answer.text()).get("text").asString());
      }
      String none = "{\"error\":\"There is no such deck.\"}";
      String absolute = folder.resolve("decks/red").toString();
      for (String query :
          List.of(
              "",
              "?id=",
              "?id",
              "?id=../README",
              "?id=..%2FREADME",
              "?id=%2e%2e%2fREADME",
              "?id=%252e%252e%252fREADME",
              "?id=mine/standard/../../red",
              "?id=mine/standard/%2e%2e/%2e%2e/red",
              "?id=" + absolute,
              "?id=/etc/hosts",
              "?id=..%5CREADME",
              "?id=red%00",
              "?id=red.txt",
              "?id=Red",
              "?id=./red",
              "?id=decks/red",
              "?id=mine/standard/burn",
              "?id=mine//standard/Burn",
              "?id=brawl/../red",
              "?id=torbran",
              "?id=%zz",
              "?ID=red",
              "?id=nothing&id=red")) {
        Answer answer = server.ask(get("/deck" + query));
        assertEquals(200, answer.status(), query);
        assertEquals(none, answer.text(), query);
      }
      for (String path : List.of("/deck/red", "/decks/", "/check", "/save", "/decks/mine")) {
        assertEquals(404, server.ask(get(path)).status(), path);
      }
      for (String path : List.of("/decks", "/deck?id=red")) {
        for (String[] header :
            new String[][] {{"Host: evil.example"}, {"Sec-Fetch-Site: cross-site"}}) {
          assertEquals(403, server.ask(get(path, header)).status(), path + header[0]);
        }
      }
    }
  }

  @Test
  void deckRoutesAreGuarded() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    String check = "{\"format\":\"any\",\"text\":\"60 Mountain\"}";
    String save = "{\"format\":\"any\",\"name\":\"Mine\",\"text\":\"60 Mountain\",\"was\":\"\"}";
    try (Running server = start(folder)) {
      for (List<String> headers : otherSites()) {
        for (String[] each : new String[][] {{"/check", check}, {"/save", save}}) {
          Answer answer = server.ask(post(each[0], each[1], headers));
          assertNoPermission(answer, 403, each[0] + " " + headers);
          assertEquals("Forbidden.", answer.text());
        }
      }
      assertFalse(Files.exists(folder.resolve("decks/mine")));
      assertEquals(Map.of(), DecksTest.runs(folder, "pid"));
      for (String path : List.of("/check", "/save")) {
        String body = path.equals("/check") ? check : save;
        // The body may have spaces after it, up to the limit.
        Answer most = server.ask(post(path, body + " ".repeat(65_536 - body.length())));
        assertEquals(200, most.status(), path);
        assertTrue(most.text().startsWith("{\"error\":\"\""), most.text());
        Answer more = server.ask(headersOnly(path, "65537"));
        assertEquals("413 Too large.", more.status() + " " + more.text(), path);
        assertEquals("413 Too large.", text(server.ask(headersOnly(path, null))), path);
        assertEquals("404 Not found.", text(server.ask(post(path + "?x=1", body))), path);
        assertEquals("400 Bad request.", text(server.ask(post(path, "{"))), path);
      }
      for (String path : List.of("/start", "/stop", "/answer", "/concede", "/checks", "/deck")) {
        assertEquals("413 Too large.", text(server.ask(headersOnly(path, "4097"))), path);
      }
      assertEquals("{\"error\":\"Pick a format.\"}", server.ask(post("/check", "[]")).text());
      assertEquals(
          "{\"error\":\"A deck's name can have up to 40 letters, digits, spaces, - and '.\"}",
          server.ask(post("/save", "{\"name\":7}")).text());
      // The page's own words come back as they are, as JSON.
      Answer echo = server.ask(post("/check", "{\"format\":\"any\",\"text\":\"<b>\"}"));
      assertEquals("application/json", echo.header("Content-Type"));
    }
    // A game of the command line: no menu, so none of the four.
    Table table = TableTest.table(folder, TableTest.LONG);
    int first = freePorts(3);
    try (ConfigurableApplicationContext app = ViewerApp.start(folder, table, first, first + 2)) {
      int port = ((WebServerApplicationContext) app).getWebServer().getPort();
      for (String path : List.of("/decks", "/deck?id=red", "/deck?id=mine/any/Mine")) {
        assertEquals("404 Not found.", text(ask(port, get(path))), path);
      }
      for (String path : List.of("/check", "/save")) {
        assertEquals("403 Forbidden.", text(ask(port, post(path, check))), path);
      }
    }
  }

  private static String text(Answer answer) {
    return answer.status() + " " + answer.text();
  }

  /** A POST of the page's that only says how long its body is, so that none is waited for. */
  private static String headersOnly(String path, String size) {
    List<String> headers = new ArrayList<>(PAGE);
    if (size != null) {
      headers.add("Content-Length: " + size);
      headers.add("Expect: 100-continue");
    }
    return request("POST " + path, headers.toArray(String[]::new));
  }

  private static String coach(Running server, String as, String game, String model)
      throws IOException {
    ObjectNode body = Games.JSON.createObjectNode().put("as", as).put("game", game);
    if (model != null) {
      body.put("model", model);
    }
    Answer answer = server.ask(post("/coach", body.toString()));
    assertNoPermission(answer, 200, "coach " + body);
    return answer.text();
  }

  @Test
  void refusesWrongCoachRequests() throws Exception {
    String refused = "A coach is only for a game against Forge's AI or a model.";
    String format = "There is no coach in this format yet.";
    String model = "That coach is not available. Check that its model server is running.";
    Path folder = PersonTest.asks(temp.resolve("folder"), PersonTest.KEEP);
    CoachTest.standIn(folder);
    for (String deck : List.of("brawl/torbran", "brawl/red")) {
      Path file = folder.resolve("decks/" + deck + ".txt");
      Files.createDirectories(file.getParent());
      Files.writeString(file, "Commander\n1 Mountain\n");
    }
    TableTest.tell(folder, "brawl/views", PersonTest.KEEP + "\n");
    try (var models = new PilotsTest.ModelServer(folder, PilotsTest.MODEL);
        Running server = start(folder)) {
      assertEquals(error(PersonTest.NO_SEAT), coach(server, "Ada", "none", CoachTest.LOCAL));

      // Nobody in a seat.
      TableTest.tell(folder, "wait", "2");
      String ai = set("ai", "ai");
      String withCoach = ai.replace("}", ", \"coach\": \"" + CoachTest.LOCAL + "\"}");
      assertEquals(error(refused), server.ask(post("/start", withCoach)).text());
      assertEquals(error(""), server.ask(post("/start", ai)).text());
      TableTest.untilFile(folder, "waiting");
      String watched = live(server, "").get("id").asString();
      assertEquals(error(refused), coach(server, "Ada", watched, CoachTest.LOCAL));
      TableTest.tell(folder, "go", "");
      TableTest.until("the end", () -> !server.launcher().options().get("running").asBoolean());
      Files.delete(folder.resolve("decks/wait"));

      // A format with a commander.
      String brawl =
          set("me", "ai")
              .replace("\"red\"", "\"torbran\"")
              .replace("\"auras\"", "\"red\"")
              .replace("{", "{\"format\": \"brawl\", ");
      String brawlCoach = brawl.replace("}", ", \"coach\": \"" + CoachTest.LOCAL + "\"}");
      assertEquals(error(format), server.ask(post("/start", brawlCoach)).text());
      assertEquals(error(""), server.ask(post("/start", brawl)).text());
      String id = untilAskedOnce(server);
      assertEquals(error(format), coach(server, "Ada", id, CoachTest.LOCAL));
      assertFalse(live(server, "&as=Ada").get("seat").has("coach"));
      assertEquals(error(""), server.ask(post("/stop", "{}")).text());
      TableTest.until("the end", () -> !server.launcher().options().get("running").asBoolean());

      // A game that may have a coach, and everything else that is wrong.
      assertEquals(error(""), server.ask(post("/start", set("me", "ai"))).text());
      String on = untilAskedOnce(server);
      for (List<String> headers : otherSites()) {
        String body =
            "{\"as\": \"Ada\", \"game\": \"" + on + "\", \"model\": \"" + CoachTest.LOCAL + "\"}";
        Answer answer = server.ask(post("/coach", body, headers));
        assertNoPermission(answer, 403, "/coach " + headers);
        assertEquals("Forbidden.", answer.text());
      }
      assertEquals(error(PersonTest.NO_SEAT), coach(server, "Ada", watched, CoachTest.LOCAL));
      assertEquals(error(PersonTest.NO_SEAT), coach(server, "Ben", on, CoachTest.LOCAL));
      assertEquals(error(PersonTest.NO_SEAT), coach(server, "", on, CoachTest.LOCAL));
      for (String wrong : new String[] {"local:nothing", "local:", PilotsTest.MODEL, null}) {
        assertEquals(error(model), coach(server, "Ada", on, wrong), wrong);
      }
      Path pilot = folder.resolve("pilot.py");
      Files.move(pilot, folder.resolve("away"));
      String missing =
          "Local models need pilot.py, and it is not in "
              + folder.toAbsolutePath()
              + ". Forge's AI plays without it.";
      assertEquals(error(missing), coach(server, "Ada", on, CoachTest.LOCAL));
      assertEquals("off", live(server, "&as=Ada").at("/seat/coach/state").asString());
      assertEquals(List.of(), CoachTest.runs(folder));
    }
  }

  private static String untilAskedOnce(Running server) throws Exception {
    TableTest.until(
        "the question",
        () -> {
          try {
            JsonNode live = live(server, "&as=Ada");
            return live.path("seat").path("decision").asInt() == 1 && live.path("live").asBoolean();
          } catch (IOException e) {
            return false;
          }
        });
    return live(server, "").get("id").asString();
  }
}
