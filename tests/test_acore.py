import pytest

from exactreal import load_spec, minimal_conflicts, spot_backend, to_toml
from exactreal.acore import convert_dir, load_acore, parse_acore

needs_spot = pytest.mark.skipif(spot_backend() is None, reason='Spot is not installed')


def test_parse_one_line_spec():
    d = parse_acore("-ins='h,m' -outs='p' -d='G((p && X(p)) -> X(X(! h)))' -g='G(h -> X(p))' -g='G(m -> X(! p))'")
    assert d == {'ins': ['h', 'm'], 'outs': ['p'], 'domain': ['G((p && X(p)) -> X(X(! h)))'],
                 'goals': ['G(h -> X(p))', 'G(m -> X(! p))']}


def test_parse_quirks():
    # RG2 writes -g'=..., the ICSE2018 arbiter quotes the whole flag, the genuine files use one flag per line
    assert parse_acore("-g'=G(a -> X b)' -ins='a' -outs='b'")['goals'] == ['G(a -> X b)']
    assert parse_acore("'-d=!r1' '-g=G(!g1)' -outs='g1'")['domain'] == ['!r1']
    assert parse_acore('-d=G (! h || ! m)\n-g=G(h -> X(p)) \n')['goals'] == ['G(h -> X(p))']


def test_no_outputs_rejected(tmp_path):
    f = tmp_path / 'spec'
    f.write_text("-ins='p,q' -g='G (q -> p)'")
    with pytest.raises(ValueError, match='no outputs'):
        load_acore(f)


@needs_spot
def test_liveness_rejected(tmp_path):
    f = tmp_path / 'spec'
    f.write_text("-ins='r' -outs='g' -g='G (r -> F g)'")
    with pytest.raises(ValueError, match='not safety'):
        load_acore(f)


@needs_spot
def test_minepump_conflict(tmp_path, root):
    spec = load_acore(root / 'specs' / 'acore' / 'original' / 'specification' / 'minepump' / 'spec')
    assert [(e.id, e.kind, e.cstr) for e in spec.entries] == [
        ('G1', 'requirement', ['p']), ('G2', 'requirement', ['p']), ('D1', 'domain', [])]
    out = tmp_path / 'minepump.toml'
    out.write_text(to_toml(spec))
    from exactreal import build_automata, goals_and_domain
    s = load_spec(out)
    goals, dom = goals_and_domain(s, build_automata(s, source='spot')[0])
    assert minimal_conflicts(goals, dom, 'exact') == [['G1', 'G2']]


@needs_spot
def test_convert_benchmark(tmp_path, root):
    written, skipped = convert_dir(root / 'specs' / 'acore' / 'original' / 'specification', tmp_path)
    assert sorted(written) == ['minepump', 'rrcs']
    assert len(skipped) == 23
