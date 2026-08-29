from flask import Flask, render_template, request, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from functools import wraps
from datetime import datetime

app = Flask(__name__, template_folder='templates', static_folder='static')
app.secret_key = 'your-secret-key-change-this'

DATABASE = 'powerstar.db'


# Database initialization
def init_db():
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()

    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        user_role TEXT NOT NULL DEFAULT 'employee',
        swaps_accepted INTEGER DEFAULT 0,
        department TEXT DEFAULT 'General',
        password_changed BOOLEAN DEFAULT 0
    )''')

    # Shifts table
    c.execute('''CREATE TABLE IF NOT EXISTS shifts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT NOT NULL,
        time TEXT NOT NULL,
        department TEXT DEFAULT 'General',
        location TEXT DEFAULT 'Main Office',
        break_minutes INTEGER DEFAULT 30,
        created_by TEXT NOT NULL,
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    # Swap requests table
    c.execute('''CREATE TABLE IF NOT EXISTS swap_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        original_shift_id INTEGER NOT NULL,
        requested_by TEXT NOT NULL,
        swap_shift_id INTEGER,
        status TEXT DEFAULT 'pending',
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(original_shift_id) REFERENCES shifts(id)
    )''')

    # Work schedule table
    c.execute('''CREATE TABLE IF NOT EXISTS work_schedule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        work_date DATE NOT NULL,
        shift_id INTEGER,
        notes TEXT,
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(shift_id) REFERENCES shifts(id),
        UNIQUE(username, work_date)
    )''')

    # Employee check-in table
    c.execute('''CREATE TABLE IF NOT EXISTS employee_checkins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        check_in_date DATE NOT NULL,
        check_in_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(username) REFERENCES users(username),
        UNIQUE(username, check_in_date)
    )''')

    # Check if swap_shift_id column exists, add if not
    try:
        c.execute('SELECT swap_shift_id FROM swap_requests LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE swap_requests ADD COLUMN swap_shift_id INTEGER')

    # Check if new columns exist for shifts and users
    try:
        c.execute('SELECT department FROM shifts LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE shifts ADD COLUMN department TEXT DEFAULT "General"')
        c.execute('ALTER TABLE shifts ADD COLUMN location TEXT DEFAULT "Main Office"')
        c.execute('ALTER TABLE shifts ADD COLUMN break_minutes INTEGER DEFAULT 30')

    try:
        c.execute('SELECT department FROM users LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE users ADD COLUMN department TEXT DEFAULT "General"')

    try:
        c.execute('SELECT password_changed FROM users LIMIT 1')
    except sqlite3.OperationalError:
        c.execute('ALTER TABLE users ADD COLUMN password_changed BOOLEAN DEFAULT 0')

    # Create default users and enforce the exact 4-user set
    default_users = [
        ('admin', 'admin123', 'admin', 'Management'),
        ('ceo', 'ceo123', 'executive', 'Executive'),
        ('human_resource_manager', 'hr123', 'hr', 'Human Resources'),
        ('employees', 'employee123', 'employee', 'General')
    ]

    default_usernames = [username for username, _, _, _ in default_users]
    if default_usernames:
        placeholders = ','.join(['?'] * len(default_usernames))
        c.execute(f'DELETE FROM users WHERE username NOT IN ({placeholders})', default_usernames)

    for username, password, role, department in default_users:
        hashed_password = generate_password_hash(password)
        c.execute('SELECT 1 FROM users WHERE username = ?', (username,))
        if c.fetchone():
            c.execute(
                'UPDATE users SET password = ?, user_role = ?, department = ?, password_changed = 0 WHERE username = ?',
                (hashed_password, role, department, username)
            )
        else:
            c.execute(
                'INSERT INTO users (username, password, user_role, department, password_changed) VALUES (?, ?, ?, ?, 0)',
                (username, hashed_password, role, department)
            )

    conn.commit()
    conn.close()


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT user_role FROM users WHERE username = ?', (session['username'],))
        user = c.fetchone()
        conn.close()

        if not user or user['user_role'] != 'admin':
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function


USER_CAPABILITIES = {
    'admin': {
        'view_dashboard',
        'view_reports',
        'view_schedule_report',
        'manage_users',
        'manage_schedule',
        'manage_all_shifts',
        'manage_own_shifts',
        'accept_swaps',
        'view_calendar',
        'view_attendance'
    },
    'employee': {
        'view_dashboard',
        'manage_own_shifts',
        'accept_swaps',
        'view_calendar',
        'report_checkin'
    },
    'hr': {
        'view_dashboard',
        'view_schedule_report',
        'manage_schedule',
        'manage_all_shifts',
        'view_calendar',
        'view_attendance'
    },
    'executive': {
        'view_dashboard',
        'view_reports'
    }
}


