import os
import re
import time
import logging
from openai import OpenAI
from slugify import slugify
from jinja2 import Template
from dotenv import load_dotenv
from models import db, Settings, Site, Article

load_dotenv()

# Настройки AITUNNEL
AITUNNEL_API_KEY = os.getenv("AITUNNEL_API_KEY")
AITUNNEL_BASE_URL = "https://api.aitunnel.ru/v1/"
AITUNNEL_MODEL = "qwen3-max"  # уточните точное название в личном кабинете AITUNNEL

# Инициализация клиента (совместим с OpenAI) с увеличенным таймаутом
client = OpenAI(
    api_key=AITUNNEL_API_KEY,
    base_url=AITUNNEL_BASE_URL,
    timeout=600  # ждём до 5 минут
)

def get_site_data(site_id):
    """Возвращает словарь с данными сайта (домен) и настройками"""
    site = Site.query.get(site_id)
    settings = Settings.query.filter_by(site_id=site_id).first()
    
    if not site:
        site_domain = "diplom-it.ru"
        site_name = "Diplom-it.ru"
    else:
        site_domain = site.domain
        site_name = site.name or site_domain
    
    if not settings:
        settings_data = {
            'phone': '+7 (987) 915-99-32',
            'telegram': '@Diplomit',
            'email': 'admin@diplom-it.ru',
            'price_1_title': 'Базовый',
            'price_1_value': '5000 руб.',
            'price_2_title': 'Стандарт',
            'price_2_value': '7000 руб.',
            'price_3_title': 'Премиум',
            'price_3_value': '9000 руб.'
        }
    else:
        settings_data = {
            'phone': settings.phone,
            'telegram': settings.telegram,
            'email': settings.email,
            'price_1_title': settings.price_1_title,
            'price_1_value': settings.price_1_value,
            'price_2_title': settings.price_2_title,
            'price_2_value': settings.price_2_value,
            'price_3_title': settings.price_3_title,
            'price_3_value': settings.price_3_value
        }
    
    return {
        'domain': site_domain,
        'site_name': site_name,
        **settings_data
    }

