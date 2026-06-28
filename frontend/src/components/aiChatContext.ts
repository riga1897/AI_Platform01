/**
 * Чистые helper-функции для контекстного AI-чата.
 * Вынесены из `AIChatWidget`, чтобы их можно было тестировать без React.
 */

export type AIChatContext =
  | 'shop'
  | 'wishlist'
  | 'b2b'
  | 'rfq'
  | 'org'
  | 'franchise'
  | 'dashboard'
  | 'payguard'
  | 'xref'
  | 'profitguard'
  | 'general';

export interface ChatPresentation {
  title: string;
  scope: string;
  greeting: string;
  placeholder: string;
}

const PRODUCT_SCOPE = 'Контекст текущего раздела: задача решается здесь, внутри текущего продукта — данные, проверка, результат и следующий шаг.';
const SECTION_SCOPE = 'Контекст текущего раздела: помощь по сценарию и следующий шаг.';

const PRESENTATION: Record<AIChatContext, ChatPresentation> = {
  shop: {
    title: 'AI-помощник закупок',
    scope: SECTION_SCOPE,
    greeting: 'Опишите бизнес-задачу, а я помогу собрать товары, поставщиков и следующий закупочный шаг.',
    placeholder: 'Например: запуск кофейни, dark kitchen, салона красоты или мини-маркета',
  },
  wishlist: {
    title: 'AI по вашему вишлисту',
    scope: SECTION_SCOPE,
    greeting: 'Помогу приоритизировать позиции вишлиста и подготовить закупку.',
    placeholder: 'Что из вишлиста купить в первую очередь для открытия кофейни?',
  },
  b2b: {
    title: 'AI-помощник B2B-портала',
    scope: SECTION_SCOPE,
    greeting: 'Сравню поставщиков, предложения и помогу подготовить закупочный сценарий.',
    placeholder: 'Сравни поставщиков и подготовь RFQ для кофейни, склада или сети франшизы',
  },
  rfq: {
    title: 'AI-помощник RFQ',
    scope: SECTION_SCOPE,
    greeting: 'Помогу сформулировать и структурировать заявку на закупку.',
    placeholder: 'Сформируй RFQ на комплект оборудования для кофейни',
  },
  org: {
    title: 'AI-помощник организации',
    scope: SECTION_SCOPE,
    greeting: 'Подскажу по ролям, сотрудникам и организационным процессам.',
    placeholder: 'Как распределить роли команды закупок?',
  },
  franchise: {
    title: 'AI-аналитик франшизы',
    scope: SECTION_SCOPE,
    greeting: 'Расшифрую KPI узлов и спрос. О чём спросить?',
    placeholder: 'Какие узлы сети рискуют дефицитом на этой неделе?',
  },
  dashboard: {
    title: 'AI-аналитик платформы',
    scope: SECTION_SCOPE,
    greeting: 'Помогу прочитать дашборд и превратить метрики в действия.',
    placeholder: 'Где риск дефицита и какие узлы требуют внимания?',
  },
  payguard: {
    title: 'AI-ассистент PayGuard',
    scope: PRODUCT_SCOPE,
    greeting:
      'Вы в PayGuard. Вставьте строку закупочного счёта или укажите поставщика, позицию, цену, количество и источник контрольной цены — я помогу объяснить закупочное отклонение, рекомендацию до оплаты и следующий шаг внутри PayGuard.',
    placeholder: 'Например: сыр гауда 2 кг, цена 1380, 240 шт; проверь отклонение и предложи статус до оплаты',
  },
  xref: {
    title: 'AI-ассистент инженера аналогов',
    scope: PRODUCT_SCOPE,
    greeting:
      'Вы в AI-инженере аналогов. Укажите артикул, характеристики, ограничения или фрагмент заявки — я помогу подобрать замену, отметить проверки и собрать рекомендацию внутри этого продукта.',
    placeholder: 'Например: оригинала ABC-123 нет, подбери аналог с datasheet-проверкой и отметь, что согласовать перед рекомендацией',
  },
  profitguard: {
    title: 'AI-ассистент ProfitGuard',
    scope: PRODUCT_SCOPE,
    greeting:
      'Вы в ProfitGuard. Укажите период, промо, скидки, возвраты или группу продаж — я помогу найти утечку маржи, причину и следующий шаг внутри ProfitGuard.',
    placeholder: 'Например: промо выросло по выручке, но съело маржу — найди причину и действие',
  },
  general: {
    title: 'AI-ассистент',
    scope: 'Помощь по текущему разделу и демонстрационному сценарию.',
    greeting:
      'Я помогу разобраться с текущим разделом: объясню сценарий, подскажу следующий шаг и подготовлю формулировку для проверки.',
    placeholder: 'Например: объясни текущий сценарий и что показать заказчику дальше',
  },
};

/**
 * Преобразует путь роутера в контекст чата для backend.
 * Побеждает самый длинный подходящий префикс; неизвестные пути получают `general`.
 */
export function pathnameToContext(pathname: string): AIChatContext {
  const path = pathname || '/';
  if (path.startsWith('/payguard')) return 'payguard';
  if (path.startsWith('/cross-reference')) return 'xref';
  if (path.startsWith('/profitguard')) return 'profitguard';
  if (path.startsWith('/shop/wishlist') || path.startsWith('/wishlist')) return 'wishlist';
  if (path.startsWith('/b2b/rfq') || path.startsWith('/rfq')) return 'rfq';
  if (path.startsWith('/b2b/organization') || path.startsWith('/organization') || path.startsWith('/org-employees')) return 'org';
  if (path.startsWith('/b2b') || path.startsWith('/supplier-catalog')) return 'b2b';
  if (path.startsWith('/ops/franchise') || path.startsWith('/franchise')) return 'franchise';
  if (path.startsWith('/ops') || path.startsWith('/dashboard') || path.startsWith('/network') || path.startsWith('/marketplaces') || path.startsWith('/admin/demand')) return 'dashboard';
  if (
    path.startsWith('/shop') ||
    path.startsWith('/cart') ||
    path.startsWith('/checkout') ||
    path.startsWith('/orders') ||
    path.startsWith('/order-success')
  ) {
    return 'shop';
  }
  return 'general';
}

export function getChatPresentation(context: AIChatContext): ChatPresentation {
  return PRESENTATION[context];
}
