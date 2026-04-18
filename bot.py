import json
import os
import logging
import uuid
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# --- CONFIGURATIE ---
BOT_TOKEN = "JOUW_TELEGRAM_BOT_TOKEN_HIER"
ADMIN_ID = 123456789  # Vervang dit door jouw Telegram User ID (haal op via @userinfobot)
DATA_FILE = "shop_data.json"

# --- LOGGING ---
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# --- DATA BEHEER (JSON) ---
def load_data():
    if not os.path.exists(DATA_FILE):
        default_data = {"products": [], "orders": []}
        save_data(default_data)
        return default_data
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

# --- HANDLERS ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Hoofdmenu tonen bij /start"""
    keyboard = [
        [InlineKeyboardButton("🛍️ Producten", callback_data="menu_products")],
        [InlineKeyboardButton("📦 Mijn Orders", callback_data="menu_myorders")],
        [InlineKeyboardButton("🎧 Support", callback_data="menu_support")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = "👋 *Welkom bij de Shop!*\n\nKies een optie uit het menu hieronder:"
    
    if update.message:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    elif update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def admin_add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command om product toe te voegen: /add <naam> <prijs>"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Je hebt geen toegang tot dit commando.")
        return

    try:
        # Verwacht: /add Naam Prijs
        args = context.args
        if len(args) < 2:
            raise ValueError
        
        price = float(args[-1].replace(",", "."))
        name = " ".join(args[:-1])
        product_id = str(uuid.uuid4())[:8]

        data = load_data()
        data["products"].append({"id": product_id, "name": name, "price": price})
        save_data(data)

        await update.message.reply_text(f"✅ Product toegevoegd!\n🛒 *{name}* voor €{price:.2f}", parse_mode="Markdown")
    except (ValueError, IndexError):
        await update.message.reply_text("⚠️ Gebruik: `/add <product naam> <prijs>`\nVoorbeeld: `/add Netflix account 5.00`", parse_mode="Markdown")

async def admin_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command om alle orders te bekijken: /orders"""
    if update.effective_user.id != ADMIN_ID:
        return

    data = load_data()
    orders = data["orders"]
    
    if not orders:
        await update.message.reply_text("📭 Er zijn nog geen bestellingen.")
        return

    text = "📊 *Alle Bestellingen:*\n\n"
    for o in orders[-10:]: # Toon laatste 10
        text += f"🔖 Order ID: `{o['order_id']}`\n👤 Klant ID: `{o['user_id']}`\n🛒 Product: {o['product_name']}\n💰 Prijs: €{o['price']:.2f}\n📅 Datum: {o['date']}\n\n"
    
    await update.message.reply_text(text, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Verwerkt alle inline button clicks"""
    query = update.callback_query
    await query.answer() # Stop laad-animatie knop
    
    action = query.data
    data = load_data()

    if action == "menu_products":
        products = data["products"]
        if not products:
            keyboard = [[InlineKeyboardButton("🔙 Terug", callback_data="back_main")]]
            await query.edit_message_text("📭 Er zijn momenteel geen producten op voorraad.", reply_markup=InlineKeyboardMarkup(keyboard))
            return
        
        keyboard = []
        for p in products:
            btn_text = f"🛒 {p['name']} - €{p['price']:.2f}"
            keyboard.append([InlineKeyboardButton(btn_text, callback_data=f"buy_{p['id']}")])
        
        keyboard.append([InlineKeyboardButton("🔙 Terug", callback_data="back_main")])
        await query.edit_message_text("🛍️ *Onze Producten:*\nKlik op een product om te kopen.", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    elif action.startswith("buy_"):
        product_id = action.split("_")[1]
        product = next((p for p in data["products"] if p["id"] == product_id), None)
        
        if product:
            keyboard = [
                [InlineKeyboardButton("✅ Bevestig Aankoop", callback_data=f"confirm_{product_id}")],
                [InlineKeyboardButton("❌ Annuleren", callback_data="menu_products")]
            ]
            text = f"Weet je zeker dat je *{product['name']}* wilt kopen voor *€{product['price']:.2f}*?"
            await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        else:
            await query.edit_message_text("⚠️ Dit product bestaat niet meer.")

    elif action.startswith("confirm_"):
        product_id = action.split("_")[1]
        product = next((p for p in data["products"] if p["id"] == product_id), None)
        
        if product:
            order_id = str(uuid.uuid4())[:8]
            user_id = query.from_user.id
            
            # Sla order op
            order = {
                "order_id": order_id,
                "user_id": user_id,
                "product_id": product_id,
                "product_name": product['name'],
                "price": product['price'],
                "date": datetime.now().strftime("%Y-%m-%d %H:%M")
            }
            data["orders"].append(order)
            save_data(data)

            # Notificeer Admin (Optioneel maar slim)
            try:
                await context.bot.send_message(
                    chat_id=ADMIN_ID,
                    text=f"🔔 *Nieuwe Bestelling!*\nKlant: {query.from_user.mention_html()}\nProduct: {product['name']}\nPrijs: €{product['price']:.2f}",
                    parse_mode="HTML"
                )
            except Exception:
                pass # Negeer als admin notificatie faalt

            keyboard = [[InlineKeyboardButton("🔙 Terug naar Menu", callback_data="back_main")]]
            await query.edit_message_text(f"✅ *Bestelling Gelukt!*\n\nBedankt voor je aankoop van *{product['name']}*.\nJe Order ID is: `{order_id}`", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        
    elif action == "menu_myorders":
        user_id = query.from_user.id
        user_orders = [o for o in data["orders"] if o["user_id"] == user_id]
        
        if not user_orders:
            text = "📦 Je hebt nog geen bestellingen geplaatst."
        else:
            text = "📦 *Jouw Bestellingen:*\n\n"
            for o in user_orders:
                text += f"🔹 *{o['product_name']}* (€{o['price']:.2f})\n📅 {o['date']} | ID: `{o['order_id']}`\n\n"
        
        keyboard = [[InlineKeyboardButton("🔙 Terug", callback_data="back_main")]]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    elif action == "menu_support":
        keyboard = [[InlineKeyboardButton("🔙 Terug", callback_data="back_main")]]
        await query.edit_message_text("🎧 *Support*\n\nHeb je vragen of een probleem met je order? Stuur een berichtje naar @JouwAdminUsername.", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    elif action == "back_main":
        await start(update, context)

async def auto_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Slimme automatische replies voor standaard woorden"""
    text = update.message.text.lower()
    
    if "prijs" in text or "prijzen" in text:
        await update.message.reply_text("💡 Wil je onze prijzen zien? Gebruik het menu via /start en klik op '🛍️ Producten'.")
    elif "help" in text or "support" in text:
        await update.message.reply_text("🎧 Heb je hulp nodig? Neem contact op met de admin of typ /start voor het menu.")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log de error en voorkom crashes"""
    logger.error("Exception while handling an update:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text("⚠️ Er ging iets mis. Probeer het later opnieuw of typ /start.")

# --- MAIN ---
def main():
    if BOT_TOKEN == "JOUW_TELEGRAM_BOT_TOKEN_HIER":
        print("❌ FOUT: Vul eerst je BOT_TOKEN in bovenaan het script!")
        return

    # Bouw applicatie
    app = Application.builder().token(BOT_TOKEN).build()

    # Commands toevoegen
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("add", admin_add_product))
    app.add_handler(CommandHandler("orders", admin_orders))

    # Knoppen (CallbackQueries) afhandelen
    app.add_handler(CallbackQueryHandler(button_handler))

    # Berichten voor auto-reply (alleen tekst)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_reply))

    # Error handling
    app.add_error_handler(error_handler)

    print("🚀 Bot is gestart! Druk op CTRL+C om te stoppen.")
    app.run_polling()

if __name__ == "__main__":
    main()