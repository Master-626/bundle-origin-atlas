"""Real TCP/browser protocol and real archive/contract inputs."""
import base64
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from bundle_origin_atlas.fixtures import contract_bytes, jar
from bundle_origin_atlas.web import make_server


class WebTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)/"Desk"
        self.s=make_server(self.root,port=0)
        t=threading.Thread(target=self.s.serve_forever,kwargs={"poll_interval":.02},daemon=True);t.start()
        self.addCleanup(t.join,4);self.addCleanup(self.s.server_close);self.addCleanup(self.s.shutdown)
        self.origin=f"http://127.0.0.1:{self.s.server_port}"
        self.token=json.loads(self.req("GET","/api/state")[2])["token"]

    def req(self,verb,url,body=None,h=None):
        c=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=8)
        try:
            c.request(verb,url,body=body,headers=h or {})
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read()
        finally:c.close()

    def h(self):return {"Origin":self.origin,"X-Atlas-Token":self.token,"Content-Type":"application/json"}

    def post(self,action,d):return self.req("POST","/api/"+action,json.dumps(d),self.h())

    def ok(self,action,d):
        status,_,b=self.post(action,d);self.assertEqual(status,200,b);return json.loads(b)

    def jars(self,which):
        return {k:base64.b64encode(v).decode("ascii") for k,v in
                [("old",jar("old")),("new",jar(which)),("contract",contract_bytes())]}

    def test_assets_scope_and_localhost(self):
        with self.assertRaises(ValueError):make_server(self.root/"external","0.0.0.0",0)
        for path in ("/","/atlas.css","/atlas.js","/sign.svg"):
            code,h,data=self.req("GET",path)
            self.assertEqual(code,200);self.assertTrue(data);self.assertIn("frame-ancestors 'none'",h["Content-Security-Policy"])
            self.assertEqual(h["Cache-Control"],"no-store")
        self.assertEqual(self.req("GET","/baseline.jar")[0],404)
        self.assertEqual(self.req("GET","/api/state",h={"Host":"other.invalid"})[0],403)
        self.assertEqual(self.req("GET","/api/state",h={"Origin":"https://other.invalid"})[0],403)
        for k,v in [("Origin","null"),("X-Atlas-Token","wrong")]:
            self.assertEqual(self.req("POST","/api/recover","{}",{**self.h(),k:v})[0],403)
        self.assertEqual(self.req("POST","/api/recover","x"*270000,self.h())[0],413)
        self.assertEqual(self.req("POST","/api/recover","{}",{**self.h(),"Content-Type":"text/plain"})[0],415)
        self.assertEqual(self.ok("recover",{}),{"removed":0})

    def test_bad_archive_does_not_leave_audit(self):
        d=self.jars("new");d["new"]=base64.b64encode(b"not a jar").decode()
        self.assertEqual(self.post("create",d)[0],422)
        self.assertFalse(json.loads(self.req("GET","/api/state")[2])["initialized"])
        d["new"]="!!!";self.assertEqual(self.post("create",d)[0],400)
        self.assertFalse(list((self.root/"audits").iterdir()))

    def test_browser_session_ack_reopen_switch_and_verified_download(self):
        s=self.ok("create",self.jars("new"));a=s["audit_id"]
        f=next(x for x in s["findings"] if x["type"]=="origin_changed")
        params={"audit_id":a,"finding_id":f["id"],"revision":0,"reason":"Supplier confirmed inherited wording."}
        updated=self.ok("ack",params)
        self.assertEqual(updated["gate"]["open"],23)
        self.assertEqual(self.post("ack",params)[0],409)
        reloaded=json.loads(self.req("GET","/api/state")[2]);self.assertEqual(reloaded["revision"],1)
        meta=self.ok("export",{"audit_id":a,"name":"review-one","revision":1})
        self.assertEqual(meta["status"],"blocked")
        dl={"audit_id":a,"name":"review-one"}
        code,h,b=self.post("download",dl);self.assertEqual(code,200);self.assertEqual(h["Content-Disposition"],'attachment; filename="gate.json"')
        self.assertEqual(hashlib.sha256(b).hexdigest(),meta["sha256"])
        self.assertEqual(self.post("download",{**dl,"name":"../inputs"})[0],422)
        fixed=self.ok("create",self.jars("corrected"));self.assertEqual(fixed["gate"]["status"],"pass")
        self.assertEqual(self.ok("activate",{"audit_id":a})["acks"][f["id"]],params["reason"])
        self.assertEqual(self.ok("ack",{**params,"revision":1,"reason":None})["gate"]["open"],24)
        (self.root/meta["path"]).write_bytes(b"{}")
        self.assertEqual(self.post("download",dl)[0],422)
