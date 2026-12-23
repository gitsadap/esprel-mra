"""คำขอทุกหน้า: ตรวจผู้ใช้/CSRF/บังคับเปลี่ยนรหัส, ตัวแปรกลางของ template, ตัวกรอง"""
import re
import secrets
import time

from flask import flash, g, jsonify, redirect, request, session, url_for
from markupsafe import Markup, escape

import auth_ldap
import config
from core import APP_STATUS_TH, ROLE_TH, STATUS_ORDER, STATUS_TH, file_url, is_api, is_lead, is_staff
from db import get_db
from scoring import CHECKLIST, ELEMENTS, FOLLOWUP, FTYPES, ITEMS, SECTION_TITLES, level_of, thai_date


def register(app):
    @app.before_request
    def before():
        g.t0 = time.perf_counter()
        g.user = None
        if request.endpoint == "static":      # ไฟล์ CSS/JS/รูป ไม่ต้องใช้ฐานข้อมูล
            return None
        uid = session.get("uid")
        if uid:
            g.user = get_db().execute("SELECT * FROM users WHERE id=? AND active=1", (uid,)).fetchone()
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        if (g.user and g.user["must_change_pw"] and request.endpoint not in ("account", "logout", "static")
                and not request.path.startswith("/static")):
            if is_api():
                return jsonify(ok=False, error="กรุณาตั้งรหัสผ่านใหม่ก่อนใช้งาน"), 403
            return redirect(url_for("account"))
        if request.method == "POST" and not app.config.get("TESTING_NO_CSRF"):
            tok = request.headers.get("X-CSRF-Token") or request.form.get("_csrf")
            if not tok or tok != session.get("csrf"):
                if is_api():
                    return jsonify(ok=False, error="เซสชันหมดอายุ กรุณารีเฟรชหน้า"), 400
                flash("เซสชันหมดอายุ กรุณาลองใหม่อีกครั้ง", "error")
                if request.url_rule and "GET" in request.url_rule.methods:
                    return redirect(request.path)
                ref = request.referrer or ""
                return redirect(ref if ref.startswith(request.host_url) else url_for("home"))

    @app.after_request
    def timing(resp):
        """Server-Timing (ดูได้ใน DevTools → Network) + บันทึกคำขอที่ช้าลง log ของ Vercel"""
        t0 = g.get("t0")
        if t0 is None:
            return resp
        ms = (time.perf_counter() - t0) * 1000
        db = g.get("db")
        q, dbt = (db.stats[0], db.stats[1] * 1000) if db is not None else (0, 0.0)
        resp.headers["Server-Timing"] = f'app;dur={ms:.0f}, db;dur={dbt:.0f};desc="{q} queries"'
        # ส่วนหัวความปลอดภัยพื้นฐาน
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if config.ON_VERCEL:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        if g.get("user") and resp.mimetype == "text/html":
            resp.headers.setdefault("Cache-Control", "private, no-store")   # หน้าที่มีข้อมูลส่วนบุคคล ไม่ให้แคชร่วม
        if ms > config.SLOW_REQUEST_MS:
            print(f"[slow] {request.method} {request.path} {ms:.0f}ms db={dbt:.0f}ms queries={q}", flush=True)
        return resp

    @app.context_processor
    def inject():
        return dict(ELEMENTS=ELEMENTS, CHECKLIST=CHECKLIST, FTYPES=FTYPES, FOLLOWUP=FOLLOWUP,
                    STATUS_TH=STATUS_TH, STATUS_ORDER=STATUS_ORDER, APP_STATUS_TH=APP_STATUS_TH, ROLE_TH=ROLE_TH,
                    thai_date=thai_date, level_of=level_of, is_lead=is_lead, is_staff=is_staff,
                    ITEMS=ITEMS, SECTION_TITLES=SECTION_TITLES, csrf_token=session.get("csrf", ""),
                    file_url=file_url, ldap_enabled=auth_ldap.enabled(), demo_mode=config.SEED_DEMO_USERS)

    @app.template_filter("confirm_text")
    def confirm_text(v):
        """ข้อความผู้ใช้ใน data-confirm (กล่องยืนยันแสดงเป็น HTML) — escape สองชั้นกันแทรกสคริปต์"""
        return Markup(escape(str(escape("" if v is None else v))))

    @app.template_filter("short")
    def short_name(name):
        """ชื่อย่อสำหรับช่องแคบ: ตัดคำนำหน้า/ตำแหน่งทางวิชาการ เหลือชื่อแรก"""
        n = (name or "").strip()
        n = re.sub(r"^((ศ|รศ|ผศ|ดร|อ|นพ|พญ|ทพ|ภก|ภญ)\.)+\s*", "", n)
        n = re.sub(r"^(นางสาว|นาย|นาง)\s*", "", n)
        return n.split(" ")[0] if n else name
