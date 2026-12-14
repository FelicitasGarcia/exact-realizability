"""Monitors (deterministic Büchi, every state accepting) for pairs of requirements of a spec.

usage: python gen_buchi.py SPEC.toml OUTDIR R1:R9 R3:R10 ...
Writes OUTDIR/<name>.hoa, OUTDIR/<name>.svg (Graphviz, for the web page), OUTDIR/tikz/<name>.tex
(TikZ drawn on the Graphviz layout) and OUTDIR/monitors.tex.
"""
import spot, buddy, subprocess, sys, os, re, json, itertools, tomllib

spec, d, pairs = sys.argv[1], sys.argv[2], [tuple(p.split(':')) for p in sys.argv[3:]]
os.makedirs(os.path.join(d, 'tikz'), exist_ok=True)
F = {e['id']: e['ltl'] for e in tomllib.load(open(spec, 'rb'))['entry']}
CTRL = {'VALVE_0', 'VALVE_1', 'VALVE_2', 'MIXER', 'TIMER_60', 'TIMER_120'}
SHORT = {'start': 'start', 'stop': 'stop', 'level_1_reached': 'l1', 'level_2_reached': 'l2',
         'timer60_ends': 't60', 'timer120_ends': 't120', 'VALVE_0': 'V0', 'VALVE_1': 'V1',
         'VALVE_2': 'V2', 'MIXER': 'MIX', 'TIMER_60': 'T60', 'TIMER_120': 'T120'}
TEX = {'start': r'\mathit{start}', 'stop': r'\mathit{stop}', 'level_1_reached': 'l_1', 'level_2_reached': 'l_2',
       'timer60_ends': 't_{60}', 'timer120_ends': 't_{120}', 'VALVE_0': 'V_0', 'VALVE_1': 'V_1',
       'VALVE_2': 'V_2', 'MIXER': r'\mathit{MIX}', 'TIMER_60': 'T_{60}', 'TIMER_120': 'T_{120}'}
BLUE, RED = '#1d5fd8', '#e8251a'
SCALE = 1.0 / 72 * 2.54 * 0.62            # graphviz points -> cm in the TikZ pictures


def mon(f):
    a = spot.translate(f, 'monitor', 'deterministic')
    a.purge_dead_states()
    return a


def cubes(aut, cond):
    """The condition as a list of cubes, each a list of (name, negated)."""
    f = spot.bdd_to_formula(cond, aut.get_dict())
    if f.is_tt():
        return [[]]
    out = []
    for c in ([f] if f.kind() != spot.op_Or else list(f)):
        lits = [c] if c.kind() != spot.op_And else list(c)
        out.append([(str(l[0] if l.kind() == spot.op_Not else l), l.kind() == spot.op_Not) for l in lits])
    return out


def html_label(aut, cond):
    cs = cubes(aut, cond)
    if cs == [[]]:
        return '⊤'
    def lit(n, neg):
        s = ('¬' if neg else '') + SHORT.get(n, n)
        return f'<FONT COLOR="{BLUE}"><B>{s}</B></FONT>' if n in CTRL else s
    return '<BR/>'.join(' ∧ '.join(lit(*l) for l in c) for c in cs)


def plain_label(aut, cond):          # same width as the TeX label, for the layout only
    cs = cubes(aut, cond)
    return '\\n'.join(' & '.join(('!' if g else '') + SHORT.get(n, n) for n, g in c) or 'T' for c in cs)


def tex_label(aut, cond):
    cs = cubes(aut, cond)
    if cs == [[]]:
        return r'$\top$'
    def lit(n, neg):
        s = (r'\lnot ' if neg else '') + TEX.get(n, n)
        return rf'\ctl{{{s}}}' if n in CTRL else s
    return r'\\'.join('$' + r' \land '.join(lit(*l) for l in c) + '$' for c in cs)


def blocked(aut, s):
    """Letters refused at s although their output is allowed there for other inputs (exact-style)."""
    dct = aut.get_dict()
    ov = [dct.varnum(a) for a in aut.ap() if str(a) in CTRL]
    reach = buddy.bddfalse
    for e in aut.out(s):
        reach |= e.cond
    bad = buddy.bddfalse
    for vals in itertools.product([0, 1], repeat=len(ov)):
        o = buddy.bddtrue
        for v, b in zip(ov, vals):
            o &= buddy.bdd_ithvar(v) if b else buddy.bdd_nithvar(v)
        al = buddy.bdd_restrict(reach, o)
        if al != buddy.bddfalse and al != buddy.bddtrue:
            bad |= o & buddy.bdd_not(al)
    return bad


