"""Persist input-bound comparisons and export independently re-checkable release gates."""
from __future__ import annotations

from datetime import datetime,timezone
import hashlib
import os
import re

from .engine import analyze
from ._disk import StoreError as StoreError
from ._disk import Transactions,fail,json_bytes,obj,plain,put,read,sync

MAX_JAR=16*1024*1024
MAX_CONTRACT=256*1024
MAX_PROOF=64*1024*1024
_PROTOCOL="bundle-origin-atlas/gate-v1"
_HASH=re.compile(r"[0-9a-f]{64}")


def sha(b): return hashlib.sha256(b).hexdigest()


def _identity(old,new,raw):
    hashes={"old":sha(old),"new":sha(new),"contract":sha(raw)}
    return sha(json_bytes(["atlas-input-v1",hashes])),hashes


def _inputs(old,new,contract):
    if type(old) is not bytes or type(new) is not bytes or not 0<len(old)<=MAX_JAR or not 0<len(new)<=MAX_JAR:
        fail("input_limit","Choose two nonempty JARs of at most 16 MiB each.")
    raw=json_bytes(contract) if isinstance(contract,dict) else contract
    if type(raw) is not bytes or not 0<len(raw)<=MAX_CONTRACT:
        fail("contract_limit","Choose a UTF-8 JSON contract of at most 256 KiB.")
    return raw,obj(raw)


def _id(v):
    if not isinstance(v,str) or not _HASH.fullmatch(v): fail("invalid_id","Choose an audit from this workspace.")
    return v


def _name(v):
    if (not isinstance(v,str) or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,63}",v)
            or v.upper() in {"NUL","AUX","CON","PRN",*(f"{a}{n}" for a in ("COM","LPT") for n in range(1,10))}):
        fail("invalid_name","Use a short proof name with letters, digits, hyphens or underscores.")
    return v


def _fid(*parts): return sha(json_bytes(parts))


def findings_for(report):
    out=[]
    for s in report["scenarios"]:
        base,req,host=(s[k] for k in ("base","request","host"))
        old,new=s["old"],s["new"]
        # A selected bundle is a resolution result, not always the provider of
        # a particular key. Track a change in it independently of key changes.
        if (old["selected"],old["selection"]) != (new["selected"],new["selection"]):
            out.append({"id":_fid("route",base,req,host),"category":"route","type":"route_changed",
                        "base":base,"request":req,"host":host,"key":None,"side":"comparison",
                        "detail":{"before":old["selected"],"after":new["selected"],
                                  "old_selection":old["selection"],"new_selection":new["selection"]}})
        for key,c in s["changes"].items():
            kind=c["kind"]
            if kind=="unchanged": continue
            a,b=old["keys"][key],new["keys"][key]
            out.append({"id":_fid("key",base,req,host,key),"category":"key","type":kind,
                        "base":base,"request":req,"host":host,"key":key,"side":"comparison",
                        "detail":{"old_origin":a["origin"],"new_origin":b["origin"],
                                  "old_sha256":a["value_sha256"],"new_sha256":b["value_sha256"]}})
    occurrences={}
    for w in report["warnings"]:
        serial=json_bytes(w); n=occurrences.get(serial,0);occurrences[serial]=n+1
        out.append({"id":_fid("warning",w,n),"category":"warning","type":"warning","base":w.get("base"),
                    "request":None,"host":None,"key":None,"side":w.get("side"),"detail":w})
    return out


def _gate(findings,acks):
    open_count=len(findings)-len(acks)
    return {"status":"blocked" if open_count else "pass","total":len(findings),
            "acknowledged":len(acks),"open":open_count}


def _reason(reason):
    value=reason.strip() if isinstance(reason,str) else ""
    if not value or len(value)>500 or not value.replace("\n"," ").replace("\t"," ").isprintable():
        fail("invalid_reason","Write a nonempty reason of up to 500 printable characters.")
    return value


def _valid_acks(findings,acks):
    ids={f["id"] for f in findings}
    if not isinstance(acks,dict) or any(k not in ids for k in acks):
        fail("stale_finding","A recorded reason does not belong to this comparison.")
    return {k:_reason(v) for k,v in acks.items()}


