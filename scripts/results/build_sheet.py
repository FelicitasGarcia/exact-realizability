"""Build the results workbook (results.xlsx) from collect.py's JSON. Upload it to Drive to get a Google Sheet."""
import json, sys
from collections import Counter
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

RED, ORANGE, GREEN, GREY, BLUE = 'F4C7C3', 'FCE8B2', 'B7E1CD', 'EFEFEF', 'C9DAF8'
HEAD = PatternFill('solid', fgColor='3C4A5C')
fill = lambda c: PatternFill('solid', fgColor=c)
thin = Side(style='thin', color='D0D0D0')
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
WRAP = Alignment(wrap_text=True, vertical='top')
CENTER = Alignment(horizontal='center', vertical='center', wrap_text=True)


def table(ws, headers, rows, widths, colors=None):
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill, c.alignment, c.border = Font(bold=True, color='FFFFFF'), HEAD, CENTER, BOX
    for i, r in enumerate(rows):
        ws.append(r)
        for c in ws[ws.max_row]:
            c.alignment, c.border = WRAP, BOX
            if colors and colors[i]:
                c.fill = fill(colors[i])
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 32


def describe(sets):
    if not sets:
        return '0'
    sizes = Counter(len(s['reqs']) for s in sets)
    return f"{len(sets)} " + ('set' if len(sets) == 1 else 'sets') + ' (' + ', '.join(
        f"{n} of size {k}" if len(sizes) > 1 else f"size {k}" for k, n in sorted(sizes.items())) + ')'


def takeaway(r):
    std = [s for s in r['sets'] if s['notion'] == 'standard']
    ex = [s for s in r['sets'] if s['notion'] == 'exact']
    note = ''
    if r.get('groups'):
        note = f" Checked in {len(r['groups'])} independent groups ({', '.join(r['groups'])}), which share no outputs."
    if not std and not ex:
        return 'No conflicts under either check.' + note
    key = lambda ss: sorted(tuple(s['reqs']) for s in ss)
    if key(std) == key(ex):
        return 'Both checks find the same conflicts.' + note
    k = min(len(s['reqs']) for s in ex) if ex else None
    if ex and not std:
        return f'Only the exact check finds conflicts (size {k}); a standard controller can avoid them.' + note
    if ex and k < min(len(s['reqs']) for s in std):
        m = min(len(s['reqs']) for s in std)
        return (f'Exact finds conflicts of size {k}; standard only reports sets of size {m}, '
                f'because a standard controller can steer away from the conflicting situation.') + note
    return 'The checks report different conflicts; see the Conflicts tab.' + note


