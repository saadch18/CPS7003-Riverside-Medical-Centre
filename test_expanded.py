import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from business import Clinic
from repository import Repository
from seed import seed


class ExpandedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.repo = Repository(Path(cls.temp.name) / 'large.sqlite')
        seed(cls.repo)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_counts_and_contacts(self):
        counts, statuses = self.repo.overview()
        self.assertTrue(all(n >= 100 for n in counts.values()))
        self.assertEqual(sum(statuses.values()), counts['appointments'])
        self.assertTrue(all(row['contact'].endswith('@example.com') for row in self.repo.rows('patients')))
        self.assertEqual(self.repo.users(), [])

    def test_integrity(self):
        with self.repo.connection() as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_reports(self):
        self.assertTrue(self.repo.schedule(date.today().isoformat()))
        self.assertEqual(len(self.repo.utilisation()), 100)
        self.assertTrue(self.repo.repeat_patients())

    def test_crud_workflow(self):
        c = Clinic(self.repo)
        p = c.save('admin', 'patients', dict(code='TEST-P', name='Test Patient', dob='1990-01-01', contact='test@example.com', registered=date.today().isoformat()))
        h = c.save('admin', 'professionals', dict(code='TEST-H', name='Test Clinician', role='GP', specialism='General practice'))
        s = c.save('admin', 'services', dict(name='Test service', duration=20))
        day = (date.today()+timedelta(days=2)).isoformat()
        a = c.save('admin', 'appointments', dict(patient_id=p, professional_id=h, service_id=s, starts=day+' 10:00', status='completed'))
        r = c.save('admin', 'appointment_records', dict(appointment_id=a, outcome='Test', notes='Synthetic', follow_up=''))
        for table, id, field, value in [('patients', p, 'name', 'Updated Patient'), ('professionals', h, 'name', 'Updated Clinician'), ('services', s, 'name', 'Updated Service'), ('appointment_records', r, 'outcome', 'Updated outcome')]:
            row = self.repo.get(table, id)
            row[field] = value
            c.save('admin', table, row, id)
            self.assertEqual(self.repo.get(table, id)[field], value)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'locked'):
            c.save('admin', 'appointments', dict(self.repo.get('appointments', a), starts=day+'T11:00'), a)
        with self.assertRaises(sqlite3.IntegrityError):
            c.delete('admin', 'patients', p)
        for table, id in [('appointment_records', r), ('appointments', a), ('services', s), ('professionals', h), ('patients', p)]:
            c.delete('admin', table, id)
            self.assertIsNone(self.repo.get(table, id))

    def test_validation(self):
        c = Clinic(self.repo)
        with self.assertRaisesRegex(ValueError, 'date and time'):
            c.save('admin', 'appointments', dict(patient_id=1, professional_id=1, service_id=1, starts='2027-01-01', status='booked'))
        with self.assertRaisesRegex(ValueError, 'email address'):
            c.save('admin', 'patients', dict(code='TEST', name='Test', dob='1990-01-01', contact='bad email', registered=date.today().isoformat()))
        appointment = next(row for row in self.repo.rows('appointments') if row['status']=='completed')
        with self.assertRaisesRegex(ValueError, 'before the appointment'):
            c.save('admin', 'appointment_records', dict(appointment_id=appointment['id'], outcome='Test', notes='Test', follow_up='2000-01-01'))
