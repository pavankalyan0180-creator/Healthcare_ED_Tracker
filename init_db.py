import os
from app import db, UserRole, Bed, BASE_DIR
from werkzeug.security import generate_password_hash

def init_db():
    from app import app
    
    # Get the database file path
    db_path = os.path.join(BASE_DIR, 'ed.db')
    
    # Remove the existing database if it exists
    if os.path.exists(db_path):
        try:
            os.remove(db_path)
            print(f"Removed existing database: {db_path}")
        except Exception as e:
            print(f"Error removing database: {e}")
            return False

    # Create all tables
    try:
        with app.app_context():
            db.create_all()
            print("Created new database with all tables")

            # Create an initial admin user
            admin = UserRole(
                username='admin',
                role='HOD',
                department='Emergency'
            )
            admin.set_password('admin123')
            db.session.add(admin)

            # Initialize standard beds
            print("\nInitializing standard beds...")
            beds = []
            
            # Red Zone (5 beds)
            for i in range(1, 6):
                bed = Bed(
                    bed_number=f'R{i}',
                    color_zone='red',
                    bed_type='standard',
                    condition_type='critical',
                    is_available=True,
                    is_active=True,
                    notes='Standard Red Zone Bed'
                )
                print(f"Created R{i} in red zone")
                beds.append(bed)
            
            # Orange Zone (4 beds)
            for i in range(1, 5):
                bed = Bed(
                    bed_number=f'O{i}',
                    color_zone='orange',
                    bed_type='standard',
                    condition_type='emergency',
                    is_available=True,
                    is_active=True,
                    notes='Standard Orange Zone Bed'
                )
                print(f"Created O{i} in orange zone")
                beds.append(bed)
            
            # Blue Zone (4 beds)
            for i in range(1, 5):
                bed = Bed(
                    bed_number=f'B{i}',
                    color_zone='blue',
                    bed_type='standard',
                    condition_type='observational',
                    is_available=True,
                    is_active=True,
                    notes='Standard Blue Zone Bed'
                )
                print(f"Created B{i} in blue zone")
                beds.append(bed)
            
            # Green Zone (4 beds)
            for i in range(1, 5):
                bed = Bed(
                    bed_number=f'G{i}',
                    color_zone='green',
                    bed_type='standard',
                    condition_type='normal',
                    is_available=True,
                    is_active=True,
                    notes='Standard Green Zone Bed'
                )
                print(f"Created G{i} in green zone")
                beds.append(bed)

            # Add all beds and commit
            db.session.bulk_save_objects(beds)
            db.session.commit()
            print(f"Successfully initialized {len(beds)} standard beds")

            print("\nDatabase initialized successfully!")
            print("\nDefault admin account created:")
            print("Username: admin")
            print("Password: admin123")
            print("Role: HOD")
            return True

        # Create an initial admin user
        admin = UserRole(
            username='admin',
            role='HOD',
            department='Emergency'
        )
        admin.set_password('admin123')
        db.session.add(admin)

        # Initialize standard beds
        print("\nInitializing standard beds...")
        beds = []
        
        # Red Zone (5 beds)
        for i in range(1, 6):
            bed = Bed(
                bed_number=f'R{i}',
                color_zone='red',
                bed_type='standard',
                condition_type='critical',
                is_available=True,
                is_active=True,
                notes='Standard Red Zone Bed'
            )
            print(f"Created R{i} in red zone")
            beds.append(bed)
        
        # Orange Zone (4 beds)
        for i in range(1, 5):
            bed = Bed(
                bed_number=f'O{i}',
                color_zone='orange',
                bed_type='standard',
                condition_type='emergency',
                is_available=True,
                is_active=True,
                notes='Standard Orange Zone Bed'
            )
            print(f"Created O{i} in orange zone")
            beds.append(bed)
        
        # Blue Zone (4 beds)
        for i in range(1, 5):
            bed = Bed(
                bed_number=f'B{i}',
                color_zone='blue',
                bed_type='standard',
                condition_type='observational',
                is_available=True,
                is_active=True,
                notes='Standard Blue Zone Bed'
            )
            print(f"Created B{i} in blue zone")
            beds.append(bed)
        
        # Green Zone (4 beds)
        for i in range(1, 5):
            bed = Bed(
                bed_number=f'G{i}',
                color_zone='green',
                bed_type='standard',
                condition_type='normal',
                is_available=True,
                is_active=True,
                notes='Standard Green Zone Bed'
            )
            print(f"Created G{i} in green zone")
            beds.append(bed)

        # Add all beds and commit
        db.session.bulk_save_objects(beds)
        db.session.commit()
        print(f"Successfully initialized {len(beds)} standard beds")

        print("\nDatabase initialized successfully!")
        print("\nDefault admin account created:")
        print("Username: admin")
        print("Password: admin123")
        print("Role: HOD")
        return True
    except Exception as e:
        print(f"Error initializing database: {e}")
        return False

if __name__ == '__main__':
    print("Starting database initialization...")
    success = init_db()
    if success:
        print("\nDatabase initialization completed successfully!")
    else:
        print("\nDatabase initialization failed!")
