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
    
    print("--- Memory Usage ---")
    stdin, stdout, stderr = ssh.exec_command("free -m")
    print(stdout.read().decode())
    
    print("--- CPU Usage ---")
    stdin, stdout, stderr = ssh.exec_command("top -bn1 | head -n 10")
    print(stdout.read().decode())
    
    print("--- PM2 Status ---")
    stdin, stdout, stderr = ssh.exec_command("pm2 status")
    print(stdout.read().decode())

    ssh.close()
except Exception as e:
    print(f"Failed to check performance: {e}")
