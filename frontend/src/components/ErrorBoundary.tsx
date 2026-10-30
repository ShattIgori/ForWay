import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'

interface State {
  hasError: boolean
  message: string
}

interface Props {
  children: ReactNode
}

// Ловит падения рендера во всём дереве маршрутов — вместо белого экрана
// показывает карточку с текстом ошибки и кнопкой перезагрузки.
export class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error: unknown): State {
    return { hasError: true, message: error instanceof Error ? error.message : String(error) }
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    console.error('ErrorBoundary поймал ошибку рендера:', error, info.componentStack)
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="auth-page">
          <div className="card auth-card" style={{ textAlign: 'center' }}>
            <div className="stat-number" style={{ fontSize: '3rem', color: 'var(--red)' }}>
              ⚠
            </div>
            <h1 className="card-title">Что-то пошло не так</h1>
            <p className="meta-line mb-16">
              {this.state.message || 'Неожиданная ошибка интерфейса.'}
            </p>
            <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>
              Перезагрузить страницу
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}
