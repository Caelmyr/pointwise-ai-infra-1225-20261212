"""CLI for multiline CSV streaming."""
import argparse,json,tracemalloc,time
from math import ceil
from .fixtures import generated_stream
from .http_api import make_server
from .replay import replay_probe
from .workbench import Workbench,demo_payload

def emit(x):print(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True))
def demo(db):
    with Workbench(db) as w:emit(demo_payload(w))
def bench(rows,width,runs):
    if rows<1 or runs<1 or width<1:raise ValueError("arguments must be positive")
    data=generated_stream(min(rows,5000));times=[];peak=0;ok=[]
    for i in range(runs):
        tracemalloc.start();start=time.perf_counter()
        with Workbench(":memory:") as w:
            sid=f"bench-{i}";w.start(sid);w.feed(sid,data,width);ok.append(w.publish(sid)["snapshot"] is not None)
        times.append(time.perf_counter()-start);_,m=tracemalloc.get_traced_memory();peak=max(peak,m);tracemalloc.stop()
    times.sort();p95=times[max(0,ceil(len(times)*.95)-1)]
    emit({"rows":rows,"bytes":len(data),"runs":runs,"throughput_rows_per_second":round(rows/max(sum(times),1e-9),2),"p95_milliseconds":round(p95*1000,3),"peak_memory_bytes":peak,"linear_baseline_ok":all(ok)})
def serve(db,host,port):
    with Workbench(db) as w:
        s=make_server(w,host,port);print(f"csvflow listening on http://{host}:{port}",flush=True)
        try:s.serve_forever()
        except KeyboardInterrupt:pass
        finally:s.server_close()
def parser():
    p=argparse.ArgumentParser(prog="csvflow");p.add_argument("--db",default=":memory:");s=p.add_subparsers(dest="command",required=True)
    for n in ("demo","run"):s.add_parser(n)
    b=s.add_parser("bench");b.add_argument("--rows",type=int,default=1000);b.add_argument("--width",type=int,default=17);b.add_argument("--runs",type=int,default=3)
    f=s.add_parser("fuzz");f.add_argument("--seed",type=int,default=41);f.add_argument("--turns",type=int,default=16)
    v=s.add_parser("serve");v.add_argument("--host",default="127.0.0.1");v.add_argument("--port",type=int,default=24545);return p
def main(argv=None):
    a=parser().parse_args(argv)
    if a.command in {"demo","run"}:demo(a.db)
    elif a.command=="bench":bench(a.rows,a.width,a.runs)
    elif a.command=="fuzz":emit(replay_probe(a.seed,a.turns))
    else:serve(a.db,a.host,a.port)
if __name__=="__main__":main()