def get_user_role(username):
    """Get the user role from database"""
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT user_role FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()
        return user['user_role'] if user else 'employee'
    except:
        return 'employee'


def get_user_capabilities(username):
    """Get capabilities based on user role, not username"""
    role = get_user_role(username)
    return USER_CAPABILITIES.get(role, {'view_dashboard'})


def user_has_capability(username, capability):
    return capability in get_user_capabilities(username)


def capability_required(*required_capabilities):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'username' not in session:
                return redirect(url_for('login'))
            if not any(user_has_capability(session['username'], capability) for capability in required_capabilities):
                return redirect(url_for('home'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def capability_context(username):
    return {
        'can_view_reports': user_has_capability(username, 'view_reports'),
        'can_view_schedule_report': user_has_capability(username, 'view_schedule_report'),
        'can_manage_users': user_has_capability(username, 'manage_users'),
        'can_manage_schedule': user_has_capability(username, 'manage_schedule'),
        'can_manage_all_shifts': user_has_capability(username, 'manage_all_shifts'),
        'can_manage_own_shifts': user_has_capability(username, 'manage_own_shifts'),
        'can_accept_swaps': user_has_capability(username, 'accept_swaps'),
        'can_view_calendar': user_has_capability(username, 'view_calendar'),
        'can_review_applications': user_has_capability(username, 'manage_schedule'),
        'can_view_attendance': user_has_capability(username, 'view_attendance'),
        'can_report_checkin': user_has_capability(username, 'report_checkin')
    }


@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('home'))
    return redirect(url_for('login'))


def get_users_for_login():
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT username, user_role, department FROM users ORDER BY username")
        users = [dict(row) for row in c.fetchall()]
        conn.close()
        return users
    except Exception:
        return []

@app.route('/login', methods=['GET', 'POST'])
def login():
    users = get_users_for_login()
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['username'] = username
            session['user_role'] = user['user_role']
            
            # Check if user has changed password on first login
            if not user['password_changed']:
                return redirect(url_for('change_password_required'))
            
            return redirect(url_for('home'))
        else:
            return render_template('login.html', error='Invalid username or password', form_mode='login', users=users)

    return render_template('login.html', form_mode='login', users=users)


@app.route('/register', methods=['POST'])
def register():
    users = get_users_for_login()
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    department = request.form.get('department', 'General').strip() or 'General'

    if not username or not password:
        return render_template('login.html', error='Username and password are required', form_mode='register', users=users)

    if len(username) < 3 or len(password) < 6:
        return render_template('login.html', error='Username must be at least 3 characters and password at least 6 characters', form_mode='register', users=users)

    conn = get_db()
    c = conn.cursor()

    try:
        hashed_password = generate_password_hash(password)
        c.execute(
            'INSERT INTO users (username, password, user_role, department, password_changed) VALUES (?, ?, ?, ?, 1)',
            (username, hashed_password, 'employee', department)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return render_template('login.html', error='That username is already taken', form_mode='register', users=users)

    conn.close()
    users = get_users_for_login() # Refresh list after successful registration
    return render_template('login.html', success='Account created. You can now log in.', form_mode='login', users=users)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/change_password_required', methods=['GET', 'POST'])
@login_required
def change_password_required():
    """Force password and username change on first login"""
    if request.method == 'POST':
        new_username = request.form.get('new_username', '').strip()
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        # Validation
        if not new_username or not new_password:
            return render_template('change_password.html', error='Username and password are required')
        
        if len(new_username) < 3:
            return render_template('change_password.html', error='Username must be at least 3 characters')
        
        if len(new_password) < 6:
            return render_template('change_password.html', error='Password must be at least 6 characters')
        
        if new_password != confirm_password:
            return render_template('change_password.html', error='Passwords do not match')
        
        conn = get_db()
        c = conn.cursor()
        
        # Check if new username is already taken
        c.execute('SELECT 1 FROM users WHERE username = ? AND username != ?', (new_username, session['username']))
        if c.fetchone():
            conn.close()
            return render_template('change_password.html', error='That username is already taken')
        
        try:
            # Update user with new username and password
            hashed_password = generate_password_hash(new_password)
            c.execute('''UPDATE users 
                        SET username = ?, password = ?, password_changed = 1 
                        WHERE username = ?''', 
                     (new_username, hashed_password, session['username']))
            conn.commit()
            conn.close()
            
            # Update session with new username
            session['username'] = new_username
            
            return redirect(url_for('home'))
        except sqlite3.IntegrityError:
            conn.close()
            return render_template('change_password.html', error='Error updating credentials. Please try again.')
    
    return render_template('change_password.html')


@app.route('/home')
@login_required
def home():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM shifts WHERE created_by = ? ORDER BY created_date DESC', (session['username'],))
    shifts = c.fetchall()

    # Get shifts from swap board (both admin-posted and user-requested swaps)
    c.execute("SELECT * FROM shifts WHERE created_by = 'SWAP_BOARD' OR created_by LIKE 'SWAP_BOARD_%' ORDER BY created_date DESC")
    swap_board = c.fetchall()

    # Get pending swap requests from other users that can be accepted
    c.execute('''SELECT sr.id as request_id, s.id as shift_id, s.role, s.time, s.department, s.location, s.break_minutes, s.created_by, sr.requested_by, sr.created_date
                 FROM swap_requests sr
                 JOIN shifts s ON s.id = sr.swap_shift_id
                 WHERE sr.status = 'pending' AND sr.requested_by != ?
                 ORDER BY sr.created_date DESC''', (session['username'],))
    pending_swaps = c.fetchall()

    # Get employee applications waiting for HR approval
    c.execute('''SELECT sr.id as request_id, sr.requested_by, sr.original_shift_id, sr.swap_shift_id, sr.status, sr.created_date,
                 s.role, s.time, s.department, s.location, s.break_minutes
                 FROM swap_requests sr
                 JOIN shifts s ON s.id = sr.swap_shift_id
                 WHERE sr.status = 'hr_review'
                 ORDER BY sr.created_date DESC''')
    hr_pending_applications = c.fetchall()

    c.execute('SELECT swaps_accepted FROM users WHERE username = ?', (session['username'],))
    user = c.fetchone()
    has_swapped = user['swaps_accepted'] if user else 0

    conn.close()

    return render_template(
        'index.html',
        shifts=shifts,
        swap_board=swap_board,
        has_swapped=has_swapped,
        pending_swaps=pending_swaps,
        hr_pending_applications=hr_pending_applications,
        **capability_context(session['username'])
    )


@app.route('/add', methods=['POST'])
@login_required
def add():
    role = request.form.get('role')
    time = request.form.get('time')
    department = request.form.get('department', 'General')
    location = request.form.get('location', 'Main Office')
    break_minutes = request.form.get('break_minutes', 30)

    if not role or not time:
        return redirect(url_for('home'))

    if not (user_has_capability(session['username'], 'manage_own_shifts') or user_has_capability(session['username'], 'manage_all_shifts')):
        return redirect(url_for('home'))

    conn = get_db()
    c = conn.cursor()
    c.execute('INSERT INTO shifts (role, time, department, location, break_minutes, created_by) VALUES (?, ?, ?, ?, ?, ?)',
              (role, time, department, location, break_minutes, session['username']))
    conn.commit()
    conn.close()

    return redirect(url_for('home'))


@app.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit(id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM shifts WHERE id = ?', (id,))
    shift = c.fetchone()

    if not shift:
        conn.close()
        return redirect(url_for('home'))

    can_manage_all = user_has_capability(session['username'], 'manage_all_shifts')
    can_manage_own = user_has_capability(session['username'], 'manage_own_shifts')
    if not can_manage_all and not (can_manage_own and shift['created_by'] == session['username']):
        conn.close()
        return redirect(url_for('home'))

    if request.method == 'POST':
        role = request.form.get('role')
        time = request.form.get('time')
        department = request.form.get('department', 'General')
        location = request.form.get('location', 'Main Office')
        break_minutes = request.form.get('break_minutes', 30)

        c.execute('UPDATE shifts SET role = ?, time = ?, department = ?, location = ?, break_minutes = ? WHERE id = ?',
                  (role, time, department, location, break_minutes, id))
        conn.commit()
        conn.close()
        return redirect(url_for('home'))

    conn.close()
    return render_template('edit.html', shift=shift)


@app.route('/delete_shift/<int:id>', methods=['POST'])
@login_required
def delete_shift(id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT created_by FROM shifts WHERE id = ?', (id,))
    shift = c.fetchone()
    if shift:
        can_manage_all = user_has_capability(session['username'], 'manage_all_shifts')
        can_manage_own = user_has_capability(session['username'], 'manage_own_shifts')
        if can_manage_all or (can_manage_own and shift['created_by'] == session['username']):
            c.execute('DELETE FROM shifts WHERE id = ?', (id,))
            conn.commit()
    conn.close()
    return redirect(url_for('home'))


@app.route('/request_swap/<int:id>', methods=['POST'])
@admin_required
def request_swap(id):
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM shifts WHERE id = ?', (id,))
    shift = c.fetchone()
    if shift and shift['created_by'] == session['username']:
        # Add the shift to the swap board for others to accept
        c.execute('INSERT INTO shifts (role, time, department, location, break_minutes, created_by) VALUES (?, ?, ?, ?, ?, ?)',
                  (shift['role'], shift['time'], shift['department'], shift['location'], shift['break_minutes'], 'SWAP_BOARD_' + session['username']))
        new_shift_id = c.lastrowid
        # Create swap request record
        c.execute('INSERT INTO swap_requests (original_shift_id, requested_by, swap_shift_id, status) VALUES (?, ?, ?, ?)',
                  (id, session['username'], new_shift_id, 'pending'))
        conn.commit()
    conn.close()
    return redirect(url_for('home'))


@app.route('/cancel_swap/<int:id>', methods=['POST'])
@admin_required
def cancel_swap(id):
    conn = get_db()
    c = conn.cursor()
    c.execute('DELETE FROM shifts WHERE id = ? AND created_by = ?', (id, 'SWAP_BOARD'))
    conn.commit()
    conn.close()
    return redirect(url_for('home'))


@app.route('/accept_swap/<int:id>', methods=['POST'])
@capability_required('accept_swaps')
def accept_swap(id):
    conn = get_db()
    c = conn.cursor()

    c.execute('SELECT user_role FROM users WHERE username = ?', (session['username'],))
    user = c.fetchone()
    role = user['user_role'] if user else 'employee'

    c.execute('SELECT * FROM shifts WHERE id = ?', (id,))
    shift = c.fetchone()

    if not shift:
        conn.close()
        return redirect(url_for('home'))

    if role == 'employee':
        c.execute('''SELECT 1 FROM swap_requests
                     WHERE swap_shift_id = ? AND requested_by = ? AND status IN ('hr_review', 'accepted')''',
                  (id, session['username']))
        existing_request = c.fetchone()

        if not existing_request:
            original_shift_id = id
            if shift['created_by'].startswith('SWAP_BOARD_'):
                c.execute('''SELECT original_shift_id FROM swap_requests
                             WHERE swap_shift_id = ? ORDER BY created_date DESC LIMIT 1''', (id,))
                swap_req = c.fetchone()
                if swap_req:
                    original_shift_id = swap_req['original_shift_id']

            c.execute('''INSERT INTO swap_requests (original_shift_id, requested_by, swap_shift_id, status)
                         VALUES (?, ?, ?, ?)''',
                      (original_shift_id, session['username'], id, 'hr_review'))
            conn.commit()
    else:
        if shift['created_by'].startswith('SWAP_BOARD_'):
            c.execute('''SELECT original_shift_id FROM swap_requests
                         WHERE swap_shift_id = ? AND status IN ('pending', 'hr_review') ORDER BY created_date DESC LIMIT 1''', (id,))
            swap_req = c.fetchone()
            if swap_req:
                c.execute('UPDATE shifts SET created_by = ? WHERE id = ?',
                          (session['username'], swap_req['original_shift_id']))
                c.execute('UPDATE swap_requests SET status = ? WHERE swap_shift_id = ?',
                          ('accepted', id))
                c.execute('UPDATE shifts SET created_by = ? WHERE id = ?',
                          (session['username'], id))
        else:
            c.execute('UPDATE shifts SET created_by = ? WHERE id = ?', (session['username'], id))

        c.execute('UPDATE users SET swaps_accepted = swaps_accepted + 1 WHERE username = ?',
                 (session['username'],))
        conn.commit()

    conn.close()
    return redirect(url_for('home'))


@app.route('/hr/approve_swap/<int:request_id>', methods=['POST'])
@capability_required('manage_schedule')
def hr_approve_swap(request_id):
    conn = get_db()
    c = conn.cursor()

    c.execute('''SELECT sr.id, sr.original_shift_id, sr.requested_by, sr.swap_shift_id, sr.status,
                        s.created_by
                 FROM swap_requests sr
                 JOIN shifts s ON s.id = sr.swap_shift_id
                 WHERE sr.id = ?''', (request_id,))
    application = c.fetchone()

    if not application or application['status'] != 'hr_review':
        conn.close()
        return redirect(url_for('home'))

    applicant = application['requested_by']
    swap_shift_id = application['swap_shift_id']
    original_shift_id = application['original_shift_id']

    if application['created_by'].startswith('SWAP_BOARD_'):
        c.execute('UPDATE shifts SET created_by = ? WHERE id IN (?, ?)',
                  (applicant, original_shift_id, swap_shift_id))
    else:
        c.execute('UPDATE shifts SET created_by = ? WHERE id = ?',
                  (applicant, swap_shift_id))

    c.execute('UPDATE swap_requests SET status = ? WHERE id = ?',
              ('accepted', request_id))
    c.execute('UPDATE users SET swaps_accepted = swaps_accepted + 1 WHERE username = ?',
              (applicant,))
    conn.commit()
    conn.close()

    return redirect(url_for('home'))


@app.route('/add_open_shift', methods=['POST'])
@capability_required('manage_schedule')
def add_open_shift():
    role = request.form.get('role')
    time = request.form.get('time')
    department = request.form.get('department', 'General')
    location = request.form.get('location', 'Main Office')
    break_minutes = request.form.get('break_minutes', 30)

    if not role or not time:
        return redirect(url_for('home'))

    conn = get_db()
    c = conn.cursor()
    c.execute('INSERT INTO shifts (role, time, department, location, break_minutes, created_by) VALUES (?, ?, ?, ?, ?, ?)',
              (role, time, department, location, break_minutes, 'SWAP_BOARD'))
    conn.commit()
    conn.close()

    return redirect(url_for('home'))


@app.route('/manage_users', methods=['GET', 'POST'])
@capability_required('manage_users')
def manage_users():
    conn = get_db()
    c = conn.cursor()

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'add_user':
            username = request.form.get('username')
            password = request.form.get('password')
            role = request.form.get('role', 'employee')
            department = request.form.get('department', 'General')

            try:
                hashed_password = generate_password_hash(password)
                c.execute('INSERT INTO users (username, password, user_role, department) VALUES (?, ?, ?, ?)',
                          (username, hashed_password, role, department))
                conn.commit()
            except sqlite3.IntegrityError:
                pass  # User already exists

        elif action == 'update_password':
            user_id = request.form.get('user_id')
            new_password = request.form.get('new_password')

            hashed_password = generate_password_hash(new_password)
            c.execute('UPDATE users SET password = ? WHERE id = ?',
                      (hashed_password, user_id))
            conn.commit()

        elif action == 'reset_swaps':
            user_id = request.form.get('user_id')
            c.execute('UPDATE users SET swaps_accepted = 0 WHERE id = ?', (user_id,))
            conn.commit()

    c.execute('SELECT * FROM users')
    users = c.fetchall()
    conn.close()

    return render_template('manage_users.html', users=users)


@app.route('/delete_user/<int:user_id>', methods=['POST'])
@capability_required('manage_users')
def delete_user(user_id):
    # Prevent deletion of current admin
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT username FROM users WHERE id = ?', (user_id,))
    user = c.fetchone()

    if user and user['username'] != session['username']:
        c.execute('DELETE FROM users WHERE id = ?', (user_id,))
        conn.commit()

    conn.close()
    return redirect(url_for('manage_users'))


@app.route('/calendar')
@capability_required('view_calendar')
def calendar():
    from datetime import datetime, timedelta
    import calendar as cal

    conn = get_db()
    c = conn.cursor()

    # Get current month and year from request
    month = request.args.get('month', datetime.now().month, type=int)
    year = request.args.get('year', datetime.now().year, type=int)

    # Get all work schedule entries for current user for the month
    c.execute('''SELECT * FROM work_schedule
                 WHERE username = ? AND strftime('%Y', work_date) = ? AND strftime('%m', work_date) = ?
                 ORDER BY work_date''',
              (session['username'], str(year).zfill(4), str(month).zfill(2)))
    schedule_entries = [dict(row) for row in c.fetchall()]

    # Get user's shifts for dropdown
    c.execute('SELECT * FROM shifts WHERE created_by = ? ORDER BY created_date DESC',
              (session['username'],))
    user_shifts = [dict(row) for row in c.fetchall()]

    conn.close()

    # Create a set of work dates for easy checking
    work_dates = {entry['work_date']: entry for entry in schedule_entries}

    # Generate calendar structure
    cal_obj = cal.monthcalendar(year, month)

    # Get first day of month and days in month
    first_day = cal.monthrange(year, month)[0]
    days_in_month = cal.monthrange(year, month)[1]

    # Get previous month days for padding
    if month == 1:
        prev_days_in_month = cal.monthrange(year - 1, 12)[1]
    else:
        prev_days_in_month = cal.monthrange(year, month - 1)[1]

    return render_template('calendar.html',
                         month=month,
                         year=year,
                         calendar=cal_obj,
                         first_day=first_day,
                         days_in_month=days_in_month,
                         prev_days_in_month=prev_days_in_month,
                         schedule_entries=schedule_entries,
                         work_dates=work_dates,
                         user_shifts=user_shifts,
                         now=datetime.now().strftime('%Y-%m-%d'))


@app.route('/add_work_day', methods=['POST'])
@capability_required('view_calendar')
def add_work_day():
    from datetime import datetime

    work_date = request.form.get('work_date')
    shift_id = request.form.get('shift_id')
    notes = request.form.get('notes', '')

    if not work_date:
        return redirect(url_for('calendar'))

    conn = get_db()
    c = conn.cursor()

    try:
        c.execute('''INSERT INTO work_schedule (username, work_date, shift_id, notes)
                     VALUES (?, ?, ?, ?)''',
                  (session['username'], work_date, shift_id if shift_id else None, notes))
        conn.commit()
    except sqlite3.IntegrityError:
        # Date already exists for this user, update instead
        c.execute('''UPDATE work_schedule SET shift_id = ?, notes = ?
                     WHERE username = ? AND work_date = ?''',
                  (shift_id if shift_id else None, notes, session['username'], work_date))
        conn.commit()

    conn.close()
    return redirect(url_for('calendar', month=int(work_date[5:7]), year=int(work_date[0:4])))


@app.route('/remove_work_day/<work_date>', methods=['POST'])
@capability_required('view_calendar')
def remove_work_day(work_date):
    conn = get_db()
    c = conn.cursor()

    c.execute('DELETE FROM work_schedule WHERE username = ? AND work_date = ?',
              (session['username'], work_date))
    conn.commit()
    conn.close()

    return redirect(url_for('calendar', month=int(work_date[5:7]), year=int(work_date[0:4])))


@app.route('/admin/assign_shift', methods=['POST'])
@capability_required('manage_schedule')
def admin_assign_shift():
    """Zoho-style shift mapping: allows admin to map employees to specific shifts."""
    username = request.form.get('username')
    work_date = request.form.get('work_date')
    shift_id = request.form.get('shift_id')
    notes = request.form.get('notes', 'Assigned via Shift Mapping')

    if not username or not work_date or not shift_id:
        return redirect(url_for('schedule_report'))

    conn = get_db()
    c = conn.cursor()
    try:
        c.execute('''INSERT INTO work_schedule (username, work_date, shift_id, notes)
                     VALUES (?, ?, ?, ?)''', (username, work_date, shift_id, notes))
        conn.commit()
    except sqlite3.IntegrityError:
        c.execute('''UPDATE work_schedule SET shift_id = ?, notes = ?
                     WHERE username = ? AND work_date = ?''',
                  (shift_id, notes, username, work_date))
        conn.commit()
    conn.close()

    return redirect(url_for('schedule_report'))


@app.route('/admin/auto_schedule', methods=['POST'])
@capability_required('manage_schedule')
def auto_schedule():
    from datetime import datetime, timedelta

    start_date_str = request.form.get('start_date')
    end_date_str = request.form.get('end_date')
    shift_id = request.form.get('shift_id')
    department = request.form.get('department', 'General')
    exclude_weekends = request.form.get('exclude_weekends') == 'on'

    if not all([start_date_str, end_date_str, shift_id]):
        return redirect(url_for('schedule_report'))

    start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
    end_date = datetime.strptime(end_date_str, '%Y-%m-%d')

    conn = get_db()
    c = conn.cursor()

    # Get all employees in the department
    c.execute("SELECT username FROM users WHERE user_role = 'employee' AND department = ? ORDER BY username", (department,))
    employees = [row['username'] for row in c.fetchall()]

    if employees:
        current_date = start_date
        employee_idx = 0

        while current_date <= end_date:
            if exclude_weekends and current_date.weekday() >= 5:
                current_date += timedelta(days=1)
                continue

            work_date_str = current_date.strftime('%Y-%m-%d')
            username = employees[employee_idx]
            notes = 'Auto-assigned via Rotation Scheduler'

            try:
                c.execute('''INSERT INTO work_schedule (username, work_date, shift_id, notes)
                             VALUES (?, ?, ?, ?)''', (username, work_date_str, shift_id, notes))
            except sqlite3.IntegrityError:
                c.execute('''UPDATE work_schedule SET shift_id = ?, notes = ?
                             WHERE username = ? AND work_date = ?''',
                          (shift_id, notes, username, work_date_str))

            employee_idx = (employee_idx + 1) % len(employees)
            current_date += timedelta(days=1)

        conn.commit()
    conn.close()

    return redirect(url_for('schedule_report'))


@app.route('/schedule_report')
@capability_required('view_schedule_report')
def schedule_report():
    from datetime import datetime, timedelta

    conn = get_db()
    c = conn.cursor()

    # Get date range filters
    start_date = request.args.get('start_date', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))

    # Get all work schedule entries for the date range
    c.execute('''SELECT ws.id, ws.username, ws.work_date, ws.notes, ws.created_date,
                 COALESCE(s.role, 'Not specified') as shift_role, COALESCE(s.time, '') as shift_time
                 FROM work_schedule ws
                 LEFT JOIN shifts s ON ws.shift_id = s.id
                 WHERE ws.work_date BETWEEN ? AND ?
                 ORDER BY ws.work_date DESC, ws.username''',
              (start_date, end_date))
    schedule_data = [dict(row) for row in c.fetchall()]

    # Get user work days count
    c.execute('''SELECT ws.username, COUNT(*) as total_work_days,
                 COUNT(CASE WHEN ws.work_date >= ? THEN 1 END) as this_month_days
                 FROM work_schedule ws
                 WHERE ws.work_date BETWEEN ? AND ?
                 GROUP BY ws.username
                 ORDER BY total_work_days DESC''',
              (start_date[:7] + '-01', start_date, end_date))
    user_work_stats = [dict(row) for row in c.fetchall()]

    # Get all available shifts for the auto scheduler
    c.execute('SELECT id, role, time, department FROM shifts ORDER BY department, role')
    available_shifts = [dict(row) for row in c.fetchall()]

    conn.close()

    return render_template('schedule_report.html',
                         schedule_data=schedule_data,
                         user_work_stats=user_work_stats,
                         available_shifts=available_shifts,
                         start_date=start_date,
                         end_date=end_date)


@app.route('/reports')
@capability_required('view_reports')
def reports():
    from datetime import datetime, timedelta

    conn = get_db()
    c = conn.cursor()

    # Get date range filters
    start_date = request.args.get('start_date', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))

    # Get comprehensive swap statistics for all users (including inactive)
    c.execute('''SELECT users.id, users.username, users.swaps_accepted,
                 COUNT(CASE WHEN swap_requests.status = 'pending' THEN 1 END) as pending_swaps,
                 COUNT(CASE WHEN swap_requests.status = 'accepted' THEN 1 END) as accepted_swaps
                 FROM users LEFT JOIN swap_requests ON users.username = swap_requests.requested_by
                 GROUP BY users.id
                 ORDER BY users.swaps_accepted DESC''')
    swap_data = [dict(row) for row in c.fetchall()]

    # Get swap history with dates
    c.execute('''SELECT sr.id, sr.requested_by, s.role, s.time, sr.status, sr.created_date,
                 (SELECT created_by FROM shifts WHERE id = sr.original_shift_id) as original_creator
                 FROM swap_requests sr
                 JOIN shifts s ON s.id = sr.swap_shift_id
                 WHERE DATE(sr.created_date) BETWEEN ? AND ?
                 ORDER BY sr.created_date DESC''', (start_date, end_date))
    swap_history = [dict(row) for row in c.fetchall()]

    # Get role-wise breakdown
    c.execute('''SELECT role, COUNT(*) as total_shifts,
                 SUM(CASE WHEN created_by = 'SWAP_BOARD' THEN 1 ELSE 0 END) as admin_posted,
                 SUM(CASE WHEN created_by LIKE 'SWAP_BOARD_%' THEN 1 ELSE 0 END) as employee_swaps,
                 SUM(CASE WHEN created_by NOT LIKE 'SWAP_BOARD%' THEN 1 ELSE 0 END) as regular_shifts
                 FROM shifts
                 GROUP BY role
                 ORDER BY total_shifts DESC''')
    role_breakdown = [dict(row) for row in c.fetchall()]

    # Get admin vs employee breakdown
    c.execute('''SELECT
                 SUM(CASE WHEN created_by = 'SWAP_BOARD' THEN 1 ELSE 0 END) as admin_posted_count,
                 SUM(CASE WHEN created_by LIKE 'SWAP_BOARD_%' THEN 1 ELSE 0 END) as employee_swap_count,
                 SUM(CASE WHEN created_by NOT LIKE 'SWAP_BOARD%' AND created_by != 'SWAP_BOARD' THEN 1 ELSE 0 END) as regular_shift_count
                 FROM shifts''')
    shift_breakdown = dict(c.fetchone())

    # Calculate swap acceptance rate
    c.execute('''SELECT
                 COUNT(CASE WHEN status = 'accepted' THEN 1 END) as accepted_count,
                 COUNT(*) as total_requests
                 FROM swap_requests''')
    acceptance_stats = dict(c.fetchone())

    acceptance_rate = 0
    if acceptance_stats and acceptance_stats['total_requests'] > 0:
        acceptance_rate = round((acceptance_stats['accepted_count'] / acceptance_stats['total_requests']) * 100, 2)

    # Get shift availability status
    c.execute('''SELECT role, COUNT(*) as open_shifts
                 FROM shifts
                 WHERE created_by = 'SWAP_BOARD'
                 GROUP BY role
                 ORDER BY open_shifts DESC''')
    open_shifts = [dict(row) for row in c.fetchall()]

    # Get peak times (by day of week)
    c.execute('''SELECT strftime('%w', created_date) as day_num, strftime('%A', created_date) as day_name,
                 COUNT(*) as swap_count
                 FROM swap_requests
                 WHERE DATE(created_date) BETWEEN ? AND ?
                 GROUP BY day_num, day_name
                 ORDER BY CAST(day_num AS INTEGER)''', (start_date, end_date))
    peak_times = [dict(row) for row in c.fetchall()]

    # Get active vs inactive users
    c.execute('''SELECT users.username,
                 CASE WHEN COUNT(swap_requests.id) > 0 THEN 'Active' ELSE 'Inactive' END as status,
                 COUNT(swap_requests.id) as swap_attempts,
                 users.swaps_accepted
                 FROM users LEFT JOIN swap_requests ON users.username = swap_requests.requested_by
                 WHERE users.user_role = 'employee'
                 GROUP BY users.id
                 ORDER BY swap_attempts DESC''')
    user_activity = [dict(row) for row in c.fetchall()]

    conn.close()

    return render_template('reports.html',
                         swap_data=swap_data,
                         swap_history=swap_history,
                         role_breakdown=role_breakdown,
                         shift_breakdown=shift_breakdown,
                         acceptance_rate=acceptance_rate,
                         acceptance_stats=acceptance_stats,
                         open_shifts=open_shifts,
                         peak_times=peak_times,
                         user_activity=user_activity,
                         start_date=start_date,
                         end_date=end_date)


@app.before_request
def before_request():
    if 'username' in session:
        # Update user_role in session from database
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT user_role FROM users WHERE username = ?', (session['username'],))
        user = c.fetchone()
        conn.close()
        if user:
            session['user_role'] = user['user_role']


@app.route('/checkin', methods=['POST'])
@login_required
def checkin():
    """Employee check-in endpoint"""
    from datetime import datetime, date
    
    username = session['username']
    today = date.today().isoformat()
    
    conn = get_db()
    c = conn.cursor()
    
    try:
        c.execute('''INSERT INTO employee_checkins (username, check_in_date, check_in_time)
                     VALUES (?, ?, ?)''', (username, today, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        return {'status': 'success', 'message': 'Check-in recorded successfully'}
    except sqlite3.IntegrityError:
        conn.close()
        return {'status': 'error', 'message': 'You have already checked in today'}, 400
    except Exception as e:
        conn.close()
        return {'status': 'error', 'message': str(e)}, 500


@app.route('/attendance', methods=['GET'])
@capability_required('view_attendance')
def attendance_report():
    """View attendance report for HR and Admin"""
    from datetime import datetime, timedelta, date
    
    report_type = request.args.get('type', 'daily')  # daily, weekly, monthly
    selected_date = request.args.get('date', date.today().isoformat())
    
    conn = get_db()
    c = conn.cursor()
    
    if report_type == 'daily':
        # Show daily attendance for selected date
        c.execute('''SELECT DISTINCT ec.username, ec.check_in_date, ec.check_in_time, u.department
                     FROM employee_checkins ec
                     JOIN users u ON ec.username = u.username
                     WHERE ec.check_in_date = ?
                     ORDER BY ec.check_in_time''', (selected_date,))
        checkins = [dict(row) for row in c.fetchall()]
        report_title = f"Daily Attendance Report - {selected_date}"
        
    elif report_type == 'weekly':
        # Show weekly attendance (7 days from selected date)
        start_date = datetime.strptime(selected_date, '%Y-%m-%d')
        end_date = start_date + timedelta(days=6)
        c.execute('''SELECT ec.username, ec.check_in_date, ec.check_in_time, u.department
                     FROM employee_checkins ec
                     JOIN users u ON ec.username = u.username
                     WHERE ec.check_in_date BETWEEN ? AND ?
                     ORDER BY ec.check_in_date, ec.username''', 
                  (start_date.isoformat(), end_date.isoformat()))
        checkins = [dict(row) for row in c.fetchall()]
        report_title = f"Weekly Attendance Report - {start_date.strftime('%b %d')} to {end_date.strftime('%b %d, %Y')}"
        
    elif report_type == 'monthly':
        # Show monthly attendance
        start_date = datetime.strptime(selected_date, '%Y-%m-%d').replace(day=1)
        if start_date.month == 12:
            end_date = start_date.replace(year=start_date.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = start_date.replace(month=start_date.month + 1, day=1) - timedelta(days=1)
        
        c.execute('''SELECT ec.username, ec.check_in_date, ec.check_in_time, u.department
                     FROM employee_checkins ec
                     JOIN users u ON ec.username = u.username
                     WHERE ec.check_in_date BETWEEN ? AND ?
                     ORDER BY ec.check_in_date, ec.username''', 
                  (start_date.isoformat(), end_date.isoformat()))
        checkins = [dict(row) for row in c.fetchall()]
        report_title = f"Monthly Attendance Report - {start_date.strftime('%B %Y')}"
    
    conn.close()
    
    return render_template('attendance.html', 
                          checkins=checkins, 
                          report_type=report_type,
                          selected_date=selected_date,
                          report_title=report_title,
                          **capability_context(session['username']))


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
