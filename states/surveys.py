from aiogram.fsm.state import State, StatesGroup

class SurveyFlow(StatesGroup):
    waiting_for_survey_1 = State()
    waiting_for_survey_2 = State()
    waiting_for_survey_3 = State()
    waiting_for_post_survey_1 = State()
    waiting_for_post_survey_2 = State()
    waiting_for_post_survey_3 = State()