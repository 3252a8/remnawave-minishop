import { copyFile, mkdir, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const siteRoot = path.resolve(fileURLToPath(new URL('..', import.meta.url)));
const repoRoot = path.resolve(siteRoot, '..');
const sourceDir = path.join(repoRoot, 'docs');
const outputDir = path.join(siteRoot, 'src', 'content', 'docs');

const descriptions = {
  '../CHANGELOG.md': 'История выпусков Remnawave Minishop: версии, даты релизов и изменения, уже доступные в ветке dev.',
  'api/index.md': 'HTTP API, OpenAPI-спецификация, доменные события и точки расширения Remnawave Minishop.',
  'index.md': 'Документация по запуску, настройке и сопровождению Telegram Mini App для Remnawave.',
  'getting-started/overview.md': 'Компоненты и основные пользовательские и административные сценарии Remnawave Minishop.',
  'getting-started/system-requirements.md': 'Требования к VPS, Docker, сети и внешним зависимостям Remnawave Minishop.',
  'getting-started/setup.md': 'Быстрый запуск Remnawave Minishop через install wizard и Docker Compose.',
  'getting-started/configuration.md': 'Первичная настройка .env, bootstrap-секретов и Web App админки.',
  'getting-started/deployment.md': 'Production-развертывание: Docker Compose, reverse proxy, TLS, образы, обновления и резервные копии.',
  'configuration/security.md': 'Секреты, публичные URL, доступ администраторов и базовые меры защиты Minishop.',
  'configuration/env-vars.md': 'Полный справочник переменных окружения Remnawave Minishop.',
  'features/minishop-pro.md': 'Руководство по Minishop PRO для владельца магазина, маркетолога и оператора поддержки.',
  'features/minishop-pro/setup.md': 'Переход на PRO, активация установки, обновление доступа и возврат к Minishop.',
  'features/minishop-pro/analytics.md': 'Расчёт выручки, MRR, оттока, удержания по когортам и выгрузка отчёта.',
  'features/minishop-pro/funnel.md': 'Как сравнивать регистрации, триалы, счета и оплаты по периодам и аудиториям.',
  'features/minishop-pro/customers.md': 'Доска клиентов, группы, фильтры, профиль и история событий.',
  'features/minishop-pro/audiences.md': 'Сегменты рассылок, рекламные источники и фильтры кампаний, ссылок и UTM.',
  'features/minishop-pro/automations.md': 'Шаблоны, триггеры, аудитории, контрольная группа, запуск и перенос цепочек.',
  'features/minishop-pro/delivery.md': 'Расписание, каналы, персонализация, паузы и статусы участников автоматизаций.',
  'features/minishop-pro/offers.md': 'Выдача и применение персональных промокодов, архив, конверсии и выручка.',
  'features/minishop-pro/ai-setup.md': 'Подключение модели, проверка доступа, публикация знаний и настройка правил ответов.',
  'features/minishop-pro/ai-tickets.md': 'Совет оператору, черновики, автономные ответы, передача обращения и диагностика.',
  'features/minishop-pro/changelog.md': 'Что изменилось в Minishop PRO, даты выпусков и совместимые версии Minishop.',
  'features/payments.md': 'Общая настройка способов оплаты, кнопок, валют, чеков и webhook-обработки.',
  'features/gifts.md': 'Покупка, передача и активация подарочных подписок, сохранение условий, доставка и администрирование.',
  'features/promocodes.md': 'Промокоды: бонусные дни, скидки, множители, checkout-активация и история применений.',
  'features/partner-program.md': 'Партнёрские заявки, атрибуция, комиссии, ручные выплаты, оплата балансом и эксплуатация.',
  'features/subscriptions.md': 'Обзор моделей тарифов, лимитов и жизненного цикла подписок Remnawave Minishop.',
  'features/notifications.md': 'Каналы Telegram и email для пользовательских, админских и сервисных уведомлений Remnawave Minishop.',
  'features/tariffs.md': 'Настройка каталога тарифов, периодов, цен, premium-сквадов, трафика и HWID-устройств.',
  'features/web-app.md': 'Telegram Mini App, публичные инструкции, проксирование и реферальные ссылки.',
  'features/server-status.md': 'Статус серверов в Mini App через внешнюю страницу, Uptime Kuma или xray-checker.',
  'features/login-methods.md': 'Email-код, email/пароль, Telegram, Google, Яндекс и passkey: настройка, связывание аккаунтов и безопасность.',
  'features/telegram-optional.md': 'Автономный браузерный режим с email, ролями администратора и отдельной идентичностью аккаунта.',
  'features/webapp-themes.md': 'Как выбрать, установить, настроить и обновить тему кабинета и вернуть прежний вид.',
  'features/theme-editor.md': 'Как сделать свою тему без кода: цвета, фон, меню, экраны, предпросмотр и история версий.',
  'features/theme-reference.md': 'Поля theme.json, все токены, CSS темы, селекторы окон покупки и ручная установка.',
  'features/theme-authoring.md': 'Шесть шагов от редактора до публикации: параметры, свой CSS, проверка, установка.',
  'features/checkout-layouts.md': 'Как выбрать шаблон покупки, изменить экраны, проверить их в предпросмотре и вернуть классический вид.',
  'features/advertising/index.md': 'Обзор рекламы и быстрый старт в dev.',
  'features/advertising/glossary.md': 'Определения событий, пользователей и денежных показателей.',
  'features/advertising/campaigns-links.md': 'Кампании, архив, ссылки Web, Bot и Mini App, UTM.',
  'features/advertising/attribution-auth.md': 'Анонимные визиты, авторизация, первое привлечение и источник заказа.',
  'features/advertising/promocodes.md': 'Версии предложений, ручной ввод и статистика кодов активации.',
  'features/advertising/telegram-ads-import.md': 'CSV с явным сопоставлением полей, ревизии и ограничения matching.',
  'features/advertising/reporting.md': 'Валюты, расходы, покупки, возвраты и зрелость когорт.',
  'features/advertising/troubleshooting-limitations.md': 'Диагностика рекламных ссылок и ограничения исторических данных.',
  'features/advertising/api-examples.md': 'Контракты API рекламы и синтетические примеры CSV.',
  'features/admin-panel.md': 'Возможности админ-панели, управление пользователями, настройками, тарифами и поддержкой.',
  'features/backups.md': 'Автоматические бэкапы, отправка архивов в Telegram, локальное хранение и восстановление БД/compose-папки из админки.',
  'features/support.md': 'Пользовательские тикеты, список обращений в админке, уведомления и лимиты поддержки.',
  'migrations/index.md': 'Готовые сценарии миграции в Remnawave Minishop с других ботов.',
  'migrations/remnawave-tg-shop.md': 'Перенос данных со старого remnawave-tg-shop на split-архитектуру Minishop.',
  'migrations/remnashop.md': 'Импорт данных из Remnashop через install wizard или скрипт import_legacy.py.',
  'migrations/bedolaga.md': 'Идемпотентный импорт данных из Bedolaga с dry-run и финансовой сверкой.',
  'troubleshooting/issues.md': 'Короткие чеклисты для частых проблем запуска, вебхуков, Mini App и платежей.',
  'troubleshooting/logs.md': 'Какие логи смотреть при диагностике backend, worker, frontend, миграций и вебхуков.',
  'troubleshooting/maintenance.md': 'Обновления, миграции, резервные копии и проверки продакшен-стека.',
  'architecture.md': 'Краткая архитектура backend, frontend, worker и инфраструктурных сервисов.',
  'architecture/http-api.md': 'Контракты HTTP API, envelope ответов, security-схемы, OpenAPI-артефакт и правила typed-маршрутов.',
  'architecture/events.md': 'Каталог доменных событий, payload-моделей, emitters и core-реакций.',
  'development/graphify.md': 'Как пользоваться сгенерированной Graphify-картой кодовой базы и когда обновлять graphify-out.',
};

const imageExtensions = new Set(['.avif', '.gif', '.jpeg', '.jpg', '.png', '.svg', '.webp']);
const inlineContentsMinHeadings = 8;
const inlineContentsMinLines = 180;

function yamlString(value) {
  return JSON.stringify(value);
}

function toPosix(relativePath) {
  return relativePath.split(path.sep).join('/');
}

function outputRelativePath(sourceRelativePath) {
  if (sourceRelativePath === '../CHANGELOG.md') {
    return 'changelog.md';
  }
  if (sourceRelativePath === 'index.md') {
    return 'index.md';
  }
  if (!sourceRelativePath.includes('/')) {
    return `reference/${sourceRelativePath}`;
  }
  return sourceRelativePath;
}

function pagePathForSource(sourceRelativePath, hash = '') {
  const output = outputRelativePath(sourceRelativePath).replace(/\.md$/i, '');
  const route = output === 'index' ? '/' : `/${output.replace(/\/index$/u, '')}/`;
  return `${route}${hash}`;
}

function titleForRelativePath(relativePath) {
  const baseName = path.posix.basename(relativePath, '.md');
  return baseName;
}

function extractTitle(relativePath, content) {
  const match = content.match(/^#\s+(.+?)\s*$/m);
  return match?.[1] ?? titleForRelativePath(relativePath);
}

function stripFirstHeading(content) {
  return content.replace(/^#\s+.+?\s*\r?\n+/, '');
}

function rewriteMarkdownLinks(markdown, sourceRelativePath) {
  const sourceDirectory = path.posix.dirname(sourceRelativePath);
  return markdown.replace(/\]\((?!https?:\/\/|mailto:|tel:|\/|#)([^)\s]+\.md)(#[^)]+)?\)/g, (match, target, hash = '') => {
    const resolvedTarget = path.posix.normalize(path.posix.join(sourceDirectory, target));
    const docsRelativeTarget = resolvedTarget.startsWith('../docs/')
      ? resolvedTarget.slice('../docs/'.length)
      : resolvedTarget;
    return `](${pagePathForSource(docsRelativeTarget, hash)})`;
  });
}

function normalizeCodeFences(markdown) {
  return markdown
    .replace(/^```env\s*$/gim, '```ini')
    .replace(/^```caddyfile\s*$/gim, '```txt');
}

function plainHeading(heading) {
  return heading
    .replace(/`([^`]+)`/gu, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/gu, '$1')
    .replace(/[*~]/gu, '')
    .trim();
}

function addInlineContents(markdown) {
  if (/^##\s+(?:Навигация по справочнику|На этой странице|Содержание|Оглавление)\s*$/imu.test(markdown)) {
    return markdown;
  }

  const headings = [...markdown.matchAll(/^##\s+(.+?)\s*$/gmu)];
  const lineCount = markdown.split(/\r?\n/u).length;
  if (headings.length < inlineContentsMinHeadings || lineCount < inlineContentsMinLines) {
    return markdown;
  }

  const slugOccurrences = new Map();
  const items = headings.map((match) => {
    const label = plainHeading(match[1]);
    const baseSlug = label
      .toLocaleLowerCase('ru')
      .replace(/[^\p{L}\p{M}\p{N}_\-\s]/gu, '')
      .replace(/\s/gu, '-');
    const occurrence = slugOccurrences.get(baseSlug) ?? 0;
    slugOccurrences.set(baseSlug, occurrence + 1);
    const slug = occurrence === 0 ? baseSlug : `${baseSlug}-${occurrence}`;
    return `- [${label}](#${slug})`;
  });

  const firstHeadingIndex = headings[0].index;
  const before = markdown.slice(0, firstHeadingIndex).trimEnd();
  const after = markdown.slice(firstHeadingIndex).trimStart();
  return `${before}\n\n## На этой странице\n\n${items.join('\n')}\n\n${after}`;
}

function relatedLinksFor(sourceRelativePath) {
  const relatedByOverview = {
    'getting-started/overview.md': [
      ['Быстрый запуск', '/getting-started/setup/'],
      ['Production-развертывание', '/getting-started/deployment/'],
      ['Первичная настройка', '/getting-started/configuration/'],
      ['Миграции из других ботов', '/migrations/'],
    ],
    'getting-started/configuration.md': [
      ['Справочник переменных .env', '/configuration/env-vars/'],
      ['Безопасность', '/configuration/security/'],
      ['Веб админ-панель', '/features/admin-panel/'],
    ],
    'configuration/security.md': [
      ['Способы входа', '/features/login-methods/'],
      ['Production-развертывание', '/getting-started/deployment/'],
      ['Справочник переменных .env', '/configuration/env-vars/'],
    ],
    'configuration/telemetry.md': [
      ['Логи', '/troubleshooting/logs/'],
      ['Обслуживание', '/troubleshooting/maintenance/'],
      ['Веб админ-панель', '/features/admin-panel/'],
    ],
    'migrations/index.md': [
      ['Миграция с remnawave-tg-shop', '/migrations/remnawave-tg-shop/'],
      ['Миграция с Remnashop', '/migrations/remnashop/'],
      ['Миграция с Bedolaga', '/migrations/bedolaga/'],
      ['Быстрый запуск', '/getting-started/setup/'],
    ],
    'features/payments.md': [
      ['Переменные платежей', '/configuration/env-vars/#платежи'],
      ['Тарифы и подписки', '/features/subscriptions/'],
      ['Диагностика по логам', '/troubleshooting/logs/'],
    ],
    'features/subscriptions.md': [
      ['Настройка тарифов', '/features/tariffs/'],
      ['Платежи', '/features/payments/'],
      ['Веб-приложение', '/features/web-app/'],
    ],
    'features/login-methods.md': [
      ['Безопасность', '/configuration/security/'],
      ['Справочник переменных .env', '/configuration/env-vars/#smtp-и-вход-по-email'],
      ['Веб-приложение', '/features/web-app/'],
    ],
    'features/webapp-themes.md': [
      ['Редактор тем', '/features/theme-editor/'],
      ['Оформление покупки', '/features/checkout-layouts/'],
      ['Как сделать тему', '/features/theme-authoring/'],
    ],
    'features/theme-editor.md': [
      ['Темы и внешний вид', '/features/webapp-themes/'],
      ['Оформление покупки', '/features/checkout-layouts/'],
      ['Как сделать тему', '/features/theme-authoring/'],
    ],
    'features/checkout-layouts.md': [
      ['Редактор тем', '/features/theme-editor/'],
      ['Настройка тарифов', '/features/tariffs/'],
      ['Платежи', '/features/payments/'],
    ],
    'features/admin-panel.md': [
      ['Бэкапы', '/features/backups/'],
      ['Телеметрия', '/configuration/telemetry/'],
      ['Справочник переменных .env', '/configuration/env-vars/'],
    ],
    'troubleshooting/logs.md': [
      ['Проблемы', '/troubleshooting/issues/'],
      ['Обслуживание', '/troubleshooting/maintenance/'],
      ['Телеметрия', '/configuration/telemetry/'],
    ],
    'troubleshooting/maintenance.md': [
      ['Бэкапы', '/features/backups/'],
      ['Production-развертывание', '/getting-started/deployment/'],
      ['Логи', '/troubleshooting/logs/'],
    ],
    'architecture.md': [
      ['Обзор API', '/api/'],
      ['Доменные события', '/architecture/events/'],
      ['Рецепты изменений', '/development/how-to/'],
    ],
    'architecture/http-api.md': [
      ['Обзор API', '/api/'],
      ['Доменные события', '/architecture/events/'],
      ['API плагинов', '/development/plugins/'],
    ],
    'development/dev-stand.md': [
      ['Рецепты изменений', '/development/how-to/'],
      ['Карта Graphify', '/development/graphify/'],
      ['Runes QA', '/development/runes-migration-qa/'],
    ],
    'development/how-to.md': [
      ['Архитектура', '/reference/architecture/'],
      ['Единый dev stand', '/development/dev-stand/'],
      ['Карта Graphify', '/development/graphify/'],
    ],
    'development/graphify.md': [
      ['Рецепты изменений', '/development/how-to/'],
      ['Архитектура', '/reference/architecture/'],
      ['Единый dev stand', '/development/dev-stand/'],
    ],
    'development/runes-migration-qa.md': [
      ['Единый dev stand', '/development/dev-stand/'],
      ['Рецепты изменений', '/development/how-to/'],
      ['Карта Graphify', '/development/graphify/'],
    ],
    'api/index.md': [
      ['Интерактивная спецификация', '/api/reference/'],
      ['HTTP-контракты', '/architecture/http-api/'],
      ['API плагинов', '/development/plugins/'],
    ],
  };

  return relatedByOverview[sourceRelativePath] ?? [];
}

function appendRelatedLinks(markdown, sourceRelativePath) {
  if (/^##\s+Связанные разделы\s*$/mu.test(markdown)) {
    return markdown;
  }

  const currentRoute = pagePathForSource(sourceRelativePath);
  const links = relatedLinksFor(sourceRelativePath).filter(([, route]) => route !== currentRoute);
  if (links.length === 0) {
    return markdown;
  }

  const items = links.map(([label, route]) => `- [${label}](${route})`).join('\n');
  return `${markdown.trimEnd()}\n\n## Связанные разделы\n\n${items}\n`;
}

function isChangelog(sourceRelativePath) {
  return sourceRelativePath === '../CHANGELOG.md' || sourceRelativePath === 'features/minishop-pro/changelog.md';
}

function extraFrontmatter(sourceRelativePath) {
  if (isChangelog(sourceRelativePath)) {
    return ['tableOfContents:', '  minHeadingLevel: 2', '  maxHeadingLevel: 2'];
  }
  if (sourceRelativePath !== 'index.md') {
    return [];
  }

  return [
    'template: splash',
    'prev: false',
    'next: false',
    'hero:',
    '  tagline: "Продавайте подписки через Telegram-бота и Mini App. Управляйте тарифами, платежами и поддержкой в одной админке."',
    '  actions:',
    '    - text: "Открыть демо"',
    '      link: /demo/home',
    '    - text: "Установка"',
    '      link: /getting-started/setup/',
    '      variant: secondary',
    '    - text: "Minishop PRO"',
    '      link: https://cloud.minidoc.cc',
    '      variant: minimal',
  ];
}

function frontmatter({ title, description, sourceRelativePath }) {
  const repositoryPath = sourceRelativePath === '../CHANGELOG.md'
    ? 'CHANGELOG.md'
    : `docs/${sourceRelativePath}`;
  const editPath = repositoryPath
    .split('/')
    .map((segment) => encodeURIComponent(segment))
    .join('/');
  const branch = process.env.DOCS_BRANCH ?? process.env.CF_PAGES_BRANCH ??
    process.env.CI_COMMIT_BRANCH ?? process.env.GITHUB_REF_NAME ??
    process.env.VERCEL_GIT_COMMIT_REF ?? process.env.BRANCH ?? 'main';
  const editUrl = `https://gitlab.com/3252a8/remnawave-minishop/-/edit/${encodeURIComponent(branch)}/${editPath}`;
  return [
    '---',
    `title: ${yamlString(title)}`,
    `description: ${yamlString(description)}`,
    `editUrl: ${yamlString(editUrl)}`,
    ...extraFrontmatter(sourceRelativePath),
    '---',
    '',
  ].join('\n');
}

async function walk(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const absolutePath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await walk(absolutePath)));
      continue;
    }
    if (entry.isFile()) {
      files.push(absolutePath);
    }
  }
  return files;
}

