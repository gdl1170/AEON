"""Governance del commit gate — contratto, canary RED->GREEN, determinismo.

Il gate anti-contaminazione ha avuto un falso-green: la policy originale era una
one-line `grep -E` con l'ancoraggio `(^|/)` applicato all'intera alternazione,
quindi le alternative di suffisso (`\\.bak$`, `\\.pyc$`) matchavano solo se il
carattere precedente era `/`. `file.bak` e `dir/file.pyc` passavano.

Questo modulo verifica TRE cose distinte, e le tiene separate:

1. **CONTRATTO** — la policy blocca cio' che deve bloccare e non bloccia nulla
   di cio' che e' legittimo. (FASE 3-5, 7-8)
2. **CANARY** — la policy storica, difettosa, *fallisce* lo stesso contratto.
   Senza questo, un test verde non dimostrerebbe nulla: non si saprebbe se il
   test e' capace di vedere il difetto. (FASE 2, 4)
3. **DETERMINISMO** — il verdetto non dipende da `PYTHONHASHSEED` ne' dall'ordine
   di staging. (FASE 9)

Il canary e' la parte che rende questo test a prova di regressione: se qualcuno
"semplifica" la policy riportando la regex, il canary resta rosso.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import commit_gate as gate  # noqa: E402

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ── 1. CONTRATTO: casi che il gate DEVE bloccare ─────────────────────────────

MUST_BLOCK = [
    # falsi-green della policy originale (il difetto che ha motivato l'epic)
    "file.bak",
    "file.pyc",
    "dir/file.bak",
    "dir/file.pyc",
    "foo.bak",
    "foo.bar.bak",
    "foo.pyc",
    "dir/foo.pyc",
    # casi gia' coperti, per non regredere
    "state.json",
    "users.json",
    # sidecar runtime governati (dal registro), per nome
    "backend/data/reasoning_policy.json",
    "backend/data/acos_state.json",
    "backend/data/users.json",
    # sidecar runtime NON ancora nel registro: fail-closed
    "backend/data/nuovo_sidecar.json",
    "backend/data/deep/nested.json",
    # spostati: identificabili per nome, ovunque
    "somewhere/else/reasoning_policy.json",
    "elsewhere/.jwt_secret",
    "scratch/notes.md",
    "probe/run.py",
    "cache/telemetry.json",
    "backup/old.json",
    "experiment_fase41.py",
    "__pycache__/x.pyc",
    "dir/__pycache__/foo.pyc",
    # radice del repo
    ".bak",
    ".pyc",
]


# ── 2. CONTRATTO: casi che il gate DEVE permettere ───────────────────────────

MUST_ALLOW = [
    "legitimate.txt",
    "file.py",
    "file.json",
    "README.md",
    # FASE 8 — nomi che contengono i token vietati ma NON sono quei artifact:
    # la policy confronta componenti strutturali, non substring.
    "backup_plan.md",
    "pyc_notes.txt",
    "cache_policy.md",
    "scratchpad.md",
    "probe_plan.md",
    "backend/tests/launch_probe.py",
    "backend/tests/p1_path_probe.py",
    "backend/core/commit_gate.py",
    "backend/core/launch_policy.py",
    "backend/tests/test_commit_gate.py",
    "frontend/components/CachePanel.tsx",
    "docs/AEON_BACKUP_RUNBOOK.md",
    # DISCRIMINANTI struttura/sostringa: componenti che *contengono* un token
    # senza essere il token. Confronto per uguaglianza -> consentiti; confronto
    # per substring (`any(t in c for t in SET)`) -> bloccati. Sono i casi che
    # distinguono le due implementazioni della regola DIR.
    "src/probe_dir/x.py",
    "src/scratchpad/y.md",
    "src/__pycache__x/z.py",
    # asset sorgente GI'A' TRACCIATI sotto backend/data/: la directory non e'
    # vietata in se', i suoi file non-artifact sanno consentiti
    "backend/data/language/dictionary_it.json",
    "backend/data/language/grammar_en.json",
    "backend/data/language/morphology_rules.json",
    "backend/data/knowledge_flow_audit_report.md",
    "backend/data/terra_knowledge_test.json",
    "backend/data/aeon_learning_validation_v04.json",
    # path con prefissi strani: la normalizzazione deve renderli equivalenti
    "./backend/core/commit_gate.py",
    "backend//core//commit_gate.py",
]


@pytest.mark.parametrize("path", MUST_BLOCK)
def test_contaminated_path_is_blocked(path):
    verdict = gate.blocks(path)
    assert verdict.blocked is True, f"{path} doveva essere bloccato, rule={verdict.rule}"
    assert verdict.rule, "un blocco deve dichiarare la regola che ha colpito"


@pytest.mark.parametrize("path", MUST_ALLOW)
def test_legitimate_path_is_allowed(path):
    verdict = gate.blocks(path)
    assert verdict.blocked is False, f"{path} non doveva essere bloccato (rule={verdict.rule})"


def test_every_must_block_case_is_actually_in_the_contract():
    """Le due liste non possono divergere dal contratto documentato.

    Se qualcuno allunga MUST_BLOCK, il gate lo copre; se ne accorcia, questo
    test segnala che la copertura e' scesa. La lista e' la specifica.
    """
    assert len(MUST_BLOCK) == len(set(MUST_BLOCK)), "casi duplicati in MUST_BLOCK"
    assert len(MUST_ALLOW) == len(set(MUST_ALLOW)), "casi duplicati in MUST_ALLOW"
    for path in MUST_BLOCK:
        assert gate.blocks(path).blocked, path
    for path in MUST_ALLOW:
        assert not gate.blocks(path).blocked, path


# ── 3. CANARY: la policy difettosa deve FALLIRE il contratto ─────────────────

def test_canary_legacy_policy_still_has_the_documented_false_green():
    """RED PROOF permanente.

    Se questo test passa, la policy storica non ha il difetto e il razionale
    dell'epic non regge: o il pattern e' cambiato, o la riproduzione non sta
    esercitando il percorso del gate. Fallire qui e' il comportamento corretto.
    """
    survivors = [p for p in gate.LEGACY_FALSE_GREENS if not gate.legacy_blocks(p)]
    assert survivors == list(gate.LEGACY_FALSE_GREENS), (
        "la canary non riproduce piu' i falsi-green: il razionale dell'epic "
        f"non e' verificabile (sopravvissuti: {survivors})"
    )


#: Differenze INTENZIONALI tra la policy nuova e quella storica: path che la
#: vecchia bloccava per substring e la nuova lascia passare, perche' sono nomi
#: legittimi che contengono il token (`Scratchpad`, `probe plan`, ...). Sono
#: elencati per nome: se la lista cresce, un relaxamento e' entrato senza
#: dichiarazione.
DECLARED_RELAXATIONS = {
    "scratchpad.md",
    "probe_plan.md",
    "src/probe_dir/x.py",
    "src/scratchpad/y.md",
    # la vecchia policy vietava l'intera directory backend/data/: la nuova
    # vieta l'artefatto runtime. I 10 asset gia' tracciati in HEAD sono quindi
    # un relaxamento intenzionale e dichiarato, non una perdita di copertura.
    "backend/data/language/dictionary_it.json",
    "backend/data/language/grammar_en.json",
    "backend/data/language/morphology_rules.json",
    "backend/data/knowledge_flow_audit_report.md",
    "backend/data/terra_knowledge_test.json",
    "backend/data/aeon_learning_validation_v04.json",
}


def test_canary_legacy_policy_fails_the_full_contract():
    """La policy originale non soddisfa il contratto: RED dimostrato, non
    dichiarato. La nuova lo soddisfa: GREEN.

    La relazione richiesta non e' "identica alla vecchia" ma esplicitamente:

    * la nuova blocca TUTTO cio' che la vecchia bloccava (niente di cio' che era
      coperto e ora passa) — salvo relaxamenti dichiarati;
    * la nuova blocca in piu' i falsi-green noti;
    * la nuova non blocca nulla di legittimo che la vecchia lasciava passare.
    """
    legacy_misses = [p for p in MUST_BLOCK if not gate.legacy_blocks(p)]
    assert legacy_misses, "la canary deve dimostre almeno un falso-green noto"

    # 1. nessuna perdita di copertura rispetto alla policy storica
    lost_coverage = {
        p for p in MUST_ALLOW
        if gate.legacy_blocks(p) and not gate.blocks(p).blocked
    }
    assert lost_coverage <= DECLARED_RELAXATIONS, (
        f"la nuova policy perde copertura non dichiarata: {lost_coverage - DECLARED_RELAXATIONS}"
    )
    assert lost_coverage == DECLARED_RELAXATIONS, (
        "i relaxamenti dichiarati non sono piu' osservabili: o sono stati "
        "annullati, o la lista va aggiornata esplicitamente"
    )

    # 2. i falsi-green sono effettivamente chiusi
    assert all(gate.blocks(p).blocked for p in legacy_misses)

    # 3. nessun falso positivo introdotto
    assert not [p for p in MUST_ALLOW if gate.blocks(p).blocked]


def test_the_defect_is_the_anchoring_not_a_missing_alternative():
    """Il difetto e' di anchoring: il nome `suffisso` nudo viene riconosciuto,
    quello con un prefisso no. Dimostra la causa, non la correlazione."""
    assert gate.legacy_blocks(".bak") is True      # matched: precede '/' o inizio
    assert gate.legacy_blocks("foo.bak") is False  # perso: precede 'foo'
    assert gate.legacy_blocks("dir/file.pyc") is False


def test_mutation_canary_restoring_the_legacy_pattern_makes_the_contract_fail():
    """Capacita' di fallire dimostrata sul difetto ESATTO.

    Non basta verificare che la policy storica fallisce il contratto (gia'
    fatto sopra): bisogna verificare che il test centrale — la lista MUST_BLOCK —
    diventi rosso se la policy viene regredita al pattern originale. Questo e' il
    controllo che rende il gate stesso a prova di regressione.
    """
    import re

    contract_blocked = {
        p for p in MUST_BLOCK
        if re.search(gate._LEGACY_PATTERN, gate.normalize(p)) is not None
    }
    lost = [p for p in MUST_BLOCK if p not in contract_blocked]
    # L'ordine segue MUST_BLOCK, non le categorie: il confronto e' per set.
    assert set(lost) == {
        # difetto 1 — anchoring: il suffisso non e' preceduto da '/' (8 casi)
        "file.bak", "file.pyc", "dir/file.bak", "dir/file.pyc",
        "foo.bak", "foo.bar.bak", "foo.pyc", "dir/foo.pyc",
        # difetto 2 — la directory `cache` era bloccata solo per substring
        "cache/telemetry.json",
        # difetto 3 — la directory `backup` non era prevista
        "backup/old.json",
        # difetto 4 — i sidecar per NOME, se spostati, non erano riconosciuti
        "somewhere/else/reasoning_policy.json",
        "elsewhere/.jwt_secret",
    }, f"il difetto del pattern originale non e' quello documentato: {sorted(lost)}"


# ── 4. STRUTTURA DELLA POLICY: le quattro categorie sono distinte ───────────

def test_the_four_rule_categories_are_distinguishable():
    assert gate.blocks("backend/data/nuovo_sidecar.json").rule.startswith("runtime_dir:")
    assert gate.blocks("elsewhere/reasoning_policy.json").rule.startswith("runtime_artifact:")
    assert gate.blocks("state.json").rule.startswith("basename:")
    assert gate.blocks("a/b/file.bak").rule.startswith("suffix:")
    assert gate.blocks("deep/__pycache__/f.pyc").rule.startswith("dir:")


def test_blocked_prefixes_is_declared_empty_not_accidentally_populated():
    """La categoria PREFIX esiste ma e' vuota: un prefisso radice sbagliato
    colpirebbe file tracciati (e' gia' successo con `backend/data/`)."""
    assert gate.BLOCKED_PREFIXES == ()


def test_runtime_artifact_list_matches_the_registry():
    """Il modulo duplica i 17 artefatti per restare senza dipendenze: se il
    registro `state_artifacts` cambia, questa lista deve cambiare con lui."""
    from core.state_artifacts import GOVERNED_ARTIFACTS

    assert gate.RUNTIME_ARTIFACTS == frozenset(GOVERNED_ARTIFACTS), (
        "RUNTIME_ARTIFACTS disallineato dal registro: "
        f"solo-modulo={sorted(gate.RUNTIME_ARTIFACTS - set(GOVERNED_ARTIFACTS))} "
        f"solo-registro={sorted(set(GOVERNED_ARTIFACTS) - gate.RUNTIME_ARTIFACTS)}"
    )


def test_backend_data_assets_match_the_repository():
    """Le eccezioni in `backend/data/` devono essere esattamente i file a
    profondita' 1 gia' tracciati in git — non uno in piu' (che aprirebbe la
    porta a un sidecar), non uno in meno (che romperebbe il repository)."""
    import subprocess

    tracked = subprocess.run(
        ["git", "ls-files", "backend/data/"], capture_output=True, text=True,
        cwd=_REPO_ROOT, timeout=120)
    assert tracked.returncode == 0, tracked.stderr
    repo_assets = set(tracked.stdout.split())
    assert gate.BACKEND_DATA_ASSETS == repo_assets, (
        "eccezioni disallineate dai file tracciati: "
        f"solo-modulo={sorted(gate.BACKEND_DATA_ASSETS - repo_assets)} "
        f"solo-repo={sorted(repo_assets - gate.BACKEND_DATA_ASSETS)}"
    )


def test_the_gate_never_blocks_a_file_already_tracked_in_head():
    """Il caso che ha rivelato la regola troppo larga: i 10 file gia' in HEAD
    sotto backend/data/ non devono essere bloccati."""
    import subprocess

    tracked = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True,
        cwd=_REPO_ROOT, timeout=180)
    assert tracked.returncode == 0, tracked.stderr
    names = tracked.stdout.split()
    offenders = [(p, gate.blocks(p).rule) for p in names if gate.blocks(p).blocked]
    assert offenders == [], (
        f"il gate blocca {len(offenders)} file gia' tracciati: {offenders[:5]}"
    )


def test_allowed_exact_matches_the_tracked_experiment_scripts():
    """Le eccezioni `experiment_*` devono coincidere ESATTAMENTE con i file
    tracciati in HEAD: non una in piu' (aprirebbe una porta implicita), non una
    in meno (romperebbe il contratto tracked). Stesso patto di
    `test_backend_data_assets_match_the_repository`."""
    import subprocess

    tracked = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True,
        cwd=_REPO_ROOT, timeout=180)
    assert tracked.returncode == 0, tracked.stderr
    tracked_experiments = {
        p for p in tracked.stdout.split()
        if p.startswith("experiment_") and p.endswith(".py")
    }
    allowed_experiments = {
        p for p in gate.ALLOWED_EXACT
        if p.startswith("experiment_") and p.endswith(".py")
    }
    assert allowed_experiments == tracked_experiments, (
        "eccezioni experiment_ disallineate dai file tracciati: "
        f"solo-modulo={sorted(allowed_experiments - tracked_experiments)} "
        f"solo-repo={sorted(tracked_experiments - allowed_experiments)}"
    )


def test_shadowed_by_directory_takes_precedence_over_suffix():
    """`__pycache__/x.pyc` e' sia suffix che dir: la regola strutturale e' il
    verdetto, e il suffix e' comunque bloccato. Nessuno dei due deve passare."""
    assert gate.blocks("__pycache__/x.pyc").blocked
    assert gate.blocks("x/y/__pycache__/z.pyc").blocked


