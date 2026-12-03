"""Isolated synthetic benchmark; does not alter the application database."""
import sqlite3, time, statistics, json
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

def benchmark():
    with TemporaryDirectory() as tmp:
        with closing(sqlite3.connect(Path(tmp) / 'bench.db')) as db, db:
            db.execute('CREATE TABLE appointments(id INTEGER PRIMARY KEY,professional_id INTEGER,starts TEXT)')
            base = datetime(2026, 1, 1)
            db.executemany('INSERT INTO appointments(professional_id,starts) VALUES(?,?)', ((i % 100 + 1, (base + timedelta(minutes=i * 10)).isoformat(timespec='minutes')) for i in range(100000)))
            sql = 'SELECT id,starts FROM appointments WHERE professional_id=? AND starts>=? AND starts<? ORDER BY starts'
            args = (17, '2026-01-10', '2026-01-20')

            def run():
                plan = [r[3] for r in db.execute('EXPLAIN QUERY PLAN ' + sql, args)]
                expected = db.execute(sql, args).fetchall()
                samples = []
                for _ in range(50):
                    t = time.perf_counter_ns()
                    result = db.execute(sql, args).fetchall()
                    samples.append((time.perf_counter_ns() - t) / 1000000.0)
                    assert result == expected
                return ({'plan': plan, 'median_ms': round(statistics.median(samples), 4), 'rows': len(expected)}, expected)
            before, a = run()
            db.execute('CREATE INDEX idx_appt_prof_start ON appointments(professional_id,starts)')
            after, b = run()
            assert a == b
            return {'sqlite': sqlite3.sqlite_version, 'rows_in_table': 100000, 'repetitions': 50, 'before': before, 'after': after, 'identical_results': a == b}
if __name__ == '__main__':
    print(json.dumps(benchmark(), indent=2))
