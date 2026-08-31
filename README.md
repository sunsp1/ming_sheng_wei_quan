# AI 民生维权智能辅助 Web 项目

基于 **LangChain Function Calling Agent + RAG（ChromaDB）** 的民生维权智能辅助系统：用户提交纠纷描述与凭证，AI Agent 自动完成纠纷分类、法条检索、案例检索、证据梳理、维权流程与法律文书生成，全程异步（Celery）执行。

---

## 一、项目介绍

### 1.1 核心功能

| 模块 | 说明 |
|---|---|
| 用户模块 | 注册 / 登录（JWT）/ 登出 / 个人信息，Redis 缓存会话，接口限流 |
| 数据采集 | 爬虫采集法律知识（法条、案例、政策），结构化字段入库 MySQL，长文本存为片段待向量化 |
| RAG 检索 | 法律长文本片段向量化入 ChromaDB，增量去重；按纠纷问题做相似度检索 |
| AI Agent | 6 个 Function Calling 工具，Agent 自主决策调用 MySQL 检索 / RAG 检索 / 证据梳理 / 流程生成 / 文书生成 |
| 异步任务 | Celery + Redis 承载 AI 耗时任务（Agent 分析、补充工具生成） |
| Web 前端 | React 18：登录注册、纠纷提交（凭证上传）、AI 结果展示（法条/RAG 案例/证据/流程/文书）、个人中心 |

### 1.2 业务数据流

```
用户提交纠纷 ──► POST /api/dispute/submit/（202 立即返回）
                     │
                     ▼  Celery 异步
              agent_analyze_dispute 任务
                     │
                     ▼  run_agent()
        ┌────────────┴───────────────────────┐
        │ Agent 自主调用（Function Calling） │
        │ ①纠纷识别 ②MySQL法条 ③RAG案例     │
        │ ④证据梳理 ⑤维权流程 ⑥文书生成      │
        └────────────┬───────────────────────┘
                     ▼
        分析结果 + 工具轨迹写入 MySQL
                     ▼
        前端轮询 GET /api/dispute/detail/<id> 展示
```

---

## 二、完整技术栈

### 后端
| 类别 | 技术 | 版本 |
|---|---|---|
| Web 框架 | Django + DRF | 5.2 / 3.18 |
| 数据库 | MySQL | 8.x（utf8mb4） |
| 缓存 / 消息队列 | Redis + django-redis | 8.x（RDB + AOF 持久化） |
| 异步任务 | Celery | 5.6 |
| 认证 | SimpleJWT（独立用户表 UserInfo） | 5.5 |
| ORM | Django ORM | — |

### AI / RAG
| 类别 | 技术 | 说明 |
|---|---|---|
| Agent 框架 | LangChain（create_agent，Function Calling） | 1.x |
| 大模型 | DeepSeek-chat（OpenAI 兼容协议，`LLM_BASE_URL` 可换任意兼容服务） | — |
| 向量库 | ChromaDB（持久化 `chroma_data/`） | 1.5.9 |
| Embedding | BAAI/bge-large-zh-v1.5（可换 bge-small-zh-v1.5 提速） | 本地 sentence-transformers |

### 前端
| 类别 | 技术 | 说明 |
|---|---|---|
| 框架 | React 18 + Vite 5 | SPA |
| 路由 | react-router-dom v6/v7 | 登录保护 RequireAuth |
| HTTP | axios | token 拦截器、401 自动清理 |
| 构建 | Vite（dev 代理 `/api` → `127.0.0.1:8000`） | — |

### 爬虫
requests + beautifulsoup4，BaseSpider 基类（随机 UA、随机延时、指数退避重试）。

---

## 三、RAG 实现原理说明

### 3.1 数据流总览

