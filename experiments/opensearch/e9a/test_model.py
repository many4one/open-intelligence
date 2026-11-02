import tempfile
import unittest
from pathlib import Path
from model import Problem


def span(sid, rel=2, table=None, fact=None):
    return {'span_id': sid, 'relevance': rel, 'doc_id': 'doc', 'table_id': table, 'fact_id': fact or sid}


class CoverageContracts(unittest.TestCase):
    def solve(self, ids, spans, matches, groups=(), budget=20, conflicts=(), kind='r2', targets=()):
        p = Problem(ids, spans, matches, groups, conflicts, budget)
        for sid in targets:
            p.model.Add(p.h[sid] == 1)
        with tempfile.TemporaryDirectory() as d:
            result = p.solve(kind, Path(d) / 'model')
        return result

    def test_alternative_passages_and_multimap(self):
        r = self.solve(['a', 'b'], [span('s'), span('t')], {'s': ['a', 'b'], 't': ['a']}, budget=1)
        self.assertEqual((r['status'], r['value'], r['selected_ids']), ('OPTIMAL', 2, ['a']))

    def test_table_unit_is_or_full_table_is_and(self):
        ss = [span('s', table='T'), span('t', rel=1, table='T')]
        mm = {'s': ['a'], 't': ['b']}
        self.assertEqual(self.solve(['a', 'b'], ss, mm, budget=1)['value'], 1)
        self.assertEqual(self.solve(['a', 'b'], ss, mm, budget=1, kind='tables')['value'], 0)
        self.assertEqual(self.solve(['a', 'b'], ss, mm, budget=2, kind='tables')['value'], 1)

    def test_shared_cell_no_double_counting(self):
        ss = [span('s', table='T', fact='F'), span('t', table='T', fact='F')]
        mm = {'s': ['a'], 't': ['a']}
        self.assertEqual(self.solve(['a'], ss, mm)['value'], 1)
        self.assertEqual(self.solve(['a'], ss, mm, groups=[['F', 'alternative']], kind='groups')['value'], 1)
        self.assertEqual(self.solve(['a'], ss, mm, kind='tables')['value'], 1)

    def test_group_alternatives_and_multiple_assignments(self):
        ss = [span('s', fact='F'), span('t', fact='G')]
        r = self.solve(['a'], ss, {'s': ['a'], 't': []}, groups=[['F', 'G'], ['F']], kind='groups')
        self.assertEqual(r['value'], 2)

    def test_budget_conflict_has_proof(self):
        r = self.solve(['a', 'b'], [span('s'), span('t')], {'s': ['a'], 't': ['b']}, budget=1)
        self.assertEqual((r['value'], r['bound'], r['absolute_gap']), (1, 1, 0))

    def test_pair_exclusion(self):
        r = self.solve(['a', 'b'], [span('s'), span('t')], {'s': ['a'], 't': ['b']}, conflicts=[('a', 'b')])
        self.assertEqual(r['value'], 1)
        r = self.solve(['a', 'b'], [span('s'), span('t')], {'s': ['a'], 't': ['b']}, conflicts=[('a', 'b')], targets=['s', 't'])
        self.assertEqual(r['status'], 'INFEASIBLE')

    def test_unavailable_span(self):
        r = self.solve(['a'], [span('s')], {'s': []})
        self.assertEqual((r['status'], r['value']), ('OPTIMAL', 0))

    def test_mixed_relevance_cell_preserves_e8a_aggregation(self):
        ss = [span('s', table='T'), span('t', rel=0, table='T')]
        self.assertEqual(self.solve(['a'], ss, {'s': [], 't': ['a']})['value'], 1)


if __name__ == '__main__':
    unittest.main()
