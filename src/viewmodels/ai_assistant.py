"""Account-scoped state for the AI learning tools and explicit practice scoring."""

from collections.abc import Callable
from datetime import UTC, date

from services.academic_contracts import TopicView
from services.ai_port import AIRequest, AIStudyService, AITask, AssistantResult
from services.application_errors import ApplicationError, ValidationError
from services.course_port import CourseService
from services.topic_port import TopicService
from viewmodels.assessments import AssessmentsViewModel


class AIAssistantViewModel:
    """Keep AI results and practice progress within their authenticated workspace."""

    def __init__(
        self,
        ai: AIStudyService,
        courses: CourseService,
        topics: TopicService,
        assessments: AssessmentsViewModel,
    ) -> None:
        self._ai = ai
        self._courses = courses
        self._topics = topics
        self._assessments = assessments
        self.topics: dict[int, tuple[str, TopicView]] = {}
        self.topic_id: int | None = None
        self.task = AITask.QUIZ
        self.result: AssistantResult | None = None
        self.last_quiz: AssistantResult | None = None
        self.score: float | None = None
        self.saved = False
        self.loading = False
        self.error: str | None = None
        self.closed = False
        self._redraw: Callable[[], None] | None = None

    def watch(self, render: Callable[[], None]) -> None:
        """Notify the latest assistant view when an asynchronous request finishes."""
        self._redraw = render

    def load_topics(self) -> None:
        """List owned course topics and their existing risk projections."""
        self.error = None
        try:
            self.topics = {
                topic.topic_id: (course.name, topic)
                for course in self._courses.list_courses()
                for topic in self._topics.list_topics(course.course_id)
            }
        except ApplicationError as error:
            self.error = str(error)
            self.topics.clear()

    def approval_id(self) -> str | None:
        """Expose the local service approval ID without opening a network connection."""
        try:
            return self._ai.approval_id()
        except ApplicationError as error:
            self.error = str(error)
            return None

    def select(self, topic_id: int | None, task: AITask) -> None:
        """Clear results when their topic or task ceases to match the selection."""
        if (topic_id, task) == (self.topic_id, self.task):
            return
        if topic_id != self.topic_id:
            self.last_quiz = None
        self.topic_id, self.task = topic_id, task
        self.result, self.score, self.saved = None, None, False
        self.error = None

    def set_result(self, result: AssistantResult) -> None:
        """Publish one validated result and reset the local score."""
        self.result, self.score, self.saved = result, None, False
        if result.questions:
            self.last_quiz = result

    def open_saved(self) -> None:
        """Read the current selection's last successful response locally."""
        self.error = None
        try:
            if self.topic_id is None:
                raise ValidationError("Choose a topic first.")
            result = self._ai.last_result(self.topic_id, self.task)
            if result is None:
                raise ValidationError("There is no saved response for this topic and task.")
            self.set_result(result)
        except ApplicationError as error:
            self.error = str(error)

    def feedback_questions(self) -> tuple[str, ...]:
        """Find questions from this topic's live or previously saved quiz."""
        if self.topic_id is None:
            return ()
        if self.last_quiz is None:
            try:
                self.last_quiz = self._ai.last_result(self.topic_id, AITask.QUIZ)
            except ApplicationError as error:
                self.error = str(error)
        return tuple(q.question for q in self.last_quiz.questions) if self.last_quiz else ()

    async def generate(self, request: AIRequest) -> None:
        """Fetch without blocking Flet and discard results after workspace disposal."""
        if self.loading or self.closed:
            return
        self.loading, self.error = True, None
        selection = (request.topic_id, request.task)
        try:
            result = await self._ai.generate(request)
            if not self.closed and selection == (self.topic_id, self.task):
                self.set_result(result)
        except ApplicationError as error:
            if not self.closed and selection == (self.topic_id, self.task):
                self.error = str(error)
        finally:
            self.loading = False
            if self._redraw is not None:
                self._redraw()

    def grade(self, selected: tuple[int, ...]) -> None:
        """Score the current quiz only when all questions have an answer."""
        self.error = None
        try:
            if self.result is not None:
                self.score = self.result.quiz_score(selected)
        except ValidationError as error:
            self.error = str(error)

    def save_practice(self) -> bool:
        """Explicitly save the labeled score through the regular assessment command."""
        if self.saved or self.score is None or self.result is None or self.topic_id is None:
            return False
        stamp = self.result.generated_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
        saved = self._assessments.record_assessment_result(
            self.topic_id, f"AI practice · {stamp}", date.today(), self.score
        )
        self.error = self._assessments.save_error
        self.saved = saved is not None
        return self.saved

    def close(self) -> None:
        """Release account-specific content, including results from in-flight requests."""
        self.closed = True
        self._redraw = None
        self.topics.clear()
        self.topic_id, self.result, self.last_quiz, self.score = None, None, None, None
        self.error = None
