"""Commit gate — anti-contaminazione dello staging.

Governance di commit-time: nessun artefatto di runtime, di backup o generato
puo' entrare nell'index. Questo modulo e' la *policy*; il chiamante (hook,
script, CI, procedura manuale) deve solo chiedere un verdetto per path.

**Perche' esiste come codice e non come regex nella procedura.** La versione
precedente viveva in una one-line `grep -E` eseguita a mano, e aveva un
falso-green: l'ancoraggio `(^|/)` applicato all'intera alternazione impediva di
riconoscere i suffissi reali (`foo.bak`, `dir/file.pyc`), perche' il carattere
precedente il suffisso non e' mai `/`. Una policy opaca e non versionata non e'
verificabile; questa e' una funzione esplicita, con regole per categoria.

Le categorie sono distinte di proposito, perche' hanno semantica diversa:

  RUNTIME_ARTIFACT  un sidecar governato, per nome esatto, in qualsiasi posizione
                    (es. ``reasoning_policy.json``): stato di runtime
  RUNTIME_DIR       un file a profondita' 1 dentro ``backend/data/`` che non e'
                    un asset sorgente dichiarato: fail-closed
  PREFIX            una directory vietata dalla radice (categoria vuota)
  DIR               un *componente* di directory, in qualsiasi posizione
                    (es. ``__pycache__``): matcha il path strutturale
  SUFFIX            il *nome* del file, in qualsiasi posizione (es. ``.bak``)
  BASENAME          un filename esatto di stato/identita' (es. ``state.json``)
  FILENAME_PREFIX   un prefisso di nome file (es. ``experiment_``)

La distinzione importa perche' evita i due errori opposti: perdere
``dir/foo.bak`` (suffisso non ancorato) e bloccare per errore ``cache_policy.md``,
``launch_probe.py`` o i 10 file **gia' tracciati** sotto ``backend/data/``
(substring e directory intera invece di artefatto e struttura).

Nessuna dipendenza, nessuna scrittura, nessun accesso al filesystem o a git: la
policy e' una funzione pura su stringhe, quindi e' testabile per intero e non
puo' avere effetti collaterali.
"""

from __future__ import annotations

import posixpath
from typing import FrozenSet, NamedTuple, Tuple

# ── policy tables ────────────────────────────────────────────────────────────

#: PREFIX — path che non devono mai essere staged, dalla radice.
#: Deliberatamente VUOTO: vietare una directory intera produceva 10 falsi
#: positivi sui file gia' tracciati in HEAD sotto `backend/data/`
#: (`language/dictionary_*.json`, fixture di test). La categoria resta per
#: estendibilita' dichiarata, non per uso implicito.
BLOCKED_PREFIXES: Tuple[str, ...] = ()

#: BACKEND_DATA_DIR — la directory che ospita *sia* sidecar runtime *sia* asset
#: sorgente tracciati. Non e' vietata in se': e' il suo contenuto a distinguersi.
BACKEND_DATA_DIR = "backend/data/"

#: BACKEND_DATA_ASSETS — eccezioni dichiarate dentro `backend/data/`: file
#: sorgente o fixture **gia' tracciati in HEAD**, verificati a mano uno per uno.
#: Sono path COMPLETI, non nomi: la sottacola `language/` e' asset sorgente e
#: deve restare consentita, quindi un confronto per nome la renderebbe
#: indistinguibile da uno sidecar. Ogni voce e' un atto di governance: per
#: aggiungerne una va dichiarato perche' e' contenuto del repository e non
#: stato di runtime. Il test `test_backend_data_assets_match_the_repository`
#: verifica che questo elenco coincida con i file tracciati reali, in entrambe
#: le direzioni.
BACKEND_DATA_ASSETS: FrozenSet[str] = frozenset({
    "backend/data/aeon_learning_evolution_test_v05.json",   # fixture di test
    "backend/data/aeon_learning_validation_v04.json",       # fixture di test
    "backend/data/knowledge_flow_audit_report.md",          # report versionato
    "backend/data/terra_knowledge_test.json",               # fixture di test
    "backend/data/language/dictionary_en.json",             # risorse linguistiche
    "backend/data/language/dictionary_it.json",             # risorse linguistiche
    "backend/data/language/grammar_en.json",                # risorse linguistiche
    "backend/data/language/grammar_it.json",                # risorse linguistiche
    "backend/data/language/morphology_rules.json",          # risorse linguistiche
    "backend/data/language/semantic_categories.json",       # risorse linguistiche
})

