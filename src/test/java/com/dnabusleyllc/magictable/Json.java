// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import java.util.*;

/** Reads JSON, strictly, into maps, lists, strings, numbers, booleans and null. */
final class Json {
  private final String s;
  private int at = 0;

  private Json(String s) {
    this.s = s;
  }

  static Object read(String s) {
    Json j = new Json(s);
    Object v = j.value();
    j.space();
    if (j.at != s.length()) throw j.bad("more after the value");
    return v;
  }

  private IllegalArgumentException bad(String why) {
    return new IllegalArgumentException(why + " at " + at + " in " + s);
  }

  private void space() {
    while (at < s.length() && " \t\r\n".indexOf(s.charAt(at)) >= 0) at++;
  }

  private char next() {
    if (at >= s.length()) throw bad("it ends too soon");
    return s.charAt(at++);
  }

  private boolean take(char c) {
    space();
    if (at >= s.length() || s.charAt(at) != c) return false;
    at++;
    return true;
  }

  private Object value() {
    space();
    if (take('{')) {
      Map<String, Object> m = new LinkedHashMap<>();
      if (take('}')) return m;
      do {
        if (!take('"')) throw bad("no key");
        String k = string();
        if (!take(':')) throw bad("no colon");
        if (m.put(k, value()) != null) throw bad("key twice: " + k);
      } while (take(','));
      if (!take('}')) throw bad("no }");
      return m;
    }
    if (take('[')) {
      List<Object> l = new ArrayList<>();
      if (take(']')) return l;
      do {
        l.add(value());
      } while (take(','));
      if (!take(']')) throw bad("no ]");
      return l;
    }
    if (take('"')) return string();
    for (String word : new String[] {"true", "false", "null"})
      if (s.startsWith(word, at)) {
        at += word.length();
        return word.equals("null") ? null : (Boolean) word.equals("true");
      }
    int from = at;
    while (at < s.length() && "-0123456789".indexOf(s.charAt(at)) >= 0) at++;
    if (from == at) throw bad("no value");
    return Integer.valueOf(s.substring(from, at));
  }

  private String string() {
    StringBuilder b = new StringBuilder();
    while (true) {
      char c = next();
      if (c == '"') return b.toString();
      if (c < 32) throw bad("a control character in a string");
      if (c != '\\') {
        b.append(c);
        continue;
      }
      char e = next();
      int plain = "\"\\/bfnrt".indexOf(e);
      if (plain >= 0) b.append("\"\\/\b\f\n\r\t".charAt(plain));
      else if (e == 'u') {
        b.append((char) Integer.parseInt(s.substring(at, at + 4), 16));
        at += 4;
      } else throw bad("unknown escape");
    }
  }
}
