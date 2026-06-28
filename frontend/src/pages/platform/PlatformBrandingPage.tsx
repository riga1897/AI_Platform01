import { Link } from 'react-router-dom';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';

export default function PlatformBrandingPage() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <ZonePageHero
        zone="platform"
        eyebrow="White Label"
        title="Бренд клиента на платформе"
        subtitle="Логотип, палитра и поддомен — ключевой аргумент при продаже SaaS. Здесь только UI-макет, сохранение на сервер не выполняется."
      >
        <Link to="/platform" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Назад к обзору</Button>
        </Link>
      </ZonePageHero>
    <Card title="Брендирование / White Label (демо)">
      <p style={{ marginTop: 0, color: '#64748b' }}>
        Логотип, акцентный цвет и поддомен клиента — ключевой аргумент SaaS. Здесь только UI-макет без
        сохранения на сервер.
      </p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
        <Button variant="primary">Загрузить логотип</Button>
        <Button variant="secondary">Выбрать цвет бренда</Button>
        <Button variant="secondary">Предпросмотр клиентского портала</Button>
      </div>
    </Card>
    </div>
  );
}
