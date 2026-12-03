import argparse
import csv
import sqlite3
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

from business import Clinic
from repository import Repository, FIELDS
from seed import seed

SIDEBAR = '#e9eceb'
ACCENT = '#41675b'
BG = '#f5f6f5'
INK = '#303632'
WHITE = '#ffffff'
MUTED = '#646b65'
BORDER = '#c6cac4'
SELECTED = '#d5e3dc'
PAGE_DETAILS = {
    'Dashboard': 'Overview of clinic activity and shortcuts to everyday tasks.',
    'Patients': 'Register patients and maintain their contact and registration details.',
    'Healthcare professionals': 'Manage the clinical team and their specialisms.',
    'Services': 'Maintain the list of services and appointment durations.',
    'Appointments': 'Book, reschedule and manage patient appointments.',
    'Appointment records': 'Maintain outcomes and follow-up information for completed visits.',
    'Reports and analytics': 'Review schedules, activity and repeat visits.',
    'User management': 'Create accounts and assign access permissions.',
}
ENTITY_NAMES = {'patients': 'patient', 'professionals': 'professional', 'services': 'service',
                'appointments': 'appointment', 'appointment_records': 'appointment record'}
PAGES = {
    'Patients': 'patients',
    'Healthcare professionals': 'professionals',
    'Services': 'services',
    'Appointments': 'appointments',
    'Appointment records': 'appointment_records',
}
LABELS = {
    'id': 'ID', 'dob': 'Date of birth', 'registered': 'Registered on',
    'patient_id': 'Patient', 'professional_id': 'Professional', 'service_id': 'Service',
    'appointment_id': 'Appointment', 'starts': 'Start time', 'ends': 'End time',
    'duration': 'Duration (min)', 'follow_up': 'Follow-up date', 'avg_minutes': 'Average minutes',
}
REPORTS = {
    'Daily schedule': ('id', 'starts', 'ends', 'patient', 'professional', 'service', 'status'),
    'Staff activity': ('name', 'appointments', 'completed', 'avg_minutes'),
    'Repeat visits': ('code', 'visits', 'first_visit', 'last_visit'),
}
ERRORS = (ValueError, PermissionError, sqlite3.Error, KeyError)


def label(key):
    return LABELS.get(key, key.replace('_', ' ').capitalize())



def friendly_error(error, table=None):
    text = str(error)
    if 'FOREIGN KEY constraint failed' in text:
        return 'This record is linked to other records. It cannot be deleted while those links exist. Keep the record to preserve appointment history.'
    if 'Appointment overlap' in text:
        return 'The patient or professional already has an appointment at this time. Choose another time.'
    if 'Recorded appointment details are locked' in text:
        return 'This completed appointment has an outcome. Its patient, professional, service and time cannot be changed.'
    if 'Outcome appointment link is locked' in text:
        return 'An existing outcome cannot be moved to another appointment.'
    if 'Follow-up before appointment' in text:
        return 'Follow-up cannot be before the appointment date.'
    if 'Appointment has a record' in text:
        return 'An outcome is recorded for this appointment. Its status must remain completed.'
    if 'UNIQUE constraint failed' in text:
        if table == 'appointment_records':
            return 'This appointment already has an outcome record. Edit the existing record instead.'
        return 'This code, name or username already exists. Use a different value.'
    if 'database is locked' in text:
        return 'The database is busy. Try again after the other operation finishes.'
    return text


class AppointmentTime(ttk.Frame):
    def __init__(self, parent, value=''):
        super().__init__(parent)
        day, _, time = value.replace('T', ' ').partition(' ')
        self.day = ttk.Entry(self, width=16)
        self.day.insert(0, day or (date.today()+timedelta(days=1)).isoformat())
        self.day.pack(side='left', fill='x', expand=True, padx=(0, 8))
        self.time = ttk.Combobox(self, width=10, values=[f'{h:02}:{m:02}' for h in range(8, 19) for m in (0, 15, 30, 45)])
        self.time.set(time or '09:00')
        self.time.pack(side='left')

    def get(self):
        return self.day.get().strip() + 'T' + self.time.get().strip()


