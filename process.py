#!/usr/bin/env python3
"""GameTalk Social Queue worker. Runs inside GitHub Actions.

Events (sent by Make through repository_dispatch):
  make-card    : build a card + caption from a Telegram photo and a short description
  skip-card    : mark a queued item as skipped
  mark-posted  : mark an item as posted (Make calls this right after it publishes)

State lives in the repo:
  queue.json   : every item and its status (queued / skipped / posted)
  next.json    : the oldest queued item (or {}), which Make reads at posting time
  cards/<id>.jpg : the finished card images (the repo must be public so Instagram can fetch them)
"""
import json
import os
import re
import sys
import time

import requests

import make_card

ROOT = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(ROOT, "queue.json")
NEXT = os.path.join(ROOT, "next.json")
CARDS = os.path.join(ROOT, "cards")
PROMPT_FILE = os.path.join(ROOT, "prompts", "caption_prompt.md")
TAGS = list(make_card.TAGS.keys())

BOT = os.environ.get("TELEGRAM_BOT_TOKEN", "")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
REPO = os.environ.get("GITHUB_REPOSITORY", "")


# ---------- small helpers ----------
def load_queue():
    if os.path.exists(QUEUE):
        with open(QUEUE, encoding="utf-8") as f:
            return json.load(f)
    return []


def save_queue(items):
    with open(QUEUE, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)
    nxt = next((i for i in items if i["status"] == "queued"), {})
    with open(NEXT, "w", encoding="utf-8") as f:
        json.dump(nxt, f, indent=2, ensure_ascii=False)


def tg(method, **kw):
    r = requests.post(f"https://api.telegram.org/bot{BOT}/{method}", timeout=60, **kw)
    r.raise_for_status()
    return r.json()


def notify(chat_id, text):
    if BOT and chat_id:
        try:
            tg("sendMessage", data={"chat_id": chat_id, "text": text})
        except Exception as e:  # never fail the job just because a notice failed
            print("notify failed:", e, file=sys.stderr)


def safe_id(raw):
    return re.sub(r"[^A-Za-z0-9_-]", "", str(raw))[:40] or str(int(time.time()))


# ---------- Gemini ----------
def ask_gemini(description):
    prompt = open(PROMPT_FILE, encoding="utf-8").read()
    body = {
        "systemInstruction": {"parts": [{"text": prompt}]},
        "contents": [{"role": "user", "parts": [{"text": "Description from the owner:\n" + description}]}],
        "generationConfig": {
            "temperature": 0.8,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "headline": {"type": "STRING"},
                    "tag": {"type": "STRING", "enum": TAGS},
                    "source": {"type": "STRING"},
                    "caption": {"type": "STRING"},
                },
                "required": ["headline", "tag", "source", "caption"],
            },
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    last = None
    for attempt in range(3):
        r = requests.post(url, params={"key": GEMINI_KEY}, json=body, timeout=90)
        if r.status_code == 200:
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = json.loads(text)
                return clean(data)
            except Exception as e:
                last = f"bad response: {e}"
        else:
            last = f"HTTP {r.status_code}: {r.text[:200]}"
        time.sleep(4 * (attempt + 1))
    raise RuntimeError("Gemini failed: " + str(last))


def clean(d):
    tag = str(d.get("tag", "NEWS")).upper().strip()
    if tag not in TAGS:
        tag = "NEWS"
    headline = " ".join(str(d.get("headline", "")).split())
    if not headline:
        raise RuntimeError("Gemini returned an empty headline")
    caption = str(d.get("caption", "")).strip()
    if not caption:
        raise RuntimeError("Gemini returned an empty caption")
    return {"headline": headline, "tag": tag, "source": str(d.get("source", "")).strip(), "caption": caption}


# ---------- Telegram photo ----------
def download_telegram_file(file_id, dest):
    info = tg("getFile", data={"file_id": file_id})["result"]
    r = requests.get(f"https://api.telegram.org/file/bot{BOT}/{info['file_path']}", timeout=90)
    r.raise_for_status()
    with open(dest, "wb") as f:
        f.write(r.content)


# ---------- events ----------
def make_card_event(p, local_art=None, offline=None):
    item_id = safe_id(p.get("id"))
    chat_id = p.get("chat_id")
    description = (p.get("description") or "").strip()
    if not description:
        notify(chat_id, "I need a short description in the photo caption, so I can write the post. Send it again with one.")
        return 0

    try:
        data = offline or ask_gemini(description)
        os.makedirs(CARDS, exist_ok=True)
        art_path = local_art
        if not art_path:
            art_path = os.path.join("/tmp", f"art_{item_id}.jpg")
            download_telegram_file(p["file_id"], art_path)
        card_rel = f"cards/{item_id}.jpg"
        make_card.build(art_path, data["headline"], data["tag"], data["source"],
                        os.path.join(ROOT, "assets", "sheyplaysgg-logo.png"),
                        os.path.join(ROOT, card_rel), focus=0.5)
    except Exception as e:
        notify(chat_id, f"Could not make that card: {e}")
        raise

    items = [i for i in load_queue() if i["id"] != item_id]
    owner_repo = REPO or "OWNER/REPO"
    items.append({
        "id": item_id,
        "status": "queued",
        "created": int(time.time()),
        "tag": data["tag"],
        "headline": data["headline"],
        "source": data["source"],
        "caption": data["caption"],
        "card": card_rel,
        "image_url": f"https://raw.githubusercontent.com/{owner_repo}/main/{card_rel}",
    })
    save_queue(items)

    if BOT and chat_id and not local_art:
        preview = f"{data['caption']}\n\n— Queued as #{item_id}. To cancel send: /skip {item_id}"
        with open(os.path.join(ROOT, card_rel), "rb") as img:
            tg("sendPhoto", data={"chat_id": chat_id, "caption": preview[:1024]}, files={"photo": img})
    return 0


def set_status(p, status):
    item_id = safe_id(p.get("id"))
    items = load_queue()
    hit = [i for i in items if i["id"] == item_id]
    if not hit:
        notify(p.get("chat_id"), f"I can't find #{item_id}.")
        return 0
    if hit[0]["status"] == "posted" and status == "skipped":
        notify(p.get("chat_id"), f"#{item_id} was already posted.")
        return 0
    hit[0]["status"] = status
    save_queue(items)
    if status == "skipped":
        notify(p.get("chat_id"), f"Skipped #{item_id}.")
    return 0


def main():
    event = os.environ.get("EVENT_TYPE", "")
    payload = json.loads(os.environ.get("EVENT_PAYLOAD") or "{}")
    if event == "make-card":
        return make_card_event(payload)
    if event == "skip-card":
        return set_status(payload, "skipped")
    if event == "mark-posted":
        return set_status(payload, "posted")
    print("Unknown event:", event, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
