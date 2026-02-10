from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase


from .config import settings
from pathlib import Path

# Ensure that the instance directory exists when using a relative SQLite
# database URL.  SQLAlchemy does not create parent directories
# automatically, so without this the application would fail on first run
# if the directory is missing.  Only act when the URL begins with
# sqlite:///instance/.
if settings.DB_URL.startswith("sqlite:///instance/"):
    db_path = settings.DB_URL[len("sqlite:///") :]
    parent = Path(db_path).resolve().parent
    parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(settings.DB_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def init_db():
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
