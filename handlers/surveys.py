import aiohttp
from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import DailyMessage, MediaItem, User, UserDailyResponse, UserMediaView
from keyboards.inline import post_survey_keyboard, ready_to_start_kb, survey_keyboard
from states.surveys import SurveyFlow

router = Router()

# آدرس فرم‌های شما در پرسیان
SURVEY_URLS = {
    1: "https://porsian.ir/s/HUB1HC/",
    2: "https://porsian.ir/s/zoRrNN/",
    3: "https://porsian.ir/s/JkqU1B/",
}

POST_SURVEY_STATES = {
    1: SurveyFlow.waiting_for_post_survey_1,
    2: SurveyFlow.waiting_for_post_survey_2,
    3: SurveyFlow.waiting_for_post_survey_3,
}

POST_SURVEY_LABELS = {
    1: "پرسشنامه اول (پس‌آزمون)",
    2: "پرسشنامه دوم (پس‌آزمون)",
    3: "پرسشنامه سوم (پس‌آزمون)",
}


async def has_completed_all_course_content(session: AsyncSession, user_id: int) -> bool:
    """بررسی می‌کند آیا کاربر تمام منابع رسانه‌ای فعال و تمام پیام‌های ۴۰ روزه فعال را تکمیل کرده است یا خیر."""
    active_media_ids = set(
        await session.scalars(select(MediaItem.id).where(MediaItem.is_active.is_(True)))
    )
    active_days = set(
        await session.scalars(select(DailyMessage.day).where(DailyMessage.is_active.is_(True)))
    )

    if not active_media_ids and not active_days:
        return False

    if active_media_ids:
        viewed_media_ids = set(
            await session.scalars(
                select(UserMediaView.media_id).where(UserMediaView.user_id == user_id)
            )
        )
        if not active_media_ids.issubset(viewed_media_ids):
            return False

    if active_days:
        answered_days = set(
            await session.scalars(
                select(UserDailyResponse.day).where(UserDailyResponse.user_id == user_id)
            )
        )
        if not active_days.issubset(answered_days):
            return False

    return True


def get_next_pending_post_survey(user: User) -> int | None:
    """شماره اولین پرسشنامه پس‌آزمون تکمیل‌نشده (۱ تا ۳) یا None در صورت تکمیل همه."""
    if not user.post_survey1_submission_id:
        return 1
    if not user.post_survey2_submission_id:
        return 2
    if not user.post_survey3_submission_id:
        return 3
    return None


async def send_post_survey_prompt(
    message: types.Message,
    state: FSMContext,
    step: int,
    bale_id: int,
    just_finished: bool = False,
) -> None:
    """ارسال پیام و دکمه پرسشنامه پس‌آزمون برای مرحله مشخص‌شده."""
    await state.set_state(POST_SURVEY_STATES[step])

    if just_finished and step == 1:
        text = (
            "🎉 *آفرین! شما تمام کتابچه، ویدیوها، پادکست‌ها و پیام‌های ۴۰ روزه دوره را با موفقیت تکمیل کردید.*\n\n"
            "برای بررسی میزان اثربخشی آموزش و مقایسه وضعیت قبل و بعد از دوره، تکمیل مجدد هر ۳ پرسشنامه (پس‌آزمون) *الزامی* است.\n\n"
            f"👇 لطفاً ابتدا *{POST_SURVEY_LABELS[1]}* را از طریق دکمه زیر تکمیل و ثبت نهایی کنید و سپس دکمه «تکمیل کردم» را بزنید:"
        )
    else:
        text = (
            "📝 *تکمیل پرسشنامه‌های پس‌آزمون الزامی است*\n\n"
            "شما تمام محتوای آموزشی دوره را تکمیل کرده‌اید. برای ثبت نتیجه نهایی و مقایسه قبل و بعد از آموزش، "
            f"لطفاً *{POST_SURVEY_LABELS[step]}* را تکمیل کنید و پس از ثبت نهایی، دکمه «تکمیل کردم» را بزنید:"
        )

    await message.answer(
        text,
        reply_markup=post_survey_keyboard(SURVEY_URLS[step], bale_id, step),
    )


async def check_and_enforce_post_surveys(
    message: types.Message,
    state: FSMContext,
    session: AsyncSession,
    user_id: int,
    just_finished: bool = False,
) -> bool:
    """
    در صورتی که کاربر کل محتوای دوره را تمام کرده باشد ولی هنوز پرسشنامه‌های پس‌آزمون را کامل نکرده باشد،
    پیام پرسشنامه پس‌آزمون را ارسال کرده و True برمی‌گرداند.
    """
    if not await has_completed_all_course_content(session, user_id):
        return False

    user = await session.get(User, user_id)
    if not user:
        return False

    pending_step = get_next_pending_post_survey(user)
    if pending_step is None:
        return False

    await send_post_survey_prompt(
        message=message,
        state=state,
        step=pending_step,
        bale_id=user_id,
        just_finished=just_finished,
    )
    return True


