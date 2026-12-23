"""
highrise_bot.py  --  DJBot
يشتغل مع main.py اللي عندك: DJBot(streamer)

المطلوب من ShoutcastStreamer (الملف shoutcast_streamer.py):
    streamer.start()                 # بتتنادى في main.py
    streamer.play(path, title)       # تبدأ بث ملف صوت (لازم ترجع فوراً من غير ما تستنى الأغنية تخلص)
    streamer.stop()                  # توقف الأغنية الحالية
    streamer.is_playing() -> bool    # True لو فيه أغنية شغالة

المتطلبات:   pip install yt-dlp     +    ffmpeg مثبت على الجهاز
ملف .env:
    HIGHRISE_TOKEN=...
    HIGHRISE_ROOM_ID=...
    OWNER_USERNAME=911_Tourky
    BOT_ADMINS=اسم1,اسم2        (اختياري)
"""

import asyncio
import json
import os
import random
import time
import traceback
from pathlib import Path

import yt_dlp
from highrise import BaseBot, CurrencyItem, Item, Position

# ============================================================
#  الإعدادات (عدّل اللي يعجبك)
# ============================================================
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "911_Tourky").strip()
ENV_ADMINS = [a.strip().lstrip("@").lower()
              for a in os.getenv("BOT_ADMINS", "").split(",") if a.strip()]

FFMPEG_PATH = os.getenv("FFMPEG_PATH", "ffmpeg").strip()

CONTACT = "للاستفسار أو أي مشكلة تواصل مع المصمم @911_Tourky"

MAX_DURATION = 6 * 60      # أطول أغنية مسموحة (ثواني)
MIN_DURATION = 30          # أقصر أغنية مسموحة
MAX_QUEUE = 15             # أقصى عدد أغاني في الطابور
MAX_PER_USER = 2           # أقصى عدد أغاني للشخص الواحد في الطابور (المشرفين مستثنين)
WELCOME_COOLDOWN = 3600    # الترحيب بنفس الشخص مرة كل ساعة بس

PRICE_GOLD = 10            # كل 10 جولد ...
PRICE_SONGS = 5            # ... = 5 أغاني
VIP_GOLD = 100             # كل 100 جولد ...
VIP_DAYS = 3               # ... = 3 أيام VIP
DAY_GOLD = 50              # كل 50 جولد ...
DAY_DAYS = 1               # ... = يوم كامل مجاناً

ANNOUNCE_EVERY = 300       # إعلان الأسعار كل 5 دقايق
POSITION_CHECK_EVERY = 60  # يتأكد إن البوت في مكانه كل دقيقة

SONGS_DIR = Path(__file__).with_name("songs")
SONGS_DIR.mkdir(exist_ok=True)
DATA_FILE = Path(__file__).with_name("data.json")

# القايمة الاحتياطية (بتشتغل لما محدش يطلب حاجة)
DEFAULT_SONGS = [
    "عمرو دياب تملي معاك",
    "عمرو دياب نور العين",
    "عمرو دياب وياه",
    "عمرو دياب الليلة دي",
    "شيرين مشاعر",
    "شيرين صبري قليل",
    "شيرين جرح تاني",
    "اليسا أجمل إحساس",
    "اليسا عيشالك",
    "اليسا يا مرايتي",
    "اليسا حب كل حياتي",
    "Hamo El Morshedy مهرجان",
    "Essam Sasa مهرجان",
    "Marwan Pablo",
    "Trampoline remix",
    "Baby Shark remix",
]

# الرقصات: (id, مدتها بالثواني تقريباً). لو رقصة مش شغالة هتشوف الخطأ في الـ console
DANCES = [
    ("dance-macarena", 12.0),
    ("dance-tiktok2", 11.0),
    ("dance-blackpink", 7.0),
    ("dance-shoppingcart", 8.0),
    ("dance-russian", 10.0),
]

