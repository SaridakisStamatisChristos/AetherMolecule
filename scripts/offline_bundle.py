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
import zipfile
from email.parser import BytesParser
from email.policy import default

def run(*args,env=None):
    subprocess.run([str(x) for x in args],check=True,env=env)

def wheel_inventory(wheelhouse,out):
    out.mkdir(parents=True,exist_ok=True)
    notices=out/"notices";notices.mkdir()
    packages=[];locks=[]
    for wheel in sorted(wheelhouse.glob("*.whl")):
        sha=hashlib.sha256(wheel.read_bytes()).hexdigest()
        with zipfile.ZipFile(wheel) as z:
            names=z.namelist()
            metadata=[n for n in names if n.count("/")==1 and n.endswith(".dist-info/METADATA")]
            assert len(metadata)==1,(wheel.name,metadata)
            m=BytesParser(policy=default).parsebytes(z.read(metadata[0]))
            name,version=m["Name"],m["Version"]
            assert name and version
            license_paths=[]
            native=[]
            for n in names:
                if n.endswith("/"):continue
                basename=n.rsplit("/",1)[-1].lower()
                if "license" in basename or "licence" in basename or basename.startswith(("copying","copyright","notice")) or "/licenses/" in n.lower():
                    data=z.read(n)
                    # Preserve original path and full text; numbered local names prevent path traversal.
                    target=notices/(f"{len(packages):02d}-{len(license_paths):03d}-notice.txt")
                    target.write_bytes(data)
                    license_paths.append({"wheel_path":n,"path":target.relative_to(out).as_posix(),"sha256":hashlib.sha256(data).hexdigest()})
                if basename.endswith((".dll",".pyd",".dylib",".so")) or ".so." in basename:
                    native.append({"wheel_path":n,"bytes":z.getinfo(n).file_size})
            if name.lower()=="aethermolecule":
                assert m.get("License-Expression")=="MIT", "Project SPDX license missing or changed"
                prefix=metadata[0].rsplit("/",1)[0]+"/licenses/"
                for source in ("LICENSE","THIRD_PARTY_NOTICES.md"):
                    assert source in m.get_all("License-File",[]), (name,source,"metadata")
                    assert z.read(prefix+source)==Path(source).read_bytes(), (name,source,"license bytes")
            else:
                assert license_paths, "Missing third-party license files: "+name
            packages.append({"name":name,"version":version,"wheel":wheel.name,"sha256":sha,
                             "license_expression":m.get("License-Expression"),"license_metadata":m.get("License"),
                             "license_classifiers":[x for x in m.get_all("Classifier",[]) if x.startswith("License ::")],
                             "requires_dist":m.get_all("Requires-Dist",[]),"notices":license_paths,"native_files":native})
            locks.append(f"{name}=={version} --hash=sha256:{sha}")
    (out/"requirements.lock").write_text("\n".join(locks)+"\n",encoding="utf-8")
    (out/"wheel-license-inventory.json").write_text(json.dumps(packages,indent=2),encoding="utf-8")
    return packages

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/package").resolve()
    out.mkdir(parents=True,exist_ok=False)
    dist=out/"dist";wheelhouse=out/"wheelhouse";wheelhouse.mkdir()
    # The build environment is pinned and checked, with no isolated resolver.
    run(sys.executable,"-m","build","--no-isolation","--sdist","--wheel","--outdir",dist)
    wheels=list(dist.glob("aethermolecule-*.whl"));assert len(wheels)==1
    run(sys.executable,"-m","pip","download","--only-binary=:all:","--dest",wheelhouse,
        "rdkit==2025.9.4","numpy==2.3.5","Pillow==12.3.0")
    shutil.copy2(wheels[0],wheelhouse/wheels[0].name)
    wheel_inventory(wheelhouse,out)
    dev=out/"development";dev.mkdir();dev_wheels=dev/"wheelhouse";dev_wheels.mkdir()
    run(sys.executable,"-m","pip","download","--only-binary=:all:","--dest",dev_wheels,"-r","requirements/dev.in")
    wheel_inventory(dev_wheels,dev)
    commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    run("git","archive","--format=zip","--prefix=AetherMolecule/","--output",out/"source.zip",commit)
    entries=[]
    for p in sorted(x for x in out.rglob('*') if x.is_file()):
        assert p.is_file() and not p.is_symlink()
        entries.append({"path":p.relative_to(out).as_posix(),"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    manifest={"schema_version":1,"commit":commit,"platform":platform.platform(),"python":platform.python_version(),"files":entries}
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
    run(py,"-m","pip","install","--no-index","--find-links",wheelhouse,"--require-hashes","-r",out/"requirements.lock",env=env)
    run(py,"-m","pip","check",env=env)
    run(py,"-m","pip","install","--no-index","--find-links",dev_wheels,"--require-hashes","-r",dev/"requirements.lock",env=env)
    run(py,"-m","pip","check",env=env)
    run(py,"-m","build","--no-isolation","--wheel","--outdir",out.parent/"offline-rebuild",env=env)
    run(cli,"doctor",env=env)
    lab=out.parent/"offline-lab"
    run(cli,"init",lab,env=env)
    run(cli,"import",lab,Path("examples/intro/teaching.csv").resolve(),env=env)
    run(cli,"verify",lab,env=env)
    operator=out.parent/"operator venv α"
    if os.name=="nt":
        run("pwsh","-File","scripts/install.ps1","-Bundle",out,"-EnvDir",operator,env=env)
        opcli=operator/"Scripts/aethermolecule.exe"
    else:
        run("bash","scripts/install.sh",out,operator,env=env)
        opcli=operator/"bin/aethermolecule"
    op_lab=out.parent/"operator lab α"
    run(opcli,"init",op_lab,env=env)
    run(opcli,"import",op_lab,Path("examples/intro/teaching.csv").resolve(),env=env)
    run(opcli,"verify",op_lab,env=env)
    (out/"install-result.json").write_text(json.dumps({"no_index":True,"require_hashes":True,"fresh_venv":True,"dev_hash_locked":True,"offline_rebuild":True,"operator_installer":True,"doctor":True,"import":True,"verify":True,"network_namespace_denial":False},indent=2),encoding="utf-8")

if __name__=="__main__":main()