async function syncMarkdown(files) {
  for (const sourcePath of files.filter((file) => file.endsWith('.md'))) {
    const sourceRelativePath = toPosix(path.relative(sourceDir, sourcePath));
    const outputRelative = outputRelativePath(sourceRelativePath);
    const outputPath = path.join(outputDir, ...outputRelative.split('/'));
    const content = await readFile(sourcePath, 'utf8');
    const title = extractTitle(sourceRelativePath, content);
    const markdown = normalizeCodeFences(
      rewriteMarkdownLinks(stripFirstHeading(content).trimStart(), sourceRelativePath),
    );
    const body = appendRelatedLinks(
      isChangelog(sourceRelativePath) ? markdown : addInlineContents(markdown),
      sourceRelativePath,
    );
    const output = frontmatter({
      title,
      description: descriptions[sourceRelativePath] ?? title,
      sourceRelativePath,
    });

    await mkdir(path.dirname(outputPath), { recursive: true });
    await writeFile(outputPath, `${output}${body}\n`, 'utf8');
  }
}

async function syncAssets(files) {
  for (const sourcePath of files.filter((file) => imageExtensions.has(path.extname(file).toLowerCase()))) {
    const sourceRelativePath = toPosix(path.relative(sourceDir, sourcePath));
    const outputRelative = !sourceRelativePath.includes('/')
      ? sourceRelativePath
      : sourceRelativePath;
    const outputPath = path.join(outputDir, ...outputRelative.split('/'));
    await mkdir(path.dirname(outputPath), { recursive: true });
    await copyFile(sourcePath, outputPath);

    if (!sourceRelativePath.includes('/')) {
      const referenceOutputPath = path.join(outputDir, 'reference', sourceRelativePath);
      await mkdir(path.dirname(referenceOutputPath), { recursive: true });
      await copyFile(sourcePath, referenceOutputPath);
    }
  }
}

async function syncPublicArtifacts() {
  const publicDir = path.join(siteRoot, 'public');
  await Promise.all([
    copyFile(path.join(sourceDir, 'openapi.json'), path.join(publicDir, 'openapi.json')),
    copyFile(
      path.join(sourceDir, 'remnawave-minishop.webp'),
      path.join(publicDir, 'remnawave-minishop.webp'),
    ),
  ]);
}

await rm(outputDir, { recursive: true, force: true });
await mkdir(outputDir, { recursive: true });

const files = await walk(sourceDir);
await syncMarkdown([...files, path.join(repoRoot, 'CHANGELOG.md')]);
await syncAssets(files);
await syncPublicArtifacts();

console.log(`Synced documentation from ${path.relative(repoRoot, sourceDir)} to ${path.relative(repoRoot, outputDir)}`);
