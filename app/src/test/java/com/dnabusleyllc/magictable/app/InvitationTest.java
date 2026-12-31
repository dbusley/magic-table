// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.FriendTest.ADDRESS;
import static com.dnabusleyllc.magictable.app.TableTest.tell;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static com.dnabusleyllc.magictable.app.TableTest.untilFile;
import static com.dnabusleyllc.magictable.app.WebTest.post;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.ResourceLock;
import org.junit.jupiter.api.parallel.Resources;
import tools.jackson.databind.node.ObjectNode;

// The app prints the end of a game, and LauncherTest reads what is printed.
@ResourceLock(Resources.SYSTEM_OUT)
class InvitationTest {
  @TempDir Path temp;

  private static String secret(String link) {
    return link.substring(link.indexOf('=') + 1);
  }

  private enum Ending {
    WIN,
    FRIEND_CONCEDES,
    OWNER_CONCEDES,
    STOP,
    LOST_SEAT
  }

  @Test
  void endsWithTheGame() throws Exception {
    aLinkByItself();
    for (Ending ending : Ending.values()) {
      afterAGame(ending);
    }
    atOnce();
  }

  private static void aLinkByItself() {
    Invitation link = new Invitation(ADDRESS);
    assertTrue(link.link().matches(ADDRESS + "/#seat=[A-Za-z0-9_-]{43}"), link.link());
    String secret = secret(link.link());
    assertTrue(link.opens(secret));
    for (String wrong : new String[] {"", "x", secret.substring(1), secret + "x", "x".repeat(43)}) {
      assertFalse(link.opens(wrong), wrong);
    }
    link.close();
    assertFalse(link.opens(secret));
    assertFalse(secret.equals(secret(new Invitation(ADDRESS).link())), "each has its own secret");
  }

  private static Launcher friends(Path folder) {
    return new Launcher(folder, new Pilots(folder, null), ADDRESS);
  }

  private static String start(Launcher launcher, String ada, String ben) {
    return launcher.start(LauncherTest.json(FriendTest.set(ada, ben, "zzada_deck", "zzben_deck")));
  }

  private static String linkOf(Launcher launcher) {
    var link = launcher.options().get("link");
    return link == null ? null : secret(link.asString());
  }

  private static boolean running(Launcher launcher) {
    return launcher.options().get("running").asBoolean();
  }

  private static int decision(ObjectNode shown) {
    return shown == null ? -1 : shown.path("seat").path("decision").asInt();
  }

  /** A game in which Ben is the friend, up to the questions of both. Returns the secret. */
  private static String playing(Launcher launcher) throws InterruptedException {
    assertEquals("", start(launcher, "me", "friend"));
    String secret = linkOf(launcher);
    until("the questions", () -> asked(launcher, secret, 1));
    return secret;
  }

  private static boolean asked(Launcher launcher, String secret, int question) {
    return decision(launcher.shownToFriend(secret, 0, 0)) == question
        && decision(launcher.shown("live", 0, 0, "Ada", 0)) == question;
  }

  private interface Scenario {
    void run(Path folder, Launcher launcher) throws Exception;
  }

  /** Again, if another process took the stand-in's port, as in LauncherTest. */
  private void with(String name, Scenario scenario) throws Exception {
    for (int again = 3; ; again--) {
      Path folder = FriendTest.friendly(temp.resolve(name + again));
      Launcher launcher = friends(folder);
      try {
        scenario.run(folder, launcher);
        return;
      } catch (Exception | AssertionError e) {
        String error = launcher.options().get("error").asString();
        if (again == 0 || !TableTest.portTaken(error)) {
          throw e;
        }
      } finally {
        launcher.close();
      }
    }
  }

  private void afterAGame(Ending ending) throws Exception {
    with(ending.name(), (folder, launcher) -> afterAGame(ending, folder, launcher));
  }

