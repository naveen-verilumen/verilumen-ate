"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  Sparkles,
  X,
  Send,
  Bot,
  User,
  Paperclip,
  FileText,
  RotateCcw,
  Maximize2,
  Minimize2,
} from "lucide-react";

import { askCopilot, setDatasetId, uploadCopilotFile, type ModelConfig } from "@/lib/copilot";
import { suiteTools } from "@/lib/suiteTools";

interface Message {
  id: string;
  sender: "user" | "assistant";
  text: string;
  toolsCalled?: string[];
  references?: string[];
  timestamp: string;
  retry?: string;
}

const INITIAL_MESSAGES: Message[] = [
  {
    id: "welcome-1",
    sender: "assistant",
    text: "Welcome to Verilumen ATE Copilot!",
    timestamp: "",
  },
];

const SUGGESTED_PROMPTS = [
  { label: "Vmin or Fmax?", query: "why the Vmin is 1.45GHz" },
  { label: "TTO Blocks & Savings", query: "Summarize the TTO Test time by block savings and which block failed on Lot P72439" },
  { label: "Fmax Search & Shmoo", query: "How much test time does Fmax search save and what are the Shmoo results?" },
  { label: "Why Continuity Failed?", query: "Why is Continuity failing in the test block flow and what agents investigate it?" },
  { label: "Why Retest SKIP?", query: "Compare the latest yield and retest results and explain when retest is skipped" },
  { label: "DTL & Func @Vmax", query: "Explain DTL dynamic limits and why Func @Vmax, IDDQ, and Leakage were pruned" },
  { label: "Interpret STIL File", query: "Interpret Production_SCAN_stuck_at_1000pat.stil signals, timing, and setup structure" },
  { label: "Interpret Shmoo CSV", query: "Analyze Normal_Shmoo_Dataset_500.csv columns and pass/fail voltage range" },
  { label: "Log inventory", query: "How many input files are stored for Log Analyzer?" },
  { label: "Vector Savings", query: "How much test time did STIL vector compression save?" },
  { label: "Stored DB Files", query: "How many datasets and saved runs are loaded for each agent?" },
];