def dot(aut, mode):
    n = aut.num_states()
    viol = {s: b for s in range(n) if (b := blocked(aut, s)) != buddy.bddfalse}
    lab = html_label if mode == 'svg' else plain_label
    q = (lambda t: f'<{t}>') if mode == 'svg' else (lambda t: f'"{t}"')
    L = ['digraph G {', ' rankdir=LR; bgcolor="transparent"; nodesep=0.35; ranksep=0.55;',
         ' node [fontname="Inter", fontsize=13, shape=circle, width=0.5, fixedsize=true];',
         ' edge [fontname="Inter", fontsize=11, arrowsize=0.7];',
         ' init [shape=point, width=0.08, label=""];']
    for s in range(n):
        red = f', color="{RED}", fontcolor="{RED}", penwidth=2' if s in viol else ''
        L.append(f' s{s} [label="q{s}"{red}];')
    L.append(f' init -> s{aut.get_init_state_number()};')
    for s in range(n):
        for e in aut.out(s):
            L.append(f' s{e.src} -> s{e.dst} [label={q(lab(aut, e.cond))}];')
    for s, b in viol.items():
        L.append(f' x{s} [shape=box, style="rounded,dashed", fixedsize=false, width=0, height=0, '
                 f'color="{RED}", fontcolor="{RED}", fontsize=11, label="goals\\nviolated"];')
        L.append(f' s{s} -> x{s} [style=dashed, color="{RED}", fontcolor="{RED}", label={q(lab(aut, b))}];')
    L.append('}')
    return '\n'.join(L), viol


def svg(aut):
    src, _ = dot(aut, 'svg')
    s = subprocess.run(['dot', '-Tsvg'], input=src, capture_output=True, text=True, check=True).stdout
    s = s[s.index('<svg'):]
    s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
    s = re.sub(r'<title>.*?</title>', '', s)
    s = re.sub(r'<polygon fill="white"[^>]*>|<polygon fill="transparent"[^>]*>', '', s)
    s = s.replace('"black"', '"currentColor"').replace('<text ', '<text fill="currentColor" ')
    s = s.replace('fill="currentColor" fill=', 'fill=')
    s = re.sub(r' width="[\d.]+pt" height="[\d.]+pt"', '', s, count=1)
    return s


def tikz(aut):
    src, viol = dot(aut, 'tex')
    g = json.loads(subprocess.run(['dot', '-Tjson'], input=src, capture_output=True, text=True, check=True).stdout)
    P = lambda x, y: f'({float(x) * SCALE:.2f},{float(y) * SCALE:.2f})'
    name = {o['_gvid']: o['name'] for o in g['objects']}
    L = ['\\begin{tikzpicture}[mon]']
    for o in g['objects']:
        x, y = o['pos'].split(',')
        nm = o['name']
        if nm == 'init':
            L.append(f'  \\coordinate (init) at {P(x, y)};')
        elif nm[0] == 's':
            s = int(nm[1:])
            L.append(f'  \\node[state{",bad" if s in viol else ""}] ({nm}) at {P(x, y)} {{$q_{{{s}}}$}};')
        else:
            L.append(f'  \\node[viol] ({nm}) at {P(x, y)} {{goals\\\\violated}};')
    conds = {}
    for s in range(aut.num_states()):
        for e in aut.out(s):
            conds[(f's{e.src}', f's{e.dst}')] = tex_label(aut, e.cond)
    for s, b in viol.items():
        conds[(f's{s}', f'x{s}')] = tex_label(aut, b)
    for e in g['edges']:
        u, v = name[e['tail']], name[e['head']]
        toks = e['pos'].split()
        end = toks.pop(0)[2:].split(',') if toks[0].startswith('e,') else None
        pts = [P(*t.split(',')) for t in toks]
        path = pts[0] + ''.join(f' .. controls {pts[i]} and {pts[i + 1]} .. {pts[i + 2]}' for i in range(1, len(pts) - 2, 3))
        if end:
            path += f' -- {P(*end)}'
        style = 'badedge' if v[0] == 'x' else ''
        L.append(f'  \\draw[{style}] {path};')
        if 'lp' in e:
            col = ',text=badc' if v[0] == 'x' else ''
            L.append(f'  \\node[lab{col}] at {P(*e["lp"].split(","))} {{{conds[(u, v)]}}};')
    L.append('\\end{tikzpicture}')
    return '\n'.join(L)


