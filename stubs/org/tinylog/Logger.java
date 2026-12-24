package org.tinylog;
public class Logger { public static TaggedLogger tag(String t){return new TaggedLogger();}
 public static void debug(Object m,Object...a){} public static void info(Object m,Object...a){} public static void warn(Object m,Object...a){} public static void error(Object m,Object...a){} }