function FormattedMarkdown({ content }: { content: string }) {
  // Sanitize text to remove raw LaTeX math delimiters and escaped text
  const cleanLatex = (raw: string) => {
    return raw
      .replace(/\t/g, " ")
      .replace(/\\text\{([^}]+)\}/g, "$1") // \text{ V} -> V
      .replace(/\\ext\{([^}]+)\}/g, "$1")  // broken \t -> ext{ V} -> V
      .replace(/\$([^\$]+)\$/g, "$1")      // $0.975 V$ -> 0.975 V
      .replace(/_\{([^}]+)\}/g, "$1")      // C_{pk} -> Cpk
      .replace(/\\Delta/g, "Δ")
      .replace(/\\sigma/g, "σ");
  };

  const parseInline = (text: string) => {
    const sanitized = cleanLatex(text);
    const parts = sanitized.split(/(\*\*.*?\*\*|\*.*?\*|`.*?`)/g);
    return parts.map((part, index) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
        return (
          <strong key={index} className="font-semibold text-white tracking-wide">
            {part.slice(2, -2)}
          </strong>
        );
      }
      if (part.startsWith("*") && part.endsWith("*") && part.length >= 2 && !part.startsWith("**")) {
        return (
          <em key={index} className="italic text-slate-300">
            {part.slice(1, -1)}
          </em>
        );
      }
      if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
        return (
          <code
            key={index}
            className="rounded bg-cyan-950/70 border border-cyan-800/40 px-1.5 py-0.5 font-mono text-[11px] text-cyan-300"
          >
            {part.slice(1, -1)}
          </code>
        );
      }
      return part;
    });
  };

  const lines = content.split("\n");
  const elements: React.ReactNode[] = [];
  let inCodeBlock = false;
  let codeBlockLines: string[] = [];

  lines.forEach((line, lineIdx) => {
    if (line.trim().startsWith("```")) {
      if (inCodeBlock) {
        elements.push(
          <pre
            key={`code-${lineIdx}`}
            className="my-2 overflow-x-auto rounded-lg border border-slate-700/60 bg-slate-950/80 p-3 font-mono text-[11px] text-cyan-200"
          >
            <code>{codeBlockLines.join("\n")}</code>
          </pre>
        );
        codeBlockLines = [];
        inCodeBlock = false;
      } else {
        inCodeBlock = true;
      }
      return;
    }

    if (inCodeBlock) {
      codeBlockLines.push(line);
      return;
    }

    const trimmed = line.trim();
    if (!trimmed) {
      elements.push(<div key={`empty-${lineIdx}`} className="h-1.5" />);
      return;
    }

    // Match any Markdown header level (# through ######) and strip hashtags completely
    const headingMatch = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const title = headingMatch[2];
      if (level === 1) {
        elements.push(
          <h2 key={`h2-${lineIdx}`} className="mt-2.5 mb-1 text-[14px] font-extrabold text-white">
            {parseInline(title)}
          </h2>
        );
      } else if (level === 2) {
        elements.push(
          <h3 key={`h3-${lineIdx}`} className="mt-2 mb-1 text-[13px] font-bold text-cyan-200">
            {parseInline(title)}
          </h3>
        );
      } else {
        elements.push(
          <h4 key={`h4-${lineIdx}`} className="mt-1.5 mb-0.5 text-[12.5px] font-bold text-cyan-300">
            {parseInline(title)}
          </h4>
        );
      }
      return;
    }

    // Bullet list items (*, -, •)
    if (trimmed.startsWith("* ") || trimmed.startsWith("- ") || trimmed.startsWith("• ")) {
      const itemText = trimmed.replace(/^[\*\-•]\s+/, "");
      elements.push(
        <div key={`li-${lineIdx}`} className="flex items-start gap-2 my-1 pl-1">
          <span className="text-cyan-400 mt-1 text-[10px] leading-none">•</span>
          <span className="flex-1 text-slate-200">{parseInline(itemText)}</span>
        </div>
      );
      return;
    }

    // Numbered list items (1., 2., 1), 2))
    const numMatch = trimmed.match(/^(\d+[\.)])\s+(.*)$/);
    if (numMatch) {
      elements.push(
        <div key={`oli-${lineIdx}`} className="flex items-start gap-2 my-1 pl-1">
          <span className="text-cyan-400 font-mono text-[11px] font-semibold">{numMatch[1]}</span>
          <span className="flex-1 text-slate-200">{parseInline(numMatch[2])}</span>
        </div>
      );
      return;
    }

    // Standard paragraph
    elements.push(
      <p key={`p-${lineIdx}`} className="my-1 leading-relaxed">
        {parseInline(line)}
      </p>
    );
  });

  return <div className="space-y-0.5 text-[12.5px] leading-relaxed">{elements}</div>;
}

interface AICopilotDrawerProps {
  mode?: "drawer" | "docked";
  model?: ModelConfig;
  onClose?: () => void;
  prompt?: { query: string } | null;
}

