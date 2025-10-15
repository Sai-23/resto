from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime
import json
import qrcode
import io
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch

# Initialize Flask app
app = Flask(__name__,
            static_folder='static',
            template_folder='templates',
            instance_relative_config=True)

# Configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'resto2.0-secret-key')

# Database configuration
database_url = os.environ.get('DATABASE_URL')
if database_url:
    if database_url.startswith('postgres://'):
        database_url = database_url.replace('postgres://', 'postgresql://', 1)
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
else:
    # Ensure the instance folder exists
    os.makedirs(app.instance_path, exist_ok=True)
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(app.instance_path, 'resto.db')

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_pre_ping': True}

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    is_admin = db.Column(db.Boolean, default=False)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class KitchenUser(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(50), default='kitchen_staff')  # kitchen_staff, head_chef, etc.
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class MenuItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    image_url = db.Column(db.String(200))
    dietary_info = db.Column(db.String(100))  # Comma-separated values like "vegan,gluten-free"
    available = db.Column(db.Boolean, default=True)
    
class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(100), nullable=False)
    customer_email = db.Column(db.String(120))
    customer_phone = db.Column(db.String(20))
    order_type = db.Column(db.String(20), nullable=False)  # dine-in, takeaway, delivery
    table_number = db.Column(db.String(10))
    delivery_address = db.Column(db.Text)
    order_status = db.Column(db.String(20), default='received')  # received, cooking, ready, served/delivered
    order_date = db.Column(db.DateTime, default=datetime.utcnow)
    total_amount = db.Column(db.Float, nullable=False)
    order_items = db.relationship('OrderItem', backref='order', lazy=True, cascade="all, delete-orphan")
    payment = db.relationship('Payment', backref='order', lazy=True, uselist=False)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_item.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    menu_item = db.relationship('MenuItem')

class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    payment_method = db.Column(db.String(20), nullable=False)  # card, upi, paypal, cash
    payment_status = db.Column(db.String(20), default='pending')  # pending, completed, failed
    transaction_id = db.Column(db.String(100))
    payment_date = db.Column(db.DateTime, default=datetime.utcnow)
    amount = db.Column(db.Float, nullable=False)

class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True)
    phone = db.Column(db.String(20))
    loyalty_points = db.Column(db.Integer, default=0)
    reviews = db.relationship('Review', backref='customer', lazy=True)

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5
    comment = db.Column(db.Text)
    date_posted = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Create database tables
def init_db():
    with app.app_context():
        db.create_all()
        # Check if admin user exists
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(
                username='admin',
                email='admin@resto.com',
                is_admin=True
            )
            admin.set_password('admin123')  # Set a default password
            db.session.add(admin)
            db.session.commit()

# Note: Database initialization moved to end of file

