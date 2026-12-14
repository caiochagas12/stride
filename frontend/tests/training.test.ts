import { canCompleteSet, toggleSetComplete, editLiveSet, previousSetDefaults, setDefaultsFromPrevious } from "../src/lib/training/live-workout";
import './offline.test';
import './recording.test';
import './contract.test';
import './commands.test';
import './body-measurement.test';
import {assessmentSummary} from '../src/lib/training/analysis-events';
import {test} from "node:test";
import assert from "node:assert/strict";
test('assessment keeps pending targets visible when the broad decision is maintain', () => {
 assert.equal(assessmentSummary('maintain', 2), '2 suggestions awaiting your decision.');
 assert.equal(assessmentSummary('maintain', 0), 'No broad changes to your plan.');
 assert.equal(assessmentSummary('insufficient_data', 0), 'More information needed before making changes.');
 assert.equal(assessmentSummary('propose', 0), 'Review completed. See your decision history.');
});
import {indexSessions, chronological, sortRoutines} from "../src/lib/training/selectors";
import {validateTraining} from "../src/lib/training/validation";
import type {Routine, Session} from "../src/lib/training/types";
import { LOCAL_WORKOUT_KEY, readLocalWorkout, saveLocalWorkout, clearLocalWorkout } from "../src/lib/training/local-workout";
import type { LocalWorkout, WorkoutStorage } from "../src/lib/training/local-workout";
import { createClientId } from "../src/lib/training/client-id";

test("client identifiers work when randomUUID is unavailable", () => {
 const id = createClientId(null, values => {
  values.fill(0x11);
  return values;
 });
 assert.match(id, /^11111111-1111-4111-9111-111111111111$/);
});

function localStorageFixture(): WorkoutStorage {
 const values = new Map<string, string>();
 return { getItem: key => values.get(key) ?? null,
  setItem: (key, value) => { values.set(key, value); },
  removeItem: key => { values.delete(key); } };
}
function pendingWorkout(): LocalWorkout {
 const draft = sessionDraft(sessions[0]);
 delete draft.id;
 draft.exercises[0].sets = [{ load_kg: "6.5", reps: "10", rir: "0" }, { load_kg: "", reps: "", rir: "" }];
 return { version: 1, draft, requestId: "stable-request-for-this-workout" };
}

test("local workout recovers incomplete inputs and stable submission identity after reload", () => {
 const storage = localStorageFixture(), original = pendingWorkout();
 assert.deepEqual(readLocalWorkout(storage), { kind: "empty" });
 saveLocalWorkout(storage, original);
 const recovered = readLocalWorkout(storage);
 assert.equal(recovered.kind, "saved");
 if (recovered.kind !== "saved") throw Error("Expected recoverable workout");
 assert.deepEqual(recovered.value, original);
 assert.equal(recovered.value.draft.exercises[0].sets[0].rir, "0");
 assert.deepEqual(recovered.value.draft.exercises[0].sets[1], { load_kg: "", reps: "", rir: "" });
 recovered.value.draft.exercises[0].sets[1] = { load_kg: "7", reps: "8", rir: "" };
 saveLocalWorkout(storage, recovered.value);
 const retry = readLocalWorkout(storage);
 if (retry.kind !== "saved") throw Error("Expected recoverable retry");
 assert.equal(retry.value.requestId, original.requestId);
 assert.equal(retry.value.draft.exercises[0].sets[1].rir, "");
 clearLocalWorkout(storage, original.requestId);
 assert.deepEqual(readLocalWorkout(storage), { kind: "empty" });
});

test("invalid or unsupported local drafts remain untouched until explicit discard", () => {
 const storage = localStorageFixture();
 for (const raw of ["{broken", JSON.stringify({ ...pendingWorkout(), version: 2 }),
  JSON.stringify({ ...pendingWorkout(), draft: { ...pendingWorkout().draft, id: "existing-session" } }),
  JSON.stringify({ ...pendingWorkout(), draft: { ...pendingWorkout().draft, exercises: [{ sets: null }] } })]) {
  storage.setItem(LOCAL_WORKOUT_KEY, raw);
  assert.equal(readLocalWorkout(storage).kind, "invalid");
  assert.throws(() => saveLocalWorkout(storage, pendingWorkout()));
  assert.equal(storage.getItem(LOCAL_WORKOUT_KEY), raw);
  clearLocalWorkout(storage);
  assert.equal(readLocalWorkout(storage).kind, "empty");
 }
});

test("routine and historical session edits cannot become new local workouts", () => {
 const storage = localStorageFixture(), pending = pendingWorkout();
 assert.throws(() => saveLocalWorkout(storage, { ...pending, draft: { ...pending.draft, isRoutine: true } }));
 assert.throws(() => saveLocalWorkout(storage, { ...pending, draft: sessionDraft(sessions[0]) }));
 assert.equal(readLocalWorkout(storage).kind, "empty");
});

test("another workout identity cannot overwrite or clear an existing local draft", () => {
 const storage = localStorageFixture(), pending = pendingWorkout();
 saveLocalWorkout(storage, pending);
 const original = storage.getItem(LOCAL_WORKOUT_KEY);
 assert.throws(() => saveLocalWorkout(storage, { ...pending, requestId: "other-workout" }));
 assert.throws(() => clearLocalWorkout(storage, "other-workout"));
 assert.equal(storage.getItem(LOCAL_WORKOUT_KEY), original);
});

