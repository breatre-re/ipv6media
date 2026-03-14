# ipv6_tester.py
from flask import Flask, render_template, request, jsonify, session
import socket
import json
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)

class NetworkDetector:
    """网络检测器"""
    
    @staticmethod
    def get_client_info():
        """获取客户端信息"""
        return {
            'ip': request.remote_addr,
            'user_agent': request.user_agent.string,
            'accept_language': request.headers.get('Accept-Language'),
            'ip_version': 'IPv6' if request.remote_addr and ':' in request.remote_addr else 'IPv4'
        }
    
    @staticmethod
    def test_connectivity(host, port=80, timeout=2):
        """测试连接性"""
        try:
            if ':' in host:  # IPv6
                sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            else:  # IPv4
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            
            sock.settimeout(timeout)
            start = datetime.now()
            sock.connect((host, port))
            sock.close()
            latency = (datetime.now() - start).total_seconds() * 1000
            return {'success': True, 'latency': latency}
        except Exception as e:
            return {'success': False, 'error': str(e)}

@app.route('/')
def index():
    """IPv6测试主页"""
    client_info = NetworkDetector.get_client_info()
    
    # 存储session
    if 'session_id' not in session:
        session['session_id'] = os.urandom(8).hex()
    
    return render_template('ipv6_test.html', 
                          client_info=client_info,
                          session_id=session['session_id'])

@app.route('/api/network-test')
def network_test():
    """网络测试API"""
    test_targets = [
        {'name': 'IPv4 Google DNS', 'host': '8.8.8.8', 'type': 'ipv4'},
        {'name': 'IPv6 Google DNS', 'host': '2001:4860:4860::8888', 'type': 'ipv6'},
        {'name': 'IPv4 Cloudflare', 'host': '1.1.1.1', 'type': 'ipv4'},
        {'name': 'IPv6 Cloudflare', 'host': '2606:4700:4700::1111', 'type': 'ipv6'},
    ]
    
    results = []
    for target in test_targets:
        result = NetworkDetector.test_connectivity(target['host'], port=53)
        results.append({
            'name': target['name'],
            'host': target['host'],
            'type': target['type'],
            'result': result
        })
    
    return jsonify({
        'client_ip': request.remote_addr,
        'client_ip_version': 'IPv6' if request.remote_addr and ':' in request.remote_addr else 'IPv4',
        'timestamp': datetime.now().isoformat(),
        'session_id': session.get('session_id'),
        'results': results
    })

@app.route('/api/local-test')
def local_test():
    """本地连接测试"""
    local_targets = [
        {'name': 'IPv4 环回', 'host': '127.0.0.1', 'type': 'ipv4'},
        {'name': 'IPv6 环回', 'host': '::1', 'type': 'ipv6'},
    ]
    
    results = []
    for target in local_targets:
        result = NetworkDetector.test_connectivity(target['host'], port=5000, timeout=1)
        results.append({
            'name': target['name'],
            'host': target['host'],
            'type': target['type'],
            'result': result
        })
    
    return jsonify({'local_results': results})

@app.route('/api/system-info')
def system_info():
    """系统信息"""
    import platform
    import psutil
    
    interfaces = []
    try:
        for interface, addrs in psutil.net_if_addrs().items():
            ips = []
            for addr in addrs:
                if addr.family == socket.AF_INET:
                    ips.append({'type': 'IPv4', 'address': addr.address})
                elif addr.family == socket.AF_INET6:
                    if not addr.address.startswith('fe80::'):  # 过滤链路本地地址
                        ips.append({'type': 'IPv6', 'address': addr.address})
            if ips:
                interfaces.append({'interface': interface, 'addresses': ips})
    except:
        interfaces = []
    
    return jsonify({
        'platform': platform.platform(),
        'python_version': platform.python_version(),
        'interfaces': interfaces
    })

@app.route('/health')
def health():
    """健康检查"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat()
    })

if __name__ == '__main__':
    # 创建必要的目录
    os.makedirs('templates', exist_ok=True)
    
    # 启动时打印本地IP信息
    print("=" * 50)
    print("IPv6测试服务器启动")
    print("=" * 50)
    
    try:
        # 获取本地IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ipv4 = s.getsockname()[0]
        s.close()
        print(f"本地IPv4地址: {ipv4}")
    except:
        ipv4 = "未知"
    
    try:
        s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        s.connect(("2001:4860:4860::8888", 80))
        ipv6 = s.getsockname()[0]
        s.close()
        print(f"本地IPv6地址: {ipv6}")
    except:
        ipv6 = "未知（可能不支持IPv6）"
    
    print("\n访问地址:")
    print(f"IPv4: http://127.0.0.1:5000")
    print(f"IPv4: http://{ipv4}:5000")
    if ipv6 != "未知（可能不支持IPv6）":
        print(f"IPv6: http://[{ipv6}]:5000")
    print(f"IPv6: http://[::1]:5000")
    print("=" * 50)
    
    # 启动服务器
    app.run(host='::', port=5000, debug=True, threaded=True)