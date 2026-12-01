"""Старт и справка."""

from __future__ import annotations

import logging
import os

from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message

from ..config import Settings
from ..db import Database
from ..keyboards import main_keyboard
from ..providers import ProviderRegistry
from ..service import ensure_active_chat

router = Router(name="common")
log = logging.getLogger(__name__)


def _provider_line(settings: Settings, key: str) -> str:
    provider = settings.provider(key)
    return provider.label if provider else key


async def run_start(message: Message, db: Database, settings: Settings) -> None:
    """Приветствие /start — общее для команды и кнопки «Начать заново»."""
    chat = await ensure_active_chat(db, message.from_user.id, settings)
    await message.answer(
        "Привет! Я твой личный ИИ-ассистент.\n\n"
        "Просто напиши сообщение — отвечу в текущем чате. "
        "У каждого чата своя история и память, так что темы не смешиваются.\n\n"
        f"Чат: «{chat.title}»\n"
        f"Модель: {_provider_line(settings, chat.provider)}\n\n"
        "Кнопки внизу: новый чат, список чатов, настройки.\n"
        "Полный список команд — /help",
        reply_markup=main_keyboard(),
    )


@router.message(CommandStart())
async def cmd_start(message: Message, db: Database, settings: Settings) -> None:
    await run_start(message, db, settings)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Что я умею:\n\n"
        "• Пиши любой текст — отвечу с учётом истории текущего чата.\n"
        "• Пришли фото или пересланный пост с фото — посмотрю и разберу.\n"
        "• Пересланный пост с видео: видео пропущу, а текст прочитаю.\n"
        "• Кинь ссылку на YouTube (можно Shorts) — посмотрю видео и перескажу.\n"
        "• Попроси «нарисуй …» или используй /image — пришлю картинку.\n"
        "• Попроси «сгенерируй видео …» или /video — пришлю короткий ролик.\n"
        "• Каждый чат помнит своё: можно вести несколько тем параллельно.\n"
        "• Длинные ответы приходят по мере генерации, не нужно ждать целиком.\n"
        "• 🎧 Кнопка «Сервисы»: найду и пришлю трек по названию или исполнителю.\n\n"
        "Команды:\n"
        "/new — новый чат\n"
        "/chats — список чатов\n"
        "/rename <название> — переименовать текущий чат\n"
        "/clear — очистить историю текущего чата\n"
        "/delete — удалить текущий чат\n"
        "/music <запрос> — найти и прислать трек\n"
        "/image <описание> — нарисовать картинку\n"
        "/video <описание> — сгенерировать короткое видео\n"
        "/settings — модель, DeepThink, веб-поиск\n"
        "/help — эта справка",
        reply_markup=main_keyboard(),
    )


@router.message(Command("dstoken"))
async def cmd_dstoken(
    message: Message,
    command: CommandObject,
    db: Database,
    registry: ProviderRegistry,
) -> None:
    """Секретная команда владельца: обновить токен DeepSeek без Render.

    Токен кладётся в базу (kv `deepseek_token`), подставляется в окружение и
    клиент DeepSeek пересобирается — новый токен работает сразу, без
    передеплоя. Без аргумента показывает, какой токен используется сейчас.
    """
    token = (command.args or "").strip()
    if not token:
        stored = (await db.kv_get("deepseek_token") or "").strip()
        current = os.environ.get("DEEPSEEK_TOKEN") or stored
        if current:
            where = "из базы" if current == stored else "из переменных окружения"
            await message.answer(
                f"DeepSeek-токен: {current[:8]}… (длина {len(current)}, {where}).\n"
                "Обновить: /dstoken <новый токен>"
            )
        else:
            await message.answer(
                "DeepSeek-токен не задан.\n"
                "Пришли /dstoken <токен> (или запусти scripts/ds_login.sh)."
            )
        return

    await db.kv_set("deepseek_token", token)
    os.environ["DEEPSEEK_TOKEN"] = token
    try:
        provider = registry.get("deepseek_web")
        reload_client = getattr(provider, "reload", None)
        if reload_client is not None:
            reload_client()
    except Exception:  # noqa: BLE001 — провайдер может быть не настроен
        log.exception("Не удалось пересобрать клиент DeepSeek")
    await message.answer(
        "✅ DeepSeek-токен обновлён и сохранён в базе — работает сразу.\n"
        "Если снова попросит войти, пришли новый токен так же."
    )
