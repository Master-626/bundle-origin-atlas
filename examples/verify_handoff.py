"""Cross-check the whole shipped demo matrix against a genuine JDK, no JAR class execution."""
import base64, hashlib, json, os, subprocess, tempfile
from pathlib import Path
from bundle_origin_atlas.fixtures import write_demo
from bundle_origin_atlas.store import Desk

def dec(value):
    return None if value=="-" else base64.b64decode(value).decode("utf-8")

def verify():
    oracle=Path(__file__).with_name("BundleOracle.java").absolute()
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);data=root/"artifacts";write_demo(data)
        # Compile once; this class path contains ONLY our tiny, inspected oracle.
        classes=root/"trusted-classes"; classes.mkdir()
        env={k:v for k,v in os.environ.items() if k not in ("CLASSPATH","_JAVA_OPTIONS","JAVA_TOOL_OPTIONS","JDK_JAVA_OPTIONS")}
        subprocess.run(["javac","-proc:none","-encoding","UTF-8","-classpath",str(classes),"-d",str(classes),str(oracle)],check=True,env=env,timeout=60)
        d=Desk(root/"desk");old=(data/"old.jar").read_bytes();contract=(data/"contract.json").read_bytes()
        state=d.create(old,(data/"new.jar").read_bytes(),contract);r=state["report"];audit=state["audit_id"]
        assert state["gate"]["status"]=="blocked"
        checked=0
        for side in ("old","new"):
            proc=subprocess.run(["java","-Dfile.encoding=UTF-8","-cp",str(classes),"BundleOracle",str(data/(side+".jar"))],
                check=True,stdout=subprocess.PIPE,env=env,timeout=45)
            for line in proc.stdout.decode("ascii").splitlines():
                req,host,selected,key,origin,value=line.split("\t");key,origin,value=map(dec,(key,origin,value))
                row=next(s for s in r["scenarios"] if (s["request"],s["host"])==(req,host))[side]
                assert (row["selected"],row["keys"][key]["origin"],row["keys"][key]["value"])==(selected,origin,value),(side,req,host,key,row)
                checked+=1
        assert checked==84
        d.export(audit,name="before");proof=d.file(audit,"before")
        fixed=d.create(old,(data/"corrected.jar").read_bytes(),contract)
        assert fixed["audit_id"]!=audit and fixed["gate"]["status"]=="pass",fixed["gate"]
        assert d.state(audit)["gate"]["status"]=="blocked"
        return {"jdk_checks":checked,"scenarios":len(r["scenarios"]),"release_gate":state["gate"],
                "corrected_gate":fixed["gate"],"original_gate_export_sha256":hashlib.sha256(proof).hexdigest()}
if __name__=="__main__":print(json.dumps(verify(),indent=2))
