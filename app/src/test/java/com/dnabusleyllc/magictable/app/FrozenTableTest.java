// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.ViewerAppTest.midGame;
import static com.dnabusleyllc.magictable.app.ViewerAppTest.playing;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * A game's process that no longer answers, and an app that is stopped. Apart from ViewerAppTest,
 * because these wait for seconds and Gradle runs test classes side by side.
 */
class FrozenTableTest {
  @TempDir Path temp;

  @Test
  void frozenTableIsStillRecorded() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    TableTest.tell(folder, "freeze", "");
    Process app = playing(folder, Map.of());
    try {
      TableTest.untilFile(folder, "frozen");
      Thread.sleep(500);
      app.toHandle().destroy();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertTrue(!TableTest.alive(TableTest.pid(folder)), "the game outlived the app");
      Path game = TableTest.game(folder);
      assertTrue(Files.exists(game.resolve("summary.json")), "no summary");
      assertEquals("stopped", TableTest.summary(game).get("detail").asString());
      assertEquals(1, TableTest.replayOf(game).get("frames").size());
    } finally {
      app.destroyForcibly();
    }
  }

  private static void run(String... command) throws Exception {
    assertEquals(0, new ProcessBuilder(command).inheritIO().start().waitFor());
  }

  @Test
  void suspendedGameIsKilled() throws Exception {
    Path folder = temp.resolve("folder");
    Process app = midGame(folder);
    ProcessHandle game = ProcessHandle.of(TableTest.pid(folder)).orElseThrow();
    try {
      // Guard cannot run in a suspended process. A result that cannot be read holds play() up
      // for longer than the app waits.
      run("kill", "-STOP", "" + game.pid());
      run("mkfifo", TableTest.game(folder).resolve("result.txt").toString());
      app.toHandle().destroy();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS), "the app did not end");
      assertTrue(!game.isAlive(), "the game outlived the app");
    } finally {
      app.destroyForcibly();
      game.destroyForcibly();
    }
  }
}
