import logging
import os

from dotenv import load_dotenv
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from countries_api import CountriesAPI, CountryAPIError
from database import Database

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

api = CountriesAPI()
db = Database("worldinfo.db")

MENU = [
    [KeyboardButton("🔎 Найти страну"), KeyboardButton("🏙 Поиск по столице")],
    [KeyboardButton("🌍 Поиск по региону"), KeyboardButton("⭐ Избранное")],
    [KeyboardButton("⚙ Настройки"), KeyboardButton("ℹ Помощь")],
]


def main_keyboard():
    return ReplyKeyboardMarkup(MENU, resize_keyboard=True)


def format_country(country: dict, show_flags: bool = True) -> str:
    name = country.get("name", {}).get("common", "Неизвестно")
    official = country.get("name", {}).get("official", "Не указано")
    capital = ", ".join(country.get("capital") or []) or "Не указана"
    region = country.get("region", "Не указан")
    subregion = country.get("subregion", "Не указан")
    population = country.get("population")
    area = country.get("area")
    currencies = country.get("currencies") or {}
    languages = country.get("languages") or {}
    flag = country.get("flag", "")

    currency_text = ", ".join(
        f"{item.get('name', code)} ({item.get('symbol', '')})"
        for code, item in currencies.items()
    ) or "Не указана"
    language_text = ", ".join(languages.values()) or "Не указаны"

    lines = [
        f"{flag} <b>{name}</b>" if show_flags and flag else f"<b>{name}</b>",
        f"<b>Официальное название:</b> {official}",
        f"<b>Столица:</b> {capital}",
        f"<b>Регион:</b> {region}",
        f"<b>Субрегион:</b> {subregion}",
        f"<b>Население:</b> {population:,}".replace(",", " ") if isinstance(population, int) else "<b>Население:</b> нет данных",
        f"<b>Площадь:</b> {area:,.0f} км²".replace(",", " ") if isinstance(area, (int, float)) else "<b>Площадь:</b> нет данных",
        f"<b>Валюта:</b> {currency_text}",
        f"<b>Языки:</b> {language_text}",
        f"<b>Код страны:</b> {country.get('cca2', '—')} / {country.get('cca3', '—')}",
    ]
    return "\n".join(lines)


async def send_country(update: Update, country: dict):
    user_id = update.effective_user.id
    show_flags = db.get_show_flags(user_id)
    name = country.get("name", {}).get("common", "Unknown")
    code = country.get("cca3", "")
    keyboard = []
    if code:
        keyboard.append([InlineKeyboardButton(
            "⭐ Добавить в избранное",
            callback_data=f"fav:add:{code}",
        )])
    maps_url = country.get("maps", {}).get("googleMaps")
    if maps_url:
        keyboard.append([InlineKeyboardButton("🗺 Открыть на карте", url=maps_url)])
    await update.effective_message.reply_text(
        format_country(country, show_flags),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None,
        disable_web_page_preview=True,
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.ensure_user(update.effective_user.id)
    await update.message.reply_text(
        "Здравствуйте! Я <b>WorldInfoBot</b> 🌍\n"
        "Помогу найти сведения о странах мира.\n\n"
        "Выберите действие в меню или отправьте /help.",
        parse_mode="HTML",
        reply_markup=main_keyboard(),
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "<b>Возможности WorldInfoBot</b>\n\n"
        "🔎 Найти страну — поиск по названию.\n"
        "🏙 Поиск по столице — поиск страны по столице.\n"
        "🌍 Поиск по региону — Европа, Азия, Африка и другие.\n"
        "⭐ Избранное — сохранённые страны.\n"
        "⚙ Настройки — включение и отключение флагов.\n\n"
        "Команды:\n/start — главное меню\n/help — справка\n/cancel — отменить текущий поиск\n/flags — изменить отображение флагов"
    )
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=main_keyboard())


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("mode", None)
    await update.message.reply_text("Действие отменено.", reply_markup=main_keyboard())


