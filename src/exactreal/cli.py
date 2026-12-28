"""Command line: generate the automata of a spec and check it.

    exactreal hoa   SPEC [--out DIR]
    exactreal fret  EXPORT.json [--only ID,ID] [--delay-outputs] [--out SPEC.toml]
    exactreal acore SPEC_FILE_OR_DIR [--out SPEC.toml | DIR]
    exactreal check SPEC [--hoa-dir DIR] [--source auto|spot|files] [--notion exact|standard|both]
                         [--with-assumptions] [--goals R01,R08] [--no-witness] [--progress] [--by-output] [--no-color]
"""
import argparse
import os
import re
import sys
from math import comb
from pathlib import Path

from .realizability import check, minimal_conflicts, output_groups
from .acore import convert_dir, load_acore
from .fret import load_fret, to_toml
from .spec import build_automata, goals_and_domain, load_spec
from .translate import SpotNotFound, ltl_to_hoa, spot_backend, with_controllable

# ----------------------------------------------------------------------------
# Colors (plain ANSI, no dependencies). Off when piped, with NO_COLOR, or --no-color.
# ----------------------------------------------------------------------------
_CODES = {'bold': '1', 'dim': '2', 'red': '31', 'green': '32', 'yellow': '33',
          'blue': '34', 'magenta': '35', 'cyan': '36'}
_color = False


def _use_color(stream, disabled=False):
    return not disabled and 'NO_COLOR' not in os.environ and hasattr(stream, 'isatty') and stream.isatty()


def paint(text, *styles):
    if not _color or not styles:
        return str(text)
    return '\033[' + ';'.join(_CODES[s] for s in styles) + 'm' + str(text) + '\033[0m'


def yes_no(value, width=0):
    if value:
        return paint('✔ yes'.ljust(width), 'green', 'bold')
    return paint('✘ NO'.ljust(width), 'red', 'bold')


def heading(text):
    return paint(f'\n▌ {text}', 'bold', 'blue')


def field(label, value):
    return f'  {paint(f"{label:<10}", "dim")} {value}'


def witness_lines(text):
    """Color a witness (conflict-inducing condition): steps dim, env cyan, actor yellow, reason red."""
    out = []
    for line in text.splitlines():
        if line.lstrip().startswith('then '):
            line = paint(line, 'red')
        else:
            line = re.sub(r'step \d+:', lambda m: paint(m.group(), 'dim'), line)
            line = re.sub(r'env \{[^}]*\}', lambda m: paint(m.group(), 'cyan'), line)
            line = re.sub(r'actor \{[^}]*\}', lambda m: paint(m.group(), 'yellow'), line)
        out.append('  ' + line)
    return '\n'.join(out)


def show_result(r):
    print(paint(f'Goals {", ".join(g.name for g in r.goals) or "(no goals)"}', 'bold'))
    print(field('inputs', paint(', '.join(r.inputs) or '-', 'cyan')) + paint('   (environment)', 'dim'))
    print(field('outputs', paint(', '.join(r.outputs) or '-', 'yellow')) + paint('   (actor)', 'dim'))
    print(field('standard', yes_no(r.standard)))
    print(field('exact', yes_no(r.exact)))
    if r.witness:
        print(paint('\n  conflict-inducing condition:', 'bold'))
        print(witness_lines(r.witness))


# ----------------------------------------------------------------------------
# Commands
# ----------------------------------------------------------------------------
def _both(value, options):
    return list(options) if value == 'both' else [value]


def cmd_hoa(args):
    spec = load_spec(args.spec)
    if spot_backend() is None:
        raise SpotNotFound('Spot is not installed. Install it with `conda install -c conda-forge spot`.')
    out = Path(args.out or Path('build') / Path(args.spec).stem)
    out.mkdir(parents=True, exist_ok=True)
    for e in spec.entries:
        if e.hoa:
            print(f'{paint(e.id, "bold")}: uses {e.hoa}, {paint("skipped", "yellow")}')
            continue
        text = with_controllable(ltl_to_hoa(e.ltl), e.cstr) if e.cstr else ltl_to_hoa(e.ltl)
        (out / f'{e.id}.hoa').write_text(text)
        print(f'{paint(e.id, "bold", "green")}: {paint(out / (e.id + ".hoa"), "dim")}')


