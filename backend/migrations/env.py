from alembic import context

from app.storage import database

engine = database()
with engine.connect() as conn:
    conn.exec_driver_sql("PRAGMA journal_mode=WAL")
    conn.commit()
    context.configure(connection=conn)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
