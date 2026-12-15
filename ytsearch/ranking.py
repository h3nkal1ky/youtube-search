"""Small, dependency-free result representation and TXT export."""
from __future__ import annotations

from dataclasses import dataclass, asdict
import re

CYRILLIC = re.compile(r"[\u0400-\u052f]")


@dataclass
class Video:
    search_rank: int
    video_id: str
    title: str
    channel: str = ""
    views_text: str = ""
    posted: str = ""
    thumbnail: str = ""
    selected_rank: int = 0

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"

    def public(self) -> dict:
        result = asdict(self)
        result["url"] = self.url
        return result


def is_excluded(video: Video, *, exclude_cyrillic: bool = True) -> bool:
    return bool(exclude_cyrillic and CYRILLIC.search(video.title + ' ' + video.channel))


def links_txt(videos: list[Video]) -> bytes:
    return ("\n".join(v.url for v in videos) + ("\n" if videos else "")).encode("utf-8")
