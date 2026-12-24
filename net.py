"""LAN networking: newline-delimited JSON over TCP, plus UDP broadcast discovery."""
import json
import queue
import socket
import threading
import time

PROTOCOL_VERSION = 1
TCP_PORT = 50505
DISCOVERY_PORT = 50506
DISCOVER_MSG = b"BLOCKFALL?v1"
MAX_LINE = 1 << 20


def _no_udp_reset(sock):
    """On Windows an ICMP 'port unreachable' makes later recvfrom() calls fail; turn that off."""
    if hasattr(socket, "SIO_UDP_CONNRESET"):
        try:
            sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        except (OSError, ValueError):
            pass


def local_ips():
    ips = set()
    try:
        # UDP connect sends no packets; it only selects the outgoing interface.
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            ips.add(ip)
    except OSError:
        pass
    ips = sorted(ip for ip in ips if not ip.startswith("127."))
    return ips or ["127.0.0.1"]


class Connection:
    """A TCP connection with a background reader thread."""

    def __init__(self, sock):
        self.sock = sock
        self.sock.settimeout(None)
        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        try:
            self.peer = sock.getpeername()[0]
        except OSError:
            self.peer = "?"
        self.inbox = queue.Queue()
        self.alive = True
        self._send_lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        buf = b""
        try:
            while True:
                data = self.sock.recv(65536)
                if not data:
                    break
                buf += data
                if len(buf) > MAX_LINE and b"\n" not in buf:
                    break
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(msg, dict):
                        self.inbox.put(msg)
        except OSError:
            pass
        self.alive = False
        self.inbox.put({"t": "_closed"})

    def send(self, msg):
        if not self.alive:
            return
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        try:
            with self._send_lock:
                self.sock.sendall(data)
        except OSError:
            self.alive = False
            self.inbox.put({"t": "_closed"})

    def poll(self):
        msgs = []
        while True:
            try:
                msgs.append(self.inbox.get_nowait())
            except queue.Empty:
                return msgs

    def close(self):
        self.alive = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class Host:
    """Listens for a TCP opponent and answers discovery broadcasts."""

    def __init__(self, name, port=TCP_PORT):
        self.name = name
        self.port = port
        self.running = True
        self.busy = False
        self.incoming = queue.Queue()
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.server.bind(("", port))
            self.server.listen(4)
            self.server.settimeout(0.5)
        except OSError:
            self.server.close()
            raise
        self.udp = None
        try:
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            _no_udp_reset(self.udp)
            self.udp.bind(("", DISCOVERY_PORT))
            self.udp.settimeout(0.5)
            threading.Thread(target=self._discovery_loop, daemon=True).start()
        except OSError:
            # Discovery is optional; players can still join by typing the IP.
            if self.udp:
                self.udp.close()
            self.udp = None
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def _accept_loop(self):
        while self.running:
            try:
                s, _ = self.server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.incoming.put(Connection(s))

    def _discovery_loop(self):
        while self.running:
            try:
                data, addr = self.udp.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                if not self.running:
                    break
                continue
            if data.strip() == DISCOVER_MSG:
                reply = json.dumps({"game": "blockfall", "v": PROTOCOL_VERSION, "name": self.name,
                                    "port": self.port, "busy": self.busy}).encode()
                try:
                    self.udp.sendto(reply, addr)
                except OSError:
                    pass

    def take_connection(self):
        try:
            return self.incoming.get_nowait()
        except queue.Empty:
            return None

    def close(self):
        self.running = False
        for s in (self.server, self.udp):
            if s:
                try:
                    s.close()
                except OSError:
                    pass
        while True:
            c = self.take_connection()
            if not c:
                break
            c.close()


class Browser:
    """Broadcasts discovery requests and collects replies from hosts on the LAN."""

    def __init__(self):
        self.running = True
        self.hosts = {}
        self._lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        _no_udp_reset(self.sock)
        self.sock.bind(("", 0))
        self.sock.settimeout(0.3)
        threading.Thread(target=self._loop, daemon=True).start()

    def _targets(self):
        targets = {"255.255.255.255", "127.0.0.1"}
        for ip in local_ips():
            parts = ip.split(".")
            if len(parts) == 4:
                targets.add(".".join(parts[:3] + ["255"]))
        return targets

    def _loop(self):
        last_send = 0.0
        targets = self._targets()
        while self.running:
            now = time.time()
            if now - last_send > 1.0:
                last_send = now
                for t in targets:
                    try:
                        self.sock.sendto(DISCOVER_MSG, (t, DISCOVERY_PORT))
                    except OSError:
                        pass
            try:
                data, addr = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                if not self.running:
                    break
                continue
            try:
                info = json.loads(data)
                if info.get("game") != "blockfall":
                    continue
                entry = {
                    "ip": addr[0],
                    "port": int(info.get("port", TCP_PORT)),
                    "name": str(info.get("name", "?"))[:20],
                    "busy": bool(info.get("busy")),
                    "v": info.get("v"),
                    "seen": time.time(),
                }
            except (ValueError, TypeError, AttributeError):
                continue
            with self._lock:
                self.hosts[(entry["ip"], entry["port"])] = entry

    def list(self):
        now = time.time()
        with self._lock:
            hosts = [h for h in self.hosts.values() if now - h["seen"] < 3.5]
        # Prefer a LAN address over loopback when the same host answers on both.
        names = {(h["name"], h["port"]) for h in hosts if not h["ip"].startswith("127.")}
        hosts = [h for h in hosts if not (h["ip"].startswith("127.") and (h["name"], h["port"]) in names)]
        return sorted(hosts, key=lambda h: (h["name"].lower(), h["ip"]))

    def close(self):
        self.running = False
        try:
            self.sock.close()
        except OSError:
            pass


class Joiner:
    """Connects to a host in the background so the UI stays responsive."""

    def __init__(self, host, port=TCP_PORT):
        self.host, self.port = host, port
        self.conn = None
        self.error = None
        self.done = False
        self.cancelled = False
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            s = socket.create_connection((self.host, self.port), timeout=4)
            conn = Connection(s)
            if self.cancelled:
                conn.close()
            else:
                self.conn = conn
        except OSError as e:
            self.error = e.strerror or str(e)
        self.done = True

    def cancel(self):
        self.cancelled = True
        if self.conn:
            self.conn.close()
