// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.UnknownHostException;
import java.nio.channels.FileLock;
import java.nio.file.FileSystemException;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.tomcat.servlet.TomcatServletWebServerFactory;
import org.springframework.boot.web.server.PortInUseException;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.support.GenericApplicationContext;
import org.springframework.core.env.Environment;
import tools.jackson.databind.node.ObjectNode;

public final class ViewerApp {
  private static final String HERE = "127.0.0.1";
  static final int FRIENDS_PORT = 8797;
  // https, a name that ends in .ts.net, maybe a port and maybe a slash.
  private static final Pattern FRIENDS =
      Pattern.compile(
          "(?i)https://(?:[a-z0-9]+(?:-+[a-z0-9]+)*\\.)+ts\\.net(?::([1-9][0-9]{0,4}))?/?");
  // Kept, so that the lock of the download's folder lasts as long as the app.
  private static FileLock held;

  public static void main(String[] args) {
    Path folder = null;
    String from = null;
    boolean browser = true;
    String deckA = null;
    String deckB = null;
    String format = null;
    String choice = null;
    String setting = null;
    for (String arg : args) {
      if (arg.startsWith("--folder=")) {
        folder = Path.of(arg.substring("--folder=".length()));
      } else if (arg.startsWith("--from=")) {
        from = arg.substring("--from=".length());
      } else if (arg.equals("--no-browser")) {
        browser = false;
      } else if (arg.startsWith("--deck-a=")) {
        deckA = arg.substring("--deck-a=".length());
      } else if (arg.startsWith("--deck-b=")) {
        deckB = arg.substring("--deck-b=".length());
      } else if (arg.startsWith("--format=")) {
        format = arg.substring("--format=".length());
      } else if (arg.equals("--pictures") || arg.startsWith("--pictures=")) {
        // Without a value this is the word itself, which is refused like any other value.
        choice = arg.substring(arg.indexOf('=') + 1);
      } else if (arg.equals("--friends") || arg.startsWith("--friends=")) {
        setting = arg.substring(arg.indexOf('=') + 1);
      }
    }
    Table table = null;
    Launcher launcher = null;
    ConfigurableApplicationContext app = null;
    try {
      if (folder == null) {
        folder = from == null ? Path.of("") : ownFolder(System.getenv("LOCALAPPDATA"));
      }
      folder = folder.toAbsolutePath().normalize();
      // Before everything else, which reads what this brings.
      if (from != null) {
        Shipped.into(Path.of(from), folder, System.out::println);
        held = Shipped.hold(folder);
      }
      // Before the pictures, so that a start that is refused writes nothing.
      // The installed program cannot be given --friends, so the download reads a file for it.
      boolean fromFile = from != null && setting == null;
      String given = fromFile ? friendsFile(folder) : setting;
      String friends = given == null ? null : friends(given);
      if (friends != null && (deckA != null || deckB != null || format != null)) {
        throw new IllegalStateException(
            "--friends works only with the menu, without decks on the command line.");
      }
      Pictures pictures = pictures(folder, choice);
      // A format on the command line is a game of its own, like decks, and not the menu.
      if (deckA != null || deckB != null || format != null) {
        table =
            new Table(
                folder,
                1,
                Objects.toString(format, ""),
                new Table.Player("Ada", "ai", Objects.toString(deckA, "")),
                new Table.Player("Ben", "ai", Objects.toString(deckB, "")),
                Duration.ofMinutes(30));
        app = start(folder, table, pictures, 8777, 8796, args);
      } else {
        launcher = new Launcher(folder, new Pilots(folder, null), friends, pictures);
        if (friends == null) {
          app = start(folder, launcher, pictures, 8777, 8796, args);
        } else {
          app =
              start(
                  folder,
                  null,
                  launcher,
                  pictures,
                  friends,
                  FRIENDS_PORT,
                  fromFile,
                  8777,
                  8796,
                  args);
        }
      }
    } catch (IllegalStateException | IOException e) {
      // The message of a FileSystemException may be only a path.
      failed(
          e instanceof FileSystemException ? "Something went wrong: " + e : e.getMessage(),
          browser);
    } catch (RuntimeException e) {
      e.printStackTrace();
      failed("Magic Table could not start.", browser);
    }
    int port = ((WebServerApplicationContext) app).getWebServer().getPort();
    String url = "http://" + HERE + ":" + port + "/";
    CountDownLatch over = new CountDownLatch(1);
    if (table != null) {
      endWithTheApp(table, over);
    } else {
      endWithTheApp(launcher);
    }
    System.out.println("Watch it here: " + url);
    System.out.println("Press Ctrl+C to stop.");
    if (browser) {
      open(url);
    }
    if (table != null) {
      play(folder, table, over);
    }
  }

