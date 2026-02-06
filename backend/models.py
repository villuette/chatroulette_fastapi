# validation models
from pydantic import BaseModel


class UserMetadata(BaseModel):
    country: str = ""
    gender: str = ""
    search_tags: list[str] = []


class UserDataQueue(BaseModel):
    user_id: str
    country: str = ""
    gender: str = ""
    search_tags: list[str] = []