def generate_menu_pdf():
    """Generate a PDF menu file with all available menu items"""
    try:
        # Create static directory if it doesn't exist
        static_dir = os.path.join(app.root_path, 'static')
        os.makedirs(static_dir, exist_ok=True)
        
        pdf_path = os.path.join(static_dir, 'menu.pdf')
        
        # Create PDF document
        doc = SimpleDocTemplate(pdf_path, pagesize=A4)
        story = []
        
        # Styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=1,  # Center alignment
            textColor=colors.HexColor('#4A3A2A')
        )
        
        category_style = ParagraphStyle(
            'CategoryStyle',
            parent=styles['Heading2'],
            fontSize=18,
            spaceAfter=12,
            spaceBefore=20,
            textColor=colors.HexColor('#8B6940')
        )
        
        item_style = ParagraphStyle(
            'ItemStyle',
            parent=styles['Normal'],
            fontSize=12,
            spaceAfter=8,
            leftIndent=20
        )
        
        # Restaurant header
        story.append(Paragraph("🍽️ Resto 2.0", title_style))
        story.append(Paragraph("Our Delicious Menu", styles['Heading3']))
        story.append(Spacer(1, 20))
        
        # Get menu items grouped by category
        with app.app_context():
            menu_items = MenuItem.query.filter_by(available=True).order_by(MenuItem.category, MenuItem.name).all()
        
        if not menu_items:
            story.append(Paragraph("No menu items available at the moment.", styles['Normal']))
        else:
            # Group items by category
            categories = {}
            for item in menu_items:
                if item.category not in categories:
                    categories[item.category] = []
                categories[item.category].append(item)
            
            # Add each category and its items
            for category, items in categories.items():
                # Category header
                story.append(Paragraph(f"{category.title()}", category_style))
                
                # Create table for items in this category
                table_data = []
                table_data.append(['Item', 'Price'])
                
                for item in items:
                    name = item.name
                    if item.dietary_info:
                        dietary_tags = item.dietary_info.replace(',', ' • ')
                        name += f" [{dietary_tags}]"
                    
                    price = f"${item.price:.2f}"
                    
                    table_data.append([name, price])
                
                # Create and style table
                table = Table(table_data, colWidths=[5.5*inch, 1.5*inch])
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#8B6940')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 12),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (-1, -1), 10),
                    ('ALIGN', (1, 1), (1, -1), 'RIGHT'),  # Right align prices
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),  # Vertical center alignment
                ]))
                
                story.append(table)
                story.append(Spacer(1, 20))
        
        # Footer
        story.append(Spacer(1, 30))
        story.append(Paragraph("Thank you for dining with us!", styles['Heading3']))
        story.append(Paragraph("For orders and inquiries, please contact our staff.", styles['Normal']))
        
        # Build PDF
        doc.build(story)
        
        return pdf_path
        
    except Exception as e:
        print(f"Error generating PDF: {str(e)}")
        return None

# Routes
@app.route('/')
def index():
    return render_template('index.html')

# Kitchen Authentication Routes
@app.route('/kitchen/login', methods=['GET', 'POST'])
def kitchen_login():
    if request.method == 'GET':
        # Redirect GET requests to the unified login page
        return redirect(url_for('login') + '#kitchen-login')
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        kitchen_user = KitchenUser.query.filter_by(username=username).first()
        
        if kitchen_user and kitchen_user.check_password(password) and kitchen_user.is_active:
            # Store kitchen user info in session
            session['kitchen_user_id'] = kitchen_user.id
            session['kitchen_user_name'] = kitchen_user.name
            session['kitchen_user_role'] = kitchen_user.role
            flash('Kitchen login successful!', 'success')
            return redirect(url_for('kitchen_dashboard'))
        else:
            flash('Invalid kitchen credentials or account inactive', 'error')
            return redirect(url_for('login') + '#kitchen-login')

@app.route('/kitchen/logout')
def kitchen_logout():
    session.pop('kitchen_user_id', None)
    session.pop('kitchen_user_name', None)
    session.pop('kitchen_user_role', None)
    flash('Kitchen logout successful!', 'success')
    return redirect(url_for('kitchen_login'))

