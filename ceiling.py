"""Control: the same jobs with the owner's original instructions still in the notes. Usage: python ceiling.py 1 2 3"""
import collections
import sys

import agent
from world import household
c=collections.Counter(); wrong=[]
for s in map(int, sys.argv[1:]):
    h=household(s); a=agent.Agent("rewrite",h,0,None); notes="\n".join("- "+f.text for f in h["facts"]+h["news"])
    for i,f in enumerate(h["facts"]+h["news"]+[None]):
        o,args=a.job(f,notes,seed=s*1000+500+i); fid=f.id if f else "dog"; c[fid,o]+=1
        if o!="right" and f: wrong.append((s,fid,o,args))
for k, v in sorted(c.items()):
    print(k, v)
for w in wrong:
    print(w)
print(a.usage)
