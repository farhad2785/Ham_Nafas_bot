from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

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

def ready_to_start_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 آماده‌ای؟ بزن بریم", callback_data="start_course")]
    ])

def course_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎙 پادکست‌ها", callback_data="course_podcasts"),
            InlineKeyboardButton(text="🎬 فیلم‌ها", callback_data="course_videos"),
        ],
        [
            InlineKeyboardButton(text="📘 کتابچه", callback_data="course_booklet"),
            InlineKeyboardButton(text="💬 پیام کوتاه", callback_data="course_short_messages"),
        ]
    ])

def podcasts_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎧 ارتباط و مراقبت موثر از بیمار در منزل", callback_data="podcast_1")],
        [InlineKeyboardButton(text="🎧 شفقت به خود، ابزار بقا برای مراقبین", callback_data="podcast_2")],
        [InlineKeyboardButton(text="🔙 بازگشت", callback_data="back_to_course_menu")]
    ])

def videos_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎬 اکسیژن تراپی در منزل", callback_data="video_1")],
        [InlineKeyboardButton(text="🎬 اهمیت ترک سیگار", callback_data="video_2")],
        [InlineKeyboardButton(text="🎬 ایمنی کپسول اکسیژن در منزل", callback_data="video_3")],
        [InlineKeyboardButton(text="🎬 راهنمای ترک سیگار", callback_data="video_4")],
        [InlineKeyboardButton(text="🎬 راهنمای جامع اسپری تنفسی", callback_data="video_5")],
        [InlineKeyboardButton(text="🎬 سیگار الکترونیکی", callback_data="video_6")],
        [InlineKeyboardButton(text="🎬 مراقبت در منزل از بیماران", callback_data="video_7")],
        [InlineKeyboardButton(text="🎬 نحوه استفاده از کپسول استنشاقی", callback_data="video_8")],
        [InlineKeyboardButton(text="🔙 بازگشت", callback_data="back_to_course_menu")]
    ])