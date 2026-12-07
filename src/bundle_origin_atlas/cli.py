"""JSON CLI for archive audits, acknowledgments and immutable gate evidence."""
import argparse, hashlib, json, sys
from pathlib import Path
from . import __version__

def _read(f,cap):
    with f.open("rb") as h:buf=h.read(cap+1)
    if len(buf)>cap:raise ValueError("Input exceeds intake limit.")
    return buf

def main(argv=None):
    p=argparse.ArgumentParser(prog="bundle-atlas",description=__doc__)
    p.add_argument("--version",action="version",version=__version__);p.add_argument("-w","--workspace",type=Path,default=Path("local-atlas"))
    s=p.add_subparsers(dest="cmd",required=True)
    s.add_parser("demo",help="Analyze two data-only demo releases.")
    x=s.add_parser("fixtures",help="Write old, new and corrected demo JARs and a contract to a NEW directory.");x.add_argument("directory",type=Path)
    x=s.add_parser("audit",help="Compare two JARs as inert data and activate the resulting audit.")
    for name in ("old","new","contract"):x.add_argument(name,type=Path)
    x=s.add_parser("show",help="Show an audit; optionally filter its findings.");x.add_argument("--audit-id");x.add_argument("--key");x.add_argument("--request")
    x.add_argument("--host",help="Filter findings by an exact host locale; audit and gate totals stay unfiltered.")
    x=s.add_parser("activate");x.add_argument("id")
    x=s.add_parser("ack",help="Accept a specific known risk with a recorded reason (does NOT repair the release).")
    x.add_argument("audit_id");x.add_argument("finding_id");x.add_argument("reason");x.add_argument("--revision",type=int)
    x=s.add_parser("reopen");x.add_argument("audit_id");x.add_argument("finding_id")
    x=s.add_parser("export",help="Freeze a gate report; blocked reports are allowed, never mislabelled as a pass.")
    x.add_argument("audit_id");x.add_argument("--name",default="gate")
    x=s.add_parser("verify");x.add_argument("audit_id");x.add_argument("name")
    x=s.add_parser("check-proof",help="Check a downloaded gate against the three original inputs, without opening a workspace.")
    for name in ("proof","old","new","contract"):x.add_argument(name,type=Path)
    x=s.add_parser("gate",help="Exit 3 for unresolved findings; suitable for CI.");x.add_argument("--audit-id")
    s.add_parser("recover",help="Recover abandoned private staging.")
    x=s.add_parser("serve");x.add_argument("--port",type=int,default=8767)
    a=p.parse_args(argv);exitcode=0
    try:
        from .fixtures import write_demo,jar,contract_bytes
        from .store import Desk,verify_proof,MAX_PROOF,MAX_JAR,MAX_CONTRACT
        if a.cmd=="serve":
            from .web import serve
            if not 1<=a.port<=65535:raise ValueError("Port outside allowed range")
            serve(a.workspace,host="127.0.0.1",port=a.port);return 0
        if a.cmd=="fixtures":
            write_demo(a.directory);out={"created":str(a.directory)}
        elif a.cmd=="check-proof":
            raw=_read(a.proof,MAX_PROOF)
            doc=verify_proof(raw,_read(a.old,MAX_JAR),_read(a.new,MAX_JAR),_read(a.contract,MAX_CONTRACT))
            out={"valid":True,"audit_id":doc["audit_id"],"gate":doc["gate"],"sha256":hashlib.sha256(raw).hexdigest()}
        else:
            d=Desk(a.workspace)
            if a.cmd in ("demo","audit"):
                if a.cmd=="demo":v=d.create(jar("old"),jar("new"),contract_bytes())
                else:
                    v=d.create(_read(a.old,MAX_JAR),_read(a.new,MAX_JAR),_read(a.contract,MAX_CONTRACT))
                out={"audit_id":v["audit_id"],"gate":v["gate"],"counts":v["report"]["counts"]}
            elif a.cmd in ("show","gate"):
                v=d.state(a.audit_id)
                if not v["initialized"]:raise ValueError("Run audit or demo first.")
                if a.cmd=="gate":out=v["gate"];exitcode=3 if out["status"]=="blocked" else 0
                else:
                    out={**v,"findings":[i for i in v["findings"]
                        if (not a.key or i.get("key")==a.key)
                        and (not a.request or i.get("request")==a.request)
                        and (a.host is None or i.get("host")==a.host)]}
            elif a.cmd=="activate":
                v=d.activate(a.id);out={"audit_id":v["audit_id"],"gate":v["gate"]}
            elif a.cmd in ("ack","reopen"):
                v=d.ack(a.audit_id,a.finding_id,a.reason if a.cmd=="ack" else None,if_revision=getattr(a,"revision",None))
                out={"audit_id":v["audit_id"],"revision":v["revision"],"gate":v["gate"]}
            elif a.cmd=="export":out=d.export(a.audit_id,name=a.name)
            elif a.cmd=="verify":
                buf=d.file(a.audit_id,a.name);out={"name":a.name,"sha256":hashlib.sha256(buf).hexdigest(),"bytes":len(buf)}
            else:out=d.recover()
        print(json.dumps(out,ensure_ascii=True,indent=2));return exitcode
    except KeyboardInterrupt:return 130
    except (ValueError,TypeError,KeyError,OSError) as exc:
        print(json.dumps(exc.to_dict() if hasattr(exc,"to_dict") else {"error":type(exc).__name__,"hint":str(exc) if isinstance(exc,ValueError) else "Check paths and inputs."}),file=sys.stderr);return 2

if __name__=="__main__":raise SystemExit(main())
