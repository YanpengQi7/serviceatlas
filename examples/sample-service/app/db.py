"""Database access layer (PostgreSQL via psycopg)."""

import psycopg


class Database:
    """Thin repository over a PostgreSQL connection pool."""

    def __init__(self, dsn: str):
        self.dsn = dsn
        self._conn = psycopg.connect(dsn)

    def get_note(self, note_id: str) -> dict | None:
        with self._conn.cursor() as cur:
            cur.execute("SELECT id, body FROM notes WHERE id = %s", (note_id,))
            row = cur.fetchone()
            if row is None:
                return None
            return {"id": row[0], "body": row[1]}

    def create_note(self, note_id: str, body: str) -> dict:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO notes (id, body) VALUES (%s, %s)", (note_id, body)
            )
        self._conn.commit()
        return {"id": note_id, "body": body}

    def health(self) -> bool:
        with self._conn.cursor() as cur:
            cur.execute("SELECT 1")
            return cur.fetchone() is not None
