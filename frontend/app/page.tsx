"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  Bot,
  Database,
  Eye,
  FileText,
  Loader2,
  MessageSquare,
  Plus,
  RefreshCw,
  Send,
  Trash2,
  UploadCloud,
  User,
  X,
} from "lucide-react";

type Source = {
  filename: string;
  document_id?: number | null;
  view_url?: string | null;
};

type Message = {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
};

type Conversation = {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
};

type HistoryMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  sources?: string | null;
  created_at: string;
};

type ConversationDetail = {
  id: number;
  title: string;
  messages: HistoryMessage[];
};

type KnowledgeDocument = {
  id: number;
  original_filename: string;
  stored_filename: string;
  content_type?: string | null;
  file_size: number;
  chunk_count: number;
  created_at: string;
};

type DocumentListResponse = {
  items: KnowledgeDocument[];
  total: number;
  page: number;
  page_size: number;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8001";

function formatSize(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function documentViewUrl(documentId?: number | null, viewUrl?: string | null) {
  if (viewUrl) return `${API_BASE}${viewUrl}`;
  if (documentId) return `${API_BASE}/api/v1/documents/${documentId}/view`;
  return "";
}

function parseSources(value?: string | null): Source[] {
  if (!value) return [];
  try {
    const parsed = JSON.parse(value);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function mapHistoryMessages(items: HistoryMessage[]): Message[] {
  return items.map((item) => ({
    role: item.role,
    content: item.content,
    sources: item.role === "assistant" ? parseSources(item.sources) : [],
  }));
}

function parseSseBlock(block: string) {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
    }
    if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }
  if (dataLines.length === 0) return null;
  return { event, data: JSON.parse(dataLines.join("\n")) };
}

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [question, setQuestion] = useState("");
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [uploading, setUploading] = useState(false);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [loadingConversations, setLoadingConversations] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [asking, setAsking] = useState(false);
  const [status, setStatus] = useState("");
  const [deletingDocId, setDeletingDocId] = useState<number | null>(null);
  const [deletingConversationId, setDeletingConversationId] = useState<number | null>(null);
  const [documentsOpen, setDocumentsOpen] = useState(false);
  const [documentTotal, setDocumentTotal] = useState(0);
  const [documentPage, setDocumentPage] = useState(1);
  const [documentPageSize, setDocumentPageSize] = useState(30);
  const [documentKeyword, setDocumentKeyword] = useState("");

  const canAsk = useMemo(
    () => question.trim().length > 0 && !asking && !loadingHistory,
    [question, asking, loadingHistory],
  );
  const canCreateConversation = useMemo(
    () => !asking && !loadingHistory && messages.length > 0,
    [asking, loadingHistory, messages.length],
  );
  const documentTotalPages = Math.max(1, Math.ceil(documentTotal / documentPageSize));
  const documentStart = documentTotal === 0 ? 0 : (documentPage - 1) * documentPageSize + 1;
  const documentEnd = Math.min(documentPage * documentPageSize, documentTotal);

  async function loadDocuments(page = documentPage, keyword = documentKeyword, pageSize = documentPageSize) {
    setLoadingDocs(true);
    try {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
      });
      if (keyword.trim()) params.set("keyword", keyword.trim());
      const response = await fetch(`${API_BASE}/api/v1/documents?${params.toString()}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "获取文档失败");
      setDocuments(data.items);
      setDocumentTotal(data.total);
      setDocumentPage(data.page);
      setDocumentPageSize(data.page_size);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "获取文档失败");
    } finally {
      setLoadingDocs(false);
    }
  }

  async function loadConversations(preferredId?: number | null) {
    setLoadingConversations(true);
    try {
      const response = await fetch(`${API_BASE}/api/v1/chat/conversations`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "获取历史对话失败");
      setConversations(data);
      if (preferredId && data.some((item: Conversation) => item.id === preferredId)) {
        setConversationId(preferredId);
      }
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "获取历史对话失败");
    } finally {
      setLoadingConversations(false);
    }
  }

  async function loadConversation(conversation: Conversation) {
    setLoadingHistory(true);
    setConversationId(conversation.id);
    try {
      const response = await fetch(`${API_BASE}/api/v1/chat/conversations/${conversation.id}`);
      const data: ConversationDetail = await response.json();
      if (!response.ok) throw new Error((data as unknown as { detail?: string }).detail ?? "获取对话详情失败");
      setMessages(mapHistoryMessages(data.messages));
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "获取对话详情失败");
      setMessages([]);
    } finally {
      setLoadingHistory(false);
    }
  }

  async function createNewConversation() {
    if (!canCreateConversation) return;

    setStatus("");
    setConversationId(null);
    setMessages([]);
  }

  async function deleteConversation(conversation: Conversation) {
    const confirmed = window.confirm(`确定删除「${conversation.title}」吗？`);
    if (!confirmed) return;

    setDeletingConversationId(conversation.id);
    try {
      const response = await fetch(`${API_BASE}/api/v1/chat/conversations/${conversation.id}`, {
        method: "DELETE",
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "删除对话失败");
      if (conversationId === conversation.id) {
        setConversationId(null);
        setMessages([]);
      }
      await loadConversations(null);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "删除对话失败");
    } finally {
      setDeletingConversationId(null);
    }
  }

  useEffect(() => {
    loadDocuments();
    loadConversations();
  }, []);

  async function onUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setStatus("");
    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`${API_BASE}/api/v1/documents/upload`, {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "上传失败");
      setStatus(`${data.filename} 已入库，共 ${data.chunks} 个片段`);
      await loadDocuments(1, documentKeyword, documentPageSize);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "上传失败");
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  }

  async function onDeleteDocument(document: KnowledgeDocument) {
    const confirmed = window.confirm(`确定删除「${document.original_filename}」吗？`);
    if (!confirmed) return;

    setDeletingDocId(document.id);
    setStatus("");
    try {
      const response = await fetch(`${API_BASE}/api/v1/documents/${document.id}`, {
        method: "DELETE",
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "删除失败");
      setStatus(data.message ?? "文档已删除");
      const nextPage = documents.length <= 1 && documentPage > 1 ? documentPage - 1 : documentPage;
      await loadDocuments(nextPage, documentKeyword, documentPageSize);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "删除失败");
    } finally {
      setDeletingDocId(null);
    }
  }

  async function onAsk(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canAsk) return;

    const currentQuestion = question.trim();
    setQuestion("");
    setAsking(true);
    const assistantIndex = messages.length + 1;
    setMessages((items) => [
      ...items,
      { role: "user", content: currentQuestion },
      { role: "assistant", content: "", sources: [] },
    ]);

    try {
      const response = await fetch(`${API_BASE}/api/v1/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: currentQuestion, conversation_id: conversationId }),
      });
      if (!response.ok || !response.body) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail ?? "问答失败");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let nextConversationId = conversationId;
      let finalSources: Source[] = [];

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";

        for (const block of blocks) {
          const parsed = parseSseBlock(block.trim());
          if (!parsed) continue;

          if (parsed.event === "metadata") {
            nextConversationId = parsed.data.conversation_id;
            finalSources = parsed.data.sources ?? [];
            setConversationId(nextConversationId);
          }

          if (parsed.event === "delta") {
            const content = parsed.data.content ?? "";
            setMessages((items) =>
              items.map((item, index) =>
                index === assistantIndex ? { ...item, content: item.content + content } : item,
              ),
            );
          }

          if (parsed.event === "done") {
            nextConversationId = parsed.data.conversation_id ?? nextConversationId;
            finalSources = parsed.data.sources ?? finalSources;
            setConversationId(nextConversationId);
            setMessages((items) =>
              items.map((item, index) =>
                index === assistantIndex ? { ...item, sources: finalSources } : item,
              ),
            );
          }

          if (parsed.event === "error") {
            throw new Error(parsed.data.message ?? "问答失败");
          }
        }
      }

      if (nextConversationId) {
        await loadConversations(nextConversationId);
      }
    } catch (error) {
      setMessages((items) =>
        items.map((item, index) =>
          index === assistantIndex
            ? { ...item, content: error instanceof Error ? error.message : "问答失败" }
            : item,
        ),
      );
    } finally {
      setAsking(false);
    }
  }

  return (
    <main className="shell">
      <aside className="conversationSidebar">
        <div className="brandBlock">
          <div className="brandIcon">
            <Bot size={18} />
          </div>
          <div className="brandCopy">
            <h1>AI 知识库</h1>
            <p>Knowledge assistant</p>
          </div>
        </div>

        <button
          className="newChatButton"
          type="button"
          onClick={createNewConversation}
          disabled={!canCreateConversation}
          title={!canCreateConversation ? "当前新对话还没有发送问题" : "新建对话"}
        >
          <Plus size={18} />
          <span>新建对话</span>
        </button>

        <div className="sidebarLabel">Recents</div>
        <div className="conversationList">
          {loadingConversations ? (
            <div className="listEmpty">正在加载历史对话...</div>
          ) : conversations.length === 0 ? (
            <div className="listEmpty">暂无历史对话</div>
          ) : (
            conversations.map((conversation) => (
              <article className={`conversationItem ${conversation.id === conversationId ? "active" : ""}`} key={conversation.id}>
                <button type="button" onClick={() => loadConversation(conversation)} disabled={asking || loadingHistory}>
                  <MessageSquare size={16} />
                  <span>{conversation.title}</span>
                </button>
                <button
                  className="smallDangerButton"
                  type="button"
                  onClick={() => deleteConversation(conversation)}
                  disabled={deletingConversationId === conversation.id || asking}
                  aria-label={`删除 ${conversation.title}`}
                >
                  {deletingConversationId === conversation.id ? <Loader2 className="spin" size={15} /> : <Trash2 size={15} />}
                </button>
              </article>
            ))
          )}
        </div>
      </aside>

      <section className="chat">
        <header className="topBar">
          <div>
            <p className="eyebrow">RAG Chat</p>
            <h2>企业知识库助手</h2>
          </div>
          <button
            className="documentTopButton"
            type="button"
            onClick={() => {
              setDocumentsOpen(true);
              loadDocuments(1, documentKeyword, documentPageSize);
            }}
          >
            <Database size={18} />
            <span>知识库文档</span>
            <strong>{documentTotal}</strong>
          </button>
        </header>

        <div className="messages">
          {loadingHistory ? (
            <div className="empty">
              <Loader2 className="spin" size={30} />
              <h2>正在加载历史对话</h2>
            </div>
          ) : messages.length === 0 ? (
            <div className="empty">
              <Bot size={34} />
              <h2>开始新的对话</h2>
              <p>输入您的法律问题，AI助手将为您提供专业解答。</p>
            </div>
          ) : (
            messages.map((message, index) => {
              const isPendingAssistant =
                asking && message.role === "assistant" && index === messages.length - 1 && !message.content;

              return (
                <article className={`message ${message.role}`} key={`${message.role}-${index}`}>
                  <div className="avatar">{message.role === "user" ? <User size={18} /> : <Bot size={18} />}</div>
                  <div className={`bubble${isPendingAssistant ? " loading" : ""}`}>
                    {isPendingAssistant ? (
                      <>
                        <Loader2 className="spin" size={18} /> 正在检索知识库
                      </>
                    ) : (
                      <>
                        <p>{message.content}</p>
                        {message.sources && message.sources.length > 0 && (
                          <div className="sources">
                            {message.sources.map((source, sourceIndex) => {
                              const href = documentViewUrl(source.document_id, source.view_url);
                              return (
                                <a
                                  className="source"
                                  key={`${source.filename}-${sourceIndex}`}
                                  href={href || undefined}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  <FileText size={15} />
                                  <strong>{source.filename}</strong>
                                  <span>查看引用文档</span>
                                </a>
                              );
                            })}
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </article>
              );
            })
          )}
        </div>

        <form className="composer" onSubmit={onAsk}>
          <input
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="请输入您的问题..."
          />
          <button disabled={!canAsk} type="submit" aria-label="发送问题">
            <Send size={20} />
          </button>
        </form>
      </section>

      {documentsOpen && (
        <div className="modalLayer" role="dialog" aria-modal="true" aria-label="知识库文档">
          <button className="modalBackdrop" type="button" aria-label="关闭知识库文档" onClick={() => setDocumentsOpen(false)} />
          <section className="documentModal">
            <header className="modalHeader">
              <div>
                <p className="eyebrow">Documents</p>
                <h2>知识库文档</h2>
              </div>
              <div className="modalActions">
                <button
                  className="iconButton"
                  type="button"
                  onClick={() => loadDocuments(documentPage, documentKeyword, documentPageSize)}
                  aria-label="刷新文档列表"
                >
                  {loadingDocs ? <Loader2 className="spin" size={18} /> : <RefreshCw size={18} />}
                </button>
                <button className="iconButton" type="button" onClick={() => setDocumentsOpen(false)} aria-label="关闭">
                  <X size={18} />
                </button>
              </div>
            </header>

            <label className="upload">
              <input type="file" accept=".txt,.md,.pdf,.docx" onChange={onUpload} />
              {uploading ? <Loader2 className="spin" size={20} /> : <UploadCloud size={20} />}
              <span>{uploading ? "正在解析" : "上传文档"}</span>
            </label>

            {status && <p className="status">{status}</p>}

            <div className="documentControls">
              <input
                value={documentKeyword}
                onChange={(event) => setDocumentKeyword(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    loadDocuments(1, documentKeyword, documentPageSize);
                  }
                }}
                placeholder="搜索文档名称"
              />
              <select
                value={documentPageSize}
                onChange={(event) => {
                  const nextSize = Number(event.target.value);
                  setDocumentPageSize(nextSize);
                  loadDocuments(1, documentKeyword, nextSize);
                }}
              >
                <option value={20}>20 / 页</option>
                <option value={30}>30 / 页</option>
                <option value={50}>50 / 页</option>
                <option value={100}>100 / 页</option>
              </select>
              <button type="button" onClick={() => loadDocuments(1, documentKeyword, documentPageSize)}>
                搜索
              </button>
            </div>

            <div className="sectionTitle">
              <Database size={18} />
              <span>已入库文档</span>
              <strong>{documentTotal}</strong>
            </div>

            <div className="documentList">
              {documents.length === 0 ? (
                <div className="docEmpty">暂无文档，上传后即可开始问答。</div>
              ) : (
                documents.map((document) => (
                  <article className="docItem" key={document.id}>
                    <div className="docIndex">#{document.id}</div>
                    <div className="docMain">
                      <strong title={document.original_filename}>{document.original_filename}</strong>
                      <span>
                        {formatSize(document.file_size)} · {document.chunk_count} 个片段
                      </span>
                    </div>
                    <div className="docActions">
                      <a
                        className="viewButton"
                        href={documentViewUrl(document.id)}
                        target="_blank"
                        rel="noreferrer"
                        aria-label={`查看 ${document.original_filename}`}
                      >
                        <Eye size={16} />
                      </a>
                      <button
                        className="deleteButton"
                        type="button"
                        onClick={() => onDeleteDocument(document)}
                        aria-label={`删除 ${document.original_filename}`}
                        disabled={deletingDocId === document.id}
                      >
                        {deletingDocId === document.id ? <Loader2 className="spin" size={16} /> : <Trash2 size={16} />}
                      </button>
                    </div>
                  </article>
                ))
              )}
            </div>

            <div className="pagination">
              <span>
                {documentStart}-{documentEnd} / {documentTotal}
              </span>
              <div className="paginationButtons">
                <button
                  type="button"
                  disabled={documentPage <= 1 || loadingDocs}
                  onClick={() => loadDocuments(documentPage - 1, documentKeyword, documentPageSize)}
                >
                  上一页
                </button>
                <strong>
                  {documentPage} / {documentTotalPages}
                </strong>
                <button
                  type="button"
                  disabled={documentPage >= documentTotalPages || loadingDocs}
                  onClick={() => loadDocuments(documentPage + 1, documentKeyword, documentPageSize)}
                >
                  下一页
                </button>
              </div>
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