```
采集（爬虫/manual）
   ▼
MySQL：
  law_knowledge（结构化：法条编号、赔偿标准、分类…）
  law_text_fragment（长文本片段：案例全文/政策原文/裁判说理，is_vectorized=False）
   ▼  embed_docs.py（rag/ 模块，纯 Python 可运行）
ChromaDB：collection=legal_docs（id=fragment_id，metadata=标题/分类/片段类型）
   ▼  写入成功后回写 MySQL is_vectorized=True
查询（rag/retriever.py）：
  问题 ──► 向量化 ──► ChromaDB 相似度检索 top_k ──► 片段 + 相似度分数
```

### 3.2 向量化：增量去重（双重保障）

`rag/embed_docs.py`：

1. **只处理未向量化片段**：读取 `LawTextFragment.is_vectorized=False` 的片段（避免重复消费）；
2. **幂等写入**：ChromaDB 中文档 id 即 `fragment_id`，写入前过滤已存在的 id；
3. 写入成功后才回写 MySQL 标记，保证"向量库与标记一致"；
4. 支持 `--limit`（分批）、`--reset`（重置标记重新入库）。

### 3.3 检索与 RAG 封装

`rag/retriever.py` 提供两个层级：

- `search(query, top_k)`：纯向量检索，返回片段 + `score`（1 - 余弦距离，越大越相关）；
- `rag_query(query, top_k)`：RAG 封装，把检索结果拼接为 `context`（附标题/分类/相似度），可直接供 LLM 使用。

### 3.4 与 Agent 的协作（双通道检索，防幻觉）

Agent 拥有两个检索工具，自主决策调用哪个或同时调用：

- `search_mysql_laws`：**结构化检索**（MySQL `law_knowledge`）。从问题中提取关键词表命中词 → ORM 查询 → 返回**库中真实存在的**法条编号/赔偿标准/摘要，杜绝大模型编造法条；
- `search_rag_documents`：**非结构化检索**（ChromaDB）。检索案例全文、政策原文、裁判说理等长文本片段（复用上一步调试完成的 rag 模块）。

### 3.5 Embedding 模型说明

默认 `BAAI/bge-large-zh-v1.5`（约 1.3GB）。首次运行需联网下载，可用镜像加速；切换 `.env` 的 `EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5`（约 95MB）可大幅提速（相似度区分度略降）。模型已缓存后可离线使用：

```powershell
$env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
```

---

## 四、本地开发启动步骤

### 4.1 环境要求

- Python 3.13+、Node.js 22+、MySQL 8、Redis 6+（Windows 下 Celery 必须 `-P solo`）

### 4.2 后端

```powershell
cd d:\project_myself\backend

# 1. 创建虚拟环境并安装依赖（已装可跳过）
python -m venv ..\venv
..\venv\Scripts\pip.exe install -r ..\requirements.txt

# 2. 配置环境变量（复制模板后按需修改）
copy .env.example .env
#    编辑 .env：SECRET_KEY、DB_PASSWORD、LLM_API_KEY 等必填

# 3. 启动 MySQL 与 Redis（服务已在运行可跳过）

# 4. 建库 + 迁移
..\venv\Scripts\python.exe manage.py migrate

# 5. 启动 Django（终端 1）
..\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload

# 6. 启动 Celery worker（终端 2，AI 异步任务依赖）
..\venv\Scripts\celery.exe -A config worker -l info -P solo

# 7. 启动 Celery beat（终端 3，定时任务；当前调度表为空，可选）
..\venv\Scripts\celery.exe -A config beat -l info
```

### 4.3 前端

```powershell
cd d:\project_myself\frontend
npm install
npm run dev        # http://localhost:5173
# 生产构建
npm run build      # 产物 dist/
```

### 4.4 数据采集与 RAG（可选，按需执行）