test("blocked storage and failed writes preserve the previous saved values", () => {
 const storage = localStorageFixture(), pending = pendingWorkout();
 saveLocalWorkout(storage, pending);
 const original = storage.getItem(LOCAL_WORKOUT_KEY);
 const quotaStorage: WorkoutStorage = { ...storage, setItem: () => { throw Error("quota"); } };
 pending.draft.notes = "latest input not persisted";
 assert.throws(() => saveLocalWorkout(quotaStorage, pending));
 assert.equal(storage.getItem(LOCAL_WORKOUT_KEY), original);
 const blockedStorage: WorkoutStorage = { ...storage, getItem: () => { throw Error("blocked"); } };
 assert.equal(readLocalWorkout(blockedStorage).kind, "unavailable");
 assert.throws(() => saveLocalWorkout(blockedStorage, pending));
});
const sessions: Session[] = Array.from({length:120},(_,i)=>({id:String(i),routine:"A",origin:"real",routineId:`r${i%4}`,date:`2026-01-${String(i%28+1).padStart(2,"0")}`,notes:"",exercises:[{exerciseId:"bench",name:"Barbell bench press",load_convention:"Total bar + plates",sets:[{load_kg:20+i,reps:10,rir:0},{load_kg:10,reps:8,rir:null}]}, {exerciseId:"curl",name:"Barbell curl",load_convention:"Total bar + plates",sets:[{load_kg:5,reps:12,rir:2}]}]}));
test("indexed results match history and routine ordering",()=>{
 const snapshot=JSON.stringify(sessions), index=indexSessions(sessions);
 assert.deepEqual(index.sorted,[...sessions].sort((a,b)=>chronological(b,a)));
 assert.equal(index.totalSets,360);
 for(let i=0;i<4;i++) assert.deepEqual(index.byRoutine.get(`r${i}`),sessions.filter(s=>s.routineId===`r${i}`).sort((a,b)=>chronological(b,a)));
 assert.deepEqual(index.byExercise.get("bench"), index.sorted);
 assert.equal(index.byExercise.get("absent"),undefined);
 assert.equal(JSON.stringify(sessions),snapshot);
});
test("routine order remains case insensitive with numeric sorting",()=>{
 const routines=["Workout D","WORKOUT C","Workout A","Workout B"].map((name,i)=>({id:String(i),name,exercises:[]}));
 assert.deepEqual(sortRoutines(routines).map(r=>r.id),["2","3","1","0"]);
});
test("validation keeps custom metadata, set values, RIR zero and missing RIR",()=>{
 const session={...sessions[0], exercises:[{exerciseId:"custom-test",name:"My curl",muscle:"Arms",load_convention:"Per dumbbell",sets:[{load_kg:0,reps:10,rir:0},{load_kg:5,reps:8,rir:null}]}]};
 const result=validateTraining({action:"addSession",session});assert.deepEqual(result.exercises,session.exercises);
 for(const sets of [[{load_kg:"",reps:10,rir:null}],[{load_kg:NaN,reps:10,rir:null}],[{load_kg:10,reps:0,rir:0}],[null]]) assert.throws(()=>validateTraining({action:"addSession",session:{...session,exercises:[{...session.exercises[0],sets}]}}));
 assert.throws(()=>validateTraining({action:"updateRoutine",routine:{id:"",name:"A",exercises:[]}}));
 assert.throws(()=>validateTraining(null));
 assert.throws(()=>validateTraining({action:"addSession",session:{...session,date:"2026-02-30"}}));
});
import { sessionDraft } from "../src/lib/training/drafts";
test("editing copies saved values and validates the update identity", () => {
 const original = sessions[0];
 const before = JSON.stringify(original);
 const draft = sessionDraft(original);
 assert.equal(draft.id, original.id);
 assert.equal(draft.date, original.date);
 assert.equal(draft.exercises[0].sets[0].rir, "0");
 assert.equal(draft.exercises[0].sets[1].rir, "");
 draft.exercises[0].sets[0].load_kg = "999";
 assert.equal(JSON.stringify(original), before);
 assert.equal(validateTraining({action:"updateSession",session:original}).id, original.id);
 assert.equal(validateTraining({action:"updateSession",session:{...original,id:"x".repeat(120)}}).id, "x".repeat(120));
 for(const id of [undefined, "", " ", "x".repeat(121)])
   assert.throws(() => validateTraining({action:"updateSession",session:{...original,id}}));
});
import { formatSession } from "../src/lib/training/export";
import { planDifferences } from "../src/lib/training/plan-review";

test("full plan review displays only concrete changes and changed rest days", () => {
 const before={routines:[{id:'r1',name:'A',exercises:[{exerciseId:'bench',name:'Bench',sets:3,minReps:8,maxReps:12,targetRirMin:1,targetRirMax:2,restSeconds:180}]}],schedule:[{day:0,routine_id:'r1'}]};
 assert.deepEqual(planDifferences(before,before),[]);
 const after=structuredClone(before); after.routines[0].exercises[0].targetRirMin=2; after.routines[0].exercises[0].targetRirMax=3; after.schedule[0].day=1;
 const changes=planDifferences(before,after);
 assert.equal(changes.length,3);
 assert.ok(changes[0].includes('RIR 1–2 → 2–3'));
 assert.ok(changes[1].includes('Mon: A → Rest'));
 assert.ok(changes[2].includes('Tue: Rest → A'));
});



test("approved future targets survive routine edits and remain separate from completed sets", () => {
 const exercise = {exerciseId:"bench",name:"Barbell bench press",muscle:"Chest",load_convention:"Total bar + plates",sets:2,minReps:8,maxReps:12,loadStepKg:1,nextTargets:[{load_kg:40,reps:11},{load_kg:40,reps:10}]};
 const routine = {id:"r1",name:"A",exercises:[exercise]};
 const result=validateTraining({action:"updateRoutine",routine});
 assert.deepEqual(result.exercises[0].nextTargets,exercise.nextTargets);
 assert.equal(result.exercises[0].loadStepKg,1);
 assert.throws(()=>validateTraining({action:"updateRoutine",routine:{...routine,exercises:[{...exercise,nextTargets:[{load_kg:40,reps:11}]}]}}));
 assert.throws(()=>validateTraining({action:"updateRoutine",routine:{...routine,exercises:[{...exercise,loadStepKg:0}]}}));
 assert.throws(()=>validateTraining({action:"updateRoutine",routine:{...routine,exercises:[{...exercise,loadStepKg:5.01}]}}));
 const actual={...sessions[0],exercises:[{...sessions[0].exercises[0],nextTargets:exercise.nextTargets,loadStepKg:1}]};
 const saved=validateTraining({action:"addSession",session:actual});
 assert.equal('nextTargets' in saved.exercises[0],false);
 assert.deepEqual(saved.exercises[0].sets,actual.exercises[0].sets);
});
test("session copy includes recorded sets and omits metadata and notes without changing history", () => {
 const session: Session = {...sessions[0], routine:"Workout B - Arms", notes:"Controlled tempo\nLeft arm felt weaker.", exercises:[{exerciseId:"custom-curl",name:"My curl",muscle:"Arms",load_convention:"Per dumbbell",sets:[{load_kg:12.5,reps:10,rir:0},{load_kg:0,reps:8,rir:null}]}, {exerciseId:"bench",name:"Barbell bench press",load_convention:"Total bar + plates",sets:[{load_kg:40,reps:6,rir:2}]}]};
 const before=JSON.stringify(session);
 const text=formatSession(session);
 for(const expected of ["Workout: Workout B - Arms",`Date: ${session.date}`,"1. My curl","Load convention: Per dumbbell","Completed sets: 2","Set 1: 12.5 kg | 10 reps | RIR: 0","Set 2: 0 kg | 8 reps | RIR: Not recorded","Set 1: 40 kg | 6 reps | RIR: 2"]) assert.ok(text.includes(expected),expected);
 for(const omitted of ["Status: Completed", "Weight unit:", "RIR = reps in reserve", "Session notes:", session.notes]) assert.ok(!text.includes(omitted), omitted);
 assert.equal(JSON.stringify(session),before);
 assert.equal(formatSession({...session,notes:""}), text);
});
test("session copy keeps equipment separate from load convention and includes the planned rest", () => {
 const session: Session = {...sessions[0], routineId:"legs", routine:"C — Legs", exercises:[{exerciseId:"leg-press",name:"Leg press",muscle:"Quads",load_convention:"Total loaded plates",sets:[{load_kg:80,reps:10,rir:1}]}]};
 const routine: Routine = {id:"legs",name:"C — Legs",exercises:[{exerciseId:"leg-press",name:"Leg press",sets:3,minReps:8,maxReps:12,restSeconds:180}]};
 const text = formatSession(session, routine);
 assert.ok(text.includes("Equipment: Machine"));
 assert.ok(text.includes("Load convention: Total loaded plates"));
 assert.ok(text.includes("REST: 3 min"));
});

