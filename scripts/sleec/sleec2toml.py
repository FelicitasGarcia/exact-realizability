"""SLEEC rules -> exactreal spec. Usage: sleec2toml.py rules.sleec out.toml --name NAME [--same-step]
Handles: when E [and cond] then [not] R (unless cond [then [not] R])* [otherwise [not] R]. Anything else is an error."""
import re,sys,argparse
OPS={'>=':'ge','<=':'le','>':'gt','<':'lt','=':'eq'}
def parse(src):
    src=re.sub(r'//[^\n]*','',src); const=dict(re.findall(r'constant\s+(\w+)\s*=\s*(\d+)',src))
    body=re.search(r'rule_start(.*?)rule_end',src,re.S)[1]
    toks=re.findall(r'\{\w+\}|>=|<=|[()<>=]|\w+|\S',body); i=0
    peek=lambda:toks[i] if i<len(toks) else None
    def eat(x=None):
        nonlocal i; t=toks[i]; i+=1
        if x and t!=x: raise SyntaxError(f'expected {x}, got {t} near {" ".join(toks[max(0,i-8):i+4])}')
        return t
    def atom():
        if peek()=='(':
            eat(); e=expr(); eat(')'); return e
        if peek()=='not': eat(); return '!'+atom()
        m=eat(); assert re.fullmatch(r'\{\w+\}',m),m; m=m[1:-1]
        if peek() in OPS: op=OPS[eat()]; v=eat(); return f'{m}_{op}_{const.get(v,v)}'
        return m
    def expr():
        e=atom()
        while peek() in('and','or'): e=f'({e} {"&" if eat()=="and" else "|"} {atom()})'
        return e
    def resp():
        neg=peek()=='not'
        if neg: eat()
        e=eat(); assert re.fullmatch(r'\w+',e); return (neg,e)
    rules=[]
    while i<len(toks):
        start=i; name=eat(); eat('when'); trig=eat(); cond=None
        if peek()=='and': eat(); cond=expr()
        eat('then'); seg=[(None,resp())]; other=None
        while peek() in('unless','otherwise'):
            if eat()=='otherwise': other=resp(); continue
            c=expr(); r=None
            if peek()=='then': eat(); r=resp()
            seg.append((c,r))
        assert not(other and len(seg)>1)
        text=' '.join(toks[start+2:i]); rules.append((name,trig,cond,seg,other,text))
    return rules
def spec(rules,x):
    out=[]
    for name,trig,cond,seg,other,text in rules:
        base=[trig]+([cond] if cond else []); cl=[]
        def add(g,r): cl.append(f"G(({' & '.join(g)}) -> {x}{'!' if r[0] else ''}{r[1]})")
        for k,(c,r) in enumerate(seg):
            if r: add(base+([c] if c else [])+['!'+d for d,_ in seg[k+1:]],r)
        if other: add([trig,'!'+cond],other)
        cs=sorted({trig}|{r[1] for _,r in seg if r}|({other[1]} if other else set()))  # events are outputs, measures inputs
        out.append((name,' & '.join(cl),cs,text))
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('src'); p.add_argument('out'); p.add_argument('--name'); p.add_argument('--same-step',action='store_true'); a=p.parse_args()
    s=spec(parse(open(a.src).read()),'' if a.same_step else 'X ')
    with open(a.out,'w') as f:
        f.write(f'name = "{a.name}"\n')
        for n,l,c,t in s: f.write(f"\n[[entry]]\nid = \"{n}\"\nkind = \"requirement\"\nltl = '{l}'\ncstr = [{', '.join(chr(34)+x+chr(34) for x in c)}]\ndescription = '''{t}'''\n")
