from aiogram.types import User as TelegramUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.domain.models import User


async def upsert_user(session: AsyncSession, tg_user: TelegramUser) -> User:
    result = await session.execute(select(User).where(User.telegram_id == tg_user.id))
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            telegram_id=tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name or "",
            last_name=tg_user.last_name,
        )
        session.add(user)
        await session.flush()
        return user

    user.username = tg_user.username
    user.first_name = tg_user.first_name or ""
    user.last_name = tg_user.last_name
    await session.flush()
    return user


async def find_user_by_username(session: AsyncSession, username: str) -> User | None:
    normalized = username.strip().removeprefix("@").lower()
    if not normalized:
        return None
    result = await session.execute(select(User).where(User.username.ilike(normalized)))
    return result.scalar_one_or_none()