import { moveDraftExercise } from "../src/lib/training/drafts";
test("reordering keeps sets attached and persists through validation and export", () => {
 const draft = sessionDraft(sessions[0]);
 const snapshot = JSON.stringify(draft);
 const moved = moveDraftExercise(draft, draft.exercises[1].exerciseId, -1);
 assert.deepEqual(moved.exercises, [draft.exercises[1], draft.exercises[0]]);
 assert.equal(JSON.stringify(draft), snapshot);
 assert.equal(moveDraftExercise(draft, draft.exercises[0].exerciseId, -1), draft);
 assert.equal(moveDraftExercise(draft, draft.exercises[1].exerciseId, 1), draft);
 assert.equal(moveDraftExercise(draft, "missing", 1), draft);
 assert.deepEqual(moveDraftExercise(moved, moved.exercises[0].exerciseId, 1), draft);
 const ordered = {...sessions[0], exercises: [sessions[0].exercises[1], sessions[0].exercises[0]]};
 const payload = validateTraining({action:"updateSession", session:ordered});
 assert.deepEqual(payload.exercises.map(e=>e.exerciseId), ["curl", "bench"]);
 const exported = formatSession(ordered);
 assert.ok(exported.indexOf("1. Barbell curl") < exported.indexOf("2. Barbell bench press"));
 const routine = validateTraining({action:"updateRoutine", routine:{id:"r", name:"A", exercises: moved.exercises.map(e=>({...e,sets:3,minReps:8,maxReps:12}))}});
 assert.deepEqual(routine.exercises.map(e=>e.exerciseId), ["curl", "bench"]);
});




test("shared contract preserves numeric limits, null RIR, and real origin", () => {
  const session = {...sessions[0], exercises: [{
    exerciseId: "bench", name: "Barbell bench press", muscle: "Other", load_convention: "Total bar + plates",
    sets: [{load_kg: 1500.25, reps: 101, rir: 12.5}, {load_kg: 0, reps: 1, rir: null}]
  }]};
  const result = validateTraining({action: "addSession", session});
  assert.deepEqual(result.exercises, session.exercises);
  assert.equal(result.origin, "real");
  assert.equal(result.routine, session.routine);
  assert.equal("name" in result, false);
  assert.throws(() => validateTraining({action: "addSession", session: {...session, origin: "simulated"}}));
  for (const load_kg of [10000, Infinity, -1]) {
    assert.throws(() => validateTraining({action: "addSession", session: {...session, exercises: [{...session.exercises[0], sets: [{load_kg, reps: 10, rir: null}]}]}}));
  }
});

import { trainingRepository } from "../src/lib/training/api";
test("API transport uses the common contract and reports server failures", async () => {
  const originalFetch = globalThis.fetch;
  const calls: Array<{path: string; init?: RequestInit}> = [];
  globalThis.fetch = async (path, init) => {
    calls.push({path: String(path), init});
    if (String(path) === '/api/token') return new Response(JSON.stringify({token: 'test-token'}));
    if (!init || init.method === 'GET') return new Response(JSON.stringify({routines: [], sessions}));
    return new Response(JSON.stringify({error: 'Dados rejeitados'}), {status: 400});
  };
  try {
    assert.equal((await trainingRepository.load()).sessions.length, sessions.length);
    await assert.rejects(trainingRepository.execute({action: 'addSession', session: sessions[0]}), /Dados rejeitados/);
    const post = calls.find(c => c.init?.method === 'POST')!;
    assert.equal((post.init?.headers as Record<string,string>)['X-Log-Token'], 'test-token');
    assert.equal(JSON.parse(String(post.init?.body)).session.exercises[0].sets[0].load_kg, 20);
  } finally { globalThis.fetch = originalFetch; }
});

test("live sets require valid performed values, preserve unknown RIR and reset after edits", () => {
 const empty = { load_kg: "", reps: "", rir: "" };
 assert.equal(canCompleteSet(empty), false);
 assert.equal(toggleSetComplete(empty), empty);
 for (const invalid of [
  {load_kg:"-1",reps:"8",rir:""}, {load_kg:"10000",reps:"8",rir:""},
  {load_kg:"6",reps:"1.5",rir:""}, {load_kg:"6",reps:"0",rir:""},
  {load_kg:"6",reps:"8",rir:"16"}, {load_kg:"Infinity",reps:"8",rir:""},
 ]) assert.equal(canCompleteSet(invalid),false);
 for (const rir of ["", "0", "1.5"]) {
  const set = {load_kg:"0",reps:"10",rir};
  const done = toggleSetComplete(set);
  assert.equal(done.completed,true);
  assert.equal(done.rir,rir);
  assert.equal(editLiveSet(done,"reps","10"),done);
  assert.equal(editLiveSet(done,"reps","9").completed,false);
  assert.equal(toggleSetComplete(done).completed,false);
 }
});