def _proof(audit_id,hashes,report,findings,acks,revision):
    doc={"protocol":_PROTOCOL,"audit_id":audit_id,"inputs_sha256":hashes,"engine_report_id":report["report_id"],
         "revision":revision,"gate":_gate(findings,acks),"findings":findings,"acknowledgements":acks}
    return {**doc,"proof_sha256":sha(json_bytes(doc))}


def verify_proof(data,old,new,contract):
    """Recompute input identity, findings, reasons, gate and unsigned content hash."""
    if type(data) is not bytes or not 0<len(data)<=MAX_PROOF:
        fail("proof_size","Expected a nonempty proof within the supported byte limit.")
    document=obj(data)
    raw,spec=_inputs(old,new,contract)
    audit_id,hashes=_identity(old,new,raw)
    report=analyze(old,new,spec)
    findings=findings_for(report)
    revision=document.get("revision")
    if type(revision) is not int or revision<0: fail("invalid_proof","Invalid proof revision.")
    acks=_valid_acks(findings,document.get("acknowledgements"))
    expected=_proof(audit_id,hashes,report,findings,acks,revision)
    # Compare canonical bytes so true and 1 never compare as the same JSON value.
    if json_bytes(expected)!=json_bytes(document):
        fail("proof_mismatch","Proof fields or source digests do not match the recomputed audit.")
    return expected


