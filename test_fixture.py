from pathlib import Path
from repository import Repository
from business import Clinic
import argparse

def seed(repo):
    c = Clinic(repo)
    repo.initialize()
    a = 'admin'
    if repo.rows('patients'):
        raise ValueError('Seed requires empty database')
    for i in range(1, 7):
        c.save(a, 'patients', dict(code=f'SYN-{i:03}', name=f'Synthetic Patient {i}', dob='1990-01-01', contact=f'patient{i}@example.com', registered='2026-01-01'))
    for i in range(1, 4):
        c.save(a, 'professionals', dict(code=f'STAFF-{i}', name=f'Synthetic Clinician {i}', role='Clinician', specialism='General practice'))
    for name, duration in [('Consultation', 20), ('Follow-up', 15), ('Screening', 30)]:
        c.save(a, 'services', dict(name=name, duration=duration))
    for i in range(6):
        c.save(a, 'appointments', dict(patient_id=i + 1, professional_id=i % 3 + 1, service_id=1, starts=f'2026-11-{20 + i:02}T09:00', status='completed'))
    c.save(a, 'appointments', dict(patient_id=1, professional_id=2, service_id=2, starts='2026-11-28T10:00', status='completed'))
    c.save(a, 'appointment_records', dict(appointment_id=1, outcome='Review complete', notes='Synthetic demonstration only', follow_up='2026-12-10'))
if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--db', default=str(Path(__file__).with_name('riverside.sqlite')))
    args = p.parse_args()
    seed(Repository(args.db))
    print('Synthetic data created. Start app.py to set up an administrator.')
