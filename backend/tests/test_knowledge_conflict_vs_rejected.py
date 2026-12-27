"""RC-5B — conflitto reale e rifiuto di validazione sono stati DIVERSI.

`detect_knowledge_state` classificava `rejected` insieme a `conflicting` in un
unico contatore (`conflicting_candidates`), e il testo del rifiuto derivava dal
solo LIVELLO (`LEVEL_ACQUIRED_STATEMENTS` / `LEVEL_DESCRIPTIONS`). Effetti
osservati sul runtime reale: soggetti con soli candidati respinti descritti come
"Conoscenza in conflitto", e rifiuti che dichiaravano "Esistono candidati in
attesa di validazione" con zero candidati `pending`.

Contratto verificato qui (un candidato respinto non è un conflitto e non è
un'attesa):

  1. solo `rejected`        → nessun conflitto, nessuna attesa dichiarata;
  2. solo `conflicting`     → il conflitto è riconosciuto, astensione motivata;
  3. solo `pending`         → l'attesa di validazione è dichiarata;
  4. zero `pending`         → MAI una dichiarazione di attesa, in nessun testo;
  5. `validated` + `rejected` → nessun conflitto dedotto dal rifiuto;
  6. `conflicting` + altri  → il conflitto reale è preservato;
  7. decisione e testo      → coerenti fra loro e con i conteggi;
  8. il contratto già certificato in `test_knowledge_explanation.py`
     (`test_conflict_from_conflicting_candidates`) resta valido.

Le fixture sono quelle del contratto già presente nel repository
(`test_knowledge_explanation.py`): fake minimi che espongono esattamente la
superficie letta da `detect_knowledge_state` (`all()`, `get_facts()`, `edges`).
Gli stati usano le COSTANTI REALI del producer (`core.candidate_knowledge`), non
stringhe letterali, così una rinomina del producer è rilevata qui.

Il modulo è di sola lettura: non tocca CandidateStore, Knowledge Graph, soglie o
pipeline di acquisizione.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
)
from core.cognitive_state_model import (
    LEVEL_ACQUIRED_STATEMENTS,
    KnowledgeLevel,
    level_has_knowledge,
)
from core.knowledge_explanation import (
    CONFLICT_ACQUIRED_STATEMENT,
    CONFLICT_STATE_DESCRIPTION,
    NO_PENDING_CANDIDATES_STATEMENT,
    acquisition_statement,
    build_refusal_answer,
    detect_knowledge_state,
    state_description,
)

CONCEPT = "python"
# Le due affermazioni che NON devono mai comparire senza candidati `pending`:
# una viene dalla dichiarazione "non ancora conoscenza", l'altra dalla
# descrizione del livello (entrambe funzione del solo livello).
FALSE_PENDING_STATEMENT = "Esistono candidati in attesa di validazione"
FALSE_PENDING_DESCRIPTION = "Esistono candidati o ipotesi in attesa di validazione"
PENDING_MARKER = "in attesa di validazione"


@dataclass
class FakeCandidate:
    subject: str = ""
    predicate: str = ""
    object: str = ""
    state: str = STATE_PENDING


@dataclass
class FakeCandidateStore:
    items: list = field(default_factory=list)

    def all(self):
        return self.items


@dataclass
class FakeAcquisition:
    candidates: FakeCandidateStore


@dataclass
class FakeKG:
    facts: list = field(default_factory=list)
    edges: list = field(default_factory=list)

    def get_facts(self):
        return self.facts


def _candidate(state: str, object: str = "linguaggio di programmazione"):
    return FakeCandidate(CONCEPT, "has_property", object, state)


def _status(*states: str, confidence: float = 0.0):
    """Stato di conoscenza per un concetto con candidati negli stati dati."""
    acq = FakeAcquisition(FakeCandidateStore([
        _candidate(state, object=f"valore {i}") for i, state in enumerate(states)
    ]))
    return detect_knowledge_state(
        router_result={"confidence": confidence},
        acquisition=acq,
        kg=None,
        memory_items=None,
        concepts=[CONCEPT],
    )


# ── 1. Solo `rejected`: nessun falso conflitto ──────────────────────────────

class TestRejectedIsNotAConflict:

    def test_rejected_only_is_not_classified_as_conflict(self):
        status = _status(STATE_REJECTED)
        assert status.state == "candidate"
        assert status.state != "conflict"
        assert status.conflicting_candidates == 0
        assert status.rejected_candidates == 1
        assert status.candidates == 1

    def test_rejected_only_keeps_conflict_counters_separate(self):
        status = _status(STATE_REJECTED, STATE_REJECTED, STATE_REJECTED)
        assert status.conflicting_candidates == 0
        assert status.rejected_candidates == 3
        assert status.pending_candidates == 0
        assert status.validated_facts == 0

    def test_rejected_only_does_not_motivate_a_conflict(self):
        status = _status(STATE_REJECTED)
        assert status.block_reason != "fonti_in_conflitto"
        text = build_refusal_answer(status, topic=CONCEPT)
        assert "Conoscenza in conflitto" not in text
        assert "in conflitto tra loro" not in text

    def test_rejected_only_declares_the_rejection_in_the_evidence(self):
        """Il totale "Candidati: 1" da solo lascerebbe credere a un'attesa."""
        text = build_refusal_answer(_status(STATE_REJECTED), topic=CONCEPT)
        assert "Candidati: 1" in text
        assert "Candidati rifiutati in validazione: 1" in text
        assert "Candidati in conflitto" not in text


