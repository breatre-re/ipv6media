from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import os
import                                           socket
from datetime import datetime
import sqlite3
from config import Config

app = Flask(__name__)
app.config.from_object(Config)

# 允许的扩展名
ALLOWED_EXTENSIONS = {'mp4', 'mov', 'avi', 'mkv', 'webm'}

def get_local_ip():
    """获取本地IP地址，优先返回IPv6"""
    try:
        # 尝试获取IPv6地址
        ipv6_socket = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        ipv6_socket.connect(("2001:4860:4860::8888", 80))  # Google IPv6 DNS
        ipv6_address = ipv6_socket.getsockname()[0]
        ipv6_socket.close()
        return ipv6_address, True
    except:
        # 回退到IPv4
        ipv4_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        ipv4_socket.connect(("8.8.8.8", 80))  # Google IPv4 DNS
        ipv4_address = ipv4_socket.getsockname()[0]
        ipv4_socket.close()
        return ipv4_address, False

@app.route('/')
def index():
    """首页，检测IPv6支持"""
    client_ip = request.remote_addr
    has_ipv6 = (client_ip is not None) and (':' in client_ip)
    local_ip, is_local_ipv6 = get_local_ip()
    
    # 获取视频列表的函数
    def get_videos():
        """从指定目录获取视频文件列表"""
        video_folder = app.config.get('VIDEO_FOLDER', 'videos')
        if not os.path.exists(video_folder):
            return []
        return [f for f in os.listdir(video_folder) if f.split('.')[-1].lower() in ALLOWED_EXTENSIONS]

    videos = get_videos()
    
    return render_template('index.html', 
                          client_ip=client_ip,
                          client_has_ipv6=has_ipv6,
                          server_ip=local_ip,
                          server_has_ipv6=is_local_ipv6,
                          videos=videos)

@app.route('/network-info')
def network_info():
    """返回网络信息API"""
    client_ip = request.remote_addr
    has_ipv6 = (client_ip is not None) and (':' in client_ip)
    local_ip, is_local_ipv6 = get_local_ip()
    
    return jsonify({
        'client': {
            'ip': client_ip,
            'ip_version': 'IPv6' if has_ipv6 else 'IPv4',
            'user_agent': request.user_agent.string
        },
        'server': {
            'ip': local_ip,
            'ip_version': 'IPv6' if is_local_ipv6 else 'IPv4'
        },
        'connection': {
            'protocol': request.scheme,
            'prefers_ipv6': is_local_ipv6 and has_ipv6
        }
    })

# 其他路由保持不变...

if __name__ == '__main__':
    # 在开发环境中，同时监听IPv4和IPv6
    try:
        # 尝试绑定IPv6
        app.run(host='::', port=5000, debug=True, threaded=True)
    except OSError as e:
        if "Address family not supported" in str(e):
            # 如果IPv6不支持，回退到IPv4
            app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)
        else:
            raise