"use client";

import React, { useState } from "react";
import type { ProjectCreateInput, ProjectKind, RightsStatus } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface CreateProjectModalProps {
  open: boolean;
  onClose: () => void;
  onSubmit: (payload: ProjectCreateInput) => Promise<void>;
}

export function CreateProjectModal({
  open,
  onClose,
  onSubmit,
}: CreateProjectModalProps): React.JSX.Element | null {
  const { t } = useI18n();
  const [name, setName] = useState<string>("");
  const [description, setDescription] = useState<string>("");
  const [kind, setKind] = useState<ProjectKind>("single");
  const [rightsStatus, setRightsStatus] = useState<RightsStatus>("unspecified");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>): Promise<void> => {
    e.preventDefault();
    if (!name.trim()) {
      setError(t("createModal.nameRequired"));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onSubmit({
        name: name.trim(),
        description: description.trim() || null,
        kind,
        rights_status: rightsStatus,
      });
      setName("");
      setDescription("");
      setKind("single");
      setRightsStatus("unspecified");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "UNKNOWN_ERROR");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-project-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <h2
          id="create-project-title"
          className="text-lg font-semibold text-slate-900 dark:text-slate-100"
        >
          {t("createModal.title")}
        </h2>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
          <div>
            <label
              htmlFor="project-name"
              className="block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              {t("createModal.nameLabel")}
            </label>
            <input
              id="project-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("createModal.namePlaceholder")}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
          </div>

          <div>
            <label
              htmlFor="project-description"
              className="block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              {t("createModal.descriptionLabel")}
            </label>
            <textarea
              id="project-description"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t("createModal.descriptionPlaceholder")}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="project-kind"
                className="block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                {t("createModal.kindLabel")}
              </label>
              <select
                id="project-kind"
                value={kind}
                onChange={(e) => setKind(e.target.value as ProjectKind)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              >
                <option value="single">{t("projects.kindSingle")}</option>
                <option value="series">{t("projects.kindSeries")}</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="project-rights"
                className="block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                {t("createModal.rightsLabel")}
              </label>
              <select
                id="project-rights"
                value={rightsStatus}
                onChange={(e) => setRightsStatus(e.target.value as RightsStatus)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              >
                <option value="unspecified">{t("projects.rightsUnspecified")}</option>
                <option value="own">{t("projects.rightsOwn")}</option>
                <option value="licensed">{t("projects.rightsLicensed")}</option>
                <option value="other">{t("projects.rightsOther")}</option>
              </select>
            </div>
          </div>

          {error && (
            <p className="text-sm text-red-600 dark:text-red-400" role="alert">
              {error}
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {t("createModal.cancel")}
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {submitting ? t("createModal.submitting") : t("createModal.submit")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
