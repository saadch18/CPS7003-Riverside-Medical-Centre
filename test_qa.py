import csv
import os
import shutil
import sqlite3
import tempfile
import tkinter as tk
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from app import RiversideApp, PAGES
from business import Clinic
from repository import Repository
from test_fixture import seed
from seed import seed as seed_expanded


class IntegrityQA(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Repository(Path(self.temp.name) / 'qa.sqlite')
        seed(self.repo)
        self.clinic = Clinic(self.repo)

    def tearDown(self):
        self.temp.cleanup()

    def test_recorded_appointment_cannot_move(self):
        original = self.repo.get('appointments', 1)
        for field, value in [('patient_id', 2), ('professional_id', 2), ('service_id', 2), ('starts', '2026-12-15T09:00')]:
            with self.subTest(field=field), self.assertRaisesRegex(sqlite3.IntegrityError, 'locked'):
                self.clinic.save('admin', 'appointments', dict(original, **{field: value}), 1)
        self.assertEqual(self.repo.get('appointments', 1), original)

    def test_outcome_cannot_be_reassigned(self):
        original = self.repo.get('appointment_records', 1)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'locked'):
            self.clinic.save('admin', 'appointment_records', dict(original, appointment_id=2), 1)
        self.assertEqual(self.repo.get('appointment_records', 1), original)

    def test_followup_trigger(self):
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'Follow-up before'):
            self.repo.write('appointment_records', dict(appointment_id=2, outcome='Review', notes='Test', follow_up='2000-01-01'))

    def test_duration_is_preserved(self):
        a = self.repo.get('appointments', 2)
        self.clinic.save('admin', 'services', dict(name='Consultation', duration=45), 1)
        self.clinic.save('admin', 'appointments', dict(a, status='cancelled'), 2)
        self.assertEqual(self.repo.get('appointments', 2)['ends'], a['ends'])
        i = self.clinic.save('admin', 'appointments', dict(patient_id=2, professional_id=2, service_id=1, starts='2027-01-10T09:00', status='booked'))
        self.assertEqual(self.repo.get('appointments', i)['ends'], '2027-01-10T09:45')

    def test_unrecorded_appointment_can_reschedule(self):
        a = self.repo.get('appointments', 2)
        self.clinic.save('admin', 'appointments', dict(a, starts='2027-01-10T11:15', service_id=2), 2)
        self.assertEqual(self.repo.get('appointments', 2)['ends'], '2027-01-10T11:30')

    def test_contact_validation(self):
        a = self.repo.get('patients', 2)
        for contact in ('-------', '()()()()', '123----', 'x@.com', 'x@domain..com'):
            with self.subTest(contact=contact), self.assertRaisesRegex(ValueError, 'email address'):
                self.clinic.save('admin', 'patients', dict(a, contact=contact), 2)
        self.clinic.save('admin', 'patients', dict(a, contact='+44 20 7946 0958'), 2)
        self.assertEqual(self.repo.get('patients', 2)['contact'], '+44 20 7946 0958')

    def test_date_overflow(self):
        with self.assertRaisesRegex(ValueError, 'supported date range'):
            self.clinic.save('admin', 'appointments', dict(patient_id=1, professional_id=1, service_id=1, starts='9999-12-31T23:59', status='booked'))

    def test_concurrent_booking(self):
        barrier = Barrier(2)
        def book(patient):
            barrier.wait()
            try:
                self.clinic.save('admin', 'appointments', dict(patient_id=patient, professional_id=1, service_id=1, starts='2027-02-01T09:00', status='booked'))
                return 'saved'
            except sqlite3.IntegrityError:
                return 'rejected'
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(book, (1, 2))), ['saved', 'rejected'])
        self.assertEqual(len(self.repo.schedule('2027-02-01')), 1)

    def test_concurrent_first_account(self):
        barrier = Barrier(2)
        def setup(name):
            barrier.wait()
            try:
                self.clinic.first_account(name, 'test-password-123')
                return 'saved'
            except PermissionError:
                return 'rejected'
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(setup, ('one', 'two'))), ['saved', 'rejected'])
        self.assertEqual(len(self.repo.users()), 1)

    def test_access_matrix(self):
        for table in PAGES.values():
            with self.subTest(table=table):
                with self.assertRaises(PermissionError):
                    self.clinic.save('reader', table, {})
                with self.assertRaises(PermissionError):
                    self.clinic.delete('reader', table, 1)
                with self.assertRaises(PermissionError):
                    self.clinic.list(None, table)
        for call in (lambda: self.clinic.accounts('reader'), lambda: self.clinic.add_account('reader','x','test-password-123','admin'), lambda: self.clinic.overview(None), lambda: self.clinic.report('reader','Repeat visits')):
            with self.assertRaises(PermissionError):
                call()

    def test_duplicate_account_and_hash(self):
        self.clinic.first_account('admin', 'test-password-123')
        self.clinic.add_account('admin', 'viewer', 'test-password-123', 'reader')
        first, second = (self.repo.user(n) for n in ('admin', 'viewer'))
        self.assertNotEqual(first['salt'], second['salt'])
        self.assertNotEqual(first['password_hash'], second['password_hash'])
        self.assertNotIn('password_hash', self.clinic.accounts('admin')[0])
        with self.assertRaises(sqlite3.IntegrityError):
            self.clinic.add_account('admin', 'viewer', 'another-password', 'reader')
        self.assertEqual(self.clinic.login('viewer', 'test-password-123'), 'reader')

    def test_invalid_inputs_rollback(self):
        count = len(self.repo.rows('services'))
        for duration in ('abc', '4', '121', '12.5'):
            with self.assertRaises(ValueError):
                self.clinic.save('admin', 'services', dict(name='QA service', duration=duration))
        self.assertEqual(len(self.repo.rows('services')), count)
        with self.repo.connection() as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])