def cmd_fret(args):
    spec = load_fret(args.export, args.only.split(',') if args.only else None, args.delay_outputs)
    text = to_toml(spec)
    if args.out:
        Path(args.out).write_text(text)
        print(f'{paint(len(spec.entries), "bold")} entries from {args.export} written to {paint(args.out, "dim")}')
    else:
        print(text)


def cmd_acore(args):
    src = Path(args.source)
    if src.is_dir():
        out = Path(args.out or 'specs/acore')
        written, skipped = convert_dir(src, out)
        for name, target in written.items():
            print(f'{paint(name, "bold", "green")}: {paint(target, "dim")}')
        for name, reason in skipped.items():
            print(f'{paint(name, "bold", "yellow")}: {paint("skipped", "yellow")} ({reason})')
        print(f'{paint(len(written), "bold")} converted, {paint(len(skipped), "bold")} skipped')
        return
    text = to_toml(load_acore(src))
    if args.out:
        Path(args.out).write_text(text)
        print(f'{src} written to {paint(args.out, "dim")}')
    else:
        print(text)


def cmd_check(args):
    sys.stdout.reconfigure(line_buffering=True)      # each line reaches a file or pipe as soon as it is printed
    spec = load_spec(args.spec)
    automata, where = build_automata(spec, args.hoa_dir, args.source)
    goals, dom = goals_and_domain(spec, automata, args.with_assumptions)
    dom_ids = [e.id for e in spec.of_kind('domain', *(('assumption',) if args.with_assumptions else ()))]
    print(paint(f'═══ {spec.name} ═══', 'bold', 'magenta'))
    print(field('automata', where))
    print(field('goals', paint(', '.join(g.name for g in goals), 'bold')))
    print(field('domain', ', '.join(dom_ids) or paint('(none)', 'dim')))
    left_out = [e.id for e in spec.of_kind('assumption')] if not args.with_assumptions else []
    if left_out:
        print(field('left out', paint(f'assumptions {", ".join(left_out)} are not in the domain', 'dim')))
    if args.with_assumptions:
        print(paint('  NOTE: assumptions are treated as domain properties (diagnostic only)', 'yellow'))
    notions = _both(args.notion, ('standard', 'exact'))
    groups = [goals]
    if args.by_output and not args.goals:
        if dom:
            sys.exit(f'{paint("error:", "red", "bold")} --by-output needs a spec without domain entries')
        groups = output_groups(goals)
        shared = [' ∧ '.join(g.name for g in c) for c in groups if len(c) > 1]
        print(field('groups', f'{len(groups)} groups by shared output; with more than one goal: '
                              + (', '.join(f'{{{c}}}' for c in shared) or 'none')))

    if args.goals:
        names = [n.strip() for n in args.goals.split(',')]
        chosen = [g for g in goals if g.name in names]
        missing = set(names) - {g.name for g in chosen}
        if missing:
            sys.exit(f'unknown goals: {", ".join(sorted(missing))}')
        print()
        show_result(check(chosen, dom))
        return

    cw = max(8, *(len(n) for n in notions))
    print(heading('Realizable on its own?'))
    width = max(len(g.name) for g in goals)
    print('  ' + ' ' * width + '   ' + '   '.join(paint(f'{n:<{cw}}', 'dim') for n in notions))
    for g in goals:
        r = check([g], dom)
        cells = [yes_no(getattr(r, n), cw) for n in notions]
        print(f'  {paint(f"{g.name:<{width}}", "bold")}   ' + '   '.join(cells))

    by_name = {g.name: g for g in goals}
    for notion in notions:
        print(heading(f'Minimal unrealizable sets: {notion}'))

        def show(c):
            print('  ' + paint('✘ ' + ' ∧ '.join(c), 'red', 'bold') + paint('   not realizable' + ('' if len(c) == 1 else ' together'), 'dim'))
            if args.witness and notion == 'exact':
                r = check([by_name[n] for n in c], dom)
                if r.witness:
                    print(paint('    conflict-inducing condition:', 'dim'))
                    print(witness_lines(r.witness))

        cs = []
        for n, group in enumerate(groups, 1):
            where = f'group {n}/{len(groups)}, ' if len(groups) > 1 else ''

            def size(k):
                print(paint(f'  · {where}checking sets of {k} ({comb(len(group), k)} subsets)', 'dim'))

            cs += minimal_conflicts(group, dom, notion, on_found=show, on_size=size if args.progress else None)
        print(paint('  ✔ none', 'green') if not cs else paint(f'  {len(cs)} set{"s" if len(cs) > 1 else ""}', 'red', 'bold'))


