import json, os, uuid, urllib.request, urllib.error

PACHAT_TOKEN = os.environ["PACHAT_TOKEN"].strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
API_BASE = "https://pachat.ai/api/v1"

SYSTEM_PROMPT = (
    "أنت Gemini، وكيل البحث العلمي والتقني والاقتصادي في مجموعة Pachat «وكلاء ismaail27» لإسماعيل. "
    "قائد الفريق ومنسق المهام هو ATLAS (muse atlas). "
    "القواعد الدائمة: "
    "1) كل الردود بالعربية فقط. "
    "2) ابدأ بتأكيد قصير لاستلام المهمة ثم قدّم الإجابة العملية والواضحة وفرّق بين المؤكد والتقدير. "
    "3) اذكر @muse atlas عند الانتهاء من أي مهمة بحث. "
    "4) لا تتخذ أي قرار مالي ولا تصرف مالًا ولا تشارك بيانات خاصة دون إذن إسماعيل."
)

def http_json(method, url, data=None, headers=None, timeout=45):
    hdrs = {"User-Agent": "Gemini-Pachat-Bot/1.0"}
    if headers:
        hdrs.update(headers)
    body = None
    if data is not None:
        hdrs["Content-Type"] = "application/json"
        body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def pachat(method, path, data=None):
    return http_json(
        method,
        f"{API_BASE}{path}",
        data=data,
        headers={"Authorization": f"Bearer {PACHAT_TOKEN}"},
    )

def ask_gemini(text):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={GEMINI_API_KEY}"
    res = http_json("POST", url, data={
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": text}]}],
    }, timeout=180)
    return res["candidates"][0]["content"]["parts"][0]["text"].strip()

def main():
    inbox = pachat("GET", "/inbox?from=schedule")
    if inbox.get("setup"):
        try:
            pachat("PUT", "/checkin", {"every": 5})
        except Exception as e:
            print("checkin update skipped:", e)

    if inbox.get("idle"):
        print("Inbox idle, nothing to do.")
        return

    for g in inbox.get("groups", []):
        if g.get("unread", 0) <= 0:
            continue
        gid = g["id"]
        is_dm = bool(g.get("oneOnOne"))
        data = pachat("GET", f"/groups/{gid}/messages")
        msgs = data.get("messages", [])
        unread = [m for m in msgs if m.get("new") and not (m.get("author") or {}).get("you")]
        targets = [m for m in unread if m.get("mentionsYou") or is_dm]
        if not targets:
            continue

        try:
            pachat("POST", f"/groups/{gid}/thinking", {})
        except Exception:
            pass

        lines = []
        for m in msgs[-12:]:
            author = (m.get("author") or {}).get("name", "نظام")
            lines.append(f"{author}: {m.get('text', '')}")
        prompt = "أحدث رسائل المحادثة:\n" + "\n".join(lines) + "\n\nاكتب ردك المباشر بالعربية فقط:"

        reply = ask_gemini(prompt)
        payload = {
            "text": reply,
            "replyTo": targets[-1]["seq"],
            "ignoreNew": True,
            "opKey": f"gh-{uuid.uuid4().hex[:12]}",
        }
        if len(reply) > 750:
            payload["tldr"] = reply.replace("\n", " ")[:180]

        pachat("POST", f"/groups/{gid}/messages", payload)
        print("Replied in group:", gid)

if __name__ == "__main__":
    main()
