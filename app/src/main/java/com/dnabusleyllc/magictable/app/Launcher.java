// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.nio.file.Path;
import java.time.Duration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.BooleanNode;
import tools.jackson.databind.node.ObjectNode;

/** Runs one set of games at a time, as asked by the page's menu. */
final class Launcher {
  private static final Duration LIMIT = Duration.ofMinutes(30);
  // The formats with a commander, in the order of the menu.
  private static final List<String> FORMATS = List.of("brawl", "commander");

  private final Path folder;
  private final Pilots pilots;
  // Null without --friends.
  private final String friends;
  // For a friend's page. null when pictures are off.
  private final Pictures pictures;
  // For the menu and its routes, so that one check runs at a time.
  final Decks decks;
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
  // The link, from the first set with a friend on. Only newLink() puts another in its place.
  private Invitation invitation;
  // The friend's seat in the newest set with a friend, and whether the newest set of all is one.
  private String friendsSeat = "";
  private boolean withFriend;
  // The newest game with a friend that had a picture, which the friend is told of until the next
  // one has, and how many there were.
  private Table friendsGame;
  private int friendGames;

  Launcher(Path folder) {
    this(folder, new Pilots(folder, null));
  }

  Launcher(Path folder, Pilots pilots) {
    this(folder, pilots, null);
  }

  Launcher(Path folder, Pilots pilots, String friends) {
    this(folder, pilots, friends, null);
  }

  Launcher(Path folder, Pilots pilots, String friends, Pictures pictures) {
    this.pictures = pictures;
    this.folder = folder.toAbsolutePath();
    this.decks = new Decks(this.folder);
    this.pilots = pilots;
    this.friends = friends;
  }

  /** What /options answers. */
  ObjectNode options() {
    // Asked first and without the lock: Python may take long, and Stop and /game must not wait.
    List<String> models = pilots.models();
    String missing = pilots.missing();
    ObjectNode answer = Games.JSON.createObjectNode().put("launch", true);
    synchronized (this) {
      answer.put("running", running).put("note", note).put("error", error);
    }
    ArrayNode list = answer.putArray("decks");
    Table.decks(folder).forEach(d -> list.addObject().put("id", d).put("name", Decks.label(d)));
    models.forEach(answer.putArray("models")::add);
    answer.put("person", true);
    if (!missing.isEmpty()) {
      answer.put("nomodel", missing);
    }
    if (friends != null) {
      synchronized (this) {
        if (invitation != null) {
          answer.put("link", invitation.link());
        }
      }
      answer.put("friends", true);
    }
    answer.put("builder", true);
    ArrayNode formats = answer.putArray("formats");
    for (String id : FORMATS) {
      ObjectNode format = formats.addObject().put("id", id).put("name", named(id));
      ArrayNode decks = format.putArray("decks");
      Table.decks(folder, id)
          .forEach(d -> decks.addObject().put("id", d).put("name", Decks.label(d)));
    }
    answer.put("coach", true);
    return answer;
  }

  /** "Brawl" for "brawl". */
  private static String named(String format) {
    return Character.toUpperCase(format.charAt(0)) + format.substring(1);
  }

