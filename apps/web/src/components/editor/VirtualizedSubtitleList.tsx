"use client";

import React, { useMemo, useState } from "react";
import { AlertTriangle, Merge, Scissors, Trash2 } from "lucide-react";
import type { SubtitleEntry } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface VirtualizedSubtitleListProps {
  entries: SubtitleEntry[];
  selectedEntryId: string | null;
  onSelect: (entry: SubtitleEntry) => void;
  onEditText: (entry: SubtitleEntry, nextText: string) => Promise<void>;
  onSplit: (entry: SubtitleEntry) => Promise<void>;
  onMergeNext: (entry: SubtitleEntry) => Promise<void>;
  onDelete: (entry: SubtitleEntry) => Promise<void>;
}

const ROW_HEIGHT = 136;
const VIEWPORT_HEIGHT = 520;
const OVERSCAN = 4;

function formatMs(ms: number): string {
  const totalSec = Math.floor(ms / 1000);
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  const rem = ms % 1000;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}.${String(rem).padStart(3, "0")}`;
}

export function VirtualizedSubtitleList({
  entries,
  selectedEntryId,
  onSelect,
  onEditText,
  onSplit,
  onMergeNext,
  onDelete,
}: VirtualizedSubtitleListProps): React.JSX.Element {
  const { t } = useI18n();
  const [scrollTop, setScrollTop] = useState<number>(0);

  const { startIdx, endIdx, totalHeight } = useMemo(() => {
    const total = entries.length * ROW_HEIGHT;
    const start = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - OVERSCAN);
    const visibleCount = Math.ceil(VIEWPORT_HEIGHT / ROW_HEIGHT) + OVERSCAN * 2;
    const end = Math.min(entries.length, start + visibleCount);
    return { startIdx: start, endIdx: end, totalHeight: total };
  }, [entries.length, scrollTop]);

  const visibleRows = entries.slice(startIdx, endIdx);

  return (
    <div
      onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
      style={{ height: VIEWPORT_HEIGHT }}
      className="relative overflow-y-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
    >
      <div style={{ height: totalHeight, position: "relative" }}>
        {visibleRows.map((entry, idx) => {
          const absIdx = startIdx + idx;
          const isSelected = entry.id === selectedEntryId;
          return (
            <div
              key={entry.id}
              onClick={() => onSelect(entry)}
              style={{
                position: "absolute",
                top: absIdx * ROW_HEIGHT,
                left: 0,
                right: 0,
                height: ROW_HEIGHT,
              }}
              className={`cursor-pointer border-b border-slate-200 p-3 transition-colors dark:border-slate-800 ${
                isSelected
                  ? "bg-blue-50/70 dark:bg-blue-950/30"
                  : "hover:bg-slate-50 dark:hover:bg-slate-800/50"
              }`}
            >
              <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2 font-mono text-slate-600 dark:text-slate-400">
                  <span>#{absIdx + 1}</span>
                  <span>
                    {formatMs(entry.start_ms)} → {formatMs(entry.end_ms)}
                  </span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] dark:bg-slate-800">
                    {entry.status}
                  </span>
                  {entry.flags.length > 0 && (
                    <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                      <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                      {entry.flags.join(", ")}
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void onSplit(entry);
                    }}
                    title={t("editor.split")}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-0.5 text-[11px] hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                  >
                    <Scissors className="h-3 w-3" aria-hidden="true" />
                    <span>{t("editor.split")}</span>
                  </button>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void onMergeNext(entry);
                    }}
                    title={t("editor.mergeNext")}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-0.5 text-[11px] hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                  >
                    <Merge className="h-3 w-3" aria-hidden="true" />
                    <span>{t("editor.mergeNext")}</span>
                  </button>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void onDelete(entry);
                    }}
                    title={t("editor.delete")}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-0.5 text-[11px] text-red-600 hover:bg-red-50 dark:border-slate-700 dark:text-red-400 dark:hover:bg-red-950/30"
                  >
                    <Trash2 className="h-3 w-3" aria-hidden="true" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="truncate rounded bg-slate-50 px-2.5 py-1.5 text-sm text-slate-700 dark:bg-slate-950 dark:text-slate-300">
                  {entry.source_text ?? "—"}
                </div>
                <input
                  type="text"
                  defaultValue={entry.translated_text ?? ""}
                  aria-label={`${t("editor.targetLabel")} #${absIdx + 1}`}
                  onBlur={(e) => void onEditText(entry, e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
