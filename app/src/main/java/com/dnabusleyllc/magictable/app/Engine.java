// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URISyntaxException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.List;
import java.util.stream.Stream;

/** The unpacked engine, and the process that a game runs in. It does not import Spring. */
final class Engine {
  /**
   * The runtime folder, if it matches runtime.zip, or if there is no runtime.zip and runtime/app
   * exists. IllegalStateException, with the text for the person, if not.
   */
  static Path ready(Path folder) {
    Path zip = folder.resolve("runtime.zip");
    Path runtime = folder.resolve("runtime");
    if (Files.isRegularFile(zip)
        ? matches(zip, runtime.resolve(".stamp"))
        : Files.isDirectory(runtime.resolve("app"))) {
      return runtime;
    }
    throw new IllegalStateException(
        "The card data is not unpacked, or does not match runtime.zip. In "
            + folder.toAbsolutePath()
            + ", run: python3 -c \"import runtime; runtime.ready()\"");
  }

  private static boolean matches(Path zip, Path stamp) {
    try (InputStream in =
        new DigestInputStream(Files.newInputStream(zip), MessageDigest.getInstance("SHA-256"))) {
      in.transferTo(OutputStream.nullOutputStream());
      byte[] mark = ((DigestInputStream) in).getMessageDigest().digest();
      return Files.readString(stamp).strip().equals(HexFormat.of().formatHex(mark));
    } catch (IOException e) {
      return false;
    } catch (NoSuchAlgorithmException e) {
      throw new AssertionError(e); // Every Java has it.
    }
  }

  /**
   * Starts the table. `lines` go in on stdin, which stays open. Output goes to out.txt and err.txt
   * in `out`.
   */
  static Process start(Path runtime, Path out, int port, String lines) throws IOException {
    String java = java();
    List<String> path = classpath(runtime);
    try {
      path.add(
          Path.of(Engine.class.getProtectionDomain().getCodeSource().getLocation().toURI())
              .toString());
    } catch (URISyntaxException e) {
      throw new AssertionError(e); // A class loaded from a file has a file's address.
    }
    ProcessBuilder builder =
        new ProcessBuilder(
                java,
                "-Xmx3g",
                "-Dstdout.encoding=UTF-8",
                "-Dport=" + port,
                "-Ddir=" + out,
                "-Dres=" + runtime.resolve("res"),
                "-Dempty=" + runtime.resolve("empty"),
                "-Dlinger=5",
                "-cp",
                String.join(File.pathSeparator, path),
                Guard.class.getName(),
                "com.dnabusleyllc.magictable.Duel")
            .redirectOutput(out.resolve("out.txt").toFile())
            .redirectError(out.resolve("err.txt").toFile());
    Process process;
    try {
      process = builder.start();
    } catch (IOException e) {
      throw new IOException("Could not start Java: " + java);
    }
    try {
      process.getOutputStream().write(lines.getBytes(StandardCharsets.UTF_8));
      process.getOutputStream().flush();
    } catch (IOException e) {
      // It has ended already. err.txt says why.
    }
    return process;
  }

  /** Starts a program of the engine that reads stdin to its end. It has no Guard. */
  static Process run(Path runtime, String main) throws IOException {
    String java = java();
    ProcessBuilder builder =
        new ProcessBuilder(
            java,
            "-Xmx512m",
            "-Dstdout.encoding=UTF-8",
            "-Dres=" + runtime.resolve("res"),
            "-Dempty=" + runtime.resolve("empty"),
            "-cp",
            String.join(File.pathSeparator, classpath(runtime)),
            main);
    try {
      return builder.start();
    } catch (IOException e) {
      throw new IOException("Could not start Java: " + java);
    }
  }

  private static String java() {
    String java = System.getenv("JAVA");
    return java == null || java.isEmpty()
        ? Path.of(System.getProperty("java.home"), "bin", "java").toString()
        : java;
  }

  /** The classes and the jars of the engine. */
  private static List<String> classpath(Path runtime) throws IOException {
    List<String> path = new ArrayList<>();
    path.add(runtime.resolve("app").toString());
    try (Stream<Path> jars = Files.list(runtime.resolve("lib"))) {
      jars.map(Path::toString).filter(j -> j.endsWith(".jar")).sorted().forEach(path::add);
    } catch (IOException e) {
      throw new IOException("Something went wrong: " + e);
    }
    return path;
  }

  /**
   * Runs in the game's process: hands the first three lines to the class named in args[0], and ends
   * the process when stdin closes.
   */
  public static final class Guard {
    public static void main(String[] args) throws Exception {
      InputStream in = System.in;
      ByteArrayOutputStream three = new ByteArrayOutputStream();
      for (int lines = 0; lines < 3; ) {
        int b = in.read();
        if (b < 0) {
          end();
        }
        three.write(b);
        if (b == '\n') {
          lines++;
        }
      }
      System.setIn(new ByteArrayInputStream(three.toByteArray()));
      Thread watch =
          new Thread(
              () -> {
                try {
                  while (in.read() >= 0) {
                    // Nothing more is meant to come.
                  }
                } catch (IOException e) {
                  // Closed.
                }
                end();
              });
      watch.setDaemon(true);
      watch.start();
      Class.forName(args[0])
          .getMethod("main", String[].class)
          .invoke(null, (Object) Arrays.copyOfRange(args, 1, args.length));
    }

    /** Not exit(), which a hook in the game could hold up. */
    private static void end() {
      Runtime.getRuntime().halt(1);
    }
  }
}
