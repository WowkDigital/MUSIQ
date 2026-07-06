import os
import sqlite3
from typing import List, Dict, Any, Tuple

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "photos.db")

# Whitelist for dynamic query parts to prevent SQL injection
ALLOWED_SORT_COLUMNS = {
    "file_path",
    "score_aesthetic",
    "attr_sharpness",
    "attr_composition",
    "attr_exposure",
    "attr_color",
    "processed_at"
}
ALLOWED_ORDER_DIRECTIONS = {"ASC", "DESC"}

def get_db_connection() -> sqlite3.Connection:
    """Establish a connection to the SQLite database with dict factory mapping."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize the SQLite database schema and create necessary indexes."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Core photos table storing file path and aesthetic attributes
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS photos (
                file_path TEXT PRIMARY KEY,
                score_aesthetic REAL NOT NULL,
                attr_sharpness REAL NOT NULL,
                attr_composition REAL NOT NULL,
                attr_exposure REAL NOT NULL,
                attr_color REAL NOT NULL,
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create indexes on metric columns for fast read/sort/filter operations
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_score_aesthetic ON photos(score_aesthetic)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_attr_sharpness ON photos(attr_sharpness)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_attr_composition ON photos(attr_composition)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_attr_exposure ON photos(attr_exposure)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_attr_color ON photos(attr_color)")
        
        conn.commit()

def upsert_photo_metrics(
    file_path: str,
    score_aesthetic: float,
    attr_sharpness: float,
    attr_composition: float,
    attr_exposure: float,
    attr_color: float
):
    """Insert or update metrics for a given photo file path using a parameterized query."""
    with get_db_connection() as conn:
        conn.execute(
            """
            INSERT INTO photos (
                file_path, score_aesthetic, attr_sharpness, attr_composition, attr_exposure, attr_color
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(file_path) DO UPDATE SET
                score_aesthetic = excluded.score_aesthetic,
                attr_sharpness = excluded.attr_sharpness,
                attr_composition = excluded.attr_composition,
                attr_exposure = excluded.attr_exposure,
                attr_color = excluded.attr_color,
                processed_at = CURRENT_TIMESTAMP
            """,
            (file_path, score_aesthetic, attr_sharpness, attr_composition, attr_exposure, attr_color)
        )
        conn.commit()

def bulk_upsert_photo_metrics(records: List[Tuple[str, float, float, float, float, float]]):
    """Insert or update metrics for multiple photos in a single database transaction."""
    if not records:
        return
    with get_db_connection() as conn:
        conn.executemany(
            """
            INSERT INTO photos (
                file_path, score_aesthetic, attr_sharpness, attr_composition, attr_exposure, attr_color
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(file_path) DO UPDATE SET
                score_aesthetic = excluded.score_aesthetic,
                attr_sharpness = excluded.attr_sharpness,
                attr_composition = excluded.attr_composition,
                attr_exposure = excluded.attr_exposure,
                attr_color = excluded.attr_color,
                processed_at = CURRENT_TIMESTAMP
            """,
            records
        )
        conn.commit()

def get_photos(
    sort_by: str = "score_aesthetic",
    order: str = "DESC",
    min_aesthetic: float = 0.0,
    min_sharpness: float = 0.0,
    min_composition: float = 0.0,
    min_exposure: float = 0.0,
    min_color: float = 0.0,
    limit: int = 100,
    offset: int = 0
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Retrieve photos sorted and filtered dynamically based on query parameters.
    Returns a tuple of (photo list, total count).
    """
    # Strict validation of dynamic sorting components (SQL injection prevention)
    if sort_by not in ALLOWED_SORT_COLUMNS:
        sort_by = "score_aesthetic"
    if order.upper() not in ALLOWED_ORDER_DIRECTIONS:
        order = "DESC"

    query_parts = [
        "SELECT file_path, score_aesthetic, attr_sharpness, attr_composition, attr_exposure, attr_color, processed_at",
        "FROM photos",
        "WHERE score_aesthetic >= ?",
        "AND attr_sharpness >= ?",
        "AND attr_composition >= ?",
        "AND attr_exposure >= ?",
        "AND attr_color >= ?"
    ]
    
    params = [
        min_aesthetic,
        min_sharpness,
        min_composition,
        min_exposure,
        min_color
    ]
    
    # Count query for pagination meta
    count_query = "SELECT COUNT(*) FROM photos " + " ".join(query_parts[2:])
    
    # Add dynamic ordering (safely validated using whitelists)
    query_parts.append(f"ORDER BY {sort_by} {order}")
    
    # Add pagination
    query_parts.append("LIMIT ? OFFSET ?")
    params.extend([limit, offset])
    
    final_query = "\n".join(query_parts)
    
    with get_db_connection() as conn:
        # Get total count first
        cursor = conn.cursor()
        cursor.execute(count_query, params[:-2])
        total_count = cursor.fetchone()[0]
        
        # Get current page photos
        cursor.execute(final_query, params)
        rows = cursor.fetchall()
        
        photos = [dict(row) for row in rows]
        return photos, total_count
