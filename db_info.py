import sqlite3

def get_table_info():
    conn = sqlite3.connect('ed.db')
    cur = conn.cursor()
    
    # Get all tables
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = cur.fetchall()
    
    print("Tables in database:", [table[0] for table in tables])
    
    # Get columns for each table
    for table in tables:
        cur.execute(f"PRAGMA table_info({table[0]})")
        columns = cur.fetchall()
        print(f"\nColumns in {table[0]}:")
        for col in columns:
            print(f"  {col[1]} ({col[2]})")

if __name__ == '__main__':
    get_table_info()