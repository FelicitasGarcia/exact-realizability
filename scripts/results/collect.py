"""Run exactreal on every registered spec and save the results as JSON (for build_sheet.py).

Add a case study by adding an entry to SPECS. `groups` is optional: use it for specs whose requirements split into
independent groups (no shared outputs), when checking everything at once is too slow.
"""
import json, re, subprocess, sys, tempfile, tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SPECS = [
    dict(case='Autopilot (LM FSM)', variant='Original requirements',
         source='RE 2020 FRET formalization (NASA fret repo, caseStudies/LMCPS) + D_link',
         file='specs/fret/autopilot/lmcps/autopilot_lmcps.toml'),
    dict(case='Autopilot (LM FSM)', variant='Corrected requirements (v2)',
         source='RE 2020 FRET formalization (NASA fret repo, caseStudies/LMCPS) + D_link',
         file='specs/fret/autopilot/lmcps/autopilot_lmcps_fix.toml'),
    dict(case='Autopilot (LM FSM)', variant="Emmanuel's translation of the Spectra spec",
         source='Hand translation of the Spectra FSMAutopilot spec (R01-R13)',
         file='specs/fret/autopilot/autopilot_emmanuel.toml',
         groups={'pullup': ['R01'],
                 'autopilot state': ['R02', 'R03', 'R04', 'R05', 'R06', 'R07', 'R08', 'R09', 'D1'],
                 'sensor state': ['R10', 'R11', 'R12', 'R13', 'D2']}),
]

LIT = re.compile(r'\{([^}]*)\}')


def entries_with_comments(path):
    """Entries of a spec, each with the comment lines just above it (used when there is no description)."""
    text = path.read_text()
    data = tomllib.loads(text)
    comments, pending = {}, []
    for line in text.splitlines():
        if line.startswith('#'):
            pending.append(line.lstrip('# ').strip())
        elif line.strip() == '[[entry]]':
            comments.setdefault('_next', []).append(' '.join(pending))
            pending = []
        elif not line.strip():
            pending = []
    for e, c in zip(data['entry'], comments.get('_next', [])):
        e.setdefault('_comment', re.sub(rf'^{re.escape(e["id"])}:\s*', '', c))
    return data


def one_hot_groups(entries):
    """Propositions that a domain entry declares mutually exclusive (exactly one holds)."""
    groups = []
    for e in entries:
        if e['kind'] == 'domain' and re.search(r'!\(\s*\w+\s*(&&|&)\s*\w+\s*\)', e['ltl']):
            groups.append(set(re.findall(r'[A-Za-z_]\w*', e['ltl'])) - {'G'})
    return groups


def simplify(valuation, groups):
    """Drop negated members of a one-hot group when another member is true: {!a, b, !c} -> {b}."""
    lits = [l.strip() for l in valuation.split(',') if l.strip()]
    true = {l for l in lits if not l.startswith('!')}
    keep = []
    for l in lits:
        p = l.lstrip('!')
        if l.startswith('!') and any(p in g and true & g for g in groups):
            continue
        keep.append(l)
    return ', '.join(keep) or '(anything)'


def parse(out, groups):
    alone = {}
    sec = out.split('Realizable on its own?')[1].split('▌')[0]
    for line in sec.splitlines()[2:]:
        m = re.match(r'\s+(\S+)\s+([✔✘])\s+\S+\s+([✔✘])', line)
        if m:
            alone[m.group(1)] = dict(standard=m.group(2) == '✔', exact=m.group(3) == '✔')
    sets = []
    for notion in ('standard', 'exact'):
        sec = out.split('Minimal unrealizable sets: ' + notion)[1].split('▌')[0].splitlines()[1:]
        for i, line in enumerate(sec):
            m = re.match(r'\s+✘ (.+?)\s+not realizable', line)
            if not m:
                continue
            body = []
            for l in sec[i + 1:]:
                if re.match(r'\s+✘', l):
                    break
                body.append(l.strip())
            body = ' '.join(body)
            steps = len(re.findall(r'step \d+:', body))
            last = re.search(r'actor may output \{([^}]*)\}, but env \{([^}]*)\}', body)
            sets.append(dict(
                notion=notion, reqs=m.group(1).split(' ∧ '),
                when=('at the start' if steps == 0 else f'after {steps} steps') if last else '',
                actor=simplify(last.group(1), groups) if last else '',
                env=simplify(last.group(2), groups) if last else '',
                raw=body.replace('conflict-inducing condition:', '').strip()))
    return alone, sets


def run(spec):
    path = REPO / spec['file']
    data = entries_with_comments(path)
    entries = data['entry']
    groups = one_hot_groups(entries)
    files = [(None, path)]
    if 'groups' in spec:
        tmp = Path(tempfile.mkdtemp())
        head, *chunks = path.read_text().split('[[entry]]')
        by_id = {re.search(r'id = "([^"]+)"', c).group(1): c for c in chunks}
        files = []
        for g, ids in spec['groups'].items():
            f = tmp / f'{path.stem}__{g.replace(" ", "_")}.toml'
            f.write_text(head + ''.join('[[entry]]' + by_id[i] for i in ids))
            files.append((g, f))
    alone, sets = {}, []
    for g, f in files:
        out = subprocess.run(['exactreal', 'check', str(f), '--no-color'], capture_output=True, text=True)
        if out.returncode:
            sys.exit(f'{f}: {out.stderr}')
        a, s = parse(out.stdout, groups)
        alone.update(a)
        for x in s:
            x['group'] = g
        sets += s
    reqs = [dict(id=e['id'], text=e.get('description') or e['_comment'], fretish=e.get('fretish', ''),
                 ltl=e['ltl'], cstr=e.get('cstr', []),
                 group=next((g for g, ids in spec.get('groups', {}).items() if e['id'] in ids), None),
                 **alone.get(e['id'], {}))
            for e in entries if e['kind'] in ('requirement', 'goal')]
    domain = [dict(id=e['id'], text=e.get('description') or e['_comment'], ltl=e['ltl'])
              for e in entries if e['kind'] == 'domain']
    return dict(spec, name=data.get('name', path.stem), reqs=reqs, domain=domain, sets=sets)


if __name__ == '__main__':
    results = [run(s) for s in SPECS]
    Path(sys.argv[1] if len(sys.argv) > 1 else 'results.json').write_text(json.dumps(results, indent=1, ensure_ascii=False))
    for r in results:
        n = {k: sum(s['notion'] == k for s in r['sets']) for k in ('standard', 'exact')}
        print(f"{r['file']}: {len(r['reqs'])} reqs, standard {n['standard']} sets, exact {n['exact']} sets")
