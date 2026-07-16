# 实现记录：Plati.market 商品搜索

> 问题与方案的完整清单见 **[问题与解决方案.md](./问题与解决方案.md)**。  
> 接口字段见 **[plati-search-api.md](./plati-search-api.md)**。

## 当前目标

通过网页请求获取 [plati.market](https://plati.market/) 商品信息，在 **本次抓取样本** 内按 **销量 `numsold` 从高到低** 排序，提供本地 Web 页 + API。

## 实现方式

### 数据源

- 主站 HTML 有 DDoS-Guard（403），不爬页面。
- 公开搜索 API：

```http
GET https://plati.io/api/search.ashx?query=...&pagesize=...&pagenum=...&response=json
```

- 备用：`https://plati.ru/api/search.ashx`
- 客户端：标准库 `urllib`（小页 `pagesize=2` 并行），`asyncio.to_thread` 接入 FastAPI。

### 服务结构

| 文件 | 职责 |
|------|------|
| `app/config.py` | 镜像 URL、超时、chunk、缓存 TTL |
| `app/models.py` | Pydantic 响应模型（含 `scope` / `top`） |
| `app/plati_client.py` | 请求、剥离 description、并行小页、缓存、销量排序 |
| `app/main.py` | 路由 `/`、`/api/search`、`/api/top`；`_run_search` |
| `app/static/index.html` | 搜索网页 |
| `tests/` | 排序 / chunk / 解析单测 |

### 排序规则

1. `sort_by_numsold_desc`：有销量的按降序，无销量置后。
2. 抓取合并后先排序再截断到目标条数。
3. `top` = 样本内第一条；`scope=fetched_sample`。
4. 价格为 0 仍保留条目（避免滤掉高销量异常价）。

### 依赖与运行

```powershell
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8765
uv run pytest
```

默认端口 **8765**；占用则先结束进程再启动（勿用 PowerShell 变量名 `$PID`）。

## 问题索引

详细现象 / 原因 / 方案见 [问题与解决方案.md](./问题与解决方案.md)：

1. 主站 403 → 公开 API  
2. uv 布局 → `package=false`  
3. 无上游排序 → 本地排序  
4. curl 中文 → smoke_test  
5. httpx 超时 → urllib + identity  
6. 包过大 → 剥离 description + 小页  
7. 要网页 → 静态首页  
8. 体感慢 → 缓存 + 并行  
9. grok 502 → chunk 并行 + 镜像  
10. 改销量排序 → numsold_desc  
11. 审查修复 → 排序后截断等  
12. PowerShell $PID → 换变量名  

## 验证

- [x] `uv run pytest`：单元测试通过  
- [x] 冒烟：`/health`、`/api/search` 销量降序、`/api/top`、`/api/cheapest`→410、短关键词 422  
