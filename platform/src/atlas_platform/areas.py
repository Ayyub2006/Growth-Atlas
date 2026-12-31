"""Area master helpers."""


def get_or_create_area(conn, level: str, name: str, parent: int | None) -> int:
    """Area id for (level, name, parent), creating it if absent."""
    row = conn.execute(
        "SELECT id FROM area WHERE level=%s AND name=%s AND parent_id IS NOT DISTINCT FROM %s",
        (level, name, parent),
    ).fetchone()
    if row:
        return row[0]
    return conn.execute(
        "INSERT INTO area(level, name, parent_id) VALUES (%s,%s,%s) RETURNING id",
        (level, name, parent),
    ).fetchone()[0]
