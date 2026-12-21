import { useMemo, useState } from "react";
import { Check, Copy, Download, Lock, RotateCcw, Search } from "lucide-react";
import {
  BoosterConfigState,
  CRITICAL_SYSTEM_WHITELIST,
  DEFAULT_CONFIG,
  downloadTextFile,
} from "../data/defaults";

interface ConfigBuilderProps {
  config: BoosterConfigState;
  onChange: (next: BoosterConfigState) => void;
}

function parseLines(raw: string, normalizeExe: boolean): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const line of raw.split("\n")) {
    let cleaned = line.trim();
    if (!cleaned) continue;
    if (normalizeExe) {
      cleaned = cleaned.toLowerCase();
      if (!cleaned.includes(".") && !cleaned.includes(" ")) {
        cleaned = `${cleaned}.exe`;
      }
    }
    const key = cleaned.toLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      out.push(cleaned);
    }
  }
  return out;
}

export function ConfigBuilder({ config, onChange }: ConfigBuilderProps) {
  const [killText, setKillText] = useState(config.kill_list.join("\n"));
  const [whitelistText, setWhitelistText] = useState(config.user_whitelist.join("\n"));
  const [servicesText, setServicesText] = useState(config.target_services.join("\n"));
  const [lockedSearch, setLockedSearch] = useState("");
  const [showLocked, setShowLocked] = useState(false);
  const [copied, setCopied] = useState(false);

  const lockedSet = useMemo(() => new Set(CRITICAL_SYSTEM_WHITELIST), []);

  const blockedKillEntries = useMemo(
    () => config.kill_list.filter((item) => lockedSet.has(item.toLowerCase())),
    [config.kill_list, lockedSet]
  );

  const filteredLocked = useMemo(() => {
    const q = lockedSearch.trim().toLowerCase();
    if (!q) return CRITICAL_SYSTEM_WHITELIST;
    return CRITICAL_SYSTEM_WHITELIST.filter((name) => name.includes(q));
  }, [lockedSearch]);

  const jsonOutput = useMemo(() => JSON.stringify(config, null, 2), [config]);

  const applyLists = (nextKill: string, nextWl: string, nextSvc: string) => {
    onChange({
      ...config,
      kill_list: parseLines(nextKill, true),
      user_whitelist: parseLines(nextWl, true),
      target_services: parseLines(nextSvc, false),
    });
  };

  const handleReset = () => {
    setKillText(DEFAULT_CONFIG.kill_list.join("\n"));
    setWhitelistText(DEFAULT_CONFIG.user_whitelist.join("\n"));
    setServicesText(DEFAULT_CONFIG.target_services.join("\n"));
    onChange({ ...DEFAULT_CONFIG });
  };

  const handleCopyJson = async () => {
    try {
      await navigator.clipboard.writeText(jsonOutput);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API may be blocked in restricted contexts
    }
  };

  return (
    <div className="space-y-5">
      {/* Switches bar */}
      <div className="rounded-xl bg-[#121821] border border-[#243142] p-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-semibold text-[#E8EEF5]">Optimization Modules</h2>
            <p className="text-xs text-[#8FA0B5] mt-0.5">
              Changes sync immediately to Desktop Preview and export directly as <span className="font-mono text-[#CBD5E1]">config.json</span>.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#18212D] hover:bg-[#243142] text-xs font-medium text-[#F59E0B] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
              Reset Defaults
            </button>
            <button
              type="button"
              onClick={handleCopyJson}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#18212D] hover:bg-[#243142] text-xs font-medium text-[#E8EEF5] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-[#10B981]" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
              {copied ? "Copied JSON" : "Copy JSON"}
            </button>
            <button
              type="button"
              onClick={() => downloadTextFile("config.json", jsonOutput, "application/json")}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#38BDF8] hover:bg-[#0EA5E9] text-xs font-semibold text-[#05202E] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              Export config.json
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <ToggleOption
            label="Switch Power Plan"
            description="Ultimate Performance, fallback High Performance"
            checked={config.switch_power_plan}
            onChange={(val) => onChange({ ...config, switch_power_plan: val })}
          />
          <ToggleOption
            label="Trim RAM Working Sets"
            description="Safely calls PSAPI EmptyWorkingSet"
            checked={config.trim_ram}
            onChange={(val) => onChange({ ...config, trim_ram: val })}
          />
          <ToggleOption
            label="Pause Services"
            description="Stops safe non-essential services, restarts on exit"
            checked={config.pause_services}
            onChange={(val) => onChange({ ...config, pause_services: val })}
          />
          <ToggleOption
            label="Force-Kill Fallback"
            description="Escalates only if graceful terminate times out"
            checked={config.force_kill_fallback}
            onChange={(val) => onChange({ ...config, force_kill_fallback: val })}
          />
        </div>
      </div>

      {blockedKillEntries.length > 0 && (
        <div className="rounded-xl border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-4 py-3 text-xs text-[#FCD34D]">
          Locked system protection overrides Kill List entries:{" "}
          <span className="font-mono">{blockedKillEntries.join(", ")}</span> will always be skipped.
        </div>
      )}

      {/* Three list editors */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <ListEditor
          title="Kill List"
          subtitle="One executable per line. Closed when Game Mode turns on."
          count={config.kill_list.length}
          value={killText}
          onChange={(v) => {
            setKillText(v);
            applyLists(v, whitelistText, servicesText);
          }}
        />
        <ListEditor
          title="Custom Whitelist"
          subtitle="Protected alongside core Windows, driver, and Steam rules."
          count={config.user_whitelist.length}
          value={whitelistText}
          onChange={(v) => {
            setWhitelistText(v);
            applyLists(killText, v, servicesText);
          }}
        />
        <ListEditor
          title="Services to Pause"
          subtitle="Paused while Game Mode is active and restarted automatically."
          count={config.target_services.length}
          value={servicesText}
          onChange={(v) => {
            setServicesText(v);
            applyLists(killText, whitelistText, v);
          }}
        />
      </div>

      {/* Immutable system whitelist accordion */}
      <div className="rounded-xl bg-[#121821] border border-[#243142] overflow-hidden">
        <button
          type="button"
          onClick={() => setShowLocked((s) => !s)}
          className="w-full flex items-center justify-between gap-4 px-5 py-4 text-left hover:bg-[#18212D]/60 transition-colors cursor-pointer"
        >
          <div className="flex items-center gap-3 min-w-0">
            <Lock className="w-4 h-4 text-[#10B981] shrink-0" aria-hidden="true" />
            <div className="min-w-0">
              <div className="text-sm font-semibold text-[#E8EEF5]">
                Locked System Whitelist ({CRITICAL_SYSTEM_WHITELIST.length} processes)
              </div>
              <div className="text-xs text-[#8FA0B5]">
                Core Windows, GPU drivers, audio drivers, anti-cheat engines, and Steam executables that can never be closed.
              </div>
            </div>
          </div>
          <span className="text-xs font-medium text-[#38BDF8] whitespace-nowrap shrink-0">
            {showLocked ? "Hide List" : "Inspect List"}
          </span>
        </button>

        {showLocked && (
          <div className="px-5 pb-5 border-t border-[#243142] pt-4 space-y-3">
            <div className="relative max-w-sm">
              <Search className="w-4 h-4 text-[#64748B] absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
              <input
                type="text"
                value={lockedSearch}
                onChange={(e) => setLockedSearch(e.target.value)}
                placeholder="Filter protected process..."
                className="w-full pl-9 pr-3 py-2 rounded-lg bg-[#080C10] border border-[#243142] text-xs text-[#E8EEF5] placeholder:text-[#64748B] focus:outline-none focus:border-[#38BDF8]"
              />
            </div>

            <div className="max-h-60 overflow-y-auto rounded-lg bg-[#080C10] border border-[#243142] p-3 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-1.5 font-mono text-xs text-[#CBD5E1]">
              {filteredLocked.map((item) => (
                <div key={item} className="truncate px-1.5 py-0.5">
                  {item}
                </div>
              ))}
              {filteredLocked.length === 0 && (
                <div className="col-span-full text-[#64748B] py-4 text-center">
                  No protected processes match "{lockedSearch}".
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function ToggleOption({
  label,
  description,
  checked,
  onChange,
}: {
  label: string;
  description: string;
  checked: boolean;
  onChange: (val: boolean) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onChange(!checked)}
      role="switch"
      aria-checked={checked}
      className="flex items-start justify-between gap-3 rounded-lg bg-[#0B0F14] border border-[#243142] hover:border-[#334459] px-3.5 py-3 text-left transition-colors cursor-pointer"
    >
      <div className="min-w-0">
        <div className="text-xs font-semibold text-[#E8EEF5]">{label}</div>
        <div className="text-[11px] text-[#8FA0B5] mt-0.5 leading-snug">{description}</div>
      </div>
      <span
        className={`relative inline-flex h-5 w-9 shrink-0 rounded-full transition-colors mt-0.5 ${
          checked ? "bg-[#10B981]" : "bg-[#243142]"
        }`}
      >
        <span
          className={`inline-block h-4 w-4 rounded-full bg-white transition-transform mt-0.5 ${
            checked ? "translate-x-4.5" : "translate-x-0.5"
          }`}
        />
      </span>
    </button>
  );
}

function ListEditor({
  title,
  subtitle,
  count,
  value,
  onChange,
}: {
  title: string;
  subtitle: string;
  count: number;
  value: string;
  onChange: (val: string) => void;
}) {
  return (
    <div className="rounded-xl bg-[#121821] border border-[#243142] p-4 flex flex-col gap-2.5">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-[#E8EEF5]">{title}</h3>
        <span className="text-xs font-mono tabular-nums text-[#8FA0B5]">{count} items</span>
      </div>
      <p className="text-xs text-[#8FA0B5]">{subtitle}</p>
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        spellCheck={false}
        rows={16}
        className="w-full flex-1 rounded-lg bg-[#080C10] border border-[#243142] p-3 font-mono text-xs leading-relaxed text-[#E8EEF5] focus:outline-none focus:border-[#38BDF8] resize-y"
      />
    </div>
  );
}
