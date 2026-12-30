// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.FriendTest.ADDRESS;
import static com.dnabusleyllc.magictable.app.TableTest.tell;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static com.dnabusleyllc.magictable.app.TableTest.untilFile;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.lang.reflect.Field;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.LongSupplier;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.ResourceLock;
import org.junit.jupiter.api.parallel.Resources;
import tools.jackson.databind.node.ObjectNode;

// The app prints the end of a game, and LauncherTest reads what is printed.
@ResourceLock(Resources.SYSTEM_OUT)
class InvitationTest {
  private static final long THIRTY = 30_000_000_000L;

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
    theClockOfALink();
    for (Ending ending : Ending.values()) {
      afterAGame(ending);
    }
    atOnce();
  }

  private void theClockOfALink() {
    AtomicLong now = new AtomicLong(-5);
    Invitation link = new Invitation(ADDRESS, now::get);
    assertTrue(link.link().matches(ADDRESS + "/#seat=[A-Za-z0-9_-]{43}"), link.link());
    String secret = secret(link.link());
    assertTrue(link.opens(secret));
    for (String wrong : new String[] {"", "x", secret.substring(1), secret + "x", "x".repeat(43)}) {
      assertFalse(link.opens(wrong), wrong);
    }
    now.addAndGet(100 * THIRTY);
    assertTrue(link.opens(secret), "as long as the game is on");
    link.over();
    now.addAndGet(THIRTY - 1);
    assertTrue(link.opens(secret));
    assertFalse(link.opens("x".repeat(43)));
    link.over(); // Said twice, the time still counts from the first.
    now.addAndGet(1);
    assertFalse(link.opens(secret));
    Invitation closed = new Invitation(ADDRESS, now::get);
    closed.close();
    assertFalse(closed.opens(secret(closed.link())));
    closed.over();
    assertFalse(closed.opens(secret(closed.link())));
    assertFalse(secret.equals(secret(closed.link())), "each has its own secret");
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

  /** The clock of the running link, which the test moves. */
  private static AtomicLong clock(Launcher launcher) throws ReflectiveOperationException {
    AtomicLong now = new AtomicLong();
    Field nanos = Invitation.class.getDeclaredField("nanos");
    nanos.setAccessible(true);
    nanos.set(PersonTest.field(launcher, "invitation"), (LongSupplier) now::get);
    return now;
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
      tell(folder, "views-Ben", "EXIT\n");
    }
    String secret;
    AtomicLong now;
    if (ending == Ending.LOST_SEAT) {
      // This game ends by itself, and its thread reads the clock then. So the table is not ready
      // before the clock is the test's.
      tell(folder, "hold", "");
      assertEquals("", start(launcher, "me", "friend"));
      secret = linkOf(launcher);
      now = clock(launcher);
      Files.delete(folder.resolve("decks/hold"));
    } else {
      secret = playing(launcher);
      now = clock(launcher);
    }
    switch (ending) {
      case WIN -> {
        for (int question = 1; question <= 2; question++) {
          int asked = question;
          until("question " + asked, () -> asked(launcher, secret, asked));
          String id = launcher.shown("live", 0, 0).get("id").asString();
          assertEquals("", launcher.answerFriend(secret, question, "#0"));
          assertEquals("", launcher.answer("Ada", id, question, "#0"));
        }
      }
      case FRIEND_CONCEDES -> assertEquals("", launcher.concedeFriend(secret));
      case OWNER_CONCEDES ->
          assertEquals(
              "", launcher.concede("Ada", launcher.shown("live", 0, 0).get("id").asString()));
      case STOP -> assertEquals("", launcher.stop());
      case LOST_SEAT -> {}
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
    assertEquals(Table.NO_SEAT, launcher.answerFriend(secret, 1, "#0"));
    assertEquals(Table.NO_SEAT, launcher.concedeFriend(secret));
    assertEquals(secret, linkOf(launcher));
    now.set(THIRTY - 1);
    assertNotNull(launcher.shownToFriend(secret, 0, 0));
    assertTrue(launcher.invited(secret));
    now.set(THIRTY);
    assertNull(launcher.shownToFriend(secret, 0, 0), ending.name());
    assertNull(launcher.answerFriend(secret, 1, "#0"));
    assertNull(launcher.concedeFriend(secret));
    assertNull(linkOf(launcher));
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
      assertNull(launcher.shownToFriend(secret, 0, 0));
      assertFalse(launcher.invited(secret));
      assertNull(linkOf(launcher));
    } finally {
      launcher.close();
    }
    // Stop before the table is ready: the link stops with the call, not when the set has ended.
    Path slow = FriendTest.friendly(temp.resolve("slow"));
    tell(slow, "slow", "20000");
    Launcher early = friends(slow);
    try {
      assertEquals("", start(early, "me", "friend"));
      String secret = linkOf(early);
      untilFile(slow, "stdin");
      assertTrue(early.invited(secret));
      assertEquals("", early.stop());
      assertFalse(early.invited(secret));
      until("the end", () -> !running(early));
      assertNull(early.shownToFriend(secret, 0, 0));
    } finally {
      early.close();
    }
    // The next Start, with and without a friend.
    with(
        "next",
        (next, again) -> {
          String first = playing(again);
          // A start that is refused changes nothing.
          assertEquals("A game is already running. Stop it first.", start(again, "me", "friend"));
          assertTrue(again.invited(first));
          again.stop();
          until("the end", () -> !running(again));
          assertTrue(again.invited(first), "30 more seconds");
          assertEquals("Pick a deck for both players.", again.start(LauncherTest.json("{}")));
          assertTrue(again.invited(first));
          String second = playing(again);
          assertFalse(again.invited(first));
          assertNull(again.shownToFriend(first, 0, 0));
          again.stop();
          until("the end", () -> !running(again));
          assertEquals("", start(again, "ai", "ai"));
          assertFalse(again.invited(second));
          assertNull(linkOf(again));
        });
  }
}