class Desk:
    def __init__(self,workspace):
        self.disk=Transactions(workspace)
        self.root=self.disk.root
        self.audits=self.root/"audits"
        self.audits.mkdir(mode=0o700,exist_ok=True)
        plain(self.audits,True)

    def recover(self): return self.disk.recover()

    def _dir(self,key):
        return plain(plain(self.audits,True)/_id(key),True)

    def _sessions(self):
        states=[]
        for p in plain(self.audits,True).iterdir():
            if _HASH.fullmatch(p.name):
                m=obj(read(plain(p,True)/"inputs.json",8192))
                if m.get("audit_id")!=p.name: fail("damaged_session","Invalid audit identity in stored manifest.")
                states.append(m)
        return sorted(states,key=lambda m:(m["created_at"],m["audit_id"]),reverse=True)

    def _select(self,tx,key):
        p=self.root/"active.json"
        if os.path.lexists(p): plain(p)
        put(tx/"current",json_bytes({"audit_id":key}))
        os.replace(tx/"current",p)
        sync(self.root)

    def activate(self,audit_id):
        with self.disk.transaction() as tx:
            loaded=self._load(audit_id)
            self._select(tx,audit_id)
            return self._state(audit_id,loaded)

    def create(self,old,new,contract):
        raw,spec=_inputs(old,new,contract)
        aid,hashes=_identity(old,new,raw)
        with self.disk.transaction() as tx:
            dest=plain(self.audits,True)/aid
            if not os.path.lexists(dest):
                r=analyze(old,new,spec)
                stage=tx/"audit";stage.mkdir()
                for name,data in (("baseline.jar",old),("candidate.jar",new),("contract.json",raw)):
                    put(stage/name,data)
                (stage/"exports").mkdir()
                put(stage/"inputs.json",json_bytes({"audit_id":aid,"hashes":hashes,"report_id":r["report_id"],
                    "created_at":datetime.now(timezone.utc).isoformat(timespec="milliseconds")}))
                put(stage/"acks.json",json_bytes({"audit_id":aid,"report_id":r["report_id"],"revision":0,"acks":{}}))
                sync(stage);stage.rename(dest);sync(self.audits)
            self._load(aid)
            self._select(tx,aid)
        return self.state(aid)

    def _load(self,aid):
        p=self._dir(aid);m=obj(read(p/"inputs.json",8192))
        old,new,raw=(read(p/name,limit) for name,limit in (("baseline.jar",MAX_JAR),("candidate.jar",MAX_JAR),("contract.json",MAX_CONTRACT)))
        bound,hashes=_identity(old,new,raw)
        if bound!=aid or m.get("audit_id")!=aid or m.get("hashes")!=hashes:
            fail("stale_inputs","Input bytes changed. Restore the original snapshot or import a new comparison.")
        r=analyze(old,new,obj(raw))
        a=obj(read(p/"acks.json",MAX_PROOF))
        if (r["report_id"]!=m.get("report_id") or a.get("audit_id")!=aid or a.get("report_id")!=r["report_id"]
                or type(a.get("revision")) is not int or a["revision"]<0):
            fail("stale_report","This decision set does not match the audit. Restore a trusted backup.")
        f=findings_for(r);a["acks"]=_valid_acks(f,a.get("acks"))
        return p,hashes,r,f,a

    def _exports(self,p):
        out=[]
        for d in plain(p/"exports",True).iterdir():
            if d.is_dir() and os.path.lexists(d/"artifact.json"):
                meta=obj(read(plain(d,True)/"artifact.json",8192))
                if meta.get("name")!=_name(d.name): fail("damaged_proof","Invalid export metadata.")
                out.append(meta)
        return sorted(out,key=lambda d:(d["revision"],d["name"]),reverse=True)

    def _state(self,aid,loaded):
        p,_,r,f,a=loaded
        return {"initialized":True,"audit_id":aid,"report":r,"findings":f,"acks":a["acks"],
                "revision":a["revision"],"gate":_gate(f,a["acks"]),"exports":self._exports(p),"sessions":self._sessions()}

    def state(self,audit_id=None):
        if audit_id is None:
            sessions=self._sessions()
            if not sessions: return {"initialized":False,"audit_id":None,"report":None,"sessions":[],"exports":[],"findings":[],"acks":{},"revision":0,"gate":None}
            a=self.root/"active.json"
            audit_id=obj(read(a,8192))["audit_id"] if os.path.lexists(a) else sessions[0]["audit_id"]
        return self._state(audit_id,self._load(audit_id))

    @staticmethod
    def _rev(a,expected):
        if expected is not None and (type(expected) is not int or a["revision"]!=expected):
            fail("stale_revision","Another reviewer saved changes. Refresh before writing.")

    def ack(self,audit_id,finding_id,reason,*,if_revision=None):
        with self.disk.transaction() as tx:
            loaded=self._load(audit_id);p,_,_,f,a=loaded
            self._rev(a,if_revision)
            if not any(x["id"]==finding_id for x in f): fail("unknown_finding","Select a finding from this audit.")
            next_acks=dict(a["acks"])
            if reason is None: next_acks.pop(finding_id,None)
            else: next_acks[finding_id]=_reason(reason)
            if next_acks!=a["acks"]:
                a.update(acks=next_acks,revision=a["revision"]+1)
                put(tx/"next",json_bytes(a));os.replace(tx/"next",p/"acks.json");sync(p)
            return self._state(audit_id,loaded)

    def export(self,audit_id,*,name="gate",if_revision=None):
        name=_name(name)
        with self.disk.transaction() as tx:
            p,hashes,r,f,a=self._load(audit_id);self._rev(a,if_revision)
            exports=plain(p/"exports",True)
            if any(x.name.casefold()==name.casefold() for x in exports.iterdir()):
                fail("export_exists","This proof name already exists. Choose another name.")
            proof=_proof(audit_id,hashes,r,f,a["acks"],a["revision"])
            data=json_bytes(proof)
            if len(data)>MAX_PROOF: fail("proof_size","This proof exceeds the supported export size.")
            meta={"name":name,"audit_id":audit_id,"status":proof["gate"]["status"],"revision":a["revision"],
                  "path":f"audits/{audit_id}/exports/{name}/gate.json","sha256":sha(data),"proof_sha256":proof["proof_sha256"]}
            stage=tx/"proof";stage.mkdir()
            put(stage/"gate.json",data);put(stage/"artifact.json",json_bytes(meta))
            sync(stage);stage.rename(exports/name);sync(exports)
            return meta

    def file(self,audit_id,name):
        name=_name(name)
        p,hashes,r,f,_=self._load(audit_id)
        d=plain(plain(p/"exports",True)/name,True)
        m=obj(read(d/"artifact.json",8192));b=read(d/"gate.json",MAX_PROOF);v=obj(b)
        if (m.get("audit_id")!=audit_id or m.get("name")!=name or m.get("sha256")!=sha(b)
                or type(v.get("revision")) is not int or v["revision"]<0):
            fail("damaged_proof","The saved proof differs from its manifest.")
        expect=_proof(audit_id,hashes,r,f,_valid_acks(f,v.get("acknowledgements")),v["revision"])
        if (json_bytes(expect)!=json_bytes(v) or m.get("proof_sha256")!=v["proof_sha256"]
                or m.get("status")!=v["gate"]["status"] or m.get("revision")!=v["revision"]):
            fail("proof_mismatch","The saved release gate no longer verifies.")
        return b
