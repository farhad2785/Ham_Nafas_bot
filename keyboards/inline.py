from typing import Sequence
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

MEDIA_TYPE_ICONS = {
    "booklet": "📘",
    "video": "🎬",
    "podcast": "🎧",
}


def start_registration_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 شروع ثبت‌نام", callback_data="start_registration")]
    ])


def survey_keyboard(base_url: str, bale_id: int, survey_step: int):
    # چسباندن bale_id به انتهای لینک پرسیان
    dynamic_url = f"{base_url}?bale_id={bale_id}"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 ورود به فرم پرسشنامه", url=dynamic_url)],
        # در بخش callback_data شماره مرحله پرسشنامه را می‌فرستیم تا بدانیم کدام فرم باید چک شود
        [InlineKeyboardButton(text="✅ پرسشنامه را تکمیل کردم", callback_data=f"check_survey_{survey_step}")]
    ])
    return kb


def post_survey_keyboard(base_url: str, bale_id: int, survey_step: int):
    """کیبورد پرسشنامه پس‌آزمون (پس از اتمام کامل آموزش‌ها)."""
    dynamic_url = f"{base_url}?bale_id={bale_id}"

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 ورود به پرسشنامه پس‌آزمون", url=dynamic_url)],
        [InlineKeyboardButton(text="✅ پرسشنامه پس‌آزمون را تکمیل کردم", callback_data=f"check_post_survey_{survey_step}")]
    ])


def ready_to_start_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 آماده‌ای؟ بزن بریم", callback_data="start_course")]
    ])


def optional_surveys_and_course_kb(
    pending_surveys: list[tuple[int, str, str]],
    bale_id: int,
) -> InlineKeyboardMarkup:
    """لینک پرسشنامه‌های تکمیل‌نشده (در حالت REQUIRE_SURVEYS=False) به همراه دکمه ورود به دوره."""
    rows: list[list[InlineKeyboardButton]] = []
    for _, label, base_url in pending_surveys:
        dynamic_url = f"{base_url}?bale_id={bale_id}"
        rows.append([InlineKeyboardButton(text=f"📝 {label}", url=dynamic_url)])
    rows.append([InlineKeyboardButton(text="🚀 ورود به دوره", callback_data="start_course")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def course_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎙 پادکست‌ها", callback_data="course_podcasts"),
            InlineKeyboardButton(text="🎬 فیلم‌ها", callback_data="course_videos"),
        ],
        [
            InlineKeyboardButton(text="📘 کتابچه", callback_data="course_booklet"),
            InlineKeyboardButton(text="💬 پیام‌ها", callback_data="course_messages"),
        ],
    ])