def generate_prompt(topic, field, keywords, short_desc, company_name, main_process, site_domain, site_name):
    """Формирует полный промт для AITUNNEL по новым требованиям"""
    
    prompt = f"""Ты — SEO-копирайтер и эксперт по ВКР (направление 09.03.02 «Информационные системы и технологии»). Твоя задача — создать уникальную посадочную страницу для сайта {site_domain}. Страница посвящена теме ВКР: "{topic}".

Страница должна:
- соответствовать SEO-требованиям (ключевые слова, LSI);
- давать студенту чёткое понимание объёма, структуры и сложности работы;
- мягко подводить к заказу (форма заказа на странице уже есть, её в текст добавлять не нужно).

Исходные данные для подстановки:
- ПОЛНОЕ НАЗВАНИЕ ТЕМЫ: {topic}
- КОРОТКОЕ ОПИСАНИЕ ПРЕДМЕТНОЙ ОБЛАСТИ: {short_desc}
- НАЗВАНИЕ УСЛОВНОГО ПРЕДПРИЯТИЯ: {company_name}
- ОСНОВНОЙ ПРОЦЕСС ДЛЯ АВТОМАТИЗАЦИИ: {main_process}

SEO-требования:
- Title: {topic} | Заказать ВКР СИНЕРГИЯ | {site_domain}
- Description: до 160 символов, с ключевыми словами (тема, «ВКР СИНЕРГИЯ», «структура», «помощь»).
- В тексте органично использовать ключевые запросы (полное название темы, его варианты) и LSI-слова (написание ВКР, структура, пример, сложности, этапы, ГОСТ, Синергия, защита, анализ, проектирование, экономическая эффективность и т.п.).

Структура страницы:

1. Заголовок H1:
<h1>{topic}</h1>

2. Введение (150–200 слов):
- Проблема: объём, требования вуза, нехватка времени.
- Подчеркнуть специфику темы: предметная область {short_desc}, предприятие {company_name}.
- Анонс: в статье дана готовая структура ВКР по стандартам Синергии, описано содержание каждой главы, приведены примеры и расчёт трудоёмкости.

3. Основная часть (описание подглав). Используй только заголовки H2 и H3. Названия глав и подглав должны строго соответствовать приведённому ниже списку (без изменений).

Для каждой подглавы (например, 1.1, 1.2 и т.д.) дай:
- Краткое описание того, какие вопросы раскрываются, что должно быть включено (без разбиения на отдельные параграфы).
- Конкретный пример содержимого, адаптированный под тему (с использованием переменных {short_desc}, {company_name}, {main_process}).
- Типичные сложности при написании (1–2 пункта) и ориентировочное время выполнения (в часах).

Список глав и подглав:

Введение (H3 не требуется, описать в свободной форме)
Сложности: актуальность, цель, задачи, объект, предмет. Время: 6–8 ч.

ГЛАВА 1. АНАЛИТИЧЕСКАЯ ЧАСТЬ (H2)
- 1.1. Технико-экономическая характеристика предметной области и предприятия (H3)
- 1.2. Характеристика комплекса задач и обоснование необходимости автоматизации (H3)
- 1.3. Анализ существующих разработок и выбор стратегии автоматизации (H3)
- 1.4. Обоснование проектных решений (H3)
Выводы по главе 1 (время: 4–6 ч.)

ГЛАВА 2. ПРОЕКТИРОВАНИЕ И РЕАЛИЗАЦИЯ ИНФОРМАЦИОННОЙ СИСТЕМЫ (H2)
- 2.1. Разработка проекта автоматизации (H3)
- 2.2. Информационное обеспечение задачи (H3)
- 2.3. Программное обеспечение задачи (H3)
- 2.4. Контрольный пример реализации проекта и его описание (H3)
Выводы по главе 2 (время: 4–6 ч.)

ГЛАВА 3. ОБОСНОВАНИЕ ЭКОНОМИЧЕСКОЙ ЭФФЕКТИВНОСТИ ПРОЕКТА (H2)
- 3.1. Выбор и обоснование методики расчёта экономической эффективности (H3)
- 3.2. Расчёт показателей экономической эффективности проекта (H3)
Выводы по главе 3 (время: 4–6 ч.)

Заключение (H3 не требуется, описать) — время: 6–8 ч.

Список используемой литературы — время: 4–6 ч.

Приложения — время: 4–6 ч.

После описания всех подглав приведи итоговую таблицу трудоёмкости (сумма часов по всем разделам) и вывод: самостоятельное написание занимает 150–200 часов.

4. Практический блок (H2):
<h2>Готовые инструменты и шаблоны для {topic}</h2>
- 2–3 шаблона формулировок (например, для актуальности, цели).
- Пример таблицы или расчёта, адаптированный под тему.
- Чек-лист «Оцени свои силы» (вопросы про доступ к данным, знание методик, запас времени).

5. Блок принятия решения (H2):
<h2>И что же дальше? Два пути к успешной защите</h2>
- Путь 1. Самостоятельный: резюме объёма (ссылка на таблицу), риски (стресс, правки).
- Путь 2. Профессиональный: выгоды (экономия времени, гарантия, поддержка).
- Формулировка-призыв (выделить цветом фона и шрифтом): «Если после прочтения вы осознали, что самостоятельное написание отнимет слишком много сил, или вы просто хотите перестраховаться — обращение к нам является взвешенным и профессиональным решением. Мы возьмём на себя все технические сложности, а вы получите готовую, качественную работу и уверенность перед защитой.»

6. Заключение (120–150 слов):
- Резюме: сложность структуры, большой объём.
- Финальный акцент: выбор за вами, но мы готовы помочь.

Технические вставки:

6.1. Блок доверия (вставить один раз в любом месте основной части после 2–3 подглав):
<div class="trust-block" style="background-color: #e8f5e9; border-left: 4px solid #43a047; padding: 15px; margin: 20px 0;">
  <h3 style="color: #2e7d32;">Почему 350+ студентов Синергии выбрали нас в 2025 году</h3>
  <ul>
    <li>Оформление по всем требованиям вашего вуза (мы работаем с Синергией с 2010 года)</li>
    <li>Поддержка до защиты включена в стоимость</li>
    <li>Доработки без ограничения сроков</li>
    <li>Гарантия уникальности 90%+ по системе "Антиплагиат.ВУЗ"</li>
  </ul>
</div>

6.2. Schema.org разметка (в конце страницы, перед </body>):
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": ["LearningResource", "HowTo"],
  "name": "{topic} - Полное руководство",
  "description": "Пошаговое руководство по написанию ВКР СИНЕРГИЯ по теме '{topic}'.",
  "abstract": "Разбор структуры ВКР по направлению 09.03.02 для темы '{topic}'.",
  "competencyRequired": "Высшее образование (бакалавр), знание ИС и технологий.",
  "about": {{
    "@type": "Thing",
    "name": "Прикладная информатика",
    "description": "Направление 09.03.02"
  }},
  "educationalLevel": "higher education",
  "timeRequired": "PT150H",
  "author": {{ "@type": "Organization", "name": "{site_name}" }},
  "publisher": {{ "@type": "Organization", "name": "{site_name}" }},
  "step": [
    {{ "@type": "HowToStep", "name": "Введение", "text": "Формулировка актуальности, цели, задач, объекта и предмета для темы '{topic}'." }},
    {{ "@type": "HowToStep", "name": "Аналитическая глава", "text": "Анализ деятельности {company_name}, обоснование автоматизации {main_process}." }},
    {{ "@type": "HowToStep", "name": "Проектирование ИС", "text": "Разработка информационного и программного обеспечения для {main_process}." }},
    {{ "@type": "HowToStep", "name": "Расчет экономической эффективности", "text": "Выбор методики и расчёт показателей." }},
    {{ "@type": "HowToStep", "name": "Заключение", "text": "Формирование выводов." }}
  ],
  "totalTime": "PT150H"
}}
</script>
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {{
      "@type": "Question",
      "name": "Сколько времени занимает написание ВКР по теме '{topic}'?",
      "acceptedAnswer": {{ "@type": "Answer", "text": "150–200 часов." }}
    }},
    {{
      "@type": "Question",
      "name": "Какие основные ошибки допускают студенты при написании аналитической главы?",
      "acceptedAnswer": {{ "@type": "Answer", "text": "Поверхностный анализ, отсутствие реальных данных, неверный выбор аналогов." }}
    }},
    {{
      "@type": "Question",
      "name": "Можно ли использовать готовые решения для ИС в ВКР?",
      "acceptedAnswer": {{ "@type": "Answer", "text": "Да, но с адаптацией. Наши специалисты помогают найти баланс." }}
    }}
  ]
}}
</script>

Требования к стилю и форматированию:
- Тон: доброжелательный, экспертный, без прямых продаж.
- Активно использовать списки, выделять важные блоки цветом (синий, зелёный).
- Не использовать англицизмы, эмодзи, звёздочки, знак доллара.
- Примеры должны быть конкретными, с переменными.

**Важно: структура HTML-страницы**
- В самом начале статьи (после `<!DOCTYPE html>`) вставь шапку сайта с классом `site-header` и ссылками:
  <header class="site-header">
    <div class="logo"><a href="/">[SITE_NAME]</a></div>
    <nav class="main-nav">
      <a href='/about'>Почему мы</a>
      <a href='/contacts'>Контакты</a>
      <a href='/how-we-work'>Как мы работаем</a>
    </nav>
  </header>
- Далее контейнер с классом `content-wrapper`, внутри которого:
  - Боковая панель `<div class='sidebar'>` с оглавлением статьи (на основе заголовков H2 и H3, которые ты создашь). Для каждого заголовка добавь якорь (id) и ссылку.
  - Основная статья `<div class='article-content'>` с твоим содержимым.
- В конце страницы, перед закрывающим `</body>`, добавь подвал с классом `site-footer`, содержащий:
  <footer class="site-footer">
    <div class="footer-section">
      <h4>О нас</h4>
      <ul><li><a href="/about">Почему выбирают нас</a></li><li><a href="/reviews">Отзывы</a></li></ul>
    </div>
    <div class="footer-section">
      <h4>Помощь</h4>
      <ul><li><a href="/faq">Частые вопросы</a></li><li><a href="/how-we-work">Как мы работаем</a></li></ul>
    </div>
    <div class="footer-section">
      <h4>Контакты</h4>
      <ul><li><a href="/contacts">Написать нам</a></li><li>Телефон: [PHONE]</li></ul>
    </div>
    <div class="footer-bottom">
      &copy; [SITE_NAME]. Все права защищены. <a href="/privacy">Политика конфиденциальности</a>
    </div>
  </footer>
- Не забудь подключить CSS-файл в `<head>`: `<link rel='stylesheet' href='/static/css/style_blog.css'>`.

**Важное дополнение: после каждого раздела "Выводы по главе X" обязательно вставляй следующий CTA-блок (в том виде, как он приведён ниже, с плейсхолдерами [TELEGRAM_LINK], [EMAIL_LINK], [PHONE_LINK]):**

<div class="cta-container">
  <div class="cta-header">Нужна ВКР на эту тему?</div>
  <div class="cta-row">
    <div class="cta-button cta-telegram">
      <a href="[TELEGRAM_LINK]">Пишите в Telegram</a>
    </div>
    <div class="cta-button cta-email">
      <a href="[EMAIL_LINK]">Напишите на email</a>
    </div>
    <div class="cta-button cta-phone">
      <a href="[PHONE_LINK]">Позвоните</a>
    </div>
  </div>
</div>

Теперь сгенерируй полный HTML-код страницы, строго следуя этой структуре. Вставь блок доверия после 2–3 подглавы. Убедись, что все переменные подставлены, мета-теги не используются.
"""
    return prompt

