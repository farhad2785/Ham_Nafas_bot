import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.engine import async_session, init_db
from database.models import DailyMessage, MediaItem

DEFAULT_CONTENT_PATH = Path(__file__).resolve().parent.parent / "data" / "course_content.json"


def _infer_media_type(media_id: str, explicit_type: str | None = None) -> str:
    if explicit_type:
        return explicit_type
    prefix = (media_id or "").upper()[:1]
    if prefix == "B":
        return "booklet"
    if prefix == "V":
        return "video"
    if prefix == "A":
        return "podcast"
    return "document"


async def seed_course_data(
    session: AsyncSession,
    content_path: Path = DEFAULT_CONTENT_PATH,
    force: bool = False,
) -> tuple[int, int]:
    """
    بارگذاری اولیه منابع رسانه‌ای و پیام‌های ۴۰ روزه در دیتابیس.
    به‌صورت پیش‌فرض فقط زمانی که جدول مربوطه خالی باشد اجرا می‌شود تا تغییرات دستی
    دیتابیس با ری‌استارت ربات بازنویسی نشوند.
    """
    if not content_path.is_file():
        raise FileNotFoundError(f"Course content file not found: {content_path}")

    with open(content_path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    media_inserted = 0
    days_inserted = 0

    existing_media_count = await session.scalar(select(func.count()).select_from(MediaItem)) or 0
    if force or existing_media_count == 0:
        for idx, item in enumerate(payload.get("media_registry", []), start=1):
            media_id = item["id"]
            media_type = _infer_media_type(media_id, item.get("media_type"))
            existing = await session.get(MediaItem, media_id)
            if existing:
                existing.media_type = media_type
                existing.title = item["title"]
                existing.description = item.get("description")
                existing.purpose = item.get("purpose")
                existing.status = item.get("status", "active")
                if item.get("file_path") is not None:
                    existing.file_path = item.get("file_path")
                if item.get("bale_file_id") is not None:
                    existing.bale_file_id = item.get("bale_file_id")
                existing.sort_order = item.get("sort_order", idx)
            else:
                session.add(
                    MediaItem(
                        id=media_id,
                        media_type=media_type,
                        title=item["title"],
                        description=item.get("description"),
                        purpose=item.get("purpose"),
                        status=item.get("status", "active"),
                        file_path=item.get("file_path"),
                        bale_file_id=item.get("bale_file_id"),
                        sort_order=item.get("sort_order", idx),
                        is_active=item.get("is_active", True),
                    )
                )
                media_inserted += 1

    existing_days_count = await session.scalar(select(func.count()).select_from(DailyMessage)) or 0
    if force or existing_days_count == 0:
        for item in payload.get("days", []):
            day_num = int(item["day"])
            existing = await session.get(DailyMessage, day_num)
            if existing:
                existing.title = item["title"]
                existing.need_ids = item.get("need_ids", [])
                existing.kind = item.get("kind")
                existing.message = item["message"]
                existing.question = item["question"]
                existing.options = item.get("options", [])
                existing.correct_option = item.get("correct_option")
                existing.feedback_correct = item.get("feedback_correct")
                existing.feedback_incorrect = item.get("feedback_incorrect")
                existing.feedback_neutral = item.get("feedback_neutral")
                existing.reference = item.get("reference")
                existing.role = item.get("role")
                existing.media_ids = item.get("media_ids", [])
            else:
                session.add(
                    DailyMessage(
                        day=day_num,
                        title=item["title"],
                        need_ids=item.get("need_ids", []),
                        kind=item.get("kind"),
                        message=item["message"],
                        question=item["question"],
                        options=item.get("options", []),
                        correct_option=item.get("correct_option"),
                        feedback_correct=item.get("feedback_correct"),
                        feedback_incorrect=item.get("feedback_incorrect"),
                        feedback_neutral=item.get("feedback_neutral"),
                        reference=item.get("reference"),
                        role=item.get("role"),
                        media_ids=item.get("media_ids", []),
                        is_active=item.get("is_active", True),
                    )
                )
                days_inserted += 1

    await session.commit()
    return media_inserted, days_inserted


async def seed_if_empty() -> None:
    force = os.getenv("FORCE_SEED", "").strip().lower() in ("1", "true", "yes", "on")
    async with async_session() as session:
        media_inserted, days_inserted = await seed_course_data(session, force=force)
        if force:
            print(f"✅ Force-synced course data from JSON ({media_inserted} new media, {days_inserted} new days).")
        elif media_inserted or days_inserted:
            print(f"✅ Seeded course data: {media_inserted} media items, {days_inserted} daily messages.")


async def _cli_main() -> None:
    force = "--force" in sys.argv
    await init_db()
    async with async_session() as session:
        media_inserted, days_inserted = await seed_course_data(session, force=force)
    print(f"✅ Seed complete (force={force}): {media_inserted} new media items, {days_inserted} new daily messages.")


if __name__ == "__main__":
    asyncio.run(_cli_main())
