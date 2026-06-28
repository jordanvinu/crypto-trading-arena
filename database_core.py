import sqlite3
import datetime
from pathlib import Path
import config

DB_PATH = config.DATA_DIR / "dara_asi_core.db"

def init_db():
    """Initializes the SQLite Database with FTS5 for zero-RAM semantic search."""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    
    # FTS5 table for Episodic Memory (Trading lessons, directives, research)
    cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS memory USING fts5(
            topic, 
            content,
            timestamp UNINDEXED,
            source UNINDEXED
        )
    """)
    
    # FTS5 table for Conversational History
    cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS conversations USING fts5(
            sender, 
            message,
            timestamp UNINDEXED
        )
    """)
    
    conn.commit()
    conn.close()

def add_memory(topic: str, content: str, source: str = "SYSTEM"):
    """Inserts a new memory into the FTS5 database."""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    ts = datetime.datetime.now().isoformat()
    cursor.execute("INSERT INTO memory (topic, content, timestamp, source) VALUES (?, ?, ?, ?)", 
                   (topic, content, ts, source))
    conn.commit()
    conn.close()

def search_memory(query: str, limit: int = 5) -> list:
    """Searches the FTS5 memory table using SQLite Match syntax."""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    # Replace spaces with AND for strict matching, or just use raw query if simple
    safe_query = query.replace('"', '').strip()
    if not safe_query: return []
    
    # SQLite FTS5 requires matching syntax. We'll use a broad OR match if AND fails, 
    # but a simple phrase match or OR match is safest for natural language.
    # To handle natural language safely in FTS5, we extract words.
    words = [w for w in safe_query.replace(',', '').split() if len(w) > 2]
    if not words: return []
    
    fts_query = " OR ".join(words)
    
    try:
        cursor.execute("SELECT topic, content, timestamp, source FROM memory WHERE memory MATCH ? ORDER BY rank LIMIT ?", (fts_query, limit))
        results = [{"topic": row[0], "content": row[1], "timestamp": row[2], "source": row[3]} for row in cursor.fetchall()]
        return results
    except Exception as e:
        print(f"[DatabaseCore] Memory search error: {e}")
        return []
    finally:
        conn.close()

def add_conversation(sender: str, message: str, platform: str = "Telegram"):
    """Logs a message to the conversation history."""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    ts = datetime.datetime.now().isoformat()
    sender_with_platform = f"{sender} ({platform})"
    cursor.execute("INSERT INTO conversations (sender, message, timestamp) VALUES (?, ?, ?)", 
                   (sender_with_platform, message, ts))
    conn.commit()
    conn.close()

def get_recent_conversations(limit: int = 10) -> list:
    """Gets the most recent chronological conversation history."""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    try:
        # Since FTS5 doesn't auto-index rowid cleanly for sorting without a shadow table trick sometimes, 
        # but timestamp is unindexed. We can sort by rowid (implicit).
        cursor.execute("SELECT sender, message, timestamp FROM conversations ORDER BY rowid DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        # Reverse to get chronological
        rows.reverse()
        return [{"sender": r[0], "message": r[1], "timestamp": r[2]} for r in rows]
    except Exception as e:
        print(f"[DatabaseCore] Get conv error: {e}")
        return []
    finally:
        conn.close()

def search_conversations(query: str, limit: int = 3) -> list:
    """Searches past conversations for a specific topic."""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    words = [w for w in query.replace('"', '').replace(',', '').split() if len(w) > 2]
    if not words: return []
    fts_query = " OR ".join(words)
    try:
        cursor.execute("SELECT sender, message, timestamp FROM conversations WHERE conversations MATCH ? ORDER BY rank LIMIT ?", (fts_query, limit))
        return [{"sender": row[0], "message": row[1], "timestamp": row[2]} for row in cursor.fetchall()]
    except Exception as e:
        return []
    finally:
        conn.close()

# Initialize DB on load
init_db()