export function AICopilotDrawer({ mode = "drawer", model = { provider: "local" }, prompt, onClose }: AICopilotDrawerProps) {
  const [isOpen, setIsOpen] = useState(mode === "docked");
  const [isExpanded, setIsExpanded] = useState(false);
  const [messages, setMessages] = useState<Message[]>(INITIAL_MESSAGES);
  const [inputValue, setInputValue] = useState("");
  const [loading, setLoading] = useState(false);
  const [attachedFile, setAttachedFile] = useState<{ id: string; name: string; kind: string } | null>(null);
  const [uploadingFile, setUploadingFile] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    const pane = messagesEndRef.current?.parentElement;
    pane?.scrollTo({ top: pane.scrollHeight, behavior: "smooth" });
  };

  useEffect(() => {
    if (isOpen) {
      scrollToBottom();
    }
  }, [messages, isOpen]);

  useEffect(() => {
    setDatasetId(attachedFile?.id);
    return () => setDatasetId(undefined);
  }, [attachedFile]);

  const lastPrompt = useRef<typeof prompt>(null);
  useEffect(() => {
    if (!prompt || lastPrompt.current === prompt || loading) return;
    lastPrompt.current = prompt;
    void handleSend(prompt.query);
  }, [prompt, loading]);

  const handleFileAttach = async (file: File) => {
    if (!file || uploadingFile || loading) return;
    setUploadingFile(true);
    try {
      const saved = await uploadCopilotFile(file);
      setDatasetId(saved.dataset_id);
      setAttachedFile({ id: saved.dataset_id, name: saved.filename, kind: saved.kind });
      const autoQuery = `Summarize the attached ATE file`;
      await handleSend(autoQuery);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not upload file.";
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now().toString(),
          sender: "assistant",
          text: msg,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        },
      ]);
    } finally {
      setUploadingFile(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleSend = async (textToSend?: string) => {
    const query = (textToSend || inputValue).trim();
    if (!query || loading) return;

    const historySnapshot = messages
      .filter((m) => m.id !== "welcome-1")
      .slice(-6)
      .map((m) => ({ sender: m.sender, text: m.text }));

    const userMsg: Message = {
      id: Date.now().toString(),
      sender: "user",
      text: query,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    setMessages((prev) => [...prev, userMsg]);
    if (!textToSend) setInputValue("");
    setLoading(true);

    try {
      const data = await askCopilot(query, model, undefined, historySnapshot);

      const assistantMsg: Message = {
        id: (Date.now() + 1).toString(),
        sender: "assistant",
        text: data.reply,
        retry: ["busy", "unavailable", "unverified"].includes(data.mode) ? query : undefined,
        toolsCalled: data.tools_called || [],
        references: data.sources?.filter(source => source.includes(".md · ")),
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };

      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      const errorMsg: Message = {
        id: (Date.now() + 1).toString(),
        sender: "assistant",
        text: "Could not reach Copilot. Check the ATE service and retry.",
        retry: query,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setLoading(false);
    }
  };

  if (mode === "docked") {
    return (
      <div className="flex h-full min-h-0 min-w-0 w-full flex-col rounded-xl border border-[var(--line,#1e293b)] bg-[var(--panel,#0c121b)] shadow-sm overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[var(--line,#1e293b)] px-5 py-4 bg-[var(--panel-2,#08101a)]">
          <div>
            <h3 className="text-sm font-bold text-white tracking-wide">
              Verilumen ATE Copilot
              {model.provider === "openai" && <span className="ml-2 text-xs text-[var(--cyan)]">OpenAI · {model.model}</span>}
            </h3>
          </div>

          <div className="flex items-center gap-2 text-slate-400">
            <button
              onClick={() => setMessages(INITIAL_MESSAGES)}
              className="rounded-lg p-1.5 hover:bg-white/10 hover:text-white transition-colors"
              title="Reset conversation"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
            {onClose && (
              <button
                onClick={onClose}
                className="flex items-center gap-1.5 rounded-lg border border-[var(--line,#1a2433)] bg-[var(--panel,#0c121b)] px-3 py-1 text-xs font-medium text-slate-300 hover:text-white hover:border-slate-600 transition-colors"
                title="Close AI Copilot"
              >
                <X className="h-3.5 w-3.5" />
                <span>Close</span>
              </button>
            )}
          </div>
        </div>

        <div className="shrink-0 border-b border-[var(--line)] px-4 py-2">
          <select
            className="max-w-full rounded-lg border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2 text-xs"
            aria-label="Suggested questions"
            value=""
            disabled={loading}
            onChange={(e) => void handleSend(e.target.value)}
          >
            <option value="" disabled>Suggested questions</option>
            {SUGGESTED_PROMPTS.map(({ label, query }) => <option key={label} value={query}>{label}</option>)}
          </select>
        </div>

        {/* Messages Area */}
        <div className="min-h-0 flex-1 overflow-y-auto break-words p-5 space-y-4 custom-scrollbar">
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex gap-3 ${msg.sender === "user" ? "justify-end" : "justify-start"}`}
            >
              {msg.sender === "assistant" && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--panel-2,#08101a)] border border-[var(--line,#1a2433)] text-cyan-400">
                  <Bot className="h-4 w-4" />
                </div>
              )}

              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed space-y-2 ${
                  msg.sender === "user"
                    ? "bg-cyan-700/80 text-white rounded-tr-none shadow-sm"
                    : "bg-[var(--panel-2,#08101a)] text-slate-200 border border-[var(--line,#1e293b)] rounded-tl-none shadow-sm"
                }`}
              >

                <div className="font-sans text-sm leading-relaxed">
                  <FormattedMarkdown content={msg.text} />
                  {msg.references?.map(source => (
                    <div key={source} className="mt-2 break-words text-xs opacity-75">{source}</div>
                  ))}
                </div>

                <div
                  className={`text-xs text-right ${
                    msg.sender === "user" ? "text-cyan-200" : "text-slate-500"
                  }`}
                >
                  {msg.retry && <button className="suite-action" disabled={loading} onClick={() => handleSend(msg.retry)}>Retry</button>}
                  {msg.timestamp}
                </div>
              </div>

              {msg.sender === "user" && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 border border-slate-700 text-slate-300">
                  <User className="h-4 w-4" />
                </div>
              )}
            </div>
          ))}

          {loading && (
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--panel-2,#08101a)] border border-[var(--line,#1a2433)] text-cyan-400">
                <Bot className="h-4 w-4" />
              </div>
              <div className="flex items-center gap-2 rounded-2xl rounded-tl-none border border-[var(--line,#1e293b)] bg-[var(--panel-2,#08101a)] px-4 py-2.5 text-xs text-cyan-300">
                <span className="h-2 w-2 rounded-full bg-cyan-400" />
                <span>Invoking live ATE microservices via MCP...</span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input Box */}
        <div className="shrink-0 border-t border-[var(--line,#1e293b)] p-4 bg-[var(--panel-2,#08101a)] space-y-2">
          {attachedFile && (
            <div className="flex items-center justify-between rounded-lg border border-cyan-800/40 bg-cyan-950/30 px-2.5 py-1 text-xs text-cyan-200">
              <span className="flex items-center gap-1.5 truncate">
                <FileText className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{attachedFile.name}</span>
              </span>
              <button
                type="button"
                onClick={() => setAttachedFile(null)}
                className="ml-2 text-slate-400 hover:text-white"
                title="Detach file"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.stil,.log,.wgl"
            className="sr-only"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleFileAttach(f);
            }}
          />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="flex items-center gap-2 rounded-xl border border-[var(--line,#1e293b)] bg-[var(--panel,#0c121b)] px-3 py-2 focus-within:border-cyan-500/50 transition-colors"
          >
            <button
              type="button"
              disabled={loading || uploadingFile}
              onClick={() => fileInputRef.current?.click()}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-400 hover:bg-white/10 hover:text-cyan-300 disabled:opacity-30 transition-colors"
              title="Attach CSV, STIL, or Log file"
            >
              <Paperclip className="h-4 w-4" />
            </button>
            <input
              type="text"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              maxLength={1500}
              placeholder="Ask about TTO blocks, Vmin/Fmax, Cpk, or attach CSV/STIL/log..."
              className="min-w-0 flex-1 bg-transparent text-sm text-white placeholder-slate-500 focus:outline-none"
              disabled={loading}
            />
            <button
              type="submit"
              disabled={!inputValue.trim() || loading}
              className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-600 text-white transition-all hover:bg-cyan-500 disabled:opacity-30"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    );
  }


  return (
    <>
      {/* Floating Action Button (FAB) */}
      {!isOpen && (
        <button
          onClick={() => setIsOpen(true)}
          className="fixed bottom-6 right-6 z-40 flex items-center gap-2 rounded-full border border-[var(--line-bright,#2c3a50)] bg-[var(--panel,#0c121b)] px-4 py-2.5 text-sm font-semibold text-white shadow-xl backdrop-blur-md transition-all hover:bg-[var(--panel-2,#08101a)] hover:border-slate-500 group"
          title="Open Verilumen AI Copilot"
        >
          <div className="flex h-6 w-6 items-center justify-center rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/25">
            <Sparkles className="h-3.5 w-3.5 text-cyan-300" />
          </div>
          <span className="tracking-wide">AI Copilot</span>
        </button>
      )}

      {/* Slide-over Drawer */}
      {isOpen && (
        <div
          className={`fixed bottom-0 right-0 z-50 flex flex-col border-l border-[var(--line,#1e293b)] bg-[var(--panel,#0c121b)] shadow-2xl transition-all duration-200 ${
            isExpanded
              ? "inset-y-0 w-full md:w-[760px]"
              : "inset-y-0 w-full sm:w-[500px]"
          }`}
        >
          {/* Header */}
          <div className="flex items-center justify-between border-b border-[var(--line,#1e293b)] px-5 py-4 bg-[var(--panel-2,#08101a)]">
            <div>
              <h3 className="text-sm font-bold text-white tracking-wide">
                Verilumen ATE Copilot
              </h3>
            </div>

            <div className="flex items-center gap-1 text-slate-400">
              <button
                onClick={() => setIsExpanded(!isExpanded)}
                className="hidden sm:inline-flex rounded-lg p-1.5 hover:bg-white/10 hover:text-white transition-colors"
                title={isExpanded ? "Collapse width" : "Expand width"}
              >
                {isExpanded ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
              </button>
              <button
                onClick={() => setMessages(INITIAL_MESSAGES)}
                className="rounded-lg p-1.5 hover:bg-white/10 hover:text-white transition-colors"
                title="Reset conversation"
              >
                <RotateCcw className="h-4 w-4" />
              </button>
              <button
                onClick={() => setIsOpen(false)}
                className="rounded-lg p-1.5 hover:bg-white/10 hover:text-white transition-colors"
                title="Close Copilot"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
          </div>

          {/* Quick Action Suggestion Bar */}
          <div className="flex items-center gap-1.5 overflow-x-auto border-b border-[var(--line,#1e293b)] px-4 py-2.5 bg-[rgba(13,20,35,0.4)] no-scrollbar">
            {SUGGESTED_PROMPTS.map((item, idx) => (
              <button
                key={idx}
                onClick={() => handleSend(item.query)}
                className="whitespace-nowrap rounded-lg border border-slate-800 bg-slate-900/60 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-all hover:border-cyan-500/30 hover:bg-cyan-500/10 hover:text-cyan-200"
              >
                {item.label}
              </button>
            ))}
          </div>

          {/* Messages Area */}
          <div className="min-h-0 flex-1 overflow-y-auto break-words p-5 space-y-4 custom-scrollbar">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex gap-3 ${msg.sender === "user" ? "justify-end" : "justify-start"}`}
              >
                {msg.sender === "assistant" && (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-cyan-950/50 border border-cyan-800/40 text-cyan-400">
                    <Bot className="h-4 w-4" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-xs leading-relaxed space-y-2 ${
                    msg.sender === "user"
                      ? "bg-cyan-600 text-white rounded-tr-none shadow-[0_4px_15px_rgba(6,182,212,0.25)]"
                      : "bg-[rgba(18,27,45,0.7)] text-slate-200 border border-[var(--line,#1e293b)] rounded-tl-none shadow-sm"
                  }`}
                >
                  

                  <div className="font-sans text-[12.5px] leading-relaxed">
                    <FormattedMarkdown content={msg.text} />
                    {msg.references?.map(source => (
                      <div key={source} className="mt-2 break-words text-xs opacity-75">{source}</div>
                    ))}
                  </div>

                  <div
                    className={`text-[10px] text-right ${
                      msg.sender === "user" ? "text-cyan-100" : "text-slate-500"
                    }`}
                  >
                    {msg.timestamp}
                  </div>
                </div>

                {msg.sender === "user" && (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 border border-slate-700 text-slate-300">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex items-center gap-3">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-cyan-950/50 border border-cyan-800/40 text-cyan-400">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="flex items-center gap-2 rounded-2xl rounded-tl-none border border-[var(--line,#1e293b)] bg-[rgba(18,27,45,0.7)] px-4 py-3 text-xs text-cyan-300">
                  <span className="h-2 w-2 rounded-full bg-cyan-400 animate-ping" />
                  <span>Invoking live ATE microservices via MCP...</span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input Box */}
          <div className="shrink-0 border-t border-[var(--line,#1e293b)] p-4 bg-[rgba(13,20,35,0.85)]">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="flex items-center gap-2 rounded-xl border border-[var(--line,#1e293b)] bg-[rgba(18,28,48,0.6)] px-3 py-2 focus-within:border-cyan-500/50 focus-within:ring-1 focus-within:ring-cyan-500/30 transition-all"
            >
              <button
                type="button"
                disabled={loading || uploadingFile}
                onClick={() => fileInputRef.current?.click()}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-400 hover:bg-white/10 hover:text-cyan-300 disabled:opacity-30 transition-colors"
                title="Attach CSV, STIL, or Log file"
              >
                <Paperclip className="h-3.5 w-3.5" />
              </button>
              <input
                type="text"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                placeholder="Ask about TTO blocks, Vmin/Fmax, or attach CSV/STIL/log..."
                className="min-w-0 flex-1 bg-transparent text-xs text-white placeholder-slate-500 focus:outline-none"
                disabled={loading}
              />
              <button
                type="submit"
                disabled={!inputValue.trim() || loading}
                className="flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-500 text-slate-950 transition-all hover:bg-cyan-400 disabled:opacity-30 disabled:hover:bg-cyan-500"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </form>
          </div>
        </div>
      )}
    </>
  );
}