async def flags_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    new_value = not db.get_show_flags(user_id)
    db.set_show_flags(user_id, new_value)
    status = "включено" if new_value else "отключено"
    await update.message.reply_text(
        f"Отображение флагов {status}. Настройка сохранена.",
        reply_markup=main_keyboard(),
    )


async def show_favorites(update: Update, user_id: int):
    favorites = db.get_favorites(user_id)
    if not favorites:
        await update.effective_message.reply_text(
            "В избранном пока нет стран. Найдите страну и нажмите «Добавить в избранное».",
            reply_markup=main_keyboard(),
        )
        return
    text = "<b>⭐ Ваше избранное:</b>\n\n" + "\n".join(
        f"• {name} ({code})" for code, name in favorites
    )
    await update.effective_message.reply_text(text, parse_mode="HTML", reply_markup=main_keyboard())


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()

    if text == "ℹ Помощь":
        await help_command(update, context)
        return
    if text == "⭐ Избранное":
        await show_favorites(update, user_id)
        return
    if text == "⚙ Настройки":
        enabled = db.get_show_flags(user_id)
        status = "включено" if enabled else "отключено"
        await update.message.reply_text(
            f"Настройки пользователя:\nОтображение флагов: {status}\n"
            "Команда /flags переключает эту настройку.",
            reply_markup=main_keyboard(),
        )
        return
    if text == "🔎 Найти страну":
        context.user_data["mode"] = "country"
        await update.message.reply_text("Введите название страны. Например: Japan.")
        return
    if text == "🏙 Поиск по столице":
        context.user_data["mode"] = "capital"
        await update.message.reply_text("Введите название столицы. Например: Tokyo.")
        return
    if text == "🌍 Поиск по региону":
        context.user_data["mode"] = "region"
        await update.message.reply_text(
            "Введите регион: Africa, Americas, Asia, Europe или Oceania."
        )
        return

    mode = context.user_data.pop("mode", None)
    if not mode:
        await update.message.reply_text(
            "Выберите действие в меню или отправьте /help.",
            reply_markup=main_keyboard(),
        )
        return

    try:
        if mode == "country":
            countries = await api.search_by_name(text)
        elif mode == "capital":
            countries = await api.search_by_capital(text)
        else:
            countries = await api.search_by_region(text)

        if not countries:
            await update.message.reply_text("Ничего не найдено. Проверьте запрос.")
            return


        for country in countries[:5]:
            await send_country(update, country)

        if len(countries) > 5:
            await update.message.reply_text(
                f"Найдено результатов: {len(countries)}. Показаны первые 5."
            )
    except CountryAPIError as error:
        logger.warning("API error for user %s: %s", user_id, error)
        await update.message.reply_text(
            "Не удалось получить данные от сервиса стран. "
            "Попробуйте позже или проверьте подключение к интернету."
        )
    except Exception:
        logger.exception("Unexpected error while handling user input")
        await update.message.reply_text(
            "Произошла непредвиденная ошибка. Попробуйте ещё раз."
        )


async def favorite_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    if len(parts) != 3:
        return
    action, code = parts[1], parts[2]

    if action == "add":
        try:
            countries = await api.search_by_code(code)
            if not countries:
                await query.message.reply_text("Не удалось найти страну для сохранения.")
                return
            country = countries[0]
            name = country.get("name", {}).get("common", code)
            db.add_favorite(update.effective_user.id, code, name)
            await query.message.reply_text(f"⭐ {name} добавлена в избранное.")
        except CountryAPIError:
            await query.message.reply_text("Не удалось сохранить страну. Попробуйте позже.")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Unhandled bot exception", exc_info=context.error)


def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "Не найден BOT_TOKEN. Создайте файл .env и добавьте BOT_TOKEN=ваш_токен"
        )

    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("cancel", cancel))
    application.add_handler(CommandHandler("flags", flags_command))
    application.add_handler(CallbackQueryHandler(favorite_callback, pattern=r"^fav:"))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    application.add_error_handler(error_handler)

    logger.info("WorldInfoBot is starting")
    application.run_polling()


if __name__ == "__main__":
    main()