# ── 2/6/8. Conflitto reale: riconosciuto e preservato ───────────────────────

class TestRealConflictIsPreserved:

    def test_conflicting_only_is_a_conflict(self):
        status = _status(STATE_CONFLICTING, STATE_CONFLICTING)
        assert status.state == "conflict"
        assert status.conflicting_candidates == 2
        assert status.rejected_candidates == 0
        assert status.decision == "cannot_answer"
        assert status.block_reason == "fonti_in_conflitto"

    def test_conflict_survives_alongside_other_states(self):
        """`conflicting` insieme a `validated` e `rejected`: il conflitto
        reale non viene diluito dagli altri stati."""
        status = _status(STATE_CONFLICTING, STATE_VALIDATED, STATE_REJECTED)
        assert status.state == "conflict"
        assert status.conflicting_candidates == 1
        assert status.rejected_candidates == 1
        assert status.validated_facts == 1
        assert status.decision == "cannot_answer"
        assert status.block_reason == "fonti_in_conflitto"
        text = build_refusal_answer(status, topic=CONCEPT)
        assert "Conoscenza in conflitto" in text
        assert "Candidati in conflitto: 1" in text
        assert "Candidati rifiutati in validazione: 1" in text
        assert "in conflitto tra loro" in text

    def test_certified_conflict_contract_is_unchanged(self):
        """Replica del contratto di
        `test_knowledge_explanation.py::test_conflict_from_conflicting_candidates`:
        due candidati realmente `conflicting` producono ancora lo stato
        conflitto con il conteggio e il motivo attesi."""
        status = _status(STATE_CONFLICTING, STATE_CONFLICTING)
        assert status.state == "conflict"
        assert status.conflicting_candidates == 2
        assert status.block_reason == "fonti_in_conflitto"

    def test_producer_state_constants_are_the_recognised_ones(self):
        """Lo stato scritto dal KAE per un conflitto reale è `conflicting`; il
        rifiuto è `rejected`: sono costanti reali del producer, non letterali
        duplicati nel test."""
        assert STATE_CONFLICTING != STATE_REJECTED
        assert _status(STATE_CONFLICTING).state == "conflict"
        assert _status(STATE_REJECTED).state != "conflict"


# ── 3. Solo `pending`: l'attesa è dichiarata ────────────────────────────────

class TestPendingIsDeclared:

    def test_pending_only_declares_the_awaiting_validation(self):
        status = _status(STATE_PENDING, STATE_PENDING)
        assert status.state == "candidate"
        assert status.pending_candidates == 2
        assert status.rejected_candidates == 0
        assert status.block_reason == "validazione_incompleta"
        text = build_refusal_answer(status, topic=CONCEPT)
        assert FALSE_PENDING_STATEMENT in text
        assert "in attesa di validazione" in text

    def test_pending_and_rejected_together_still_declare_the_pending(self):
        status = _status(STATE_PENDING, STATE_REJECTED)
        assert status.state == "candidate"
        assert status.pending_candidates == 1
        assert status.rejected_candidates == 1
        assert status.conflicting_candidates == 0
        assert FALSE_PENDING_STATEMENT in build_refusal_answer(status, topic=CONCEPT)


# ── 4. Zero `pending`: nessuna dichiarazione di attesa, in nessun testo ─────

