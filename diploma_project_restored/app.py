import os
import csv
import logging
import redis
from datetime import date
from datetime import date
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from flask import Response
from rq import Queue
from rq.job import Job
from flask import Flask, request, render_template, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required
from werkzeug.security import check_password_hash
from config import Config
from models import db, Site, Settings, Application, User, Task, Article
from generator import build_topics_list
from tasks import generate_pages_task

app = Flask(__name__)
app.config.from_object(Config)

# Папка для загрузки CSV
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Подключение к Redis и очередь задач (опционально)
redis_conn = None
task_queue = None
try:
    redis_conn = redis.Redis(host='localhost', port=6379, db=0)
    redis_conn.ping()
    print("Redis connection successful")
    task_queue = Queue(connection=redis_conn, name='generate_pages')
except Exception as e:
    print(f"Redis not available: {e}")

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('admin'))
        else:
            flash('Неверное имя пользователя или пароль')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/admin', methods=['GET', 'POST'])
@login_required
def admin():
    site = Site.query.first()
    if not site:
        return "Сайт не настроен. Запустите скрипт init_db.py"

    if request.method == 'POST':
        file = request.files.get('csv_file')
        if not file or file.filename == '':
            return "Файл не выбран"

        filepath = os.path.join(app.config['UPLOAD_FOLDER'], 'themes.csv')
        file.save(filepath)
        logging.debug(f"Файл сохранён: {filepath}")

        # Читаем CSV и сохраняем строки в список словарей
        csv_rows = []
        with open(filepath, newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                csv_rows.append(dict(row))

        if task_queue is None:
            return "Очередь задач недоступна (Redis не работает)"

        try:
            job = task_queue.enqueue(generate_pages_task, csv_rows, site.id, job_timeout=7200)
            logging.info(f"Задача создана: {job.id}")
        except Exception as e:
            logging.error(f"Ошибка при создании задачи: {e}")
            return f"Ошибка при постановке задачи: {e}"

        # Сохраняем информацию о задаче в БД
        new_task = Task(
            job_id=job.id,
            site_id=site.id,
            status='pending',
            total=len(csv_rows)
        )
        db.session.add(new_task)
        db.session.commit()

        return f"""
        Задача поставлена в очередь. ID задачи: {job.id}<br>
        <a href="{url_for('job_status', job_id=job.id)}">Проверить статус</a><br>
        <a href="{url_for('admin_tasks')}">Список всех задач</a>
        """

    return render_template('admin.html')

@app.route('/admin/tasks')
@login_required
def admin_tasks():
    site = Site.query.first()
    tasks = Task.query.filter_by(site_id=site.id).order_by(Task.created_at.desc()).all()
    return render_template('admin_tasks.html', tasks=tasks)

@app.route('/job/<job_id>')
@login_required
def job_status(job_id):
    if redis_conn is None:
        return "Redis недоступен"
    try:
        job = Job.fetch(job_id, connection=redis_conn)
        if job.is_finished:
            result = job.result
            return f"Задача завершена. Сгенерировано: {result['generated']}, ошибок: {result['errors']}"
        elif job.is_failed:
            return f"Задача провалилась: {job.exc_info}"
        else:
            progress = job.meta.get('progress', 0)
            return f"Задача выполняется... Прогресс: {progress}%"
    except Exception as e:
        return f"Ошибка при получении статуса: {e}"

@app.route('/admin/settings', methods=['GET', 'POST'])
@login_required
def admin_settings():
    site = Site.query.first()
    if not site:
        return "Сайт не настроен"
    settings = Settings.query.filter_by(site_id=site.id).first()
    if not settings:
        settings = Settings(site_id=site.id)
        db.session.add(settings)
        db.session.commit()

    if request.method == 'POST':
        settings.phone = request.form['phone']
        settings.telegram = request.form['telegram']
        settings.email = request.form['email']
        settings.price_1_title = request.form['price_1_title']
        settings.price_1_value = request.form['price_1_value']
        settings.price_2_title = request.form['price_2_title']
        settings.price_2_value = request.form['price_2_value']
        settings.price_3_title = request.form['price_3_title']
        settings.price_3_value = request.form['price_3_value']
        db.session.commit()
        flash('Настройки сохранены')
        return redirect(url_for('admin_settings'))

    return render_template('admin_settings.html', settings=settings)

@app.route('/admin/applications')
@login_required
def admin_applications():
    site = Site.query.first()
    apps = Application.query.filter_by(site_id=site.id).order_by(Application.created_at.desc()).all()
    return render_template('admin_applications.html', apps=apps)

@app.route('/admin/applications/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_application(id):
    app_rec = Application.query.get_or_404(id)
    if request.method == 'POST':
        app_rec.status = request.form['status']
        app_rec.note = request.form['note']
        db.session.commit()
        flash('Заявка обновлена')
        return redirect(url_for('admin_applications'))
    return render_template('edit_application.html', app=app_rec)

@app.route('/order', methods=['POST'])
def order():
    data = request.form
    site = Site.query.first()
    if not site:
        return "Ошибка: сайт не настроен", 500

    settings = Settings.query.filter_by(site_id=site.id).first()
    if not settings:
        settings = Settings(site_id=site.id)
        db.session.add(settings)
        db.session.commit()

    # Преобразование даты
    deadline_str = data.get('deadline')
    deadline = None
    if deadline_str:
        try:
            from datetime import datetime
            deadline = datetime.strptime(deadline_str, '%Y-%m-%d').date()
        except ValueError:
            deadline = None

    new_app = Application(
        site_id=site.id,
        topic=data.get('topic', ''),
        name=data.get('name', ''),
        phone=data.get('phone', ''),
        email=data.get('email', ''),
        telegram=data.get('telegram', ''),
        other_contact=data.get('other_contact', ''),
        comment=data.get('comment', ''),
        price=data.get('price', ''),
        deadline=deadline,
        status='new'
    )
    db.session.add(new_app)
    db.session.commit()

    # Отправка в Telegram
    try:
        token = os.getenv('TELEGRAM_BOT_TOKEN')
        chat_id = os.getenv('TELEGRAM_CHAT_ID')
        if token and chat_id:
            import requests
            msg = f"🔔 <b>Новая заявка!</b>\n\n"
            msg += f"<b>Тема:</b> {new_app.topic}\n"
            if new_app.name:
                msg += f"<b>Имя:</b> {new_app.name}\n"
            msg += f"<b>Телефон:</b> {new_app.phone}\n"
            if new_app.email:
                msg += f"<b>Email:</b> {new_app.email}\n"
            if new_app.telegram:
                msg += f"<b>Telegram:</b> {new_app.telegram}\n"
            if new_app.other_contact:
                msg += f"<b>Другой контакт:</b> {new_app.other_contact}\n"
            if new_app.deadline:
                msg += f"<b>Желаемая дата:</b> {new_app.deadline}\n"
            if new_app.comment:
                msg += f"<b>Комментарий:</b> {new_app.comment}\n"
            if new_app.price:
                msg += f"<b>Цена:</b> {new_app.price}\n"
            msg += f"<b>Дата заявки:</b> {new_app.created_at.strftime('%Y-%m-%d %H:%M')}"

            requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={'chat_id': chat_id, 'text': msg, 'parse_mode': 'HTML'}, timeout=5)
    except Exception as e:
        logging.error(f"Telegram error: {e}")

    return render_template('thankyou.html',
                           topic=data.get('topic', ''),
                           site_domain=site.domain,
                           phone=settings.phone,
                           telegram=settings.telegram,
                           email=settings.email)

@app.route('/order-page')
def order_page():
    site = Site.query.first()
    if not site:
        return "Сайт не настроен"
    settings = Settings.query.filter_by(site_id=site.id).first()
    return render_template('order_page.html', site=site, settings=settings)

@app.route('/')
def index():
    site = Site.query.first()
    if not site:
        return "Сайт не настроен"
    articles = Article.query.filter_by(site_id=site.id).order_by(Article.created_at.desc()).all()
    settings = Settings.query.filter_by(site_id=site.id).first()
    return render_template('index.html', articles=articles, site=site, settings=settings)

@app.route('/contacts')
def contacts():
    site = Site.query.first()
    if not site:
        return "Сайт не настроен"
    settings = Settings.query.filter_by(site_id=site.id).first()
    return render_template('contacts.html', site=site, settings=settings)


@app.route('/about')
def about():
    site = Site.query.first()
    if not site:
        return "Сайт не настроен"
    settings = Settings.query.filter_by(site_id=site.id).first()
    return render_template('about.html', site=site, settings=settings)

@app.route('/how-we-work')
def how_we_work():
    site = Site.query.first()
    if not site:
        return "Сайт не настроен"
    settings = Settings.query.filter_by(site_id=site.id).first()
    return render_template('how_we_work.html', site=site, settings=settings)

@app.route('/sitemap.xml')
def sitemap():
    from datetime import date  # можно и в начале файла, но для надёжности оставим
    site = Site.query.first()
    if not site:
        return "Сайт не настроен", 404

    base_url = request.host_url.rstrip('/')

    urlset = Element('urlset', xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    # Статические страницы
    static_pages = [
        ('', 'daily', '1.0'),          # главная
        ('/about', 'monthly', '0.8'),
        ('/contacts', 'monthly', '0.8'),
        ('/how-we-work', 'monthly', '0.8'),
        ('/order-page', 'monthly', '0.8'),
        ('/privacy', 'yearly', '0.3'),
    ]
    today = date.today().isoformat()
    for path, changefreq, priority in static_pages:
        url = SubElement(urlset, 'url')
        loc = SubElement(url, 'loc')
        loc.text = base_url + path
        lastmod = SubElement(url, 'lastmod')
        lastmod.text = today
        changefreq_elem = SubElement(url, 'changefreq')
        changefreq_elem.text = changefreq
        priority_elem = SubElement(url, 'priority')
        priority_elem.text = priority

    # Страницы тем (статьи)
    articles = Article.query.filter_by(site_id=site.id).all()
    for article in articles:
        url = SubElement(urlset, 'url')
        loc = SubElement(url, 'loc')
        loc.text = f"{base_url}/temy/{article.slug}/"
        lastmod = SubElement(url, 'lastmod')
        lastmod_date = article.updated_at or article.created_at
        lastmod.text = lastmod_date.date().isoformat() if lastmod_date else today
        changefreq_elem = SubElement(url, 'changefreq')
        changefreq_elem.text = 'monthly'
        priority_elem = SubElement(url, 'priority')
        priority_elem.text = '0.7'

    rough_string = tostring(urlset, 'utf-8')
    reparsed = minidom.parseString(rough_string)
    xml_str = reparsed.toprettyxml(indent="  ", encoding='utf-8').decode('utf-8')

    return Response(xml_str, mimetype='application/xml')

    # Статические страницы
    static_pages = [
        ('', 'daily', '1.0'),          # главная
        ('/about', 'monthly', '0.8'),
        ('/contacts', 'monthly', '0.8'),
        ('/how-we-work', 'monthly', '0.8'),
        ('/order-page', 'monthly', '0.8'),
        ('/privacy', 'yearly', '0.3'),
    ]
    for path, changefreq, priority in static_pages:
        url = SubElement(urlset, 'url')
        loc = SubElement(url, 'loc')
        loc.text = base_url + path
        lastmod = SubElement(url, 'lastmod')
        lastmod.text = datetime.now().date().isoformat()
        changefreq_elem = SubElement(url, 'changefreq')
        changefreq_elem.text = changefreq
        priority_elem = SubElement(url, 'priority')
        priority_elem.text = priority

    # Страницы тем (статьи)
    articles = Article.query.filter_by(site_id=site.id).all()
    for article in articles:
        url = SubElement(urlset, 'url')
        loc = SubElement(url, 'loc')
        loc.text = f"{base_url}/temy/{article.slug}/"
        lastmod = SubElement(url, 'lastmod')
        lastmod_date = article.updated_at or article.created_at
        lastmod.text = lastmod_date.date().isoformat()
        changefreq_elem = SubElement(url, 'changefreq')
        changefreq_elem.text = 'monthly'
        priority_elem = SubElement(url, 'priority')
        priority_elem.text = '0.7'

    rough_string = tostring(urlset, 'utf-8')
    reparsed = minidom.parseString(rough_string)
    xml_str = reparsed.toprettyxml(indent="  ", encoding='utf-8').decode('utf-8')

    return Response(xml_str, mimetype='application/xml')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