```powershell
cd d:\project_myself\backend

# 爬虫：采集法律数据（demo 离线样本 / 12348 法条库 / 12315 消费投诉）
..\venv\Scripts\python.exe manage.py run_spider --source demo
..\venv\Scripts\python.exe manage.py run_spider --source 12348 --keywords 劳动纠纷 --limit 5
..\venv\Scripts\python.exe manage.py run_spider --source 12315 --keywords 手机 --limit 5

# 向量化（读入 ChromaDB，增量去重）
..\venv\Scripts\python.exe rag\embed_docs.py

# RAG 检索测试
..\venv\Scripts\python.exe rag\rag_demo.py

# Agent 本地调试（不启动 Web）
..\venv\Scripts\python.exe agent\main_demo.py -q "公司辞退经济补偿几个月工资"
```

### 4.5 注意事项

- 登录限流 10 次/小时、注册 5 次/小时（按 IP），频繁测试会 429；
- 12315 网关限流严格，建议 `--limit` ≤ 10 并间隔运行；人民法院案例库需 OAuth 登录态，暂不可匿名爬取；
- Windows 下 Celery 不支持 prefork，必须 `-P solo`。

---

## 五、Docker 部署步骤

> 项目根目录暂未内置 Docker 文件，按下面示例创建即可（生产环境后端用 gunicorn，前端用 nginx 托管构建产物）。

### 5.1 目录规划

```
d:\project_myself\
├── backend\            # 后端源码（构建镜像用）
├── frontend\           # 前端源码（构建镜像用）
├── docker-compose.yml
├── backend.Dockerfile
└── frontend.Dockerfile
```

### 5.2 backend.Dockerfile

```dockerfile
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# 系统依赖（mysqlclient 编译 / 中文 embedding 字体）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc default-libmysqlclient-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ .

# 生产配置：DJANGO_ENV=production（DEBUG=False）
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "120"]
```

### 5.3 frontend.Dockerfile

```dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ .
# 构建时后端地址：后端走 compose 内部网络，改为 /api 同源代理（Nginx 转发）
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
# 增加 /api 反向代理配置（见 5.5 nginx.conf）
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
```

### 5.4 docker-compose.yml

```yaml
services:
  mysql:
    image: mysql:8.0
    environment:
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD:-root123}
      MYSQL_DATABASE: ming_sheng_wei_quan
    volumes:
      - mysql_data:/var/lib/mysql
    ports: ["3306:3306"]

  redis:
    image: redis:7
    command: redis-server --appendonly yes
    volumes:
      - redis_data:/data
    ports: ["6379:6379"]

  backend:
    build:
      context: .
      dockerfile: backend.Dockerfile
    env_file: ./backend/.env
    environment:
      DB_HOST: mysql
      REDIS_HOST: redis
      DEBUG: "False"
      ALLOWED_HOSTS: "*"
    depends_on: [mysql, redis]
    volumes:
      - ./backend/chroma_data:/app/chroma_data
      - ./backend/media:/app/media
    ports: ["8000:8000"]

  worker:
    build:
      context: .
      dockerfile: backend.Dockerfile
    command: celery -A config worker -l info
    env_file: ./backend/.env
    environment:
      DB_HOST: mysql
      REDIS_HOST: redis
    depends_on: [backend]
    volumes:
      - ./backend/chroma_data:/app/chroma_data
      - ./backend/media:/app/media

  frontend:
    build:
      context: .
      dockerfile: frontend.Dockerfile
    depends_on: [backend]
    ports: ["80:80"]

volumes:
  mysql_data:
  redis_data:
```

### 5.5 前端 Nginx 反向代理（frontend/nginx.conf）

```nginx
server {
    listen 80;
    server_name _;

    location /api/ {
        proxy_pass http://backend:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        client_max_body_size 20m;   # 凭证文件上传
    }

    location /media/ {
        proxy_pass http://backend:8000;
    }

    location / {
        root /usr/share/nginx/html;
        try_files $uri $uri/ /index.html;   # SPA 路由回退
    }
}
```

### 5.6 部署命令

```bash
cd d:\project_myself
# 准备生产环境变量（DB_HOST/REDIS_HOST 指向容器名，DEBUG=False）
cp backend/.env.example backend/.env

# 构建并启动
docker compose up -d --build

# 首次启动需执行迁移（容器内）
docker compose exec backend python manage.py migrate

# 查看状态 / 日志
docker compose ps
docker compose logs -f backend worker

# 访问
#   前端：http://localhost/
#   后端：http://localhost:8000/api/...
```