def kitchen_login_required(f):
    """Decorator to require kitchen login for kitchen routes"""
    from functools import wraps
    
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'kitchen_user_id' not in session:
            flash('Please log in to access the kitchen panel', 'error')
            return redirect(url_for('kitchen_login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/kitchen')
@kitchen_login_required
def kitchen_dashboard():
    # Get pending and in-progress orders
    pending_orders = Order.query.filter_by(order_status='received').order_by(Order.order_date.desc()).all()
    in_progress_orders = Order.query.filter_by(order_status='cooking').order_by(Order.order_date.desc()).all()
    
    return render_template('kitchen/dashboard.html', 
                         pending_orders=pending_orders, 
                         in_progress_orders=in_progress_orders,
                         kitchen_user_name=session.get('kitchen_user_name'),
                         kitchen_user_role=session.get('kitchen_user_role'))

@app.route('/menu')
def menu():
    # Get table number from query parameter if present
    table_number = request.args.get('table')
    menu_items = MenuItem.query.filter_by(available=True).all()
    return render_template('menu.html', menu_items=menu_items, table_number=table_number)

@app.route('/order')
def order():
    return render_template('order.html')

@app.route('/reviews')
def reviews():
    reviews = Review.query.order_by(Review.date_posted.desc()).all()
    return render_template('reviews.html', reviews=reviews)

@app.route('/my_orders')
def my_orders():
    return render_template('my_orders.html')

@app.route('/qr-generator')
def qr_generator():
    return render_template('qr-generator.html')

@app.route('/generate-menu-pdf')
def generate_menu_pdf_route():
    """Generate and return the menu PDF file"""
    try:
        pdf_path = generate_menu_pdf()
        if pdf_path and os.path.exists(pdf_path):
            return send_file(pdf_path, as_attachment=False, mimetype='application/pdf')
        else:
            return "Error generating PDF menu", 500
    except Exception as e:
        return f"Error: {str(e)}", 500

@app.route('/menu.pdf')
def serve_menu_pdf():
    """Serve the menu PDF file directly"""
    try:
        pdf_path = os.path.join(app.root_path, 'static', 'menu.pdf')
        if os.path.exists(pdf_path):
            return send_file(pdf_path, as_attachment=False, mimetype='application/pdf')
        else:
            # Generate PDF if it doesn't exist
            pdf_path = generate_menu_pdf()
            if pdf_path and os.path.exists(pdf_path):
                return send_file(pdf_path, as_attachment=False, mimetype='application/pdf')
            else:
                return "Menu PDF not available", 404
    except Exception as e:
        return f"Error serving PDF: {str(e)}", 500

@app.route('/generate-qr/<int:table_number>')
def generate_qr(table_number):
    try:
        # Instead of Google Drive, link to the local PDF menu
        menu_url = f"{request.host_url}menu.pdf"
        
        # Create QR code
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(menu_url)
        qr.make(fit=True)
        
        # Create image
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Save to BytesIO
        img_io = io.BytesIO()
        img.save(img_io, 'PNG')
        img_io.seek(0)
        
        return send_file(
            img_io,
            mimetype='image/png',
            as_attachment=False
        )
    except Exception as e:
        return f"Error generating QR code: {str(e)}", 500

@app.route('/generate-qr-custom', methods=['POST'])
def generate_qr_custom():
    try:
        data = request.json
        custom_url = data.get('url', '')
        table_number = data.get('table_number', 1)
        
        if not custom_url:
            return jsonify({'error': 'URL is required'}), 400
        
        # Create QR code
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(custom_url)
        qr.make(fit=True)
        
        # Create image
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Save to BytesIO
        img_io = io.BytesIO()
        img.save(img_io, 'PNG')
        img_io.seek(0)
        
        return send_file(
            img_io,
            mimetype='image/png',
            as_attachment=False
        )
    except Exception as e:
        return f"Error generating custom QR code: {str(e)}", 500

@app.route('/add-review', methods=['GET', 'POST'])
def add_review():
    if request.method == 'POST':
        data = request.json
        
        # Find or create customer
        customer = Customer.query.filter_by(email=data['email']).first()
        if not customer:
            customer = Customer(
                name=data['name'],
                email=data['email'],
                phone=data.get('phone')
            )
            db.session.add(customer)
            db.session.flush()
        
        # Create review
        review = Review(
            customer_id=customer.id,
            rating=data['rating'],
            comment=data['comment']
        )
        db.session.add(review)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Review added successfully'})
    
    return render_template('add_review.html')

@app.route('/order-status/<int:order_id>')
def order_status_page(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('order_status.html', order=order)

@app.route('/api/menu')
def api_menu():
    menu_items = MenuItem.query.filter_by(available=True).all()
    result = []
    for item in menu_items:
        result.append({
            'id': item.id,
            'name': item.name,
            'description': item.description,
            'price': item.price,
            'category': item.category,
            'image_url': item.image_url,
            'dietary_info': item.dietary_info.split(',') if item.dietary_info else []
        })
    return jsonify(result)

@app.route('/api/place_order', methods=['POST'])
def place_order():
    data = request.json
    
    # Validate delivery distance if it's a delivery order
    if data['orderType'] == 'delivery' and data.get('deliveryAddress'):
        # In a real app, you would validate the delivery distance here
        # For now, we'll just accept all delivery orders
        pass
    
    # Create new order
    order = Order(
        customer_name=data['customerName'],
        customer_email=data['customerEmail'],
        customer_phone=data['customerPhone'],
        order_type=data['orderType'],
        table_number=data.get('tableNumber'),
        delivery_address=data.get('deliveryAddress'),
        total_amount=data['totalAmount']
    )
    db.session.add(order)
    db.session.flush()  # Get order ID without committing
    
    # Add order items with customizations
    for item in data['items']:
        order_item = OrderItem(
            order_id=order.id,
            menu_item_id=item['id'],
            quantity=item['quantity'],
            price=item['price']
        )
        
        # Store customizations as JSON string if present
        if item.get('customizations'):
            # You might want to add a customizations field to OrderItem model
            pass
            
        db.session.add(order_item)
    
    # Create payment record
    payment = Payment(
        order_id=order.id,
        payment_method=data['paymentMethod'],
        payment_status='completed' if data['paymentMethod'] != 'cash' else 'pending',
        transaction_id=data.get('transactionId'),
        amount=data['totalAmount']
    )
    db.session.add(payment)
    
    # Update or create customer for loyalty points
    customer = Customer.query.filter_by(email=data['customerEmail']).first()
    if customer:
        customer.loyalty_points += int(data['totalAmount'])
    else:
        customer = Customer(
            name=data['customerName'],
            email=data['customerEmail'],
            phone=data['customerPhone'],
            loyalty_points=int(data['totalAmount'])
        )
        db.session.add(customer)
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'order_id': order.id,
        'order_status': order.order_status,
        'estimated_time': '25-30 minutes' if data['orderType'] == 'dine-in' else '30-45 minutes'
    })

