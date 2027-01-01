// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import com.sun.net.httpserver.HttpServer;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ProxySelector;
import java.net.URI;
import java.net.URLDecoder;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Normalizer;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** No test here asks Scryfall: each has a network of its own. */
class PicturesTest {
  @TempDir Path temp;

  /** A clock that moves only when a test moves it. */
  static final class Time extends Clock {
    final AtomicLong millis = new AtomicLong(1_000_000);

    @Override
    public long millis() {
      return millis.get();
    }

    @Override
    public Instant instant() {
      return Instant.ofEpochMilli(millis.get());
    }

    @Override
    public ZoneId getZone() {
      return ZoneOffset.UTC;
    }

    @Override
    public Clock withZone(ZoneId zone) {
      return this;
    }
  }

  record Asked(URI to, String json, long at) {
    boolean api() {
      return to.getHost().equals("api.scryfall.com");
    }

    List<String> names() {
      List<String> names = new ArrayList<>();
      Games.JSON
          .readTree(json)
          .path("identifiers")
          .forEach(i -> names.add(i.path("name").asString()));
      return names;
    }
  }

  /** A Scryfall of the test: the cards it knows, and what it was asked. */
  static final class Scryfall implements Pictures.Net {
    final Time time = new Time();
    final List<Asked> asked = new CopyOnWriteArrayList<>();
    final Map<String, ObjectNode> cards = new HashMap<>();
    final Map<String, ObjectNode> searches = new HashMap<>();
    // The next requests: a status, or 0 for no network.
    final List<Integer> answers = new CopyOnWriteArrayList<>();
    final Map<String, byte[]> files = new HashMap<>();
    volatile CountDownLatch hold;
    // The requests for an address that has this in it wait for this latch, or fail.
    volatile String stuck;
    final CountDownLatch release = new CountDownLatch(1);
    volatile String broken;
    // A name is found only as it is spelled.
    volatile boolean exact;

    @Override
    public Pictures.Answer send(URI to, String json) throws IOException, InterruptedException {
      asked.add(new Asked(to, json, time.millis()));
      CountDownLatch held = hold;
      if (held != null) {
        held.await();
      }
      if (stuck != null && to.toString().contains(stuck)) {
        release.await();
      }
      if (broken != null && to.toString().contains(broken)) {
        return new Pictures.Answer(500, new byte[0]);
      }
      if (!answers.isEmpty()) {
        int status = answers.remove(0);
        if (status == 0) {
          throw new IOException("no network");
        }
        if (status > 0) {
          return new Pictures.Answer(status, new byte[0]);
        }
      }
      if (to.getPath().equals("/cards/collection")) {
        ObjectNode list = Games.JSON.createObjectNode();
        ArrayNode data = list.putArray("data");
        List<ObjectNode> found = new ArrayList<>();
        for (String name : new Asked(to, json, 0).names()) {
          ObjectNode card = cards.get(name);
          for (ObjectNode each : exact ? List.<ObjectNode>of() : cards.values()) {
            boolean other = plain(each.path("name").asString()).equals(plain(name));
            for (JsonNode face : each.path("card_faces")) {
              other |= plain(face.path("name").asString()).equals(plain(name));
            }
            card = card == null && other ? each : card;
          }
          if (card != null && !found.contains(card)) {
            found.add(card);
          }
        }
        Collections.reverse(found); // The order says nothing.
        found.forEach(data::add);
        return ok(Games.JSON.writeValueAsBytes(list));
      }
      if (to.getPath().equals("/cards/search")) {
        String query = URLDecoder.decode(to.getRawQuery(), StandardCharsets.UTF_8);
        ObjectNode list = searches.get(query.substring(query.indexOf("q=") + 2));
        return list == null
            ? new Pictures.Answer(404, new byte[0])
            : ok(Games.JSON.writeValueAsBytes(list));
      }
      return ok(files.getOrDefault(to.toString(), webp(to.toString())));
    }

    List<Asked> api() {
      return asked.stream().filter(Asked::api).toList();
    }

    ObjectNode knows(String name) {
      ObjectNode card = card(name);
      cards.put(name, card);
      return card;
    }

    Pictures pictures(Path folder) {
      return new Pictures(folder, this, time, 1000);
    }
  }

  private static String plain(String name) {
    return Normalizer.normalize(name, Normalizer.Form.NFD)
        .replaceAll("\\p{M}", "")
        .toLowerCase(Locale.ROOT);
  }

  private static Pictures.Answer ok(byte[] body) {
    return new Pictures.Answer(200, body);
  }

  static byte[] webp(String what) {
    return ("RIFF....WEBP" + what).getBytes(StandardCharsets.UTF_8);
  }

  private static String address(String name) {
    return "https://cards.scryfall.io/grid/" + name.replace(' ', '-').replace('/', '-') + ".webp";
  }

  private static ObjectNode card(String name) {
    ObjectNode card = Games.JSON.createObjectNode().put("name", name);
    card.put("image_status", "highres_scan");
    card.putObject("image_uris").put("grid", address(name));
    return card;
  }

  private static ObjectNode game(String... names) {
    ObjectNode game = Games.JSON.createObjectNode();
    ObjectNode cards = game.putObject("cards");
    for (String name : names) {
      cards.putObject(name).put("type", "Instant").put("text", "").put("col", "R");
    }
    return game;
  }

  /** The key of each of these cards. */
  private static Map<String, String> keys(Pictures pictures, ObjectNode game) {
    pictures.name(game);
    Map<String, String> keys = new HashMap<>();
    game.get("pictures").properties().forEach(p -> keys.put(p.getKey(), p.getValue().asString()));
    return keys;
  }

  private static String key(Pictures pictures, String name) {
    return keys(pictures, game(name)).get(name);
  }

  /** Waits, while the clock of the test stands still. */
  private static void until(String what, BooleanSupplier done) throws InterruptedException {
    for (long end = System.nanoTime() + 10_000_000_000L; !done.getAsBoolean(); Thread.sleep(2)) {
      if (System.nanoTime() > end) {
        fail("never: " + what);
      }
    }
  }

  /** The same, while the clock moves. */
  private static void passing(Time time, String what, BooleanSupplier done)
      throws InterruptedException {
    until(
        what,
        () -> {
          time.millis.addAndGet(100);
          return done.getAsBoolean();
        });
  }

  /** Long enough for the thread to have asked, if it was going to. */
  private static void rest() throws InterruptedException {
    Thread.sleep(150);
  }

  private static boolean there(Pictures pictures, String key) {
    byte[] picture = pictures.get(key);
    return picture != null && picture.length > 0;
  }

  private static List<String> files(Path folder) throws IOException {
    try (Stream<Path> all = Files.list(folder.resolve("pictures"))) {
      return all.map(f -> f.getFileName().toString()).sorted().toList();
    }
  }

