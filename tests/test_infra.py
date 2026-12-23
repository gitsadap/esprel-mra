"""โครงสร้างพื้นฐาน: Supabase Storage (จำลอง), การใช้การเชื่อมต่อฐานข้อมูลซ้ำ, Server-Timing, เวลาไทย"""
import os
import time

import pytest
from conftest import login


class FakeResp:
    def __init__(self, status=200, js=None, content=b""):
        self.status_code, self._js, self.content, self.text = status, js or {}, content, ""

    def json(self):
        return self._js


class FakeSupabase:
    """จำลอง Supabase Storage: ปฏิเสธ key ที่ไม่ใช่อักษรอังกฤษ (เหมือนของจริง) และนับจำนวนคำขอ"""
    def __init__(self):
        self.calls, self.files = [], {}

    def _key(self, url):
        return url.split("/esprel/", 1)[1]

    def post(self, url, data=None, json=None, headers=None, timeout=None):
        self.calls.append(("post", url))
        if "/object/sign/" in url:
            return FakeResp(200, {"signedURL": f"/object/sign/esprel/{self._key(url)}?token=t{len(self.calls)}"})
        key = self._key(url)
        if not all(c.isascii() and (c.isalnum() or c in "/._-") for c in key):
            return FakeResp(400, {"error": "InvalidKey"})
        self.files[key] = data
        return FakeResp(200)

    def get(self, url, headers=None, timeout=None):
        self.calls.append(("get", url))
        key = self._key(url)
        return FakeResp(200, content=self.files[key]) if key in self.files else FakeResp(404)

    def delete(self, url, json=None, headers=None, timeout=None):
        self.calls.append(("delete", url))
        for p in json["prefixes"]:
            self.files.pop(p, None)
        return FakeResp(200)


def test_supabase_storage_keys_and_signed_url_cache(monkeypatch):
    import config
    import storage
    fake = FakeSupabase()
    monkeypatch.setattr(storage, "USE_SUPABASE", True)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_KEY", "sb_secret_test")
    monkeypatch.setattr(config, "STORAGE_BUCKET", "esprel")
    monkeypatch.setattr(storage, "_session", fake)
    storage._signed.clear()
    key = storage.save("reports/3/ab_Report1_ห้องปฏิบัติการวิจัย_TA308.docx", b"doc")
    assert key == "reports/3/ab_Report1_TA308.docx" and fake.files[key] == b"doc"
    assert storage.load(key) == b"doc"
    u1 = storage.signed_url(key)
    n = len(fake.calls)
    assert storage.signed_url(key) == u1 and len(fake.calls) == n          # ใช้ URL เดิมซ้ำ ไม่เรียก Supabase
    storage.delete(key)
    assert key not in fake.files and key not in storage._signed
    with pytest.raises(FileNotFoundError):
        storage.load(key)


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="ทดสอบเฉพาะ Postgres")
def test_pg_connection_reused_and_recovers(app):
    import db as dbm
    c = login(app.test_client(), "admin", "admin1234")
    assert c.get("/healthz").status_code == 200
    con = dbm._tls.con
    assert c.get("/healthz").status_code == 200 and dbm._tls.con is con          # ใช้การเชื่อมต่อเดิม
    killer = dbm.DB()
    killer.execute("SELECT pg_terminate_backend(?)", (con.info.backend_pid,))
    killer.commit()
    killer.close()
    time.sleep(0.2)
    assert c.get("/healthz").status_code == 200                                  # ต่อใหม่ให้อัตโนมัติ
    assert dbm._tls.con is not con


def test_server_timing_and_thai_time(app):
    import datetime
    c = login(app.test_client(), "admin", "admin1234")
    r = c.get("/")
    assert "db;dur=" in r.headers["Server-Timing"] and "queries" in r.headers["Server-Timing"]
    utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    assert abs((datetime.datetime.now() - utc).total_seconds() - 7 * 3600) < 120
