import logging
from rq import get_current_job

logging.basicConfig(level=logging.INFO)

def generate_pages_task(csv_rows, site_id):
    # Импортируем внутри функции, чтобы избежать циклического импорта
    from app import app
    from models import db, Task
    from generator import generate_page, build_topics_list

    job = get_current_job()
    job_id = job.id

    with app.app_context():
        task = Task.query.filter_by(job_id=job_id).first()
        if not task:
            logging.error(f"Задача {job_id} не найдена в БД")
            return {'error': 'task not found'}
        task.status = 'started'
        db.session.commit()

    total = len(csv_rows)
    results = []
    errors = []

    def update_progress(progress, generated, errors_count):
        with app.app_context():
            task = Task.query.filter_by(job_id=job_id).first()
            if task:
                task.progress = progress
                task.generated_count = generated
                task.errors_count = errors_count
                db.session.commit()

    with app.app_context():
        for i, row in enumerate(csv_rows):
            try:
                topic = row['topic']
                field = row.get('field', '')
                keywords = row.get('keywords', '')
                short_desc = row.get('short_desc', '')
                company_name = row.get('company_name', '')
                main_process = row.get('main_process', '')

                generate_page(topic, field, keywords, short_desc, company_name, main_process, site_id)
                results.append(topic)
                logging.info(f"Сгенерировано: {topic}")
            except Exception as e:
                logging.error(f"Ошибка при генерации {topic}: {e}")
                errors.append(topic)

            progress = int((i + 1) / total * 100)
            update_progress(progress, len(results), len(errors))

    with app.app_context():
        task = Task.query.filter_by(job_id=job_id).first()
        if task:
            task.status = 'finished' if not errors else 'failed'
            task.progress = 100
            task.generated_count = len(results)
            task.errors_count = len(errors)
            task.result = str({'generated': len(results), 'errors': errors})
            db.session.commit()

        # Обновляем список всех тем на главной
        build_topics_list()

    return {'generated': len(results), 'errors': errors}