  @Test
  void asksTogether() throws Exception {
    Scryfall net = new Scryfall();
    String[] names = new String[80];
    for (int i = 0; i < names.length; i++) {
      names[i] = "Card " + i;
      if (i != 7) {
        net.knows(names[i]);
      }
    }
    net.knows("First");
    net.hold = new CountDownLatch(1);
    try (Pictures pictures = net.pictures(temp)) {
      Map<String, String> keys = keys(pictures, game(names));
      String first = key(pictures, "First");
      assertEquals(0, pictures.get(first).length);
      until("the first request", () -> !net.asked.isEmpty());
      for (int twice = 0; twice < 2; twice++) {
        for (String name : names) {
          assertEquals(0, pictures.get(keys.get(name)).length, name);
        }
      }
      net.hold.countDown();
      net.hold = null;
      passing(net.time, "the last picture", () -> there(pictures, keys.get("Card 79")));
      List<Asked> api = net.api();
      assertEquals(3, api.size());
      assertEquals("https://api.scryfall.com/cards/collection", api.get(1).to().toString());
      assertEquals(List.of(names).subList(0, 75), api.get(1).names());
      assertEquals(List.of(names).subList(75, 80), api.get(2).names());
      for (String name : names) {
        if (name.equals("Card 7")) {
          assertNull(pictures.get(keys.get(name)));
        } else {
          assertArrayEquals(webp(address(name)), pictures.get(keys.get(name)), name);
        }
      }
      // Each picture once, and nothing for the card that is not known.
      List<URI> loaded = net.asked.stream().filter(a -> !a.api()).map(Asked::to).toList();
      assertEquals(80, loaded.size());
      assertEquals(80, loaded.stream().distinct().count());
    }
  }

  @Test
  void keptOnDisk() throws Exception {
    Scryfall net = new Scryfall();
    net.knows("Shock");
    try (Pictures pictures = net.pictures(temp)) {
      String key = key(pictures, "Shock");
      assertTrue(key.matches("[0-9a-f]{32}"), key);
      assertEquals(key, key(pictures, "Shock"));
      assertNotEquals(key, key(pictures, "Opt"));
      pictures.get(key);
      passing(net.time, "the picture", () -> there(pictures, key));
      // The SHA-256 of the name, and no part file.
      assertEquals(List.of(sha256("Shock") + ".webp"), files(temp));
    }
    Scryfall down = new Scryfall();
    down.knows("Shock");
    down.answers.add(0);
    try (Pictures pictures = down.pictures(temp)) {
      assertArrayEquals(webp(address("Shock")), pictures.get(key(pictures, "Shock")));
      rest();
      assertEquals(List.of(), down.asked);
      // A file that is no picture, such as an empty one, is fetched again.
      Files.write(temp.resolve("pictures").resolve(sha256("Shock") + ".webp"), new byte[0]);
      assertEquals(0, pictures.get(key(pictures, "Shock")).length);
      until("asked", () -> !down.asked.isEmpty());
      rest();
      waitsAMinute(down);
      passing(down.time, "it again", () -> there(pictures, key(pictures, "Shock")));
      assertArrayEquals(webp(address("Shock")), pictures.get(key(pictures, "Shock")));
      // A new key at each start.
      try (Pictures other = down.pictures(temp)) {
        assertNotEquals(key(pictures, "Shock"), key(other, "Shock"));
      }
    }
    // A folder that cannot be written: the picture comes from memory.
    Path blocked = Files.createDirectory(temp.resolve("blocked"));
    Files.writeString(blocked.resolve("pictures"), "not a folder");
    try (Pictures pictures = net.pictures(blocked)) {
      String key = key(pictures, "Shock");
      pictures.get(key);
      passing(net.time, "the picture", () -> there(pictures, key));
      int asked = net.asked.size();
      assertArrayEquals(webp(address("Shock")), pictures.get(key));
      rest();
      assertEquals(asked, net.asked.size());
    }
    noPartStays(net);
    writtenBeside(net);
  }

  /** The file gets its name when it is whole: nothing is written through what has the name. */
  private void writtenBeside(Scryfall net) throws Exception {
    Path folder = temp.resolve("linked");
    Path elsewhere = Files.writeString(temp.resolve("elsewhere"), "no picture");
    Path file = folder.resolve("pictures").resolve(sha256("Shock") + ".webp");
    Files.createDirectories(file.getParent());
    Files.createSymbolicLink(file, elsewhere);
    try (Pictures pictures = net.pictures(folder)) {
      String key = key(pictures, "Shock");
      pictures.get(key);
      passing(net.time, "the picture", () -> there(pictures, key));
      assertEquals("no picture", Files.readString(elsewhere));
      assertFalse(Files.isSymbolicLink(file));
    }
  }

  /** A save that fails at its last step leaves no part behind. */
  private void noPartStays(Scryfall net) throws Exception {
    Path folder = temp.resolve("taken");
    // The file's name is taken by a folder that is not empty, so the rename fails.
    Path taken = folder.resolve("pictures").resolve(sha256("Shock") + ".webp");
    Files.createDirectories(taken.resolve("inside"));
    try (Pictures pictures = net.pictures(folder)) {
      String key = key(pictures, "Shock");
      pictures.get(key);
      passing(net.time, "the picture", () -> there(pictures, key));
      assertEquals(List.of(sha256("Shock") + ".webp"), files(folder));
    }
  }

  private static String sha256(String text) throws Exception {
    return java.util.HexFormat.of()
        .formatHex(
            java.security.MessageDigest.getInstance("SHA-256")
                .digest(text.getBytes(StandardCharsets.UTF_8)));
  }

  /** Nothing is asked for 60 seconds after the last request, which failed, and then again. */
  private static void waitsAMinute(Scryfall net) throws InterruptedException {
    int asked = net.asked.size();
    net.time.millis.set(net.asked.get(asked - 1).at() + 59_999);
    rest();
    assertEquals(asked, net.asked.size(), "within the minute");
    net.time.millis.addAndGet(1);
    until("asked again", () -> net.asked.size() > asked);
  }