def media_list_kb(
    items: Sequence,
    back_callback: str = "back_to_course_menu",
    viewed_media_ids: set[str] | None = None,
) -> InlineKeyboardMarkup:
    """ساخت داینامیک منوی منابع رسانه‌ای (پادکست، فیلم، کتابچه) بر اساس رکوردهای دیتابیس."""
    viewed = viewed_media_ids or set()
    rows: list[list[InlineKeyboardButton]] = []
    for item in items:
        icon = MEDIA_TYPE_ICONS.get(item.media_type, "📄")
        seen_badge = " ✅" if item.id in viewed else ""
        rows.append([
            InlineKeyboardButton(
                text=f"{icon} {item.title}{seen_badge}",
                callback_data=f"media:{item.id}",
            )
        ])
    rows.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def messages_list_kb(
    days: Sequence,
    answered_days: set[int],
    next_day: int | None,
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    """منوی صفحه‌بندی‌شده پیام‌های ۴۰ روزه با نمایش وضعیت هر روز (پاسخ‌داده‌شده / باز / قفل)."""
    rows: list[list[InlineKeyboardButton]] = []

    if next_day is not None:
        rows.append([
            InlineKeyboardButton(
                text=f"📌 ادامه دوره — پیام روز {next_day}",
                callback_data=f"msg_day:{next_day}",
            )
        ])

    for d in days:
        if d.day in answered_days:
            icon = "✅"
        elif d.day == next_day:
            icon = "🔓"
        else:
            icon = "🔒"
        rows.append([
            InlineKeyboardButton(
                text=f"{icon} روز {d.day}: {d.title}",
                callback_data=f"msg_day:{d.day}",
            )
        ])

    if total_pages > 1:
        nav_row: list[InlineKeyboardButton] = []
        if page > 1:
            nav_row.append(InlineKeyboardButton(text="◀️ قبلی", callback_data=f"msg_page:{page - 1}"))
        nav_row.append(InlineKeyboardButton(text=f"صفحه {page} از {total_pages}", callback_data="msg_noop"))
        if page < total_pages:
            nav_row.append(InlineKeyboardButton(text="بعدی ▶️", callback_data=f"msg_page:{page + 1}"))
        rows.append(nav_row)

    rows.append([InlineKeyboardButton(text="🔙 بازگشت به منوی دوره", callback_data="back_to_course_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def message_reference_kb(
    day: int,
    ref_media_items: Sequence,
    viewed_media_ids: set[str],
) -> InlineKeyboardMarkup:
    """کیبورد صفحه پیش‌نیاز (رفرنس) قبل از نمایش پیام و سوال هر روز."""
    rows: list[list[InlineKeyboardButton]] = []

    for item in ref_media_items:
        icon = MEDIA_TYPE_ICONS.get(item.media_type, "📄")
        seen_badge = " ✅" if item.id in viewed_media_ids else ""
        rows.append([
            InlineKeyboardButton(
                text=f"{icon} {item.title}{seen_badge}",
                callback_data=f"ref_media:{day}:{item.id}",
            )
        ])

    rows.append([
        InlineKeyboardButton(
            text="✅ مرجع را مطالعه/تماشا کردم — مشاهده پیام و سوال",
            callback_data=f"msg_show:{day}",
        )
    ])
    rows.append([
        InlineKeyboardButton(
            text="🔙 بازگشت به لیست پیام‌ها",
            callback_data="course_messages",
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def message_question_kb(day: int, options: list[str]) -> InlineKeyboardMarkup:
    """کیبورد گزینه‌های پاسخ برای سوال هر روز (بدون امکان رد کردن)."""
    rows: list[list[InlineKeyboardButton]] = []
    for idx, opt in enumerate(options, start=1):
        label = opt if len(opt) <= 55 else f"{opt[:52]}..."
        rows.append([
            InlineKeyboardButton(
                text=f"{idx}. {label}",
                callback_data=f"msg_ans:{day}:{idx}",
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def message_feedback_kb(day: int, next_day: int | None) -> InlineKeyboardMarkup:
    """کیبورد پس از ثبت پاسخ و نمایش بازخورد."""
    rows: list[list[InlineKeyboardButton]] = []
    if next_day is not None:
        rows.append([
            InlineKeyboardButton(
                text=f"➡️ رفتن به پیام روز {next_day}",
                callback_data=f"msg_day:{next_day}",
            )
        ])
    rows.append([
        InlineKeyboardButton(text="📋 لیست پیام‌ها", callback_data="course_messages"),
        InlineKeyboardButton(text="🏠 منوی دوره", callback_data="back_to_course_menu"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def message_review_kb(day: int, ref_media_items: Sequence) -> InlineKeyboardMarkup:
    """کیبورد مرور پیام‌های پاسخ‌داده‌شده قبلی."""
    rows: list[list[InlineKeyboardButton]] = []
    for item in ref_media_items:
        icon = MEDIA_TYPE_ICONS.get(item.media_type, "📄")
        rows.append([
            InlineKeyboardButton(
                text=f"{icon} {item.title}",
                callback_data=f"ref_media:{day}:{item.id}",
            )
        ])
    rows.append([
        InlineKeyboardButton(text="📋 بازگشت به لیست پیام‌ها", callback_data="course_messages"),
        InlineKeyboardButton(text="🏠 منوی دوره", callback_data="back_to_course_menu"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)