# لبس البوت. الأسهل تلبّسه من اللعبة نفسها وتسيب القايمة فاضية: OUTFIT = []
OUTFIT = [
    ("shirt-n_starteritems2019tankwhite", "clothing"),
    ("pants-n_starteritems2019cuffedjeansblue", "clothing"),
]

# أسماء الأوامر (إنجليزي + عربي) -> الأمر الأصلي
COMMANDS = {
    "play": "play", "شغل": "play",
    "queue": "queue", "قائمه": "queue", "قائمة": "queue", "القائمة": "queue",
    "skip": "skip", "تخطي": "skip",
    "stop": "stop", "وقف": "stop", "ايقاف": "stop",
    "np": "np", "الان": "np", "الآن": "np", "حاليا": "np",
    "balance": "balance", "رصيدي": "balance", "رصيد": "balance",
    "help": "help", "اوامر": "help", "أوامر": "help", "الاوامر": "help", "rules": "help",
    "like": "like", "لايك": "like", "اعجبتني": "like",
    "setpos": "setpos",
    "addadmin": "addadmin",
    "removeadmin": "removeadmin",
}

RULES_KEYWORDS = {"rules", "rule", "help", "اوامر", "أوامر", "الاوامر", "الأوامر", "قوانين"}

RULES_TEXT = (
    "📜 أوامر البوت\n"
    "━━━━━━━━━━━━\n"
    "🎵 !play أو !شغل + اسم الأغنية : طلب أغنية\n"
    "📋 !queue أو !قائمة : الطابور\n"
    "▶️ !np أو !الان : الأغنية الحالية\n"
    "❤️ !like أو !لايك : لو عجبتك الأغنية\n"
    "💰 !balance أو !رصيدي : رصيدك\n"
    "⏭ !skip أو !تخطي : للمشرفين فقط\n"
    "⏹ !stop أو !وقف : للمشرفين فقط\n"
    "━━━━━━━━━━━━\n"
    "💳 الأسعار\n"
    f"{PRICE_GOLD} جولد = {PRICE_SONGS} أغاني\n"
    f"{DAY_GOLD} جولد = أغاني مجاناً يوم كامل\n"
    f"{VIP_GOLD} جولد = أغاني مجاناً {VIP_DAYS} أيام\n"
    "ابعت الجولد للبوت مباشرة (تيب)\n"
    "━━━━━━━━━━━━\n"
    "👑 المالك والمشرفين بدون دفع\n"
    f"{CONTACT}"
)



# ============================================================
#  دوال مساعدة
# ============================================================
def parse_command(text):
    text = text.strip()
    if not text.startswith("!"):
        return None, ""
    parts = text[1:].split(maxsplit=1)
    if not parts:
        return None, ""
    cmd = COMMANDS.get(parts[0].lower())
    arg = parts[1].strip() if len(parts) > 1 else ""
    return cmd, arg


def fmt_time(s):
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


def progress_bar(elapsed, total, width=10):
    total = max(total, 1)
    pct = max(0, min(100, int(elapsed / total * 100)))
    filled = width * pct // 100
    return f"{pct}% " + "■" * filled + "□" * (width - filled)


def short(text, n=45):
    return text if len(text) <= n else text[: n - 1] + "…"


def fail_box(title, reason, hint=None):
    """رسالة فشل منسقة بنفس الشكل في كل مكان"""
    lines = [
        f"<#ff4d4d>✖ ━━ {title} ━━ ✖<#ffffff>",
        f"<#ffb347>⚠ {reason}<#ffffff>",
    ]
    if hint:
        lines.append(f"<#00ffcc>💡 {hint}<#ffffff>")
    return "\n".join(lines)


