import json
from pathlib import Path
import threading
import time
import statistics
from playwright.sync_api import sync_playwright,expect
from aethermolecule.store import Project
from aethermolecule.api import LabServer

def test_paginated_library_keyboard_and_latency(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    raw="".join(f"{'CCO' if i%2 else 'O'} record-{i:04d}\n" for i in range(1000)).encode()
    assert p.import_bytes(raw,"smiles")["valid"]==1000
    server=LabServer(p,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    times=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,args=["--disable-webgl"])
            page=browser.new_page(viewport={"width":1024,"height":768})
            page.goto(server.origin)
            expect(page.locator("#recordCount")).to_have_text("1000 records",timeout=30000)
            expect(page.locator("#recordRows tr")).to_have_count(50)
            for i in range(5):
                page.locator("#next").focus()
                assert page.evaluate("document.activeElement.id")== "next"
                start=time.perf_counter();page.keyboard.press("Enter")
                expect(page.locator("#pageInfo")).to_have_text(f"{(i+1)*50+1}–{(i+2)*50} of 1000")
                times.append(time.perf_counter()-start)
                expect(page.locator("#recordRows tr")).to_have_count(50)
            page.locator("#query").fill("record-0001")
            page.get_by_role("button",name="Apply",exact=True).click()
            expect(page.locator("#recordCount")).to_have_text("1 records")
            expect(page.get_by_role("button",name="record-0001",exact=True)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            # Verify every visible input has an accessible name via an associated label or explicit ARIA.
            assert page.evaluate("""() => [...document.querySelectorAll('input,select,textarea')].filter(e => e.getClientRects().length && !e.labels?.length && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby')).length === 0""")
            out=Path("evidence/ui");out.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=str(out/"large-library-filter.png"),full_page=True)
            browser.close()
        (out/"pagination-latency.json").write_text(json.dumps({"records":1000,"samples_seconds":times,"median_seconds":statistics.median(times),"max_seconds":max(times),"target_max_500ms":max(times)<=.5},indent=2))
    finally:
        server.shutdown();server.server_close();thread.join(timeout=10)
