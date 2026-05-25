from flask import Blueprint, jsonify, request
import sqlite3
import random
import string
from datetime import datetime, timedelta
import os
from deploy_config import get_sqlite_path

api_bp = Blueprint('api', __name__)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = get_sqlite_path()

# Helper to generate random string
def random_str(n):
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=n))

# Generate one dummy patient
def generate_dummy_patient():
    return {
        "uhid": random_str(8),
        "department": random.choice(["Emergency", "Cardiology", "Neurology", "Orthopedics", "Pediatrics"]),
        "admission_datetime": (datetime.datetime.now() - datetime.timedelta(hours=random.randint(1,72))).strftime('%Y-%m-%d %H:%M:%S'),
        "chief_complaints": random.choice(["Pain", "Weakness", "Cough", "Swelling", "Vomiting", "Dizziness"]),
        "vitals": {
            "temperature": round(random.uniform(36, 39), 1),
            "pulse_rate": random.randint(60, 120),
            "blood_pressure": f"{random.randint(100,140)}/{random.randint(60,90)}",
            "respiratory_rate": random.randint(12, 24),
            "oxygen_saturation": random.randint(90, 100),
            "consciousness": random.choice(["Alert", "Drowsy", "Unresponsive"]),
        },
        "lab_results": [
            {"test_type": "CBC", "results": random.choice(["Normal", "Low WBC", "High Platelets"]), "note": random.choice(["No issues", "Monitor closely", "Repeat test"])}
        ],
        "diagnosis": random.choice(["Acute Myocardial Infarction", "Stroke", "Fracture", "Pneumonia", "Gastroenteritis"]),
        "status": random.choice(["waiting", "admitted", "in_progress", "ready_for_discharge", "discharged"]),
        "bed_number": f"R{random.randint(1, 20)}",
        "bed_zone": random.choice(["Red", "Yellow", "Green"])
    }

# Generate multiple dummy patients
def generate_dummy_patients(n=5):
    return [generate_dummy_patient() for _ in range(n)]

# Dummy patient endpoint
@api_bp.route('/api/patients/dummy', methods=['GET'])
def api_patients_dummy():
    dummy_patients = generate_dummy_patients(5)
    return jsonify(dummy_patients)

# Real patient endpoint (anonymized)
@api_bp.route('/api/patients', methods=['GET'])
def api_patients():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("""
            SELECT uhid, department, created_at, chief_complaints, final_diagnosis, status_color, bed_id, temperature, pulse_rate, blood_pressure, respiratory_rate, oxygen_saturation, consciousness
            FROM patient
        """)
        rows = c.fetchall()
        patients = []
        for row in rows:
            patients.append({
                "uhid": row[0],
                "department": row[1],
                "admission_datetime": row[2],
                "chief_complaints": row[3],
                "diagnosis": row[4],
                "status": row[5],
                "bed_number": row[6],
                "vitals": {
                    "temperature": row[7],
                    "pulse_rate": row[8],
                    "blood_pressure": row[9],
                    "respiratory_rate": row[10],
                    "oxygen_saturation": row[11],
                    "consciousness": row[12]
                }
            })
        return jsonify(patients)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# Patient by UHID endpoint
@api_bp.route('/api/patient/<uhid>', methods=['GET'])
def api_patient_by_uhid(uhid):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT uhid, department, created_at, chief_complaints, final_diagnosis, status_color, bed_id, temperature, pulse_rate, blood_pressure, respiratory_rate, oxygen_saturation, consciousness
        FROM patient WHERE uhid = ?
    """, (uhid,))
    row = c.fetchone()
    conn.close()
    if row:
        patient = {
            "uhid": row[0],
            "department": row[1],
            "admission_datetime": row[2],
            "chief_complaints": row[3],
            "diagnosis": row[4],
            "status": row[5],
            "bed_number": row[6],
            "vitals": {
                "temperature": row[7],
                "pulse_rate": row[8],
                "blood_pressure": row[9],
                "respiratory_rate": row[10],
                "oxygen_saturation": row[11],
                "consciousness": row[12]
            }
        }
        return jsonify(patient)
    else:
        return jsonify({"error": "Patient not found"}), 404

@api_bp.route('/patient/<patient_id>/update_vitals', methods=['POST'])
def update_vitals(patient_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Get the updated vitals from request
        data = request.get_json()
        
        # Update patient vitals in database
        c.execute("""
            UPDATE patient 
            SET temperature = ?,
                pulse_rate = ?,
                blood_pressure = ?,
                respiratory_rate = ?,
                oxygen_saturation = ?,
                consciousness = ?
            WHERE id = ?
        """, (
            data.get('temperature'),
            data.get('pulse_rate'),
            data.get('blood_pressure'),
            data.get('respiratory_rate'),
            data.get('oxygen_saturation'),
            data.get('consciousness'),
            patient_id
        ))
        
        conn.commit()
        return jsonify({"message": "Vitals updated successfully"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

