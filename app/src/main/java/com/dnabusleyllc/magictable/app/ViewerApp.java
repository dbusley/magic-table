// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.UnknownHostException;
import java.nio.file.Path;
import java.util.concurrent.atomic.AtomicReference;
import java.util.stream.Stream;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.tomcat.servlet.TomcatServletWebServerFactory;
import org.springframework.boot.web.server.PortInUseException;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.support.GenericApplicationContext;
import org.springframework.core.env.Environment;

public final class ViewerApp {
  private static final String HERE = "127.0.0.1";

  public static void main(String[] args) {
    Path folder = Path.of("");
    boolean browser = true;
    for (String arg : args) {
      if (arg.startsWith("--folder=")) {
        folder = Path.of(arg.substring("--folder=".length()));
      } else if (arg.equals("--no-browser")) {
        browser = false;
      }
    }
    folder = folder.toAbsolutePath().normalize();
    ConfigurableApplicationContext app = null;
    try {
      app = start(folder, 8777, 8796, args);
    } catch (IllegalStateException e) {
      System.err.println(e.getMessage());
      System.exit(1);
    }
    int port = ((WebServerApplicationContext) app).getWebServer().getPort();
    String newest = new Games(folder).list().get(0).get("id").asString();
    String url = "http://" + HERE + ":" + port + "/#" + newest;
    System.out.println("Watch it here: " + url);
    System.out.println("Press Ctrl+C to stop.");
    if (browser) {
      open(url);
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
    for (int port = first; port <= last; port++) {
      ConfigurableApplicationContext app = tryPort(folder, port, args);
      if (app != null) {
        return app;
      }
    }
    throw new IllegalStateException("Could not start the viewer.");
  }

  /** null if the port is taken. */
  private static ConfigurableApplicationContext tryPort(Path folder, int port, String[] args) {
    AtomicReference<String> problem = new AtomicReference<>();
    SpringApplication spring = new SpringApplication(ViewerApp.class);
    // Runs when Spring has read every setting, and before anything listens.
    spring.addInitializers(
        context -> {
          try {
            Web web = check(context.getEnvironment(), folder);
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

  private static Web check(Environment settings, Path folder) {
    String address = settings.getProperty("server.address");
    if (address != null && !address.equals(HERE)) {
      throw new IllegalStateException(
          "The viewer answers only this computer, so its address has to be 127.0.0.1, not \""
              + address
              + "\".");
    }
    Web web = new Web(folder);
    if (new Games(folder).list().isEmpty()) {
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
