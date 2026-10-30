// Типизированные функции под каждый эндпоинт контракта API ForWay
import { apiRequest } from './client'
import type {
  ActivityItem,
  AuthTokens,
  ChatMessageDto,
  CommentDto,
  CommunitiesResponse,
  CommunityDetail,
  CommunityInput,
  EventDto,
  EventInput,
  ExportFormat,
  ExportType,
  HealthMetric,
  HealthResponse,
  IdeaDto,
  IdeaInput,
  IdeaStatus,
  IdeaVoteResult,
  JoinRequestDto,
  LoginResponse,
  LoginResult,
  MemberDto,
  MeDto,
  PasswordChangeRequest,
  PasswordChangeResponse,
  ProfileUpdateRequest,
  ProgressRow,
  ProjectDetail,
  ProjectInput,
  ProjectListItem,
  RegisterRequest,
  RegisterResponse,
  SegmentRow,
  TaskCreateInput,
  TaskDetail,
  TaskDto,
  TaskHistoryItem,
  TaskInput,
  TwoFactorSetup,
} from './types'

export const authApi = {
  register: (data: RegisterRequest) =>
    apiRequest<RegisterResponse>('/api/auth/register', { method: 'POST', body: data }),
  login: (data: { email: string; password: string }) =>
    apiRequest<LoginResult>('/api/auth/login', { method: 'POST', body: data }),
  login2fa: (data: { pending_token: string; code: string }) =>
    apiRequest<LoginResponse>('/api/auth/login/2fa', { method: 'POST', body: data }),
  refresh: (refresh_token: string) =>
    apiRequest<AuthTokens>('/api/auth/refresh', { method: 'POST', body: { refresh_token } }),
  logout: (refresh_token: string) =>
    apiRequest('/api/auth/logout', { method: 'POST', body: { refresh_token } }),
  me: () => apiRequest<MeDto>('/api/auth/me'),
  updateMe: (data: ProfileUpdateRequest) => apiRequest<MeDto>('/api/auth/me', { method: 'PATCH', body: data }),
  changePassword: (data: PasswordChangeRequest) =>
    apiRequest<PasswordChangeResponse>('/api/auth/password', { method: 'POST', body: data }),
  twoFactorSetup: () => apiRequest<TwoFactorSetup>('/api/auth/2fa/setup', { method: 'POST' }),
  twoFactorEnable: (code: string) =>
    apiRequest<{ backup_codes: string[] }>('/api/auth/2fa/enable', { method: 'POST', body: { code } }),
  twoFactorDisable: (code: string) =>
    apiRequest('/api/auth/2fa/disable', { method: 'POST', body: { code } }),
}

