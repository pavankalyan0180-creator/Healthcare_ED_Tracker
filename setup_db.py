from app import app, db
from datetime import datetime, UTC

class Bed(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bed_number = db.Column(db.String(20), unique=True, nullable=False)
    color_zone = db.Column(db.String(20), nullable=False)  # red, orange, blue, green
    bed_type = db.Column(db.String(20), default='standard')  # standard or additional
    condition_type = db.Column(db.String(20), default='normal')  # critical, emergency, observational, normal
    is_available = db.Column(db.Boolean, default=True)
    is_active = db.Column(db.Boolean, default=True)  # for soft deletion
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now(UTC))
    last_modified = db.Column(db.DateTime, default=datetime.now(UTC), onupdate=datetime.now(UTC))

def init_database():
    with app.app_context():
        # Create tables
        db.create_all()
        
        # Clear existing beds
        Bed.query.delete()
        db.session.commit()
        
        # Create standard beds
        beds = []
        
        # Zone configurations
        zone_configs = [
            # (start_num, end_num, zone, condition_type)
            (1, 6, 'red', 'critical'),      # Red Zone: Beds 1-5
            (6, 10, 'orange', 'emergency'), # Orange Zone: Beds 6-9
            (10, 14, 'blue', 'observational'), # Blue Zone: Beds 10-13
            (14, 18, 'green', 'normal')     # Green Zone: Beds 14-17
        ]
        
        for start_num, end_num, zone, condition in zone_configs:
            for i in range(start_num, end_num):
                bed = Bed(
                    bed_number=f"Bed-{i}",
                    color_zone=zone,
                    bed_type="standard",
                    condition_type=condition,
                    is_available=True,
                    is_active=True,
                    notes=f"Standard {zone.title()} Zone Bed"
                )
                beds.append(bed)
                print(f"Created {bed.bed_number} in {zone} zone")
        
        # Save all beds
        db.session.bulk_save_objects(beds)
        db.session.commit()
        print(f"\nSuccessfully initialized {len(beds)} standard beds")

if __name__ == "__main__":
    print("Starting database initialization...")
    init_database()
    print("\nDatabase initialization completed!")
