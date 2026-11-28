#!/usr/bin/env python3
"""natwatch - monitor ringan untuk VPS NAT. Hanya stdlib, tanpa port masuk."""
import json, os, shutil, socket, threading, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONFIG_PATH = os.environ.get("NATWATCH_CONFIG", "config.json")
cfg, state, lock = {}, {}, threading.Lock()


def log(msg):
    print(time.strftime("%F %T"), msg, flush=True)


def load_config():
    with open(CONFIG_PATH) as f:
        c = json.load(f)
    c.setdefault("interval", 60)
    c.setdefault("retries", 2)
    c.setdefault("checks", [])
    c.setdefault("thresholds", {"cpu": 90, "mem": 90, "disk": 90})
    c.setdefault("web", {"enabled": False, "bind": "0.0.0.0", "port": 8080})
    tg = c.setdefault("telegram", {})
    tg["token"] = os.environ.get("TELEGRAM_TOKEN", tg.get("token", ""))
    tg["chat_id"] = str(os.environ.get("TELEGRAM_CHAT_ID", tg.get("chat_id", "")))
    return c


# ---------- Telegram ----------
def tg_enabled():
    t = cfg["telegram"]
    return bool(t["token"] and t["chat_id"])


def tg_call(method, timeout=40, **params):
    url = f"https://api.telegram.org/bot{cfg['telegram']['token']}/{method}"
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=timeout) as r:
        return json.load(r)


def notify(text):
    log(text.replace("\n", " | "))
    if tg_enabled():
        try:
            tg_call("sendMessage", chat_id=cfg["telegram"]["chat_id"], text=text)
        except Exception as e:
            log(f"gagal kirim telegram: {e}")


# ---------- Checks ----------
def check_http(c):
    t0 = time.time()
    try:
        req = urllib.request.Request(c["target"], headers={"User-Agent": "natwatch"})
        with urllib.request.urlopen(req, timeout=c.get("timeout", 10)) as r:
            return True, f"HTTP {r.status} ({(time.time() - t0) * 1000:.0f} ms)"
    except Exception as e:
        return False, str(e)[:100]


def check_tcp(c):
    host, port = c["target"].rsplit(":", 1)
    t0 = time.time()
    try:
        with socket.create_connection((host, int(port)), timeout=c.get("timeout", 5)):
            return True, f"open ({(time.time() - t0) * 1000:.0f} ms)"
    except Exception as e:
        return False, str(e)[:100]


CHECKERS = {"http": check_http, "tcp": check_tcp}


# ---------- System stats ----------
def sys_stats():
    cpus = os.cpu_count() or 1
    cpu = min(100.0, os.getloadavg()[0] / cpus * 100)
    mem = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":", 1)
            mem[k] = int(v.split()[0])
    mem_pct = (1 - mem["MemAvailable"] / mem["MemTotal"]) * 100
    d = shutil.disk_usage("/")
    with open("/proc/uptime") as f:
        up = float(f.read().split()[0])
    return {
        "cpu": round(cpu, 1), "mem": round(mem_pct, 1),
        "disk": round(d.used / d.total * 100, 1),
        "mem_total_mb": mem["MemTotal"] // 1024,
        "disk_total_gb": round(d.total / 1e9, 1),
        "uptime": dur(up), "load": [round(x, 2) for x in os.getloadavg()],
    }


def dur(s):
    s = int(s)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    return (f"{d}d " if d else "") + f"{h}h {m}m"


# ---------- State machine ----------
def update(name, ok, detail):
    now = time.time()
    with lock:
        st = state.get(name)
        if st is None:
            st = state[name] = {"up": True, "since": now, "fails": 0, "detail": detail}
        st["detail"] = detail
        if ok:
            st["fails"] = 0
            if not st["up"]:
                st.update(up=True)
                notify(f"🟢 UP: {name}\nMati selama {dur(now - st['since'])}\n{detail}")
                st["since"] = now
        else:
            st["fails"] += 1
            if st["up"] and st["fails"] >= cfg["retries"]:
                st.update(up=False, since=now)
                notify(f"🔴 DOWN: {name}\n{detail}")


def run_checks():
    def one(c):
        fn = CHECKERS.get(c.get("type", "http"))
        ok, detail = fn(c) if fn else (False, "type tidak dikenal")
        update(c["name"], ok, detail)

    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(one, cfg["checks"]))
    try:
        s = sys_stats()
        for key, limit in cfg["thresholds"].items():
            update(f"sys:{key}", s[key] < limit, f"{key} {s[key]}% (batas {limit}%)")
    except Exception as e:
        log(f"gagal baca statistik sistem: {e}")


def monitor_loop():
    while True:
        try:
            run_checks()
        except Exception as e:
            log(f"error monitor: {e}")
        time.sleep(cfg["interval"])


# ---------- Laporan ----------
def report_status():
    with lock:
        if not state:
            return "Belum ada data, tunggu siklus pertama."
        rows = [f"{'🟢' if v['up'] else '🔴'} {k} - {v['detail']}" for k, v in sorted(state.items())]
    return "\n".join(rows)


def report_stats():
    s = sys_stats()
    return (f"CPU: {s['cpu']}%  (load {s['load']})\n"
            f"RAM: {s['mem']}% dari {s['mem_total_mb']} MB\n"
            f"Disk: {s['disk']}% dari {s['disk_total_gb']} GB\n"
            f"Uptime: {s['uptime']}")


COMMANDS = {
    "/status": report_status,
    "/stats": report_stats,
    "/ping": lambda: "pong 🏓",
    "/help": lambda: "Perintah: /status /stats /ping /help",
    "/start": lambda: "natwatch aktif. Ketik /help.",
}


# ---------- Bot (long polling, tanpa port masuk) ----------
def bot_loop():
    offset = 0
    while True:
        try:
            res = tg_call("getUpdates", timeout=40, offset=offset, **{"timeout": 30})
            for u in res.get("result", []):
                offset = u["update_id"] + 1
                m = u.get("message") or {}
                if str(m.get("chat", {}).get("id")) != cfg["telegram"]["chat_id"]:
                    continue
                cmd = (m.get("text") or "").split()[0].split("@")[0] if m.get("text") else ""
                fn = COMMANDS.get(cmd)
                if fn:
                    tg_call("sendMessage", chat_id=m["chat"]["id"], text=fn())
        except Exception as e:
            log(f"error bot: {e}")
            time.sleep(10)


# ---------- Web status (opsional) ----------
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"checks": state, "system": sys_stats()}, indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    global cfg
    cfg = load_config()
    log(f"natwatch jalan: {len(cfg['checks'])} check, interval {cfg['interval']}s")
    threading.Thread(target=monitor_loop, daemon=True).start()
    if tg_enabled():
        threading.Thread(target=bot_loop, daemon=True).start()
        notify("✅ natwatch aktif di " + socket.gethostname())
    else:
        log("Telegram belum dikonfigurasi, notifikasi hanya ke log.")
    w = cfg["web"]
    if w.get("enabled"):
        log(f"web status di {w['bind']}:{w['port']}")
        ThreadingHTTPServer((w["bind"], int(w["port"])), Handler).serve_forever()
    else:
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
