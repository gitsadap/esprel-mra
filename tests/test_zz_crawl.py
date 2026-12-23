"""ไล่เปิดทุกหน้า/ทุก API ด้วยทุกบทบาท (หลังมีข้อมูลจากขั้นตอนทั้งระบบ) — ต้องไม่มีหน้าใดเกิดข้อผิดพลาด 500
และ key ของไฟล์ใน storage ต้องเป็นอักษรที่ Supabase รับได้"""
import re

import pytest
from conftest import login

SUPABASE_KEY = re.compile(r"^[A-Za-z0-9/._-]+$")


def _ids(d):
    one = lambda q: (d.execute(q).fetchone() or {"id": 1})["id"]  # noqa: E731
    return {
        "audit_id": one("SELECT id FROM audits ORDER BY id DESC LIMIT 1"),
        "att_id": one("SELECT id FROM attachments ORDER BY id DESC LIMIT 1"),
        "report_id": one("SELECT id FROM reports ORDER BY id DESC LIMIT 1"),
        "app_id": one("SELECT id FROM applications ORDER BY id DESC LIMIT 1"),
        "file_id": one("SELECT id FROM app_files ORDER BY id DESC LIMIT 1"),
        "aid": one("SELECT id FROM assessors ORDER BY id DESC LIMIT 1"),
    }


@pytest.mark.parametrize("who", [("admin", "admin1234"), ("lead", "lead1234"), ("auditor1", "audit1234"),
                                 ("labuser", "lab1234"), (None, None)])
def test_crawl_no_server_errors(app, who):
    import storage
    from db import DB
    d = DB()
    ids = _ids(d)
    keys = [r["path"] for t in ("attachments", "reports", "app_files") for r in d.execute(f"SELECT path FROM {t}").fetchall()]
    d.close()
    assert all(SUPABASE_KEY.match(k) for k in keys), [k for k in keys if not SUPABASE_KEY.match(k)]
    assert storage.safe_key("reports/3/ab_Report1_ห้องปฏิบัติการ วิจัย_TA308.docx") == "reports/3/ab_Report1_TA308.docx"

    c = login(app.test_client(), *who) if who[0] else app.test_client()
    bad = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint in ("static", "logout"):
            continue
        variants = [dict(ids, rnd=1, el=1, item_id="1-5", token="x")]
        if "rnd" in rule.arguments or "el" in rule.arguments:
            variants += [dict(ids, rnd=2, el=7, item_id="1-5", token="x"), dict(ids, rnd=3, el=0, item_id="9-99", token="x"),
                         dict(ids, rnd=1, el=8, item_id="x", token="x")]
        for v in variants:
            url = rule.rule
            for arg in rule.arguments:
                url = re.sub(rf"<(?:\w+:)?{arg}>", str(v[arg]), url)
            for m in sorted(rule.methods - {"HEAD", "OPTIONS"}):
                if m == "GET":
                    r = c.get(url)
                elif rule.rule.startswith("/api/"):
                    r = c.post(url, json={})
                else:
                    continue          # ฟอร์ม POST ทดสอบในไฟล์อื่นแล้ว (ไม่ส่งฟอร์มว่างที่อาจลบข้อมูล)
                if r.status_code >= 500:
                    bad.append((m, url, r.status_code))
    assert not bad, bad
