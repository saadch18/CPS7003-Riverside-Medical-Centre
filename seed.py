import argparse
from datetime import date, datetime, timedelta
from pathlib import Path
from random import Random

from business import Clinic
from repository import Repository


def seed(repo):
    repo.initialize()
    if any(repo.rows(table) for table in ('patients', 'professionals', 'services', 'appointments', 'appointment_records')):
        raise ValueError('Seed requires an empty clinical database')
    clinic = Clinic(repo)
    rng = Random(7003)
    today = date.today()
    first = ['Amelia', 'Oliver', 'Isla', 'Noah', 'Maya', 'Leo', 'Sofia', 'Adam', 'Eva', 'Daniel', 'Grace', 'Zain']
    last = ['Bennett', 'Clarke', 'Patel', 'Reed', 'Morgan', 'Taylor', 'Ahmed', 'Wilson', 'Shah', 'Foster']
    patients = []
    for i in range(120):
        name = f'{first[i % 12]} {last[i // 12]}'
        dob = date(1948 + rng.randrange(62), rng.randint(1, 12), rng.randint(1, 28))
        patients.append(clinic.save('admin', 'patients', dict(code=f'SYN-{i+1:03}', name=name, dob=dob.isoformat(), contact=f'patient{i+1:03}@example.com', registered=(today-timedelta(days=rng.randint(90, 700))).isoformat())))
    specialties = [('GP', 'General practice'), ('Nurse', 'Primary care'), ('Physiotherapist', 'Musculoskeletal care'), ('Dietitian', 'Nutrition'), ('Pharmacist', 'Medication review'), ('Nurse', 'Diabetes care'), ('GP', 'Older adult care'), ('Nurse', 'Respiratory care'), ('Clinician', 'Preventive care'), ('Clinician', 'Mental wellbeing')]
    staff = []
    for i in range(100):
        role, specialty = specialties[i % len(specialties)]
        name = f'{first[(i+3)%12]} {last[(i//12+3)%10]}'
        staff.append(clinic.save('admin', 'professionals', dict(code=f'STAFF-{i+1:03}', name=name, role=role, specialism=specialty)))
    topics = ['General health', 'Blood pressure', 'Diabetes', 'Asthma', 'Medication', 'Nutrition', 'Mobility', 'Sleep', 'Wellbeing', 'Smoking cessation', 'Allergy', 'Skin health', 'Heart health', 'Weight management', 'Travel health', 'Older adult care', 'Respiratory health', 'Joint health', 'Preventive care', 'Recovery']
    services = []
    for topic in topics:
        for suffix, duration in [('consultation', 20), ('follow-up', 15), ('assessment', 30), ('review', 20), ('advice', 15)]:
            services.append(clinic.save('admin', 'services', dict(name=f'{topic} {suffix}', duration=duration)))
    for i in range(400):
        day = today + timedelta(days=i//8 - 35)
        start = datetime.combine(day, datetime.min.time()) + timedelta(hours=9, minutes=45*(i%8))
        status = ('cancelled' if i%13==0 else 'no_show' if i%17==0 else 'completed') if day < today else ('cancelled' if i%13==0 else 'booked')
        appointment = clinic.save('admin', 'appointments', dict(patient_id=patients[i%110], professional_id=staff[i%95], service_id=services[i%95], starts=start.isoformat(timespec='minutes'), status=status))
        if status == 'completed' and i%10 != 0:
            outcome = ['Review complete', 'Routine assessment complete', 'Follow-up recommended', 'Advice provided'][i%4]
            notes = ['Visit completed and record updated.', 'Assessment recorded.', 'Follow-up to be arranged.', 'Visit summary recorded.'][i%4]
            clinic.save('admin', 'appointment_records', dict(appointment_id=appointment, outcome=outcome, notes=notes, follow_up=(day+timedelta(days=28)).isoformat() if i%4==2 else ''))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', default=str(Path(__file__).with_name('riverside.sqlite')))
    args = parser.parse_args()
    repo = Repository(args.db)
    seed(repo)
    print(repo.overview()[0])
