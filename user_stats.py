from datetime import datetime, timedelta
import sqlite3
from calendar import monthrange
from deploy_config import get_sqlite_path

def get_db_connection():
    conn = sqlite3.connect(get_sqlite_path())
    conn.row_factory = sqlite3.Row
    return conn

def get_date_range(range_type):
    """Get start and end dates based on range type"""
    now = datetime.now()
    if range_type == 'week':
        # Get the start of the current week (Monday)
        start_date = now - timedelta(days=now.weekday())
        end_date = start_date + timedelta(days=6)  # Sunday
        expected_working_days = 5  # Monday to Friday
    elif range_type == 'month':
        # Get the start of the current month
        start_date = now.replace(day=1)
        # Get the last day of the current month
        _, last_day = monthrange(now.year, now.month)
        end_date = now.replace(day=last_day)
        # Calculate working days (excluding weekends)
        expected_working_days = sum(1 for day in range(1, last_day + 1)
                                  if datetime(now.year, now.month, day).weekday() < 5)
    elif range_type == 'year':
        # Get the start of the current year
        start_date = now.replace(month=1, day=1)
        end_date = now.replace(month=12, day=31)
        # Approximate number of working days in a year (52 weeks * 5 working days)
        expected_working_days = 260
    else:  # default to week
        start_date = now - timedelta(days=now.weekday())
        end_date = start_date + timedelta(days=6)
        expected_working_days = 5

    return start_date, end_date, expected_working_days

def update_user_session(username, login=True):
    """Record user login/logout event"""
    conn = get_db_connection()
    try:
        now = datetime.now()
        if login:
            # First mark any existing active sessions as inactive
            conn.execute('''UPDATE user_sessions 
                          SET last_logout = ?, status = ? 
                          WHERE username = ? AND last_logout IS NULL''',
                       (now, 'Inactive', username))
            # Then create new active session
            conn.execute('''INSERT INTO user_sessions 
                          (username, last_login, status, last_logout) 
                          VALUES (?, ?, ?, ?)''',
                       (username, now, 'Active', None))
        else:
            # Update last session with logout time
            conn.execute('''UPDATE user_sessions 
                          SET last_logout = ?, 
                              status = ? 
                          WHERE username = ? 
                          AND last_logout IS NULL''',
                       (now, 'Inactive', username))
        conn.commit()
    finally:
        conn.close()

def table_exists(conn, table_name):
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    return cur.fetchone() is not None

