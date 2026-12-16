"""
Response contract for POST /api/v1/assistant/preview/.

Every response carries a `status` from this closed set, so the frontend (and
later stages) can branch on it instead of guessing from free text. Stage 2 is
strictly read-only: nothing in this app writes to the database.
"""

STATUS_NOT_CONFIGURED = "not_configured"  # feature/provider not enabled yet
STATUS_PROPOSAL = "proposal"  # (later stage) validated proposed changes
STATUS_CLARIFICATION = "clarification"  # (later stage) the Admin must answer a question
STATUS_UNSUPPORTED = "unsupported"  # (later stage) outside classes/sections/subjects

MAX_MESSAGE_LENGTH = 500
MAX_INTENT_JSON_LENGTH = 2000
