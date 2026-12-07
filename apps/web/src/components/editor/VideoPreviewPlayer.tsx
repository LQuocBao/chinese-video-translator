"use client";

import React, { useEffect, useRef } from "react";
import type { SubtitleStyleSettings } from "@/lib/api/types";

interface VideoPreviewPlayerProps {
  projectId: string;
  mediaId: string | null;
  visibleTrackIds: string[];
  displayWidth: number;
  displayHeight: number;
  style: SubtitleStyleSettings;
  seekMs: number | null;
  onTimeUpdateMs?: (ms: number) => void;
}

export function VideoPreviewPlayer({
  projectId,
  mediaId,
  visibleTrackIds,
  displayWidth,
  displayHeight,
  style,
  seekMs,
  onTimeUpdateMs,
}: VideoPreviewPlayerProps): React.JSX.Element {
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    const vid = videoRef.current;
    if (!vid || seekMs === null) return;
    vid.currentTime = seekMs / 1000;
  }, [seekMs]);

  useEffect(() => {
    const vid = videoRef.current;
    if (!vid || !mediaId || visibleTrackIds.length === 0) return;

    let destroyed = false;
    let instance: { destroy?: () => Promise<void> } | null = null;

    const params = new URLSearchParams();
    for (const id of visibleTrackIds) params.append("track_ids", id);
    params.set("display_width", String(displayWidth));
    params.set("display_height", String(displayHeight));
    params.set("font_name", style.font_name);
    params.set("font_size_pct", String(style.font_size_pct));
    params.set("primary_color", style.primary_color);
    params.set("margin_v_pct", String(style.margin_v_pct));

    const subUrl = `/api/proxy/projects/${encodeURIComponent(projectId)}/exports/preview-ass?${params.toString()}`;

    void (async () => {
      try {
        const mod = await import("jassub");
        if (destroyed || !videoRef.current) return;
        const JASSUB = mod.default;
        const renderer = new JASSUB({
          video: videoRef.current,
          subUrl,
          workerUrl: "/jassub/jassub-worker-modern.js",
          wasmUrl: "/jassub/jassub-worker.wasm",
          modernWasmUrl: "/jassub/jassub-worker-modern.wasm",
          fonts: ["/api/proxy/fonts/NotoSans.ttf", "/api/proxy/fonts/BeVietnamPro-Regular.ttf"],
          availableFonts: {
            "noto sans": "/api/proxy/fonts/NotoSans.ttf",
            "be vietnam pro": "/api/proxy/fonts/BeVietnamPro-Regular.ttf",
          },
          defaultFont: "noto sans",
          queryFonts: false,
        });
        instance = renderer as unknown as { destroy?: () => Promise<void> };
      } catch {
        // Fallback gracefully if WASM cannot initialize in headless unit tests
      }
    })();

    return () => {
      destroyed = true;
      if (instance?.destroy) {
        void instance.destroy();
      }
    };
  }, [projectId, mediaId, visibleTrackIds, displayWidth, displayHeight, style]);

  if (!mediaId) {
    return (
      <div className="flex aspect-video items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-100 text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
        —
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-black dark:border-slate-800">
      <video
        ref={videoRef}
        src={`/api/proxy/media/${encodeURIComponent(mediaId)}/stream`}
        controls
        playsInline
        onTimeUpdate={(e) => onTimeUpdateMs?.(Math.round(e.currentTarget.currentTime * 1000))}
        className="mx-auto max-h-[420px] w-full object-contain"
      />
    </div>
  );
}
