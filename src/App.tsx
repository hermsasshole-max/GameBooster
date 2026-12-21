import { useState } from "react";
import { Download } from "lucide-react";
import { ConfigBuilder } from "./components/ConfigBuilder";
import { DesktopPreview } from "./components/DesktopPreview";
import { SourceViewer } from "./components/SourceViewer";
import { BoosterConfigState, DEFAULT_CONFIG, downloadTextFile } from "./data/defaults";
import { DELIVERABLES } from "./data/generatedDeliverables";

type ActiveTab = "preview" | "config" | "files";

const TABS: Array<{ id: ActiveTab; label: string }> = [
  { id: "preview", label: "Desktop Preview" },
  { id: "config", label: "Config Builder" },
  { id: "files", label: "Source Files" },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("preview");
  const [config, setConfig] = useState<BoosterConfigState>(DEFAULT_CONFIG);

  const handleDownloadMain = () => {
    downloadTextFile("main.py", DELIVERABLES["main.py"], "text/x-python;charset=utf-8");
  };

  return (
    <div className="min-h-screen bg-[#0B0F14] text-[#E8EEF5] flex flex-col">
      {/* Strict 3-zone single-row header */}
      <header className="sticky top-0 z-20 bg-[#0B0F14]/95 backdrop-blur border-b border-[#243142]">
        <div className="max-w-[1200px] mx-auto px-6 h-16 flex items-center justify-between gap-8">
          {/* Zone 1: Single-line Brand wordmark */}
          <button
            type="button"
            onClick={() => setActiveTab("preview")}
            className="text-lg font-bold tracking-tight text-[#E8EEF5] whitespace-nowrap shrink-0 cursor-pointer"
          >
            GameModeBooster
          </button>

          {/* Zone 2: Clean single-line nav links */}
          <nav className="flex items-center gap-6 overflow-x-auto" aria-label="Workspace sections">
            {TABS.map((tab) => {
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`py-1 text-sm font-medium transition-colors whitespace-nowrap shrink-0 border-b-2 cursor-pointer ${
                    isActive
                      ? "text-[#E8EEF5] border-[#10B981]"
                      : "text-[#8FA0B5] border-transparent hover:text-[#E8EEF5]"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </nav>

          {/* Zone 3: Single primary action */}
          <button
            type="button"
            onClick={handleDownloadMain}
            className="hidden sm:inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#10B981] hover:bg-[#059669] text-xs font-semibold text-[#06281E] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" aria-hidden="true" />
            Download main.py
          </button>
        </div>
      </header>

      {/* Main viewport */}
      <main className="flex-1 max-w-[1200px] w-full mx-auto px-6 py-8">
        {activeTab === "preview" && <DesktopPreview config={config} />}
        {activeTab === "config" && <ConfigBuilder config={config} onChange={setConfig} />}
        {activeTab === "files" && <SourceViewer />}
      </main>
    </div>
  );
}