def yt_search(query):
    """بحث على يوتيوب. يرجّع أول نتيجة مدتها مناسبة. (دالة بطيئة، بتتشغل في thread)"""
    opts = {"quiet": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch6:{query}", download=False)
    for e in (info or {}).get("entries", []):
        dur = e.get("duration") or 0
        if MIN_DURATION <= dur <= MAX_DURATION and e.get("id"):
            return {
                "title": e.get("title") or query,
                "duration": int(dur),
                "url": f"https://www.youtube.com/watch?v={e['id']}",
            }
    return None


def yt_download(url):
    """تحميل الصوت وإرجاع مسار الملف. (دالة بطيئة، بتتشغل في thread)"""
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(SONGS_DIR / "%(id)s.%(ext)s"),
        "quiet": True,
        "noplaylist": True,
    }
    if os.path.isfile(FFMPEG_PATH):
        opts["ffmpeg_location"] = FFMPEG_PATH
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info)


# ============================================================
#  البوت
# ============================================================
class DJBot(BaseBot):
    def __init__(self, streamer):
        super().__init__()
        self.streamer = streamer
        self.data = self._load()
        self.queue = []
        self.current = None
        self.current_started = 0.0
        self.likes = set()
        self.welcomed = {}
        self.pool = []
        self.owner_id = None
        self._tasks = []

    # ---------- التخزين ----------
    def _load(self):
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self):
        tmp = DATA_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(DATA_FILE)

    def _user(self, user):
        users = self.data.setdefault("users", {})
        rec = users.setdefault(user.id, {"name": user.username, "tickets": 0, "vip_until": 0})
        rec["name"] = user.username
        return rec

    # ---------- الصلاحيات ----------
    def is_admin(self, user):
        if user.id == self.owner_id:
            return True
        name = user.username.lower()
        return name in ENV_ADMINS or name in self.data.get("admins", [])

    async def is_staff(self, user):
        if self.is_admin(user):
            return True
        try:
            perms = await self.highrise.get_room_privilege(user.id)
            return bool(getattr(perms, "moderator", False))
        except Exception:
            return False

    # ---------- بداية التشغيل ----------
    async def on_start(self, session_metadata):
        print("✅ البوت دخل الغرفة")
        try:
            self.owner_id = session_metadata.room_info.owner_id
        except Exception:
            self.owner_id = None

        for t in self._tasks:      # لو البوت رجع اتصل تاني، منكررش اللوبات
            t.cancel()
        self._tasks = []

        await self.dress_bot()
        await self.go_to_saved_position()

        loop = asyncio.get_event_loop()
        for fn in (self.player_loop, self.dance_loop, self.announce_loop,
                   self.position_loop):
            self._tasks.append(loop.create_task(fn()))

    # ---------- اللبس ----------
    async def dress_bot(self):
        if not OUTFIT:
            return
        try:
            items = [Item(type=t, amount=1, id=i, account_bound=False, active_palette=-1)
                     for i, t in OUTFIT]
            await self.highrise.set_outfit(items)
        except Exception as e:
            print("outfit error:", e)

    # ---------- المكان الثابت ----------
    async def go_to_saved_position(self):
        pos = self.data.get("pos")
        if not pos:
            return
        try:
            await self.highrise.teleport(
                self.highrise.my_id,
                Position(pos["x"], pos["y"], pos["z"], pos.get("facing", "FrontRight")),
            )
        except Exception as e:
            print("teleport error:", e)

    async def position_loop(self):
        while True:
            await asyncio.sleep(POSITION_CHECK_EVERY)
            pos = self.data.get("pos")
            if not pos:
                continue
            try:
                me = await self.get_position(self.highrise.my_id)
                if isinstance(me, Position) and (
                    abs(me.x - pos["x"]) > 0.5 or abs(me.z - pos["z"]) > 0.5
                ):
                    await self.go_to_saved_position()
            except Exception as e:
                print("position loop error:", e)

    async def get_position(self, user_id):
        resp = await self.highrise.get_room_users()
        for u, p in resp.content:
            if u.id == user_id:
                return p
        return None

    async def find_user_id(self, username):
        resp = await self.highrise.get_room_users()
        for u, _ in resp.content:
            if u.username.lower() == username.lower():
                return u.id
        return None

    # ---------- الرقص ----------
    async def dance_loop(self):
        while True:
            for emote_id, duration in DANCES:
                try:
                    await self.highrise.send_emote(emote_id)
                except Exception as e:
                    print("emote error:", emote_id, e)
                await asyncio.sleep(duration)

    # ---------- الإعلان ----------
    async def announce_loop(self):
        while True:
            await asyncio.sleep(ANNOUNCE_EVERY)
            try:
                await self.highrise.chat(
                    f"<#ffd700>💰 ابعت {PRICE_GOLD} جولد = {PRICE_SONGS} أغاني<#ffffff>\n"
                    f"<#ff69b4>⭐ ابعت {DAY_GOLD} جولد = أغاني مجاناً يوم كامل<#ffffff>\n"
                    f"<#00ffcc>👑 ابعت {VIP_GOLD} جولد = أغاني مجاناً {VIP_DAYS} أيام<#ffffff>\n"
                    "اكتب !اوامر لكل الأوامر"
                )
                await self.highrise.chat(f"<#00ffcc>{CONTACT}<#ffffff>")
            except Exception as e:
                print("announce error:", e)

    # ---------- مشغّل الأغاني ----------
    def finish_current(self):
        try:
            self.streamer.stop()
        except Exception as e:
            print("stop error:", e)
        if self.current and self.current.get("path"):
            try:
                Path(self.current["path"]).unlink(missing_ok=True)
            except Exception:
                pass
        self.current = None

    async def pick_default(self):
        for _ in range(len(DEFAULT_SONGS) + 1):
            if not self.pool:
                self.pool = DEFAULT_SONGS.copy()
                random.shuffle(self.pool)
            query = self.pool.pop()
            try:
                item = await asyncio.to_thread(yt_search, query)
            except Exception as e:
                print("default search error:", e)
                item = None
            if item:
                item["requester"] = "الراديو"
                return item
        return None

    async def player_loop(self):
        while True:
            try:
                if self.current:
                    elapsed = time.time() - self.current_started
                    ended = elapsed >= self.current["duration"] + 1 or (
                        elapsed > 8 and not self.streamer.is_playing()
                    )
                    if not ended:
                        await asyncio.sleep(1)
                        continue
                    self.finish_current()

                item = self.queue.pop(0) if self.queue else await self.pick_default()
                if not item:
                    await asyncio.sleep(10)
                    continue

                try:
                    item["path"] = await asyncio.to_thread(yt_download, item["url"])
                    self.streamer.play(item["path"], item["title"])
                except Exception as e:
                    print("❌ play error:", repr(e))
                    traceback.print_exc()
                    await self.on_play_failed(item)
                    continue
                self.current = item
                self.current_started = time.time()
                self.likes = set()
                await self.highrise.chat(self.now_playing_text(item, 0))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print("player error:", e)
                self.current = None
                await asyncio.sleep(5)

    def refund_item(self, item):
        """يرجّع التذكرة لو كانت اتخصمت. بيرجّع True لو اترجعت."""
        uid = item.get("requester_id")
        if item.get("charged") and uid:
            rec = self.data.get("users", {}).get(uid)
            if rec:
                rec["tickets"] += 1
                self._save()
                return True
        return False

    async def on_play_failed(self, item):
        refunded = self.refund_item(item)
        hint = "🎫 تم رد تذكرتك" if refunded else "جرّب أغنية تانية"
        await self.highrise.chat(fail_box("فشل تشغيل الأغنية", short(item["title"], 35), hint))

    def now_playing_text(self, item, elapsed):
        total = item["duration"]
        return (
            "<#ffd700>✦ الآن يعزف ✦<#ffffff>\n"
            f"<#ff69b4>♫ {short(item['title'])}<#ffffff>\n"
            f"{progress_bar(elapsed, total)}\n"
            f"▸ {fmt_time(elapsed)} / {fmt_time(total)}\n"
            f"<#00ffcc>◈ @{item['requester']}"
        )

    # ---------- استقبال الرسائل ----------
    async def on_chat(self, user, message):
        await self.dispatch(user, message)

    async def on_whisper(self, user, message):
        if message.strip().lower().lstrip("!").strip() in RULES_KEYWORDS:
            await self.highrise.send_whisper(user.id, RULES_TEXT)
            return
        await self.dispatch(user, message)

    async def dispatch(self, user, message):
        cmd, arg = parse_command(message)
        if not cmd:
            return
        handlers = {
            "play": self.cmd_play, "queue": self.cmd_queue, "np": self.cmd_np,
            "balance": self.cmd_balance, "like": self.cmd_like,
            "skip": self.cmd_skip, "stop": self.cmd_stop,
            "help": self.cmd_help, "setpos": self.cmd_setpos,
            "addadmin": self.cmd_addadmin, "removeadmin": self.cmd_removeadmin,
        }
        try:
            await handlers[cmd](user, arg)
        except Exception as e:
            print(f"command error ({cmd}):", e)

    # ---------- الأوامر ----------
    async def cmd_play(self, user, arg):
        if not arg:
            await self.highrise.chat("<#ffb347>🎵 اكتب: !شغل + اسم الأغنية<#ffffff>")
            return
        if len(self.queue) >= MAX_QUEUE:
            await self.highrise.chat(fail_box("الطابور ممتلئ", f"وصل الحد الأقصى ({MAX_QUEUE} أغنية)", "جرّب بعد شوية"))
            return

        staff = await self.is_staff(user)
        rec = self._user(user)
        vip = rec["vip_until"] > time.time()
        if not staff:
            mine = sum(1 for q in self.queue if q.get("requester_id") == user.id)
            if mine >= MAX_PER_USER:
                await self.highrise.chat(fail_box(
                    "وصلت للحد", f"@{user.username} عندك {MAX_PER_USER} أغاني في الطابور",
                    "استنى لما واحدة تشتغل"))
                return
        if not staff and not vip and rec["tickets"] <= 0:
            await self.highrise.chat(
                f"<#ff4d4d>✖ ━━ رصيدك خلص ━━ ✖<#ffffff>\n"
                f"<#ffb347>🎫 @{user.username} ماعندكش تذاكر<#ffffff>\n"
                f"<#ffd700>💰 ابعت {PRICE_GOLD} جولد = {PRICE_SONGS} أغاني<#ffffff>\n"
                f"<#00ffcc>⭐ {DAY_GOLD} جولد = يوم مجاني • {VIP_GOLD} جولد = {VIP_DAYS} أيام<#ffffff>"
            )
            await self.highrise.chat(f"<#00ffcc>{CONTACT}<#ffffff>")
            return

        await self.highrise.chat(
            f"<#ffd700>🎤 @{user.username} يبحث عن أغنية 🔎<#ffffff>\n"
            f"<#ff69b4>♫ {short(arg, 35)}<#ffffff>\n"
            "<#00ffcc>discord • YouTube • SoundCloud<#ffffff>"
        )
        try:
            item = await asyncio.to_thread(yt_search, arg)
        except Exception as e:
            print("search error:", e)
            item = None
        if not item:
            await self.highrise.chat(fail_box("مالقيتش الأغنية", f"مفيش نتيجة مناسبة لـ {short(arg, 25)}", f"لازم تكون أقل من {MAX_DURATION // 60} دقايق"))
            await self.highrise.chat(f"<#00ffcc>{CONTACT}<#ffffff>")
            return

        charged = False
        if not staff and not vip:
            rec["tickets"] -= 1
            charged = True
            self._save()

        item["requester"] = user.username
        item["requester_id"] = user.id
        item["charged"] = charged
        self.queue.append(item)
        badge = "👑" if (staff or vip) else "🎫"
        await self.highrise.chat(
            f"<#00ffcc>{badge} @{user.username} ضاف أغنية<#ffffff>\n"
            f"<#ff69b4>♫ {short(item['title'], 38)}<#ffffff>\n"
            f"<#ffd700>🎶 رقم {len(self.queue)} في الطابور<#ffffff>"
        )

    async def cmd_queue(self, user, arg):
        if not self.queue:
            await self.highrise.chat("<#ffb347>📋 الطابور فاضي<#ffffff>")
            return
        lines = [f"{i}. {short(q['title'], 28)}" for i, q in enumerate(self.queue[:5], 1)]
        more = f"\n... و{len(self.queue) - 5} كمان" if len(self.queue) > 5 else ""
        await self.highrise.chat("<#ffd700>📋 الطابور<#ffffff>\n<#ff69b4>" + "\n".join(lines) + "<#ffffff>" + more)

    async def cmd_np(self, user, arg):
        if not self.current:
            await self.highrise.chat(fail_box("مفيش أغنية شغالة", "مفيش حاجة شغالة دلوقتي", "اكتب !شغل واسم الأغنية"))
            return
        elapsed = time.time() - self.current_started
        await self.highrise.chat(self.now_playing_text(self.current, elapsed))

    async def cmd_balance(self, user, arg):
        if await self.is_staff(user):
            text = "<#ffd700>👑 إنت مشرف: كل الأغاني مجاناً<#ffffff>"
        else:
            rec = self._user(user)
            left = rec["vip_until"] - time.time()
            if left > 0:
                text = f"<#00ffcc>👑 أغاني مجانية: باقي {int(left // 86400)} يوم و{int(left % 86400 // 3600)} ساعة<#ffffff>"
            else:
                text = f"<#ffd700>🎫 رصيدك: {rec['tickets']} أغنية<#ffffff>"
        await self.highrise.send_whisper(user.id, text + "\n" + CONTACT)

    async def cmd_like(self, user, arg):
        if not self.current:
            await self.highrise.chat(fail_box("مفيش أغنية شغالة", "مفيش حاجة شغالة دلوقتي", "اكتب !شغل واسم الأغنية"))
            return
        if user.id in self.likes:
            await self.highrise.send_whisper(user.id, "❤️ إنت عملت لايك للأغنية دي قبل كده")
            return
        self.likes.add(user.id)
        await self.highrise.chat(
            f"<#ff4d6d>❤️ @{user.username} عجبته الأغنية<#ffffff>\n"
            f"<#ffd700>إجمالي اللايكات: {len(self.likes)} 🔥<#ffffff>"
        )

    async def cmd_skip(self, user, arg):
        if not await self.is_staff(user):
            await self.highrise.chat(fail_box("غير مسموح", f"@{user.username} التخطي للمشرفين فقط 👑"))
            return
        if not self.current:
            await self.highrise.chat(fail_box("مفيش أغنية شغالة", "مفيش حاجة شغالة دلوقتي", "اكتب !شغل واسم الأغنية"))
            return
        old_title = short(self.current["title"], 35)
        self.finish_current()
        await self.highrise.chat(
            "<#ffd700>⏭ ━━ تم التخطي ━━ ⏭<#ffffff>\n"
            f"<#00ffcc>👑 بواسطة @{user.username}<#ffffff>\n"
            f"<#ff69b4>♫ كانت: {old_title}<#ffffff>"
        )

    async def cmd_stop(self, user, arg):
        if not await self.is_staff(user):
            await self.highrise.chat(fail_box("غير مسموح", f"@{user.username} الإيقاف للمشرفين فقط 👑"))
            return
        for q in self.queue:
            self.refund_item(q)
        self.queue.clear()
        self.finish_current()
        await self.highrise.chat(
            "<#ff4d4d>⏹ ━━ تم الإيقاف ━━ ⏹<#ffffff>\n"
            f"<#00ffcc>👑 بواسطة @{user.username}<#ffffff>\n"
            "<#ffd700>🧹 تم مسح الطابور<#ffffff>"
        )

    async def cmd_help(self, user, arg):
        await self.highrise.send_whisper(user.id, RULES_TEXT)

    async def cmd_setpos(self, user, arg):
        if not self.is_admin(user):
            return
        pos = await self.get_position(user.id)
        if not isinstance(pos, Position):
            await self.highrise.chat(fail_box("تعذر تثبيت المكان", "إنت واقف على كرسي أو مكان مش عادي", "قف على أرض عادية وجرّب تاني"))
            return
        self.data["pos"] = {"x": pos.x, "y": pos.y, "z": pos.z, "facing": pos.facing}
        self._save()
        await self.go_to_saved_position()
        await self.highrise.chat("<#00ffcc>📍 تم تثبيت مكان البوت<#ffffff>")

    async def cmd_addadmin(self, user, arg):
        if user.id != self.owner_id:
            return
        name = arg.strip().lstrip("@").lower()
        if not name:
            await self.highrise.chat("<#ffb347>اكتب: !addadmin اسم_الشخص<#ffffff>")
            return
        admins = self.data.setdefault("admins", [])
        if name not in admins:
            admins.append(name)
            self._save()
        await self.highrise.chat(f"<#00ffcc>✅ تم إضافة @{name} كأدمن<#ffffff>")

    async def cmd_removeadmin(self, user, arg):
        if user.id != self.owner_id:
            return
        name = arg.strip().lstrip("@").lower()
        admins = self.data.setdefault("admins", [])
        if name in admins:
            admins.remove(name)
            self._save()
        await self.highrise.chat(f"<#ffb347>✅ تم إزالة @{name} من الأدمن<#ffffff>")

    # ---------- الخاص (DM) ----------
    async def on_message(self, user_id, conversation_id, is_new_conversation):
        try:
            resp = await self.highrise.get_messages(conversation_id)
            last = resp.messages[0].content.strip().lower().lstrip("!").strip()
        except Exception as e:
            print("dm read error:", e)
            return
        if last in RULES_KEYWORDS:
            try:
                await self.highrise.send_message(conversation_id, RULES_TEXT)
            except Exception as e:
                print("dm send error:", e)

    # ---------- استلام الجولد ----------
    async def on_tip(self, sender, receiver, tip):
        if receiver.id != self.highrise.my_id:
            return
        if not isinstance(tip, CurrencyItem):
            return
        amount = tip.amount
        if amount < PRICE_GOLD:
            await self.highrise.chat(f"<#ffd700>🙏 شكراً @{sender.username}<#ffffff>")
            return

        rec = self._user(sender)
        big_blocks = amount // VIP_GOLD
        remainder = amount % VIP_GOLD
        day_blocks = remainder // DAY_GOLD
        remainder = remainder % DAY_GOLD
        songs = (remainder // PRICE_GOLD) * PRICE_SONGS
        total_days = big_blocks * VIP_DAYS + day_blocks * DAY_DAYS

        parts = []
        if total_days:
            start = max(time.time(), rec["vip_until"])
            rec["vip_until"] = start + total_days * 86400
            parts.append(f"أغاني مجانية {total_days} يوم")
        if songs:
            rec["tickets"] += songs
            parts.append(f"{songs} أغاني")

        self.data["total_gold_received"] = self.data.get("total_gold_received", 0) + amount
        self._save()
        await self.highrise.chat(
            f"<#ffd700>🎉 شكراً @{sender.username}!<#ffffff>\n"
            f"<#00ffcc>🎁 حصلت على: {' + '.join(parts)}<#ffffff>"
        )