"""斗六環球中華影城的活動快訊"""

from ..registry import SOURCES
from .central import collect_news


def collect(fetch, today):
    return collect_news(fetch, today, SOURCES["uch"], "斗六環球中華影城")
