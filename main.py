import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).with_name(".env"), override=True)

from highrise.__main__ import BotDefinition, main as highrise_main
from shoutcast_streamer import ShoutcastStreamer
from highrise_bot import DJBot


async def main():
    token = os.getenv("HIGHRISE_TOKEN", "").strip()
    room_id = os.getenv("HIGHRISE_ROOM_ID", "").strip()

    if not token or not room_id:
        print("ERROR: بيانات Highrise ناقصة")
        return

    streamer = ShoutcastStreamer()
    streamer.start()

    bot = DJBot(streamer)

    await highrise_main([
        BotDefinition(
            bot=bot,
            room_id=room_id,
            api_token=token,
        )
    ])


if __name__ == "__main__":
    asyncio.run(main())