  /** Where the download works, as its own folder is cleared by every update. */
  private static Path ownFolder(String local) {
    if (local == null) {
      throw new IllegalStateException("--from needs --folder, as LOCALAPPDATA is not set.");
    }
    return Path.of(local, "Magic Table Files");
  }

  /** Ends a start that failed. On Windows the window would close before anybody can read why. */
  private static void failed(String why, boolean browser) {
    System.err.println(why);
    if (browser && System.getProperty("os.name").startsWith("Windows")) {
      try {
        new ProcessBuilder("cmd", "/c", "pause").inheritIO().start().waitFor();
      } catch (IOException | InterruptedException e) {
        // Then the window closes at once.
      }
    }
    System.exit(1);
  }

  /**
   * The pictures of cards, or null if they are off. `choice` is what --pictures says, or null. The
   * last choice is kept as the file pictures/off.
   */
  private static Pictures pictures(Path folder, String choice) {
    Path off = folder.resolve("pictures").resolve("off");
    if (choice != null && !choice.equals("yes") && !choice.equals("no")) {
      throw new IllegalStateException("--pictures must be yes or no.");
    }
    try {
      if ("no".equals(choice)) {
        Files.createDirectories(off.getParent());
        Files.write(off, new byte[0]);
      } else if ("yes".equals(choice)) {
        Files.deleteIfExists(off);
      }
    } catch (IOException e) {
      System.err.println("The choice for pictures could not be saved in " + off.getParent() + ".");
    }
    boolean on = choice != null ? choice.equals("yes") : !Files.exists(off);
    return on ? new Pictures(folder) : null;
  }

  /** On Ctrl+C, a closed window or SIGTERM: stop the set and wait for its files. */
  private static void endWithTheApp(Launcher launcher) {
    Runtime.getRuntime()
        .addShutdownHook(
            new Thread(
                () -> {
                  try {
                    launcher.close();
                  } catch (InterruptedException e) {
                    // The game's process ends all the same, when its stdin closes.
                  }
                }));
  }

  /** On Ctrl+C, a closed window or SIGTERM: stop the game and wait for its files. */
  private static void endWithTheApp(Table table, CountDownLatch over) {
    Runtime.getRuntime()
        .addShutdownHook(
            new Thread(
                () -> {
                  table.stop();
                  try {
                    if (!over.await(5, TimeUnit.SECONDS)) {
                      table.kill();
                    }
                  } catch (InterruptedException e) {
                    // The game's process ends all the same, when its stdin closes.
                  }
                }));
  }

  /** Plays the game and says how it ended. `over` is counted down when its files are written. */
  private static void play(Path folder, Table table, CountDownLatch over) {
    String problem = null;
    try {
      ObjectNode game = table.play();
      if (game != null) {
        Path files = folder.resolve("games").resolve(game.get("folder").asString());
        System.out.println(told(game, Games.lastTurn(files)));
      }
    } catch (IOException e) {
      problem = e.getMessage();
    } catch (InterruptedException | RuntimeException e) {
      problem = "Something went wrong: " + e;
    }
    if (problem != null) {
      System.err.println(problem);
    }
    // Before exit(), which waits for the hook.
    over.countDown();
    if (problem != null) {
      System.exit(1);
    }
  }

