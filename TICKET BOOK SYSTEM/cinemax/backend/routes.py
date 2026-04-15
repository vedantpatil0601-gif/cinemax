from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel
from typing import List, Optional
import os
from models import get_db_connection, seating_systems
from linked_list import CinemaSeating
import auth
import config
from email_service import send_ticket_email

router = APIRouter()

class AuthRequest(BaseModel):
    username: str
    password: str

class RegisterRequest(BaseModel):
    username: str
    password: str
    email: str

def get_current_user(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = authorization.split(" ")[1]
    payload = auth.decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    return payload

def clear_expired_locks(conn, cursor):
    cursor.execute("SELECT show_id, row_number, seat_number FROM seats WHERE status = 'locked' AND locked_until < datetime('now')")
    expired = cursor.fetchall()
    if expired:
        cursor.execute("UPDATE seats SET status = 'available', locked_by = NULL, locked_until = NULL WHERE status = 'locked' AND locked_until < datetime('now')")
        conn.commit()
        for e in expired:
            if e['show_id'] in seating_systems:
                seating_systems[e['show_id']].cancel_booking(e['row_number'], e['seat_number'])

@router.post("/register")
def register_user(req: RegisterRequest):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO users (username, password_hash, email, role) VALUES (?, ?, ?, 'user')", 
                       (req.username, auth.hash_password(req.password), req.email))
        conn.commit()
        return {"message": "Success"}
    except Exception:
        raise HTTPException(status_code=400, detail="Username taken")
    finally:
        conn.close()

@router.post("/login")
def login_user(req: AuthRequest):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (req.username,))
    user = cursor.fetchone()
    conn.close()
    
    if not user or not auth.verify_password(req.password, user['password_hash']):
        raise HTTPException(status_code=401, detail="Invalid username or password")
        
    token = auth.create_access_token(user['id'], user['role'], user['username'])
    return {"token": token, "username": user['username'], "role": user['role']}

# --- SHOWS & POSTERS ---
class ShowRequest(BaseModel):
    title: str
    time: str
    regular_price: int = 10
    vip_price: int = 20
    rows: int = 10
    seats_per_row: int = 7
    image_url: str = ""
    description: str = ""

@router.get("/shows")
def get_shows():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM shows")
    shows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"shows": shows}

@router.post("/admin/shows")
def add_show(req: ShowRequest, user = Depends(get_current_user)):
    if user['role'] != 'admin': raise HTTPException(status_code=403, detail="Admin required")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO shows (title, time, regular_price, vip_price, rows, seats_per_row, image_url, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", 
                   (req.title, req.time, req.regular_price, req.vip_price, req.rows, req.seats_per_row, req.image_url, req.description))
    show_id = cursor.lastrowid
    for row in range(req.rows):
        for seat in range(1, req.seats_per_row + 1):
            cursor.execute("INSERT INTO seats (show_id, row_number, seat_number, status) VALUES (?, ?, ?, 'available')", (show_id, row, seat))
    conn.commit()
    conn.close()
    
    new_system = CinemaSeating(rows=req.rows, seats_per_row=req.seats_per_row)
    new_system.init_available_seats({r: [s for s in range(1, req.seats_per_row + 1)] for r in range(req.rows)})
    seating_systems[show_id] = new_system
    return {"message": "Show seeded"}

@router.delete("/admin/shows/{show_id}")
def delete_show(show_id: int, user = Depends(get_current_user)):
    if user['role'] != 'admin': raise HTTPException(status_code=403, detail="Admin required")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM shows WHERE id = ?", (show_id,))
    cursor.execute("DELETE FROM seats WHERE show_id = ?", (show_id,))
    cursor.execute("DELETE FROM bookings WHERE show_id = ?", (show_id,))
    conn.commit()
    conn.close()
    if show_id in seating_systems: del seating_systems[show_id]
    return {"message": "Wiped"}

# --- TICKET LOCKS & CHECKOUTS ---
class SeatPos(BaseModel):
    row_number: int
    seat_number: int

