"""Accepted risk is not a repair: exercise evidence binding, isolated sessions and recovery."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from bundle_origin_atlas.fixtures import CONTRACT, contract_bytes, jar
from bundle_origin_atlas.store import Desk, StoreError, verify_proof


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)/"atlas desk"
        self.d=Desk(self.root)
        self.old,self.new,self.contract=jar("old"),jar("new"),contract_bytes()

    def code(self,expected,fn,*args,**kwargs):
        with self.assertRaises(StoreError) as cm: fn(*args,**kwargs)
        self.assertEqual(cm.exception.code,expected)

    def create(self):
        s=self.d.create(self.old,self.new,self.contract)
        self.a=s["audit_id"]
        self.f=next(f["id"] for f in s["findings"] if f["type"]=="origin_changed")
        return s

    def child(self,code):
        return subprocess.run([sys.executable,"-c",code,str(self.root)],capture_output=True,timeout=30)

    def test_gate_counts_reasons_revision_and_reopen(self):
        s=self.create()
        self.assertEqual(s["gate"],{"status":"blocked","total":24,"open":24,"acknowledged":0})
        self.assertEqual(s["report"]["counts"]["origin_only"],3)
        self.code("invalid_reason",self.d.ack,self.a,self.f,"  ")
        self.code("invalid_reason",self.d.ack,self.a,self.f,"x"*501)
        self.code("unknown_finding",self.d.ack,self.a,"other","sample")
        x=self.d.ack(self.a,self.f,"Intentional parent reuse",if_revision=0)
        self.assertEqual(x["gate"]["open"],23)
        self.assertEqual(x["gate"]["status"],"blocked")
        self.code("stale_revision",Desk(self.root).ack,self.a,self.f,None,if_revision=0)
        self.assertEqual(Desk(self.root).state()["acks"][self.f],"Intentional parent reuse")
        self.assertEqual(self.d.ack(self.a,self.f,"Intentional parent reuse")["revision"],1)
        self.assertEqual(self.d.ack(self.a,self.f,None)["gate"]["open"],24)

    def test_identical_inputs_reopen_but_changed_bytes_never_inherit_reasons(self):
        self.create()
        self.d.ack(self.a,self.f,"Parent wording is approved.")
        self.assertEqual(self.d.create(self.old,self.new,self.contract)["revision"],1)
        changed=self.d.create(self.old,self.new,self.contract+b" ")
        self.assertNotEqual(changed["audit_id"],self.a)
        self.assertEqual(changed["acks"],{})
        repaired=self.d.create(self.old,jar("corrected"),self.contract)
        self.assertEqual(repaired["gate"],{"status":"pass","total":0,"open":0,"acknowledged":0})
        self.assertEqual(len(repaired["sessions"]),3)
        self.assertEqual(self.d.activate(self.a)["revision"],1)
        self.assertEqual(Desk(self.root).state()["audit_id"],self.a)

    def test_already_missing_is_not_lost(self):
        c={**CONTRACT,"families":[{"base":CONTRACT["families"][0]["base"],"keys":["baseline.debt"]}]}
        s=self.d.create(self.old,self.old,c)
        self.assertEqual(s["report"]["counts"]["lost"],0)
        self.assertTrue(all(f["type"]=="missing" for f in s["findings"]))
        self.assertEqual(s["gate"]["open"],6)

    def test_immutable_blocked_and_accepted_exception_proofs(self):
        s=self.create()
        m=self.d.export(self.a,name="pending")
        b=self.d.file(self.a,"pending")
        self.assertEqual(hashlib.sha256(b).hexdigest(),m["sha256"])
        v=verify_proof(b,self.old,self.new,self.contract)
        self.assertEqual(v["gate"]["status"],"blocked")
        self.code("export_exists",self.d.export,self.a,name="PENDING")
        self.code("invalid_name",self.d.export,self.a,name="../outside")
        for f in s["findings"]:
            self.d.ack(self.a,f["id"],"Synthetic fixture exception; no repair implied.")
        p=self.d.export(self.a,name="reviewed")
        self.assertEqual(p["status"],"pass")
        full=verify_proof(self.d.file(self.a,"reviewed"),self.old,self.new,self.contract)
        self.assertEqual(full["gate"]["acknowledged"],24)
        self.assertEqual(full["gate"]["total"],24)
        self.assertEqual(self.d.file(self.a,"pending"),b)  # existing snapshot still blocked
        edited=json.loads(b);edited["gate"]["status"]="pass"
        self.code("proof_mismatch",verify_proof,json.dumps(edited).encode(),self.old,self.new,self.contract)
        self.code("proof_mismatch",verify_proof,b,self.old,self.new,self.contract+b" ")
        (self.root/m["path"]).write_bytes(b"{}")
        self.code("damaged_proof",self.d.file,self.a,"pending")

    def test_changed_input_fails_closed_for_all_old_actions(self):
        self.create();self.d.export(self.a,name="archived")
        active=self.d.create(self.old,jar("corrected"),self.contract)["audit_id"]
        (self.d.audits/self.a/"candidate.jar").write_bytes(self.old)
        for fn,args in [(self.d.state,(self.a,)),(self.d.ack,(self.a,self.f,"reason")),
                        (self.d.export,(self.a,)),(self.d.file,(self.a,"archived")),(self.d.activate,(self.a,))]:
            self.code("stale_inputs",fn,*args)
        self.assertEqual(self.d.state()["audit_id"],active)

    def test_death_before_reason_replacement_and_after_proof_publish(self):
        self.create()
        r=self.child("""
import os,sys
from bundle_origin_atlas.store import Desk
d=Desk(sys.argv[1]);s=d.state()
os.replace=lambda *a:os._exit(75)
d.ack(s['audit_id'],s['findings'][0]['id'],'not committed')
""")
        self.assertEqual(r.returncode,75,r.stderr)
        self.assertEqual(self.d.state()["acks"],{})
        self.assertEqual(len(self.d.recover()),1)
        r=self.child("""
import os,sys
import bundle_origin_atlas.store as store
d=store.Desk(sys.argv[1]);s=d.state()
old=store.sync
def stop(p):
    if p.name=='exports':os._exit(76)
    old(p)
store.sync=stop
d.export(s['audit_id'],name='interrupted')
""")
        self.assertEqual(r.returncode,76,r.stderr)
        self.assertEqual(json.loads(self.d.file(self.a,"interrupted"))["gate"]["status"],"blocked")
        self.assertEqual(len(self.d.recover()),1)
        self.assertEqual(self.d.recover(),[])
        self.code("export_exists",self.d.export,self.a,name="interrupted")

    def test_own_writer_lock_and_untracked_file(self):
        self.create()
        p=self.d.disk.stage/"keep-note"
        p.write_text("operator owned")
        with self.d.disk.writer():self.code("busy",Desk(self.root).recover)
        self.assertEqual(self.d.recover(),[])
        self.assertEqual(p.read_text(),"operator owned")

    def test_invalid_contract_is_never_published(self):
        self.code("invalid_json",self.d.create,self.old,self.new,b'{"families":[],"families":[]}')
        self.assertFalse(self.d.state()["initialized"])
        self.assertEqual(list(self.d.audits.iterdir()),[])