  private void afterAGame(Ending ending, Path folder, Launcher launcher) throws Exception {
    if (ending == Ending.LOST_SEAT) {
      // Lost after the first question, so the table has a picture.
      Path views = folder.resolve("decks/views-Ben");
      tell(folder, "views-Ben", Files.readAllLines(views).get(0) + "\nEXIT\n");
    }
    String secret = playing(launcher);
    switch (ending) {
      case WIN -> {
        for (int question = 1; question <= 2; question++) {
          int asked = question;
          until("question " + asked, () -> asked(launcher, secret, asked));
          String id = launcher.shown("live", 0, 0).get("id").asString();
          assertEquals("", launcher.answerFriend(secret, "friend-1", question, "#0"));
          assertEquals("", launcher.answer("Ada", id, question, "#0"));
        }
      }
      case FRIEND_CONCEDES -> assertEquals("", launcher.concedeFriend(secret, "friend-1"));
      case OWNER_CONCEDES ->
          assertEquals(
              "", launcher.concede("Ada", launcher.shown("live", 0, 0).get("id").asString()));
      case STOP -> assertEquals("", launcher.stop());
      case LOST_SEAT -> assertEquals("", launcher.answerFriend(secret, "friend-1", 1, "#0"));
    }
    until("the end", () -> !running(launcher));
    ObjectNode shown = launcher.shownToFriend(secret, 0, 0);
    assertNotNull(shown, ending.name());
    assertFalse(shown.get("live").asBoolean(), shown.toString());
    String result = shown.get("result").asString();
    String expected =
        switch (ending) {
          case WIN -> "Ada wins on turn 9";
          case FRIEND_CONCEDES -> "Ada wins on turn";
          case OWNER_CONCEDES -> "Ben wins on turn";
          case STOP, LOST_SEAT -> "Game not finished";
        };
    assertTrue(result.startsWith(expected), ending + ": " + result);
    assertEquals(0, decision(shown), ending.name());
    assertEquals("friend-1", shown.get("id").asString());
    assertEquals(Table.NO_SEAT, launcher.answerFriend(secret, "friend-1", 1, "#0"));
    assertEquals(Table.NO_SEAT, launcher.concedeFriend(secret, "friend-1"));
    assertEquals(secret, linkOf(launcher), "the link goes on working");
    assertTrue(launcher.invited(secret));
  }

  private void atOnce() throws Exception {
    // The table does not start.
    Path folder = FriendTest.friendly(temp.resolve("broken"));
    tell(folder, "early", "boom");
    tell(folder, "slow", "300");
    Launcher launcher = friends(folder);
    try {
      assertEquals("", start(launcher, "me", "friend"));
      String secret = linkOf(launcher);
      until("the end", () -> !running(launcher));
      assertTrue(launcher.options().get("error").asString().startsWith("The table did not start"));
      ObjectNode waiting = launcher.shownToFriend(secret, 0, 0);
      assertEquals("", waiting.get("id").asString(), waiting.toString());
      assertTrue(launcher.invited(secret));
      assertEquals(secret, linkOf(launcher));
    } finally {
      launcher.close();
    }
    // Stop before the table is ready.
    Path slow = FriendTest.friendly(temp.resolve("slow"));
    tell(slow, "slow", "20000");
    Launcher early = friends(slow);
    try {
      assertEquals("", start(early, "me", "friend"));
      String secret = linkOf(early);
      untilFile(slow, "stdin");
      assertEquals("", early.stop());
      assertTrue(early.invited(secret));
      until("the end", () -> !running(early));
      assertEquals("", early.shownToFriend(secret, 0, 0).get("id").asString());
      assertEquals(secret, linkOf(early));
    } finally {
      early.close();
    }
  }

  private static ObjectNode theirs(Launcher launcher, String secret) {
    ObjectNode shown = launcher.shownToFriend(secret, 0, 0);
    assertNotNull(shown);
    return shown;
  }

  @Test
  void oneLinkForAllGames() throws Exception {
    PrintStream out = System.out;
    PrintStream err = System.err;
    ByteArrayOutputStream printed = new ByteArrayOutputStream();
    try {
      // All that the app prints while the link is in use.
      PrintStream caught = new PrintStream(printed, true, StandardCharsets.UTF_8);
      System.setOut(caught);
      System.setErr(caught);
      with("all", (folder, launcher) -> oneLink(folder, launcher, printed));
    } finally {
      System.setOut(out);
      System.setErr(err);
    }
  }

