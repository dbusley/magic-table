package org.jgrapht.graph; import java.util.*;
public class DefaultDirectedGraph<V,E> { public final Map<V,Set<V>> out=new LinkedHashMap<>();
 public DefaultDirectedGraph(Class<? extends E> c){} public boolean addVertex(V v){return out.putIfAbsent(v,new LinkedHashSet<>())==null;}
 public E addEdge(V a,V b){out.get(a).add(b);return null;} public E removeEdge(V a,V b){Set<V> s=out.get(a);if(s!=null)s.remove(b);return null;}
 public Set<Object> edgeSet(){Set<Object> r=new HashSet<>();for(Map.Entry<V,Set<V>> e:out.entrySet())for(V b:e.getValue())r.add(Arrays.asList(e.getKey(),b));return r;}
 public boolean removeAllVertices(Collection<? extends V> c){boolean r=false;for(V v:new ArrayList<V>(c))r|=removeVertex(v);return r;}
 public Set<V> vertexSet(){return out.keySet();} public int outDegreeOf(V v){return out.get(v).size();}
 public boolean removeVertex(V v){boolean r=out.remove(v)!=null;for(Set<V> s:out.values())s.remove(v);return r;} }
