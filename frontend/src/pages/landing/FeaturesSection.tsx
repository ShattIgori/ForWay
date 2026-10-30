const FEATURES = [
  {
    icon: '👥',
    color: 'var(--yellow)',
    title: 'Сообщества и роли',
    text: 'Владелец, администратор, модератор, участник и аналитик — гранулярные роли и права для каждого сообщества.',
  },
  {
    icon: '🗂️',
    color: 'var(--pink)',
    title: 'Канбан-доска',
    text: 'Задачи в колонках «К выполнению», «В работе», «На проверке», «Выполнена» с историей смены статусов.',
  },
  {
    icon: '💬',
    color: 'var(--green)',
    title: 'Чат и обсуждения',
    text: 'Общий чат сообщества с ответами на сообщения, обсуждения прямо внутри задач.',
  },
  {
    icon: '📅',
    color: 'var(--blue)',
    title: 'Календарь событий',
    text: 'Планируйте встречи и мероприятия: время, место, описание — участники всегда в курсе.',
  },
  {
    icon: '💡',
    color: 'var(--orange)',
    title: 'Идеи и голосования',
    text: 'Предлагайте идеи, голосуйте «за» и «против», отслеживайте рейтинг и статус принятия.',
  },
  {
    icon: '📊',
    color: 'var(--yellow)',
    title: 'Аналитика и «индекс здоровья»',
    text: 'Активность, сегментация участников, риск оттока и сводный индекс здоровья сообщества.',
  },
  {
    icon: '📤',
    color: 'var(--pink)',
    title: 'Экспорт CSV/Excel',
    text: 'Выгрузка задач, активности, участников и метрик здоровья в CSV и XLSX одним нажатием.',
  },
  {
    icon: '🔐',
    color: 'var(--green)',
    title: 'Безопасность',
    text: 'Хеширование паролей Argon2id, двухфакторная аутентификация, защита данных на уровне базы данных.',
  },
]

export function FeaturesSection() {
  return (
    <section className="landing-section">
      <h2 className="landing-section-title">Возможности платформы</h2>
      <div className="grid">
        {FEATURES.map((f) => (
          <div key={f.title} className="card landing-feature">
            <span className="landing-feature-icon" style={{ background: f.color }}>
              {f.icon}
            </span>
            <div className="card-title" style={{ marginTop: 12 }}>
              {f.title}
            </div>
            <p className="meta-line" style={{ marginTop: 0 }}>
              {f.text}
            </p>
          </div>
        ))}
      </div>
    </section>
  )
}
