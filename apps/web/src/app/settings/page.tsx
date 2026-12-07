"use client";

import React, { useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { SystemHealthPanel } from "@/components/SystemHealthPanel";
import { useSystemStatus } from "@/features/system/useSystemStatus";
import { apiClient } from "@/lib/api/client";
import type { TranslationSettingsResponse } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

export default function SettingsPage(): React.JSX.Element {
  const { t } = useI18n();
  const system = useSystemStatus();
  const [translationSettings, setTranslationSettings] =
    useState<TranslationSettingsResponse | null>(null);

  useEffect(() => {
    void apiClient.getTranslationSettings().then(setTranslationSettings).catch(() => {});
  }, []);

  return (
    <div className="min-h-screen">
      <Header onRefresh={() => void system.refresh()} />
      <main className="mx-auto max-w-5xl space-y-6 px-6 py-6">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          {t("settings.title")}
        </h2>

        <SystemHealthPanel
          health={system.health}
          capabilities={system.capabilities}
          loading={system.loading}
          error={system.error}
        />

        <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-3 text-base font-semibold text-slate-900 dark:text-slate-100">
            {t("settings.providersTitle")}
          </h3>
          <div className="divide-y divide-slate-200 dark:divide-slate-800">
            {(translationSettings?.providers ?? []).map((p) => (
              <div key={p.provider_name} className="flex items-center justify-between py-3 text-sm">
                <div>
                  <span className="font-medium uppercase">{p.provider_name}</span>{" "}
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs dark:bg-slate-800">
                    {p.is_cloud ? t("settings.cloudBadge") : t("settings.localBadge")}
                  </span>
                  {p.model_name && (
                    <span className="ml-2 text-xs text-slate-500">{p.model_name}</span>
                  )}
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    p.status === "ready"
                      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                      : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  {p.status === "ready"
                    ? t("settings.statusReady")
                    : p.status === "not_configured"
                      ? t("settings.statusNotConfigured")
                      : t("settings.statusUnavailable")}
                </span>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