def get_user_stats(username, range_type='week'):
    """Get user statistics for the specified date range"""
    conn = get_db_connection()
    try:
        now = datetime.now()
        start_date, end_date, expected_working_days = get_date_range(range_type)
        
        # Get sessions for the specified date range
        cur = conn.execute('''
            SELECT 
                last_login,
                last_logout,
                status
            FROM user_sessions 
            WHERE username = ? 
            AND date(last_login) BETWEEN date(?) AND date(?)
            ORDER BY last_login DESC''', 
            (username, start_date, end_date))
        
        range_sessions = cur.fetchall()
        
        # Initialize variables
        total_hours = 0
        is_active = False
        last_login = None
        last_logout = None
        working_days_in_range = set()  # Use set to count unique days
        
        # Calculate total hours and working days
        for session in range_sessions:
            # Support microseconds if present
            login_time = None
            logout_time = None
            if session['last_login']:
                try:
                    login_time = datetime.strptime(session['last_login'], '%Y-%m-%d %H:%M:%S.%f')
                except ValueError:
                    login_time = datetime.strptime(session['last_login'], '%Y-%m-%d %H:%M:%S')
                
                # Add this day to working days if it's a weekday
                if login_time.weekday() < 5:  # Monday = 0, Friday = 4
                    working_days_in_range.add(login_time.date())
            
            if session['last_logout']:
                try:
                    logout_time = datetime.strptime(session['last_logout'], '%Y-%m-%d %H:%M:%S.%f')
                except ValueError:
                    logout_time = datetime.strptime(session['last_logout'], '%Y-%m-%d %H:%M:%S')
            
            if login_time:
                if not last_login or login_time > last_login:
                    last_login = login_time
                    
                if logout_time:
                    if not last_logout or logout_time > last_logout:
                        last_logout = logout_time
                    # Add hours for completed session
                    session_hours = (logout_time - login_time).total_seconds() / 3600
                else:
                    # Session still active, calculate hours till now
                    session_hours = (now - login_time).total_seconds() / 3600
                    is_active = True
                
                total_hours += session_hours
        
        # Get patient count for the date range
        cur = conn.execute('''
            SELECT COUNT(*) as count 
            FROM patient 
            WHERE created_by = ?
            AND date(created_at) BETWEEN date(?) AND date(?)''', 
            (username, start_date, end_date))
        patient_count = cur.fetchone()['count']
        
        # Get prescription count for the date range
        cur = conn.execute('''
            SELECT COUNT(*) as count 
            FROM prescription 
            WHERE prescribed_by = ?
            AND date(prescribed_at) BETWEEN date(?) AND date(?)''', 
            (username, start_date, end_date))
        prescription_count = cur.fetchone()['count']

        # Calculate daily attendance data
        leaves_table_exists = table_exists(conn, 'leaves')
        daily_attendance = {}
        current_date = start_date
        while current_date <= end_date:
            # Skip weekends
            if current_date.weekday() < 5:  # Monday = 0, Friday = 4
                date_str = current_date.strftime('%Y-%m-%d')
                worked = current_date.date() in working_days_in_range
                if leaves_table_exists:
                    cur = conn.execute('''
                        SELECT COUNT(*) as count 
                        FROM leaves 
                        WHERE username = ? 
                        AND date(leave_date) = date(?)
                        AND status = 'approved' ''', 
                        (username, date_str))
                    is_on_leave = cur.fetchone()['count'] > 0
                else:
                    is_on_leave = False
                daily_attendance[date_str] = {
                    'date': current_date,
                    'worked': 'YES' if worked else 'NO',
                    'on_leave': 'YES' if is_on_leave else '--',
                    'day_name': current_date.strftime('%a')  # Short day name
                }
            
            current_date += timedelta(days=1)
        
        # Calculate working days and leaves
        working_days = len(working_days_in_range)
        leaves = max(0, expected_working_days - working_days)  # Days not worked in the range

        return {
            'status': 'Active' if is_active else 'Inactive',
            'last_login': last_login,
            'last_logout': last_logout,
            'hours_today': round(min(total_hours, 24), 1),  # Cap at 24 hours
            'working_days': working_days,
            'leaves': leaves,
            'patients': patient_count,
            'prescriptions': prescription_count,
            'range_type': range_type,
            'date_range': f"{start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}",
            'expected_working_days': expected_working_days,
            'daily_attendance': daily_attendance,
            'start_date': start_date,
            'end_date': end_date
        }

        # Get patient count
        cur = conn.execute('''SELECT COUNT(*) as count 
                            FROM patient 
                            WHERE doctor_assigned = ?''', 
                         (username,))
        patient_count = cur.fetchone()['count']
        
        # Get prescription count
        cur = conn.execute('''SELECT COUNT(*) as count 
                            FROM prescription 
                            WHERE prescribed_by = ?''', 
                         (username,))
        prescription_count = cur.fetchone()['count']
        
        # Get working days in last 30 days
        thirty_days_ago = now - timedelta(days=30)
        cur = conn.execute('''SELECT COUNT(DISTINCT date(last_login)) as days
                            FROM user_sessions 
                            WHERE username = ?
                            AND last_login >= ?''',
                         (username, thirty_days_ago))
        working_days = cur.fetchone()['days']

        return {
            'status': 'Active' if is_active else 'Inactive',
            'last_login': last_login,
            'last_logout': last_logout,
            'hours_today': round(min(total_hours, 24), 1),  # Cap at 24 hours
            'working_days': working_days,
            'leaves': max(0, 20 - working_days),  # Assume 20 working days target
            'patients': patient_count,
            'prescriptions': prescription_count
        }
    finally:
        conn.close()
