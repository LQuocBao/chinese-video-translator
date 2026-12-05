import type {
  ApiErrorEnvelope,
  CapabilitiesResponse,
  HealthResponse,
  Project,
  ProjectCreateInput,
  ProjectDeleteResponse,
  ProjectListResponse,
} from "./types";

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/proxy${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  if (!response.ok) {
    let code = "HTTP_ERROR";
    let message = `Request failed (${response.status})`;
    try {
      const data = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (data.error?.code) code = data.error.code;
      if (data.error?.message) message = data.error.message;
    } catch {
      // Keep default error message when body is not JSON
    }
    throw new ApiClientError(code, message, response.status);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return apiFetch<HealthResponse>("/health");
  },

  getCapabilities(): Promise<CapabilitiesResponse> {
    return apiFetch<CapabilitiesResponse>("/system/capabilities");
  },

  listProjects(params?: {
    includeArchived?: boolean;
    search?: string;
  }): Promise<ProjectListResponse> {
    const query = new URLSearchParams();
    if (params?.includeArchived) query.set("include_archived", "true");
    if (params?.search?.trim()) query.set("search", params.search.trim());
    const qs = query.toString();
    return apiFetch<ProjectListResponse>(`/projects${qs ? `?${qs}` : ""}`);
  },

  createProject(payload: ProjectCreateInput): Promise<Project> {
    return apiFetch<Project>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  archiveProject(projectId: string): Promise<ProjectDeleteResponse> {
    return apiFetch<ProjectDeleteResponse>(`/projects/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    });
  },
};
