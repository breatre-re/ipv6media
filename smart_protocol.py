import json
import socket
import statistics
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

import ping3


class ProtocolType(Enum):
    IPv4 = "ipv4"
    IPv6 = "ipv6"
    DualStack = "dual"


@dataclass
class NetworkMetrics:
    """网络性能指标"""

    latency: float  # 延迟(ms)
    jitter: float  # 抖动(ms)
    packet_loss: float  # 丢包率(%)
    timestamp: float

    def to_dict(self) -> Dict:
        return {
            "latency": self.latency,
            "jitter": self.jitter,
            "packet_loss": self.packet_loss,
            "timestamp": datetime.fromtimestamp(self.timestamp).isoformat(),
        }


class ProtocolDecision:
    """协议选择决策"""

    def __init__(self, protocol: ProtocolType, reason: str, metrics: Optional[Dict] = None):
        self.protocol = protocol
        self.reason = reason
        self.metrics = metrics or {}
        self.timestamp = time.time()

    def to_dict(self) -> Dict:
        return {
            "protocol": self.protocol.value,
            "reason": self.reason,
            "metrics": self.metrics,
            "timestamp": datetime.fromtimestamp(self.timestamp).isoformat(),
        }


class SimpleProtocolSelector:
    """简单的协议选择器 - 基础版本"""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or "config/protocol_selector.json"
        self.config = self._load_config(config_path)

        self.history_size = 100
        self.history: Dict[str, List[NetworkMetrics]] = {"ipv4": [], "ipv6": []}
        self.lock = threading.Lock()

        # 测试目标
        self.test_targets = {
            "ipv4": ["8.8.8.8", "1.1.1.1", "9.9.9.9"],
            "ipv6": ["2001:4860:4860::8888", "2606:4700:4700::1111", "2620:fe::fe"],
        }

        self.stats = {
            "total_decisions": 0,
            "ipv4_decisions": 0,
            "ipv6_decisions": 0,
            "last_decision": None,
        }

        if self.config.get("enable_background_monitor", True):
            self._start_monitor()

    def _load_config(self, config_path: Optional[str] = None) -> Dict:
        """加载配置"""
        default_config = {
            "strategy": "adaptive",  # simple, adaptive, aggressive_ipv6
            "prefer_ipv6": True,
            "fallback_enabled": True,
            "test_interval": 60,
            "enable_background_monitor": True,
            "thresholds": {"latency": 100, "jitter": 20, "packet_loss": 2},
            "weights": {"latency": 0.5, "jitter": 0.3, "packet_loss": 0.2},
        }

        if config_path:
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    config = json.load(f)
                default_config.update(config)
            except (FileNotFoundError, json.JSONDecodeError, OSError):
                pass

        return default_config

    def _start_monitor(self):
        """启动后台监控线程"""

        def monitor_worker():
            while True:
                time.sleep(self.config["test_interval"])
                self._run_background_tests()

        thread = threading.Thread(target=monitor_worker, daemon=True)
        thread.start()

    def _run_background_tests(self):
        """后台运行网络测试"""
        for protocol in ["ipv4", "ipv6"]:
            metrics = self._test_protocol(protocol)
            if metrics:
                self._add_to_history(protocol, metrics)

    def _test_protocol(self, protocol: str) -> Optional[NetworkMetrics]:
        """测试协议性能"""
        targets = self.test_targets.get(protocol, [])
        latencies: List[float] = []

        for target in targets[:2]:
            latency = self._ping_target(target, protocol)
            if latency and latency < 1000:
                latencies.append(latency)

        if not latencies:
            return None

        return NetworkMetrics(
            latency=statistics.mean(latencies),
            jitter=statistics.stdev(latencies) if len(latencies) > 1 else 0,
            packet_loss=0,
            timestamp=time.time(),
        )

    def _ping_target(self, target: str, protocol: str) -> Optional[float]:
        """Ping目标地址"""
        try:
            if protocol == "ipv6" and ":" in target:
                sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
                sock.settimeout(2)
                start = time.time()
                sock.connect((target, 80))
                sock.close()
                return (time.time() - start) * 1000

            result = ping3.ping(target, timeout=2)
            return result * 1000 if result else None
        except (OSError, TimeoutError):
            return None

    def _add_to_history(self, protocol: str, metrics: NetworkMetrics):
        """添加测试结果到历史"""
        with self.lock:
            history = self.history[protocol]
            history.append(metrics)
            if len(history) > self.history_size:
                self.history[protocol] = history[-self.history_size :]

    def _get_protocol_score(self, protocol: str) -> Tuple[float, str]:
        """计算协议得分和状态"""
        with self.lock:
            history = list(self.history.get(protocol, []))

        if not history:
            return 0, "no_data"

        recent = history[-5:]
        avg_latency = statistics.mean([m.latency for m in recent])
        avg_jitter = statistics.mean([m.jitter for m in recent])

        weights = self.config["weights"]
        thresholds = self.config["thresholds"]

        latency_score = avg_latency / thresholds["latency"] * weights["latency"]
        jitter_score = avg_jitter / thresholds["jitter"] * weights["jitter"]
        total_score = latency_score + jitter_score

        if avg_latency > thresholds["latency"] * 1.5:
            status = "poor"
        elif avg_latency > thresholds["latency"]:
            status = "fair"
        else:
            status = "good"

        return total_score, status

    def _record_decision(self, decision: ProtocolDecision):
        with self.lock:
            if decision.protocol == ProtocolType.IPv4:
                self.stats["ipv4_decisions"] += 1
            elif decision.protocol == ProtocolType.IPv6:
                self.stats["ipv6_decisions"] += 1
            self.stats["last_decision"] = decision.to_dict()

    def select_protocol(self, client_ip: str, force_test: bool = False) -> ProtocolDecision:
        """选择最佳协议"""
        with self.lock:
            self.stats["total_decisions"] += 1

        if ":" not in client_ip:
            decision = ProtocolDecision(
                protocol=ProtocolType.IPv4,
                reason="client_ipv4_only",
                metrics={"client_ip": client_ip},
            )
            self._record_decision(decision)
            return decision

        if force_test or not self.history["ipv4"] or not self.history["ipv6"]:
            for protocol in ["ipv4", "ipv6"]:
                metrics = self._test_protocol(protocol)
                if metrics:
                    self._add_to_history(protocol, metrics)

        strategy = self.config["strategy"]
        if strategy == "simple":
            decision = self._simple_selection(client_ip)
        elif strategy == "aggressive_ipv6":
            decision = self._aggressive_ipv6_selection(client_ip)
        else:
            decision = self._adaptive_selection(client_ip)

        self._record_decision(decision)
        return decision

    def _simple_selection(self, client_ip: str) -> ProtocolDecision:
        if ":" in client_ip:
            return ProtocolDecision(ProtocolType.IPv6, "client_supports_ipv6", {"client_ip": client_ip})
        return ProtocolDecision(ProtocolType.IPv4, "client_ipv4_only", {"client_ip": client_ip})

    def _aggressive_ipv6_selection(self, client_ip: str) -> ProtocolDecision:
        if ":" in client_ip:
            return ProtocolDecision(ProtocolType.IPv6, "aggressive_ipv6_preference", {"client_ip": client_ip})
        return ProtocolDecision(ProtocolType.IPv4, "client_ipv4_only", {"client_ip": client_ip})

    def _adaptive_selection(self, client_ip: str) -> ProtocolDecision:
        ipv4_score, ipv4_status = self._get_protocol_score("ipv4")
        ipv6_score, ipv6_status = self._get_protocol_score("ipv6")

        if ipv6_score == 0 and ":" in client_ip:
            metrics = self._test_protocol("ipv6")
            if metrics:
                self._add_to_history("ipv6", metrics)
                ipv6_score, ipv6_status = self._get_protocol_score("ipv6")

        metrics_summary = {
            "ipv4_score": ipv4_score,
            "ipv4_status": ipv4_status,
            "ipv6_score": ipv6_score,
            "ipv6_status": ipv6_status,
        }

        if ipv6_status in {"no_data", "poor"} and ipv4_score > 0:
            return ProtocolDecision(ProtocolType.IPv4, f"ipv6_{ipv6_status}_fallback", metrics_summary)

        if ipv6_score > 0 and (ipv4_score == 0 or ipv6_score < ipv4_score * 1.2):
            return ProtocolDecision(ProtocolType.IPv6, "ipv6_better_performance", metrics_summary)

        return ProtocolDecision(ProtocolType.IPv4, "ipv4_better_or_equal", metrics_summary)

    def get_stats(self) -> Dict:
        """获取统计信息"""
        with self.lock:
            stats = self.stats.copy()
            ipv4_history = list(self.history["ipv4"])
            ipv6_history = list(self.history["ipv6"])

        ipv4_score, ipv4_status = self._get_protocol_score("ipv4")
        ipv6_score, ipv6_status = self._get_protocol_score("ipv6")

        stats["protocol_scores"] = {
            "ipv4": {"score": ipv4_score, "status": ipv4_status},
            "ipv6": {"score": ipv6_score, "status": ipv6_status},
        }
        stats["history_summary"] = {
            "ipv4_samples": len(ipv4_history),
            "ipv6_samples": len(ipv6_history),
            "ipv4_recent_latency": [m.latency for m in ipv4_history[-5:]],
            "ipv6_recent_latency": [m.latency for m in ipv6_history[-5:]],
        }

        return stats

    def update_config(self, new_config: Dict):
        """更新配置"""
        with self.lock:
            self.config.update(new_config)

        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except OSError:
            pass
