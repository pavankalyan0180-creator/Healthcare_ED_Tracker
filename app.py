from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, abort, jsonify, make_response
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta, UTC
from werkzeug.security import generate_password_hash, check_password_hash
import os
from werkzeug.utils import secure_filename
import click
from flask.cli import with_appcontext
import requests
from models import (
    Patient, LabRequest, RadiologyRequest, Bed, ClinicalNote,
    Diagnosis, Equipment, OutcomeDocument
)
from flask_wtf.csrf import CSRFProtect
from flask_migrate import Migrate
from analytics import calculate_patient_analytics
from deploy_config import get_database_url, get_upload_folder

# Service URLs
LAB_SERVICE_URL = os.environ.get("LAB_SERVICE_URL", "http://localhost:8001")
RAD_SERVICE_URL = os.environ.get("RAD_SERVICE_URL", "http://localhost:8002")

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.debug = os.environ.get("FLASK_DEBUG", "0") == "1"
app.secret_key = os.environ.get("SECRET_KEY", "change_this_secret")

# Initialize CSRF protection
csrf = CSRFProtect(app)
app.config['SQLALCHEMY_DATABASE_URI'] = get_database_url()
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = get_upload_folder()
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
migrate = Migrate(app, db)

# Register the blueprints
from api import api_bp
app.register_blueprint(api_bp)

from services import services_bp
app.register_blueprint(services_bp)

@app.route('/patient-analytics')
@login_required
def patient_analytics():
    time_range = request.args.get('time_range', '30')
    zone_filter = request.args.get('zone_filter', 'all')
    
    try:
        time_range_days = int(time_range)
    except ValueError:
        time_range_days = 30
    
    analytics_data = calculate_patient_analytics(
        db=db,
        Patient=Patient,
        time_range_days=time_range_days,
        zone_filter=zone_filter
    )
    
    return render_template('patient_analytics.html', **analytics_data)

@app.route('/user-management')
@login_required
def user_management():
    # Check if user is HOD
    if current_user.role != 'HOD':
        flash('Access denied. Only HOD can access user management.', 'danger')
        return redirect(url_for('dashboard'))
        
    return render_template('user_management.html')

def init_db():
    """Initialize the database."""
    with app.app_context():
        db.create_all()
        print('Initialized the database.')