class TestNoFalsePendingClaim:

    def test_zero_pending_never_claims_awaiting_validation(self):
        status = _status(STATE_REJECTED)
        assert status.pending_candidates == 0
        surfaces = {
            "explanation": status.explanation,
            "state_description": status.to_dict()["state_description"],
            "knowledge_acquisition": status.to_dict()["knowledge_acquisition"],
            "refusal_answer": build_refusal_answer(status, topic=CONCEPT),
            "consolidation_steps": " ".join(status.consolidation_steps),
        }
        for name, text in surfaces.items():
            assert FALSE_PENDING_STATEMENT not in text, name
            assert FALSE_PENDING_DESCRIPTION not in text, name

    def test_zero_pending_uses_the_honest_acquisition_statement(self):
        status = _status(STATE_REJECTED)
        assert status.to_dict()["knowledge_acquisition"] == NO_PENDING_CANDIDATES_STATEMENT
        assert PENDING_MARKER not in status.to_dict()["knowledge_acquisition"]

    def test_zero_pending_consolidation_step_is_the_useful_one(self):
        status = _status(STATE_REJECTED)
        steps = " ".join(status.consolidation_steps)
        assert "Attendere la validazione" not in steps
        # "Ripetere la domanda dopo la validazione" presuppone una validazione
        # in corso: senza candidati `pending` non ha antecedente.
        assert "Ripetere la domanda dopo la validazione" not in steps
        assert PENDING_MARKER not in steps
        assert "Nessun candidato risulta pendente" in steps

    def test_pending_case_keeps_the_full_consolidation_ladder(self):
        """Contro-prova: con candidati `pending` reali la scala di
        consolidamento resta quella certificata."""
        steps = " ".join(_status(STATE_PENDING).consolidation_steps)
        assert "Attendere la validazione dei candidati in attesa." in steps
        assert "Ripetere la domanda dopo la validazione." in steps
        assert "Nessun candidato risulta pendente" not in steps

    def test_pending_case_keeps_the_original_statement(self):
        """Contro-prova: con candidati `pending` reali la dichiarazione
        originale del livello CANDIDATE è ancora quella mostrata (nessuna
        rimozione indiscriminata del contratto)."""
        status = _status(STATE_PENDING)
        assert (status.to_dict()["knowledge_acquisition"]
                == LEVEL_ACQUIRED_STATEMENTS[KnowledgeLevel.CANDIDATE.value])
        assert status.to_dict()["knowledge_acquisition"] == FALSE_PENDING_STATEMENT + ": la conoscenza non è ancora acquisita."


# ── 5. `validated` + `rejected`: nessun conflitto, conoscenza disponibile ───

class TestValidatedPlusRejected:

    def test_validated_with_rejected_is_not_a_conflict(self):
        status = _status(STATE_VALIDATED, STATE_REJECTED)
        assert status.state == "validated"
        assert status.level == KnowledgeLevel.VALIDATED.value
        assert status.conflicting_candidates == 0
        assert status.rejected_candidates == 1
        assert status.validated_facts == 1
        assert status.decision == "can_answer"
        assert status.block_reason == ""

    def test_validated_with_rejected_does_not_motivate_a_conflict(self):
        status = _status(STATE_VALIDATED, STATE_REJECTED)
        text = build_refusal_answer(status, topic=CONCEPT)
        assert "Conoscenza in conflitto" not in text
        assert "in conflitto tra loro" not in text

    def test_validated_with_conflicting_is_still_a_conflict(self):
        """Contro-prova: con un conflitto reale la conoscenza validata NON
        sblocca la risposta."""
        status = _status(STATE_VALIDATED, STATE_CONFLICTING)
        assert status.state == "conflict"
        assert status.decision == "cannot_answer"
        assert status.block_reason == "fonti_in_conflitto"


# ── 7. Coerenza fra stato, decisione e testo ───────────────────────────────

# (nome, stati dei candidati, attese)
MATRIX = [
    ("rejected", (STATE_REJECTED,),
     dict(state="candidate", decision="cannot_answer", conflicting=0, rejected=1,
          pending=0, validated=0)),
    ("rejected_x3", (STATE_REJECTED, STATE_REJECTED, STATE_REJECTED),
     dict(state="candidate", decision="cannot_answer", conflicting=0, rejected=3,
          pending=0, validated=0)),
    ("conflicting", (STATE_CONFLICTING, STATE_CONFLICTING),
     dict(state="conflict", decision="cannot_answer", conflicting=2, rejected=0,
          pending=0, validated=0)),
    ("pending", (STATE_PENDING,),
     dict(state="candidate", decision="cannot_answer", conflicting=0, rejected=0,
          pending=1, validated=0)),
    ("validated+rejected", (STATE_VALIDATED, STATE_REJECTED),
     dict(state="validated", decision="can_answer", conflicting=0, rejected=1,
          pending=0, validated=1)),
    ("conflicting+validated+rejected",
     (STATE_CONFLICTING, STATE_VALIDATED, STATE_REJECTED),
     dict(state="conflict", decision="cannot_answer", conflicting=1, rejected=1,
          pending=0, validated=1)),
]


