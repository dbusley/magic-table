package org.apache.commons.lang3;
public class Strings { final boolean ci; Strings(boolean c){ci=c;} public static final Strings CS=new Strings(false), CI=new Strings(true);
 public String replace(String t,String a,String b){return ci?StringUtils.replaceIgnoreCase(t,a,b):StringUtils.replace(t,a,b);}
 public String replaceOnce(String t,String a,String b){return ci?StringUtils.replaceOnceIgnoreCase(t,a,b):StringUtils.replaceOnce(t,a,b);}
 public boolean contains(CharSequence t,CharSequence s){return ci?StringUtils.containsIgnoreCase(t,s):StringUtils.contains(t,s);}
 public boolean containsAny(CharSequence t,CharSequence...s){for(CharSequence c:s)if(contains(t,c))return true;return false;}
 public boolean startsWith(CharSequence t,CharSequence s){return ci?StringUtils.startsWithIgnoreCase(t,s):StringUtils.startsWith(t,s);}
 public boolean equals(CharSequence t,CharSequence s){return ci?StringUtils.equalsIgnoreCase(t,s):StringUtils.equals(t,s);} }
