import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/services/api";
import { storage } from "@/utils/storage";

type Call = { id: string; function: { name: string; arguments: string } };
type Message = { role: string; content: string; tool_calls?: Call[] };
type Detail = { conversationId: string; status: string; state: { messages: Message[]; confirmation_id?: string; pending_calls?: Call[] } };
type Conversation = { conversationId: string; title: string; status: string };
type EventData = { conversationId?: string; taskId?: string; type?: string; delta?: string; messageId?: string; calls?: Call[]; toolName?: string; status?: string; result?: string };

export function AgentPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [id, setId] = useState<string>();
  const [messages, setMessages] = useState<Message[]>([]);
  const [trace, setTrace] = useState("");
  const [memory, setMemory] = useState("");
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<{ messageId: string; calls: Call[] }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activity, setActivity] = useState<string[]>([]);
  const taskId = useRef<string>();
  const controller = useRef<AbortController>();
  const refresh = async () => setConversations(await api.get<Conversation[]>("/agent/v1/conversations"));
  useEffect(() => { void api.get<{content:string}>("/agent/v1/memory").then(m => setMemory(m.content)).catch(() => undefined); void refresh().catch(() => setError("无法读取 Agent 会话，请检查服务和数据库迁移")); return () => controller.current?.abort(); }, []);
  async function open(conversationId: string) {
    if (busy) return;
    try {
      const detail = await api.get<Detail>(`/agent/v1/conversations/${encodeURIComponent(conversationId)}`);
      setId(conversationId); setMessages(detail.state.messages); setActivity([]); setError("");
      setPending(detail.status === "pending" && detail.state.confirmation_id ? { messageId: detail.state.confirmation_id, calls: detail.state.pending_calls || [] } : undefined);
      if (["failed", "cancelled", "running"].includes(detail.status)) setError("上次运行未正常完成。如有执行结果不确定的工具，请先核查，系统不会自动重放。");
    } catch (e) { setError(String(e)); }
  }
  async function run(approved?: boolean) {
    if (busy || (approved === undefined && !question.trim())) return;
    const abort = new AbortController(); controller.current = abort; taskId.current = undefined;
    setBusy(true); setError(""); setActivity([]);
    const base = import.meta.env.VITE_API_BASE_URL || "/api/ragent";
    const token = storage.getToken();
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (token) headers.Authorization = token.startsWith("Bearer ") ? token : `Bearer ${token}`;
    let activeId = id;
    let completed = false;
    try {
      const confirming = approved !== undefined;
      const params = new URLSearchParams({ question });
      if (id) params.set("conversationId", id);
      const response = await fetch(`${base}/agent/v1/${confirming ? "chat/confirm" : `chat?${params}`}`, {
        method: confirming ? "POST" : "GET", headers, signal: abort.signal,
        body: confirming ? JSON.stringify({ conversationId: id, messageId: pending?.messageId, approved }) : undefined
      });
      if (!response.ok || !response.body) throw new Error(`请求失败（${response.status}），请检查登录和会话状态`);
      if (!confirming) { setMessages(m => [...m, { role: "user", content: question }]); setQuestion(""); }
      setPending(undefined);
      const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
      try {
        while (!abort.signal.aborted) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          let boundary: number;
          while ((boundary = buffer.indexOf("\n\n")) >= 0) {
            const frame = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2);
            const event = frame.split("\n").find(l => l.startsWith("event:"))?.slice(6).trim();
            const raw = frame.split("\n").filter(l => l.startsWith("data:")).map(l => l.slice(5).trim()).join("\n");
            if (!raw) continue;
            const data: EventData = JSON.parse(raw);
            if (data.conversationId) { activeId = data.conversationId; setId(activeId); }
            if (data.taskId) taskId.current = data.taskId;
            if (event === "message" && data.type === "answer") setMessages(m => [...m, { role: "assistant", content: data.delta || "" }]);
            if (event === "message" && data.type === "error") setError(data.delta || "执行失败");
            if (event === "block") setActivity(a => [...a, `${data.toolName}: ${data.status}\n${data.result || ""}`]);
            if (event === "confirm" && data.messageId) setPending({ messageId: data.messageId, calls: data.calls || [] });
            if (event === "cancel") setError("已停止执行");
            if (event === "done") completed = true;
          }
        }
        if (!completed) throw new Error("连接中断，请重新打开会话查看已保存状态");
      } finally { reader.releaseLock(); }
    } catch (e) { if (!abort.signal.aborted) setError(String(e)); }
    finally { setBusy(false); controller.current = undefined; await refresh().catch(() => undefined); }
  }
  async function stop() {
    if (!taskId.current) { controller.current?.abort(); return; }
    try { await api.post(`/agent/v1/stop?taskId=${encodeURIComponent(taskId.current)}`); }
    catch (e) { setError(String(e)); }
  }
  return <main className="mx-auto max-w-5xl space-y-4 p-6">
    <header className="flex items-center justify-between"><h1 className="text-2xl font-semibold">Agent 助手</h1><Link to="/chat">返回知识问答</Link></header>
    <div className="flex flex-wrap gap-3"><button disabled={busy} onClick={() => { setId(undefined); setMessages([]); setPending(undefined); setActivity([]); setError(""); }}>新建会话</button>
      <select aria-label="历史会话" disabled={busy} value={id || ""} onChange={e => void open(e.target.value)}><option value="">选择历史会话</option>{conversations.map(c => <option key={c.conversationId} value={c.conversationId}>{c.title} · {c.status}</option>)}</select></div>
    {id && !busy && <button onClick={() => void api.post(`/agent/v1/conversations/${id}/recover`, { abandon: true }).then(() => open(id)).catch(e => setError(String(e)))}>结束异常运行（不重试工具）</button>}
    {error && <p role="alert" className="rounded border border-red-300 p-3">{error}</p>}
    <section aria-live="polite" className="space-y-3">{messages.filter(m => m.role !== "system").map((m, i) => <article key={i} className="rounded border p-3"><strong>{m.role === "user" ? "你" : m.role === "tool" ? "工具结果" : "助手"}</strong><p className="whitespace-pre-wrap break-words">{m.content}</p>{m.tool_calls?.map(c => <p key={c.id}>调用 {c.function.name}</p>)}</article>)}</section>
    {activity.length > 0 && <details open><summary>工具执行记录</summary><pre className="whitespace-pre-wrap break-words rounded border p-3">{activity.join("\n\n")}</pre></details>}
    {pending && <section className="space-y-3 rounded border border-amber-400 p-4"><h2>以下操作需要你的确认</h2>{pending.calls.map(c => <div key={c.id}><strong>{c.function.name}</strong><pre className="whitespace-pre-wrap break-words">{c.function.arguments}</pre></div>)}<button disabled={busy} onClick={() => void run(true)}>同意执行</button>{" "}<button disabled={busy} onClick={() => void run(false)}>拒绝执行</button></section>}
    {id && <details onToggle={e => { if (e.currentTarget.open) void api.get(`/agent/v1/conversations/${id}/trace`).then(data => setTrace(JSON.stringify(data, null, 2))).catch(err => setError(String(err))); }}><summary>运行追踪</summary><pre className="whitespace-pre-wrap break-words">{trace || "读取中…"}</pre></details>}
    <details><summary>跨会话记忆（仅你可见）</summary><textarea aria-label="长期记忆" className="w-full rounded border p-3" maxLength={8000} value={memory} onChange={e => setMemory(e.target.value)} /><button onClick={() => void api.put("/agent/v1/memory", { content: memory }).then(() => setError("记忆已保存；清空并保存即可删除")).catch(e => setError(String(e)))}>保存记忆</button></details>
    <form className="flex gap-3" onSubmit={e => { e.preventDefault(); void run(); }}><textarea aria-label="任务描述" className="min-h-24 flex-1 rounded border p-3" value={question} onChange={e => setQuestion(e.target.value)} disabled={busy || !!pending} placeholder="描述任务，助手会按需调用工具" /><button disabled={busy || !!pending || !question.trim()}>发送</button>{busy && <button type="button" onClick={() => void stop()}>停止</button>}</form>
  </main>;
}
