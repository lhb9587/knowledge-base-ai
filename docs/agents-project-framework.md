# Agents 项目框架梳理

本文档基于当前代码仓库整理，重点说明项目的整体架构、核心模块、RAG 问答链路、存储设计、前后端交互方式，以及后续扩展 agents 能力时需要关注的位置。

## 1. 项目定位

该项目是一个“知识库问答助手”示例应用，本质上是一个 RAG（Retrieval-Augmented Generation，检索增强生成）系统：

1. 用户在前端上传知识库文档。
2. 后端解析文档、切分文本、生成向量并写入 Qdrant。
3. 用户发起问题。
4. 后端先从向量库检索相关片段，再把片段作为上下文交给大模型生成回答。
5. 会话、消息和文档元数据保存到 MySQL。

当前项目还不是复杂的多 Agent 编排系统，核心形态更接近“单助手 + RAG 工具链”。如果后续要升级为 agents 项目，可以把“检索知识库”“管理文档”“调用外部工具”“生成回答”等能力拆成更明确的 tool / agent 节点。

## 2. 技术栈总览

| 层级 | 技术 | 作用 |
| --- | --- | --- |
| 前端 | Next.js 15、React 19、TypeScript、lucide-react | 聊天界面、文档管理、历史会话、SSE 流式展示 |
| API 服务 | FastAPI、Pydantic | 提供聊天、文档、健康检查接口 |
| RAG 编排 | LangChain | 文档加载、文本切分、Prompt + LLM 调用 |
| 向量数据库 | Qdrant local mode | 本地持久化向量索引，默认目录为 `storage/qdrant` |
| 关系数据库 | MySQL 8.4、SQLAlchemy | 保存会话、消息、文档元数据 |
| 大模型 | DashScope 兼容 OpenAI 接口 / OpenAI | 生成最终回答 |
| Embedding | OpenAI Embeddings / 本地 Hash Embeddings | 默认使用本地确定性向量，便于无密钥开发 |

## 3. 目录结构

```text
app/
  main.py                       # FastAPI 应用入口，挂载路由，启动时初始化数据库
  api/v1/
    chat.py                     # 问答、流式问答、会话管理接口
    document.py                 # 文档列表、上传、查看、删除接口
  common/
    config.py                   # 环境变量与全局配置
    db.py                       # SQLAlchemy 数据库连接与 ORM 模型
    logger.py                   # 日志封装
  models/
    schemas.py                  # API 请求/响应 Pydantic 模型
  rag/
    loader.py                   # 根据文件类型加载文档
    splitter.py                 # 文本切分
    embedding.py                # Embedding Provider
    vectorstore.py              # Qdrant 写入、检索、删除
    retriever.py                # 检索入口
    chain.py                    # RAG 上下文准备、Prompt、LLM 调用、流式输出

frontend/
  app/
    page.tsx                    # 主页面：聊天、文档弹窗、会话列表
    globals.css                 # 页面样式
    layout.tsx                  # Next.js 根布局
  package.json
  next.config.ts

scripts/
  init_mysql.sql                # MySQL 初始化脚本

storage/
  uploads/                      # 上传的原始文档
  qdrant/                       # 本地 Qdrant 向量库数据

docker-compose.yml              # MySQL 容器配置
requirements.txt                # Python 依赖
.env.example                    # 后端环境变量示例
```

## 4. 整体架构

```mermaid
flowchart LR
  User["用户"] --> FE["Next.js 前端"]
  FE -->|上传/管理文档| DocAPI["FastAPI /api/v1/documents"]
  FE -->|SSE 流式提问| ChatAPI["FastAPI /api/v1/chat/stream"]

  DocAPI --> Loader["loader.py 文档加载"]
  Loader --> Splitter["splitter.py 文本切分"]
  Splitter --> Embedding["embedding.py 向量化"]
  Embedding --> Qdrant["Qdrant 本地向量库"]
  DocAPI --> MySQL["MySQL 元数据"]
  DocAPI --> Files["storage/uploads 原文"]

  ChatAPI --> Retriever["retriever.py 检索"]
  Retriever --> Qdrant
  ChatAPI --> Chain["chain.py RAG Chain"]
  Chain --> LLM["DashScope/OpenAI LLM"]
  ChatAPI --> MySQL
  ChatAPI --> FE
```

