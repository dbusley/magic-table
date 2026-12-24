package org.jgrapht.alg.cycle; import java.util.*; import org.jgrapht.graph.*;
public class SzwarcfiterLauerSimpleCycles<V,E> { final DefaultDirectedGraph<V,E> g; public SzwarcfiterLauerSimpleCycles(DefaultDirectedGraph<V,E> g){this.g=g;}
 public List<List<V>> findSimpleCycles(){ List<List<V>> r=new ArrayList<>(); List<V> vs=new ArrayList<>(g.vertexSet());
  for(int i=0;i<vs.size();i++) dfs(vs,i,vs.get(i),new ArrayList<>(List.of(vs.get(i))),r); return r;}
 void dfs(List<V> vs,int s,V v,List<V> p,List<List<V>> r){ for(V n:g.out.get(v)){ if(n.equals(vs.get(s))) r.add(new ArrayList<>(p)); else if(vs.indexOf(n)>s&&!p.contains(n)){p.add(n);dfs(vs,s,n,p,r);p.remove(p.size()-1);} } } }
