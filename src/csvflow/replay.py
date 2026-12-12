"""Chunk and restart invariance probes."""
from csvflow.csv_schema import parse_records
from csvflow.fixtures import sample_stream
from csvflow.record_scanner import MultilineCsvScanner


def parse(data,width):
    scanner=MultilineCsvScanner(); records=[]
    for cursor in range(0,len(data),width):
        recs,_=scanner.feed(data[cursor:cursor+width]);records.extend(recs)
    parsed=parse_records(records)
    return parsed,sorted((r.row_id,r.revision,str(r.amount),r.note,r.start,r.end) for r in parsed.rows)


def replay_probe(seed=41,turns=16):
    data=sample_stream(False)
    whole=parse(data,len(data))[1];one=parse(data,1)[1];five=parse(data,5)[1]
    cut=data.index("第一行".encode())+2
    first=MultilineCsvScanner(); initial,_=first.feed(data[:cut])
    second=MultilineCsvScanner.restore(first.snapshot()); rest,_=second.feed(data[cut:])
    restart=parse_records((*initial,*rest))
    restart_sig=sorted((r.row_id,r.revision,str(r.amount),r.note,r.start,r.end) for r in restart.rows)
    return {"seed":seed,"row_count":len(whole),"whole_one_equal":whole==one,"whole_five_equal":whole==five,"restart_equal":whole==restart_sig,"all_checks":whole==one==five==restart_sig}
