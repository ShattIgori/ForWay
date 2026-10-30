import { Link } from 'react-router-dom'

export function HeroSection() {
  return (
    <section className="landing-hero">
      <div className="landing-hero-badge">Платформа для команд</div>
      <h1 className="landing-hero-title">
        ForWay — платформа для <span className="landing-accent">сообществ</span> и{' '}
        <span className="landing-accent-alt">проектных команд</span>
      </h1>
      <p className="landing-hero-sub">
        Объединяйте людей в сообщества, управляйте проектами и задачами на канбан-доске, обсуждайте идеи,
        планируйте события и следите за «индексом здоровья» вашей команды — всё в одном месте.
      </p>
      <div className="landing-hero-actions">
        <Link className="btn btn-primary" to="/register">
          Зарегистрироваться
        </Link>
        <Link className="btn" to="/login">
          Войти
        </Link>
      </div>
    </section>
  )
}
