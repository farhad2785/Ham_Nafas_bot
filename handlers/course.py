import math
from pathlib import Path

import aiohttp
from aiogram import F, Router, types
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import (
    DailyMessage,
    MediaItem,
    User,
    UserDailyResponse,
    UserMediaView,
)
from handlers.surveys import check_and_enforce_post_surveys
from keyboards.inline import (
    MEDIA_TYPE_ICONS,
    course_menu_kb,
    media_list_kb,
    message_feedback_kb,
    message_question_kb,
    message_reference_kb,
    message_review_kb,
    messages_list_kb,
)

router = Router()

COURSE_MENU_TEXT = (
    "📚 به بخش محتوای توانمندسازی دوره «همراه مراقب» خوش آمدید!\n\n"
    "لطفاً یکی از بخش‌های زیر را انتخاب کنید:"
)

PAGE_SIZE = 10

_NUM_EMOJIS = {
    1: "1️⃣",
    2: "2️⃣",
    3: "3️⃣",
    4: "4️⃣",
    5: "5️⃣",
    6: "6️⃣",
    7: "7️⃣",
    8: "8️⃣",
    9: "9️⃣",
}


async def _ensure_user_exists(session: AsyncSession, bale_id: int) -> None:
    user = await session.get(User, bale_id)
    if not user:
        session.add(User(bale_id=bale_id))
        await session.flush()


async def _record_media_view(session: AsyncSession, user_id: int, media_id: str) -> None:
    await _ensure_user_exists(session, user_id)
    existing = await session.scalar(
        select(UserMediaView).where(
            UserMediaView.user_id == user_id,
            UserMediaView.media_id == media_id,
        )
    )
    if not existing:
        session.add(UserMediaView(user_id=user_id, media_id=media_id))
        await session.commit()


def _bale_media_kind(media_type: str) -> str:
    if media_type == "podcast":
        return "audio"
    if media_type == "video":
        return "video"
    return "document"


async def _send_media_item(
    callback: types.CallbackQuery,
    session: AsyncSession,
    item: MediaItem,
) -> bool:
    """ارسال فایل رسانه‌ای از طریق bale_file_id ذخیره‌شده در دیتابیس یا آپلود و ذخیره آن."""
    bale_kind = _bale_media_kind(item.media_type)
    icon = MEDIA_TYPE_ICONS.get(item.media_type, "📄")
    caption = f"{icon} *{item.title}*"
    if item.description:
        caption += f"\n{item.description}"

    if item.bale_file_id:
        try:
            if bale_kind == "audio":
                await callback.message.answer_audio(
                    audio=item.bale_file_id,
                    title=item.title,
                    caption=caption,
                )
            elif bale_kind == "video":
                await callback.message.answer_video(
                    video=item.bale_file_id,
                    caption=caption,
                )
            else:
                await callback.message.answer_document(
                    document=item.bale_file_id,
                    caption=caption,
                )
            await _record_media_view(session, callback.from_user.id, item.id)
            return True
        except Exception as e:
            print(f"⚠️ Cached bale_file_id failed for {item.id}, re-uploading: {e}")

    if not item.file_path:
        await callback.message.answer("⚠️ فایل این منبع هنوز در سرور قرار داده نشده است.")
        return False

    file_path = Path(item.file_path)
    if not file_path.is_file():
        await callback.message.answer("⚠️ فایل این منبع هنوز در سرور قرار داده نشده است.")
        return False

    endpoints = {
        "audio": ("sendAudio", "audio/mp4" if file_path.suffix.lower() == ".m4a" else "audio/mpeg"),
        "video": ("sendVideo", "video/mp4"),
        "document": ("sendDocument", "application/pdf"),
    }
    endpoint, content_type = endpoints[bale_kind]

    form = aiohttp.FormData()
    form.add_field("chat_id", str(callback.message.chat.id))
    form.add_field("caption", caption)
    if bale_kind == "audio" and item.title:
        form.add_field("title", item.title)

    with open(file_path, "rb") as media_file:
        form.add_field(bale_kind, media_file, filename=file_path.name, content_type=content_type)
        async with aiohttp.ClientSession() as http_session:
            async with http_session.post(
                f"https://tapi.bale.ai/bot{callback.bot.token}/{endpoint}",
                data=form,
                timeout=aiohttp.ClientTimeout(total=300),
            ) as resp:
                data = await resp.json()

    if data.get("ok"):
        file_id = (data.get("result", {}).get(bale_kind) or {}).get("file_id")
        if file_id:
            item.bale_file_id = file_id
            await session.commit()
        await _record_media_view(session, callback.from_user.id, item.id)
        return True

    print(f"❌ Bale {endpoint} error for {item.id}: {data}")
    await callback.message.answer("⚠️ خطا در ارسال فایل. لطفاً چند دقیقه دیگر دوباره تلاش کنید.")
    return False


