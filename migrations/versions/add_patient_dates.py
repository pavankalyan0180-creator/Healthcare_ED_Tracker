"""Add admission and discharge dates to Patient

Revision ID: add_patient_dates
Revises: 
Create Date: 2025-11-10

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'add_patient_dates'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # Add new columns to the patient table
    op.add_column('patient', sa.Column('admission_date', sa.DateTime, nullable=True))
    op.add_column('patient', sa.Column('discharge_date', sa.DateTime, nullable=True))
    op.add_column('patient', sa.Column('zone', sa.String(20), nullable=True))
    
    # Set default admission_date for existing records
    op.execute("UPDATE patient SET admission_date = CURRENT_TIMESTAMP WHERE admission_date IS NULL")
    op.execute("UPDATE patient SET zone = (SELECT color_zone FROM bed WHERE bed.current_patient_id = patient.id) WHERE zone IS NULL")

def downgrade():
    # Remove the columns
    op.drop_column('patient', 'admission_date')
    op.drop_column('patient', 'discharge_date')
    op.drop_column('patient', 'zone')