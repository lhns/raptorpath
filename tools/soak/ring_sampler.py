#!/usr/bin/env python3
"""Kernel TUN ring sampler (diagnostics, branch seat-release-burst; roadmap perf-defect-tun-ring-drops).

Run inside a tunnel namespace (`ip netns exec NS python3 ring_sampler.py OUT DUR IN_DEV TUN_DEV`). It re-reads five
sysfs counters as fast as a ~0.3 ms sleep allows and bins their increments per wall-clock millisecond:

    arr   TUN_DEV root qdisc's sent packets (netlink RTM_GETQDISC; counts GSO segments): packets offered to the ring
    skb   IN_DEV  rx_packets   skbs the app veth delivered into this namespace (a GSO skb counts once; all are
                               forwarded to TUN_DEV, where GSO segments them just before the ring)
    rd    TUN_DEV tx_packets   packets the engine's reader took from the TUN ring (tun counts TX at the user read)
    drop  TUN_DEV tx_dropped   packets the TUN ring refused (ring full: tx_queue_len slots)
    wr    TUN_DEV rx_packets   packets the engine wrote into the kernel
    out   IN_DEV  tx_packets   packets forwarded on to the app (the engine's writes, after routing)

and the ring occupancy estimate occ = arr - rd - drop since start (packets accepted by the ring and not yet read),
per ms its max and min. One line per wall second:

    s=<unix s> n=<samples> arr=<1000> skb=<1000> rd=<1000> drop=<1000> wr=<1000> out=<1000> occmax=<1000> occmin=<1000>

Values are comma-separated; a run of k >= 2 zeros is written 0*k (the [RBURST] encoding). A ms with no sample
carries 0 increments and repeats the last occupancy; cnt=<1000> gives the samples per ms, so cnt=0 marks a ms the sampler
missed (no data, not zero traffic). CLOCK_REALTIME, the clock of the engines' [RBURST] bins.
"""
import os
import signal
import socket
import struct
import sys
import time


def enc(vals):
    out, i, n = [], 0, len(vals)
    while i < n:
        if vals[i] == 0:
            j = i
            while j < n and vals[j] == 0:
                j += 1
            out.append("0" if j - i == 1 else f"0*{j - i}")
            i = j
        else:
            out.append(str(vals[i]))
            i += 1
    return ",".join(out)


RTM_GETQDISC, NLM_F_REQUEST, NLM_F_DUMP, TCA_STATS, TC_H_ROOT = 38, 1, 0x300, 3, 0xFFFFFFFF


class QdiscSent:
    """Packets sent by the root qdisc of one device (the legacy TCA_STATS struct: bytes u64, packets u32, ...)."""

    def __init__(self, dev):
        self.ifindex = int(open(f"/sys/class/net/{dev}/ifindex").read())
        self.sk = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, socket.NETLINK_ROUTE)
        self.sk.bind((0, 0))
        self.seq = 0
        self.wrap = 0
        self.last = None

    def read(self):
        # A dump of the namespace's qdiscs (a few devices), filtered to the device's root: a GET of a default
        # (handle 0) root qdisc is not answered by every kernel.
        self.seq += 1
        tcm = struct.pack("=BxxxiIII", 0, 0, 0, 0, 0)
        self.sk.send(struct.pack("=IHHII", 16 + len(tcm), RTM_GETQDISC, NLM_F_REQUEST | NLM_F_DUMP, self.seq, 0)
                     + tcm)
        found = None
        while True:
            data = self.sk.recv(65536)
            off = 0
            while off + 16 <= len(data):
                ln, typ = struct.unpack_from("=IH", data, off)
                if typ == 3:  # NLMSG_DONE
                    if found is None:
                        raise OSError(19, "qdisc of the device not in the dump")
                    return found
                if typ == 2:  # NLMSG_ERROR
                    raise OSError(19, "qdisc dump error")
                if typ == 36 and found is None:
                    _, ifi, _, parent, _ = struct.unpack_from("=BxxxiIII", data, off + 16)
                    if ifi == self.ifindex and parent == TC_H_ROOT:
                        found = self._sent(data, off, ln)
                off += (ln + 3) & ~3

    def _sent(self, data, msg, ln):
        off = msg + 16 + 20
        while off + 4 <= msg + ln:
            alen, atyp = struct.unpack_from("=HH", data, off)
            if alen < 4:
                break
            if atyp == TCA_STATS:
                pk = struct.unpack_from("=QI", data, off + 4)[1]
                if self.last is not None and pk < self.last:
                    self.wrap += 1 << 32
                self.last = pk
                return pk + self.wrap
            off += (alen + 3) & ~3
        raise OSError(19, "no TCA_STATS")


def main():
    out_path, dur, in_dev, tun_dev = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4]
    names = [(in_dev, "rx_packets"), (tun_dev, "tx_packets"), (tun_dev, "tx_dropped"),
             (tun_dev, "rx_packets"), (in_dev, "tx_packets")]
    fds = [os.open(f"/sys/class/net/{d}/statistics/{c}", os.O_RDONLY) for d, c in names]
    q = QdiscSent(tun_dev)

    def read():
        return [q.read()] + [int(os.pread(fd, 32, 0)) for fd in fds]

    stop = [False]
    signal.signal(signal.SIGTERM, lambda *_: stop.__setitem__(0, True))
    base = read()
    last = base[:]
    f = open(out_path, "w", buffering=1 << 20)
    f.write(f"# ring_sampler in={in_dev} tun={tun_dev} base={base} t0_ns={time.time_ns()}\n")
    sec = None
    bins = None
    nsamp = 0
    occ_last = 0
    end = time.monotonic() + dur

    def flush():
        if sec is None:
            return
        f.write(f"s={sec} n={nsamp} arr={enc(bins[0])} skb={enc(bins[1])} rd={enc(bins[2])} drop={enc(bins[3])} "
                f"wr={enc(bins[4])} out={enc(bins[5])} occmax={enc(bins[6])} occmin={enc(bins[7])} cnt={enc(bins[8])}\n")

    def new_bins(fill):
        b = [[0] * 1000 for _ in range(6)]
        b.append([fill] * 1000)
        b.append([fill] * 1000)
        b.append([0] * 1000)
        return b

    last_ms = -1
    while not stop[0] and time.monotonic() < end:
        try:
            v = read()
        except OSError:  # the device went away (row teardown): keep what was binned
            break
        t = time.time_ns()
        s, ms = divmod(t // 1_000_000, 1000)
        if s != sec:
            if sec is not None:
                for k in range(last_ms + 1, 1000):
                    bins[6][k] = bins[7][k] = occ_last
            flush()
            sec, bins, nsamp, last_ms = s, new_bins(occ_last), 0, -1
        nsamp += 1
        bins[8][ms] += 1
        for i in range(6):
            bins[i][ms] += v[i] - last[i]
        occ = (v[0] - base[0]) - (v[2] - base[2]) - (v[3] - base[3])
        if ms != last_ms:
            for k in range(last_ms + 1, ms):
                bins[6][k] = bins[7][k] = occ_last
            bins[6][ms] = bins[7][ms] = occ
            last_ms = ms
        else:
            if occ > bins[6][ms]:
                bins[6][ms] = occ
            if occ < bins[7][ms]:
                bins[7][ms] = occ
        occ_last = occ
        last = v
        time.sleep(0.0003)
    if sec is not None:
        for k in range(last_ms + 1, 1000):
            bins[6][k] = bins[7][k] = occ_last
    flush()
    f.close()


if __name__ == "__main__":
    main()
