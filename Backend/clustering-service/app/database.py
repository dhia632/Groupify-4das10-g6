"""Connexion SQLAlchemy à la base PostgreSQL privée du ML Clustering Engine."""
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import DATABASE_URL

if not DATABASE_URL:
    raise RuntimeError(
        "La variable d'environnement DATABASE_URL est obligatoire. "
        "Copiez .env.example vers .env et renseignez votre URL PostgreSQL."
    )

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
