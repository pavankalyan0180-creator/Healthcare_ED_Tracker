# Persistent user session/event tracking for admin dashboard
# This file provides helper functions for login/logout tracking and user activity

import sqlite3
from datetime import datetime
from deploy_config import get_sqlite_path

DB_PATH = get_sqlite_path()

# Create user_sessions table if not exists
CREATE_TABLE_SQL = '''
CREATE TABLE IF NOT EXISTS user_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL,
    status TEXT NOT NULL,
    last_login DATETIME,
    last_logout DATETIME
)
'''

def init_user_sessions():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(CREATE_TABLE_SQL)
    conn.commit()
    conn.close()

# Log user login event
def log_user_login(username):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    now = datetime.utcnow()
    cursor.execute('''
        INSERT INTO user_sessions (username, status, last_login, last_logout)
        VALUES (?, 'Active', ?, NULL)
    ''', (username, now))
    conn.commit()
    conn.close()

# Log user logout event
def log_user_logout(username):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    now = datetime.utcnow()
    cursor.execute('''
        UPDATE user_sessions SET status='Inactive', last_logout=?
        WHERE username=? AND status='Active'
    ''', (now, username))
    conn.commit()
    conn.close()


# Get all session events for a user
def get_user_sessions(username):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT status, last_login, last_logout FROM user_sessions
        WHERE username=? ORDER BY id ASC
    ''', (username,))
    rows = cursor.fetchall()
    conn.close()
    return rows

# Get latest session info for a user (for status)
def get_user_session(username):
    sessions = get_user_sessions(username)
    if sessions:
        status, last_login, last_logout = sessions[-1]
        return {
            'status': status,
            'last_login': last_login,
            'last_logout': last_logout
        }
    return {'status': 'Inactive', 'last_login': None, 'last_logout': None}

# Calculate working hours, days, leaves for a user
def get_user_work_summary(username):
    sessions = get_user_sessions(username)
    from datetime import datetime
    total_hours = 0
    working_days = set()
    for status, login, logout in sessions:
        if login and logout:
            try:
                login_dt = datetime.fromisoformat(login)
                logout_dt = datetime.fromisoformat(logout)
                total_hours += max(0, (logout_dt - login_dt).total_seconds() / 3600)
                working_days.add(login_dt.date())
            except Exception:
                continue
    leaves = max(0, 22 - len(working_days))  # Example: 22 working days/month
    return {
        'total_hours': round(total_hours, 2),
        'working_days': len(working_days),
        'leaves': leaves
    }

# Initialize table on import
init_user_sessions()
