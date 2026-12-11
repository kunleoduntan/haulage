"""Desk API and optional Chromium acceptance using isolated developer authentication."""
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import quote
import zipfile

from fastapi.testclient import TestClient
import velora
from velora.api.app import create_app
from haulage.setup_presets import install


def headers(role):
    return {"X-Velora-User": "qualification@test.local", "X-Velora-Roles": role}


with TemporaryDirectory() as temp:
    db_url = os.environ.get("HAULAGE_TEST_DB_URL") or "sqlite:///" + str(Path(temp) / "http.db")
    velora.init(velora.configure(db_url=db_url, apps=["haulage"], developer_mode=True))
    velora.migrate()
    install()
    unit = velora.new_doc("Fleet Unit", unit_number="BROWSER-01", unit_type="Truck",
                          plate_number="BROWSER", ownership_type="Owned").insert()
    data = dict(fleet_unit=unit.name, opening_odometer=10, closing_odometer=30,
                actual_departure="2026-11-03 09:00:00", planned_arrival="2026-11-03 10:00:00",
                actual_arrival="2026-11-03 10:15:00")
    trip = velora.new_doc("Dispatch Trip", **data).insert()
    trip.submit()
    cancelled = velora.new_doc("Dispatch Trip", **data).insert()
    cancelled.submit()
    cancelled.cancel()
    app = create_app(auto_init=False)
    client = TestClient(app)
    manager = headers("System Manager")
    dispatcher = headers("Haulage Dispatcher")
    executive = headers("Haulage Executive Viewer")
    trip_path = f"/api/resource/Dispatch%20Trip/{quote(trip.name)}"
    print_path = f"/api/print/haulage-dispatch-sheet/Dispatch%20Trip/{quote(trip.name)}"
    assert client.get(trip_path).status_code == 401
    assert client.get(trip_path, headers=dispatcher).json()["data"]["distance_km"] == 20
    assert client.get("/api/resource/Fleet%20Operations%20Settings", headers=dispatcher).status_code == 403
    assert client.get(print_path, headers=headers("Haulage Telematics Officer")).status_code == 403
    printed = client.get(print_path, headers=manager)
    assert printed.status_code == 200 and "Dispatch Sheet" in printed.text
    assert "script-src 'nonce-" in printed.headers["Content-Security-Policy"]
    pdf = client.get(print_path + "/pdf", headers=manager)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    filters = {"from_date": "2026-11-03", "to_date": "2026-11-03"}
    report_path = "/api/report/Dispatch%20Performance"
    report = client.post(report_path + "/run", headers=executive, json={"filters": filters})
    assert len(report.json()["data"]["rows"]) == 1
    download = client.post(report_path + "/export", headers=executive, json={"filters": filters})
    assert zipfile.is_zipfile(BytesIO(download.content))
    hubs = client.get("/api/app-hubs", headers=manager).json()["data"]
    haulage = next(hub for hub in hubs if hub["app"] == "haulage")
    metric = next(item for item in haulage["overview"] if item["id"] == "haulage-trips")
    assert metric["submitted_only"]
    count = client.get("/api/count/Dispatch%20Trip", headers=manager,
                       params={"filters": json.dumps([["docstatus", "=", 1]])})
    assert count.json()["data"] == 1
    print("PASS HTTP permissions, report and Excel, PDF response, and submitted-only dashboard contract")

    if executable := os.environ.get("HAULAGE_TEST_CHROMIUM"):
        import time
        import uvicorn
        from playwright.sync_api import sync_playwright

        port = 55440
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
        thread = Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            origin = f"http://127.0.0.1:{port}"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=executable, args=["--no-sandbox", "--single-process", "--disable-dev-shm-usage", "--disable-gpu", "--disable-software-rasterizer"]
                )
                context = browser.new_context()
                context.add_init_script(
                    'localStorage.setItem("velora.session", JSON.stringify({user:"qualification@test.local", roles:"System Manager"}));'
                )
                page = context.new_page()
                page.goto(origin + "/#/hub/ext-haulage-haulage")
                card = page.locator("article").filter(has=page.get_by_role("heading", name="Submitted trips"))
                card.locator("strong").filter(has_text="1").wait_for()
                page.goto(origin + f"/#/app/Dispatch%20Trip/{quote(trip.name)}")
                page.get_by_role("button", name="Print", exact=True).click()
                page.get_by_text("Dispatch Sheet", exact=True).wait_for()
                context.set_extra_http_headers(manager)
                page.goto(origin + print_path)
                page.get_by_role("heading", name="Dispatch Sheet").wait_for()
                assert page.pdf(format="A4").startswith(b"%PDF-")
                browser.close()
            print("PASS Chromium Desk hub, trip Print picker, styled preview and browser PDF")
        finally:
            server.should_exit = True
            thread.join(timeout=5)