@app.route("/patient/<int:patient_id>/update_diagnosis", methods=['POST'])
def update_diagnosis(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    diagnosis_text = request.form.get('diagnosis')
    notes_text = request.form.get('notes')
    print(f"[DEBUG] Diagnosis received from form: '{diagnosis_text}', notes: '{notes_text}'")
    # Save to Diagnosis table
    if diagnosis_text:
        from datetime import datetime
        new_diag = Diagnosis(patient_id=patient.id, text=diagnosis_text, notes=notes_text, date=datetime.utcnow())
        db.session.add(new_diag)
        patient.final_diagnosis = diagnosis_text
        patient.diagnosis_date = datetime.utcnow()
        db.session.commit()
        db.session.refresh(patient)
        flash('Diagnosis added.', 'success')
    else:
        flash('No diagnosis entered.', 'warning')
    return redirect(url_for('patient_profile', patient_id=patient_id))

@app.route("/patient/<int:patient_id>/prescriptions")
@login_required
def patient_prescriptions(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    active_prescriptions = Prescription.query.filter_by(
        patient_id=patient_id, 
        status='active'
    ).order_by(Prescription.prescribed_at.desc()).all()
    
    completed_prescriptions = Prescription.query.filter_by(
        patient_id=patient_id, 
        status='completed'
    ).order_by(Prescription.prescribed_at.desc()).all()
    
    drugs = Drug.query.filter_by(is_active=True).order_by(Drug.name).all()
    
    return render_template(
        "prescriptions.html",
        patient=patient,
        active_prescriptions=active_prescriptions,
        completed_prescriptions=completed_prescriptions,
        drugs=drugs
    )

@app.route("/patient/<int:patient_id>/prescriptions/new", methods=['POST'])
@login_required
def new_prescription(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    
    prescription = Prescription(
        patient=patient,
        prescribed_by=current_user.username,
        diagnosis=request.form.get('diagnosis'),
        notes=request.form.get('notes')
    )
    db.session.add(prescription)
    
    # Handle prescription items (free text entry)
    drug_names = request.form.getlist('drug_name[]')
    dosages = request.form.getlist('dosage[]')
    frequencies = request.form.getlist('frequency[]')
    durations = request.form.getlist('duration[]')
    instructions = request.form.getlist('instructions[]')

    for i in range(len(drug_names)):
        item = PrescriptionItem(
            prescription=prescription,
            drug_name=drug_names[i],
            dosage=dosages[i],
            frequency=frequencies[i],
            duration=durations[i],
            instructions=instructions[i]
        )
        db.session.add(item)
    
    db.session.commit()
    flash('Prescription created successfully.', 'success')
    return redirect(url_for('patient_prescriptions', patient_id=patient_id))

@app.route("/patient/<int:patient_id>/prescriptions/<int:prescription_id>/edit", methods=["POST"])
@login_required
def edit_prescription(patient_id, prescription_id):
    prescription = Prescription.query.get_or_404(prescription_id)
    if prescription.patient_id != patient_id:
        abort(403)

    # Update main prescription details
    prescription.diagnosis = request.form.get('diagnosis')
    prescription.notes = request.form.get('notes')

    # Update prescription items
    item_ids = request.form.getlist('item_id[]')
    drug_names = request.form.getlist('drug_name[]')
    dosages = request.form.getlist('dosage[]')
    frequencies = request.form.getlist('frequency[]')
    durations = request.form.getlist('duration[]')
    instructions = request.form.getlist('instructions[]')

    for i in range(len(item_ids)):
        item_id = item_ids[i]
        item = PrescriptionItem.query.get(item_id)
        if item and item.prescription_id == prescription.id:
            item.drug_name = drug_names[i]
            item.dosage = dosages[i]
            item.frequency = frequencies[i]
            item.duration = durations[i]
            item.instructions = instructions[i]

    db.session.commit()
    flash('Prescription updated successfully!', 'success')
    return redirect(url_for('patient_prescriptions', patient_id=patient_id))

@app.route("/patient/<int:patient_id>/prescriptions/<int:prescription_id>/complete", methods=['POST'])
@login_required
def complete_prescription(patient_id, prescription_id):
    prescription = Prescription.query.get_or_404(prescription_id)
    if prescription.patient_id != patient_id:
        abort(403)
    
    prescription.status = 'completed'
    db.session.commit()
    flash('Prescription marked as completed.', 'success')
    return redirect(url_for('patient_prescriptions', patient_id=patient_id))

@app.route("/drugs/new", methods=['POST'])
@login_required
def new_drug():
    drug = Drug(
        name=request.form.get('name'),
        generic_name=request.form.get('generic_name'),
        drug_class=request.form.get('drug_class'),
        form=request.form.get('form'),
        strength=request.form.get('strength')
    )
    db.session.add(drug)
    db.session.commit()
    flash('Drug added successfully.', 'success')
    return redirect(url_for('patient_prescriptions', patient_id=request.form.get('patient_id')))





# Test route for lab functionality
@app.route("/lab_test")
@login_required
def lab_test():
    return render_template('lab_test.html')

# API routes for lab and radiology
@app.route("/api/lab_results/<int:request_id>")
@login_required
def get_lab_results(request_id):
    lab_request = LabRequest.query.get_or_404(request_id)
    return jsonify({
        'results': lab_request.results,
        'reported_by': lab_request.reported_by,
        'completed_at': lab_request.completed_at.isoformat() if lab_request.completed_at else None
    })

@app.route("/api/radiology_results/<int:request_id>")
@login_required
def get_radiology_results(request_id):
    rad_request = RadiologyRequest.query.get_or_404(request_id)
    return jsonify({
        'results': rad_request.results,
        'dicom_file': rad_request.dicom_file,
        'reported_by': rad_request.reported_by,
        'completed_at': rad_request.completed_at.isoformat() if rad_request.completed_at else None
    })

@app.route("/api/cancel_lab_request/<int:request_id>", methods=['POST'])
@login_required
def cancel_lab_request(request_id):
    lab_request = LabRequest.query.get_or_404(request_id)
    if lab_request.status != 'Pending':
        abort(400, description="Can only cancel pending requests")
    
    lab_request.status = 'Cancelled'
    db.session.commit()
    
    try:
        requests.post(f"{LAB_SERVICE_URL}/api/orders/{lab_request.external_order_id}/cancel")
    except:
        pass  # Best effort notification
    
    return '', 204

@app.route("/api/cancel_radiology_request/<int:request_id>", methods=['POST'])
@login_required
def cancel_radiology_request(request_id):
    rad_request = RadiologyRequest.query.get_or_404(request_id)
    if rad_request.status != 'Pending':
        abort(400, description="Can only cancel pending requests")
    
    rad_request.status = 'Cancelled'
    db.session.commit()
    
    try:
        requests.post(f"{RAD_SERVICE_URL}/api/orders/{rad_request.external_request_id}/cancel")
    except:
        pass  # Best effort notification
    
    return '', 204

# Flask-Login setup
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


# Custom template filters
def humanize_datetime(value):
    if not value:
        return ''
    now = datetime.now(UTC)
    # Ensure both datetimes are timezone-aware for subtraction
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    delta = now - value
    
    if delta.days < 0:
        # Future date
        if delta.days > -1:
            hours = abs(delta.seconds // 3600)
            if hours == 0:
                minutes = abs(delta.seconds % 3600) // 60
                if minutes == 0:
                    return 'in a few seconds'
                return f'in {minutes} minute{"s" if minutes != 1 else ""}'
            return f'in {hours} hour{"s" if hours != 1 else ""}'
        if delta.days > -7:
            return f'in {abs(delta.days)} day{"s" if abs(delta.days) != 1 else ""}'
        return value.strftime('%Y-%m-%d %H:%M')
    
    if delta.days == 0:
        if delta.seconds < 60:
            return 'just now'
        if delta.seconds < 3600:
            minutes = delta.seconds // 60
            return f'{minutes} minute{"s" if minutes != 1 else ""} ago'
        hours = delta.seconds // 3600
        return f'{hours} hour{"s" if hours != 1 else ""} ago'
    if delta.days == 1:
        return 'yesterday'
    if delta.days < 7:
        return f'{delta.days} days ago'
    return value.strftime('%Y-%m-%d %H:%M')

def datetimeformat(value, format='%d-%b-%Y %I:%M %p'):
    from datetime import datetime
    if not value:
        return ''
    try:
        # If value is already a datetime object
        if isinstance(value, datetime):
            return value.strftime(format)
        # If value is a string, try to parse
        return datetime.fromisoformat(value).strftime(format)
    except Exception:
        return value

app.jinja_env.filters['humanize'] = humanize_datetime
app.jinja_env.filters['datetime'] = lambda x: x.strftime('%Y-%m-%d %H:%M')
app.jinja_env.filters['datetimeformat'] = datetimeformat

# Constants for bed management
BED_ZONES = ['red', 'orange', 'blue', 'green']
BED_CONDITIONS = ['critical', 'emergency', 'observational', 'normal']
BED_TYPES = ['standard', 'additional']
USER_ROLES = ['HOD', 'Nurse', 'Emo', 'Specialist']
WORKFLOW_STATUSES = ['waiting', 'admitted', 'in_progress', 'ready_for_discharge', 'discharged']

# Models (simple, clear)
class Diagnosis(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    text = db.Column(db.String(500), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    date = db.Column(db.DateTime, default=datetime.utcnow)

class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    uhid = db.Column(db.String(50), nullable=True)
    name = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer)
    gender = db.Column(db.String(20))
    marital_status = db.Column(db.String(20), nullable=True)
    nationality = db.Column(db.String(50), nullable=True)
    religion = db.Column(db.String(50), nullable=True)
    address = db.Column(db.String(200), nullable=True)
    phone = db.Column(db.String(30))
    occupation = db.Column(db.String(100), nullable=True)
    workplace = db.Column(db.String(100), nullable=True)
    smoking = db.Column(db.String(10), nullable=True)
    alcohol = db.Column(db.String(10), nullable=True)
    medical_history = db.Column(db.Text, nullable=True)
    family_history = db.Column(db.Text, nullable=True)
    chief_complaints = db.Column(db.Text, nullable=True)
    blood_group = db.Column(db.String(10))
    arrival_mode = db.Column(db.String(30))  # Walk-in, Ambulance, Referred
    referring_doctor = db.Column(db.String(120), nullable=True)
    reason = db.Column(db.String(200))
    family_details = db.Column(db.String(500))
    department = db.Column(db.String(120), default="Emergency")
    doctor_assigned = db.Column(db.String(120), nullable=True)
    status_color = db.Column(db.String(20), default="red")  # red/orange/blue/green
    admitted = db.Column(db.Boolean, default=True)
    outcome = db.Column(db.String(50), nullable=True)  # discharged, dead, referred, lama
    bed_id = db.Column(db.Integer, db.ForeignKey('bed.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Vitals
    temperature = db.Column(db.Float, nullable=True)
    pulse_rate = db.Column(db.Integer, nullable=True)
    blood_pressure = db.Column(db.String(20), nullable=True)
    respiratory_rate = db.Column(db.Integer, nullable=True)
    oxygen_saturation = db.Column(db.Integer, nullable=True)
    consciousness = db.Column(db.String(50), nullable=True)  # AVPU scale
    last_vitals_update = db.Column(db.DateTime, nullable=True)

    notes = db.relationship("ClinicalNote", backref="patient", cascade="all, delete-orphan")
    labs = db.relationship("LabReport", backref="patient", cascade="all, delete-orphan")
    boarding_alerts = db.relationship("BoardingAlert", backref="patient", cascade="all, delete-orphan")
    discharge_checklist = db.relationship("DischargeChecklist", backref="patient", uselist=False)
    workflow_steps = db.relationship("WorkflowStep", backref="patient", cascade="all, delete-orphan")
    prescriptions = db.relationship("Prescription", backref="patient", cascade="all, delete-orphan")
    diagnoses = db.relationship("Diagnosis", backref="patient", cascade="all, delete-orphan")

    # Additional fields for tracking
    waiting_since = db.Column(db.DateTime, nullable=True)  # For boarding alerts
    expected_discharge_date = db.Column(db.DateTime, nullable=True)
    workflow_status = db.Column(db.String(50), default='waiting')  # from WORKFLOW_STATUSES
    assigned_staff = db.Column(db.String(100), nullable=True)  # Username of primary staff member
    final_diagnosis = db.Column(db.String(200), nullable=True)  # Final diagnosis text
    diagnosis_date = db.Column(db.DateTime, nullable=True)  # When the diagnosis was made

class Bed(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bed_number = db.Column(db.String(20), unique=True, nullable=False)
    color_zone = db.Column(db.String(20), nullable=False)  # red, orange, blue, green
    bed_type = db.Column(db.String(20), default='standard')  # standard or additional
    condition_type = db.Column(db.String(20), default='normal')  # critical, emergency, observational, normal
    is_available = db.Column(db.Boolean, default=True)
    is_active = db.Column(db.Boolean, default=True)  # for soft deletion instead of hard deletion
    notes = db.Column(db.Text, nullable=True)  # for any special instructions or notes about the bed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_modified = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    patient = db.relationship('Patient', backref='bed', uselist=False)

class Equipment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    equipment_type = db.Column(db.String(100), nullable=False)  # e.g., Ventilator, IV Pump
    status = db.Column(db.String(50), default='available')  # available, in_use, maintenance
    location = db.Column(db.String(100), nullable=True)  # e.g., Red Zone, Storage
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=True)
    bed_id = db.Column(db.Integer, db.ForeignKey('bed.id'), nullable=True)
    last_checked = db.Column(db.DateTime, default=datetime.utcnow)
    notes = db.Column(db.Text, nullable=True)

    patient = db.relationship('Patient', backref='equipments')
    bed = db.relationship('Bed', backref='equipments')

class ClinicalNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'))
    author_role = db.Column(db.String(80))  # HOD, Nurse, EMO, Specialist
    author_name = db.Column(db.String(120), nullable=True)
    note_type = db.Column(db.String(50), nullable=True)
    priority = db.Column(db.String(20), nullable=True)
    content = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class LabReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'))
    filename = db.Column(db.String(300))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    note = db.Column(db.String(300), nullable=True)
    is_critical = db.Column(db.Boolean, default=False)
    test_type = db.Column(db.String(100))
    results = db.Column(db.Text)
    reviewed = db.Column(db.Boolean, default=False)

class BoardingAlert(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'))
    alert_type = db.Column(db.String(50))  # waiting_for_bed, delayed_admission, long_wait
    severity = db.Column(db.String(20))  # normal, warning, critical
    message = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    resolved = db.Column(db.Boolean, default=False)
    resolved_at = db.Column(db.DateTime, nullable=True)

class ClinicalGuideline(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100))  # triage, resuscitation, general_care, etc.
    content = db.Column(db.Text)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow)
    department = db.Column(db.String(100))
    priority = db.Column(db.Integer, default=0)



# LabRequest model for lab requesting/reporting
class Drug(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    generic_name = db.Column(db.String(200))
    drug_class = db.Column(db.String(100))
    form = db.Column(db.String(50))  # tablet, syrup, injection, etc.
    strength = db.Column(db.String(50))  # e.g., 500mg, 10ml, etc.
    created_at = db.Column(db.DateTime, default=datetime.now(UTC))
    is_active = db.Column(db.Boolean, default=True)
    prescriptions = db.relationship('PrescriptionItem', backref='drug', lazy=True)

class Prescription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    prescribed_by = db.Column(db.String(100), nullable=False)
    prescribed_at = db.Column(db.DateTime, default=datetime.now(UTC))
    diagnosis = db.Column(db.String(500))
    notes = db.Column(db.Text)
    status = db.Column(db.String(20), default='active')  # active, completed, cancelled
    items = db.relationship('PrescriptionItem', backref='prescription', lazy=True, cascade="all, delete-orphan")

class PrescriptionItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    prescription_id = db.Column(db.Integer, db.ForeignKey('prescription.id'), nullable=False)
    drug_id = db.Column(db.Integer, db.ForeignKey('drug.id'), nullable=True)  # Now nullable
    drug_name = db.Column(db.String(200), nullable=True)  # Free-text drug name
    dosage = db.Column(db.String(50), nullable=True)  # e.g., "1 tablet"
    frequency = db.Column(db.String(50), nullable=True)  # e.g., "twice daily"
    duration = db.Column(db.String(50))  # e.g., "5 days"
    instructions = db.Column(db.Text)  # e.g., "Take after meals"
    created_at = db.Column(db.DateTime, default=datetime.now(UTC))

class LabRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'))
    test_name = db.Column(db.String(120), nullable=False)
    priority = db.Column(db.String(20), default='Routine')
    requested_at = db.Column(db.DateTime, default=datetime.utcnow)
    result = db.Column(db.Text, nullable=True)
    reported_at = db.Column(db.DateTime, nullable=True)
    patient = db.relationship('Patient', backref=db.backref('lab_requests', cascade='all, delete-orphan'))

class DischargeChecklist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'))
    medication_reconciliation = db.Column(db.Boolean, default=False)
    followup_scheduled = db.Column(db.Boolean, default=False)
    prescriptions_provided = db.Column(db.Boolean, default=False)
    patient_educated = db.Column(db.Boolean, default=False)
    transportation_arranged = db.Column(db.Boolean, default=False)
    documentation_complete = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    completed_at = db.Column(db.DateTime, nullable=True)
    notes = db.Column(db.Text)

class UserRole(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(50))  # from USER_ROLES
    department = db.Column(db.String(100))
    permissions = db.Column(db.Text)  # JSON string of permissions

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(UserRole, int(user_id))

class WorkflowStep(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'))
    step_name = db.Column(db.String(100))
    status = db.Column(db.String(50))  # from WORKFLOW_STATUSES
    assigned_to = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    completed_at = db.Column(db.DateTime, nullable=True)
    notes = db.Column(db.Text)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role')
        
        user = UserRole.query.filter_by(username=username, role=role).first()
        
        if user and user.check_password(password):
            login_user(user)
            # Record login in user_sessions
            from user_stats import update_user_session
            update_user_session(username, login=True)
            flash('Logged in successfully!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        else:
            flash('Invalid username, role or password', 'danger')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        role = request.form.get('role')
        department = request.form.get('department')
        
        if password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return render_template('register.html')
        
        if UserRole.query.filter_by(username=username).first():
            flash('Username already exists!', 'danger')
            return render_template('register.html')
        
        user = UserRole(
            username=username,
            role=role,
            department=department
        )
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    if current_user.is_authenticated:
        # Record logout in user_sessions
        from user_stats import update_user_session
        update_user_session(current_user.username, login=False)
    logout_user()
    return redirect(url_for('login'))

# Helper: initialize 17 beds if not present with specific zone assignments
def init_beds():
    """Initialize 17 standard beds across four zones."""
    with app.app_context():
        # First, clean up any existing beds
        Bed.query.delete()
        db.session.commit()

        # Create all 17 standard beds
        beds = []

        # Define zone configurations
        zone_configs = [
            # (start_num, end_num, zone, condition_type)
            (1, 6, 'red', 'critical'),      # Red Zone: Beds 1-5
            (6, 10, 'orange', 'emergency'), # Orange Zone: Beds 6-9
            (10, 14, 'blue', 'observational'), # Blue Zone: Beds 10-13
            (14, 18, 'green', 'normal')     # Green Zone: Beds 14-17
        ]

        print("Initializing standard beds...")
        zone_prefix = {'red': 'R', 'orange': 'O', 'blue': 'B', 'green': 'G'}
        for start_num, end_num, zone, condition in zone_configs:
            prefix = zone_prefix[zone]
            for idx, i in enumerate(range(start_num, end_num), 1):
                bed = Bed(
                    bed_number=f"{prefix}{idx}",
                    color_zone=zone,
                    bed_type="standard",
                    condition_type=condition,
                    is_available=True,
                    is_active=True,
                    notes=f"Standard {zone.title()} Zone Bed"
                )
                beds.append(bed)
                print(f"Created {bed.bed_number} in {zone} zone")

        db.session.bulk_save_objects(beds)
        db.session.commit()
        print(f"Successfully initialized {len(beds)} standard beds")
        
        db.session.bulk_save_objects(beds)
        db.session.commit()

# Utility to find appropriate bed based on patient status
def assign_bed_to_patient(patient):
    # Use the selected triage status (status_color) for zone and condition_type
    target_zone = patient.status_color or 'green'
    triage_to_condition = {
        'red': 'critical',
        'orange': 'emergency',
        'blue': 'observational',
        'green': 'normal'
    }
    target_condition = triage_to_condition.get(target_zone, 'normal')

    # 1. Try to find a bed in the correct zone and with matching condition
    bed = Bed.query.filter_by(is_available=True, color_zone=target_zone, condition_type=target_condition).first()

    # 2. If not found, try any available bed in the correct zone
    if not bed:
        bed = Bed.query.filter_by(is_available=True, color_zone=target_zone).first()

    # 3. If still not found, try other zones (prefer matching condition first)
    if not bed:
        zones = ['red', 'orange', 'blue', 'green']
        for zone in zones:
            if zone == target_zone:
                continue
            # Try matching condition in other zones
            bed = Bed.query.filter_by(is_available=True, color_zone=zone, condition_type=target_condition).first()
            if bed:
                break
        # If still not found, try any available bed in other zones
        if not bed:
            for zone in zones:
                if zone == target_zone:
                    continue
                bed = Bed.query.filter_by(is_available=True, color_zone=zone).first()
                if bed:
                    break

    if bed:
        bed.is_available = False
        patient.bed = bed
        db.session.commit()
        return bed
    return None

# High-urgency reasons set for alerts
HIGH_URGENCY_REASONS = {"accident", "cardiac arrest", "respiratory failure", "stroke", "severe trauma", "overdose", "snake bite"}

@app.route("/")
@login_required
def home():
    # show highlights and quick actions
    recent = Patient.query.order_by(Patient.created_at.desc()).limit(8).all()
    return render_template("home.html", recent=recent)

@app.route("/dashboard")
@login_required
def dashboard():
    from datetime import datetime, timedelta
    from user_sessions import get_user_session, get_user_work_summary, get_user_sessions
    # User Analytics Range
    analytics_range = request.args.get('analytics_range', 'week')
    now = datetime.utcnow()
    if analytics_range == 'week':
        range_start = now - timedelta(days=now.weekday())  # Start of week (Monday)
        range_end = range_start + timedelta(days=6)
    elif analytics_range == 'month':
        range_start = now.replace(day=1)
        # Get last day of month
        if now.month == 12:
            range_end = now.replace(year=now.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            range_end = now.replace(month=now.month + 1, day=1) - timedelta(days=1)
    elif analytics_range == 'year':
        range_start = now.replace(month=1, day=1)
        range_end = now.replace(month=12, day=31)
    elif analytics_range == 'custom':
        # For simplicity, use last 7 days as custom (can be extended to use date pickers)
        range_start = now - timedelta(days=7)
        range_end = now
    else:
        range_start = now - timedelta(days=7)
        range_end = now
    # Get all users
    users = db.session.query(UserRole).all()
    # Get all emergency department users
    emergency_users = [u for u in users if u.department and u.department.lower() == 'emergency']
    
    # Get filters
    staff_role_filter = request.args.get('staff_role_filter', 'all')
    staff_search = request.args.get('staff_search', '').strip().lower()
    
    # First apply role filter if specified
    filtered_emergency_users = emergency_users
    if staff_role_filter != 'all':
        filtered_emergency_users = [u for u in filtered_emergency_users 
                                  if u.role and u.role.lower() == staff_role_filter.lower()]
    
    # Then apply search filter if specified
    if staff_search:
        filtered_emergency_users = [u for u in filtered_emergency_users 
                                  if staff_search in (u.username.lower() if hasattr(u, 'username') else '') 
                                  or staff_search in (u.name.lower() if hasattr(u, 'name') else '')]
    
    # Now determine working status for filtered users
    currently_working = []
    not_working = []
    
    for user in filtered_emergency_users:
        if hasattr(user, 'username'):
            # Get the latest session for this user
            sessions = get_user_sessions(user.username)
            is_working = False
            
            if sessions:
                latest_status, latest_login, latest_logout = sessions[-1]
                # Check if user is currently working:
                # 1. Must have a login time
                # 2. Either no logout time, or logout time is older than login time
                if latest_login:
                    if not latest_logout:
                        is_working = True
                    else:
                        login_dt = datetime.fromisoformat(latest_login)
                        logout_dt = datetime.fromisoformat(latest_logout)
                        if logout_dt < login_dt:
                            is_working = True
            
            # Add user to appropriate list
            if is_working:
                currently_working.append(user)
            else:
                not_working.append(user)
        else:
            not_working.append(user)
    
    # Store counts for template
    staff_counts = {
        'total': len(filtered_emergency_users),
        'working': len(currently_working),
        'not_working': len(not_working)
    }

    # User Management Table Filter
    user_search = request.args.get('user_search', '').strip().lower()
    user_role_filter = request.args.get('user_role_filter', 'all')
    date_filter = request.args.get('date_filter', '')

    # Create a separate list for User Management
    filtered_management_users = users
    if user_role_filter != 'all':
        filtered_management_users = [u for u in filtered_management_users if u.role and u.role.lower() == user_role_filter.lower()]
    if user_search:
        filtered_management_users = [u for u in filtered_management_users if user_search in (u.username.lower() if hasattr(u, 'username') else '') or user_search in (u.name.lower() if hasattr(u, 'name') else '')]

    # Per-user, per-date details for User Management
    target_date = None
    if date_filter:
        try:
            target_date = datetime.strptime(date_filter, '%Y-%m-%d').date()
        except ValueError:
            target_date = None

    for u in filtered_management_users:
        sessions = get_user_sessions(u.username) if hasattr(u, 'username') else []
        # Find session for the selected date
        login_time = None
        logout_time = None
        working_hours = 0
        for status, login, logout in sessions:
            if login and target_date and datetime.fromisoformat(login).date() == target_date:
                login_time = login
                if logout:
                    logout_time = logout
                    working_hours += max(0, (datetime.fromisoformat(logout) - datetime.fromisoformat(login)).total_seconds() / 3600)
                else:
                    # If no logout, count hours up to now
                    working_hours += max(0, (datetime.utcnow() - datetime.fromisoformat(login)).total_seconds() / 3600)
        u.login_time = login_time
        u.logout_time = logout_time
        u.working_hours = round(working_hours, 2) if working_hours else 0
        # Get patients for the selected date
        if target_date and hasattr(u, 'username'):
            start_dt = datetime.combine(target_date, datetime.min.time())
            end_dt = datetime.combine(target_date, datetime.max.time())
            
            # Get patients assigned to the user on the selected date
            daily_patients = Patient.query.filter(
                (Patient.doctor_assigned == u.username) &
                (Patient.created_at >= start_dt) &
                (Patient.created_at <= end_dt)
            ).count()
            
            u.daily_patients = daily_patients
        else:
            u.daily_patients = 0
        # Prescriptions given on that date
        if target_date:
            start_dt = datetime.combine(target_date, datetime.min.time())
            end_dt = datetime.combine(target_date, datetime.max.time())
            given_prescriptions = Prescription.query.filter(
                (Prescription.prescribed_by == u.username) &
                (Prescription.prescribed_at >= start_dt) & (Prescription.prescribed_at <= end_dt)
            ).all() if hasattr(u, 'username') else []
        else:
            given_prescriptions = []
        u.prescriptions_given = len(given_prescriptions)

    # User Analytics Filter
    analytics_search = request.args.get('user_analytics_search', '').strip().lower()
    analytics_role = request.args.get('user_analytics_role', 'all')
    
    # Create a separate list for User Analytics
    filtered_users = users
    if analytics_role != 'all':
        filtered_users = [u for u in filtered_users if u.role and u.role.lower() == analytics_role.lower()]
    if analytics_search:
        filtered_users = [u for u in filtered_users if analytics_search in (u.username.lower() if hasattr(u, 'username') else '') or analytics_search in (u.name.lower() if hasattr(u, 'name') else '')]

    # Ensure all columns have correct values using persistent session/event tracking


    from user_sessions import get_user_session, get_user_work_summary, get_user_sessions
    from datetime import datetime, timedelta
    for u in filtered_users:
        session = get_user_session(u.username) if hasattr(u, 'username') else {'status': 'Inactive', 'last_login': None, 'last_logout': None}
        u.status = session.get('status', 'Inactive')
        u.last_login = session.get('last_login', None)
        u.last_logout = session.get('last_logout', None)
        # Calculate working hours summary
        work_summary = get_user_work_summary(u.username) if hasattr(u, 'username') else {'total_hours': 0, 'working_days': 0, 'leaves': 0}
        u.hours_today = work_summary['total_hours']
        u.working_days = work_summary['working_days']
        u.leaves = work_summary['leaves']
        # Analytics for selected range
        sessions = get_user_sessions(u.username) if hasattr(u, 'username') else []
        hours_in_range = sum(
            max(0, (datetime.fromisoformat(logout) - datetime.fromisoformat(login)).total_seconds() / 3600)
            for status, login, logout in sessions
            if login and logout and datetime.fromisoformat(login) >= range_start and datetime.fromisoformat(login) <= range_end
        )
        u.analytics_hours = round(hours_in_range, 2)
        # Patients created in range
        created_patients = Patient.query.filter(
            (Patient.doctor_assigned == u.username) &
            (Patient.created_at >= range_start) & (Patient.created_at <= range_end)
        ).all() if hasattr(u, 'username') else []
        u.analytics_patients_created = len(created_patients)
        # Prescriptions given in range
        given_prescriptions = Prescription.query.filter(
            (Prescription.prescribed_by == u.username) &
            (Prescription.prescribed_at >= range_start) & (Prescription.prescribed_at <= range_end)
        ).all() if hasattr(u, 'username') else []
        u.analytics_prescriptions_given = len(given_prescriptions)

    # Calculate analytics summary totals for cards (after filtered_users is defined)
    analytics_total_hours = sum(getattr(u, 'analytics_hours', 0) for u in filtered_users)
    analytics_total_patients = sum(getattr(u, 'analytics_patients_created', 0) for u in filtered_users)
    analytics_total_prescriptions = sum(getattr(u, 'analytics_prescriptions_given', 0) for u in filtered_users)

    # Emergency Staff Overview: exclude admin/system accounts
    staff_roles = ['nurse', 'emo', 'specialist']
    emergency_users = [u for u in users if u.department and u.department.lower() == 'emergency' and u.role and u.role.lower() in staff_roles]

    # Get filter parameters
    search = request.args.get('search', '').strip()
    color_filter = request.args.get('color', 'all')
    arrival_mode_filter = request.args.get('arrival_mode', 'all')
    department_filter = request.args.get('department', 'all')
    
    # Base query
    query = Patient.query
    
    # Apply filters
    if search:
        query = query.filter(
            Patient.name.ilike(f'%{search}%') |
            Patient.reason.ilike(f'%{search}%') |
            Patient.department.ilike(f'%{search}%') |
            Patient.uhid.ilike(f'%{search}%')
        )
    if color_filter != 'all':
        query = query.filter_by(status_color=color_filter)
    if arrival_mode_filter != 'all':
        query = query.filter_by(arrival_mode=arrival_mode_filter)
    if department_filter != 'all':
        query = query.filter_by(department=department_filter)

    # Bed stats
    total_beds = Bed.query.filter_by(is_active=True).count()
    beds_occupied = Bed.query.filter_by(is_active=True, is_available=False).count()
    beds_available = Bed.query.filter_by(is_active=True, is_available=True).count()

    # Patient flow
    current_patients = Patient.query.filter_by(admitted=True).count()
    waiting_patients = Patient.query.filter_by(workflow_status='waiting').count()
    in_treatment_patients = Patient.query.filter(Patient.workflow_status.in_(['admitted', 'in_progress'])).count()

    # Priority counts for chart
    priority_counts = {
        'red': Patient.query.filter_by(status_color='red', admitted=True).count(),
        'orange': Patient.query.filter_by(status_color='orange', admitted=True).count(),
        'blue': Patient.query.filter_by(status_color='blue', admitted=True).count(),
        'green': Patient.query.filter_by(status_color='green', admitted=True).count()
    }

    # Wait time (average for patients currently waiting)
    from datetime import datetime
    waiting = Patient.query.filter_by(workflow_status='waiting').all()
    now = datetime.utcnow()
    if waiting:
        avg_wait_time = int(sum([(now - (p.waiting_since or now)).total_seconds() for p in waiting]) / 60 / len(waiting))
    else:
        avg_wait_time = 0

    # Staff on duty (example: all unique doctor_assigned for admitted patients)
    staff_on_duty = list({p.doctor_assigned for p in Patient.query.filter_by(admitted=True).all() if p.doctor_assigned})

    # Analytics snapshot
    from datetime import timedelta
    last_24h = now - timedelta(hours=24)
    admissions_24h = Patient.query.filter(Patient.created_at >= last_24h).count()
    discharges_24h = Patient.query.filter(Patient.outcome=='discharged', Patient.updated_at >= last_24h).count() if hasattr(Patient, 'updated_at') else 0
    # Avg length of stay (LOS) for discharged patients
    discharged = Patient.query.filter_by(outcome='discharged').all()
    if discharged:
        los_list = [(p.updated_at - p.created_at).total_seconds()/3600 for p in discharged if hasattr(p, 'updated_at') and p.updated_at and p.created_at]
        avg_los = round(sum(los_list)/len(los_list), 1) if los_list else 0
    else:
        avg_los = 0
    # Boarding count (patients waiting for bed > 2h)
    boarding_count = Patient.query.filter(Patient.workflow_status=='waiting', Patient.waiting_since != None).filter((now - Patient.waiting_since) > timedelta(hours=2)).count() if hasattr(Patient, 'waiting_since') else 0

    # Recent activity (last 5 admitted/discharged)
    recent_activity = []
    recent_adm = Patient.query.order_by(Patient.created_at.desc()).limit(3).all()
    for p in recent_adm:
        recent_activity.append(f"Admitted: {p.name} ({p.created_at.strftime('%b %d %H:%M')})")
    if hasattr(Patient, 'updated_at'):
        recent_dis = Patient.query.filter_by(outcome='discharged').order_by(Patient.updated_at.desc()).limit(2).all()
        for p in recent_dis:
            recent_activity.append(f"Discharged: {p.name} ({p.updated_at.strftime('%b %d %H:%M')})")

    # Get counts
    total_admitted = Patient.query.filter_by(admitted=True).count()
    total_discharged = Patient.query.filter_by(outcome='discharged').count()
    total_dead = Patient.query.filter_by(outcome='dead').count()
    total_referred = Patient.query.filter_by(outcome='referred').count()
    total_lama = Patient.query.filter_by(outcome='lama').count()

    # Get filtered patients
    patients = query.order_by(Patient.created_at.desc()).all()
    # Fix: update disposition for display
    for p in patients:
        if p.outcome in ['discharged', 'dead', 'referred', 'lama']:
            p.disposition = p.outcome
        elif p.outcome is None or p.outcome == '' or p.outcome == 'in_treatment':
            p.disposition = 'in_treatment'

    alerts = []
    for p in patients:
        if (p.status_color == 'red') or (p.reason and p.reason.lower() in HIGH_URGENCY_REASONS):
            alerts.append(p)

    # --- User Management and Staff Summary ---
    from collections import defaultdict
    users = db.session.query(UserRole).all()
    emergency_users = [u for u in users if u.department and u.department.lower() == 'emergency']
    # Simulate is_active and status (for demo, all active) using local variables
    user_status_map = {}
    for u in users:
        user_status_map[u.username] = {'is_active': True, 'status': 'Active'}
    # Staff overview by role
    role_stats = defaultdict(lambda: {'total': 0, 'working': 0, 'not_working': 0})
    for u in emergency_users:
        is_active = user_status_map.get(u.username, {}).get('is_active', True)
        role_stats[u.role]['total'] += 1
        if is_active:
            role_stats[u.role]['working'] += 1
        else:
            role_stats[u.role]['not_working'] += 1
    # Remove dummy working days/leaves logic. Already set from real session/event data above.
    # Remove dummy working hours summary logic. Already set from real session/event data above.
    # Get real-time user statistics with date range
    from user_stats import get_user_stats
    
    # Get the selected range from query parameters, default to 'week'
    range_type = request.args.get('range', 'week')
    if range_type not in ['week', 'month', 'year']:
        range_type = 'week'
    
    for u in users:
        # Get session stats (hours, status, etc.) for the selected range
        stats = get_user_stats(u.username, range_type)
        u.status = stats['status']
        u.last_login = stats['last_login']
        u.last_logout = stats['last_logout']
        u.hours_today = stats['hours_today']
        u.working_days = stats['working_days']
        u.leaves = stats['leaves']
        u.date_range = stats['date_range']
        u.expected_working_days = stats['expected_working_days']
        
        # Get patient and prescription counts
        # Count patients where user is either the creator or was assigned as doctor
        try:
            # Use SQLAlchemy if model is synced
            u.patients_created = Patient.query.filter(
                (Patient.created_by == u.username) |
                (Patient.doctor_assigned == u.username)
            ).count()
        except AttributeError:
            # Fallback to raw SQL if model is not synced
            from sqlalchemy import text
            result = db.session.execute(text("SELECT COUNT(*) FROM patient WHERE created_by = :username OR doctor_assigned = :username"), {"username": u.username})
            u.patients_created = result.scalar()
        # Get prescriptions only for the selected date
        if target_date:
            start_dt = datetime.combine(target_date, datetime.min.time())
            end_dt = datetime.combine(target_date, datetime.max.time())
            u.prescriptions_given = Prescription.query.filter(
                (Prescription.prescribed_by == u.username) &
                (Prescription.prescribed_at >= start_dt) & 
                (Prescription.prescribed_at <= end_dt)
            ).count()
        else:
            u.prescriptions_given = 0
        # ...existing code...

    return render_template("dashboard.html",
        analytics_total_hours=analytics_total_hours,
        analytics_total_patients=analytics_total_patients,
        analytics_total_prescriptions=analytics_total_prescriptions,
        total_admitted=total_admitted,
        total_discharged=total_discharged,
    # filtered_emergency_users=filtered_emergency_users,
        working_count=len(currently_working),
        not_working_count=len(not_working),
        total_dead=total_dead,
        total_referred=total_referred,
        total_lama=total_lama,
        patients=patients,
        alerts=alerts,
        total_beds=total_beds,
        beds_occupied=beds_occupied,
        beds_available=beds_available,
        current_patients=current_patients,
        waiting_patients=waiting_patients,
        in_treatment_patients=in_treatment_patients,
        avg_wait_time=avg_wait_time,
        staff_on_duty=staff_on_duty,
        admissions_24h=admissions_24h,
        discharges_24h=discharges_24h,
        avg_los=avg_los,
        boarding_count=boarding_count,
        recent_activity=recent_activity,
        priority_counts=priority_counts,
        users=users,
        emergency_users=emergency_users,
        role_stats=role_stats,
        filtered_emergency_users=filtered_emergency_users,
        filtered_emergency_users_count=len(filtered_emergency_users),
        filtered_users=filtered_users,
        filtered_management_users=filtered_management_users,
        range_start=range_start,
        range_end=range_end
    )

@app.route("/new_patient", methods=["GET", "POST"])
@login_required
def new_patient():
    arrival_reasons = [
        "Accident", "Snake bite", "Suicide attempt", "Viral disease", "Poisoning",
        "Trauma", "Cardiac arrest", "Respiratory failure", "Stroke", "Seizure",
        "Overdose", "Burns", "Allergic reaction", "Obstetric emergency",
        "Pediatric emergency", "Gastrointestinal bleed"
    ]
    doctors = ["Dr. A Kumar", "Dr. S Patel", "Dr. R Sharma", "Dr. L Fernandez"]

    if request.method == "POST":
        # Generate UHID automatically: UHID + zero-padded patient count + 1
        last_patient = Patient.query.order_by(Patient.id.desc()).first()
        next_id = (last_patient.id + 1) if last_patient else 1
        uhid = f"UHID{next_id:05d}"
        name = request.form.get("name")
        age = request.form.get("age") or None
        gender = request.form.get("gender")
        marital_status = request.form.get("marital_status")
        nationality = request.form.get("nationality")
        religion = request.form.get("religion")
        address = request.form.get("address")
        phone = request.form.get("phone")
        occupation = request.form.get("occupation")
        workplace = request.form.get("workplace")
        smoking = request.form.get("smoking")
        alcohol = request.form.get("alcohol")
        medical_history = request.form.get("medical_history")
        family_history = request.form.get("family_history")
        chief_complaints = request.form.get("chief_complaints")
        blood_group = request.form.get("blood_group")
        arrival_mode = request.form.get("arrival_mode")
        referring_doctor = request.form.get("referring_doctor") if arrival_mode == "Referred" else None
        reason = request.form.get("reason")
        family = request.form.get("family_details")
        department = request.form.get("department") or "Emergency"
        doctor_assigned = request.form.get("doctor_assigned") or None
        # Use the selected triage status as-is from the form
        color = request.form.get("status_color") or "red"

        patient = Patient(
            uhid=uhid,
            name=name,
            age=int(age) if age else None,
            gender=gender,
            marital_status=marital_status,
            nationality=nationality,
            religion=religion,
            address=address,
            phone=phone,
            occupation=occupation,
            workplace=workplace,
            smoking=smoking,
            alcohol=alcohol,
            medical_history=medical_history,
            family_history=family_history,
            chief_complaints=chief_complaints,
            blood_group=blood_group,
            arrival_mode=arrival_mode,
            referring_doctor=referring_doctor,
            reason=reason,
            family_details=family,
            department=department,
            doctor_assigned=doctor_assigned,
            status_color=color
        )
        db.session.add(patient)
        db.session.commit()

        # Auto-assign bed
        bed = assign_bed_to_patient(patient)
        if bed:
            flash(f"Patient created and assigned to {bed.bed_number}", "success")
        else:
            flash("Patient created but no beds available. Please manage beds.", "warning")

        return redirect(url_for("patient_profile", patient_id=patient.id))

    return render_template("new_patient.html", arrival_reasons=arrival_reasons, doctors=doctors)

@app.route("/patient/<int:patient_id>")
def patient_profile(patient_id):
    p = Patient.query.get_or_404(patient_id)
    return render_template("patient_profile.html", p=p)

@app.route("/patient/<int:patient_id>/outcome/document")
@login_required
def generate_outcome_document(patient_id):
    from datetime import datetime
    p = Patient.query.get_or_404(patient_id)
    outcome_type = request.args.get("outcome")
    if outcome_type == "discharged":
        return render_template("outcome_discharged.html", patient=p, now=datetime.now())
    elif outcome_type == "dead":
        return render_template("outcome_dead.html", patient=p, now=datetime.now())
    elif outcome_type == "lama":
        return render_template("outcome_lama.html", patient=p, now=datetime.now())
    elif outcome_type == "referred":
        return render_template("outcome_referred.html", patient=p)
    else:
        flash("Please select a valid outcome type.", "danger")
        return redirect(url_for("patient_profile", patient_id=patient_id))

@app.route("/patient/<int:patient_id>/outcome/view/<outcome_type>")
@login_required
def view_outcome_document(patient_id, outcome_type):
    p = Patient.query.get_or_404(patient_id)
    is_download = request.args.get('download', 'false').lower() == 'true'
    
    template_map = {
        "discharged": ("view_outcome_discharged.html", p.discharge_summary),
        "dead": ("view_outcome_dead.html", p.death_summary),
        "lama": ("view_outcome_lama.html", p.lama_summary),
        "referred": ("view_outcome_referred.html", p.referral_summary)
    }
    
    if outcome_type in template_map and template_map[outcome_type][1]:
        template, form_data = template_map[outcome_type]
        
        if is_download:
            # Import pdfkit for PDF generation
            import pdfkit
            
            # Render the template to HTML
            html = render_template(template, patient=p, form_data=form_data, download=True)
            
            # Convert HTML to PDF
            pdf = pdfkit.from_string(html, False)
            
            # Create response with PDF
            response = make_response(pdf)
            response.headers['Content-Type'] = 'application/pdf'
            response.headers['Content-Disposition'] = f'attachment; filename={outcome_type}_document.pdf'
            return response
            
        return render_template(template, patient=p, form_data=form_data, download=False)
    else:
        flash("Document not found", "danger")
        return redirect(url_for("patient_profile", patient_id=patient_id))

@app.route("/patient/<int:patient_id>/outcome/save", methods=["POST"])
@login_required
def save_outcome_document(patient_id):
    p = Patient.query.get_or_404(patient_id)
    outcome_type = request.form.get("outcome_type")
    
    # Save form data to database
    form_data = request.form.to_dict()
    
    # Remove CSRF token from form data
    form_data.pop('csrf_token', None)
    
    # Create new outcome document
    doc = OutcomeDocument(
        patient_id=patient_id,
        outcome_type=outcome_type,
        document_data=form_data,
        created_by=current_user.username
    )
    
    db.session.add(doc)
    db.session.commit()
    if outcome_type == "discharged":
        p.discharge_summary = form_data
        p.status = "Discharged"
        p.discharge_date = datetime.strptime(form_data.get('discharge_datetime'), '%Y-%m-%dT%H:%M')
    elif outcome_type == "dead":
        p.death_summary = form_data
        p.status = "Deceased"
        p.death_date = datetime.strptime(form_data.get('death_datetime'), '%Y-%m-%dT%H:%M')
    elif outcome_type == "lama":
        p.lama_summary = form_data
        p.status = "LAMA"
        p.lama_date = datetime.strptime(form_data.get('lama_datetime'), '%Y-%m-%dT%H:%M')
    elif outcome_type == "referred":
        p.referral_summary = form_data
        p.status = "Referred"
        p.referral_date = datetime.strptime(form_data.get('referral_datetime'), '%Y-%m-%dT%H:%M')
    
    try:
        db.session.commit()
        flash(f"{outcome_type.title()} document saved successfully.", "success")
        return jsonify({
            'status': 'success',
            'message': f'{outcome_type.title()} document saved successfully',
            'redirect_url': url_for('patient_profile', patient_id=patient_id)
        })
    except Exception as e:
        db.session.rollback()
        flash(f"Error saving document: {str(e)}", "danger")
        return jsonify({
            'status': 'error',
            'message': f'Error saving document: {str(e)}'
        }), 500

@app.route("/patient/<int:patient_id>/edit", methods=["GET", "POST"])
@login_required
def edit_patient(patient_id):
    p = Patient.query.get_or_404(patient_id)
    if request.method == "POST":
        p.name = request.form.get("name")
        p.age = request.form.get("age") or None
        p.gender = request.form.get("gender")
        p.marital_status = request.form.get("marital_status")
        p.nationality = request.form.get("nationality")
        p.religion = request.form.get("religion")
        p.address = request.form.get("address")
        p.phone = request.form.get("phone")
        p.occupation = request.form.get("occupation")
        p.workplace = request.form.get("workplace")
        p.smoking = request.form.get("smoking")
        p.alcohol = request.form.get("alcohol")
        p.medical_history = request.form.get("medical_history")
        p.family_history = request.form.get("family_history")
        p.chief_complaints = request.form.get("chief_complaints")
        p.blood_group = request.form.get("blood_group")
        p.arrival_mode = request.form.get("arrival_mode")
        p.referring_doctor = request.form.get("referring_doctor")
        p.reason = request.form.get("reason")
        p.family_details = request.form.get("family_details")
        p.department = request.form.get("department")
        p.doctor_assigned = request.form.get("doctor_assigned")
        p.status_color = request.form.get("status_color")
        db.session.commit()
        flash("Patient details updated.", "success")
        return redirect(url_for("patient_profile", patient_id=patient_id))
    return render_template("edit_patient.html", p=p)

@app.route("/patient/<int:patient_id>/add_note", methods=["POST"])
def add_note(patient_id):
    p = Patient.query.get_or_404(patient_id)
    role = request.form.get("author_role")
    author = request.form.get("author_name")
    note_type = request.form.get("note_type")
    priority = request.form.get("priority")
    content = request.form.get("content")
    note = ClinicalNote(patient=p, author_role=role, author_name=author, note_type=note_type, priority=priority, content=content)
    db.session.add(note)
    db.session.commit()
    flash("Note added.", "success")
    return redirect(url_for("patient_profile", patient_id=patient_id))

@app.route("/patient/<int:patient_id>/upload_lab", methods=["POST"])
def upload_lab(patient_id):
    p = Patient.query.get_or_404(patient_id)
    file = request.files.get("lab_file")
    note = request.form.get("note")
    if file:
        fname = secure_filename(f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{file.filename}")
        path = os.path.join(app.config['UPLOAD_FOLDER'], fname)
        file.save(path)
        report = LabReport(patient=p, filename=fname, note=note)
        db.session.add(report)
        db.session.commit()
        flash("Lab report uploaded.", "success")
    else:
        flash("No file selected.", "warning")
    return redirect(url_for("patient_profile", patient_id=patient_id))

@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route("/patient/<int:patient_id>/update_color", methods=["POST"])
def update_color(patient_id):
    p = Patient.query.get_or_404(patient_id)
    new_color = request.form.get("color")
    p.status_color = new_color
    db.session.commit()
    flash("Patient colour updated.", "success")
    return redirect(url_for("patient_profile", patient_id=patient_id))

@app.route("/patient/<int:patient_id>/outcome", methods=["POST"])
def set_outcome(patient_id):
    p = Patient.query.get_or_404(patient_id)
    outcome = request.form.get("outcome")  # discharged, dead, referred, lama
    outcome_date_str = request.form.get("outcome_datetime")
    note_text = request.form.get("summary_text")
    p.outcome = outcome
    if outcome_date_str:
        try:
            p.outcome_date = datetime.strptime(outcome_date_str, "%Y-%m-%dT%H:%M")
        except Exception:
            p.outcome_date = None
    # Always sync disposition with outcome
    if outcome in ['discharged', 'dead', 'referred', 'lama']:
        p.disposition = outcome
        p.admitted = False
        if outcome == 'discharged':
            p.workflow_status = 'discharged'
        else:
            p.workflow_status = outcome
    else:
        # If outcome is not set, patient is in treatment
        p.disposition = 'in_treatment'
        p.admitted = True
        p.workflow_status = 'in_progress'
    # free bed if any
    if p.bed:
        p.bed.is_available = True
        p.bed = None
    # store as clinical note as well
    if note_text:
        n = ClinicalNote(patient=p, author_role="System", author_name="ED System", content=f"Outcome: {outcome}. {note_text}")
        db.session.add(n)
    db.session.commit()
    flash(f"Outcome set to {outcome}.", "info")
    return redirect(url_for("patient_profile", patient_id=patient_id))

@app.route("/beds")
@login_required
def beds_view():
    print("Fetching all active beds...")
    # Get all active beds with their associated patients, ordered by zone and bed number
    beds = Bed.query.filter_by(is_active=True).outerjoin(Patient).order_by(
        Bed.color_zone,
        Bed.bed_number
    ).all()
    
    print(f"Found {len(beds)} active beds")
    
    # Get bed statistics
    zone_stats = {
        'red': {'total': 0, 'available': 0},
        'orange': {'total': 0, 'available': 0},
        'blue': {'total': 0, 'available': 0},
        'green': {'total': 0, 'available': 0}
    }
    
    for bed in beds:
        zone_raw = str(bed.color_zone).strip().lower()
        # Map any prefix to the expected zone
        if zone_raw.startswith('r'):
            zone = 'red'
        elif zone_raw.startswith('o'):
            zone = 'orange'
        elif zone_raw.startswith('b'):
            zone = 'blue'
        elif zone_raw.startswith('g'):
            zone = 'green'
        else:
            zone = zone_raw
        print(f"Processing bed {bed.bed_number} in {zone} zone (Available: {bed.is_available})")
        if zone in zone_stats:
            zone_stats[zone]['total'] += 1
            if bed.is_available:
                zone_stats[zone]['available'] += 1
    
    print("Zone Statistics:", zone_stats)
    
    total_available_beds = sum(z['available'] for z in zone_stats.values())
    total_beds = sum(z['total'] for z in zone_stats.values())
    return render_template(
        "bed_management.html",
        beds=beds,
        zone_stats=zone_stats,
        total_available_beds=total_available_beds,
        total_beds=total_beds
    )

@app.route("/analytics")
@login_required
def analytics_dashboard():
    beds = Bed.query.filter_by(is_active=True).all()
    occupied_beds = Bed.query.filter_by(is_active=True, is_available=False).count()
    total_beds = len(beds)
    occupancy_rate = (occupied_beds / total_beds * 100) if total_beds > 0 else 0
    
    # Calculate average length of stay in hours
    patients = Patient.query.filter_by(admitted=True).all()
    if patients:
        total_stay = sum((datetime.utcnow() - p.created_at).total_seconds() for p in patients)
        avg_stay = total_stay / len(patients)
    else:
        avg_stay = 0
        
    # Reporting: recent lab requests (last 10)
    recent_labs = LabRequest.query.order_by(LabRequest.requested_at.desc()).limit(10).all()

    # Recent admissions/discharges (reuse logic from dashboard)
    recent_activity = []
    recent_adm = Patient.query.order_by(Patient.created_at.desc()).limit(3).all()
    for p in recent_adm:
        recent_activity.append(f"Admitted: {p.name} ({p.created_at.strftime('%b %d %H:%M')})")
    if hasattr(Patient, 'updated_at'):
        recent_dis = Patient.query.filter_by(outcome='discharged').order_by(Patient.updated_at.desc()).limit(2).all()
        for p in recent_dis:
            recent_activity.append(f"Discharged: {p.name} ({p.updated_at.strftime('%b %d %H:%M')})")

    # Get date range for display
    range_type = request.args.get('range', 'week')
    if range_type not in ['week', 'month', 'year']:
        range_type = 'week'
    
    from user_stats import get_date_range
    start_date, end_date, _ = get_date_range(range_type)
    date_range = f"{start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}"
    
    # Generate list of dates for the range
    date_range_days = []
    current_date = start_date
    while current_date <= end_date:
        date_range_days.append(current_date)
        current_date += timedelta(days=1)

    return render_template("analytics.html", 
                         beds=beds,
                         total_beds=total_beds,
                         occupied_beds=occupied_beds,
                         occupancy_rate=occupancy_rate,
                         avg_stay=avg_stay,
                         recent_labs=recent_labs,
                         recent_activity=recent_activity,
                         date_range=date_range,
                         date_range_days=date_range_days)

@app.route("/transfer/<int:patient_id>", methods=["POST"])
def transfer_patient(patient_id):
    p = Patient.query.get_or_404(patient_id)
    new_dept = request.form.get("new_department")
    new_doctor = request.form.get("new_doctor")
    target_bed_id = request.form.get("target_bed_id")  # optional
    p.department = new_dept
    p.doctor_assigned = new_doctor
    # move bed if requested
    if target_bed_id:
        bed = Bed.query.get(int(target_bed_id))
        if bed and bed.is_available:
            # free old bed
            if p.bed:
                p.bed.is_available = True
            bed.is_available = False
            p.bed = bed
    db.session.commit()
    flash("Patient transferred.", "success")
    return redirect(url_for("patient_profile", patient_id=patient_id))

@app.route("/bed/<int:bed_id>/toggle")
def toggle_bed(bed_id):
    bed = Bed.query.get_or_404(bed_id)
    if bed.is_active:  # Only toggle if bed is active
        bed.is_available = not bed.is_available
        # if making available, detach patient
        if bed.is_available and bed.patient:
            bed.patient.bed = None
        db.session.commit()
    return redirect(url_for("beds_view"))

@app.route("/bed/add", methods=["POST"])
def add_bed():
    try:
        color_zone = request.form.get("color_zone")
        notes = request.form.get("notes")
        num_beds = int(request.form.get("num_beds", 1))

        # Set condition automatically based on zone
        zone_condition = {
            'red': 'critical',
            'orange': 'emergency',
            'blue': 'observational',
            'green': 'normal'
        }
        condition_type = zone_condition.get(color_zone, 'normal')

        # Get all existing bed numbers for this zone and find the highest used number
        prefix = {'red': 'R', 'orange': 'O', 'blue': 'B', 'green': 'G'}[color_zone]
        existing_beds = Bed.query.filter_by(color_zone=color_zone).with_entities(Bed.bed_number).all()
        max_num = 0
        for bed in existing_beds:
            try:
                num = int(bed[0][1:])  # e.g., B6 -> 6
                if num > max_num:
                    max_num = num
            except (IndexError, ValueError):
                continue
        added_beds = []
        for i in range(1, num_beds + 1):
            new_num = max_num + i
            new_bed = Bed(
                bed_number=f"{prefix}{new_num}",
                color_zone=color_zone,
                bed_type="additional",
                condition_type=condition_type,
                notes=notes or '',
                is_available=True,
                is_active=True
            )
            db.session.add(new_bed)
            added_beds.append(f"{prefix}{new_num}")
        db.session.commit()
        flash(f"Added new bed(s): {', '.join(added_beds)} in {color_zone} zone", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding bed: {str(e)}", "error")
    return redirect(url_for("beds_view"))

@app.route("/bed/<int:bed_id>/remove", methods=["POST"])
def remove_bed(bed_id):
    bed = Bed.query.get_or_404(bed_id)
    
    if bed.bed_type == "standard":
        flash("Cannot remove standard beds", "error")
    elif not bed.is_available:
        flash("Cannot remove occupied beds", "error")
    else:
        bed.is_active = False  # Soft delete
        db.session.commit()
        flash(f"Removed bed: {bed.bed_number}", "success")
    
    return redirect(url_for("beds_view"))

@app.route("/bed/<int:bed_id>/update", methods=["POST"])
def update_bed(bed_id):
    bed = Bed.query.get_or_404(bed_id)
    
    if bed.is_active:
        new_zone = request.form.get("color_zone", bed.color_zone)
        # Set condition automatically based on zone
        zone_condition = {
            'red': 'critical',
            'orange': 'emergency',
            'blue': 'observational',
            'green': 'normal'
        }
        bed.color_zone = new_zone
        bed.condition_type = zone_condition.get(new_zone, 'normal')
        bed.notes = request.form.get("notes", bed.notes)
        db.session.commit()
        flash(f"Updated bed: {bed.bed_number}", "success")
    
    return redirect(url_for("beds_view"))

@app.route("/patient/<int:patient_id>/update_vitals", methods=["POST"])
def update_vitals(patient_id):
    p = Patient.query.get_or_404(patient_id)
    
    # Update vitals
    p.temperature = request.form.get("temperature", type=float)
    p.pulse_rate = request.form.get("pulse_rate", type=int)
    p.blood_pressure = request.form.get("blood_pressure")
    p.respiratory_rate = request.form.get("respiratory_rate", type=int)
    p.oxygen_saturation = request.form.get("oxygen_saturation", type=int)
    p.consciousness = request.form.get("consciousness")
    p.last_vitals_update = datetime.utcnow()
    
    # Add a clinical note
    note = ClinicalNote(
        patient=p,
        author_role="System",
        content=f"Vitals Updated - Temp: {p.temperature}°C, PR: {p.pulse_rate}, BP: {p.blood_pressure}, "
                f"RR: {p.respiratory_rate}, SpO2: {p.oxygen_saturation}%, Consciousness: {p.consciousness}"
    )
    db.session.add(note)
    db.session.commit()
    
    flash("Vitals updated successfully", "success")
    return redirect(url_for("patient_profile", patient_id=patient_id))

# Boarding Alerts
@app.route("/boarding_alerts")
def boarding_alerts():
    active_alerts = BoardingAlert.query.filter_by(resolved=False).order_by(BoardingAlert.created_at.desc()).all()
    return render_template("boarding_alerts.html", alerts=active_alerts)

@app.route("/emergency_guidelines")
@login_required
def emergency_guidelines():
    # Render a static page with ED rules and regulations
    return render_template("emergency_guidelines.html")







@app.route("/patient/<int:patient_id>/discharge_planning")
def discharge_planning(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    checklist = patient.discharge_checklist or DischargeChecklist(patient=patient)
    if not patient.discharge_checklist:
        db.session.add(checklist)
        db.session.commit()
    return render_template("discharge_planning.html", patient=patient, checklist=checklist)

@app.route("/patient/<int:patient_id>/update_checklist", methods=["POST"])
def update_discharge_checklist(patient_id):
    checklist = DischargeChecklist.query.filter_by(patient_id=patient_id).first_or_404()
    
    checklist.medication_reconciliation = 'medication_reconciliation' in request.form
    checklist.followup_scheduled = 'followup_scheduled' in request.form
    checklist.prescriptions_provided = 'prescriptions_provided' in request.form
    checklist.patient_educated = 'patient_educated' in request.form
    checklist.transportation_arranged = 'transportation_arranged' in request.form
    checklist.documentation_complete = 'documentation_complete' in request.form
    
    if all([
        checklist.medication_reconciliation,
        checklist.followup_scheduled,
        checklist.prescriptions_provided,
        checklist.patient_educated,
        checklist.transportation_arranged,
        checklist.documentation_complete
    ]):
        checklist.completed_at = datetime.utcnow()
    
    db.session.commit()
    flash("Discharge checklist updated", "success")
    return redirect(url_for('discharge_planning', patient_id=patient_id))



# --- Lab Reporting routes ---
@app.route('/patient/<int:patient_id>/report_lab/<int:lab_id>', methods=['POST'])
def report_lab(patient_id, lab_id):
    lab = LabRequest.query.get_or_404(lab_id)
    result = request.form.get('result')
    lab.result = result
    lab.reported_at = datetime.utcnow()
    db.session.commit()
    flash('Lab result reported.', 'success')
    return redirect(url_for('patient_profile', patient_id=patient_id))

# Note: Diagnosis Update Route is defined at the top of the file



@click.command('init-default-beds')
@with_appcontext
def init_default_beds():
    """Initialize the database and add default beds for all zones."""
    db.create_all()
    # Add standard beds for each zone if not already present
    zones = [
        ('red', 'critical', 'R', 5),
        ('orange', 'emergency', 'O', 4),
        ('blue', 'observational', 'B', 4),
        ('green', 'normal', 'G', 4),
    ]
    for color_zone, condition, prefix, count in zones:
        for i in range(1, count+1):
            bed_number = f"{prefix}{i}"
            if not Bed.query.filter_by(bed_number=bed_number).first():
                bed = Bed(
                    bed_number=bed_number,
                    color_zone=color_zone,
                    bed_type='standard',
                    condition_type=condition,
                    is_available=True,
                    is_active=True
                )
                db.session.add(bed)
    db.session.commit()
    print('Default beds added.')

app.cli.add_command(init_default_beds)

# --- Equipment Management Routes ---
@app.route("/equipment")
@login_required
def equipment_management():
    from sqlalchemy.orm import joinedload
    equipment = db.session.query(Equipment).options(joinedload(Equipment.patient), joinedload(Equipment.bed)).order_by(Equipment.name).all()
    patients = Patient.query.filter_by(admitted=True).order_by(Patient.name).all()
    return render_template("equipment.html", equipment=equipment, patients=patients)

@app.route("/equipment/add", methods=["POST"])
@login_required
def add_equipment():
    name = request.form.get("name")
    equipment_type = request.form.get("equipment_type")
    location = request.form.get("location")
    notes = request.form.get("notes")

    new_equipment = Equipment(
        name=name,
        equipment_type=equipment_type,
        location=location,
        notes=notes
    )
    db.session.add(new_equipment)
    db.session.commit()
    flash(f"Equipment '{name}' added successfully.", "success")
    return redirect(url_for('equipment_management'))

@app.route("/equipment/<int:equipment_id>/update", methods=["POST"])
@login_required
def update_equipment(equipment_id):
    item = Equipment.query.get_or_404(equipment_id)
    
    item.name = request.form.get("name")
    item.equipment_type = request.form.get("equipment_type")
    item.status = request.form.get("status")
    item.location = request.form.get("location")
    patient_id = request.form.get("patient_id")
    if patient_id:
        item.patient_id = int(patient_id)
        item.status = 'in_use'
    else:
        item.patient_id = None
        item.status = 'available'
    item.notes = request.form.get("notes")
    item.last_checked = datetime.utcnow()

    if item.status == 'in_use' and item.patient_id:
        item.location = f"Patient: {item.patient.name}"
    elif item.status == 'available':
        item.patient_id = None # Unassign if available

    db.session.commit()
    db.session.refresh(item)
    flash(f"Equipment '{item.name}' updated successfully.", "success")
    return redirect(url_for('equipment_management'))

@app.context_processor
def inject_csrf():
    from flask_wtf.csrf import generate_csrf
    return dict(csrf_token=generate_csrf)

@app.route('/')
def home_test():
    return 'Server is running!'

# Initialize services after all routes are defined

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=app.debug)
@app.route('/admin/user/profile', methods=['GET'])
@login_required
def admin_user_profile():
    if current_user.role != 'HOD':
        flash('Access denied: Only admin can view user profiles.', 'danger')
        return redirect(url_for('user_management'))
    username = request.args.get('username')
    user = None
    if username:
        # Replace with your ORM or raw SQL as needed
        from models import User  # Adjust import if needed
        user = User.query.filter_by(username=username).first()
        # Optionally add stats/status if needed
    return render_template('user_profile.html', user=user)
