import sqlite3
import os
from datetime import datetime

def recreate_drug_table():
    # Get the absolute path to ed.db
    base_dir = os.path.abspath(os.path.dirname(__file__))
    db_path = os.path.join(base_dir, 'ed.db')
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Drop the existing drug table
        cursor.execute('DROP TABLE IF EXISTS drug')
        
        # Create the drug table with all required columns
        cursor.execute('''
            CREATE TABLE drug (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                generic_name TEXT,
                drug_class TEXT,
                form TEXT,
                strength TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # Add some sample drugs
        sample_drugs = [
            ('Paracetamol', 'Acetaminophen', 'Analgesic', 'Tablet', '500mg'),
            ('Amoxicillin', 'Amoxicillin', 'Antibiotic', 'Capsule', '250mg'),
            ('Omeprazole', 'Omeprazole', 'PPI', 'Tablet', '20mg')
        ]
        
        cursor.executemany('''
            INSERT INTO drug (name, generic_name, drug_class, form, strength)
            VALUES (?, ?, ?, ?, ?)
        ''', sample_drugs)
        
        conn.commit()
        print("Drug table recreated successfully with sample data")
        
    except sqlite3.Error as e:
        print(f"An error occurred: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    recreate_drug_table()