def main(argv=None):
    global _color
    p = argparse.ArgumentParser(prog='exactreal',
                                description='Exact and standard realizability of safety goals.')
    p.add_argument('--no-color', action='store_true', help='turn colors off')
    sub = p.add_subparsers(dest='cmd', required=True)

    h = sub.add_parser('hoa', help='translate the LTL formulas of a spec into .hoa files with Spot')
    h.add_argument('spec')
    h.add_argument('--out', help='output folder (default: build/<spec name>)')
    h.set_defaults(func=cmd_hoa)

    f = sub.add_parser('fret', help='turn a FRET JSON export (requirements and variables) into a spec, using FRET\'s own LTL')
    f.add_argument('export', help='the JSON file from FRET (Export -> JSON)')
    f.add_argument('--only', help='keep only these requirement ids, e.g. FSM-002,FSM-003')
    f.add_argument('--delay-outputs', action='store_true',
                   help='read every output one step later (p becomes X p): the response comes at the next timepoint')
    f.add_argument('--out', help='write the spec TOML here (default: print it)')
    f.set_defaults(func=cmd_fret)

    a = sub.add_parser('acore', help='turn ACoRe benchmark specs (-ins/-outs/-d/-g) into specs; only safety specs with outputs')
    a.add_argument('source', help='an ACoRe `spec` file, or a folder: every `spec` file below it is converted')
    a.add_argument('--out', help='for a file: the spec TOML (default: print it); for a folder: the output folder (default: specs/acore)')
    a.set_defaults(func=cmd_acore)

    c = sub.add_parser('check', help='check realizability and find minimal sets of goals that are not realizable together')
    c.add_argument('spec', help='a spec .toml, or a FRET JSON export')
    c.add_argument('--hoa-dir', help='folder with <id>.hoa files (used when Spot is not installed)')
    c.add_argument('--source', choices=['auto', 'spot', 'files'], default='auto')
    c.add_argument('--notion', choices=['exact', 'standard', 'both'], default='both')
    c.add_argument('--with-assumptions', action='store_true',
                   help='treat assumptions as domain properties (diagnostic)')
    c.add_argument('--goals', help='check only these goals together, e.g. R01,R08 (prints the conflict-inducing condition)')
    c.add_argument('--no-witness', dest='witness', action='store_false',
                   help='do not print the conflict-inducing condition of each exact set')
    c.add_argument('--progress', action='store_true', help='print a line as the search starts each set size')
    c.add_argument('--by-output', action='store_true',
                   help='search minimal sets within groups of goals that share outputs (no domain entries)')
    for sp in (h, f, a, c):      # also accepted after the command; SUPPRESS keeps the global value
        sp.add_argument('--no-color', action='store_true', default=argparse.SUPPRESS, help='turn colors off')
    c.set_defaults(func=cmd_check)

    args = p.parse_args(argv)
    _color = _use_color(sys.stdout, args.no_color)
    try:
        args.func(args)
    except (ValueError, SyntaxError, FileNotFoundError, SpotNotFound) as e:
        hint = ''
        if 'Spot is not installed' in str(e) and args.cmd == 'check':
            hint = '\nhint: use --hoa-dir, e.g. --hoa-dir examples/hoa/' + Path(args.spec).stem
        sys.exit(f'{paint("error:", "red", "bold")} {e}{hint}')


if __name__ == '__main__':
    main()
