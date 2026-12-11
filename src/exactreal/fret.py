"""Read the requirements that FRET exports as JSON, so nobody has to translate them by hand.

In FRET, use Export -> JSON and choose "requirements and variables". Each requirement carries the
LTL that FRET itself generated for its FRETish sentence (semantics.ftInfAUExpanded, future-time LTL
over infinite traces); each variable carries its kind (Input, Output, Internal).

From that file this module builds a Spec:
  - one requirement per FRET requirement, with the formula translated to Spot's syntax and `cstr`
    taken from the Output variables the requirement mentions;
  - Boolean variables become propositions;
  - an enumerated variable (compared with constants, e.g. `state = ap_standby_state`, where the
    constant is an Internal variable with a numeric assignment) becomes one proposition per
    compared constant, plus a domain entry saying that exactly one of them holds (the variable is
    assumed to take only the constants it is compared with; a variable compared with a single
    constant is just one proposition).
Anything else (arithmetic, past-time operators, finite-trace `LAST`) is rejected with a message.
"""
import re
from pathlib import Path

from .spec import Entry, Spec

_TOKEN = re.compile(r'''\s*(?:
    (?P<bounded>[FG])\[\s*(?P<lo>\d+)\s*,\s*(?P<hi>\d+)\s*\]
  | (?P<op><->|->|=>|!=|[()!&|=])
  | (?P<num>-?\d+(?:\.\d+)?)
  | (?P<id>[A-Za-z_][A-Za-z0-9_.]*)
)''', re.VERBOSE)

_PAST = {'H', 'O', 'Y', 'Z', 'S', 'T', 'LAST'}
_BINARY = {'<->': 1, '->': 2, '=>': 2, '|': 3, '&': 4, 'U': 5, 'V': 5, 'W': 5}
_RIGHT = {'->', '=>', 'U', 'V', 'W'}
_SPOT_OP = {'=>': '->', 'V': 'R'}
_RESERVED = {'F', 'G', 'X', 'U', 'R', 'W', 'M', 't', 'f', 'true', 'false', 'xor', 'equiv', 'implies'}


def _tokens(text):
    out, pos = [], 0
    text = text.strip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise ValueError(f'cannot read {text[pos:pos + 20]!r} in FRET formula {text!r}')
        pos = m.end()
        if m['bounded']:
            out.append(('bounded', m['bounded'], int(m['lo']), int(m['hi'])))
        elif m['op']:
            out.append(('op', m['op']))
        elif m['num']:
            out.append(('num', m['num']))
        else:
            if m['id'] in _PAST:
                raise ValueError(f'{m["id"]!r} is not supported (past-time or finite-trace operator) in {text!r}')
            out.append(('id', m['id']))
    return out


class _Parser:
    def __init__(self, text):
        self.text, self.toks, self.i = text, _tokens(text), 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def eat(self):
        self.i += 1
        return self.toks[self.i - 1]

    def parse(self):
        node = self.expr(1)
        if self.peek() is not None:
            raise ValueError(f'unexpected {self.peek()[1]!r} in FRET formula {self.text!r}')
        return node

    def expr(self, min_prec):
        lhs = self.unary()
        while True:
            t = self.peek()
            op = t[1] if t and (t[0] == 'op' or (t[0] == 'id' and t[1] in ('U', 'V', 'W'))) else None
            if op not in _BINARY or _BINARY[op] < min_prec:
                return lhs
            self.eat()
            rhs = self.expr(_BINARY[op] if op in _RIGHT else _BINARY[op] + 1)
            lhs = ('bin', op, lhs, rhs)

    def unary(self):
        t = self.peek()
        if t is None:
            raise ValueError(f'unexpected end of FRET formula {self.text!r}')
        if t == ('op', '!'):
            self.eat()
            return ('not', self.unary())
        if t[0] == 'id' and t[1] in ('G', 'F', 'X'):
            self.eat()
            return ('un', t[1], self.unary())
        if t[0] == 'bounded':
            self.eat()
            return ('bounded', t[1], t[2], t[3], self.unary())
        node = self.primary()
        t = self.peek()
        if t in (('op', '='), ('op', '!=')):
            self.eat()
            return ('cmp', t[1], node, self.primary())
        return node

    def primary(self):
        t = self.eat() if self.peek() else None
        if t == ('op', '('):
            node = self.expr(1)
            if self.peek() != ('op', ')'):
                raise ValueError(f'unbalanced parentheses in FRET formula {self.text!r}')
            self.eat()
            return node
        if t and t[0] in ('id', 'num'):
            return ('atom', t[1], t[0])
        raise ValueError(f'unexpected {t[1] if t else "end"!r} in FRET formula {self.text!r}')


