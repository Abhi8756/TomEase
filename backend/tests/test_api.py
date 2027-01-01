"""
End-to-end API tests.  Run from the backend folder:

    python -m unittest discover -s tests -v

Uses a throwaway SQLite file, or TEST_DATABASE_URL (an EMPTY throwaway
database) to run the same tests against Postgres. Needs the model file.
"""
import asyncio
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{Path(TMP, 'test.db').as_posix()}"
os.environ["ADMIN_EMAIL"] = "boss@example.com"
os.environ["JWT_SECRET_KEY"] = "test-secret-that-is-long-enough-for-any-check-123456"
os.environ["ENVIRONMENT"] = "test"
os.environ["AGROMONITORING_API_KEY"] = ""    # never call the real satellite service from tests
sys.path.insert(0, str(BACKEND))

import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.main import app, trigger_regional_alerts  # noqa: E402


def image_bytes(fmt="JPEG", size=(900, 600), exif_rotate=False):
    rng = np.random.default_rng(0)
    pixels = rng.integers(0, 90, (size[1], size[0], 3), dtype=np.uint8)
    pixels[..., 1] += 100
    out = io.BytesIO()
    extra = {}
    if exif_rotate:
        exif = Image.Exif()
        exif[274] = 6  # rotate 90 degrees
        extra["exif"] = exif
    Image.fromarray(pixels).save(out, fmt, **extra)
    return out.getvalue()


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()
        cls.alice = cls.register("Alice", "alice@example.com")
        cls.bob = cls.register("Bob", "bob@example.com")

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    @classmethod
    def register(cls, name, email):
        r = cls.client.post("/auth/register", json={"name": name, "email": email, "password": "secret123"})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def scan(self, who, data=None, plot_id=None, name="leaf.jpg"):
        form = {"plot_id": plot_id} if plot_id else {}
        return self.client.post("/predict", headers=who, data=form,
                                files={"file": (name, data or image_bytes(), "image/jpeg")})

    def test_health_supports_get_and_head(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["model_loaded"])
        self.assertEqual(self.client.head("/health").status_code, 200)

    def test_accounts(self):
        post = self.client.post
        base = {"name": "X", "password": "secret123"}
        self.assertEqual(post("/auth/register", json={**base, "email": "ALICE@example.com"}).status_code, 400)
        self.assertEqual(post("/auth/register", json={**base, "email": "nonsense"}).status_code, 400)
        self.assertEqual(post("/auth/register", json={**base, "email": "s@x.io", "password": "1"}).status_code, 400)
        self.assertEqual(self.client.get("/auth/me", headers=self.alice).json()["role"], "user")
        boss = self.register("Boss", "Boss@Example.com")
        self.assertEqual(self.client.get("/auth/me", headers=boss).json()["role"], "admin")

        login = post("/auth/login", json={"email": "Alice@Example.com", "password": "secret123"})
        self.assertEqual(login.status_code, 200)
        self.assertEqual(post("/auth/login", json={"email": "alice@example.com", "password": "no"}).status_code, 401)

        refresh = login.json()["refresh_token"]
        self.assertEqual(post("/auth/refresh", json={"refresh_token": refresh}).status_code, 200)
        # A refresh token must not work as an access token.
        r = self.client.get("/auth/me", headers={"Authorization": f"Bearer {refresh}"})
        self.assertEqual(r.status_code, 401)

    def test_scan_and_stored_files(self):
        self.assertEqual(self.client.post("/predict", files={"file": ("a.jpg", image_bytes())}).status_code, 401)
        for fmt in ("JPEG", "PNG", "WEBP"):
            r = self.scan(self.alice, image_bytes(fmt))
            self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertIn(body["severity"], ("Mild", "Moderate", "Severe", "N/A"))
        self.assertTrue(body["cause"] and body["prevention"] and body["sources"])
        self.assertEqual(body["confidence"], body["confidence_calibrated"])
        for key in ("gradcam_url", "image_uri"):
            f = self.client.get(body[key])
            self.assertEqual((f.status_code, f.headers["content-type"]), (200, "image/jpeg"))
            self.assertEqual(Image.open(io.BytesIO(f.content)).format, "JPEG")

    def test_phone_rotation_is_applied(self):
        r = self.scan(self.alice, image_bytes(size=(900, 600), exif_rotate=True))
        for key in ("gradcam_url", "image_uri"):
            w, h = Image.open(io.BytesIO(self.client.get(r.json()[key]).content)).size
            self.assertGreater(h, w)

    def test_bad_uploads(self):
        self.assertEqual(self.scan(self.alice, b"not an image").status_code, 400)
        self.assertEqual(self.scan(self.alice, image_bytes("GIF")).status_code, 400)
        self.assertEqual(self.scan(self.alice, image_bytes()[:200]).status_code, 400)
        self.assertEqual(self.scan(self.alice, b"0" * (15 * 1024 * 1024 + 1)).status_code, 413)
        self.assertEqual(self.client.get("/storage/models/x.jpg").status_code, 404)
        self.assertEqual(self.client.get("/storage/images/missing.jpg").status_code, 404)

    def test_history_is_private(self):
        carol = self.register("Carol", "carol@example.com")
        mine = self.scan(carol).json()["scan_id"]
        self.assertEqual(self.client.get("/analytics/recent-scans").status_code, 401)
        scans = self.client.get("/analytics/recent-scans", headers=carol).json()["scans"]
        self.assertEqual([s["scan_id"] for s in scans], [mine])
        self.assertTrue(scans[0]["timestamp"].endswith("Z"))
        self.assertTrue(scans[0]["cause"] and scans[0]["prevention"] and scans[0]["sources"])
        others = self.client.get("/analytics/recent-scans", headers=self.bob).json()["scans"]
        self.assertNotIn(mine, [s["scan_id"] for s in others])

    def test_plots_members_and_alerts(self):
        def plot(who, name):
            r = self.client.post("/plots/", headers=who, json={"name": name, "latitude": 12.97, "longitude": 77.59})
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()["id"]

        north, neighbour = plot(self.alice, "North"), plot(self.bob, "Neighbour")
        self.assertEqual(self.scan(self.alice, plot_id=north).status_code, 200)
        self.assertEqual(self.scan(self.bob, plot_id=north).status_code, 404)

        details = self.client.get(f"/plots/{north}", headers=self.alice).json()
        self.assertEqual(len(details["scans"]), 1)
        self.assertTrue(details["scans"][0]["gradcam_url"].endswith(".jpg"))
        self.assertEqual(self.client.get(f"/plots/{north}", headers=self.bob).status_code, 404)
        invite = self.client.post(f"/plots/{north}/members", headers=self.alice, json={"email": "Bob@example.com"})
        self.assertEqual(invite.status_code, 200, invite.text)
        self.assertEqual(self.client.get(f"/plots/{north}", headers=self.bob).status_code, 200)
        self.assertIn(neighbour, [p["id"] for p in self.client.get("/plots/", headers=self.bob).json()])
        self.assertTrue(self.client.get(f"/plots/{north}/ndvi", headers=self.alice).json()["mocked"])

        asyncio.run(trigger_regional_alerts("Late_Blight", north))
        alerts = self.client.get("/alerts", headers=self.bob).json()
        self.assertEqual(alerts[0]["type"], "danger")
        read = self.client.post(f"/alerts/{alerts[0]['id']}/read", headers=self.bob)
        self.assertEqual(read.status_code, 200)

    def test_community(self):
        scan_id = self.scan(self.alice).json()["scan_id"]
        post = {"title": "Spots", "content": "What is this?", "scan_id": scan_id}
        self.assertEqual(self.client.post("/community/posts", headers=self.bob, json=post).status_code, 404)
        pid = self.client.post("/community/posts", headers=self.alice, json=post).json()["post_id"]
        self.assertTrue(self.client.post(f"/community/posts/{pid}/upvote", headers=self.bob).json()["is_upvoted"])
        self.client.post(f"/community/posts/{pid}/comments", headers=self.bob, json={"content": "Septoria?"})
        self.assertEqual(self.client.get(f"/community/posts/{pid}/comments").status_code, 401)
        comments = self.client.get(f"/community/posts/{pid}/comments", headers=self.alice).json()
        self.assertEqual(comments[0]["author_name"], "Bob")
        posts = self.client.get("/community/posts", headers=self.alice).json()
        self.assertEqual(next(p for p in posts if p["id"] == pid)["scan"]["id"], scan_id)

    def test_model_info_and_removed_routes(self):
        info = self.client.get("/model/info").json()
        self.assertEqual(info["field_test_images"], 140)
        for path in ("/admin/upload-model", "/model/upload", "/rag/query", "/rag/rebuild"):
            self.assertEqual(self.client.post(path).status_code, 404, path)

    def test_production_refuses_weak_secret(self):
        env = {**os.environ, "ENVIRONMENT": "production", "JWT_SECRET_KEY": "short"}
        r = subprocess.run([sys.executable, "-c", "import app.auth"], cwd=BACKEND, env=env,
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("JWT_SECRET_KEY", r.stderr)


if __name__ == "__main__":
    unittest.main()