@unittest.skipUnless(os.name == 'nt' or os.environ.get('DISPLAY'), 'GUI requires a display')
class ExpandedGuiQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = tempfile.TemporaryDirectory()
        cls.fixture_path = Path(cls.fixture.name) / 'fixture.sqlite'
        seed_expanded(Repository(cls.fixture_path))

    @classmethod
    def tearDownClass(cls):
        cls.fixture.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / 'qa.sqlite'
        shutil.copyfile(self.fixture_path, path)
        self.repo = Repository(path)
        self.clinic = Clinic(self.repo)
        self.clinic.bootstrap('qa_admin', 'test-password-123')
        self.root = tk.Tk()
        self.app = RiversideApp(self.root, self.clinic)
        self.callback_errors = []
        self.root.report_callback_exception = lambda *args: self.callback_errors.append(args)
        self.sign_in('qa_admin')

    def tearDown(self):
        self.root.destroy()
        self.temp.cleanup()
        self.assertEqual(self.callback_errors, [])

    def sign_in(self, name):
        self.app.login_user.insert(0, name)
        self.app.login_password.insert(0, 'test-password-123')
        self.app.sign_in(False)
        self.root.update()

    def test_every_page_and_table(self):
        for page in list(self.app.nav):
            with self.subTest(page=page):
                self.app.open_page(page)
                self.root.update()
                if page in PAGES:
                    count = len(self.repo.rows(PAGES[page]))
                    self.assertGreaterEqual(count, 100)
                    self.assertEqual(len(self.app.tree.get_children()), count)
                    self.app.sort(self.app.tree, 'id')
                    ids = [int(self.app.tree.set(i, 'id')) for i in self.app.tree.get_children()]
                    self.assertEqual(ids, sorted(ids))
                    self.app.search.set('unmatched-qa-test')
                    self.assertFalse(self.app.tree.get_children())
                    self.app.clear_filters()
                    self.assertEqual(len(self.app.tree.get_children()), count)

    def test_report_invalidation_and_recovery(self):
        a = self.app
        a.open_page('Reports and analytics')
        a.report_name.set('Repeat visits')
        a.run_report()
        self.assertTrue(a.report_rows)
        a.report_name.set('Daily schedule')
        a.report_day.set('invalid')
        with patch('app.messagebox.showerror') as message:
            a.run_report()
        message.assert_called_once()
        self.assertFalse(a.report_rows)
        self.assertEqual(str(a.export_button['state']), 'disabled')
        with patch('app.filedialog.asksaveasfilename') as dialog:
            a.export_report()
        dialog.assert_not_called()
        a.report_day.set(self.repo.rows('appointments')[0]['starts'][:10])
        a.run_report()
        self.assertTrue(a.report_rows)
        target = Path(self.temp.name) / 'daily.csv'
        with patch('app.filedialog.asksaveasfilename', return_value=str(target)):
            a.export_report()
        with target.open(encoding='utf-8-sig') as f:
            self.assertEqual(len(list(csv.DictReader(f))), len(a.report_rows))

    def test_recorded_appointment_editor_is_locked(self):
        a = self.app
        a.open_page('Appointments')
        old = self.repo.get('appointments', self.repo.rows('appointment_records')[0]['appointment_id'])
        a.edit_record('appointments', old)
        self.assertEqual(str(a.editor_widgets['patient_id']['state']), 'disabled')
        self.assertEqual(str(a.editor_widgets['starts'].day['state']), 'disabled')
        a.editor_save()
        self.assertEqual(self.repo.get('appointments', old['id']), old)

    def test_professional_crud_ui(self):
        a = self.app
        a.open_page('Healthcare professionals')
        a.edit_record('professionals')
        for key, value in dict(code='QA-STAFF', name='QA Clinician', role='GP', specialism='Testing').items():
            a.editor_widgets[key].insert(0, value)
        a.editor_save()
        a.search.set('QA-STAFF')
        a.tree.selection_set(a.tree.get_children()[0])
        a.edit_selected('professionals')
        a.editor_widgets['specialism'].delete(0, 'end')
        a.editor_widgets['specialism'].insert(0, 'General practice')
        a.editor_save()
        a.tree.selection_set(a.tree.get_children()[0])
        self.assertEqual(a.tree.set(a.tree.selection()[0], 'specialism'), 'General practice')
        with patch('app.messagebox.askyesno', return_value=True):
            a.delete_selected('professionals')
        self.assertFalse(a.tree.get_children())

    def test_appointment_record_crud_ui(self):
        a = self.app
        a.open_page('Appointment records')
        a.edit_record('appointment_records')
        appointment = int(a.editor_widgets['appointment_id'].get().split(' | ')[0])
        for field, value in [('outcome', 'QA outcome'), ('notes', 'Synthetic QA')]:
            a.editor_widgets[field].insert(0, value)
        a.editor_save()
        a.search.set('QA outcome')
        a.tree.selection_set(a.tree.get_children()[0])
        a.edit_selected('appointment_records')
        self.assertEqual(str(a.editor_widgets['appointment_id']['state']), 'disabled')
        a.editor_widgets['notes'].delete(0, 'end')
        a.editor_widgets['notes'].insert(0, 'Updated QA')
        a.editor_save()
        a.tree.selection_set(a.tree.get_children()[0])
        self.assertEqual(a.tree.set(a.tree.selection()[0], 'notes'), 'Updated QA')
        with patch('app.messagebox.askyesno', return_value=True):
            a.delete_selected('appointment_records')
        self.assertFalse(any(r['appointment_id']==appointment for r in self.repo.rows('appointment_records')))

    def test_patient_edit_ui(self):
        a = self.app
        a.open_page('Patients')
        a.search.set('SYN-120')
        a.tree.selection_set(a.tree.get_children()[0])
        a.edit_selected('patients')
        contact = a.editor_widgets['contact']
        contact.delete(0, 'end')
        contact.insert(0, '-------')
        a.editor_save()
        self.assertEqual(self.repo.get('patients', 120)['contact'], 'patient120@example.com')
        contact.delete(0, 'end')
        contact.insert(0, 'updated@example.com')
        a.editor_save()
        self.assertEqual(self.repo.get('patients', 120)['contact'], 'updated@example.com')

    def test_appointment_crud_ui(self):
        a = self.app
        a.open_page('Appointments')
        a.edit_record('appointments')
        for field, prefix in [('patient_id', '120 |'), ('professional_id', '100 |'), ('service_id', '100 |')]:
            box = a.editor_widgets[field]
            box.set(next(option for option in box.all_choices if option.startswith(prefix)))
        control = a.editor_widgets['starts']
        control.day.delete(0, 'end')
        control.day.insert(0, '2027-02-02')
        control.time.set('10:00')
        a.editor_save()
        row = self.repo.rows('appointments')[-1]
        self.assertEqual(row['starts'], '2027-02-02T10:00')
        self.assertEqual(row['patient_id'], 120)
        a.search.set('2027-02-02')
        a.tree.selection_set(a.tree.get_children()[0])
        a.edit_selected('appointments')
        a.editor_widgets['starts'].time.set('11:30')
        a.editor_save()
        self.assertEqual(self.repo.get('appointments', row['id'])['starts'], '2027-02-02T11:30')
        a.tree.selection_set(a.tree.get_children()[0])
        with patch('app.messagebox.askyesno', return_value=False):
            a.delete_selected('appointments')
        self.assertIsNotNone(self.repo.get('appointments', row['id']))
        with patch('app.messagebox.askyesno', return_value=True):
            a.delete_selected('appointments')
        self.assertIsNone(self.repo.get('appointments', row['id']))

    def test_invalid_login_ui(self):
        a = self.app
        a.login_screen()
        a.login_user.insert(0, 'qa_admin')
        a.login_password.insert(0, 'wrong')
        a.sign_in(False)
        self.assertIsNone(a.role)
        self.assertEqual(a.login_error['text'], 'Invalid credentials')
        self.assertEqual(a.login_password.get(), '')
        a.login_user.delete(0, 'end')
        self.sign_in('qa_admin')
        self.assertEqual(a.role, 'admin')

    def test_reader_and_logout(self):
        a = self.app
        self.clinic.add_account('admin', 'qa_reader', 'test-password-123', 'reader')
        a.open_page('Reports and analytics')
        a.report_name.set('Repeat visits')
        a.run_report()
        a.login_screen()
        self.assertEqual(a.username, '')
        self.assertFalse(a.report_rows)
        self.sign_in('qa_reader')
        self.assertNotIn('User management', a.nav)
        self.assertNotIn('Patients', a.nav)
        self.assertNotIn('Appointment records', a.nav)
        a.open_page('Appointments')
        self.assertIsNone(a.edit_button)
        self.assertIsNone(a.delete_button)
        a.open_page('Reports and analytics')
        with self.assertRaises(PermissionError):
            self.clinic.report('reader', 'Repeat visits')

    def test_user_management_create_ui(self):
        a = self.app
        a.open_page('User management')
        form = next(w for w in a.body.winfo_children() if isinstance(w, tk.ttk.Frame))
        entries = [w for w in form.winfo_children() if isinstance(w, tk.ttk.Entry) and not isinstance(w, tk.ttk.Combobox)]
        entries[0].insert(0, 'qa_viewer')
        entries[1].insert(0, 'test-password-123')
        next(w for w in form.winfo_children() if isinstance(w, tk.ttk.Button)).invoke()
        self.assertEqual(self.clinic.login('qa_viewer', 'test-password-123'), 'reader')


if __name__ == '__main__':
    unittest.main()