# ==========================================
# بررسی پرسشنامه‌های پیش‌آزمون (قبل از دوره)
# ==========================================

@router.callback_query(F.data.startswith("check_survey_"))
async def verify_survey_completion(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    survey_step = int(callback.data.split("_")[2])
    bale_id = callback.from_user.id

    full_url = SURVEY_URLS.get(survey_step)
    short_code = full_url.rstrip("/").split("/")[-1]
    api_endpoint = f"https://porsian.ir/api/bot-check/?bale_id={bale_id}&short_code={short_code}"

    await callback.answer()
    wait_msg = await callback.message.answer("⏳ در حال استعلام وضعیت شما از سرور پرسیان... لطفاً شکیبا باشید.")

    try:
        async with aiohttp.ClientSession() as http_session:
            async with http_session.get(api_endpoint, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()

                    if data.get("is_completed") is True:
                        submission_id = str(data.get("submission_id")) if data.get("submission_id") is not None else "completed"

                        user = await session.scalar(select(User).where(User.bale_id == bale_id))
                        if user:
                            if survey_step == 1:
                                user.survey1_submission_id = submission_id
                            elif survey_step == 2:
                                user.survey2_submission_id = submission_id
                            elif survey_step == 3:
                                user.survey3_submission_id = submission_id

                            await session.commit()

                        await wait_msg.delete()
                        await callback.message.delete()

                        await process_next_survey(callback.message, state, survey_step, bale_id)
                    else:
                        await wait_msg.edit_text(
                            "❌ هنوز پاسخی با شناسه شما در سیستم ثبت نشده است.\n"
                            "لطفاً وارد لینک شده و پس از زدن دکمه «ثبت نهایی» در سایت پرسیان، مجدداً اینجا تست کنید."
                        )
                else:
                    await wait_msg.edit_text("⚠️ ارتباط با سرور پرسیان موقتاً دچار مشکل است. لطفاً چند دقیقه دیگر تلاش کنید.")

    except Exception as e:
        print(f"❌ HTTP Error: {e}")
        await wait_msg.edit_text("⚠️ خطای سیستمی رخ داد. لطفاً چند دقیقه دیگر تست کنید.")


async def process_next_survey(message: types.Message, state: FSMContext, current_step: int, bale_id: int):
    """تابع کمکی برای هدایت کاربر به پرسشنامه بعدی یا پایان پیش‌آزمون."""
    if current_step == 1:
        await state.set_state(SurveyFlow.waiting_for_survey_2)
        await message.answer(
            "✅ پرسشنامه اول با موفقیت ثبت شد. خداقوت!\n\n"
            "لطفاً برای ادامه، پرسشنامه دوم را تکمیل کنید:",
            reply_markup=survey_keyboard(SURVEY_URLS[2], bale_id, 2),
        )
    elif current_step == 2:
        await state.set_state(SurveyFlow.waiting_for_survey_3)
        await message.answer(
            "✅ پرسشنامه دوم نیز ثبت شد. فقط یک گام دیگر باقی مانده است!\n\n"
            "لطفاً پرسشنامه نهایی را تکمیل کنید:",
            reply_markup=survey_keyboard(SURVEY_URLS[3], bale_id, 3),
        )
    elif current_step == 3:
        await state.clear()
        await message.answer(
            "🎉 تبریک! تمام مراحل ثبت‌نام و ارزیابی اولیه با موفقیت به پایان رسید.\n\n"
            "🌱 یک قدم تازه برای مراقبتی بهتر!\n\n"
            "شما که هر روز با عشق و مسئولیت از عزیزانتان مراقبت می‌کنید، حالا نوبت شماست که حمایت شوید. ❤️\n\n"
            "🚀 فراخوان ورود به دوره انگیزشی «همراه مراقب»\n"
            "به جمع مراقبان توانمند بپیوندید! در این دوره قرار است یاد بگیرید، مهارت‌های خود را ارتقا دهید و با آگاهی، اعتمادبه‌نفس و انرژی بیشتری از عزیزانتان مراقبت کنید.\n\n"
            "⏳ همین حالا وارد دوره شوید و این مسیر تازه را با ما آغاز کنید.\n\n"
            "✨ مراقبت بهتر، از مراقب توانمندتر شروع می‌شود!",
            reply_markup=ready_to_start_kb(),
        )


# ==========================================
# بررسی پرسشنامه‌های پس‌آزمون (بعد از اتمام کل دوره)
# ==========================================

@router.callback_query(F.data.startswith("check_post_survey_"))
async def verify_post_survey_completion(callback: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    survey_step = int(callback.data.split("_")[3])
    bale_id = callback.from_user.id

    full_url = SURVEY_URLS.get(survey_step)
    short_code = full_url.rstrip("/").split("/")[-1]
    api_endpoint = f"https://porsian.ir/api/bot-check/?bale_id={bale_id}&short_code={short_code}"

    await callback.answer()
    wait_msg = await callback.message.answer("⏳ در حال استعلام وضعیت پس‌آزمون شما از سرور پرسیان... لطفاً شکیبا باشید.")

    try:
        async with aiohttp.ClientSession() as http_session:
            async with http_session.get(api_endpoint, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()

                    if data.get("is_completed") is True:
                        raw_sub_id = data.get("submission_id")
                        submission_id = str(raw_sub_id) if raw_sub_id is not None else None

                        user = await session.scalar(select(User).where(User.bale_id == bale_id))
                        if not user:
                            await wait_msg.edit_text("⚠️ اطلاعات کاربری شما یافت نشد. لطفاً /start را ارسال کنید.")
                            return

                        pre_submission_id = getattr(user, f"survey{survey_step}_submission_id")

                        # بررسی تفاوت شناسه پاسخ جدید با پیش‌آزمون قبلی
                        if pre_submission_id is not None and (
                            submission_id is None or submission_id == str(pre_submission_id)
                        ):
                            await wait_msg.edit_text(
                                "❌ پاسخ ثبت‌شده در سیستم مربوط به *پیش‌آزمون قبلی* شماست.\n"
                                "لطفاً مجدداً وارد لینک پرسشنامه شوید، پاسخ‌های جدید (پس‌آزمون) را ثبت نهایی کنید و دوباره این دکمه را بزنید."
                            )
                            return

                        setattr(user, f"post_survey{survey_step}_submission_id", submission_id or "completed")
                        await session.commit()

                        await wait_msg.delete()
                        await callback.message.delete()

                        await process_next_post_survey(callback.message, state, survey_step, bale_id)
                    else:
                        await wait_msg.edit_text(
                            "❌ هنوز پاسخ جدیدی با شناسه شما در سیستم ثبت نشده است.\n"
                            "لطفاً وارد لینک شده و پس از زدن دکمه «ثبت نهایی» در سایت پرسیان، مجدداً اینجا تست کنید."
                        )
                else:
                    await wait_msg.edit_text("⚠️ ارتباط با سرور پرسیان موقتاً دچار مشکل است. لطفاً چند دقیقه دیگر تلاش کنید.")

    except Exception as e:
        print(f"❌ HTTP Error (post-survey): {e}")
        await wait_msg.edit_text("⚠️ خطای سیستمی رخ داد. لطفاً چند دقیقه دیگر تست کنید.")


async def process_next_post_survey(message: types.Message, state: FSMContext, current_step: int, bale_id: int):
    """هدایت کاربر به پرسشنامه بعدی پس‌آزمون یا اعلام پایان موفقیت‌آمیز دوره."""
    if current_step == 1:
        await state.set_state(SurveyFlow.waiting_for_post_survey_2)
        await message.answer(
            "✅ *پرسشنامه اول پس‌آزمون* با موفقیت ثبت شد. خداقوت!\n\n"
            "👇 لطفاً برای ادامه، *پرسشنامه دوم (پس‌آزمون)* را تکمیل کنید:",
            reply_markup=post_survey_keyboard(SURVEY_URLS[2], bale_id, 2),
        )
    elif current_step == 2:
        await state.set_state(SurveyFlow.waiting_for_post_survey_3)
        await message.answer(
            "✅ *پرسشنامه دوم پس‌آزمون* نیز ثبت شد. فقط یک گام تا پایان باقی مانده است!\n\n"
            "👇 لطفاً *پرسشنامه سوم (پس‌آزمون)* را تکمیل کنید:",
            reply_markup=post_survey_keyboard(SURVEY_URLS[3], bale_id, 3),
        )
    elif current_step == 3:
        await state.clear()
        await message.answer(
            "🎉 *تبریک و سپاس صمیمانه!*\n\n"
            "شما تمام مراحل دوره توانمندسازی «همراه مراقب» و هر ۳ پرسشنامه پس‌آزمون را با موفقیت به پایان رساندید. 🩵\n\n"
            "همچنان می‌توانید هر زمان که نیاز داشتید برای مرور کتابچه، فیلم‌ها، پادکست‌ها و پیام‌های ۴۰ روزه وارد دوره شوید:",
            reply_markup=ready_to_start_kb(),
        )
