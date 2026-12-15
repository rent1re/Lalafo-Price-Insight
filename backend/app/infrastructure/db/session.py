from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .models import Base


def open_database(url):
    engine = create_engine(url, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine)
