from sqlalchemy import (
    Column,
    Integer,
    String,
    BigInteger,
    ForeignKey,
    DateTime,
    Boolean,
    Text,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'
    
    bale_id = Column(BigInteger, primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # فیلدهای ردیابی پیشرفت پرسشنامه‌های پیش‌آزمون
    survey1_submission_id = Column(String(50), nullable=True)
    survey2_submission_id = Column(String(50), nullable=True)
    survey3_submission_id = Column(String(50), nullable=True)

    # فیلدهای ردیابی پیشرفت پرسشنامه‌های پس‌آزمون (پس از اتمام کامل دوره)
    post_survey1_submission_id = Column(String(50), nullable=True)
    post_survey2_submission_id = Column(String(50), nullable=True)
    post_survey3_submission_id = Column(String(50), nullable=True)
    
    # ارتباط یک‌‌به‌یک با مراقب و بیمار
    caregiver = relationship("Caregiver", back_populates="user", uselist=False)
    patient = relationship("Patient", back_populates="user", uselist=False)

class Caregiver(Base):
    __tablename__ = 'caregivers'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey('users.bale_id'), unique=True)
    fullname = Column(String(150))
    phone_number = Column(String(20))
    national_code = Column(String(150))
    age = Column(Integer)
    sex = Column(String(150))
    marital_status = Column(String(50))
    relation = Column(String(50))
    education = Column(String(50))
    job = Column(String(100))
    living_with_patient = Column(String(3))
    special_disease = Column(String(150))
    user = relationship("User", back_populates="caregiver")

class Patient(Base):
    __tablename__ = 'patients'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey('users.bale_id'), unique=True)
    fullname = Column(String(150))
    age = Column(Integer)
    sex = Column(String(150))
    stage = Column(String(50))
    disease_duration = Column(String(50))
    user = relationship("User", back_populates="patient")


class MediaItem(Base):
    __tablename__ = 'media_items'

    id = Column(String(20), primary_key=True)  # e.g. B01, V01, A01
    media_type = Column(String(20), nullable=False, index=True)  # booklet | video | podcast
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    purpose = Column(Text, nullable=True)
    status = Column(String(50), nullable=False, default="active")
    file_path = Column(String(500), nullable=True)
    bale_file_id = Column(String(255), nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DailyMessage(Base):
    __tablename__ = 'daily_messages'

    day = Column(Integer, primary_key=True)  # 1..40
    title = Column(String(255), nullable=False)
    need_ids = Column(JSON, nullable=False, default=list)
    kind = Column(String(50), nullable=True)  # تمرین | دانشی | سناریو | بازاندیشی
    message = Column(Text, nullable=False)
    question = Column(Text, nullable=False)
    options = Column(JSON, nullable=False, default=list)
    correct_option = Column(Integer, nullable=True)  # 1-based index or null
    feedback_correct = Column(Text, nullable=True)
    feedback_incorrect = Column(Text, nullable=True)
    feedback_neutral = Column(Text, nullable=True)
    reference = Column(Text, nullable=True)
    role = Column(String(50), nullable=True)  # مرور | تقویت | تکمیل
    media_ids = Column(JSON, nullable=False, default=list)
    is_active = Column(Boolean, nullable=False, default=True, index=True)


class UserDailyResponse(Base):
    __tablename__ = 'user_daily_responses'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey('users.bale_id', ondelete='CASCADE'), nullable=False, index=True)
    day = Column(Integer, ForeignKey('daily_messages.day', ondelete='CASCADE'), nullable=False, index=True)
    selected_option = Column(Integer, nullable=False)  # 1-based index
    selected_option_text = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    answered_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('user_id', 'day', name='uq_user_daily_response'),
    )


class UserMediaView(Base):
    __tablename__ = 'user_media_views'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey('users.bale_id', ondelete='CASCADE'), nullable=False, index=True)
    media_id = Column(String(20), ForeignKey('media_items.id', ondelete='CASCADE'), nullable=False, index=True)
    viewed_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('user_id', 'media_id', name='uq_user_media_view'),
    )