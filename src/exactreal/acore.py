"""ACoRe benchmark specs -> exactreal specs.

The ACoRe goal-conflict benchmark (Carvalho et al., FASE 2023), also used by the "Unavoidable Boundary
Conditions" paper, gives each case study as one `spec` file holding command-line style arguments:

    -ins='h,m' -outs='p' -d='G((p && X(p)) -> X(X(! h)))' -g='G(h -> X(p))' -g='G(m -> X(! p))'

`-d` is a domain property, `-g` a goal, `-ins`/`-outs` the inputs and outputs. The `genuine/*.spec` files
(the repaired versions) use the same flags, one per line and without quotes.

Only specs that fit the checker are converted:
- every formula must be a syntactic safety formula (checked with Spot when it is installed);
- the spec must declare outputs (`-outs`).
Formulas are kept verbatim (Spot reads `&&`, `||`). ACoRe fixes one input/output partition for the whole
spec, so every goal gets all the outputs as its `cstr`: the controller owns the same outputs in every
subset of goals that is checked.
"""
import re
import shlex
import subprocess
from pathlib import Path

from .spec import Entry, Spec
from .translate import spot_backend

_FLAG = re.compile(r"^-(ins|outs|d|g)\s*=\s*(.*)$", re.S)


def parse_acore(text):
    """{'ins': [...], 'outs': [...], 'domain': [...], 'goals': [...]} from the text of an ACoRe spec."""
    text = re.sub(r"-([dg])'=", r"-\1='", text)          # RG2 writes -g'=... instead of -g='...'
    out = {'ins': [], 'outs': [], 'domain': [], 'goals': []}
    unquoted = "'" not in text and '"' not in text     # genuine/*.spec: one flag per line, no quotes
    tokens = [l for l in text.splitlines() if l.strip()] if unquoted else shlex.split(text)
    for tok in tokens:
        m = _FLAG.match(tok.strip())
        if not m:
            raise ValueError(f'unexpected token in ACoRe spec: {tok!r}')
        flag, value = m.group(1), m.group(2).strip()
        if flag in ('ins', 'outs'):
            out[flag] = [v.strip() for v in value.split(',') if v.strip()]
        else:
            out['domain' if flag == 'd' else 'goals'].append(value)
    return out


def is_safety(formula):
    """True/False if Spot can tell whether `formula` is a syntactic safety formula, None without Spot."""
    backend = spot_backend()
    if backend == 'python':
        import spot
        return spot.formula(formula).is_syntactic_safety()
    if backend == 'cli':
        r = subprocess.run(['ltlfilt', '--syntactic-safety', '-f', formula], capture_output=True, text=True)
        return bool(r.stdout.strip())
    return None


def load_acore(path, name=None):
    """A Spec from an ACoRe `spec` file. Raises ValueError if the spec does not fit the checker."""
    path = Path(path)
    name = name or (path.parent.name if path.name == 'spec' else path.stem)
    data = parse_acore(path.read_text())
    if not data['goals']:
        raise ValueError(f'{name}: no goals')
    if not data['outs']:
        raise ValueError(f'{name}: no outputs declared (-outs); choose them by hand')
    not_safe = [f for f in data['domain'] + data['goals'] if is_safety(f) is False]
    if not_safe:
        raise ValueError(f'{name}: not safety: ' + '; '.join(not_safe))
    entries = [Entry(id=f'G{i}', kind='requirement', ltl=f, cstr=list(data['outs']))
               for i, f in enumerate(data['goals'], 1)]
    entries += [Entry(id=f'D{i}', kind='domain', ltl=f) for i, f in enumerate(data['domain'], 1)]
    note = (f'Generated from the ACoRe benchmark ({path.as_posix()}). Inputs: {", ".join(data["ins"]) or "-"}; '
            f'outputs: {", ".join(data["outs"])}.\n# Formulas are verbatim; every goal owns all the outputs.')
    return Spec(f'{name} (ACoRe benchmark)', path, entries, note)


def convert_dir(root, out_dir):
    """Convert every ACoRe `spec` under `root` into out_dir/<name>.toml. Returns ({name: toml path}, {name: reason})."""
    from .fret import to_toml
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written, skipped = {}, {}
    for f in sorted(Path(root).rglob('spec')):
        name = f.parent.name
        try:
            spec = load_acore(f, name)
        except ValueError as e:
            skipped[name] = str(e).split(': ', 1)[1]
            continue
        target = out_dir / f'{name}.toml'
        target.write_text(to_toml(spec))
        written[name] = target
    return written, skipped
