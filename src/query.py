"""Aggregate counts with small-group suppression and an overlap guard."""
import json
import threading
from pathlib import Path

import duckdb

MINIMUM = 10
# One message for every refusal, so the reason does not leak anything extra.
REFUSED = "refused: this query could reveal a group of fewer than 10 patients"


class QueryService:
    def __init__(self, db_path, history_path):
        self.db_path = str(db_path)
        self.history_path = Path(history_path)
        self.lock = threading.Lock()
        with duckdb.connect(self.db_path, read_only=True) as con:
            self.everyone = {r[0] for r in con.execute("SELECT Id FROM patients").fetchall()}
        saved = []
        if self.history_path.exists():
            saved = json.loads(self.history_path.read_text())
        self.history = [set(group) for group in saved]

    def matching(self, diagnosis=None, drug=None, lab=None, above=None):
        """IDs of patients who satisfy every filter. Used internally only."""
        groups = [self.everyone]
        with duckdb.connect(self.db_path, read_only=True) as con:
            def ids(sql, values):
                return {r[0] for r in con.execute(sql, values).fetchall()}

            if diagnosis:
                groups.append(ids(
                    "SELECT PATIENT FROM conditions WHERE CODE = ?", [diagnosis]))
            if drug:
                groups.append(ids(
                    "SELECT PATIENT FROM medications WHERE contains(generic_name, ?)",
                    [drug.strip().lower()]))
            if lab:
                sql = "SELECT PATIENT FROM observations WHERE CODE = ?"
                values = [lab]
                if above is not None:
                    sql += " AND TYPE = 'numeric' AND TRY_CAST(VALUE AS DOUBLE) > ?"
                    values.append(above)
                groups.append(ids(sql, values))
        return set.intersection(*groups)

    def is_safe(self, group):
        if len(group) < MINIMUM:
            return False
        # Compare with everyone and with every group already answered.
        for earlier in [self.everyone, *self.history]:
            for difference in (group - earlier, earlier - group):
                if 0 < len(difference) < MINIMUM:
                    return False
        return True

    def count(self, **filters):
        group = self.matching(**filters)
        with self.lock:
            if not self.is_safe(group):
                return {"count": None, "message": REFUSED}
            if group not in self.history:
                self.history.append(group)
                self.history_path.write_text(
                    json.dumps([sorted(g) for g in self.history]))
        return {"count": len(group), "message": "ok"}
