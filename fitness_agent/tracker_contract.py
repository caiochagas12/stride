"""HTTP shapes for the Stride tracker. Domain validation stays in storage."""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field
from .tracker_limits import LIMITS


class TransportModel(BaseModel):
    """Serialize with exclude_unset so absent optional fields remain absent."""
    model_config = ConfigDict(strict=True, extra='ignore', allow_inf_nan=False)


class WorkSet(TransportModel):
    load_kg: float = Field(ge=0, lt=LIMITS['loadExclusive'])
    reps: int = Field(ge=1, le=LIMITS['safeInteger'])
    rir: Annotated[float, Field(ge=0, le=LIMITS['rir'])] | None
    set_type: Literal['working', 'warmup', 'drop'] = 'working'


class CardioEntry(TransportModel):
    modality: str
    duration_seconds: int = Field(ge=1, le=86400)
    distance_km: float = Field(default_factory=float, ge=0, le=1000)
    speed_kmh: float = Field(default_factory=float, ge=0, le=200)
    incline_percent: float = Field(default_factory=float, ge=0, le=100)


class Target(TransportModel):
    load_kg: float = Field(ge=0, le=LIMITS['plannedLoad'])
    reps: int = Field(ge=1, le=LIMITS['plannedReps'])


class LoadReference(TransportModel):
    date: str = Field(json_schema_extra={'format': 'date'})
    loads: list[Annotated[float, Field(ge=0, lt=LIMITS['loadExclusive'])]]


Equipment = Literal['cable', 'dumbbell', 'machine', 'barbell', 'bodyweight', 'unknown']


class PlannedExercise(TransportModel):
    equipment: Equipment = 'unknown'
    exerciseId: str
    name: str = Field(default_factory=str)
    muscle: str = Field(default_factory=str)
    load_convention: str = Field(default_factory=str)
    sets: int
    minReps: int
    maxReps: int
    loadStepKg: float = Field(default_factory=float)
    nextTargets: list[Target] = Field(default_factory=list)
    loadReference: LoadReference = Field(default_factory=lambda: LoadReference(date='', loads=[]))
    targetRirMin: float = Field(default_factory=float)
    targetRirMax: float = Field(default_factory=float)
    restSeconds: int = Field(default_factory=int)
    superset_group: str = Field(default_factory=str)


class LoggedExercise(TransportModel):
    equipment: Equipment = 'unknown'
    exerciseId: str
    name: str
    muscle: str = 'Other'
    load_convention: str
    sets: list[WorkSet]
    superset_group: str = Field(default_factory=str)
    warmup_done: bool = False
    preparation_done: bool = False


class RoutinePayload(TransportModel):
    id: str = ''
    name: str
    exercises: list[PlannedExercise]
    notes: str = ''
    source: str = ''
    createdAt: str = ''


class Routine(RoutinePayload):
    id: str


class SessionPayload(TransportModel):
    id: str = ''
    routineId: str
    routine: str
    date: str = Field(json_schema_extra={'format': 'date'})
    origin: Literal['real']
    notes: str
    exercises: list[LoggedExercise]
    createdAt: str = ''
    cardio: list[CardioEntry] = Field(default_factory=list)


class Session(SessionPayload):
    id: str
    routineId: str


class ScheduleEntry(TransportModel):
    day: int = Field(ge=0, le=6)
    routine_id: str


class TrainingState(TransportModel):
    routines: list[Routine]
    sessions: list[Session]
    schedule: list[ScheduleEntry] = Field(default_factory=list)


class SessionCommand(TransportModel):
    action: Literal['addSession', 'updateSession']
    session: SessionPayload


class RoutineCommand(TransportModel):
    action: Literal['addRoutine', 'updateRoutine']
    routine: RoutinePayload


class DeleteCommand(TransportModel):
    action: Literal['deleteRoutine']
    id: str


CommandInput = Annotated[Union[SessionCommand, RoutineCommand, DeleteCommand], Field(discriminator='action')]