  private void oneLink(Path folder, Launcher launcher, ByteArrayOutputStream printed)
      throws Exception {
    assertNull(linkOf(launcher));
    // Before the first game is ready, during it and after it.
    tell(folder, "slow", "1500");
    assertEquals("", start(launcher, "me", "friend"));
    String secret = linkOf(launcher);
    assertEquals("", theirs(launcher, secret).get("id").asString());
    until("the questions", () -> asked(launcher, secret, 1));
    Files.delete(folder.resolve("decks/slow"));
    assertEquals("friend-1", theirs(launcher, secret).get("id").asString());
    assertEquals("Ben", theirs(launcher, secret).at("/seat/name").asString());
    // A start that is refused changes nothing.
    assertEquals("A game is already running. Stop it first.", start(launcher, "me", "friend"));
    assertEquals("", launcher.stop());
    until("the end", () -> !running(launcher));
    assertEquals(secret, linkOf(launcher));
    assertEquals("friend-1", theirs(launcher, secret).get("id").asString());
    assertEquals("Pick a deck for both players.", launcher.start(LauncherTest.json("{}")));
    assertTrue(launcher.invited(secret));
    // A game without a friend, and a table that does not start.
    assertEquals("", start(launcher, "ai", "ai"));
    until("the end", () -> !running(launcher));
    assertEquals(secret, linkOf(launcher));
    assertEquals("friend-1", theirs(launcher, secret).get("id").asString());
    tell(folder, "early", "boom");
    assertEquals("", start(launcher, "friend", "me"));
    until("the end", () -> !running(launcher));
    Files.delete(folder.resolve("decks/early"));
    assertEquals(secret, linkOf(launcher));
    assertEquals("friend-1", theirs(launcher, secret).get("id").asString());
    // The next game, with the friend in the other seat.
    assertEquals("", start(launcher, "friend", "me"));
    assertEquals(secret, linkOf(launcher));
    until("the new game", () -> theirs(launcher, secret).at("/seat/name").asString().equals("Ada"));
    ObjectNode second = theirs(launcher, secret);
    assertEquals("friend-2", second.get("id").asString(), "the failed one has no number");
    assertTrue(second.get("live").asBoolean());
    launcher.stop();
    until("the end", () -> !running(launcher));
    // A game that the friend never asked about counts.
    String before = launcher.shown("live", 0, 0).get("id").asString();
    assertEquals("", start(launcher, "me", "friend"));
    until(
        "a picture",
        () -> {
          ObjectNode game = launcher.shown("live", 0, 0, "Ada", 0);
          return !game.get("id").asString().equals(before) && !game.get("frames").isEmpty();
        });
    launcher.stop();
    until("the end", () -> !running(launcher));
    assertEquals("friend-3", theirs(launcher, secret).get("id").asString());
    assertEquals(secret, linkOf(launcher));
    assertFalse(printed.toString(StandardCharsets.UTF_8).contains(secret), "printed");
    int searched = 0;
    try (Stream<Path> files = Files.walk(folder)) {
      for (Path file : files.filter(Files::isRegularFile).toList()) {
        byte[] bytes = Files.readAllBytes(file);
        if (file.toString().endsWith(".gz")) {
          bytes = TableTest.replayOf(file.getParent()).toString().getBytes(StandardCharsets.UTF_8);
        }
        assertFalse(new String(bytes, StandardCharsets.ISO_8859_1).contains(secret), "" + file);
        searched++;
      }
    }
    assertTrue(searched > 20, "" + searched);
    ((Invitation) PersonTest.field(launcher, "invitation")).close();
    assertNull(launcher.shownToFriend(secret, 0, 0));
    assertNull(launcher.answerFriend(secret, "friend-3", 1, "#0"));
    assertNull(launcher.concedeFriend(secret, "friend-3"));
  }

  @Test
  void aNewLinkEndsTheOldOne() throws Exception {
    Path folder = FriendTest.friendly(temp.resolve("new"));
    try (FriendTest.Servers servers = FriendTest.serve(folder)) {
      assertEquals(FriendTest.error("Start a game with a friend first."), newLink(servers));
      // While the first game gets ready there is a link, and it is not to be changed.
      tell(folder, "slow", "1500");
      assertEquals(FriendTest.error(""), servers.start("me", "friend"));
      String old = servers.secret();
      assertEquals(FriendTest.error("Stop the game with your friend first."), newLink(servers));
      Files.delete(folder.resolve("decks/slow"));
      until("the game", () -> asked(servers.launcher(), old, 1));
      assertEquals(FriendTest.error("Stop the game with your friend first."), newLink(servers));
      assertEquals(old, servers.secret());
      for (String with : new String[] {old, null}) {
        WebTest.Answer refused = servers.friend(FriendTest.fpost("/link", "{}", with));
        assertEquals(404, refused.status());
        assertEquals("Not found.", refused.text());
      }
      assertEquals(FriendTest.error(""), servers.ask(post("/stop", "{}")).text());
      until("the end", () -> !running(servers.launcher()));
      assertEquals(FriendTest.error(""), newLink(servers));
      String fresh = servers.secret();
      assertFalse(old.equals(fresh));
      // The old one is refused just like a wrong one.
      for (String path : new String[] {"/game", "/picture/x"}) {
        assertEquals(
            refusal(servers.friend(FriendTest.fget(path, "x".repeat(43)))),
            refusal(servers.friend(FriendTest.fget(path, old))));
      }
      assertEquals(403, servers.friend(FriendTest.fget("/game", old)).status());
      assertEquals(200, servers.friend(FriendTest.fget("/game", fresh)).status());
      assertEquals(
          "friend-1",
          FriendTest.json(servers.friend(FriendTest.fget("/game", fresh))).get("id").asString());
      // Also while the owner plays without a friend.
      assertEquals(FriendTest.error(""), servers.start("me", "ai"));
      assertEquals(FriendTest.error(""), newLink(servers));
      assertFalse(fresh.equals(servers.secret()));
    }
    // Without --friends there is no such route.
    try (var server = WebTest.start(TableTest.standIn(temp.resolve("off")))) {
      WebTest.Answer answer = server.ask(post("/link", "{}"));
      assertEquals(404, answer.status());
      assertEquals("Not found.", answer.text());
    }
  }

  private static String newLink(FriendTest.Servers servers) throws IOException {
    return servers.ask(post("/link", "{}")).text();
  }

  private static String refusal(WebTest.Answer answer) {
    return answer.status() + " " + answer.text();
  }
}
