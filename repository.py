"""Data access layer: all SQL lives here, apart from schema and benchmark."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
FIELDS = {'patients': ('code', 'name', 'dob', 'contact', 'registered'), 'professionals': ('code', 'name', 'role', 'specialism'), 'services': ('name', 'duration'), 'appointments': ('patient_id', 'professional_id', 'service_id', 'starts', 'ends', 'status'), 'appointment_records': ('appointment_id', 'outcome', 'notes', 'follow_up')}

class Repository:

    def __init__(self, path):
        self.path = path

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            if write:
                db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self):
        with self.connection() as db:
            db.executescript(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))

    def rows(self, table):
        FIELDS[table]
        with self.connection() as db:
            return [dict(r) for r in db.execute(f'SELECT * FROM {table} ORDER BY id')]

    def get(self, table, id):
        FIELDS[table]
        with self.connection() as db:
            row = db.execute(f'SELECT * FROM {table} WHERE id=?', (id,)).fetchone()
            return dict(row) if row else None

    def write(self, table, values=None, id=None, delete=False):
        fields = FIELDS[table]
        with self.connection(True) as db:
            if delete:
                cur = db.execute(f'DELETE FROM {table} WHERE id=?', (id,))
            elif id is None:
                return db.execute(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join(('?' for _ in fields))})", tuple((values[k] for k in fields))).lastrowid
            else:
                cur = db.execute(f'UPDATE {table} SET ' + ','.join((k + '=?' for k in fields)) + ' WHERE id=?', tuple((values[k] for k in fields)) + (id,))
            if cur.rowcount != 1:
                raise ValueError('Record not found')
            return id

    def user(self, username):
        with self.connection() as db:
            r = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
            return dict(r) if r else None

    def add_user(self, username, salt, digest, role, first=False):
        with self.connection(True) as db:
            if first and db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                raise PermissionError('An account already exists')
            db.execute('INSERT INTO users(username,salt,password_hash,role) VALUES(?,?,?,?)', (username, salt, digest, role))

    def schedule(self, day):
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT a.id,a.starts,a.ends,p.code AS patient,h.name AS professional,s.name AS service,a.status FROM appointments a JOIN patients p ON p.id=a.patient_id JOIN professionals h ON h.id=a.professional_id JOIN services s ON s.id=a.service_id WHERE a.starts>=? AND a.starts<? ORDER BY a.starts', (day + 'T00:00', day + 'T24:00'))]

    def utilisation(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT h.name, COUNT(a.id) AS appointments, SUM(CASE WHEN a.status='completed' THEN 1 ELSE 0 END) AS completed, ROUND(AVG(CASE WHEN a.status<>'cancelled' THEN (julianday(a.ends)-julianday(a.starts))*1440 END),1) AS avg_minutes FROM professionals h LEFT JOIN appointments a ON h.id=a.professional_id GROUP BY h.id ORDER BY appointments DESC,h.name")]

    def repeat_patients(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT p.code,COUNT(*) AS visits,MIN(a.starts) AS first_visit,MAX(a.starts) AS last_visit FROM patients p JOIN appointments a ON a.patient_id=p.id WHERE a.status='completed' GROUP BY p.id HAVING COUNT(*)>=2 ORDER BY visits DESC,p.code")]

    def users(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute(
                'SELECT username, role FROM users ORDER BY username')]

    def overview(self):
        with self.connection() as db:
            counts = {table: db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                      for table in FIELDS}
            statuses = dict(db.execute('SELECT status, COUNT(*) FROM appointments GROUP BY status'))
        return counts, statuses
