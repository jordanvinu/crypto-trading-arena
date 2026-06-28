import paramiko

host = '37.27.90.154'
port = 22
username = 'root'
password = 'MoootWeb3Server2026!'

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

try:
    ssh.connect(host, port, username, password, timeout=10)
    with open("vps_logs.txt", "w", encoding="utf-8") as f:
        f.write("=== ARENA RUNNER LOGS ===\n")
        stdin, stdout, stderr = ssh.exec_command("pm2 logs arena_runner --lines 50 --nostream")
        for line in stdout: f.write(line)
        for line in stderr: f.write(line)
        
        f.write("\n=== TELEGRAM BRIDGE LOGS ===\n")
        stdin, stdout, stderr = ssh.exec_command("pm2 logs telegram_bridge --lines 50 --nostream")
        for line in stdout: f.write(line)
        for line in stderr: f.write(line)
        
        f.write("\n=== WEB SERVER LOGS ===\n")
        stdin, stdout, stderr = ssh.exec_command("pm2 logs web_dashboard --lines 50 --nostream")
        for line in stdout: f.write(line)
        for line in stderr: f.write(line)
except Exception as e:
    print(e)
finally:
    ssh.close()