def _walk(node):
    yield node
    for child in node[1:]:
        if isinstance(child, tuple):
            yield from _walk(child)


def _prop(name):
    name = re.sub(r'\W', '_', name)
    return 'v_' + name if name in _RESERVED or name[0].isdigit() else name


class _Model:
    """The FRET variables, keyed by (component, name)."""

    def __init__(self, variables):
        self.vars = {}
        for v in variables:
            if v.get('variable_name') and v.get('idType'):
                self.vars[(v.get('component_name', ''), v['variable_name'])] = v

    def get(self, component, name):
        v = self.vars.get((component, name))
        if v is None:
            v = next((x for (c, n), x in self.vars.items() if n == name), None)
        return v

    def constant(self, component, name):
        """The numeric value of an Internal variable with an assignment, else None."""
        v = self.get(component, name)
        if v and v['idType'] == 'Internal' and re.fullmatch(r'-?\d+(\.\d+)?', str(v.get('assignment', ''))):
            return str(v['assignment'])
        return None


def _split_cmp(node, model, component, req):
    """For a comparison, the (variable, label of the constant) pair."""
    _, op, a, b = node
    sides = []
    for s in (a, b):
        if s[0] != 'atom':
            raise ValueError(f'{req}: unsupported comparison')
        sides.append(s)
    const = [model.constant(component, s[1]) is not None or s[2] == 'num' for s in sides]
    if const.count(True) != 1:
        raise ValueError(f'{req}: only comparisons of a variable with a constant are supported')
    var, k = (sides[0], sides[1]) if not const[0] else (sides[1], sides[0])
    label = k[1] if k[2] == 'id' else 'n' + k[1]
    return var[1], re.sub(r'\W', '_', label)


def _later(prop, kind, ctx):
    """With delay_outputs, every Output proposition is read one step later."""
    return f'X({prop})' if ctx['delay'] and kind == 'Output' else prop


def _emit(node, ctx):
    kind = node[0]
    if kind == 'atom':
        name, typ = node[1], node[2]
        if typ == 'num':
            raise ValueError(f'{ctx["req"]}: number {name} used as a proposition')
        if name in ('TRUE', 'true'):
            return 'true'
        if name in ('FALSE', 'false'):
            return 'false'
        v = ctx['model'].get(ctx['component'], name)
        if v is None or v['idType'] == 'Internal' or v.get('dataType') not in ('boolean', None, ''):
            raise ValueError(f'{ctx["req"]}: {name!r} is not a Boolean input/output variable')
        ctx['used'].setdefault(name, v['idType'])
        return _later(_prop(name), v['idType'], ctx)
    if kind == 'cmp':
        var, label = _split_cmp(node, ctx['model'], ctx['component'], ctx['req'])
        v = ctx['model'].get(ctx['component'], var)
        ctx['used'].setdefault(var, v['idType'] if v else 'Input')
        p = _later(_prop(f'{var}_{label}'), v['idType'] if v else 'Input', ctx)
        return f'(!{p})' if node[1] == '!=' else p
    if kind == 'not':
        return f'!({_emit(node[1], ctx)})'
    if kind == 'un':
        return f'{node[1]}({_emit(node[2], ctx)})'
    if kind == 'bin':
        op = _SPOT_OP.get(node[1], node[1])
        return f'({_emit(node[2], ctx)} {op} {_emit(node[3], ctx)})'
    if kind == 'bounded':        # expand F[lo,hi] / G[lo,hi] into a chain of X, so Spot's syntax does not matter
        _, op, lo, hi, a = node
        body = _emit(a, ctx)
        parts = ['X(' * k + body + ')' * k for k in range(lo, hi + 1)]
        return '(' + (' | ' if op == 'F' else ' & ').join(parts) + ')'
    raise ValueError(f'unsupported FRET formula element {kind}')


