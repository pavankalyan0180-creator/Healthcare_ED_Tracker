from app import app, db, UserRole, Bed
from werkzeug.security import generate_password_hash
from datetime import datetime

def init_database():
    print("Creating database tables...")
    with app.app_context():
        # Create all tables
        db.create_all()
        print("Tables created.")

        # Add default users if they don't exist
        default_users = [
            {
                'username': 'admin',
                'password': 'admin123',
                'role': 'admin',
                'department': 'Administration',
                'permissions': 'all'
            },
            {
                'username': 'emo',
                'password': 'emo123',
                'role': 'Emo',
                'department': 'Emergency',
                'permissions': 'standard'
            }
        ]

        for user_data in default_users:
            if not UserRole.query.filter_by(username=user_data['username']).first():
                user = UserRole(
                    username=user_data['username'],
                    password_hash=generate_password_hash(user_data['password']),
                    role=user_data['role'],
                    department=user_data['department'],
                    permissions=user_data['permissions']
                )
                db.session.add(user)
                print(f"Added {user_data['role']} user: {user_data['username']}")
        
        db.session.commit()

        # Initialize beds with correct numbering
        # First, remove any existing beds
        Bed.query.delete()
        db.session.commit()

        # Add standard beds for each zone
        zones = [
            ('red', 'critical', 'R', 5),
            ('orange', 'emergency', 'O', 4),
            ('blue', 'observational', 'B', 4),
            ('green', 'normal', 'G', 4),
        ]
        
        for color_zone, condition, prefix, count in zones:
            for i in range(1, count + 1):
                bed = Bed(
                    bed_number=f"{prefix}{i}",
                    color_zone=color_zone,
                    bed_type='standard',
                    condition_type=condition,
                    is_available=True,
                    is_active=True,
                    created_at=datetime.now()
                )
                db.session.add(bed)
                print(f"Added bed {bed.bed_number} in {color_zone} zone")
        
        db.session.commit()
        print("Database initialization complete!")

if __name__ == "__main__":
    init_database()