class LockRequest(BaseModel):
    show_id: int
    seats: List[SeatPos]

class CancelRequest(BaseModel):
    show_id: int
    row_number: int
    seat_number: int

@router.post("/seats/lock")
def lock_seats(req: LockRequest, user = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    clear_expired_locks(conn, cursor)
    
    system = seating_systems[req.show_id]
    user_id = int(user['sub'])
    for s in req.seats:
        cursor.execute("SELECT status FROM seats WHERE show_id = ? AND row_number = ? AND seat_number = ?", (req.show_id, s.row_number, s.seat_number))
        curr = cursor.fetchone()
        if not curr or curr['status'] != 'available':
            conn.close()
            raise HTTPException(status_code=400, detail="Taken")
            
    for s in req.seats:
        system.book_seat(s.row_number, s.seat_number)
        cursor.execute("UPDATE seats SET status = 'locked', locked_by = ?, locked_until = datetime('now', '+5 minutes') WHERE show_id = ? AND row_number = ? AND seat_number = ?", 
                       (user_id, req.show_id, s.row_number, s.seat_number))
    conn.commit()
    conn.close()
    return {"message": "Locked"}

@router.post("/create-payment-intent")
def create_payment_intent(req: LockRequest, user = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT regular_price, vip_price, rows FROM shows WHERE id = ?", (req.show_id,))
    show = cursor.fetchone()
    conn.close()
    
    total_amount = sum([show['vip_price'] if s.row_number >= (show['rows'] - 2) else show['regular_price'] for s in req.seats])
    if config.STRIPE_SECRET_KEY == "sk_test_replace_me": return {"client_secret": "pi_mock"}
        
    import stripe
    stripe.api_key = config.STRIPE_SECRET_KEY
    intent = stripe.PaymentIntent.create(amount=total_amount * 100, currency="usd")
    return {"client_secret": intent.client_secret}

@router.post("/seats/book")
def finalize_booking(req: LockRequest, user = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    user_id = int(user['sub'])
    booking_ids = []
    
    cursor.execute("SELECT regular_price, vip_price, rows, title, time FROM shows WHERE id = ?", (req.show_id,))
    show_meta = cursor.fetchone()
    total_paid = 0

    for s in req.seats:
        cursor.execute("SELECT status, locked_by FROM seats WHERE show_id = ? AND row_number = ? AND seat_number = ?", (req.show_id, s.row_number, s.seat_number))
        data = cursor.fetchone()
        if not data or data['status'] != 'locked' or data['locked_by'] != user_id:
            conn.close()
            raise HTTPException(status_code=400, detail="Checkout expired")
            
        cursor.execute("UPDATE seats SET status = 'booked', locked_until = NULL WHERE show_id = ? AND row_number = ? AND seat_number = ?", 
                       (req.show_id, s.row_number, s.seat_number))
        cursor.execute("INSERT INTO bookings (show_id, row_number, seat_number, user_id) VALUES (?, ?, ?, ?)", 
                       (req.show_id, s.row_number, s.seat_number, user_id))
        booking_ids.append(cursor.lastrowid)
        total_paid += show_meta['vip_price'] if s.row_number >= (show_meta['rows'] - 2) else show_meta['regular_price']
        
    cursor.execute("SELECT email FROM users WHERE id = ?", (user_id,))
    u_data = cursor.fetchone()
    conn.commit()
    conn.close()
    
    row_letters = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T']
    seat_strs = [f"{row_letters[s.row_number]}{s.seat_number}" for s in req.seats]
    send_ticket_email(u_data['email'], user['username'], show_meta['title'], show_meta['time'], seat_strs, total_paid, booking_ids[0])
    return {"message": "Success"}

@router.post("/seats/unlock")
def unlock_seats(req: LockRequest, user = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    for s in req.seats:
        cursor.execute("SELECT status, locked_by FROM seats WHERE show_id = ? AND row_number = ? AND seat_number = ?", (req.show_id, s.row_number, s.seat_number))
        if cursor.fetchone()['locked_by'] == int(user['sub']):
            cursor.execute("UPDATE seats SET status = 'available', locked_by = NULL, locked_until = NULL WHERE show_id = ? AND row_number = ? AND seat_number = ?", (req.show_id, s.row_number, s.seat_number))
            seating_systems[req.show_id].cancel_booking(s.row_number, s.seat_number)
    conn.commit()
    conn.close()
    return {"message": "Locks cleared"}

@router.get("/seats/layout")
def get_layout(show_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    clear_expired_locks(conn, cursor)
    cursor.execute("SELECT row_number, seat_number, status, locked_by FROM seats WHERE show_id = ? ORDER BY row_number, seat_number", (show_id,))
    seats = cursor.fetchall()
    cursor.execute("SELECT rows, seats_per_row FROM shows WHERE id = ?", (show_id,))
    meta = cursor.fetchone()
    conn.close()
    
    layout = {}
    for s in seats:
        r = s['row_number']
        if r not in layout: layout[r] = []
        layout[r].append({"seat_number": s['seat_number'], "status": s['status'], "locked_by": s['locked_by']})
    return {"layout": layout, "rows": meta['rows'], "seats_per_row": meta['seats_per_row']}

@router.get("/user/bookings")
def get_user_bookings(user = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''SELECT b.booking_id, b.row_number, b.seat_number, b.timestamp, s.title, s.time, s.image_url 
                      FROM bookings b JOIN shows s ON b.show_id = s.id WHERE b.user_id = ? ORDER BY b.timestamp DESC''', (user['sub'],))
    records = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"bookings": records}

@router.get("/admin/analytics")
def get_analytics(user = Depends(get_current_user)):
    if user['role'] != 'admin': raise HTTPException(status_code=403, detail="Admin only")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT b.row_number, s.rows, s.regular_price, s.vip_price, s.title FROM bookings b JOIN shows s ON b.show_id = s.id')
    all_b = cursor.fetchall()
    conn.close()
    
    total_rev = 0
    title_counts = {}
    for b in all_b:
        total_rev += b['vip_price'] if b['row_number'] >= (b['rows'] - 2) else b['regular_price']
        title_counts[b['title']] = title_counts.get(b['title'], 0) + 1
        
    pop = max(title_counts, key=title_counts.get) if title_counts else "N/A"
    return {"total_revenue": total_rev, "tickets_sold": len(all_b), "popular_movie": pop}

@router.post("/admin/cancel")
def admin_cancel_booking(req: CancelRequest, user = Depends(get_current_user)):
    if user['role'] != 'admin': raise HTTPException(status_code=403)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT status FROM seats WHERE show_id = ? AND row_number = ? AND seat_number = ?", (req.show_id, req.row_number, req.seat_number))
    if not cursor.fetchone(): raise HTTPException(status_code=400)
    seating_systems[req.show_id].cancel_booking(req.row_number, req.seat_number)
    cursor.execute("UPDATE seats SET status = 'available', locked_by = NULL, locked_until = NULL WHERE show_id = ? AND row_number = ? AND seat_number = ?", (req.show_id, req.row_number, req.seat_number))
    cursor.execute("DELETE FROM bookings WHERE show_id = ? AND row_number = ? AND seat_number = ?", (req.show_id, req.row_number, req.seat_number))
    conn.commit()
    conn.close()
    return {"message": "Reversed"}

@router.get("/admin/bookings")
def get_all_bookings(user = Depends(get_current_user)):
    if user['role'] != 'admin': raise HTTPException(status_code=403)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''SELECT b.booking_id, b.show_id, b.row_number, b.seat_number, u.username, u.email, b.timestamp, s.title, s.time
                      FROM bookings b JOIN shows s ON b.show_id = s.id JOIN users u ON b.user_id = u.id ORDER BY b.timestamp DESC''')
    records = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"bookings": records}
