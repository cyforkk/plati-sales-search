"""Application configuration."""

# 主源 + 备用域名（同一套 search.ashx）
PLATI_SEARCH_URLS = (
    "https://plati.io/api/search.ashx",
    "https://plati.ru/api/search.ashx",
)
# 大 pagesize 易超时：上游按小页并行拉取
UPSTREAM_CHUNK_SIZE = 2
MAX_RETRIES = 2
RETRY_BACKOFF_SECONDS = 0.4
# 小页请求超时；并行时单页应在数秒内返回
URL_TIMEOUT = 20.0
CACHE_TTL_SECONDS = 120.0
CACHE_MAX_ENTRIES = 64
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
DEFAULT_PORT = 8765
DEFAULT_HOST = "127.0.0.1"
