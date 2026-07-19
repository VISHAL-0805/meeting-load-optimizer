
import sqlite3
import json
from datetime import datetime, timedelta
import random
import logging
from config import logger

DB_NAME = "meetings.db"

def get_connection():
    try:
        conn = sqlite3.connect(DB_NAME, check_same_thread=False, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as e:
        logger.error(f"Database connection error: {e}")
        raise

def init_db():
    """Initialize the database with required tables"""
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
        CREATE TABLE IF NOT EXISTS meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            participants TEXT NOT NULL,
            agenda TEXT,
            action_items TEXT,
            notes TEXT,
            priority TEXT DEFAULT 'Normal',
            agenda_predicted INTEGER DEFAULT 0,
            transcript TEXT,
            chat TEXT,
            files TEXT
        )
        ''')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_start_date ON meetings(start_date)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_end_date ON meetings(end_date)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_priority ON meetings(priority)')
        conn.commit()
        logging.getLogger("meeting_optimizer").info("Database initialized successfully")
    except Exception as e:
        logging.getLogger("meeting_optimizer").error(f"Error initializing database: {e}")
    finally:
        conn.close()

def safe_json_dumps(obj):
    try:
        return json.dumps(obj)
    except Exception:
        return "[]"

def safe_json_loads(s):
    try:
        if not s:
            return []
        return json.loads(s)
    except Exception:
        return []
    

def fix_null_files():
    """Fix NULL files/participants and return count of fixed records"""
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        
        # Fix NULL files
        cur.execute("UPDATE meetings SET files = '[]' WHERE files IS NULL")
        files_fixed = cur.rowcount
        
        # Fix NULL participants
        cur.execute("UPDATE meetings SET participants = '[]' WHERE participants IS NULL")
        participants_fixed = cur.rowcount
        
        total_fixed = files_fixed + participants_fixed
        conn.commit()
        
        logger.info(f"Fixed {total_fixed} meetings with NULL files/participants")
        return total_fixed  # Changed: Return count instead of True
        
    except Exception as e:
        logger.error(f"Error fixing database: {e}")
        if conn:
            conn.rollback()
        return 0
    finally:
        if conn:
            conn.close()

def add_sample_meetings(n=10):
    participants_pool = ["Alice", "Bob", "Charlie", "Diana", "Eve", "Frank", "Grace", "Hank", "Ivy", "Jack"]
    agendas = [
        "Q3 Project Planning and Roadmap Discussion",
        "Weekly Team Sync and Progress Update",
        "Client Presentation for New Product Features",
        "Technical Deep Dive on Architecture Changes",
        "Budget Planning and Resource Allocation",
        "Hiring Strategy Discussion for Engineering Roles",
        "Marketing Campaign Review and Performance Metrics",
        "Product Design Sprint Planning",
        "Incident Post-Mortem and Prevention Strategies",
        "Stakeholder Update on Key Initiatives",
        "", "Emergency Server Outage Resolution", "CEO Strategy Briefing", "Product Launch Preparation"
    ]
    notes = [
        "Bring latest analytics report to the meeting",
        "Prepare demo of new features",
        "Review customer feedback before the meeting",
        "Need to decide on implementation approach",
        "Budget constraints need to be discussed",
        "Focus on cultural fit in hiring process",
        "Analyze ROI of previous campaigns",
        "Gather user research findings",
        "Document root cause and action items",
        "Highlight key achievements and challenges",
        "Need to define agenda during meeting",
        "Urgent - all hands on deck",
        "Confidential - executive only",
        "Final check before go-live"
    ]
    priorities = ["High", "Medium", "Normal", "Low"]

    try:
        conn = get_connection()
        cursor = conn.cursor()
        start_time = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
        for i in range(n):
            duration = random.choice([30, 45, 60, 90])
            start = start_time + timedelta(days=random.randint(0, 7), minutes=random.randint(0, 8*60))
            end = start + timedelta(minutes=duration)
            participants = random.sample(participants_pool, random.randint(2, 6))
            agenda = random.choice(agendas)
            action_items = [
                f"Follow up with {random.choice(participants_pool)} about {random.choice(['design','implementation','testing'])}",
                f"Prepare {random.choice(['report','presentation','demo'])} for next meeting",
                f"Schedule meeting with {random.choice(['client','stakeholders','team'])}"
            ]
            note = random.choice(notes)
            priority = random.choice(priorities)
            agenda_predicted = 1 if not agenda else 0
            title = f"Meeting {i+1}: {agenda.split()[0] if agenda else 'Discussion'}"
            cursor.execute(
                """INSERT INTO meetings 
                (title, start_date, end_date, participants, agenda, action_items, notes, priority, agenda_predicted) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (title, start.isoformat(), end.isoformat(), safe_json_dumps(participants),
                 agenda, safe_json_dumps(action_items), note, priority, agenda_predicted)
            )
        conn.commit()
        logging.getLogger("meeting_optimizer").info(f"Added {n} sample meetings")
        return True
    except Exception as e:
        logging.getLogger("meeting_optimizer").error(f"Error adding sample meetings: {e}")
        return False
    finally:
        conn.close()
