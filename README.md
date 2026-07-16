# get-goods — Plati.market 销量搜索

通过 Plati 官方公开搜索接口获取商品，在 **本次抓取样本** 内按 **销量（numsold）从高到低** 排序。

> `top` = 样本内销量最高，**不是**全站全局榜。不爬主站 HTML。

## 环境

- Python ≥ 3.10
- [uv](https://github.com/astral-sh/uv)

## 安装

```powershell
cd E:\talkAI\get_goods
uv sync
```

## 启动

默认端口 **8765**。占用则先结束进程：

```powershell
$port = 8765
$conns = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
if ($conns) {
  $conns | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object {
    Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue
  }
}

uv run uvicorn app.main:app --host 127.0.0.1 --port 8765
```

- 网页：http://127.0.0.1:8765/
- 文档：http://127.0.0.1:8765/docs

## 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| GET | `/api/search?q=` | 搜索 + 样本内销量降序 |
| GET | `/api/top?q=` | 仅样本内销量最高 |
| GET | `/api/cheapest` | **410 已废弃** |

## 测试

```powershell
uv run pytest
# 服务启动后：
uv run python scripts/smoke_test.py
```

## 文档

| 文档 | 内容 |
|------|------|
| [docs/plati-search-api.md](docs/plati-search-api.md) | 接口与返回 JSON |
| [docs/问题与解决方案.md](docs/问题与解决方案.md) | **遇到的问题与解决方案** |
| [docs/实现记录-plati搜索.md](docs/实现记录-plati搜索.md) | 实现结构与索引 |

## 结构

```
app/           # FastAPI + 静态页
docs/          # 接口 / 问题方案 / 实现记录
tests/         # 单元测试
scripts/       # 冒烟测试
```
