export const TRACKER_LIMITS = {
  "text": 80,
  "muscle": 40,
  "notes": 50000,
  "exercises": 30,
  "sets": 20,
  "sessionId": 120,
  "safeInteger": 9007199254740991,
  "rir": 15,
  "loadExclusive": 10000,
  "plannedLoad": 2000,
  "plannedReps": 100,
  "loadStep": 5
} as const;

export type CardioEntry = {
  modality: string;
  duration_seconds: number;
  distance_km?: number;
  speed_kmh?: number;
  incline_percent?: number;
};

export type DeleteCommand = {
  action: "deleteRoutine";
  id: string;
};

export type LoadReference = {
  date: string;
  loads: Array<number>;
};

export type LoggedExercise = {
  equipment?: "cable" | "dumbbell" | "machine" | "barbell" | "bodyweight" | "unknown";
  exerciseId: string;
  name: string;
  muscle?: string;
  load_convention: string;
  sets: Array<WorkSet>;
  superset_group?: string;
  warmup_done?: boolean;
  preparation_done?: boolean;
};

export type PlannedExercise = {
  equipment?: "cable" | "dumbbell" | "machine" | "barbell" | "bodyweight" | "unknown";
  exerciseId: string;
  name?: string;
  muscle?: string;
  load_convention?: string;
  sets: number;
  minReps: number;
  maxReps: number;
  loadStepKg?: number;
  nextTargets?: Array<Target>;
  loadReference?: LoadReference;
  targetRirMin?: number;
  targetRirMax?: number;
  restSeconds?: number;
  superset_group?: string;
};

export type Routine = {
  id: string;
  name: string;
  exercises: Array<PlannedExercise>;
  notes?: string;
  source?: string;
  createdAt?: string;
};

export type RoutineCommand = {
  action: "addRoutine" | "updateRoutine";
  routine: RoutinePayload;
};

export type RoutinePayload = {
  id?: string;
  name: string;
  exercises: Array<PlannedExercise>;
  notes?: string;
  source?: string;
  createdAt?: string;
};

export type ScheduleEntry = {
  day: number;
  routine_id: string;
};

export type Session = {
  id: string;
  routineId: string;
  routine: string;
  date: string;
  origin: "real";
  notes: string;
  exercises: Array<LoggedExercise>;
  createdAt?: string;
  cardio?: Array<CardioEntry>;
};

export type SessionCommand = {
  action: "addSession" | "updateSession";
  session: SessionPayload;
};

export type SessionPayload = {
  id?: string;
  routineId: string;
  routine: string;
  date: string;
  origin: "real";
  notes: string;
  exercises: Array<LoggedExercise>;
  createdAt?: string;
  cardio?: Array<CardioEntry>;
};

export type Target = {
  load_kg: number;
  reps: number;
};

export type WorkSet = {
  load_kg: number;
  reps: number;
  rir: number | null;
  set_type?: "working" | "warmup" | "drop";
};

export type TrainingState = {
  routines: Array<Routine>;
  sessions: Array<Session>;
  schedule?: Array<ScheduleEntry>;
};
export type TrainingCommand = SessionCommand | RoutineCommand | DeleteCommand;

