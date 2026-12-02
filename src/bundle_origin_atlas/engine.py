"""Compare release JARs under an explicit Java 9+ properties-only classpath profile.

The production engine parses inert bytes. It never executes Java, loads classes,
or searches the host classpath. See the independent JDK oracle for conformance
tests of this bounded model.
"""
import hashlib
import json
import re

from ._archive import bundle_path, load_archive
from ._properties import AuditError, candidates, parts


PROTO = "bundle-origin-atlas/1"


def _canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _unique(values, label, maximum):
    if (not isinstance(values,list) or not 0 < len(values) <= maximum or
            any(not isinstance(v,str) or not 0 < len(v) <= 192 or not v.isprintable() for v in values) or
            len(set(values)) != len(values)):
        raise AuditError("invalid_contract", f"Expected distinct nonempty printable {label} within contract limits.")


def validate_contract(raw):
    if not isinstance(raw,dict) or set(raw) not in (
            {"families","requests","hosts"},{"families","requests","hosts","encoding"}):
        raise AuditError("invalid_contract", "Contract needs families, requests and hosts; encoding is optional.")
    families, requests, hosts = raw["families"], raw["requests"], raw["hosts"]
    enc = raw.get("encoding","jdk")
    if enc not in ("jdk","utf-8","iso-8859-1"):
        raise AuditError("invalid_contract", "Encoding must be jdk, utf-8 or iso-8859-1.")
    _unique(requests,"requested locales",24)
    _unique(hosts,"host locales",16)
    for tag in (*requests,*hosts):
        parts(tag)
    if not isinstance(families,list) or not 1 <= len(families) <= 16:
        raise AuditError("invalid_contract","Specify 1–16 explicit bundle families.")
    items, stems = [], []
    for obj in families:
        if not isinstance(obj,dict) or set(obj) != {"base","keys"}:
            raise AuditError("invalid_contract","Each family needs exactly a dotted base name and tracked keys.")
        base, keys = obj["base"], obj["keys"]
        if (not isinstance(base,str) or len(base)>160 or
                not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*",base)):
            raise AuditError("invalid_contract","Use explicit ASCII dotted bundle basenames.")
        _unique(keys,"keys",192)
        lowered = base.casefold()
        if any(lowered == k or lowered.startswith(k+"_") or k.startswith(lowered+"_") for k in stems):
            raise AuditError("ambiguous_family","Contract has overlapping or case-equivalent bundle basenames.")
        items.append({"base":base,"keys":list(keys)})
        stems.append(lowered)
    mult = len(requests)*len(hosts)
    if mult*len(items)>192 or mult*sum(len(i["keys"]) for i in items)>4096:
        raise AuditError("contract_limit","At most 192 family scenarios and 4,096 version-paired key lookups.")
    return {"families":items,"requests":list(requests),"hosts":list(hosts),"encoding":enc}


def _lookup(base, resources, req, host, keys):
    rc = candidates(req)
    hc = []
    route = "requested"
    selected = None
    def nonroot(chain):
        return next((t for t in chain if t != "root" and t in resources),None)
    chosen_chain = rc
    selected = nonroot(rc)
    if selected is None and req == "root" and "root" in resources:
        selected = "root"
    if selected is None and host != req:
        hc = candidates(host)
        selected = nonroot(hc)
        if selected is not None:
            route, chosen_chain = "host", hc
    if selected is None:
        selected = "root" if "root" in resources else None
    if selected is None:
        why = "missing"
    elif selected == "root":
        why = "root"
    elif route == "host":
        why = "host"
    elif selected == req:
        why = "requested"
    elif any(got and got != asked for got, asked in zip(parts(selected), parts(req))):
        why = "inferred"
    else:
        why = "parent"
    active = [p for p in chosen_chain[chosen_chain.index(selected):] if p in resources] if selected else []
    result = {}
    for key in keys:
        origin = next((t for t in active if key in resources[t].values),None)
        value = resources[origin].values[key] if origin is not None else None
        result[key]={"origin":origin, "path":resources[origin].name if origin is not None else None,
                     "value":value, "value_sha256":_hash(value.encode("utf-8")) if value is not None else None}
    def steps(chain):
        return [{"locale":t,"path":bundle_path(base,t),"present":t in resources} for t in chain]
    return {"selected":selected, "selection":why, "requested_chain":rc, "host_chain":hc,
            "requested_steps":steps(rc),"host_steps":steps(hc),"active_chain":active,"keys":result}


def _one_delta(a,b):
    oc = a["origin"] != b["origin"]
    vc = a["value"] != b["value"]
    if a["origin"] is None:
        kind = "missing" if b["origin"] is None else "gained"
    elif b["origin"] is None:
        kind = "lost"
    elif oc and vc:
        kind = "origin_and_value_changed"
    elif oc:
        kind = "origin_changed"
    elif vc:
        kind = "value_changed"
    else:
        kind = "unchanged"
    return {"kind":kind,"origin_changed":oc,"value_changed":vc}


def _inventory(families):
    return {base:{tag:{"path":r.name,"sha256":r.sha256,"encoding":r.encoding,"key_count":len(r.values)}
                 for tag,r in sorted(resources.items())} for base,resources in families.items()}


def analyze(old, new, contract):
    """Return an explainable comparison over every family/request/host/key.

    SHA-256 for values covers the decoded Unicode string encoded as UTF-8, not
    the source spelling. Null denotes no source; the empty string is a value.
    Full resource hashes always cover the exact archived member bytes.
    """
    c = validate_contract(contract)
    oldf, oldw = load_archive(old,"old",c)
    newf, neww = load_archive(new,"new",c)
    hashes = {"old":_hash(old),"new":_hash(new),"contract":_hash(_canonical(c))}
    counts = {"scenarios":0,"lookups":0,"changed":0,"origin_only":0,"selected_changed":0,
              **dict.fromkeys(("missing","gained","lost","unchanged","value_changed","origin_changed",
                               "origin_and_value_changed"),0)}
    scenes = []
    # A small JAR may repeat a large value across many matrix cells. Bound the
    # expanded value budget before a web/CLI adapter serializes the report.
    value_budget = 0
    for f in c["families"]:
        base, keys = f["base"],f["keys"]
        for req in c["requests"]:
            for host in c["hosts"]:
                a,b = [_lookup(base,sets[base],req,host,keys) for sets in (oldf,newf)]
                deltas = {}
                sid = [base,req,host]
                for k in keys:
                    for side in (a,b):
                        v = side["keys"][k]["value"]
                        if v is not None:
                            value_budget += len(v.encode("utf-8"))
                    if value_budget > 8 << 20:
                        raise AuditError("report_limit","Repeated tracked values exceed the 8 MiB report budget.")
                    d = _one_delta(a["keys"][k],b["keys"][k])
                    d["id"] = _hash(_canonical([*sid,k]))
                    deltas[k] = d
                    counts[d["kind"]] += 1
                    counts["lookups"] += 1
                    counts["changed"] += int(d["kind"] not in ("missing","unchanged"))
                    counts["origin_only"] += int(d["kind"]=="origin_changed")
                counts["scenarios"] += 1
                counts["selected_changed"] += int(a["selected"] != b["selected"])
                scenes.append({"id":_hash(_canonical(sid)),"base":base,"request":req,"host":host,
                               "old":a,"new":b,"changes":deltas})
    return {"protocol":PROTO,"report_id":_hash(_canonical([PROTO,hashes])),"hashes":hashes,"contract":c,
            "scenarios":scenes,"counts":counts,"warnings":oldw+neww,
            "inventory":{"old":_inventory(oldf),"new":_inventory(newf)}}
