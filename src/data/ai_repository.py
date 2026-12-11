"""Store the latest protected AI result for one account, topic and task."""

from dataclasses import dataclass
from datetime import datetime
from sqlite3 import Connection


@dataclass(frozen=True)
class CachedGeneration:
    """Provider response ciphertext and local retrieval metadata."""

    protected_content: str
    provider: str
    model: str
    generated_at: datetime


class AIResponseRepository:
    """Bind all cache queries to an actor derived by the calling service."""

    def __init__(self, connection: Connection) -> None:
        """Bind encrypted cache operations to the caller's transaction."""
        self._connection = connection

    def get(self, owner_id: int, topic_id: int, task: str) -> CachedGeneration | None:
        """Read the latest validated response in the calling account's scope."""
        row = self._connection.execute(
            """
            SELECT protected_content, provider, model, generated_at
              FROM ai_response_cache
             WHERE owner_id = ? AND topic_id = ? AND task = ?
            """,
            (owner_id, topic_id, task),
        ).fetchone()
        if row is None:
            return None
        return CachedGeneration(row[0], row[1], row[2], datetime.fromisoformat(row[3]))

    def save(
        self,
        owner_id: int,
        topic_id: int,
        task: str,
        fingerprint: str,
        result: CachedGeneration,
    ) -> None:
        """Replace the previous result only after a successful validated request."""
        self._connection.execute(
            """
            INSERT INTO ai_response_cache
            (owner_id, topic_id, task, fingerprint, protected_content,
             provider, model, generated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(owner_id, topic_id, task) DO UPDATE SET
                fingerprint = excluded.fingerprint,
                protected_content = excluded.protected_content,
                provider = excluded.provider,
                model = excluded.model,
                generated_at = excluded.generated_at
            WHERE excluded.generated_at >= ai_response_cache.generated_at
            """,
            (
                owner_id,
                topic_id,
                task,
                fingerprint,
                result.protected_content,
                result.provider,
                result.model,
                result.generated_at.isoformat(),
            ),
        )