重点理解：MySQL 不保存文档全文和向量，它保存“业务元数据”和聊天记录；Qdrant 保存用于检索的文本片段、向量和片段 metadata；原始文件保存在 `storage/uploads`。

## 5. 后端入口与配置

### 5.1 FastAPI 入口

入口文件是 `app/main.py`：

- 创建 `FastAPI(title=settings.app_name)`。
- 注册 CORS 中间件。
- 启动时调用 `init_db()` 自动创建表。
- 提供 `/health` 健康检查。
- 挂载两个业务路由：
  - `/api/v1/chat`
  - `/api/v1/documents`

需要注意：`config.py` 中提供了 `api_cors_origins` 和 `cors_origins`，但当前 `main.py` 实际使用的是 `allow_origins=["*"]`。如果部署到生产环境，建议改为使用 `settings.cors_origins`，避免过宽的跨域策略。

### 5.2 环境变量配置

核心配置在 `app/common/config.py`：

| 配置 | 默认值 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `mysql+pymysql://kb_user:kb_password@localhost:3306/knowledge_base_ai` | MySQL 连接 |
| `UPLOAD_DIR` | `storage/uploads` | 原始上传文件目录 |
| `VECTOR_DB_DIR` | `storage/qdrant` | Qdrant 本地数据目录 |
| `QDRANT_COLLECTION` | `knowledge_base` | Qdrant collection 名称 |
| `OPENAI_API_KEY` | 空 | OpenAI 密钥 |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI 模型名 |
| `DASHSCOPE_API_KEY` | 空 | 阿里云 DashScope 密钥 |
| `DASHSCOPE_MODEL` | `qwen-plus` | DashScope 模型名 |
| `EMBEDDING_PROVIDER` | `local` | `local` 或 `openai` |

`get_settings()` 会自动创建上传目录和向量库目录。

## 6. 数据库模型

数据库 ORM 定义在 `app/common/db.py`。

### 6.1 Conversation

对应表：`conversations`

保存一条会话摘要：

- `id`
- `title`
- `created_at`
- `updated_at`
- `messages`：与 `Message` 一对多关联

### 6.2 Message

对应表：`messages`

保存每轮用户和助手消息：

- `conversation_id`
- `role`：`user` 或 `assistant`
- `content`
- `sources`：助手回答引用来源，JSON 字符串
- `created_at`

### 6.3 KnowledgeDocument

对应表：`knowledge_documents`

保存文档元数据：

- `original_filename`：用户上传时的原文件名
- `stored_filename`：服务端保存的 UUID 文件名
- `content_type`
- `file_size`
- `chunk_count`
- `created_at`

文档删除时，会同时删除：

1. MySQL 中的文档记录。
2. `storage/uploads` 中的原始文件。
3. Qdrant 中与该 `document_id` 相关的向量点。

## 7. 文档入库链路

文档相关接口在 `app/api/v1/document.py`。

### 7.1 上传接口

接口：

```http
POST /api/v1/documents/upload
```

处理流程：

1. 接收 `UploadFile`。
2. 使用 `uuid4().hex + suffix` 生成安全文件名。
3. 写入 `settings.upload_dir`。
4. 在 MySQL 创建 `KnowledgeDocument` 记录。
5. 调用 `load_document()` 解析文件。
6. 给每个 LangChain `Document` 注入 metadata：
   - `source`：原始文件名
   - `document_id`：MySQL 文档 ID
7. 调用 `split_documents()` 切分文本。
8. 调用 `add_documents()` 写入 Qdrant。
9. 回写 `chunk_count`。
10. 提交事务。

如果解析或入库失败，会回滚数据库，并删除刚保存的原始文件。

### 7.2 支持的文件类型

定义在 `app/rag/loader.py`：

| 后缀 | Loader |
| --- | --- |
| `.txt` | `TextLoader` |
| `.md` | `TextLoader` |
| `.pdf` | `PyPDFLoader` |
| `.docx` | `Docx2txtLoader` |

