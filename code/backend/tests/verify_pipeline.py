import http.server
import io
import json
import threading
import time
import unittest
import urllib.request
import uuid
import zipfile

import openpyxl
import xlwt

from app.config import settings
from app.services import llm_service


def make_ilfa_xls(visit_no, visit_date, author, patient, comment, items):
    wb = xlwt.Workbook(encoding="utf-8")
    ws = wb.add_sheet("Лист1")
    ws.write(0, 0, "Сеть клиник «Ильфа»")
    ws.write(1, 0, f"Визит № {visit_no}")
    ws.write(2, 0, "Дата визита:")
    ws.write(2, 1, visit_date)
    ws.write(3, 0, "Автор:")
    ws.write(3, 1, author)
    ws.write(4, 0, "Пациент:")
    ws.write(4, 1, patient)
    ws.write(5, 0, "Комментарий:")
    ws.write(5, 1, comment)
    ws.write(7, 0, "Услуга")
    ws.write(7, 1, "Врач")
    ws.write(7, 2, "Кол-во")
    ws.write(7, 3, "Цена")
    ws.write(7, 4, "Сумма")
    r = 8
    total = 0
    for srv, doc, qty, price, s in items:
        ws.write(r, 0, srv)
        ws.write(r, 1, doc)
        ws.write(r, 2, qty)
        ws.write(r, 3, price)
        ws.write(r, 4, s)
        total += s
        r += 1
    ws.write(r + 1, 0, "Итого")
    ws.write(r + 1, 4, total)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# 1. Test 3-tier LLM fallback with local mock OpenAI-compatible API server
received_prompts = []


class MockLLMHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        received_prompts.append(body["messages"][1]["content"])
        resp_payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "do_not_disturb_until": None,
                                "needs_hygiene": False,
                                "unfinished_treatment": True,
                                "financial_balance": 2750,
                                "inferred_context": "Mock API Fallback: скан под коронки",
                                "should_create_offer": True,
                                "trigger_reason": "Коронки + остаток 2750",
                                "offer_text": "Приглашаем завершить этап коронок, остаток 2750 руб.",
                                "call_script": "Добрый день! Готовы к продолжению работы.",
                                "estimated_revenue": 25000,
                            }
                        )
                    }
                }
            ]
        }
        raw = json.dumps(resp_payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


server = http.server.HTTPServer(("127.0.0.1", 0), MockLLMHandler)
port = server.server_address[1]
t = threading.Thread(target=server.serve_forever, daemon=True)
t.start()

orig_prov = settings.FALLBACK_LLM_PROVIDER
orig_key = settings.FALLBACK_API_KEY
orig_url = settings.FALLBACK_API_URL
orig_model = settings.FALLBACK_MODEL
orig_timeout = settings.OLLAMA_TIMEOUT_SECONDS
try:
    settings.OLLAMA_TIMEOUT_SECONDS = 1.0
    settings.FALLBACK_LLM_PROVIDER = "openai_compatible"
    settings.FALLBACK_API_KEY = "test-fallback-key"
    settings.FALLBACK_API_URL = f"http://127.0.0.1:{port}/v1/chat/completions"
    settings.FALLBACK_MODEL = "gpt-4o-mini"

    st_fb = llm_service.get_llm_status()
    assert st_fb["active_provider"] == "api_fallback", st_fb

    res_fb = llm_service.analyze_visit_with_llm(
        anonymized_prompt="Контур 152-ФЗ: patient_id: abc123. Комментарий: ЖДЕМ РАБОТУ 2750",
        raw_comment="ЖДЕМ РАБОТУ 2750",
        ltv_total=10000,
        days_since_last_visit=10,
    )
    assert res_fb["llm_provider"].startswith("api-fallback:"), res_fb
    assert len(received_prompts) == 1 and "abc123" in received_prompts[0]
    print("1. LLM 3-tier fallback (Ollama -> API Fallback with PII-free prompt) OK")
finally:
    settings.FALLBACK_LLM_PROVIDER = orig_prov
    settings.FALLBACK_API_KEY = orig_key
    settings.FALLBACK_API_URL = orig_url
    settings.FALLBACK_MODEL = orig_model
    settings.OLLAMA_TIMEOUT_SECONDS = orig_timeout
    server.shutdown()

# 2. Test live HTTP pipeline: login, llm-status, ZIP with CP866 Cyrillic + __MACOSX + 202 polling + dedup
BASE = "http://localhost:8000/api/v1"


def api(path, method="GET", body=None, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


_, login = api("/auth/login", "POST", {"email": "director@ilfa.ru", "password": "ilfa2026"})
tok = login["access_token"]

st_sys, sys_llm = api("/system/llm-status", token=tok)
assert st_sys == 200 and sys_llm["active_provider"] in ("ollama", "api_fallback", "offline_rules"), sys_llm
print(f"2. GET /api/v1/system/llm-status -> {sys_llm['label']} ({sys_llm['model']}) OK")

# Build ZIP with CP866 Cyrillic filename + __MACOSX junk + 2 visits same patient + 1 empty DND visit
xls1 = make_ilfa_xls(
    "104927", "12.10.2026", "Админ Смирнова", "  Иванов   Пётр  Сергеевич ",
    "ЖДЕМ РАБОТУ, скан под коронки, списать остаток 2750",
    [("3D-сканирование челюсти", "Др. Громов А.С.", 1, 10000, 10000)],
)
xls2 = make_ilfa_xls(
    "105100", "18.11.2026", "Админ Ким", "иванов петр сергеевич",
    "",  # Empty comment -> Phase 2 must skip LLM!
    [("Фиксация коронки", "Др. Громов А.С.", 1, 24000, 24000)],
)
wb_empty = openpyxl.Workbook()
ws_e = wb_empty.active
ws_e.title = "Лист1"
ws_e["A1"] = "Визит № 99881 от 20.11.2026"
ws_e["A2"] = "Автор: Регистратор"
ws_e["A3"] = "Пациент: Орлова Мария Викторовна"
ws_e["A4"] = "Комментарий: Просил не беспокоить до июня, уехал в командировку"
ws_e.append(["Услуга", "Врач", "Кол-во", "Цена", "Сумма"])
ws_e.append(["Итого", "", "", "", 0])
buf_e = io.BytesIO()
wb_empty.save(buf_e)

zbuf = io.BytesIO()
with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    # CP866 Cyrillic entry (flag_bits without UTF-8 bit)
    zi1 = zipfile.ZipInfo("Визит_Иванов_104927.xls")
    zi1.flag_bits &= ~0x800
    zi1.filename = "Визит_Иванов_104927.xls".encode("cp866").decode("cp437")
    zf.writestr(zi1, xls1)

    zf.writestr("Папка/Визит_Иванов_105100.xls", xls2)
    zf.writestr("Визит_Орлова_пустой.xlsx", buf_e.getvalue())
    zf.writestr("__MACOSX/._Визит_Иванов_104927.xls", b"junk")
    zf.writestr("._hidden.xls", b"junk")
    zf.writestr("readme.txt", b"ignore me")

zip_bytes = zbuf.getvalue()
boundary = f"----Boundary{uuid.uuid4().hex}"
body = (
    f"--{boundary}\r\n"
    f'Content-Disposition: form-data; name="file"; filename="выгрузка_ильфа.zip"\r\n'
    f"Content-Type: application/zip\r\n\r\n"
).encode("utf-8") + zip_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

req_up = urllib.request.Request(
    f"{BASE}/ingest",
    data=body,
    headers={"Authorization": f"Bearer {tok}", "Content-Type": f"multipart/form-data; boundary={boundary}"},
    method="POST",
)
with urllib.request.urlopen(req_up, timeout=15) as r_up:
    assert r_up.status == 202, r_up.status
    job = json.loads(r_up.read().decode("utf-8"))

job_id = job["job_id"]
for _ in range(30):
    _, st_job = api(f"/ingest/status/{job_id}", token=tok)
    if st_job["status"] in ("completed", "failed"):
        break
    time.sleep(0.3)

assert st_job["status"] == "completed", st_job
assert st_job["files_total"] == 3 and st_job["files_unpacked"] == 3 and st_job["files_parsed"] == 3, st_job
assert st_job["visits_saved"] == 3 and st_job["ai_total"] == 2 and st_job["ai_completed"] == 2, st_job
assert st_job["created_offers"] == 1 and st_job["dnd_blocked"] == 1, st_job
print("3. Async 202 Accepted ZIP (CP866 Cyrillic + __MACOSX skip + 2-phase progress + 2/2 AI) OK")

_, pats = api("/patients", token=tok)
assert len(pats) == 2, f"Expected 2 deduplicated patients, got {len(pats)}: {pats}"
ivanov = next(p for p in pats if "Иванов" in p["full_name"])
orlova = next(p for p in pats if "Орлова" in p["full_name"])
assert ivanov["total_visits"] == 2 and ivanov["ltv_total"] == 34000.0 and ivanov["phone"] is None, ivanov
assert orlova["is_dnd_active"] is True, orlova
print("4. Patient dedup (2 visits merged into 1 profile, LTV=34000, phone=None, DND active) OK")

_, offers = api("/offers?status=Draft", token=tok)
assert len(offers) == 1
ap = offers[0]["anonymized_prompt"]
assert "Иванов" not in ap and "Пётр" not in ap and ivanov["patient_id"] in ap, ap
print("5. PII Guard 152-FZ verified in saved Draft offer OK")

# Repeat the identical archive before approving any offer.
with urllib.request.urlopen(req_up, timeout=15) as response:
    assert response.status == 202
    replay_id = json.load(response)["job_id"]
for _ in range(60):
    _, replay = api(f"/ingest/status/{replay_id}", token=tok)
    if replay["status"] in ("completed", "failed"):
        break
    time.sleep(0.5)
assert replay["status"] == "completed" and replay["files_duplicate"] == 3, replay
assert replay["visits_saved"] == 0, replay
_, drafts = api("/offers?status=Draft", token=tok)
assert [o["offer_id"] for o in drafts] == [offers[0]["offer_id"]]
print("6. Identical archive skipped without new visits or offers OK")

offer_id = drafts[0]["offer_id"]
for _ in range(2):
    _, approved = api(f"/offers/{offer_id}/approve", "POST", token=tok)
    assert approved["status"] == "Approved"
_, tasks = api("/call-center/tasks", token=tok)
assert len([t for t in tasks if t["offer_id"] == offer_id]) == 1
print("7. Repeated approval produces exactly one linked call task OK")

for path in ("/offers/export", "/call-center/export", "/analytics/export"):
    request = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(request, timeout=15) as response:
        workbook = openpyxl.load_workbook(io.BytesIO(response.read()), read_only=True)
    try:
        assert workbook.active.max_row >= 2, path
    finally:
        workbook.close()
print("8. Offer, call list and financial exports open as Excel workbooks OK")
