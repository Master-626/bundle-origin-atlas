"""Small reproducible performance probe; engine only, not a web/CLI throughput test."""
from io import BytesIO
import json
import platform
import statistics
import time
import zipfile
from bundle_origin_atlas.engine import analyze


def fixture(mark):
    buf=BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for lang in ("","_fr","_de","_zh_CN","_ja"):
            z.writestr("station/Signs"+lang+".properties","".join(f"stop{n}={lang} label {n}{mark if n%32==0 else ''}\n" for n in range(128)))
    return buf.getvalue()

if __name__=="__main__":
    pair=fixture(""),fixture(" revised")
    c={"families":[{"base":"station.Signs","keys":[f"stop{n}" for n in range(128)]}],
       "requests":["en-US","fr-CA","de-DE","zh-CN","ja-JP","es-MX","ru-RU","en-GB"],"hosts":["fr","de","root"]}
    samples=[]
    for i in range(7):
        t=time.perf_counter()
        r=analyze(*pair,c)
        samples.append(1000*(time.perf_counter()-t))
        assert r["counts"]["lookups"]==3072 and r["counts"]["value_changed"]==96
    print(json.dumps({"python":platform.python_version(),"platform":platform.system(),"paired_key_lookups":3072,
                     "runs_ms":[round(s,2) for s in samples],"median_ms":round(statistics.median(samples),2),
                     "archive_bytes":list(map(len,pair)),"scope":"in-memory analyze; includes ZIP parsing, excludes disk/HTTP/browser"},indent=2))
