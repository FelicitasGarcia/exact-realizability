# ACoRe benchmark (used by "Unavoidable Boundary Conditions")

`original/` is the ACoRe goal-conflict benchmark (Carvalho et al., *ACoRe: Automated goal-conflict resolution*,
FASE 2023), downloaded on 2026-12-11 from the "Specifications and Boundary Conditions" Google Drive folder linked
at https://sites.google.com/view/acore-goal-conflict-resolution/. It is the benchmark of Table I of the UBC paper.

- `original/specification/<case>/spec`: the spec (`-ins`, `-outs`, `-d` domain, `-g` goals).
- `original/specification/<case>/genuine/*`: ACoRe's repaired versions (no `-ins`/`-outs`).
- `original/BCs/<case>/BCs`: the boundary conditions ACoRe found, one per line.

Note from the UBC paper: the `achievepattern` spec here is a copy of `simple_arbiter_v2`; the paper uses the spec
in the `atm` folder as achievepattern and drops atm.

## Converted specs

```bash
exactreal acore specs/acore/original/specification --out specs/acore   # regenerate
exactreal check specs/acore/minepump.toml
```

Only specs whose formulas are all syntactic safety and that declare outputs are converted. Every goal gets all the
outputs as `cstr`, the fixed input/output partition of ACoRe.

A spec counts as **safety** only if every goal and domain formula is a syntactic safety formula (checked with
Spot). If any formula is liveness, the spec is listed as **liveness**. S/L counts how many formulas are safety or
liveness.

| Spec | Description | Goals | Domain | Class |
|---|---|---|---|---|
| RG2 | Request/grant: every request is eventually granted, no grant right after a cancel or a grant | 1S 1L | – | Liveness |
| arbiter | Two-client arbiter: every request eventually granted, no grants while `a` is off | 1S 2L | – | Liveness |
| detector | `g` holds infinitely often iff both requests do, and never again once both requests hold together | 1S 1L | – | Liveness |
| ltl2dba27 | LTL→DBA benchmark: `acc` infinitely often iff eventually always `!p` | 1L | – | Liveness |
| **minepump** | Pump on after high water (`h`), off after methane (`m`) | 2S | 1S | **Safety**, converted (`minepump.toml`) |
| prioritizedArbiter | Arbiter with a master client that has priority over clients 0 and 1 | 4S 2L | 1L | Liveness |
| simple_arbiter_v1 | Two-client arbiter, both granted at once one step after `r_0` then `r_1` | 2S 2L | – | Liveness |
| simple_arbiter_v2 | Like v1, but both are granted *eventually* | 1S 3L | – | Liveness |
| achievepattern | Copy of simple_arbiter_v2 (the paper uses the atm folder's spec instead) | 1S 3L | – | Liveness |
| atm | ATM, abstract variables `p, q, r, s` | 1S 1L | 1S | Liveness, *no outputs* |
| elevator | Every call eventually opens the door, and the door opens only at a floor | 1L | 1S | Liveness |
| lily01 | Lily benchmark: a grant lasts 3 steps after a request, no grant after a cancel until `go` | 2S 1L | – | Liveness |
| lily02 | Like lily01, but the grant comes within 3 steps | 2S 1L | – | Liveness |
| lily11 | Lily benchmark: a single goal that negates two response properties | 1L | – | Liveness |
| lily15 | Two-client mutual-exclusion arbiter | 3S 2L | – | Liveness |
| lily16 | Three-client mutual-exclusion arbiter | 6S 3L | – | Liveness |
| ltl2dba_R_2 | LTL→DBA benchmark (R family, n=2) | 1L | – | Liveness |
| ltl2dba_theta_2 | LTL→DBA benchmark (θ family, n=2) | 1L | – | Liveness |
| retractionPattern1 | Retraction pattern: `p` leads to `q`, and `q` implies `p` | 1S 1L | – | Liveness, *no outputs* |
| retractionPattern2 | Retraction pattern with weak-until: `p → (q W s)` and `q → r` | 2S | – | **Safety**, *no outputs* (skipped) |
| round-robin | Round-robin arbiter, with fairness assumptions on the environment | 1S 2L | 4S 2L | Liveness |
| **rrcs** | Rail-road crossing: no car on the crossing while a train is on it, no `go` when a train approaches | 2S | 2S | **Safety**, converted (`rrcs.toml`) |
| simple_arbiter_ICSE2018_realizable | Two-client arbiter in GR(1) style, realizable | 5S 2L | 4S 2L | Liveness |
| tcp | TCP: no ack between send and delivery, no send between delivery and ack (uses `U`) | 2L | – | Liveness |
| telephone | Telephone feature interaction: call forwarding vs. call waiting (uses `U`) | 2L | 3S | Liveness, *no outputs* |

Totals: 3 safety specs (minepump, rrcs, retractionPattern2) and 22 liveness specs. Of the 22, 18 have at least one
safety goal.
