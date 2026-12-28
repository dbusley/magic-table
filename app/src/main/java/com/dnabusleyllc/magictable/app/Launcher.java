// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.nio.file.Path;
import java.time.Duration;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** Runs one set of games at a time, as asked by the page's menu. */
final class Launcher {
  private static final Duration LIMIT = Duration.ofMinutes(30);

  private final Path folder;
  // All that follows is read and written under the lock of this.
  private Thread set;
  private boolean running;
  private boolean stopping;
  private String note = "";
  private String record = "";
  private String over = "";
  private String error = "";
  // The game of the set that is prepared or played, and the newest one before it that had begun.
  private Table playing;
  private Table before;

  Launcher(Path folder) {
    this.folder = folder.toAbsolutePath();
  }

  /** What /options answers. */
  ObjectNode options() {
    ObjectNode answer = Games.JSON.createObjectNode().put("launch", true);
    synchronized (this) {
      answer.put("running", running).put("note", note).put("error", error);
    }
    ArrayNode decks = answer.putArray("decks");
    Table.decks(folder).forEach(d -> decks.addObject().put("id", d).put("name", Table.title(d)));
    answer.putArray("models");
    return answer;
  }

  /** Checks every value and starts a set. Returns the reason why not, for the person, or "". */
  String start(JsonNode asked) {
    List<String> decks = Table.decks(folder);
    String deckA = asked.path("deck_a").stringValue("");
    String deckB = asked.path("deck_b").stringValue("");
    if (!decks.contains(deckA) || !decks.contains(deckB)) {
      return "Pick a deck for both players.";
    }
    if (!asked.path("ada").stringValue("").equals("ai")
        || !asked.path("ben").stringValue("").equals("ai")) {
      return "Only Forge's AI can play in the Java app so far. For a local model, start Magic Table"
          + " with python3 app.py.";
    }
    int games = whole(asked.path("games"));
    if (games < 1 || games > 100) {
      return "Choose between 1 and 100 games.";
    }
    int votes = whole(asked.path("votes"));
    if (votes != 1 && votes != 3 && votes != 5) {
      return "Choose 1, 3 or 5 votes.";
    }
    try {
      Engine.ready(folder);
    } catch (IllegalStateException e) {
      return e.getMessage();
    }
    synchronized (this) {
      if (running) {
        return "A game is already running. Stop it first.";
      }
      running = true;
      stopping = false;
      record = over = error = "";
      note = "Getting ready";
      set = new Thread(() -> play(deckA, deckB, games), "games");
      set.setDaemon(true);
      set.start();
    }
    return "";
  }

  /** -1 for anything but a whole number that fits an int. */
  private static int whole(JsonNode value) {
    return value.isIntegralNumber() && value.canConvertToInt() ? value.intValue() : -1;
  }

  /** Asks the set to end. It does not wait. Always returns "". */
  synchronized String stop() {
    if (running) {
      stopping = true;
      note = "Stopping";
      if (playing != null) {
        playing.stop();
      }
    }
    return "";
  }

  /**
   * For the end of the app: stops the set and waits up to 5 seconds for its files, then kills the
   * game's process.
   */
  void close() throws InterruptedException {
    Thread thread;
    synchronized (this) {
      stop();
      thread = set;
    }
    if (thread != null && !thread.join(Duration.ofSeconds(5))) {
      Table game;
      synchronized (this) {
        game = playing;
      }
      if (game != null) {
        game.kill();
      }
    }
  }

  /** What the page may see of the set's newest game, or null if `id` does not mean it. */
  synchronized ObjectNode shown(String id, int from, int feed) {
    // null until the game has begun.
    ObjectNode answer = playing == null ? null : playing.shown(id, from, feed);
    if (answer == null && before != null) {
      answer = before.shown(id, from, feed);
    }
    return answer == null ? null : answer.put("record", record).put("over", over);
  }

  /** The thread of a set. */
  private void play(String deckA, String deckB, int games) {
    Map<String, Integer> wins = new HashMap<>();
    String problem = "";
    try {
      for (int number = 1; number <= games; number++) {
        synchronized (this) {
          if (stopping) {
            break;
          }
          note = "Game " + number + " of " + games;
        }
        Table table;
        try {
          table =
              new Table(
                  folder,
                  number,
                  new Table.Player("Ada", "ai", deckA),
                  new Table.Player("Ben", "ai", deckB),
                  LIMIT);
        } catch (IllegalStateException e) {
          problem = e.getMessage();
          break;
        }
        // Under the lock that stop() takes: it either sees this table or is seen here.
        synchronized (this) {
          if (stopping) {
            break;
          }
          playing = table;
        }
        ObjectNode game = table.play();
        if (game == null) {
          break;
        }
        count(game, number, wins);
      }
    } catch (IOException e) {
      problem = e.getMessage();
    } catch (Throwable e) {
      problem = "Something went wrong: " + e;
    } finally {
      synchronized (this) {
        keep();
        if (!problem.isEmpty()) {
          error = problem;
        }
        over = over(wins, games);
        note = "";
        running = false;
      }
    }
  }

  private void count(ObjectNode game, int number, Map<String, Integer> wins) {
    String winner = game.get("winner").asString();
    String detail = game.get("detail").asString();
    // The log is read before `said` is decided, so that there is no line after a Stop meanwhile,
    // and
    // outside the lock, so that Stop does not wait for it.
    Path files = folder.resolve("games").resolve(game.get("folder").asString());
    String line = ViewerApp.told(game, Games.lastTurn(files));
    boolean said;
    synchronized (this) {
      // A game that Stop cut off does not count. One that had its result does.
      if (!(winner.equals("void") && detail.equals("stopped"))) {
        wins.merge(winner, 1, Integer::sum);
      }
      said = !stopping;
      if (said && !winner.equals("Ada") && !winner.equals("Ben")) {
        error = "Game " + number + " was not finished: " + detail;
      }
      record = "Ada " + wins.getOrDefault("Ada", 0) + ", Ben " + wins.getOrDefault("Ben", 0);
      keep();
    }
    if (said) {
      System.out.println(line);
    }
  }

  /** Puts the game that was played where the page finds it until the next one has begun. */
  private synchronized void keep() {
    if (playing != null && playing.shown("live", Integer.MAX_VALUE, 0) != null) {
      before = playing;
    }
    playing = null;
  }

  /**
   * The sentence that ends a set, as viewer.final has it, or "" if no game was finished. `wins` has
   * the keys Ada, Ben, draw and void. A missing one is 0.
   */
  static String over(Map<String, Integer> wins, int games) {
    int ada = wins.getOrDefault("Ada", 0);
    int ben = wins.getOrDefault("Ben", 0);
    int draws = wins.getOrDefault("draw", 0);
    int not = wins.getOrDefault("void", 0);
    int played = ada + ben + draws + not;
    if (played == not) {
      return "";
    }
    return (played < games ? "Stopped early: " : "Finished: ")
        + played
        + " of "
        + games
        + " games. Final score: Ada "
        + ada
        + ", Ben "
        + ben
        + (draws > 0 ? ", draws " + draws : "")
        + (not > 0 ? ", not counted " + not : "")
        + ".";
  }
}