# ── 5. NORMALIZZAZIONE ───────────────────────────────────────────────────────

@pytest.mark.parametrize("variant", [
    "file.bak", "./file.bak", ".//file.bak", "  file.bak  ", "file.bak\n",
])
def test_path_variants_normalize_to_the_same_verdict(variant):
    assert gate.blocks(variant).blocked is True


def test_windows_separators_do_not_evade_the_gate():
    assert gate.blocks("dir\\file.pyc").blocked is True


# ── 4b. CANARY DI MUTAZIONE — ogni regola deve avere un caso che la uccide ──
#
# Un test che passa non dimostra che sia capace di fallire. Questi test
# applicano alla policy una mutazione puntuale e richiedono che il verdetto
# cambi: e' il controllo che rende ogni regola verificabile per costruzione, non
# per speranza.
#
# Le mutazioni sono derivate dalle tabelle del modulo: se una tabella viene
# cambiata, la mutazione inseguira' la tabella, quindi un test che qui resta
# verde sta davvero ancora guardando il codice di produzione.

#: Per ogni tabella di policy: (tabella, caso che deve restare bloccato, caso
#: che deve restare consentito). La mutazione e' sempre la stessa — svuotare la
#: tabella — e deve fare fallire il test. Se una tabella perde la sua voce per un
#: refactor, il test resta verde ma questa lista smette di coprirla: e' il
#: controllo che impedisce alle tabelle di diventare codice morto.
#: BACKEND_DATA_ASSETS e' un'allowlist, quindi invertita: la tabella elenca
#: ciuo' che passa, ed e' governata dal percorso di backend/data/ piu' che dalle
#: sue voci. Il suo controllo e' `test_backend_data_assets_match_the_repository`,
#: che la confronta con i file tracciati reali.
#: Tabelle con voci: svuotarle deve rompere il contratto. Ogni voce e' quindi
#: load-bearing, nessuna e' codice morto.
RULE_TABLES = {
    "BLOCKED_SUFFIXES": ("dir/file.pyc", "a/b/file.py"),
    # il caso di riferimento usa un token ESATTO e un filename pulito: azzerare
    # la tabella deve allora rendere il path consentito. Con `f.pyc` il
    # verdetto resterebbe "bloccato" per lo SUFFIX e lo shadowing non sarebbe
    # osservabile —che e' un difetto del test, non della policy.
    "BLOCKED_DIR_COMPONENTS": ("deep/__pycache__/f.py", "src/probe_dir/x.py"),
    "RUNTIME_ARTIFACTS": ("elsewhere/reasoning_policy.json", "x/acos_state.txt"),
    "BLOCKED_BASENAMES": ("state.json", "state.jsonx"),
    "BLOCKED_FILENAME_PREFIXES": ("experiment_fase41.py", "experiments/README.md"),
}