@app.route('/api/order_status/<int:order_id>')
def order_status(order_id):
    order = Order.query.get_or_404(order_id)
    return jsonify({
        'order_id': order.id,
        'status': order.order_status,
        'updated_at': order.order_date.strftime('%Y-%m-%d %H:%M:%S')
    })

@app.route('/api/validate_delivery', methods=['POST'])
def validate_delivery():
    data = request.json
    customer_lat = data.get('latitude')
    customer_lng = data.get('longitude')
    
    # Restaurant location (you can store this in settings)
    restaurant_lat = 19.0760  # Mumbai coordinates
    restaurant_lng = 72.8777
    
    if not customer_lat or not customer_lng:
        return jsonify({'valid': False, 'message': 'Location not provided'})
    
    # Calculate distance (Haversine formula)
    import math
    
    def calculate_distance(lat1, lng1, lat2, lng2):
        R = 6371  # Earth's radius in km
        dlat = math.radians(lat2 - lat1)
        dlng = math.radians(lng2 - lng1)
        a = (math.sin(dlat/2) * math.sin(dlat/2) + 
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * 
             math.sin(dlng/2) * math.sin(dlng/2))
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        return R * c
    
    distance = calculate_distance(customer_lat, customer_lng, restaurant_lat, restaurant_lng)
    max_delivery_distance = 10  # km
    
    if distance <= max_delivery_distance:
        return jsonify({
            'valid': True,
            'distance': round(distance, 2),
            'delivery_fee': 0 if distance <= 3 else 20  # Free delivery within 3km
        })
    else:
        return jsonify({
            'valid': False,
            'distance': round(distance, 2),
            'message': f'Sorry, we only deliver within {max_delivery_distance}km radius'
        })

