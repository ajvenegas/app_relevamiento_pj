from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, declarative_base
from config import settings

SQLALCHEMY_DATABASE_URL = settings.effective_database_url

if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    # Aseguramos que el directorio padre exista si usamos un archivo SQLite local/montado
    db_file = make_url(SQLALCHEMY_DATABASE_URL).database
    if db_file and db_file != ":memory:":
        parent_dir = Path(db_file).parent
        if str(parent_dir) and not parent_dir.exists():
            parent_dir.mkdir(parents=True, exist_ok=True)

    busy_timeout_ms = settings.sqlite_busy_timeout_ms
    journal_mode = settings.effective_sqlite_journal_mode

    # Configuración específica para SQLite en FastAPI
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={
            "check_same_thread": False,
            "timeout": max(1, busy_timeout_ms // 1000),
        },
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute(f"PRAGMA busy_timeout={busy_timeout_ms}")
        cursor.execute(f"PRAGMA journal_mode={journal_mode}")
        cursor.execute(
            "PRAGMA synchronous=NORMAL"
            if journal_mode == "WAL"
            else "PRAGMA synchronous=FULL"
        )
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.execute("PRAGMA cache_size=-32000")
        cursor.close()
else:
    # Configuración para PostgreSQL o MySQL
    engine = create_engine(SQLALCHEMY_DATABASE_URL)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
