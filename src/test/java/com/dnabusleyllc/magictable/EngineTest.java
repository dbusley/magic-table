// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** The archive holds older copies of our classes, and testing those would prove nothing. */
@Timeout(20)
class EngineTest {
  @Test
  void testsTheSourceNotTheArchive() throws Exception {
    Path from =
        Path.of(ClaudeController.class.getProtectionDomain().getCodeSource().getLocation().toURI());
    assertTrue(from.endsWith(Path.of("build", "classes", "java", "main")), from.toString());
  }
}
