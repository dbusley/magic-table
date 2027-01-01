// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.TableTest.tell;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static com.dnabusleyllc.magictable.app.TableTest.untilFile;
import static com.dnabusleyllc.magictable.app.WebTest.ask;
import static com.dnabusleyllc.magictable.app.WebTest.get;
import static com.dnabusleyllc.magictable.app.WebTest.post;
import static com.dnabusleyllc.magictable.app.WebTest.request;
import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeFalse;

import com.dnabusleyllc.magictable.app.WebTest.Answer;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.locks.LockSupport;
import java.util.zip.GZIPInputStream;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.ResourceLock;
import org.junit.jupiter.api.parallel.Resources;
import org.springframework.boot.web.server.WebServer;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

// The app prints the end of a game, and LauncherTest reads what is printed.
@ResourceLock(Resources.SYSTEM_OUT)
class FriendTest {
  static final String ADDRESS = "https://test.tail1234.ts.net";
  static final String HOST = "test.tail1234.ts.net";
  static final String BAD = "This link does not work.";
  private static final String[] SEATS = {"Ada", "Ben"};

  @TempDir Path temp;

  /** The app with friends, on two ports of its own. */
  record Servers(
      ConfigurableApplicationContext app, Launcher launcher, int port, int friendPort, String host)
      implements AutoCloseable {
    Answer ask(String request) throws IOException {
      return WebTest.ask(port, request.replace("%PORT%", "" + port));
    }

    Answer friend(String request) throws IOException {
      return WebTest.ask(friendPort, request.replace("%PORT%", "" + friendPort));
    }

    ObjectNode options() throws IOException {
      return (ObjectNode) Games.JSON.readTree(ask(get("/options")).text());
    }

    /** The secret of the link that the owner is told, or null. */
    String secret() throws IOException {
      JsonNode link = options().get("link");
      return link == null ? null : link.asString().substring(link.asString().indexOf('=') + 1);
    }

    String start(String ada, String ben) throws IOException {
      return ask(post("/start", set(ada, ben, "zzada_deck", "zzben_deck"))).text();
    }

    @Override
    public void close() throws InterruptedException {
      WebTest.end(launcher, app);
    }
  }

  static String set(String ada, String ben, String deckA, String deckB) {
    return Games.JSON
        .createObjectNode()
        .put("deck_a", deckA)
        .put("deck_b", deckB)
        .put("ada", ada)
        .put("ben", ben)
        .put("games", 1)
        .put("votes", 5)
        .put("help", true)
        .toString();
  }

  static Servers serve(Path folder) throws IOException {
    return serve(folder, ADDRESS);
  }

  static Servers serve(Path folder, String address) throws IOException {
    // The same lock as WebTest.start: Spring cannot start two servers at once in one Java.
    synchronized (WebTest.class) {
      for (int again = 3; ; again--) {
        int first = WebTest.freePorts(2);
        Launcher launcher = new Launcher(folder, new Pilots(folder, null), address);
        try {
          ConfigurableApplicationContext app =
              ViewerApp.start(folder, launcher, address, first + 1, first, first);
          int port = ((WebServerApplicationContext) app).getWebServer().getPort();
          return new Servers(app, launcher, port, first + 1, address.substring(8));
        } catch (IllegalStateException e) {
          if (again == 0) {
            throw e;
          }
        }
      }
    }
  }

  static String fget(String target, String secret, String... more) {
    List<String> headers = new ArrayList<>(List.of("Host: " + HOST));
    if (secret != null) {
      headers.add("X-Magic-Seat: " + secret);
    }
    headers.addAll(List.of(more));
    return get(target, headers.toArray(String[]::new));
  }

  /** What a friend's browser sends. */
  static List<String> friendsHeaders(String secret) {
    List<String> headers =
        new ArrayList<>(
            List.of(
                "Host: " + HOST,
                "X-Magic-Table: 1",
                "Origin: https://" + HOST,
                "Sec-Fetch-Site: same-origin",
                "Content-Type: application/json"));
    if (secret != null) {
      headers.add("X-Magic-Seat: " + secret);
    }
    return headers;
  }

  static String fpost(String path, String body, String secret) {
    return post(path, body, friendsHeaders(secret));
  }

  static ObjectNode json(Answer answer) {
    return (ObjectNode) Games.JSON.readTree(answer.text());
  }

  /** What /options says, asked without a connection where the app is in this process. */
  private static ObjectNode look(Servers servers) throws IOException {
    if (servers.launcher() != null) {
      return servers.launcher().options();
    }
    // The app is another process. Slowly, for each look is a new connection.
    LockSupport.parkNanos(TimeUnit.MILLISECONDS.toNanos(200));
    return servers.options();
  }

  static String error(String text) {
    return Games.JSON.createObjectNode().put("error", text).toString();
  }

  /** A friend's answer in the first game with a friend. */
  static String body(int decision, String answer) {
    return body("friend-1", decision, answer);
  }

  static String body(String game, int decision, String answer) {
    return Games.JSON
        .createObjectNode()
        .put("game", game)
        .put("decision", decision)
        .put("answer", answer)
        .toString();
  }

  /** A friend's concession of this game. */
  static String concede(String game) {
    return Games.JSON.createObjectNode().put("game", game).toString();
  }

  private static String ownBody(String as, String game, int decision, String answer) {
    return Games.JSON
        .createObjectNode()
        .put("as", as)
        .put("game", game)
        .put("decision", decision)
        .put("answer", answer)
        .toString();
  }

  // What each seat alone knows: names, ids, texts and words of its view.

  private static String mark(int seat) {
    return "Q" + SEATS[seat].toLowerCase();
  }

  private static String ids(int seat) {
    return seat == 0 ? "9101001" : "9202002";
  }

  private static String view(int seat, int question) {
    String mark = mark(seat);
    return """
           {"line":%d,"you":{"name":"%s","life":20},\
           "hand":[{"id":%s0%d,"name":"%s Card","zone":"Hand","mine":true}],\
           "said":[{"kind":"revealed","zone":"Library","of":1,"cards":[{"name":"%s Revealed"}]}],\
           "worked":{"note":"%s Worked"},\
           "question":{"kind":"choose","title":"%s Question %d","min":1,"max":1,\
           "choices":[{"id":"#0","kind":"text","label":"%s Choice"}]},\
           "cards":{"%s Card":{"type":"%s Type","text":"%s Text","colors":"C"}}}\
           """
        .formatted(
            question,
            SEATS[seat],
            ids(seat),
            question,
            mark,
            mark,
            mark,
            mark,
            question,
            mark,
            mark,
            mark,
            mark);
  }

  /** A picture from a saved game with two hands that are named like nothing else. */
  private static String picture(String from) {
    ObjectNode all = PersonTest.object(from);
    ObjectNode cards = (ObjectNode) all.get("cards");
    for (int seat = 0; seat < 2; seat++) {
      ObjectNode player = (ObjectNode) all.get("players").get(seat);
      ArrayNode hand = player.putArray("hand");
      hand.addObject().put("i", Integer.parseInt(ids(seat) + "01")).put("n", mark(seat) + " Card");
      cards
          .putObject(mark(seat) + " Card")
          .put("type", mark(seat) + " Type")
          .put("text", mark(seat) + " Text");
      all.withArray("log")
          .add(
              "Zone Change: "
                  + mark(seat)
                  + " Drawn ("
                  + ids(seat)
                  + "09) was put into Hand from Library.");
    }
    all.put("nlog", all.get("nlog").asInt() + 2);
    return all.toString();
  }

  /** The stand-in, with decks of the test and two questions for each seat. */
  static Path friendly(Path folder) throws IOException {
    TableTest.standIn(folder);
    for (String deck : List.of("zzada_deck", "zzben_deck")) {
      Files.writeString(folder.resolve("decks/" + deck + ".txt"), "60 Mountain\n");
    }
    for (int seat = 0; seat < 2; seat++) {
      tell(folder, "views-" + SEATS[seat], view(seat, 1) + "\n" + view(seat, 2) + "\n");
    }
    tell(folder, "pictures", picture(PersonTest.EARLY) + "\n" + picture(PersonTest.LATE) + "\n");
    return folder;
  }

  /** Starts a game with the friend in this seat and waits until both are asked. */
  static void startFriend(Servers servers, int friend) throws Exception {
    String[] pilots = {"me", "me"};
    pilots[friend] = "friend";
    for (int again = 3; ; again--) {
      assertEquals(error(""), servers.start(pilots[0], pilots[1]));
      String secret = servers.secret();
      until(
          "the questions, or an error",
          () -> {
            try {
              return TableTest.portTaken(look(servers).get("error").asString())
                  || asked(servers, secret, friend, 1);
            } catch (IOException e) {
              return false;
            }
          });
      if (again == 0 || !TableTest.portTaken(look(servers).get("error").asString())) {
        return;
      }
    }
  }

  /** Whether both seats have been asked question `decision`, with the last picture. */
  private static boolean asked(Servers servers, String secret, int friend, int decision)
      throws IOException {
    String owner = SEATS[1 - friend];
    JsonNode theirs;
    JsonNode mine;
    if (servers.launcher() != null) {
      theirs = servers.launcher().shownToFriend(secret, 0, 0);
      mine = servers.launcher().shown("live", 0, 0, owner, 0);
    } else {
      look(servers);
      Answer answer = servers.friend(fget("/game", secret));
      // A table that did not start ends the link at once.
      theirs = answer.status() == 200 ? json(answer) : null;
      mine = json(servers.ask(get("/game?as=" + owner)));
    }
    return theirs != null
        && mine != null
        && theirs.path("seat").path("decision").asInt() == decision
        && mine.path("seat").path("decision").asInt() == decision;
  }

  private static void untilAsked(Servers servers, String secret, int friend, int decision)
      throws InterruptedException {
    until(
        "question " + decision,
        () -> {
          try {
            return asked(servers, secret, friend, decision);
          } catch (IOException e) {
            return false;
          }
        });
  }

  private static String id(Servers servers) throws IOException {
    return json(servers.ask(get("/game"))).get("id").asString();
  }

  private static void untilOver(Servers servers) throws InterruptedException {
    until(
        "the end of the set",
        () -> {
          try {
            return !look(servers).get("running").asBoolean();
          } catch (IOException e) {
            return false;
          }
        });
  }

  private static void answerAll(Servers servers, String secret, int friend) throws Exception {
    String mine = SEATS[1 - friend];
    for (int question = 1; question <= 2; question++) {
      untilAsked(servers, secret, friend, question);
      String id = id(servers);
      assertEquals(
          error(""), servers.friend(fpost("/answer", body(question, "#0"), secret)).text());
      assertEquals(
          error(""), servers.ask(post("/answer", ownBody(mine, id, question, "#0"))).text());
    }
    untilOver(servers);
  }

  private static String all(Answer answer) {
    return answer.status() + " " + answer.headers() + " " + answer.text();
  }

  private static void assertNothing(Answer answer, List<String> hidden, String about) {
    for (String each : hidden) {
      assertFalse(
          all(answer).contains(each), each + " in the answer to " + about + ": " + all(answer));
    }
  }

  // AC-4