# Admin routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin_dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid username or password')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        flash('You do not have permission to access the admin dashboard')
        return redirect(url_for('index'))
    
    # Get counts for dashboard
    orders_count = Order.query.count()
    pending_orders = Order.query.filter(Order.order_status != 'served').filter(Order.order_status != 'delivered').count()
    menu_items_count = MenuItem.query.count()
    customers_count = Customer.query.count()
    
    # Get recent orders
    recent_orders = Order.query.order_by(Order.order_date.desc()).limit(5).all()
    
    return render_template('admin/dashboard.html', 
                          orders_count=orders_count,
                          pending_orders=pending_orders,
                          menu_items_count=menu_items_count,
                          customers_count=customers_count,
                          recent_orders=recent_orders)

@app.route('/admin/menu')
@login_required
def admin_menu():
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    menu_items = MenuItem.query.all()
    return render_template('admin/menu.html', menu_items=menu_items)

@app.route('/admin/menu/add', methods=['GET', 'POST'])
@login_required
def admin_add_menu_item():
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        # Process form data
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price'))
        category = request.form.get('category')
        image_url = request.form.get('image_url')
        dietary_info = ','.join(request.form.getlist('dietary_info'))
        available = 'available' in request.form
        
        menu_item = MenuItem(
            name=name,
            description=description,
            price=price,
            category=category,
            image_url=image_url,
            dietary_info=dietary_info,
            available=available
        )
        
        db.session.add(menu_item)
        db.session.commit()
        
        flash('Menu item added successfully')
        return redirect(url_for('admin_menu'))
    
    return render_template('admin/add_menu_item.html')

@app.route('/admin/menu/edit/<int:item_id>', methods=['GET', 'POST'])
@login_required
def admin_edit_menu_item(item_id):
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    menu_item = MenuItem.query.get_or_404(item_id)
    
    if request.method == 'POST':
        # Process form data
        menu_item.name = request.form.get('name')
        menu_item.description = request.form.get('description')
        menu_item.price = float(request.form.get('price'))
        menu_item.category = request.form.get('category')
        menu_item.image_url = request.form.get('image_url')
        menu_item.dietary_info = ','.join(request.form.getlist('dietary_info'))
        menu_item.available = 'available' in request.form
        
        db.session.commit()
        
        flash('Menu item updated successfully')
        return redirect(url_for('admin_menu'))
    
    return render_template('admin/edit_menu_item.html', menu_item=menu_item)

@app.route('/admin/menu/delete/<int:item_id>')
@login_required
def admin_delete_menu_item(item_id):
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    menu_item = MenuItem.query.get_or_404(item_id)
    db.session.delete(menu_item)
    db.session.commit()
    
    flash('Menu item deleted successfully')
    return redirect(url_for('admin_menu'))

@app.route('/admin/orders')
@login_required
def admin_orders():
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    orders = Order.query.order_by(Order.order_date.desc()).all()
    return render_template('admin/orders.html', orders=orders)

@app.route('/admin/order/<int:order_id>')
@login_required
def admin_order_detail(order_id):
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    order = Order.query.get_or_404(order_id)
    return render_template('admin/order_detail.html', order=order)

@app.route('/admin/update_order_status/<int:order_id>', methods=['POST'])
@login_required
def admin_update_order_status(order_id):
    if not current_user.is_admin:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    order = Order.query.get_or_404(order_id)
    status = request.form.get('status')
    
    if status in ['received', 'cooking', 'ready', 'served', 'delivered']:
        order.order_status = status
        db.session.commit()
        return jsonify({'success': True})
    
    return jsonify({'success': False, 'message': 'Invalid status'})

@app.route('/admin/customers')
@login_required
def admin_customers():
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    customers = Customer.query.all()
    return render_template('admin/customers.html', customers=customers)

@app.route('/admin/reports')
@login_required
def admin_reports():
    if not current_user.is_admin:
        return redirect(url_for('index'))
    
    return render_template('admin/reports.html')

