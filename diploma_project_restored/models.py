from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class Site(db.Model):
    __tablename__ = 'sites'
    id = db.Column(db.Integer, primary_key=True)
    domain = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

class Settings(db.Model):
    __tablename__ = 'settings'
    id = db.Column(db.Integer, primary_key=True)
    site_id = db.Column(db.Integer, db.ForeignKey('sites.id'), nullable=False)
    phone = db.Column(db.String(50))
    telegram = db.Column(db.String(100))
    email = db.Column(db.String(255))
    price_1_title = db.Column(db.String(100))
    price_1_value = db.Column(db.String(50))
    price_2_title = db.Column(db.String(100))
    price_2_value = db.Column(db.String(50))
    price_3_title = db.Column(db.String(100))
    price_3_value = db.Column(db.String(50))
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    site = db.relationship('Site', backref='settings')

class Application(db.Model):
    __tablename__ = 'applications'
    id = db.Column(db.Integer, primary_key=True)
    site_id = db.Column(db.Integer, db.ForeignKey('sites.id'), nullable=False)
    topic = db.Column(db.String(500))
    name = db.Column(db.String(255))
    phone = db.Column(db.String(50))
    email = db.Column(db.String(255))
    telegram = db.Column(db.String(100))
    other_contact = db.Column(db.String(255))
    comment = db.Column(db.Text)
    price = db.Column(db.String(100))
    deadline = db.Column(db.Date)
    status = db.Column(db.String(50), default='new')
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    site = db.relationship('Site', backref='applications')

class Article(db.Model):
    __tablename__ = 'articles'
    id = db.Column(db.Integer, primary_key=True)
    site_id = db.Column(db.Integer, db.ForeignKey('sites.id'), nullable=False)
    topic = db.Column(db.String(500))
    slug = db.Column(db.String(500), unique=True)
    html_content = db.Column(db.Text)
    short_desc = db.Column(db.String(255))
    company_name = db.Column(db.String(255))
    main_process = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    site = db.relationship('Site', backref='articles')

class Task(db.Model):
    __tablename__ = 'tasks'
    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.String(255), unique=True, nullable=False)
    site_id = db.Column(db.Integer, db.ForeignKey('sites.id'), nullable=False)
    status = db.Column(db.Enum('pending', 'started', 'finished', 'failed'), default='pending')
    progress = db.Column(db.Integer, default=0)
    total = db.Column(db.Integer, default=0)
    generated_count = db.Column(db.Integer, default=0)
    errors_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    result = db.Column(db.Text)

    site = db.relationship('Site', backref='tasks')