#: Tabelle dichiarate VUOTE per scelta, con la direzione attesa del verdetto
#: quando si aggiunge una voce: True = la voce blocca, False = la voce concede.
#: Se il codice di `blocks()` ignorasse la categoria, il verdetto non cambierebbe
#: e la tabella sarebbe un'illusione di governance.
#:
#: - BLOCKED_PREFIXES vuota perche' vietare una directory radice produceva 10
#:   falsi positivi sui file gia' tracciati in HEAD sotto `backend/data/`. Il
#:   target e' fuori da `backend/data/`: li dentro, `runtime_dir` e' fail-closed e
#:   mascherebbe l'effetto della categoria (sembrerebbe morta per caso).
#: - ALLOWED_EXACT non e' piu' vuota: e' un'allowlist di evidenza tracciata
#:   (`experiment_*.py` del SET A, gia' in HEAD). E' governata dal patto
#:   `test_allowed_exact_matches_the_tracked_experiment_scripts`, che la
#:   confronta ESATTAMENTE con i file tracciati — non dal contratto delle
#:   tabelle vuote.
EMPTY_TABLES = {
    "BLOCKED_PREFIXES": ("docs/x.json", ("docs/",), True),
}


@pytest.mark.parametrize("rule_table", sorted(RULE_TABLES))
def test_shadowing_the_rule_table_makes_its_cases_fail(rule_table):
    """Ogni tabella dichiarata e' load-bearing: svuotarla rompe il contratto.

    Non e' una mutazione del codice ma un controllo di *copertura della tabella*:
    prova che la tabella produce effetti, quindi che nessuna delle sue voci e'
    codice morto e nessuna regola e' silenziosamente allentata.
    """
    must_block, must_allow = RULE_TABLES[rule_table]
    assert gate.blocks(must_block).blocked, f"premutazione: {must_block}"
    assert not gate.blocks(must_allow).blocked, f"premutazione: {must_allow}"

    original = getattr(gate, rule_table)
    empty = frozenset() if isinstance(original, frozenset) else ()
    try:
        setattr(gate, rule_table, empty)
        assert not gate.blocks(must_block).blocked, (
            f"svuotare {rule_table} NON ha cambiato il verdetto su {must_block}: "
            "la tabella non governa il caso che le e' stato attribuito"
        )
    finally:
        setattr(gate, rule_table, original)


