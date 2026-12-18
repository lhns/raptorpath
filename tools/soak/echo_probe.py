#!/usr/bin/env python3
"""Small echo flows for the CAKE rows: a second flow next to the bulk flow, to see whether flow queues protect it.

  echo_probe.py server PORT                      echoes UDP and TCP on 0.0.0.0:PORT (until killed)
  echo_probe.py udp|tcp ADDR PORT SECONDS OUT    20 Hz, 64-byte request/response; OUT gets one line per probe:
                                                 "<seq> <rtt_ms>" or "<seq> lost" (no reply within 3 s)
"""
import socket, struct, sys, threading, time

HZ = 20


def serve(port):
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.bind(("0.0.0.0", port))
    t = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    t.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    t.bind(("0.0.0.0", port))
    t.listen(4)

    def conn(c):
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            while True:
                b = c.recv(64, socket.MSG_WAITALL)
                if len(b) < 64:
                    break
                c.sendall(b)
        except OSError:
            pass
        c.close()

    def tcp_loop():
        while True:
            c, _ = t.accept()
            threading.Thread(target=conn, args=(c,), daemon=True).start()

    threading.Thread(target=tcp_loop, daemon=True).start()
    while True:
        b, a = u.recvfrom(2048)
        u.sendto(b, a)


def client(kind, addr, port, secs, out):
    res = {}
    n = int(secs * HZ)
    pad = b"x" * 56
    if kind == "udp":
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((addr, port))
        s.settimeout(0.02)
    else:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.settimeout(5)
        s.connect((addr, port))
        s.settimeout(0.02)
    t0 = time.monotonic()
    sent = {}
    buf = b""
    for i in range(n):
        due = t0 + i / HZ
        while True:  # wait until due, collecting replies
            now = time.monotonic()
            if now >= due:
                break
            s.settimeout(max(0.001, min(0.02, due - now)))
            try:
                b = s.recv(2048)
            except (socket.timeout, BlockingIOError):
                continue
            except OSError:
                b = b""
            if kind == "tcp":
                buf += b
                while len(buf) >= 64:
                    m, buf = buf[:64], buf[64:]
                    q = struct.unpack("!Id", m[:12])
                    res[q[0]] = (time.monotonic() - q[1]) * 1000
            elif len(b) >= 12:
                q = struct.unpack("!Id", b[:12])
                res[q[0]] = (time.monotonic() - q[1]) * 1000
        sent[i] = 1
        try:
            s.send(struct.pack("!Id", i, time.monotonic()) + pad[:52])
        except OSError:
            pass
    end = time.monotonic() + 3  # drain late replies
    while time.monotonic() < end and len(res) < n:
        s.settimeout(0.05)
        try:
            b = s.recv(2048)
        except (socket.timeout, BlockingIOError):
            continue
        except OSError:
            break
        if kind == "tcp":
            buf += b
            while len(buf) >= 64:
                m, buf = buf[:64], buf[64:]
                q = struct.unpack("!Id", m[:12])
                res[q[0]] = (time.monotonic() - q[1]) * 1000
        elif len(b) >= 12:
            q = struct.unpack("!Id", b[:12])
            res[q[0]] = (time.monotonic() - q[1]) * 1000
    with open(out, "w") as f:
        for i in range(n):
            f.write(f"{i} {res[i]:.2f}\n" if i in res else f"{i} lost\n")


if __name__ == "__main__":
    if sys.argv[1] == "server":
        serve(int(sys.argv[2]))
    else:
        client(sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5])
