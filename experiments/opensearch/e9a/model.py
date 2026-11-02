"""Post-hoc binary coverage model. No retrieval or product imports."""
from pathlib import Path
from ortools.sat.python import cp_model

OBJECTIVES = ('r2', 'groups', 'r1', 'tables')


def definitions(spans, groups):
    units = {}
    for s in spans:
        if s['relevance'] is not None:
            key = ('table', s['doc_id'], s['table_id']) if s.get('table_id') else ('span', s['span_id'])
            units.setdefault(key, []).append(s)
    positive = [s for s in spans if (s['relevance'] or 0) >= 1]
    tables = {}
    for s in positive:
        if s.get('table_id'):
            tables.setdefault((s['doc_id'], s['table_id']), []).append(s['span_id'])
    result = {name: [] for name in OBJECTIVES}
    for key, rows in units.items():
        rel = max(s['relevance'] for s in rows)
        item = {'id': list(key), 'spans': [s['span_id'] for s in rows]}
        if rel == 2:
            result['r2'].append(item)
        if rel >= 1:
            result['r1'].append(item)
    for i, alternatives in enumerate(groups):
        result['groups'].append({'id': i, 'alternatives': alternatives,
            'spans': [s['span_id'] for s in positive if s['fact_id'] in alternatives]})
    result['tables'] = [{'id': list(key), 'spans': ids} for key, ids in tables.items()]
    return result


class Problem:
    def __init__(self, ids, spans, matches, groups, conflicts=(), budget=None):
        self.ids = sorted(ids)
        self.model = cp_model.CpModel()
        self.x = {cid: self.model.NewBoolVar('x_' + str(i)) for i, cid in enumerate(self.ids)}
        if budget is not None:
            self.model.Add(sum(self.x.values()) <= budget)
        for left, right in conflicts:
            self.model.Add(self.x[left] + self.x[right] <= 1)
        self.h = {}
        for i, s in enumerate(spans):
            sid = s['span_id']
            h = self.h[sid] = self.model.NewBoolVar('h_' + str(i))
            self.model.AddMaxEquality(h, [self.x[c] for c in sorted(matches[sid]) if c in self.x] or [0])
        self.defs = definitions(spans, groups)
        self.vars = {}
        for kind, items in self.defs.items():
            self.vars[kind] = []
            for i, item in enumerate(items):
                y = self.model.NewBoolVar(kind + '_' + str(i))
                hs = [self.h[s] for s in item['spans']]
                if kind == 'tables':
                    self.model.AddMinEquality(y, hs or [0])
                else:
                    self.model.AddMaxEquality(y, hs or [0])
                self.vars[kind].append(y)

    def expression(self, kind):
        return sum(self.x.values()) if kind == 'passages' else sum(self.vars[kind])

    def solve(self, kind, path, minimize=False):
        expr = self.expression(kind)
        if minimize:
            self.model.Minimize(expr)
        else:
            self.model.Maximize(expr)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.model.ExportToFile(str(path.with_suffix('.pbtxt')))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 0
        solver.parameters.max_time_in_seconds = 180
        status = solver.Solve(self.model)
        feasible = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        value = round(solver.ObjectiveValue()) if feasible else None
        bound = (solver.BestObjectiveBound() if feasible else
                 (0 if minimize else (len(self.ids) if kind == 'passages' else len(self.vars[kind]))))
        if status == cp_model.INFEASIBLE:
            bound = None
        gap = abs(value - bound) if value is not None else None
        selected = [c for c in self.ids if solver.Value(self.x[c])] if feasible else []
        result = {'objective': kind, 'direction': 'min' if minimize else 'max',
            'status': solver.StatusName(status), 'proven_optimal': status == cp_model.OPTIMAL,
            'value': value, 'bound': bound, 'bound_source': 'solver' if feasible else 'universal_cardinality_or_zero', 'absolute_gap': gap,
            'relative_gap': gap / max(1, abs(value)) if gap is not None else None,
            'selected_ids': selected, 'wall_seconds': solver.WallTime(),
            'branches': solver.NumBranches(), 'conflicts': solver.NumConflicts(),
            'response_stats': solver.ResponseStats(), 'model_file': str(path.with_suffix('.pbtxt'))}
        if status == cp_model.OPTIMAL:
            assert value == round(bound)
        return result
