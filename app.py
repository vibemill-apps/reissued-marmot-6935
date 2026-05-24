import os
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import uuid

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-me')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///textbook_market.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# ---------- Models ----------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    tokens = db.Column(db.Integer, default=100)  # fake currency
    items = db.relationship('Item', backref='seller', lazy=True)
    interests = db.relationship('Interest', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    items = db.relationship('Item', backref='category', lazy=True)

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(200))
    isbn = db.Column(db.String(20))
    course_code = db.Column(db.String(20))
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)  # rental price per period
    rental_period = db.Column(db.String(50), default='Semester')  # e.g. Semester, Quarter, Month
    deposit_amount = db.Column(db.Float, default=0.0)
    image_filename = db.Column(db.String(200))
    status = db.Column(db.String(20), default='available')  # available, rented, sold
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    interests = db.relationship('Interest', backref='item', lazy=True)

class Interest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    message = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# ---------- Auth ----------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ---------- Helpers ----------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def seed_data():
    if Category.query.first():
        return
    # Create categories
    categories = ['Computer Science', 'Mathematics', 'Physics', 'Biology', 'Chemistry', 'Economics', 'History', 'English', 'Art', 'Engineering']
    for name in categories:
        db.session.add(Category(name=name))
    db.session.commit()

    # Create a default user for seed items
    seed_user = User.query.filter_by(username='demo_seller').first()
    if not seed_user:
        seed_user = User(username='demo_seller', email='demo@example.com', tokens=500)
        seed_user.set_password('demo123')
        db.session.add(seed_user)
        db.session.commit()

    # Seed items (from source material inspiration)
    items_data = [
        {
            'title': 'Introduction to Algorithms (CLRS)',
            'author': 'Cormen, Leiserson, Rivest, Stein',
            'isbn': '9780262033848',
            'course_code': 'CS 301',
            'description': 'Fourth edition. Used for CS301 at State U. Minor highlighting. Rent for semester.',
            'price': 45.0,
            'rental_period': 'Semester',
            'deposit_amount': 20.0,
            'category_name': 'Computer Science',
            'status': 'available'
        },
        {
            'title': 'Calculus: Early Transcendentals',
            'author': 'James Stewart',
            'isbn': '9781337613927',
            'course_code': 'MATH 151',
            'description': '8th edition. Excellent condition, no writing. Available for quarter rental.',
            'price': 35.0,
            'rental_period': 'Quarter',
            'deposit_amount': 15.0,
            'category_name': 'Mathematics',
            'status': 'available'
        },
        {
            'title': 'Campbell Biology',
            'author': 'Urry, Cain, Wasserman',
            'isbn': '9780134093413',
            'course_code': 'BIO 101',
            'description': '11th edition. Some water damage on cover but pages fine. Cheap!',
            'price': 25.0,
            'rental_period': 'Semester',
            'deposit_amount': 10.0,
            'category_name': 'Biology',
            'status': 'available'
        },
        {
            'title': 'Principles of Economics',
            'author': 'Mankiw',
            'isbn': '9781305585126',
            'course_code': 'ECON 201',
            'description': '7th edition. Like new. Rent for full semester.',
            'price': 40.0,
            'rental_period': 'Semester',
            'deposit_amount': 20.0,
            'category_name': 'Economics',
            'status': 'available'
        },
        {
            'title': 'The Norton Anthology of English Literature',
            'author': 'Greenblatt et al.',
            'isbn': '9780393603125',
            'course_code': 'ENGL 210',
            'description': '10th edition, Volume 1. Some highlighting, but very usable. Pick up at dorm.',
            'price': 30.0,
            'rental_period': 'Semester',
            'deposit_amount': 15.0,
            'category_name': 'English',
            'status': 'available'
        }
    ]
    for data in items_data:
        cat = Category.query.filter_by(name=data['category_name']).first()
        item = Item(
            title=data['title'],
            author=data['author'],
            isbn=data['isbn'],
            course_code=data['course_code'],
            description=data['description'],
            price=data['price'],
            rental_period=data['rental_period'],
            deposit_amount=data['deposit_amount'],
            category=cat,
            seller_id=seed_user.id,
            status=data['status']
        )
        db.session.add(item)
    db.session.commit()

