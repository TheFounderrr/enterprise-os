from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .database_config import demo_connect_args
from .settings import ROOT, database_url
from .security_config import load_security

url = database_url()
load_dotenv(ROOT / ".env")
security = load_security(url)
origin = security.origin
demo_pool = {"pool_size": 2, "max_overflow": 0, "pool_timeout": 3,
             "connect_args": demo_connect_args()} if security.environment == "demo" else {}
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True, **demo_pool)
Database = sessionmaker(engine, expire_on_commit=False)


def database():
    with Database() as session:
        yield session