不支持的类型会抛出 `ValueError`。

### 7.3 文本切分策略

定义在 `app/rag/splitter.py`：

- 使用 `RecursiveCharacterTextSplitter`。
- `chunk_size=900`
- `chunk_overlap=120`
- separators 包含段落、换行、中文标点、空格等。

这里的设计目标是保留一定上下文重叠，减少答案生成时断章取义的问题。

## 8. 向量库与 Embedding

### 8.1 Embedding Provider

定义在 `app/rag/embedding.py`。

当前支持两种模式：

1. `EMBEDDING_PROVIDER=openai` 且配置 `OPENAI_API_KEY` 时，使用 `OpenAIEmbeddings`。
2. 其他情况使用 `LocalHashEmbeddings`。

`LocalHashEmbeddings` 是一个开发友好的本地确定性 embedding：

- 不需要外部 API Key。
- 使用 token hash 映射到固定维度向量。
- 默认维度 384。
- 适合跑通流程和本地演示。

但它不是语义 embedding，召回质量会弱于真实 embedding 模型。正式使用时建议接入 OpenAI、DashScope embedding 或其他中文向量模型。

### 8.2 Qdrant 写入

定义在 `app/rag/vectorstore.py` 的 `add_documents()`：

1. 对 chunk 文本批量生成向量。
2. 获取本地 Qdrant client：`QdrantClient(path=str(settings.vector_db_dir))`。
3. 如果 collection 不存在，则创建 collection。
4. 每个 chunk 写成一个 Qdrant point：
   - `id`：UUID
   - `vector`：embedding 向量
   - `payload.content`：chunk 文本
   - `payload.metadata`：LangChain Document metadata
   - `payload.document_id`：文档 ID

### 8.3 相似度检索

`similarity_search(question, k=4)` 会：

1. 将问题向量化。
2. 从 Qdrant collection 中检索 top k。
3. 将命中的 payload 重新组装成 LangChain `Document`。

当前默认 `k=4`，入口在 `app/rag/retriever.py`。

## 9. 问答链路

问答的核心在 `app/rag/chain.py` 和 `app/api/v1/chat.py`。

### 9.1 RAG 准备阶段

`prepare_rag(question)` 做三件事：

1. 调用 `retrieve(question)` 检索相关 chunk。
2. 调用 `filter_existing_documents(docs)` 过滤已经被删除的文档。
3. 拼接 context，并构造 sources。

过滤已删除文档很重要：Qdrant 中可能残留历史向量，或者历史消息中保存过旧引用。这里通过 MySQL 中仍存在的 `KnowledgeDocument.id` 做二次校验。

### 9.2 Prompt

Prompt 定义在 `PROMPT`：

- system：要求助手只根据给定上下文回答；上下文不足时说明不知道，并指出需要补充的信息。
- human：包含用户问题和检索上下文。

这是 RAG 系统里最关键的约束之一：让模型减少自由发挥，尽量把回答锚定到知识库内容。

### 9.3 LLM 选择逻辑

`get_llm()` 的优先级：

1. 如果配置了 `DASHSCOPE_API_KEY`，使用 DashScope 兼容 OpenAI 接口，默认模型 `qwen-plus`。
2. 否则如果配置了 `OPENAI_API_KEY`，使用 OpenAI，默认模型 `gpt-4o-mini`。
3. 都没有配置时，返回 `None`。

没有可用 LLM 时，系统不会直接失败，而是使用 `fallback_answer()`：

- 如果没有检索结果，提示当前知识库没有相关内容。
- 如果有检索结果，返回基于检索片段的摘要式兜底内容。

这使项目可以在无大模型密钥的环境下先跑通完整流程。

## 10. Chat API 设计

### 10.1 普通问答

```http
POST /api/v1/chat
```

请求模型：`ChatRequest`

```json
{
  "question": "问题内容",
  "conversation_id": 1
}
```

处理流程：

1. 获取或创建会话。
2. 写入用户消息。
3. 调用 `answer_question()`。
4. 写入助手消息和 sources。
5. 返回 answer、conversation_id、sources。

### 10.2 流式问答

```http
POST /api/v1/chat/stream
```