export const TRAINING_STATE_SCHEMA = {"$defs":{"CardioEntry":{"properties":{"modality":{"title":"Modality","type":"string"},"duration_seconds":{"maximum":86400,"minimum":1,"title":"Duration Seconds","type":"integer"},"distance_km":{"maximum":1000,"minimum":0,"title":"Distance Km","type":"number"},"speed_kmh":{"maximum":200,"minimum":0,"title":"Speed Kmh","type":"number"},"incline_percent":{"maximum":100,"minimum":0,"title":"Incline Percent","type":"number"}},"required":["modality","duration_seconds"],"title":"CardioEntry","type":"object"},"LoadReference":{"properties":{"date":{"format":"date","title":"Date","type":"string"},"loads":{"items":{"exclusiveMaximum":10000,"minimum":0,"type":"number"},"title":"Loads","type":"array"}},"required":["date","loads"],"title":"LoadReference","type":"object"},"LoggedExercise":{"properties":{"equipment":{"default":"unknown","enum":["cable","dumbbell","machine","barbell","bodyweight","unknown"],"title":"Equipment","type":"string"},"exerciseId":{"title":"Exerciseid","type":"string"},"name":{"title":"Name","type":"string"},"muscle":{"default":"Other","title":"Muscle","type":"string"},"load_convention":{"title":"Load Convention","type":"string"},"sets":{"items":{"$ref":"#/$defs/WorkSet"},"title":"Sets","type":"array"},"superset_group":{"title":"Superset Group","type":"string"},"warmup_done":{"default":false,"title":"Warmup Done","type":"boolean"},"preparation_done":{"default":false,"title":"Preparation Done","type":"boolean"}},"required":["exerciseId","name","load_convention","sets"],"title":"LoggedExercise","type":"object"},"PlannedExercise":{"properties":{"equipment":{"default":"unknown","enum":["cable","dumbbell","machine","barbell","bodyweight","unknown"],"title":"Equipment","type":"string"},"exerciseId":{"title":"Exerciseid","type":"string"},"name":{"title":"Name","type":"string"},"muscle":{"title":"Muscle","type":"string"},"load_convention":{"title":"Load Convention","type":"string"},"sets":{"title":"Sets","type":"integer"},"minReps":{"title":"Minreps","type":"integer"},"maxReps":{"title":"Maxreps","type":"integer"},"loadStepKg":{"title":"Loadstepkg","type":"number"},"nextTargets":{"items":{"$ref":"#/$defs/Target"},"title":"Nexttargets","type":"array"},"loadReference":{"$ref":"#/$defs/LoadReference"},"targetRirMin":{"title":"Targetrirmin","type":"number"},"targetRirMax":{"title":"Targetrirmax","type":"number"},"restSeconds":{"title":"Restseconds","type":"integer"},"superset_group":{"title":"Superset Group","type":"string"}},"required":["exerciseId","sets","minReps","maxReps"],"title":"PlannedExercise","type":"object"},"Routine":{"properties":{"id":{"title":"Id","type":"string"},"name":{"title":"Name","type":"string"},"exercises":{"items":{"$ref":"#/$defs/PlannedExercise"},"title":"Exercises","type":"array"},"notes":{"default":"","title":"Notes","type":"string"},"source":{"default":"","title":"Source","type":"string"},"createdAt":{"default":"","title":"Createdat","type":"string"}},"required":["id","name","exercises"],"title":"Routine","type":"object"},"ScheduleEntry":{"properties":{"day":{"maximum":6,"minimum":0,"title":"Day","type":"integer"},"routine_id":{"title":"Routine Id","type":"string"}},"required":["day","routine_id"],"title":"ScheduleEntry","type":"object"},"Session":{"properties":{"id":{"title":"Id","type":"string"},"routineId":{"title":"Routineid","type":"string"},"routine":{"title":"Routine","type":"string"},"date":{"format":"date","title":"Date","type":"string"},"origin":{"const":"real","title":"Origin","type":"string"},"notes":{"title":"Notes","type":"string"},"exercises":{"items":{"$ref":"#/$defs/LoggedExercise"},"title":"Exercises","type":"array"},"createdAt":{"default":"","title":"Createdat","type":"string"},"cardio":{"items":{"$ref":"#/$defs/CardioEntry"},"title":"Cardio","type":"array"}},"required":["id","routineId","routine","date","origin","notes","exercises"],"title":"Session","type":"object"},"Target":{"properties":{"load_kg":{"maximum":2000,"minimum":0,"title":"Load Kg","type":"number"},"reps":{"maximum":100,"minimum":1,"title":"Reps","type":"integer"}},"required":["load_kg","reps"],"title":"Target","type":"object"},"WorkSet":{"properties":{"load_kg":{"exclusiveMaximum":10000,"minimum":0,"title":"Load Kg","type":"number"},"reps":{"maximum":9007199254740991,"minimum":1,"title":"Reps","type":"integer"},"rir":{"anyOf":[{"maximum":15,"minimum":0,"type":"number"},{"type":"null"}],"title":"Rir"},"set_type":{"default":"working","enum":["working","warmup","drop"],"title":"Set Type","type":"string"}},"required":["load_kg","reps","rir"],"title":"WorkSet","type":"object"}},"properties":{"routines":{"items":{"$ref":"#/$defs/Routine"},"title":"Routines","type":"array"},"sessions":{"items":{"$ref":"#/$defs/Session"},"title":"Sessions","type":"array"},"schedule":{"items":{"$ref":"#/$defs/ScheduleEntry"},"title":"Schedule","type":"array"}},"required":["routines","sessions"],"title":"TrainingState","type":"object"};