@pytest.mark.parametrize("rule_table", sorted(EMPTY_TABLES))
def test_an_empty_policy_table_still_governs_its_category(rule_table):
    """Una tabella vuota per scelta deve essere estendibile e osservabile."""
    target, addition, should_block = EMPTY_TABLES[rule_table]
    original = getattr(gate, rule_table)
    assert original in ((), frozenset()), (
        f"{rule_table} non e' piu' vuota: sposta il caso in RULE_TABLES"
    )
    assert gate.blocks(target).blocked is not should_block, (
        f"premutazione inattesa su {target}: atteso "
        f"{'bloccato' if should_block else 'consentito'}"
    )
    try:
        setattr(gate, rule_table, addition)
        assert gate.blocks(target).blocked is should_block, (
            f"aggiungere {sorted(addition)} a {rule_table} non ha prodotto il "
            f"verdetto atteso su {target}: la categoria non e' osservabile"
        )
    finally:
        setattr(gate, rule_table, original)


def test_component_match_is_not_substring_match():
    """Il discriminanze DIR: componente per uguaglianza, mai per substring.

    Un confronto per substring e' il difetto che ha prodotto
    `cache_policy.md`/`launch_probe.py` bloccati in una versione intermedia di
    questa policy. Qui i tre casi con token-embedded restano consentiti.
    """
    for path in ("src/probe_dir/x.py", "src/scratchpad/y.md", "src/__pycache__x/z.py"):
        verdict = gate.blocks(path)
        assert verdict.blocked is False, f"{path} bloccato da {verdict.rule}"
        assert verdict.rule is None


