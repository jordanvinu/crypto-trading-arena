import sqlite3
import os
import paramiko

def wipe_local_db():
    db_path = "arena.db"
    if os.path.exists(db_path):
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("DELETE FROM trades")
        c.execute("DELETE FROM bot_state")
        conn.commit()
        conn.close()
        print("Local database wiped successfully.")
    else:
        print("Local database not found.")

def wipe_vps_db():
    host = '37.27.90.154'
    port = 22
    username = 'root'
    password = 'MoootWeb3Server2026!'
    
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print("Connecting to VPS to wipe remote database...")
    try:
        ssh.connect(host, port, username, password, timeout=20)
        
        commands = """
        sqlite3 /root/crypto-trading-arena/arena.db "DELETE FROM trades; DELETE FROM bot_state;"
        pm2 restart arena_runner
        """
        
        stdin, stdout, stderr = ssh.exec_command(commands)
        print("VPS Wipe OUT:", stdout.read().decode())
        print("VPS Wipe ERR:", stderr.read().decode())
        
        ssh.close()
        print("VPS database wiped and engine restarted successfully.")
    except Exception as e:
        print(f"Failed to wipe VPS database: {e}")

if __name__ == "__main__":
    wipe_local_db()
    wipe_vps_db()
