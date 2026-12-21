"""嘉義嘉年華影城的活動快訊"""

from ..registry import SOURCES
from .central import collect_news


def collect(fetch, today):
    return collect_news(fetch, today, SOURCES["chiayi"], "嘉義嘉年華影城")
