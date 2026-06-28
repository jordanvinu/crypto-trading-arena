import paramiko
import sys
import io

host = '37.27.90.154'
port = 22
username = 'root'
password = 'MoootWeb3Server2026!'

with io.open('vps_safe_out.txt', 'w', encoding='utf-8') as f:
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(host, port, username, password, timeout=20)
        
        stdin, stdout, stderr = ssh.exec_command("pm2 status")
        f.write("PM2 STATUS:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")
        
        stdin, stdout, stderr = ssh.exec_command("pm2 logs arena_runner --lines 30 --nostream")
        f.write("ARENA RUNNER LOGS:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")
        f.write(stderr.read().decode('utf-8', errors='ignore') + "\n")

        stdin, stdout, stderr = ssh.exec_command("pm2 logs telegram_bridge --lines 30 --nostream")
        f.write("TELEGRAM BRIDGE LOGS:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")
        f.write(stderr.read().decode('utf-8', errors='ignore') + "\n")
        
        stdin, stdout, stderr = ssh.exec_command("pm2 logs web_dashboard --lines 30 --nostream")
        f.write("WEB DASHBOARD LOGS:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")
        f.write(stderr.read().decode('utf-8', errors='ignore') + "\n")

        stdin, stdout, stderr = ssh.exec_command("curl -sI http://127.0.0.1/data/dashboard_data.json 2>&1 | head -5")
        f.write("LOCALHOST CURL TEST:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")

        stdin, stdout, stderr = ssh.exec_command("iptables -L INPUT -n --line-numbers 2>&1 | head -20")
        f.write("FIREWALL RULES:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")

        stdin, stdout, stderr = ssh.exec_command("ss -tlnp | grep ':80'")
        f.write("PORT 80 LISTENERS:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")

        stdin, stdout, stderr = ssh.exec_command("ls -la /root/crypto-trading-arena/data/dashboard_data.json 2>&1")
        f.write("DASHBOARD DATA FILE:\n")
        f.write(stdout.read().decode('utf-8', errors='ignore') + "\n")

    finally:
        ssh.close()
