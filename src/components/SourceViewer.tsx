import { useMemo, useState } from "react";
import { Check, Copy, Download, FileCode2, FileText, Workflow } from "lucide-react";
import { downloadTextFile } from "../data/defaults";
import { DELIVERABLES, DeliverableKey } from "../data/generatedDeliverables";

const FILE_META: Record<
  DeliverableKey,
  { label: string; downloadName: string; description: string; icon: typeof FileCode2 }
> = {
  "main.py": {
    label: "main.py",
    downloadName: "main.py",
    description: "Complete Windows 10/11 GameModeBooster application using customtkinter and psutil.",
    icon: FileCode2,
  },
  "requirements.txt": {
    label: "requirements.txt",
    downloadName: "requirements.txt",
    description: "Python dependencies for running locally or compiling on GitHub Actions.",
    icon: FileText,
  },
  ".github/workflows/build-exe.yml": {
    label: ".github/workflows/build-exe.yml",
    downloadName: "build-exe.yml",
    description: "GitHub Actions workflow compiling GameModeBooster.exe on windows-latest.",
    icon: Workflow,
  },
};

const FILE_KEYS: DeliverableKey[] = [
  "main.py",
  "requirements.txt",
  ".github/workflows/build-exe.yml",
];

export function SourceViewer() {
  const [selected, setSelected] = useState<DeliverableKey>("main.py");
  const [copiedKey, setCopiedKey] = useState<DeliverableKey | null>(null);

  const content = DELIVERABLES[selected];
  const meta = FILE_META[selected];
  const lines = useMemo(() => content.split("\n"), [content]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedKey(selected);
      window.setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // Clipboard API may be blocked in restricted contexts
    }
  };

  return (
    <div className="space-y-5">
      {/* File selector & actions */}
      <div className="rounded-xl bg-[#121821] border border-[#243142] overflow-hidden">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 px-4 py-3 border-b border-[#243142]">
          <div className="flex items-center gap-1 p-1 rounded-lg bg-[#0B0F14] overflow-x-auto">
            {FILE_KEYS.map((key) => {
              const Icon = FILE_META[key].icon;
              const isSelected = key === selected;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setSelected(key)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    isSelected
                      ? "bg-[#18212D] text-[#E8EEF5]"
                      : "text-[#8FA0B5] hover:text-[#E8EEF5]"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                  <span className="font-mono">{FILE_META[key].label}</span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <span className="text-xs font-mono tabular-nums text-[#8FA0B5] mr-1 hidden sm:inline">
              {lines.length} lines
            </span>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#18212D] hover:bg-[#243142] text-xs font-medium text-[#E8EEF5] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              {copiedKey === selected ? (
                <Check className="w-3.5 h-3.5 text-[#10B981]" aria-hidden="true" />
              ) : (
                <Copy className="w-3.5 h-3.5" aria-hidden="true" />
              )}
              {copiedKey === selected ? "Copied" : "Copy File"}
            </button>
            <button
              type="button"
              onClick={() => downloadTextFile(meta.downloadName, content)}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#10B981] hover:bg-[#059669] text-xs font-semibold text-[#06281E] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              Download {meta.downloadName}
            </button>
          </div>
        </div>

        <div className="px-4 py-2.5 bg-[#0E141C] border-b border-[#243142] text-xs text-[#8FA0B5]">
          {meta.description}
        </div>

        {/* Code display */}
        <div className="max-h-[620px] overflow-auto bg-[#080C10] p-4 font-mono text-xs leading-6">
          <table className="w-full border-collapse">
            <tbody>
              {lines.map((line, idx) => (
                <tr key={idx}>
                  <td className="select-none pr-4 text-right text-[#475569] tabular-nums align-top w-10">
                    {idx + 1}
                  </td>
                  <td className="text-[#D8E2EE] whitespace-pre">{line || " "}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Build steps */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <StepCard
          step="01"
          title="Commit the 3 files"
          body="Place main.py and requirements.txt at your repo root, and build-exe.yml inside .github/workflows/."
        />
        <StepCard
          step="02"
          title="Push to main"
          body="GitHub Actions starts a windows-latest runner, installs Python 3.11 and dependencies, and runs PyInstaller."
        />
        <StepCard
          step="03"
          title="Download the EXE"
          body="Open the Actions tab, select the latest run, and download GameModeBooster-Windows-EXE."
        />
      </div>
    </div>
  );
}

function StepCard({ step, title, body }: { step: string; title: string; body: string }) {
  return (
    <div className="rounded-xl bg-[#121821] border border-[#243142] p-5 space-y-1.5">
      <div className="text-xs font-mono text-[#10B981] tabular-nums">{step}</div>
      <div className="text-sm font-semibold text-[#E8EEF5]">{title}</div>
      <p className="text-xs text-[#8FA0B5] leading-relaxed">{body}</p>
    </div>
  );
}
