import { equipmentOf, equipmentLabels, isEquipment, type Equipment } from "../lib/training/equipment";
import { exerciseLabel } from "../lib/training/exercise-label";
import { PlannedExerciseFields } from "./training/PlannedExerciseFields";
import { WorkoutSetEditor } from "./training/WorkoutSetEditor";
import { workoutCommand } from "../lib/training/commands";
import { readPendingWorkouts, queueWorkout, retryPendingWorkout, syncPendingWorkouts, saveTrainingCache, readTrainingCache } from '../lib/training/offline-workouts';
import type { PendingWorkout } from '../lib/training/offline-workouts';
import { removeDraftSet, restoreDraftSet } from "../lib/training/live-workout";
import { currentPrescription } from "../lib/training/prescription";
import { canAdvanceExercise, editLiveSet } from "../lib/training/live-workout";
import { completeLiveSet } from "../lib/training/rest-timer";
import { RestTimer } from "./training/RestTimer";
import { RestTimerControl } from "./training/RestTimerControl";
import { CardioFields } from "./training/CardioFields";
import { SupersetControl } from "./training/SupersetControl";
import { setTypeLabel } from "../lib/training/recording";
import { HomeDashboard } from "./HomeDashboard";
import { ReviewInbox } from "./ReviewInbox";
import { CopySessionButton } from "./training/CopySessionButton";
import { sessionDraft, moveDraftExercise, replaceDraftExercise } from "../lib/training/drafts";
import { readLocalWorkout, saveLocalWorkout, clearLocalWorkout } from "../lib/training/local-workout";
import type { LocalWorkoutState } from "../lib/training/local-workout";
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import {
  Dumbbell,
  House,
  History,
  ArrowUp,
  ArrowDown,
  ChevronRight,
  MoreHorizontal,
  Plus,
  PanelLeftClose,
  X,
} from "lucide-react";
import { exercises } from "../lib/chest";
import type { FormEvent } from "react";
import type {
  TrainingState,
  Routine,
  Session,
  Draft,
  DraftSet,
  Exercise,
  View,
  Theme,
  Modal,
} from "../lib/training/types";
import {
  describe,
  indexSessions,
  sortRoutines,
} from "../lib/training/selectors";
import { englishConvention } from "../lib/training/progress";
import { errorMessage, trainingRepository } from "../lib/training/api";
import { createClientId } from "../lib/training/client-id";

import { Button } from "./training/Button";
import { MorphButton } from "./training/MorphButton";
import { ThemeToggle } from "./training/ThemeToggle";
import { ActiveWorkoutHeader } from "./training/ActiveWorkoutHeader";
import { motion, useReducedMotion } from "framer-motion";
import "./training.css";
import "./sidebar.css";

const ProgressDashboard = lazy(() => import("./progress/ProgressDashboard").then(module => ({ default: module.ProgressDashboard })));

const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const displayDate = (d: string) =>
  new Date(d + "T12:00:00").toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
const blank = (): DraftSet => ({ load_kg: "", reps: "", rir: "" });
const groups = ["Biceps", "Triceps", "Forearms", "Chest", "Back", "Shoulders", "Quads", "Hamstrings", "Calves", "Abs", "Other"];

