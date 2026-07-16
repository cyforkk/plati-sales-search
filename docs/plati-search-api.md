# Plati 商品搜索模块接口文档

本地 Web API：搜索 Plati 商品，在 **本次抓取样本** 内按 **销量 `numsold` 从高到低** 排序。

> **范围说明**：`top` / 列表排序仅针对本次请求抓到的商品子集，**不是**全站全局销量榜。增大 `pagesize` / `fetch_pages` 可扩大样本。

- 网页：`http://127.0.0.1:8765/`
- OpenAPI：`http://127.0.0.1:8765/docs`
- 上游：`plati.io` / `plati.ru` 的 `search.ashx`（小页并行）

---

## 0. 网页首页

### `GET /`

搜索页：关键词 → `/api/search` → 样本内销量降序 + 样本内销量最高卡片。

---

## 1. 健康检查

### `GET /health`

```json
{
  "ok": true,
  "service": "get-goods",
  "message": "ok"
}
```

---

## 2. 搜索商品

### `GET /api/search`

| 参数 | 类型 | 必填 | 默认 | 说明 |
|------|------|------|------|------|
| `q` | string | 是 | - | 关键词 ≥3 字符 |
| `pagesize` | int | 否 | 10 | 1–100，越小越快 |
| `pagenum` | int | 否 | 1 | 起始页 |
| `fetch_pages` | int | 否 | 1 | 1–5 |
| `limit` | int | 否 | 0 | 排序后截断；0 不截 |

### 成功响应

```json
{
  "ok": true,
  "query": "grok",
  "currency": "USD",
  "sort": "numsold_desc",
  "scope": "fetched_sample",
  "total_upstream": 153,
  "fetched": 10,
  "cached": false,
  "elapsed_ms": 2100,
  "top": {
    "id": 123,
    "name": "...",
    "numsold": 50000,
    "price_usd": 9.99,
    "url": "https://plati.market/itm/123"
  },
  "items": []
}
```

| 字段 | 说明 |
|------|------|
| `sort` | `numsold_desc` |
| `scope` | 固定 `fetched_sample`：样本内排序 |
| `top` | **样本内**销量最高；全无销量时可能为有条目但 `numsold` 为 null |
| `items` | 销量降序；无销量的排在后面 |
| `cached` | 120 秒内存缓存 |
| `elapsed_ms` | 服务端耗时 |

商品字段含 `numsold`、`price_usd` 等；价格缺失时为 `0`，仍会进入列表（按销量排）。

---

## 3. 样本内销量最高

### `GET /api/top`

参数同 search（无 `limit`），只返回 `top`，不返回 `items`。

---

## 4. 已废弃

### `GET /api/cheapest` → **HTTP 410**

```json
{
  "ok": false,
  "error": "接口已废弃",
  "detail": "排序已改为销量降序。请使用 GET /api/top 或 GET /api/search。"
}
```

---

## 说明

1. 内部按 `chunk_size=2` 并行拉上游，再 **先排序后截断**。
2. 缓存 key 含排序方式 `numsold_desc`。
3. 不爬主站 HTML。
