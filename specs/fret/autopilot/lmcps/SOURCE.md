# Autopilot (Lockheed Martin FSM challenge, FRET formalization)

### Comentario de Feli
Los requisitos originales usan dos variables para el estado del autopiloto, heredadas de la interfaz del bloque
Simulink: `state` es el estado del paso i (el valor anterior, que vuelve por un Unit Delay) y `STATE` es el que el
bloque calcula para el paso i+1. En este contexto tiene más sentido tratarlas como una sola variable controlada por
el actor, como en la traducción de Emmanuel (`../autopilot_emmanuel.toml`). Para no reescribir las fórmulas de
FRET, mantenemos los dos nombres y las igualamos con la entrada de dominio `D_link`.

`LM_requirements.json` is copied unchanged from https://github.com/NASA-SW-VnV/fret
(commit cf0f913cc15c41705e803593297e89cd6056b839, 2026-04-08), file `caseStudies/LMCPS/LM_requirements.json`.
It is the FRET formalization of the Ten Lockheed Martin Cyber-Physical Challenges from:

Mavridou, Bourbouh, Giannakopoulou, Pressburger, Hejase, Garoche, Schumann. *The Ten Lockheed Martin
Cyber-Physical Challenges: Formalized, Analyzed, and Explained.* RE 2020.

The original requirements text and Simulink model are in https://github.com/hbourbouh/lm_challenges
(`FRET_CoCoSim/1_fsm/1_fsm_reqs.docx`, `fsm_12B.mdl`).

Generated specs (component `FSM_Autopilot`):

    exactreal fret LM_requirements.json --only FSM-002,FSM-003,FSM-004,FSM-005,FSM-006,FSM-007,FSM-008v1,FSM-009 \
        --delay-outputs --out autopilot_lmcps.toml
    exactreal fret LM_requirements.json --only FSM-002,FSM-003v2,FSM-004v2,FSM-005,FSM-006,FSM-007v2,FSM-008v2,FSM-009 \
        --delay-outputs --out autopilot_lmcps_fix.toml

`autopilot_lmcps.toml` has the requirements as in the LM text (FSM-008v1 is the original FSM-008);
`autopilot_lmcps_fix.toml` has the authors' corrected versions (v2).

After generating, one domain entry, `D_link`, was appended by hand to both specs:
`G(state_ap_x <-> STATE_ap_x)` for every mode. The LM requirements document defines the Autopilot input `state` as
"Autopilot State variable, Indication of prior value", and `fsm_12B.mdl` feeds `STATE` back to `state` through a
Unit Delay. With `--delay-outputs` the `STATE` propositions are the output one step late, so the two are equal at
every step. Without `D_link` the environment could set the current state freely.
