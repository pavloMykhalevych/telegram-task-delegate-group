from aiogram import F, Router
from aiogram.types import ChatMemberUpdated
from sqlalchemy.ext.asyncio import AsyncSession

from taskbot.repositories.workspaces import sync_chat_member

router = Router(name="membership")


@router.chat_member()
async def member_updated(
    event: ChatMemberUpdated,
    session: AsyncSession,
) -> None:
    active_statuses = {"creator", "administrator", "member", "restricted"}
    is_active = event.new_chat_member.status in active_statuses
    await sync_chat_member(
        session,
        chat=event.chat,
        tg_user=event.new_chat_member.user,
        is_active=is_active,
    )


@router.my_chat_member(F.chat.type.in_({"group", "supergroup"}))
async def bot_membership_updated(event: ChatMemberUpdated) -> None:
    # The /setup command remains the explicit point where we create a workspace.
    return None