export const communitiesApi = {
  list: () => apiRequest<CommunitiesResponse>('/api/communities'),
  create: (data: CommunityInput & { name: string; slug: string }) =>
    apiRequest<CommunityDetail>('/api/communities', { method: 'POST', body: data }),
  detail: (id: number) => apiRequest<CommunityDetail>(`/api/communities/${id}`),
  update: (id: number, data: CommunityInput) =>
    apiRequest<CommunityDetail>(`/api/communities/${id}`, { method: 'PATCH', body: data }),
  archive: (id: number) => apiRequest(`/api/communities/${id}/archive`, { method: 'POST' }),
  unarchive: (id: number) => apiRequest(`/api/communities/${id}/unarchive`, { method: 'POST' }),
  join: (id: number) => apiRequest(`/api/communities/${id}/join`, { method: 'POST' }),
  leave: (id: number) => apiRequest(`/api/communities/${id}/leave`, { method: 'POST' }),

  members: (id: number) => apiRequest<MemberDto[]>(`/api/communities/${id}/members`),
  joinRequests: (id: number) => apiRequest<JoinRequestDto[]>(`/api/communities/${id}/join-requests`),
  approveJoinRequest: (id: number, requestId: number) =>
    apiRequest(`/api/communities/${id}/join-requests/${requestId}/approve`, { method: 'POST' }),
  rejectJoinRequest: (id: number, requestId: number) =>
    apiRequest(`/api/communities/${id}/join-requests/${requestId}/reject`, { method: 'POST' }),
  assignRole: (id: number, userId: number, role_code: string) =>
    apiRequest(`/api/communities/${id}/members/${userId}/roles`, { method: 'POST', body: { role_code } }),
  removeRole: (id: number, userId: number, roleCode: string) =>
    apiRequest(`/api/communities/${id}/members/${userId}/roles/${roleCode}`, { method: 'DELETE' }),
  removeMember: (id: number, userId: number) =>
    apiRequest(`/api/communities/${id}/members/${userId}`, { method: 'DELETE' }),

  projects: (id: number) => apiRequest<ProjectListItem[]>(`/api/communities/${id}/projects`),
  createProject: (id: number, data: ProjectInput & { name: string }) =>
    apiRequest<ProjectDetail>(`/api/communities/${id}/projects`, { method: 'POST', body: data }),

  chatMessages: (id: number, afterId: number) =>
    apiRequest<ChatMessageDto[]>(`/api/communities/${id}/chat/messages`, {
      query: { after_id: afterId, limit: 50 },
    }),
  sendChatMessage: (id: number, data: { body: string; reply_to_id?: number }) =>
    apiRequest<ChatMessageDto>(`/api/communities/${id}/chat`, { method: 'POST', body: data }),
  deleteChatMessage: (id: number, messageId: number) =>
    apiRequest(`/api/communities/${id}/chat/${messageId}`, { method: 'DELETE' }),

  events: (id: number) => apiRequest<EventDto[]>(`/api/communities/${id}/events`),
  createEvent: (id: number, data: EventInput & { title: string; starts_at: string }) =>
    apiRequest<EventDto>(`/api/communities/${id}/events`, { method: 'POST', body: data }),

  ideas: (id: number) => apiRequest<IdeaDto[]>(`/api/communities/${id}/ideas`),
  createIdea: (id: number, data: IdeaInput & { title: string }) =>
    apiRequest<IdeaDto>(`/api/communities/${id}/ideas`, { method: 'POST', body: data }),

  activity: (id: number, limit = 50) =>
    apiRequest<ActivityItem[]>(`/api/communities/${id}/activity`, { query: { limit } }),

  recalcHealth: (id: number) =>
    apiRequest<HealthMetric>(`/api/communities/${id}/health/recalc`, { method: 'POST' }),
  health: (id: number) => apiRequest<HealthResponse>(`/api/communities/${id}/health`),
  segments: (id: number) => apiRequest<SegmentRow[]>(`/api/communities/${id}/segments`),
  progress: (id: number) => apiRequest<ProgressRow[]>(`/api/communities/${id}/progress`),

  exportPath: (id: number, type: ExportType, format: ExportFormat) =>
    `/api/communities/${id}/export/${type}?format=${format}`,
}

export const projectsApi = {
  detail: (id: number) => apiRequest<ProjectDetail>(`/api/projects/${id}`),
  update: (id: number, data: ProjectInput) =>
    apiRequest<ProjectDetail>(`/api/projects/${id}`, { method: 'PATCH', body: data }),
  remove: (id: number) => apiRequest(`/api/projects/${id}`, { method: 'DELETE' }),
  tasks: (id: number, status?: string) =>
    apiRequest<TaskDto[]>(`/api/projects/${id}/tasks`, status ? { query: { status } } : {}),
  createTask: (id: number, data: TaskCreateInput) =>
    apiRequest<TaskDto>(`/api/projects/${id}/tasks`, { method: 'POST', body: data }),
}

export const tasksApi = {
  detail: (id: number) => apiRequest<TaskDetail>(`/api/tasks/${id}`),
  update: (id: number, data: TaskInput) => apiRequest<TaskDto>(`/api/tasks/${id}`, { method: 'PATCH', body: data }),
  remove: (id: number) => apiRequest(`/api/tasks/${id}`, { method: 'DELETE' }),
  history: (id: number) => apiRequest<TaskHistoryItem[]>(`/api/tasks/${id}/history`),
  comments: (id: number) => apiRequest<CommentDto[]>(`/api/tasks/${id}/comments`),
  addComment: (id: number, body: string) =>
    apiRequest<CommentDto>(`/api/tasks/${id}/comments`, { method: 'POST', body: { body } }),
}

export const ideasApi = {
  vote: (id: number, value: 1 | -1) =>
    apiRequest<IdeaVoteResult>(`/api/ideas/${id}/vote`, { method: 'POST', body: { value } }),
  updateStatus: (id: number, status: IdeaStatus) =>
    apiRequest<IdeaDto>(`/api/ideas/${id}/status`, { method: 'PATCH', body: { status } }),
}

export const eventsApi = {
  update: (id: number, data: EventInput) => apiRequest<EventDto>(`/api/events/${id}`, { method: 'PATCH', body: data }),
  remove: (id: number) => apiRequest(`/api/events/${id}`, { method: 'DELETE' }),
}

export const healthApi = {
  ping: () => apiRequest<{ status: string }>('/api/health'),
}
