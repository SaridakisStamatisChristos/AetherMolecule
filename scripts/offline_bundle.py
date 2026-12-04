"""Build and hash a target-platform wheelhouse; verify a fresh no-index install."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import venv

def run(*args,env=None):
    subprocess.run([str(x) for x in args],check=True,env=env)

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/package").resolve()
    out.mkdir(parents=True,exist_ok=False)
    dist=out/"dist";wheelhouse=out/"wheelhouse";wheelhouse.mkdir()
    run(sys.executable,"-m","build","--sdist","--wheel","--outdir",dist)
    wheels=list(dist.glob("aethermolecule-*.whl"));assert len(wheels)==1
    run(sys.executable,"-m","pip","download","--only-binary=:all:","--dest",wheelhouse,
        "rdkit==2025.9.4","numpy==2.3.5","Pillow==12.3.0")
    shutil.copy2(wheels[0],wheelhouse/wheels[0].name)
    entries=[]
    for p in sorted([*dist.iterdir(),*wheelhouse.iterdir()]):
        assert p.is_file() and not p.is_symlink()
        entries.append({"path":p.relative_to(out).as_posix(),"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    manifest={"platform":platform.platform(),"python":platform.python_version(),"files":entries}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    for item in entries:
        p=out/item["path"]
        assert p.stat().st_size==item["bytes"] and hashlib.sha256(p.read_bytes()).hexdigest()==item["sha256"]
    envdir=out.parent/"offline-venv"
    venv.EnvBuilder(with_pip=True).create(envdir)
    bindir=envdir/("Scripts" if os.name=="nt" else "bin")
    py=bindir/("python.exe" if os.name=="nt" else "python")
    cli=bindir/("aethermolecule.exe" if os.name=="nt" else "aethermolecule")
    env=dict(os.environ,PIP_NO_INDEX="1",PIP_DISABLE_PIP_VERSION_CHECK="1")
    run(py,"-m","pip","install","--no-index","--find-links",wheelhouse,"aethermolecule==0.1.0",env=env)
    run(py,"-m","pip","check",env=env)
    run(cli,"doctor",env=env)
    lab=out.parent/"offline-lab"
    run(cli,"init",lab,env=env)
    run(cli,"import",lab,Path("examples/intro/teaching.csv").resolve(),env=env)
    run(cli,"verify",lab,env=env)
    (out/"install-result.json").write_text(json.dumps({"no_index":True,"fresh_venv":True,"doctor":True,"import":True,"verify":True,"network_namespace_denial":False},indent=2),encoding="utf-8")

if __name__=="__main__":main()
