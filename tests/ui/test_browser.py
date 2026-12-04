import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.error
from playwright.sync_api import sync_playwright,expect
from aethermolecule.store import Project

def test_local_browser(tmp_path):
    p=Project(tmp_path/"local lab α",create=True)
    other=Project(tmp_path/"second project",create=True)
    other.import_bytes(b"CC second-only\n[Na+].[Cl-] salt\n","smiles")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    process=subprocess.Popen([sys.executable,"-m","aethermolecule.cli","serve",str(p.root),"--port",str(port),"--add-project","second="+str(other.root)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        for i in range(100):
            try:
                with urllib.request.urlopen(url+"/api/v1/health",timeout=1) as r:
                    assert json.load(r)["local_only"];break
            except OSError:
                time.sleep(.1)
        else:raise AssertionError("Server did not start")
        for headers in ({"Host":"attacker.example"},{"Origin":"https://attacker.example"}):
            req=urllib.request.Request(url+"/api/v1/health",headers=headers)
            try:urllib.request.urlopen(req,timeout=2);raise AssertionError("Unexpected host/origin accepted")
            except urllib.error.HTTPError as e:assert e.code==403
        evidence=Path(os.environ.get("AMOL_UI_EVIDENCE","evidence/ui"));evidence.mkdir(parents=True,exist_ok=True)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--disable-webgl"])
            page=browser.new_page(viewport={"width":1366,"height":768},accept_downloads=True)
            external=[]
            def route(r):
                if r.request.url.startswith(url+"/"):r.continue_()
                else:external.append(r.request.url);r.abort()
            page.route("**/*",route)
            page.goto(url);expect(page.locator("#globalStatus")).to_have_text("Connected to loopback laboratory")
            page.locator("#file").set_input_files({"name":"mixed.csv","mimeType":"text/csv","buffer":b"smiles,name\nCCO,Ethanol\nO,Water\ninvalid,Bad\n"})
            page.get_by_role("button",name="Preview validation").click()
            expect(page.locator("#importPreview")).to_contain_text("2 valid, 1 invalid in 3 of 3 records",timeout=60000)
            assert p.list()==[]
            page.get_by_role("button",name="Import into collection").click()
            expect(page.locator("#importStatus")).to_have_text("Imported 2 valid, 1 invalid",timeout=60000)
            page.get_by_role("button",name="Ethanol",exact=True).click()
            expect(page.locator("#formula")).to_have_text("C2H6O",timeout=30000)
            page.locator("#editA").fill("2");page.locator("#editElement").select_option("N")
            page.get_by_role("button",name="Preview edit").click()
            expect(page.locator("#editStatus")).to_contain_text("Preview: CCN",timeout=30000)
            page.get_by_role("button",name="Commit revision").click()
            expect(page.locator("#formula")).to_have_text("C2H7N",timeout=30000)
            page.get_by_role("button",name="Undo",exact=True).click()
            expect(page.locator("#formula")).to_have_text("C2H6O",timeout=30000)
            page.locator("#newTag").fill("teaching");page.get_by_role("button",name="Add",exact=True).click()
            expect(page.locator("#provenance")).to_contain_text("teaching")
            page.get_by_role("button",name="Generate conformers").click()
            expect(page.locator("#viewerPanel")).to_be_visible(timeout=60000)
            expect(page.locator("#viewer svg")).to_be_visible()
            old=page.locator("#atom-0").get_attribute("cx")
            page.get_by_role("button",name="Rotate",exact=True).click()
            assert page.locator("#atom-0").get_attribute("cx")!=old
            page.get_by_role("button",name="Measure distance").click()
            expect(page.locator("#measurement")).to_contain_text("Å")
            page.locator("#graphicFormat").select_option("png")
            page.get_by_role("button",name="Render file").click()
            expect(page.locator("#graphics a")).to_be_visible(timeout=60000)
            with page.expect_download() as download:page.locator("#graphics a").click()
            download.value.save_as(evidence/"conformer.png")
            assert (evidence/"conformer.png").read_bytes().startswith(b"\x89PNG")
            page.screenshot(path=str(evidence/"laboratory.png"),full_page=True)
            page.get_by_role("button",name="Pin conformer").click()
            page.get_by_role("button",name="Align to pinned").click()
            expect(page.locator("#alignmentView svg")).to_be_visible(timeout=30000)
            expect(page.locator("#alignmentStatus")).to_contain_text("0.00000 Å")
            page.locator("#atom-1").focus();page.keyboard.press("Enter")
            expect(page.locator("#measureA")).to_have_value("1")
            # Deliberately hold an authentic old descriptor response, then deliver after a different selection.
            page.get_by_role("button",name="Water",exact=True).click()
            expect(page.locator("#formula")).to_have_text("H2O")
            held=[]
            def delay_descriptor(route):
                held.append(route)
            pattern="**/api/v1/records/*/descriptors?*"
            page.route(pattern,delay_descriptor)
            page.get_by_role("button",name="Ethanol",exact=True).click()
            page.wait_for_timeout(500)
            assert held
            page.get_by_role("button",name="Water",exact=True).click()
            page.wait_for_timeout(500)
            assert len(held)>=2
            held[-1].continue_()
            expect(page.locator("#formula")).to_have_text("H2O")
            held[0].continue_()
            page.wait_for_timeout(700)
            expect(page.locator("#formula")).to_have_text("H2O")
            page.unroute(pattern,delay_descriptor)
            page.get_by_role("button",name="Pin current molecule").click()
            page.get_by_role("button",name="Ethanol",exact=True).click()
            expect(page.locator("#formula")).to_have_text("C2H6O")
            page.get_by_role("button",name="Export pinned + current figure").click()
            expect(page.locator("#figureLinks a")).to_be_visible(timeout=60000)
            with page.expect_download() as download:page.locator("#figureLinks a").click()
            download.value.save_as(evidence/"comparison.svg")
            page.locator("#figureFormat").select_option("png")
            page.get_by_role("button",name="Export plot").click()
            expect(page.locator("#plotLinks a")).to_be_visible(timeout=60000)
            with page.expect_download() as download:page.locator("#plotLinks a").click()
            download.value.save_as(evidence/"histogram.png")
            assert (evidence/"histogram.png").read_bytes().startswith(bytes.fromhex("89504e470d0a1a0a"))
            for width,height in [(1024,768),(1920,1080)]:
                page.set_viewport_size({"width":width,"height":height})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.locator("#theme").focus()
                assert page.evaluate("document.activeElement.id")== "theme"
                page.screenshot(path=str(evidence/f"viewport-{width}.png"),full_page=True)
            page.set_viewport_size({"width":1366,"height":768})
            page.get_by_role("button",name="Run selected collection").click()
            expect(page.locator("#runStatus")).to_contain_text("FAILED · 2 succeeded / 1 failed / 0 pending",timeout=120000)
            page.get_by_role("button",name="Create report").click()
            expect(page.locator("#reports a")).to_be_visible(timeout=30000)
            with page.expect_download() as download:page.locator("#reports a").click()
            download.value.save_as(evidence/"report.md")
            assert "AetherMolecule experiment report" in (evidence/"report.md").read_text()
            page.locator("#reportFormat").select_option("pack")
            page.get_by_role("button",name="Create report").click()
            expect(page.locator("#reports a")).to_have_count(2,timeout=60000)
            with page.expect_download() as download:page.locator("#reports a").first.click()
            download.value.save_as(evidence/"experiment.zip")
            from aethermolecule.interchange import verify_pack
            assert verify_pack((evidence/"experiment.zip").read_bytes())["ok"]
            page.screenshot(path=str(evidence/"report-workflow.png"),full_page=True)
            # Run a larger real collection, cancel through the browser, then resume.
            page.locator("#collectionName").fill("Cancellation fixture")
            page.get_by_role("button",name="Create",exact=True).click()
            expect(page.locator("#collectionTitle")).to_have_text("Cancellation fixture")
            page.locator("#file").set_input_files({"name":"cancel.smi","mimeType":"text/plain","buffer":b"CCO ethanol\n"*24})
            page.get_by_role("button",name="Import into collection").click()
            expect(page.locator("#importStatus")).to_have_text("Imported 24 valid, 0 invalid",timeout=60000)
            page.locator("#runWorkers").select_option("2")
            page.get_by_role("button",name="Run selected collection").click()
            expect(page.locator("#runStatus")).to_contain_text("RUNNING",timeout=30000)
            page.get_by_role("button",name="Cancel",exact=True).click()
            expect(page.locator("#runStatus")).to_contain_text("CANCELLED",timeout=30000)
            page.get_by_role("button",name="Resume",exact=True).click()
            expect(page.locator("#runStatus")).to_contain_text("SUCCEEDED · 24 succeeded / 0 failed / 0 pending",timeout=120000)
            page.screenshot(path=str(evidence/"cancel-resume.png"),full_page=True)
            page.locator("#projectPicker").select_option("second")
            expect(page.get_by_role("button",name="second-only",exact=True)).to_be_visible(timeout=30000)
            expect(page.locator("#recordCount")).to_have_text("2 records")
            page.get_by_role("button",name="second-only",exact=True).click()
            expect(page.locator("#formula")).to_have_text("C2H6")
            page.get_by_role("button",name="salt",exact=True).click()
            expect(page.locator("#parentPanel")).to_be_visible()
            page.get_by_role("button",name="Preview fragment").click()
            expect(page.locator("#parentStatus")).to_contain_text("no neutralization")
            page.get_by_role("button",name="Commit fragment view").click()
            expect(page.locator("#parentPanel")).to_be_hidden()
            page.get_by_role("button",name="Undo",exact=True).click()
            expect(page.locator("#parentPanel")).to_be_visible()
            page.locator("#projectPicker").select_option("default")
            expect(page.get_by_role("button",name="Ethanol",exact=True)).to_be_visible(timeout=30000)
            assert not external
            browser.close()
        assert p.verify()["ok"]
    finally:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait()
