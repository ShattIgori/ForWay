import type { ButtonHTMLAttributes, ReactNode } from 'react'

interface CardProps {
  title?: string
  children: ReactNode
  actions?: ReactNode
}

export function Card({ title, children, actions }: CardProps) {
  return (
    <div className="card">
      {title && <div className="card-title">{title}</div>}
      {children}
      {actions && <div className="card-actions">{actions}</div>}
    </div>
  )
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'green' | 'danger' | 'pink' | 'ghost'
  size?: 'sm' | 'md'
}

export function Button({ variant = 'ghost', size = 'md', className = '', ...rest }: ButtonProps) {
  const classes = ['btn']
  if (variant !== 'ghost') classes.push(`btn-${variant}`)
  if (size === 'sm') classes.push('btn-sm')
  if (className) classes.push(className)
  return <button {...rest} className={classes.join(' ')} />
}

interface BadgeProps {
  color?: 'yellow' | 'pink' | 'green' | 'red' | 'blue' | 'orange' | 'none'
  children: ReactNode
  onRemove?: () => void
  title?: string
}

export function Badge({ color = 'none', children, onRemove, title }: BadgeProps) {
  const cls = color === 'none' ? 'badge' : `badge badge-${color}`
  return (
    <span className={cls} title={title}>
      {children}
      {onRemove && (
        <button type="button" className="badge-x" onClick={onRemove} title="Снять">
          ×
        </button>
      )}
    </span>
  )
}

interface NoticeProps {
  type: 'error' | 'success' | 'plain'
  children: ReactNode
}

export function Notice({ type, children }: NoticeProps) {
  if (!children) return null
  const cls = type === 'error' ? 'notice notice-error' : type === 'success' ? 'notice notice-success' : 'notice notice-plain'
  return <div className={cls}>{children}</div>
}

interface FieldProps {
  label: string
  hint?: string
  error?: string
  children: ReactNode
}

export function Field({ label, hint, error, children }: FieldProps) {
  return (
    <div className="field">
      <label className="field-label">{label}</label>
      {children}
      {error && <div className="field-error">{error}</div>}
      {!error && hint && <div className="field-hint">{hint}</div>}
    </div>
  )
}

interface ModalProps {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}

export function Modal({ title, onClose, children, wide }: ModalProps) {
  return (
    <div
      className="modal-overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="modal" style={wide ? { maxWidth: 760 } : undefined}>
        <div className="modal-title">
          <span>{title}</span>
          <button type="button" className="modal-close" onClick={onClose} title="Закрыть">
            ×
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty-state">{children}</div>
}

export function Spinner({ text = 'Загрузка…' }: { text?: string }) {
  return <div className="spinner-box">{text}</div>
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

// ISO → значение для input[type=datetime-local]
export function toLocalInputValue(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function isOverdue(dueDate: string | null | undefined, status: string): boolean {
  if (!dueDate || status === 'done') return false
  const d = new Date(dueDate)
  return !Number.isNaN(d.getTime()) && d.getTime() < Date.now()
}

export function capitalize(value: string): string {
  if (!value) return value
  return value.charAt(0).toUpperCase() + value.slice(1)
}
