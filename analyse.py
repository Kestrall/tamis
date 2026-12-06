import json,glob,os,re,sys,collections,time
DAYS=int(sys.argv[1]) if len(sys.argv)>1 else 30
cut=time.time()-DAYS*86400
files=[f for f in glob.glob(os.path.expanduser('~/.claude/projects/**/*.jsonl'),recursive=True) if os.path.getmtime(f)>cut]
uses={}
by_tool=collections.Counter(); n_tool=collections.Counter()
by_cat=collections.Counter(); n_cat=collections.Counter()
big=[]
read_sz=collections.Counter()
def txt(c):
    if isinstance(c,str): return c
    if isinstance(c,list): return ''.join(x.get('text','') if isinstance(x,dict) and x.get('type')=='text' else ('[img]' if isinstance(x,dict) and x.get('type')=='image' else '') for x in c)
    return ''
def cat(cmd):
    c=cmd.strip()
    c=re.sub(r'^(cd \S+ *(&&|;) *)+','',c)
    c=re.sub(r'^rtk (proxy )?','RTK:',c)
    m=re.match(r'(RTK:)?(ssh)\s+(?:-\S+(?: \S+)?\s+)*(\S+)\s+[\'"]?(\S+)',c)
    if m: 
        inner=m.group(4)
        return f"ssh {m.group(3)} :: {inner}"
    w=c.split()
    if not w: return '?'
    k=w[0]
    if k in('git','gh','docker','npm','adb','go','cargo','pct','qm','python3','node','RTK:git'): k+=' '+(w[1] if len(w)>1 else '')
    return k[:40]
for f in files:
    for line in open(f,errors='ignore'):
        try:d=json.loads(line)
        except:continue
        m=d.get('message') or {}
        c=m.get('content')
        if not isinstance(c,list):continue
        for x in c:
            if not isinstance(x,dict):continue
            if x.get('type')=='tool_use':
                uses[x['id']]=(x['name'],x.get('input',{}))
            elif x.get('type')=='tool_result':
                u=uses.get(x.get('tool_use_id'))
                if not u:continue
                s=len(txt(x.get('content')))
                name=u[0]
                if name.startswith('mcp__'): name='mcp:'+name.split('__')[1]+'__'+name.split('__')[-1]
                by_tool[name]+=s; n_tool[name]+=1
                if u[0]=='Bash':
                    k=cat(u[1].get('command',''))
                    by_cat[k]+=s; n_cat[k]+=1
                    if s>15000: big.append((s,u[1].get('command','')[:120]))
                if u[0]=='Read':
                    ext=os.path.splitext(u[1].get('file_path',''))[1]
                    read_sz[ext]+=s
tot=sum(by_tool.values())
print(f"files={len(files)} total_result_chars={tot:,} (~{tot//4:,} tok)")
print("\n== by tool");
for k,v in by_tool.most_common(20): print(f"{v//4:>10,} tok {100*v/tot:5.1f}% n={n_tool[k]:>6} avg={v//max(1,n_tool[k])//4:>6} {k}")
bt=by_tool['Bash']
print("\n== bash by category")
for k,v in by_cat.most_common(45): print(f"{v//4:>10,} tok {100*v/bt:5.1f}% n={n_cat[k]:>5} avg={v//n_cat[k]//4:>6} {k}")
print("\n== Read by ext")
for k,v in read_sz.most_common(12): print(f"{v//4:>10,} {k}")
print("\n== biggest bash")
for s,c in sorted(big,reverse=True)[:25]: print(s//4, c.replace('\n',' '))