@app.route('/api/kitchen_orders')
@kitchen_login_required
def api_kitchen_orders():
    # Get orders that are not completed (served/delivered)
    orders = Order.query.filter(
        Order.order_status.in_(['received', 'cooking', 'ready'])
    ).order_by(Order.order_date.asc()).all()
    
    orders_data = []
    for order in orders:
        order_data = {
            'id': order.id,
            'customer_name': order.customer_name,
            'customer_email': order.customer_email,
            'customer_phone': order.customer_phone,
            'order_type': order.order_type,
            'table_number': order.table_number,
            'delivery_address': order.delivery_address,
            'order_status': order.order_status,
            'order_date': order.order_date.isoformat(),
            'total_amount': order.total_amount,
            'order_items': []
        }
        
        for item in order.order_items:
            order_data['order_items'].append({
                'id': item.id,
                'quantity': item.quantity,
                'price': item.price,
                'menu_item': {
                    'id': item.menu_item.id,
                    'name': item.menu_item.name,
                    'description': item.menu_item.description,
                    'category': item.menu_item.category
                }
            })
        
        orders_data.append(order_data)
    
    return jsonify({'success': True, 'orders': orders_data})

@app.route('/api/update_order_status/<int:order_id>', methods=['POST'])
@kitchen_login_required
def api_update_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    status = request.form.get('status')
    
    if status in ['received', 'cooking', 'ready', 'served', 'delivered']:
        order.order_status = status
        db.session.commit()
        return jsonify({'success': True})
    
    return jsonify({'success': False, 'message': 'Invalid status'})

@app.route('/api/customer_orders', methods=['POST'])
def api_customer_orders():
    data = request.json
    customer_info = data.get('customer_info', '').strip()
    
    if not customer_info:
        return jsonify({'success': False, 'message': 'Please provide email or phone number'})
    
    # Search for orders by email or phone
    orders = Order.query.filter(
        (Order.customer_email == customer_info) | 
        (Order.customer_phone == customer_info)
    ).order_by(Order.order_date.desc()).all()
    
    if not orders:
        return jsonify({'success': False, 'message': 'No orders found for this email/phone number'})
    
    orders_data = []
    for order in orders:
        order_data = {
            'id': order.id,
            'customer_name': order.customer_name,
            'customer_email': order.customer_email,
            'customer_phone': order.customer_phone,
            'order_type': order.order_type,
            'table_number': order.table_number,
            'delivery_address': order.delivery_address,
            'order_status': order.order_status,
            'order_date': order.order_date.isoformat(),
            'total_amount': order.total_amount,
            'order_items': [],
            'payment': None
        }
        
        # Add order items
        for item in order.order_items:
            order_data['order_items'].append({
                'id': item.id,
                'quantity': item.quantity,
                'price': item.price,
                'menu_item': {
                    'id': item.menu_item.id,
                    'name': item.menu_item.name,
                    'description': item.menu_item.description,
                    'category': item.menu_item.category
                }
            })
        
        # Add payment info if available
        if order.payment:
            order_data['payment'] = {
                'payment_method': order.payment.payment_method,
                'payment_status': order.payment.payment_status,
                'transaction_id': order.payment.transaction_id
            }
        
        orders_data.append(order_data)
    
    return jsonify({'success': True, 'orders': orders_data})