  /**
   * The line for a game that is over. `game` is its summary, `on` is Games.lastTurn of its folder.
   */
  static String told(ObjectNode game, String on) {
    String winner = game.get("winner").asString();
    String turn = on.isEmpty() || winner.equals("void") ? "" : ", " + on;
    return "Game "
        + game.get("game").asInt()
        + ": "
        + winner
        + turn
        + " ("
        + game.get("detail").asString()
        + ")";
  }

  /**
   * The address in friends.txt of `folder`, or null if there is none. IllegalStateException, with
   * the text for the person.
   */
  static String friendsFile(Path folder) throws IOException {
    // What the file holds is never repeated: it may be something that was pasted by mistake.
    String refusal =
        "friends.txt in "
            + folder
            + " must hold only the address that Tailscale Serve shows, such as"
            + " https://my-computer.tail1234.ts.net. Without friends, delete the file.";
    try {
      Path file = folder.resolve("friends.txt");
      if (Files.size(file) > 1_000_000) {
        throw new IllegalStateException(); // No address, and it might not fit in memory.
      }
      String text = Files.readString(file);
      // Notepad can put an invisible mark at the start.
      if (text.startsWith("\uFEFF")) {
        text = text.substring(1);
      }
      List<String> lines = text.lines().map(String::strip).filter(l -> !l.isEmpty()).toList();
      if (lines.isEmpty()) {
        return null;
      }
      if (lines.size() == 1) {
        friends(lines.get(0)); // Refuses what is not such an address.
        return lines.get(0);
      }
    } catch (NoSuchFileException e) {
      return null;
    } catch (IOException | IllegalStateException e) {
      // Cannot be read, or not an address.
    }
    throw new IllegalStateException(refusal);
  }

  /** The setting in its short form. IllegalStateException, with the text for the person. */
  static String friends(String setting) {
    Matcher address = FRIENDS.matcher(setting);
    if (!address.matches()
        || address.group(1) != null && Integer.parseInt(address.group(1)) > 65535) {
      throw new IllegalStateException(
          "--friends must be the address that Tailscale Serve shows, such as"
              + " https://my-computer.tail1234.ts.net.");
    }
    return setting.toLowerCase(Locale.ROOT).replaceFirst("/$", "").replaceFirst(":443$", "");
  }

  static InetAddress here() {
    try {
      return InetAddress.getByName(HERE);
    } catch (UnknownHostException e) {
      throw new AssertionError(e); // An address in numbers is not looked up.
    }
  }

  /**
   * Starts the server on the first free port. IllegalStateException, with the text for the person,
   * if it cannot.
   */
  static ConfigurableApplicationContext start(Path folder, int first, int last, String... args) {
    return start(folder, new Launcher(folder), first, last, args);
  }

  /** The game of the command line, with the pictures of its cards. */
  private static ConfigurableApplicationContext start(
      Path folder, Table table, Pictures pictures, int first, int last, String[] args) {
    return start(folder, table, null, pictures, null, 0, false, first, last, args);
  }

  /** The menu, with the pictures of cards. */
  private static ConfigurableApplicationContext start(
      Path folder, Launcher launcher, Pictures pictures, int first, int last, String[] args) {
    return start(folder, null, launcher, pictures, null, 0, false, first, last, args);
  }

  /** Starts the server with the menu of `launcher`. */
  static ConfigurableApplicationContext start(
      Path folder, Launcher launcher, int first, int last, String... args) {
    return start(folder, null, launcher, null, null, 0, false, first, last, args);
  }

  /** The same, showing the game of `table` live. It does not play it. */
  static ConfigurableApplicationContext start(
      Path folder, Table table, int first, int last, String... args) {
    return start(folder, table, null, null, null, 0, false, first, last, args);
  }

  /** The same, with a port for friends if `friends` is the setting. */
  static ConfigurableApplicationContext start(
      Path folder,
      Launcher launcher,
      String friends,
      int friendsPort,
      int first,
      int last,
      String... args) {
    return start(folder, null, launcher, null, friends, friendsPort, false, first, last, args);
  }