def tex_formula(f):
    s = f
    for k in sorted(TEX, key=len, reverse=True):
        s = re.sub(rf'\b{k}\b', lambda m: '@' + k + '@', s)
    s = s.replace('->', r' \to ').replace('&', r' \land ').replace('|', r' \lor ').replace('!', r'\lnot ')
    s = re.sub(r'\bW\b', r' \\mathbin{W} ', s)
    s = re.sub(r'@(\w+)@', lambda m: (rf'\ctl{{{TEX[m[1]]}}}' if m[1] in CTRL else TEX[m[1]]), s)
    return s


PRE = r'''\usetikzlibrary{arrows.meta}
\definecolor{ctlc}{HTML}{1D5FD8}\definecolor{badc}{HTML}{E8251A}
\newcommand{\ctl}[1]{\textcolor{ctlc}{\boldsymbol{#1}}}
\tikzset{mon/.style={>={Stealth[length=1.8mm]},->,font=\small},
  state/.style={circle,draw,thick,minimum size=8mm,inner sep=0pt},
  bad/.style={draw=badc,text=badc,line width=1.2pt},
  lab/.style={font=\scriptsize,align=center,inner sep=1pt,fill=white,fill opacity=.85,text opacity=1},
  viol/.style={draw=badc,text=badc,dashed,rounded corners,font=\scriptsize,align=center},
  badedge/.style={draw=badc,dashed}}'''

names = [n for a, b in pairs for n in (a, b, f'{a}_and_{b}')]
for a, b in pairs:
    for nm, f in ((a, F[a]), (b, F[b]), (f'{a}_and_{b}', f'({F[a]}) & ({F[b]})')):
        aut = mon(f)
        aut.save(os.path.join(d, f'{nm}.hoa'))
        open(os.path.join(d, f'{nm}.svg'), 'w').write(svg(aut))
        open(os.path.join(d, 'tikz', f'{nm}.tex'), 'w').write(tikz(aut) + '\n')
        n = aut.num_states()
        red = [s for s in range(n) if blocked(aut, s) != buddy.bddfalse]
        print(f'{nm}: {n} states, red states {red}')
open(os.path.join(d, 'tikz', 'preamble.tex'), 'w').write(PRE + '\n')

doc = [r'\documentclass[a4paper,11pt]{article}', r'\usepackage[margin=1.5cm,landscape]{geometry}',
       r'\usepackage{amsmath,amssymb,bm,xcolor,tikz,adjustbox}', r'\renewcommand{\boldsymbol}{\bm}',
       r'\input{tikz/preamble}', r'\begin{document}']
for a, b in pairs:
    doc += [r'\begin{figure}[p]\centering',
            rf'\adjustbox{{max width=.48\linewidth}}{{\input{{tikz/{a}}}}}\hfill\adjustbox{{max width=.48\linewidth}}{{\input{{tikz/{b}}}}}',
            r'\par\medskip\begin{minipage}{\linewidth}\footnotesize',
            rf'{a}: ${tex_formula(F[a])}$\\{b}: ${tex_formula(F[b])}$',
            r'\end{minipage}\par\bigskip',
            rf'\caption{{Monitors of {a} and {b} alone.}}', r'\end{figure}',
            r'\begin{figure}[p]\centering',
            rf'\adjustbox{{max width=\linewidth,max totalheight=.85\textheight}}{{\input{{tikz/{a}_and_{b}}}}}',
            rf'\caption{{Deterministic monitor (Spot, all states accepting) of {a}~$\land$~{b} in '
            r'\texttt{' + os.path.basename(spec).replace('_', r'\_') + '}. '
            r'\textcolor{ctlc}{\textbf{Blue}}: actor outputs. '
            r'$l_1, l_2$: level 1/2 reached; $t_{60}, t_{120}$: timer ends. '
            r'\textcolor{badc}{Red}: a state where some actor output is allowed for some inputs but not for all; '
            r'the dashed edge gives the refused letters.}', r'\end{figure}']
doc.append(r'\end{document}')
open(os.path.join(d, 'monitors.tex'), 'w').write('\n'.join(doc) + '\n')
print('ok', names)