test("completion survives local draft recovery and never becomes API set metadata", () => {
 const storage=localStorageFixture(), local=pendingWorkout();
 local.draft.exercises[0].sets[0]=toggleSetComplete(local.draft.exercises[0].sets[0]);
 saveLocalWorkout(storage,local);
 const recovered=readLocalWorkout(storage);
 if(recovered.kind!=="saved") throw Error("Expected saved draft");
 assert.equal(recovered.value.draft.exercises[0].sets[0].completed,true);
 assert.equal(recovered.value.draft.exercises[0].sets[0].rir,"0");
 const clean=validateTraining({action:"addSession",session:{...sessions[0], origin:"real", exercises:sessions[0].exercises.map(e=>({...e,sets:e.sets.map(s=>({...s,completed:true}))}))}});
 assert.ok(!JSON.stringify(clean).includes('completed'));
 const invalid=pendingWorkout();
 const raw=JSON.parse(JSON.stringify(invalid));
 raw.draft.exercises[0].sets[0].completed="yes";
 storage.setItem(LOCAL_WORKOUT_KEY,JSON.stringify(raw));
 assert.equal(readLocalWorkout(storage).kind,"invalid");
});


import { currentPrescription } from "../src/lib/training/prescription";
test("current prescription prioritizes approved per-set loads without changing performed values", () => {
 const exercise = pendingWorkout().draft.exercises[0];
 exercise.nextTargets = [{load_kg:40,reps:8},{load_kg:0,reps:12}];
 exercise.minReps=8; exercise.maxReps=12;
 exercise.targetRirMin=0; exercise.targetRirMax=2; exercise.restSeconds=180;
 const before=JSON.stringify(exercise);
 assert.deepEqual(currentPrescription(exercise), {
  targets:["40 kg"],
  reps:"8–12 reps",rir:"RIR 0–2",rest:"Rest 3 min",referenceDate:null,
 });
 assert.equal(JSON.stringify(exercise),before);
 assert.equal(exercise.sets[0].load_kg,"6.5");
});

test("prescription never turns entered or historical loads into planned loads", () => {
 const exercise=pendingWorkout().draft.exercises[0];
 assert.deepEqual(currentPrescription(exercise), {targets:[],reps:null,rir:null,rest:null,referenceDate:null});
 exercise.minReps=10; exercise.maxReps=15;
 exercise.targetRirMin=1; exercise.targetRirMax=1; exercise.restSeconds=90;
 assert.deepEqual(currentPrescription(exercise), {targets:[],reps:"10–15 reps",rir:"RIR 1",rest:"Rest 90 s",referenceDate:null});
 exercise.nextTargets=[];
 assert.deepEqual(currentPrescription(exercise).targets,[]);
});

import { canAdvanceExercise } from "../src/lib/training/live-workout";
test("automatic advance requires every set explicitly completed, RIR stays optional", () => {
 const filled={load_kg:"30",reps:"10",rir:"0"};
 const done={...filled,completed:true};
 assert.equal(canAdvanceExercise([]),false);
 assert.equal(canAdvanceExercise([filled]),false);
 assert.equal(canAdvanceExercise([done,filled]),false);
 assert.equal(canAdvanceExercise([done,{...done,completed:false}]),false);
 assert.equal(canAdvanceExercise([done,{...done,rir:""}]),true);
 assert.equal(canAdvanceExercise([done,{...done,reps:""}]),false);
 assert.equal(canAdvanceExercise([done,{...done,rir:"16"}]),false);
 assert.equal(canAdvanceExercise([done,done]),true);
 assert.equal(canAdvanceExercise([editLiveSet(done,"reps","9")]),false);
});

import { removeDraftSet } from "../src/lib/training/live-workout";
test("removing a set preserves remaining values and completion without mutating the draft", () => {
 const first={load_kg:"30",reps:"10",rir:"0",completed:true};
 const second={load_kg:"35",reps:"8",rir:""};
 const third={load_kg:"40",reps:"6",rir:"2"};
 const sets=[first,second,third];
 assert.deepEqual(removeDraftSet(sets,1),[first,third]);
 assert.deepEqual(sets,[first,second,third]);
 assert.deepEqual(removeDraftSet([first],0),[first]);
 assert.deepEqual(removeDraftSet(sets,5),sets);
});

import { restoreDraftSet } from "../src/lib/training/live-workout";
test("undo restores removed values and completion without overwriting subsequent edits", () => {
 const first={load_kg:"30",reps:"10",rir:"0",completed:true};
 const removed={load_kg:"35",reps:"8",rir:"",completed:true};
 const edited={load_kg:"42",reps:"6",rir:"2"};
 const current=[first,edited];
 assert.deepEqual(restoreDraftSet(current,1,removed),[first,removed,edited]);
 assert.deepEqual(current,[first,edited]);
 assert.deepEqual(restoreDraftSet([],2,removed),[removed]);
});

test("reference loads keep prescribed reps and never prefill performed values", () => {
 const exercise=pendingWorkout().draft.exercises[0];
 exercise.loadReference={date:"2026-10-19",loads:[0,30]};
 exercise.minReps=8;exercise.maxReps=12;
 const before=JSON.stringify(exercise.sets);
 assert.deepEqual(currentPrescription(exercise).targets,["30 kg"]);
 assert.equal(currentPrescription(exercise).referenceDate,"2026-10-19");
 assert.equal(currentPrescription(exercise).reps,"8–12 reps");
 assert.equal(JSON.stringify(exercise.sets),before);
 exercise.nextTargets=[{load_kg:40,reps:8},{load_kg:40,reps:8}];
 assert.equal(currentPrescription(exercise).referenceDate,null);
 assert.deepEqual(currentPrescription(exercise).targets,["40 kg"]);
});
test("reference metadata survives draft recovery but is excluded from routine and session commands", () => {
 const storage=localStorageFixture(),local=pendingWorkout();
 local.draft.exercises[0].loadReference={date:"2026-10-19",loads:[6.5,7]};
 saveLocalWorkout(storage,local);
 const recovered=readLocalWorkout(storage);
 if(recovered.kind!=="saved")throw Error("Missing saved draft");
 assert.deepEqual(recovered.value.draft.exercises[0].loadReference,{date:"2026-10-19",loads:[6.5,7]});
 const result=validateTraining({action:"addSession",session:{...sessions[0],origin:"real",exercises:sessions[0].exercises.map(e=>({...e,loadReference:{date:"2026-10-19",loads:[6.5]}}))}});
 assert.equal(JSON.stringify(result).includes('loadReference'),false);
 for(const reference of [{date:"2026-02-30",loads:[6.5]},{date:"2026-10-19",loads:[-1]},{date:"2026-10-19",loads:[]}]) {
  local.draft.exercises[0].loadReference=reference;
  assert.throws(()=>saveLocalWorkout(storage,local));
 }
});

