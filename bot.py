import asyncio
import json
import logging
import re
import os
import subprocess
from datetime import datetime
from pathlib import Path
from telegram.ext import Application
from playwright.async_api import async_playwright

# ==========================================
# 1. قسم الإعدادات (بديل config.py)
# ==========================================
BOT_TOKEN = "8204515967:AAG6VnSCJ3_-K-XxMRKK2ClB83aW7WZ2dhc"
CHANNEL_ID = -1003678896538  # تم تصحيح المعرف (حذف علامة - الزائدة)

IVASMS_EMAIL = "vipbyr1@gmail.com"
IVASMS_PASSWORD = "svena11.m"

LOGIN_URL = "https://www.ivasms.com/login"
SMS_URL = "https://www.ivasms.com/portal/sms/received/getsms"

CHECK_INTERVAL = 15
STATE_FILE = "sent_sms.json"
BROWSER_PATH = "/home/container/pw-browsers"

# ==========================================
# 2. إعدادات البيئة وتثبيت المتصفح
# ==========================================
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = BROWSER_PATH

def install_playwright():
    chrome_dir = Path(f"{BROWSER_PATH}/chromium-1140")
    if not chrome_dir.exists():
        print("⏳ جاري تثبيت المتصفح لأول مرة، يرجى الانتظار...")
        try:
            subprocess.run(["python3", "-m", "playwright", "install", "chromium"], check=True)
            print("✅ تم تثبيت المتصفح بنجاح!")
        except Exception as e:
            print(f"❌ حدث خطأ أثناء التثبيت: {e}")
    else:
        print("🚀 المتصفح مثبت مسبقاً، يتم التشغيل الآن...")

# ==========================================
# 3. الوظائف المساعدة (Helpers)
# ==========================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

def load_sent():
    try:
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def save_sent(data):
    with open(STATE_FILE, "w") as f:
        json.dump(list(data), f)

def extract_code(text):
    # يبحث عن كود مكون من 4 إلى 8 أرقام
    m = re.search(r"\b\d{4,8}\b", text)
    return m.group() if m else "N/A"

# ==========================================
# 4. جلب الرسائل (Scraper)
# ==========================================
async def fetch_sms():
    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()

            await page.goto(LOGIN_URL)
            await page.fill('input[name="email"]', IVASMS_EMAIL)
            await page.fill('input[name="password"]', IVASMS_PASSWORD)
            await page.click('button[type="submit"]')

            # الانتظار للتأكد من تسجيل الدخول
            await page.wait_for_selector("text=Logout", timeout=15000)
            logging.info("✅ تم تسجيل الدخول بنجاح")

            # الانتقال لصفحة الرسائل
            await page.goto(SMS_URL)
            await page.wait_for_selector("div.card-body p", timeout=10000)

            elements = await page.query_selector_all("div.card-body p")
            messages = []
            for el in elements:
                text = await el.inner_text()
                if not text.strip(): continue
                
                uid = str(hash(text)) # استخدام نص الـ Hash كمعرف فريد
                messages.append({
                    "id": uid,
                    "text": text.strip(),
                    "code": extract_code(text),
                    "time": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
                })

            await browser.close()
            return messages
        except Exception as e:
            logging.error(f"❌ خطأ أثناء جلب الرسائل: {e}")
            return []

# ==========================================
# 5. المهمة الدورية (Job)
# ==========================================
async def job(app):
    sent = load_sent()
    messages = await fetch_sms()

    for msg in messages:
        if msg["id"] in sent:
            continue

        text = (
            "🔔 **OTP Received**\n\n"
            f"🔑 **Code:** `{msg['code']}`\n"
            f"⏰ **Time:** `{msg['time']}`\n\n"
            f"💬 **Message:**\n`{msg['text']}`"
        )

        try:
            await app.bot.send_message(
                chat_id=CHANNEL_ID,
                text=text,
                parse_mode="Markdown"
            )
            sent.add(msg["id"])
            save_sent(sent)
            logging.info(f"📤 تم إرسال رسالة جديدة: {msg['code']}")
        except Exception as e:
            logging.error(f"❌ فشل إرسال الرسالة لتليجرام: {e}")

# ==========================================
# 6. التشغيل الرئيسي
# ==========================================
async def main():
    install_playwright()
    
    # بناء تطبيق التليجرام
    app = Application.builder().token(BOT_TOKEN).build()
    await app.initialize() # تهيئة التطبيق
    
    logging.info("🤖 البوت يعمل الآن ويراقب الرسائل...")

    while True:
        try:
            await job(app)
        except Exception as e:
            logging.error(f"⚠️ خطأ في الحلقة الرئيسية: {e}")

        await asyncio.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("🛑 تم إيقاف البوت.")
