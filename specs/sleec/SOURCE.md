# SLEEC case studies

The case studies of Feng et al., "Analyzing and Debugging Normative Requirements via Satisfiability
Checking", ICSE 2024 (arXiv:2401.05673). DAISY has its own `daisy/SOURCE.md`.

## Rules

Every `.sleec` file is copied unchanged from https://github.com/NickF0211/LEGOS-SLEEC
(commit 8e8c602b387e43f6611d69d45e0fcbd6013b2623, 2024-04-07), the same commit as DAISY.
The upstream repository has no LICENSE file.

| folder        | original (upstream path)               | corrected (upstream path)                        |
|---------------|----------------------------------------|--------------------------------------------------|
| `almi`        | `ALMI/ALMI.sleec`                      | `ALMI/ALMI-Corrected.sleec`                      |
| `aspen`       | `ASPEN/aspen.sleec`                    | `ASPEN/aspen-corrected.sleec`                    |
| `autocar`     | `Autocar/Autocar.sleec`                | `Autocar/Autocar-corrected.sleec`                |
| `bsn`         | `BSN/BSN.sleec`                        | `BSN/BSN-corrected.sleec`                        |
| `csi`         | `CSI/CSI.sleec`                        | `CSI/CSI-corrected.sleec`                        |
| `dpa`         | `gdpr/DPA.sleec`                       | `gdpr/DPA-corrected.sleec`                       |
| `dressassist` | `dressingAssist/DRESSASSIST.sleec`     | `dressingAssist/DRESSASSIST-corrected.sleec`     |
| `safescade`   | `safescade/safescade.sleec`            | `safescade/safescade-corrected.sleec`            |

## Specs

`<folder>_delayed.toml` is generated from the original rules (and `safescade-corrected_delayed.toml`
from the corrected SafeSCAD rules) with

    python3 scripts/sleec/sleec_batch.py specs/sleec/almi/ALMI.sleec specs/sleec/almi/almi_delayed.toml --name "ALMI (delayed)"

The formulas are identical to the ones in `sleec_specs.zip` (made with the same converter).
`scripts/sleec/sleec2toml.py` is the converter that produced the DAISY specs; it reproduces both
`daisy/daisy_delayed.toml` and `daisy/daisy_same_step.toml`.

What the translation does:

- "when E [and C] then R" becomes `G((E & C) -> X R)`: the response one step after the trigger.
  `unless` adds a negated condition, and a `then` after `unless` adds the alternative response.
- Events are outputs and measures are inputs: a rule's `cstr` lists its trigger event and its
  response events, never its `{measures}`.
- Every name gets a `p_` prefix (not in the DAISY specs).
- Numeric and scale measures (`{x} > k`) become thresholds: `p_x_b<k>` means x is at least the k-th
  cut, and a larger cut implies the smaller ones. So the environment cannot pick impossible
  combinations such as "x > 5 and x < 3".
- Rules that are not translated, listed at the top of each spec:
  rules with `within` or `eventually` (timed), and rules with both `otherwise` and `unless`.

| spec          | rules translated | left out                              |
|---------------|------------------|---------------------------------------|
| ALMI          | 31 of 33         | R1, R21 (timed)                       |
| ASPEN         | 22 of 23         | R12 (timed)                           |
| Autocar       | 25 of 27         | R5 (otherwise+unless), R26 (timed)    |
| BSN           | 27 of 29         | Rule13 (otherwise+unless), Rule15 (timed) |
| CSI           | 20 of 20         |                                       |
| DPA           | 22 of 22         |                                       |
| DressAssist   | 30 of 31         | Rule15 (timed)                        |
| SafeSCAD      | 27 of 28         | R9_1 (timed)                          |
| SafeSCAD corr.| 27 of 27         |                                       |

Two rule names repeat in the sources; the second gets `_dup2` (`Rule20_1_dup2` in DressAssist,
`R7_1_dup2` in SafeSCAD corrected).