  @Test
  void keepsTheLimits() throws Exception {
    Scryfall net = new Scryfall();
    List.of("A", "B", "C", "D").forEach(net::knows);
    try (Pictures pictures = net.pictures(temp)) {
      Map<String, String> keys = keys(pictures, game("A", "B", "C", "D"));
      pictures.get(keys.get("A"));
      until("A", () -> there(pictures, keys.get("A")));
      // The API is asked a second after the last time, and not sooner.
      pictures.get(keys.get("B"));
      net.time.millis.addAndGet(999);
      rest();
      assertEquals(1, net.api().size());
      net.time.millis.addAndGet(1);
      until("B", () -> there(pictures, keys.get("B")));
      assertEquals(1000, net.api().get(1).at() - net.api().get(0).at());

      // After 429, a failure and a time-out: a minute without any request, then the waiting cards.
      for (int status : new int[] {429, 0, 500, 302}) {
        net.time.millis.addAndGet(1000);
        net.answers.add(status);
        String name = "Waits " + status;
        net.knows(name);
        String key = key(pictures, name);
        int asked = net.asked.size();
        pictures.get(key);
        until("asked", () -> net.asked.size() > asked);
        rest();
        String other = "Meanwhile " + status;
        net.knows(other);
        assertEquals(0, pictures.get(key(pictures, other)).length);
        assertEquals(0, pictures.get(key).length);
        waitsAMinute(net);
        passing(net.time, "both", () -> there(pictures, key) && there(pictures, key(pictures, other)));
      }

      // A picture that fails stops everything too, and then lets the others go first.
      net.time.millis.addAndGet(1000);
      net.knows("Broken");
      net.files.put(address("Broken"), new byte[] {1, 2, 3});
      net.knows("Whole");
      net.hold = new CountDownLatch(1);
      int asked = net.asked.size();
      pictures.get(key(pictures, "Broken"));
      until("asked", () -> net.asked.size() > asked);
      pictures.get(key(pictures, "Whole"));
      net.hold.countDown();
      net.hold = null;
      until("the broken picture", () -> net.asked.size() == asked + 2);
      // The failure is noted after the request, and nothing outside shows when. The minute starts
      // then, so the clock must not move before.
      rest();
      waitsAMinute(net);
      passing(net.time, "the other", () -> there(pictures, key(pictures, "Whole")));
    }

    // After 401 and 403 nothing is asked, and one line says so.
    for (int status : new int[] {401, 403}) {
      Scryfall refused = new Scryfall();
      refused.knows("A");
      refused.knows("B");
      refused.answers.add(status);
      PrintStream err = System.err;
      ByteArrayOutputStream said = new ByteArrayOutputStream();
      try (Pictures pictures = refused.pictures(temp.resolve("refused" + status))) {
        System.setErr(new PrintStream(said, true, StandardCharsets.UTF_8));
        String a = key(pictures, "A");
        pictures.get(a);
        until("refused", () -> pictures.get(a) == null);
        refused.time.millis.addAndGet(3_600_000);
        assertNull(pictures.get(key(pictures, "B")));
        rest();
        assertEquals(1, refused.asked.size());
      } finally {
        System.setErr(err);
      }
      assertEquals(
          "Scryfall refused (" + status + "). No more card pictures until the next start.\n",
          said.toString(StandardCharsets.UTF_8));
    }

    // close() in the middle of a request ends it, and nothing is asked after.
    Scryfall slow = new Scryfall();
    slow.knows("A");
    slow.hold = new CountDownLatch(1);
    Pictures pictures = slow.pictures(temp.resolve("slow"));
    String a = key(pictures, "A");
    pictures.get(a);
    until("asked", () -> !slow.asked.isEmpty());
    long before = System.nanoTime();
    pictures.close();
    assertTrue(System.nanoTime() - before < 1_000_000_000L);
    assertNull(pictures.get(a));
    assertFalse(
        Thread.getAllStackTraces().keySet().stream()
            .anyMatch(
                t ->
                    t.getName().equals("pictures")
                        && Stream.of(t.getStackTrace())
                            .anyMatch(s -> s.getClassName().endsWith("Scryfall"))));
    assertEquals(1, slow.asked.size());
  }

  @Test
  void noPicture() throws Exception {
    Scryfall net = new Scryfall();
    net.knows("Missing").put("image_status", "missing");
    net.knows("Placeholder").put("image_status", "placeholder");
    ObjectNode png = net.knows("No grid");
    png.putObject("image_uris").put("png", "https://cards.scryfall.io/png/x.png");
    net.knows("Low").put("image_status", "lowres");
    net.knows("Last");
    String[] without = {"Unknown", "Missing", "Placeholder", "No grid"};
    try (Pictures pictures = net.pictures(temp)) {
      Map<String, String> keys =
          keys(pictures, game("Unknown", "Missing", "Placeholder", "No grid", "Low", "Last", ""));
      net.hold = new CountDownLatch(1);
      pictures.get(keys.get("Unknown"));
      until("asked", () -> !net.asked.isEmpty());
      for (String name : keys.keySet()) {
        if (!name.isEmpty()) {
          pictures.get(keys.get(name));
        }
      }
      // A face-down card has no name, so nothing is asked for it.
      assertNull(pictures.get(keys.get("")));
      net.hold.countDown();
      net.hold = null;
      // Both at once: either of the two may be fetched first.
      passing(
          net.time,
          "both pictures",
          () -> there(pictures, keys.get("Low")) && there(pictures, keys.get("Last")));
      int asked = net.asked.size();
      for (String name : without) {
        assertNull(pictures.get(keys.get(name)), name);
      }
      net.time.millis.addAndGet(120_000);
      rest();
      assertEquals(asked, net.asked.size());
      // The two pictures and the two lookups.
      assertEquals(4, asked);
      assertNull(pictures.get("0".repeat(32)));
    }
  }

  @Test
  void onlyPicturesOfScryfall() throws Exception {
    Scryfall net = new Scryfall();
    List<String> elsewhere =
        List.of(
            "http://cards.scryfall.io/a.webp",
            "https://example.com/a.webp",
            "https://cards.scryfall.io.example.com/a.webp",
            "https://evilscryfall.io/a.webp",
            "https://scryfall.com/a.webp",
            "file:///etc/hosts",
            "/a.webp",
            "https://[",
            "");
    List<String> names = new ArrayList<>();
    for (String to : elsewhere) {
      String name = "Card " + names.size();
      names.add(name);
      net.knows(name).putObject("image_uris").put("grid", to);
    }
    try (Pictures pictures = net.pictures(temp)) {
      Map<String, String> keys = keys(pictures, game(names.toArray(String[]::new)));
      keys.values().forEach(pictures::get);
      passing(net.time, "all", () -> keys.values().stream().allMatch(k -> pictures.get(k) == null));
      assertTrue(net.asked.stream().allMatch(Asked::api), net.asked.toString());
    }

    // Too large, and not WebP: nothing is saved, and it is tried again after a minute.
    byte[] large = new byte[5_000_001];
    System.arraycopy(webp(""), 0, large, 0, webp("").length);
    int at = 0;
    for (byte[] bad :
        List.of(large, "<html>".getBytes(), "RIFF....WAVEfmt ".getBytes(), new byte[0])) {
      Scryfall other = new Scryfall();
      other.knows("A");
      other.files.put(address("A"), bad);
      Path folder = temp.resolve("bad" + at++);
      try (Pictures pictures = other.pictures(folder)) {
        String key = key(pictures, "A");
        pictures.get(key);
        until("loaded", () -> other.asked.size() == 2);
        rest();
        assertEquals(0, pictures.get(key).length);
        assertFalse(Files.exists(folder.resolve("pictures")));
        other.files.clear();
        waitsAMinute(other);
        passing(other.time, "the picture", () -> there(pictures, key));
        assertEquals(1, files(folder).size());
      }
    }
  }

