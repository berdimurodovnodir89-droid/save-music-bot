import os
import json
from datetime import datetime
from typing import Dict, List, Any

from dotenv import load_dotenv
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove,
)
from telegram.ext import (
    Updater,
    CommandHandler,
    MessageHandler,
    Filters,
    ConversationHandler,
    CallbackContext,
)

# ===================== ENV =====================
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN topilmadi! (.env yoki Render ENV ga BOT_TOKEN qo'ying)")

# ===================== CONSTANTS =====================
DB_FILE = "music_db.json"

BTN_ADD = "➕ Musiqa qo'shish"
BTN_CATEGORIES = "📂 Kategoriyalar"
BTN_BACK = "⬅️ Orqaga"
BTN_CANCEL = "❌ Bekor qilish"

CAT_ISHDA = "Ishda"
CAT_KOCHADA = "Ko'chada"
CAT_DAM_OLISHDA = "Dam olishda"
CATEGORIES = [CAT_ISHDA, CAT_KOCHADA, CAT_DAM_OLISHDA]

# Conversation states
WAITING_CATEGORY = 1
BROWSING_CATEGORY = 2


# ===================== DB (JSON) =====================
def _empty_db() -> Dict[str, List[Dict[str, Any]]]:
    return {c: [] for c in CATEGORIES}


def load_db() -> Dict[str, List[Dict[str, Any]]]:
    if not os.path.exists(DB_FILE):
        return _empty_db()
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        # ensure categories exist
        for c in CATEGORIES:
            data.setdefault(c, [])
        return data
    except Exception:
        return _empty_db()


def save_db(db: Dict[str, List[Dict[str, Any]]]) -> None:
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


DB = load_db()


# ===================== KEYBOARDS =====================
def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(BTN_ADD)],
            [KeyboardButton(BTN_CATEGORIES)],
        ],
        resize_keyboard=True,
    )


def categories_kb(with_back: bool = True) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(CAT_ISHDA)], [KeyboardButton(CAT_KOCHADA)], [KeyboardButton(CAT_DAM_OLISHDA)]]
    if with_back:
        rows.append([KeyboardButton(BTN_BACK)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True)


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(BTN_CANCEL)]], resize_keyboard=True, one_time_keyboard=True)


# ===================== HANDLERS =====================
def start(update: Update, context: CallbackContext):
    update.message.reply_text(
        "Assalom aleykum! 🎵\n\n"
        "Musiqa saqlash botiga xush kelibsiz.\n"
        f"- {BTN_ADD} bosib audio yuborasiz\n"
        f"- {BTN_CATEGORIES} bosib ichidan eshitasiz",
        reply_markup=main_menu_kb(),
    )


def help_cmd(update: Update, context: CallbackContext):
    update.message.reply_text(
        "Qanday ishlaydi:\n"
        "1) Audio yuboring → kategoriya tanlang\n"
        "2) Kategoriyalar → kategoriya tanlang → ichidan audio tanlab eshiting\n\n"
        "Buyruqlar:\n"
        "/start, /help, /cancel"
    )


def cancel(update: Update, context: CallbackContext):
    context.user_data.clear()
    update.message.reply_text("Bekor qilindi ✅", reply_markup=main_menu_kb())
    return ConversationHandler.END


def menu_click(update: Update, context: CallbackContext):
    txt = (update.message.text or "").strip()
    if txt == BTN_ADD:
        update.message.reply_text(
            "Audio yuboring (musiqa). Keyin kategoriya tanlaysiz ✅",
            reply_markup=cancel_kb(),
        )
        return ConversationHandler.END

    if txt == BTN_CATEGORIES:
        update.message.reply_text("Qaysi kategoriyani ochamiz?", reply_markup=categories_kb(with_back=True))
        return BROWSING_CATEGORY

    update.message.reply_text("Menyudan tanlang 👇", reply_markup=main_menu_kb())
    return ConversationHandler.END


# --------- Save flow: user sends audio ----------
def audio_received(update: Update, context: CallbackContext):
    audio = update.message.audio
    if not audio:
        update.message.reply_text("Audio topilmadi. Audio yuboring 🎵", reply_markup=main_menu_kb())
        return ConversationHandler.END

    title = audio.title or audio.file_name or "Audio"
    context.user_data["pending_audio_file_id"] = audio.file_id
    context.user_data["pending_audio_title"] = title

    update.message.reply_text(
        "Musiqani qaysi kategoriyaga saqlaymiz?",
        reply_markup=categories_kb(with_back=False),
    )
    return WAITING_CATEGORY


