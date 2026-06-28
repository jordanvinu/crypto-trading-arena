import paramiko

host = '37.27.90.154'
port = 22
username = 'root'
password = 'MoootWeb3Server2026!'

print("Connecting to VPS to wipe data...")
ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
try:
    ssh.connect(host, port, username, password, timeout=20)
    stdin, stdout, stderr = ssh.exec_command("rm -rf /root/crypto-trading-arena/data/* /root/crypto-trading-arena/local_dashboard_data.json /root/crypto-trading-arena/arena_state.pkl")
    print(stdout.read().decode())
    print(stderr.read().decode())
    
    # Restart PM2 to rebuild from clean slate
    print("Restarting PM2...")
    stdin, stdout, stderr = ssh.exec_command("pm2 restart all")
    print(stdout.read().decode())
    
    print("Wipe complete.")
finally:
    ssh.close()
