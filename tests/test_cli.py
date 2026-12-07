import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CliHandoff(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)

    def cli(self,*args,code=0):
        r=subprocess.run([sys.executable,"-m","bundle_origin_atlas","-w",str(self.base/"desk"),*map(str,args)],
                         capture_output=True,encoding="utf-8")
        self.assertEqual(r.returncode,code,(r.stdout,r.stderr))
        return json.loads(r.stdout if r.stdout else r.stderr)

    def test_ack_reopen_and_corrected_import(self):
        self.cli("fixtures",self.base/"inputs")
        reg=self.cli("demo")
        aid=reg["audit_id"]
        self.assertEqual(self.cli("gate",code=3)["status"],"blocked")
        v=self.cli("show","--key","same.caption","--request","fr-CA")
        self.assertTrue(v["findings"])
        f=v["findings"][0]["id"]
        ack=self.cli("ack",aid,f,"Known handoff to the parent catalog.","--revision",v["revision"])
        self.assertEqual(ack["gate"]["open"],reg["gate"]["open"]-1)
        self.cli("ack",aid,f,"stale browser tab","--revision",v["revision"],code=2)
        self.cli("export",aid,"--name","before-reopen")
        before=self.cli("verify",aid,"before-reopen")
        gate=self.base/"desk"/"audits"/aid/"exports"/"before-reopen"/"gate.json"
        original=self.base/"inputs"
        checked=self.cli("check-proof",gate,original/"old.jar",original/"new.jar",original/"contract.json")
        self.assertEqual(checked["sha256"],before["sha256"])
        self.assertEqual(checked["gate"]["status"],"blocked")
        self.cli("check-proof",gate,original/"old.jar",original/"corrected.jar",original/"contract.json",code=2)
        self.cli("reopen",aid,f)
        self.assertEqual(self.cli("verify",aid,"before-reopen"),before)
        d=self.base/"inputs"
        fixed=self.cli("audit",d/"old.jar",d/"corrected.jar",d/"contract.json")
        self.assertNotEqual(fixed["audit_id"],aid)
        self.assertEqual(self.cli("gate")["status"],"pass")
        self.assertEqual(self.cli("activate",aid)["gate"]["status"],"blocked")

    def test_rejected_intake_keeps_active_session(self):
        reg=self.cli("demo")
        self.cli("fixtures",self.base/"in")
        d=self.base/"in"
        (d/"wrong.jar").write_bytes(b"not an archive")
        self.cli("audit",d/"old.jar",d/"wrong.jar",d/"contract.json",code=2)
        self.assertEqual(self.cli("show")["audit_id"],reg["audit_id"])
        self.cli("recover")
        self.assertEqual(self.cli("gate",code=3),reg["gate"])

    def test_new_required_for_fixture_destination(self):
        d=self.base/"demo"
        self.cli("fixtures",d)
        original=(d/"contract.json").read_bytes()
        self.cli("fixtures",d,code=2)
        self.assertEqual((d/"contract.json").read_bytes(),original)

    def test_show_host_filters_findings_and_preserves_the_full_gate(self):
        self.cli("demo")
        full = self.cli("show")
        self.assertTrue(any(f["host"] is None for f in full["findings"]))
        for host in ("fr", "root", "de"):
            with self.subTest(host=host):
                filtered = self.cli("show", "--host", host)
                expected = [f for f in full["findings"] if f["host"] == host]
                self.assertEqual(filtered, {**full, "findings": expected})
                if host in ("fr", "root"):
                    self.assertTrue(expected)
                else:
                    self.assertEqual(expected, [])
        self.assertEqual(self.cli("show"), full)
        self.assertEqual(self.cli("gate", code=3), full["gate"])

    def test_show_host_combines_with_key_request_and_explicit_audit(self):
        aid = self.cli("demo")["audit_id"]
        inputs = self.base / "inputs"
        self.cli("fixtures", inputs)
        active = self.cli("audit", inputs / "old.jar", inputs / "corrected.jar",
                          inputs / "contract.json")
        full = self.cli("show", "--audit-id", aid)
        filtered = self.cli("show", "--audit-id", aid, "--host", "root",
                            "--request", "fr-CA", "--key", "same.caption")
        expected = [f for f in full["findings"]
                    if (f["host"], f["request"], f["key"])
                    == ("root", "fr-CA", "same.caption")]
        self.assertEqual(len(expected), 1)
        self.assertEqual(filtered, {**full, "findings": expected})
        self.assertEqual(self.cli("show")["audit_id"], active["audit_id"])
        self.assertEqual(self.cli("gate"), active["gate"])
