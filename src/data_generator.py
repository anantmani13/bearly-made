import random
from typing import List, Dict, Any
from datetime import datetime, timedelta

SYNTHETIC_TEMPLATES = [
    {
        "topic": "Equipment Procurement",
        "subject": "Oscilloscope procurement for Electronics Lab",
        "emails": [
            {
                "sender": "lab.incharge@northbridge.edu",
                "body": "We need four digital storage oscilloscopes for the communication lab. Please initiate quotations from approved vendors.",
                "tag": "ACTION_ITEM"
            },
            {
                "sender": "purchase.officer@northbridge.edu",
                "body": "Quotations received: Vendor X quoted INR 2.4 lakh, Vendor Y quoted INR 2.1 lakh. Vendor Y offers 3-year warranty.",
                "tag": "OTHER"
            },
            {
                "sender": "hod.ece@northbridge.edu",
                "body": "Department recommends Vendor Y for INR 210,000 based on warranty and technical specs. Please approve.",
                "tag": "ACTION_ITEM"
            },
            {
                "sender": "dean.admin@northbridge.edu",
                "body": "Approved. Proceed with purchase order to Vendor Y for INR 210,000.",
                "tag": "APPROVAL"
            },
            {
                "sender": "purchase.officer@northbridge.edu",
                "body": "Purchase order PO-2026-115 issued. Delivery scheduled within four weeks.",
                "tag": "DECISION"
            }
        ]
    },
    {
        "topic": "Lab Maintenance & Calibration",
        "subject": "Tube furnace calibration in Metallurgy Lab",
        "emails": [
            {
                "sender": "metallurgy.faculty@northbridge.edu",
                "body": "The high temperature tube furnace heating element has burned out. Heating rate is unstable.",
                "tag": "OTHER"
            },
            {
                "sender": "workshop.superintendent@northbridge.edu",
                "body": "Vendor service quote received: INR 18,500 for replacement coil plus INR 4,000 service fee.",
                "tag": "OTHER"
            },
            {
                "sender": "hod.mech@northbridge.edu",
                "body": "Approved to repair tube furnace for INR 22,500 total. Ensure calibration test is conducted.",
                "tag": "APPROVAL"
            },
            {
                "sender": "workshop.superintendent@northbridge.edu",
                "body": "Heating element replaced and temperature calibration verified. Furnace returned to service.",
                "tag": "DECISION"
            }
        ]
    },
    {
        "topic": "Academic Timetable & Classroom Allocation",
        "subject": "Power Electronics lecture hall reallocation",
        "emails": [
            {
                "sender": "time.table@northbridge.edu",
                "body": "Power Electronics lectures are scheduled for Mondays 09:00 in Classroom 201.",
                "tag": "OTHER"
            },
            {
                "sender": "estate.office@northbridge.edu",
                "body": "Classroom 201 has projector wiring damage. Please reschedule class venue.",
                "tag": "ACTION_ITEM"
            },
            {
                "sender": "time.table@northbridge.edu",
                "body": "Venue changed to Seminar Hall B instead of Classroom 201. Lecture time remains Monday 09:00.",
                "tag": "SUPERSEDES_PREVIOUS"
            }
        ]
    },
    {
        "topic": "Student Affairs & Certification",
        "subject": "Railway concession pass applications",
        "emails": [
            {
                "sender": "student.council@northbridge.edu",
                "body": "Submitting 50 railway concession forms for Diwali vacation travel. Please verify.",
                "tag": "ACTION_ITEM"
            },
            {
                "sender": "academic.section@northbridge.edu",
                "body": "45 applications verified and stamped. 5 applications missing parent declaration letters.",
                "tag": "DECISION"
            },
            {
                "sender": "registrar@northbridge.edu",
                "body": "Approved. Distribute the 45 completed concession passes from window 3.",
                "tag": "APPROVAL"
            }
        ]
    }
]

def generate_augmented_threads(start_idx: int = 11, count: int = 10) -> List[Dict[str, Any]]:
    """Generates synthetic institutional email threads to expand training dataset and eliminate overfitting."""
    generated = []
    base_time = datetime(2026, 11, 1, 9, 0, 0)

    for i in range(count):
        tmpl = random.choice(SYNTHETIC_TEMPLATES)
        thread_id = f"THR-{start_idx + i:03d}"
        thread_emails = []

        curr_time = base_time + timedelta(days=i * 2)
        for idx, em in enumerate(tmpl["emails"]):
            email_id = f"E{start_idx * 10 + i * 5 + idx:03d}"
            in_reply_to = f"ROOT:{thread_id}" if idx == 0 else f"E{start_idx * 10 + i * 5 + idx - 1:03d}"
            timestamp = (curr_time + timedelta(hours=idx * 6)).isoformat() + "Z"

            thread_emails.append({
                "email_id": email_id,
                "thread_id": thread_id,
                "sender": em["sender"],
                "subject": tmpl["subject"],
                "timestamp": timestamp,
                "body": em["body"],
                "in_reply_to": in_reply_to,
                "tag": em["tag"]
            })

        generated.append({
            "thread_id": thread_id,
            "topic": tmpl["topic"],
            "subject": tmpl["subject"],
            "emails": thread_emails
        })

    return generated

if __name__ == "__main__":
    augmented = generate_augmented_threads(start_idx=11, count=5)
    print(f"Generated {len(augmented)} realistic synthetic institutional threads ({sum(len(t['emails']) for t in augmented)} emails).")