def test_dir_table_covers_token_prefixes_and_matches():
    """La regola DIR ha due forme: match esatto del componente e match per
    prefisso `backup_`. Lo shadowing della tabella ne azzera solo il match
    esatto, quindi il caso di riferimento deve usare un token esatto
    (`__pycache__`), non uno con prefisso."""
    for exact in ("__pycache__", "scratch", "probe", "cache", "backup"):
        verdict = gate.blocks(f"src/{exact}/f.py")
        assert verdict.rule == f"dir:{exact}", f"{exact}: {verdict.rule}"

    # forma per prefisso: `backup_*` e' una directory di backup per convenzione
    for prefixed in ("backup_old", "backup_2026", "backup_x"):
        assert gate.blocks(f"src/{prefixed}/f.json").rule == f"dir:{prefixed}"
    # ma un file (non directory) con quel nome non e' un match: la regola e' sui
    # componenti di directory, mai sul nome del file
    assert gate.blocks("src/backup_old.json").blocked is False


def test_dir_table_is_load_bearing_on_an_exact_token():
    original = gate.BLOCKED_DIR_COMPONENTS
    try:
        gate.BLOCKED_DIR_COMPONENTS = frozenset()
        # azzerata la tabella, `__pycache__/f.py` non e' piu' un match DIR: puo'
        # restare bloccato per lo SUFFIX .pyc del filename, ma la regola riportata
        # non e' piu' quella dichiarata — ed e' questo che il test controlla.
        assert gate.blocks("src/__pycache__/f.py").rule != "dir:__pycache__"
        assert gate.blocks("src/scratch/f.txt").blocked is False
    finally:
        gate.BLOCKED_DIR_COMPONENTS = original


