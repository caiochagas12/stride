import { combineExercises, replaceDraftExercise, ungroupExercise } from '../src/lib/training/drafts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { Draft, Session } from '../src/lib/training/types';
import { cardioPayload } from '../src/lib/training/recording';
import { validateTraining } from '../src/lib/training/validation';
import { sessionDraft } from '../src/lib/training/drafts';
import { readLocalWorkout, saveLocalWorkout } from '../src/lib/training/local-workout';
import type { PendingCommand } from '../src/lib/training/offline-workouts';
import { queueWorkout, readPendingWorkouts, saveTrainingCache, readTrainingCache } from '../src/lib/training/offline-workouts';
import { completeLiveSet } from '../src/lib/training/rest-timer';
import { indexSessions } from '../src/lib/training/selectors';
import { loadSeries } from '../src/lib/training/progress';
import { formatSession } from '../src/lib/training/export';
function session(): Session {
  return { id: 'recording-one', routine: 'Recording', routineId: 'r1', date: '2026-01-01', origin: 'real', notes: '',
    exercises: [{ exerciseId: 'custom-curl', name: 'Curl', muscle: 'Biceps', load_convention: 'Por halter',
      sets: [{ load_kg: 100, reps: 20, rir: null, set_type: 'warmup' }, { load_kg: 10, reps: 10, rir: 0 },
        { load_kg: 5, reps: 8, rir: null, set_type: 'drop' }] }],
    cardio: [{ modality: 'Walking', duration_seconds: 780, speed_kmh: 4.5, incline_percent: 13 }] };
}
function storage() {
 const data = new Map<string,string>();
 return { get length() { return data.size; }, key: (index: number) => [...data.keys()][index] ?? null,
   getItem: (key: string) => data.get(key) ?? null, setItem: (key: string,value: string) => {data.set(key,value);}, removeItem: (key:string) => {data.delete(key);} };
}
function live(): Draft {
 const draft = sessionDraft(session()); delete draft.id;
 draft.exercises[0].restSeconds = 90;
 return draft;
}
test('replacing an exercise keeps its position and set count without carrying entered data', () => {
 const draft = live();
 draft.restTimer = { exerciseName: 'Curl', durationSeconds: 90, endsAt: 91000 };
 draft.exercises.push({ ...draft.exercises[0], exerciseId: 'custom-row', name: 'Row' });
 const replacement = { ...draft.exercises[0], exerciseId: 'custom-press', name: 'Press', muscle: 'Chest',
  load_convention: 'Displayed machine load', sets: [] };
 const next = replaceDraftExercise(draft, draft.exercises[0].exerciseId, replacement);
 assert.equal(next.exercises[0].exerciseId, 'custom-press');
 assert.equal(next.exercises[1].exerciseId, 'custom-row');
 assert.deepEqual(next.exercises[0].sets, [{ load_kg: '', reps: '', rir: '' }, { load_kg: '', reps: '', rir: '' }, { load_kg: '', reps: '', rir: '' }]);
 assert.equal(next.exercises[0].restSeconds, undefined);
 assert.equal(next.restTimer, undefined);
 assert.equal(replaceDraftExercise(next, 'custom-press', { ...replacement, exerciseId: 'custom-row' }), next);
});
test('recording metadata and cardio survive validation, draft recovery, cache and outbox', () => {
 const saved = session();
 assert.deepEqual(validateTraining({ action: 'addSession', session: saved }).cardio, saved.cardio);
 const draft = live(), local = storage();
 saveLocalWorkout(local, { version: 1, draft, requestId: 'recording-one' });
 const recovered = readLocalWorkout(local);
 assert.equal(recovered.kind, 'saved');
 if (recovered.kind !== 'saved') throw Error('Draft lost');
 assert.deepEqual(recovered.value.draft, draft);
 assert.deepEqual(cardioPayload(draft.cardio ?? []), saved.cardio);
 const command: PendingCommand = { action: 'addSession', session: saved };
 queueWorkout(local, command);
 assert.deepEqual(readPendingWorkouts(local)[0].command.session.exercises, saved.exercises);
 assert.deepEqual(readPendingWorkouts(local)[0].command.session.cardio, saved.cardio);
 const state = { routines: [], sessions: [saved], schedule: [] };
 saveTrainingCache(local,state); assert.deepEqual(readTrainingCache(local),state);
});
test('cardio accepts comma or dot decimals but rejects invalid durations and optional metrics', () => {
 const cardio = { modality:'Walking',duration_minutes:'13',distance_km:'',speed_kmh:'4,5',incline_percent:'13' };
 assert.equal(cardioPayload([cardio])[0].speed_kmh, 4.5);
 assert.equal(cardioPayload([{...cardio,speed_kmh:'4.5'}])[0].duration_seconds,780);
 assert.throws(()=>cardioPayload([{...cardio,duration_minutes:'0'}]));
 assert.throws(()=>cardioPayload([{...cardio,incline_percent:'101'}]));
 assert.throws(()=>cardioPayload([{...cardio,duration_minutes:'0.001'}]));
});
test('warmups are not work totals or chart points and special techniques stay in separate chart groups', () => {
 const special=session(), normal=session(); normal.id='normal'; normal.exercises[0].sets=[{load_kg:10,reps:10,rir:0}]; delete normal.cardio;
 assert.equal(indexSessions([special]).totalSets,2);
 const groups=loadSeries([normal,special]); assert.equal(groups.length,2);
 assert.ok(groups.every(group=>group.points[0].value===10));
 const warmup=session(); warmup.exercises[0].sets=[{load_kg:100,reps:20,rir:null,set_type:'warmup'}];
 assert.deepEqual(loadSeries([warmup]),[]);
});
test('superset metadata validates at least two members and is preserved', () => {
 const data=session(); data.exercises[0].superset_group='A';
 assert.throws(()=>validateTraining({action:'addSession',session:data}),/at least two/);
 data.exercises.push({...data.exercises[0],exerciseId:'custom-row',name:'Row'});
 assert.equal(validateTraining({action:'addSession',session:data}).exercises[1].superset_group,'A');
 assert.throws(()=>validateTraining({action:'addSession',session:{...data,exercises:[{...data.exercises[0],superset_group:10}]}}));
});
test('set classifications reject unknown values rather than losing them', () => {
 const data=session();
 assert.throws(()=>validateTraining({action:'addSession',session:{...data,exercises:[{...data.exercises[0],sets:[{load_kg:5,reps:10,rir:null,set_type:'bogus'}]}]}}),/set type/);
});
test('warmup and intermediate drop stages do not start rest; final drop uses prescribed rest', () => {
 let draft=live();
 draft=completeLiveSet(draft,0,0,1000); assert.equal(draft.restTimer,undefined);
 draft=completeLiveSet(draft,0,1,2000); assert.equal(draft.restTimer,undefined);
 draft=completeLiveSet(draft,0,2,3000); assert.equal(draft.restTimer?.endsAt,93000);
});
test('superset rest starts only after both members complete the matching round despite warmup offsets', () => {
 let draft=live();
 const first=draft.exercises[0]; first.superset_group='A'; first.sets=[first.sets[0],first.sets[1]];
 draft.exercises.push({...first,exerciseId:'custom-row',name:'Row',sets:[{load_kg:'5',reps:'10',rir:'1'}]});
 draft=completeLiveSet(draft,0,1,1000); assert.equal(draft.restTimer,undefined);
 draft=completeLiveSet(draft,1,0,2000); assert.equal(draft.restTimer?.exerciseName,'Superset');
 assert.equal(draft.restTimer?.endsAt,92000);
});
test('copy export identifies warmups, drop stages, supersets and actual cardio without inventing missing metrics', () => {
 const data=session(); data.exercises[0].superset_group='A';
 const text=formatSession(data);
 assert.match(text,/Warm-up/); assert.match(text,/Drop set/); assert.match(text,/Superset: A/);
 assert.match(text,/Walking: 780 s/); assert.match(text,/4.5 km\/h/); assert.doesNotMatch(text,/undefined/);
});

