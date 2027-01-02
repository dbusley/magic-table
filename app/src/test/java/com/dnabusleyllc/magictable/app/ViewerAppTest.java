// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.WebTest.folder;
import static com.dnabusleyllc.magictable.app.WebTest.freePorts;
import static com.dnabusleyllc.magictable.app.WebTest.get;
import static com.dnabusleyllc.magictable.app.WebTest.start;
import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.BindException;
import java.net.Inet6Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketAddress;
import java.net.SocketImpl;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledOnOs;
import org.junit.jupiter.api.condition.OS;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.Execution;
import org.junit.jupiter.api.parallel.ExecutionMode;
import org.springframework.boot.tomcat.TomcatWebServer;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import tools.jackson.databind.node.ObjectNode;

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

  static Process child(Path in, Map<String, String> environment, String... args)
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
    // The game would be started with it.
    builder.environment().remove("JAVA");
    builder.environment().putAll(environment);
    return builder.start();
  }

  /** For a start that fails: exit code 1, the message on stderr and nothing on stdout. */
  static void assertStops(Process process, String message) throws Exception {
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

  private static int connectors(ConfigurableApplicationContext app) {
    return ((TomcatWebServer) ((WebServerApplicationContext) app).getWebServer())
        .getTomcat()
        .getService()
        .findConnectors()
        .length;
  }

  @Test
  void friendsAreOffByDefault() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    try (var server = start(folder)) {
      assertEquals(1, connectors(server.app()));
      String options = server.ask(get("/options")).text();
      assertEquals(
          List.of(
              "launch", "running", "note", "error", "decks", "models", "person", "builder",
              "formats", "coach"),
          Games.JSON.readTree(options).properties().stream()
              .map(Map.Entry::getKey)
              .filter(k -> !k.equals("nomodel"))
              .toList());
      assertEquals(
          "{\"id\":\"\",\"frames\":[],\"feed\":[],\"cards\":{},\"live\":false}",
          server.ask(get("/game")).text());
      for (String[] seats : new String[][] {{"me", "friend"}, {"friend", "me"}}) {
        String set = FriendTest.set(seats[0], seats[1], "red", "auras");
        String refused = server.ask(WebTest.post("/start", set)).text();
        assertEquals(
            FriendTest.error(
                "That pilot is not available. If it is a local model, check that its server is"
                    + " running."),
            refused);
      }
      assertTrue(Files.notExists(folder.resolve("games")));
    }
    // Without the setting there is no second port, whatever number comes with it.
    Launcher launcher = new Launcher(folder);
    try {
      for (int again = 3; ; again--) {
        int first = freePorts(2);
        try (var app = ViewerApp.start(folder, launcher, null, first + 1, first, first)) {
          assertEquals(1, connectors(app));
          return;
        } catch (IllegalStateException e) {
          if (again == 0) {
            throw e;
          }
        }
      }
    } finally {
      launcher.close();
    }
  }

  private static List<InetAddress> otherAddresses() throws IOException {
    List<InetAddress> others =
        new ArrayList<>(
            NetworkInterface.networkInterfaces()
                .flatMap(NetworkInterface::inetAddresses)
                .filter(a -> !a.getHostAddress().equals("127.0.0.1"))
                .filter(a -> !(a instanceof Inet6Address && a.isLinkLocalAddress()))
                .toList());
    others.add(InetAddress.getByName("::1"));
    return others;
  }

  private static String taken(int port) {
    return "Port "
        + port
        + " is taken, and friends need it. Close the other program, or start"
        + " without --friends.";
  }

  @Test
  void friendsPortIsThisComputerOnly() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    InetAddress here = InetAddress.getByName("127.0.0.1");
    try (var servers = FriendTest.serve(folder)) {
      assertEquals(2, connectors(servers.app()));
      for (int port : List.of(servers.port(), servers.friendPort())) {
        assertTrue(answers(here, port), "" + port);
        for (InetAddress address : otherAddresses()) {
          assertTrue(!answers(address, port), port + " answers on " + address);
        }
      }
    }
    Launcher launcher = new Launcher(folder, new Pilots(folder, null), FriendTest.ADDRESS);
    try {
      for (int again = 3; ; again--) {
        try {
          onPortsOfTheTest(folder, launcher, here);
          return;
        } catch (IOException | IllegalStateException | AssertionError e) {
          // Another program may take one of the ports. A fault in the app fails every time.
          if (again == 0) {
            throw e;
          }
        }
      }
    } finally {
      launcher.close();
    }
  }

  private static void onPortsOfTheTest(Path folder, Launcher launcher, InetAddress here)
      throws Exception {
    int first = freePorts(3);
    for (String address : List.of("0.0.0.0", "::", "localhost", "")) {
      assertEquals(
          refusal(address),
          assertThrows(
                  IllegalStateException.class,
                  () ->
                      ViewerApp.start(
                          folder,
                          launcher,
                          FriendTest.ADDRESS,
                          first + 1,
                          first,
                          first,
                          "--server.address=" + address))
              .getMessage());
      assertTrue(!answers(here, first), address);
      assertTrue(!answers(here, first + 1), address);
    }
    // A friends' port that is taken is said, and the owner's does not listen.
    try (ServerSocket other = new ServerSocket(first + 1, 1, here)) {
      assertEquals(
          taken(first + 1),
          assertThrows(
                  IllegalStateException.class,
                  () ->
                      ViewerApp.start(
                          folder, launcher, FriendTest.ADDRESS, first + 1, first, first))
              .getMessage());
      assertTrue(!answers(here, first));
    }
    // An owner's port that is taken is passed over, and friends get theirs all the same.
    try (ServerSocket other = new ServerSocket(first, 1, here);
        var app =
            ViewerApp.start(folder, launcher, FriendTest.ADDRESS, first + 2, first, first + 1)) {
      assertEquals(first + 1, ((WebServerApplicationContext) app).getWebServer().getPort());
      assertTrue(answers(here, first + 2));
    }
  }

  private static final String NOT_FRIENDS =
      "--friends must be the address that Tailscale Serve shows, such as"
          + " https://my-computer.tail1234.ts.net.";

  @Test
  void friendsSetting() throws Exception {
    Map<String, String> good = new java.util.LinkedHashMap<>();
    good.put("https://my-computer.tail1234.ts.net", "https://my-computer.tail1234.ts.net");
    good.put("https://my-computer.tail1234.ts.net/", "https://my-computer.tail1234.ts.net");
    good.put("https://my-computer.tail1234.ts.net:443", "https://my-computer.tail1234.ts.net");
    good.put("https://my-computer.tail1234.ts.net:443/", "https://my-computer.tail1234.ts.net");
    good.put("HTTPS://My-Computer.Tail1234.TS.net", "https://my-computer.tail1234.ts.net");
    good.put("https://a.ts.net:8443/", "https://a.ts.net:8443");
    good.put("https://a.ts.net:65535", "https://a.ts.net:65535");
    good.put("https://a.ts.net:4430", "https://a.ts.net:4430");
    good.put("https://xn--a-b.b.ts.net", "https://xn--a-b.b.ts.net");
    good.forEach((from, to) -> assertEquals(to, ViewerApp.friends(from), from));
    for (String bad :
        List.of(
            "",
            "--friends",
            "http://a.ts.net",
            "a.ts.net",
            "https://ts.net",
            "https://.ts.net",
            "https://a..ts.net",
            "https://-a.ts.net",
            "https://a-.ts.net",
            "https://a_b.ts.net",
            "https://a.ts.net.",
            "https://a.ts.net.evil.example",
            "https://a.ts.nets",
            "https://a.tsxnet",
            "https://a.example",
            "https://a.evil.net",
            "https://evil.example/a.ts.net",
            "https://a.ts.net//",
            "https://a.ts.net/x",
            "https://a.ts.net/?x",
            "https://a.ts.net#x",
            "https://a.ts.net:",
            "https://a.ts.net:0",
            "https://a.ts.net:0443",
            "https://a.ts.net:65536",
            "https://a.ts.net:x",
            "https://user@a.ts.net",
            "https://a.ts.net ",
            " https://a.ts.net",
            "https://a.ts.net\n",
            "https://a.\u212A.ts.net",
            "https://100.64.0.1")) {
      assertEquals(
          NOT_FRIENDS,
          assertThrows(IllegalStateException.class, () -> ViewerApp.friends(bad), bad).getMessage(),
          bad);
    }
    Path folder = TableTest.standIn(temp.resolve("folder"));
    for (String bad : List.of("--friends", "--friends=", "--friends=http://a.ts.net")) {
      assertStops(child(folder, Map.of(), "--folder=" + folder, bad), NOT_FRIENDS);
    }
    String menu = "--friends works only with the menu, without decks on the command line.";
    for (String with : List.of("--deck-a=red", "--deck-b=auras", "--format=brawl", "--format=")) {
      assertStops(
          child(folder, Map.of(), "--folder=" + folder, "--friends=" + FriendTest.ADDRESS, with),
          menu);
    }
    // Nothing is written for a start that is refused.
    assertStops(
        child(folder, Map.of(), "--folder=" + folder, "--friends=x", "--pictures=no"), NOT_FRIENDS);
    assertTrue(Files.notExists(folder.resolve("pictures")));
    // The port is one that the tests do not use, so what main does with it is read from the source.
    assertEquals(8797, ViewerApp.FRIENDS_PORT);
    String main =
        Files.readString(Path.of("src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"));
    assertTrue(
        main.replaceAll("\\s+", " ")
            .contains(
                "folder, null, launcher, pictures, friends, FRIENDS_PORT, fromFile, 8777, 8796,"
                    + " args);"),
        "main has to give friends port 8797, and the pictures too");
    // Spec 074: without them here, no friend would get a picture.
    // Spec 110: an address from friends.txt gets the same short form, or no request would fit it.
    assertTrue(
        main.contains("String friends = given == null ? null : friends(given);"),
        "main has to put every address in its short form");
    assertTrue(
        main.contains("new Launcher(folder, new Pilots(folder, null), friends, pictures);"),
        "main has to give the pictures to the launcher");
  }

  private static final String OWN_ADDRESS = "https://my-computer.tail1234.ts.net";

  private static String noAddress(Path folder) {
    return "friends.txt in "
        + folder
        + " must hold only the address that Tailscale Serve shows, such as"
        + " https://my-computer.tail1234.ts.net. Without friends, delete the file.";
  }

  @Test
  void friendsFromTheFile() throws Exception {
    Path folder = Files.createDirectories(temp.resolve("folder"));
    Path file = folder.resolve("friends.txt");
    String mark = "\uFEFF"; // What Notepad can put at the start.
    String a = OWN_ADDRESS;
    assertEquals(null, ViewerApp.friendsFile(folder));
    assertTrue(Files.notExists(file), "the app never writes the file");
    assertEquals(null, ViewerApp.friendsFile(temp.resolve("none")));
    for (String empty :
        List.of("", "\n", "\r\n\r\n", "\r", "  \n\t\n   ", mark, mark + "\r\n  \r\n")) {
      Files.writeString(file, empty);
      assertEquals(null, ViewerApp.friendsFile(folder), empty);
      assertArrayEquals(empty.getBytes(StandardCharsets.UTF_8), Files.readAllBytes(file), empty);
    }
    Map<String, String> good = new java.util.LinkedHashMap<>();
    for (String text :
        List.of(
            a,
            a + "\n",
            a + "\r\n",
            a + "\r",
            "  " + a + " \t\n",
            "\n\r\n  " + a + "\r\n\r\n",
            mark + a,
            mark + "  " + a + "\r\n",
            mark + "\r\n" + a + "\r\n")) {
      good.put(text, a);
    }
    good.put(a + "/\n", a + "/");
    good.put(a + ":8443\n", a + ":8443");
    good.put("HTTPS://My-Computer.tail1234.TS.net\n", "HTTPS://My-Computer.tail1234.TS.net");
    for (var one : good.entrySet()) {
      Files.writeString(file, one.getKey());
      assertEquals(one.getValue(), ViewerApp.friendsFile(folder), one.getKey());
      assertArrayEquals(
          one.getKey().getBytes(StandardCharsets.UTF_8), Files.readAllBytes(file), one.getKey());
    }
    List<byte[]> bad = new ArrayList<>();
    for (String text :
        List.of(
            a + "\n" + a,
            a + "\r\n" + a + "\r\n",
            a + "\r" + a,
            a + "\nhello\n",
            "hello\n" + a,
            a + " " + a,
            "my-computer.tail1234.ts.net",
            "http://my-computer.tail1234.ts.net",
            a + ".evil.example",
            a + "/x",
            a + ":65536",
            "https://100.64.0.1",
            "--friends=" + a,
            '"' + a + '"',
            "# " + a,
            a + "\0",
            a + mark,
            mark + mark + a)) {
      bad.add(text.getBytes(StandardCharsets.UTF_8));
    }
    bad.add(a.getBytes(StandardCharsets.UTF_16)); // Not UTF-8.
    bad.add((a + "\n\u00e9").getBytes(StandardCharsets.ISO_8859_1));
    bad.add(new byte[] {(byte) 0xff});
    for (byte[] bytes : bad) {
      Files.write(file, bytes);
      String text = new String(bytes, StandardCharsets.UTF_8);
      assertEquals(
          noAddress(folder),
          assertThrows(IllegalStateException.class, () -> ViewerApp.friendsFile(folder), text)
              .getMessage(),
          text);
      // The app never writes, changes or deletes it.
      assertArrayEquals(bytes, Files.readAllBytes(file), text);
    }
    // Far too large to hold an address: refused without reading it into memory.
    Files.writeString(file, "\n".repeat(1_000_001));
    assertEquals(
        noAddress(folder),
        assertThrows(IllegalStateException.class, () -> ViewerApp.friendsFile(folder))
            .getMessage());
    // There, and cannot be read.
    Files.delete(file);
    Files.createDirectory(file);
    assertEquals(
        noAddress(folder),
        assertThrows(IllegalStateException.class, () -> ViewerApp.friendsFile(folder))
            .getMessage());
  }

  /** A folder of the download with its files in place, so that a start copies and says nothing. */
  private Path installed(Path from) throws Exception {
    ShippedTest.shipped(from);
    Path folder = temp.resolve("Magic Table Files").toAbsolutePath().normalize();
    Shipped.into(from, folder, line -> {});
    return folder;
  }

  /**
   * A start that ends with `message`. --pictures=maybe refuses whatever the app would let through,
   * so that no start here ever takes a port.
   */
  private void refusedStart(String message, String... args) throws Exception {
    List<String> all = new ArrayList<>(List.of(args));
    all.add("--pictures=maybe");
    assertStops(child(temp, Map.of(), all.toArray(String[]::new)), message);
  }

  private static final String NO_PICTURES = "--pictures must be yes or no.";

  private static final String ONLY_THE_MENU =
      "--friends works only with the menu, without decks on the command line.";

  /**
   * The app in a Java where every port is taken: it prints what main tries to listen on, and
   * nothing is ever bound. So main runs whole, and the ports of the app stay untouched. That holds
   * only as long as main tries each port with a ServerSocket before it starts Tomcat.
   */
  static final class NoPorts {
    @SuppressWarnings("deprecation") // The only way to stand in for a ServerSocket of main.
    public static void main(String[] args) throws IOException {
      ServerSocket.setSocketFactory(Refusing::new);
      ViewerApp.main(args);
    }
  }

  private static final class Refusing extends SocketImpl {
    @Override
    protected void bind(InetAddress address, int port) throws IOException {
      System.out.println("bind " + address.getHostAddress() + " " + port);
      throw new BindException("no ports here");
    }

    @Override
    protected void create(boolean stream) {}

    @Override
    protected void close() {}

    @Override
    public void setOption(int option, Object value) {}

    @Override
    public Object getOption(int option) {
      return null;
    }

    @Override
    protected void connect(String host, int port) throws IOException {
      throw new IOException();
    }

    @Override
    protected void connect(InetAddress address, int port) throws IOException {
      throw new IOException();
    }

    @Override
    protected void connect(SocketAddress address, int timeout) throws IOException {
      throw new IOException();
    }

    @Override
    protected void listen(int backlog) throws IOException {
      throw new IOException();
    }

    @Override
    protected void accept(SocketImpl other) throws IOException {
      throw new IOException();
    }

    @Override
    protected InputStream getInputStream() throws IOException {
      throw new IOException();
    }

    @Override
    protected OutputStream getOutputStream() throws IOException {
      throw new IOException();
    }

    @Override
    protected int available() throws IOException {
      throw new IOException();
    }

    @Override
    protected void sendUrgentData(int data) throws IOException {
      throw new IOException();
    }
  }

  /** What NoPorts printed and why it ended, for a start with these options. */
  private List<String> tried(String... args) throws Exception {
    List<String> command =
        new ArrayList<>(
            List.of(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-cp",
                System.getProperty("java.class.path"),
                NoPorts.class.getName(),
                "--no-browser",
                "--pictures=no"));
    command.addAll(List.of(args));
    Process app = new ProcessBuilder(command).directory(temp.toFile()).start();
    try {
      assertTrue(app.waitFor(40, TimeUnit.SECONDS), "still running");
      assertEquals(1, app.exitValue());
      return List.of(
          new String(app.getInputStream().readAllBytes(), StandardCharsets.UTF_8),
          new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
    } finally {
      app.destroyForcibly();
    }
  }

  /** Which ports main asks for: the friends' port first, and only with an address. */
  private void portsOfMain(Path from, Path folder) throws Exception {
    // A page that the app accepts, as main gets as far as the ports.
    Files.copy(
        WebTest.REPOSITORY.resolve("viewer.html"),
        from.resolve("viewer.html"),
        StandardCopyOption.REPLACE_EXISTING);
    String[] download = {"--from=" + from, "--folder=" + folder};
    String[] option = {download[0], download[1], "--friends=https://a.ts.net"};
    String taken =
        "Port 8797 is taken, and friends need it. Close the other program, or delete"
            + " friends.txt.\n";

    Files.deleteIfExists(folder.resolve("friends.txt"));
    List<String> without = tried(download);
    assertEquals("Could not start the viewer.\n", without.get(1));
    assertTrue(without.get(0).startsWith("bind 127.0.0.1 8777\n"), without.get(0));
    assertTrue(!without.get(0).contains("8797"), without.get(0));

    Files.writeString(folder.resolve("friends.txt"), "HTTPS://My-Computer.tail1234.ts.net/\r\n");
    assertEquals(List.of("bind 127.0.0.1 8797\n", taken), tried(download));
    assertEquals(
        List.of(
            "bind 127.0.0.1 8797\n",
            taken.replace("delete friends.txt.", "start without --friends.")),
        tried(option));
    // Without --from the file is not read, though it is in the folder.
    assertEquals(without, tried(download[1]));
    Files.delete(folder.resolve("friends.txt"));
  }

  @Test
  void theFileTurnsFriendsOn() throws Exception {
    Path from = temp.resolve("from");
    Path folder = installed(from);
    String[] download = {"--from=" + from, "--folder=" + folder, "--deck-a=red"};
    // With decks a start is refused only if friends are on, so this shows what main has read.
    refusedStart(NO_PICTURES, download);
    Files.writeString(folder.resolve("friends.txt"), OWN_ADDRESS + "\r\n");
    refusedStart(ONLY_THE_MENU, download);
    // Without --from the file is not read, a good one or a bad one.
    refusedStart(NO_PICTURES, "--folder=" + folder, "--deck-a=red");
    Files.writeString(folder.resolve("friends.txt"), "not an address");
    refusedStart(NO_PICTURES, "--folder=" + folder, "--deck-a=red");
    refusedStart(NO_PICTURES, "--folder=" + folder);
    portsOfMain(from, folder);

    // What main starts with that address, on free ports: the friends' port and an invitation.
    Path table = FriendTest.friendly(temp.resolve("table"));
    Files.writeString(table.resolve("friends.txt"), OWN_ADDRESS + "\n");
    String friends = ViewerApp.friends(ViewerApp.friendsFile(table));
    try (var servers = FriendTest.serve(table, friends)) {
      assertEquals(2, connectors(servers.app()));
      assertTrue(servers.options().get("friends").asBoolean());
      FriendTest.startFriend(servers, 1);
      assertEquals(
          OWN_ADDRESS + "/#seat=" + servers.secret(), servers.options().get("link").asString());
    }
    // And without the file: one port, and no invitation.
    Files.delete(table.resolve("friends.txt"));
    assertEquals(null, ViewerApp.friendsFile(table));
    Launcher launcher = new Launcher(table);
    try {
      for (int again = 3; ; again--) {
        int first = freePorts(2);
        try (var app = ViewerApp.start(table, launcher, null, first + 1, first, first)) {
          assertEquals(1, connectors(app));
          assertTrue(!launcher.options().has("friends"));
          assertTrue(!launcher.options().has("link"));
          return;
        } catch (IllegalStateException e) {
          if (again == 0) {
            throw e;
          }
        }
      }
    } finally {
      launcher.close();
    }
  }

  @Test
  void aBadFileIsRefused() throws Exception {
    Path from = temp.resolve("from");
    Path folder = installed(from);
    Path file = folder.resolve("friends.txt");
    String[] download = {"--from=" + from, "--folder=" + folder};
    // Exactly the refusal, so nothing of what the file holds is in it.
    for (byte[] bad :
        List.of(
            "https://evil.example/secret-words\n".getBytes(StandardCharsets.UTF_8),
            (OWN_ADDRESS + "\n--server.address=0.0.0.0\n").getBytes(StandardCharsets.UTF_8),
            OWN_ADDRESS.getBytes(StandardCharsets.UTF_16))) {
      Files.write(file, bad);
      refusedStart(noAddress(folder), download);
      assertArrayEquals(bad, Files.readAllBytes(file));
    }
    // --friends goes before the file, which is not read then.
    refusedStart(NO_PICTURES, download[0], download[1], "--friends=" + OWN_ADDRESS);
    Files.writeString(file, OWN_ADDRESS);
    for (String setting : List.of("--friends", "--friends=", "--friends=http://a.ts.net")) {
      refusedStart(NOT_FRIENDS, download[0], download[1], setting);
    }

    // A friends' port that is taken, for an address from the file and from the command line.
    Path table = TableTest.standIn(temp.resolve("table"));
    InetAddress here = InetAddress.getByName("127.0.0.1");
    Launcher launcher = new Launcher(table, new Pilots(table, null), OWN_ADDRESS);
    try {
      for (int again = 3; ; again--) {
        int first = freePorts(2);
        try (ServerSocket other = new ServerSocket(first + 1, 1, here)) {
          Map<Boolean, String> ends =
              Map.of(true, "or delete friends.txt.", false, "or start without --friends.");
          for (var one : ends.entrySet()) {
            assertEquals(
                "Port "
                    + (first + 1)
                    + " is taken, and friends need it. Close the other program, "
                    + one.getValue(),
                assertThrows(
                        IllegalStateException.class,
                        () ->
                            ViewerApp.start(
                                table,
                                null,
                                launcher,
                                null,
                                OWN_ADDRESS,
                                first + 1,
                                one.getKey(),
                                first,
                                first,
                                new String[0]))
                    .getMessage());
            assertTrue(!answers(here, first));
          }
          break;
        } catch (IOException e) {
          if (again == 0) {
            throw e;
          }
        }
      }
    } finally {
      launcher.close();
    }
    String main =
        Files.readString(Path.of("src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"));
    assertTrue(main.contains("boolean fromFile = from != null && setting == null;"), "main");
  }

  @Test
  void theFileOpensNothingElse() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    Files.writeString(folder.resolve("friends.txt"), "\uFEFF  " + OWN_ADDRESS + "/\r\n");
    InetAddress here = InetAddress.getByName("127.0.0.1");
    String host = "Host: my-computer.tail1234.ts.net";
    try (var servers = FriendTest.serve(folder, ViewerApp.friends(ViewerApp.friendsFile(folder)))) {
      for (int port : List.of(servers.port(), servers.friendPort())) {
        assertTrue(answers(here, port), "" + port);
        for (InetAddress address : otherAddresses()) {
          assertTrue(!answers(address, port), port + " answers on " + address);
        }
      }
      assertEquals(200, servers.friend(get("/", host)).status());
      for (String other :
          List.of(
              "Host: other.tail1234.ts.net",
              "Host: my-computer.tail1234.ts.net.evil.example",
              "Host: 127.0.0.1:" + servers.friendPort(),
              "Host: localhost")) {
        assertEquals(403, servers.friend(get("/", other)).status(), other);
      }
      for (String request :
          List.of(
              get("/game", host),
              get("/game", host, "X-Magic-Seat: wrong"),
              WebTest.post(
                  "/concede",
                  FriendTest.concede("friend-1"),
                  List.of(
                      host,
                      "X-Magic-Table: 1",
                      "Origin: " + OWN_ADDRESS,
                      "Content-Type: application/json")))) {
        var refused = servers.friend(request);
        assertEquals(403, refused.status(), request);
        assertEquals(FriendTest.BAD, refused.text(), request);
      }
      assertEquals(404, servers.friend(get("/options", host)).status());
    }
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
    String main =
        Files.readString(Path.of("src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"));
    for (String of : List.of("table", "launcher")) {
      assertTrue(
          main.contains("app = start(folder, " + of + ", pictures, 8777, 8796, args);"),
          "main has to use 8777 to 8796");
    }
    // main: its range, no game after the address, two lines and nothing else. No setting moves the
    // port.
    WebTest.replay(folder, "g2", "{\"frames\": [], \"feed\": []}");
    Process process =
        listening(
            folder,
            Map.of("SERVER_PORT", "1", "DEBUG", "true", "SERVER_SERVLET_CONTEXT_PATH", "/x"));
    try (BufferedReader out =
        new BufferedReader(
            new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
      StringBuilder said = new StringBuilder();
      int port = port(out, said);
      assertTrue(port >= 8777 && port <= 8796, said.toString());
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
    // Another copy of the tests can take a port that was free a moment ago. A port that the app
    // left open would answer every time.
    boolean listens = true;
    for (int attempt = 0; listens && attempt < 3; attempt++) {
      listens = leftListening(attempt);
    }
    assertTrue(!listens);
  }

  @Test
  void opensTheMenu() throws Exception {
    Path none = Files.createDirectories(temp.resolve("none"));
    assertEquals("There is no usable viewer.html in " + none + ".", message(none, freePorts(1)));
    // No finished game, and card data that does not match.
    Path empty = TableTest.standIn(temp.resolve("empty"));
    Path stale = TableTest.standIn(temp.resolve("stale"));
    Files.writeString(stale.resolve("runtime/.stamp"), "old\n");
    for (Path folder : List.of(empty, stale)) {
      Process app = listening(folder, Map.of(), "--folder=" + folder);
      try (BufferedReader out = lines(app)) {
        int port = port(out, new StringBuilder()); // The address has no #.
        String options = WebTest.ask(port, get("/options")).text();
        assertTrue(options.startsWith("{\"launch\":true,\"running\":false,"), options);
        app.getOutputStream().close();
        assertTrue(app.waitFor(20, TimeUnit.SECONDS));
        assertEquals(null, out.readLine());
        assertEquals("", new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
      } finally {
        app.destroyForcibly();
      }
      assertTrue(!Files.exists(folder.resolve("games")));
    }
  }

  /** Each start without a page, on one port. Says whether anything answers there. */
  private boolean leftListening(int attempt) throws Exception {
    Path folder = Files.createDirectories(temp.resolve("folder" + attempt));
    int port = freePorts(1);
    String noPage = "There is no usable viewer.html in " + folder + ".";
    assertEquals(noPage, message(folder, port));
    Files.writeString(folder.resolve("viewer.html"), "<p>no script</p>");
    assertEquals(noPage, message(folder, port));
    Files.writeString(folder.resolve("viewer.html"), "<script></script>");
    Files.delete(folder.resolve("viewer.html"));
    assertEquals(noPage, message(folder, port));
    return answers(InetAddress.getByName("127.0.0.1"), port);
  }

  private static String message(Path folder, int port) {
    return assertThrows(IllegalStateException.class, () -> ViewerApp.start(folder, port, port))
        .getMessage();
  }

  /** The app with a game between red and auras. */
  static Process playing(Path folder, Map<String, String> environment)
      throws IOException, InterruptedException {
    return playing(folder, environment, "--deck-a=red", "--deck-b=auras");
  }

  /** The same, with these arguments after the folder's. */
  static Process playing(Path folder, Map<String, String> environment, String... args)
      throws IOException, InterruptedException {
    List<String> all = new ArrayList<>(List.of("--folder=" + folder));
    all.addAll(List.of(args));
    for (int again = 3; ; again--) {
      List<Path> before = TableTest.games(folder);
      Process app = listening(folder, environment, all.toArray(String[]::new));
      boolean keep = false;
      try {
        // The table starts after the app listens.
        TableTest.until(
            "the table, or the end of the app",
            () -> !app.isAlive() || said(folder, before, "out.txt").contains("ready"));
        if (again == 0 || !TableTest.portTaken(said(folder, before, "err.txt"))) {
          keep = true;
          return app;
        }
        TableTest.deleteNewGames(folder, before);
      } finally {
        if (!keep) {
          app.destroyForcibly().waitFor();
        }
      }
    }
  }

  /** What the table of the game made since `before` has written to this file. */
  private static String said(Path folder, List<Path> before, String name) {
    try {
      StringBuilder said = new StringBuilder();
      for (Path game : TableTest.games(folder)) {
        if (!before.contains(game) && Files.exists(game.resolve(name))) {
          said.append(new String(Files.readAllBytes(game.resolve(name)), StandardCharsets.UTF_8));
        }
      }
      return said.toString();
    } catch (IOException e) {
      return "";
    }
  }

  /**
   * An app that gets as far as listening. Two test JVMs that start one at once can want the same
   * port, and Spring then says so on stdout. So one starts at a time.
   */
  static synchronized Process listening(Path in, Map<String, String> environment, String... args)
      throws IOException, InterruptedException {
    Path lock = Path.of(System.getProperty("java.io.tmpdir"), "magic-table-app-tests.lock");
    try (FileChannel file =
            FileChannel.open(lock, StandardOpenOption.CREATE, StandardOpenOption.WRITE);
        FileLock held = file.lock()) {
      Process app = child(in, environment, args);
      // It has said something, or it has ended.
      TableTest.until("the app", () -> !app.isAlive() || available(app) > 0);
      return app;
    }
  }

  private static int available(Process app) {
    try {
      return app.getInputStream().available();
    } catch (IOException e) {
      return 1;
    }
  }

  static BufferedReader lines(Process app) {
    return new BufferedReader(new InputStreamReader(app.getInputStream(), StandardCharsets.UTF_8));
  }

  /** The port from the first two lines, which are added to `said`. */
  static int port(BufferedReader out, StringBuilder said) throws IOException {
    String line = out.readLine();
    assertNotNull(line, "nothing was printed");
    var address =
        java.util.regex.Pattern.compile("Watch it here: http://127\\.0\\.0\\.1:(\\d+)/")
            .matcher(line);
    assertTrue(address.matches(), line);
    assertEquals("Press Ctrl+C to stop.", out.readLine());
    said.append(line);
    return Integer.parseInt(address.group(1));
  }

  /** For a game that does not start: exit code 1 and the message, after the address. */
  static void assertEndsWith(Process app, String message) throws Exception {
    try {
      assertTrue(app.waitFor(30, TimeUnit.SECONDS), "still running: " + message);
      assertEquals(
          message + "\n", new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
      assertEquals(
          2,
          new String(app.getInputStream().readAllBytes(), StandardCharsets.UTF_8).lines().count());
      assertEquals(1, app.exitValue());
    } finally {
      app.destroyForcibly();
    }
  }

  /** The answer for the saved game p1 from a start of the app with these options. */
  private static String asked(Path folder, String... options) throws Exception {
    List<String> all = new ArrayList<>(List.of("--folder=" + folder));
    all.addAll(List.of(options));
    Process app = listening(folder, Map.of(), all.toArray(String[]::new));
    try (BufferedReader out = lines(app)) {
      int port = port(out, new StringBuilder());
      String game = WebTest.ask(port, get("/game?id=p1")).text();
      // Only a key that nobody was given: a real one would ask Scryfall.
      assertEquals(404, WebTest.ask(port, get("/picture/" + "0".repeat(32))).status());
      app.getOutputStream().close();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertEquals("", new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
      return game;
    } finally {
      app.destroyForcibly();
    }
  }

  @Test
  void picturesOff() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("pictured"));
    WebTest.replay(folder, "p1", "{\"frames\": [1], \"feed\": [], \"cards\": {\"Shock\": {}}}");
    String before = "{\"frames\":[1],\"feed\":[],\"cards\":{\"Shock\":{}},\"live\":false}";
    Path off = folder.resolve("pictures/off");
    // At first they are on, and nothing is written.
    assertTrue(asked(folder).contains("\"pictures\":{\"Shock\":\""), "on at first");
    assertTrue(Files.notExists(folder.resolve("pictures")));
    // A game from the command line has them too.
    Process game = playing(folder, Map.of());
    try (BufferedReader out = lines(game)) {
      int port = port(out, new StringBuilder());
      String answer = WebTest.ask(port, get("/game?id=p1")).text();
      assertTrue(answer.contains("\"pictures\":{\"Shock\":\""), answer);
    } finally {
      game.destroy();
      assertTrue(game.waitFor(20, TimeUnit.SECONDS));
    }
    assertEquals(before, asked(folder, "--pictures=no"));
    assertEquals(0, Files.size(off));
    assertEquals(before, asked(folder));
    assertTrue(asked(folder, "--pictures=yes").contains("\"pictures\":{\"Shock\":\""));
    assertTrue(Files.notExists(off));
    assertTrue(asked(folder).contains("\"pictures\""));
    for (String value :
        List.of("--pictures=off", "--pictures=", "--pictures=No", "--pictures", "--pictures no")) {
      List<String> all = new ArrayList<>(List.of("--folder=" + folder));
      all.addAll(List.of(value.split(" ")));
      assertStops(
          child(folder, Map.of(), all.toArray(String[]::new)), "--pictures must be yes or no.");
    }
    assertTrue(Files.notExists(off));
    // A choice that cannot be saved still counts for this start.
    Files.delete(folder.resolve("pictures"));
    Files.writeString(folder.resolve("pictures"), "not a folder");
    Process app = listening(folder, Map.of(), "--folder=" + folder, "--pictures=no");
    try (BufferedReader out = lines(app)) {
      int port = port(out, new StringBuilder());
      assertEquals(before, WebTest.ask(port, get("/game?id=p1")).text());
      app.getOutputStream().close();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertEquals(
          "The choice for pictures could not be saved in " + folder.resolve("pictures") + ".\n",
          new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
    } finally {
      app.destroyForcibly();
    }
  }

  @Test
  void unknownDecks() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    Files.writeString(folder.resolve("decks/kinds.json"), "{}");
    Files.writeString(folder.resolve("decks/.txt"), "");
    Files.createDirectories(folder.resolve("decks/folder.txt"));
    assertEquals(List.of("auras", "control", "my_deck", "red"), Table.decks(folder));
    String message =
        "Pick a deck for both players, with --deck-a=NAME and --deck-b=NAME. There are: auras,"
            + " control, my_deck, red.";
    for (String wrong :
        List.of(
            "../decks/red",
            "",
            "Red",
            "red.txt",
            "kinds.json",
            "folder",
            folder.resolve("decks/red").toString())) {
      for (boolean first : new boolean[] {true, false}) {
        Table.Player bad = new Table.Player("Ada", "ai", wrong);
        Table.Player good = new Table.Player("Ben", "ai", "red");
        assertEquals(
            message,
            assertThrows(
                    IllegalStateException.class,
                    () ->
                        new Table(
                            folder, 1, first ? bad : good, first ? good : bad, TableTest.LONG))
                .getMessage(),
            wrong);
      }
    }
    // One option alone, an unknown name and an empty one, as the person types them.
    String in = "--folder=" + folder;
    List<Process> apps =
        List.of(
            child(folder, Map.of(), in, "--deck-a=red"),
            child(folder, Map.of(), in, "--deck-b=red"),
            child(folder, Map.of(), in, "--deck-a=red", "--deck-b=../decks/red"),
            child(folder, Map.of(), in, "--deck-a=", "--deck-b="));
    for (Process app : apps) {
      // Nothing on stdout, so it never came as far as listening.
      assertStops(app, message);
    }
    // The decks come first, then the card data, before anything listens or is made.
    Files.writeString(folder.resolve("runtime/.stamp"), "old\n");
    assertStops(child(folder, Map.of(), in, "--deck-a=red"), message);
    assertStops(
        playing(folder, Map.of()),
        "The card data is not unpacked, or does not match runtime.zip. In "
            + folder
            + ", run: python3 -c \"import runtime; runtime.ready()\"");
    assertTrue(!Files.exists(folder.resolve("games")));
  }

  @Test
  void playsAGame() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    // An older game does not put a # after the address: the page follows the live one.
    WebTest.replay(folder, "20200101-000000-1-1", "{\"frames\": [], \"feed\": []}");
    Process app = playing(folder, Map.of());
    try (BufferedReader out = lines(app)) {
      int port = port(out, new StringBuilder());
      assertEquals("Game 1: Ada, Ada's turn 5 (Ada life 20 | Ben life -2)", out.readLine());
      assertTrue(app.isAlive());
      assertTrue(!TableTest.alive(TableTest.pid(folder)));
      assertTrue(WebTest.ask(port, get("/games")).text().contains("\"winner\":\"Ada\""));
      // --deck-a is Ada's deck, and --deck-b is Ben's.
      assertTrue(
          WebTest.ask(port, get("/games"))
              .text()
              .contains("\"label\":\"Mono-Red vs Mono-White Auras\""));
      assertTrue(WebTest.ask(port, get("/game?id=live")).text().contains("\"live\":false"));
      app.getOutputStream().close();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertEquals(null, out.readLine());
      assertEquals("", new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
    } finally {
      app.destroyForcibly();
    }
  }

  private static ObjectNode over(String winner, int turns, String detail) {
    return Games.JSON
        .createObjectNode()
        .put("game", 2)
        .put("winner", winner)
        .put("turns", turns)
        .put("detail", detail);
  }

  @Test
  void tellsThePlayersOwnTurn() {
    assertEquals(
        "Game 2: Ben, Ben's turn 7 (Ada life -1 | Ben life 13)",
        ViewerApp.told(over("Ben", 13, "Ada life -1 | Ben life 13"), "Ben's turn 7"));
    assertEquals(
        "Game 2: draw, Ada's turn 15 (Ada life 0 | Ben life 0)",
        ViewerApp.told(over("draw", 30, "Ada life 0 | Ben life 0"), "Ada's turn 15"));
    assertEquals("Game 2: void (stopped)", ViewerApp.told(over("void", 0, "stopped"), ""));
    assertEquals(
        "Game 2: void (stopped)", ViewerApp.told(over("void", 0, "stopped"), "Ada's turn 3"));
    assertEquals(
        "Game 2: void (GAME CRASHED: boom)",
        ViewerApp.told(over("void", 0, "GAME CRASHED: boom"), "Ada's turn 3"));
    // Forge's number is not shown in its place.
    assertEquals("Game 2: Ben (Ada life -1)", ViewerApp.told(over("Ben", 13, "Ada life -1"), ""));
  }

  @Test
  void printsThePlayersOwnTurn() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    // Ben takes an extra turn, so only the log can tell that this one is Ben's third.
    TableTest.tell(
        folder,
        "gamelog",
        "Turn: Turn 1 (Ada)\nTurn: Turn 2 (Ben)\nTurn: Turn 3 (Ben)\nTurn: Turn 4 (Ada)\n"
            + "Turn: Turn 5 (Ben)\n");
    TableTest.tell(folder, "result", "GAME OVER. Winner: Ada on turn 5 | Ben life 0 |\n");
    Process app = playing(folder, Map.of());
    try (BufferedReader out = lines(app)) {
      port(out, new StringBuilder());
      // The turn is the last one's, whoever won.
      assertEquals("Game 1: Ada, Ben's turn 3 (Ben life 0)", next(out));
      app.getOutputStream().close();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
    } finally {
      app.destroyForcibly();
    }
  }

  /** The app and the game's process, in the middle of a game. */
  static Process midGame(Path folder) throws Exception {
    TableTest.tell(TableTest.standIn(folder), "wait", "2");
    Process app = playing(folder, Map.of());
    TableTest.untilFile(folder, "waiting");
    assertTrue(TableTest.alive(TableTest.pid(folder)));
    return app;
  }

  @Test
  void stoppedAppEndsTheGame() throws Exception {
    Path folder = temp.resolve("folder");
    Process app = midGame(folder);
    try (BufferedReader out = lines(app)) {
      port(out, new StringBuilder());
      // SIGTERM. Process.destroy() would close the pipes too.
      app.toHandle().destroy();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertTrue(!TableTest.alive(TableTest.pid(folder)), "the game outlived the app");
      assertEquals("Game 1: void (stopped)", out.readLine());
      Path game = TableTest.game(folder);
      assertEquals("void", TableTest.summary(game).get("winner").asString());
      assertEquals("stopped", TableTest.summary(game).get("detail").asString());
      assertEquals(2, TableTest.replayOf(game).get("frames").size());
    } finally {
      app.destroyForcibly();
    }
  }

  /** The app with a set of so many games, started from its menu, up to the wait in the first. */
  private static Process menuGame(Path folder, int games, BufferedReader[] out) throws Exception {
    for (int again = 3; ; again--) {
      List<Path> before = TableTest.games(folder);
      Process app = listening(folder, Map.of(), "--folder=" + folder);
      boolean keep = false;
      try {
        out[0] = lines(app);
        int port = port(out[0], new StringBuilder());
        String set = LauncherTest.asked(games).toString();
        assertEquals("{\"error\":\"\"}", WebTest.ask(port, WebTest.post("/start", set)).text());
        TableTest.until(
            "the table",
            () ->
                Files.exists(folder.resolve("decks/waiting"))
                    || said(folder, before, "err.txt").contains("Exception"));
        if (again == 0 || !TableTest.portTaken(said(folder, before, "err.txt"))) {
          keep = true;
          return app;
        }
        TableTest.deleteNewGames(folder, before);
      } finally {
        if (!keep) {
          app.destroyForcibly().waitFor();
        }
      }
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void stoppedAppEndsTheSet() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    TableTest.tell(folder, "wait", "2");
    // The last picture hangs too, so the files take 2 seconds: an app that did not wait for them
    // would be gone before.
    TableTest.tell(
        folder,
        "pictures",
        "{\"turn\":1,\"phase\":\"MAIN1\",\"active\":\"Ada\",\"players\":[],\"stack\":[],"
            + "\"nlog\":0,\"log\":[],\"cards\":{}}\nHANG\n");
    BufferedReader[] out = new BufferedReader[1];
    Process app = menuGame(folder, 3, out);
    try (BufferedReader lines = out[0]) {
      long game = TableTest.pid(folder);
      assertTrue(TableTest.alive(game));
      // SIGTERM. Process.destroy() would close the pipes too.
      app.toHandle().destroy();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertTrue(!TableTest.alive(game), "the game outlived the app");
      // A game that ends after a stop has no line.
      assertEquals(null, lines.readLine());
      assertEquals("", new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
      Path made = TableTest.game(folder);
      assertEquals("void", TableTest.summary(made).get("winner").asString());
      assertEquals("stopped", TableTest.summary(made).get("detail").asString());
      assertEquals(1, TableTest.replayOf(made).get("frames").size());
    } finally {
      app.destroyForcibly();
    }
  }

  /**
   * The next line, or a failure: a line that never comes must not hold up the tests. It asks before
   * it reads, because a reader that is blocked cannot be closed.
   */
  private static String next(BufferedReader lines) throws Exception {
    long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(20);
    while (!lines.ready()) {
      assertTrue(System.nanoTime() < end, "no line was printed for a game");
      Thread.sleep(20);
    }
    return lines.readLine();
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void printsALineForEachGame() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    TableTest.tell(folder, "wait-2", "2");
    BufferedReader[] out = new BufferedReader[1];
    // It waits in the second game. Nobody stops it before the first is over.
    TableTest.tell(folder, "result-1", "GAME OVER. Winner: Ben on turn 13 | Ada life -1 |\n");
    Process app = menuGame(folder, 2, out);
    try (BufferedReader lines = out[0]) {
      assertEquals("Game 1: Ben, Ben's turn 7 (Ada life -1)", next(lines));
      TableTest.tell(folder, "go", "");
      assertEquals("Game 2: Ada, Ada's turn 5 (Ada life 20 | Ben life -2)", next(lines));
      app.getOutputStream().close();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertEquals(null, lines.readLine());
    } finally {
      app.destroyForcibly();
    }
  }

  @Test
  void killedAppEndsTheGame() throws Exception {
    Path folder = temp.resolve("folder");
    Process app = midGame(folder);
    ProcessHandle game = ProcessHandle.of(TableTest.pid(folder)).orElseThrow();
    try {
      app.toHandle().destroyForcibly(); // SIGKILL, with the pipes left open.
      game.onExit().get(5, TimeUnit.SECONDS);
      assertTrue(!Files.exists(TableTest.game(folder).resolve("replay.json.gz")));
      assertTrue(!Files.exists(TableTest.game(folder).resolve("summary.json")));
    } finally {
      app.destroyForcibly();
      game.destroyForcibly();
    }
  }

  /**
   * The app with a game between two models, started from its menu, while the first model has not
   * replied and the second pilot waits for the table. `said` gets the first lines.
   */
  private static Process twoModels(Path folder, PilotsTest.ModelServer server, BufferedReader[] out)
      throws Exception {
    PilotsTest.asks(folder, "Ada", "Ben");
    server.hold = 0;
    Process app = listening(folder, Map.of(), "--folder=" + folder);
    try {
      out[0] = lines(app);
      int port = port(out[0], new StringBuilder());
      String model = "local:" + PilotsTest.MODEL;
      String set = LauncherTest.asked(2).put("ada", model).put("ben", model).toString();
      assertEquals("{\"error\":\"\"}", WebTest.ask(port, WebTest.post("/start", set)).text());
      TableTest.until("the model is asked", () -> server.calls.get() > 0);
      TableTest.untilSent(folder, "Ben");
    } catch (Exception | AssertionError e) {
      app.destroyForcibly();
      throw e;
    }
    assertEquals(2, PilotsTest.pids(folder, "seat").size());
    assertEquals(1, PilotsTest.pids(folder, "models").size());
    return app;
  }

  /** The pilots, the table and the process that lists the models. */
  private static List<Long> started(Path folder) throws IOException {
    List<Long> all = new ArrayList<>(PilotsTest.pids(folder, "seat"));
    all.addAll(PilotsTest.pids(folder, "models"));
    all.add(TableTest.pid(folder));
    all.forEach(pid -> assertTrue(TableTest.alive(pid), "not there: " + pid));
    return all;
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void stoppedAppEndsThePilots() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    BufferedReader[] out = new BufferedReader[1];
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Process app = twoModels(folder, server, out);
      try (BufferedReader lines = out[0]) {
        List<Long> all = started(folder);
        long from = System.nanoTime();
        app.toHandle().destroy(); // SIGTERM. Process.destroy() would close the pipes too.
        assertTrue(app.waitFor(20, TimeUnit.SECONDS));
        long waited = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - from);
        assertTrue(waited < 6000, "it took " + waited + " ms");
        all.forEach(pid -> assertTrue(!TableTest.alive(pid), "left behind: " + pid));
        Path made = TableTest.game(folder);
        assertEquals("stopped", TableTest.summary(made).get("detail").asString());
        assertEquals(
            List.of("Ada", "Ben"),
            List.copyOf(TableTest.summary(made).get("seats").propertyNames()));
        assertTrue(Files.exists(made.resolve("decisions-Ada.txt")));
        assertTrue(Files.exists(made.resolve("decisions-Ben.txt")));
      } finally {
        app.destroyForcibly();
      }
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void killedAppEndsThePilots() throws Exception {
    Path folder = TableTest.standIn(temp.resolve("folder"));
    BufferedReader[] out = new BufferedReader[1];
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Process app = twoModels(folder, server, out);
      try (BufferedReader lines = out[0]) {
        List<Long> all = started(folder);
        app.toHandle().destroyForcibly(); // SIGKILL, with the pipes left open.
        long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
        while (all.stream().anyMatch(TableTest::alive)) {
          assertTrue(
              System.nanoTime() < end,
              "left behind: " + all.stream().filter(TableTest::alive).toList());
          Thread.sleep(20);
        }
      } finally {
        app.destroyForcibly();
      }
    }
  }

  @Test
  void opensTheBrowserOnEachSystem() {
    String url = "http://127.0.0.1:8777/";
    assertEquals(List.of("open", url), ViewerApp.opener("Mac OS X", url));
    for (String os : List.of("Windows 11", "Windows Server 2022")) {
      assertEquals(
          List.of("rundll32", "url.dll,FileProtocolHandler", url), ViewerApp.opener(os, url));
    }
    assertEquals(List.of("xdg-open", url), ViewerApp.opener("Linux", url));
  }

  /** The app with a start that is refused, on the system `os`, with a stand-in for cmd. */
  private Process refused(String os, Path bin, String... args) throws IOException {
    List<String> command =
        new ArrayList<>(
            List.of(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-Dos.name=" + os,
                "-cp",
                System.getProperty("java.class.path"),
                ViewerApp.class.getName(),
                "--pictures=maybe"));
    command.addAll(List.of(args));
    ProcessBuilder builder = new ProcessBuilder(command).directory(temp.toFile());
    builder.environment().merge("PATH", bin.toString(), (old, first) -> first + ":" + old);
    return builder.start();
  }

  @Test
  @EnabledOnOs({OS.MAC, OS.LINUX})
  void aFailedStartCanBeRead() throws Exception {
    Path bin = Files.createDirectories(temp.resolve("bin"));
    Path cmd = bin.resolve("cmd");
    Files.writeString(cmd, "#!/bin/sh\necho \"asked $*\"\nread -r key\n");
    assertTrue(cmd.toFile().setExecutable(true));

    Process windows = refused("Windows 11", bin);
    try {
      var out = new BufferedReader(new InputStreamReader(windows.getInputStream()));
      assertEquals("asked /c pause", out.readLine());
      assertTrue(!windows.waitFor(1, TimeUnit.SECONDS), "it did not wait");
      windows.getOutputStream().write('\n');
      windows.getOutputStream().flush();
      assertTrue(windows.waitFor(20, TimeUnit.SECONDS), "a key does not end it");
      assertEquals(1, windows.exitValue());
      assertEquals(
          "--pictures must be yes or no.\n",
          new String(windows.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
    } finally {
      windows.destroyForcibly();
    }
    // Also a start that fails on a file: the folder of --from is missing.
    Process missing =
        refused("Windows 11", bin, "--from=" + temp.resolve("none"), "--folder=" + temp);
    try {
      var out = new BufferedReader(new InputStreamReader(missing.getInputStream()));
      assertEquals("asked /c pause", out.readLine());
      assertTrue(!missing.waitFor(1, TimeUnit.SECONDS), "it did not wait");
      missing.getOutputStream().write('\n');
      missing.getOutputStream().flush();
      assertTrue(missing.waitFor(20, TimeUnit.SECONDS), "a key does not end it");
      assertEquals(1, missing.exitValue());
      String told = new String(missing.getErrorStream().readAllBytes(), StandardCharsets.UTF_8);
      assertTrue(told.startsWith("Something went wrong: java.nio.file.NoSuchFileException"), told);
    } finally {
      missing.destroyForcibly();
    }
    // And an error that nobody expected: Spring throws for a file of settings that is not there.
    // The folder has no page, so no port is taken if that ever changes.
    Process unexpected =
        refused(
            "Windows 11",
            bin,
            "--pictures=no",
            "--folder=" + temp,
            "--spring.config.location=file:none.properties");
    try {
      var out = new BufferedReader(new InputStreamReader(unexpected.getInputStream()));
      String line = out.readLine();
      while (line != null && !line.equals("asked /c pause")) {
        line = out.readLine();
      }
      assertEquals("asked /c pause", line, "it did not wait");
      assertTrue(!unexpected.waitFor(1, TimeUnit.SECONDS), "it did not wait");
      unexpected.getOutputStream().write('\n');
      unexpected.getOutputStream().flush();
      assertTrue(unexpected.waitFor(20, TimeUnit.SECONDS), "a key does not end it");
      assertEquals(1, unexpected.exitValue());
      String told = new String(unexpected.getErrorStream().readAllBytes(), StandardCharsets.UTF_8);
      assertTrue(told.contains("ConfigDataResourceNotFoundException"), told);
      assertTrue(told.endsWith("Magic Table could not start.\n"), told);
    } finally {
      unexpected.destroyForcibly();
    }
    assertStops(refused("Linux", bin), "--pictures must be yes or no.");
    assertStops(refused("Mac OS X", bin), "--pictures must be yes or no.");
    assertStops(refused("Windows 11", bin, "--no-browser"), "--pictures must be yes or no.");
  }

  /**
   * A real app that has its folder and takes no port: its start is refused, and it waits for a key.
   */
  @Test
  @EnabledOnOs({OS.MAC, OS.LINUX})
  void aRunningAppHoldsItsFolder() throws Exception {
    Path bin = Files.createDirectories(temp.resolve("bin"));
    Path cmd = bin.resolve("cmd");
    Files.writeString(cmd, "#!/bin/sh\necho \"asked $*\"\nread -r key\n");
    assertTrue(cmd.toFile().setExecutable(true));
    Path from = ShippedTest.shipped(temp.resolve("from"));
    Path folder = temp.resolve("folder");
    Shipped.into(from, folder, line -> {});
    // The cards are there, the lock's file is not: the app makes it again.
    Files.delete(folder.resolve(".running"));
    Process app = refused("Windows 11", bin, "--from=" + from, "--folder=" + folder);
    try {
      var out = new BufferedReader(new InputStreamReader(app.getInputStream()));
      assertEquals("asked /c pause", out.readLine());
      assertTrue(Files.exists(folder.resolve(".running")));
      // A newer download, started while this one runs.
      Path newer = ShippedTest.shipped(temp.resolve("newer"));
      Files.write(newer.resolve("runtime.zip"), new byte[] {0}, StandardOpenOption.APPEND);
      assertEquals(
          "Magic Table is still running. Close its window and start it again.",
          assertThrows(IOException.class, () -> Shipped.into(newer, folder, line -> {}))
              .getMessage());
      app.getOutputStream().write('\n');
      app.getOutputStream().flush();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS), "a key does not end it");
      assertEquals(
          "--pictures must be yes or no.\n",
          new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
    } finally {
      app.destroyForcibly();
    }
  }

  /** A start that copies and is then refused, so that no port is taken. */
  private static void refusedAfterCopying(Path in, Path local, String... args) throws Exception {
    List<String> all = new ArrayList<>(List.of("--pictures=maybe"));
    all.addAll(List.of(args));
    Process process =
        child(in, Map.of("LOCALAPPDATA", local.toString()), all.toArray(String[]::new));
    try {
      assertTrue(process.waitFor(20, TimeUnit.SECONDS), "still running");
      assertEquals(
          "--pictures must be yes or no.\n",
          new String(process.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
    } finally {
      process.destroyForcibly();
    }
  }

  @Test
  void ownFolderOfTheDownload() throws Exception {
    Path from = ShippedTest.shipped(temp.resolve("from"));
    Path local = Files.createDirectories(temp.resolve("local"));
    Path in = Files.createDirectories(temp.resolve("in"));

    refusedAfterCopying(in, local);
    try (Stream<Path> all = Stream.concat(Files.list(in), Files.list(local))) {
      assertEquals(List.of(), all.toList());
    }

    Path given = temp.resolve("given");
    refusedAfterCopying(in, local, "--from=" + from, "--folder=" + given);
    assertTrue(Files.exists(given.resolve("viewer.html")));
    assertTrue(Files.exists(given.resolve("runtime/app/Duel.class")));
    try (Stream<Path> all = Stream.concat(Files.list(in), Files.list(local))) {
      assertEquals(List.of(), all.toList());
    }

    refusedAfterCopying(in, local, "--from=" + from);
    assertTrue(Files.exists(local.resolve("Magic Table Files/viewer.html")));
    assertTrue(Files.exists(local.resolve("Magic Table Files/runtime/app/Duel.class")));
    try (Stream<Path> all = Files.list(in)) {
      assertEquals(List.of(), all.toList());
    }
  }
}