async def _get_active_media_by_type(session: AsyncSession, media_type: str) -> list[MediaItem]:
    result = await session.scalars(
        select(MediaItem)
        .where(MediaItem.media_type == media_type, MediaItem.is_active.is_(True))
        .order_by(MediaItem.sort_order.asc(), MediaItem.id.asc())
    )
    return list(result)


async def _get_reference_media_items(session: AsyncSession, media_ids: list[str] | None) -> list[MediaItem]:
    if not media_ids:
        return []
    result = await session.scalars(
        select(MediaItem)
        .where(MediaItem.id.in_(media_ids), MediaItem.is_active.is_(True))
        .order_by(MediaItem.sort_order.asc(), MediaItem.id.asc())
    )
    items_by_id = {m.id: m for m in result}
    return [items_by_id[mid] for mid in media_ids if mid in items_by_id]


async def _get_user_progress(
    session: AsyncSession,
    user_id: int,
) -> tuple[list[DailyMessage], dict[int, UserDailyResponse], int | None]:
    all_days = list(
        await session.scalars(
            select(DailyMessage)
            .where(DailyMessage.is_active.is_(True))
            .order_by(DailyMessage.day.asc())
        )
    )
    responses = list(
        await session.scalars(
            select(UserDailyResponse).where(UserDailyResponse.user_id == user_id)
        )
    )
    answered_map = {r.day: r for r in responses}
    next_day = next((d.day for d in all_days if d.day not in answered_map), None)
    return all_days, answered_map, next_day


async def _get_viewed_media_ids(session: AsyncSession, user_id: int) -> set[str]:
    rows = await session.scalars(
        select(UserMediaView.media_id).where(UserMediaView.user_id == user_id)
    )
    return set(rows)


def _format_feedback_for_response(
    day_msg: DailyMessage,
    selected_option: int,
) -> tuple[bool | None, str, str]:
    if day_msg.correct_option is not None:
        is_correct = selected_option == day_msg.correct_option
        if is_correct:
            return True, "✅ *پاسخ درست!*", day_msg.feedback_correct or "آفرین؛ پاسخ شما درست است."
        return False, "❌ *پاسخ نادرست*", day_msg.feedback_incorrect or "پاسخ انتخابی مناسب نیست."
    return None, "💡 *پاسخ شما ثبت شد*", day_msg.feedback_neutral or "سپاس از پاسخ شما."


