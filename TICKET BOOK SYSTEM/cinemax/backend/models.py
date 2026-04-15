import sqlite3
from linked_list import CinemaSeating
import auth

DB_FILE = "database.db"
seating_systems = {}

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password_hash TEXT, email TEXT, role TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS shows (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, time TEXT, regular_price INTEGER DEFAULT 10, vip_price INTEGER DEFAULT 20, rows INTEGER DEFAULT 10, seats_per_row INTEGER DEFAULT 7, image_url TEXT, description TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS seats (id INTEGER PRIMARY KEY AUTOINCREMENT, show_id INTEGER, row_number INTEGER, seat_number INTEGER, status TEXT, locked_by INTEGER, locked_until DATETIME)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS bookings (booking_id INTEGER PRIMARY KEY AUTOINCREMENT, show_id INTEGER, row_number INTEGER, seat_number INTEGER, user_id INTEGER, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO users (username, password_hash, email, role) VALUES (?, ?, ?, ?)", ("admin", auth.hash_password("admin123"), "admin@cinemax.com", "admin"))
        cursor.execute("INSERT INTO users (username, password_hash, email, role) VALUES (?, ?, ?, ?)", ("johndoe", auth.hash_password("password123"), "john@doe.com", "user"))
        conn.commit()

    cursor.execute("SELECT COUNT(*) FROM shows")
    if cursor.fetchone()[0] == 0:
        shows = [
            ("Avengers: Endgame", "10:00 AM", 12, 25, 10, 7, "https://m.media-amazon.com/images/M/MV5BMTc5MDE2ODcwNV5BMl5BanBnXkFtZTgwMzI2NzQ2NzM@._V1_FMjpg_UX1000_.jpg", "The epic conclusion to the Infinity Saga. A cinematic masterpiece wrapping up decades of storytelling into an earth shattering final standoff."), 
            ("The Batman", "02:00 PM", 10, 20, 10, 7, "https://m.media-amazon.com/images/M/MV5BMDdmMTBiNTYtMDIzNi00NGVlLWIzMDYtZTk3MTQ3NGQxZGEwXkEyXkFqcGdeQXVyMzMwOTU5MDk@._V1_FMjpg_UX1000_.jpg", "A gritty, dark take on the caped crusader uncovering endless sprawling corruption deep within the flooded trenches of Gotham City."), 
            ("Spider-Man: No Way Home", "08:00 PM", 15, 30, 8, 12, "https://m.media-amazon.com/images/M/MV5BZWMyYzFjYTYtNTRjYi00OGExLWE2YzgtOGRmYjAxZTU3NzBiXkEyXkFqcGdeQXVyMzQ0MzA0NTM@._V1_FMjpg_UX1000_.jpg", "Spider-Man's identity is officially revealed, violently unmasking the entire multiverse requiring unexpected alliances to preserve existence.") 
        ]
        for t, tm, reg, vip, r, s, iu, d in shows:
            cursor.execute("INSERT INTO shows (title, time, regular_price, vip_price, rows, seats_per_row, image_url, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (t, tm, reg, vip, r, s, iu, d))
        conn.commit()
    
    cursor.execute("SELECT * FROM shows")
    all_shows = cursor.fetchall()
    
    for show_row in all_shows:
        seating_systems[show_row['id']] = CinemaSeating(rows=show_row['rows'], seats_per_row=show_row['seats_per_row'])
    
    cursor.execute("SELECT COUNT(*) FROM seats")
    if cursor.fetchone()[0] == 0:
        for show_row in all_shows:
            show_id = show_row['id']
            for row in range(show_row['rows']):
                for seat in range(1, show_row['seats_per_row'] + 1):
                    cursor.execute("INSERT INTO seats (show_id, row_number, seat_number, status) VALUES (?, ?, ?, 'available')", (show_id, row, seat))
        conn.commit()

    cursor.execute("UPDATE seats SET status = 'available', locked_by = NULL, locked_until = NULL WHERE status = 'locked' AND locked_until < datetime('now')")
    conn.commit()

    cursor.execute("SELECT show_id, row_number, seat_number FROM seats WHERE status = 'available'")
    available_seats = cursor.fetchall()
    
    available_by_show_and_row = {}
    for row_data in available_seats:
        sh, r, s = row_data['show_id'], row_data['row_number'], row_data['seat_number']
        if sh not in available_by_show_and_row:
            available_by_show_and_row[sh] = {}
        if r not in available_by_show_and_row[sh]:
            available_by_show_and_row[sh][r] = []
        available_by_show_and_row[sh][r].append(s)
        
    for show_row in all_shows:
        show_id = show_row['id']
        show_seats = available_by_show_and_row.get(show_id, {})
        seating_systems[show_id].init_available_seats(show_seats)
    
    conn.close()
