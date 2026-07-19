

import os
import json
import requests
from datetime import datetime
from config import Config, logger
from file_parser import extract_text_from_file

class LLMService:
    def __init__(self):
        self.api_url = Config.LLM_API_URL
        self.model = Config.LLM_MODEL
        self.timeout = Config.LLM_TIMEOUT
## this is new function for priority calculation
    def score_agenda_importance(self, agenda: str) -> int:
        """Score agenda on 0-3 scale based on importance/urgency."""
        if not agenda:
            return 0
        
        # Keyword-based scoring (faster than LLM)
        keywords = Config.HIGH_PRIORITY_AGENDA_KEYWORDS
        matched = sum(1 for kw in keywords if kw.lower() in agenda.lower())
        if matched >= 2:
            return 3  # High if multiple matches
        elif matched == 1:
            return 2  # Medium
        
        # Fallback to LLM for nuanced scoring
        prompt = f"""
        You are an agenda importance scorer. Rate the following agenda on urgency and business impact (0=low, 3=high critical).

        Agenda: {agenda}

        Response Format:
        Score: [0-3]
        Reason: [Brief explanation]
        """
        response = self._call_local_llm(prompt)
        if response:
            try:
                score_line = [line for line in response.split('\n') if "Score:" in line][0]
                score = int(score_line.split(":")[1].strip())
                return max(0, min(3, score))
            except:
                pass
        return 1  # Default normal
    

    def _extract_response_text(self, data: dict) -> str:
        """Safely extract text from different Ollama response formats"""
        if not data:
            return ""
        if "response" in data:
            return data["response"].strip()
        if "output" in data:
            return data["output"].strip()
        if "choices" in data and isinstance(data["choices"], list):
            return data["choices"][0].get("text", "").strip()
        return str(data)

    def _call_local_llm(self, prompt: str) -> str:
        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False
            }
            response = requests.post(
                self.api_url,
                json=payload,
                timeout=self.timeout
            )
            response.raise_for_status()  # This will raise an exception for bad status codes
        
            data = response.json()
            return self._extract_response_text(data)
        
        except requests.exceptions.RequestException as e:
            logger.error(f"LLM API request failed: {e}")
            return ""
        except json.JSONDecodeError as e:
            logger.error(f"LLM API returned invalid JSON: {e}")
            return ""
        except Exception as e:
            logger.error(f"Unexpected error in LLM call: {e}")
            return ""

    def predict_meeting_title(self, meeting: dict) -> str:
        combined_text = self._get_combined_text(meeting)
        
        # Handle both string and list formats for participants
        participants = meeting.get('participants', [])
        if isinstance(participants, str):
            try:
                participants_list = json.loads(participants)
            except json.JSONDecodeError:
                participants_list = []
        else:
            participants_list = participants
        
        participants_str = ', '.join(participants_list) if participants_list else "No participants"
        
        prompt = f"""
        You are an assistant that generates concise, professional meeting titles.

        Context:
        Agenda: {meeting.get("agenda", "[No agenda]")}
        Participants: {participants_str}
        Documents/Notes:
        \"\"\"{combined_text[:3000]}\"\"\"
        Notes: {meeting.get('notes', '[No notes]')}

        Task:
        Suggest a short meeting title (max 10 words).
        """
        resp = self._call_local_llm(prompt)
        return resp if resp else "Untitled Meeting"

    # In llm_service.py, update the predict_meeting_agenda method:
    def predict_meeting_agenda(self, meeting: dict) -> str:
        combined_text = self._get_combined_text(meeting)
        
        # Handle both string and list formats for participants
        participants = meeting.get('participants', [])
        if isinstance(participants, str):
            try:
                participants_list = json.loads(participants)
            except json.JSONDecodeError:
                participants_list = []
        else:
            participants_list = participants
        
        participants_str = ', '.join(participants_list) if participants_list else "No participants"
        
        prompt = f"""
        You are an assistant that predicts a realistic meeting agenda.

        Context:
        Title: {meeting.get("title", "[No title]")}
        Participants: {participants_str}
        Documents/Notes:
        \"\"\"{combined_text[:3000]}\"\"\"
        Notes: {meeting.get('notes', '[No notes]')}

        Task:
        Suggest a short agenda in one sentence.
        """
        resp = self._call_local_llm(prompt)
        return resp if resp else f"Discussion about {meeting.get('title', 'topic')}"


    def _get_combined_text(self, meeting: dict) -> str:
        combined_text = ""
        if meeting.get("transcript"):
            combined_text += f"\nTRANSCRIPT:\n{meeting['transcript']}"
        if meeting.get("chat"):
            combined_text += f"\nCHAT:\n{meeting['chat']}"
        
        # Fix: Properly handle None and string cases for files
        files = meeting.get("files")  # Get the actual value, including None
        if files is None:
            files = []  # Handle None case
        elif isinstance(files, str):
            try:
                files = json.loads(files) if files else []
            except json.JSONDecodeError:
                files = []
        elif not isinstance(files, list):
            files = []
        
        for file_path in files:
            if os.path.exists(file_path):
                combined_text += f"\nFILE {os.path.basename(file_path)}:\n{extract_text_from_file(file_path)}"
        return combined_text

    def extract_meeting_insights(self, combined_text: str, participants: list) -> dict:
        prompt = f"""
        You are a meeting insights extractor.

        Content: \"\"\"{combined_text[:3000]}\"\"\"
        Participants: {', '.join(participants)}

        Task: Extract:
        - objectives: list of strings
        - action_items: list of dicts with task, owner, due
        - decisions: list of dicts with decision, context
        - alignment: string summary of how well the meeting aligned to agenda

        Output as valid JSON only.
        """
        resp = self._call_local_llm(prompt)
        try:
            return json.loads(resp)
        except json.JSONDecodeError:
            logger.warning("Invalid JSON from LLM; falling back to text.")
            return {"alignment": resp, "objectives": [], "action_items": [], "decisions": []}

    # def resolve_conflict(self, meeting1, meeting2):
    # # Handle participants for both meetings
    #     def get_participants_list(meeting):
    #         participants = meeting.get('participants', [])
    #         if isinstance(participants, str):
    #             try:
    #                 return json.loads(participants)
    #             except json.JSONDecodeError:
    #                 return []
    #         return participants
        
    #     participants1 = get_participants_list(meeting1)
    #     participants2 = get_participants_list(meeting2)
        
    #     prompt = f"""
    #     You are a meeting conflict resolution assistant. Your task is to determine which of two conflicting meetings has higher priority.

    #     Meeting 1:
    #     Title: {meeting1['title']}
    #     Agenda: {meeting1.get('agenda', 'No agenda')}
    #     Participants: {', '.join(participants1)}
    #     Duration: {(datetime.fromisoformat(meeting1['end_date']) - datetime.fromisoformat(meeting1['start_date'])).seconds // 60} minutes
    #     Priority: {meeting1.get('priority', 'Normal')}
    #     Notes: {meeting1.get('notes', 'No notes')}

    #     Meeting 2:
    #     Title: {meeting2['title']}
    #     Agenda: {meeting2.get('agenda', 'No agenda')}
    #     Participants: {', '.join(participants2)}
    #     Duration: {(datetime.fromisoformat(meeting2['end_date']) - datetime.fromisoformat(meeting2['start_date'])).seconds // 60} minutes
    #     Priority: {meeting2.get('priority', 'Normal')}
    #     Notes: {meeting2.get('notes', 'No notes')}

    #     Task:
    #     Determine which meeting should take priority when there's a scheduling conflict.
    #     Consider factors like: strategic importance, number of participants, seniority of attendees, urgency, and business impact.

    #     Response Format:
    #     Winner: [Meeting Title]
    #     Reason: [Brief explanation]
    #     """
    #     response = self._call_local_llm(prompt)
    #     if not response:
    #         return meeting1['title'], "Fallback: Meeting 1 selected due to error."
        
    #     lines = response.split('\n')
    #     winner = meeting1['title']  # Default
    #     reason = "No reason provided"
    #     for line in lines:
    #         if "Winner:" in line:
    #             winner = line.split(":", 1)[1].strip()
    #         elif "Reason:" in line:
    #             reason = line.split(":", 1)[1].strip()
    #     return winner, reason
    # In llm_service.py, modify resolve_conflict:

    def resolve_conflict(self, meeting1, meeting2):
        # Handle participants
        def get_participants_list(meeting):
            participants = meeting.get('participants', [])
            if isinstance(participants, str):
                try:
                    return json.loads(participants)
                except json.JSONDecodeError:
                    return []
            return participants
        
        participants1 = get_participants_list(meeting1)
        participants2 = get_participants_list(meeting2)
        
        # Check for top managers
        has_top_manager1 = any(p in Config.TOP_MANAGERS for p in participants1)
        has_top_manager2 = any(p in Config.TOP_MANAGERS for p in participants2)
        
        # Calculate agenda scores
        agenda_score1 = self.score_agenda_importance(meeting1.get('agenda', ''))
        agenda_score2 = self.score_agenda_importance(meeting2.get('agenda', ''))
        
        # Combined priority score: base + top manager bonus + agenda
        priority_score1 = {'High':3, 'Medium':2, 'Normal':1, 'Low':0}.get(meeting1.get('priority', 'Normal'), 1) + \
                        (2 if has_top_manager1 else 0) + agenda_score1
        priority_score2 = {'High':3, 'Medium':2, 'Normal':1, 'Low':0}.get(meeting2.get('priority', 'Normal'), 1) + \
                        (2 if has_top_manager2 else 0) + agenda_score2
        
        # Heuristic: Auto-resolve if score difference is significant
        if priority_score1 > priority_score2 + 1:
            return meeting1['title'], f"Prioritized due to higher score ({priority_score1} vs {priority_score2}): top managers and agenda."
        elif priority_score2 > priority_score1 + 1:
            return meeting2['title'], f"Prioritized due to higher score ({priority_score2} vs {priority_score1}): top managers and agenda."
        
        # Fallback to LLM with enhanced prompt
        prompt = f"""
        You are a meeting conflict resolution assistant. Your task is to determine which of two conflicting meetings has higher priority.
        
        IMPORTANT: Strongly prioritize meetings with top managerial participants ({', '.join(Config.TOP_MANAGERS)}) and agendas requiring priority attention (e.g., containing {', '.join(Config.HIGH_PRIORITY_AGENDA_KEYWORDS)}).

        Meeting 1:
        Title: {meeting1['title']}
        Agenda: {meeting1.get('agenda', 'No agenda')} (Importance Score: {agenda_score1}/3)
        Participants: {', '.join(participants1)} (Includes top managers: {'Yes' if has_top_manager1 else 'No'})
        Duration: {(datetime.fromisoformat(meeting1['end_date']) - datetime.fromisoformat(meeting1['start_date'])).seconds // 60} minutes
        Priority: {meeting1.get('priority', 'Normal')}
        Notes: {meeting1.get('notes', 'No notes')}

        Meeting 2:
        Title: {meeting2['title']}
        Agenda: {meeting2.get('agenda', 'No agenda')} (Importance Score: {agenda_score2}/3)
        Participants: {', '.join(participants2)} (Includes top managers: {'Yes' if has_top_manager2 else 'No'})
        Duration: {(datetime.fromisoformat(meeting2['end_date']) - datetime.fromisoformat(meeting2['start_date'])).seconds // 60} minutes
        Priority: {meeting2.get('priority', 'Normal')}
        Notes: {meeting2.get('notes', 'No notes')}

        Task:
        Determine which meeting should take priority when there's a scheduling conflict.
        Consider: base priority, top managerial participants, agenda importance, number of participants, urgency, and business impact.

        Response Format:
        Winner: [Meeting Title]
        Reason: [Brief explanation]
        """
        response = self._call_local_llm(prompt)
        if not response:
            return meeting1['title'], "Fallback: Meeting 1 selected due to error."
        
        lines = response.split('\n')
        winner = meeting1['title']  # Default
        reason = "No reason provided"
        for line in lines:
            if "Winner:" in line:
                winner = line.split(":", 1)[1].strip()
            elif "Reason:" in line:
                reason = line.split(":", 1)[1].strip()
        return winner, reason


    def analyze_meeting(self, meeting_data):
        prompt = f"""
        You are a meeting analysis assistant. Your task is to analyze meeting details and provide insights.

        Meeting Details:
        Title: {meeting_data['title']}
        Agenda: {meeting_data['agenda']}
        Participants: {', '.join(meeting_data['participants'])}
        Duration: {meeting_data['duration']} minutes
        Priority: {meeting_data['priority']}
        Action Items: {', '.join(meeting_data['action_items']) if meeting_data['action_items'] else 'None'}
        Notes: {meeting_data['notes']}

        Analysis Request:
        Provide a concise analysis focusing on structure, participants, duration, action items, and improvements.

        Response Format:
        Bullet points.
        """
        response = self._call_local_llm(prompt)
        return response if response else "Fallback analysis: Meeting seems standard."