async def _build_course_menu_text(session: AsyncSession, user_id: int) -> str:
    active_media = list(
        await session.scalars(select(MediaItem).where(MediaItem.is_active.is_(True)))
    )
    viewed_ids = await _get_viewed_media_ids(session, user_id)
    all_days, answered_map, _ = await _get_user_progress(session, user_id)

    def _count(mtype: str) -> tuple[int, int]:
        ids = [m.id for m in active_media if m.media_type == mtype]
        return sum(1 for mid in ids if mid in viewed_ids), len(ids)

    b_done, b_total = _count("booklet")
    p_done, p_total = _count("podcast")
    v_done, v_total = _count("video")
    m_done, m_total = len(answered_map), len(all_days)

    def _badge(done: int, total: int) -> str:
        return " ✅" if total > 0 and done >= total else ""

    return (
        "📚 به بخش محتوای توانمندسازی دوره «همراه مراقب» خوش آمدید!\n\n"
        "📊 *پیشرفت شما در دوره:*\n"
        f"• 📘 کتابچه: {b_done} از {b_total}{_badge(b_done, b_total)}\n"
        f"• 🎙 پادکست‌ها: {p_done} از {p_total}{_badge(p_done, p_total)}\n"
        f"• 🎬 فیلم‌ها: {v_done} از {v_total}{_badge(v_done, v_total)}\n"
        f"• 💬 پیام‌ها: {m_done} از {m_total}{_badge(m_done, m_total)}\n\n"
        "لطفاً یکی از بخش‌های زیر را انتخاب کنید:"
    )


# ==========================================
# منوی اصلی دوره و منابع رسانه‌ای داینامیک
# ==========================================

