
import os
import json
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime, timedelta
from database import get_connection
from config import logger
from file_parser import extract_text_from_file
import streamlit as st

class MeetingService:
    def __init__(self, llm_service):
        self.llm_service = llm_service

    def get_all_meetings(self):
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM meetings ORDER BY start_date ASC")
            rows = cursor.fetchall()
            return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Error fetching meetings: {e}")
            return []
        finally:
            conn.close()

    def get_meetings_count(self):
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM meetings")
            c = cursor.fetchone()[0]
            return c
        except Exception as e:
            logger.error(f"Error counting meetings: {e}")
            return 0
        finally:
            conn.close()

    def get_meetings(self, participant_filter=None, date_range=None):
        try:
            conn = get_connection()
            cursor = conn.cursor()
            query = "SELECT * FROM meetings WHERE 1=1"
            params = []
            if date_range and len(date_range) == 2:
                query += " AND start_date >= ? AND start_date <= ?"
                params.extend([date_range[0].isoformat(), date_range[1].isoformat()])
            cursor.execute(query, params)
            rows = [dict(r) for r in cursor.fetchall()]
            # filter participants in memory (participants stored as JSON)
            if participant_filter:
                def has_any(p_json):
                    try:
                        parts = json.loads(p_json) if isinstance(p_json, str) else p_json
                    except Exception:
                        parts = []
                    return any(p in parts for p in participant_filter)
                rows = [r for r in rows if has_any(r.get("participants", "[]"))]
            return rows
        except Exception as e:
            logger.error(f"Error getting meetings: {e}")
            return []
        finally:
            conn.close()

    def generate_insights_for_meeting(self, meeting: dict) -> dict:
        try:
            # normalize participants/files fields to Python lists
            if isinstance(meeting.get("participants"), str):
                try:
                    meeting["participants"] = json.loads(meeting["participants"])
                except Exception:
                    meeting["participants"] = []
            if isinstance(meeting.get("files"), str):
                try:
                    meeting["files"] = json.loads(meeting["files"])
                except Exception:
                    meeting["files"] = []

            meeting.setdefault("title_predicted", False)
            meeting.setdefault("agenda_predicted", False)

            # build combined_text from transcript/chat/files
            combined_text = ""
            if meeting.get("transcript"):
                combined_text += f"\nTRANSCRIPT:\n{meeting['transcript']}"
            if meeting.get("chat"):
                combined_text += f"\nCHAT:\n{meeting['chat']}"
            for f in meeting.get("files", []):
                if os.path.exists(f):
                    combined_text += f"\nFILE {os.path.basename(f)}:\n{extract_text_from_file(f)}"

            # predict metadata in-memory (doesn't persist)
            meeting = self.llm_service.predict_meeting_metadata(meeting)

            # get insights
            insights = self.llm_service.extract_meeting_insights(combined_text, meeting.get("participants", []))
            # ensure consistent defaults
            meeting.setdefault("action_items", insights.get("action_items", []))
            meeting.setdefault("decisions", insights.get("decisions", []))
            meeting["alignment"] = insights.get("alignment", "")
            meeting["insights"] = insights.get("agenda", "")

            return meeting
        except Exception as e:
            logger.error(f"Error generating insights: {e}")
            return meeting

    def detect_conflicts(self, meetings):
        conflicts = []
        if not meetings:
            return conflicts
        meetings_with_dt = []
        for meeting in meetings:
            try:
                start_dt = self._parse_date(meeting["start_date"])
                end_dt = self._parse_date(meeting["end_date"])
                meetings_with_dt.append({
                    **meeting,
                    "start_dt": start_dt,
                    "end_dt": end_dt
                })
            except Exception as e:
                logger.error(f"Error processing meeting dates: {e}")
                continue
         # Sort by start time
        meetings_sorted = sorted(meetings_with_dt, key=lambda x: x["start_dt"])
        
        # Check for overlaps
        for i in range(len(meetings_sorted)):
            for j in range(i + 1, len(meetings_sorted)):
                m1 = meetings_sorted[i]
                m2 = meetings_sorted[j]
                
                # If m1 ends before m2 starts, no conflict
                if m1["end_dt"] <= m2["start_dt"]:
                    continue
                    
                # If we get here, there's an overlap
                conflicts.append((m1["title"], m2["title"]))
        return conflicts
    def resolve_conflicts(self, conflicts):
        resolved = []
        for (t1, t2) in conflicts:
            # find full meeting objects
            allm = self.get_all_meetings()
            m1 = next((m for m in allm if m.get("title")==t1), None)
            m2 = next((m for m in allm if m.get("title")==t2), None)
            if not m1 or not m2:
                resolved.append((t1, "Could not resolve - missing meeting info"))
                continue
            try:
                winner, reason = self.llm_service.resolve_conflict(m1, m2)
                resolved.append((winner, reason))
            except Exception:
                resolved.append((t1, f"Fallback: prioritized {t1}"))
        return resolved

    def analyze_meeting(self, meeting):
        try:
            # wrap generate_insights_for_meeting for convenience
            return self.generate_insights_for_meeting(meeting)
        except Exception as e:
            logger.error(f"Error analyzing meeting: {e}")
            return {"error": str(e)}
    def _parse_date(self, date_str):
        """Safely parse date string to datetime object"""
        if isinstance(date_str, datetime):
            return date_str
        try:
            return datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        except (ValueError, AttributeError) as e:
            logger.error(f"Error parsing date {date_str}: {e}")
            return datetime.now()
        
    def plot_participant_heatmap(self, meetings):
        participants = []
        for m in meetings:
            try:
                parts = json.loads(m.get("participants", "[]")) if isinstance(m.get("participants"), str) else m.get("participants", [])
                participants += parts
            except Exception:
                continue
        if not participants:
            return None
        df = pd.DataFrame({"participant": participants})
        heat = df["participant"].value_counts().to_frame().reset_index()
        heat.columns = ["participant", "count"]
        plt.figure(figsize=(8,6))
        sns.barplot(x="count", y="participant", data=heat)
        plt.title("Participant Frequency")
        return plt.gcf()
    
    #this is updated code for scheduling algo

    def add_meeting(self, meeting):
        """Insert a new meeting into the database."""
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO meetings (title, start_date, end_date, participants, agenda, priority, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                meeting.get('title', 'Untitled'),
                meeting['start_date'],
                meeting['end_date'],
                meeting.get('participants', '[]'),
                meeting.get('agenda', ''),
                meeting.get('priority', 'Normal'),
                meeting.get('notes', '')
            ))
            meeting_id = cursor.lastrowid
            conn.commit()
            logger.info(f"Added meeting: {meeting['title']}")
            return meeting_id
        except Exception as e:
            logger.error(f"Error adding meeting: {e}")
            return None
        finally:
            conn.close()

    def get_meeting_by_id(self, meeting_id):
        """Fetch a meeting by ID."""
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,))
            meeting = cursor.fetchone()
            return dict(meeting) if meeting else None
        except Exception as e:
            logger.error(f"Error fetching meeting {meeting_id}: {e}")
            return None
        finally:
            conn.close()

    def find_free_slots(self, start: datetime, end: datetime, duration: timedelta):
        """Find gaps between existing meetings large enough for the duration."""
        meetings = sorted(self.get_all_meetings(), key=lambda m: self._parse_date(m['start_date']))
        free_slots = []
        current_time = start
        for m in meetings:
            m_start = self._parse_date(m['start_date'])
            m_end = self._parse_date(m['end_date'])
            if m_start - current_time >= duration:
                free_slots.append(current_time)
            current_time = max(current_time, m_end)
        if end - current_time >= duration:
            free_slots.append(current_time)
        return free_slots

    def schedule_meeting(self, new_meeting, search_range_start, search_range_end, slot_duration=None):
        """
        Schedule a new meeting, resolving conflicts by priority.
        - new_meeting: Dict with title, agenda, participants, priority, start_date, end_date, etc.
        - search_range_start/end: Datetime range to search for free slots.
        - slot_duration: Timedelta for meeting length if not specified in new_meeting.
        """
        # Parse proposed times
        try:
            proposed_start = self._parse_date(new_meeting['start_date'])
            proposed_end = self._parse_date(new_meeting['end_date'])
            if not slot_duration:
                slot_duration = proposed_end - proposed_start
        except Exception as e:
            logger.error(f"Error parsing meeting dates: {e}")
            return None, "Invalid date format."

        # Check conflicts
        existing_meetings = self.get_meetings(date_range=[search_range_start, search_range_end])
        temp_meetings = existing_meetings + [new_meeting]
        conflicts = self.detect_conflicts(temp_meetings)
        
        if not conflicts:
            # No conflicts: Add directly
            meeting_id = self.add_meeting(new_meeting)
            return new_meeting['start_date'], f"Scheduled successfully at {new_meeting['start_date']} (ID: {meeting_id})."

        # Resolve conflicts
        resolved = self.resolve_conflicts(conflicts)
        if all(winner == new_meeting['title'] for winner, _ in resolved):
            # New meeting wins: Add it, reschedule losers
            for conflict_title in set(t for c in conflicts for t in c if t != new_meeting['title']):
                conflict_meeting = next(m for m in existing_meetings if m['title'] == conflict_title)
                # Reschedule to next free slot after proposed_end
                rescheduled_time, message = self.reschedule_meeting(
                    conflict_meeting['id'], 
                    proposed_end + timedelta(minutes=15)  # Buffer
                )
                if not rescheduled_time:
                    logger.warning(f"Failed to reschedule {conflict_title}: {message}")
            meeting_id = self.add_meeting(new_meeting)
            return new_meeting['start_date'], f"Scheduled at {new_meeting['start_date']} after resolving conflicts (ID: {meeting_id})."
        
        # New meeting loses: Find free slot
        free_slots = self.find_free_slots(search_range_start, search_range_end, slot_duration)
        if not free_slots:
            return None, "No available slots in range."
        
        # Pick first free slot (could enhance with priority-based slot scoring)
        best_slot = free_slots[0]
        new_meeting['start_date'] = best_slot.isoformat()
        new_meeting['end_date'] = (best_slot + slot_duration).isoformat()
        
        # Verify no new conflicts
        temp_meetings = self.get_meetings(date_range=[best_slot, best_slot + slot_duration]) + [new_meeting]
        if self.detect_conflicts(temp_meetings):
            return None, "Cannot schedule - conflicts persist in new slot."
        
        meeting_id = self.add_meeting(new_meeting)
        return new_meeting['start_date'], f"Rescheduled to {new_meeting['start_date']} to avoid conflicts (ID: {meeting_id})."

    def reschedule_meeting(self, meeting_id: int, start_search: datetime):
        """
        Reschedule an existing meeting to avoid conflicts.
        - start_search: Earliest datetime to start searching for new slots.
        """
        meeting = self.get_meeting_by_id(meeting_id)
        if not meeting:
            return None, "Meeting not found."
        
        original_start = meeting['start_date']  # Store original start time
        duration = self._parse_date(meeting['end_date']) - self._parse_date(meeting['start_date'])
        search_end = start_search + timedelta(days=7)
        
        free_slots = self.find_free_slots(start_search, search_end, duration)
        if not free_slots:
            return None, "No available slots for rescheduling."
        
        new_start = free_slots[0]
        new_meeting = {**meeting, 'start_date': new_start.isoformat(), 'end_date': (new_start + duration).isoformat()}
        
        # Update DB
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE meetings SET start_date=?, end_date=? WHERE id=?", 
                          (new_meeting['start_date'], new_meeting['end_date'], meeting_id))
            conn.commit()
            # Update session state for rescheduled meetings
            if 'rescheduled_meetings' not in st.session_state:
                st.session_state.rescheduled_meetings = []
            st.session_state.rescheduled_meetings.append({
                'id': meeting_id,
                'title': meeting['title'],
                'original_start_date': original_start,
                'new_start_date': new_meeting['start_date'],
                'new_end_date': new_meeting['end_date']
            })
            logger.info(f"Rescheduled meeting {meeting_id} to {new_start}")
            return new_meeting['start_date'], f"Rescheduled to {new_start}"
        except Exception as e:
            logger.error(f"Error rescheduling meeting {meeting_id}: {e}")
            return None, f"Failed to reschedule: {str(e)}"
        finally:
            conn.close()
