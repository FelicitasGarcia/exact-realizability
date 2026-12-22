# Results sheet

Builds the results workbook (Overview, Conflicts, Requirements, Pairs, How to read) for every spec listed in
`SPECS` in `collect.py`.

```bash
conda activate exactreal
python scripts/results/collect.py results.json        # runs exactreal check on every spec in SPECS
python scripts/results/build_sheet.py results.json results.xlsx
```

`build_sheet.py` needs `openpyxl`, which the `exactreal` environment does not include: install it there
(`pip install openpyxl`) or run that step with any Python that has it. Upload `results.xlsx` to Google Drive,
which converts it to a Google Sheet with the same tabs and formatting.

To add a case study, add an entry to `SPECS` (case study, variant, source, spec file). For a spec whose requirements
split into independent groups (no shared outputs) and is slow to check whole, give `groups`.