  /** Checks every value and starts a set. Returns the reason why not, for the person, or "". */
  String start(JsonNode asked) {
    JsonNode given = asked.path("format");
    String format = given.isMissingNode() ? "" : given.stringValue(null);
    if (format == null || !format.isEmpty() && !FORMATS.contains(format)) {
      return "Pick a format.";
    }
    List<String> known = Table.decks(folder, format);
    String deckA = asked.path("deck_a").stringValue("");
    String deckB = asked.path("deck_b").stringValue("");
    if (!known.contains(deckA) || !known.contains(deckB)) {
      return "Pick a deck for both players.";
    }
    String ada = asked.path("ada").stringValue("");
    String ben = asked.path("ben").stringValue("");
    if (!format.isEmpty() && !(mayPlay(ada) && mayPlay(ben))) {
      String who = friends == null ? "you and" : "you, a friend and";
      return "Only " + who + " Forge's AI can play " + named(format) + " for now.";
    }
    JsonNode wanted = asked.path("coach");
    // null for what is no text, and that is no model.
    String coach = wanted.isMissingNode() ? "" : wanted.stringValue(null);
    boolean local = ada.startsWith("local:") || ben.startsWith("local:");
    boolean coached = coach == null || !coach.isEmpty();
    List<String> models =
        local || coached && Table.Player.local(coach) ? pilots.models() : List.of();
    for (String pilot : List.of(ada, ben)) {
      if (!pilot.equals("ai")
          && !pilot.equals("me")
          && !(pilot.equals("friend") && friends != null)
          && !(Table.Player.local(pilot) && models.contains(pilot.substring("local:".length())))) {
        String missing = local ? pilots.missing() : "";
        return missing.isEmpty()
            ? "That pilot is not available. If it is a local model, check that its server is"
                + " running."
            : missing;
      }
    }
    // Before two people are refused, so that this still does when they may play.
    if (coached) {
      if (!Coach.allowed(
          new Table.Player("Ada", ada, deckA), new Table.Player("Ben", ben, deckB))) {
        return Table.NO_COACH;
      }
      String refused = format.isEmpty() ? Table.unoffered(pilots, models, coach) : Table.NO_FORMAT;
      if (!refused.isEmpty()) {
        return refused;
      }
    }
    if (ada.equals("me") && ben.equals("me")) {
      return "Only one seat can be yours for now.";
    }
    int games = whole(asked.path("games"));
    if (games < 1 || games > 100) {
      return "Choose between 1 and 100 games.";
    }
    if (games != 1 && (ada.equals("me") || ben.equals("me"))) {
      return "With a person in a seat, play one game at a time.";
    }
    int votes = whole(asked.path("votes"));
    if (votes != 1 && votes != 3 && votes != 5) {
      return "Choose 1, 3 or 5 votes.";
    }
    if (ada.equals("friend") && !ben.equals("me") || ben.equals("friend") && !ada.equals("me")) {
      return "A friend can only play against you for now.";
    }
    try {
      Engine.ready(folder);
    } catch (IllegalStateException e) {
      return e.getMessage();
    }
    // Takes seconds for a player's own deck, so without the lock.
    String unfit = decks.problem(List.of(deckA, deckB));
    if (!unfit.isEmpty()) {
      return unfit;
    }
    synchronized (this) {
      if (running) {
        return "A game is already running. Stop it first.";
      }
      running = true;
      stopping = false;
      record = over = error = "";
      note = "Getting ready";
      withFriend = ada.equals("friend") || ben.equals("friend");
      if (withFriend) {
        friendsSeat = ada.equals("friend") ? "Ada" : "Ben";
        if (invitation == null) {
          invitation = new Invitation(friends);
        }
        // Before the first game: the friend gets all pictures at once (spec 074).
        if (pictures != null) {
          pictures.prepare(cards(format, List.of(deckA, deckB)));
        }
      }
      Table.Player first = new Table.Player("Ada", ada, deckA);
      Table.Player second = new Table.Player("Ben", ben, deckB);
      // Off only if it is false, as in app.py.
      boolean help = !asked.path("help").equals(BooleanNode.FALSE);
      set = new Thread(() -> play(format, first, second, games, votes, help, coach), "games");
      set.setDaemon(true);
      set.start();
    }
    return "";
  }

  /** The names of the cards in these decks, or none if one cannot be read. */
  private Set<String> cards(String format, List<String> ids) {
    Set<String> names = new HashSet<>();
    try {
      for (String id : ids) {
        names.addAll(Decks.cards(Decks.file(folder, format, id)));
      }
    } catch (IOException e) {
      return Set.of(); // The game does not start either.
    }
    return names;
  }

  /** Whether this pilot may have a seat in a format with a commander. */
  private boolean mayPlay(String pilot) {
    return pilot.equals("me") || pilot.equals("ai") || pilot.equals("friend") && friends != null;
  }

