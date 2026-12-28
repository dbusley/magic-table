// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.WebTest.replay;
import static org.junit.jupiter.api.Assertions.assertEquals;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class GamesTest {
  private static final String NONE =
      "{\"id\":\"\",\"frames\":[],\"feed\":[],\"cards\":{},\"live\":false}";
  private static final String GAME = "{\"frames\": [1], \"feed\": [2]}";

  @TempDir Path temp;

  private String game(String id) {
    return Games.JSON.writeValueAsString(new Games(temp).game(id, 0, 0));
  }

  @Test
  void damagedFiles() throws IOException {
    replay(temp, "broken", GAME);
    Path broken = temp.resolve("games/broken/replay.json.gz");
    byte[] bytes = Files.readAllBytes(broken);
    Arrays.fill(bytes, 10, bytes.length - 8, (byte) 0xff); // The header stays.
    Files.write(broken, bytes);
    replay(temp, "noframes", "{\"feed\": []}");
    replay(temp, "nofeed", "{\"frames\": []}");
    replay(temp, "nan", "{\"frames\": [], \"feed\": [], \"x\": NaN}");
    replay(temp, "list", "[]");
    replay(temp, "empty", "");
    replay(temp, "twice", GAME + GAME);
    for (String id :
        List.of("broken", "noframes", "nofeed", "nan", "list", "empty", "twice", "absent")) {
      assertEquals(NONE, game(id), id);
    }
    for (String id : List.of("broken", "noframes", "nofeed", "nan", "list", "empty", "twice")) {
      Files.delete(temp.resolve("games/" + id + "/replay.json.gz"));
    }
    replay(temp, "b", GAME);
    replay(temp, "a", GAME);
    Files.writeString(temp.resolve("games/b/summary.json"), "[{\"winner\": \"Ada\"}]");
    Files.writeString(
        temp.resolve("games/a/summary.json"), "{\"winner\": \"Ada\", \"turns\": NaN}");
    assertEquals(
        "[{\"id\":\"b\",\"winner\":\"?\",\"turns\":0,\"label\":\"\",\"on\":\"\"},"
            + "{\"id\":\"a\",\"winner\":\"?\",\"turns\":0,\"label\":\"\",\"on\":\"\"}]",
        Games.JSON.writeValueAsString(new Games(temp).list()));
  }

  private String lastTurn(String log) throws IOException {
    Path game = Files.createDirectories(temp.resolve("game"));
    Files.writeString(game.resolve("gamelog.txt"), log);
    return Games.lastTurn(game);
  }

  @Test
  void lastTurn() throws IOException {
    assertEquals("", Games.lastTurn(temp.resolve("absent")));
    Files.createDirectories(temp.resolve("folder/gamelog.txt"));
    assertEquals("", Games.lastTurn(temp.resolve("folder")));
    assertEquals("", lastTurn(""));
    String extra =
        "Turn: Turn 1 (Ada)\nTurn: Turn 2 (Ben)\nTurn: Turn 3 (Ben)\nTurn: Turn 4 (Ada)\n";
    assertEquals("Ada's turn 2", lastTurn(extra));
    assertEquals("Ada's turn 2", lastTurn(extra.replace("\n", "\r\n")));
    assertEquals("Ben's turn 1", lastTurn("  | Turn: Turn 1 (Ben)\n"));
    assertEquals("", lastTurn("Turn: Turn 1 (Ada)\nTurn: Turn 3 (Ada)\n"));
    for (String line :
        List.of(
            "Turn 2 (Ada)",
            "Add To Stack: Ada cast Turn: Turn 2 (Ada)",
            "Turn: Turn 2 (Ada) and more",
            "Turn: Turn 02 (Ada)",
            "Turn: Turn 10000 (Ada)",
            "Turn: Turn \u0662 (Ada)",
            "Turn: Turn 2 (Eve)")) {
      assertEquals("Ada's turn 1", lastTurn("Turn: Turn 1 (Ada)\n" + line + "\n"), line);
    }
  }

  @Test
  void staysInside() throws IOException {
    Path folder = temp.resolve("folder");
    Files.createDirectories(temp.resolve("games"));
    replay(folder, "live", GAME);
    replay(folder, "inside", GAME);
    // What each id would reach if it were put into the path as it is.
    replay(folder, "..", GAME); // folder/replay.json.gz
    replay(folder, "../x", GAME); // folder/x
    replay(temp, "../x", GAME); // temp/x
    Path outside = Files.createDirectories(temp.resolve("outside"));
    Files.copy(folder.resolve("games/inside/replay.json.gz"), outside.resolve("replay.json.gz"));
    Games games = new Games(folder);
    assertEquals(1, games.game("inside", 0, 0).get("frames").size());
    for (String id :
        List.of(
            "..",
            "../x",
            "../../x",
            "inside/../inside",
            outside.toString(),
            "/etc",
            "\0",
            "inside\0",
            ".",
            "",
            "live",
            "x".repeat(5000))) {
      assertEquals(NONE, Games.JSON.writeValueAsString(games.game(id, 0, 0)), id);
    }
  }
}