该接口返回 `text/event-stream`，前端按 SSE 事件解析。

事件类型：

| 事件 | 作用 |
| --- | --- |
| `metadata` | 返回 `conversation_id` 和初始 `sources` |
| `delta` | 返回一段增量文本 |
| `done` | 回答完成，返回最终 sources |
| `error` | 出错信息 |

流式接口的一个细节是：用户消息会先保存；助手消息要等流式输出结束后，由 `save_assistant_message()` 用新的数据库 session 保存。

### 10.3 会话管理

接口包括：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/v1/chat/conversations` | 新建会话 |
| `GET` | `/api/v1/chat/conversations` | 获取最近 100 条会话 |
| `GET` | `/api/v1/chat/conversations/{id}` | 获取会话详情 |
| `DELETE` | `/api/v1/chat/conversations/{id}` | 删除会话 |

获取会话详情时，会再次过滤消息中的 sources，避免前端展示已经被删除的文档引用。

## 11. 前端框架

前端主逻辑集中在 `frontend/app/page.tsx`。

### 11.1 页面结构

页面由三部分组成：

1. 左侧会话栏：显示历史会话、新建会话、删除会话。
2. 中间聊天区：显示消息、输入问题、流式输出回答。
3. 文档管理弹窗：上传、搜索、分页、查看、删除知识库文档。

### 11.2 API Base

前端通过环境变量读取后端地址：

```ts
const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
```

本地开发默认访问 `http://localhost:8000`。

### 11.3 流式回答解析

`onAsk()` 中的核心流程：

1. 先把用户消息和一个空助手消息插入本地状态。
2. 请求 `/api/v1/chat/stream`。
3. 使用 `response.body.getReader()` 读取流。
4. 用 `TextDecoder` 解码。
5. 按 `\n\n` 拆分 SSE block。
6. `metadata` 设置会话 ID 和 sources。
7. `delta` 追加助手消息内容。
8. `done` 写入最终 sources 并刷新会话列表。

这种实现可以让用户边生成边看到回答，而不是等待完整响应。

### 11.4 文档管理

文档弹窗支持：

- 上传 `.txt`、`.md`、`.pdf`、`.docx`。
- 按文件名搜索。
- 分页展示。
- 查看原文。
- 删除文档。

查看原文通过后端 `FileResponse` 返回，链接格式通常是：

```text
{API_BASE}/api/v1/documents/{document_id}/view
```

## 12. 关键业务流程

### 12.1 上传文档流程

```mermaid
sequenceDiagram
  participant U as 用户
  participant F as 前端
  participant A as FastAPI
  participant M as MySQL
  participant Q as Qdrant
  participant S as 文件存储

  U->>F: 选择文件
  F->>A: POST /documents/upload
  A->>S: 保存原始文件
  A->>M: 创建 KnowledgeDocument
  A->>A: 加载文档
  A->>A: 文本切分
  A->>Q: 写入 chunk 向量
  A->>M: 更新 chunk_count
  A-->>F: 返回文档 ID 和 chunk 数
```

### 12.2 流式问答流程

```mermaid
sequenceDiagram
  participant U as 用户
  participant F as 前端
  participant A as FastAPI
  participant Q as Qdrant
  participant L as LLM
  participant M as MySQL

  U->>F: 输入问题
  F->>A: POST /chat/stream
  A->>M: 获取或创建会话
  A->>M: 保存用户消息
  A->>Q: 检索相关 chunk
  A->>M: 校验文档仍存在
  A-->>F: SSE metadata
  A->>L: Prompt + context
  loop 流式生成
    L-->>A: chunk
    A-->>F: SSE delta
  end
  A->>M: 保存助手消息
  A-->>F: SSE done
```

## 13. 当前实现中的重点设计

### 13.1 文档 ID 贯穿全链路

上传时会把 MySQL 的 `KnowledgeDocument.id` 写入每个 chunk 的 metadata。后续回答引用来源时，sources 里也带 `document_id`。这让前端可以直接生成查看原文链接。

### 13.2 删除文档时同步删除向量

`delete_document_vectors(document_id)` 会按 `document_id` 和 `metadata.document_id` 两种 payload key 删除，且同时兼容数字和字符串类型。这是为了提高历史数据兼容性。

