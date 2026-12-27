// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.UnknownHostException;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Objects;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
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

  public static void main(String[] args) {
    Path folder = Path.of("");
    boolean browser = true;
    String deckA = null;
    String deckB = null;
    for (String arg : args) {
      if (arg.startsWith("--folder=")) {
        folder = Path.of(arg.substring("--folder=".length()));
      } else if (arg.equals("--no-browser")) {
        browser = false;
      } else if (arg.startsWith("--deck-a=")) {
        deckA = arg.substring("--deck-a=".length());
      } else if (arg.startsWith("--deck-b=")) {
        deckB = arg.substring("--deck-b=".length());
      }
    }
    folder = folder.toAbsolutePath().normalize();
    Table table = null;
    ConfigurableApplicationContext app = null;
    try {
      if (deckA != null || deckB != null) {
        table =
            new Table(
                folder,
                1,
                new Table.Player("Ada", "ai", Objects.toString(deckA, "")),
                new Table.Player("Ben", "ai", Objects.toString(deckB, "")),
                Duration.ofMinutes(30));
      }
      app = start(folder, table, 8777, 8796, args);
    } catch (IllegalStateException e) {
      System.err.println(e.getMessage());
      System.exit(1);
    }
    int port = ((WebServerApplicationContext) app).getWebServer().getPort();
    // With a game of its own the page follows that one. Without, it opens the newest.
    String url = "http://" + HERE + ":" + port + "/";
    if (table == null) {
      url += "#" + new Games(folder).list().get(0).get("id").asString();
    }
    CountDownLatch over = new CountDownLatch(1);
    if (table != null) {
      endWithTheApp(table, over);
    }
    System.out.println("Watch it here: " + url);
    System.out.println("Press Ctrl+C to stop.");
    if (browser) {
      open(url);
    }
    if (table != null) {
      play(table, over);
    }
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
  private static void play(Table table, CountDownLatch over) {
    String problem = null;
    try {
      ObjectNode game = table.play();
      if (game != null) {
        System.out.println(
            "Game "
                + game.get("game").asInt()
                + ": "
                + game.get("winner").asString()
                + ", turn "
                + game.get("turns").asInt()
                + " ("
                + game.get("detail").asString()
                + ")");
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
    return start(folder, null, first, last, args);
  }

  /** The same, showing the game of `table` live. It does not play it. */
  static ConfigurableApplicationContext start(
      Path folder, Table table, int first, int last, String... args) {
    for (int port = first; port <= last; port++) {
      ConfigurableApplicationContext app = tryPort(folder, table, port, args);
      if (app != null) {
        return app;
      }
    }
    throw new IllegalStateException("Could not start the viewer.");
  }

  /** null if the port is taken. */
  private static ConfigurableApplicationContext tryPort(
      Path folder, Table table, int port, String[] args) {
    AtomicReference<String> problem = new AtomicReference<>();
    SpringApplication spring = new SpringApplication(ViewerApp.class);
    // Runs when Spring has read every setting, and before anything listens.
    spring.addInitializers(
        context -> {
          try {
            Web web = check(context.getEnvironment(), folder, table);
            // Asked first, because Spring logs an error for a port it finds taken.
            new ServerSocket(port, 1, here()).close();
            ((GenericApplicationContext) context)
                .registerBean(TomcatServletWebServerFactory.class, () -> web.server(port));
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
      // Another program took the port between the two.
      if (e instanceof PortInUseException || e.getCause() instanceof PortInUseException) {
        return null;
      }
      throw e;
    }
  }

  private static Web check(Environment settings, Path folder, Table table) {
    String address = settings.getProperty("server.address");
    if (address != null && !address.equals(HERE)) {
      throw new IllegalStateException(
          "The viewer answers only this computer, so its address has to be 127.0.0.1, not \""
              + address
              + "\".");
    }
    Web web = new Web(folder, table);
    if (table == null && new Games(folder).list().isEmpty()) {
      throw new IllegalStateException("No recorded games yet. Play one with play.py first.");
    }
    return web;
  }

  private static void open(String url) {
    boolean mac = System.getProperty("os.name").startsWith("Mac");
    try {
      new ProcessBuilder(mac ? "open" : "xdg-open", url)
          .redirectOutput(ProcessBuilder.Redirect.DISCARD)
          .redirectError(ProcessBuilder.Redirect.DISCARD)
          .start();
    } catch (IOException e) {
      // The address is on the screen.
    }
  }
}
