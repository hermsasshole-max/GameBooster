import { useEffect, useRef, useState } from "react";
import { Download, RotateCcw, Trash2 } from "lucide-react";
import {
  BoosterConfigState,
  CRITICAL_SERVICES_WHITELIST,
  CRITICAL_SYSTEM_WHITELIST,
  SIMULATED_RUNNING_APPS,
  downloadTextFile,
} from "../data/defaults";

type LogLevel = "INFO" | "OK" | "SKIP" | "WARN" | "ERROR";

interface LogEntry {
  id: number;
  time: string;
  level: LogLevel;
  message: string;
}

interface DesktopPreviewProps {
  config: BoosterConfigState;
}

const LEVEL_COLORS: Record<LogLevel, string> = {
  INFO: "text-[#38BDF8]",
  OK: "text-[#10B981]",
  SKIP: "text-[#A78BFA]",
  WARN: "text-[#F59E0B]",
  ERROR: "text-[#EF4444]",
};

function nowTime() {
  const d = new Date();
  return d.toTimeString().slice(0, 8);
}

const SYSTEM_LOCKED_SET = new Set(CRITICAL_SYSTEM_WHITELIST);

export function DesktopPreview({ config }: DesktopPreviewProps) {
  const [active, setActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ramPercent, setRamPercent] = useState(54.2);
  const [availableGb, setAvailableGb] = useState(14.66);
  const [powerPlan, setPowerPlan] = useState("Balanced");
  const [procCount, setProcCount] = useState(184);
  const [pausedServices, setPausedServices] = useState<string[]>([]);
  const [logs, setLogs] = useState<LogEntry[]>([
    {
      id: 1,
      time: nowTime(),
      level: "INFO",
      message: "GameModeBooster v1.0.0 started (Administrator).",
    },
    {
      id: 2,
      time: nowTime(),
      level: "INFO",
      message: "Config file: C:\\Tools\\GameModeBooster\\config.json",
    },
    {
      id: 3,
      time: nowTime(),
      level: "INFO",
      message: "Interactive web simulation ready — toggle Game Mode to preview the workflow.",
    },
  ]);

  const nextIdRef = useRef(4);
  const logEndRef = useRef<HTMLDivElement>(null);
  const timersRef = useRef<number[]>([]);

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  useEffect(() => {
    return () => {
      timersRef.current.forEach((t) => window.clearTimeout(t));
    };
  }, []);

  const pushLog = (level: LogLevel, message: string) => {
    setLogs((prev) => [
      ...prev,
      { id: nextIdRef.current++, time: nowTime(), level, message },
    ]);
  };

  const scheduleSteps = (steps: Array<{ delay: number; run: () => void }>) => {
    timersRef.current.forEach((t) => window.clearTimeout(t));
    timersRef.current = steps.map((step) =>
      window.setTimeout(step.run, step.delay)
    );
  };

  const handleToggle = () => {
    if (busy) return;
    setBusy(true);

    if (!active) {
      const killSet = new Set(config.kill_list.map((p) => p.toLowerCase()));
      const userWlSet = new Set(config.user_whitelist.map((p) => p.toLowerCase()));

      const toClose: string[] = [];
      const toSkip: Array<{ name: string; reason: string }> = [];

      for (const proc of SIMULATED_RUNNING_APPS) {
        if (!killSet.has(proc)) continue;
        if (SYSTEM_LOCKED_SET.has(proc)) {
          toSkip.push({ name: proc, reason: "system/driver/anti-cheat whitelist" });
        } else if (userWlSet.has(proc)) {
          toSkip.push({ name: proc, reason: "custom user whitelist" });
        } else {
          toClose.push(proc);
        }
      }

      const validServices: string[] = [];
      const skippedServices: string[] = [];
      for (const svc of config.target_services) {
        if (CRITICAL_SERVICES_WHITELIST.has(svc.toLowerCase())) {
          skippedServices.push(svc);
        } else {
          validServices.push(svc);
        }
      }

      const steps: Array<{ delay: number; run: () => void }> = [];
      let delay = 0;

      steps.push({
        delay,
        run: () => {
          pushLog("INFO", "Enabling Game Mode...");
          pushLog(
            "INFO",
            "Saved previous power plan: Balanced (381b4222-f694-41f0-9685-ff5bb260df2e)."
          );
        },
      });

      delay += 280;
      if (config.switch_power_plan) {
        steps.push({
          delay,
          run: () => {
            setPowerPlan("Ultimate Performance");
            pushLog(
              "OK",
              "Power plan switched to Ultimate Performance (e9a42b02-d5df-448d-aa00-03f14749eb61)."
            );
          },
        });
      } else {
        steps.push({
          delay,
          run: () => pushLog("INFO", "Power plan switching disabled in settings."),
        });
      }

      for (const skip of toSkip) {
        delay += 140;
        steps.push({
          delay,
          run: () => pushLog("SKIP", `Protected ${skip.name} (${skip.reason}).`),
        });
      }

      for (let i = 0; i < toClose.length; i++) {
        const proc = toClose[i];
        const pid = 4120 + i * 317;
        delay += 150;
        steps.push({
          delay,
          run: () => {
            setProcCount((c) => Math.max(120, c - 1));
            pushLog("OK", `Closed ${proc} (PID ${pid}).`);
          },
        });
      }

      if (toClose.length === 0) {
        delay += 150;
        steps.push({
          delay,
          run: () => pushLog("INFO", "No targeted background apps were currently running."),
        });
      }

      if (config.pause_services) {
        for (const svc of skippedServices) {
          delay += 130;
          steps.push({
            delay,
            run: () => pushLog("SKIP", `Protected Windows service '${svc}' (whitelist).`),
          });
        }
        for (const svc of validServices) {
          delay += 140;
          steps.push({
            delay,
            run: () => pushLog("OK", `Paused service '${svc}'.`),
          });
        }
      } else {
        delay += 140;
        steps.push({
          delay,
          run: () => pushLog("INFO", "Background service pausing disabled in settings."),
        });
      }

      delay += 260;
      const freedMb = config.trim_ram ? 1480 + toClose.length * 290 : 0;
      if (config.trim_ram) {
        steps.push({
          delay,
          run: () => {
            const freedGb = freedMb / 1024;
            setRamPercent((p) => Number(Math.max(24.0, p - (freedGb / 32) * 100).toFixed(1)));
            setAvailableGb((g) => Number(Math.min(28.0, g + freedGb).toFixed(2)));
            pushLog(
              "OK",
              `Trimmed RAM working sets across 62 process(es) (skipped 118 protected/locked). Freed ~${freedMb.toFixed(1)} MB.`
            );
          },
        });
      } else {
        steps.push({
          delay,
          run: () => pushLog("INFO", "RAM working-set trimming disabled in settings."),
        });
      }

      delay += 180;
      steps.push({
        delay,
        run: () => {
          setPausedServices(config.pause_services ? validServices : []);
          setActive(true);
          setBusy(false);
          pushLog(
            "OK",
            `Game Mode ACTIVE — closed ${toClose.length} app(s), paused ${config.pause_services ? validServices.length : 0} service(s), freed ${freedMb.toFixed(1)} MB RAM.`
          );
        },
      });

      scheduleSteps(steps);
    } else {
      const steps: Array<{ delay: number; run: () => void }> = [];
      let delay = 0;

      steps.push({
        delay,
        run: () => pushLog("INFO", "Disabling Game Mode (User toggled off)..."),
      });

      delay += 260;
      steps.push({
        delay,
        run: () => {
          setPowerPlan("Balanced");
          pushLog(
            "OK",
            "Restored power plan: Balanced (381b4222-f694-41f0-9685-ff5bb260df2e)."
          );
        },
      });

      for (const svc of [...pausedServices].reverse()) {
        delay += 150;
        steps.push({
          delay,
          run: () => pushLog("OK", `Restarted service '${svc}'.`),
        });
      }

      delay += 200;
      steps.push({
        delay,
        run: () => {
          setPausedServices([]);
          setRamPercent(54.2);
          setAvailableGb(14.66);
          setProcCount(184);
          setActive(false);
          setBusy(false);
          pushLog(
            "OK",
            `Game Mode DISABLED — power plan restored: Yes, restarted ${pausedServices.length} service(s).`
          );
        },
      });

      scheduleSteps(steps);
    }
  };

  const handleSaveLog = () => {
    const content = logs.map((l) => `[${l.time}] ${l.level.padEnd(5, " ")} ${l.message}`).join("\n");
    downloadTextFile("gamemodebooster_log_preview.txt", content);
  };

  return (
    <div className="space-y-5">
      {/* Desktop window chrome representing customtkinter main.py */}
      <div className="rounded-xl border border-[#243142] bg-[#0B0F14] overflow-hidden">
        {/* Simulated Windows title bar */}
        <div className="flex items-center justify-between px-4 py-2.5 bg-[#080C10] border-b border-[#1E2937] text-xs text-[#8FA0B5]">
          <span className="font-medium text-[#CBD5E1]">GameModeBooster v1.0.0 — Desktop Preview</span>
          <span className="font-mono text-[11px]">Windows 10/11 · customtkinter · psutil</span>
        </div>

        {/* App header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-6 py-4 bg-[#121821] border-b border-[#243142]">
          <div>
            <h2 className="text-xl font-bold tracking-tight text-[#E8EEF5]">GameModeBooster</h2>
            <p className="text-xs text-[#8FA0B5] mt-0.5">
              Windows 10/11 Performance &amp; Background Process Manager
            </p>
          </div>
          <div className="text-xs font-semibold text-[#10B981] bg-[#18212D] border border-[#243142] rounded-lg px-3.5 py-2 whitespace-nowrap shrink-0 self-start sm:self-auto">
            Administrator
          </div>
        </div>

        {/* Main body */}
        <div className="p-5 sm:p-6 space-y-4">
          {/* Hero toggle card */}
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5 p-6 rounded-xl bg-[#121821] border border-[#243142]">
            <div className="min-w-0">
              <div className="text-[11px] font-semibold tracking-wider text-[#8FA0B5]">
                Current state
              </div>
              <div
                className={`text-2xl font-bold mt-1 transition-colors ${
                  busy
                    ? "text-[#38BDF8]"
                    : active
                    ? "text-[#10B981]"
                    : "text-[#E8EEF5]"
                }`}
              >
                {busy
                  ? active
                    ? "Restoring system state..."
                    : "Applying Game Mode optimizations..."
                  : active
                  ? "Game Mode Active — Boost Engaged"
                  : "Normal Mode — Ready to Boost"}
              </div>
              <p className="text-xs text-[#8FA0B5] mt-1.5 max-w-xl">
                Protects Windows core processes, GPU &amp; audio drivers, anti-cheat engines,
                Steam, and active game executables. Changes revert automatically when disabled or closed.
              </p>
            </div>

            <button
              type="button"
              onClick={handleToggle}
              disabled={busy}
              className={`shrink-0 w-full lg:w-[260px] h-16 rounded-xl font-bold text-sm tracking-wide transition-colors cursor-pointer disabled:cursor-not-allowed whitespace-nowrap focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#10B981] ${
                busy
                  ? "bg-[#18212D] text-[#8FA0B5] border border-[#243142]"
                  : active
                  ? "bg-[#EF4444] hover:bg-[#DC2626] text-white"
                  : "bg-[#10B981] hover:bg-[#059669] text-[#06281E]"
              }`}
            >
              {busy
                ? active
                  ? "RESTORING..."
                  : "BOOSTING..."
                : active
                ? "DISABLE GAME MODE"
                : "ENABLE GAME MODE"}
            </button>
          </div>

          {/* 4-column metrics */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <MetricCard label="RAM Usage" value={`${ramPercent.toFixed(1)}%`} />
            <MetricCard label="Available RAM" value={`${availableGb.toFixed(2)} GB`} />
            <MetricCard label="Active Power Plan" value={powerPlan} />
            <MetricCard label="Running Processes" value={String(procCount)} />
          </div>

          {/* Live log window */}
          <div className="rounded-xl bg-[#121821] border border-[#243142] p-4 space-y-3">
            <div className="flex items-center justify-between gap-4">
              <h3 className="text-sm font-semibold text-[#E8EEF5]">Live Activity Log</h3>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={handleSaveLog}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#18212D] hover:bg-[#243142] text-xs font-medium text-[#E8EEF5] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" aria-hidden="true" />
                  Save Log
                </button>
                <button
                  type="button"
                  onClick={() => setLogs([])}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#18212D] hover:bg-[#243142] text-xs font-medium text-[#E8EEF5] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                  Clear
                </button>
                {active && !busy && (
                  <button
                    type="button"
                    onClick={handleToggle}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#18212D] hover:bg-[#243142] text-xs font-medium text-[#F59E0B] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                    Restore Now
                  </button>
                )}
              </div>
            </div>

            <div className="h-72 overflow-y-auto rounded-lg bg-[#080C10] border border-[#243142] p-3.5 font-mono text-xs leading-relaxed">
              {logs.length === 0 ? (
                <div className="text-[#64748B] py-12 text-center">
                  Log cleared. Toggle Game Mode to stream simulated actions.
                </div>
              ) : (
                logs.map((entry) => (
                  <div key={entry.id} className="whitespace-pre-wrap break-words">
                    <span className="text-[#64748B] tabular-nums">[{entry.time}]</span>{" "}
                    <span className={`font-semibold inline-block w-12 ${LEVEL_COLORS[entry.level]}`}>
                      {entry.level}
                    </span>{" "}
                    <span className="text-[#D8E2EE]">{entry.message}</span>
                  </div>
                ))
              )}
              <div ref={logEndRef} />
            </div>
          </div>
        </div>
      </div>

      {/* Quiet mechanism explanation */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#8FA0B5] px-1">
        <span>Preview simulates local edits from Config Builder</span>
        <span aria-hidden="true">·</span>
        <span className="tabular-nums">{CRITICAL_SYSTEM_WHITELIST.length} locked system processes</span>
        <span aria-hidden="true">·</span>
        <span className="tabular-nums">{config.kill_list.length} kill targets</span>
        <span aria-hidden="true">·</span>
        <span className="tabular-nums">{config.user_whitelist.length} custom whitelisted</span>
        <span aria-hidden="true">·</span>
        <span className="tabular-nums">{config.target_services.length} services</span>
      </div>
    </div>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-[#121821] border border-[#243142] px-4 py-3.5 min-w-0">
      <div className="text-[11px] text-[#8FA0B5] truncate">{label}</div>
      <div className="text-base font-bold text-[#E8EEF5] mt-1 font-mono tabular-nums truncate">
        {value}
      </div>
    </div>
  );
}
