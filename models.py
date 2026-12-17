"""
models.py

Small data classes shared across services and pages.
They represent rows from the SQLite database in a friendly way.
"""

from dataclasses import dataclass


@dataclass
class User:
    id: int
    username: str
    email: str
    full_name: str
    role: str
    created_at: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_explainer(self) -> bool:
        return self.role in ("explainer", "admin", "advisor")

    @property
    def is_student(self) -> bool:
        return self.role in ("student", "admin")


@dataclass
class Subject:
    id: int
    name: str
    description: str
    category: str
    created_at: str


@dataclass
class Explanation:
    id: int
    subject_id: int
    author_id: int
    author_name: str
    subject_name: str
    title: str
    description: str
    content: str
    views: int
    created_at: str
    updated_at: str
    avg_rating: float | None = None
    rating_count: int = 0

    @property
    def display_rating(self) -> str:
        if self.avg_rating is None:
            return "No ratings yet"
        return f"{self.avg_rating:.1f} ({self.rating_count})"


@dataclass
class Rating:
    id: int
    explanation_id: int
    student_id: int
    score: int
    created_at: str
    updated_at: str
