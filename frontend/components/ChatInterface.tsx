import { useState, useRef, useEffect } from "react";
import { api } from "../lib/api";
import ResponseCard from "./ResponseCard";

interface EvidenceItem {
  source_type: string;
  content: string;
  confidence: number;
  reason: string;
  source_name: string;
}

interface StructuredAnswer {
  answer: string;
  evidence: EvidenceItem[];
  confidence_score: number;
  doubt_reasons: string[];
  knowledge_gaps: string[];
  processing_path: string;
}

interface EvaluatorOutput {
  confidence: number;
  doubt: number;
  consistency: number;
  verdict: string;
  confidence_label: string;
  doubt_explanation: string;
  improvement_suggestion: string;
}

interface Message {
  role: "user" | "assistant";
  content: string;
  confidence?: number;
  doubt?: number;
  verdict?: string;
  learningEvent?: boolean;
  numNeuronsActivated?: number;
  structuredAnswer?: StructuredAnswer | null;
  evaluatorOutput?: EvaluatorOutput | null;
}

function NeuralSignalBar({ confidence, doubt }: { confidence: number; doubt: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 bg-dark-light rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{
            width: `${(confidence * 100).toFixed(0)}%`,
            background: confidence > 0.6
              ? "linear-gradient(90deg, #00d4aa, #00a88a)"
              : confidence > 0.3
              ? "linear-gradient(90deg, #f59e0b, #d97706)"
              : "linear-gradient(90deg, #ef4444, #dc2626)",
          }}
        />
      </div>
      <span className="text-[10px] font-mono text-gray-500 min-w-[3rem] text-right">
        {(confidence * 100).toFixed(0)}%
      </span>
    </div>
  );
}

function NeuralNetworkIndicator() {
  return (
    <div className="flex items-center gap-1.5">
      <div className="relative w-5 h-5">
        <div className="absolute inset-0 rounded-full border border-primary/40 animate-ping opacity-30" />
        <div className="absolute inset-1 rounded-full bg-primary/20 border border-primary/50 flex items-center justify-center">
          <div className="w-1.5 h-1.5 rounded-full bg-primary" />
        </div>
      </div>
      <span className="text-[10px] text-primary/60 font-mono">AEON</span>
    </div>
  );
}

function NeuralActivityBadge({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <span className="text-[10px] font-mono" style={{ color }}>
      {label}: <span className="text-gray-300">{value}</span>
    </span>
  );
}

/**
 * Build conversation context from the last N message pairs
 * to send to the backend for multi-turn coherence.
 */
function buildConversationContext(messages: Message[], maxPairs: number = 3) {
  // Get the last N user/assistant pairs (excluding the welcome message)
  const relevant = messages.filter(
    (m, i) => i > 0 || m.role === "user" // skip first welcome message
  );
  const lastMessages = relevant.slice(-maxPairs * 2);
  return lastMessages.map((m) => ({
    role: m.role,
    content: m.content.slice(0, 500), // limit context size
  }));
}

export default function ChatInterface() {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content:
        "Sono **AEON**, una Rete Ontologica Evolutiva Adattiva. Imparo da ogni conversazione e evolvo la mia struttura nel tempo. Chiedimi qualsiasi cosa.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [neuralLm, setNeuralLm] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async () => {
    if (!input.trim() || loading) return;

    const userMsg: Message = { role: "user", content: input };
    const updatedMessages = [...messages, userMsg];
    setMessages(updatedMessages);
    setInput("");
    setLoading(true);

    try {
      // Build context from recent messages
      const context = buildConversationContext(updatedMessages);

      const res = await api("/api/v1/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: input,
          neural_lm: neuralLm,
          conversation_context: context.length > 0 ? context : undefined,
        }),
      });
      const data = await res.json();
      const assistantMsg: Message = {
        role: "assistant",
        content: data.answer,
        confidence: data.confidence,
        doubt: data.doubt,
        verdict: data.verdict,
        learningEvent: data.learning_event,
        numNeuronsActivated: data.num_neurons_activated,
        structuredAnswer: data.structured_answer || null,
        evaluatorOutput: data.evaluator_output || null,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Backend offline. Click the red dot in the header → restart, or run:\n\n`cd backend && nohup venv/bin/uvicorn main:app --port 8000 &`",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto p-4 space-y-4 scrollbar-thin">
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
          >
            {msg.role === "assistant" ? (
              <div className="max-w-[85%]">
                <ResponseCard
                  content={msg.content}
                  confidence={msg.confidence ?? 0}
                  doubt={msg.doubt ?? 0}
                  verdict={msg.verdict}
                  learningEvent={msg.learningEvent}
                  numNeuronsActivated={msg.numNeuronsActivated}
                  structuredAnswer={msg.structuredAnswer}
                  evaluatorOutput={msg.evaluatorOutput}
                />
              </div>
            ) : (
              <div className="max-w-[85%] p-4 rounded-2xl bg-gradient-to-r from-primary/20 to-primary/10 border border-primary/20">
                <p className="text-sm leading-relaxed whitespace-pre-wrap">{msg.content}</p>
              </div>
            )}
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="glass p-4 rounded-2xl">
              <div className="flex items-center gap-3 text-xs text-gray-500">
                <div className="flex gap-1">
                  <div className="w-2 h-2 bg-primary rounded-full animate-bounce" />
                  <div className="w-2 h-2 bg-primary rounded-full animate-bounce [animation-delay:0.1s]" />
                  <div className="w-2 h-2 bg-primary rounded-full animate-bounce [animation-delay:0.2s]" />
                </div>
                <div className="flex flex-col">
                  <span className="text-[10px] font-mono text-primary/60">elaborazione neurale in corso...</span>
                  <span className="text-[9px] font-mono text-gray-600">routing through neural mesh</span>
                </div>
              </div>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>
      <div className="p-4 border-t border-white/5 space-y-2">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setNeuralLm(!neuralLm)}
            className={`px-2.5 py-1 rounded text-[10px] font-medium transition-all ${
              neuralLm
                ? "bg-purple-500/20 text-purple-400 border border-purple-500/30"
                : "text-gray-500 border border-white/10 hover:border-white/20"
            }`}
            title="NeuraLLM: internal neural network response generator"
          >
            {neuralLm ? "⚡ NeuraLLM ON" : "NeuraLLM"}
          </button>
          <div className="flex-1 flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && sendMessage()}
              placeholder="Chiedimi qualsiasi cosa..."
              className="flex-1 bg-dark-light border border-white/10 rounded-xl px-4 py-3 text-sm focus:outline-none focus:border-primary/50 transition-colors"
              disabled={loading}
            />
            <button
              onClick={sendMessage}
              disabled={loading || !input.trim()}
              className="px-6 py-3 bg-primary/20 border border-primary/30 rounded-xl text-primary text-sm font-medium hover:bg-primary/30 transition-colors disabled:opacity-40"
            >
              Invia
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