@router.callback_query(F.data == "start_course")
async def process_start_course(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    menu_text = await _build_course_menu_text(session, callback.from_user.id)
    await callback.message.answer(
        menu_text,
        reply_markup=course_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_course_menu")
async def process_back_to_course_menu(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    menu_text = await _build_course_menu_text(session, callback.from_user.id)
    await callback.message.edit_text(
        menu_text,
        reply_markup=course_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "course_podcasts")
async def process_course_podcasts(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    items = await _get_active_media_by_type(session, "podcast")
    if not items:
        await callback.answer("⚠️ در حال حاضر پادکستی در سیستم ثبت نشده است.", show_alert=True)
        return

    viewed_ids = await _get_viewed_media_ids(session, callback.from_user.id)
    await callback.message.edit_text(
        "🎙 *بخش پادکست‌ها*\n\nلطفاً پادکست مورد نظر خود را انتخاب کنید:",
        reply_markup=media_list_kb(items, viewed_media_ids=viewed_ids),
    )
    await callback.answer()


@router.callback_query(F.data == "course_videos")
async def process_course_videos(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    items = await _get_active_media_by_type(session, "video")
    if not items:
        await callback.answer("⚠️ در حال حاضر فیلم آموزشی در سیستم ثبت نشده است.", show_alert=True)
        return

    viewed_ids = await _get_viewed_media_ids(session, callback.from_user.id)
    await callback.message.edit_text(
        "🎬 *بخش فیلم‌ها*\n\nلطفاً فیلم آموزشی مورد نظر خود را انتخاب کنید:",
        reply_markup=media_list_kb(items, viewed_media_ids=viewed_ids),
    )
    await callback.answer()


@router.callback_query(F.data == "course_booklet")
async def process_course_booklet(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    items = await _get_active_media_by_type(session, "booklet")
    if not items:
        await callback.answer("⚠️ در حال حاضر کتابچه‌ای در سیستم ثبت نشده است.", show_alert=True)
        return

    # اگر بیش از یک کتابچه در دیتابیس باشد منوی داینامیک نمایش داده می‌شود، در غیر این صورت مستقیم ارسال می‌شود
    if len(items) == 1:
        await callback.answer("⏳ در حال ارسال کتابچه...")
        if await _send_media_item(callback, session, items[0]):
            await check_and_enforce_post_surveys(
                callback.message, state, session, callback.from_user.id, just_finished=True
            )
        return

    viewed_ids = await _get_viewed_media_ids(session, callback.from_user.id)
    await callback.message.edit_text(
        "📘 *بخش کتابچه‌ها*\n\nلطفاً کتابچه مورد نظر خود را انتخاب کنید:",
        reply_markup=media_list_kb(items, viewed_media_ids=viewed_ids),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("media:"))
async def process_send_media(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    media_id = callback.data.split(":", 1)[1]
    item = await session.get(MediaItem, media_id)
    if not item or not item.is_active:
        await callback.answer("⚠️ این منبع دیگر در دسترس نیست.", show_alert=True)
        return

    labels = {"podcast": "پادکست", "video": "فیلم", "booklet": "کتابچه"}
    label = labels.get(item.media_type, "فایل")
    await callback.answer(f"⏳ در حال ارسال {label}...")
    if await _send_media_item(callback, session, item):
        await check_and_enforce_post_surveys(
            callback.message, state, session, callback.from_user.id, just_finished=True
        )


@router.callback_query(F.data.startswith("ref_media:"))
async def process_send_reference_media(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    parts = callback.data.split(":", 2)
    if len(parts) != 3:
        await callback.answer()
        return
    media_id = parts[2]
    item = await session.get(MediaItem, media_id)
    if not item or not item.is_active:
        await callback.answer("⚠️ این مرجع دیگر در دسترس نیست.", show_alert=True)
        return

    labels = {"podcast": "پادکست", "video": "فیلم", "booklet": "کتابچه"}
    label = labels.get(item.media_type, "فایل")
    await callback.answer(f"⏳ در حال ارسال {label} مرجع...")
    if await _send_media_item(callback, session, item):
        await check_and_enforce_post_surveys(
            callback.message, state, session, callback.from_user.id, just_finished=True
        )


# ==========================================
# بخش پیام‌های ۴۰ روزه (سوال‌محور با پیش‌نیاز مرجع)
# ==========================================

async def _render_messages_page(
    callback: types.CallbackQuery,
    session: AsyncSession,
    page: int | None = None,
) -> None:
    user_id = callback.from_user.id
    all_days, answered_map, next_day = await _get_user_progress(session, user_id)

    if not all_days:
        await callback.answer("⚠️ در حال حاضر پیامی در سیستم ثبت نشده است.", show_alert=True)
        return

    total_days = len(all_days)
    total_pages = max(1, math.ceil(total_days / PAGE_SIZE))

    if page is None:
        if next_day is not None:
            idx = next((i for i, d in enumerate(all_days) if d.day == next_day), 0)
            page = (idx // PAGE_SIZE) + 1
        else:
            page = 1

    page = max(1, min(page, total_pages))
    start = (page - 1) * PAGE_SIZE
    page_days = all_days[start : start + PAGE_SIZE]

    answered_count = len(answered_map)
    if next_day is None:
        status_line = "🎉 شما با موفقیت همه پیام‌های دوره را تکمیل کرده‌اید! می‌توانید پیام‌های قبلی را مرور کنید."
    else:
        status_line = (
            f"🔓 پیام فعلی شما: *روز {next_day}*\n"
            "پاسخ‌دهی به سوال هر روز برای باز شدن روز بعدی الزامی است."
        )

    text = (
        "💬 *پیام‌های آموزشی ۴۰ روزه*\n\n"
        f"📊 پیشرفت شما: *{answered_count} از {total_days} روز*\n"
        f"{status_line}\n\n"
        "لطفاً روز مورد نظر را انتخاب کنید:"
    )

    await callback.message.edit_text(
        text,
        reply_markup=messages_list_kb(
            days=page_days,
            answered_days=set(answered_map.keys()),
            next_day=next_day,
            page=page,
            total_pages=total_pages,
        ),
    )


@router.callback_query(F.data == "course_messages")
async def process_course_messages(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    if await check_and_enforce_post_surveys(callback.message, state, session, callback.from_user.id):
        await callback.answer("📝 لطفاً ابتدا پرسشنامه‌های پس‌آزمون را تکمیل کنید.", show_alert=True)
        return
    await _render_messages_page(callback, session, page=None)
    await callback.answer()


@router.callback_query(F.data.startswith("msg_page:"))
async def process_messages_page(callback: types.CallbackQuery, session: AsyncSession):
    try:
        page = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    await _render_messages_page(callback, session, page=page)
    await callback.answer()


@router.callback_query(F.data == "msg_noop")
async def process_msg_noop(callback: types.CallbackQuery):
    await callback.answer()


async def _show_review_screen(
    callback: types.CallbackQuery,
    session: AsyncSession,
    day_msg: DailyMessage,
    response: UserDailyResponse,
) -> None:
    ref_media = await _get_reference_media_items(session, day_msg.media_ids)
    _, status_header, feedback_text = _format_feedback_for_response(day_msg, response.selected_option)
    chosen_text = response.selected_option_text or (
        day_msg.options[response.selected_option - 1]
        if 1 <= response.selected_option <= len(day_msg.options)
        else str(response.selected_option)
    )

    text = (
        f"✅ *مرور پیام روز {day_msg.day}: {day_msg.title}*\n\n"
        f"{day_msg.message}\n\n"
        f"❓ *سوال:* {day_msg.question}\n"
        f"📝 *پاسخ شما:* {chosen_text}\n\n"
        f"{status_header}\n{feedback_text}"
    )
    if day_msg.reference:
        text += f"\n\n📚 *مرجع:* {day_msg.reference}"

    await callback.message.edit_text(
        text,
        reply_markup=message_review_kb(day_msg.day, ref_media),
    )


@router.callback_query(F.data.startswith("msg_day:"))
async def process_open_day(callback: types.CallbackQuery, session: AsyncSession):
    try:
        day_num = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return

    user_id = callback.from_user.id
    all_days, answered_map, next_day = await _get_user_progress(session, user_id)
    day_msg = next((d for d in all_days if d.day == day_num), None)
    if not day_msg:
        await callback.answer("⚠️ پیام این روز یافت نشد.", show_alert=True)
        return

    # اگر قبلاً پاسخ داده شده، صفحه مرور نمایش داده می‌شود
    if day_num in answered_map:
        await _show_review_screen(callback, session, day_msg, answered_map[day_num])
        await callback.answer()
        return

    # اگر هنوز به این روز نرسیده، قفل است
    if next_day is not None and day_num != next_day:
        await callback.answer(
            f"🔒 لطفاً ابتدا به پیام روز {next_day} پاسخ دهید تا روزهای بعدی باز شوند.",
            show_alert=True,
        )
        return

    # صفحه پیش‌نیاز (اطلاع‌رسانی مرجع قبل از نمایش پیام و سوال)
    ref_media = await _get_reference_media_items(session, day_msg.media_ids)
    viewed_ids = await _get_viewed_media_ids(session, user_id)

    lines = [
        f"📅 *روز {day_msg.day} از {len(all_days)}: {day_msg.title}*",
        "",
        "📚 *پیش‌نیاز پیش از مشاهده پیام امروز:*",
    ]
    if day_msg.reference:
        lines.append(f"• {day_msg.reference}")
    if ref_media:
        lines.append("")
        lines.append("📎 *منابع مرتبط (از دکمه‌های زیر قابل دریافت است):*")
        for m in ref_media:
            icon = MEDIA_TYPE_ICONS.get(m.media_type, "📄")
            seen_note = " (مشاهده‌شده ✅)" if m.id in viewed_ids else ""
            lines.append(f"• {icon} {m.title}{seen_note}")

    lines.extend([
        "",
        "⚠️ *لطفاً ابتدا مرجع‌های بالا را مطالعه یا تماشا کنید* و سپس دکمه مشاهده پیام و سوال را بزنید.",
        "📌 توجه: پاسخ‌دهی به سوال هر روز برای باز شدن روزهای بعدی *الزامی* است.",
    ])

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=message_reference_kb(day_msg.day, ref_media, viewed_ids),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("msg_show:"))
async def process_show_day_question(callback: types.CallbackQuery, session: AsyncSession):
    try:
        day_num = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return

    user_id = callback.from_user.id
    all_days, answered_map, next_day = await _get_user_progress(session, user_id)
    day_msg = next((d for d in all_days if d.day == day_num), None)
    if not day_msg:
        await callback.answer("⚠️ پیام این روز یافت نشد.", show_alert=True)
        return

    if day_num in answered_map:
        await _show_review_screen(callback, session, day_msg, answered_map[day_num])
        await callback.answer()
        return

    if next_day is not None and day_num != next_day:
        await callback.answer(
            f"🔒 لطفاً ابتدا به پیام روز {next_day} پاسخ دهید.",
            show_alert=True,
        )
        return

    options = day_msg.options or []
    options_lines = [
        f"{_NUM_EMOJIS.get(i, f'{i}.')} {opt}"
        for i, opt in enumerate(options, start=1)
    ]

    header = f"📅 *روز {day_msg.day} از {len(all_days)} — {day_msg.title}*"
    kind_line = f"🏷 *نوع:* {day_msg.kind}\n" if day_msg.kind else ""

    text = (
        f"{header}\n"
        f"{kind_line}\n"
        f"{day_msg.message}\n\n"
        f"❓ *سوال امروز:*\n{day_msg.question}\n\n"
        + "\n".join(options_lines)
        + "\n\n👇 لطفاً پاسخ خود را از دکمه‌های زیر انتخاب کنید (پاسخ‌دهی الزامی است):"
    )

    await callback.message.edit_text(
        text,
        reply_markup=message_question_kb(day_msg.day, options),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("msg_ans:"))
async def process_answer_day_question(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer()
        return

    try:
        day_num = int(parts[1])
        option_idx = int(parts[2])
    except ValueError:
        await callback.answer()
        return

    user_id = callback.from_user.id
    all_days, answered_map, next_day = await _get_user_progress(session, user_id)
    day_msg = next((d for d in all_days if d.day == day_num), None)
    if not day_msg:
        await callback.answer("⚠️ پیام این روز یافت نشد.", show_alert=True)
        return

    if day_num in answered_map:
        await callback.answer("شما قبلاً به پیام این روز پاسخ داده‌اید.", show_alert=False)
        await _show_review_screen(callback, session, day_msg, answered_map[day_num])
        return

    if next_day is not None and day_num != next_day:
        await callback.answer(
            f"🔒 لطفاً ابتدا به پیام روز {next_day} پاسخ دهید.",
            show_alert=True,
        )
        return

    options = day_msg.options or []
    if not (1 <= option_idx <= len(options)):
        await callback.answer("⚠️ گزینه انتخابی نامعتبر است.", show_alert=True)
        return

    selected_text = options[option_idx - 1]
    is_correct, status_header, feedback_text = _format_feedback_for_response(day_msg, option_idx)

    await _ensure_user_exists(session, user_id)
    session.add(
        UserDailyResponse(
            user_id=user_id,
            day=day_num,
            selected_option=option_idx,
            selected_option_text=selected_text,
            is_correct=is_correct,
        )
    )
    await session.commit()

    answered_map[day_num] = True  # type: ignore[assignment]
    new_next_day = next((d.day for d in all_days if d.day not in answered_map), None)

    text = (
        f"📅 *روز {day_msg.day} — {day_msg.title}*\n\n"
        f"📝 *پاسخ انتخابی شما:*\n{selected_text}\n\n"
        f"{status_header}\n{feedback_text}"
    )
    if new_next_day is None:
        text += "\n\n🎉 *تبریک! شما با موفقیت تمام پیام‌های دوره ۴۰ روزه را به پایان رساندید.*"

    await callback.message.edit_text(
        text,
        reply_markup=message_feedback_kb(day_num, new_next_day),
    )
    await callback.answer("✅ پاسخ شما ثبت شد.")
    if new_next_day is None:
        await check_and_enforce_post_surveys(
            callback.message, state, session, user_id, just_finished=True
        )