#: RUNTIME_ARTIFACTS — nomi dei sidecar runtime governati, presi dal registro
#: autorevole `core.state_artifacts.GOVERNED_ARTIFACTS` (18 artefatti). Sono i
#: file la cui scrittura ha causato il drift del canonical e il "impossibile
#: certificare a stack fermo" in 21 ricertificazioni. Bloccati **per nome, in
#: qualsiasi posizione**: sono identificabili anche se spostati.
#: Duplicati qui per mantenere il modulo dipendente da solo (nessun import fra
#: moduli di governance); il test `test_runtime_artifact_list_matches_the
#: registry` verifica che i due elenchi restino allineati.
RUNTIME_ARTIFACTS: FrozenSet[str] = frozenset({
    ".jwt_secret",
    "acos_state.json",
    "audit_log.json",
    "behavioral_adaptation.json",
    "calibration_samples.json",
    "ccsf_state.json",
    "cognitive_adaptation.json",
    "cognitive_continuity.json",
    "cognitive_quality.json",
    "dcf_state.json",
    "evolutionary_continuity.json",
    "knowledge_gaps.json",
    "knowledge_reuse.json",
    "linguistic_registry.json",
    "reasoning_policy.json",
    "self_correction.json",
    "reflection_registry.json",
    "strategy_comparisons.json",
    "users.json",
    "vault_index.json",
})

#: DIR — componenti di directory vietati in qualsiasi posizione del path.
BLOCKED_DIR_COMPONENTS: FrozenSet[str] = frozenset({
    "__pycache__",           # artefatto di compilazione Python
    "scratch",               # appunti/probe non governati
    "probe",                 # probe ad hoc: provate-una-volta, non evidenza
    "cache",                 # cache di test o di tooling
    "backup",                # copie di backup
    "backup_",
})

#: SUFFIX — estensioni vietate sul *filename*, in qualsiasi posizione.
#: `foo.bak`, `.bak`, `foo.bar.bak`, `dir/foo.pyc` sono tutti bloccati: la
#: regola guarda il nome del file, non la sua posizione nel path.
BLOCKED_SUFFIXES: Tuple[str, ...] = (
    ".bak",
    ".pyc",
    ".pyo",
    ".orig",
    ".rej",
    ".tmp",
)

#: FILENAME_PREFIX — prefissi di nome file vietati. Categoria separata da
#: DIR perche' `experiment_*.py` e' un file alla radice, non una directory: la
#: forma e' `probe_<verb>_*.py` (file legittimo e nominato cosi' per costanza) e
#: non puo' quindi diventare una regola su `probe_`, che bloccherebbe probe
#: veri. `experiment_` invece e' senza eccezioni.
BLOCKED_FILENAME_PREFIXES: Tuple[str, ...] = (
    "experiment_",
)

#: BASENAME — filename esatti vietati in qualsiasi posizione: sono artefatti di
#: stato o di identita', non contenuto del repository.
BLOCKED_BASENAMES: FrozenSet[str] = frozenset({
    "state.json",            # canonical: .gitignore'd, mai committato
    "users.json",            # archivio credenziali
    ".jwt_secret",           # segreto di firma
})

