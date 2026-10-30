// DTO по контракту API ForWay

export interface UserDto {
  user_id: number
  email: string
  display_name: string
}

export interface MeDto {
  user_id: number
  email: string
  display_name: string
  avatar_url: string | null
  created_at: string
  two_factor_enabled: boolean
}

export interface ProfileUpdateRequest {
  display_name?: string
  avatar_url?: string
}

export interface PasswordChangeRequest {
  current_password: string
  new_password: string
}

export interface PasswordChangeResponse {
  success: boolean
  message: string
}

export interface AuthTokens {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface LoginResponse extends AuthTokens {
  user: UserDto
}

export interface TwoFactorRequired {
  two_factor_required: true
  pending_token: string
}

export type LoginResult = LoginResponse | TwoFactorRequired

export interface RegisterRequest {
  email: string
  password: string
  display_name: string
}

export interface RegisterResponse {
  user_id: number
  email: string
  display_name: string
}

export interface TwoFactorSetup {
  secret: string
  otpauth_uri: string
}

export type Visibility = 'public' | 'private'
export type JoinPolicy = 'open' | 'request' | 'invite'

export interface CommunityListItem {
  community_id: number
  name: string
  slug: string
  description: string | null
  visibility: Visibility
  join_policy: JoinPolicy
  is_archived: boolean
  created_at: string
  my_roles: string[]
  members_count: number
  is_member?: boolean
}

export interface CommunitiesResponse {
  mine: CommunityListItem[]
  discover: CommunityListItem[]
}

export interface CommunityDetail {
  community_id: number
  name: string
  slug: string
  description: string | null
  visibility: Visibility
  join_policy: JoinPolicy
  is_archived: boolean
  created_at: string
  my_roles: string[]
  my_permissions: string[]
}

export interface CommunityInput {
  name?: string
  slug?: string
  description?: string
  visibility?: Visibility
  join_policy?: JoinPolicy
}

export interface MemberDto {
  user_id: number
  display_name: string
  status: string
  joined_at: string
  roles: string[]
}

export interface JoinRequestDto {
  request_id: number
  user_id: number
  display_name: string
  message: string | null
  created_at: string
}

export interface ProjectListItem {
  project_id: number
  name: string
  description: string | null
  status: string
  start_date: string | null
  due_date: string | null
  created_at: string
  tasks_total: number
  tasks_done: number
}

export interface ProjectDetail {
  project_id: number
  community_id: number
  name: string
  description: string | null
  status: string
  start_date: string | null
  due_date: string | null
  created_by: number
  created_at: string
}

export interface ProjectInput {
  name?: string
  description?: string
  status?: string
  start_date?: string
  due_date?: string
}

export type TaskStatus = 'todo' | 'in_progress' | 'review' | 'done'
export type TaskPriority = 'high' | 'medium' | 'low'

export interface PersonDto {
  user_id: number
  display_name: string
}

export interface TaskDto {
  task_id: number
  title: string
  status: TaskStatus
  priority: TaskPriority
  due_date: string | null
  position: number
  assignee: PersonDto | null
  reporter: PersonDto
  completed_at: string | null
  created_at: string
}

export interface TaskDetail extends TaskDto {
  description: string | null
  project_id?: number
}

export interface TaskInput {
  title?: string
  description?: string
  priority?: TaskPriority
  status?: TaskStatus
  assignee_id?: number | null
  due_date?: string | null
  position?: number
}

export interface TaskCreateInput {
  title: string
  description?: string
  priority?: TaskPriority
  status?: TaskStatus
  assignee_id?: number
  due_date?: string
}

export interface TaskHistoryItem {
  history_id: number
  old_status: string | null
  new_status: string
  changed_by: PersonDto | null
  changed_at: string
}

export interface CommentDto {
  comment_id: number
  author: PersonDto
  body: string
  created_at: string
  edited_at: string | null
}

export interface ChatMessageDto {
  message_id: number
  author: PersonDto | null
  body: string | null
  is_deleted: boolean
  reply_to_id: number | null
  created_at: string
}

export interface EventDto {
  event_id: number
  title: string
  description: string | null
  location: string | null
  starts_at: string
  ends_at: string | null
  creator: PersonDto
}

export interface EventInput {
  title?: string
  description?: string
  location?: string
  starts_at?: string
  ends_at?: string | null
}

export type IdeaStatus = 'open' | 'voting' | 'accepted' | 'rejected'

export interface IdeaDto {
  idea_id: number
  title: string
  description: string | null
  status: IdeaStatus
  voting_deadline: string | null
  created_at: string
  author: PersonDto
  votes_up: number
  votes_down: number
  rating: number
  my_vote: number | null
}

export interface IdeaInput {
  title?: string
  description?: string
  status?: IdeaStatus
  voting_deadline?: string | null
}

export interface IdeaVoteResult {
  votes_up: number
  votes_down: number
  rating: number
  my_vote: number | null
}

export interface ActivityItem {
  activity_id: number
  user: PersonDto | null
  action_type: string
  entity_type: string | null
  entity_id: number | null
  // jsonb-объект от бэкенда: {"title": "..."} | {"from": "todo", "to": "done"} и т.п.
  details: Record<string, unknown> | null
  created_at: string
}

export interface HealthMetric {
  metric_id: number
  community_id: number
  period_start: string
  period_end: string
  members_total: number
  active_share: number
  ontime_share: number
  engagement_share: number
  retention_share: number
  health_index: number
  calculated_at: string
}

export interface HealthResponse {
  latest: HealthMetric | null
  history: HealthMetric[]
}

export interface SegmentRow {
  user_id: number
  display_name: string
  days_cur: number
  days_prev: number
  last_activity: string | null
  segment: string
  churn_risk: string
}

export interface ProgressRow {
  project_id: number
  project: string
  tasks_total: number
  tasks_done: number
  tasks_overdue: number
  done_percent: number
}

export type ExportType = 'tasks' | 'activity' | 'members' | 'health'
export type ExportFormat = 'csv' | 'xlsx'

export const TASK_STATUS_LABELS: Record<TaskStatus, string> = {
  todo: 'К выполнению',
  in_progress: 'В работе',
  review: 'На проверке',
  done: 'Выполнена',
}

export const TASK_PRIORITY_LABELS: Record<TaskPriority, string> = {
  high: 'Высокий',
  medium: 'Средний',
  low: 'Низкий',
}

export const IDEA_STATUS_LABELS: Record<IdeaStatus, string> = {
  open: 'Открыта',
  voting: 'Голосование',
  accepted: 'Принята',
  rejected: 'Отклонена',
}

export const ROLE_LABELS: Record<string, string> = {
  owner: 'Владелец',
  admin: 'Администратор',
  moderator: 'Модератор',
  member: 'Участник',
  analyst: 'Аналитик',
}

export const PERMISSION_LABELS: Record<string, string> = {
  'community.manage': 'Управление сообществом',
  'members.manage': 'Управление участниками',
  'members.kick': 'Исключение участников',
  'roles.assign': 'Назначение ролей',
  'chat.moderate': 'Модерация чата',
  'event.manage': 'Управление событиями',
  'idea.create': 'Создание идей',
  'idea.moderate': 'Модерация идей',
  'task.create': 'Создание задач',
  'task.update': 'Редактирование задач',
  'task.delete': 'Удаление задач',
  'analytics.view': 'Просмотр аналитики',
  'data.export': 'Экспорт данных',
}