class TestDecisionAndTextCoherence:

    def test_counters_partition_the_candidates(self):
        for name, states, expected in MATRIX:
            status = _status(*states)
            subtotal = (status.pending_candidates + status.validated_facts
                        + status.conflicting_candidates + status.rejected_candidates)
            assert subtotal == expected["pending"] + expected["validated"] \
                + expected["conflicting"] + expected["rejected"], name
            assert subtotal == status.candidates, name

    def test_matrix_states_and_decisions(self):
        for name, states, expected in MATRIX:
            status = _status(*states)
            assert status.state == expected["state"], name
            assert status.decision == expected["decision"], name
            assert status.conflicting_candidates == expected["conflicting"], name
            assert status.rejected_candidates == expected["rejected"], name
            assert status.pending_candidates == expected["pending"], name
            assert status.validated_facts == expected["validated"], name

    def test_conflict_reason_and_conflict_state_are_equivalent(self):
        """Bicondizione: il motivo "fonti_in_conflitto" appare se e solo se lo
        stato è un conflitto. Nessun altro stato può produrlo."""
        for name, states, _ in MATRIX:
            status = _status(*states)
            is_conflict = status.state == "conflict"
            assert (status.block_reason == "fonti_in_conflitto") is is_conflict, name

    def test_decision_matches_level_and_conflict(self):
        for name, states, _ in MATRIX:
            status = _status(*states)
            expected = (level_has_knowledge(status.level)
                        and status.state != "conflict")
            assert (status.decision == "can_answer") is expected, name

    def test_refusal_text_agrees_with_the_state(self):
        for name, states, _ in MATRIX:
            status = _status(*states)
            text = build_refusal_answer(status, topic=CONCEPT)
            is_conflict = status.state == "conflict"
            assert ("Conoscenza in conflitto" in text) is is_conflict, name
            # La motivazione mostrata è quella dello stato, o il fallback
            # esplicito quando non esiste un motivo di blocco.
            if status.block_reason_text:
                assert f"Non rispondo perché: {status.block_reason_text}" in text, name
            else:
                assert "Non rispondo perché:" in text, name

            claims_pending = (status.level == KnowledgeLevel.CANDIDATE.value
                              and status.pending_candidates > 0)
            assert (FALSE_PENDING_STATEMENT in text) is claims_pending, name
            if status.pending_candidates == 0:
                # Requisito #4: con zero candidati `pending` nessuna superficie
                # del rifiuto può dichiarare (né suggerire) un'attesa.
                assert PENDING_MARKER not in text, name
                assert "ancora in attesa" not in text, name

    def test_conflict_description_is_the_honest_one(self):
        status = _status(STATE_CONFLICTING)
        assert status.to_dict()["state_description"] == CONFLICT_STATE_DESCRIPTION
        assert status.to_dict()["knowledge_acquisition"] == CONFLICT_ACQUIRED_STATEMENT
        assert status.explanation.startswith(CONFLICT_STATE_DESCRIPTION)
        # Le due superfici restano funzioni pure dello stato, non del livello.
        assert state_description(status) == CONFLICT_STATE_DESCRIPTION
        assert acquisition_statement(status) == CONFLICT_ACQUIRED_STATEMENT

    def test_conflict_state_label_is_preserved(self):
        status = _status(STATE_CONFLICTING, STATE_VALIDATED)
        assert status.to_dict()["state_label"] == "Conoscenza in conflitto"
        assert status.level == KnowledgeLevel.VALIDATED.value


# ── Stato del modello: nessuna soglia né livello modificati ────────────────

class TestModelUntouched:

    def test_six_levels_are_unchanged(self):
        d = _status(STATE_REJECTED).to_dict()
        assert d["level"] == KnowledgeLevel.CANDIDATE.value
        assert d["state"] == "candidate"
        assert d["state_label"] == "Conoscenza candidata"
        assert "rejected_candidates" in d
        assert d["rejected_candidates"] == 1

    def test_to_dict_exposes_the_new_counter(self):
        d = _status(STATE_VALIDATED, STATE_REJECTED).to_dict()
        assert d["rejected_candidates"] == 1
        assert d["validated_facts"] == 1
        assert d["conflicting_candidates"] == 0
