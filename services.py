from flask import Blueprint, jsonify, request, render_template, redirect, url_for, flash, send_from_directory
from flask_login import login_required
import requests
import os
from datetime import datetime
from deploy_config import get_upload_folder
from models import db, Patient, LabRequest, RadiologyRequest

# Configuration
LAB_SERVICE_URL = os.environ.get("LAB_SERVICE_URL", "http://localhost:8001")
RAD_SERVICE_URL = os.environ.get("RAD_SERVICE_URL", "http://localhost:8002")
UPLOADS_DIR = get_upload_folder()
os.makedirs(UPLOADS_DIR, exist_ok=True)

# Create Blueprint
services_bp = Blueprint('services', __name__)

# Lab test request
@services_bp.route("/patient/<int:patient_id>/lab_requests", methods=["GET"])
@login_required
def get_lab_requests(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    lab_requests = LabRequest.query.filter_by(patient_id=patient_id).order_by(LabRequest.requested_at.desc()).all()
    return jsonify([{
        'id': req.id,
        'test_name': req.test_name,
        'priority': req.priority,
        'status': req.status,
        'requested_at': req.requested_at.isoformat(),
        'results': req.results,
        'specimen': req.specimen
    } for req in lab_requests])

@services_bp.route("/patient/<int:patient_id>/request_lab", methods=["POST"])
@login_required
def request_lab(patient_id):
        try:
            patient = Patient.query.get_or_404(patient_id)
            
            # Validate required fields
            test_name = request.form.get("test_name")
            if not test_name:
                flash("Test name is required", "error")
                return redirect(url_for("patient_profile", patient_id=patient_id))

            priority = request.form.get("priority", "Routine")
            specimen = request.form.get("specimen", "Blood")
            clinical_notes = request.form.get("clinical_notes", "")

            print(f"[DEBUG] Creating lab request for patient {patient_id}: {test_name} ({priority})")

            # Create new lab request
            lab_request = LabRequest(
                patient_id=patient_id,
                test_name=test_name,
                priority=priority,
                status="Pending",
                specimen=specimen,
                clinical_notes=clinical_notes,
                department=request.form.get("department", "ED")
            )
            db.session.add(lab_request)
            db.session.flush()  # Get the ID without committing

            # Forward request to lab service
            try:
                response = requests.post(
                    f"{LAB_SERVICE_URL}/api/orders",
                    json={
                        "externalOrderId": f"ED_{lab_request.id}",
                        "priority": priority,
                        "patient": {
                            "uhid": patient.uhid,
                            "name": patient.name,
                            "age": patient.age,
                            "gender": patient.gender
                        },
                        "tests": [{
                            "testCode": test_name,
                            "specimen": specimen
                        }],
                        "clinicalNotes": clinical_notes,
                        "requestingDepartment": "ED",
                        "urgency": priority.lower()
                    },
                    timeout=10  # 10 second timeout for lab service
                )
                
                if response.ok:
                    data = response.json()
                    lab_request.external_order_id = data.get("orderId")
                    lab_request.status = "In Progress"  # Update status to In Progress once accepted by lab
                    print(f"[DEBUG] Lab service response: {data}")
                    flash("Laboratory test request accepted and in progress", "success")
                else:
                    print(f"[WARNING] Lab service returned error: {response.text}")
                    lab_request.status = "Pending"  # Keep as pending if external service fails
                    flash("Lab request created but external service notification failed. Request will be retried automatically.", "warning")
            except requests.RequestException as e:
                print(f"[ERROR] Lab service communication error: {str(e)}")
                lab_request.status = "Pending"
                flash("Lab request created but waiting for lab service connectivity. Request will be processed automatically.", "info")

            # Commit the transaction
            db.session.commit()
            flash("Laboratory test request submitted successfully", "success")
            return redirect(url_for("patient_profile", patient_id=patient_id))

        except Exception as e:
            db.session.rollback()
            import traceback
            error_details = traceback.format_exc()
            print(f"[ERROR] Failed to create lab request: {str(e)}\n{error_details}")
            flash(f"Failed to create laboratory test request: {str(e)}", "error")
            return redirect(url_for("patient_profile", patient_id=patient_id))
        db.session.commit()

        # Forward request to lab service
        try:
            response = requests.post(f"{LAB_SERVICE_URL}/api/orders", json={
                "externalOrderId": f"ED_{lab_request.id}",
                "priority": priority,
                "patient": {
                    "uhid": patient.uhid,
                    "name": patient.name
                },
                "tests": [{"testCode": test_name}],
                "specimen": specimen,
                "clinicalNotes": clinical_notes
            })
            
            if response.ok:
                data = response.json()
                lab_request.external_order_id = data.get("orderId")
                db.session.commit()
                flash("Lab test requested successfully", "success")
            else:
                flash(f"Error requesting lab test: {response.text}", "error")
        except requests.RequestException as e:
            flash(f"Error communicating with lab service: {str(e)}", "error")

        return redirect(url_for("patient_profile", patient_id=patient_id))

    # Radiology scan request
@services_bp.route("/patient/<int:patient_id>/request_radiology", methods=["POST"])
@login_required
def request_radiology(patient_id):
        patient = Patient.query.get_or_404(patient_id)
        scan_type = request.form.get("scan_type")
        body_part = request.form.get("body_part")
        priority = request.form.get("priority", "routine")
        clinical_notes = request.form.get("clinical_notes", "")

        # Create new radiology request
        rad_request = RadiologyRequest(
            patient_id=patient_id,
            scan_type=scan_type,
            body_part=body_part,
            priority=priority,
            status="Pending",
            clinical_notes=clinical_notes,
            department=request.form.get("department", "ED")
        )
        db.session.add(rad_request)
        db.session.commit()

        # Forward request to radiology service
        try:
            response = requests.post(f"{RAD_SERVICE_URL}/api/v1/get_or_request_scan", json={
                "department_name": "ED",
                "uhid": patient.uhid,
                "type_of_scan": scan_type,
                "body_part": body_part,
                "priority": priority,
                "clinical_notes": clinical_notes
            })
            
            if response.ok or response.status_code == 202:
                data = response.json() if response.status_code == 202 else {}
                rad_request.external_request_id = data.get("request_id")
                db.session.commit()
                flash("Radiology scan requested successfully", "success")
            else:
                flash(f"Error requesting scan: {response.text}", "error")
        except requests.RequestException as e:
            flash(f"Error communicating with radiology service: {str(e)}", "error")

        return redirect(url_for("patient_profile", patient_id=patient_id))

    # Check status endpoints
@services_bp.route("/api/check_status/<int:request_id>")
@login_required
def check_status(request_id):
        # Try lab request first
        lab_request = LabRequest.query.get(request_id)
        if lab_request:
            if lab_request.external_order_id:
                try:
                    response = requests.get(
                        f"{LAB_SERVICE_URL}/api/orders/{lab_request.external_order_id}",
                        timeout=5
                    )
                    if response.ok:
                        data = response.json()
                        status = data.get("status", "pending")
                        
                        # Map external service status to our status
                        status_mapping = {
                            "pending": "Pending",
                            "in_progress": "In Progress",
                            "completed": "Completed",
                            "cancelled": "Cancelled",
                            "rejected": "Rejected"
                        }
                        
                        lab_request.status = status_mapping.get(status.lower(), "Pending")
                        
                        if status == "completed":
                            lab_request.results = str(data.get("results", []))
                            lab_request.completed_at = datetime.now()
                            lab_request.reported_by = data.get("reported_by", "Lab System")
                            message = "Lab results are now available"
                        else:
                            message = f"Lab test is {lab_request.status.lower()}"
                        
                        db.session.commit()
                        return jsonify({
                            "status": lab_request.status,
                            "message": message,
                            "last_update": lab_request.completed_at.isoformat() if lab_request.completed_at else None
                        })
                    else:
                        return jsonify({
                            "status": lab_request.status,
                            "message": "Could not fetch latest status from lab service"
                        })
                except requests.RequestException as e:
                    print(f"[ERROR] Failed to check lab status: {str(e)}")
                    return jsonify({
                        "status": lab_request.status,
                        "message": "Communication error with lab service"
                    })
            return jsonify({
                "status": lab_request.status,
                "message": "No external lab request found"
            })

        # Try radiology request
        rad_request = RadiologyRequest.query.get(request_id)
        if rad_request:
            if rad_request.external_request_id:
                try:
                    response = requests.get(f"{RAD_SERVICE_URL}/api/request_status/{rad_request.external_request_id}")
                    if response.ok:
                        data = response.json()
                        status = data.get("status")
                        rad_request.status = "Completed" if status in ["completed", "attended"] else "Pending"
                        if status in ["completed", "attended"]:
                            rad_request.completed_at = datetime.now()
                            # Download DICOM if available
                            if data.get("scan_id"):
                                try:
                                    dicom_response = requests.get(
                                        f"{RAD_SERVICE_URL}/api/scans/download/{data['scan_id']}", 
                                        stream=True
                                    )
                                    if dicom_response.ok:
                                        filename = f"scan_{rad_request.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.dcm"
                                        filepath = os.path.join(UPLOADS_DIR, filename)
                                        with open(filepath, 'wb') as f:
                                            for chunk in dicom_response.iter_content(chunk_size=8192):
                                                if chunk:
                                                    f.write(chunk)
                                        rad_request.dicom_file = filename
                                except:
                                    pass
                        db.session.commit()
                        return jsonify({"status": status, "message": "Radiology scan status updated"})
                except:
                    pass
            return jsonify({"status": rad_request.status})

        return jsonify({"error": "Request not found"}), 404

    # View results
@services_bp.route("/lab/results/<int:request_id>")
def view_lab_results(request_id):
        lab_request = LabRequest.query.get_or_404(request_id)
        return render_template(
            "lab_results.html", 
            request=lab_request, 
            patient=lab_request.patient
        )

@services_bp.route("/radiology/dicom/<int:request_id>")
def view_dicom(request_id):
        rad_request = RadiologyRequest.query.get_or_404(request_id)
        if rad_request.dicom_file:
            return render_template(
                "dicom_viewer.html",
                request=rad_request,
                patient=rad_request.patient
            )
        flash("No DICOM image available yet", "error")
        return redirect(url_for("patient_profile", patient_id=rad_request.patient_id))
