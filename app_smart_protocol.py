from datetime import datetime, timedelta
import os
import time

from flask import Flask, g, jsonify, render_template, request, session

from smart_protocol import ProtocolType, SimpleProtocolSelector

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=24)

selector = SimpleProtocolSelector("config/protocol_selector.json")


def ensure_runtime_dirs() -> None:
    for path in ("config", "logs", "static"):
        os.makedirs(path, exist_ok=True)


def get_client_ip() -> str:
    return request.remote_addr or "127.0.0.1"


def build_client_info() -> dict:
    ip = request.remote_addr
    return {
        "ip": ip,
        "user_agent": request.user_agent.string,
        "accept_language": request.headers.get("Accept-Language"),
        "ip_version": "IPv6" if ip and ":" in ip else "IPv4",
    }


def set_protocol_decision(decision) -> None:
    g.protocol_decision = decision


ensure_runtime_dirs()


@app.before_request
def before_request():
    if "session_id" not in session:
        session["session_id"] = os.urandom(8).hex()

    g.start_time = time.time()
    g.client_info = build_client_info()


@app.after_request
def after_request(response):
    if hasattr(g, "start_time"):
        process_time = (time.time() - g.start_time) * 1000
        response.headers["X-Process-Time"] = f"{process_time:.2f}ms"

    if hasattr(g, "protocol_decision"):
        response.headers["X-Protocol-Selected"] = g.protocol_decision.protocol.value
        response.headers["X-Protocol-Reason"] = g.protocol_decision.reason

    return response


@app.route("/")
def index():
    decision = selector.select_protocol(get_client_ip())
    set_protocol_decision(decision)

    return render_template(
        "smart_protocol.html",
        client_info=g.client_info,
        decision=decision.to_dict(),
        stats=selector.get_stats(),
        session_id=session["session_id"],
    )


@app.route("/api/protocol/select")
def select_protocol():
    force_test = request.args.get("force_test", "false").lower() == "true"

    decision = selector.select_protocol(get_client_ip(), force_test=force_test)
    set_protocol_decision(decision)

    return jsonify(
        {
            "decision": decision.to_dict(),
            "client_info": g.client_info,
            "timestamp": datetime.now().isoformat(),
        }
    )


@app.route("/api/protocol/test")
def test_protocols():
    ipv4_metrics = selector._test_protocol("ipv4")
    ipv6_metrics = selector._test_protocol("ipv6")

    if ipv4_metrics:
        selector._add_to_history("ipv4", ipv4_metrics)
    if ipv6_metrics:
        selector._add_to_history("ipv6", ipv6_metrics)

    decision = selector.select_protocol(get_client_ip())
    set_protocol_decision(decision)

    return jsonify(
        {
            "test_results": {
                "ipv4": ipv4_metrics.to_dict() if ipv4_metrics else None,
                "ipv6": ipv6_metrics.to_dict() if ipv6_metrics else None,
            },
            "new_decision": decision.to_dict(),
            "timestamp": datetime.now().isoformat(),
        }
    )


@app.route("/api/protocol/stats")
def protocol_stats():
    return jsonify({"stats": selector.get_stats(), "client_info": g.client_info, "timestamp": datetime.now().isoformat()})


@app.route("/api/protocol/config", methods=["GET", "POST"])
def protocol_config():
    if request.method == "POST":
        selector.update_config(request.json or {})
        return jsonify({"status": "updated", "new_config": selector.config, "timestamp": datetime.now().isoformat()})

    return jsonify({"config": selector.config, "timestamp": datetime.now().isoformat()})


@app.route("/api/protocol/simulate")
def simulate_protocol_selection():
    test_ips = ["192.168.1.100", "10.0.0.1", "2001:db8::1", "fe80::1", "2001:4860:4860::8888"]

    results = []
    for ip in test_ips:
        decision = selector.select_protocol(ip)
        results.append({"ip": ip, "version": "IPv6" if ":" in ip else "IPv4", "decision": decision.to_dict()})

    return jsonify({"simulations": results, "timestamp": datetime.now().isoformat()})


@app.route("/api/video/stream/<video_id>")
def stream_video(video_id):
    decision = selector.select_protocol(get_client_ip())
    set_protocol_decision(decision)

    return jsonify(
        {
            "video_id": video_id,
            "stream_url": f"/videos/{video_id}.mp4",
            "protocol_decision": decision.to_dict(),
            "optimization": {
                "cdn_preference": "ipv6_cdn" if decision.protocol == ProtocolType.IPv6 else "ipv4_cdn",
                "qos_marking": decision.protocol == ProtocolType.IPv6,
                "buffer_strategy": "aggressive" if decision.protocol == ProtocolType.IPv6 else "conservative",
            },
        }
    )


@app.route("/api/logs")
def get_logs():
    return jsonify({"last_decision": selector.stats.get("last_decision"), "stats": selector.get_stats()})


@app.route("/health")
def health():
    return jsonify({"status": "healthy", "timestamp": datetime.now().isoformat(), "selector_stats": selector.get_stats()})


if __name__ == "__main__":
    print("=" * 60)
    print("智能协议选择服务器启动")
    print("=" * 60)
    print(f"\n配置策略: {selector.config['strategy']}")
    print(f"优先IPv6: {selector.config['prefer_ipv6']}")
    print("\n访问地址:")
    print("IPv4: http://127.0.0.1:5000")
    print("IPv6: http://[::1]:5000")
    print("=" * 60)

    app.run(host="0.0.0.0", port=5000, debug=True, threaded=True)
