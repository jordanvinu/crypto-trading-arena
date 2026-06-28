import paramiko
from scp import SCPClient
import sys

host = '37.27.90.154'
port = 22
username = 'root'
password = 'MoootWeb3Server2026!'

print("Connecting to VPS...")
ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

try:
    ssh.connect(host, port, username, password, timeout=20)
    print("Connected! Uploading arena.tar.gz...")
    
    with SCPClient(ssh.get_transport()) as scp:
        scp.put('arena.tar.gz', '/root/arena.tar.gz')
        
    print("Upload complete. Running deployment script...")
    
    commands = """
    set -e
    mkdir -p /root/crypto-trading-arena
    cd /root/crypto-trading-arena
    tar -xzf /root/arena.tar.gz
    
    # Install system deps
    sudo apt-get update -y
    sudo apt-get install -y python3 python3-pip python3-venv nodejs
    
    # Install PM2
    if ! command -v pm2 &> /dev/null; then
        sudo npm install -g pm2
    fi
    
    # Setup venv
    python3 -m venv venv
    source venv/bin/activate
    
    cat << 'EOF' > requirements.txt
pandas
numpy
requests
websocket-client
ccxt
python-dotenv
google-generativeai
beautifulsoup4
EOF

    pip install -q -r requirements.txt
    
    # Install Ollama if not already installed
    if ! command -v ollama &> /dev/null; then
        echo ">>> Installing Ollama..."
        curl -fsSL https://ollama.com/install.sh | sh
        echo ">>> Ollama installed!"
    else
        echo ">>> Ollama already installed."
    fi
    
    # Ensure Ollama service is running
    sudo systemctl enable ollama 2>/dev/null || true
    sudo systemctl start ollama 2>/dev/null || true
    
    # Pull the AI model (will skip if already downloaded)
    echo ">>> Pulling qwen2.5:1.5b model (this may take a few minutes on first run)..."
    ollama pull qwen2.5:1.5b
    echo ">>> Model ready!"
    
    # Restart services
    pm2 stop all || true
    pm2 delete all || true
    
    pm2 start arena_runner.py --interpreter ./venv/bin/python --name arena_runner -- --interval 30
    pm2 start telegram_bridge.py --interpreter ./venv/bin/python --name telegram_bridge
    pm2 start web_server.py --interpreter ./venv/bin/python --name web_dashboard
    pm2 save
    
    pm2 list
    """
    
    stdin, stdout, stderr = ssh.exec_command(commands, timeout=300)
    
    for line in stdout:
        print("STDOUT:", line.encode('ascii', 'ignore').decode('ascii').strip('\n'))
    for line in stderr:
        print("STDERR:", line.encode('ascii', 'ignore').decode('ascii').strip('\n'))
        
    print("Deployment done!")
    
except Exception as e:
    print(f"Error: {e}")
finally:
    ssh.close()
