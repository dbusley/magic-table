// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Duration;
import java.util.Base64;
import java.util.function.LongSupplier;

/** The link to one seat in one game. The secret is kept in memory only. */
final class Invitation {
  private static final long AFTER = Duration.ofSeconds(30).toNanos();

  private final String address;
  private final LongSupplier nanos;
  private final String secret;
  private Long over; // When the game ended, or null while it is on.
  private boolean closed;

  /** `address` is the setting. Makes a secret of 32 random bytes. */
  Invitation(String address, LongSupplier nanos) {
    this.address = address;
    this.nanos = nanos;
    byte[] bytes = new byte[32];
    new SecureRandom().nextBytes(bytes);
    secret = Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
  }

  /** The whole link, for the owner. */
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
    return same && !closed && (over == null || nanos.getAsLong() - over < AFTER);
  }

  /** The game is over: the link works for 30 more seconds, for reading only. */
  synchronized void over() {
    if (over == null) {
      over = nanos.getAsLong();
    }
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
