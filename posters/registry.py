"""唯一允許連線的官網與圖片主機，名稱與入口依 docs/SOURCES.md"""

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    url: str
    image_hosts: tuple[str, ...] = ()
    robots_redirect: str | None = None
    # 官網拒絕排程且查無可用的替代管道，查核紀錄見 docs/SOURCES.md
    stopped: bool = False
    # 官網無法由排程讀取時改讀的官方入口，由 sources/<id>_channel.py 解析
    channel: str | None = None

    @property
    def host(self) -> str:
        return urlsplit(self.url).netloc


SOURCES = {
    source.id: source
    for source in (
        Source("broadway", "百老匯影城", "https://www.broadway-cineplex.com.tw/news.html"),
        Source("vieshow", "威秀影城", "https://www.vscinemas.com.tw/event/index.aspx",
               ("www.unicornpopcorn.com.tw",), stopped=True),
        Source("showtimes", "秀泰影城", "https://www.showtimes.com.tw/programs/",
               ("assets.showtimes.com.tw",)),
        Source("ambassador", "國賓影城", "https://www.ambassador.com.tw/home/EventList"),
        Source("sk", "新光影城", "https://www.skcinemas.com/News/News",
               ("skcit.skcinemas.com",), stopped=True),
        Source("miramar", "美麗華影城", "https://www.miramarcinemas.tw/News?Category=2", stopped=True),
        Source("miranew", "美麗新影城", "https://www.miranewcinemas.com/News/Index?type=1", stopped=True),
        Source("in89", "in89 豪華影城", "https://www.in89cinemax.com/",
               ("img.in89cinemax.com",), "https://www.in89.com.tw/index.aspx"),
        Source("venice", "威尼斯影城", "https://www.venice-cinemas.com.tw/news.php?PID=2", stopped=True),
        Source("spot", "光點華山電影館", "https://www.spot-hs.org.tw/news/events.html"),
        Source("mld", "MLD 台鋁影城", "https://mldcinema.com.tw/topicList.php",
               ("shoplineimg.com",),
               channel="https://shop.mld.com.tw/categories/"
                       "%E3%80%90%E5%8F%B0%E9%8B%81%E5%B8%82%E9%9B%86%E3%80%91%E5%B8%82%E9%9B%86%E5%A0%B1%E5%90%8D"),
        Source("taipei", "光點台北", "https://www.spot.org.tw/news_events/news.html"),
        Source("uch", "環球中華影城", "https://www.uch-movies.tw/news.aspx"),
        Source("chiayi", "嘉年華影城", "https://www.3d-movies.tw/news.aspx"),
    )
}
