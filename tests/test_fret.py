import json

import pytest

from exactreal import load_spec, to_toml
from exactreal.fret import load_fret

# A few requirements and variables in the shape FRET exports them (Export -> JSON, requirements and variables).
VARS = [
    {'variable_name': 'standby', 'component_name': 'FSM', 'idType': 'Input', 'dataType': 'boolean'},
    {'variable_name': 'good', 'component_name': 'FSM', 'idType': 'Input', 'dataType': 'boolean'},
    {'variable_name': 'state', 'component_name': 'FSM', 'idType': 'Input', 'dataType': 'double'},
    {'variable_name': 'STATE', 'component_name': 'FSM', 'idType': 'Output', 'dataType': 'double'},
    {'variable_name': 'pullup', 'component_name': 'FSM', 'idType': 'Output', 'dataType': 'boolean'},
    {'variable_name': 'ap_transition_state', 'component_name': 'FSM', 'idType': 'Internal', 'dataType': 'double', 'assignment': '0.0'},
    {'variable_name': 'ap_standby_state', 'component_name': 'FSM', 'idType': 'Internal', 'dataType': 'double', 'assignment': '3.0'},
]


def req(reqid, formula, text='', **extra):
    return {'reqid': reqid, 'project': 'FSM', 'fulltext': text,
            'semantics': {'component_name': 'FSM', 'ftInfAUExpanded': formula, **extra}}


def export(tmp_path, *reqs):
    f = tmp_path / 'fret.json'
    f.write_text(json.dumps({'requirements': list(reqs), 'variables': VARS}))
    return f


def test_enumerated_output_and_domain(tmp_path):
    spec = load_fret(export(
        tmp_path,
        req('R02', '(G ((standby & (state = ap_transition_state)) -> (STATE = ap_standby_state)))',
            'FSM shall always satisfy (standby & state = ap_transition_state) => STATE = ap_standby_state'),
        req('R08', '(G (((state = ap_standby_state) & (! standby)) -> (STATE = ap_transition_state)))')))
    r = spec.entries[0]
    assert r.ltl == 'G(((standby & state_ap_transition_state) -> STATE_ap_standby_state))'
    assert r.cstr == ['STATE_ap_standby_state', 'STATE_ap_transition_state']   # the whole variable
    assert r.fretish.startswith('FSM shall always satisfy')
    domains = {e.id: e for e in spec.of_kind('domain')}
    assert set(domains) == {'D_state', 'D_STATE'}
    assert 'state_ap_transition_state' in domains['D_state'].ltl


def test_single_constant_is_just_a_proposition(tmp_path):
    spec = load_fret(export(tmp_path, req('R', '(G (good -> (STATE = ap_standby_state)))')))
    assert spec.entries[0].ltl == 'G((good -> STATE_ap_standby_state))'
    assert spec.entries[0].cstr == ['STATE_ap_standby_state']
    assert not spec.of_kind('domain')


def test_boolean_output_and_negation(tmp_path):
    spec = load_fret(export(tmp_path, req('R01', '(G ((good & (! standby)) -> pullup))')))
    assert spec.entries[0].ltl == 'G(((good & !(standby)) -> pullup))'
    assert spec.entries[0].cstr == ['pullup']


def test_bounded_operators_are_expanded(tmp_path):
    spec = load_fret(export(tmp_path, req('R07', '(F[0,2] (good -> pullup))'), req('R08', '(G[0,1] (good -> pullup))')))
    assert spec.entries[0].ltl == '((good -> pullup) | X((good -> pullup)) | X(X((good -> pullup))))'
    assert spec.entries[1].ltl == '((good -> pullup) & X((good -> pullup)))'


def test_release_and_until(tmp_path):
    spec = load_fret(export(tmp_path, req('R09', '(G ((good U pullup) | (standby V pullup)))')))
    assert spec.entries[0].ltl == 'G(((good U pullup) | (standby R pullup)))'


@pytest.mark.parametrize('formula', ['(H good)', '(LAST V good)', '(G (good -> (STATE > 3)))'])
def test_unsupported_formulas_are_rejected(tmp_path, formula):
    with pytest.raises(ValueError):
        load_fret(export(tmp_path, req('R', formula)))


def test_requirement_without_output_is_rejected(tmp_path):
    with pytest.raises(ValueError, match='Output'):
        load_fret(export(tmp_path, req('R', '(G (good -> standby))')))


def test_not_a_fret_export(tmp_path):
    f = tmp_path / 'x.json'
    f.write_text('{"foo": 1}')
    with pytest.raises(ValueError, match='not a FRET export'):
        load_fret(f)


def test_load_spec_and_toml_round_trip(tmp_path):
    f = export(tmp_path, req('R01', '(G ((good & (! standby)) -> pullup))', 'FSM shall always satisfy "x"'))
    spec = load_spec(f)                                   # .json is read as a FRET export
    out = tmp_path / 'spec.toml'
    out.write_text(to_toml(spec))
    again = load_spec(out)
    assert [(e.id, e.ltl, e.cstr) for e in again.entries] == [(e.id, e.ltl, e.cstr) for e in spec.entries]


def test_delay_outputs_shifts_only_outputs(tmp_path):
    f = export(tmp_path,
               req('R02', '(G ((standby & (state = ap_transition_state)) -> (STATE = ap_standby_state)))'),
               req('R08', '(G (((state = ap_standby_state) & (! standby)) -> (STATE = ap_transition_state)))'),
               req('R01', '(G ((good & (! standby)) -> pullup))'))
    spec = load_fret(f, delay_outputs=True)
    ltl = {e.id: e.ltl for e in spec.entries}
    assert ltl['R02'] == 'G(((standby & state_ap_transition_state) -> X(STATE_ap_standby_state)))'
    assert ltl['R01'] == 'G(((good & !(standby)) -> X(pullup)))'
    assert 'X(' not in ltl['D_STATE'] and 'X(' not in ltl['D_state']       # the domain is unchanged
    assert 'responses one step later' in spec.name


def test_only_keeps_some_requirements(tmp_path):
    f = export(tmp_path, req('R01', '(G ((good & (! standby)) -> pullup))'), req('R02', '(G (good -> pullup))'))
    assert [e.id for e in load_fret(f, only=['R02']).entries] == ['R02']
    with pytest.raises(ValueError, match='no such requirement'):
        load_fret(f, only=['R99'])
