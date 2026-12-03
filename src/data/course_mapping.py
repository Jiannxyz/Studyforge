"""Convert a course query projection into the existing application record."""

from sqlite3 import Row

from services.academic_contracts import CourseView
from services.application_errors import PersistenceError, ValidationError


def course_view_from_row(row: Row) -> CourseView:
    """Map the four CourseView columns of a persisted record returned by a query."""
    try:
        return CourseView(
            course_id=row["course_id"],
            code=row["code"],
            name=row["name"],
            description=row["description"],
        )
    except (IndexError, ValidationError) as error:
        raise PersistenceError("The saved course could not be read.") from error