---

## 六、接口简要说明

Base URL：`http://127.0.0.1:8000/api`（开发）；前端经 Vite 代理 `/api`。

### 6.1 认证接口（公开）

| 方法 | 路径 | 说明 | 限流 |
|---|---|---|---|
| POST | `/auth/register/` | 注册（username/password 必填，nickname/phone/email 选填） | 5/h |
| POST | `/auth/login/` | 登录，返回 `{tokens:{access,refresh}, user}` | 10/h |
| POST | `/auth/refresh/` | 刷新 access token | 全局 |
| POST | `/auth/logout/` | 退出（body 传 refresh，拉黑 token） | 全局 |
| GET | `/auth/me/` | 当前用户信息 | 全局 |

### 6.2 维权记录接口（需 `Authorization: Bearer <access>`）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/dispute/submit/` | 提交纠纷（multipart：title/description/files 凭证，最多 5 个），**202 立即返回**，AI 后台异步分析 |
| GET | `/dispute/history/` | 当前用户历史维权记录列表 |
| GET | `/dispute/detail/<pk>/` | 单条详情：`ai_result`（AI 回答）、`ai_steps`（工具轨迹）、`extra_tool_results`（补充生成结果） |
| POST | `/dispute/detail/<pk>/tools/` | 补充操作（202 异步）：`action`=evidence/document/procedure，`message` 补充信息，`doc_type`（document 必填：投诉信/起诉状/申请书/律师函/答辩状） |

### 6.3 典型调用示例

```bash
# 1) 登录
curl -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"ragtest686","password":"test123456"}'

# 2) 提交纠纷（返回 202 + id）
curl -X POST http://127.0.0.1:8000/api/dispute/submit/ \
  -H "Authorization: Bearer <access>" \
  -F "description=公司无故辞退不给经济补偿" \
  -F "files=@凭证.png"

# 3) 轮询获取 AI 分析结果（约 30~60s 后 success）
curl http://127.0.0.1:8000/api/dispute/detail/<id>/ \
  -H "Authorization: Bearer <access>"

# 4) 补充操作：起草起诉状（202 异步）
curl -X POST http://127.0.0.1:8000/api/dispute/detail/<id>/tools/ \
  -H "Authorization: Bearer <access>" -H "Content-Type: application/json" \
  -d '{"action":"document","doc_type":"起诉状","message":"对方拒绝调解"}'
```

> 注意：Windows PowerShell 直接 curl 中文会因 GBK 编码乱码，建议用 Postman 或 `Invoke-RestMethod`（UTF-8）测试。

---

## 附：项目目录结构

```
project_myself/
├── backend/
│   ├── manage.py
│   ├── .env / .env.example
│   ├── config/                  # Django 配置（settings 模块化 + celery.py）
│   ├── apps/core/               # 业务：models / serializers / views / urls / tasks / authentication
│   │   └── management/commands/ # run_spider / mark_vectorized
│   ├── crawlers/                # 爬虫（base_spider / legal_spider / spider_12348 / spider_12315 / sample_data）
│   ├── rag/                     # RAG（config / embed_docs / retriever / rag_demo）
│   ├── agent/                   # AI Agent（agent_builder / main_demo / tools/）
│   ├── media/credentials/       # 用户上传凭证
│   └── chroma_data/             # ChromaDB 持久化
├── frontend/
│   ├── src/                     # api / pages(Login,Register,DisputeSubmit,DisputeDetail,Profile) / components
│   ├── vite.config.js           # /api 代理
│   └── package.json
├── requirements.txt
└── tools/                       # 本地便携工具（Redis 等，gitignore）
```

数据库表：`user_info`、`law_knowledge`、`law_text_fragment`、`user_dispute_record`。