def _exactly_one(props):
    pairs = [f'!({a} & {b})' for i, a in enumerate(props) for b in props[i + 1:]]
    return 'G(' + ' & '.join(['(' + ' | '.join(props) + ')'] + pairs) + ')'


def load_fret(path, only=None, delay_outputs=False):
    """A Spec from a FRET JSON export (requirements and variables).

    only: ids of the requirements to keep (default: all). Domain entries follow the kept requirements.
    delay_outputs: read every Output proposition one step later (p becomes X p), i.e. the response comes at
    the next timepoint instead of in the step of its trigger. Inputs keep their own step."""
    import json
    path = Path(path)
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or 'requirements' not in data or 'variables' not in data:
        raise ValueError(f'{path}: not a FRET export; export both requirements and variables as JSON')
    model = _Model(data['variables'])

    reqs = data['requirements']
    if only:
        missing = set(only) - {r['reqid'] for r in reqs}
        if missing:
            raise ValueError(f'no such requirement in the export: {", ".join(sorted(missing))}')
        reqs = [r for r in reqs if r['reqid'] in only]
    reqs = sorted(reqs, key=lambda r: r['reqid'])
    parsed = []                    # (req, component, formula text, ast)
    values = {}                    # enumerated variable -> compared constant labels, in order
    for r in reqs:
        sem = r.get('semantics') or {}
        text = sem.get('ftInfAUExpanded') or sem.get('ft')
        if not text:
            raise ValueError(f'{r.get("reqid")}: FRET gave no formula (is the requirement formalized?)')
        component = sem.get('component_name', '')
        ast = _Parser(text).parse()
        for n in _walk(ast):
            if n[0] == 'cmp':
                var, label = _split_cmp(n, model, component, r['reqid'])
                labels = values.setdefault(var, [])
                if label not in labels:
                    labels.append(label)
        parsed.append((r, component, text, ast))

    entries = []
    for r, component, text, ast in parsed:
        ctx = {'model': model, 'component': component, 'req': r['reqid'], 'used': {}, 'delay': delay_outputs}
        ltl = _emit(ast, ctx)
        cstr = []
        for var, kind in ctx['used'].items():
            if kind == 'Output':
                cstr += [_prop(f'{var}_{l}') for l in values[var]] if var in values else [_prop(var)]
        if not cstr:
            raise ValueError(f'{r["reqid"]}: mentions no Output variable, so there is nothing for the actor to control')
        entries.append(Entry(id=r['reqid'], kind='requirement', ltl=ltl, cstr=cstr,
                             description=(r.get('rationale') or r.get('fulltext') or '').strip(),
                             fretish=' '.join((r.get('fulltext') or '').split())))
    for var, labels in values.items():
        if len(labels) < 2:        # a single compared constant is just a proposition
            continue
        props = [_prop(f'{var}_{l}') for l in labels]
        entries.append(Entry(id=f'D_{var}', kind='domain', ltl=_exactly_one(props),
                             description=f'{var} takes exactly one of: {", ".join(labels)}'))
    names = sorted({r.get('project', '') for r in reqs if r.get('project')})
    name = f'{", ".join(names) or path.stem} (FRET export{", responses one step later" if delay_outputs else ""})'
    note = ('Generated from a FRET export. Formulas are FRET\'s own (ftInfAUExpanded), with every output read one step later\n'
            '# (p becomes X p): the response comes at the next timepoint, and the actor commits it from the inputs seen so far.'
            if delay_outputs else 'Generated from a FRET export: formulas are FRET\'s own (ftInfAUExpanded).')
    return Spec(name, path, entries, note)


def _q(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ') + '"'


def to_toml(spec):
    """The spec as TOML text (to inspect, edit or commit)."""
    out = [f'name = {_q(spec.name)}', f'# {spec.note}', '']
    for e in spec.entries:
        out += ['[[entry]]', f'id = {_q(e.id)}', f'kind = {_q(e.kind)}', f'ltl = {_q(e.ltl)}']
        if e.cstr:
            out.append('cstr = [' + ', '.join(_q(c) for c in e.cstr) + ']')
        if e.description:
            out.append(f'description = {_q(e.description)}')
        if e.fretish:
            out.append(f'fretish = {_q(e.fretish)}')
        out.append('')
    return '\n'.join(out)
