# Powerstar Staff Portal - Backend Setup

## Project Structure
```
web_project/
├── app.py                 # Main Flask application
├── requirements.txt       # Python dependencies
├── powerstar.db          # SQLite database (auto-created on first run)
├── templates/            # HTML templates
│   ├── login.html
│   ├── index.html
│   ├── edit.html
│   ├── manage_users.html
│   └── reports.html
└── static/               # Static files
    └── style.css
```

## Installation & Setup

### Prerequisites
- Python 3.7 or higher
- pip (Python package manager)

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Run the Application
```bash
python app.py
```

The application will start on `http://localhost:5000`

## Default Credentials
- **Username**: admin
- **Password**: admin123

**Important**: Change the admin password and secret key after first login!

## Features

### Authentication
- User login with username and password
- Session management
- Role-based access control (Admin / Employee)

### Employee Features
- View today's schedule
- Add new shifts
- Edit shift details

### Admin Features
- **User Management**: Add/delete users, reset passwords, manage roles
- **Swap Board**: Post open shifts for employees to claim
- **Shift Mapping**: Explicitly assign employees to particular shifts (Zoho-style mapping)
- **Advanced Scheduling**: Organize shifts by department, location, and track scheduled break times
- **Reports**: View swap statistics and shift summaries

## Database Schema

### Users Table
- `id`: Primary key
- `username`: Unique username
- `password`: Hashed password
- `user_role`: 'admin' or 'employee'
- `department`: Employee's department
- `swaps_accepted`: Count of accepted swaps

### Shifts Table
- `id`: Primary key
- `role`: Shift role (e.g., "Night Shift Cashier")
- `time`: Shift time (e.g., "22:00 - 06:00")
- `department`: The department this shift belongs to
- `location`: Shift location
- `break_minutes`: Duration of break allowed
- `created_by`: Username of creator
- `created_date`: Timestamp of creation

### Swap Requests Table
- `id`: Primary key
- `original_shift_id`: Reference to shift
- `requested_by`: Username requesting swap
- `status`: 'pending' or 'accepted'
- `created_date`: Timestamp of request

## Configuration

Edit `app.py` to change:
- `app.secret_key` - Change to a secure random string
- `DATABASE` - Database file location
- `app.run()` settings - Port, debug mode, etc.

## Troubleshooting

**Issue**: Database already exists error
- Delete `powerstar.db` and restart the app

**Issue**: Address already in use
- Change the port in `app.run(port=5001)` or kill the existing process

**Issue**: Password errors
- Verify you're using the correct credentials
- Use "Reset Password" from admin panel if needed

## Next Steps
1. Change the admin password
2. Add more users from the User Management page
3. Configure CSS styling in `static/style.css`
4. Deploy to a production server when ready
