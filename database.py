import sqlite3
import json
import config

try:
    import psycopg2
    from psycopg2.extras import DictCursor
    # Check if Postgres is configured
    if config.POSTGRES_USER and config.POSTGRES_USER != "postgres":
        pg_conn = psycopg2.connect(
            dbname=config.POSTGRES_DB,
            user=config.POSTGRES_USER,
            password=config.POSTGRES_PASSWORD,
            host=config.POSTGRES_HOST,
            port=config.POSTGRES_PORT,
            connect_timeout=3
        )
        pg_conn.close() # Test successful
        IS_POSTGRES = True
        print("🟢 [Database] Connected to PostgreSQL Enterprise Storage.")
    else:
        IS_POSTGRES = False
        print("🟡 [Database] PostgreSQL not fully configured. Using SQLite fallback.")
except Exception as e:
    IS_POSTGRES = False
    print(f"🟡 [Database] PostgreSQL unavailable ({e}). Using SQLite fallback.")


def get_connection():
    if IS_POSTGRES:
        conn = psycopg2.connect(
            dbname=config.POSTGRES_DB,
            user=config.POSTGRES_USER,
            password=config.POSTGRES_PASSWORD,
            host=config.POSTGRES_HOST,
            port=config.POSTGRES_PORT
        )
        return conn, conn.cursor(cursor_factory=DictCursor)
    else:
        conn = sqlite3.connect(config.DATABASE_FILE, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
        except:
            pass
        return conn, conn.cursor()

def exec_q(c, query, params=()):
    if IS_POSTGRES:
        query = query.replace("?", "%s")
    c.execute(query, params)

def init_db():
    conn, c = get_connection()
    
    pk_type = "SERIAL" if IS_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
    
    # Create trades table
    exec_q(c, f'''
        CREATE TABLE IF NOT EXISTS trades (
            id {pk_type},
            timestamp TEXT,
            bot_name TEXT,
            side TEXT,
            amount REAL,
            price REAL,
            total_usd REAL,
            fee_usd REAL,
            usd_balance_after REAL,
            crypto_balance_after REAL,
            symbol TEXT,
            mint TEXT,
            entry_price REAL,
            realized_pnl REAL,
            action TEXT,
            engine TEXT
        )
    ''')
    
    # Create bot_state table
    exec_q(c, f'''
        CREATE TABLE IF NOT EXISTS bot_state (
            bot_name TEXT PRIMARY KEY,
            usd_balance REAL,
            crypto_balance REAL,
            current_position_json TEXT,
            last_updated TEXT
        )
    ''')
    
    exec_q(c, f'''
        CREATE TABLE IF NOT EXISTS dara_blacklist (
            ticker VARCHAR(20) PRIMARY KEY,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reason TEXT
        )
    ''')

    conn.commit()
    # Create system_logs table
    exec_q(c, f'''
        CREATE TABLE IF NOT EXISTS system_logs (
            id {pk_type},
            timestamp TEXT,
            level TEXT,
            message TEXT
        )
    ''')
    
    # Attempt to add engine column if it doesn't exist
    try:
        exec_q(c, "ALTER TABLE trades ADD COLUMN engine TEXT")
    except Exception:
        pass

    conn.commit()
    c.close()
    conn.close()

def insert_trade(trade: dict):
    conn, c = get_connection()
    exec_q(c, '''
        INSERT INTO trades (
            timestamp, bot_name, side, amount, price, total_usd, fee_usd, 
            usd_balance_after, crypto_balance_after, symbol, mint, 
            entry_price, realized_pnl, action, engine
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        trade.get('timestamp'), trade.get('bot_name'), trade.get('side'), trade.get('amount'), 
        trade.get('price'), trade.get('total_usd'), trade.get('fee_usd'), trade.get('usd_balance_after'), 
        trade.get('crypto_balance_after'), trade.get('symbol'), trade.get('mint'), trade.get('entry_price'), 
        trade.get('realized_pnl'), trade.get('action'), trade.get('engine')
    ))
    conn.commit()
    c.close()
    conn.close()

def get_recent_trades(limit=1000):
    conn, c = get_connection()
    exec_q(c, 'SELECT * FROM trades ORDER BY timestamp DESC, id DESC LIMIT ?', (limit,))
    rows = c.fetchall()
    c.close()
    conn.close()
    
    return [dict(row) for row in rows]

def get_dara_blacklist() -> list:
    try:
        conn, c = get_connection()
        exec_q(c, "SELECT ticker FROM dara_blacklist")
        rows = c.fetchall()
        c.close()
        conn.close()
        return [row[0] for row in rows]
    except Exception as e:
        print(f"[Database] Error fetching blacklist: {e}")
        return []

def save_bot_state(bot_name: str, usd_balance: float, crypto_balance: float, current_position: dict):
    conn, c = get_connection()
    import datetime
    now = datetime.datetime.now().isoformat()
    pos_json = json.dumps(current_position) if current_position else None
    
    exec_q(c, '''
        INSERT INTO bot_state (bot_name, usd_balance, crypto_balance, current_position_json, last_updated)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(bot_name) DO UPDATE SET
            usd_balance=excluded.usd_balance,
            crypto_balance=excluded.crypto_balance,
            current_position_json=excluded.current_position_json,
            last_updated=excluded.last_updated
    ''', (bot_name, usd_balance, crypto_balance, pos_json, now))
    
    conn.commit()
    c.close()
    conn.close()

def load_all_bot_states():
    conn, c = get_connection()
    exec_q(c, 'SELECT * FROM bot_state')
    rows = c.fetchall()
    c.close()
    conn.close()
    
    states = []
    for row in rows:
        usd_bal = float(row['usd_balance'])
        crypto_bal = float(row['crypto_balance'])
        pos = json.loads(row['current_position_json']) if row['current_position_json'] else None
        
        pos_val = 0.0
        if pos:
            pos_val = pos.get('usd_value', pos.get('margin', 0.0))
            if pos_val == 0.0 and 'entry_price' in pos and crypto_bal > 0:
                pos_val = crypto_bal * pos.get('entry_price', 0.0)
        equity = usd_bal + pos_val
        
        states.append({
            'name': row['bot_name'],
            'usd_balance': usd_bal,
            'crypto_balance': crypto_bal,
            'current_equity': equity,
            'current_position': pos
        })
    return states

def insert_log(log_msg: str, level: str = "INFO"):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn, c = get_connection()
    exec_q(c, 'INSERT INTO system_logs (timestamp, level, message) VALUES (?, ?, ?)', (now, level, log_msg))
    conn.commit()
    c.close()
    conn.close()

def get_recent_logs(limit=40):
    conn, c = get_connection()
    exec_q(c, 'SELECT * FROM system_logs ORDER BY id DESC LIMIT ?', (limit,))
    rows = c.fetchall()
    c.close()
    conn.close()
    
    return [f"[{row['timestamp']}] [{row['level']}] {row['message']}" for row in rows]
