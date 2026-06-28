import paramiko
import sys

host = '37.27.90.154'
port = 22
username = 'root'
password = 'MoootWeb3Server2026!'

try:
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, port, username, password, timeout=10)
    
    print("--- system.log ---")
    stdin, stdout, stderr = ssh.exec_command("tail -n 30 /root/crypto-trading-arena/data/system.log")
    print(stdout.read().decode())

    print("--- pm2 arena_runner logs ---")
    stdin, stdout, stderr = ssh.exec_command("pm2 logs arena_runner --lines 30 --nostream")
    print(stdout.read().decode())

    ssh.close()
except Exception as e:
    print(f"Failed to check logs: {e}")
