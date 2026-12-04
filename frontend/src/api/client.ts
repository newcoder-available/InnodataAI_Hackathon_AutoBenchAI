import type {
  AnalyticsOverview,
  AuditEventItem,
  RepositoryItem,
  SystemConfig,
  TaskDetail,
  TaskSummary,
  WorkflowItem,
} from '../types/api';

const API_BASE = '/api/v1';

let activeTeamId = 'default';

export function setTeamId(teamId: string) {
  activeTeamId = teamId.trim() || 'default';
}

export function getTeamId(): string {
  return activeTeamId;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('X-Team-ID', activeTeamId);
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      msg = errBody?.error?.message || errBody?.detail || msg;
    } catch {
      // ignore non-JSON error
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Repositories
  listRepositories: () =>
    request<{ items: RepositoryItem[]; total: number }>('/repositories?page=1&page_size=50'),

  getRepository: (id: string) => request<RepositoryItem>(`/repositories/${id}`),

  onboardRepositoryUrl: (payload: {
    url: string;
    name?: string;
    target_language: string;
    branch?: string;
    commit_sha?: string;
    auto_analyze?: boolean;
  }) =>
    request<RepositoryItem>('/repositories', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  uploadRepositoryArchive: (file: File, name: string, targetLanguage: string, branch: string) => {
    const fd = new FormData();
    fd.append('file', file);
    if (name.trim()) fd.append('name', name.trim());
    fd.append('target_language', targetLanguage);
    fd.append('branch', branch || 'main');
    fd.append('auto_analyze', 'true');
    return request<RepositoryItem>('/repositories/upload', {
      method: 'POST',
      body: fd,
    });
  },

  analyzeRepository: (id: string) =>
    request<RepositoryItem>(`/repositories/${id}/analyze`, { method: 'POST' }),

  // Tasks
  generateTasks: (payload: {
    repository_id: string;
    num_tasks: number;
    complexity_preference: string;
    idempotency_key?: string;
  }) => {
    const headers: Record<string, string> = {};
    if (payload.idempotency_key) {
      headers['Idempotency-Key'] = payload.idempotency_key;
    }
    return request<{ workflow: WorkflowItem; tasks: TaskSummary[] }>('/tasks/generate', {
      method: 'POST',
      headers,
      body: JSON.stringify({
        repository_id: payload.repository_id,
        num_tasks: payload.num_tasks,
        complexity_preference: payload.complexity_preference,
      }),
    });
  },

  listTasks: (params?: { search?: string; complexity?: string; status?: string; repository_id?: string }) => {
    const q = new URLSearchParams({ page: '1', page_size: '100' });
    if (params?.search) q.set('search', params.search);
    if (params?.complexity) q.set('complexity', params.complexity);
    if (params?.status) q.set('status', params.status);
    if (params?.repository_id) q.set('repository_id', params.repository_id);
    return request<{ items: TaskSummary[]; total: number }>(`/tasks?${q.toString()}`);
  },

  getTask: (id: string) => request<TaskDetail>(`/tasks/${id}`),

  validateTask: (id: string, overridePatch?: string) =>
    request<TaskDetail>(`/tasks/${id}/validate`, {
      method: 'POST',
      body: JSON.stringify(overridePatch ? { override_patch: overridePatch } : {}),
    }),

  retryTask: (id: string, regenerateImplementation = true, regenerateTests = false) =>
    request<TaskDetail>(`/tasks/${id}/retry`, {
      method: 'POST',
      body: JSON.stringify({
        regenerate_implementation: regenerateImplementation,
        regenerate_tests: regenerateTests,
      }),
    }),

  downloadTaskUrl: (id: string) => `${API_BASE}/tasks/${id}/download`,

  downloadTaskPackage: async (id: string, filename: string) => {
    const res = await fetch(`${API_BASE}/tasks/${id}/download`, {
      headers: { 'X-Team-ID': activeTeamId },
    });
    if (!res.ok) {
      throw new Error(`Failed to download package (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // Workflows
  listWorkflows: () => request<{ items: WorkflowItem[]; total: number }>('/workflows?limit=30'),

  getWorkflow: (id: string) => request<WorkflowItem>(`/workflows/${id}`),

  getWorkflowEvents: (id: string) =>
    request<{ workflow_id: string; correlation_id: string; events: AuditEventItem[] }>(
      `/workflows/${id}/events`,
    ),

  // Analytics & Config
  getAnalyticsOverview: () => request<AnalyticsOverview>('/analytics/overview'),

  getConfig: () => request<SystemConfig>('/config'),

  updateScoringPolicy: (policy: Partial<SystemConfig['scoring_policy']>) =>
    request<{ scoring_policy: SystemConfig['scoring_policy'] }>('/config/scoring-policy', {
      method: 'PUT',
      body: JSON.stringify(policy),
    }),
};