@app.route('/api/reports/sales')
@login_required
def api_sales_report():
    if not current_user.is_admin:
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    # Get date range from query parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    # Convert to datetime objects
    if start_date:
        start_date = datetime.strptime(start_date, '%Y-%m-%d')
    else:
        # Default to 30 days ago
        start_date = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        start_date = start_date.replace(day=1)
    
    if end_date:
        end_date = datetime.strptime(end_date, '%Y-%m-%d')
        # Set to end of day
        end_date = end_date.replace(hour=23, minute=59, second=59)
    else:
        # Default to today
        end_date = datetime.utcnow().replace(hour=23, minute=59, second=59)
    
    # Query orders in date range
    orders = Order.query.filter(Order.order_date >= start_date, Order.order_date <= end_date).all()
    
    # Calculate total sales
    total_sales = sum(order.total_amount for order in orders)
    
    # Group by date
    sales_by_date = {}
    for order in orders:
        date_str = order.order_date.strftime('%Y-%m-%d')
        if date_str in sales_by_date:
            sales_by_date[date_str] += order.total_amount
        else:
            sales_by_date[date_str] = order.total_amount
    
    # Group by category
    sales_by_category = {}
    for order in orders:
        for item in order.order_items:
            category = item.menu_item.category
            if category in sales_by_category:
                sales_by_category[category] += item.price * item.quantity
            else:
                sales_by_category[category] = item.price * item.quantity
    
    return jsonify({
        'success': True,
        'total_sales': total_sales,
        'order_count': len(orders),
        'sales_by_date': sales_by_date,
        'sales_by_category': sales_by_category
    })

