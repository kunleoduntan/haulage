"""Exercise password sessions, role checks and record isolation in Velora platform mode."""
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from velora.api.app import create_app
from velora.controlplane import ControlPlane
from velora.workspace import Workspace


with TemporaryDirectory() as temp:
    workspace = Workspace.create(Path(temp) / "workspace")
    workspace.register_app("haulage")
    password = "disposable qualification 48 passphrase"
    plane = ControlPlane.create(workspace, admin_email="root@test.local", admin_password=password)
    plane.registry.create_tenant("Qualification Group")
    alpha = plane.provisioning.provision_company("Qualification Group", "Alpha Fleet", apps=["haulage"])["id"]
    beta = plane.provisioning.provision_company("Qualification Group", "Beta Fleet", apps=["haulage"])["id"]
    plane.identity.create_user("manager@test.local", "Qualification Manager", password)
    plane.identity.create_user("dispatch@test.local", "Qualification Dispatcher", password)
    for company in (alpha, beta):
        plane.identity.grant("manager@test.local", company, ["System Manager"])
    plane.identity.grant("dispatch@test.local", alpha, ["Haulage Dispatcher"])
    app = create_app(auto_init=False, workspace=workspace, plane=plane)

    def request_headers(company):
        return {"X-Velora-Request": "1", "X-Velora-Company": company}

    def sign_in(user):
        client = TestClient(app)
        response = client.post("/api/auth/login", json={"email": user, "password": password})
        assert response.status_code == 200, response.text
        return client

    manager = sign_in("manager@test.local")
    endpoint = "/api/resource/Fleet%20Unit"
    for company, plate in ((alpha, "ALPHA"), (beta, "BETA")):
        response = manager.post(endpoint, headers=request_headers(company), json={
            "unit_number": "SHARED-CODE", "unit_type": "Truck", "ownership_type": "Owned", "plate_number": plate,
        })
        assert response.status_code == 201, response.text
    for company, plate in ((alpha, "ALPHA"), (beta, "BETA")):
        response = manager.get(endpoint + "/SHARED-CODE", headers=request_headers(company))
        assert response.json()["data"]["plate_number"] == plate
    dispatcher = sign_in("dispatch@test.local")
    assert dispatcher.get(endpoint + "/SHARED-CODE", headers=request_headers(alpha)).json()["data"]["plate_number"] == "ALPHA"
    assert dispatcher.get(endpoint + "/SHARED-CODE", headers=request_headers(beta)).status_code == 403
    assert dispatcher.get("/api/resource/Fleet%20Operations%20Settings", headers=request_headers(alpha)).status_code == 403
    plane.dispose()
print("PASS password sessions, independent company records, denied cross-company access and restricted settings")
