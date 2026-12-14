"""Study task formats shared by the desktop client and the team service."""

import json
from hashlib import sha256

from services.ai_port import AIRequest, AITask

TEAM_ORIGIN = "https://studyforge-gemini-production.up.railway.app"
TEAM_MODEL = "gemini-3.5-flash-lite"


def device_id(public_key: bytes) -> str:
    """Return a shareable fingerprint, never the device's private signing key."""
    return sha256(public_key).hexdigest()[:32]


def signed_content(path: str, timestamp: str, body: bytes) -> bytes:
    """Bind a device proof to one endpoint, time and exact request."""
    return f"StudyForge POST {TEAM_ORIGIN}{path}\n{timestamp}\n".encode("ascii") + body


SECTIONS = {
    AITask.EXPLAIN: {
        "overview": "Overview",
        "steps": "Step by step",
        "examples": "Examples",
    },
    AITask.SUMMARIZE: {
        "summary": "Summary",
        "key_concepts": "Key concepts",
        "review_points": "Review points",
    },
    AITask.FEEDBACK: {
        "strengths": "What worked",
        "corrections": "Corrections",
        "next_steps": "Next steps",
    },
}
INSTRUCTIONS = {
    AITask.QUIZ: "Create a multiple-choice practice quiz with exactly one correct option per item.",
    AITask.EXPLAIN: "Answer the learner's question with clear steps and educational examples.",
    AITask.SUMMARIZE: "Summarize the supplied notes. Identify concepts and useful review points.",
    AITask.FEEDBACK: "Give constructive feedback with corrections and improvements. Do not grade.",
}


def response_schema(task: AITask, count: int) -> dict:
    """Build the expected JSON result schema for the requested learning task."""

    def string_array(low: int, high: int) -> dict:
        """Describe a bounded list of educational text entries."""
        return {"type": "array", "items": {"type": "string"}, "minItems": low, "maxItems": high}

    if task != AITask.QUIZ:
        props = {key: string_array(1, 6) for key in SECTIONS[task]}
    else:
        item = {
            "question": {"type": "string"},
            "options": string_array(4, 4),
            "correct_index": {"type": "integer", "minimum": 0, "maximum": 3},
            "explanation": {"type": "string"},
        }
        props = {
            "questions": {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {"type": "object", "properties": item, "required": list(item)},
            }
        }
    return {"type": "object", "properties": props, "required": list(props)}


def build_prompt(title: str, request: AIRequest) -> str:
    """Serialize only the request fields required for the selected learning task."""
    data: dict[str, str | int] = {"instruction": INSTRUCTIONS[request.task], "topic": title}
    match request.task:
        case AITask.QUIZ:
            data.update(
                material=request.material.strip(),
                difficulty=request.difficulty,
                question_count=request.question_count,
            )
        case AITask.EXPLAIN:
            data.update(
                material=request.material.strip(),
                difficulty=request.difficulty,
                question=request.question.strip(),
            )
        case AITask.SUMMARIZE:
            data["material"] = request.material.strip()
        case AITask.FEEDBACK:
            data.update(
                material=request.material.strip(),
                question=request.question.strip(),
                answer=request.answer.strip(),
            )
    return json.dumps(data, ensure_ascii=False)