# ---------- Routes ----------
@app.route('/')
def index():
    search = request.args.get('search', '')
    category_id = request.args.get('category', type=int)
    query = Item.query.filter(Item.status == 'available')
    if search:
        like = f'%{search}%'
        query = query.filter(
            db.or_(Item.title.ilike(like),
                   Item.course_code.ilike(like),
                   Item.isbn.ilike(like),
                   Item.author.ilike(like))
        )
    if category_id:
        query = query.filter(Item.category_id == category_id)
    items = query.order_by(Item.created_at.desc()).all()
    categories = Category.query.all()
    return render_template('index.html', items=items, categories=categories, search=search, selected_category=category_id)

@app.route('/items/<int:item_id>')
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    interested_count = Interest.query.filter_by(item_id=item.id).count()
    user_interested = False
    if current_user.is_authenticated:
        user_interested = Interest.query.filter_by(item_id=item.id, user_id=current_user.id).first() is not None
    return render_template('item.html', item=item, interested_count=interested_count, user_interested=user_interested)

@app.route('/post', methods=['GET', 'POST'])
@login_required
def post_item():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        author = request.form.get('author', '').strip()
        isbn = request.form.get('isbn', '').strip()
        course_code = request.form.get('course_code', '').strip()
        description = request.form.get('description', '').strip()
        price = request.form.get('price', type=float)
        rental_period = request.form.get('rental_period', 'Semester')
        deposit_amount = request.form.get('deposit_amount', type=float, default=0.0)
        category_id = request.form.get('category_id', type=int)

        if not title or not price or not category_id:
            flash('Title, price, and category are required.', 'danger')
            return render_template('post.html', categories=Category.query.all())

        # Handle image upload
        image_filename = None
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename and allowed_file(file.filename):
                ext = file.filename.rsplit('.', 1)[1].lower()
                unique_name = f'{uuid.uuid4().hex}.{ext}'
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_name))
                image_filename = unique_name

        item = Item(
            title=title,
            author=author,
            isbn=isbn,
            course_code=course_code,
            description=description,
            price=price,
            rental_period=rental_period,
            deposit_amount=deposit_amount or 0.0,
            image_filename=image_filename,
            category_id=category_id,
            seller_id=current_user.id
        )
        db.session.add(item)
        db.session.commit()
        flash('Your textbook listing has been posted!', 'success')
        return redirect(url_for('item_detail', item_id=item.id))
    return render_template('post.html', categories=Category.query.all())

@app.route('/items/<int:item_id>/interest', methods=['POST'])
@login_required
def express_interest(item_id):
    item = Item.query.get_or_404(item_id)
    if item.seller_id == current_user.id:
        flash('You cannot express interest in your own listing.', 'warning')
        return redirect(url_for('item_detail', item_id=item_id))
    existing = Interest.query.filter_by(item_id=item_id, user_id=current_user.id).first()
    if existing:
        flash('You already expressed interest in this textbook.', 'info')
    else:
        interest = Interest(item_id=item_id, user_id=current_user.id)
        db.session.add(interest)
        db.session.commit()
        flash('Interest recorded! The seller will see your profile.', 'success')
    return redirect(url_for('item_detail', item_id=item_id))

@app.route('/items/<int:item_id>/sold', methods=['POST'])
@login_required
def mark_sold(item_id):
    item = Item.query.get_or_404(item_id)
    if item.seller_id != current_user.id:
        abort(403)
    item.status = 'sold'
    db.session.commit()
    flash('Item marked as sold.', 'success')
    return redirect(url_for('item_detail', item_id=item_id))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')

        if not username or not email or not password:
            flash('All fields required.', 'danger')
            return render_template('register.html')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')
        if User.query.filter_by(username=username).first():
            flash('Username already taken.', 'danger')
            return render_template('register.html')
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('register.html')

        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash('Account created! You can now log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            next_page = request.args.get('next')
            flash('Logged in successfully.', 'success')
            return redirect(next_page or url_for('index'))
        flash('Invalid username or password.', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

# ---------- Init DB ----------
with app.app_context():
    db.create_all()
    seed_data()

if __name__ == '__main__':
    app.run(debug=True)
# trying
# recheck this
# fix later
