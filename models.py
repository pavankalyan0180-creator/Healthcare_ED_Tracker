from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class LabRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    test_name = db.Column(db.String(100), nullable=False)
    priority = db.Column(db.String(20), default='Routine')
    status = db.Column(db.String(20), default='Pending')
    results = db.Column(db.Text)
    requested_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime)
    clinical_notes = db.Column(db.Text)
    specimen = db.Column(db.String(50))
    external_order_id = db.Column(db.String(100))
    department = db.Column(db.String(50))
    reported_by = db.Column(db.String(100))

class RadiologyRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    scan_type = db.Column(db.String(50), nullable=False)  # CT, MRI, X-Ray, etc.
    body_part = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(20), default='Pending')
    priority = db.Column(db.String(20), default='Routine')
    results = db.Column(db.Text)
    dicom_file = db.Column(db.String(200))  # Path to DICOM file
    requested_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime)
    clinical_notes = db.Column(db.Text)
    external_request_id = db.Column(db.String(100))
    department = db.Column(db.String(50))
    reported_by = db.Column(db.String(100))

class Bed(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bed_number = db.Column(db.String(20), unique=True, nullable=False)
    color_zone = db.Column(db.String(20), nullable=False)  # red, orange, blue, green
    bed_type = db.Column(db.String(20), default='standard')  # standard or additional
    condition_type = db.Column(db.String(20), default='normal')  # critical, emergency, observational, normal
    is_occupied = db.Column(db.Boolean, default=False)
    current_patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=True)
    department = db.Column(db.String(50), nullable=True)

class ClinicalNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    text = db.Column(db.Text, nullable=False)

class OutcomeDocument(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    outcome_type = db.Column(db.String(20), nullable=False)  # discharged, dead, lama, referred
    document_data = db.Column(db.JSON, nullable=False)  # Store all form data
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(100), nullable=False)
    
    # Relationship with Patient
    patient = db.relationship('Patient', back_populates='outcome_documents')
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    note_type = db.Column(db.String(50), default='general')  # general, progress, procedure, etc.
    priority = db.Column(db.String(20), default='normal')  # normal, urgent, critical
    created_by = db.Column(db.String(120), nullable=True)

class Diagnosis(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    text = db.Column(db.String(500), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    updated_by = db.Column(db.String(120), nullable=True)

class Equipment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)  # Monitoring, Respiratory, etc.
    status = db.Column(db.String(20), default='available')  # available, in-use, maintenance, broken
    location = db.Column(db.String(100))
    last_maintenance = db.Column(db.DateTime)
    next_maintenance = db.Column(db.DateTime)
    assigned_to = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=True)
    assigned_at = db.Column(db.DateTime)
    notes = db.Column(db.Text)
    serial_number = db.Column(db.String(100), unique=True)
    model = db.Column(db.String(100))
    manufacturer = db.Column(db.String(100))
    purchase_date = db.Column(db.DateTime)
    warranty_expiry = db.Column(db.DateTime)
    maintenance_history = db.Column(db.Text)  # JSON string containing maintenance history

class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    uhid = db.Column(db.String(50), unique=True)
    admission_date = db.Column(db.DateTime, default=datetime.utcnow)
    discharge_date = db.Column(db.DateTime, nullable=True)
    zone = db.Column(db.String(20), nullable=True)
    lab_requests = db.relationship('LabRequest', backref='patient', lazy=True)
    radiology_requests = db.relationship('RadiologyRequest', backref='patient', lazy=True)
    outcome_documents = db.relationship('OutcomeDocument', back_populates='patient', lazy=True)
    admitted = db.Column(db.Boolean, default=True)
    outcome = db.Column(db.String(50), nullable=True)  # discharged, dead, referred, lama
    outcome_date = db.Column(db.DateTime, nullable=True)  # Date/time of outcome
    disposition = db.Column(db.String(50), nullable=True)
    workflow_status = db.Column(db.String(50), default='waiting')
    created_by = db.Column(db.String(120), nullable=True)  # User who created the patient
    department = db.Column(db.String(120), default="Emergency")
    doctor_assigned = db.Column(db.String(120), nullable=True)
    status_color = db.Column(db.String(20), default="red")  # red/orange/blue/green
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
