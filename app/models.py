from datetime import datetime, timezone
from sqlalchemy import String, Integer, Text, DateTime, func, Index
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base

class Post(Base):
    """
    Represents a single social media post captured by the scraper.
    """

    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(32), index=True)
    source_name: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(Text)
    translated_title: Mapped[str] = mapped_column(String(300), nullable=True)
    translated_text: Mapped[str] = mapped_column(Text, nullable=True)
    image_url: Mapped[str] = mapped_column(String(600), nullable=True)
    image_path: Mapped[str] = mapped_column(String(600), nullable=True)  # Add this line
    permalink: Mapped[str] = mapped_column(String(600), unique=False, index=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_posts_platform_time", "platform", "published_at"),
    )


class Source(Base):
    """
    Represents a configured source to scrape.
    """

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(128))
    url: Mapped[str] = mapped_column(String(600))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_sources_platform_url", "platform", "url", unique=True),
    )