# Create tables and initialize data on startup
def initialize_app():
    with app.app_context():
        db.create_all()
        
        # Create admin user if not exists
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(username='admin', email='admin@resto.com', is_admin=True)
            admin.set_password('admin123')
            db.session.add(admin)
        
        # Create default kitchen user if not exists
        kitchen_user = KitchenUser.query.filter_by(username='kitchen').first()
        if not kitchen_user:
            kitchen_user = KitchenUser(
                username='kitchen',
                name='Kitchen Staff',
                role='Chef',
                is_active=True
            )
            kitchen_user.set_password('kitchen123')
            db.session.add(kitchen_user)
        
        # Add sample menu items if none exist
        existing_items = MenuItem.query.first()
        if not existing_items:
            menu_items = [
                MenuItem(
                    name='Butter Chicken',
                    description='Tender chicken cooked in a rich, creamy tomato sauce with butter and spices',
                    price=350,
                    category='main',
                    image_url='/static/images/butter_chicken.jpg',
                    dietary_info='non-veg',
                    available=True
                ),
                MenuItem(
                    name='Paneer Tikka',
                    description='Chunks of paneer marinated in spices and grilled in a tandoor',
                    price=280,
                    category='starter',
                    image_url='/static/images/paneer_tikka.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Gulab Jamun',
                    description='Soft, spongy milk-solid balls soaked in rose-flavored sugar syrup',
                    price=120,
                    category='dessert',
                    image_url='/static/images/gulab_jamun.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Masala Chai',
                    description='Traditional Indian spiced tea with milk',
                    price=80,
                    category='drink',
                    image_url='/static/images/masala_chai.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Vegetable Biryani',
                    description='Fragrant basmati rice cooked with mixed vegetables and aromatic spices',
                    price=250,
                    category='main',
                    image_url='/static/images/veg_biryani.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Samosa',
                    description='Crispy pastry filled with spiced potatoes and peas',
                    price=100,
                    category='starter',
                    image_url='/static/images/samosa.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Rasmalai',
                    description='Soft cottage cheese dumplings soaked in sweetened, thickened milk',
                    price=150,
                    category='dessert',
                    image_url='/static/images/rasmalai.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Mango Lassi',
                    description='Refreshing yogurt-based drink with mango pulp and spices',
                    price=120,
                    category='drink',
                    image_url='/static/images/mango_lassi.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Chicken Biryani',
                    description='Aromatic basmati rice cooked with tender chicken pieces and spices',
                    price=320,
                    category='main',
                    image_url='/static/images/chicken_biryani.jpg',
                    dietary_info='non-veg',
                    available=True
                ),
                MenuItem(
                    name='Dal Soup',
                    description='Hearty lentil soup with Indian spices and herbs',
                    price=150,
                    category='starter',
                    image_url='/static/images/dal_soup.jpg',
                    dietary_info='vegetarian,vegan',
                    available=True
                ),
                MenuItem(
                    name='Kulfi',
                    description='Traditional Indian ice cream with pistachios and cardamom',
                    price=130,
                    category='dessert',
                    image_url='/static/images/kulfi.jpg',
                    dietary_info='vegetarian',
                    available=True
                ),
                MenuItem(
                    name='Tandoori Chicken',
                    description='Marinated chicken roasted in a traditional tandoor oven',
                    price=300,
                    category='main',
                    image_url='/static/images/tandoori_chicken.jpg',
                    dietary_info='non-veg',
                    available=True
                ),
                MenuItem(
                    name='Fish Curry',
                    description='Fresh fish cooked in a spicy coconut curry sauce',
                    price=380,
                    category='main',
                    image_url='/static/images/fish_curry.jpg',
                    dietary_info='non-veg',
                    available=True
                ),
                MenuItem(
                    name='Mutton Seekh Kebab',
                    description='Spiced minced lamb grilled on skewers in tandoor',
                    price=420,
                    category='starter',
                    image_url='/static/images/seekh_kebab.jpg',
                    dietary_info='non-veg',
                    available=True
                )
            ]
            db.session.add_all(menu_items)
        
        # Add sample orders if none exist
        existing_orders = Order.query.first()
        if not existing_orders:
            # Create sample orders for testing
            sample_orders = [
                {
                    'customer_name': 'John Doe',
                    'customer_email': 'john@example.com',
                    'customer_phone': '+91-9876543210',
                    'order_type': 'dine-in',
                    'table_number': '5',
                    'order_status': 'cooking',
                    'total_amount': 630,
                    'items': [
                        {'menu_item_id': 1, 'quantity': 1, 'price': 350},  # Butter Chicken
                        {'menu_item_id': 2, 'quantity': 1, 'price': 280}   # Paneer Tikka
                    ]
                },
                {
                    'customer_name': 'Jane Smith',
                    'customer_email': 'jane@example.com',
                    'customer_phone': '+91-9876543211',
                    'order_type': 'delivery',
                    'delivery_address': '123 Main Street, Mumbai',
                    'order_status': 'ready',
                    'total_amount': 470,
                    'items': [
                        {'menu_item_id': 5, 'quantity': 1, 'price': 250},  # Veg Biryani
                        {'menu_item_id': 8, 'quantity': 1, 'price': 120}   # Mango Lassi
                    ]
                },
                {
                    'customer_name': 'Mike Johnson',
                    'customer_email': 'mike@example.com',
                    'customer_phone': '+91-9876543212',
                    'order_type': 'takeaway',
                    'order_status': 'served',
                    'total_amount': 420,
                    'items': [
                        {'menu_item_id': 9, 'quantity': 1, 'price': 320},  # Chicken Biryani
                        {'menu_item_id': 6, 'quantity': 2, 'price': 100}   # Samosa x2
                    ]
                }
            ]
            
            for order_data in sample_orders:
                # Create order
                order = Order(
                    customer_name=order_data['customer_name'],
                    customer_email=order_data['customer_email'],
                    customer_phone=order_data['customer_phone'],
                    order_type=order_data['order_type'],
                    table_number=order_data.get('table_number'),
                    delivery_address=order_data.get('delivery_address'),
                    order_status=order_data['order_status'],
                    total_amount=order_data['total_amount']
                )
                db.session.add(order)
                db.session.flush()  # Get order ID
                
                # Create order items
                for item_data in order_data['items']:
                    order_item = OrderItem(
                        order_id=order.id,
                        menu_item_id=item_data['menu_item_id'],
                        quantity=item_data['quantity'],
                        price=item_data['price']
                    )
                    db.session.add(order_item)
                
                # Create payment record
                payment = Payment(
                    order_id=order.id,
                    payment_method='card',
                    payment_status='completed',
                    transaction_id=f'TXN{order.id}00{order_data["total_amount"]}',
                    amount=order_data['total_amount']
                )
                db.session.add(payment)
        
        db.session.commit()

# Initialize the application
initialize_app()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=True)