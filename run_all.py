import asyncio
import logging
import os
from aiohttp import web

import Main as bot_core
import api_server


async def start_all() -> None:
    bot_core.init_db()
    bot_core.run_one_time_migrations()
    bot_core.rebuild_auto_emoji()
    bot_core.bot.session.middleware(bot_core.PremiumEmojiMiddleware())

    app = api_server.create_app()
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("Web App Server running on port %s", port)

    verifier_task = asyncio.create_task(bot_core.auto_verify_task())
    try:
        await bot_core.dp.start_polling(bot_core.bot)
    finally:
        verifier_task.cancel()
        await runner.cleanup()
        if bot_core._http_session and not bot_core._http_session.closed:
            await bot_core._http_session.close()
        await bot_core.bot.session.close()


if __name__ == "__main__":
    asyncio.run(start_all())
