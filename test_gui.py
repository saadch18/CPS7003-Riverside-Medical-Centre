import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from app import RiversideApp
from business import Clinic
from repository import Repository
from test_fixture import seed


@unittest.skipUnless(os.name == 'nt' or os.environ.get('DISPLAY'), 'GUI requires a display')
class GuiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Repository(Path(self.temp.name) / 'test.sqlite')
        seed(self.repo)
        self.root = tk.Tk()
        self.app = RiversideApp(self.root, Clinic(self.repo))
        self.root.update()

    def tearDown(self):
        self.root.destroy()
        self.temp.cleanup()

    def login(self):
        self.app.login_user.insert(0, 'testadmin')
        self.app.login_password.insert(0, 'test-password-123')
        self.app.confirm_password.insert(0, 'test-password-123')
        self.app.sign_in(True)
        self.root.update()

    def test_setup_and_dashboard(self):
        self.login()
        self.assertEqual(self.app.role, 'admin')
        self.assertIn('Dashboard', self.app.nav)
        self.assertEqual(len(self.repo.users()), 1)

    def test_service_editor_crud(self):
        self.login()
        self.app.open_page('Services')
        self.app.edit_record('services')
        self.app.editor_widgets['name'].insert(0, 'GUI service')
        self.app.editor_widgets['duration'].insert(0, '25')
        self.app.editor_save()
        row = next(r for r in self.repo.rows('services') if r['name'] == 'GUI service')
        self.app.search.set('GUI service')
        self.assertEqual(len(self.app.tree.get_children()), 1)
        self.app.tree.selection_set(self.app.tree.get_children()[0])
        self.app.edit_selected('services')
        entry = self.app.editor_widgets['duration']
        entry.delete(0, 'end')
        entry.insert(0, '35')
        self.app.editor_save()
        self.assertEqual(self.repo.get('services', row['id'])['duration'], 35)
        self.app.tree.selection_set(self.app.tree.get_children()[0])
        with patch('app.messagebox.askyesno', return_value=True):
            self.app.delete_selected('services')
        self.assertIsNone(self.repo.get('services', row['id']))

    def test_appointment_form(self):
        self.login()
        self.app.open_page('Appointments')
        self.app.edit_record('appointments')
        entry = self.app.editor_widgets['starts']
        entry.day.delete(0, 'end')
        entry.day.insert(0, '2026-11-20')
        entry.time.set('09:05')
        self.app.editor_save()
        self.assertEqual(len(self.repo.rows('appointments')), 7)
        entry = self.app.editor_widgets['starts']
        entry.time.set('09:20')
        self.app.editor_save()
        self.assertEqual(len(self.repo.rows('appointments')), 8)

    def test_linked_delete_message(self):
        self.login()
        self.app.open_page('Patients')
        self.app.tree.selection_set(self.app.tree.get_children()[0])
        with patch('app.messagebox.askyesno', return_value=True), patch('app.messagebox.showerror') as error:
            self.app.delete_selected('patients')
        self.assertIn('linked to other records', error.call_args.args[1])
        self.assertIsNotNone(self.repo.get('patients', 1))

    def test_new_patient_delete(self):
        self.login()
        self.app.open_page('Patients')
        self.app.edit_record('patients')
        for field, value in [('code', 'SYN-NEW'), ('name', 'Test Patient'), ('dob', '1990-01-01'), ('contact', 'test@example.com')]:
            self.app.editor_widgets[field].insert(0, value)
        self.app.editor_save()
        self.app.search.set('SYN-NEW')
        self.assertEqual(len(self.app.tree.get_children()), 1)
        self.app.tree.selection_set(self.app.tree.get_children()[0])
        with patch('app.messagebox.askyesno', return_value=True):
            self.app.delete_selected('patients')
        self.assertEqual(len(self.app.tree.get_children()), 0)

    def test_invalid_time_and_recovery(self):
        self.login()
        self.app.open_page('Appointments')
        self.app.edit_record('appointments')
        control = self.app.editor_widgets['starts']
        control.time.set('99:99')
        self.app.editor_save()
        self.assertEqual(len(self.repo.rows('appointments')), 7)
        control.time.set('09:00')
        self.app.editor_save()
        self.assertEqual(len(self.repo.rows('appointments')), 8)

    def test_reader_navigation(self):
        self.login()
        self.app.clinic.add_account('admin', 'viewer', 'reader-password-123', 'reader')
        self.app.login_screen()
        self.app.login_user.insert(0, 'viewer')
        self.app.login_password.insert(0, 'reader-password-123')
        self.app.sign_in(False)
        self.assertEqual(self.app.role, 'reader')
        self.assertNotIn('Patients', self.app.nav)
        self.assertNotIn('User management', self.app.nav)
        with self.assertRaises(PermissionError):
            self.app.clinic.report('reader', 'Repeat visits')

    def test_appointment_search_and_filter(self):
        self.login()
        self.app.open_page('Appointments')
        row = self.repo.rows('appointments')[0]
        patient = self.repo.get('patients', row['patient_id'])['name']
        self.app.search.set(patient)
        self.assertTrue(self.app.tree.get_children())
        for item in self.app.tree.get_children():
            self.assertEqual(self.app.tree.set(item, 'patient_id'), patient)
        self.app.clear_filters()
        self.app.status_filter.set('Completed')
        for item in self.app.tree.get_children():
            self.assertEqual(self.app.tree.set(item, 'status'), 'Completed')
        self.app.clear_filters()
        self.assertEqual(len(self.app.tree.get_children()), len(self.repo.rows('appointments')))

    def test_selection_buttons(self):
        self.login()
        self.app.open_page('Patients')
        self.assertEqual(str(self.app.edit_button['state']), 'disabled')
        self.app.tree.selection_set(self.app.tree.get_children()[0])
        self.root.update()
        self.assertEqual(str(self.app.edit_button['state']), 'normal')
        self.app.search.set('No matching patient')
        self.assertEqual(str(self.app.edit_button['state']), 'disabled')

    def test_reports(self):
        self.login()
        self.app.open_page('Reports and analytics')
        self.app.report_date.delete(0, 'end')
        self.app.report_date.insert(0, '2026-11-20')
        self.app.run_report()
        self.assertEqual(len(self.app.report_rows), 1)
        self.app.report_name.set('Repeat visits')
        self.app.run_report()
        self.assertEqual(self.app.report_rows[0]['visits'], 2)
        target = Path(self.temp.name) / 'report.csv'
        with patch('app.filedialog.asksaveasfilename', return_value=str(target)):
            self.app.export_report()
        self.assertIn('SYN-001', target.read_text(encoding='utf-8-sig'))


if __name__ == '__main__':
    unittest.main()