  static ConfigurableApplicationContext start(
      Path folder,
      Table table,
      Launcher launcher,
      Pictures pictures,
      String friends,
      int friendsPort,
      boolean fromFile,
      int first,
      int last,
      String[] args) {
    for (int port = first; port <= last; port++) {
      int other = friends == null ? 0 : friendsPort;
      ConfigurableApplicationContext app =
          tryPort(folder, table, launcher, pictures, friends, other, fromFile, port, args);
      if (app != null) {
        return app;
      }
    }
    throw new IllegalStateException("Could not start the viewer.");
  }

  /** null if the port is taken. */
  private static ConfigurableApplicationContext tryPort(
      Path folder,
      Table table,
      Launcher launcher,
      Pictures pictures,
      String friends,
      int friendsPort,
      boolean fromFile,
      int port,
      String[] args) {
    AtomicReference<String> problem = new AtomicReference<>();
    SpringApplication spring = new SpringApplication(ViewerApp.class);
    // Runs when Spring has read every setting, and before anything listens.
    spring.addInitializers(
        context -> {
          try {
            Web web = check(context.getEnvironment(), folder, table, launcher, pictures, friends);
            // Asked first, because Spring logs an error for a port it finds taken.
            if (friendsPort != 0) {
              try {
                new ServerSocket(friendsPort, 1, here()).close();
              } catch (IOException e) {
                throw new IllegalStateException(
                    "Port "
                        + friendsPort
                        + " is taken, and friends need it. Close the other program, or "
                        + (fromFile ? "delete friends.txt." : "start without --friends."));
              }
            }
            new ServerSocket(port, 1, here()).close();
            ((GenericApplicationContext) context)
                .registerBean(
                    TomcatServletWebServerFactory.class, () -> web.server(port, friendsPort));
            return;
          } catch (IllegalStateException e) {
            problem.set(e.getMessage());
          } catch (IOException e) {
            // Taken.
          }
          // Spring passes this one on without logging it.
          throw new SpringApplication.AbandonedRunException();
        });
    // The command line beats the environment, so these cannot be changed from there.
    String[] all =
        Stream.concat(
                Stream.of(args),
                Stream.of(
                    "--spring.main.web-application-type=servlet",
                    "--spring.main.banner-mode=off",
                    "--spring.main.log-startup-info=false",
                    "--logging.level.root=warn",
                    "--debug=false",
                    "--trace=false"))
            .toArray(String[]::new);
    try {
      return spring.run(all);
    } catch (SpringApplication.AbandonedRunException e) {
      if (problem.get() != null) {
        throw new IllegalStateException(problem.get());
      }
      return null;
    } catch (RuntimeException e) {
      // Another program took a port between the two.
      if (e instanceof PortInUseException || e.getCause() instanceof PortInUseException) {
        return null;
      }
      throw e;
    }
  }

  private static Web check(
      Environment settings,
      Path folder,
      Table table,
      Launcher launcher,
      Pictures pictures,
      String friends) {
    String address = settings.getProperty("server.address");
    if (address != null && !address.equals(HERE)) {
      throw new IllegalStateException(
          "The viewer answers only this computer, so its address has to be 127.0.0.1, not \""
              + address
              + "\".");
    }
    return new Web(folder, table, launcher, pictures, friends);
  }

  /** The command that opens the browser, on the system that `os` names. */
  static List<String> opener(String os, String url) {
    if (os.startsWith("Windows")) {
      return List.of("rundll32", "url.dll,FileProtocolHandler", url);
    }
    return List.of(os.startsWith("Mac") ? "open" : "xdg-open", url);
  }

  private static void open(String url) {
    try {
      new ProcessBuilder(opener(System.getProperty("os.name"), url))
          .redirectOutput(ProcessBuilder.Redirect.DISCARD)
          .redirectError(ProcessBuilder.Redirect.DISCARD)
          .start();
    } catch (IOException e) {
      // The address is on the screen.
    }
  }
}
