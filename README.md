# Telegram Taskbot

Telegram bot for assigning recurring and one-off tasks inside a group.

## What v1 supports

- `/setup` in a Telegram group creates a workspace. The first Telegram group admin becomes owner.
- `/join` in a Telegram group registers the current member for assignee selection.
- `/sync` in a Telegram group syncs admins and posts a join button for regular members.
- `/start` in private chat registers the user.
- `/task` starts a private FSM for task creation.
- `/today` posts today's pending tasks in the group.
- `/summary` posts today's per-member done/pending table.
- `/done` lists tasks completed today and who completed them.
- Inline buttons on task messages: done, postpone, skip.
- Worker generates upcoming occurrences and sends reminders:
  - 1 hour before due time;
  - at due time;
  - every hour after due time until resolved.

## Local setup

1. Create a bot with `@BotFather` and copy the token.
2. Copy `.env.example` to `.env` and set `TELEGRAM_BOT_TOKEN`.
3. Start infrastructure:

```bash
docker compose up postgres redis
```

4. Run the bot and worker:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
taskbot-polling
taskbot-worker
```

For the first real group test, add the bot to a group, make it admin, run `/setup`,
then message the bot privately with `/start`.

Webhook mode is also available:

```bash
WEBHOOK_URL=https://your-domain.example/webhook taskbot-webhook
```

## Notes

- Production should use a webhook entrypoint instead of polling.
- Database tables are created automatically when `CREATE_SCHEMA_ON_START=true`; replace this
  with Alembic migrations before a serious production rollout.
- Telegram `chat_member` updates require the bot to be an admin and the update type to be enabled.
