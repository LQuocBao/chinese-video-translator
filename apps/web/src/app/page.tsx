"use client";

import React, { useState } from "react";
import { CreateProjectModal } from "@/components/CreateProjectModal";
import { Header } from "@/components/Header";
import { ProjectList } from "@/components/ProjectList";
import { SystemHealthPanel } from "@/components/SystemHealthPanel";
import { useProjects } from "@/features/projects/useProjects";
import { useSystemStatus } from "@/features/system/useSystemStatus";

export default function DashboardPage(): React.JSX.Element {
  const system = useSystemStatus();
  const projects = useProjects();
  const [modalOpen, setModalOpen] = useState<boolean>(false);

  const handleRefreshAll = (): void => {
    void system.refresh();
    void projects.refresh();
  };

  return (
    <div className="min-h-screen">
      <Header onRefresh={handleRefreshAll} />

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-6">
        <SystemHealthPanel
          health={system.health}
          capabilities={system.capabilities}
          loading={system.loading}
          error={system.error}
        />

        <ProjectList
          projects={projects.projects}
          loading={projects.loading}
          error={projects.error}
          search={projects.search}
          includeArchived={projects.includeArchived}
          archivingId={projects.archivingId}
          onSearchChange={projects.setSearch}
          onIncludeArchivedChange={projects.setIncludeArchived}
          onOpenCreate={() => setModalOpen(true)}
          onArchive={projects.archiveProject}
        />
      </main>

      <CreateProjectModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSubmit={async (payload) => {
          await projects.createProject(payload);
        }}
      />
    </div>
  );
}
