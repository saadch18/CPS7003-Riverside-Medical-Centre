import sqlite3, tempfile, unittest
from pathlib import Path
from repository import Repository
from business import Clinic
from test_fixture import seed

class Tests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Repository(Path(self.tmp.name) / 'test.db')
        seed(self.r)
        self.c = Clinic(self.r)

    def tearDown(self):
        self.tmp.cleanup()

    def test_crud(self):
        v = dict(name='New service', duration=25)
        i = self.c.save('admin', 'services', v)
        self.assertEqual(self.r.get('services', i)['duration'], 25)
        v['duration'] = 30
        self.c.save('admin', 'services', v, i)
        self.assertEqual(self.r.get('services', i)['duration'], 30)
        self.c.delete('admin', 'services', i)
        self.assertIsNone(self.r.get('services', i))

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.save('admin', 'services', dict(name='Consultation', duration=20))

    def test_fk(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.save('admin', 'appointments', dict(patient_id=999, professional_id=1, service_id=1, starts='2026-11-30T09:00', status='booked'))

    def test_overlap(self):
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'overlap'):
            self.c.save('admin', 'appointments', dict(patient_id=2, professional_id=1, service_id=1, starts='2026-11-20T09:05', status='booked'))

    def test_patient_overlap(self):
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'overlap'):
            self.c.save('admin', 'appointments', dict(patient_id=1, professional_id=2, service_id=1, starts='2026-11-20T09:05', status='booked'))

    def test_boundary(self):
        self.assertIsInstance(self.c.save('admin', 'appointments', dict(patient_id=2, professional_id=1, service_id=1, starts='2026-11-20T09:20', status='booked')), int)

    def test_restrict_delete(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.delete('admin', 'patients', 1)

    def test_reader(self):
        with self.assertRaises(PermissionError):
            self.c.delete('reader', 'services', 1)
        with self.assertRaises(PermissionError):
            self.c.list('reader', 'patients')

    def test_bad_date(self):
        with self.assertRaises(ValueError):
            self.c.save('admin', 'patients', dict(code='BAD', name='Test', dob='2025-01-01', registered='2020-01-01', contact='x'))

    def test_bad_duration(self):
        with self.assertRaises(ValueError):
            self.c.save('admin', 'services', dict(name='Bad', duration=0))

    def test_auth(self):
        self.c.bootstrap('test', 'test-password-123')
        self.assertEqual(self.c.login('test', 'test-password-123'), 'admin')
        with self.assertRaises(PermissionError):
            self.c.login('test', 'wrong')

    def test_queries(self):
        self.assertEqual(len(self.r.schedule('2026-11-20')), 1)
        self.assertEqual(sum((x['appointments'] for x in self.r.utilisation())), 7)
        self.assertEqual(self.r.repeat_patients()[0]['visits'], 2)

    def test_injection(self):
        self.assertIsNone(self.r.user("' OR 1=1 --"))

    def test_record_unique(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.save('admin', 'appointment_records', dict(appointment_id=1, outcome='Duplicate', notes='test', follow_up=''))

    def test_record_status(self):
        v = self.r.get('appointments', 1)
        v['status'] = 'cancelled'
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.save('admin', 'appointments', v, 1)
if __name__ == '__main__':
    unittest.main()
