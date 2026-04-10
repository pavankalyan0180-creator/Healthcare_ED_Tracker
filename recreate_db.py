from app import app, db, init_beds

with app.app_context():
    db.create_all()
    init_beds()

print("Database recreated successfully!")