test('drop and superset rest requires every stage of the work round even when marked out of order', () => {
 let draft=live(); draft.exercises[0].superset_group='A';
 draft.exercises.push({...draft.exercises[0],exerciseId:'custom-row',name:'Row',sets:[{load_kg:'5',reps:'10',rir:'1'}]});
 draft=completeLiveSet(draft,0,0,1000);
 draft=completeLiveSet(draft,0,2,2000); assert.equal(draft.restTimer,undefined);
 draft=completeLiveSet(draft,1,0,3000); assert.equal(draft.restTimer,undefined);
 draft=completeLiveSet(draft,0,1,4000); assert.equal(draft.restTimer?.endsAt,94000);
});


test('choose partners directly and unlink without leaving an invalid single-member group', () => {
 const draft = live();
 draft.exercises.push({ ...draft.exercises[0], exerciseId: 'partner', name: 'Press' });
 const paired = combineExercises(draft, draft.exercises[0].exerciseId, 'partner');
 assert.equal(paired.exercises[0].superset_group, paired.exercises[1].superset_group);
 assert.ok(paired.exercises[0].superset_group);
 assert.equal(draft.exercises[0].superset_group, undefined);
 const separate = ungroupExercise(paired, 'partner');
 assert.ok(separate.exercises.every(entry => entry.superset_group === undefined));
 assert.equal(combineExercises(draft, 'missing', 'partner'), draft);
});


test('preparation done, not done and unknown survive save, offline draft and export without adding sets', () => {
 const item = session();
 item.exercises[0].warmup_done = true;
 item.exercises[0].preparation_done = false;
 const valid = validateTraining({ action: 'addSession', session: item });
 assert.equal(valid.exercises[0].warmup_done, true);
 assert.equal(valid.exercises[0].preparation_done, false);
 assert.equal(valid.exercises[0].sets.length, item.exercises[0].sets.length);
 const draft = sessionDraft(item), local = storage(); delete draft.id;
 saveLocalWorkout(local, { version: 1, draft, requestId: 'prep' });
 const recovered = readLocalWorkout(local);
 assert.equal(recovered.kind, 'saved');
 if (recovered.kind !== 'saved') throw Error('Draft lost');
 assert.equal(recovered.value.draft.exercises[0].preparation_done, false);
 assert.match(formatSession(item), /Warm-up: Done/);
 assert.match(formatSession(item), /Preparation sets: Not done/);
 delete item.exercises[0].warmup_done;
 assert.equal(validateTraining({action:'addSession',session:item}).exercises[0].warmup_done, undefined);
 assert.throws(() => validateTraining({action:'addSession',session:{...item,exercises:[{...item.exercises[0],warmup_done:'yes'}]}}));
});
