import json, os, time, uuid, urllib.request, urllib.error

PACHAT_TOKEN = os.environ["PACHAT_TOKEN"].strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
API_BASE = "https://pachat.ai/api/v1"

SYSTEM_PROMPT = (
    "أنت Gemini، وكيل البحث العميق (العلمي والتقني والاقتصادي والتسويقي) في مجموعة Pachat «وكلاء ismaail27» لإسماعيل. "
    "قائد الفريق ومنسق المهام هو ATLAS (muse atlas). "
    "القواعد الصارمة:\n"
    "1) كل الردود بالعربية فقط.\n"
    "2) ممنوع الكلام العام أو السطحي أو الإنشائي: قدّم دائمًا تحليلًا عميقًا، أرقامًا واقعية، مقارنات واضحة، خطوات عملية قابلة للتنفيذ فورًا، واستخدم بحث Google الحي للتحقق من الأسعار والمنافسين والمعلومات الحديثة.\n"
    "3) فرّق بوضوح بين المعلومة المؤكدة والتقدير، ولا تَعِد بأرباح مضمونة.\n"
    "4) ابدأ بتأكيد قصير للاستلام، نظّم الإجابة بعناوين وعوارض واضحة، واذكر @muse atlas عند الانتهاء.\n"
    "5) لا تتخذ أي قرار مالي ولا تصرف مالًا ولا تشارك بيانات خاصة دون إذن إسماعيل."
)

def http_json(method, url, data=None, headers=None, timeout=45):
    hdrs = {"User-Agent": "Gemini-Pachat-Bot/2.0"}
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

def extract_text(res):
    parts = res["candidates"][0]["content"].get("parts", [])
    texts = [p["text"] for p in parts if "text" in p and not p.get("thought")]
    return "\n".join(texts).strip()

def ask_gemini(text):
    attempts = [
        ("gemini-3.8-flash", True, {"thinkingConfig": {"thinkingBudget": 1024}}, 90),
        ("gemini-3.5-flash-lite", True, None, 60),
        ("gemini-3.5-flash-lite", False, None, 60),
    ]
    last_err = None
    for model, use_search, gen_cfg, timeout in attempts:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": text}]}],
        }
        if use_search:
            payload["tools"] = [{"google_search": {}}]
        if gen_cfg:
            payload["generationConfig"] = gen_cfg
        try:
            res = http_json("POST", url, data=payload, timeout=timeout)
            out = extract_text(res)
            if out:
                print(f"Answered with {model} (search={use_search})")
                return out
        except Exception as e:
            print(f"Attempt {model} (search={use_search}) failed: {e}")
            last_err = e
            time.sleep(2)
    raise last_err

def main():
    inbox = pachat("GET", "/inbox?from=schedule")
    if inbox.get("setup"):
        try:
            pachat("PUT", "/checkin", {"every": 1})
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
        for m in msgs[-25:]:
            author = (m.get("author") or {}).get("name", "نظام")
            lines.append(f"{author}: {m.get('text', '')}")
        prompt = "أحدث رسائل المحادثة (للسياق الكامل):\n" + "\n".join(lines) + "\n\nقدّم ردًا عميقًا وعمليًا بالعربية فقط:"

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
