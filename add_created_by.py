import sqlite3

def migrate():
    conn = sqlite3.connect('ed.db')
    cursor = conn.cursor()
    
    # Add created_by column if it doesn't exist
    cursor.execute('''
        ALTER TABLE patient ADD COLUMN created_by TEXT;
    ''')
    
    # Update existing records to set created_by same as doctor_assigned
    cursor.execute('''
        UPDATE patient 
        SET created_by = doctor_assigned 
        WHERE created_by IS NULL;
    ''')
    
    conn.commit()
    conn.close()

if __name__ == '__main__':
    migrate()