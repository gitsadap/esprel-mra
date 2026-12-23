"""ความเห็นผู้ใช้: ข้อ 2 คะแนนไม่มีปุ่ม 1 · สรุป/ข้อเสนอแนะรายองค์ประกอบลงรายงาน"""
import io
import re

from conftest import login


def _audit(lead, name):
    r = lead.post("/audit/new", data={"lab_name": name, "r1_date": "2026-12-01"})
    return int(re.search(r"/audit/(\d+)", r.headers["Location"]).group(1))


def test_two_point_items_full_or_zero(app):
    from scoring import ITEMS
    lead = login(app.test_client(), "lead", "lead1234")
    aid = _audit(lead, "ห้องทดสอบปุ่มคะแนน")
    two = next(i for i, it in ITEMS.items() if it["max"] == 2 and it["element"] == 1)
    page = lead.get(f"/audit/{aid}/round/1/element/1").get_data(as_text=True)
    block = page[page.index(f'id="i-{two}"'):]
    block = block[:block.index('class="sbtn na')]
    assert 'data-v="0"' in block and 'data-v="2"' in block and 'data-v="1"' not in block
    url = f"/api/audit/{aid}/round/1/item/{two}"
    assert lead.post(url, json={"score": "1"}).status_code == 400
    for v in ("0", "2", "NA"):
        assert lead.post(url, json={"score": v}).status_code == 200


def test_summary_and_findings_in_report(app):
    from docx import Document

    from core import load_audit
    from db import DB
    from reports import build_docx, build_report_data
    lead = login(app.test_client(), "lead", "lead1234")
    aid = _audit(lead, "ห้องทดสอบข้อเสนอแนะ")
    lead.post(f"/api/audit/{aid}/round/1/element/2/summary", json={"summary": "ควรจัดทำทะเบียนสารเคมีให้เป็นปัจจุบัน"})
    lead.post(f"/api/audit/{aid}/round/1/item/1-5", json={"score": "0", "ftype": "NC"})          # NC ไม่มีรายละเอียด
    lead.post(f"/api/audit/{aid}/round/1/item/1-6", json={"comment": "ติดป้ายเพิ่ม"})          # ข้อความไม่มีประเภท
    with app.test_request_context():
        from flask import g
        g.user = None
        a = load_audit(aid)
        d = build_report_data(a, 1)
        e1, e2 = d["elements"][0], d["elements"][1]
        assert e2["summary"] == "ควรจัดทำทะเบียนสารเคมีให้เป็นปัจจุบัน"
        f = {x["id"]: x for x in e1["findings"]}
        assert f["1-5"]["ftype"] == "NC" and f["1-5"]["comment"]               # ใช้ชื่อข้อแทนเมื่อไม่ได้เขียน
        assert f["1-6"]["ftype"] == "SUG" and f["1-6"]["comment"] == "ติดป้ายเพิ่ม"
        _, data = build_docx(a, 1)
    text = "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
    assert "ควรจัดทำทะเบียนสารเคมีให้เป็นปัจจุบัน" in text
    html = lead.get(f"/audit/{aid}/round/1/report/view").get_data(as_text=True)
    assert "ควรจัดทำทะเบียนสารเคมีให้เป็นปัจจุบัน" in html
    DB().close()
