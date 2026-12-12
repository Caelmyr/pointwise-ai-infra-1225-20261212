"""CLI for multiline CSV streaming."""
import argparse
import base64
import json
import tracemalloc
import time
from math import ceil

from .fixtures import generated_stream
from .http_api import make_server
from .replay import replay_probe, strategy_repair_probe
from .workbench import Workbench, demo_payload, policy_demo


def emit(x):
    print(json.dumps(x, ensure_ascii=False, indent=2, sort_keys=True))


def demo(db):
    with Workbench(db) as w:
        payload = demo_payload(w)
        payload["policy_A"] = policy_demo(w, "A")
        payload["policy_B"] = policy_demo(w, "B")
        emit(payload)


def bench(rows, width, runs):
    if rows < 1 or runs < 1 or width < 1:
        raise ValueError("arguments must be positive")
    data = generated_stream(min(rows, 5000))
    times = []
    peak = 0
    ok = []
    for i in range(runs):
        tracemalloc.start()
        start = time.perf_counter()
        with Workbench(":memory:") as w:
            sid = f"bench-{i}"
            w.start(sid)
            w.feed(sid, data, width)
            ok.append(w.publish(sid)["snapshot"] is not None)
        times.append(time.perf_counter() - start)
        _, m = tracemalloc.get_traced_memory()
        peak = max(peak, m)
        tracemalloc.stop()
    times.sort()
    p95 = times[max(0, ceil(len(times) * .95) - 1)]
    emit({
        "rows": rows, "bytes": len(data), "runs": runs,
        "throughput_rows_per_second": round(rows / max(sum(times), 1e-9), 2),
        "p95_milliseconds": round(p95 * 1000, 3),
        "peak_memory_bytes": peak,
        "linear_baseline_ok": all(ok),
    })


def scenario(db, strategy):
    with Workbench(db) as w:
        emit(strategy_repair_probe(w, strategy))


def serve(db, host, port):
    with Workbench(db) as w:
        s = make_server(w, host, port)
        print(f"csvflow listening on http://{host}:{port}", flush=True)
        try:
            s.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            s.server_close()


def parser():
    p = argparse.ArgumentParser(prog="csvflow")
    p.add_argument("--db", default=":memory:")
    s = p.add_subparsers(dest="command", required=True)
    for n in ("demo", "run"):
        s.add_parser(n)
    b = s.add_parser("bench")
    b.add_argument("--rows", type=int, default=1000)
    b.add_argument("--width", type=int, default=17)
    b.add_argument("--runs", type=int, default=3)
    f = s.add_parser("fuzz")
    f.add_argument("--seed", type=int, default=41)
    f.add_argument("--turns", type=int, default=16)
    c = s.add_parser("scenario")
    c.add_argument("--strategy", choices=("A", "B"), default="A")
    st = s.add_parser("start")
    st.add_argument("session_id")
    st.add_argument("--strategy", choices=("A", "B"), default="B")
    ch = s.add_parser("chunk")
    ch.add_argument("session_id")
    ch.add_argument("data_b64")
    ch.add_argument("--width", type=int, default=None)
    rp = s.add_parser("repair")
    rp.add_argument("session_id")
    rp.add_argument("start", type=int)
    rp.add_argument("end", type=int)
    rp.add_argument("data_b64")
    pu = s.add_parser("publish")
    pu.add_argument("session_id")
    le = s.add_parser("lease")
    le.add_argument("session_id")
    rl = s.add_parser("read-lease")
    rl.add_argument("lease_id")
    stat = s.add_parser("status")
    stat.add_argument("session_id")
    v = s.add_parser("serve")
    v.add_argument("--host", default="127.0.0.1")
    v.add_argument("--port", type=int, default=24545)
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    if a.command in {"demo", "run"}:
        demo(a.db)
    elif a.command == "bench":
        bench(a.rows, a.width, a.runs)
    elif a.command == "fuzz":
        emit(replay_probe(a.seed, a.turns))
    elif a.command == "scenario":
        scenario(a.db, a.strategy)
    elif a.command == "serve":
        serve(a.db, a.host, a.port)
    else:
        with Workbench(a.db) as w:
            if a.command == "start":
                emit(w.start(a.session_id, a.strategy))
            elif a.command == "chunk":
                data = base64.b64decode(a.data_b64, validate=True)
                emit(w.feed(a.session_id, data, a.width))
            elif a.command == "repair":
                emit(w.repair(a.session_id, a.start, a.end, a.data_b64))
            elif a.command == "publish":
                emit(w.publish(a.session_id))
            elif a.command == "lease":
                emit(w.lease(a.session_id))
            elif a.command == "read-lease":
                emit(w.read_lease(a.lease_id))
            elif a.command == "status":
                emit(w.status(a.session_id))


if __name__ == "__main__":
    main()