  @Test
  void reachesOnlyTheirSeat() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      // With no game on: nothing starts.
      String set = set("ai", "ai", "zzada_deck", "zzben_deck");
      assertEquals(404, servers.friend(fpost("/start", set, "x".repeat(43))).status());
      assertFalse(Files.exists(folder.resolve("games")));
      startFriend(servers, 1);
      // More than one folder if a port was taken and the game started again.
      int games = TableTest.games(folder).size();
      String secret = servers.secret();
      Answer unknown = servers.friend(fget("/nothing", secret));
      assertEquals(404, unknown.status());
      assertEquals("Not found.", unknown.text());
      String key = "0".repeat(32);
      for (String path :
          List.of(
              "/options",
              "/games",
              "/start",
              "/stop",
              "/decks",
              "/deck",
              "/check",
              "/save",
              "/coach",
              "/answer",
              "/concede",
              "/game/",
              "//game",
              "/ada.svg/",
              "/index.html",
              "/viewer.html")) {
        for (String with : new String[] {secret, null, "x".repeat(43)}) {
          Answer refused = servers.friend(fget(path, with));
          assertEquals(404, refused.status(), path);
          assertEquals("Not found.", refused.text(), path);
        }
      }
      for (String path :
          List.of(
              "/options",
              "/games",
              "/start",
              "/stop",
              "/decks",
              "/deck",
              "/check",
              "/save",
              "/picture/" + key,
              "/coach",
              "/game",
              "/nothing",
              "/",
              "/ada.svg")) {
        for (String with : new String[] {secret, null}) {
          Answer refused = servers.friend(fpost(path, set, with));
          assertEquals(404, refused.status(), path);
          assertEquals("Not found.", refused.text(), path);
        }
      }
      // Without pictures there is none, and without the link nobody is told that (spec 074).
      for (String path : List.of("/picture/" + key, "/picture/", "/picture/x.svg")) {
        Answer refused = servers.friend(fget(path, secret));
        assertEquals(404, refused.status(), path);
        assertEquals("Not found.", refused.text(), path);
        for (String with : new String[] {null, "x".repeat(43)}) {
          Answer unlinked = servers.friend(fget(path, with));
          assertEquals(403, unlinked.status(), path);
          assertEquals(BAD, unlinked.text(), path);
        }
      }
      for (String path : List.of("/", "/ada.svg", "/ben.svg")) {
        Answer file = servers.friend(fget(path, null));
        assertEquals(200, file.status(), path);
        assertArrayEquals(servers.ask(get(path)).body(), file.body(), path);
      }
      assertTrue(servers.options().get("running").asBoolean());
      assertEquals(games, TableTest.games(folder).size());
      assertEquals(200, servers.friend(fget("/game", secret)).status());
    }
  }

  // AC-5

  @Test
  void noOtherGames() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    WebTest.replay(
        folder,
        "g1",
        "{\"id\":\"g1\",\"frames\":[\"OLDGAME\"],\"feed\":[],\"cards\":{},\"label\":\"OLDLABEL\"}");
    try (Servers servers = serve(folder)) {
      startFriend(servers, 0);
      String first = id(servers);
      assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
      untilOver(servers);
      startFriend(servers, 0);
      String secret = servers.secret();
      String now = id(servers);
      assertNotEquals(first, now);
      ObjectNode own = json(servers.friend(fget("/game", secret)));
      for (String query :
          List.of("?id=g1", "?id=" + first, "?id=" + now, "?id=live", "?id=nothing", "?game=g1")) {
        ObjectNode answer = json(servers.friend(fget("/game" + query, secret)));
        assertEquals(own, answer, query);
        assertEquals("friend-2", answer.get("id").asString());
        assertFalse(answer.toString().contains("OLD"), query);
        assertFalse(answer.toString().contains(first), query);
      }
    }
  }

  // AC-6

  /** Every request that the port knows, with good and bad links. */
  /**
   * Sends these one after the other and keeps the connection while the server does, so that a
   * search does not leave hundreds of closed connections behind.
   */
  private static List<Answer> onOneConnection(int port, List<String> requests) throws IOException {
    List<Answer> answers = new ArrayList<>();
    Socket socket = null;
    try {
      for (String request : requests) {
        byte[] sent =
            request
                .replace("%PORT%", "" + port)
                .replace("Connection: close\r\n", "")
                .getBytes(StandardCharsets.UTF_8);
        InputStream in = null;
        String status = null;
        // Once more on a new connection, if the server closed the kept one without a word.
        for (boolean again = socket != null; status == null; again = false) {
          if (socket == null) {
            socket = new Socket("127.0.0.1", port);
            socket.setSoTimeout(5000);
          }
          try {
            socket.getOutputStream().write(sent);
            in = socket.getInputStream();
            status = line(in);
          } catch (IOException | AssertionError e) {
            if (!again) {
              throw e;
            }
            socket.close();
            socket = null;
          }
        }
        assertTrue(status.startsWith("HTTP/1.1 "), request + status);
        Map<String, List<String>> headers = new TreeMap<>(String.CASE_INSENSITIVE_ORDER);
        for (String header = line(in); !header.isEmpty(); header = line(in)) {
          String[] pair = header.split(":", 2);
          headers.computeIfAbsent(pair[0], name -> new ArrayList<>()).add(pair[1].strip());
        }
        boolean closing = headers.getOrDefault("Connection", List.of()).contains("close");
        var body = new ByteArrayOutputStream();
        if (headers.containsKey("Content-Length")) {
          body.write(in.readNBytes(Integer.parseInt(headers.get("Content-Length").get(0))));
        } else if (headers.containsKey("Transfer-Encoding")) {
          for (int size; (size = Integer.parseInt(line(in), 16)) > 0; line(in)) {
            body.write(in.readNBytes(size));
          }
          line(in);
        } else if (closing) {
          body.write(in.readAllBytes());
        }
        answers.add(
            new Answer(Integer.parseInt(status.split(" ")[1]), headers, body.toByteArray()));
        if (closing) {
          socket.close();
          socket = null;
        }
      }
    } finally {
      if (socket != null) {
        socket.close();
      }
    }
    return answers;
  }

  private static String line(InputStream in) throws IOException {
    var line = new ByteArrayOutputStream();
    for (int b; (b = in.read()) != '\n'; ) {
      assertTrue(b >= 0, "the answer ended too soon");
      if (b != '\r') {
        line.write(b);
      }
    }
    return line.toString(StandardCharsets.ISO_8859_1);
  }

  private static void searchFriends(Servers servers, String secret, List<String> hidden)
      throws IOException {
    List<String> requests = new ArrayList<>();
    for (String with : new String[] {secret, null, "", "x".repeat(43), "short"}) {
      for (String path : List.of("/", "/ada.svg", "/ben.svg")) {
        requests.add(fget(path, with));
      }
      for (String query :
          List.of(
              "",
              "?from=0",
              "?from=1",
              "?from=1000000",
              "?from=x&decision=1",
              "?decision=1",
              "?decision=2",
              "?as=Ada",
              "?as=Ben&id=live",
              "?feed=0&from=0")) {
        requests.add(fget("/game" + query, with));
      }
      for (String path : List.of("/options", "/games", "/answer", "/coach", "/nothing")) {
        requests.add(fget(path, with));
      }
      // Nothing that would take an answer or end the game.
      for (String[] each :
          new String[][] {
            {"/answer", "{}"},
            {"/answer", "{\"decision\":99,\"answer\":\"#0\"}"},
            {"/answer", "{\"decision\":1,\"answer\":\"#99\"}"},
            {"/answer", "["},
            {"/concede", "["},
            {"/start", "{}"},
            {"/game", "{}"}
          }) {
        requests.add(fpost(each[0], each[1], with));
      }
    }
    requests.addAll(
        List.of(
            get("/game"),
            request("PUT /game"),
            request("TRACE /game"),
            request("OPTIONS *"),
            get("/game", "Host: " + HOST, "Expect: nothing"),
            get("/game|", "Host: " + HOST),
            get("/game?x=" + "a".repeat(70_000), "Host: " + HOST)));
    List<Answer> answers = onOneConnection(servers.friendPort(), requests);
    for (int i = 0; i < answers.size(); i++) {
      assertNothing(answers.get(i), hidden, requests.get(i).lines().findFirst().orElse(""));
    }
  }

  @Test
  void friendSeesNothingOfTheOwner() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      int owner = 1 - friend;
      Path folder = friendly(temp.resolve("friend" + friend));
      try (Servers servers = serve(folder)) {
        startFriend(servers, friend);
        String secret = servers.secret();
        String id = id(servers);
        ObjectNode mine = json(servers.ask(get("/game?as=" + SEATS[owner])));
        assertTrue(mine.toString().contains(mark(owner) + " Card"), "the owner sees their hand");
        assertTrue(mine.toString().contains(mark(owner) + " Worked"), mine.toString());
        List<String> hidden =
            new ArrayList<>(
                List.of(
                    mark(owner),
                    ids(owner),
                    "zzada",
                    "zzben",
                    "zz",
                    id,
                    secret,
                    "\"record\"",
                    "\"decks\"",
                    "Ada 1, Ben 0"));
        hidden.addAll(keys(folder));
        ObjectNode theirs = json(servers.friend(fget("/game", secret)));
        String card = mark(friend) + " Card";
        for (JsonNode frame : theirs.get("frames")) {
          assertEquals(card, frame.at("/players/" + friend + "/hand/0/n").asString());
          assertEquals("", frame.at("/players/" + owner + "/hand/0/n").asString());
        }
        assertEquals(
            mark(friend) + " Text", theirs.get("cards").path(card).path("text").asString());
        assertTrue(theirs.toString().contains(mark(friend) + " Worked"), theirs.toString());
        searchFriends(servers, secret, hidden);
        // Some of the owner's questions are refused by the table, which the friend is not told.
        assertEquals(
            error(""), servers.ask(post("/answer", ownBody(SEATS[owner], id, 1, "#0"))).text());
        searchFriends(servers, secret, hidden);
        assertEquals(error(""), servers.friend(fpost("/answer", body(1, "#0"), secret)).text());
        untilAsked(servers, secret, friend, 2);
        searchFriends(servers, secret, hidden);
        assertEquals(
            error(""), servers.ask(post("/answer", ownBody(SEATS[owner], id, 2, "#0"))).text());
        assertEquals(error(""), servers.friend(fpost("/answer", body(2, "#0"), secret)).text());
        untilOver(servers);
        ObjectNode over = json(servers.friend(fget("/game", secret)));
        assertFalse(over.get("live").asBoolean(), over.toString());
        assertEquals("Ada wins on turn 9", over.get("result").asString());
        searchFriends(servers, secret, hidden);
      }
    }
    // What the table says of the owner's answer is the owner's alone.
    Path folder = friendly(temp.resolve("refused"));
    tell(folder, "views-Ada", view(0, 1) + "\nREJECT Qada Problem\n" + view(0, 2) + "\n");
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      assertEquals(
          error(""), servers.ask(post("/answer", ownBody("Ada", id(servers), 1, "#0"))).text());
      until(
          "the refusal",
          () ->
              servers.launcher().shown("live", 0, 0, "Ada", 0).toString().contains("Qada Problem"));
      searchFriends(servers, secret, List.of("Qada", "9101001", "zz"));
    }
  }

  /** While the game ends, nothing that the friend is told may have the owner's. */
  @Test
  void nothingSlipsOutWhileAGameEnds() throws Exception {
    for (boolean stop : new boolean[] {false, true}) {
      Path folder = friendly(temp.resolve("stop" + stop));
      try (Servers servers = serve(folder)) {
        startFriend(servers, 1);
        String secret = servers.secret();
        List<String> hidden = List.of("Qada", "9101001", "zz");
        AtomicBoolean done = new AtomicBoolean();
        ExecutorService pool = Executors.newFixedThreadPool(3);
        try {
          List<Future<Integer>> readers = new ArrayList<>();
          for (int reader = 0; reader < 3; reader++) {
            readers.add(
                pool.submit(
                    () -> {
                      int read = 0;
                      // Once more after the end, so that each reader has seen it.
                      for (boolean last = false; !last; read++) {
                        last = done.get();
                        ObjectNode shown = servers.launcher().shownToFriend(secret, 0, 0);
                        for (String each : hidden) {
                          assertFalse(("" + shown).contains(each), each + " in " + shown);
                        }
                        LockSupport.parkNanos(TimeUnit.MILLISECONDS.toNanos(2));
                      }
                      return read;
                    }));
          }
          if (stop) {
            assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
          } else {
            String id = id(servers);
            for (int question = 1; question <= 2; question++) {
              untilAsked(servers, secret, 1, question);
              servers.friend(fpost("/answer", body(question, "#0"), secret));
              servers.ask(post("/answer", ownBody("Ada", id, question, "#0")));
            }
          }
          untilOver(servers);
          done.set(true);
          for (Future<Integer> reader : readers) {
            assertTrue(reader.get(30, TimeUnit.SECONDS) > 0);
          }
        } finally {
          done.set(true);
          pool.shutdownNow();
        }
      }
    }
  }

  private static List<String> keys(Path folder) throws IOException {
    List<String> keys = new ArrayList<>();
    for (String line : Files.readString(folder.resolve("decks/stdin")).split("\n")) {
      for (String word : line.split(" ")) {
        if (word.matches("[0-9a-f]{16}")) {
          keys.add(word);
        }
      }
    }
    assertEquals(3, keys.size());
    return keys;
  }

  // Spec 085, AC-17

  @Test
  void theFriendIsToldHowItEnded() throws Exception {
    for (boolean quits : new boolean[] {false, true}) {
      Path folder = friendly(temp.resolve("ended" + quits));
      try (Servers servers = serve(folder)) {
        startFriend(servers, 1);
        String secret = servers.secret();
        assertEquals("", json(servers.friend(fget("/game", secret))).get("ended").asString());
        assertEquals("", json(servers.ask(get("/game?as=Ada"))).get("ended").asString());
        if (quits) {
          assertEquals(
              error(""), servers.friend(fpost("/concede", concede("friend-1"), secret)).text());
          untilOver(servers);
        } else {
          answerAll(servers, secret, 1);
        }
        ObjectNode theirs = json(servers.friend(fget("/game", secret)));
        ObjectNode mine = json(servers.ask(get("/game?as=Ada")));
        String ended = quits ? "conceded" : "life";
        assertEquals(ended, theirs.get("ended").asString());
        assertEquals(ended, mine.get("ended").asString());
        assertEquals(
            List.of("cards", "ended", "feed", "frames", "id", "live", "pilots", "result", "seat"),
            theirs.propertyNames().stream().sorted().toList());
      }
    }
  }

  // Spec 097: the formats with a commander

  /** The stand-in with a deck, views and pictures for this format too. */
  private static void formatFolder(Path folder, String format, String pictures) throws IOException {
    Path decks = Files.createDirectories(folder.resolve("decks/" + format));
    for (String deck : List.of("zzada_deck", "zzben_deck")) {
      Files.writeString(decks.resolve(deck + ".txt"), "Commander\n1 Mountain\n");
    }
    for (int seat = 0; seat < 2; seat++) {
      Files.writeString(
          decks.resolve("views-" + SEATS[seat]), view(seat, 1) + "\n" + view(seat, 2) + "\n");
    }
    Files.writeString(decks.resolve("pictures"), pictures);
  }

  private static String formatSet(String format, int friend) {
    String[] pilots = {"me", "me"};
    pilots[friend] = "friend";
    ObjectNode set =
        (ObjectNode) Games.JSON.readTree(set(pilots[0], pilots[1], "zzada_deck", "zzben_deck"));
    return (format.isEmpty() ? set : set.put("format", format)).toString();
  }

  // AC-4

  @Test
  void theSameLinkInAnotherFormat() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      Path folder = friendly(temp.resolve("again" + friend));
      for (String format : List.of("brawl", "commander")) {
        formatFolder(folder, format, PersonTest.EARLY + "\n");
      }
      try (Servers servers = serve(folder)) {
        String link = null;
        // The last one is Play again, which sends the same once more.
        List<String> formats = List.of("", "brawl", "commander", "commander");
        for (int game = 1; game <= formats.size(); game++) {
          String format = formats.get(game - 1);
          String id = "friend-" + game;
          String about = friend + " " + id + " " + format;
          assertEquals(
              error(""), servers.ask(post("/start", formatSet(format, friend))).text(), about);
          if (link == null) {
            link = servers.secret();
          }
          assertEquals(link, servers.secret(), about);
          String secret = link;
          until(
              "the friend's question, " + about,
              () -> {
                JsonNode theirs = servers.launcher().shownToFriend(secret, 0, 0);
                return theirs.path("id").asString().equals(id)
                    && theirs.path("seat").path("decision").asInt() == 1;
              });
          ObjectNode theirs = json(servers.friend(fget("/game", secret)));
          assertEquals(format, theirs.path("format").asString(""), about);
          assertEquals(SEATS[friend], theirs.at("/seat/name").asString(), about);
          assertEquals(
              error(""), servers.friend(fpost("/concede", concede(id), secret)).text(), about);
          untilOver(servers);
        }
      }
    }
  }

  private static String commander(int seat) {
    return mark(seat) + " Commander";
  }

  /**
   * A picture with a command zone, commanders and their damage. The owner's commander is in their
   * hand, or in their library, and the friend's is in the command zone.
   */
  private static String commanders(String from, int owner, boolean inHand) {
    ObjectNode all = (ObjectNode) Games.JSON.readTree(picture(from));
    ObjectNode cards = (ObjectNode) all.get("cards");
    for (int seat = 0; seat < 2; seat++) {
      ObjectNode player = (ObjectNode) all.get("players").get(seat);
      cards
          .putObject(commander(seat))
          .put("type", mark(seat) + " Type")
          .put("text", commander(seat) + " Text");
      ArrayNode zone = player.putArray("cz");
      player
          .putArray("cmd")
          .addObject()
          .put("n", commander(seat))
          .put("cast", 1)
          .put("cost", seat == owner ? "" : "{4}{W}");
      if (seat != owner) {
        zone.addObject().put("i", Integer.parseInt(ids(seat) + "02")).put("n", commander(seat));
      } else if (inHand) {
        ((ArrayNode) player.get("hand"))
            .addObject()
            .put("i", Integer.parseInt(ids(seat) + "02"))
            .put("n", commander(seat));
      }
      player
          .putArray("cd")
          .addObject()
          .put("by", SEATS[1 - seat])
          .put("n", commander(1 - seat))
          .put("d", 3 + seat);
    }
    return all.toString();
  }

  // AC-5

  @Test
  void aFriendSeesBothCommanders() throws Exception {
    for (String format : List.of("brawl", "commander")) {
      for (int friend = 0; friend < 2; friend++) {
        int owner = 1 - friend;
        String about = format + ", friend " + friend;
        Path folder = friendly(temp.resolve(format + friend));
        formatFolder(
            folder,
            format,
            commanders(PersonTest.EARLY, owner, true)
                + "\n"
                + commanders(PersonTest.LATE, owner, false)
                + "\n");
        try (Servers servers = serve(folder)) {
          assertEquals(error(""), servers.ask(post("/start", formatSet(format, friend))).text());
          String secret = servers.secret();
          until(
              "both pictures and the friend's question",
              () -> {
                JsonNode theirs = servers.launcher().shownToFriend(secret, 0, 0);
                JsonNode mine = servers.launcher().shown("live", 0, 0, SEATS[owner], 0);
                return theirs.path("seat").path("decision").asInt() == 1
                    && theirs.path("frames").size() == 2
                    && mine != null
                    && mine.path("frames").size() == 2;
              });
          Answer answer = servers.friend(fget("/game", secret));
          ObjectNode theirs = json(answer);
          ObjectNode mine = json(servers.ask(get("/game?as=" + SEATS[owner])));
          assertEquals(format, theirs.path("format").asString(), about);
          for (int frame = 0; frame < 2; frame++) {
            for (int seat = 0; seat < 2; seat++) {
              String at = "/frames/" + frame + "/players/" + seat + "/";
              for (String field : List.of("cz", "cmd", "cd")) {
                assertFalse(theirs.at(at + field).isMissingNode(), about + " " + at + field);
                assertEquals(mine.at(at + field), theirs.at(at + field), about + " " + at + field);
              }
              assertEquals(commander(seat), theirs.at(at + "cmd/0/n").asString(), about);
              assertEquals(commander(1 - seat), theirs.at(at + "cd/0/n").asString(), about);
            }
            String at = "/frames/" + frame + "/players/";
            assertEquals("{4}{W}", theirs.at(at + friend + "/cmd/0/cost").asString(), about);
            assertEquals(commander(friend), theirs.at(at + friend + "/cz/0/n").asString(), about);
          }
          // Their own cards come with their texts, the commander too, and the other's do not.
          assertEquals(
              commander(friend) + " Text",
              theirs.get("cards").path(commander(friend)).path("text").asString(),
              about);
          assertEquals(
              commander(owner) + " Text",
              mine.get("cards").path(commander(owner)).path("text").asString(),
              about);
          // The commanders are named in their list and in the list of damage. Nothing else of the
          // owner's cards is anywhere: no name, text, type or number.
          for (JsonNode frame : theirs.get("frames")) {
            for (JsonNode player : frame.get("players")) {
              for (String list : List.of("cmd", "cd")) {
                player.get(list).forEach(each -> ((ObjectNode) each).remove("n"));
              }
            }
          }
          for (String hidden : List.of(mark(owner), ids(owner))) {
            assertFalse(
                (answer.headers() + " " + theirs).contains(hidden),
                about + " " + hidden + " in " + theirs);
          }
          assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
          untilOver(servers);
        }
      }
    }
  }

  // Spec 085, AC-18

  @Test
  void yourOwnCardsComeWithTheirText() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      // The one who is not asked waits while the other decides about their hand.
      for (int asked = 0; asked < 2; asked++) {
        Path folder = friendly(temp.resolve("texts" + friend + asked));
        Files.delete(folder.resolve("decks/views-" + SEATS[1 - asked]));
        try (Servers servers = serve(folder)) {
          String[] pilots = {"me", "me"};
          pilots[friend] = "friend";
          assertEquals(error(""), servers.start(pilots[0], pilots[1]));
          String secret = servers.secret();
          String owner = SEATS[1 - friend];
          String asker = SEATS[asked];
          until(
              "the question and the last picture",
              () -> {
                JsonNode theirs = servers.launcher().shownToFriend(secret, 0, 0);
                JsonNode mine = servers.launcher().shown("live", 0, 0, owner, 0);
                if (mine == null || mine.get("frames").size() < 2) {
                  return false;
                }
                JsonNode shown = asker.equals(owner) ? mine : theirs;
                return shown.path("seat").path("decision").asInt() == 1;
              });
          Answer theirs = servers.friend(fget("/game", secret));
          Answer mine = servers.ask(get("/game?as=" + owner));
          for (int seat = 0; seat < 2; seat++) {
            Answer answer = seat == friend ? theirs : mine;
            String about = "friend " + friend + " asked " + asked + " seat " + seat;
            JsonNode card = json(answer).get("cards").path(mark(seat) + " Card");
            assertEquals(mark(seat) + " Text", card.path("text").asString(), about);
            assertEquals(mark(seat) + " Type", card.path("type").asString(), about);
            // Nothing of the other hand, in name or text.
            String other = mark(1 - seat);
            assertNothing(
                answer,
                Stream.of(" Card", " Text", " Type").map(end -> other + end).toList(),
                about);
          }
          assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
          untilOver(servers);
        }
      }
    }
  }

  // Spec 088, AC-2

  @Test
  void theFirstHandTellsNothing() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      int owner = 1 - friend;
      List<String> answers = new ArrayList<>();
      // Two games that differ in the owner's hand and in nothing else.
      for (String hand : List.of(mark(owner), "Qelse")) {
        Path folder = friendly(temp.resolve("first" + friend + hand));
        tell(folder, "pictures", picture(PersonTest.EARLY).replace(mark(owner), hand) + "\n");
        tell(folder, "views-" + SEATS[owner], view(owner, 1).replace(mark(owner), hand) + "\n");
        try (Servers servers = serve(folder)) {
          startFriend(servers, friend);
          String secret = servers.secret();
          JsonNode mine = json(servers.ask(get("/game?as=" + SEATS[owner])));
          assertEquals(
              hand + " Text", mine.get("cards").path(hand + " Card").path("text").asString());
          Answer theirs = servers.friend(fget("/game", secret));
          String card = mark(friend) + " Card";
          assertEquals(
              mark(friend) + " Text", json(theirs).get("cards").path(card).path("text").asString());
          assertNothing(theirs, List.of(hand), "friend " + friend);
          // the seconds since the game began, which a picture holds, are a clock and not the hand
          answers.add(theirs.text().replaceAll("(?<=\"at\":)[0-9]+\\.[0-9]+(?=[,}])", ""));
          assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
          untilOver(servers);
        }
      }
      assertEquals(answers.get(0), answers.get(1), "friend " + friend);
    }
  }

  // AC-7

  @Test
  void ownerSeesNothingOfTheFriend() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      int owner = 1 - friend;
      Path folder = friendly(temp.resolve("friend" + friend));
      String problem = mark(friend) + " Problem";
      tell(
          folder,
          "views-" + SEATS[friend],
          view(friend, 1) + "\nREJECT " + mark(friend) + " Problem\n" + view(friend, 2) + "\n");
      try (Servers servers = serve(folder)) {
        startFriend(servers, friend);
        String secret = servers.secret();
        String id = id(servers);
        List<String> hidden = List.of(mark(friend), ids(friend));
        for (int question = 0; question < 2; question++) {
          for (String game : List.of("live", id)) {
            for (String as : List.of("Ada", "Ben", "", "Nobody")) {
              for (String from : List.of("0", "1", "x")) {
                Answer answer =
                    servers.ask(get("/game?id=" + game + "&from=" + from + "&as=" + as));
                assertNothing(answer, hidden, answer.text());
                assertNothing(
                    servers.ask(get("/game?id=" + game + "&as=" + as, "X-Magic-Seat: " + secret)),
                    hidden,
                    as);
                ObjectNode shown = json(answer);
                assertEquals(as.equals(SEATS[owner]), shown.has("seat"), as);
                assertFalse(shown.has("label") || shown.has("decks"), shown.toString());
                assertEquals("[\"" + SEATS[owner] + "\"]", shown.get("people").toString());
                assertEquals("you", shown.get("pilots").get(owner).asString());
                assertEquals("a friend", shown.get("pilots").get(friend).asString());
              }
            }
          }
          for (String path : List.of("/options", "/games")) {
            assertNothing(servers.ask(get(path)), hidden, path);
          }
          String friendName = SEATS[friend];
          assertEquals(
              error(PersonTest.NO_SEAT),
              servers.ask(post("/answer", ownBody(friendName, id, 1, "#0"))).text());
          String concede =
              Games.JSON.createObjectNode().put("as", friendName).put("game", id).toString();
          assertEquals(error(PersonTest.NO_SEAT), servers.ask(post("/concede", concede)).text());
          assertTrue(servers.options().get("running").asBoolean());
          assertFalse(Files.exists(folder.resolve("decks/answers-" + friendName)));
          if (question == 0) {
            assertEquals(error(""), servers.friend(fpost("/answer", body(1, "#0"), secret)).text());
            until(
                "the refusal",
                () -> servers.launcher().shownToFriend(secret, 0, 0).toString().contains(problem));
          }
        }
      }
    }
  }

  // Spec 086, AC-6
  @Test
  void namesForAFriend() throws Exception {
    Path folder = friendly(temp.resolve("names"));
    for (String seat : SEATS) {
      tell(
          folder,
          "views-" + seat,
          PersonTest.named(view(seat.equals("Ada") ? 0 : 1, 1), "Zz" + seat));
    }
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      Answer theirs = servers.friend(fget("/game", secret));
      assertEquals("[\"ZzBen\"]", json(theirs).get("seat").get("names").get("all").toString());
      assertNothing(theirs, List.of("ZzAda"), "the friend");
      Answer mine = servers.ask(get("/game?as=Ada"));
      assertEquals("[\"ZzAda\"]", json(mine).get("seat").get("names").get("all").toString());
      assertNothing(mine, List.of("ZzBen"), "the owner");
      for (String as : List.of("", "Ben")) {
        assertNothing(servers.ask(get("/game?as=" + as)), List.of("ZzAda", "ZzBen"), as);
      }
    }
  }

  // Spec 107

  // What the browsers send, and other ways to say the same.
  private static final List<List<String>> ALLOWS_GZIP =
      List.of(
          List.of("gzip, deflate, br, zstd"),
          List.of("gzip"),
          List.of("GZip"),
          List.of("x-gzip"),
          List.of("deflate ,  gzip ; Q = 0.5 "),
          List.of("gzip;q=0.001"),
          List.of("gzip;q=1.000"),
          List.of("*"),
          List.of("br;q=1, *;q=0.1"),
          List.of("*;q=0, gzip"),
          List.of("br", "gzip"));

  // No gzip, or not clearly, so the answer goes as it always has.
  private static final List<List<String>> NO_GZIP =
      List.of(
          List.of(),
          List.of(""),
          List.of(","),
          List.of("identity"),
          List.of("br, deflate"),
          List.of("xgzip, gzipped"),
          List.of("gzip;q=0"),
          List.of("gzip; q=0.000"),
          List.of("x-gzip;q=0, *"),
          List.of("*;q=0"),
          List.of("*, *;q=0"),
          List.of("gzip;q=abc"),
          List.of("gzip;q=2"),
          List.of("gzip;level=9"),
          List.of("gzip;"),
          List.of("gzip, gzip;q=0"),
          List.of("gzip", "gzip;q=0"));

  private static String[] accepting(List<String> values) {
    return values.stream().map(value -> "Accept-Encoding: " + value).toArray(String[]::new);
  }

  /** A question with a list of card names that has `length` letters and a few more. */
  private static void longList(Path folder, int length) throws IOException {
    for (int seat = 0; seat < 2; seat++) {
      ObjectNode names = Games.JSON.createObjectNode();
      names.putArray("all").add("Zz" + "n".repeat(length));
      names.putArray("mine");
      names.putArray("about").add("Land");
      tell(folder, "views-" + SEATS[seat], view(seat, 1) + ",\"names\":" + names + "\n");
    }
  }

  private static byte[] unpacked(byte[] body) throws IOException {
    try (GZIPInputStream in = new GZIPInputStream(new ByteArrayInputStream(body))) {
      return in.readAllBytes();
    }
  }

  /** All but the date and the length, which may differ between two answers that are alike. */
  private static Map<String, List<String>> headers(Answer answer) {
    Map<String, List<String>> headers = new TreeMap<>(answer.headers());
    headers.remove("Date");
    headers.remove("Content-Length");
    return headers;
  }

  // AC-1

  @Test
  void aBigAnswerIsPacked() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    longList(folder, 200_000);
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      Answer plain = servers.friend(fget("/game", secret));
      assertTrue(plain.body().length > 200_000);
      for (List<String> values : ALLOWS_GZIP) {
        Answer packed = servers.friend(fget("/game", secret, accepting(values)));
        assertEquals(200, packed.status(), values.toString());
        assertEquals("gzip", packed.header("Content-Encoding"), values.toString());
        assertEquals("Accept-Encoding", packed.header("Vary"), values.toString());
        assertEquals("" + packed.body().length, packed.header("Content-Length"));
        assertTrue(packed.body().length < plain.body().length / 10, "" + packed.body().length);
        assertArrayEquals(plain.body(), unpacked(packed.body()), values.toString());
      }
    }
  }

  // AC-2

  @Test
  void otherAnswersAreNotPacked() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    longList(folder, 200_000);
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      Answer plain = servers.friend(fget("/game", secret));
      for (List<String> values : NO_GZIP) {
        Answer sent = servers.friend(fget("/game", secret, accepting(values)));
        assertNull(sent.header("Content-Encoding"), values.toString());
        assertEquals("" + plain.body().length, sent.header("Content-Length"), values.toString());
        assertArrayEquals(plain.body(), sent.body(), values.toString());
        // Another request could get it packed, and a store on the way has to know that.
        assertEquals("Accept-Encoding", sent.header("Vary"), values.toString());
      }
      String gzip = "Accept-Encoding: gzip";

      // Without the question, which is what a page asks for every half second.
      Answer small = servers.friend(fget("/game?decision=1", secret, gzip));
      assertTrue(small.body().length < 100_000);
      assertNotPacked(servers.friend(fget("/game?decision=1", secret)), small);

      // Refusals, which look the same whatever was sent.
      for (String with : new String[] {null, "x".repeat(43)}) {
        Answer refused = servers.friend(fget("/game", with, gzip));
        assertEquals(403, refused.status());
        assertEquals(BAD, refused.text());
        assertNotPacked(servers.friend(fget("/game", with)), refused);
      }

      // The owner's port, and on the friends' port the page, which is long too.
      Answer owners = servers.ask(get("/game?as=Ada", gzip));
      assertTrue(owners.body().length > 200_000);
      assertNotPacked(servers.ask(get("/game?as=Ada")), owners);
      Answer page = servers.friend(fget("/", null, gzip));
      assertTrue(page.body().length > 100_000);
      assertNotPacked(servers.friend(fget("/", null)), page);
      assertNotPacked(servers.ask(get("/")), servers.ask(get("/", gzip)));
    }
  }

  private static void assertNotPacked(Answer without, Answer with) {
    assertEquals(without.status(), with.status());
    assertEquals(headers(without), headers(with));
    assertNull(with.header("Content-Encoding"));
    assertNull(with.header("Vary"));
    assertArrayEquals(without.body(), with.body());
  }

  // Spec 107, section 4: larger than 100,000 bytes, and no less.
  @Test
  void packedFromOneByteOver() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    int length = 90_000;
    try (Servers servers = serve(folder)) {
      // The first game shows how much there is beside the name.
      for (int size : new int[] {0, 100_000, 100_001}) {
        longList(folder, length);
        startFriend(servers, 1);
        String secret = servers.secret();
        Answer sent = servers.friend(fget("/game", secret, "Accept-Encoding: gzip"));
        boolean packed = sent.header("Content-Encoding") != null;
        int is = packed ? unpacked(sent.body()).length : sent.body().length;
        if (size != 0) {
          assertEquals(size, is);
          assertEquals(size > 100_000, packed, "" + size);
        }
        length += (size == 0 ? 100_000 : 100_001) - is;
        assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
        untilOver(servers);
      }
    }
  }

  // AC-3

  @Test
  void aPackedAnswerKeepsItsHeaders() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    longList(folder, 200_000);
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      // The short answer is the one that has not changed.
      Answer small = servers.friend(fget("/game?decision=1", secret));
      Answer plain = servers.friend(fget("/game", secret));
      Answer packed = servers.friend(fget("/game", secret, "Accept-Encoding: gzip"));
      assertEquals("no-store", small.header("Cache-Control"));
      assertTrue(small.header("Content-Security-Policy").startsWith("default-src 'none'"));

      Map<String, List<String>> expected = headers(small);
      expected.put("Vary", List.of("Accept-Encoding"));
      assertEquals(expected, headers(plain));
      expected.put("Content-Encoding", List.of("gzip"));
      assertEquals(expected, headers(packed));
    }
  }

  // Spec 094

  private static String control(String game, boolean on) {
    return Games.JSON.createObjectNode().put("game", game).put("on", on).toString();
  }

  private static String own(String as, String game, boolean on) {
    return Games.JSON.createObjectNode().put("as", as).put("game", game).put("on", on).toString();
  }

  private static String switched(Path folder, String name) throws IOException {
    Path file = folder.resolve("decks/control-" + name);
    return Files.exists(file) ? Files.readString(file) : "";
  }

  @Test
  void fullControlForAFriend() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      String id = id(servers);
      ObjectNode mine = json(servers.ask(get("/game?as=Ada")));
      ObjectNode theirs = json(servers.friend(fget("/game", secret)));
      assertFalse(mine.get("seat").get("fullControl").asBoolean(true));
      assertFalse(theirs.get("seat").get("fullControl").asBoolean(true));

      // The friend's switch, and nothing on the owner's page is another.
      assertEquals(
          error(""), servers.friend(fpost("/control", control("friend-1", true), secret)).text());
      assertEquals("control on\n", switched(folder, "Ben"));
      assertEquals(mine, json(servers.ask(get("/game?as=Ada"))));
      ObjectNode on = theirs.deepCopy();
      ((ObjectNode) on.get("seat")).put("fullControl", true);
      assertEquals(on, json(servers.friend(fget("/game", secret))));
      assertEquals(
          error(""), servers.friend(fpost("/control", control("friend-1", false), secret)).text());
      assertEquals(theirs, json(servers.friend(fget("/game", secret))));

      // And the owner's, of which the friend's page shows nothing.
      assertEquals(error(""), servers.ask(post("/control", own("Ada", id, true))).text());
      assertEquals("control on\n", switched(folder, "Ada"));
      assertEquals(theirs, json(servers.friend(fget("/game", secret))));
      assertTrue(
          json(servers.ask(get("/game?as=Ada"))).get("seat").get("fullControl").asBoolean(false));
      String switches = switched(folder, "Ben");

      // Another game, the other seat, and a seat that is named: only one's own.
      for (String game : List.of("friend-2", id, "")) {
        assertEquals(
            error(PersonTest.NO_SEAT),
            servers.friend(fpost("/control", control(game, true), secret)).text(),
            game);
      }
      assertEquals(
          error(PersonTest.NO_SEAT), servers.ask(post("/control", own("Ben", id, true))).text());
      assertEquals(switches, switched(folder, "Ben"));
      String claim = own("Ada", "friend-1", false);
      assertEquals(error(""), servers.friend(fpost("/control", claim, secret)).text());
      assertEquals("control on\n", switched(folder, "Ada"));
      assertEquals(switches + "control off\n", switched(folder, "Ben"));
      switches = switched(folder, "Ben");

      // No secret, a wrong one, without the header, and with a body that is none.
      String body = control("friend-1", true);
      for (String with : new String[] {null, "x".repeat(43), secret + "x"}) {
        Answer refused = servers.friend(fpost("/control", body, with));
        assertEquals(403, refused.status(), with);
        assertEquals(BAD, refused.text());
      }
      List<String> bare = friendsHeaders(secret);
      bare.remove("X-Magic-Table: 1");
      Answer refused = servers.friend(post("/control", body, bare));
      assertEquals(403, refused.status());
      assertEquals("Forbidden.", refused.text());
      for (String none : List.of("[", "", "{}", "{\"game\":\"friend-1\",\"on\":\"true\"}")) {
        assertEquals(400, servers.friend(fpost("/control", none, secret)).status(), none);
      }
      assertEquals(404, servers.friend(fget("/control", secret)).status());
      assertEquals(switches, switched(folder, "Ben"));

      // A table that does not take it.
      tell(folder, "nocontrol", "");
      assertEquals(
          error("The table did not take it. Try again."),
          servers.friend(fpost("/control", body, secret)).text());
      assertFalse(
          json(servers.friend(fget("/game", secret))).get("seat").get("fullControl").asBoolean());

      // An old link.
      assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
      untilOver(servers);
      assertEquals(error(""), servers.ask(post("/link", "{}")).text());
      assertNotEquals(secret, servers.secret());
      Answer old = servers.friend(fpost("/control", body, secret));
      assertEquals(403, old.status());
      assertEquals(BAD, old.text());
    }
  }

  // AC-9

  @Test
  void theLinkDecidesTheSeat() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      String id = id(servers);
      ObjectNode theirs = json(servers.friend(fget("/game", secret)));
      assertEquals("Ben", theirs.get("seat").get("name").asString());
      for (String request :
          List.of(
              fget("/game?as=Ada", secret),
              fget("/game?as=Ada&game=" + id + "&id=" + id, secret),
              fget("/game", secret, "X-Forwarded-Port: " + servers.port()),
              fget("/game", secret, "X-Forwarded-Host: 127.0.0.1:" + servers.port()),
              fget("/game", secret, "Forwarded: host=127.0.0.1:" + servers.port()),
              fget("/game", secret, "Tailscale-User-Login: owner@example.com"),
              fget("/game", secret, "Tailscale-User-Name: Ada"))) {
        assertEquals(theirs, json(servers.friend(request)), request);
      }
      // A Host with the owner's port is not the friends' Host, and is refused.
      Answer owners =
          servers.friend(
              get("/game", "Host: 127.0.0.1:" + servers.port(), "X-Magic-Seat: " + secret));
      assertEquals(403, owners.status());
      assertEquals("Forbidden.", owners.text());
      // The owner's answers for the friend's seat, and the friend's for the owner's.
      String claim = ownBody("Ada", "friend-1", 1, "#0");
      assertEquals(
          error(""), servers.friend(fpost("/answer?as=Ada&game=" + id, claim, secret)).text());
      until("their answer", () -> Files.exists(folder.resolve("decks/answers-Ben")));
      assertFalse(Files.exists(folder.resolve("decks/answers-Ada")));
      // On the owner's port the link means nothing.
      for (String query : List.of("", "?as=Ada", "?as=Ben", "?as=Nobody")) {
        assertEquals(
            servers.ask(get("/game" + query)).text(),
            servers.ask(get("/game" + query, "X-Magic-Seat: " + secret)).text(),
            query);
      }
      for (String path : List.of("/answer", "/concede")) {
        List<String> headers = new ArrayList<>(WebTest.PAGE);
        headers.add("X-Magic-Seat: " + secret);
        assertEquals(
            error(PersonTest.NO_SEAT),
            servers.ask(post(path, ownBody("Ben", id, 2, "#0"), headers)).text(),
            path);
      }
      assertTrue(servers.options().get("running").asBoolean());
    }
  }

  // AC-10

  /** Status, headers without Date, and body. */
  private static String sameButDate(Answer answer) {
    Map<String, List<String>> headers = new TreeMap<>(answer.headers());
    headers.remove("Date");
    return answer.status() + " " + headers + " " + answer.text();
  }

  private static List<String> badRequests(String old) {
    String other = "x".repeat(43);
    List<String> all = new ArrayList<>();
    for (String[] route :
        new String[][] {{"/game", null}, {"/answer", body(1, "#0")}, {"/concede", "{}"}}) {
      List<List<String>> links = new ArrayList<>();
      for (String bad : new String[] {other, "abc", other + "x", old, ""}) {
        links.add(List.of("X-Magic-Seat: " + bad));
      }
      links.add(List.of());
      links.add(List.of("X-Magic-Seat: " + other, "X-Magic-Seat: " + other));
      for (List<String> link : links) {
        if (route[1] == null) {
          List<String> headers = new ArrayList<>(List.of("Host: " + HOST));
          headers.addAll(link);
          all.add(get(route[0], headers.toArray(String[]::new)));
        } else {
          List<String> headers = friendsHeaders(null);
          headers.addAll(link);
          all.add(post(route[0], route[1], headers));
        }
      }
    }
    return all;
  }

  @Test
  void everyBadLinkIsRefusedAlike() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      Map<String, String> answers = new TreeMap<>();
      // No game yet: the link of a game before is one of this test's own.
      for (String request : badRequests("y".repeat(43))) {
        answers.put(request, sameButDate(servers.friend(request)));
      }
      startFriend(servers, 1);
      String old = servers.secret();
      assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
      untilOver(servers);
      assertEquals(error(""), servers.ask(post("/link", "{}")).text());
      startFriend(servers, 1);
      String secret = servers.secret();
      assertNotEquals(old, secret);
      for (String request : badRequests(old)) {
        answers.put(request, sameButDate(servers.friend(request)));
      }
      // The secret is read from its header only.
      for (String name : List.of("X-Magic-Seat", "x-magic-seat", "seat", "secret", "link")) {
        for (String request :
            List.of(
                fget("/game?" + name + "=" + secret, null),
                post("/answer?" + name + "=" + secret, body(1, "#0"), friendsHeaders(null)),
                post("/concede?" + name + "=" + secret, "{}", friendsHeaders(null)))) {
          answers.put(request, sameButDate(servers.friend(request)));
        }
      }
      // Two headers, one of them right.
      for (List<String> two :
          List.of(
              List.of("X-Magic-Seat: " + secret, "X-Magic-Seat: " + secret),
              List.of("X-Magic-Seat: " + secret, "X-Magic-Seat: x"),
              List.of("X-Magic-Seat: x", "X-Magic-Seat: " + secret))) {
        List<String> headers = friendsHeaders(null);
        headers.addAll(two);
        answers.put(
            post("/concede", "{}", headers),
            sameButDate(servers.friend(post("/concede", "{}", headers))));
      }
      answers.values().forEach(a -> assertTrue(a.startsWith("403 "), a));
      answers.values().forEach(a -> assertTrue(a.endsWith(" " + BAD), a));
      assertEquals(
          1,
          answers.values().stream().distinct().count(),
          "" + answers.values().stream().distinct().toList());
      assertTrue(servers.options().get("running").asBoolean());
      // No body comes. A server that asked for it would not answer before the test gives up.
      for (String path : List.of("/answer", "/concede")) {
        for (String length : List.of("100", "4097", "x")) {
          List<String> headers = friendsHeaders("x".repeat(43));
          headers.add("Content-Length: " + length);
          headers.add("Expect: 100-continue");
          Answer refused = servers.friend(request("POST " + path, headers.toArray(String[]::new)));
          if (!length.equals("x")) {
            assertEquals(403, refused.status(), path + length);
            assertEquals(BAD, refused.text());
          }
        }
        // And a right link gets the checks of size and JSON.
        List<String> headers = friendsHeaders(secret);
        headers.add("Content-Length: 4097");
        headers.add("Expect: 100-continue");
        assertEquals(
            413, servers.friend(request("POST " + path, headers.toArray(String[]::new))).status());
        assertEquals(
            413,
            servers
                .friend(request("POST " + path, friendsHeaders(secret).toArray(String[]::new)))
                .status());
        assertEquals(400, servers.friend(fpost(path, "[", secret)).status());
      }
      assertTrue(servers.options().get("running").asBoolean());
    }
  }

  /**
   * What went wrong inside is not the friend's to read. The fault is in a second table that nobody
   * plays, so only the friend's requests meet it, and the game's own thread goes on.
   */
  @Test
  void aFaultTellsAFriendNothing() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      // It says that it is on, and has no process and no seat that was ever asked.
      Table broken =
          new Table(
              folder,
              1,
              new Table.Player("Ada", "me", "zzada_deck"),
              new Table.Player("Ben", "friend", "zzben_deck"),
              null);
      set(broken, "id", "x");
      Object playing = PersonTest.field(servers.launcher(), "playing");
      List<String> said = new ArrayList<>();
      // The game that is on, for the friend. The set's own thread has its table already.
      synchronized (servers.launcher()) {
        set(servers.launcher(), "playing", broken);
        set(servers.launcher(), "friendsGame", broken);
      }
      try {
        for (String request :
            List.of(
                fget("/game", secret),
                fpost("/answer", body(1, "#0"), secret),
                fpost("/concede", concede("friend-1"), secret))) {
          Answer fault = servers.friend(request);
          said.add(fault.status() + " " + fault.text());
        }
      } finally {
        synchronized (servers.launcher()) {
          set(servers.launcher(), "playing", playing);
          set(servers.launcher(), "friendsGame", playing);
        }
      }
      assertEquals(Collections.nCopies(3, "500 Something went wrong."), said);
      // The game is on, and the link still works.
      assertTrue(servers.launcher().options().get("running").asBoolean());
      assertTrue(json(servers.friend(fget("/game", secret))).get("live").asBoolean());
      assertEquals(error(""), servers.friend(fpost("/answer", body(1, "#0"), secret)).text());
    }
  }

  private static void set(Object of, String name, Object value)
      throws ReflectiveOperationException {
    Field field = of.getClass().getDeclaredField(name);
    field.setAccessible(true);
    field.set(of, value);
  }

  /** The page's two numbers: the pictures it has, and the question. */
  @Test
  void theFriendsPortReadsFromAndDecision() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      until(
          "both pictures",
          () -> servers.launcher().shownToFriend(secret, 0, 0).get("frames").size() == 2);
      ObjectNode all = json(servers.friend(fget("/game", secret)));
      assertEquals(2, all.get("frames").size());
      assertTrue(all.get("seat").has("view"), all.toString());
      ObjectNode rest = json(servers.friend(fget("/game?from=1&decision=1", secret)));
      assertEquals(1, rest.get("frames").size(), rest.toString());
      assertEquals(all.get("frames").get(1), rest.get("frames").get(0));
      assertFalse(rest.get("seat").has("view"), rest.toString());
    }
  }

  /** The link was right when the headers came, and is not by the time the body has. */
  @Test
  void aLinkThatEndsWhileTheBodyComesIsRefused() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      String body = body(1, "#0");
      List<String> headers = friendsHeaders(secret);
      headers.add("Content-Length: " + body.length());
      headers.add("Expect: 100-continue");
      String head =
          request("POST /answer", headers.toArray(String[]::new))
              .replace("%PORT%", "" + servers.friendPort());
      try (Socket socket = new Socket("127.0.0.1", servers.friendPort())) {
        socket.setSoTimeout(5000);
        socket.getOutputStream().write(head.getBytes(StandardCharsets.UTF_8));
        // Asked for the body, so the link has been checked.
        assertTrue(line(socket.getInputStream()).startsWith("HTTP/1.1 100"));
        ((Invitation) PersonTest.field(servers.launcher(), "invitation")).close();
        socket.getOutputStream().write(body.getBytes(StandardCharsets.UTF_8));
        String said =
            new String(socket.getInputStream().readAllBytes(), StandardCharsets.ISO_8859_1);
        assertTrue(said.contains("HTTP/1.1 403 "), said);
        assertTrue(said.endsWith(BAD), said);
      }
    }
  }

  // AC-13

  /** The app as the person runs it, but for the ports. It stops when its stdin closes. */
  static final class Child {
    public static void main(String[] args) throws Exception {
      Path folder = Path.of(args[0]);
      int port = Integer.parseInt(args[1]);
      Launcher launcher = new Launcher(folder, new Pilots(folder, null), ADDRESS);
      var app = ViewerApp.start(folder, launcher, ADDRESS, port + 1, port, port);
      System.out.println("ready");
      System.in.readAllBytes();
      launcher.close();
      app.close();
      System.exit(0);
    }
  }

  @Test
  void theSecretIsNeverWritten() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    Process app = null;
    int port = 0;
    StringBuilder printed = new StringBuilder();
    try {
      for (int again = 3; app == null; again--) {
        port = WebTest.freePorts(2);
        Process process =
            new ProcessBuilder(
                    Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                    "-cp",
                    System.getProperty("java.class.path"),
                    Child.class.getName(),
                    folder.toString(),
                    "" + port)
                .redirectError(folder.resolveSibling("errors").toFile())
                .start();
        if ("ready".equals(ViewerAppTest.lines(process).readLine())) {
          app = process;
        } else {
          assertTrue(again > 0, Files.readString(folder.resolveSibling("errors")));
          process.destroyForcibly().waitFor();
        }
      }
      int mine = port;
      Servers servers = new Servers(null, null, mine, mine + 1, HOST);
      startFriend(servers, 1);
      String link = servers.options().get("link").asString();
      String secret = servers.secret();
      for (String request : badRequests(secret.substring(1) + "x")) {
        servers.friend(request);
      }
      servers.friend(fpost("/answer", "[", secret));
      servers.friend(fget("/game?from=x", secret));
      answerAll(servers, secret, 1);
      assertEquals(200, servers.friend(fget("/game", secret)).status());
      app.getOutputStream().close();
      printed.append(new String(app.getInputStream().readAllBytes(), StandardCharsets.UTF_8));
      assertTrue(app.waitFor(30, TimeUnit.SECONDS));
      assertEquals(ADDRESS + "/#seat=" + secret, link);
      printed.append(Files.readString(folder.resolveSibling("errors")));
      assertTrue(printed.toString().contains("Game 1: Ada"), printed.toString());
      assertFalse(printed.toString().contains(secret), "printed");
      int searched = 0;
      try (Stream<Path> files = Files.walk(folder)) {
        for (Path file : files.filter(Files::isRegularFile).toList()) {
          byte[] bytes = Files.readAllBytes(file);
          if (file.toString().endsWith(".gz")) {
            bytes =
                TableTest.replayOf(file.getParent()).toString().getBytes(StandardCharsets.UTF_8);
          }
          assertFalse(new String(bytes, StandardCharsets.ISO_8859_1).contains(secret), "" + file);
          searched++;
        }
      }
      assertTrue(searched > 20, "" + searched);
      for (String name : List.of("args", "env", "command", "classpath", "stdin")) {
        assertTrue(Files.exists(folder.resolve("decks/" + name)), name);
      }
    } finally {
      if (app != null) {
        // Its stdin first, also after a failure: it ends its game before the folder goes.
        try {
          app.getOutputStream().close();
        } catch (IOException e) {
          // It is gone.
        }
        if (!app.waitFor(10, TimeUnit.SECONDS)) {
          app.destroyForcibly().waitFor();
        }
      }
    }
    Invitation invitation = new Invitation(ADDRESS);
    assertEquals("an invitation", invitation.toString());
    assertEquals("an invitation", "" + invitation);
  }

  // AC-18

  @Test
  void twoPeoplePlayAGame() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      Path folder = friendly(temp.resolve("friend" + friend));
      try (Servers servers = serve(folder)) {
        startFriend(servers, friend);
        String secret = servers.secret();
        String[] stdin = Files.readString(folder.resolve("decks/stdin")).split("\n");
        assertTrue(stdin[2].matches("[0-9a-f]{16} 1 2"), stdin[2]);
        assertNull(PersonTest.field(PersonTest.field(servers.launcher(), "playing"), "limit"));
        // One question, answered twice at the same moment: the first counts.
        String request = fpost("/answer", body(1, "#0"), secret);
        ExecutorService pool = Executors.newFixedThreadPool(2);
        try {
          List<Future<String>> both =
              pool.invokeAll(
                  List.of(
                      () -> servers.friend(request).text(), () -> servers.friend(request).text()));
          List<String> said = new ArrayList<>();
          for (Future<String> each : both) {
            said.add(each.get(30, TimeUnit.SECONDS));
          }
          assertEquals(List.of(error(""), error(PersonTest.GONE)), said.stream().sorted().toList());
        } finally {
          pool.shutdownNow();
        }
        assertEquals(
            error(""),
            servers.ask(post("/answer", ownBody(SEATS[1 - friend], id(servers), 1, "#0"))).text());
        untilAsked(servers, secret, friend, 2);
        assertEquals(error(""), servers.friend(fpost("/answer", body(2, "#0"), secret)).text());
        assertEquals(
            error(""),
            servers.ask(post("/answer", ownBody(SEATS[1 - friend], id(servers), 2, "#0"))).text());
        untilOver(servers);
        for (String seat : SEATS) {
          assertEquals("1 #0\n2 #0\n", Files.readString(folder.resolve("decks/answers-" + seat)));
        }
        ObjectNode over = json(servers.friend(fget("/game", secret)));
        assertEquals("Ada wins on turn 9", over.get("result").asString());
        assertFalse(over.get("live").asBoolean());
        // The owner sees all of it now, as today.
        ObjectNode mine = json(servers.ask(get("/game?as=" + SEATS[1 - friend])));
        assertTrue(mine.toString().contains(mark(friend) + " Card"), mine.toString());
        Path game = folder.resolve("games").resolve(mine.get("id").asString());
        assertEquals("Ada", TableTest.summary(game).get("winner").asString());
        assertTrue(mine.has("label"));
      }
    }
  }

  // AC-22

  private static void assertNoCoach(Answer answer) {
    assertNull(json(answer).findValue("coach"), answer.text());
  }

  @Test
  void noCoachForAFriend() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    try (Servers servers = serve(folder)) {
      String secret;
      for (int again = 3; ; again--) {
        assertEquals(error(""), servers.start("me", "friend"));
        secret = servers.secret();
        // Before the table is ready.
        assertNoCoach(servers.friend(fget("/game", secret)));
        String link = secret;
        until(
            "the questions, or an error",
            () -> {
              try {
                return TableTest.portTaken(servers.options().get("error").asString())
                    || asked(servers, link, 1, 1);
              } catch (IOException e) {
                return false;
              }
            });
        if (again == 0 || !TableTest.portTaken(servers.options().get("error").asString())) {
          break;
        }
      }
      for (String query : List.of("", "?coach=1", "?coach=Ben&from=0")) {
        Answer answer = servers.friend(fget("/game" + query, secret));
        assertNoCoach(answer);
        assertEquals(servers.friend(fget("/game", secret)).text(), answer.text(), query);
      }
      Answer unknown = servers.friend(fpost("/nothing", "{}", secret));
      for (String path : List.of("/coach", "/coach?as=Ben")) {
        Answer coach = servers.friend(fpost(path, "{\"as\":\"Ben\"}", secret));
        assertEquals(sameButDate(unknown), sameButDate(coach), path);
      }
      String stale = "{\"game\":\"friend-1\",\"decision\":9,\"answer\":\"#0\",\"coach\":\"ai\"}";
      for (String path : List.of("/answer", "/answer?coach=ai")) {
        assertEquals(
            error(PersonTest.GONE), servers.friend(fpost(path, stale, secret)).text(), path);
      }
      String right = "{\"game\":\"friend-1\",\"decision\":1,\"answer\":\"#0\",\"coach\":\"ai\"}";
      assertEquals(error(""), servers.friend(fpost("/answer?coach=ai", right, secret)).text());
      assertNoCoach(servers.friend(fget("/game", secret)));
      assertEquals(
          error(""),
          servers
              .friend(
                  fpost("/concede?coach=ai", "{\"game\":\"friend-1\",\"coach\":true}", secret))
              .text());
      untilOver(servers);
      assertNoCoach(servers.friend(fget("/game?coach=1", secret)));
    }
  }

  @Test
  void noDecksForAFriend() throws Exception {
    Path folder = friendly(temp.resolve("folder"));
    Path mine = folder.resolve("decks/mine/standard/zzsecret.txt");
    Files.createDirectories(mine.getParent());
    Files.writeString(mine, "60 Mountain\nzzcard\n");
    String check = "{\"format\":\"any\",\"text\":\"60 Mountain\"}";
    String save =
        "{\"format\":\"standard\",\"name\":\"zzsecret\",\"text\":\"60 Island\",\"was\":\"\"}";
    try (Servers servers = serve(folder)) {
      // The owner's port has them, with a friend's port beside it.
      assertTrue(servers.ask(get("/decks")).text().contains("zzsecret"));
      startFriend(servers, 1);
      String secret = servers.secret();
      List<String> requests = new ArrayList<>();
      for (String with : new String[] {secret, null}) {
        for (String path :
            List.of(
                "/decks",
                "/deck",
                "/deck?id=mine/standard/zzsecret",
                "/deck?id=red",
                "/check",
                "/save")) {
          requests.add(fget(path, with));
        }
        for (String path : List.of("/check", "/save", "/decks", "/deck")) {
          requests.add(fpost(path, path.equals("/save") ? save : check, with));
          // Longer than the friend's port ever takes: it is not found before it is measured.
          requests.add(fpost(path, check + " ".repeat(5000), with));
        }
      }
      for (String request : requests) {
        Answer answer = servers.friend(request);
        String about = request.lines().findFirst().orElse("");
        assertEquals("404 Not found.", answer.status() + " " + answer.text(), about);
      }
      for (String path : List.of("/answer", "/concede")) {
        Answer answer = servers.friend(fpost(path, check + " ".repeat(5000), secret));
        assertEquals("413 Too large.", answer.status() + " " + answer.text(), path);
      }
      assertEquals("60 Mountain\nzzcard\n", Files.readString(mine));
      assertEquals(Map.of(), DecksTest.runs(folder, "pid"));
    }
  }

  /** The app with friends and pictures, on two ports of its own. */
  private record Pictured(WebServer server, Launcher launcher, Pictures pictures, int port)
      implements AutoCloseable {
    Answer ask(String request) throws IOException {
      return WebTest.ask(port, request.replace("%PORT%", "" + port));
    }

    Answer friend(String request) throws IOException {
      return WebTest.ask(port + 1, request.replace("%PORT%", "" + (port + 1)));
    }

    ObjectNode theirs(String secret) throws IOException {
      return json(friend(fget("/game", secret)));
    }

    String start(String ada, String ben) throws IOException, InterruptedException {
      until(
          "no game",
          () -> {
            return !launcher.options().get("running").asBoolean();
          });
      String said = ask(post("/start", set(ada, ben, "zzada_deck", "zzben_deck"))).text();
      assertEquals(error(""), said);
      JsonNode link = launcher.options().get("link");
      return link == null ? null : link.asString().substring(link.asString().indexOf('=') + 1);
    }

    @Override
    public void close() throws InterruptedException {
      launcher.close();
      pictures.close();
      server.stop();
      server.destroy();
    }
  }

  private static Pictured pictured(Path folder, PicturesTest.Scryfall net) throws IOException {
    Pictures pictures = new Pictures(folder, net, Clock.systemUTC(), 0);
    Launcher launcher = new Launcher(folder, new Pilots(folder, null), ADDRESS, pictures);
    for (int again = 3; ; again--) {
      int port = WebTest.freePorts(2);
      WebServer server =
          new Web(folder, null, launcher, pictures, ADDRESS).server(port, port + 1).getWebServer();
      try {
        server.start();
        return new Pictured(server, launcher, pictures, port);
      } catch (RuntimeException e) {
        // Another program took one of the two between.
        server.destroy();
        if (again == 0) {
          throw e;
        }
      }
    }
  }

  /** The stand-in with decks that have the cards that are in the hands. */
  private Path pictureFolder(String name) throws IOException {
    Path folder = friendly(temp.resolve(name));
    Files.writeString(folder.resolve("decks/zzada_deck.txt"), "1 Qada Card\n59 Mountain\n");
    Files.writeString(folder.resolve("decks/zzben_deck.txt"), "1 Qben Card\n59 Mountain\n");
    return folder;
  }

  private static PicturesTest.Scryfall scryfall() {
    PicturesTest.Scryfall net = new PicturesTest.Scryfall();
    List.of("Qada Card", "Qben Card", "Mountain").forEach(net::knows);
    return net;
  }

  /** Everything of an answer but the time. */
  private static String dated(Answer answer) {
    Map<String, List<String>> headers = new TreeMap<>(String.CASE_INSENSITIVE_ORDER);
    headers.putAll(answer.headers());
    headers.remove("Date");
    return answer.status() + " " + headers + " " + answer.text();
  }

  // AC-6 of spec 074
  @Test
  void picturesNeedTheLink() throws Exception {
    PicturesTest.Scryfall net = scryfall();
    Path written = pictureFolder("folder");
    // As a person may write it.
    Files.writeString(written.resolve("decks/zzada_deck.txt"), "1 qada card\n59 Mountain\n");
    try (Pictured app = pictured(written, net)) {
      String none = dated(app.friend(fget("/game", null)));
      assertTrue(none.startsWith("403 ") && none.endsWith(BAD), none);
      assertEquals(none, dated(app.friend(fget("/picture/" + "0".repeat(32), null))));
      String old = app.start("me", "friend");
      until(
          "the friend's picture",
          () -> {
            try {
              return app.theirs(old).path("pictures").has("Qben Card");
            } catch (IOException e) {
              return false;
            }
          });
      // All of both decks, asked for at once.
      assertEquals(List.of("Mountain", "Qben Card", "qada card"), net.asked.get(0).names());
      ObjectNode theirs = app.theirs(old);
      // Only names of the cards in this answer: nothing of the owner's deck.
      for (String name : theirs.get("pictures").propertyNames()) {
        assertTrue(theirs.get("cards").has(name), name);
      }
      assertFalse(theirs.toString().contains("Qada"), theirs.toString());
      String key = theirs.get("pictures").get("Qben Card").asString();
      Answer picture = app.friend(fget("/picture/" + key, old));
      assertEquals(200, picture.status());
      assertEquals(List.of("no-store"), picture.headers().get("Cache-Control"));
      assertEquals(List.of("image/webp"), picture.headers().get("Content-Type"));
      assertTrue(picture.text().startsWith("RIFF....WEBP"), picture.text());
      for (List<String> with :
          List.of(
              List.<String>of(),
              List.of("X-Magic-Seat: "),
              List.of("X-Magic-Seat: " + "x".repeat(43)),
              List.of("X-Magic-Seat: " + old, "X-Magic-Seat: " + old))) {
        List<String> headers = new ArrayList<>(List.of("Host: " + HOST));
        headers.addAll(with);
        for (String path : List.of("/picture/" + key, "/picture/nothing", "/picture/", "/game")) {
          String request = get(path, headers.toArray(String[]::new));
          assertEquals(none, dated(app.friend(request)), path + " " + with);
        }
      }
      // A key of the owner's for a card that the friend has not seen is no more than a wrong one.
      until(
          "the owner's picture",
          () -> ownerKnows(app, "Qada Card"));
      JsonNode mine = json(app.ask(get("/game?as=Ada"))).get("pictures").get("Qada Card");
      // By the pilots of this answer the owner's page is known to be in a game with a friend, and
      // the picture that was fetched at the start is theirs at once, however the deck wrote it.
      String pilots = json(app.ask(get("/game?as=Ada"))).get("pilots").toString();
      assertTrue(pilots.contains("a friend"), pilots);
      assertEquals(200, app.ask(get("/picture/" + mine.asString())).status());
      Answer owners = app.friend(fget("/picture/" + mine.asString(), old));
      assertEquals(404, owners.status());
      assertEquals(dated(app.friend(fget("/picture/" + "0".repeat(32), old))), dated(owners));
      // After the game the link works on, and there is no picture until the next one (spec 080).
      assertEquals(error(""), app.ask(post("/stop", "{}")).text());
      until("over", () -> !app.launcher().options().get("running").asBoolean());
      assertEquals(404, app.friend(fget("/picture/" + key, old)).status());
      assertEquals(old, app.start("me", "friend"));
    }
  }

  /** Whether the owner's page has the card's text. A hand names it earlier, without a picture. */
  private static boolean ownerKnows(Pictured app, String card) {
    ObjectNode shown = app.launcher().shown("live", 0, 0, "Ada", 0);
    return shown != null && shown.path("cards").has(card);
  }

  // AC-4 of spec 074: through the app and both its ports.
  @Test
  void aCardOfNeitherDeckWaitsAlsoWhenTheFriendHasIt() throws Exception {
    List<List<Integer>> answers = new ArrayList<>();
    for (boolean both : new boolean[] {false, true}) {
      PicturesTest.Scryfall net = scryfall();
      Path folder = pictureFolder("held" + both);
      // Qada Card is in the owner's hand, and of no deck: as a card that was made during the game.
      Files.writeString(folder.resolve("decks/zzada_deck.txt"), "60 Mountain\n");
      if (both) {
        // The friend has the same card.
        tell(folder, "views-Ben", view(1, 1).replace("Qben Card", "Qada Card") + "\n");
        String pictures = picture(PersonTest.EARLY) + "\n" + picture(PersonTest.LATE) + "\n";
        tell(folder, "pictures", pictures.replace("Qben Card", "Qada Card"));
      }
      try (Pictured app = pictured(folder, net)) {
        assertFalse(app.launcher().friendGame());
        String secret = app.start("me", "friend");
        assertTrue(app.launcher().friendGame());
        String shared = both ? "Qada Card" : "Qben Card";
        until(
            "both see their cards",
            () -> {
              try {
                return app.theirs(secret).path("cards").has(shared)
                    && ownerKnows(app, "Qada Card");
              } catch (IOException e) {
                return false;
              }
            });
        assertEquals(both, app.theirs(secret).path("cards").has("Qada Card"));
        String mine =
            json(app.ask(get("/game?as=Ada"))).get("pictures").get("Qada Card").asString();
        List<Integer> got = new ArrayList<>();
        for (int i = 0; i < 2; i++) {
          got.add(app.ask(get("/picture/" + mine)).status());
          Thread.sleep(200);
        }
        answers.add(got);
        assertFalse(net.asked.toString().contains("Qada"), net.asked.toString());
        assertEquals(error(""), app.ask(post("/stop", "{}")).text());
        until("over", () -> !app.launcher().options().get("running").asBoolean());
        assertFalse(app.launcher().friendGame());
        until(
            "the picture after the game",
            () -> {
              try {
                return app.ask(get("/picture/" + mine)).status() == 200;
              } catch (IOException e) {
                return false;
              }
            });
        // A game without a friend holds nothing back.
        app.start("me", "ai");
        assertFalse(app.launcher().friendGame());
      }
    }
    assertEquals(List.of(202, 202), answers.get(0));
    assertEquals(answers.get(0), answers.get(1));
  }

  // AC-7 of spec 074
  @Test
  void noPicturesWithoutThem() throws Exception {
    // What --pictures=no gives: no Pictures at all.
    try (Servers servers = serve(pictureFolder("off"))) {
      startFriend(servers, 1);
      String secret = servers.secret();
      ObjectNode theirs = json(servers.friend(fget("/game", secret)));
      assertTrue(theirs.get("cards").has("Qben Card"), theirs.toString());
      assertFalse(theirs.has("pictures"), theirs.toString());
      Answer picture = servers.friend(fget("/picture/" + "0".repeat(32), secret));
      assertEquals(404, picture.status());
      assertEquals("Not found.", picture.text());
    }
    PicturesTest.Scryfall net = scryfall();
    Path folder = pictureFolder("ai");
    // One person alone is asked from this file.
    tell(folder, "views", view(0, 1) + "\n");
    try (Pictured app = pictured(folder, net)) {
      assertNull(app.start("me", "ai"));
      until(
          "the owner's question",
          () -> {
            ObjectNode game = app.launcher().shown("live", 0, 0, "Ada", 0);
            return game != null && game.path("seat").path("decision").asInt() == 1;
          });
      assertEquals(error(""), app.ask(post("/stop", "{}")).text());
      // Without a friend nothing is fetched until a page asks.
      assertEquals(List.of(), net.asked);
      // With one, the decks are, at the start.
      app.start("me", "friend");
      until("the decks", () -> !net.asked.isEmpty());
      assertEquals(error(""), app.ask(post("/stop", "{}")).text());
    }
    // A deck that cannot be read leaves no names, also not those of the other one.
    Path unread = pictureFolder("unread");
    Path second = unread.resolve("decks/zzben_deck.txt");
    Files.setPosixFilePermissions(second, Set.of());
    assumeFalse(Files.isReadable(second), "this user reads everything");
    PicturesTest.Scryfall none = scryfall();
    try (Pictured app = pictured(unread, none)) {
      app.start("me", "friend");
      Thread.sleep(200);
      assertEquals(List.of(), none.asked);
    }
  }

  // Spec 080

  /** Status, headers but Date, and body of what the friend asks in these ways. */
  private static List<String> theirAnswers(Pictured app, String secret) throws IOException {
    List<String> answers = new ArrayList<>();
    for (String query : List.of("", "?from=1", "?from=2&decision=1", "?decision=1")) {
      answers.add(dated(app.friend(fget("/game" + query, secret))));
    }
    return answers;
  }

  private static void untilIdle(Launcher launcher) throws InterruptedException {
    until("over", () -> !launcher.options().get("running").asBoolean());
  }

  private static void untilTheirs(Pictured app, String secret, String what) throws Exception {
    until(
        what,
        () -> {
          try {
            return app.theirs(secret).toString().contains(what);
          } catch (IOException e) {
            return false;
          }
        });
  }

  private static void untilOwners(Pictured app) throws InterruptedException {
    until(
        "the owner's question",
        () -> {
          ObjectNode game = app.launcher().shown("live", 0, 0, "Ada", 0);
          return game != null && game.path("seat").path("decision").asInt() == 1;
        });
  }

  /** A first game with Ben as the friend, which Ben gives up. Returns the secret. */
  private static String oneGame(Pictured app) throws Exception {
    String secret = app.start("me", "friend");
    untilTheirs(app, secret, "\"decision\":1");
    assertEquals(
        error(""), app.friend(fpost("/concede", concede("friend-1"), secret)).text());
    untilIdle(app.launcher());
    return secret;
  }

  private static void stop(Pictured app) throws Exception {
    assertEquals(error(""), app.ask(post("/stop", "{}")).text());
    untilIdle(app.launcher());
  }

  @Test
  void nothingAboutOtherGames() throws Exception {
    Path folder = pictureFolder("between");
    tell(folder, "views", view(0, 1) + "\n");
    try (Pictured app = pictured(folder, scryfall())) {
      String secret = oneGame(app);
      List<String> last = theirAnswers(app, secret);
      assertTrue(last.get(0).contains("\"id\":\"friend-1\",\"live\":false"), last.get(0));
      assertTrue(last.get(0).contains("Ada wins on turn"), last.get(0));
      // The owner plays against Forge's AI: while it gets ready, while it is on and after it.
      tell(folder, "slow", "1500");
      app.start("me", "ai");
      assertEquals(last, theirAnswers(app, secret));
      untilOwners(app);
      assertEquals(last, theirAnswers(app, secret));
      stop(app);
      assertEquals(last, theirAnswers(app, secret));
      // Two AIs.
      app.start("ai", "ai");
      assertEquals(last, theirAnswers(app, secret));
      stop(app);
      assertEquals(last, theirAnswers(app, secret));
      // A table for the friend that does not start, and one that is not ready, in the other seat.
      tell(folder, "early", "boom");
      app.start("friend", "me");
      untilIdle(app.launcher());
      assertEquals(last, theirAnswers(app, secret));
      Files.delete(folder.resolve("decks/early"));
      tell(folder, "slow", "20000");
      Files.deleteIfExists(folder.resolve("decks/stdin"));
      app.start("friend", "me");
      assertEquals(last, theirAnswers(app, secret));
      untilFile(folder, "stdin");
      assertEquals(last, theirAnswers(app, secret));
      stop(app);
      assertEquals(last, theirAnswers(app, secret));
      // A table that is ready and has no picture yet has not begun.
      Files.delete(folder.resolve("decks/slow"));
      Path pictures = folder.resolve("decks/pictures");
      String kept = Files.readString(pictures);
      tell(folder, "pictures", "HANG\n" + kept);
      app.start("friend", "me");
      until("begun", () -> app.launcher().shown("live", 0, 0, "Ada", 0).get("live").asBoolean());
      Thread.sleep(300);
      assertEquals(last, theirAnswers(app, secret));
      stop(app);
      tell(folder, "pictures", kept);
      // Once the next one has begun, it is what they get.
      app.start("friend", "me");
      untilTheirs(app, secret, "\"id\":\"friend-2\"");
      assertEquals("Ada", app.theirs(secret).at("/seat/name").asString());
    }
  }

  @Test
  void theHandStaysHiddenAfterwards() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      int owner = 1 - friend;
      Path folder = friendly(temp.resolve("after" + friend));
      tell(folder, "views", view(owner, 1) + "\n");
      try (Servers servers = serve(folder)) {
        startFriend(servers, friend);
        String secret = servers.secret();
        answerAll(servers, secret, friend);
        String[] seats = {"me", "me"};
        seats[friend] = "ai";
        List<String> hidden =
            List.of(mark(owner), ids(owner), "zzada", "zzben", "\"decks\"", "\"label\"");
        for (int later = 0; later < 3; later++) {
          Answer answer = servers.friend(fget("/game", secret));
          ObjectNode shown = json(answer);
          assertFalse(shown.get("live").asBoolean(), answer.text());
          assertEquals("Ada wins on turn 9", shown.get("result").asString());
          assertTrue(answer.text().contains(mark(friend) + " Card"), answer.text());
          assertNothing(answer, hidden, "after " + later + " games");
          // The owner has the same hand again in the next game, without the friend.
          assertEquals(error(""), servers.start(seats[0], seats[1]));
          until(
              "the owner's hand",
              () -> {
                ObjectNode game = servers.launcher().shown("live", 0, 0, SEATS[owner], 0);
                return game != null && game.toString().contains(mark(owner) + " Card");
              });
          assertNothing(servers.friend(fget("/game", secret)), hidden, "during game " + later);
          assertEquals(error(""), servers.ask(post("/stop", "{}")).text());
          untilOver(servers);
        }
      }
    }
    // A game whose files cannot be written is over too.
    Path folder = friendly(temp.resolve("unwritable"));
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      Files.createDirectories(TableTest.games(folder).get(0).resolve("summary.json"));
      assertEquals(
          error(""), servers.friend(fpost("/concede", concede("friend-1"), secret)).text());
      untilOver(servers);
      assertTrue(servers.options().get("error").asString().contains("summary.json"));
      ObjectNode shown = json(servers.friend(fget("/game", secret)));
      assertFalse(shown.get("live").asBoolean(), shown.toString());
      assertFalse(shown.toString().contains("Qada"), shown.toString());
    }
  }

  @Test
  void anOldAnswerDoesNotCount() throws Exception {
    Path folder = friendly(temp.resolve("old"));
    try (Servers servers = serve(folder)) {
      startFriend(servers, 1);
      String secret = servers.secret();
      assertEquals(
          error(""), servers.friend(fpost("/concede", concede("friend-1"), secret)).text());
      untilOver(servers);
      startFriend(servers, 1);
      String id = id(servers);
      assertEquals("friend-2", json(servers.friend(fget("/game", secret))).get("id").asString());
      List<String> bodies =
          new ArrayList<>(
              List.of(body(1, "#0"), "{}", "{\"decision\":1,\"answer\":\"#0\"}", "{\"game\":2}"));
      for (String game : List.of("friend-3", "friend", "", "live", id)) {
        bodies.add(body(game, 1, "#0"));
      }
      for (String body : bodies) {
        for (String path : List.of("/answer", "/concede")) {
          assertEquals(
              error(Table.NO_SEAT),
              servers.friend(fpost(path, body, secret)).text(),
              path + " " + body);
        }
      }
      assertTrue(servers.options().get("running").asBoolean());
      assertFalse(Files.exists(folder.resolve("decks/answers-Ben")));
      ObjectNode still = json(servers.friend(fget("/game", secret)));
      assertTrue(still.get("live").asBoolean(), still.toString());
      assertEquals(1, still.at("/seat/decision").asInt());
      assertEquals(
          error(""), servers.friend(fpost("/answer", body("friend-2", 1, "#0"), secret)).text());
      until("their answer", () -> Files.exists(folder.resolve("decks/answers-Ben")));
      assertEquals(
          error(""), servers.friend(fpost("/concede", concede("friend-2"), secret)).text());
      untilOver(servers);
    }
  }

  @Test
  void picturesOnlyDuringAGame() throws Exception {
    PicturesTest.Scryfall net = scryfall();
    Path folder = pictureFolder("only");
    // The card in the owner's hand is of no deck.
    Files.writeString(folder.resolve("decks/zzada_deck.txt"), "60 Mountain\n");
    tell(folder, "views", view(0, 1) + "\n");
    try (Pictured app = pictured(folder, net)) {
      // A first table that does not start leaves no game on, also with its pictures ready.
      tell(folder, "early", "boom");
      String secret = app.start("me", "friend");
      untilIdle(app.launcher());
      until("asked for", () -> net.asked.toString().contains(".webp"));
      Thread.sleep(300);
      assertFalse(app.theirs(secret).has("pictures"), app.theirs(secret).toString());
      Files.delete(folder.resolve("decks/early"));
      app.start("me", "friend");
      untilTheirs(app, secret, "\"pictures\":{\"Qben Card\"");
      String key = app.theirs(secret).get("pictures").get("Qben Card").asString();
      assertEquals(200, app.friend(fget("/picture/" + key, secret)).status());
      stop(app);
      assertNoPictures(app, secret, key);
      // Against an AI: none for the friend, and the owner has all of theirs, the link working.
      app.start("me", "ai");
      untilOwners(app);
      assertNoPictures(app, secret, key);
      assertEquals(secret, app.launcher().options().get("link").asString().split("=")[1]);
      String mine = json(app.ask(get("/game?as=Ada"))).get("pictures").get("Qada Card").asString();
      until(
          "the owner's picture",
          () -> {
            try {
              return app.ask(get("/picture/" + mine)).status() == 200;
            } catch (IOException e) {
              return false;
            }
          });
      assertTrue(net.asked.toString().contains("Qada Card"), net.asked.toString());
      assertNoPictures(app, secret, mine);
      stop(app);
      // The next game with a friend, before it has begun.
      tell(folder, "slow", "20000");
      app.start("me", "friend");
      Thread.sleep(300);
      assertNoPictures(app, secret, key);
      stop(app);
      // And once it has.
      Files.delete(folder.resolve("decks/slow"));
      app.start("me", "friend");
      untilTheirs(app, secret, "\"pictures\":{\"Qben Card\"");
      assertEquals(200, app.friend(fget("/picture/" + key, secret)).status());
    }
  }

  private static void assertNoPictures(Pictured app, String secret, String key) throws IOException {
    ObjectNode shown = app.theirs(secret);
    assertFalse(shown.has("pictures"), shown.toString());
    for (String path : List.of("/picture/" + key, "/picture/" + "0".repeat(32), "/picture/")) {
      Answer answer = app.friend(fget(path, secret));
      assertEquals("404 Not found.", answer.status() + " " + answer.text(), path);
    }
  }
}
