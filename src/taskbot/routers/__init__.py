from aiogram import Dispatcher

from taskbot.routers import callbacks, group, membership, private


def include_routers(dispatcher: Dispatcher) -> None:
    dispatcher.include_router(membership.router)
    dispatcher.include_router(callbacks.router)
    dispatcher.include_router(private.router)
    dispatcher.include_router(group.router)
