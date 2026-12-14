# Proposal justifications

New exercise and full-plan proposals carry a `justification` snapshot. It contains the confirmed goal and profile version, supporting execution records, calculations produced by Python, and explicit uncertainties. The model cannot supply these factual fields.

The proposal keeps the existing `reason` separately. A model hypothesis remains a hypothesis. Recording a goal does not establish that a proposed change will achieve it.

## Data flow

1. `planning.candidates` computes exercise options from recorded sets and prescription rules.
2. `coach_review.validate_review` checks full-plan proposals against existing evidence and numeric restrictions.
3. `review_presentation.proposal_justification` builds the explanation from the same saved input snapshot. It includes only changed exercises and matching routine/load conventions, with at most the current and preceding supporting exposure per exercise. Unknown RIR stays unknown. Future and same-day historical entries are excluded.
4. The existing proposal JSON stores this snapshot. No SQLite schema change is required.
5. `ProposalCard` shows the goal, calculated basis, supporting sets and uncertainty before the approval controls.

Different loads, series counts or exercise positions prevent an equivalent-work repetition comparison. Planned targets and rest adjustments are explicitly distinguished from completed work. Planned series across all routines are not presented as weekly completed volume.

## Approval and compatibility

Generating an explanation changes neither completed sessions nor the current routine. Approval, rejection, stale detection and undo continue through the existing decision flow. References do not establish an optimal individual prescription.

Previously saved proposals keep their original presentation. There is no automatic rewrite or retrospective analysis of personal records. New explanations appear on newly generated proposals after the backend loads this code.

## Verification

Run the targeted presentation tests from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_proposal_justification.py -v
```

From `frontend`, run `node scripts/test-e2e.mjs` with Chrome installed and Node on PATH. The existing isolated fixture verifies the displayed goal, exact supporting sets, calculated text, and explicit approval before checking persistence and reload. Its model responses are simulated. It does not evaluate real Ollama judgment or physical iPhone behavior.
