import { useState } from "react";
import ReactMarkdown from "react-markdown";
import { useLanguage } from "../contexts/LanguageContext";

const sections = [
  "overview",
  "install",
  "quickstart",
  "coreConcepts",
  "aeonCore",
  "frontend",
  "subsystems",
  "protocol",
  "runtime",
  "api",
  "next",
];

const sectionIcons: Record<string, string> = {
  overview: "🚀",
  install: "⚙️",
  quickstart: "⚡",
  coreConcepts: "🧠",
  aeonCore: "🐍",
  frontend: "🖥️",
  subsystems: "🧩",
  protocol: "🔬",
  runtime: "⚙️",
  api: "🌐",
  next: "📌",
};

function CodeBlock({ children }: { children: string }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 overflow-x-auto my-2">
      <pre className="text-[11px] font-mono text-gray-300 leading-relaxed whitespace-pre-wrap">{children}</pre>
    </div>
  );
}

function InlineCode({ children }: { children: string }) {
  return (
    <code className="text-[11px] bg-gray-800/60 px-1.5 py-0.5 rounded text-primary font-mono">{children}</code>
  );
}

function TableBlock({ children }: { children: string }) {
  const lines = children.trim().split("\n");
  const headers = lines[0].split("|").filter(Boolean).map((h) => h.trim());
  const rows = lines.slice(2).map((line) =>
    line.split("|").filter(Boolean).map((c) => c.trim())
  );
  return (
    <div className="overflow-x-auto my-2">
      <table className="w-full text-xs border-collapse">
        <thead>
          <tr>
            {headers.map((h, i) => (
              <th key={i} className="text-left text-primary font-semibold border border-white/10 px-3 py-1.5 bg-gray-800/60">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td key={j} className="text-gray-300 border border-white/10 px-3 py-1.5">{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function DemoGuide() {
  const { t } = useLanguage();
  const [activeSection, setActiveSection] = useState("overview");

  const content = (t.demo as unknown as Record<string, string>)[`${activeSection}Content`];

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-500 to-orange-600 flex items-center justify-center text-sm font-bold">D</div>
          <div>
            <h1 className="text-xl font-bold">Demo Guide</h1>
            <p className="text-xs text-gray-400">Interactive Demonstrations</p>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5 mb-6">
        {sections.map((s) => (
          <button
            key={s}
            onClick={() => setActiveSection(s)}
            className={`flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
              activeSection === s
                ? "bg-primary/20 text-primary border border-primary/30"
                : "text-gray-500 border border-transparent hover:border-white/10 hover:text-gray-300"
            }`}
          >
            <span className="text-sm">{sectionIcons[s]}</span>
            {(t.demo.sections as Record<string, string>)[s]}
          </button>
        ))}
      </div>

      <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
        <ReactMarkdown
          components={{
            code({ className, children, ...props }) {
              const match = /language-(\w+)/.exec(className || "");
              if (match) {
                return <CodeBlock>{String(children)}</CodeBlock>;
              }
              return <InlineCode>{String(children)}</InlineCode>;
            },
            pre({ children }) {
              return <>{children}</>;
            },
            table({ children }) {
              return <div className="overflow-x-auto my-2"><table className="w-full text-xs border-collapse">{children}</table></div>;
            },
            th({ children }) {
              return <th className="text-left text-primary font-semibold border border-white/10 px-3 py-1.5 bg-gray-800/60">{children}</th>;
            },
            td({ children }) {
              return <td className="text-gray-300 border border-white/10 px-3 py-1.5">{children}</td>;
            },
            h3({ children }) {
              return <h3 className="text-sm font-semibold text-primary mt-3 mb-1">{children}</h3>;
            },
            h4({ children }) {
              return <h4 className="text-xs font-semibold text-secondary mt-2 mb-1">{children}</h4>;
            },
            strong({ children }) {
              return <strong className="text-gray-200 font-semibold">{children}</strong>;
            },
            p({ children }) {
              return <p className="text-xs text-gray-400 leading-relaxed my-1.5">{children}</p>;
            },
            ul({ children }) {
              return <ul className="list-disc list-inside text-xs text-gray-400 space-y-0.5 my-1">{children}</ul>;
            },
            ol({ children }) {
              return <ol className="list-decimal list-inside text-xs text-gray-400 space-y-0.5 my-1">{children}</ol>;
            },
            li({ children }) {
              return <li className="text-xs text-gray-400">{children}</li>;
            },
            hr() {
              return <hr className="border-white/5 my-3" />;
            },
          }}
        >
          {content || ""}
        </ReactMarkdown>
      </div>
    </div>
  );
}