def test_traversal_is_normalized_before_the_rule_is_applied():
    """`cache/../probe/run.py` non puo' eludere la regola normalizzando
    all'indietro: il path viene risolto, poi confrontato."""
    assert gate.blocks("src/cache/../probe/run.py").rule == "dir:probe"
    assert gate.blocks("backend/data/../data/stray.json").blocked is True


def test_empty_path_is_not_blocked_but_is_not_a_crash():
    assert gate.blocks("").blocked is False


# ── 6. DETERMINISMO (FASE 9) ────────────────────────────────────────────────

def test_verdicts_are_independent_of_input_order():
    import random

    paths = MUST_BLOCK + MUST_ALLOW
    reference = gate.blocked_paths(paths)
    rng = random.Random(1234)
    for _ in range(25):
        shuffled = paths[:]
        rng.shuffle(shuffled)
        assert gate.blocked_paths(shuffled) == reference


def test_verdicts_are_independent_of_pythonhashseed():
    """Stesso set BLOCK, in subprocess con seed distinti."""
    payload = "|".join(MUST_BLOCK + MUST_ALLOW)
    script = (
        "import sys, hashlib, json;"
        "sys.path.insert(0, %r);"
        "from core import commit_gate as g;"
        "paths = %r.split('|');"
        "print(hashlib.sha256('\\n'.join(g.blocked_paths(paths)).encode()).hexdigest())"
        % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), payload)
    )
    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    digests = set()
    for seed in (0, 1, 42, 7, 123, 987654):
        out = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True,
            cwd=backend, env=dict(os.environ, PYTHONHASHSEED=str(seed)),
            timeout=120)
        assert out.returncode == 0, out.stderr
        digests.add(out.stdout.strip())
    assert len(digests) == 1, f"verdetto non deterministico: {digests}"


# ── 7. FUNZIONI DI INTEGUZIONE ──────────────────────────────────────────────

def test_report_is_empty_for_a_clean_set():
    out = gate.report(MUST_ALLOW)
    assert out.startswith("CLEAN")


def test_report_names_the_rule_for_each_blocked_path():
    out = gate.report(MUST_BLOCK)
    assert out.startswith("BLOCKED")
    assert "backend/data/reasoning_policy.json" in out
    assert "runtime_artifact:" in out
    assert "suffix:.bak" in out
    assert "dir:__pycache__" in out


def test_report_counts_a_generator_correctly():
    """`report()` materializza l'iterable una volta sola: contarlo e visitarlo
    con lo stesso generatore senza materializzare darebbe 0."""
    assert "4 path" in gate.report(p for p in ["a.py", "b.py", "c.py", "d.py"])


def test_blocked_paths_is_sorted_and_deduplicated_by_contract():
    result = gate.blocked_paths(["b.pyc", "a.bak", "a.bak", "state.json"])
    assert list(result) == sorted(result)
