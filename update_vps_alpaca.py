import paramiko

def update_vps():
    host = '37.27.90.154'
    port = 22
    username = 'root'
    password = 'MoootWeb3Server2026!'
    
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print("Connecting...")
    ssh.connect(host, port, username, password, timeout=20)
    
    commands = """
    # Remove old alpaca keys if any
    sed -i '/ALPACA_API_KEY/d' /root/crypto-trading-arena/.env
    sed -i '/ALPACA_API_SECRET/d' /root/crypto-trading-arena/.env
    sed -i '/USE_PAPER_TRADING/d' /root/crypto-trading-arena/.env
    
    echo "USE_PAPER_TRADING=True" >> /root/crypto-trading-arena/.env
    echo "ALPACA_API_KEY=PKBUOBNUMMNNWXK37VMIWDJRWO" >> /root/crypto-trading-arena/.env
    echo "ALPACA_API_SECRET=DPEbQhKQZHmeidLom7wKvc3vkGd9jd3jE61ZxttkTv2b" >> /root/crypto-trading-arena/.env
    
    pm2 restart arena_runner
    """
    
    stdin, stdout, stderr = ssh.exec_command(commands)
    print("OUT:", stdout.read().decode())
    print("ERR:", stderr.read().decode())
    
    ssh.close()
    print("Done!")

if __name__ == "__main__":
    update_vps()
