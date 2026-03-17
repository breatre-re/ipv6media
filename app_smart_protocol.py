# app_smart_protocol.py
from flask import Flask, render_template, request, jsonify, session, Response, g
from datetime import datetime, timedelta
import os
import json
import time
from smart_protocol import SimpleProtocolSelector, ProtocolType

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)

# 初始化协议选择器
selector = SimpleProtocolSelector('config/protocol_selector.json')

# 确保配置目录存在
os.makedirs('config', exist_ok=True)
os.makedirs('logs', exist_ok=True)
os.makedirs('static', exist_ok=True)

@app.before_request
def before_request():
    """请求前处理"""
    if 'session_id' not in session:
        session['session_id'] = os.urandom(8).hex()
    
    # 记录请求时间
    g.start_time = time.time()
    
    # 存储客户端信息
    g.client_info = {
        'ip': request.remote_addr,
        'user_agent': request.user_agent.string,
        'accept_language': request.headers.get('Accept-Language'),
        'ip_version': 'IPv6' if request.remote_addr and ':' in request.remote_addr else 'IPv4'
    }

@app.after_request
def after_request(response):
    """请求后处理"""
    # 计算处理时间
    if hasattr(g, 'start_time'):
        process_time = (time.time() - g.start_time) * 1000
        response.headers['X-Process-Time'] = f'{process_time:.2f}ms'
    
    # 添加协议选择头
    if hasattr(request, 'protocol_decision'):
        response.headers['X-Protocol-Selected'] = g.protocol_decision.protocol.value
        response.headers['X-Protocol-Reason'] = g.protocol_decision.reason
    
    return response

@app.route('/')
def index():
    """智能协议选择演示首页"""
    # 获取协议决策
    decision = selector.select_protocol(request.remote_addr or "127.0.0.1")
    g.protocol_decision = decision
    
    # 获取统计信息
    stats = selector.get_stats()
    
    return render_template('smart_protocol.html',
                          client_info=g.client_info,
                          decision=decision.to_dict(),
                          stats=stats,
                          session_id=session['session_id'])

@app.route('/api/protocol/select')
def select_protocol():
    """API: 获取协议选择建议"""
    force_test = request.args.get('force_test', 'false').lower() == 'true'
    
    client_ip = request.remote_addr or "127.0.0.1"
    decision = selector.select_protocol(client_ip, force_test=force_test)
    g.protocol_decision = decision
    
    return jsonify({
        'decision': decision.to_dict(),
        'client_info': g.client_info,
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/protocol/test')
def test_protocols():
    """API: 测试协议性能"""
    # 强制运行测试
    ipv4_metrics = selector._test_protocol('ipv4')
    ipv6_metrics = selector._test_protocol('ipv6')
    
    results = {
        'ipv4': ipv4_metrics.to_dict() if ipv4_metrics else None,
        'ipv6': ipv6_metrics.to_dict() if ipv6_metrics else None
    }
    
    # 添加到历史记录
    if ipv4_metrics:
        selector._add_to_history('ipv4', ipv4_metrics)
    if ipv6_metrics:
        selector._add_to_history('ipv6', ipv6_metrics)
    
    # 重新计算决策
    decision = selector.select_protocol(request.remote_addr or "127.0.0.1")
    
    return jsonify({
        'test_results': results,
        'new_decision': decision.to_dict(),
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/protocol/stats')
def protocol_stats():
    """API: 获取协议选择统计"""
    stats = selector.get_stats()
    
    return jsonify({
        'stats': stats,
        'client_info': g.client_info,
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/protocol/config', methods=['GET', 'POST'])
def protocol_config():
    """API: 获取或更新配置"""
    if request.method == 'POST':
        new_config = request.json or {}
        selector.update_config(new_config)
        
        return jsonify({
            'status': 'updated',
            'new_config': selector.config,
            'timestamp': datetime.now().isoformat()
        })
    
    return jsonify({
        'config': selector.config,
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/protocol/simulate')
def simulate_protocol_selection():
    """API: 模拟不同客户端的协议选择"""
    test_ips = [
        '192.168.1.100',  # IPv4
        '10.0.0.1',       # IPv4
        '2001:db8::1',    # IPv6
        'fe80::1',        # IPv6 链路本地
        '2001:4860:4860::8888',  # IPv6 公网
    ]
    
    results = []
    for ip in test_ips:
        decision = selector.select_protocol(ip)
        results.append({
            'ip': ip,
            'version': 'IPv6' if ':' in ip else 'IPv4',
            'decision': decision.to_dict()
        })
    
    return jsonify({
        'simulations': results,
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/video/stream/<video_id>')
def stream_video(video_id):
    """智能协议选择的视频流"""
    # 获取协议决策
    client_ip = request.remote_addr or "127.0.0.1"
    decision = selector.select_protocol(client_ip)
    g.protocol_decision = decision
    
    # 这里应该是你的视频流逻辑
    # 根据决策使用不同的CDN或服务器
    
    return jsonify({
        'video_id': video_id,
        'stream_url': f'/videos/{video_id}.mp4',
        'protocol_decision': decision.to_dict(),
        'optimization': {
            'cdn_preference': 'ipv6_cdn' if decision.protocol == ProtocolType.IPv6 else 'ipv4_cdn',
            'qos_marking': decision.protocol == ProtocolType.IPv6,
            'buffer_strategy': 'aggressive' if decision.protocol == ProtocolType.IPv6 else 'conservative'
        }
    })

@app.route('/api/logs')
def get_logs():
    """获取决策日志"""
    # 这里可以返回历史决策记录
    return jsonify({
        'last_decision': selector.stats.get('last_decision'),
        'stats': selector.get_stats()
    })

@app.route('/health')
def health():
    """健康检查"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'selector_stats': selector.get_stats()
    })

if __name__ == '__main__':
    # 打印启动信息
    print("=" * 60)
    print("智能协议选择服务器启动")
    print("=" * 60)
    
    # 获取本地IP信息
    import socket
    try:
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
        ipv6 = "未知"
    
    print(f"\n配置策略: {selector.config['strategy']}")
    print(f"优先IPv6: {selector.config['prefer_ipv6']}")
    print(f"\n访问地址:")
    print(f"IPv4: http://127.0.0.1:5000")
    print(f"IPv4: http://{ipv4}:5000")
    if ipv6 != "未知":
        print(f"IPv6: http://[{ipv6}]:5000")
    print(f"IPv6: http://[::1]:5000")
    print("=" * 60)
    
    # 启动服务器
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)