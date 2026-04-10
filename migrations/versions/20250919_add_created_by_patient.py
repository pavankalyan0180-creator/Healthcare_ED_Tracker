"""
Add created_by column to patient table

Revision ID: 20250919_add_created_by_patient
Revises: 1a2b3c4d5e6f
Create Date: 2025-09-19
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '20250919_add_created_by_patient'
down_revision = '1a2b3c4d5e6f'
branch_labels = None
depends_on = None
from alembic import op
import sqlalchemy as sa

def upgrade():
    op.add_column('patient', sa.Column('created_by', sa.String(length=120), nullable=True))

def downgrade():
    op.drop_column('patient', 'created_by')
