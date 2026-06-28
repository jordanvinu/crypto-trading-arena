import paramiko
import sys

sys.stdout.reconfigure(encoding='utf-8')

host = '37.27.90.154'
port = 22
username = 'root'
password = 'MoootWeb3Server2026!'

try:
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, port, username, password, timeout=20)
    
    def run_cmd(cmd):
        print(f"Running: {cmd}")
        stdin, stdout, stderr = ssh.exec_command(cmd)
        exit_status = stdout.channel.recv_exit_status()
        out = stdout.read().decode('utf-8').strip()
        err = stderr.read().decode('utf-8').strip()
        if out:
            print("STDOUT:", out)
        if err:
            print("STDERR:", err)
        print(f"Exit Status: {exit_status}\n")
        return exit_status
        
    run_cmd("pm2 stop all")
    run_cmd("rm -rf /root/crypto-trading-arena/data/*")
    run_cmd("rm -f /root/crypto-trading-arena/local_dashboard_data.json")
    run_cmd("rm -f /root/crypto-trading-arena/arena_state.pkl")
    run_cmd("pm2 start all")
    run_cmd("pm2 list")

finally:
    ssh.close()
