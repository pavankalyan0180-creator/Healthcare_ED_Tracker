import sqlite3
from datetime import datetime
from app import app, db, UserRole
from user_stats import update_user_session

def sync_active_sessions():
    """Sync user sessions for any logged-in users"""
    with app.app_context():
        # Get all logged-in users (you can modify this based on your session tracking)
        users = UserRole.query.filter_by(department='emergency').all()
        for user in users:
            if user.is_authenticated:
                update_user_session(user.username, login=True)

if __name__ == '__main__':
    sync_active_sessions()