#: ALLOW — eccezioni esplicite e dichiarate. Un'eccezione e' un atto di
#: governance, non una convenzione implicita: ogni voce e' un `experiment_*.py`
#: **gia' tracciato in HEAD**, versionato di proposito come evidenza del SET A
#: (`experiment_fase41_reorder_validation.py` alla radice). Il contratto
#: `test_the_gate_never_blocks_a_file_already_tracked_in_head` resta valido:
#: il gate non blocca cio' che il repository ha gia' accettato, ma continua a
#: bloccare ogni `experiment_*.py` non tracciato.
ALLOWED_EXACT: FrozenSet[str] = frozenset({
    "experiment_fase41_reorder_validation.py",       # SET A evidence (tracked)
    "experiment_graded_ground_truth_kg_enrichment.py",  # SET A evidence (tracked)
})


class Verdict(NamedTuple):
    """Esito del gate per un singolo path."""

    blocked: bool
    #: id della regola che ha bloccato, o None se consentito. Tenerlo
    #: esplicito evita "perche' e' bloccato?" senza dover re-derivare la policy.
    rule: str | None
    #: path normalizzato su cui e' stato deciso.
    path: str


def normalize(path: str) -> str:
    """Normalizza un path git in forma POSIX relativa.

    git emette sempre path relativi alla radice con `/`, ma un chiamante puo'
    passare `./a/b`, backslash o spazi. Normalizzare qui evita che la policy
    dipenda da come ha scritto il path il chiamante.
    """
    cleaned = str(path).strip().strip('"')
    cleaned = cleaned.replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return posixpath.normpath(cleaned) if cleaned else cleaned


def _components(path: str) -> Tuple[str, ...]:
    return tuple(part for part in path.split("/") if part)


def blocks(path: str) -> Verdict:
    """Verdetto del gate per un path staged. Funzione pura.

    L'ordine delle regole e' quello dal piu' specifico al piu' ampio, cosi' il
    ``rule`` riportato punta alla causa che un operatore puo' correggere.
    """
    norm = normalize(path)

    # 1. eccezione esplicita, prima di ogni altra regola
    if norm in ALLOWED_EXACT:
        return Verdict(False, None, norm)

    # 2. PREFIX — dalla radice, senza eccezioni
    for prefix in BLOCKED_PREFIXES:
        if norm.startswith(prefix):
            return Verdict(True, f"prefix:{prefix.rstrip('/')}", norm)

    parts = _components(norm)
    if not parts:
        return Verdict(False, None, norm)

    filename = parts[-1]
    directories = parts[:-1]

    # 3. BACKEND_DATA — tutto ciò che sta sotto la directory dei sidecar runtime,
    #    tranne gli asset dichiarati. Fail-closed a ogni profondita': un
    #    sidecar nuovo non ancora nel registro viene bloccato, non tollerato, e
    #    una sottodirectory non inventariata non e' un lasciapasso.
    if norm.startswith(BACKEND_DATA_DIR):
        if norm in BACKEND_DATA_ASSETS:
            return Verdict(False, None, norm)
        return Verdict(True, f"runtime_dir:{filename}", norm)

    # 4. RUNTIME_ARTIFACT — sidecar governato, per nome, ovunque si trovi
    if filename in RUNTIME_ARTIFACTS:
        return Verdict(True, f"runtime_artifact:{filename}", norm)

    # 5. DIR — componente di directory vietato, in qualsiasi posizione.
    #    Precede SUFFIX di proposito: per `deep/__pycache__/f.pyc` la regola
    #    azionabile e' "non stagedare __pycache__", non "rinominare il .pyc".
    #    Il confronto e' per uguaglianza di componente, mai per substring: e' la
    #    ragione per cui `cache_policy.md` e `backup_plan.md` restano consentiti
    #    mentre `cache/x.json` e `backup/x.json` no.
    for component in directories:
        if component in BLOCKED_DIR_COMPONENTS or component.startswith("backup_"):
            return Verdict(True, f"dir:{component}", norm)

    # 6. BASENAME — artefatto di stato/identita', nome esatto
    if filename in BLOCKED_BASENAMES:
        return Verdict(True, f"basename:{filename}", norm)

    # 7. SUFFIX — estensione vietata sul nome del file
    for suffix in BLOCKED_SUFFIXES:
        if filename.endswith(suffix):
            return Verdict(True, f"suffix:{suffix}", norm)

    # 8. FILENAME_PREFIX — prefisso di nome file vietato
    for prefix in BLOCKED_FILENAME_PREFIXES:
        if filename.startswith(prefix):
            return Verdict(True, f"filename_prefix:{prefix}", norm)

    return Verdict(False, None, norm)


