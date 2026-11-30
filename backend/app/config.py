from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .settings import ROOT, database_url
from .security_config import load_security

url = database_url()
load_dotenv(ROOT / ".env")
security = load_security(url)
origin = security.origin
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
Database = sessionmaker(engine, expire_on_commit=False)


def database():
    with Database() as session:
        yield session