  @Test
  void headers() throws Exception {
    // What the app itself waits: a second between two questions, and 10 seconds for an answer.
    assertEquals(1000, Pictures.PAUSE);
    assertEquals(Duration.ofSeconds(10), Pictures.LIMIT);
    List<String> seen = new CopyOnWriteArrayList<>();
    CountDownLatch never = new CountDownLatch(1);
    // It stands in as a proxy, so that no request leaves this computer.
    HttpServer server =
        HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
    server.createContext(
        "/",
        exchange -> {
          var headers = exchange.getRequestHeaders();
          seen.add(
              String.join(
                  " ",
                  exchange.getRequestMethod(),
                  exchange.getRequestURI().toString(),
                  String.valueOf(headers.get("User-Agent")),
                  String.valueOf(headers.get("Accept")),
                  String.valueOf(headers.get("Content-Type")),
                  // Over plain http, a client that would take HTTP/2 asks for h2c.
                  String.valueOf(headers.get("Upgrade")),
                  new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8)));
          String path = exchange.getRequestURI().getPath();
          if (path.startsWith("/refused/")) {
            // The status, and then a body that is too large or never ends.
            exchange.sendResponseHeaders(Integer.parseInt(path.split("/")[2]), 0);
            try {
              if (path.endsWith("/large")) {
                exchange.getResponseBody().write(new byte[5_000_001]);
              } else {
                exchange.getResponseBody().write(1);
                exchange.getResponseBody().flush();
                never.await();
              }
            } catch (IOException e) {
              // Given up by the client.
            } catch (InterruptedException e) {
              Thread.currentThread().interrupt();
            }
          } else if (path.equals("/moved")) {
            exchange.getResponseHeaders().set("Location", "http://cards.invalid.scryfall.io/next");
            exchange.sendResponseHeaders(302, -1);
          } else if (path.equals("/large")) {
            exchange.sendResponseHeaders(200, 0);
            try (var body = exchange.getResponseBody()) {
              body.write(new byte[5_000_001]);
            } catch (IOException e) {
              // Given up by the client.
            }
          } else if (path.equals("/slow")) {
            exchange.sendResponseHeaders(200, 0);
            exchange.getResponseBody().write(1);
            exchange.getResponseBody().flush();
            try {
              never.await();
            } catch (InterruptedException e) {
              Thread.currentThread().interrupt();
            }
          } else {
            exchange.sendResponseHeaders(200, 2);
            exchange.getResponseBody().write(new byte[] {'o', 'k'});
          }
          exchange.close();
        });
    server.setExecutor(java.util.concurrent.Executors.newCachedThreadPool());
    server.start();
    try {
      HttpClient.Builder builder =
          HttpClient.newBuilder()
              .proxy(ProxySelector.of((InetSocketAddress) server.getAddress()));
      Pictures.Net net = Pictures.net(builder, Duration.ofSeconds(1));
      String api = "http://api.invalid/cards/";
      String image = "http://cards.invalid.scryfall.io/";
      assertEquals("ok", new String(net.send(URI.create(api + "search?q=x"), null).body()));
      net.send(URI.create(api + "collection"), "{\"a\":1}");
      net.send(URI.create(image + "a.webp"), null);
      assertEquals(302, net.send(URI.create(image + "moved"), null).status());
      // The app's own client, asking the server itself: a proxy would hide an offer of HTTP/2.
      Pictures.Net direct = Pictures.net(HttpClient.newBuilder(), Duration.ofSeconds(1));
      String here = "http://127.0.0.1:" + server.getAddress().getPort() + "/direct";
      direct.send(URI.create(here), null);
      assertTrue(seen.removeLast().startsWith("GET /direct [MagicTable/1.0] [application/json] null null "));
      String agent = " [MagicTable/1.0] ";
      assertEquals(
          List.of(
              "GET " + api + "search?q=x" + agent + "[application/json] null null ",
              "POST " + api + "collection" + agent + "[application/json] [application/json] null {\"a\":1}",
              "GET " + image + "a.webp" + agent + "[image/webp] null null ",
              "GET " + image + "moved" + agent + "[image/webp] null null "),
          seen);
      // A refusal counts by its status, whatever its body does.
      for (int status : new int[] {401, 403, 429}) {
        for (String body : List.of("large", "slow")) {
          URI to = URI.create(image + "refused/" + status + "/" + body);
          assertEquals(status, net.send(to, null).status(), body);
        }
      }
      assertThrows(IOException.class, () -> net.send(URI.create(image + "large"), null));
      long before = System.nanoTime();
      assertThrows(IOException.class, () -> net.send(URI.create(image + "slow"), null));
      long taken = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - before);
      assertTrue(taken >= 900 && taken < 5000, "ms: " + taken);
    } finally {
      never.countDown();
      server.stop(0);
    }
  }

  @Test
  void faces() throws Exception {
    Scryfall net = new Scryfall();
    ObjectNode turns = Games.JSON.createObjectNode().put("name", "Front // Back");
    turns.put("image_status", "highres_scan");
    ArrayNode sides = turns.putArray("card_faces");
    for (String side : List.of("Front", "Back")) {
      sides.addObject().put("name", side).putObject("image_uris").put("grid", address(side));
    }
    ObjectNode split = card("Fire // Ice");
    split.putArray("card_faces").add(named("Fire")).add(named("Ice"));
    // A card with a face of this name, and the card of this name: the card counts.
    ObjectNode two = card("Shock // Awe");
    two.putArray("card_faces").add(named("Shock")).add(named("Awe"));
    ObjectNode shock = card("Shock");
    net.cards.put("back", turns);
    net.cards.put("Front", turns);
    net.cards.put("Ice", split);
    net.cards.put("Fire // Ice", split);
    net.cards.put("Shock", shock);
    net.cards.put("Awe", two);
    // Asked in this order, the answer has them the other way round.
    String[] names = {"back", "Front", "Ice", "Fire // Ice", "Shock", "Awe"};
    try (Pictures pictures = net.pictures(temp)) {
      Map<String, String> keys = keys(pictures, game(names));
      net.hold = new CountDownLatch(1);
      pictures.get(keys.get("back"));
      until("asked", () -> !net.asked.isEmpty());
      for (String name : names) {
        pictures.get(keys.get(name));
      }
      net.hold.countDown();
      net.hold = null;
      passing(net.time, "all", () -> keys.values().stream().allMatch(k -> there(pictures, k)));
      Map<String, String> want =
          Map.of(
              "back", "Back",
              "Front", "Front",
              "Ice", "Fire // Ice",
              "Fire // Ice", "Fire // Ice",
              "Shock", "Shock",
              "Awe", "Shock // Awe");
      want.forEach(
          (name, of) -> assertArrayEquals(webp(address(of)), pictures.get(keys.get(name)), name));
    }
  }

  private static ObjectNode named(String name) {
    return Games.JSON.createObjectNode().put("name", name);
  }

  /** A token of Scryfall, with a picture at `art`. */
  private static ObjectNode token(
      String name, String art, String color, String types, String text, int size) {
    ObjectNode token = card(name);
    token.putObject("image_uris").put("grid", address(art));
    ArrayNode colors = token.putArray("colors");
    color.chars().forEach(c -> colors.add("" + (char) c));
    token.put("type_line", "Token " + types).put("oracle_text", text);
    token.put("power", "" + size).put("toughness", "" + size);
    return token;
  }

  private static ObjectNode list(ObjectNode... cards) {
    ObjectNode list = Games.JSON.createObjectNode().put("has_more", false);
    ArrayNode data = list.putArray("data");
    for (ObjectNode card : cards) {
      data.add(card);
    }
    return list;
  }

  private static ObjectNode tokens(String name, String col, String type, String text) {
    ObjectNode game = Games.JSON.createObjectNode();
    game.putObject("cards")
        .putObject(name)
        .put("col", col)
        .put("type", type)
        .put("text", text)
        .put("cost", "");
    return game;
  }

  private static String search(String name) {
    return "!\"" + name + "\" is:token";
  }

  /** The picture that the token of this game gets, or null. */
  private static byte[] picture(Scryfall net, Pictures pictures, ObjectNode game)
      throws InterruptedException {
    pictures.name(game);
    String key = game.get("pictures").properties().iterator().next().getValue().asString();
    pictures.get(key);
    // Read once: the answer changes while the other thread works.
    byte[][] got = new byte[1][];
    passing(
        net.time,
        "an answer",
        () -> {
          got[0] = pictures.get(key);
          return got[0] == null || got[0].length > 0;
        });
    return got[0];
  }

  @Test
  void tokens() throws Exception {
    Scryfall net = new Scryfall();
    String goblin = "Creature — Goblin";
    ObjectNode haste = token("Goblin", "haste", "R", goblin, "Haste", 1);
    net.searches.put(
        search("Goblin"),
        list(
            token("Goblin", "white", "W", goblin, "", 1),
            token("Goblin", "artifact", "R", "Artifact Creature — Goblin", "", 1),
            haste,
            token("Goblin Shaman", "shaman", "R", goblin, "", 1),
            token("Goblin", "plain", "R", goblin, "", 1),
            token("Goblin", "reprint", "R", goblin, "", 1)));
    // Fitting ones of different sizes: the app does not know which it is.
    net.searches.put(
        search("Elemental"),
        list(
            token("Elemental", "small", "R", "Creature — Elemental", "", 1),
            token("Elemental", "large", "R", "Creature — Elemental", "", 4)));
    ObjectNode more = list(token("Cat", "cat", "W", "Creature — Cat", "", 1));
    net.searches.put(search("Cat"), more.put("has_more", true));
    // Two faces, each with its own colors, types and text.
    ObjectNode pair = Games.JSON.createObjectNode().put("name", "Soldier // Bird");
    pair.put("image_status", "highres_scan");
    ArrayNode sides = pair.putArray("card_faces");
    sides.add(token("Soldier", "soldier", "W", "Creature — Soldier", "", 1));
    sides.add(
        token(
            "Bird",
            "bird",
            "U",
            "Creature — Bird",
            "Flying (This creature can't be blocked.)\nThis token can block.",
            1));
    net.searches.put(search("Bird"), list(pair));
    net.searches.put(
        search("Treasure"),
        list(
            token("Treasure", "gold", "", "Artifact — Treasure", "{T}: Add one mana.", 0)
                .put("image_status", "missing"),
            token("Treasure", "gold2", "", "Artifact — Treasure", "{T}: Add one mana.", 0)));
    try (Pictures pictures = net.pictures(temp)) {
      ObjectNode plain = tokens("Goblin Token", "R", "Creature - Goblin", "");
      assertArrayEquals(webp(address("plain")), picture(net, pictures, plain));
      assertEquals(
          "https://api.scryfall.com/cards/search?include_extras=true&q=%21%22Goblin%22+is%3Atoken",
          net.asked.get(0).to().toString());
      ObjectNode fast = tokens("Goblin Token", "R", "Creature - Goblin", "Haste");
      assertArrayEquals(webp(address("haste")), picture(net, pictures, fast));
      assertEquals(2, files(temp).size());
      assertNotEquals(plain.get("pictures"), fast.get("pictures"));
      assertNull(picture(net, pictures, tokens("Goblin Token", "G", "Creature - Goblin", "")));
      assertNull(picture(net, pictures, tokens("Elemental Token", "R", "Creature - Elemental", "")));
      assertNull(picture(net, pictures, tokens("Cat Token", "W", "Creature - Cat", "")));
      // Reminder text does not count, and Forge writes a new line as two characters.
      String forge = "Flying\\nThis token can block. (Reach is not needed.)";
      assertArrayEquals(
          webp(address("bird")),
          picture(net, pictures, tokens("Bird Token", "U", "Creature - Bird", forge)));
      assertArrayEquals(
          webp(address("gold2")),
          picture(
              net, pictures, tokens("Treasure Token", "C", "Artifact - Treasure", "{T}: Add one mana.")));
      // No token of the name is Scryfall's 404: no picture, and no minute of silence.
      int asked = net.asked.size();
      assertNull(picture(net, pictures, tokens("Nothing Token", "R", "Creature - Nothing", "")));
      assertNull(picture(net, pictures, tokens("Nothing Token", "R", "Creature - Nothing", "")));
      assertEquals(asked + 1, net.asked.size());
      net.knows("Shock");
      String shock = key(pictures, "Shock");
      pictures.get(shock);
      net.time.millis.addAndGet(1000);
      until("a card", () -> there(pictures, shock));
    }
  }

  // Spec 074: a game with a friend.

  private static final long TWO_MINUTES = 120_000;

  /** The names that a friend is given a picture for, with their keys, or null for none yet. */
  private static Map<String, String> friend(Pictures pictures, String... cards) {
    ObjectNode answer = game(cards);
    pictures.nameForFriend(answer);
    if (!answer.has("pictures")) {
      return null;
    }
    Map<String, String> keys = new HashMap<>();
    answer.get("pictures").properties().forEach(p -> keys.put(p.getKey(), p.getValue().asString()));
    return keys;
  }

  /** What was asked for, in words: the names of a lookup, or the last part of an address. */
  private static List<String> log(Scryfall net) {
    return net.asked.stream()
        .map(
            a ->
                a.json() != null
                    ? "look up " + String.join(",", a.names())
                    : a.to().getPath().substring(a.to().getPath().lastIndexOf('/') + 1))
        .toList();
  }

  private static Set<String> names(String... names) {
    return new LinkedHashSet<>(List.of(names));
  }

  private static void save(Path folder, String name) throws Exception {
    Files.createDirectories(folder.resolve("pictures"));
    Files.write(folder.resolve("pictures").resolve(sha256(name) + ".webp"), webp(address(name)));
  }

  // AC-2
  @Test
  void fetchesBothDecksForAFriend() throws Exception {
    Scryfall net = new Scryfall();
    List.of("Ant", "Bat", "Cat", "Dog", "Eel", "Saved").forEach(net::knows);
    save(temp, "Saved");
    net.hold = new CountDownLatch(1);
    try (Pictures pictures = net.pictures(temp)) {
      // A page has asked for two of them before, so they are in line already.
      pictures.get(key(pictures, "Eel"));
      until("the page's request", () -> !net.asked.isEmpty());
      pictures.get(key(pictures, "Bat"));
      pictures.prepare(names("Eel", "Saved", "Cat", "Nothing", "Ant", "Dog", "Bat"));
      net.hold.countDown();
      net.hold = null;
      passing(net.time, "every picture", () -> net.asked.size() == 7);
      rest();
      // All at once and by name, with the one that was looked up already. None that is saved.
      assertEquals(
          List.of(
              "look up Eel",
              "look up Ant,Bat,Cat,Dog,Nothing",
              "Ant.webp",
              "Bat.webp",
              "Cat.webp",
              "Dog.webp",
              "Eel.webp"),
          log(net));
      // What is saved, or known to have no picture, is not asked for in the next game.
      pictures.prepare(names("Ant", "Nothing", "Saved"));
      net.time.millis.addAndGet(1000);
      rest();
      assertEquals(7, net.asked.size());
      assertEquals(Set.of("Ant", "Saved"), friend(pictures, "Ant", "Nothing", "Saved").keySet());
    }
  }

  // As a deck may write them, and as Forge calls them in /game.
  private static final String[] WRITTEN = {
    "lightning strike", "Seance", "Juzam Djinn", "Fire", "qeda front"
  };
  private static final String[] FORGE = {
    "Lightning Strike", "Séance", "Juzám Djinn", "Fire // Ice", "Qéda Front"
  };

  private static Scryfall spelled() {
    Scryfall net = new Scryfall();
    List.of("Lightning Strike", "Séance", "Juzám Djinn").forEach(net::knows);
    faces(net.knows("Fire // Ice").put("layout", "split"), "Fire", "Ice");
    ObjectNode turns = net.knows("Qéda Front // Qéda Back");
    turns.put("layout", "transform").remove("image_uris");
    ArrayNode sides = faces(turns, "Qéda Front", "Qéda Back");
    for (JsonNode side : sides) {
      ((ObjectNode) side)
          .putObject("image_uris")
          .put("grid", address(side.path("name").asString()));
    }
    return net;
  }

  private static ArrayNode faces(ObjectNode card, String... names) {
    ArrayNode faces = card.putArray("card_faces");
    for (String name : names) {
      faces.addObject().put("name", name);
    }
    return faces;
  }

  /** The owner's answer in a game with a friend. */
  private static ObjectNode withFriend(String... names) {
    ObjectNode game = game(names);
    game.putArray("pilots").add("you").add("a friend");
    return game;
  }

  private static Map<String, String> filesOf(String... names) throws Exception {
    Map<String, String> files = new HashMap<>();
    for (String name : names) {
      files.put(sha256(name) + ".webp", name);
    }
    return files;
  }

  // AC-3, AC-4: a card that the deck writes another way than Forge is one card with it.
  private void writtenAnotherWay() throws Exception {
    for (boolean owner : new boolean[] {false, true}) {
      Path folder = temp.resolve("spelled" + owner);
      Scryfall net = spelled();
      net.hold = new CountDownLatch(1);
      try (Pictures pictures = net.pictures(folder)) {
        pictures.prepare(names(WRITTEN));
        until("asked", () -> !net.asked.isEmpty());
        Map<String, String> mine = keys(pictures, withFriend(FORGE));
        if (owner) {
          mine.values().forEach(k -> assertEquals(0, pictures.get(k).length));
        }
        assertNull(friend(pictures, FORGE));
        net.hold.countDown();
        net.hold = null;
        passing(net.time, "ready", () -> friend(pictures, FORGE) != null);
        Map<String, String> theirs = friend(pictures, FORGE);
        assertEquals(Set.of(FORGE), theirs.keySet());
        assertEquals(mine, theirs);
        assertEquals(mine, keys(pictures, withFriend(FORGE)));
        for (String name : FORGE) {
          assertTrue(pictures.getForFriend(theirs.get(name)).length > 0, name);
          if (owner) {
            assertTrue(there(pictures, mine.get(name)), name);
          }
        }
        net.time.millis.addAndGet(1000);
        rest();
        // One lookup by the names as written, one picture each, one file each.
        assertEquals(6, net.asked.size(), log(net).toString());
        assertEquals(
            List.of("Fire", "Juzam Djinn", "Seance", "lightning strike", "qeda front"),
            net.asked.get(0).names());
        assertEquals(filesOf(FORGE).keySet(), Set.copyOf(files(folder)));
      }
    }
    // Saved under Forge's name before: nothing is downloaded again, for either.
    Path folder = temp.resolve("before");
    save(folder, "Séance");
    save(folder, "Fire // Ice");
    Scryfall net = spelled();
    net.hold = new CountDownLatch(1);
    try (Pictures pictures = net.pictures(folder)) {
      pictures.prepare(names("Seance", "Fire"));
      // The owner has theirs at once, also while Scryfall has not answered.
      Map<String, String> mine = keys(pictures, withFriend("Séance", "Fire // Ice"));
      assertTrue(there(pictures, mine.get("Séance")));
      assertTrue(there(pictures, mine.get("Fire // Ice")));
      net.hold.countDown();
      net.hold = null;
      passing(net.time, "ready", () -> friend(pictures, "Séance") != null);
      assertEquals(
          Set.of("Séance", "Fire // Ice"), friend(pictures, "Séance", "Fire // Ice").keySet());
      rest();
      assertEquals(List.of("look up Fire,Seance"), log(net));
    }
    // Should Scryfall not know a name as written, the owner still has the card by Forge's name.
    Scryfall strict = spelled();
    strict.exact = true;
    try (Pictures pictures = strict.pictures(temp.resolve("strict"))) {
      pictures.prepare(names("Seance"));
      passing(strict.time, "ready", () -> friend(pictures, "Séance") != null);
      String mine = keys(pictures, withFriend("Séance")).get("Séance");
      passing(strict.time, "the owner's", () -> there(pictures, mine));
      assertEquals(Set.of(), friend(pictures, "Séance").keySet());
    }
    // Both decks, each its own way: still one card. And without a friend a name is only itself.
    Scryfall two = spelled();
    two.hold = new CountDownLatch(1);
    try (Pictures pictures = two.pictures(temp.resolve("two"))) {
      pictures.prepare(names("Lightning Strike", "lightning strike", "Seance"));
      until("asked", () -> !two.asked.isEmpty());
      assertEquals(List.of("Lightning Strike", "Seance"), two.asked.get(0).names());
      String theirs = keys(pictures, withFriend("Séance")).get("Séance");
      assertNotEquals(theirs, keys(pictures, game("Séance")).get("Séance"));
      two.hold.countDown();
    }
  }

  // AC-3
  @Test
  void aFriendGetsThemAllAtOnce() throws Exception {
    Scryfall net = new Scryfall();
    List.of("Ant", "Bat", "Cat").forEach(net::knows);
    // A card that is in neither deck, saved from an earlier game.
    save(temp, "Other");
    net.stuck = "Cat.webp";
    String[] cards = {"Ant", "Bat", "Cat", "Nothing", "Other", "Goblin Token"};
    try (Pictures pictures = net.pictures(temp)) {
      // Without a game with a friend there is nothing for one.
      assertNull(friend(pictures, cards));
      pictures.prepare(names("Ant", "Bat", "Cat", "Nothing", "Unseen"));
      passing(net.time, "the last request", () -> log(net).contains("Cat.webp"));
      // Ant and Bat are here, and a friend is told nothing yet, not even of a token.
      assertNull(friend(pictures, cards));
      assertNull(pictures.getForFriend(key(pictures, "Ant")));
      net.release.countDown();
      until("all of them", () -> friend(pictures, cards) != null);
      Map<String, String> keys = friend(pictures, cards);
      assertEquals(Set.of("Ant", "Bat", "Cat", "Goblin Token"), keys.keySet());
      assertEquals(key(pictures, "Ant"), keys.get("Ant"));
      assertArrayEquals(webp(address("Ant")), pictures.getForFriend(keys.get("Ant")));
      assertEquals(Set.of("Bat"), friend(pictures, "Bat", "Other").keySet());
    }
    writtenAnotherWay();
    // After a refusal nothing more is asked, so they are ready at once with what is saved.
    Scryfall refused = new Scryfall();
    refused.answers.add(403);
    PrintStream err = System.err;
    System.setErr(new PrintStream(new ByteArrayOutputStream()));
    try (Pictures pictures = refused.pictures(temp)) {
      pictures.prepare(names("Other", "Zed"));
      until("ready", () -> friend(pictures, "Other", "Zed") != null);
      assertEquals(Set.of("Other"), friend(pictures, "Other", "Zed").keySet());
      pictures.prepare(names("Other", "Zed"));
      assertEquals(Set.of("Other"), friend(pictures, "Other", "Zed").keySet());
    } finally {
      System.setErr(err);
    }
  }

  // AC-4
  @Test
  void whatTheOwnerFetchesTellsAFriendNothing() throws Exception {
    List<List<String>> asked = new ArrayList<>();
    String[] cards = {"Ant", "Bat", "Cat", "Hand", "Goblin Token"};
    for (boolean owner : new boolean[] {false, true}) {
      Path folder = temp.resolve("" + owner);
      Scryfall net = new Scryfall();
      List.of("Ant", "Bat", "Cat", "Hand").forEach(net::knows);
      net.broken = "Cat.webp";
      try (Pictures pictures = net.pictures(folder)) {
        long start = net.time.millis();
        pictures.prepare(names("Cat", "Bat", "Ant"));
        Map<String, String> mine = keys(pictures, game(cards));
        Runnable ask = () -> mine.values().forEach(k -> pictures.get(k));
        until("the first try", () -> net.asked.size() == 4);
        rest(); // Until the failure is counted, and the minute runs.
        if (owner) {
          ask.run();
        }
        // Again a minute later, and again it fails.
        net.time.millis.set(start + 60_000);
        until("the second try", () -> net.asked.size() == 5);
        if (owner) {
          ask.run();
        }
        rest();
        net.time.millis.set(start + TWO_MINUTES - 1);
        rest();
        assertNull(friend(pictures, cards));
        // Nothing but the decks' cards, whatever the owner's page has asked for.
        asked.add(log(net));
        net.broken = null;
        net.time.millis.set(start + TWO_MINUTES);
        passing(net.time, "Cat, late", () -> there(pictures, mine.get("Cat")));
        passing(net.time, "the owner's", () -> !owner || there(pictures, mine.get("Hand")));
        Map<String, String> theirs = friend(pictures, cards);
        assertEquals(Set.of("Ant", "Bat", "Goblin Token"), theirs.keySet());
        assertNull(pictures.getForFriend(mine.get("Cat")));
        assertNull(pictures.getForFriend(mine.get("Hand")));
      }
    }
    assertEquals(
        List.of("look up Ant,Bat,Cat", "Ant.webp", "Bat.webp", "Cat.webp", "Cat.webp"),
        asked.get(0));
    assertEquals(asked.get(0), asked.get(1));
    // What the owner's page asks for meanwhile does not join the decks' line: here it never comes.
    Scryfall other = new Scryfall();
    List.of("Ant", "Bat", "Hand").forEach(other::knows);
    other.hold = new CountDownLatch(1);
    other.stuck = "Hand.webp";
    try (Pictures pictures = other.pictures(temp.resolve("other"))) {
      pictures.prepare(names("Ant", "Bat"));
      until("asked", () -> !other.asked.isEmpty());
      pictures.get(key(pictures, "Hand"));
      other.hold.countDown();
      other.hold = null;
      until("ready", () -> friend(pictures, "Ant", "Bat") != null);
      assertEquals(List.of("look up Ant,Bat", "Ant.webp", "Bat.webp"), log(other));
      other.release.countDown();
    }
    // A picture that comes after the 2 minutes is not in, also when nobody has looked meanwhile.
    Scryfall slow = new Scryfall();
    List.of("Ant", "Cat").forEach(slow::knows);
    slow.stuck = "Cat.webp";
    try (Pictures pictures = slow.pictures(temp.resolve("slow"))) {
      pictures.prepare(names("Ant", "Cat"));
      until("asked", () -> log(slow).contains("Cat.webp"));
      slow.time.millis.addAndGet(TWO_MINUTES);
      slow.release.countDown();
      String cat = key(pictures, "Cat");
      // By the file, so that nothing of the class is called before the picture is saved.
      Path file = temp.resolve("slow").resolve("pictures").resolve(sha256("Cat") + ".webp");
      until("saved", () -> Files.exists(file));
      assertTrue(there(pictures, cat));
      assertEquals(Set.of("Ant"), friend(pictures, "Ant", "Cat").keySet());
    }
    // And the 2 minutes end also while a request is on its way.
    aCardOfNeitherDeckWaits();
    Scryfall hung = new Scryfall();
    hung.knows("Ant");
    hung.stuck = "/cards/collection";
    save(temp.resolve("hung"), "Bat");
    try (Pictures pictures = hung.pictures(temp.resolve("hung"))) {
      pictures.prepare(names("Ant", "Bat"));
      until("asked", () -> !hung.asked.isEmpty());
      hung.time.millis.addAndGet(TWO_MINUTES - 1);
      assertNull(friend(pictures, "Ant", "Bat"));
      hung.time.millis.addAndGet(1);
      assertEquals(Set.of("Bat"), friend(pictures, "Ant", "Bat").keySet());
      hung.release.countDown();
    }
  }

  // AC-4: a card of neither deck waits until the game is over, whoever has it.
  private void aCardOfNeitherDeckWaits() throws Exception {
    List<List<String>> asked = new ArrayList<>();
    for (boolean owner : new boolean[] {false, true}) {
      Path folder = temp.resolve("made" + owner);
      Scryfall net = new Scryfall();
      List.of("Ant", "Made", "Old").forEach(net::knows);
      save(folder, "Kept");
      net.broken = "Made.webp";
      net.hold = new CountDownLatch(1);
      try (Pictures pictures = net.pictures(folder)) {
        // The owner's page asked before the game, and that request is still waiting.
        pictures.get(key(pictures, "Ant"));
        until("asked", () -> !net.asked.isEmpty());
        pictures.get(key(pictures, "Old"));
        pictures.prepare(names("Ant"));
        net.hold.countDown();
        net.hold = null;
        passing(net.time, "ready", () -> friend(pictures) != null);
        net.time.millis.addAndGet(1000);
        Map<String, String> mine = keys(pictures, game("Kept", "Made"));
        // In the owner's hand only, then in the friend's answer too, then on the battlefield.
        for (String[] theirs : new String[][] {{}, {"Made"}, {"Made", "Goblin Token"}}) {
          friend(pictures, theirs);
          if (owner) {
            // Name and text: on its way, and never said to be missing.
            assertEquals(0, pictures.get(mine.get("Made"), true).length);
            assertTrue(pictures.get(mine.get("Kept"), true).length > 0);
            rest();
          }
        }
        String token = friend(pictures, "Goblin Token").get("Goblin Token");
        assertEquals(0, pictures.getForFriend(token).length);
        passing(net.time, "the token", () -> log(net).contains("search"));
        rest();
        asked.add(log(net));
        if (owner) {
          net.broken = null;
          passing(net.time, "after", () -> pictures.get(mine.get("Made"), false).length > 0);
        }
      }
    }
    assertEquals(List.of("look up Ant", "Ant.webp", "search"), asked.get(0));
    assertEquals(asked.get(0), asked.get(1));
    // A token and a card of a deck are fetched as ever.
    Scryfall as = new Scryfall();
    as.knows("Ant");
    try (Pictures pictures = as.pictures(temp.resolve("as"))) {
      pictures.prepare(names("Ant"));
      passing(as.time, "ready", () -> friend(pictures) != null);
      Files.delete(temp.resolve("as").resolve("pictures").resolve(sha256("Ant") + ".webp"));
      pictures.get(key(pictures, "Ant"), true);
      passing(as.time, "Ant again", () -> log(as).size() == 4);
      pictures.get(keys(pictures, game("Goblin Token")).get("Goblin Token"), true);
      passing(as.time, "the token", () -> log(as).contains("search"));
    }
    // Without a friend nothing is held back.
    Scryfall alone = new Scryfall();
    alone.knows("Made");
    try (Pictures pictures = alone.pictures(temp.resolve("alone"))) {
      String made = key(pictures, "Made");
      passing(alone.time, "alone", () -> pictures.get(made).length > 0);
    }
  }

  // AC-5
  @Test
  void onlyDecksAndTokensForAFriend() throws Exception {
    Scryfall net = new Scryfall();
    List.of("Ant", "Bat", "Back").forEach(net::knows);
    String[] cards = {"Ant", "Back", "Bat", "Goblin Token"};
    try (Pictures pictures = net.pictures(temp)) {
      Map<String, String> mine = keys(pictures, game("Ant", "Bat", "Back", "Goblin Token"));
      pictures.prepare(names("Ant", "Bat"));
      passing(net.time, "ready", () -> friend(pictures) != null);
      Map<String, String> theirs = friend(pictures, cards);
      assertEquals(Set.of("Ant", "Bat", "Goblin Token"), theirs.keySet());
      net.time.millis.addAndGet(1000);
      int asked = net.asked.size();
      // The back of a card, one that the friend has not seen, and what is no key.
      friend(pictures, "Ant");
      String unseen = key(pictures, "Unseen");
      for (String key : List.of(mine.get("Back"), unseen, "0".repeat(32), "Back")) {
        assertNull(pictures.getForFriend(key), key);
      }
      rest();
      assertEquals(asked, net.asked.size());
      // A card of a deck whose file has gone is not fetched again for a friend.
      Files.delete(temp.resolve("pictures").resolve(sha256("Ant") + ".webp"));
      assertNull(pictures.getForFriend(theirs.get("Ant")));
      rest();
      assertEquals(asked, net.asked.size());
      // A token is fetched when a friend asks for it.
      assertEquals(0, pictures.getForFriend(theirs.get("Goblin Token")).length);
      until("the token", () -> net.asked.size() == asked + 1);
      assertEquals("search", log(net).get(asked));
      // The next game starts over: nothing that was told before is there.
      net.hold = new CountDownLatch(1);
      pictures.prepare(names("Cat"));
      assertNull(pictures.getForFriend(theirs.get("Bat")));
      assertNull(pictures.getForFriend(theirs.get("Goblin Token")));
      assertNull(friend(pictures, cards));
      net.hold.countDown();
    }
  }

  @Test
  void aNewGameEndsTheOneBefore() throws Exception {
    Scryfall net = new Scryfall();
    List.of("Ant", "Bat", "Cat", "Dog").forEach(net::knows);
    net.hold = new CountDownLatch(1);
    try (Pictures pictures = net.pictures(temp)) {
      pictures.prepare(names("Ant", "Bat", "Cat"));
      until("asked", () -> !net.asked.isEmpty());
      pictures.get(key(pictures, "Bat"));
      pictures.prepare(names("Dog"));
      // The request of the old game fails, and brings none of its cards back into line.
      net.answers.add(0);
      net.hold.countDown();
      net.hold = null;
      passing(net.time, "Dog", () -> log(net).contains("Dog.webp"));
      // Bat is of no deck now, and may be in a hand: it has left the line until a page asks again.
      net.time.millis.addAndGet(1000);
      rest();
      assertEquals(List.of("look up Ant,Bat,Cat", "look up Dog", "Dog.webp"), log(net));
      pictures.get(key(pictures, "Bat"));
      passing(net.time, "Bat", () -> log(net).contains("Bat.webp"));
      rest();
      assertEquals(
          List.of("look up Ant,Bat,Cat", "look up Dog", "Dog.webp", "look up Bat", "Bat.webp"),
          log(net));
    }
    // The same when the 2 minutes of the old game were over, and its cards still in line.
    Scryfall slow = new Scryfall();
    List.of("Ant", "Bat", "Dog").forEach(slow::knows);
    slow.hold = new CountDownLatch(1);
    try (Pictures pictures = slow.pictures(temp.resolve("slow"))) {
      pictures.prepare(names("Ant", "Bat"));
      until("asked", () -> !slow.asked.isEmpty());
      slow.time.millis.addAndGet(TWO_MINUTES);
      assertEquals(Set.of(), friend(pictures, "Ant", "Bat").keySet());
      pictures.prepare(names("Dog"));
      slow.answers.add(0);
      slow.hold.countDown();
      slow.hold = null;
      passing(slow.time, "Dog", () -> log(slow).contains("Dog.webp"));
      // Long enough for the old cards' next lookup, if they were still in line.
      slow.time.millis.addAndGet(1000);
      rest();
      assertEquals(List.of("look up Ant,Bat", "look up Dog", "Dog.webp"), log(slow));
    }
  }

  @Test
  void eachGameHasItsTwoMinutes() throws Exception {
    Scryfall net = new Scryfall();
    net.stuck = "/cards/collection";
    save(temp, "Saved");
    try (Pictures pictures = net.pictures(temp)) {
      pictures.prepare(names("Ant"));
      until("asked", () -> !net.asked.isEmpty());
      net.time.millis.addAndGet(TWO_MINUTES);
      assertEquals(Set.of(), friend(pictures, "Ant").keySet());
      pictures.prepare(names("Bat", "Saved"));
      net.time.millis.addAndGet(TWO_MINUTES - 1);
      assertNull(friend(pictures, "Bat", "Saved"));
      net.time.millis.addAndGet(1);
      assertEquals(Set.of("Saved"), friend(pictures, "Bat", "Saved").keySet());
      net.release.countDown();
    }
  }

  // Spec 097, AC-9
  @Test
  void moreCardsMayTakeLonger() throws Exception {
    // How many cards, how many of them saved, and how long a friend waits.
    for (int[] each :
        new int[][] {
          {150, 0, 300_000}, {61, 0, 122_000}, {60, 0, 120_000}, {1, 0, 120_000}, {150, 90, 120_000}
        }) {
      Scryfall net = new Scryfall();
      net.stuck = "/cards/collection";
      Path folder = temp.resolve("cards" + each[0] + "-" + each[1]);
      Set<String> names = new LinkedHashSet<>();
      Set<String> kept = new HashSet<>();
      for (int i = 0; i < each[0]; i++) {
        String name = "Card %03d".formatted(i);
        names.add(name);
        if (i < each[1]) {
          save(folder, name);
          kept.add(name);
        }
      }
      String[] cards = names.toArray(String[]::new);
      try (Pictures pictures = net.pictures(folder)) {
        pictures.prepare(names);
        until("asked", () -> !net.asked.isEmpty());
        net.time.millis.addAndGet(each[2] - 1);
        // Also the saved ones are not told before the rest.
        assertNull(friend(pictures, cards), Arrays.toString(each));
        net.time.millis.addAndGet(1);
        assertEquals(kept, friend(pictures, cards).keySet(), Arrays.toString(each));
        net.release.countDown();
      }
    }
  }

  @Test
  void whatIsLeftAfterTheTwoMinutesGoesFirst() throws Exception {
    Scryfall net = new Scryfall();
    List.of("Ant", "Hand").forEach(net::knows);
    net.broken = "Ant.webp";
    try (Pictures pictures = net.pictures(temp)) {
      pictures.prepare(names("Ant"));
      until("the first try", () -> net.asked.size() == 2);
      rest();
      assertEquals(0, pictures.get(key(pictures, "Hand")).length);
      net.broken = null;
      net.time.millis.addAndGet(TWO_MINUTES);
      passing(net.time, "Hand", () -> log(net).contains("Hand.webp"));
      assertEquals(
          List.of("look up Ant", "Ant.webp", "Ant.webp", "look up Hand", "Hand.webp"), log(net));
    }
  }
}
