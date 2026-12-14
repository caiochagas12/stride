import type { WorkSet as ContractSet, LoggedExercise as ContractExercise, SessionPayload } from '../generated/tracker-contract';

export type WorkSet = ContractSet;
export type LoggedExercise = Omit<ContractExercise, 'exerciseId' | 'muscle'>;
export type WorkoutSession = Omit<SessionPayload, 'id' | 'routineId' | 'createdAt' | 'exercises'> & {
  exercises: LoggedExercise[];
};


export interface DraftWorkSet {
  completed?: boolean;
  set_type?: ContractSet["set_type"];
  load_kg: string;
  reps: string;
  rir: string;
}

export interface DraftLoggedExercise extends Omit<LoggedExercise, 'sets'> {
  sets: DraftWorkSet[];
}


export interface DraftWorkoutSession
  extends Omit<WorkoutSession, 'origin' | 'exercises'> {
  exercises: DraftLoggedExercise[];
}
