// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.WebTest.folder;
import static com.dnabusleyllc.magictable.app.WebTest.freePorts;
import static com.dnabusleyllc.magictable.app.WebTest.get;
import static com.dnabusleyllc.magictable.app.WebTest.start;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.Inet6Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.web.server.context.WebServerApplicationContext;

class ViewerAppTest {
  @TempDir Path temp;

  /** The app as the person runs it, in a Java of its own. It stops when its stdin closes. */
  static final class Child {
    public static void main(String[] args) {
      Thread watch =
          new Thread(
              () -> {
                try {
                  System.in.readAllBytes();
                } catch (IOException e) {
                  // Closed.
                }
                System.exit(0);
              });
      watch.setDaemon(true);
      watch.start();
      ViewerApp.main(args);
    }
  }

  private static Process child(Path in, Map<String, String> environment, String... args)
      throws IOException {
    List<String> command =
        new ArrayList<>(
            List.of(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-cp",
                System.getProperty("java.class.path"),
                Child.class.getName(),
                "--no-browser"));
    command.addAll(List.of(args));
    ProcessBuilder builder = new ProcessBuilder(command).directory(in.toFile());
    builder.environment().putAll(environment);
    return builder.start();
  }

  /** For a start that fails: exit code 1, the message on stderr and nothing on stdout. */
  private static void assertStops(Process process, String message) throws Exception {
    try {
      assertTrue(process.waitFor(20, TimeUnit.SECONDS), "still running: " + message);
      assertEquals("", new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8));
      assertEquals(
          message + "\n",
          new String(process.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
      assertEquals(1, process.exitValue());
    } finally {
      process.destroyForcibly();
    }
  }

  private static boolean answers(InetAddress address, int port) {
    try (Socket socket = new Socket()) {
      socket.connect(new InetSocketAddress(address, port), 200);
      return true;
    } catch (IOException e) {
      return false;
    }
  }

  @Test
  void thisComputerOnly() throws Exception {
    try (var server = start(folder(temp))) {
      assertTrue(answers(InetAddress.getByName("127.0.0.1"), server.port()));
      List<InetAddress> others =
          new ArrayList<>(
              NetworkInterface.networkInterfaces()
                  .flatMap(NetworkInterface::inetAddresses)
                  .filter(a -> !a.getHostAddress().equals("127.0.0.1"))
                  // A link-local address needs more than itself to be reached.
                  .filter(a -> !(a instanceof Inet6Address && a.isLinkLocalAddress()))
                  .toList());
      others.add(InetAddress.getByName("::1"));
      for (InetAddress address : others) {
        assertTrue(!answers(address, server.port()), "it answers on " + address);
      }
    }
  }

  private static String refusal(String address) {
    return "The viewer answers only this computer, so its address has to be 127.0.0.1, not \""
        + address
        + "\".";
  }

  @Test
  void otherAddressesRefused() throws Exception {
    Path folder = folder(temp.resolve("folder"));
    int port = freePorts(1);
    InetAddress here = InetAddress.getByName("127.0.0.1");
    for (String address : List.of("0.0.0.0", "::", "localhost", "")) {
      String message =
          assertThrows(
                  IllegalStateException.class,
                  () -> ViewerApp.start(folder, port, port, "--server.address=" + address))
              .getMessage();
      assertEquals(refusal(address), message);
      assertTrue(!answers(here, port), address);
    }
    System.setProperty("server.address", "0.0.0.0");
    try {
      assertEquals(
          refusal("0.0.0.0"),
          assertThrows(IllegalStateException.class, () -> ViewerApp.start(folder, port, port))
              .getMessage());
    } finally {
      System.clearProperty("server.address");
    }
    // It comes first: before a folder without a page, and before any port is looked at.
    assertEquals(
        refusal("::"),
        assertThrows(
                IllegalStateException.class,
                () -> ViewerApp.start(temp, port, port, "--server.address=::"))
            .getMessage());
    assertTrue(!answers(here, port));
    // From the environment, and from a file where the app is started.
    Path file = Files.createDirectories(temp.resolve("file"));
    Files.writeString(file.resolve("application.properties"), "server.address=0.0.0.0\n");
    Process empty = child(folder, Map.of("SERVER_ADDRESS", ""));
    Process written = child(file, Map.of(), "--folder=" + folder);
    assertStops(empty, refusal(""));
    assertStops(written, refusal("0.0.0.0"));
  }

  @Test
  void noForge() throws IOException {
    try (Stream<Path> sources = Files.walk(Path.of("src/main/java"))) {
      List<Path> files = sources.filter(Files::isRegularFile).toList();
      assertTrue(files.size() >= 3, files.toString());
      for (Path file : files) {
        assertTrue(!Files.readString(file).matches("(?s).*\\bforge\\..*"), file.toString());
      }
    }
    for (String name : List.of("forge.game.Game", "com.dnabusleyllc.magictable.ClaudeController")) {
      assertThrows(ClassNotFoundException.class, () -> Class.forName(name), name);
    }
  }

  @Test
  void nextFreePort() throws Exception {
    Path folder = folder(temp);
    InetAddress here = InetAddress.getByName("127.0.0.1");
    int first = freePorts(3);
    try (ServerSocket one = new ServerSocket(first, 1, here);
        ServerSocket two = new ServerSocket(first + 1, 1, here)) {
      try (var app = ViewerApp.start(folder, first, first + 2)) {
        assertEquals(first + 2, ((WebServerApplicationContext) app).getWebServer().getPort());
        assertEquals(
            "Could not start the viewer.",
            assertThrows(
                    IllegalStateException.class, () -> ViewerApp.start(folder, first, first + 2))
                .getMessage());
      }
    }
    // Read from the source: the owner may hold any port of the range, so running main cannot tell.
    assertTrue(
        Files.readString(Path.of("src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"))
            .contains("app = start(folder, 8777, 8796, args);"),
        "main has to use 8777 to 8796");
    // main: its range, the newest game, two lines and nothing else. No setting moves the port.
    WebTest.replay(folder, "g2", "{\"frames\": [], \"feed\": []}");
    Process process =
        child(
            folder,
            Map.of("SERVER_PORT", "1", "DEBUG", "true", "SERVER_SERVLET_CONTEXT_PATH", "/x"));
    try (BufferedReader out =
        new BufferedReader(
            new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
      String line = out.readLine();
      assertNotNull(line, "nothing was printed");
      var address =
          java.util.regex.Pattern.compile("Watch it here: http://127\\.0\\.0\\.1:(\\d+)/#g2")
              .matcher(line);
      assertTrue(address.matches(), line);
      int port = Integer.parseInt(address.group(1));
      assertTrue(port >= 8777 && port <= 8796, line);
      assertEquals("Press Ctrl+C to stop.", out.readLine());
      assertEquals(200, WebTest.ask(port, get("/games")).status());
      process.getOutputStream().close();
      assertTrue(process.waitFor(20, TimeUnit.SECONDS));
      assertEquals(null, out.readLine());
      assertEquals("", new String(process.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
    } finally {
      process.destroyForcibly();
    }
  }

  @Test
  void nothingToShow() throws Exception {
    Path folder = Files.createDirectories(temp.resolve("folder"));
    int port = freePorts(1);
    String noPage = "There is no usable viewer.html in " + folder + ".";
    assertEquals(noPage, message(folder, port));
    Files.writeString(folder.resolve("viewer.html"), "<p>no script</p>");
    assertEquals(noPage, message(folder, port));
    Files.writeString(folder.resolve("viewer.html"), "<script></script>");
    String noGames = "No recorded games yet. Play one with play.py first.";
    assertEquals(noGames, message(folder, port));
    Files.createDirectories(folder.resolve("games/unfinished"));
    assertEquals(noGames, message(folder, port));
    assertTrue(!answers(InetAddress.getByName("127.0.0.1"), port));
    assertStops(child(folder, Map.of()), noGames);
  }

  private static String message(Path folder, int port) {
    return assertThrows(IllegalStateException.class, () -> ViewerApp.start(folder, port, port))
        .getMessage();
  }
}