test("single displayed load uses the maximum without changing per-set prescriptions", () => {
 const exercise=pendingWorkout().draft.exercises[0];
 exercise.nextTargets=[{load_kg:30,reps:12},{load_kg:40,reps:8},{load_kg:35,reps:10}];
 const before=JSON.stringify(exercise);
 assert.deepEqual(currentPrescription(exercise).targets,["40 kg"]);
 assert.equal(JSON.stringify(exercise),before);
 delete exercise.nextTargets;
 exercise.loadReference={date:"2026-10-19",loads:[0,0]};
 assert.deepEqual(currentPrescription(exercise).targets,["0 kg"]);
});

import { loadSeries, parseMeasurements } from "../src/lib/training/progress";

test("progress joins canonical names across imported IDs while separating load conventions", () => {
 const base = sessions[0];
 const build = (id: string, date: string, exerciseId: string, convention: string, load: number): Session => ({ ...base, id, date, exercises: [{ exerciseId, name: "Machine Row", load_convention: convention, sets: [{ load_kg: load, reps: 10, rir: 0 }] }] });
 const input = [build("2", "2026-10-20", "new-id", "Anilhas por lado", 35), build("1", "2026-10-01", "old-id", "Anilhas por lado", 30), build("3", "2026-10-21", "other", "Total dos dois lados", 70), build("4", "2026-10-22", "unknown", "Não informada", 40)];
 const before = JSON.stringify(input);
 const groups = loadSeries(input);
 assert.equal(groups.length, 2);
 const perSide = groups.find(group => group.convention === "Plates per side");
 assert.deepEqual(perSide?.points.map(point => [point.date, point.value]), [["2026-10-01",30],["2026-10-20",35]]);
 assert.equal(JSON.stringify(input), before);
 assert.match(perSide?.points[0].detail ?? "", /RIR 0/);
});

test("progress metrics use completed entries, no fabricated baseline or planned loads", () => {
 const session: Session = {...sessions[0], exercises:[{exerciseId:"row",name:"Machine Row",load_convention:"Por lado",sets:[{load_kg:30,reps:10,rir:null},{load_kg:35,reps:8,rir:0}]}]};
 assert.equal(loadSeries([session])[0].points.length, 1);
 assert.equal(loadSeries([session])[0].points[0].value, 35);
 assert.equal(loadSeries([session],"reps")[0].points[0].value, 18);
 assert.equal(loadSeries([session],"volume")[0].points[0].value, 580);
 assert.match(loadSeries([session])[0].points[0].detail ?? "", /not recorded/);
 assert.deepEqual(loadSeries([]), []);
});

test("measurement response validates actual values and sorts dates without synthesizing records", () => {
 const result = parseMeasurements({weight:[{date:"2026-10-20",value:80},{date:"2026-10-01",value:82}],waist:[]});
 assert.deepEqual(result.weight.map(point => point.value), [82,80]);
 assert.deepEqual(result.waist, []);
 for (const data of [null, {}, {weight:[{date:"2026-10-01",value:null}],waist:[]}, {weight:[],waist:[{date:"bad",value:90}]}]) assert.throws(() => parseMeasurements(data));
});

 test("progress merges translated conventions while preserving distinct load definitions", () => {
 const make = (id: string, convention: string): Session => ({...sessions[0],id,exercises:[{exerciseId:id,name:"Lateral Raise",load_convention:convention,sets:[{load_kg:6,reps:12,rir:0}]}]});
 const groups=loadSeries([make("pt","Por halter"),make("en","Weight per dumbbell"),make("total","Total weight"),make("arm","Por halter; por braço, sem valores D/E separados")]);
 assert.equal(groups.length,2);
 assert.equal(groups.find(g=>g.convention==="Weight per dumbbell")?.points.length,3);
 assert.ok(groups.every(g=>!g.convention.includes("Por halter")));
});

import { groupWeeklyProposals, proposalDecisions, weeklyStatusLabel, type WeeklyReview, type Proposal } from "../src/lib/training/weekly-reviews";
function reviewFixture(week_start: string, analysis_ids: number[]): WeeklyReview {
 return {week_start,week_end:week_start,status:"completed",summary:{sessions:1,working_sets:2,total_reps:18,missing_rir:1,analysis_ids}};
}
function proposalFixture(id: number, analysis_id: number, status: Proposal["status"] = "pending"): Proposal {
 return {id,analysis_id,status,payload:{routine_name:"A",reason:"Recorded evidence",sources:[],before:{name:"Curl"},after:{name:"Curl"},evidence:{}}};
}
test("weekly reviews associate proposals by analysis and keep decisions in their week", () => {
 const reviews=[reviewFixture("2026-10-05",[10]),reviewFixture("2026-10-12",[20])];
 const proposals=[proposalFixture(1,10,"approved"),proposalFixture(2,20),proposalFixture(3,30),proposalFixture(4,40,"rejected")];
 const before=JSON.stringify({reviews,proposals});
 const groups=groupWeeklyProposals(reviews,proposals);
 assert.deepEqual(groups.weeks.map(group=>[group.review.week_start,group.proposals.map(p=>p.id)]),[["2026-10-12",[2]],["2026-10-05",[1]]]);
 assert.deepEqual(groups.unlinkedPending.map(p=>p.id),[3]);
 assert.equal(JSON.stringify({reviews,proposals}),before);
});
test("weekly grouping never shows a linked proposal twice and preserves unlinked pending proposals", () => {
 const groups=groupWeeklyProposals([reviewFixture("2026-10-12",[10]),reviewFixture("2026-10-05",[10])],[proposalFixture(1,10),proposalFixture(2,30)]);
 assert.equal(groups.weeks.flatMap(group=>group.proposals).filter(p=>p.id===1).length,1);
 assert.deepEqual(groups.unlinkedPending.map(p=>p.id),[2]);
 assert.deepEqual(groupWeeklyProposals([],[]),{weeks:[],unlinkedPending:[]});
});
test("proposal actions and review status do not confuse pending or failed reviews with approval", () => {
 assert.deepEqual(proposalDecisions("pending"),["approve","reject"]);
 assert.deepEqual(proposalDecisions("approved"),["undo"]);
 for(const status of ["rejected","stale","reverted"] as const) assert.deepEqual(proposalDecisions(status),[]);
 assert.equal(weeklyStatusLabel("failed"),"Needs attention");
 assert.equal(weeklyStatusLabel("pending"),"Review in progress");
 assert.equal(weeklyStatusLabel("no_data"),"No analysis available");
});

