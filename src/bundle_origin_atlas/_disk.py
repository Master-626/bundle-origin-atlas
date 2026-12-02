"""Bounded, atomic transactions for a trusted local workspace."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import stat
from uuid import uuid4


class StoreError(ValueError):
    def __init__(self, code, message):
        self.code=code
        super().__init__(message)
    def to_dict(self):
        return {"code":self.code,"message":str(self)}


def fail(code,message):
    raise StoreError(code,message)


def plain(p,directory=False):
    try:
        s=p.lstat()
    except OSError:
        fail("missing_file","A required workspace file is missing or inaccessible.")
    if (stat.S_ISLNK(s.st_mode) or getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0)
            or not (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode))):
        fail("unsafe_path","The desk requires ordinary files and directories, not links or special files.")
    return p


def json_bytes(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(",",":"),allow_nan=False)+"\n").encode("ascii")


def obj(raw):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d: raise ValueError
            d[k]=v
        return d
    try:
        d=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if not isinstance(d,dict): raise ValueError
        return d
    except (ValueError,RecursionError,UnicodeError):
        fail("invalid_json","Expected a UTF-8 JSON object with unique keys.")


def read(p,max_bytes):
    plain(p)
    with p.open("rb") as f: raw=f.read(max_bytes+1)
    if len(raw)>max_bytes: fail("file_limit","Workspace file exceeds the supported size.")
    return raw


def put(p,data):
    with p.open("xb") as out:
        out.write(data);out.flush();os.fsync(out.fileno())


def sync(p):
    if os.name!="nt":
        fd=os.open(p,os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)


class Transactions:
    def __init__(self,root):
        self.root=Path(root).absolute()
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        plain(self.root,True)
        self.stage=self.root/".atlas-staging"
        self.stage.mkdir(mode=0o700,exist_ok=True)
        plain(self.stage,True)
        self.lock=self.root/".atlas-writer"

    @contextmanager
    def writer(self):
        plain(self.root,True);plain(self.stage,True)
        if os.path.lexists(self.lock): plain(self.lock)
        with self.lock.open("a+b") as f:
            if not f.seek(0,os.SEEK_END):
                f.write(b"1");f.flush()
            f.seek(0)
            try:
                if os.name=="nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:
                fail("busy","Another process is writing. Retry after it finishes.")
            try: yield
            finally:
                if os.name=="nt":
                    f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
                else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)

    def _clean(self):
        removed=[]
        for p in self.stage.iterdir():
            if re.fullmatch("txn-[0-9a-f]{32}",p.name):
                plain(p,True);shutil.rmtree(p);removed.append(p.name)
        return removed

    def recover(self):
        with self.writer(): return self._clean()

    @contextmanager
    def transaction(self):
        with self.writer():
            self._clean()
            p=self.stage/("txn-"+uuid4().hex)
            p.mkdir(mode=0o700)
            try: yield p
            finally:
                if p.exists(): shutil.rmtree(p,ignore_errors=True)
