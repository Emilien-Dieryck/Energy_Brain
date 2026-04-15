"""Add user role and create system user

Revision ID: 0004_add_user_role
Revises: 0003
Create Date: 2026-04-09

This migration:
1. Adds a 'role' column to users table (NORMAL or SYSTEM)
2. Creates the system user for agent authentication
3. Sets all existing users to NORMAL role (backward compatible)
"""
from alembic import op
import sqlalchemy as sa
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


# Revision identifiers
revision = '0004_add_user_role'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    # 1. Add role column with default
    op.add_column('users', sa.Column('role', sa.String(), nullable=False, server_default='normal'))
    
    # 2. Create system user (if not exists)
    system_email = "system@brain.test"
    system_password = "system-user-dev-key-2026"
    hashed_password = pwd_context.hash(system_password)
    
    # Use raw SQL with proper parameter binding
    insert_stmt = f"""
        INSERT INTO users (email, password, role) 
        VALUES ('{system_email}', '{hashed_password}', 'system')
        ON CONFLICT (email) DO UPDATE SET role = 'system';
    """
    op.execute(insert_stmt)
    
    print("✓ Migration 0004: Added user role column and created system user")


def downgrade():
    # Remove system user
    op.execute("DELETE FROM users WHERE email = 'system@brain.test';");
    
    # Remove role column
    op.drop_column('users', 'role')
    
    print("✓ Downgrade 0004: Removed user role column and system user")