import { cardioSummary, weekActivity, measurementSummary } from "../src/lib/training/dashboard";
test("dashboard week includes Monday and Sunday, excludes other origins and adjacent dates", () => {
 const dates=["2026-10-18","2026-10-19","2026-10-25","2026-10-26"];
 const rows=dates.map(date=>({date,origin:"real"}));
 rows.push({date:"2026-10-20",origin:"simulated"});
 const week=weekActivity(rows,"2026-10-25");
 assert.deepEqual({start:week.start,end:week.end,workouts:week.workouts},{start:"2026-10-19",end:"2026-10-25",workouts:2});
 assert.deepEqual(week.days.map(({date,workouts})=>[date,workouts]),[
  ["2026-10-19",1],["2026-10-20",0],["2026-10-21",0],["2026-10-22",0],
  ["2026-10-23",0],["2026-10-24",0],["2026-10-25",1],
 ]);
 assert.equal(weekActivity(rows,"2026-10-24").workouts,1);
 assert.deepEqual(weekActivity([],"2027-01-01"),{start:"2026-12-28",end:"2027-01-03",workouts:0,days:[
  {date:"2026-12-28",workouts:0},{date:"2026-12-29",workouts:0},{date:"2026-12-30",workouts:0},
  {date:"2026-12-31",workouts:0},{date:"2027-01-01",workouts:0},{date:"2027-01-02",workouts:0},
  {date:"2027-01-03",workouts:0},
 ]});
});
test("dashboard measurements preserve unknown and single records without inventing change", () => {
 assert.equal(measurementSummary([],"2026-10-24"),null);
 assert.equal(measurementSummary([{id:"future",date:"2026-10-25",value:99}],"2026-10-24"),null);
 assert.deepEqual(measurementSummary([{id:"one",date:"2026-10-20",value:80}],"2026-10-24"),{date:"2026-10-20",value:80,change:null});
});
test("dashboard change compares the two latest recorded dates without mutating records", () => {
 const points=[{id:"future",date:"2026-10-25",value:1},{id:"latest",date:"2026-10-24",value:80.1},{id:"first",date:"2026-10-01",value:90},{id:"previous",date:"2026-10-20",value:80.3}];
 const before=JSON.stringify(points);
 assert.deepEqual(measurementSummary(points,"2026-10-24"),{date:"2026-10-24",value:80.1,change:{value:-0.2,since:"2026-10-20"}});
 assert.equal(JSON.stringify(points),before);
});
test("cardio summary compares equal rolling periods and excludes simulated or future sessions", () => {
 const sessions=[
  {date:"2026-11-18",origin:"real",cardio:[{duration_seconds:1800}]},
  {date:"2026-11-24",origin:"real",cardio:[{duration_seconds:1800},{duration_seconds:900}]},
  {date:"2026-11-24",origin:"simulated",cardio:[{duration_seconds:7200}]},
  {date:"2026-11-26",origin:"real",cardio:[{duration_seconds:7200}]},
 ];
 const before=JSON.stringify(sessions);
 const summary=cardioSummary(sessions,"2026-11-25","week");
 assert.deepEqual({totalMinutes:summary.totalMinutes,previousMinutes:summary.previousMinutes,deltaPercent:summary.deltaPercent},
  {totalMinutes:45,previousMinutes:30,deltaPercent:50});
 assert.equal(summary.points.reduce((total, minutes)=>total+minutes,0),45);
 assert.equal(JSON.stringify(sessions),before);
});
test("cardio summary does not invent a percentage without a previous period", () => {
 const summary=cardioSummary([{date:"2026-11-25",origin:"real",cardio:[{duration_seconds:1500}]}],"2026-11-25","month");
 assert.equal(summary.totalMinutes,25);
 assert.equal(summary.previousMinutes,0);
 assert.equal(summary.deltaPercent,null);
});

import { recoveryLabel, reviewFailureHint } from "../src/lib/training/weekly-reviews";
test('review errors explain context conflicts without claiming that retry applied changes', () => {
 assert.match(reviewFailureHint('Quantidade de fichas incompatível com a disponibilidade confirmada.'), /confirmed training days/);
 assert.match(reviewFailureHint('cite profile.availability'), /updated context/);
 assert.match(reviewFailureHint('invalid JSON'), /did not pass verification/);
});
test("analysis recovery distinguishes delayed retry, due work and exhausted attempts", () => {
 const now = Date.parse("2026-10-25T12:00:00Z");
 const recovery = { state: "retry_scheduled", attempts: 1, next_attempt_at: "2026-10-25T12:05:00Z", last_error: "Unavailable" } as const;
 assert.equal(recoveryLabel(recovery, now), "Retry in 5 min");
 assert.equal(recoveryLabel(recovery, now + 300000), "Waiting for Ollama");
 assert.equal(recoveryLabel({...recovery, state: "needs_attention"}, now), "Needs attention");
 assert.equal(recoveryLabel({...recovery, state: "waiting_ollama", next_attempt_at: null}, now), "Waiting for Ollama");
});

