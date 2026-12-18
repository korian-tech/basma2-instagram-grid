import os
import sys
import json
import time
import urllib.parse
import requests

IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
RAW_BASE_URL = os.environ.get("RAW_BASE_URL", "").strip().rstrip("/")
FORCE_RUN = os.environ.get("FORCE_RUN", "").strip() == "1"

GRID_DIR = "organized_grid"
STATE_FILE = "posted_state.json"
BATCH_SIZE = 9
INTERVAL_SECONDS = 60
MIN_INTERVAL_HOURS = 48

FIXED_CAPTION = """#خدمة #ضيافةVIP#حفلات#تخرج#ضيافة_استقبال_ولادة #خدمة_شاي_وقهوه #خدمة_ضيافة_نسائية #طاولات_ضيافة #اعراس#تنسيقي حفلات#فاليه_باركن#عروسة#رجالي ونسائي#خدمة_ضيافة_نسائية #خدمة_شاي_وقهوه #ضيافة_استقبال_ولادة #تخرج #فاليه_باركن #طاولات_ضيافة #ضيافةvip"""

IMAGE_EXTS = (".jpg", ".jpeg", ".png")


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"posted": [], "last_published_ts": None}


def save_state(state: dict) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def get_pending_images(posted_set: set) -> list:
    if not os.path.isdir(GRID_DIR):
        raise FileNotFoundError(f"المجلد غير موجود: {GRID_DIR}")

    return [
        f for f in sorted(os.listdir(GRID_DIR))
        if f.lower().endswith(IMAGE_EXTS) and f not in posted_set
    ]


def publish_single_image(image_filename: str, caption: str) -> str:
    if not IG_USER_ID or not IG_ACCESS_TOKEN or not RAW_BASE_URL:
        raise ValueError("يرجى ضبط متغيرات البيئة IG_USER_ID و IG_ACCESS_TOKEN و RAW_BASE_URL")

    encoded_name = urllib.parse.quote(image_filename)
    image_url = f"{RAW_BASE_URL}/{encoded_name}"

    create_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media"
    create_payload = {
        "image_url": image_url,
        "caption": caption,
        "access_token": IG_ACCESS_TOKEN,
    }
    create_resp = requests.post(create_url, data=create_payload, timeout=60)
    create_data = create_resp.json()

    if "id" not in create_data:
        raise RuntimeError(f"فشل إنشاء حاوية الصورة {image_filename}: {create_data}")

    creation_id = create_data["id"]
    time.sleep(5)

    publish_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media_publish"
    publish_payload = {
        "creation_id": creation_id,
        "access_token": IG_ACCESS_TOKEN,
    }
    publish_resp = requests.post(publish_url, data=publish_payload, timeout=60)
    publish_data = publish_resp.json()

    if "id" not in publish_data:
        raise RuntimeError(f"فشل نشر الصورة {image_filename}: {publish_data}")

    return publish_data["id"]


def main():
    state = load_state()
    posted_list = state.get("posted", [])
    posted_set = set(posted_list)

    last_ts = state.get("last_published_ts")
    if not FORCE_RUN and isinstance(last_ts, (int, float)):
        elapsed_hours = (time.time() - last_ts) / 3600
        if elapsed_hours < (MIN_INTERVAL_HOURS - 1):
            print(f"تخطي النشر: مر {elapsed_hours:.1f} ساعة فقط (المطلوب كل 48 ساعة).")
            return

    pending = get_pending_images(posted_set)
    if not pending:
        print("لا توجد صور جديدة متبقية للنشر.")
        return

    batch = pending[:BATCH_SIZE]
    print(f"بدء نشر دفعة من {len(batch)} صور بفاصل {INTERVAL_SECONDS} ثانية...")

    published_in_batch = 0
    fatal_error = None

    for idx, filename in enumerate(batch, start=1):
        try:
            post_id = publish_single_image(filename, FIXED_CAPTION)
            posted_list.append(filename)
            posted_set.add(filename)
            published_in_batch += 1
            state["posted"] = posted_list
            state["last_published_ts"] = int(time.time())
            save_state(state)
            print(f"[{idx}/{len(batch)}] تم نشر {filename} بنجاح (ID: {post_id})")
        except Exception as err:
            fatal_error = err
            print(f"[{idx}/{len(batch)}] خطأ أثناء نشر {filename}: {err}")
            break

        if idx < len(batch):
            time.sleep(INTERVAL_SECONDS)

    if fatal_error is not None and published_in_batch == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