### 13.3 会话历史保存引用来源

助手消息的 `sources` 会以 JSON 字符串保存在 MySQL。用户以后打开历史会话时，前端可以重新展示引用文档。

### 13.4 无密钥可运行

本地 hash embedding + fallback answer 让项目在没有 OpenAI/DashScope Key 时也能演示：

- 可以上传文档。
- 可以检索片段。
- 可以返回兜底答案。

但这只是开发体验兜底，不代表生产问答质量。

## 14. agents 化扩展建议

如果要把当前 RAG 助手演进为更明确的 agents 项目，可以从以下方向切入。

### 14.1 把 RAG 检索封装成 Tool

当前检索逻辑是固定链路：

```text
question -> retrieve -> context -> llm
```

可以封装为：

```text
KnowledgeSearchTool(query) -> chunks + sources
```

这样 Agent 可以根据问题决定是否检索、检索几次、是否改写 query。

### 14.2 增加 Query Rewrite 节点

对用户问题先做改写：

- 补全上下文。
- 生成多个检索 query。
- 将口语化问题转成更适合召回的关键词。

推荐插入位置：`app/rag/chain.py` 的 `prepare_rag()` 之前。

### 14.3 增加 Reranker

当前 Qdrant top k 直接进入 context。可增加 rerank：

```text
Qdrant top 20 -> Reranker top 5 -> LLM
```

适合文档多、chunk 多、召回噪声变高之后。

### 14.4 增加引用片段级来源

当前 sources 粒度是文档级。可以扩展为 chunk 级：

- 文件名
- 文档 ID
- 页码
- chunk 序号
- 命中文本摘要

PDF 场景尤其建议保留页码。

### 14.5 引入 LangGraph

如果后续要做更复杂的多步骤流程，可以考虑 LangGraph：

```text
用户问题
  -> 意图识别
  -> 是否需要检索
  -> 知识库检索
  -> 是否需要外部工具
  -> 答案生成
  -> 引用校验
  -> 输出
```

当前项目的模块边界已经比较适合迁移：`retriever.py`、`chain.py`、`vectorstore.py` 可以逐步拆成图节点。

## 15. 运行方式

### 15.1 启动 MySQL

```bash
docker compose up -d mysql
```

或者使用已有 MySQL，并执行：

```bash
mysql -u root -p < scripts/init_mysql.sql
```

### 15.2 启动后端

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

### 15.3 启动前端

```bash
cd frontend
npm install
npm run dev
```

默认访问：

```text
http://localhost:3000
```

## 16. 后续维护关注点

1. 生产环境建议收紧 CORS。
2. 当前本地 Qdrant 适合开发，生产建议使用独立 Qdrant 服务。
3. 当前 `LocalHashEmbeddings` 只适合演示，正式问答建议替换为真实 embedding 模型。
4. 大文档上传目前是一次性读入内存，超大文件场景需要限制大小或改成流式处理。
5. 目前没有用户体系，所有会话和文档是全局共享的。
6. 目前没有鉴权，生产部署前需要增加登录、权限和接口保护。
7. 文档解析失败、LLM 调用失败已有基本兜底，但缺少更细粒度的可观测性和任务状态。
8. 前端中文显示在部分文件中可能存在编码问题，建议统一确认源码保存为 UTF-8。

## 17. 快速定位表

| 想改的能力 | 优先看哪里 |
| --- | --- |
| 修改 Prompt | `app/rag/chain.py` |
| 替换大模型 | `app/rag/chain.py` 的 `get_llm()` |
| 替换 embedding | `app/rag/embedding.py` |
| 调整 chunk 大小 | `app/rag/splitter.py` |
| 调整检索数量 | `app/rag/retriever.py` |
| 增加文件类型 | `app/rag/loader.py` |
| 改文档上传逻辑 | `app/api/v1/document.py` |
| 改会话/消息接口 | `app/api/v1/chat.py` |
| 改数据库表结构 | `app/common/db.py` |
| 改前端聊天体验 | `frontend/app/page.tsx` |
| 改前端样式 | `frontend/app/globals.css` |

