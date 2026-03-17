# smart_protocol.py
import time
import json
import statistics
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from enum import Enum
from datetime import datetime
import socket
import threading
import queue
import ping3

class ProtocolType(Enum):
    IPv4 = "ipv4"
    IPv6 = "ipv6"
    DualStack = "dual"

@dataclass
class NetworkMetrics:
    """网络性能指标"""
    latency: float  # 延迟(ms)
    jitter: float   # 抖动(ms)
    packet_loss: float  # 丢包率(%) - 简化实现
    timestamp: float
    
    def to_dict(self):
        return {
            'latency': self.latency,
            'jitter': self.jitter,
            'packet_loss': self.packet_loss,
            'timestamp': datetime.fromtimestamp(self.timestamp).isoformat()
        }

class ProtocolDecision:
    """协议选择决策"""
    def __init__(self, protocol: ProtocolType, reason: str, metrics: Optional[Dict] = None):
        self.protocol = protocol
        self.reason = reason
        self.metrics = metrics or {}
        self.timestamp = time.time()
    
    def to_dict(self):
        return {
            'protocol': self.protocol.value,
            'reason': self.reason,
            'metrics': self.metrics,
            'timestamp': datetime.fromtimestamp(self.timestamp).isoformat()
        }

class SimpleProtocolSelector:
    """简单的协议选择器 - 基础版本"""
    
    def __init__(self, config_path: Optional[str] = None):
        self.config = self._load_config(config_path)
        self.history_size = 100
        self.history = {
            'ipv4': [],
            'ipv6': []
        }
        
        # 测试目标
        self.test_targets = {
            'ipv4': [
                '8.8.8.8',  # Google DNS
                '1.1.1.1',  # Cloudflare
                '9.9.9.9',  # Quad9
            ],
            'ipv6': [
                '2001:4860:4860::8888',  # Google DNS
                '2606:4700:4700::1111',  # Cloudflare
                '2620:fe::fe',  # Quad9
            ]
        }
        
        # 决策统计
        self.stats = {
            'total_decisions': 0,
            'ipv4_decisions': 0,
            'ipv6_decisions': 0,
            'last_decision': None
        }
        
        # 启动后台监控线程
        self._start_monitor()
    
    def _load_config(self, config_path: Optional[str] = None) -> Dict:
        """加载配置"""
        default_config = {
            'strategy': 'adaptive',  # simple, adaptive, aggressive_ipv6
            'prefer_ipv6': True,
            'fallback_enabled': True,
            'test_interval': 60,  # 测试间隔(秒)
            'thresholds': {
                'latency': 100,  # 延迟阈值(ms)
                'jitter': 20,    # 抖动阈值(ms)
                'packet_loss': 2,  # 丢包率阈值(%)
            },
            'weights': {
                'latency': 0.5,
                'jitter': 0.3,
                'packet_loss': 0.2
            }
        }
        
        if config_path:
            try:
                with open(config_path, 'r') as f:
                    import json
                    config = json.load(f)
                    default_config.update(config)
            except:
                pass
        
        return default_config
    
    def _start_monitor(self):
        """启动后台监控线程"""
        def monitor_worker():
            while True:
                time.sleep(self.config['test_interval'])
                self._run_background_tests()
        
        thread = threading.Thread(target=monitor_worker, daemon=True)
        thread.start()
    
    def _run_background_tests(self):
        """后台运行网络测试"""
        try:
            for protocol in ['ipv4', 'ipv6']:
                metrics = self._test_protocol(protocol)
                if metrics:
                    self._add_to_history(protocol, metrics)
        except Exception as e:
            print(f"Background test failed: {e}")
    
    def _test_protocol(self, protocol: str) -> Optional[NetworkMetrics]:
        """测试协议性能"""
        targets = self.test_targets.get(protocol, [])
        latencies = []
        
        for target in targets[:2]:  # 只测试前两个目标
            try:
                latency = self._ping_target(target, protocol)
                if latency and latency < 1000:  # 忽略超时
                    latencies.append(latency)
            except:
                pass
        
        if not latencies:
            return None
        
        # 计算指标
        latency = statistics.mean(latencies)
        jitter = statistics.stdev(latencies) if len(latencies) > 1 else 0
        
        return NetworkMetrics(
            latency=latency,
            jitter=jitter,
            packet_loss=0,  # 简化，实际需要多次测试
            timestamp=time.time()
        )
    
    def _ping_target(self, target: str, protocol: str) -> Optional[float]:
        """Ping目标地址"""
        try:
            if protocol == 'ipv6' and ':' in target:
                # 使用socket测试IPv6
                sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
                sock.settimeout(2)
                start = time.time()
                sock.connect((target, 80))
                sock.close()
                return (time.time() - start) * 1000
            else:
                # 使用ping3库
                result = ping3.ping(target, timeout=2)
                if result:
                    return result * 1000
        except Exception as e:
            print(f"Ping failed for {target}: {e}")
        
        return None
    
    def _add_to_history(self, protocol: str, metrics: NetworkMetrics):
        """添加测试结果到历史"""
        history = self.history[protocol]
        history.append(metrics)
        
        # 保持历史记录不超过指定大小
        if len(history) > self.history_size:
            self.history[protocol] = history[-self.history_size:]
    
    def _get_protocol_score(self, protocol: str) -> Tuple[float, str]:
        """计算协议得分和状态"""
        history = self.history.get(protocol, [])
        
        if not history:
            return 0, "no_data"
        
        # 使用最近5次测试
        recent = history[-5:]
        
        avg_latency = statistics.mean([m.latency for m in recent])
        avg_jitter = statistics.mean([m.jitter for m in recent])
        
        # 计算得分（越低越好）
        weights = self.config['weights']
        thresholds = self.config['thresholds']
        
        latency_score = avg_latency / thresholds['latency'] * weights['latency']
        jitter_score = avg_jitter / thresholds['jitter'] * weights['jitter']
        
        total_score = latency_score + jitter_score
        
        # 判断状态
        if avg_latency > thresholds['latency'] * 1.5:
            status = "poor"
        elif avg_latency > thresholds['latency']:
            status = "fair"
        else:
            status = "good"
        
        return total_score, status
    
    def select_protocol(self, client_ip: str, force_test: bool = False) -> ProtocolDecision:
        """选择最佳协议"""
        
        # 更新统计
        self.stats['total_decisions'] += 1
        
        # 1. 如果客户端只有IPv4，强制使用IPv4
        if ':' not in client_ip:
            decision = ProtocolDecision(
                protocol=ProtocolType.IPv4,
                reason="client_ipv4_only",
                metrics={'client_ip': client_ip}
            )
            self.stats['ipv4_decisions'] += 1
            self.stats['last_decision'] = decision.to_dict()
            return decision
        
        # 2. 如果需要强制测试，立即运行测试
        if force_test or not self.history['ipv4'] or not self.history['ipv6']:
            for protocol in ['ipv4', 'ipv6']:
                metrics = self._test_protocol(protocol)
                if metrics:
                    self._add_to_history(protocol, metrics)
        
        # 3. 根据策略选择协议
        strategy = self.config['strategy']
        
        if strategy == 'simple':
            decision = self._simple_selection(client_ip)
        elif strategy == 'aggressive_ipv6':
            decision = self._aggressive_ipv6_selection(client_ip)
        else:  # adaptive
            decision = self._adaptive_selection(client_ip)
        
        # 更新统计
        if decision.protocol == ProtocolType.IPv4:
            self.stats['ipv4_decisions'] += 1
        elif decision.protocol == ProtocolType.IPv6:
            self.stats['ipv6_decisions'] += 1
        
        self.stats['last_decision'] = decision.to_dict()
        
        return decision
    
    def _simple_selection(self, client_ip: str) -> ProtocolDecision:
        """简单选择策略 - 只根据客户端IP类型"""
        if ':' in client_ip:
            return ProtocolDecision(
                protocol=ProtocolType.IPv6,
                reason="client_supports_ipv6",
                metrics={'client_ip': client_ip}
            )
        return ProtocolDecision(
            protocol=ProtocolType.IPv4,
            reason="client_ipv4_only",
            metrics={'client_ip': client_ip}
        )
    
    def _aggressive_ipv6_selection(self, client_ip: str) -> ProtocolDecision:
        """激进IPv6选择策略 - 只要客户端支持IPv6就优先使用"""
        if ':' in client_ip:
            return ProtocolDecision(
                protocol=ProtocolType.IPv6,
                reason="aggressive_ipv6_preference",
                metrics={'client_ip': client_ip}
            )
        return ProtocolDecision(
            protocol=ProtocolType.IPv4,
            reason="client_ipv4_only",
            metrics={'client_ip': client_ip}
        )
    
    def _adaptive_selection(self, client_ip: str) -> ProtocolDecision:
        """自适应选择策略 - 根据网络性能选择"""
        
        # 获取协议得分
        ipv4_score, ipv4_status = self._get_protocol_score('ipv4')
        ipv6_score, ipv6_status = self._get_protocol_score('ipv6')
        
        # 如果没有IPv6数据，但客户端支持IPv6，测试IPv6
        if ipv6_score == 0 and ':' in client_ip:
            metrics = self._test_protocol('ipv6')
            if metrics:
                self._add_to_history('ipv6', metrics)
                ipv6_score, ipv6_status = self._get_protocol_score('ipv6')
        
        # 如果IPv6不可用或性能很差，回退到IPv4
        if ipv6_status == "no_data" or ipv6_status == "poor":
            if ipv4_score > 0:
                return ProtocolDecision(
                    protocol=ProtocolType.IPv4,
                    reason=f"ipv6_{ipv6_status}_fallback",
                    metrics={
                        'ipv4_score': ipv4_score,
                        'ipv4_status': ipv4_status,
                        'ipv6_score': ipv6_score,
                        'ipv6_status': ipv6_status
                    }
                )
        
        # 如果IPv6性能更好，使用IPv6
        if ipv6_score > 0 and (ipv4_score == 0 or ipv6_score < ipv4_score * 1.2):
            return ProtocolDecision(
                protocol=ProtocolType.IPv6,
                reason=f"ipv6_better_performance",
                metrics={
                    'ipv4_score': ipv4_score,
                    'ipv4_status': ipv4_status,
                    'ipv6_score': ipv6_score,
                    'ipv6_status': ipv6_status
                }
            )
        
        # 默认使用IPv4
        return ProtocolDecision(
            protocol=ProtocolType.IPv4,
            reason="ipv4_better_or_equal",
            metrics={
                'ipv4_score': ipv4_score,
                'ipv4_status': ipv4_status,
                'ipv6_score': ipv6_score,
                'ipv6_status': ipv6_status
            }
        )
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        stats = self.stats.copy()
        
        # 添加协议得分
        ipv4_score, ipv4_status = self._get_protocol_score('ipv4')
        ipv6_score, ipv6_status = self._get_protocol_score('ipv6')
        
        stats['protocol_scores'] = {
            'ipv4': {'score': ipv4_score, 'status': ipv4_status},
            'ipv6': {'score': ipv6_score, 'status': ipv6_status}
        }
        
        # 添加历史记录摘要
        stats['history_summary'] = {
            'ipv4_samples': len(self.history['ipv4']),
            'ipv6_samples': len(self.history['ipv6']),
            'ipv4_recent_latency': [m.latency for m in self.history['ipv4'][-5:]],
            'ipv6_recent_latency': [m.latency for m in self.history['ipv6'][-5:]]
        }
        
        return stats
    
    def update_config(self, new_config: Dict):
        """更新配置"""
        self.config.update(new_config)
        
        # 保存配置到文件
        try:
            with open('config/protocol_selector.json', 'w') as f:
                json.dump(self.config, f, indent=2)
        except:
            pass