def main(src, dst):
    results = json.load(open(src))
    wb = Workbook()

    # Overview
    ws = wb.active
    ws.title = 'Overview'
    rows, colors = [], []
    for r in results:
        std = [s for s in r['sets'] if s['notion'] == 'standard']
        ex = [s for s in r['sets'] if s['notion'] == 'exact']
        bad = lambda k: [q['id'] for q in r['reqs'] if q.get(k) is False]
        alone = lambda k: 'no: ' + ', '.join(bad(k)) if bad(k) else 'yes'
        rows.append([r['case'], r['variant'], len(r['reqs']),
                     'no' if std else 'yes', alone('standard'), describe(std),
                     'no' if ex else 'yes', alone('exact'), describe(ex),
                     takeaway(r), r['file'], r['source']])
        colors.append(None)
    table(ws, ['Case study', 'Variant', 'Requirements',
               'Standard: all realizable together?', 'Standard: each realizable alone?', 'Standard: minimal conflicts',
               'Exact: all realizable together?', 'Exact: each realizable alone?', 'Exact: minimal conflicts',
               'What it shows', 'Spec file', 'Source'],
          rows, [20, 26, 13, 14, 14, 20, 14, 14, 20, 50, 38, 38])
    for row in ws.iter_rows(min_row=2):
        for c in (row[3], row[4], row[5], row[6], row[7], row[8]):
            c.fill = fill(GREEN if c.value in ('yes', '0') else RED)
            c.alignment = CENTER
        row[2].alignment = CENTER

    # Conflicts
    ws = wb.create_sheet('Conflicts')
    rows, colors = [], []
    for r in results:
        text = {q['id']: q['text'] for q in r['reqs']}
        for notion in ('exact', 'standard'):
            for s in sorted((s for s in r['sets'] if s['notion'] == notion), key=lambda s: (len(s['reqs']), s['reqs'])):
                rows.append([r['case'], r['variant'], s['group'] or '', notion, len(s['reqs']),
                             ' ∧ '.join(s['reqs']),
                             '\n'.join(f"{i}: {text.get(i, '')}" for i in s['reqs']),
                             s['when'], s['actor'], s['env'], s['raw']])
                colors.append(ORANGE if notion == 'exact' else GREY)
    table(ws, ['Case study', 'Variant', 'Group', 'Check', 'Size', 'Requirements in conflict',
               'What they say', 'When (exact)', 'Actor state/outputs (exact)', 'Environment input that breaks it (exact)',
               'Full conflict-inducing condition (exact)'],
          rows, [18, 22, 14, 10, 7, 30, 60, 12, 26, 30, 60], colors)
    for row in ws.iter_rows(min_row=2):
        row[3].alignment = row[4].alignment = CENTER

    # Requirements (and domain properties)
    ws = wb.create_sheet('Requirements')
    rows, colors = [], []
    for r in results:
        ex = [s for s in r['sets'] if s['notion'] == 'exact']
        std = [s for s in r['sets'] if s['notion'] == 'standard']
        for q in r['reqs']:
            partners = sorted({p for s in ex if q['id'] in s['reqs'] for p in s['reqs'] if p != q['id']})
            alone = lambda k: '' if k not in q else ('yes' if q[k] else 'NO')
            rows.append([r['case'], r['variant'], q['group'] or '', 'requirement', q['id'], q['text'],
                         q['fretish'] or '', q['ltl'], ', '.join(q['cstr']),
                         alone('standard'), alone('exact'),
                         ', '.join(partners) or ('—' if q.get('exact') else ''),
                         sum(q['id'] in s['reqs'] for s in std)])
            colors.append(None)
        for d in r['domain']:
            rows.append([r['case'], r['variant'], '', 'domain', d['id'], d['text'] or '', '', d['ltl'],
                         '', '', '', '', ''])
            colors.append(BLUE)
    table(ws, ['Case study', 'Variant', 'Group', 'Kind', 'ID', 'Requirement (text)', 'FRETish',
               'LTL', 'Constrains (cstr)', 'Realizable alone: standard', 'Realizable alone: exact',
               'Exact conflicts with', 'In how many standard conflicts'],
          rows, [18, 22, 14, 11, 11, 50, 40, 50, 28, 12, 12, 18, 13], colors)
    for row in ws.iter_rows(min_row=2):
        for c in (row[9], row[10]):
            c.alignment = CENTER
            if c.value:
                c.fill = fill(GREEN if c.value == 'yes' else RED)
        for c in (row[3], row[4], row[12]):
            c.alignment = CENTER

    # Pairs: one grid per spec, conflicts of size 1 (diagonal) and 2
    ws = wb.create_sheet('Pairs')
    ws.append(['Conflicts of size 1 and 2 at a glance. E = exact, S = standard. Diagonal: the requirement alone. '
               'Larger conflicts are only in the Conflicts tab.'])
    ws['A1'].font = Font(italic=True)
    for r in results:
        ids = [q['id'] for q in r['reqs']]
        pairs = {}
        for s in r['sets']:
            if len(s['reqs']) <= 2:
                a, b = (s['reqs'] * 2)[:2]
                for k in ((a, b), (b, a)):
                    pairs.setdefault(k, set()).add('E' if s['notion'] == 'exact' else 'S')
        ws.append([])
        ws.append([f"{r['case']}: {r['variant']}"])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
        ws.append([''] + ids)
        top = ws.max_row
        for c in ws[top][1:]:
            c.font, c.fill, c.alignment, c.border = Font(bold=True, color='FFFFFF'), HEAD, CENTER, BOX
        for a in ids:
            ws.append([a] + ['+'.join(sorted(pairs.get((a, b), ()), reverse=True)) for b in ids])
            row = ws[ws.max_row]
            row[0].font, row[0].fill, row[0].border = Font(bold=True, color='FFFFFF'), HEAD, BOX
            for b, c in zip(ids, row[1:]):
                c.alignment, c.border = CENTER, BOX
                if a == b and not c.value:
                    c.fill = fill(GREY)
                elif c.value:
                    c.fill = fill(RED if 'E' in c.value and 'S' in c.value else ORANGE if 'E' in c.value else BLUE)
    ws.column_dimensions['A'].width = 12
    for i in range(2, 20):
        ws.column_dimensions[get_column_letter(i)].width = 10

    # How to read
    ws = wb.create_sheet('How to read')
    notes = [
        ('Tabs', ''),
        ('Overview', 'One row per spec. For each check: are all requirements realizable together, is each one '
                     'realizable on its own, and how many minimal conflicts there are. Green = yes / 0, red = no.'),
        ('Conflicts', 'One row per minimal conflict (orange = exact, grey = standard), with the text of the '
                      'requirements involved and, for exact conflicts, the situation that triggers it.'),
        ('Requirements', 'One row per requirement (and per domain property, in blue): its text, formula, what it '
                         'constrains, and which conflicts it takes part in.'),
        ('Pairs', 'A grid per spec showing conflicts of size 1 and 2.'),
        ('', ''),
        ('Terms', ''),
        ('Actor / environment', 'The actor sets the outputs (the variables in cstr); the environment sets the '
                                'inputs. At each step the actor commits its outputs before it sees that step\'s inputs.'),
        ('Standard check', 'Is there a controller that satisfies the requirements for every input (a safety game)?'),
        ('Exact check', 'Is every output the requirements allow for some input allowed for every input? A '
                        'controller may not restrict itself more than the requirements do.'),
        ('Minimal conflict', 'A set of requirements that is not realizable together, while every proper subset is.'),
        ('Conflict-inducing condition', 'For exact conflicts: an output the requirements allow, and an input that '
                                         'then makes them impossible to satisfy.'),
        ('Actor state/outputs, Environment input', 'The same condition, shortened: only the true member of each '
                                                   'one-hot group is shown (e.g. the current mode).'),
        ('', ''),
        ('Adding results', 'Add the spec to SPECS in scripts/results/collect.py and follow scripts/results/README.md.'),
    ]
    for k, v in notes:
        ws.append([k, v])
        c = ws.cell(ws.max_row, 1)
        c.font = Font(bold=True, size=12 if not v else 11)
        ws.cell(ws.max_row, 2).alignment = WRAP
    ws.column_dimensions['A'].width = 32
    ws.column_dimensions['B'].width = 100

    for ws, color in zip(wb.worksheets, ('3C4A5C', 'E69138', '6D9EEB', '93C47D', '999999')):
        ws.sheet_properties.tabColor = color
    wb.save(dst)


if __name__ == '__main__':
    main(*(sys.argv[1:3] if len(sys.argv) > 2 else ('results.json', 'results.xlsx')))
