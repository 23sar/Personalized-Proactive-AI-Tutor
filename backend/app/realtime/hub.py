"""In-memory WebSocket connection hub for real-time student and teacher events."""

from collections import defaultdict
from fastapi import WebSocket


class RealtimeHub:
    """Broadcasts proactive interventions, attention flags, and teacher overrides."""

    def __init__(self) -> None:
        self.session_sockets: dict[str, set[WebSocket]] = defaultdict(set)
        self.teacher_course_sockets: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect_session(self, session_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.session_sockets[session_id].add(ws)

    def disconnect_session(self, session_id: str, ws: WebSocket) -> None:
        self.session_sockets[session_id].discard(ws)

    async def connect_teacher_course(self, course_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.teacher_course_sockets[course_id].add(ws)

    def disconnect_teacher_course(self, course_id: str, ws: WebSocket) -> None:
        self.teacher_course_sockets[course_id].discard(ws)

    async def send_to_session(self, session_id: str, event: dict) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.session_sockets.get(session_id, ())):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_session(session_id, ws)

    async def broadcast_to_teachers(self, course_id: str, event: dict) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.teacher_course_sockets.get(course_id, ())):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_teacher_course(course_id, ws)


hub = RealtimeHub()
