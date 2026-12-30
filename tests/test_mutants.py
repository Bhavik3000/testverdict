from testverdict.mutants import all_mutants, choose

SOURCE = '''\
RATE = 5


def fee(amount: int = 0) -> int:
    """Charge 5 above 100."""
    # é: columns are counted in bytes
    é = amount > 100 and not amount == 200
    return RATE if é else None
'''


def test_makes_valid_faults_and_leaves_documentation_alone():
    mutants = all_mutants(SOURCE)
    changes = [m.description for m in mutants]
    assert "line 7: amount > 100 -> ((amount) >= (100))" in changes
    assert "line 7: 100 -> (100 + 1)" in changes
    assert not [m for m in mutants if m.line == 5]
    for mutant in mutants:
        compile(mutant.source, "x", "exec")
        assert mutant.source != SOURCE
        assert '"""Charge 5 above 100."""' in mutant.source


def test_every_test_gets_mutants_on_its_own_lines():
    source = "\n".join(f"def f{n}():\n    return {n} + 1" for n in range(30))
    mutants = all_mutants(source)
    lines = {"test_wide": frozenset(range(1, 61)), "test_narrow": frozenset({60})}
    chosen = choose(mutants, lines, each=3, most=5)
    assert len(chosen) <= 5
    assert sum(m.line == 60 for m in chosen) == 3
    assert chosen == choose(mutants, lines, each=3, most=5)


def test_nothing_is_chosen_for_lines_no_test_runs():
    assert choose(all_mutants(SOURCE), {"test_a": frozenset()}) == []


def test_a_tight_limit_is_shared_between_tests():
    source = "\n".join(f"def f{n}():\n    return {n} + 1" for n in range(8))
    lines = {f"test_{n}": frozenset({2 * n + 2}) for n in range(8)}
    chosen = choose(all_mutants(source), lines, most=8)
    assert sorted(m.line for m in chosen) == [2, 4, 6, 8, 10, 12, 14, 16]
