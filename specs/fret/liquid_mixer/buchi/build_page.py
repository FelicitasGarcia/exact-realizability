"""Builds index.html from the SVGs written by gen_buchi.py.  usage: python build_page.py SPEC.toml OUTDIR"""
import re, sys, os, html, tomllib

spec, d = sys.argv[1], sys.argv[2]
txt = open(spec).read()
E = {e['id']: e for e in tomllib.loads(txt)['entry']}
FRETISH = {}
for m in re.finditer(r'id = "(\w+)"\nkind = "requirement"\n# ([^\n]*)\n', txt):
    FRETISH[m[1]] = m[2]
CTRL = {'VALVE_0', 'VALVE_1', 'VALVE_2', 'MIXER', 'TIMER_60', 'TIMER_120'}


def ltl(f):
    s = html.escape(f).replace('-&gt;', '→').replace('&amp;', '∧').replace('|', '∨').replace('!', '¬')
    return re.sub(r'\b(' + '|'.join(CTRL) + r')\b', r'<span class="ctl">\1</span>', s)


def svg(nm, label):
    s = open(os.path.join(d, f'{nm}.svg')).read()
    s = re.sub(r' id="[^"]*"', '', s)
    s = s.replace('<svg', f'<svg role="img" aria-label="{label}"', 1)
    return s


def mon(r):
    return (f'  <figure class="mon"><figcaption><b>{r}</b><code>{ltl(E[r]["ltl"])}</code>'
            f'<span>FRETish: <i>{html.escape(FRETISH[r])}</i></span></figcaption>\n'
            f'   <div class="g">{svg(r, "Monitor of " + r)}</div></figure>')


PAIRS = [
    ('R1', 'R9', 'r1-r9', 'R1 ∧ R9: start and stop pressed together leave <span class="ctl">VALVE_0</span> with no possible value',
     '<b>Monitor of R1 ∧ R9.</b> The states record what the previous step looked like, because both requirements fire on a rising '
     'edge. <b class="bad">q0</b> is the initial state and also the state after a step with neither <code>start</code> nor '
     '<code>stop</code>, so from it both buttons can rise at once. If the environment plays <code>¬l1 ∧ start ∧ stop</code> there, '
     'R1 requires <code class="ctl">V0</code> at the next step and R9 requires <code class="ctl">¬V0</code>. That letter has no '
     'successor for any output, while the same outputs are allowed for every other input: the <span class="bad">red dashed edge</span>. '
     'It matches the checker\'s witness at the initial step, and it is the LM-001 / LM-009 conflict that FRET reports.'),
    ('R3', 'R10', 'r3-r10', 'R3 ∧ R10: realizable, because the emergency button releases R3 at the step it is pressed',
     '<b>Monitor of R3 ∧ R10.</b> No red state. R3 is <code>(¬l2 → X V1) W stop</code> from the trigger, so a <code>stop</code> at the '
     'trigger step (or any later step) ends the obligation at that step, and only R10\'s <code class="ctl">¬V1</code> applies at the '
     'next step.'),
    ('R6', 'R12', 'r6-r12', 'R6 ∧ R12: realizable, for the same reason',
     '<b>Monitor of R6 ∧ R12.</b> No red state. R6 is <code>(X MIX) W (t60 ∨ stop)</code> from the trigger: a <code>stop</code> '
     'releases it at the step it occurs, so R12\'s <code class="ctl">¬MIX</code> at the next step never competes with it.'),
    ('R8', 'R11', 'r8-r11', 'R8 ∧ R11: realizable, for the same reason',
     '<b>Monitor of R8 ∧ R11.</b> No red state. R8 is <code>(X V2) W (t120 ∨ stop)</code> from the trigger, released by '
     '<code>stop</code> at the step it occurs, so R11\'s <code class="ctl">¬V2</code> at the next step is the only obligation.'),
]

css = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page.css')).read()
out = ['<!DOCTYPE html>', '<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
       '<title>Liquid mixer conflicts</title>',
       '<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Spectral:wght@500&display=swap" rel="stylesheet">',
       f'<style>{css}</style></head><body>',
       '<header class="band">',
       ' <h1>With FRET\'s semantics shifted to the next step, only R1 ∧ R9 conflicts</h1>',
       ' <p>Deterministic safety monitors (Büchi automata with every state accepting) produced by Spot for <code>liquid_mixer_paper.toml</code>, '
       'the Fig. 4 requirements translated from their FRETish sentences with every output delayed by one step. For each pair: the monitor of '
       'each requirement alone, then the monitor of their conjunction. R1 ∧ R9 is the one conflict FRET reports (LM-001 / LM-009). '
       'The three pairs that conflicted in the earlier translation (R3 ∧ R10, R6 ∧ R12, R8 ∧ R11) are now realizable, in both the standard and the exact sense.</p>',
       ' <div class="legend">',
       '  <span><b class="ctl">Blue</b>: actor outputs (V0, V1, V2 = valves, MIX = mixer)</span>',
       '  <span><b>Black</b>: environment inputs (start, stop, l1, l2 = level 1/2 reached, t60, t120 = timer ends)</span>',
       '  <span><b class="bad">Red</b>: a state where some actor output is allowed for some inputs but not for all; the dashed edge shows the refused letters</span>',
       ' </div>',
       ' <nav>' + ''.join(f'<a href="#{p[2]}">{p[0]} ∧ {p[1]}</a>' for p in PAIRS) + '<a href="#why">What changed</a></nav>',
       '</header>']
for a, b, anchor, title, cap in PAIRS:
    out += [f'<section class="band" id="{anchor}">', f' <h2>{title}</h2>', ' <div class="pair">', mon(a), mon(b), ' </div>',
            ' <figure class="prod">', f'  <div class="g wide">{svg(f"{a}_and_{b}", f"Monitor of {a} and {b}")}</div>',
            f'  <figcaption>{cap}</figcaption>', ' </figure>', '</section>']
out += ['<section class="band" id="why">', ' <h2>Why three conflicts disappeared</h2>',
        ' <p>The earlier translation wrote the until requirements as <code>G(trigger → X(C W S))</code>. That asks for <code>C</code> at the '
        'next step even when <code>S</code> (for example <code>stop</code>) already holds at the trigger step, while the stop rules ask for '
        '<code>¬C</code> at that same step. In FRET, <i>until S</i> is released as soon as <code>S</code> holds, including at the trigger step. '
        'The new translation delays only the outputs, <code>(X C) W S</code>, so a stop at the trigger step releases the requirement and '
        'the stop rules alone apply. The triggers are also edge-triggered, as <i>when</i> is in FRET: <code>(T → φ) ∧ G((¬T ∧ X T) → X φ)</code>.</p>',
        ' <p>R1 ∧ R9 remains because R1 is an <i>immediately</i> requirement with no release: start and stop rising together ask for '
        '<code class="ctl">V0</code> and <code class="ctl">¬V0</code> at the same step. Fig. 5 of the EARS paper fixes it by adding '
        '<code>W (stop ∨ l1)</code> to R1; with that R1, <code>exactreal check --goals</code> finds {R1, R2, R9} realizable.</p>',
        ' <p class="note">Generated with Spot (<code>translate(f, "monitor", "deterministic")</code>, the same translation exactreal uses) and '
        'Graphviz by <code>gen_buchi.py</code>; the HOA files, TikZ sources and <code>monitors.pdf</code> are next to this page.</p>',
        '</section>', '</body></html>']
open(os.path.join(d, 'index.html'), 'w').write('\n'.join(out) + '\n')
print('ok', sum(map(len, out)))
