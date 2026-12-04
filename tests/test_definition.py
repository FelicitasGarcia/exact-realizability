from exactreal import check_hoa

# G(O <-> i): the output must copy the input of the same step. The actor commits O before it sees i,
# so it can neither satisfy the goal nor be input-enabled.
COPY = '''HOA: v1
States: 1
Start: 0
AP: 2 "i" "O"
Acceptance: 0 t
controllable-AP: 1
--BODY--
State: 0
[0&1 | !0&!1] 0
--END--'''

# G O | G(i & !O): realizable (always output O), but not exactly: at the start, the output !O is
# allowed for input i but not for !i.
EITHER = '''HOA: v1
States: 3
Start: 0
AP: 2 "i" "O"
Acceptance: 0 t
controllable-AP: 1
--BODY--
State: 0
[1] 1
[0&!1] 2
State: 1
[1] 1
State: 2
[0&!1] 2
--END--'''


def test_copy_is_not_realizable():
    r = check_hoa(COPY)
    assert not r.standard and not r.exact
    assert 'at the initial step' in r.witness
    assert 'output {!O}' in r.witness and 'env {i}' in r.witness


def test_realizable_but_not_exact():
    r = check_hoa(EITHER)
    assert r.standard and not r.exact
    assert 'at the initial step' in r.witness and 'env {!i}' in r.witness
