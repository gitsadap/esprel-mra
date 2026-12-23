"""ที่เก็บไฟล์ (รูปหลักฐาน, รายงาน, QR): Supabase Storage (bucket แบบ private) หรือโฟลเดอร์ในเครื่องตอนพัฒนา
ทุกไฟล์ดาวน์โหลดผ่านแอปซึ่งตรวจสิทธิ์ก่อนเสมอ"""
import os
import re

import config

USE_SUPABASE = bool(config.SUPABASE_URL and config.SUPABASE_SERVICE_KEY)
LOCAL_DIR = os.path.join(config.INSTANCE, "files")


def _headers(extra=None):
    key = config.SUPABASE_SERVICE_KEY
    # คีย์แบบใหม่ (sb_secret_...) ไม่ใช่ JWT → ส่งเฉพาะ apikey (gateway แปลงเป็นสิทธิ์ service_role ให้)
    # คีย์แบบเดิม (service_role JWT) → ส่งทั้ง apikey และ Authorization
    h = {"apikey": key} if key.startswith("sb_") else {"Authorization": f"Bearer {key}", "apikey": key}
    if extra:
        h.update(extra)
    return h


def _safe(path):
    path = path.replace("\\", "/").lstrip("/")
    if ".." in path.split("/"):
        raise ValueError("invalid path")
    return path


def safe_key(path):
    """ชื่อไฟล์ที่ Supabase Storage รับได้: อักษรอังกฤษ/ตัวเลข และ / . _ - เท่านั้น
    (อักษรไทยหรืออักขระอื่นทำให้ Supabase ตอบ 400 InvalidKey) — ชื่อที่แสดงให้ผู้ใช้เก็บแยกในฐานข้อมูล"""
    path = _safe(path)
    parts = []
    for p in path.split("/"):
        p = re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9._-]+", "_", p)).strip("._") or "file"
        parts.append(p[:120])
    return "/".join(parts)


def save(path, data, content_type="application/octet-stream"):
    """บันทึกไฟล์ คืน key ที่ใช้จริง (ต้องเก็บค่าที่คืนนี้ไว้ในฐานข้อมูล)"""
    path = safe_key(path)
    if USE_SUPABASE:
        import requests
        url = f"{config.SUPABASE_URL}/storage/v1/object/{config.STORAGE_BUCKET}/{path}"
        r = requests.post(url, data=data, headers=_headers({"Content-Type": content_type, "x-upsert": "true"}),
                          timeout=30)
        if r.status_code >= 300:
            raise RuntimeError(f"อัปโหลดไฟล์ไม่สำเร็จ ({r.status_code}): {r.text[:200]}")
        return path
    full = os.path.join(LOCAL_DIR, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(data)
    return path


def load(path):
    path = _safe(path)
    if USE_SUPABASE:
        import requests
        url = f"{config.SUPABASE_URL}/storage/v1/object/{config.STORAGE_BUCKET}/{path}"
        r = requests.get(url, headers=_headers(), timeout=30)
        if r.status_code >= 300:
            raise FileNotFoundError(path)
        return r.content
    with open(os.path.join(LOCAL_DIR, path), "rb") as f:
        return f.read()


def signed_url(path, expires=3600):
    """URL ชั่วคราวสำหรับแสดงรูป (เฉพาะ Supabase) — คืน None เมื่อเก็บไฟล์ในเครื่อง"""
    if not USE_SUPABASE:
        return None
    import requests
    path = _safe(path)
    url = f"{config.SUPABASE_URL}/storage/v1/object/sign/{config.STORAGE_BUCKET}/{path}"
    r = requests.post(url, json={"expiresIn": expires}, headers=_headers(), timeout=15)
    if r.status_code >= 300:
        return None
    return f"{config.SUPABASE_URL}/storage/v1{r.json().get('signedURL')}"


def delete(path):
    path = _safe(path)
    if USE_SUPABASE:
        import requests
        url = f"{config.SUPABASE_URL}/storage/v1/object/{config.STORAGE_BUCKET}"
        requests.delete(url, json={"prefixes": [path]}, headers=_headers(), timeout=15)
        return
    try:
        os.remove(os.path.join(LOCAL_DIR, path))
    except OSError:
        pass