export default function WorkoutTracker() {
  const reduceMotion = useReducedMotion();
  const [data, setData] = useState<TrainingState>({
      sessions: [],
      routines: [],
    }),
    [ready, setReady] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(""),
    [pendingView, setPendingView] = useState<View | null>(null);
  const [view, setView] = useState<View>("Home"),
    [theme, setTheme] = useState<Theme>("light"),
    [sidebarCollapsed, setSidebarCollapsed] = useState(false),
    [draft, setDraft] = useState<Draft | null>(null),
    [modal, setModal] = useState<Modal>(null),
    [detail, setDetail] = useState<Routine | Session | null>(null),
    [search, setSearch] = useState(""),
    [muscle, setMuscle] = useState("Biceps"),
    [load, setLoad] = useState("Total weight");
  const [customEquipment, setCustomEquipment] = useState<Equipment>("unknown");
  const [actionExerciseId, setActionExerciseId] = useState<string | null>(null);
  const [recovery, setRecovery] = useState<LocalWorkoutState>({ kind: "empty" });
  const [localDraftStatus, setLocalDraftStatus] = useState<"idle" | "saved" | "error">("idle");
  const [localDraftError, setLocalDraftError] = useState("");
  const storageLoaded = useRef(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const requestId = useRef<string | null>(null);
  const [pendingWorkouts, setPendingWorkouts] = useState<PendingWorkout[]>([]);
  const [syncing, setSyncing] = useState(false);
  const [connectionNotice, setConnectionNotice] = useState('');
  const [queueError, setQueueError] = useState('');
  const syncFlight = useRef(false);
  const stateEpoch = useRef(0);
  const refreshFlight = useRef(false);
  const needsRefresh = useRef(false);
  const actionExercise = actionExerciseId ? draft?.exercises.find(exercise => exercise.exerciseId === actionExerciseId) : undefined;
  const actionExerciseIndex = actionExercise ? draft?.exercises.indexOf(actionExercise) ?? -1 : -1;
  function cacheConfirmed(state: TrainingState) {
    try { saveTrainingCache(localStorage, state); return true; }
    catch { setConnectionNotice('Offline copies could not be updated. Keep this page open.'); return false; }
  }
  function refreshPending() {
    try { setPendingWorkouts(readPendingWorkouts(localStorage)); setQueueError(''); }
    catch (error) { setQueueError(errorMessage(error)); }
  }
  async function syncWorkouts() {
    if (syncFlight.current) return;
    syncFlight.current = true;
    try {
      if (!readPendingWorkouts(localStorage).some(item => item.status === 'waiting' && item.nextAttemptAt <= Date.now())) return;
      setSyncing(true);
      const run = () => syncPendingWorkouts(localStorage, command => trainingRepository.execute(command), (state) => {
        stateEpoch.current++;
        const cached = cacheConfirmed(state);
        setData(state);
        setReady(true);
        needsRefresh.current = false;
        if (cached) setConnectionNotice('');
        setNotice('Workout saved. Analysis queued.');
      });
      if (navigator.locks) await navigator.locks.request('stride-workout-sync', run);
      else await run();
    } catch (error) { setQueueError(errorMessage(error)); }
    finally { syncFlight.current = false; setSyncing(false); refreshPending(); }
  }
  useEffect(() => {
    refreshPending();
    const wake = () => {
      if (document.visibilityState === 'hidden') return;
      void syncWorkouts();
      if (needsRefresh.current) void refresh();
    };
    const changed = () => { refreshPending(); wake(); };
    window.addEventListener('online', wake);
    window.addEventListener('storage', changed);
    document.addEventListener('visibilitychange', wake);
    const timer = window.setInterval(wake, 5000);
    wake();
    return () => {
      clearInterval(timer);
      window.removeEventListener('online', wake);
      window.removeEventListener('storage', changed);
      document.removeEventListener('visibilitychange', wake);
    };
  }, []);
  async function refresh() {
    if (refreshFlight.current) return;
    refreshFlight.current = true;
    const epoch = stateEpoch.current;
    try {
      const next = await trainingRepository.load();
      if (epoch !== stateEpoch.current) return;
      setData({
        ...next,
        sessions: next.sessions || [],
        routines: next.routines || [],
      });
      needsRefresh.current = false;
      if (cacheConfirmed(next)) setConnectionNotice('');
      setReady(true);
      setError('');
    } catch (e) {
      if (epoch !== stateEpoch.current) return;
      needsRefresh.current = true;
      try {
        const cached = readTrainingCache(localStorage);
        if (cached) {
          setData(cached); setReady(true); setError('');
          setConnectionNotice('Server unavailable. Showing the last saved copy on this device.');
        } else if (readLocalWorkout(localStorage).kind === 'saved') {
          setReady(true);
          setConnectionNotice('Server unavailable. Your local workout is available to resume.');
        } else setError(errorMessage(e));
      } catch (cacheError) { setError(errorMessage(cacheError)); }
    } finally { refreshFlight.current = false; }
  }
  useEffect(() => {
    refresh();
    try { setRecovery(readLocalWorkout(localStorage)); }
    catch { setRecovery({ kind: "unavailable", message: "Local storage unavailable. Keep this page open until you send the workout." }); }
    storageLoaded.current = true;
    try {
      const savedTheme = localStorage.getItem("stride-theme-v3");
      const legacyTheme = localStorage.getItem("stride-theme-v2") || localStorage.getItem("stride-theme");
      const nextTheme = savedTheme === "dark" || savedTheme === "light"
        ? savedTheme
        : legacyTheme === "dark" ? "light" : legacyTheme === "light" ? "dark" : "light";
      setTheme(nextTheme);
      localStorage.setItem("stride-theme-v3", nextTheme);
    } catch {}
  }, []);
  useEffect(() => {
    if (!storageLoaded.current || !draft || draft.isRoutine || draft.id) return;
    try {
      if (!requestId.current) throw Error("Workout identifier unavailable.");
      saveLocalWorkout(localStorage, { version: 1, draft, requestId: requestId.current });
      setLocalDraftStatus("saved");
      setLocalDraftError("");
    } catch {
      setLocalDraftStatus("error");
      setLocalDraftError("Draft could not be saved. Keep this page open until you send the workout.");
    }
  }, [draft]);
  function resumeWorkout() {
    if (recovery.kind !== "saved") return;
    requestId.current = recovery.value.requestId;
    setDraft(recovery.value.draft);
    setRecovery({ kind: "empty" });
    setLocalDraftStatus("saved");
    setView("Workout log");
    setError("");
    setNotice("");
  }
  function discardStoredWorkout(): boolean {
    try {
      const expectedId = draft && !draft.isRoutine && !draft.id ? requestId.current
        : recovery.kind === "saved" ? recovery.value.requestId : undefined;
      clearLocalWorkout(localStorage, expectedId);
      setRecovery({ kind: "empty" });
      setLocalDraftStatus("idle");
      setLocalDraftError("");
      return true;
    } catch {
      setLocalDraftStatus("error");
      setLocalDraftError("Draft could not be removed. It is still saved.");
      return false;
    }
  }
  function saveWorkoutForLater() {
    if (!draft || draft.isRoutine || draft.id || !requestId.current || busy) return;
    const saved = { version: 1 as const, draft, requestId: requestId.current };
    try {
      saveLocalWorkout(localStorage, saved);
      setRecovery({ kind: "saved", value: saved });
      setLocalDraftStatus("saved");
      setLocalDraftError("");
      requestId.current = null;
      setDraft(null);
      setView("Home");
      setError("");
      setNotice("");
    } catch (e) {
      setLocalDraftStatus("error");
      setLocalDraftError(errorMessage(e));
    }
  }
  useEffect(() => {
    if (modal) dialog.current?.showModal();
    else dialog.current?.close();
  }, [modal]);
  useEffect(() => {
    if (!draft) return;
    const stop = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", stop);
    return () => window.removeEventListener("beforeunload", stop);
  }, [draft]);
  useEffect(() => {
    const context = document.modelContext;
    if (!context?.registerTool) return;
    const lifecycle = new AbortController();
    Promise.resolve(
      context.registerTool(
        {
          name: "read_fitness_progress",
          description:
            "Read saved completed workouts, exercises, and individual sets.",
          inputSchema: {
            type: "object",
            properties: {},
            additionalProperties: false,
          },
          annotations: { readOnlyHint: true },
          execute: async (input) => {
            if (
              !input ||
              typeof input !== "object" ||
              Object.keys(input).length
            )
              throw Error("No parameters accepted.");
            return trainingRepository.load();
          },
        },
        { signal: lifecycle.signal },
      ),
    ).catch(() => {});
    return () => lifecycle.abort();
  }, []);
  const library = useMemo(
    () => [
      ...new Map(
        [
          ...exercises.map((e) => ({ ...e, muscle: e.muscle || "Chest" })),
          ...data.routines.flatMap((r) =>
            r.exercises.map((e) => ({ ...describe(e), id: e.exerciseId })),
          ),
          ...data.sessions.flatMap((s) =>
            s.exercises.map((e) => ({ ...describe(e), id: e.exerciseId })),
          ),
        ].map((e) => [e.id, e]),
      ).values(),
    ],
    [data.routines, data.sessions],
  );
  const filtered = library.filter((e) =>
    exerciseLabel(e.name).toLowerCase().includes(search.toLowerCase()),
  );
  function navigate(next: View) {
    if (busy) return;
    if (draft) {
      setPendingView(next);
      setModal("discard");
      return;
    }
    setView(next);
    setError("");
    setNotice("");
  }
  const recoveryPanel = useRef<HTMLElement | null>(null);
  function create(routine?: Routine | Session, isRoutine = false) {
    if (!isRoutine && routine && !("routine" in routine) && recovery.kind === "saved"
        && recovery.value.draft.routineId === routine.id) {
      resumeWorkout();
      return;
    }
    if (!isRoutine && (recovery.kind === "saved" || recovery.kind === "invalid")) {
      setError("Resume or discard your saved workout before starting another.");
      recoveryPanel.current?.scrollIntoView({ block: "center" });
      recoveryPanel.current?.querySelector("button")?.focus({ preventScroll: true });
      return;
    }
    requestId.current = isRoutine ? null : createClientId();
    setLocalDraftStatus("idle");
    setLocalDraftError("");
    setNotice("");
    setPendingView(null);
    setError("");
    setView("Workout log");
    setModal(null);
    setDraft({
      isRoutine,
      id: isRoutine ? routine?.id : undefined,
      routine: routine ? ("routine" in routine ? routine.routine : routine.name) : isRoutine ? "" : "Workout",
      date: today(),
      routineId: routine ? ("routineId" in routine ? routine.routineId : routine.id) : "",
      notes: "",
      exercises: (routine?.exercises || []).map((e) => ({
        ...describe(e),
        warmup_done: undefined,
        preparation_done: undefined,
        sets: Array.from(
          { length: typeof e.sets === "number" ? e.sets : e.sets.length },
          (_, index) => ({ ...blank(), ...(Array.isArray(e.sets) && e.sets[index].set_type ? { set_type: e.sets[index].set_type } : {}) }),
        ),
      })),
    });
  }
  function editSession(session: Session) {
    requestId.current = null;
    setLocalDraftStatus("idle");
    setLocalDraftError("");
    setNotice("");
    setError("");
    setPendingView(null);
    setView("Workout log");
    setModal(null);
    setDraft(sessionDraft(session));
  }
  function draftExercise(ex: Exercise, sets: number) {
    return {
      exerciseId: ex.id,
      name: ex.name,
      muscle: ex.muscle || "Chest",
      load_convention: ex.load_convention,
      equipment: equipmentOf(ex),
      sets: Array.from({ length: sets }, blank),
      minReps: 8,
      maxReps: 12,
    };
  }
  function addExercise(ex: Exercise) {
    if (!draft) return;
    if (actionExerciseId) {
      const current = draft.exercises.find(exercise => exercise.exerciseId === actionExerciseId);
      if (!current) return;
      if (current.sets.some(set => set.load_kg !== "" || set.reps !== "" || set.rir !== "")
        && !window.confirm("Replace this exercise and discard its entered sets?")) return;
      const replacement = draftExercise(ex, current.sets.length);
      if (draft.exercises.some(exercise => exercise.exerciseId === ex.id && exercise.exerciseId !== actionExerciseId)) {
        setError("That exercise is already in this workout.");
        return;
      }
      setDraft(currentDraft => currentDraft && replaceDraftExercise(currentDraft, actionExerciseId, replacement));
      setActionExerciseId(null);
      setModal(null);
      setSearch("");
      setError("");
      return;
    }
    if (draft.exercises.some((e) => e.exerciseId === ex.id)) {
      setError(
        "That exercise is already in this workout. Add more sets to its entry.",
      );
      return;
    }
    setDraft(
      (d) =>
        d && {
          ...d,
          exercises: [
            ...d.exercises,
            draftExercise(ex, d.isRoutine ? 3 : 1),
          ],
        },
    );
    setModal(null);
    setSearch("");
    setError("");
  }
  function removeExercise(exerciseIndex: number) {
    if (!draft) return;
    const exercise = draft.exercises[exerciseIndex];
    if (!exercise) return;
    if (exercise.sets.some(set => set.load_kg !== "" || set.reps !== "")
      && !window.confirm("Remove this exercise and its entered sets?")) return;
    setDraft(current => current && ({
      ...current,
      exercises: current.exercises.filter((_, index) => index !== exerciseIndex),
    }));
    setActionExerciseId(null);
    setModal(null);
  }
  function updateSet(
    ei: number,
    si: number,
    key: "load_kg" | "reps" | "rir",
    value: string,
  ) {
    setDraft(
      (d) =>
        d && {
          ...d,
          exercises: d.exercises.map((e, i) =>
            i !== ei
              ? e
              : {
                  ...e,
                  sets: e.sets.map((s, j) =>
                    j !== si ? s : editLiveSet(s, key, value),
                  ),
                },
          ),
        },
    );
  }
  const [removedSet, setRemovedSet] = useState<{
    draftKey: string; exerciseId: string; index: number; set: DraftSet;
  } | null>(null);
  const draftKey = requestId.current ?? draft?.id ?? "";
  useEffect(() => {
    if (!removedSet) return;
    const timer = window.setTimeout(() => setRemovedSet(null), 3000);
    return () => window.clearTimeout(timer);
  }, [removedSet]);
  function removeSet(exerciseIndex: number, setIndex: number) {
    if (!draft) return;
    const exercise = draft.exercises[exerciseIndex];
    if (exercise.sets.length <= 1) return;
    setRemovedSet({ draftKey, exerciseId: exercise.exerciseId, index: setIndex, set: exercise.sets[setIndex] });
    setDraft(current => current && ({ ...current, exercises: current.exercises.map((item, index) =>
      index === exerciseIndex ? { ...item, sets: removeDraftSet(item.sets, setIndex) } : item) }));
  }
  function undoRemoveSet() {
    if (!draft || !removedSet || removedSet.draftKey !== draftKey) return;
    const exercise = draft.exercises.find(item => item.exerciseId === removedSet.exerciseId);
    if (!exercise || exercise.sets.length >= 20) return;
    setDraft(current => current && ({ ...current, exercises: current.exercises.map(item =>
      item.exerciseId === removedSet.exerciseId
        ? { ...item, sets: restoreDraftSet(item.sets, removedSet.index, removedSet.set) } : item) }));
    setRemovedSet(null);
  }
  const restAudio = useRef<AudioContext | null>(null);
  function completeSet(ei: number, si: number) {
    if (!draft || draft.isRoutine || draft.id) return;
    const exercise = draft.exercises[ei];
    const next = completeLiveSet(draft, ei, si, Date.now());
    if (next.restTimer && next.restTimer !== draft.restTimer && typeof AudioContext !== "undefined") {
      try {
        restAudio.current ??= new AudioContext();
        void restAudio.current.resume().catch(() => {});
      } catch {
        // The countdown remains available when browser audio is blocked.
      }
    }
    const sets = next.exercises[ei].sets;
    setDraft(next);
    const groupComplete = !exercise.superset_group || next.exercises
      .filter(entry => entry.superset_group === exercise.superset_group)
      .every(entry => canAdvanceExercise(entry.sets));
    if (!canAdvanceExercise(exercise.sets) && canAdvanceExercise(sets)
        && groupComplete && ei < draft.exercises.length - 1) {
      goToExercise(ei + 1);
    }
  }
  function goToExercise(index: number) {
    const heading = document.getElementById(`live-exercise-${index}`);
    heading?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    heading?.focus({ preventScroll: true });
  }
  function setCount(ei: number, count: number) {
    if (!draft) return;
    const existing = draft.exercises[ei].sets;
    if (
      count < existing.length &&
      existing
        .slice(count)
        .some((s) => s.load_kg !== "" || s.reps !== "" || s.rir !== "") &&
      !window.confirm("Remove the extra sets and their entered values?")
    )
      return;
    setDraft(
      (d) =>
        d && {
          ...d,
          exercises: d.exercises.map((e, i) =>
            i !== ei
              ? e
              : {
                  ...e,
                  nextTargets: d.isRoutine ? undefined : e.nextTargets,
                  sets: Array.from(
                    { length: count },
                    (_, j) => e.sets[j] || blank(),
                  ),
                },
          ),
        },
    );
  }
  async function finish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || busy) return;
    setError("");
    try {
      const command = workoutCommand(draft, data.routines);
      setBusy(true);
      if (command.action === "addSession") {
        requestId.current ??= createClientId();
        command.session.id = requestId.current;
        queueWorkout(localStorage, { action: 'addSession', session: { ...command.session, id: requestId.current } });
        if (!discardStoredWorkout()) {
          setLocalDraftError('Workout is queued, but the old draft could not be removed. Do not send a second copy.');
        }
        requestId.current = null;
        setDraft(null);
        setView('Workout log');
        setNotice('');
        refreshPending();
        void syncWorkouts();
        return;
      }
      const result = await trainingRepository.execute(command);
      stateEpoch.current++;
      cacheConfirmed(result);
      setData({
        ...result,
        routines: result.routines || [],
        sessions: result.sessions || [],
      });
      setNotice(
        draft.isRoutine
          ? draft.id
            ? "Routine updated. Previous sessions are unchanged."
            : "Routine saved. You can log it whenever you train."
          : draft.id ? "Workout updated. Analysis queued." : "Workout saved. Analysis queued.",
      );
      if (!draft.isRoutine && !draft.id) discardStoredWorkout();
      requestId.current = null;
      setDraft(null);
      setView(draft.isRoutine ? "My workouts" : "Workout log");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function deleteRoutine() {
    if (!detail || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await trainingRepository.execute({
        action: "deleteRoutine",
        id: detail.id,
      });
      stateEpoch.current++;
      cacheConfirmed(result);
      setData({
        ...result,
        routines: result.routines || [],
        sessions: result.sessions || [],
      });
      setModal(null);
      setDetail(null);
      setNotice("Routine deleted. Completed sessions have been kept.");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  const sessionIndex = useMemo(
    () => indexSessions(data.sessions),
    [data.sessions],
  );
  const orderedRoutines = useMemo(
    () => sortRoutines(data.routines),
    [data.routines],
  );
  function previous(exerciseId: string) {
    return sessionIndex.byExercise
      .get(exerciseId)
      ?.find((s) => s.date <= (draft?.date || ""));
  }
  const totalSets = sessionIndex.totalSets;
  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    try {
      localStorage.setItem("stride-theme-v3", next);
    } catch {}
  };
  const restTimer = draft && !draft.isRoutine && !draft.id ? draft.restTimer : undefined;
  const activeWorkout = Boolean(draft && !draft.isRoutine && !draft.id);
  const navigationItems = [
    { name: "My workouts", label: "Workout", icon: Dumbbell },
    { name: "Home", label: "Home", icon: House },
    { name: "Workout log", label: "History", icon: History },
  ] as const;
  return (
    <div className={"training " + theme + (restTimer ? " has-rest-timer" : "") + (sidebarCollapsed ? " sidebar-collapsed" : "") + (activeWorkout ? " workout-active" : "")}>
      {!activeWorkout && <aside className={"tl-sidebar" + (sidebarCollapsed ? " is-collapsed" : "")}>
        <div className="tl-sidebar-header">
        <a
          className="tl-brand"
          href="/"
          aria-label="Stride home"
          onClick={(e) => {
            e.preventDefault();
            navigate("Home");
          }}
        >
          <img src="/stride-mark.svg" alt="" />
          stride<span>.</span>
        </a>
          <Button
            className="tl-sidebar-toggle"
            aria-label={sidebarCollapsed ? "Expand navigation" : "Collapse navigation"}
            aria-expanded={!sidebarCollapsed}
            aria-controls="stride-main-navigation"
            onClick={() => setSidebarCollapsed(value => !value)}
          ><PanelLeftClose size={20} aria-hidden="true" /></Button>
        </div>
        <nav id="stride-main-navigation" aria-label="Main navigation">
          {navigationItems.map(({ name, label, icon: Icon }) => {
            return <Button
              type="button"
              key={name}
              className={view === name ? "chosen" : ""}
              onClick={() => navigate(name)}
              disabled={busy}
              aria-current={!draft && view === name ? "page" : undefined}
              aria-label={label}
              title={label}
            >
              {view === name && <motion.span
                className="tl-dock-selection"
                aria-hidden="true"
                layoutId={reduceMotion ? undefined : "stride-dock-selection"}
                initial={false}
                transition={reduceMotion ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 22 }}
              />}
              <Icon size={24} aria-hidden="true" />
            </Button>;
          })}
        </nav>
        <div className="tl-side-bottom">
          <ThemeToggle theme={theme} onToggle={toggleTheme} />

        </div>
      </aside>}
      <main className="tl-main">
        <div className="tl-content">
          {activeWorkout && draft ? <ActiveWorkoutHeader
            routine={draft.routine || "Workout"}
            completedSets={draft.exercises.reduce((total, exercise) => total + exercise.sets.filter(set => set.completed).length, 0)}
            totalSets={draft.exercises.reduce((total, exercise) => total + exercise.sets.length, 0)}
            busy={busy}
            onExit={saveWorkoutForLater}
          /> : <div className="tl-heading">
            <div>
              <h1>
                {draft
                  ? draft.isRoutine
                    ? draft.id
                      ? "Edit routine"
                      : "New routine"
                    : draft.id
                      ? "Edit completed workout"
                      : draft.routineId
                      ? draft.routine
                      : "New workout"
                  : view === "My workouts" ? "Workouts" : view === "Home" ? "Training" : view}
              </h1>
            </div>
            {draft ? (
              <Button
                className="tl-button"
                disabled={busy}
                onClick={() => {
                  setPendingView(null);
                  setModal("discard");
                }}
              >
                Cancel entry
              </Button>
            ) : view === "Home" || view === "Progress" ? null : (
              <Button
                className="tl-button"
                disabled={!ready}
                onClick={() => create(undefined, view === "My workouts")}
              >
                {view === "My workouts"
                  ? "Create routine"
                  : "Log without a routine"}
              </Button>
            )}
          </div>}
          {notice && (
            <div className="tl-notice" role="status">
              <span>{notice}</span>
              <Button
                aria-label="Dismiss notification"
                onClick={() => setNotice("")}
              >
                <X size={16} />
              </Button>
            </div>
          )}
          {error && (
            <div className="tl-error" role="alert">
              {error}
              {!ready && <Button onClick={refresh}>Retry</Button>}
            </div>
          )}
          {connectionNotice && <p className="tl-notice" role="status">{connectionNotice}</p>}
          {queueError && <p className="tl-error" role="alert">{queueError}</p>}
          {pendingWorkouts.length > 0 && <section className="tl-exercise" aria-label="Workouts waiting to sync">
            <h2>{syncing ? 'Syncing workouts…' : 'Workouts waiting to sync'}</h2>
            {pendingWorkouts.map(item => <div key={item.command.session.id}>
              <p><strong>{item.command.session.routine}</strong> · {item.command.session.date}</p>
              <p role="status">{item.status === 'attention' ? 'Needs attention. Not confirmed saved on the server.' : 'Saved on this device. Waiting to sync.'}</p>
              {item.status === 'attention' && <><p role="alert">{item.error}</p><Button className="tl-button" disabled={syncing} onClick={() => {
                try { retryPendingWorkout(localStorage, item.command.session.id); refreshPending(); void syncWorkouts(); }
                catch (error) { setQueueError(errorMessage(error)); }
              }}>Retry sync</Button></>}
            </div>)}
          </section>}
          {!draft && recovery.kind === "saved" && <section ref={recoveryPanel} className="tl-exercise" aria-label="Workout in progress">
            <h2>Workout in progress</h2>
            <p>{recovery.value.draft.routine || "Untitled workout"} · {recovery.value.draft.date}</p>
            <p>Saved on this device. Not sent.</p>
            <div className="tl-routine-actions">
              <Button className="tl-button lime" onClick={resumeWorkout}>Resume workout</Button>
              <Button className="tl-button" onClick={discardStoredWorkout}>Discard draft</Button>
            </div>
          </section>}
          {!draft && recovery.kind === "invalid" && <section ref={recoveryPanel} className="tl-error" role="alert">
            <p>{recovery.message}</p>
            <Button className="tl-button" onClick={discardStoredWorkout}>Discard draft</Button>
          </section>}
          {!draft && recovery.kind === "unavailable" && <p className="tl-error" role="alert">{recovery.message}</p>}
          {localDraftStatus === "error" && <p className="tl-error" role="alert">{localDraftError}</p>}
          {!ready ? (
            <div className="tl-empty">Loading your workout log…</div>
          ) : draft ? (
            <form id={activeWorkout ? "active-workout-form" : undefined} onSubmit={finish} aria-busy={busy}>
              <fieldset disabled={busy} className="tl-form-fields">
                {!activeWorkout && (draft.isRoutine || draft.id || !draft.routineId) && <div className="tl-entry-meta">
                  <label>
                    Workout name
                    <input
                      autoFocus={!draft.routineId || draft.isRoutine}
                      readOnly={!!draft.routineId && !draft.isRoutine}
                      required
                      maxLength={80}
                      placeholder="e.g. Workout B: Arms"
                      value={draft.routine}
                      onChange={(e) =>
                        setDraft({ ...draft, routine: e.target.value })
                      }
                    />
                  </label>
                  {!draft.isRoutine && (
                    <label>
                      Date completed
                      <input
                        autoFocus={!!draft.routineId}
                        type="date"
                        required
                        max={today()}
                        value={draft.date}
                        onInput={(e) => {
                          const date = e.currentTarget.value;
                          setDraft((d) => d && { ...d, date });
                        }}
                        onChange={(e) =>
                          setDraft({ ...draft, date: e.target.value })
                        }
                      />
                    </label>
                  )}
                </div>}
                {!activeWorkout && <div className="tl-section-title">
                  <h2>
                    {draft.isRoutine
                      ? "Exercises in this routine"
                      : "Exercises"}{" "}
                    <span>{draft.exercises.length}</span>
                  </h2>
                </div>}
                {!draft.exercises.length && (
                  <div className="tl-empty">
                    <h3>No exercises yet</h3>

                    <Button
                      type="button"
                      className="tl-button lime"
                      onClick={() => {
                        setActionExerciseId(null);
                        setSearch("");
                        setModal("exercise");
                      }}
                    >
                      Add exercise
                    </Button>
                  </div>
                )}
                <div className="tl-log-grid">
                  {draft.exercises.map((ex, ei) => {
                    const plan = currentPrescription(ex);
                    const planSummary = [plan.reps, plan.rir].filter(Boolean).join(", ");
                    const prev = previous(ex.exerciseId),
                      last = prev?.exercises.find(
                        (e) => e.exerciseId === ex.exerciseId,
                      );
                    return (
                      <article className={`tl-exercise ${!draft.isRoutine && !draft.id ? "tl-live-exercise" : ""}`} key={ex.exerciseId}>
                        <div className="tl-ex-heading">
                          {!activeWorkout && <span className="tl-number">
                            {String(ei + 1).padStart(2, "0")}
                          </span>}
                          <div>
                            <h2 id={`live-exercise-${ei}`} tabIndex={-1}>{exerciseLabel(ex.name)}{equipmentOf(ex) !== "unknown" && ` (${equipmentLabels[equipmentOf(ex)]})`}</h2>
                            {!activeWorkout && <p>
                              {ex.muscle}. {englishConvention(ex.load_convention)}
                              {draft.isRoutine && ex.targetRirMin !== undefined && <>. Target RIR {ex.targetRirMin}–{ex.targetRirMax}</>}
                              {draft.isRoutine && ex.restSeconds && <>. Rest {ex.restSeconds / 60} min</>}
                            </p>}
                            {draft.isRoutine && ex.nextTargets && <p>Approved target: {ex.nextTargets.map((s, i) => `S${i + 1}: ${s.load_kg} kg × ${s.reps}`).join(' · ')}.</p>}

                          </div>
                          <Button type="button" className="tl-close tl-exercise-actions"
                            aria-label={`Options for ${ex.name}`}
                            onClick={() => {
                              setActionExerciseId(ex.exerciseId);
                              setError("");
                              setModal("exerciseActions");
                            }}>
                            <MoreHorizontal size={20} />
                          </Button>
                        </div>
                        {draft.isRoutine && <SupersetControl draft={draft} exerciseId={ex.exerciseId} onChange={setDraft}/>}

                        {!draft.isRoutine && !draft.id && (
                          <section className="tl-prescription" aria-label={`${plan.referenceDate ? "Last session" : plan.targets.length ? "Approved target" : "Planned workout"} for ${ex.name}`}>
                            <h3>{plan.referenceDate ? "Last session" : plan.targets.length ? "Approved target" : "Planned workout"}</h3>
                            {plan.targets.length ? (
                              <strong>{plan.targets[0]}</strong>
                            ) : <strong>No load set</strong>}
                            <div className="tl-prescription-footer">
                              <RestTimerControl valueSeconds={ex.restSeconds} onChange={seconds => {
                                setDraft(current => current && ({
                                  ...current,
                                  exercises: current.exercises.map((entry, index) => index === ei
                                    ? { ...entry, restSeconds: seconds }
                                    : entry),
                                }));
                              }} />
                              {planSummary && <p>{planSummary}</p>}
                            </div>

                          </section>
                        )}
                        {!draft.isRoutine && <fieldset className="tl-preparation" aria-label={`Preparation for ${ex.name}`}>
                          <SupersetControl draft={draft} exerciseId={ex.exerciseId} onChange={setDraft}/>
                          {([['warmup_done', 'Warm-up'], ['preparation_done', 'Preparation sets']] as const).map(([field, label]) => <details key={field}>
                            <summary title={`${label}${ex[field] === undefined ? '' : ex[field] ? ': Done' : ': Not done'}`}>{ex[field] === undefined ? '+ ' : ''}{field === 'preparation_done' ? 'Preparation' : label}{ex[field] !== undefined && `: ${ex[field] ? 'Done' : 'Not done'}`}</summary>
                            <label><span className="tl-preparation-label">Status</span>
                            <select aria-label={`${label} for ${ex.name}`} value={ex[field] === undefined ? '' : ex[field] ? 'yes' : 'no'}
                              onChange={event => {
                                const value = event.target.value;
                                setDraft(current => current && ({ ...current, exercises: current.exercises.map((entry, i) => {
                                  if (i !== ei) return entry;
                                  const updated = { ...entry };
                                  if (value === '') delete updated[field];
                                  else updated[field] = value === 'yes';
                                  return updated;
                                }) }));
                              }}>
                              <option value="">Not recorded</option><option value="yes">Done</option><option value="no">Not done</option>
                            </select>
                          </label></details>)}
                        </fieldset>}
                        {!draft.isRoutine && draft.id && (
                          <div className="tl-last">
                            <span>
                              {last ? (
                                <>
                                  Last session · {displayDate(prev!.date)}
                                  <br />
                                  <strong>
                                    {last.sets
                                      .map(
                                        (s) =>
                                          `${s.load_kg} kg × ${s.reps}${s.rir === null ? "" : ` · RIR ${s.rir}`}`,
                                      )
                                      .join(" / ")}
                                  </strong>
                                </>
                              ) : (
                                "No previous entry for this exercise yet."
                              )}
                            </span>
                          </div>
                        )}
                        {draft.isRoutine ? (
                          <PlannedExerciseFields exercise={ex}
                            onChange={update => setDraft(current => current && ({ ...current,
                              exercises: current.exercises.map(entry => entry.exerciseId === ex.exerciseId ? update(entry) : entry),
                            }))}
                            onSetCount={count => setCount(ei, count)} />
                        ) : (
                          <WorkoutSetEditor exercise={ex} isEditing={Boolean(draft.id)}
                            canUndo={removedSet?.draftKey === draftKey && removedSet.exerciseId === ex.exerciseId}
                            onUpdate={(index, field, value) => updateSet(ei, index, field, value)}
                            onComplete={index => completeSet(ei, index)}
                            onRemove={index => removeSet(ei, index)} onUndo={undoRemoveSet}
                            onAdd={() => setCount(ei, ex.sets.length + 1)} />
                        )}
                      </article>
                    );
                  })}
                </div>
                {draft.exercises.length > 0 && (
                  <Button
                    type="button"
                    className="tl-button tl-add-ex"
                    disabled={draft.exercises.length >= 30}
                    onClick={() => {
                      setActionExerciseId(null);
                      setSearch("");
                      setModal("exercise");
                    }}
                  >
                    Add exercise
                  </Button>
                )}
                {!draft.isRoutine && (
                  <CardioFields entries={draft.cardio ?? []} onChange={cardio => setDraft({ ...draft, cardio })}/>
                )}
                {!draft.isRoutine && (
                  <label className="tl-notes">
                    Workout notes
                    <textarea
                      maxLength={50000}
                      rows={3}
                      placeholder="Optional"
                      value={draft.notes}
                      onChange={(e) =>
                        setDraft({ ...draft, notes: e.target.value })
                      }
                    />
                  </label>
                )}
                {error && (
                  <div className="tl-error" role="alert">
                    {error} Your changes have not been saved. Please correct the issue and try again.
                  </div>
                )}
                {!activeWorkout && <div className="tl-save-row">
                  {!activeWorkout && <span>
                    {draft.exercises.reduce((n, e) => n + e.sets.filter(set => set.set_type !== 'warmup').length, 0)}{" "}
                    sets across {draft.exercises.length} exercises{" "}
                    {draft.isRoutine
                      ? ". Saved for future sessions."
                      : ". Bodyweight exercises use 0 kg."}
                  </span>}
                  <MorphButton
                    type="submit"
                    disabled={busy || !draft.exercises.length}
                    aria-busy={busy}
                  >
                    {busy
                      ? "Saving…"
                      : draft.isRoutine
                        ? draft.id
                          ? "Save changes"
                          : "Save routine"
                        : draft.id ? "Save changes" : "Send"}
                  </MorphButton>
                </div>}
              </fieldset>
            </form>
          ) : view === "Home" ? (
            <HomeDashboard
              sessions={data.sessions}
              referenceDay={today()}
              latestSession={sessionIndex.sorted[0]}
              onChooseWorkout={() => navigate("My workouts")}
              onLogWorkout={() => create()}
              onOpenHistory={() => navigate("Workout log")}
            />
          ) : view === "Workout log" ? (
            <>
              <ReviewInbox visible={!draft} onPlanChange={refresh} />
              <div className="tl-summary">
                <span>
                  <strong>{data.sessions.length}</strong> workouts completed
                </span>
                <span>
                  <strong>{totalSets}</strong> sets logged
                </span>

              </div>
              {!data.sessions.length ? (
                <div className="tl-empty">
                  <h2>No workouts yet</h2>
                  <Button className="tl-button lime" onClick={() => create()}>
                    Create workout
                  </Button>
                </div>
              ) : (
                sessionIndex.sorted.map((s) => (
                  <div className="tl-history-row tl-history-session" key={s.id}>
                  <Button
                    className="tl-session-open"
                    aria-label={`View or edit ${s.routine}, ${s.date}`}
                    onClick={() => {
                      setDetail(s);
                      setModal("detail");
                    }}
                  >
                    <div>
                      <strong>{s.routine}</strong>
                      <span>
                        {s.exercises.length} exercises ·{" "}
                        {s.exercises.reduce((n, e) => n + e.sets.filter(set => set.set_type !== 'warmup').length, 0)}{" "}
                        sets
                      </span>
                    </div>
                    <ChevronRight size={18} />
                  </Button>
                  <div className="tl-session-date-actions">
                    <time dateTime={s.date}>{displayDate(s.date)}</time>
                  </div>
                  <CopySessionButton session={s} routine={data.routines.find(routine => routine.id === s.routineId)} compact />
                  </div>
                ))
              )}
            </>
          ) : view === "My workouts" ? (
            <>
              {!data.routines.length && (
                <div className="tl-empty">
                  <h2>No routines yet</h2>
                  <Button
                    className="tl-button lime"
                    onClick={() => create(undefined, true)}
                  >
                    Create routine
                  </Button>
                </div>
              )}
              <div className="tl-routines tl-add-ex">
                {orderedRoutines.map((r) => {
                  const logs = sessionIndex.byRoutine.get(r.id) || [];
                  return (
                    <article className="tl-routine" key={r.id}>
                      <div className="tl-routine-heading">
                        <div>
                          <h2>{r.name}</h2>
                        </div>
                        <details className="tl-routine-menu">
                          <summary aria-label={`Options for ${r.name}`}>
                            <MoreHorizontal size={20} />
                          </summary>
                          <div className="tl-routine-menu-items">
                            <Button onClick={(event) => {
                              event.currentTarget.closest("details")?.removeAttribute("open");
                              create(r, true);
                            }}>Edit routine</Button>
                            <Button className="tl-delete-routine" onClick={(event) => {
                              event.currentTarget.closest("details")?.removeAttribute("open");
                              setDetail(r);
                              setError("");
                              setModal("deleteRoutine");
                            }}>Delete routine</Button>
                          </div>
                        </details>
                      </div>
                      <p>
                        {r.exercises.length} exercises ·{" "}
                        {r.exercises.reduce((n, e) => n + e.sets, 0)} sets
                      </p>
                      <div className="tl-routine-list">
                      <ul
                        aria-label={`Exercises in ${r.name}`}
                      >
                        {r.exercises.map((e) => (
                          <li key={e.exerciseId}>
                            <span className="tl-movement-name">
                              {exerciseLabel(describe(e).name)}{equipmentOf(e) !== "unknown" && ` (${equipmentLabels[equipmentOf(e)]})`}
                            </span>
                            <span className="tl-movement-target">
                              {e.sets} sets · {e.minReps}–{e.maxReps} reps
                            </span>
                          </li>
                        ))}
                      </ul>
                      </div>
                      <p className="tl-routine-history">
                        {logs.length
                          ? `Last workout · ${displayDate(logs[0].date)}`
                          : "Not logged yet"}
                      </p>
                      <div className="tl-routine-actions">
                        <Button
                          className="tl-button routine-start"
                          onClick={() => create(r)}
                        >
                          Start workout
                        </Button>
                      </div>
                    </article>
                  );
                })}
              </div>
            </>
          ) : (
            <Suspense fallback={<p role="status">Loading charts…</p>}><ProgressDashboard sessions={data.sessions} referenceDay={today()} /></Suspense>
          )}

        </div>
      </main>
      {restTimer && <RestTimer key={restTimer.endsAt} timer={restTimer} audio={restAudio.current}
        onDismiss={() => setDraft(current => current?.restTimer === restTimer ? { ...current, restTimer: undefined } : current)} />}
      <dialog
        ref={dialog}
        aria-labelledby="tl-dialog-title"
        className={"tl-dialog " + theme}
        onCancel={(e) => {
          if (busy) e.preventDefault();
          else {
            setActionExerciseId(null);
            setModal(null);
          }
        }}
      >
        <div className="tl-dialog-head">
          <div>
            <h2 id="tl-dialog-title">
              {modal === "exercise"
                ? actionExercise ? `Replace ${exerciseLabel(actionExercise.name)}` : "Add an exercise"
                : modal === "exerciseActions"
                  ? actionExercise ? exerciseLabel(actionExercise.name) : "Exercise options"
                : modal === "detail"
                  ? (detail && ("routine" in detail ? detail.routine : detail.name))
                  : modal === "deleteRoutine"
                    ? `Delete ${(detail && ("routine" in detail ? detail.routine : detail.name))}?`
                    : "Discard this entry?"}
            </h2>
          </div>
          <Button
            className="tl-close"
            disabled={busy}
            aria-label="Close dialog"
            onClick={() => {
              setActionExerciseId(null);
              setModal(null);
            }}
          >
            <X size={20} />
          </Button>
        </div>
        {modal === "exerciseActions" && actionExercise && actionExerciseIndex >= 0 ? (
          <div className="tl-exercise-actions-dialog">
            <Button className="tl-button" onClick={() => {
              setSearch("");
              setModal("exercise");
            }}>Replace exercise</Button>
            <Button className="tl-button tl-delete-exercise" onClick={() => removeExercise(actionExerciseIndex)}>Delete exercise</Button>
            <section className="tl-exercise-reorder" aria-label={`Reorder ${actionExercise.name}`}>
              <span>Reorder exercise</span>
              <div>
                <Button type="button" className="tl-button" disabled={actionExerciseIndex === 0}
                  aria-label={`Move ${actionExercise.name} up`} title="Move up"
                  onClick={() => setDraft(current => current && moveDraftExercise(current, actionExercise.exerciseId, -1))}>
                  <ArrowUp size={18} />
                </Button>
                <Button type="button" className="tl-button" disabled={actionExerciseIndex === (draft?.exercises.length ?? 0) - 1}
                  aria-label={`Move ${actionExercise.name} down`} title="Move down"
                  onClick={() => setDraft(current => current && moveDraftExercise(current, actionExercise.exerciseId, 1))}>
                  <ArrowDown size={18} />
                </Button>
              </div>
            </section>
          </div>
        ) : modal === "deleteRoutine" ? (
          <>
            <p>
              This removes the saved routine. Completed sessions and progress
              charts will be kept.
            </p>
            {error && (
              <p role="alert" className="tl-error">
                {error}
              </p>
            )}
            <div className="tl-dialog-actions">
              <Button
                className="tl-button"
                disabled={busy}
                onClick={() => setModal(null)}
              >
                Keep routine
              </Button>
              <Button
                className="tl-button"
                disabled={busy}
                onClick={deleteRoutine}
              >
                {busy ? "Deleting…" : "Delete routine"}
              </Button>
            </div>
          </>
        ) : modal === "discard" ? (
          <>
            <p>
              Your changes have not been saved. Leaving will discard this entry.
            </p>
            {localDraftStatus === "error" && <p role="alert" className="tl-error">{localDraftError}</p>}
            <div className="tl-dialog-actions">
              <Button className="tl-button" onClick={() => setModal(null)}>
                Keep editing
              </Button>
              <Button
                className="tl-button lime"
                onClick={() => {
                  if (draft && !draft.isRoutine && !draft.id && !discardStoredWorkout()) return;
                  requestId.current = null;
                  setDraft(null);
                  setModal(null);
                  if (pendingView) setView(pendingView);
                  setPendingView(null);
                }}
              >
                Discard entry
              </Button>
            </div>
          </>
        ) : modal === "exercise" ? (
          <>
            <label>
              Exercise name
              <input
                autoFocus
                placeholder="Search or enter any exercise"
                maxLength={80}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <div className="tl-library-list">
              {filtered
                .filter((e) => !draft?.exercises.some((d) => d.exerciseId === e.id))
                .map((e) => (
                  <Button
                    key={e.id}
                    type="button"
                    className="tl-library-row"
                    onClick={() => addExercise(e)}
                  >
                    <span>
                      <strong>{exerciseLabel(e.name)}</strong>
                      <small>
                        {e.muscle} · {equipmentLabels[equipmentOf(e)]}
                      </small>
                    </span>
                    <Plus size={17} />
                  </Button>
                ))}
            </div>
            {search.trim() &&
              !library.some(
                (e) => e.name.toLowerCase() === search.trim().toLowerCase(),
              ) && (
                <div className="tl-custom">
                  <h3>Add “{search.trim()}”</h3>

                  <label>
                    Muscle group
                    <select
                      value={muscle}
                      onChange={(e) => setMuscle(e.target.value)}
                    >
                      {groups.map((g) => (
                        <option key={g}>{g}</option>
                      ))}
                    </select>
                  </label>
                  <label>Equipment<select value={customEquipment} onChange={event => { if (isEquipment(event.target.value)) { setCustomEquipment(event.target.value); setLoad(event.target.value === "dumbbell" ? "Weight per dumbbell" : event.target.value === "cable" ? "Displayed cable stack load" : "Not specified"); } }}>
                    {Object.entries(equipmentLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                  </select></label>
                  <label>
                    Weight convention
                    <select
                      value={load}
                      onChange={(e) => setLoad(e.target.value)}
                    >
                      {[
                        "Not specified",
                        "Displayed cable stack load",
                        "Total loaded plates (both sides)",
                        "Plates per side",
                        "Total weight",
                        "Weight per dumbbell",
                        "Weight per side",
                        "Displayed machine load",
                        "Added weight (bodyweight = 0 kg)",
                      ].map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </label>
                  <Button
                    className="tl-button lime"
                    onClick={() =>
                      addExercise({
                        id: "custom-" + createClientId(),
                        name: search.trim(),
                        muscle,
                        load_convention: load,
                        equipment: customEquipment,
                      })
                    }
                  >
                    Add custom exercise
                  </Button>
                </div>
              )}
          </>
        ) : modal === "detail" && detail && "date" in detail ? (
          <div className="tl-details">
            <div className="tl-session-date-actions">
              <time dateTime={detail.date}>{displayDate(detail.date)}</time>
              <CopySessionButton session={detail} routine={data.routines.find(routine => routine.id === detail.routineId)} />
            </div>
            {detail.exercises.map((raw) => {
              const e = describe(raw);
              return (
                <section key={e.exerciseId}>
                  <h3>{exerciseLabel(e.name)}</h3>
                  <p>
                    {e.muscle}. {englishConvention(e.load_convention)}. {e.sets.length} completed sets.
                    {e.superset_group && <> Superset with {detail.exercises.filter(entry => entry.exerciseId !== e.exerciseId && entry.superset_group === e.superset_group).map(entry => entry.name).join(' + ')}.</>}
                  </p>
                  {(e.warmup_done !== undefined || e.preparation_done !== undefined) && <p>
                    Warm-up: {e.warmup_done === undefined ? 'Not recorded' : e.warmup_done ? 'Done' : 'Not done'}. Preparation sets: {e.preparation_done === undefined ? 'Not recorded' : e.preparation_done ? 'Done' : 'Not done'}.
                  </p>}
                  {e.sets.map((s, i) => (
                    <div key={i}>
                      <span>Set {i + 1}{s.set_type && s.set_type !== 'working' ? ` · ${setTypeLabel(s.set_type)}` : ''}</span>
                      <strong>
                        {s.load_kg} kg × {s.reps} reps
                      </strong>
                      <span>RIR {s.rir ?? "—"}</span>
                    </div>
                  ))}
                </section>
              );
            })}
            {!!detail.cardio?.length && <section aria-label="Recorded cardio"><h3>Cardio</h3>
              {detail.cardio.map((entry, i) => <p key={i}>{entry.modality}, {entry.duration_seconds / 60} min
                {entry.distance_km !== undefined && <>, {entry.distance_km} km</>}
                {entry.speed_kmh !== undefined && <>, {entry.speed_kmh} km/h</>}
                {entry.incline_percent !== undefined && <>, {entry.incline_percent}% incline</>}
              </p>)}
            </section>}
            {detail.notes && <p className="tl-note-text">{detail.notes}</p>}
            <div className="tl-dialog-actions">
              <Button className="tl-button lime" onClick={() => editSession(detail)}>
                Edit workout log
              </Button>
              <Button
                className="tl-button"
                onClick={() => create({ ...detail, id: "" })}
              >
                Log another workout like this
              </Button>
            </div>
          </div>
        ) : null}
      </dialog>
    </div>
  );
}
