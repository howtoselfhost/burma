"""
Database migration script to add image_path column.
Run this script once to update your existing database.
"""
import sys
from pathlib import Path

# Add the app directory to path
app_dir = Path(__file__).resolve().parent / "app"
sys.path.insert(0, str(app_dir.parent))

from app.db import SessionLocal, engine, Base
from app.models import Post, Source
from sqlalchemy import inspect, text

def migrate_database():
    """Add missing columns to existing database."""
    print("Starting database migration...")
    
    with SessionLocal() as db:
        # Check if image_path column exists
        inspector = inspect(engine)
        columns = [col['name'] for col in inspector.get_columns('posts')]
        
        if 'image_path' not in columns:
            print("Adding image_path column to posts table...")
            try:
                # For SQLite
                db.execute(text("ALTER TABLE posts ADD COLUMN image_path VARCHAR(600)"))
                db.commit()
                print("✓ Added image_path column")
            except Exception as e:
                print(f"Error adding column: {e}")
                db.rollback()
        else:
            print("✓ image_path column already exists")
        
        print("Database migration completed!")

if __name__ == "__main__":
    migrate_database()