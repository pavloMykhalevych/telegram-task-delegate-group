from aiogram import Bot
from aiogram.types import Chat, User as TelegramUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from taskbot.core.config import Settings
from taskbot.domain.enums import Role
from taskbot.domain.models import Membership, User, Workspace
from taskbot.repositories.users import upsert_user


async def user_is_chat_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    return member.status in {"creator", "administrator"}


async def setup_workspace(
    session: AsyncSession,
    *,
    settings: Settings,
    chat: Chat,
    owner: User,
) -> tuple[Workspace, bool]:
    result = await session.execute(
        select(Workspace).where(Workspace.telegram_chat_id == chat.id)
    )
    workspace = result.scalar_one_or_none()
    created = workspace is None

    if workspace is None:
        workspace = Workspace(
            telegram_chat_id=chat.id,
            title=chat.title or "Telegram group",
            timezone=settings.default_timezone,
            owner_user_id=owner.id,
        )
        session.add(workspace)
        await session.flush()
    else:
        workspace.title = chat.title or workspace.title
        workspace.timezone = settings.default_timezone

    await ensure_membership(session, workspace=workspace, user=owner, role=Role.OWNER)
    return workspace, created


async def ensure_membership(
    session: AsyncSession,
    *,
    workspace: Workspace,
    user: User,
    role: Role = Role.MEMBER,
    is_active: bool = True,
) -> Membership:
    result = await session.execute(
        select(Membership).where(
            Membership.workspace_id == workspace.id,
            Membership.user_id == user.id,
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        membership = Membership(
            workspace_id=workspace.id,
            user_id=user.id,
            role=role,
            is_active=is_active,
        )
        session.add(membership)
    else:
        if membership.role != Role.OWNER or role == Role.OWNER:
            membership.role = role
        membership.is_active = is_active
    await session.flush()
    return membership


async def get_workspace_by_chat_id(session: AsyncSession, chat_id: int) -> Workspace | None:
    result = await session.execute(
        select(Workspace).where(Workspace.telegram_chat_id == chat_id)
    )
    return result.scalar_one_or_none()


async def get_workspace_by_id(session: AsyncSession, workspace_id: str) -> Workspace | None:
    return await session.get(Workspace, workspace_id)


async def list_workspaces(session: AsyncSession) -> list[Workspace]:
    result = await session.execute(select(Workspace).order_by(Workspace.created_at))
    return list(result.scalars().all())


async def list_user_workspaces(session: AsyncSession, user: User) -> list[Workspace]:
    result = await session.execute(
        select(Workspace)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id, Membership.is_active.is_(True))
        .order_by(Workspace.title)
    )
    return list(result.scalars().all())


async def get_membership(
    session: AsyncSession, *, workspace_id: str, user_id: str
) -> Membership | None:
    result = await session.execute(
        select(Membership).where(
            Membership.workspace_id == workspace_id,
            Membership.user_id == user_id,
            Membership.is_active.is_(True),
        )
    )
    return result.scalar_one_or_none()


async def list_workspace_members(session: AsyncSession, workspace_id: str) -> list[Membership]:
    result = await session.execute(
        select(Membership)
        .options(selectinload(Membership.user))
        .where(Membership.workspace_id == workspace_id, Membership.is_active.is_(True))
        .order_by(Membership.role, Membership.created_at)
    )
    return list(result.scalars().all())


async def sync_chat_member(
    session: AsyncSession,
    *,
    chat: Chat,
    tg_user: TelegramUser,
    is_active: bool,
) -> None:
    workspace = await get_workspace_by_chat_id(session, chat.id)
    if workspace is None:
        return
    user = await upsert_user(session, tg_user)
    await ensure_membership(
        session,
        workspace=workspace,
        user=user,
        role=Role.MEMBER,
        is_active=is_active,
    )
