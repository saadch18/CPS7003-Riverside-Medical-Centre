"""Application rules and authentication, independent of presentation."""
from datetime import date, datetime, timedelta
import hashlib, hmac, secrets, re
from repository import FIELDS

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000).hex()

class Clinic:

    def __init__(self, repo):
        self.repo = repo

    def bootstrap(self, username, password, role='admin', first=False):
        username = username.strip()
        if not username or len(username) > 60:
            raise ValueError('Enter a username of 1–60 characters')
        if role not in ('admin', 'reader'):
            raise ValueError('Invalid role')
        if len(password) < 12:
            raise ValueError('Use at least 12 characters')
        salt = secrets.token_hex(16)
        self.repo.add_user(username, salt, password_hash(password, salt), role, first=first)

    def login(self, username, password):
        u = self.repo.user(username.strip())
        digest = password_hash(password, u['salt'] if u else '00' * 16)
        if not u or not hmac.compare_digest(digest, u['password_hash']):
            raise PermissionError('Invalid credentials')
        return u['role']

    def save(self, role, table, data, id=None):
        if role != 'admin':
            raise PermissionError('Administrator required')
        v = {key: value.strip() if isinstance(value, str) else value for key, value in data.items()}
        if table == 'appointments':
            for k in ('patient_id', 'professional_id', 'service_id'):
                v[k] = int(v[k])
            service = self.repo.get('services', v['service_id'])
            if not service:
                raise ValueError('Unknown service')
            try:
                t = datetime.strptime(v['starts'].strip().replace(' ', 'T'), '%Y-%m-%dT%H:%M')
            except ValueError:
                raise ValueError('Enter a valid appointment date and time (YYYY-MM-DD, HH:MM).') from None
            v['starts'] = t.isoformat(timespec='minutes')
            old = self.repo.get(table, id) if id is not None else None
            duration = timedelta(minutes=service['duration'])
            if old and old['service_id'] == v['service_id']:
                duration = datetime.fromisoformat(old['ends']) - datetime.fromisoformat(old['starts'])
            try:
                v['ends'] = (t + duration).isoformat(timespec='minutes')
            except OverflowError:
                raise ValueError('Appointment end time is outside the supported date range.') from None
            if v['status'] not in ('booked', 'completed', 'cancelled', 'no_show'):
                raise ValueError('Invalid status')
        elif table == 'patients':
            try:
                dob = date.fromisoformat(v['dob'])
                registered = date.fromisoformat(v['registered'])
            except ValueError:
                raise ValueError('Enter birth and registration dates as YYYY-MM-DD.') from None
            if not dob <= registered <= date.today():
                raise ValueError('Invalid registration or birth date')
            v['dob'] = dob.isoformat()
            v['registered'] = registered.isoformat()
            contact = v['contact'].strip()
            phone = re.sub(r'[^0-9]', '', contact)
            valid_phone = re.fullmatch(r'\+?[0-9 ()-]{7,25}', contact) and 7 <= len(phone) <= 15
            valid_email = re.fullmatch(r'[^\s@]+@(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,63}', contact)
            if not (valid_email or valid_phone):
                raise ValueError('Enter a valid email address or phone number.')
            v['contact'] = contact
        elif table == 'services':
            try:
                v['duration'] = int(v['duration'])
            except ValueError:
                raise ValueError('Enter duration as a whole number of minutes.') from None
            if not 5 <= v['duration'] <= 120:
                raise ValueError('Duration must be 5–120 minutes')
        elif table == 'appointment_records':
            v['appointment_id'] = int(v['appointment_id'])
            appointment = self.repo.get('appointments', v['appointment_id'])
            if not appointment or appointment['status'] != 'completed':
                raise ValueError('Only completed appointments may have records')
            if v.get('follow_up'):
                try:
                    follow_up = date.fromisoformat(v['follow_up'])
                except ValueError:
                    raise ValueError('Enter the follow-up date as YYYY-MM-DD.') from None
                if follow_up < date.fromisoformat(appointment['starts'][:10]):
                    raise ValueError('Follow-up cannot be before the appointment date.')
                v['follow_up'] = follow_up.isoformat()
            else:
                v['follow_up'] = None
        for key in FIELDS[table]:
            if key == 'follow_up':
                continue
            if v.get(key) is None or not str(v[key]).strip() or len(str(v[key])) > 500:
                raise ValueError('Invalid field: ' + key)
        return self.repo.write(table, v, id)

    def delete(self, role, table, id):
        if role != 'admin':
            raise PermissionError('Administrator required')
        return self.repo.write(table, id=id, delete=True)

    def list(self, role, table):
        if role not in ('admin', 'reader'):
            raise PermissionError('Login required')
        if role == 'reader' and table in ('patients', 'appointment_records'):
            raise PermissionError('Restricted records')
        return self.repo.rows(table)

    def first_account(self, username, password):
        self.bootstrap(username, password, first=True)

    def needs_setup(self):
        return not self.repo.users()

    def add_account(self, role, username, password, new_role):
        if role != 'admin':
            raise PermissionError('Administrator required')
        self.bootstrap(username, password, new_role)

    def accounts(self, role):
        if role != 'admin':
            raise PermissionError('Administrator required')
        return self.repo.users()

    def overview(self, role):
        self.check_role(role)
        return self.repo.overview()

    def report(self, role, name, day=''):
        self.check_role(role)
        if name == 'Daily schedule':
            return self.repo.schedule(date.fromisoformat(day).isoformat())
        if name == 'Staff activity':
            return self.repo.utilisation()
        if name == 'Repeat visits' and role == 'admin':
            return self.repo.repeat_patients()
        raise PermissionError('Report not available')

    def check_role(self, role):
        if role not in ('admin', 'reader'):
            raise PermissionError('Login required')
