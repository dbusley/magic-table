// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Base64;

/** The link to the friend's seat, for every game until close(). The secret is kept in memory only. */
final class Invitation {
  private final String address;
  private final String secret;
  private boolean closed;

  /** `address` is the setting. Makes a secret of 32 random bytes. */
  Invitation(String address) {
    this.address = address;
    byte[] bytes = new byte[32];
    new SecureRandom().nextBytes(bytes);
    secret = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
  }

  /** The link to the friend's seat. It works until close(). */
  String link() {
    return address + "/#seat=" + secret;
  }

  /**
   * Whether this is the secret and the link still works. Takes equally long for every wrong one of
   * the same length.
   */
  synchronized boolean opens(String secret) {
    // Compared first, so that a link that has ended takes as long as one that has not.
    boolean same =
        MessageDigest.isEqual(
            this.secret.getBytes(StandardCharsets.UTF_8), secret.getBytes(StandardCharsets.UTF_8));
    return same && !closed;
  }

  /** The link stops working now. */
  synchronized void close() {
    closed = true;
  }

  /** "an invitation", so that the secret is never printed by accident. */
  @Override
  public String toString() {
    return "an invitation";
  }
}
