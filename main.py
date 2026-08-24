from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from typing import List
from sqlalchemy import create_engine, Column, Integer, String, Float, Text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
import json

# --- 1. DATABASE SETUP (SQLite) ---
# Creates a local database file named patients.db automatically
SQLALCHEMY_DATABASE_URL = "sqlite:///./patients.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Database model to store intake history permanently
class PatientRecord(Base):
    __tablename__ = "patients"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(String, index=True)
    age = Column(Integer)
    symptoms = Column(Text)  # Stored as JSON string
    pain_scale = Column(Integer)
    urgency_level = Column(String)
    action_required = Column(String)
    first_aid_instructions = Column(Text)  # Stored as JSON string

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- 2. FASTAPI SETUP & DATA MODELS ---
app = FastAPI(title="Healthtech First-Aid & Triage Assistant")

class PatientIntake(BaseModel):
    patient_id: str = Field(..., description="Unique ID for patient")
    age: int = Field(..., ge=0)
    symptoms: List[str] = Field(...)
    pain_scale: int = Field(..., ge=1, le=10)
    duration_hours: float = Field(...)

RED_FLAG_SYMPTOMS = ["chest pain", "shortness of breath", "difficulty breathing", "severe bleeding", "loss of consciousness", "sudden numbness"]

def evaluate_patient(intake: PatientIntake):
    """Evaluates input parameters and classifies urgency level."""
    symptoms_lower = [s.lower() for s in intake.symptoms]
    has_red_flag = any(flag in " ".join(symptoms_lower) for flag in RED_FLAG_SYMPTOMS)
    
    if has_red_flag or intake.pain_scale >= 9:
        return "LEVEL 1: EMERGENCY", "Notify on-duty physician immediately and alert emergency response.", [
            "Keep patient still, calm, and seated or lying down.",
            "Ensure clear airway and monitor breathing.",
            "Do not give food or drink until evaluated by a doctor."
        ]
    elif intake.pain_scale >= 6 or "fever" in symptoms_lower:
        return "LEVEL 2: URGENT", "Queue patient for priority physician assessment upon arrival.", [
            "Have patient rest comfortably in a quiet area.",
            "If feverish, apply cool damp cloth to forehead.",
            "Keep patient hydrated with small sips of water if conscious."
        ]
    else:
        return "LEVEL 3: ROUTINE FIRST-AID", "Standard intake queued. Await physician routine check-up.", [
            "Record initial vital signs (temperature, pulse).",
            "Maintain comfortable seating in waiting area.",
            "Re-assess if symptoms worsen."
        ]

# --- 3. API ENDPOINTS ---
@app.post("/triage")
def create_triage_assessment(intake: PatientIntake, db: Session = Depends(get_db)):
    """Processes intake, evaluates urgency, and saves record to SQLite database."""
    urgency, action, instructions = evaluate_patient(intake)
    
    record = PatientRecord(
        patient_id=intake.patient_id,
        age=intake.age,
        symptoms=json.dumps(intake.symptoms),
        pain_scale=intake.pain_scale,
        urgency_level=urgency,
        action_required=action,
        first_aid_instructions=json.dumps(instructions)
    )
    db.add(record)
    db.commit()
    
    return {
        "patient_id": intake.patient_id,
        "urgency_level": urgency,
        "action_required": action,
        "first_aid_instructions": instructions
    }

# --- 4. WEB FRONTEND UI ---
@app.get("/", response_class=HTMLResponse)
def serve_ui():
    """Serves the visual frontend interface for non-technical users."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Healthtech First-Aid & Triage</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 30px; background-color: #f4f7f6; }
            .container { max-width: 650px; margin: auto; background: white; padding: 25px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
            h2, h3 { color: #2c3e50; }
            label { font-weight: bold; display: block; margin-top: 12px; }
            input { width: 100%; padding: 8px; margin-top: 5px; box-sizing: border-box; }
            button { background: #27ae60; color: white; border: none; padding: 12px; margin-top: 18px; width: 100%; cursor: pointer; font-size: 16px; border-radius: 4px; }
            button:hover { background: #219150; }
            .result { margin-top: 20px; padding: 15px; border-radius: 5px; }
            .EMERGENCY { background-color: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
            .URGENT { background-color: #fff3cd; color: #856404; border: 1px solid #ffeeba; }
            .ROUTINE { background-color: #d4edda; color: #155724; border: 1px solid #c3e6cb; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2>Patient Intake & Triage System</h2>
            <form id="triageForm">
                <label>Patient ID:</label>
                <input type="text" id="patient_id" required placeholder="e.g., PATIENT-101">
                
                <label>Age:</label>
                <input type="number" id="age" required placeholder="30">
                
                <label>Symptoms (comma separated):</label>
                <input type="text" id="symptoms" required placeholder="chest pain, shortness of breath">
                
                <label>Pain Scale (1 to 10):</label>
                <input type="number" id="pain_scale" min="1" max="10" required placeholder="7">
                
                <label>Duration (hours):</label>
                <input type="number" step="0.5" id="duration_hours" required placeholder="2">
                
                <button type="submit">Evaluate Patient</button>
            </form>

            <div id="result" class="result" style="display:none;"></div>
        </div>

        <script>
            document.getElementById('triageForm').addEventListener('submit', async (e) => {
                e.preventDefault();
                const payload = {
                    patient_id: document.getElementById('patient_id').value,
                    age: parseInt(document.getElementById('age').value),
                    symptoms: document.getElementById('symptoms').value.split(',').map(s => s.trim()),
                    pain_scale: parseInt(document.getElementById('pain_scale').value),
                    duration_hours: parseFloat(document.getElementById('duration_hours').value)
                };

                const res = await fetch('/triage', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(payload)
                });
                const data = await res.json();

                const resultDiv = document.getElementById('result');
                resultDiv.style.display = 'block';
                let styleClass = data.urgency_level.includes('EMERGENCY') ? 'EMERGENCY' : (data.urgency_level.includes('URGENT') ? 'URGENT' : 'ROUTINE');
                resultDiv.className = 'result ' + styleClass;

                resultDiv.innerHTML = `
                    <h3>${data.urgency_level}</h3>
                    <p><strong>Action Required:</strong> ${data.action_required}</p>
                    <p><strong>First-Aid Guidance:</strong></p>
                    <ul>${data.first_aid_instructions.map(i => `<li>${i}</li>`).join('')}</ul>
                `;
            });
        </script>
    </body>
    </html>
    """