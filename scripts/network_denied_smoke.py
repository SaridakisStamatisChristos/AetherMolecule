"""Run under an OS network namespace with only loopback available."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

def main():
    if sys.platform.startswith("linux"):
        interfaces={name for _,name in socket.if_nameindex()}
        assert interfaces=={"lo"}, f"Unexpected interfaces in current namespace: {interfaces}"
        target="192.0.2.1";mode="loopback-only-network-namespace"
    elif os.name=="nt":
        target=os.environ["AMOL_DENIAL_TARGET"]
        interfaces=set();mode="windows-program-firewall"
        assert not target.startswith("127.")
    else:raise RuntimeError("Unsupported network isolation platform")
    # On Windows the wrapper establishes that this exact endpoint was reachable before applying rules.
    try:
        socket.create_connection((target,443),timeout=3).close()
    except OSError as exc:denial=type(exc).__name__
    else:raise AssertionError("Unexpected external route")
    with tempfile.TemporaryDirectory(prefix="amol offline α ") as d:
        path=Path(d)/"lab"
        cli=[sys.executable,"-m","aethermolecule.cli"]
        for args in (["doctor"],["init",str(path)],["import",str(path),"examples/intro/teaching.csv"],["verify",str(path)]):
            subprocess.run(cli+args,check=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        proc=subprocess.Popen(cli+["serve",str(path),"--port",str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            url=f"http://127.0.0.1:{port}"
            for _ in range(100):
                try:
                    with urllib.request.urlopen(url+"/api/v1/health",timeout=1) as r:assert json.load(r)["local_only"]
                    break
                except OSError:time.sleep(.1)
            else:raise AssertionError("Local app did not launch")
            with urllib.request.urlopen(url,timeout=5) as r:assert b"AetherMolecule" in r.read()
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True,args=["--disable-webgl"])
                page=browser.new_page(viewport={"width":1024,"height":768})
                external=[]
                def route(r):
                    if r.request.url.startswith(url+"/"):r.continue_()
                    else:external.append(r.request.url);r.abort()
                page.route("**/*",route)
                page.goto(url)
                from playwright.sync_api import expect
                expect(page.locator("#globalStatus")).to_have_text("Connected to loopback laboratory")
                expect(page.locator("#recordCount")).to_have_text("8 records")
                assert not external
                browser.close()
        finally:
            proc.terminate();proc.wait(timeout=15)
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/network-denied.json")
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps({"mode":mode,"network_interfaces":sorted(interfaces),"target":target,"external_connection_denied":denial,"installed_cli":True,"browser":True},indent=2),encoding="utf-8")

if __name__=="__main__":main()
