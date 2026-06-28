import paramiko

def check_db():
    host = '37.27.90.154'
    port = 22
    username = 'root'
    password = 'MoootWeb3Server2026!'
    
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print("Connecting to VPS to check database...")
    try:
        ssh.connect(host, port, username, password, timeout=20)
        
        commands = """
        pm2 logs arena_runner --lines 20 --nostream
        """
        
        stdin, stdout, stderr = ssh.exec_command(commands)
        print("STDOUT:\n", stdout.read().decode())
        print("STDERR:\n", stderr.read().decode())
        
        ssh.close()
    except Exception as e:
        print(f"Failed to check VPS database: {e}")

if __name__ == "__main__":
    check_db()