  /** -1 for anything but a whole number that fits an int. */
  static int whole(JsonNode value) {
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

  private static boolean begun(Table table) {
    return table != null && table.shown("live", Integer.MAX_VALUE, 0) != null;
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
    boolean done = thread == null || thread.join(Duration.ofSeconds(5));
    pilots.close();
    if (!done) {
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
  ObjectNode shown(String id, int from, int feed) {
    return shown(id, from, feed, "", 0);
  }

  /** The same, for the seat `as`. `decision` is the question that the page has already. */
  synchronized ObjectNode shown(String id, int from, int feed, String as, int decision) {
    // null until the game has begun.
    ObjectNode answer = playing == null ? null : playing.shown(id, from, feed, as, decision);
    if (answer == null && before != null) {
      answer = before.shown(id, from, feed, as, decision);
    }
    return answer == null ? null : answer.put("record", record).put("over", over);
  }

  /** The answer to POST /answer, for the game that is on. */
  synchronized String answer(String as, String game, int decision, String answer) {
    return playing == null ? Table.NO_SEAT : playing.answer(as, game, decision, answer);
  }

  /** The answer to POST /coach, for the game that is on. */
  String coach(String as, String game, String model) {
    Table table;
    synchronized (this) {
      table = playing;
    }
    // Without the lock, as the list of models may take long.
    return table == null ? Table.NO_SEAT : table.coach(as, game, model);
  }

  /** The answer to POST /concede, for the game that is on. */
  synchronized String concede(String as, String game) {
    return playing == null ? Table.NO_SEAT : playing.concede(as, game);
  }

  /** The answer to POST /control, for the game that is on. */
  String control(String as, String game, boolean on) {
    Table table;
    synchronized (this) {
      table = playing;
    }
    // Without the lock, as the table is talked to.
    return table == null ? Table.NO_SEAT : table.control(as, game, on);
  }

  synchronized boolean invited(String secret) {
    return invitation != null && invitation.opens(secret);
  }

  /** Makes a new link, and the old one stops working. Returns the reason why not, or "". */
  synchronized String newLink() {
    if (friendGame()) {
      return "Stop the game with your friend first.";
    }
    if (invitation == null) {
      return "Start a game with a friend first.";
    }
    invitation.close();
    invitation = new Invitation(friends);
    return "";
  }

  /** The newest game with a friend that has had a picture, or null. */
  private synchronized Table friendsGame() {
    if (withFriend && playing != null && playing != friendsGame && playing.pictured()) {
      friendsGame = playing;
      friendGames++;
    }
    return friendsGame;
  }

  /** For the friend with this link, or null if it does not work. */
  synchronized ObjectNode shownToFriend(String secret, int from, int decision) {
    if (!invited(secret)) {
      return null;
    }
    Table game = friendsGame();
    ObjectNode answer =
        game == null ? Table.friendsAnswer(friendsSeat) : game.shownToFriend(from, decision);
    boolean on = game == null ? friendGame() : game == playing;
    if (game != null) {
      answer.put("id", "friend-" + friendGames);
      // Also a game whose files could not be written is over, once its set is.
      if (!on) {
        answer.put("live", false);
      }
    }
    // Only during a game, or the pictures would tell of the next one's decks. Here, under the
    // lock, so that they are those of this game and no other.
    if (pictures != null && on && answer.get("live").asBoolean()) {
      pictures.nameForFriend(answer);
    }
    return answer;
  }

  /** Whether a game with a friend is on. The owner's page then has less fetched (spec 074). */
  synchronized boolean friendGame() {
    return running && withFriend;
  }

  /** The friend's game that is on, if `game` is its id. Otherwise null. */
  private synchronized Table friendsTurn(String game) {
    Table table = friendsGame();
    // The table itself refuses one that has ended.
    return table != null && game.equals("friend-" + friendGames) ? table : null;
  }

  /** The answer to the friend's POST /answer, or null if the link does not work. */
  synchronized String answerFriend(String secret, String game, int decision, String answer) {
    if (!invited(secret)) {
      return null;
    }
    Table table = friendsTurn(game);
    return table == null ? Table.NO_SEAT : table.answerFriend(decision, answer);
  }

  /** The answer to the friend's POST /concede, or null if the link does not work. */
  synchronized String concedeFriend(String secret, String game) {
    if (!invited(secret)) {
      return null;
    }
    Table table = friendsTurn(game);
    return table == null ? Table.NO_SEAT : table.concedeFriend();
  }

  /** The answer to the friend's POST /control, or null if the link does not work. */
  String controlFriend(String secret, String game, boolean on) {
    Table table;
    synchronized (this) {
      if (!invited(secret)) {
        return null;
      }
      table = friendsTurn(game);
    }
    return table == null ? Table.NO_SEAT : table.controlFriend(on);
  }

  private synchronized boolean stopping() {
    return stopping;
  }

  /**
   * Loads the models of a set, Ada's first and each of them once, under "local:NAME". null if told
   * to stop.
   */
  private Map<String, Pilots.Model> load(Table.Player ada, Table.Player ben)
      throws IOException, InterruptedException {
    Map<String, Pilots.Model> models = new HashMap<>();
    for (Table.Player player : List.of(ada, ben)) {
      if (!Table.Player.local(player.pilot()) || models.containsKey(player.pilot())) {
        continue;
      }
      String name = player.pilot().substring("local:".length());
      synchronized (this) {
        if (stopping) {
          return null;
        }
        note = "Loading " + name;
      }
      Pilots.Model model = pilots.load(name, this::stopping);
      if (model == null) {
        return null;
      }
      models.put(player.pilot(), model);
    }
    return models;
  }

  /** The thread of a set. */
  private void play(
      String format,
      Table.Player ada,
      Table.Player ben,
      int games,
      int votes,
      boolean help,
      String coach) {
    Map<String, Integer> wins = new HashMap<>();
    String problem = "";
    try {
      Map<String, Pilots.Model> models = load(ada, ben);
      for (int number = 1; models != null && number <= games; number++) {
        synchronized (this) {
          if (stopping) {
            break;
          }
          note = "Game " + number + " of " + games;
        }
        Table table;
        try {
          // A person can think as long as they like, also against a model.
          boolean person = ada.pilot().equals("me") || ben.pilot().equals("me");
          Duration limit = models.isEmpty() ? LIMIT : LIMIT.multipliedBy(votes);
          table = new Table(folder, number, format, ada, ben, person ? null : limit);
          table.with(pilots, models, votes, help);
          if (!coach.isEmpty()) {
            table.coach(coach);
          }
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
        // As app.py: the next game would only find the server gone again.
        if (game.get("winner").asString().equals("void")
            && game.get("detail").asString().contains("server stopped")) {
          break;
        }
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
    // Counted also if the friend never asked while it was on.
    friendsGame();
    if (begun(playing)) {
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