def blocked_paths(paths) -> Tuple[str, ...]:
    """Filtra un iterable di path, restituendo quelli bloccati.

    Ordine di uscita preservato come arrivo? No: l'output e' ordinato, perche'
    il gate non deve dipendere dall'ordine di staging (FASE 9, determinismo).
    """
    return tuple(sorted(p for p in paths if blocks(p).blocked))


def report(paths) -> str:
    """Verdetto leggibile per un operatore, con la regola che ha colpito."""
    # `paths` e' materializzato una volta sola: report() ne conta gli elementi e
    # blocks_many_report() li visita, quindi un generatore verrebbe consumato al
    # primo passaggio e il conteggio risulterebbe 0.
    items = list(paths)
    blocked = blocks_many_report(items)
    if not blocked:
        return f"CLEAN: {len(items)} path, nessuna contaminazione"
    lines = [f"BLOCKED: {len(blocked)} path contaminati"]
    lines.extend(f"  {v.rule:28} {v.path}" for v in blocked)
    return "\n".join(lines)


def blocks_many_report(paths):
    """Verdetti dettagliati, ordinati per path (determinismo indipendente
    dall'ordine di ingresso)."""
    verdicts = [blocks(p) for p in paths]
    return tuple(sorted((v for v in verdicts if v.blocked), key=lambda v: v.path))


# ── canary: la policy DIFETTOSA originale ────────────────────────────────────
#
# Il gate che ha preceduto questo modulo era una one-line eseguita a mano:
#
#   git diff --cached --name-only | grep -E \
#     '(^|/)(state\.json|users\.json|backend/data/|\.bak$|\.pyc$|__pycache__/|scratch|probe|experiment_)'
#
# Il difetto: `(^|/)` vincola l'INIZIO di tutta l'alternazione, quindi le
# alternative di suffisso funzionano solo se il carattere precedente il suffisso
# e' `/` o l'inizio del path. `foo.bak` non lo e' (c'e' `foo`), quindi passava:
# un falso-green. Non colpiva `db8baa97` (0 file `.bak`/`.pyc` staged), ma il
# gate non era in grado di accorgersene.
#
# Questa funzione e' conservata perche' il test di governance la eserciti come
# canario: se un giorno "pulire" il modulo la facesse sparire, il canario
# fallirebbe. Non e' usata dalla policy.
_LEGACY_PATTERN = (
    r'(^|/)(state\.json|users\.json|backend/data/|\.bak$|\.pyc$'
    r'|__pycache__/|scratch|probe|experiment_)'
)


def legacy_blocks(path: str) -> bool:
    """Verdetto del gate originale, difettoso. Solo per canary."""
    import re

    return re.search(_LEGACY_PATTERN, normalize(path)) is not None


#: Falsi-green misurati della policy originale: path che la policy storica
#: lasciava passare e che questa blocca. Elencati per nome cosi' il canario non
#: puo' diventare verde per caso.
LEGACY_FALSE_GREENS: Tuple[str, ...] = (
    "file.bak",
    "file.pyc",
    "dir/file.bak",
    "dir/file.pyc",
    "foo.bar.bak",
    "cache/telemetry.json",
)
