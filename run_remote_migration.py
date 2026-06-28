import os
import paramiko

def run_remote_migration():
    host = '37.27.90.154'
    port = 22
    username = 'root'
    password = 'MoootWeb3Server2026!'
    
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print("Connecting...")
    ssh.connect(host, port, username, password, timeout=20)
    
    # First, let's stop PM2 so nothing is writing to old state or creating blank state
    print("Stopping arena_runner...")
    ssh.exec_command("pm2 stop arena_runner")
    
    # Run migration
    print("Running migration script...")
    stdin, stdout, stderr = ssh.exec_command("cd /root/crypto-trading-arena && ./venv/bin/python migrate_to_sqlite.py")
    out = stdout.read().decode()
    err = stderr.read().decode()
    print("OUT:", out)
    print("ERR:", err)
    
    print("Restarting arena_runner...")
    ssh.exec_command("pm2 start arena_runner")
    ssh.close()
    print("Done!")

if __name__ == "__main__":
    run_remote_migration()
