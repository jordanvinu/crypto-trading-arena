import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect('37.27.90.154', 22, 'root', 'MoootWeb3Server2026!', timeout=20)

# Check the deployed bot_autonomous.py for the fix
stdin, stdout, stderr = ssh.exec_command("grep -n 'total_return_pct\\|pnl_pct' /root/crypto-trading-arena/bot_autonomous.py")
print("=== bot_autonomous.py grep results ===")
print(stdout.read().decode())

# Check latest arena runner logs for errors
stdin, stdout, stderr = ssh.exec_command("tail -10 /root/.pm2/logs/arena-runner-out.log")
print("=== Latest arena_runner output ===")
print(stdout.read().decode())

# Check dashboard_data.json timestamp
stdin, stdout, stderr = ssh.exec_command("python3 -c \"import json; d=json.load(open('/root/crypto-trading-arena/data/dashboard_data.json')); print('Timestamp:', d['timestamp'])\"")
print("=== Dashboard data timestamp ===")
print(stdout.read().decode())

ssh.close()