class RiversideApp:
    def __init__(self, root, clinic):
        self.root = root
        self.clinic = clinic
        self.role = None
        self.username = ''
        self.root.title('Riverside Medical Centre')
        width = min(1240, self.root.winfo_screenwidth() - 40)
        height = min(800, self.root.winfo_screenheight() - 100)
        self.root.geometry(f'{max(950, width)}x{max(620, height)}')
        self.root.minsize(950, 620)
        self.root.configure(bg=BG)
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Segoe UI', 10))
        style.configure('TFrame', background=BG)
        style.configure('TButton', padding=(12, 7), background='#ffffff', foreground=INK)
        style.map('TButton', background=[('active', '#e1e8e3'), ('disabled', '#eceeec')])
        style.configure('Danger.TButton', foreground='#8a3932')
        style.configure('TEntry', padding=4)
        style.configure('TCombobox', padding=4)
        style.configure('Accent.TButton', background=ACCENT, foreground=WHITE)
        style.map('Accent.TButton', background=[('active', '#345347')], foreground=[('active', WHITE)])
        style.configure('Treeview', rowheight=32, background=WHITE, fieldbackground=WHITE, foreground=INK)
        style.configure('Treeview.Heading', background='#e3e6e1', foreground=INK, padding=8)
        style.map('Treeview', background=[('selected', SELECTED)], foreground=[('selected', INK)])
        self.login_screen()

    def clear(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def text(self, parent, value, size=11, color=INK, bg=BG, bold=False):
        return tk.Label(parent, text=value, font=('Segoe UI', size, 'bold' if bold else 'normal'),
                        fg=color, bg=bg, anchor='w', justify='left')

    def login_screen(self):
        self.clear()
        self.role = None
        self.username = ''
        self.report_rows = []
        self.report_columns = ()
        setup = self.clinic.needs_setup()
        self.text(self.root, 'Riverside Medical Centre', 20, bold=True).pack(pady=(55, 4))
        self.text(self.root, 'Administration system', 11, MUTED).pack()
        form = tk.Frame(self.root, bg=WHITE, padx=34, pady=25,
                        highlightbackground=BORDER, highlightthickness=1)
        form.pack(pady=30)
        self.text(form, 'Create administrator' if setup else 'Sign in', 16, INK, WHITE, True).pack(anchor='w')
        self.text(form, 'Set up a local account' if setup else 'Enter your username and password',
                  10, MUTED, WHITE).pack(anchor='w', pady=(5, 18))
        self.text(form, 'Username', bg=WHITE).pack(anchor='w')
        self.login_user = ttk.Entry(form, width=34)
        self.login_user.pack(fill='x', pady=(5, 15))
        self.text(form, 'Password (12+ characters)' if setup else 'Password', bg=WHITE).pack(anchor='w')
        self.login_password = ttk.Entry(form, width=34, show='*')
        self.login_password.pack(fill='x', pady=(5, 15))
        self.confirm_password = None
        if setup:
            self.text(form, 'Confirm password', bg=WHITE).pack(anchor='w')
            self.confirm_password = ttk.Entry(form, show='*')
            self.confirm_password.pack(fill='x', pady=(5, 15))
        self.login_error = self.text(form, '', 10, '#8e403c', WHITE)
        self.login_error.pack(anchor='w')
        ttk.Button(form, text='Create account' if setup else 'Sign in', style='Accent.TButton',
                   command=lambda: self.sign_in(setup)).pack(fill='x', pady=(8, 0))
        self.login_password.bind('<Return>', lambda event: self.confirm_password.focus_set() if setup else self.sign_in(False))
        if setup:
            self.confirm_password.bind('<Return>', lambda event: self.sign_in(True))
        show = tk.BooleanVar(value=False)
        def toggle_password():
            mask = '' if show.get() else '*'
            self.login_password.configure(show=mask)
            if self.confirm_password:
                self.confirm_password.configure(show=mask)
        tk.Checkbutton(form, text='Show password', variable=show, command=toggle_password,
                       bg=WHITE, activebackground=WHITE, fg=INK).pack(anchor='w', pady=(0, 5))
        self.login_user.focus_set()

    def sign_in(self, setup):
        name = self.login_user.get().strip()
        password = self.login_password.get()
        try:
            if setup:
                if password != self.confirm_password.get():
                    raise ValueError('Passwords do not match')
                self.clinic.first_account(name, password)
            self.role = self.clinic.login(name, password)
            self.username = name
            self.workspace()
        except ERRORS as error:
            self.login_error.config(text=friendly_error(error))
            self.login_password.delete(0, 'end')

    def workspace(self):
        self.clear()
        sidebar = tk.Frame(self.root, bg=SIDEBAR, width=245)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        self.text(sidebar, 'Riverside Medical', 14, INK, SIDEBAR, True).pack(anchor='w', padx=16, pady=(20, 0))
        self.text(sidebar, 'Centre', 14, INK, SIDEBAR, True).pack(anchor='w', padx=16, pady=(0, 4))
        self.text(sidebar, 'Practice administration', 10, MUTED, SIDEBAR).pack(anchor='w', padx=16, pady=(0, 20))
        ttk.Separator(sidebar, orient='horizontal').pack(fill='x', padx=12, pady=(0, 8))
        self.nav = {}
        pages = ['Dashboard', *PAGES, 'Reports and analytics', 'User management']
        for page in pages:
            if self.role != 'admin' and page in ('Patients', 'Appointment records', 'User management'):
                continue
            button = tk.Button(sidebar, text=page, anchor='w', padx=10, pady=8, relief='flat',
                               bg=SIDEBAR, fg=INK, activebackground=SELECTED, activeforeground=INK,
                               font=('Segoe UI', 10), command=lambda name=page: self.open_page(name))
            button.pack(fill='x', padx=10, pady=2)
            self.nav[page] = button
        ttk.Button(sidebar, text='Sign out', command=self.login_screen).pack(side='bottom', fill='x', padx=14, pady=15)
        self.text(sidebar, self.username + '  |  ' + self.role, 10, MUTED, SIDEBAR).pack(side='bottom', anchor='w', padx=16)
        ttk.Separator(self.root, orient='vertical').pack(side='left', fill='y')
        self.body = tk.Frame(self.root, bg=BG, padx=26, pady=22)
        self.body.pack(fill='both', expand=True)
        self.open_page('Dashboard')

    def notice(self, message):
        self.feedback.config(text=message)

    def open_page(self, page):
        for button in self.nav.values():
            button.config(bg=SIDEBAR, font=('Segoe UI', 10))
        self.nav[page].config(bg=SELECTED, font=('Segoe UI', 10, 'bold'))
        for widget in self.body.winfo_children():
            widget.destroy()
        header = tk.Frame(self.body, bg=BG)
        header.pack(fill='x')
        self.text(header, page, 21, bold=True).pack(side='left')
        self.text(self.body, PAGE_DETAILS[page], 10, MUTED).pack(anchor='w', pady=(5, 17))
        footer = tk.Frame(self.body, bg=BG)
        footer.pack(side='bottom', fill='x', pady=(10, 0))
        self.feedback = self.text(footer, 'Ready', 10, ACCENT)
        self.feedback.pack(side='left')
        self.text(footer, 'Local database  |  ' + self.role.capitalize(), 10, MUTED).pack(side='right')
        if page == 'Dashboard':
            self.dashboard()
        elif page in PAGES:
            self.entity_page(PAGES[page])
        elif page == 'Reports and analytics':
            self.reports()
        else:
            self.user_page()

    def dashboard(self):
        counts, statuses = self.clinic.overview(self.role)
        summary = tk.Frame(self.body, bg=BG)
        summary.pack(fill='x')
        for i, (name, key) in enumerate([('Patients', 'patients'), ('Professionals', 'professionals'),
                                          ('Appointments', 'appointments'), ('Services', 'services')]):
            summary.columnconfigure(i, weight=1)
            cell = tk.Frame(summary, bg=WHITE, padx=14, pady=12, highlightthickness=1, highlightbackground=BORDER)
            cell.grid(row=0, column=i, sticky='ew', padx=(0, 8) if i < 3 else 0)
            self.text(cell, name, 10, MUTED, WHITE).pack(anchor='w')
            self.text(cell, str(counts[key]), 24, INK, WHITE, True).pack(anchor='w')
        shortcuts = ttk.Frame(self.body)
        shortcuts.pack(fill='x', pady=(12, 0))
        if self.role == 'admin':
            ttk.Button(shortcuts, text='Book appointment', style='Accent.TButton',
                       command=lambda: self.quick_add('Appointments')).pack(side='left', padx=(0, 8))
            ttk.Button(shortcuts, text='Register patient', command=lambda: self.quick_add('Patients')).pack(side='left', padx=(0, 8))
        ttk.Button(shortcuts, text='View schedule', command=lambda: self.open_page('Reports and analytics')).pack(side='left')
        chart = tk.LabelFrame(self.body, text='Appointment status', bg=BG, fg=INK,
                              padx=12, pady=8, font=('Segoe UI', 10))
        chart.pack(fill='x', pady=15)
        canvas = tk.Canvas(chart, bg=BG, height=152, highlightthickness=0)
        canvas.pack(fill='x')
        colors = {'booked': '#788c9a', 'completed': ACCENT, 'cancelled': '#a47f79', 'no_show': '#a7987b'}
        def draw(event=None):
            canvas.delete('all')
            width = max(160, canvas.winfo_width() - 180)
            maximum = max(1, max(statuses.values(), default=0))
            for i, status in enumerate(colors):
                y = 8 + i * 36
                amount = statuses.get(status, 0)
                canvas.create_text(0, y+10, text=label(status), anchor='w', fill=INK, font=('Segoe UI', 11))
                canvas.create_rectangle(115, y, 115+width, y+22, fill='#e4e7e1', outline='')
                if amount:
                    canvas.create_rectangle(115, y, 115+width*amount/maximum, y+22, fill=colors[status], outline='')
                canvas.create_text(125+width, y+11, text=str(amount), anchor='w', fill=INK)
        canvas.bind('<Configure>', draw)
        self.text(self.body, 'Staff activity', 13, bold=True).pack(anchor='w', pady=(0, 8))
        tree = self.make_table(self.body, REPORTS['Staff activity'])
        self.fill(tree, self.clinic.report(self.role, 'Staff activity'))

    def quick_add(self, page):
        self.open_page(page)
        self.edit_record(PAGES[page])

    def make_table(self, parent, columns):
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True)
        tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse')
        for column in columns:
            tree.heading(column, text=label(column), command=lambda c=column: self.sort(tree, c))
            widths = {'id': 48, 'code': 90, 'name': 170, 'contact': 220,
                      'starts': 148, 'ends': 148, 'notes': 220, 'patient_id': 155,
                      'professional_id': 155, 'service_id': 150, 'outcome': 160, 'status': 95}
            tree.column(column, width=widths.get(column, 112),
                        minwidth=44 if column == 'id' else 80, stretch=column != 'id')
        yscroll = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        xscroll = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        tree.grid(row=0, column=0, sticky='nsew')
        yscroll.grid(row=0, column=1, sticky='ns')
        xscroll.grid(row=1, column=0, sticky='ew')
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return tree

    def fill(self, tree, rows):
        tree.delete(*tree.get_children())
        tree.tag_configure('alternate', background='#f1f3f0')
        for i, row in enumerate(rows):
            tree.insert('', 'end', values=[row.get(key, '') if row.get(key) is not None else '' for key in tree['columns']],
                        tags=('alternate',) if i % 2 else ())

    def sort(self, tree, column):
        direction = getattr(tree, 'sort_direction', {})
        reverse = direction.get(column, False)
        def key(item):
            value = tree.set(item, column)
            try:
                return (0, float(value))
            except ValueError:
                return (1, value.casefold())
        for index, item in enumerate(sorted(tree.get_children(), key=key, reverse=reverse)):
            tree.move(item, '', index)
        direction[column] = not reverse
        tree.sort_direction = direction

    def entity_page(self, table):
        toolbar = ttk.Frame(self.body)
        toolbar.pack(fill='x', pady=(0, 8))
        name = ENTITY_NAMES[table]
        self.search = tk.StringVar()
        self.text(toolbar, 'Search records', 10, bold=True).pack(side='left', padx=(0, 8))
        search = ttk.Entry(toolbar, textvariable=self.search, width=28)
        search.pack(side='left', padx=(0, 6))
        search.bind('<Escape>', lambda event: self.search.set(''))
        ttk.Button(toolbar, text='Clear', command=lambda: self.clear_filters()).pack(side='left', padx=(0, 8))
        self.status_filter = tk.StringVar(value='All statuses')
        if table == 'appointments':
            ttk.Combobox(toolbar, textvariable=self.status_filter,
                         values=['All statuses', 'Booked', 'Completed', 'Cancelled', 'No show'],
                         state='readonly', width=15).pack(side='left', padx=4)
        ttk.Button(toolbar, text='Refresh', command=lambda: self.refresh(table)).pack(side='right')
        actions = ttk.Frame(self.body)
        actions.pack(fill='x', pady=(0, 12))
        self.edit_button = self.delete_button = None
        if self.role == 'admin':
            ttk.Button(actions, text='New ' + name, style='Accent.TButton',
                       command=lambda: self.edit_record(table)).pack(side='left', padx=(0, 8))
            self.edit_button = ttk.Button(actions, text='Edit selected', state='disabled',
                                          command=lambda: self.edit_selected(table))
            self.edit_button.pack(side='left', padx=(0, 8))
            self.delete_button = ttk.Button(actions, text='Delete selected', state='disabled', style='Danger.TButton',
                                            command=lambda: self.delete_selected(table))
            self.delete_button.pack(side='left')
        self.count_label = self.text(actions, '', 10, MUTED)
        self.count_label.pack(side='right')
        self.tree = self.make_table(self.body, ('id', *FIELDS[table]))
        self.search.trace_add('write', lambda *_: self.refresh(table))
        self.status_filter.trace_add('write', lambda *_: self.refresh(table))
        if self.role == 'admin':
            self.tree.bind('<Double-1>', lambda event: self.edit_selected(table) if self.tree.identify_row(event.y) else None)
            self.tree.bind('<<TreeviewSelect>>', lambda event: self.update_actions())
            self.tree.bind('<Return>', lambda event: self.edit_selected(table) if self.tree.selection() else None)
        self.refresh(table)
        self.notice('Search any field or click a column heading to sort.')

    def clear_filters(self):
        self.search.set('')
        self.status_filter.set('All statuses')

    def update_actions(self):
        if self.edit_button:
            state = 'normal' if self.tree.selection() else 'disabled'
            self.edit_button.configure(state=state)
            self.delete_button.configure(state=state)

    def display_rows(self, table, rows):
        links = {'patient_id': 'patients', 'professional_id': 'professionals', 'service_id': 'services'}
        lookups = {}
        for field, target in links.items():
            if field in FIELDS[table] and (target != 'patients' or self.role == 'admin'):
                lookups[field] = {r['id']: r['name'] for r in self.clinic.list(self.role, target)}
        result = []
        for row in rows:
            item = dict(row)
            for field, lookup in lookups.items():
                item[field] = lookup.get(row[field], row[field])
            for field in ('starts', 'ends'):
                if field in item:
                    item[field] = item[field].replace('T', ' ')
            if 'status' in item:
                item['status'] = label(item['status'])
            result.append(item)
        return result

    def refresh(self, table):
        query = self.search.get().strip().casefold()
        rows = self.clinic.list(self.role, table)
        self.current_rows = {row['id']: row for row in rows}
        display = self.display_rows(table, rows)
        rows = [row for row in display if query in ' '.join(str(v) for v in row.values()).casefold()]
        status = self.status_filter.get()
        if table == 'appointments' and status != 'All statuses':
            rows = [row for row in rows if row['status'].casefold() == status.casefold()]
        self.fill(self.tree, rows)
        self.count_label.config(text=f'{len(rows)} of {len(self.current_rows)} records')
        self.update_actions()

    def selected(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo('Select record', 'Select a row first.', parent=self.root)
            return None
        return int(self.tree.item(selection[0], 'values')[0])

    def edit_selected(self, table):
        record_id = self.selected()
        if record_id is not None:
            self.edit_record(table, self.current_rows[record_id])

    def delete_selected(self, table):
        record_id = self.selected()
        if record_id is not None and messagebox.askyesno('Confirm deletion', f'Delete record {record_id}?', parent=self.root):
            try:
                self.clinic.delete(self.role, table, record_id)
                self.refresh(table)
                self.notice('Record deleted.')
            except ERRORS as error:
                self.notice('Record was not deleted.')
                messagebox.showerror('Cannot delete', friendly_error(error, table), parent=self.root)

    def edit_record(self, table, old=None):
        old = old or {}
        dialog = tk.Toplevel(self.root)
        dialog.title(('Edit ' if old else 'New ') + ENTITY_NAMES[table])
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg=BG, padx=22, pady=18)
        dialog.resizable(False, False)
        self.text(dialog, ('Edit ' if old else 'New ') + ENTITY_NAMES[table], 16, bold=True).pack(anchor='w')
        if table == 'appointment_records':
            self.text(dialog, 'Follow-up date is optional.', 10, MUTED).pack(anchor='w', pady=(3, 7))
        widgets = {}
        recorded = table == 'appointments' and old and any(
            r['appointment_id'] == old['id'] for r in self.clinic.list(self.role, 'appointment_records'))
        if recorded:
            self.text(dialog, 'Recorded appointment: details are protected.', 10, MUTED).pack(anchor='w')
        links = {'patient_id': 'patients', 'professional_id': 'professionals', 'service_id': 'services', 'appointment_id': 'appointments'}
        for field in FIELDS[table]:
            if field == 'ends':
                continue
            caption = label(field)
            if field in ('dob', 'registered', 'follow_up'):
                caption += ' (YYYY-MM-DD)'
            if field == 'starts':
                caption += ' (date YYYY-MM-DD / time HH:MM)'
            self.text(dialog, caption).pack(anchor='w', pady=(7, 2))
            value = old.get(field) or ''
            if field == 'registered' and not old:
                value = date.today().isoformat()
            if field == 'starts':
                widget = AppointmentTime(dialog, str(value))
            elif field in links:
                choices = self.clinic.list(self.role, links[field])
                if field == 'appointment_id':
                    used = {r['appointment_id'] for r in self.clinic.list(self.role, 'appointment_records')}
                    patients = {r['id']: r['name'] for r in self.clinic.list(self.role, 'patients')}
                    options = [f"{r['id']} | {patients[r['patient_id']]} | {r['starts'].replace('T', ' ')}" for r in choices
                               if r['status'] == 'completed' and (r['id'] not in used or r['id'] == value)]
                else:
                    options = [f"{r['id']} | {r['name']}" + (f" ({r['code']})" if 'code' in r else '') for r in choices]
                widget = ttk.Combobox(dialog, values=options, width=45)
                widget.all_choices = options
                def filter_choices(event, box=widget):
                    query = box.get().casefold()
                    box.configure(values=[option for option in box.all_choices if query in option.casefold()])
                widget.bind('<KeyRelease>', filter_choices)
                widget.bind('<FocusIn>', lambda event, box=widget: box.configure(values=box.all_choices))
                if value:
                    widget.set(next((v for v in options if v.split(' | ')[0] == str(value)), ''))
                elif options:
                    widget.current(0)
            elif field == 'status':
                widget = ttk.Combobox(dialog, values=['booked', 'completed', 'cancelled', 'no_show'], state='readonly')
                widget.set(value or 'booked')
            else:
                widget = ttk.Entry(dialog, width=48)
                widget.insert(0, str(value))
            if recorded:
                if field == 'starts':
                    widget.day.configure(state='disabled')
                    widget.time.configure(state='disabled')
                else:
                    widget.configure(state='disabled')
            elif table == 'appointment_records' and old and field == 'appointment_id':
                widget.configure(state='disabled')
            widget.pack(fill='x')
            widgets[field] = widget
        error_label = self.text(dialog, '', 10, '#8e403c')
        error_label.configure(wraplength=410)
        error_label.pack(anchor='w', pady=8)
        def save():
            values = {field: widget.get().strip() for field, widget in widgets.items()}
            try:
                for field in links:
                    if field in values:
                        if values[field] not in widgets[field].all_choices:
                            raise ValueError('Select a valid ' + label(field).lower() + ' from the list.')
                        values[field] = values[field].split(' | ')[0]
                self.clinic.save(self.role, table, values, old.get('id'))
                dialog.destroy()
                self.refresh(table)
                self.notice('Record saved successfully.')
            except ERRORS as error:
                error_label.config(text=friendly_error(error, table))
        ttk.Button(dialog, text='Save record', style='Accent.TButton', command=save).pack(fill='x')
        ttk.Button(dialog, text='Cancel', command=dialog.destroy).pack(fill='x', pady=(5, 0))
        dialog.bind('<Escape>', lambda event: dialog.destroy())
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f'+{max(0, x)}+{max(0, y)}')
        next(iter(widgets.values())).focus_set()
        self.editor_widgets = widgets
        self.editor_save = save

    def reports(self):
        bar = ttk.Frame(self.body)
        bar.pack(fill='x', pady=(0, 14))
        self.report_name = tk.StringVar(value='Daily schedule')
        options = list(REPORTS) if self.role == 'admin' else list(REPORTS)[:2]
        ttk.Combobox(bar, values=options, textvariable=self.report_name, state='readonly', width=20).pack(side='left', padx=(0, 8))
        self.text(bar, 'Date (YYYY-MM-DD)', 10).pack(side='left', padx=(4, 6))
        self.report_day = tk.StringVar(value=date.today().isoformat())
        self.report_date = ttk.Entry(bar, width=14, textvariable=self.report_day)
        self.report_date.pack(side='left')
        ttk.Button(bar, text='Run report', style='Accent.TButton', command=self.run_report).pack(side='left', padx=8)
        self.export_button = ttk.Button(bar, text='Export CSV', command=self.export_report, state='disabled')
        self.export_button.pack(side='right')
        self.report_area = ttk.Frame(self.body)
        self.report_area.pack(fill='both', expand=True)
        self.report_name.trace_add('write', self.invalidate_report)
        self.report_day.trace_add('write', self.invalidate_report)
        self.run_report()

    def invalidate_report(self, *_):
        self.report_rows = []
        self.report_columns = ()
        self.export_button.configure(state='disabled')
        for widget in self.report_area.winfo_children():
            widget.destroy()
        self.text(self.report_area, 'Select Run report to refresh the results.', 10, MUTED).pack(anchor='w')
        self.notice('Report selection changed.')

    def run_report(self):
        self.invalidate_report()
        name = self.report_name.get()
        try:
            rows = self.clinic.report(self.role, name, self.report_date.get())
        except ERRORS as error:
            messagebox.showerror('Report error', 'Enter a valid report date (YYYY-MM-DD).' if isinstance(error, ValueError) else friendly_error(error), parent=self.root)
            return
        for widget in self.report_area.winfo_children():
            widget.destroy()
        self.report_columns = REPORTS[name]
        self.report_rows = rows
        self.export_button.configure(state='normal')
        self.notice(f'Report generated: {len(rows)} rows.')
        self.text(self.report_area, f'{name}  |  {len(rows)} rows', 12, bold=True).pack(anchor='w', pady=(0, 8))
        tree = self.make_table(self.report_area, self.report_columns)
        self.fill(tree, rows)

    def export_report(self):
        if self.role not in ('admin', 'reader') or not self.report_columns:
            return
        path = filedialog.asksaveasfilename(defaultextension='.csv', filetypes=[('CSV files', '*.csv')], parent=self.root)
        if path:
            try:
                with open(path, 'w', newline='', encoding='utf-8-sig') as output:
                    writer = csv.DictWriter(output, fieldnames=self.report_columns)
                    writer.writeheader()
                    for row in self.report_rows:
                        writer.writerow({k: "'"+v if isinstance(v, str) and (v.lstrip().startswith(('=', '+', '-', '@')) or v.startswith(('\t', '\r', '\n'))) else v for k, v in row.items()})
                self.notice('Report exported successfully.')
            except OSError as error:
                messagebox.showerror('Export error', str(error), parent=self.root)

    def user_page(self):
        form = ttk.Frame(self.body)
        form.pack(fill='x', pady=(0, 12))
        username = ttk.Entry(form, width=18)
        password = ttk.Entry(form, width=20, show='*')
        role = ttk.Combobox(form, values=['reader', 'admin'], state='readonly', width=10)
        role.current(0)
        for i, (caption, widget) in enumerate([('Username', username), ('Password (12+ chars)', password), ('Role', role)]):
            self.text(form, caption, 10).grid(row=0, column=i, sticky='w', padx=4)
            widget.grid(row=1, column=i, padx=4, pady=4)
        def add():
            try:
                self.clinic.add_account(self.role, username.get(), password.get(), role.get())
                self.open_page('User management')
            except ERRORS as error:
                messagebox.showerror('Account error', friendly_error(error), parent=self.root)
        ttk.Button(form, text='Create user', style='Accent.TButton', command=add).grid(row=1, column=3, padx=8)
        tree = self.make_table(self.body, ('username', 'role'))
        self.fill(tree, self.clinic.accounts(self.role))


def main():
    parser = argparse.ArgumentParser(description='Riverside Medical Centre')
    parser.add_argument('--db', default=str(Path(__file__).with_name('riverside.sqlite')))
    args = parser.parse_args()
    new_database = not Path(args.db).exists()
    repo = Repository(args.db)
    repo.initialize()
    if new_database:
        seed(repo)
    root = tk.Tk()
    RiversideApp(root, Clinic(repo))
    root.mainloop()


if __name__ == '__main__':
    main()
