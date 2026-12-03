PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, dob TEXT NOT NULL, contact TEXT NOT NULL, registered TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS professionals(id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, role TEXT NOT NULL, specialism TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, duration INTEGER NOT NULL CHECK(duration BETWEEN 5 AND 120));
CREATE TABLE IF NOT EXISTS appointments(id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE RESTRICT, professional_id INTEGER NOT NULL REFERENCES professionals(id) ON DELETE RESTRICT, service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE RESTRICT, starts TEXT NOT NULL, ends TEXT NOT NULL CHECK(ends>starts), status TEXT NOT NULL CHECK(status IN ('booked','completed','cancelled','no_show')));
CREATE TABLE IF NOT EXISTS appointment_records(id INTEGER PRIMARY KEY, appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id) ON DELETE RESTRICT, outcome TEXT NOT NULL, notes TEXT NOT NULL, follow_up TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, salt TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','reader')));
CREATE INDEX IF NOT EXISTS idx_appt_prof_start ON appointments(professional_id,starts);
CREATE INDEX IF NOT EXISTS idx_appt_patient_start ON appointments(patient_id,starts);
CREATE TRIGGER IF NOT EXISTS no_overlap_insert BEFORE INSERT ON appointments WHEN NEW.status <> 'cancelled' AND EXISTS(SELECT 1 FROM appointments a WHERE a.status<>'cancelled' AND (a.professional_id=NEW.professional_id OR a.patient_id=NEW.patient_id) AND a.starts<NEW.ends AND a.ends>NEW.starts) BEGIN SELECT RAISE(ABORT,'Appointment overlap'); END;
CREATE TRIGGER IF NOT EXISTS no_overlap_update BEFORE UPDATE ON appointments WHEN NEW.status <> 'cancelled' AND EXISTS(SELECT 1 FROM appointments a WHERE a.id<>NEW.id AND a.status<>'cancelled' AND (a.professional_id=NEW.professional_id OR a.patient_id=NEW.patient_id) AND a.starts<NEW.ends AND a.ends>NEW.starts) BEGIN SELECT RAISE(ABORT,'Appointment overlap'); END;
CREATE TRIGGER IF NOT EXISTS record_completed_insert BEFORE INSERT ON appointment_records WHEN (SELECT status FROM appointments WHERE id=NEW.appointment_id)<>'completed' BEGIN SELECT RAISE(ABORT,'Record requires completed appointment'); END;
CREATE TRIGGER IF NOT EXISTS record_completed_update BEFORE UPDATE ON appointment_records WHEN (SELECT status FROM appointments WHERE id=NEW.appointment_id)<>'completed' BEGIN SELECT RAISE(ABORT,'Record requires completed appointment'); END;
CREATE TRIGGER IF NOT EXISTS protect_record_status BEFORE UPDATE OF status ON appointments WHEN NEW.status<>'completed' AND EXISTS(SELECT 1 FROM appointment_records WHERE appointment_id=OLD.id) BEGIN SELECT RAISE(ABORT,'Appointment has a record'); END;

CREATE TRIGGER IF NOT EXISTS protect_recorded_appointment BEFORE UPDATE ON appointments
WHEN EXISTS(SELECT 1 FROM appointment_records WHERE appointment_id=OLD.id)
AND (NEW.patient_id<>OLD.patient_id OR NEW.professional_id<>OLD.professional_id OR NEW.service_id<>OLD.service_id OR NEW.starts<>OLD.starts OR NEW.ends<>OLD.ends)
BEGIN SELECT RAISE(ABORT,'Recorded appointment details are locked'); END;
CREATE TRIGGER IF NOT EXISTS protect_record_link BEFORE UPDATE OF appointment_id ON appointment_records
WHEN NEW.appointment_id<>OLD.appointment_id
BEGIN SELECT RAISE(ABORT,'Outcome appointment link is locked'); END;
CREATE TRIGGER IF NOT EXISTS validate_followup_insert BEFORE INSERT ON appointment_records
WHEN NEW.follow_up IS NOT NULL AND NEW.follow_up < (SELECT substr(starts,1,10) FROM appointments WHERE id=NEW.appointment_id)
BEGIN SELECT RAISE(ABORT,'Follow-up before appointment'); END;
CREATE TRIGGER IF NOT EXISTS validate_followup_update BEFORE UPDATE ON appointment_records
WHEN NEW.follow_up IS NOT NULL AND NEW.follow_up < (SELECT substr(starts,1,10) FROM appointments WHERE id=NEW.appointment_id)
BEGIN SELECT RAISE(ABORT,'Follow-up before appointment'); END;
