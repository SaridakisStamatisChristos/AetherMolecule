import io
import json
import time
import zipfile
import pytest
from aethermolecule.api import Jobs
from aethermolecule.store import Project
from aethermolecule.render import frame_bundle,scene_from_set,publish
from aethermolecule.domain import DomainError

def test_real_frame_timeline_and_progress(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    rec=p.import_bytes(b"CCO ethanol","smiles")["records"][0]
    c=p.conformer_set(rec["id"],rec["revision"],count=1)
    scene=scene_from_set(c);events=[]
    raw,meta=frame_bundle(scene,width=320,height=240,fps=4,seconds=1,timeline="label_reveal",progress=lambda *x:events.append(x))
    assert events==[(i,4,"frames") for i in range(1,5)]
    assert [f["labels_visible"] for f in meta["frames"]]==[False,False,True,True]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.read("frame-0000.png")==z.read("frame-0001.png")
        assert z.read("frame-0001.png")!=z.read("frame-0002.png")
    jobs=Jobs()
    try:
        # Cancel during actual frame creation, synchronizing on first observed progress.
        import threading
        first=threading.Event();proceed=threading.Event()
        def render(cancel,progress):
            def step(done,total,phase):
                progress(done,total,phase)
                if done==1:
                    first.set()
                    assert proceed.wait(10)
            return publish(p,rec["id"],rec["revision"],"frames",set_id=c["set_id"],width=320,height=240,fps=4,seconds=1,cancel=cancel,progress=step)
        jid=jobs.submit(render,cancellable=True)["job_id"]
        assert first.wait(10)
        assert jobs.get(jid)["progress"]["done"]==1
        jobs.cancel(jid);proceed.set()
        deadline=time.monotonic()+10
        while jobs.get(jid)["state"] in {"PENDING","RUNNING"} and time.monotonic()<deadline:time.sleep(.02)
        assert jobs.get(jid)["state"]=="CANCELLED"
        from contextlib import closing
        with closing(p.connect()) as conn:assert conn.execute("SELECT count(*) FROM render_artifacts").fetchone()[0]==0
    finally:
        if "proceed" in locals():proceed.set()
        jobs.close()
