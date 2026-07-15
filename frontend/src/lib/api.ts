import axios from 'axios';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

const api = axios.create({ baseURL: API_URL });

api.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('dq_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (typeof window !== 'undefined' && error.response?.status === 401) {
      localStorage.removeItem('dq_token');
      localStorage.removeItem('dq_role');
      if (!window.location.pathname.includes('/login')) {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  },
);

export const auth = {
  login: async (username: string, password: string) => {
    const { data } = await api.post('/api/auth/login', { username, password });
    localStorage.setItem('dq_token', data.access_token);
    localStorage.setItem('dq_role', data.role);
    return data;
  },
  logout: () => {
    localStorage.removeItem('dq_token');
    localStorage.removeItem('dq_role');
  },
  isLoggedIn: () => typeof window !== 'undefined' && !!localStorage.getItem('dq_token'),
};

export const connectionsApi = {
  list: () => api.get('/api/connections').then((r) => r.data),
  get: (id: number) => api.get(`/api/connections/${id}`).then((r) => r.data),
  create: (data: Record<string, unknown>) => api.post('/api/connections', data).then((r) => r.data),
  update: (id: number, data: Record<string, unknown>) => api.put(`/api/connections/${id}`, data).then((r) => r.data),
  delete: (id: number) => api.delete(`/api/connections/${id}`),
  test: (id: number) => api.post(`/api/connections/${id}/test`).then((r) => r.data),
  discover: (id: number) => api.post(`/api/connections/${id}/discover`).then((r) => r.data),
  tables: (id: number) => api.get(`/api/connections/${id}/tables`).then((r) => r.data),
};

export const metadataApi = {
  columns: (tableId: number) => api.get(`/api/tables/${tableId}/columns`).then((r) => r.data),
  profile: (tableId: number) => api.post(`/api/tables/${tableId}/profile`).then((r) => r.data),
};

export const rulesApi = {
  list: (params?: Record<string, unknown>) => api.get('/api/rules', { params }).then((r) => r.data),
  get: (id: number) => api.get(`/api/rules/${id}`).then((r) => r.data),
  create: (data: Record<string, unknown>) => api.post('/api/rules', data).then((r) => r.data),
  update: (id: number, data: Record<string, unknown>) => api.put(`/api/rules/${id}`, data).then((r) => r.data),
  delete: (id: number) => api.delete(`/api/rules/${id}`),
  validate: (data: Record<string, unknown>) => api.post('/api/rules/validate', data).then((r) => r.data),
  generateBaseline: (data: Record<string, unknown>) => api.post('/api/rules/generate-baseline', data).then((r) => r.data),
};

export const agentApi = {
  run: (data: Record<string, unknown>) => api.post('/api/agent/run', data).then((r) => r.data),
  runs: (params?: Record<string, unknown>) => api.get('/api/agent/runs', { params }).then((r) => r.data),
  getRun: (id: number) => api.get(`/api/agent/runs/${id}`).then((r) => r.data),
  progress: (id: number) => api.get(`/api/agent/runs/${id}/progress`).then((r) => r.data),
  cancel: (id: number) => api.post(`/api/agent/runs/${id}/cancel`).then((r) => r.data),
  results: (id: number, params?: Record<string, unknown>) => api.get(`/api/agent/runs/${id}/results`, { params }).then((r) => r.data),
  report: (id: number) => api.get(`/api/agent/runs/${id}/report`).then((r) => r.data),
  recursive: (id: number, maxDepth?: number) => api.post(`/api/agent/runs/${id}/recursive`, null, { params: { max_depth: maxDepth } }).then((r) => r.data),
};

export const recommendationsApi = {
  list: (runId: number) => api.get(`/api/runs/${runId}/recommendations`).then((r) => r.data),
  accept: (id: number) => api.post(`/api/recommendations/${id}/accept`).then((r) => r.data),
  reject: (id: number) => api.post(`/api/recommendations/${id}/reject`).then((r) => r.data),
  execute: (id: number) => api.post(`/api/recommendations/${id}/execute`).then((r) => r.data),
  bulkAccept: (runId: number, threshold: number) => api.post(`/api/runs/${runId}/recommendations/bulk-accept`, { confidence_threshold: threshold }).then((r) => r.data),
};

export const dashboardApi = {
  stats: () => api.get('/api/dashboard/stats').then((r) => r.data),
};

export const workflowApi = {
  start: (data: {
    prompt: string;
    score_threshold?: number;
    max_scans?: number;
    failure_rate_threshold?: number;
  }) => api.post('/api/workflow/start', data).then((r) => r.data),
  getSession: (id: number) => api.get(`/api/workflow/sessions/${id}`).then((r) => r.data),
  listSessions: (limit = 20) =>
    api.get('/api/workflow/sessions', { params: { limit } }).then((r) => r.data),
  continue: (
    id: number,
    data: { message?: string; deeper?: boolean } = {},
  ) => api.post(`/api/workflow/sessions/${id}/continue`, data).then((r) => r.data),
};

export default api;
