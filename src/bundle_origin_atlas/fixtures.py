"""Deterministic, data-only release JARs for a fictional ferry dispatch application."""
from io import BytesIO
import json
from pathlib import Path
import zipfile

FAMILY="com.quayside.Messages"
KEYS=["departure","same.caption","local.banner","fare:zone","anchor","help","retired.help"]
CONTRACT={"families":[{"base":FAMILY,"keys":KEYS}],"requests":["fr-CA","en-US","zh-CN"],"hosts":["fr","root"],"encoding":"jdk"}
ROOT="departure=Board now\nsame.caption=Transit\nlocal.banner=Dock board\nfare\\:zone=Area 1\nanchor=\\u2693\nhelp=Print the\\\n  timetable\nretired.help=Legacy kiosk\n"
FR="departure=Embarquer\nsame.caption=Transit\nfare\\:zone=Zone 1\n"
CA="local.banner=Tableau du quai\ndeparture=Monter à bord\nsame.caption=Transit\n"

def jar(role):
    if role not in {"old","new","corrected"}:raise ValueError("Unknown fixture")
    bad=role=="new"
    files={"Messages":(ROOT.replace("retired.help=Legacy kiosk\n","") if bad else ROOT),"Messages_fr":FR,
           "Messages_fr_CA":"local.banner=Tableau du quai\n" if bad else CA,
           ("Messages_zh_cn" if bad else "Messages_zh_CN"):"departure=现在登船\nsame.caption=中转\n"}
    if not bad:files["Messages_en"]="departure=Board the ferry\n"
    out=BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        for nm,text in files.items():
            zi=zipfile.ZipInfo("com/quayside/"+nm+".properties",(2025,1,1,0,0,0));zi.external_attr=0o100644<<16
            z.writestr(zi,text.encode("utf-8"),compress_type=zipfile.ZIP_DEFLATED)
        zi=zipfile.ZipInfo("release.txt",(2025,1,1,0,0,0));z.writestr(zi,role)
    return out.getvalue()

def contract_bytes():
    return (json.dumps(CONTRACT,ensure_ascii=False,indent=2)+"\n").encode()

def write_demo(dest):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    for role in ("old","new","corrected"):(dest/(role+".jar")).write_bytes(jar(role))
    (dest/"contract.json").write_bytes(contract_bytes())
