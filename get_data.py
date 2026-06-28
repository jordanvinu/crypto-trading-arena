import paramiko

host = '37.27.90.154'
port = 22
username = 'root'
password = 'MoootWeb3Server2026!'

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

try:
    ssh.connect(host, port, username, password, timeout=10)
    stdin, stdout, stderr = ssh.exec_command("cat /root/crypto-trading-arena/data/dashboard_data.json")
    data = stdout.read().decode('utf-8')
    with open("local_dashboard_data.json", "w", encoding="utf-8") as f:
        f.write(data)
    print("Downloaded dashboard_data.json")
except Exception as e:
    print(e)
finally:
    ssh.close()
