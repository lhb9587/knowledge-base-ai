# AI 知识库应用

一个可运行的 RAG 知识库示例：Python/FastAPI 后台、LangChain 编排、Qdrant 本地向量数据库、MySQL 保存用户沟通记录，Next.js + React 前端。

## 功能

- 上传 `.txt`、`.md`、`.pdf`、`.docx` 文档作为知识库资源
- 在前端管理知识库文档，支持查看、上传、删除
- 文档加载、切分、向量化并写入 Qdrant
- 基于知识库检索的问答接口
- MySQL 持久化会话与消息记录
- 前端支持文档上传、提问、查看引用来源
- 支持新建对话、历史对话列表、查看历史消息，并将每轮用户/助手消息保存到 MySQL

## 项目结构

```text
app/
  main.py
  api/v1/chat.py
  api/v1/document.py
  rag/
    loader.py
    splitter.py
    embedding.py
    vectorstore.py
    retriever.py
    chain.py
  models/
    schemas.py
  common/
    config.py
    db.py
    logger.py
frontend/
  app/
  package.json
requirements.txt
docker-compose.yml
.env.example
```

## 启动 MySQL

```bash
docker compose up -d mysql
```

如果本机已经有 MySQL，也可以直接创建数据库并修改 `.env` 中的 `DATABASE_URL`。

也可以用有权限的 MySQL 账号执行初始化脚本：

```bash
mysql -u root -p < scripts/init_mysql.sql
```

## 启动后端

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

如果配置了 `OPENAI_API_KEY`，问答会使用 OpenAI 模型；未配置时，服务会返回基于检索片段的本地兜底回答，方便先跑通流程。

## 启动前端

```bash
cd frontend
npm install
npm run dev
```

打开 [http://localhost:3000](http://localhost:3000)。如果 3000 被占用，可以使用 `npm run dev -- --port 3001`。