import { completeLiveSet, remainingRestSeconds, formatRestTime, REST_DURATION_OPTIONS, startManualRest } from "../src/lib/training/rest-timer";
test("rest starts only when marking a valid new set and uses its exercise prescription", () => {
 const draft = pendingWorkout().draft;
 draft.exercises[0].restSeconds = 120;
 draft.exercises[0].sets[0].rir = "";
 const filled = {...draft, exercises: draft.exercises.map(e => ({...e, sets: e.sets.map(s => editLiveSet(s,"rir",""))}))};
 assert.equal(filled.restTimer,undefined);
 const completed = completeLiveSet(filled,0,0,10000);
 assert.deepEqual(completed.restTimer,{exerciseName:filled.exercises[0].name,durationSeconds:120,endsAt:130000});
 assert.equal(completed.exercises[0].sets[0].completed,true);
 const unmarked = completeLiveSet(completed,0,0,15000);
 assert.equal(unmarked.exercises[0].sets[0].completed,false);
 assert.deepEqual(unmarked.restTimer,completed.restTimer);
 const repeated = completeLiveSet(filled,0,1,10000);
 assert.deepEqual(repeated.exercises[0].sets[1],{load_kg:"6.5",reps:"10",rir:"",completed:true});
 assert.equal(completeLiveSet({...filled,isRoutine:true},0,0,10000).restTimer,undefined);
 assert.equal(completeLiveSet({...filled,id:"existing"},0,0,10000).restTimer,undefined);
 assert.equal(draft.exercises[0].sets[0].completed,undefined);
});
test("an empty set previews and copies the previous weight and reps without copying RIR", () => {
 const previous={load_kg:"30",reps:"10",rir:"1"};
 const empty={load_kg:"",reps:"",rir:""};
 assert.deepEqual(setDefaultsFromPrevious(empty,previous),{load_kg:"30",reps:"10",rir:""});
 assert.deepEqual(setDefaultsFromPrevious({...empty,reps:"8"},previous),{load_kg:"30",reps:"8",rir:""});
 assert.equal(setDefaultsFromPrevious(previous,empty),previous);
 assert.equal(previousSetDefaults([previous,empty,empty],2),previous);
});
test("manual rest accepts only the visible presets from five seconds to five minutes", () => {
 assert.deepEqual(REST_DURATION_OPTIONS,[5,10,15,20,25,30,60,90,120,150,180,210,240,270,300]);
 const draft=pendingWorkout().draft;
 assert.deepEqual(startManualRest(draft,90,1000).restTimer,{exerciseName:"Manual rest",durationSeconds:90,endsAt:91000});
 assert.equal(startManualRest(draft,90,1000,"Row").restTimer?.exerciseName,"Row");
 assert.equal(startManualRest(draft,45,1000),draft);
 assert.equal(startManualRest({...draft,isRoutine:true},90,1000).restTimer,undefined);
});
test("each completion replaces the countdown; missing rest does not invent a duration", () => {
 const draft = pendingWorkout().draft;
 draft.exercises[0].restSeconds = 180;
 draft.exercises[0].sets[1] = {load_kg:"8",reps:"10",rir:"0"};
 const first = completeLiveSet(draft,0,0,1000);
 const second = completeLiveSet(first,0,1,5000);
 assert.equal(first.restTimer?.endsAt,181000);
 assert.equal(second.restTimer?.endsAt,185000);
 const unknown = {...draft,restTimer:first.restTimer,exercises:draft.exercises.map(e=>({...e,restSeconds:undefined}))};
 assert.equal(completeLiveSet(unknown,0,0,8000).restTimer,undefined);
 assert.equal(completeLiveSet({...draft,exercises:draft.exercises.map(e=>({...e,restSeconds:0}))},0,0,8000).restTimer,undefined);
});
test("rest countdown follows its deadline after background time and stops at zero", () => {
 const timer={exerciseName:"Curl",durationSeconds:120,endsAt:130000};
 assert.equal(remainingRestSeconds(timer,10000),120);
 assert.equal(remainingRestSeconds(timer,119001),11);
 assert.equal(remainingRestSeconds(timer,130000),0);
 assert.equal(remainingRestSeconds(timer,250000),0);
 assert.equal(formatRestTime(120),"2:00");
 assert.equal(formatRestTime(9),"0:09");
});
test("local draft restores the same rest deadline and preserves workouts with invalid timer metadata", () => {
 const storage=localStorageFixture(), local=pendingWorkout();
 local.draft.exercises[0].restSeconds=120;
 local.draft=completeLiveSet(local.draft,0,0,10000);
 saveLocalWorkout(storage,local);
 const recovered=readLocalWorkout(storage);
 assert.equal(recovered.kind,"saved");
 if(recovered.kind!=="saved")throw Error("Expected draft recovery");
 assert.deepEqual(recovered.value.draft.restTimer,local.draft.restTimer);
 assert.equal(remainingRestSeconds(recovered.value.draft.restTimer!,100000),30);
 storage.setItem(LOCAL_WORKOUT_KEY,JSON.stringify({...local,draft:{...local.draft,restTimer:{endsAt:"broken"}}}));
 const withoutTimer=readLocalWorkout(storage);
 assert.equal(withoutTimer.kind,"saved");
 if(withoutTimer.kind!=="saved")throw Error("Expected workout preservation");
 assert.equal(withoutTimer.value.draft.restTimer,undefined);
 assert.deepEqual(withoutTimer.value.draft.exercises,local.draft.exercises);
 clearLocalWorkout(storage,local.requestId);
 assert.equal(readLocalWorkout(storage).kind,"empty");
});


import { parseAnalysisEvents, visibleAnalyses } from '../src/lib/training/analysis-events';
test('processing remains visible ahead of queued work and limited completed history', () => {
  const rows = [8, 7, 6, 5, 4, 3, 2, 1].map(id => ({ id,
    status: id === 1 ? 'running' : id < 5 ? 'queued' : 'completed' }));
  assert.deepEqual(visibleAnalyses(rows).map(item => item.id), [1, 4, 3, 2, 8, 7, 6]);
  assert.deepEqual(visibleAnalyses([{id: 1, status: 'completed', review: {status: 'failed'}}]).map(item => item.id), [1]);
});
test('analysis timeline rejects invalid boundary values and preserves replay IDs', () => {
  const event = { id: 42, analysis_id: 3, stage: 'review_verified', created_at: '2026-10-25T12:00:00Z', attempt: 2 };
  assert.deepEqual(parseAnalysisEvents([event, { ...event, stage: 'invented' }, { ...event, created_at: 'never' }, { ...event, attempt: -1 }, null]), [event]);
  assert.deepEqual(parseAnalysisEvents({}), []);
});