def choose_category(update: Update, context: CallbackContext):
    choice = (update.message.text or "").strip()
    if choice not in CATEGORIES:
        update.message.reply_text("Iltimos, 3 ta kategoriyadan birini tanlang 👇", reply_markup=categories_kb(with_back=False))
        return WAITING_CATEGORY

    file_id = context.user_data.get("pending_audio_file_id")
    title = context.user_data.get("pending_audio_title", "Audio")

    if not file_id:
        update.message.reply_text("Audio topilmadi. Qaytadan audio yuboring.", reply_markup=main_menu_kb())
        return ConversationHandler.END

    item = {
        "file_id": file_id,
        "title": title,
        "saved_at": datetime.utcnow().isoformat() + "Z",
    }

    DB.setdefault(choice, [])
    DB[choice].append(item)
    save_db(DB)

    context.user_data.pop("pending_audio_file_id", None)
    context.user_data.pop("pending_audio_title", None)

    update.message.reply_text(
        f"✅ Saqlandi: **{title}** → *{choice}*",
        reply_markup=main_menu_kb(),
        parse_mode="Markdown",
    )
    return ConversationHandler.END


# --------- Browse categories & play ----------
def browse_category(update: Update, context: CallbackContext):
    txt = (update.message.text or "").strip()

    if txt == BTN_BACK:
        update.message.reply_text("Bosh menyu 👇", reply_markup=main_menu_kb())
        return ConversationHandler.END

    if txt not in CATEGORIES:
        update.message.reply_text("Kategoriya tanlang 👇", reply_markup=categories_kb(with_back=True))
        return BROWSING_CATEGORY

    items = DB.get(txt, [])
    context.user_data["current_category"] = txt

    if not items:
        update.message.reply_text(f"📭 *{txt}* ichida hozircha musiqa yo‘q.", parse_mode="Markdown", reply_markup=categories_kb(with_back=True))
        return BROWSING_CATEGORY

    # Build list keyboard
    kb = []
    for i, it in enumerate(items, start=1):
        t = it.get("title", "Audio")
        kb.append([KeyboardButton(f"{i}. {t}")])
    kb.append([KeyboardButton(BTN_BACK)])

    update.message.reply_text(
        f"🎧 *{txt}* ichidan musiqani tanlang:",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(kb, resize_keyboard=True),
    )
    return BROWSING_CATEGORY


def play_item_or_open_category(update: Update, context: CallbackContext):
    txt = (update.message.text or "").strip()

    if txt == BTN_BACK:
        update.message.reply_text("Qaysi kategoriyani ochamiz?", reply_markup=categories_kb(with_back=True))
        return BROWSING_CATEGORY

    # If user clicked a category again
    if txt in CATEGORIES:
        return browse_category(update, context)

    # Try parse "1. title"
    current = context.user_data.get("current_category")
    if not current:
        update.message.reply_text("Kategoriyalarni tanlang 👇", reply_markup=categories_kb(with_back=True))
        return BROWSING_CATEGORY

    items = DB.get(current, [])
    try:
        num_part = txt.split(".", 1)[0].strip()
        idx = int(num_part) - 1
    except Exception:
        update.message.reply_text("Ro‘yxatdan tanlang 👇", reply_markup=categories_kb(with_back=True))
        return BROWSING_CATEGORY

    if idx < 0 or idx >= len(items):
        update.message.reply_text("Noto‘g‘ri tanlov. Ro‘yxatdan tanlang 👇")
        return BROWSING_CATEGORY

    it = items[idx]
    file_id = it.get("file_id")
    title = it.get("title", "Audio")

    if not file_id:
        update.message.reply_text("File topilmadi (file_id yo‘q).")
        return BROWSING_CATEGORY

    update.message.reply_text(f"▶️ {title}")
    update.message.reply_audio(audio=file_id)

    return BROWSING_CATEGORY


# ===================== MAIN =====================
def main():
    updater = Updater(token=BOT_TOKEN, use_context=True)
    dp = updater.dispatcher

    # /start, /help
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("help", help_cmd))

    # Conversation: Save audio -> choose category
    save_conv = ConversationHandler(
        entry_points=[MessageHandler(Filters.audio, audio_received)],
        states={
            WAITING_CATEGORY: [MessageHandler(Filters.text & ~Filters.command, choose_category)],
        },
        fallbacks=[CommandHandler("cancel", cancel), MessageHandler(Filters.regex(f"^{BTN_CANCEL}$"), cancel)],
        allow_reentry=True,
    )
    dp.add_handler(save_conv)

    # Categories browsing & playing (text)
    dp.add_handler(MessageHandler(Filters.regex(f"^{BTN_ADD}$"), menu_click))
    dp.add_handler(MessageHandler(Filters.regex(f"^{BTN_CATEGORIES}$"), menu_click))

    # Browse categories state (we keep it simple with text handlers)
    dp.add_handler(MessageHandler(Filters.text & ~Filters.command, browse_category))

    # Play from list
    dp.add_handler(MessageHandler(Filters.text & ~Filters.command, play_item_or_open_category))

    print("Bot ishga tushdi...")
    updater.start_polling()
    updater.idle()


if __name__ == "__main__":
    main()