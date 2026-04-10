import sqlite3
from datetime import datetime

def add_lab_and_radiology_tables():
    conn = sqlite3.connect('ed.db')
    cursor = conn.cursor()

    # Create lab_request table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS lab_request (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL,
        test_name VARCHAR(100) NOT NULL,
        priority VARCHAR(20),
        status VARCHAR(20),
        results TEXT,
        requested_at DATETIME,
        completed_at DATETIME,
        clinical_notes TEXT,
        specimen VARCHAR(50),
        external_order_id VARCHAR(100),
        department VARCHAR(50),
        reported_by VARCHAR(100),
        FOREIGN KEY (patient_id) REFERENCES patient (id)
    )
    ''')

    # Create radiology_request table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS radiology_request (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL,
        scan_type VARCHAR(50) NOT NULL,
        body_part VARCHAR(100) NOT NULL,
        status VARCHAR(20),
        priority VARCHAR(20),
        results TEXT,
        dicom_file VARCHAR(200),
        requested_at DATETIME,
        completed_at DATETIME,
        clinical_notes TEXT,
        external_request_id VARCHAR(100),
        department VARCHAR(50),
        reported_by VARCHAR(100),
        FOREIGN KEY (patient_id) REFERENCES patient (id)
    )
    ''')

    conn.commit()
    conn.close()
    print("Successfully added lab_request and radiology_request tables")

if __name__ == "__main__":
    add_lab_and_radiology_tables()