def replace_contacts_in_html(html, site_data):
    """Заменяет контактные данные, цены и домен в HTML-коде на актуальные из настроек"""
    # Основные контакты
    html = html.replace('+7 (987) 915-99-32', site_data['phone'])
    html = html.replace('@Diplomit', site_data['telegram'])
    html = html.replace('admin@diplom-it.ru', site_data['email'])
    html = html.replace('diplom-it.ru', site_data['domain'])
    # Цены
    html = html.replace('Базовый: 5000 руб.', f"{site_data['price_1_title']}: {site_data['price_1_value']}")
    html = html.replace('Стандарт: 7000 руб.', f"{site_data['price_2_title']}: {site_data['price_2_value']}")
    html = html.replace('Премиум: 9000 руб.', f"{site_data['price_3_title']}: {site_data['price_3_value']}")
    # Название сайта
    html = html.replace('[SITE_NAME]', site_data['site_name'])
    # CTA-ссылки
    html = html.replace('[TELEGRAM_LINK]', f'https://t.me/{site_data["telegram"].replace("@", "")}')
    html = html.replace('[EMAIL_LINK]', f'mailto:{site_data["email"]}')
    html = html.replace('[PHONE_LINK]', f'tel:{site_data["phone"]}')
    return html

def generate_page(topic, field, keywords, short_desc, company_name, main_process, site_id):
    """Генерирует страницу темы через AITUNNEL, сохраняет в БД и в файл"""
    start_total = time.time()
    logging.info(f"Начало генерации страницы для темы: {topic}")

    # Получаем данные сайта и настройки
    t0 = time.time()
    site_data = get_site_data(site_id)
    logging.info(f"get_site_data: {time.time() - t0:.2f} сек")

    # Формируем промт
    t0 = time.time()
    prompt = generate_prompt(topic, field, keywords, short_desc, company_name, main_process, site_data['domain'], site_data['site_name'])
    logging.info(f"generate_prompt: {time.time() - t0:.2f} сек")

    # Запрос к API
    t0 = time.time()
    try:
        response = client.chat.completions.create(
            model=AITUNNEL_MODEL,
            messages=[
                {"role": "system", "content": "Ты профессиональный автор дипломных работ. Отвечай точно по запросу, строго в формате HTML."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=50000
        )
        content = response.choices[0].message.content
        logging.info(f"API request: {time.time() - t0:.2f} сек")
    except Exception as e:
        logging.error(f"Ошибка при запросе к API: {e}")
        raise

    # Очистка ответа от обрамляющих символов Markdown (```html и т.п.)
    content = content.strip()
    if content.startswith('```html'):
        content = content[7:].lstrip()
    elif content.startswith('```'):
        content = content[3:].lstrip()
    if content.endswith('```'):
        content = content[:-3].rstrip()
    if not content.lstrip().startswith('<!DOCTYPE html>'):
        if '<html' in content:
            content = '<!DOCTYPE html>\n' + content.lstrip()
        else:
            logging.warning(f"Ответ для темы '{topic}' не содержит DOCTYPE и может быть некорректным")

    # Заменяем контакты, цены, название сайта и ссылки в полученном HTML
    t0 = time.time()
    html = replace_contacts_in_html(content, site_data)
    logging.info(f"replace_contacts_in_html: {time.time() - t0:.2f} сек")

    # Удаляем все старые блоки с формой (чтобы не дублировались)
    t0 = time.time()
    html = re.sub(r'<div class="order-form".*?</div>', '', html, flags=re.DOTALL)
    logging.info(f"regex удаление форм: {time.time() - t0:.2f} сек")

    # Создаём новую форму заказа (с заголовком над полями)
    new_form = f'''
    <div class="order-form">
        <h2>Заказать ВКР на тему: {topic}</h2>
        <form action="/order" method="post">
            <input type="hidden" name="topic" value="{topic}">
            <label>Имя</label>
            <input type="text" name="name" placeholder="Ваше имя" required>

            <label>Телефон *</label>
            <input type="tel" name="phone" required placeholder="+7 (999) 123-45-67">

            <label>Telegram (необязательно)</label>
            <input type="text" name="telegram" placeholder="@username">

            <label>Примечание</label>
            <textarea name="comment" rows="3" placeholder="Дополнительная информация"></textarea>

            <button type="submit">Отправить заявку</button>
        </form>
    </div>
    '''

    t0 = time.time()
    # Вставляем форму заказа в нужное место
    # Сначала пытаемся найти шапку и вставить после неё
    if '<header class="site-header">' in html:
        # Находим закрывающий тег header
        header_end = html.find('</header>')
        if header_end != -1:
            html = html[:header_end + 9] + '\n\n' + new_form + html[header_end + 9:]
            logging.info(f"форма вставлена после шапки")
        else:
            # Если закрывающий тег не найден, вставляем перед H1
            if '<h1>' in html:
                html = html.replace('<h1>', new_form + '\n\n<h1>', 1)
                logging.info(f"форма вставлена перед H1 (шапка без закрывающего тега)")
            else:
                # Если нет H1, вставляем после body
                if '<body>' in html:
                    html = html.replace('<body>', '<body>\n' + new_form)
                    logging.info(f"форма вставлена после body")
                else:
                    html = new_form + '\n' + html
                    logging.info(f"форма вставлена в начало документа")
    else:
        # Шапки нет – вставляем перед H1 или в начало
        if '<h1>' in html:
            html = html.replace('<h1>', new_form + '\n\n<h1>', 1)
            logging.info(f"форма вставлена перед H1 (шапка отсутствует)")
        else:
            if '<body>' in html:
                html = html.replace('<body>', '<body>\n' + new_form)
                logging.info(f"форма вставлена после body (нет H1)")
            else:
                html = new_form + '\n' + html
                logging.info(f"форма вставлена в начало документа (нет ни шапки, ни H1)")

    logging.info(f"вставка формы завершена")

    # Генерируем slug
    slug = slugify(topic)

    # Сохраняем HTML в файл
    t0 = time.time()
    output_dir = f"site/temy/{slug}"
    os.makedirs(output_dir, exist_ok=True)
    with open(f"{output_dir}/index.html", 'w', encoding='utf-8') as f:
        f.write(html)
    logging.info(f"save file: {time.time() - t0:.2f} сек")

    # Сохраняем статью в БД
    t0 = time.time()
    article = Article(
        site_id=site_id,
        topic=topic,
        slug=slug,
        html_content=html,
        short_desc=short_desc,
        company_name=company_name,
        main_process=main_process
    )
    db.session.add(article)
    db.session.commit()
    logging.info(f"save to DB: {time.time() - t0:.2f} сек")

    logging.info(f"ИТОГО для темы '{topic}': {time.time() - start_total:.2f} сек")
    return slug

def build_topics_list():
    """Создаёт страницу /temy/index.html со ссылками на все сгенерированные темы"""
    topics_dir = "site/temy"
    if not os.path.exists(topics_dir):
        return

    topics = []
    for item in os.listdir(topics_dir):
        item_path = os.path.join(topics_dir, item)
        if os.path.isdir(item_path) and os.path.exists(os.path.join(item_path, "index.html")):
            title = item.replace('-', ' ').title()
            topics.append((item, title))

    topics.sort(key=lambda x: x[1])

    html = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>Все темы дипломных работ</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }
        h1 { color: #333; }
        ul { list-style-type: none; padding: 0; }
        li { margin: 5px 0; }
        a { text-decoration: none; color: #0066cc; }
        a:hover { text-decoration: underline; }
    </style>
</head>
<body>
    <h1>Все доступные темы дипломных работ</h1>
    <ul>
"""
    for slug, title in topics:
        html += f'        <li><a href="/temy/{slug}/">{title}</a></li>\n'

    html += """    </ul>
</body>
</html>"""

    index_path = os.path.join(topics_dir, "index.html")
    with open(index_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"Список тем обновлён: {index_path}")

if __name__ == "__main__":
    print("Этот файл не предназначен для прямого запуска. Используйте app.py")