import { exerciseLabel } from "../src/lib/training/exercise-label";
test("exercise labels omit equipment words without changing stored names", () => {
 for (const [name, label] of [["Row - Plate-loaded", "Row"], ["Shoulder Press - Dumbbell", "Shoulder Press"], ["Smith Machine Squat", "Smith Squat"], ["Standing Machine Calf Raise", "Standing Calf Raise"], ["Plate-Loaded Bench Press", "Bench Press"], ["Incline Dumbbell Press", "Incline Press"], ["Preacher Curl", "Preacher Curl"]]) {
  assert.equal(exerciseLabel(name), label);
 }
});

import { changeEquipment, equipmentOf } from "../src/lib/training/equipment";
test("equipment changes clear old targets and references without modifying the original", () => {
 const original: import("../src/lib/training/types").DraftExercise = { exerciseId: "row", name: "Row - Plate-loaded", muscle: "Back", equipment: "machine", load_convention: "Plates per side", sets: [{load_kg:"",reps:"",rir:""}], nextTargets: [{load_kg:30,reps:10}], loadReference:{date:"2026-10-01",loads:[30]}, loadStepKg:5 };
 const next = changeEquipment(original,"cable");
 assert.equal(next.name,"Row"); assert.equal(next.equipment,"cable");
 assert.notEqual(next.exerciseId, original.exerciseId);
 assert.equal(next.load_convention,"Displayed cable stack load");
 assert.equal(next.nextTargets,undefined); assert.equal(next.loadReference,undefined); assert.equal(next.loadStepKg,undefined);
 assert.equal(original.nextTargets?.[0].load_kg,30);
 assert.equal(changeEquipment(original,"machine"),original);
 assert.equal(equipmentOf({name:"Row"}),"unknown");
 assert.equal(equipmentOf({name:"Leg press",load_convention:"Total loaded plates"}),"machine");
 assert.equal(equipmentOf({name:"Barbell Romanian Deadlift",load_convention:"Total loaded plates (both sides, excluding bar)"}),"barbell");
});
test("progress separates equipment even when names and loads are identical", () => {
 const source = sessions[0];
 const values: Session[] = (["cable","dumbbell","machine"] as const).map((equipment,index) => ({...source,id:`equipment-${index}`, exercises:[{exerciseId:equipment,name:"Row",equipment,load_convention:"Plates per side",sets:[{load_kg:30,reps:10,rir:0}]}]}));
 const result = loadSeries(values);
 assert.equal(result.length,3);
 assert.ok(result.every(group=>group.points.length===1));
});

import { activityCalendar, weeklyVolume, shiftMonth } from "../src/lib/training/activity";
function activitySession(id: string, date: string, muscle = "Back"): Session {
 return {...sessions[0], id, date, origin:"real", exercises:[{exerciseId:"test",name:"Synthetic row",muscle,load_convention:"Weight per dumbbell",sets:[{load_kg:10,reps:10,rir:0},{load_kg:5,reps:12,rir:null,set_type:"warmup"},{load_kg:8,reps:8,rir:1,set_type:"drop"}]}]};
}
test("weekly volume counts primary muscle working sets Monday through Sunday without future or simulated data", () => {
 const values=[activitySession("mon","2026-10-19"),activitySession("sun","2026-10-25","Biceps"),activitySession("before","2026-10-18"),activitySession("after","2026-10-26"),{...activitySession("fake","2026-10-20"),origin:"simulated"}];
 const result=weeklyVolume(values,"2026-10-21","2026-10-25");
 assert.equal(result.start,"2026-10-19"); assert.equal(result.end,"2026-10-25");
 assert.equal(result.totalSets,4); assert.equal(result.workouts,2);
 assert.deepEqual(result.muscles,[{muscle:"Back",sets:2},{muscle:"Biceps",sets:2}]);
 assert.equal(weeklyVolume(values,"2026-10-21","2026-10-21").totalSets,2);
 assert.equal(weeklyVolume([activitySession("unknown","2026-10-19","")],"2026-10-19","2026-10-19").muscles[0].muscle,"Other");
});
test("calendar counts days once and retains multiple workouts without simulated or future data", () => {
 const values=[activitySession("a","2025-12-31"),activitySession("b","2026-01-01"),activitySession("c","2026-01-01"),activitySession("d","2026-01-02"),activitySession("future","2026-01-05"),{...activitySession("fake","2026-01-03"),origin:"simulated"}];
 const result=activityCalendar(values,"2026-01","2026-01-03");
 assert.equal(result.activeDays,2); assert.equal(result.workouts,3);
 assert.equal(result.cells.find(cell=>cell.date==="2026-01-01")?.sessions.length,2);
});
test("calendar supports leap years and complete Monday-first grids without fabricating sessions", () => {
 const result=activityCalendar([],"2024-02","2024-03-01");
 assert.equal(result.cells.filter(cell=>cell.inMonth).length,29);
 assert.equal(result.cells.length%7,0);
 assert.equal(new Date(result.cells[0].date+"T12:00:00Z").getUTCDay(),1);
 assert.equal(result.workouts,0);
 assert.equal(shiftMonth("2026-01",-1),"2025-12"); assert.equal(shiftMonth("2026-12",1),"2027-01");
});

import { trainingHeatmap } from '../src/lib/training/activity';
test('training heatmap aligns weeks and counts real days once across year boundaries', () => {
 const result = trainingHeatmap([
  {date:'2025-12-31', origin:'real'}, {date:'2025-12-31', origin:'real'},
  {date:'2026-01-01', origin:'real'}, {date:'2026-01-02', origin:'real'},
  {date:'2026-01-01', origin:'simulated'}, {date:'2024-01-01', origin:'real'},
 ], '2026-01-01');
 assert.equal(result.days.length, 140);
 assert.equal(new Date(result.days[0].date+'T12:00:00Z').getUTCDay(), 1);
 assert.equal(result.activeDays, 2);
 assert.equal(result.workouts, 3);
 assert.equal(result.days.find(day => day.date==='2025-12-31')?.count, 2);
 assert.equal(result.days.find(day => day.date==='2026-01-02')?.future, true);
 assert.equal(result.days.find(day => day.date==='2026-01-02')?.count, 0);
 assert.equal(trainingHeatmap([], '2024-02-29').days.find(day => day.date==='2024-02-29')?.future, false);
});
