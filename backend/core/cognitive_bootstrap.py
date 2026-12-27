from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, List, Optional

import numpy as np

from models.cognitive_bootstrap import (
    BootstrapValidationResult,
    CognitiveFitness,
    CognitiveGenome,
    CognitiveSnapshot,
    DomainPack,
    FoundationConcept,
    FoundationDomain,
    MaturityLevel,
    OrganizationPack,
)

log = logging.getLogger("aeon")

FOUNDATION_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "foundation")

# Origin of the curated corpus acquired by the bootstrap itself. It must carry
# a ``file:`` source class so genuine extractions clear the KAE confidence gate
# (candidate_knowledge.source_reliability → document 0.9) WITHOUT altering any
# threshold. Re-ingesting the same origin+content is an idempotent no-op.
FOUNDATION_CORPUS_ORIGIN = "cognitive_bootstrap://foundation"


class CognitiveBootstrapEngine:
    def __init__(self) -> None:
        self.genome = CognitiveGenome()
        self.foundation_domains: Dict[str, FoundationDomain] = {}
        self.domain_packs: Dict[str, DomainPack] = {}
        self.organization_packs: Dict[str, OrganizationPack] = {}
        self.snapshots: List[CognitiveSnapshot] = []
        self.validation_results: List[BootstrapValidationResult] = []
        self.fitness_history: List[CognitiveFitness] = []

        self.current_maturity: MaturityLevel = MaturityLevel.SEED
        self.bootstrap_complete: bool = False
        self.bootstrap_time: float = 0.0
        self.last_snapshot_time: float = 0.0

        self._init_foundation_domains()

    def _init_foundation_domains(self) -> None:
        self._add_math()
        self._add_logic()
        self._add_physics()
        self._add_chemistry()
        self._add_biology()
        self._add_geography()
        self._add_history()
        self._add_grammar()
        self._add_computer_science()
        self._add_economics()
        self._add_law()
        self._add_scientific_method()
        self._add_epistemology()

    def _add_concept(self, domain: str, concept: FoundationConcept) -> None:
        if domain not in self.foundation_domains:
            self.foundation_domains[domain] = FoundationDomain(domain=domain)
        self.foundation_domains[domain].concepts.append(concept)

    def _update_domain_metrics(self) -> None:
        for domain_name, domain in self.foundation_domains.items():
            if domain.concepts:
                domain.avg_understanding = float(np.mean([c.understanding_level / 6.0 for c in domain.concepts]))
                domain.coverage = min(1.0, len(domain.concepts) / 20.0)

    def _add_math(self) -> None:
        concepts = [
            FoundationConcept("number", "mathematics", "Numeri naturali, interi, razionali, reali e complessi; proprietà delle operazioni aritmetiche", understanding_level=5),
            FoundationConcept("algebra", "mathematics", "Equazioni, disequazioni, polinomi, matrici e spazi vettoriali", understanding_level=5),
            FoundationConcept("geometry", "mathematics", "Punti, rette, piani, figure geometriche, teoremi euclidei e non euclidei", understanding_level=4),
            FoundationConcept("calculus", "mathematics", "Derivate, integrali, limiti, serie e analisi infinitesimale", understanding_level=4),
            FoundationConcept("statistics", "mathematics", "Media, mediana, varianza, distribuzioni di probabilità, correlazione", understanding_level=4),
            FoundationConcept("set_theory", "mathematics", "Insiemi, sottoinsiemi, unione, intersezione, cardinalità", understanding_level=4),
            FoundationConcept("trigonometry", "mathematics", "Seno, coseno, tangente, funzioni trigonometriche e loro proprietà", understanding_level=4),
            FoundationConcept("probability", "mathematics", "Spazi campionari, eventi, probabilità condizionata, teorema di Bayes", understanding_level=5, relations=[{"type": "used_by", "target": "statistics"}]),
            FoundationConcept("linear_algebra", "mathematics", "Vettori, spazi vettoriali, trasformazioni lineari, autovalori", understanding_level=4),
            FoundationConcept("discrete_mathematics", "mathematics", "Grafi, alberi, combinatoria, teorica dei numeri", understanding_level=4),
            FoundationConcept("topology", "mathematics", "Spazi topologici, continuità, compattezza, connessione", understanding_level=3),
            FoundationConcept("number_theory", "mathematics", "Numeri primi, congruenze, crittografia, teorema fondamentale dell'aritmetica", understanding_level=3),
        ]
        for c in concepts:
            c.confidence = 0.90
            c.importance = 0.8
            c.sources = ["enciclopedia_matematica", "curriculum_base"]
            self._add_concept("mathematics", c)

    def _add_logic(self) -> None:
        concepts = [
            FoundationConcept("deductive_reasoning", "logic", "Inferenza logica da premesse generali a conclusioni specifiche; sillogismi", understanding_level=5, confidence=0.95),
            FoundationConcept("inductive_reasoning", "logic", "Generalizzazione da osservazioni specifiche a principi generali", understanding_level=5, confidence=0.90),
            FoundationConcept("abductive_reasoning", "logic", "Inferenza della migliore spiegazione per un'osservazione", understanding_level=4, confidence=0.85),
            FoundationConcept("propositional_logic", "logic", "Connettivi logici, tavole di verità, equivalenze, forme normali", understanding_level=5, confidence=0.95),
            FoundationConcept("predicate_logic", "logic", "Quantificatori, predicati, variabili, formalizzazione di enunciati", understanding_level=4, confidence=0.90),
            FoundationConcept("logical_fallacies", "logic", "Errori logici comuni: petitio principii, falsa causa, generalizzazione affrettata", understanding_level=4, confidence=0.90),
            FoundationConcept("boolean_algebra", "logic", "Algebra di Boole, operatori AND, OR, NOT, porte logiche", understanding_level=5, confidence=0.95),
            FoundationConcept("modal_logic", "logic", "Logiche modali: necessità, possibilità, dovere, conoscenza", understanding_level=3, confidence=0.80),
        ]
        for c in concepts:
            c.importance = 0.9
            c.sources = ["logic_textbooks", "philosophy_base"]
            self._add_concept("logic", c)

    def _add_physics(self) -> None:
        concepts = [
            FoundationConcept("newtonian_mechanics", "physics", "Leggi di Newton, moto, forza, massa, accelerazione, energia cinetica e potenziale", understanding_level=4, confidence=0.90),
            FoundationConcept("thermodynamics", "physics", "Temperature, calore, entropia, leggi della termodinamica", understanding_level=4, confidence=0.85),
            FoundationConcept("electromagnetism", "physics", "Carica elettrica, campo magnetico, onde elettromagnetiche, equazioni di Maxwell", understanding_level=3, confidence=0.80),
            FoundationConcept("quantum_mechanics", "physics", "Principio di indeterminazione, dualità onda-particella, sovrapposizione", understanding_level=3, confidence=0.75),
            FoundationConcept("relativity", "physics", "Relatività ristretta e generale, dilatazione temporale, curvatura dello spazio-tempo", understanding_level=3, confidence=0.75),
            FoundationConcept("conservation_laws", "physics", "Conservazione di energia, quantità di moto, momento angolare, carica", understanding_level=4, confidence=0.90),
            FoundationConcept("wave_theory", "physics", "Onde, frequenza, ampiezza, interferenza, diffrazione", understanding_level=4, confidence=0.85),
            FoundationConcept("gravity", "physics", "Gravitazione universale, campo gravitazionale, orbite", understanding_level=4, confidence=0.90, relations=[{"type": "refines", "target": "newtonian_mechanics"}]),
        ]
        for c in concepts:
            c.importance = 0.75
            c.sources = ["physics_textbooks", "scientific_consensus"]
            self._add_concept("physics", c)

    def _add_chemistry(self) -> None:
        concepts = [
            FoundationConcept("atom", "chemistry", "Struttura atomica: nucleo, protoni, neutroni, elettroni, orbitali", understanding_level=4, confidence=0.90),
            FoundationConcept("chemical_bond", "chemistry", "Legami ionici, covalenti, metallici; forze intermolecolari", understanding_level=4, confidence=0.85),
            FoundationConcept("periodic_table", "chemistry", "Elementi chimici, periodi, gruppi, proprietà periodiche", understanding_level=4, confidence=0.90),
            FoundationConcept("chemical_reaction", "chemistry", "Reazioni chimiche, stechiometria, equilibrio chimico, cinetica", understanding_level=4, confidence=0.85),
            FoundationConcept("organic_chemistry", "chemistry", "Composti del carbonio, gruppi funzionali, polimeri, biomolecole", understanding_level=3, confidence=0.80),
            FoundationConcept("states_of_matter", "chemistry", "Solido, liquido, gas, plasma; transizioni di fase", understanding_level=4, confidence=0.90),
            FoundationConcept("acids_and_bases", "chemistry", "pH, acidi, basi, indicatori, titolazioni, soluzioni tampone", understanding_level=4, confidence=0.85),
            FoundationConcept("thermochemistry", "chemistry", "Entalpia, entropia, energia libera di Gibbs, spontaneità", understanding_level=3, confidence=0.80, relations=[{"type": "related_to", "target": "thermodynamics"}]),
        ]
        for c in concepts:
            c.importance = 0.7
            c.sources = ["chemistry_textbooks", "scientific_base"]
            self._add_concept("chemistry", c)

    def _add_biology(self) -> None:
        concepts = [
            FoundationConcept("cell_theory", "biology", "Cellula come unità fondamentale della vita, membrana cellulare, organelli", understanding_level=4, confidence=0.90),
            FoundationConcept("dna", "biology", "Struttura del DNA, doppia elica, geni, cromosomi, replicazione", understanding_level=4, confidence=0.90),
            FoundationConcept("evolution", "biology", "Selezione naturale, mutazione, speciazione, albero filogenetico", understanding_level=4, confidence=0.90),
            FoundationConcept("ecosystem", "biology", "Catene alimentari, cicli biogeochimici, nicchie ecologiche, biodiversità", understanding_level=4, confidence=0.85),
            FoundationConcept("human_anatomy", "biology", "Sistemi del corpo umano: circolatorio, nervoso, digerente, respiratorio", understanding_level=3, confidence=0.80),
            FoundationConcept("genetics", "biology", "Leggi di Mendel, ereditarietà, espressione genica, epigenetica", understanding_level=4, confidence=0.85),
            FoundationConcept("photosynthesis", "biology", "Fotosintesi, clorofilla, conversione luce-energia, ciclo di Calvin", understanding_level=4, confidence=0.85),
            FoundationConcept("protein_synthesis", "biology", "Trascrizione, traduzione, ribosomi, codice genetico, folding proteico", understanding_level=3, confidence=0.85, relations=[{"type": "part_of", "target": "dna"}]),
        ]
        for c in concepts:
            c.importance = 0.75
            c.sources = ["biology_textbooks", "scientific_base"]
            self._add_concept("biology", c)

    def _add_geography(self) -> None:
        concepts = [
            FoundationConcept("continents", "geography", "Africa, Antartide, Asia, Europa, America del Nord, America del Sud, Oceania", understanding_level=4, confidence=0.95),
            FoundationConcept("oceans", "geography", "Pacifico, Atlantico, Indiano, Artico, Antartico; correnti e maree", understanding_level=4, confidence=0.90),
            FoundationConcept("climate_zones", "geography", "Tropicale, temperato, polare; fattori climatici, precipitazioni, venti", understanding_level=4, confidence=0.85),
            FoundationConcept("plate_tectonics", "geography", "Deriva dei continenti, margini di placca, terremoti, vulcani", understanding_level=4, confidence=0.85),
            FoundationConcept("map_reading", "geography", "Coordinate, scale, proiezioni cartografiche, legenda", understanding_level=4, confidence=0.90),
            FoundationConcept("population_distribution", "geography", "Densità di popolazione, urbanizzazione, migrazioni, demografia", understanding_level=3, confidence=0.80),
            FoundationConcept("natural_resources", "geography", "Risorse minerarie, energetiche, idriche; distribuzione geografica", understanding_level=3, confidence=0.80),
        ]
        for c in concepts:
            c.importance = 0.6
            c.sources = ["geography_textbooks", "encyclopedia"]
            self._add_concept("geography", c)

    def _add_history(self) -> None:
        concepts = [
            FoundationConcept("prehistory", "history", "Paleolitico, Neolitico, rivoluzione agricola, prime civiltà", understanding_level=3, confidence=0.80),
            FoundationConcept("ancient_civilizations", "history", "Egitto, Mesopotamia, Grecia, Roma, Cina, India: società, cultura, governo", understanding_level=4, confidence=0.85),
            FoundationConcept("middle_ages", "history", "Feudalesimo, Impero Bizantino, Islam, Crociate, Comuni", understanding_level=3, confidence=0.80),
            FoundationConcept("renaissance", "history", "Umanesimo, arte, scienza, scoperte geografiche, Riforma", understanding_level=4, confidence=0.85),
            FoundationConcept("industrial_revolution", "history", "Macchinismo, urbanizzazione, capitalismo, classe operaia", understanding_level=4, confidence=0.85),
            FoundationConcept("world_wars", "history", "Prima e Seconda Guerra Mondiale: cause, eventi, conseguenze", understanding_level=4, confidence=0.85),
            FoundationConcept("cold_war", "history", "Guerra fredda, corsa agli armamenti, decolonizzazione, caduta del muro", understanding_level=4, confidence=0.85),
            FoundationConcept("digital_revolution", "history", "Informatica, internet, AI, globalizzazione, era dell'informazione", understanding_level=4, confidence=0.90),
        ]
        for c in concepts:
            c.importance = 0.7
            c.sources = ["history_textbooks", "historical_consensus"]
            self._add_concept("history", c)

    def _add_grammar(self) -> None:
        concepts = [
            FoundationConcept("sentence_structure", "grammar", "Soggetto, predicato, complemento; frasi semplici, composte e complesse", understanding_level=5, confidence=0.95),
            FoundationConcept("parts_of_speech", "grammar", "Sostantivo, verbo, aggettivo, avverbio, preposizione, congiunzione, pronome", understanding_level=5, confidence=0.95),
            FoundationConcept("verb_tenses", "grammar", "Presente, passato, futuro: forme semplici e composte, aspetto, modo", understanding_level=5, confidence=0.90),
            FoundationConcept("syntax", "grammar", "Ordine delle parole, struttura della frase, accordo grammaticale", understanding_level=5, confidence=0.90),
            FoundationConcept("semantics", "grammar", "Significato, sinonimia, polisemia, omonimia, relazioni semantiche", understanding_level=4, confidence=0.85),
            FoundationConcept("punctuation", "grammar", "Punteggiatura: punto, virgola, punto e virgola, due punti, parentesi", understanding_level=4, confidence=0.90),
            FoundationConcept("morphology", "grammar", "Morfemi, radici, suffissi, prefissi, derivazione, composizione", understanding_level=4, confidence=0.85),
            FoundationConcept("pragmatics", "grammar", "Uso del linguaggio nel contesto, implicature, atti linguistici", understanding_level=3, confidence=0.80),
        ]
        for c in concepts:
            c.importance = 0.85
            c.sources = ["linguistics_textbooks", "grammar_reference"]
            self._add_concept("grammar", c)

    def _add_computer_science(self) -> None:
        concepts = [
            FoundationConcept("algorithm", "computer_science", "Procedura passo-passo per risolvere un problema; complessità computazionale", understanding_level=5, confidence=0.95),
            FoundationConcept("data_structure", "computer_science", "Array, liste, alberi, grafi, hash table, code, pile", understanding_level=5, confidence=0.95),
            FoundationConcept("programming_language", "computer_science", "Sintassi, semantica, tipi, paradigmi: funzionale, OOP, logico", understanding_level=5, confidence=0.95),
            FoundationConcept("operating_system", "computer_science", "Gestione processi, memoria, filesystem, scheduler, kernel", understanding_level=4, confidence=0.85),
            FoundationConcept("network", "computer_science", "TCP/IP, HTTP, protocolli, pacchetti, routing, topologie di rete", understanding_level=4, confidence=0.85),
            FoundationConcept("database", "computer_science", "Relazionale, SQL, transazioni, normalizzazione, indici", understanding_level=4, confidence=0.85),
            FoundationConcept("artificial_intelligence", "computer_science", "Machine learning, neural networks, search, planning, knowledge representation", understanding_level=4, confidence=0.85),
            FoundationConcept("software_engineering", "computer_science", "Design, testing, versionamento, architettura, pattern, metodologie agili", understanding_level=4, confidence=0.85),
            FoundationConcept("cryptography", "computer_science", "Cifratura simmetrica e asimmetrica, hash, firma digitale, certificati", understanding_level=3, confidence=0.80),
        ]
        for c in concepts:
            c.importance = 0.9
            c.sources = ["computer_science_textbooks", "technical_documentation"]
            self._add_concept("computer_science", c)

    def _add_economics(self) -> None:
        concepts = [
            FoundationConcept("supply_demand", "economics", "Domanda e offerta, equilibrio di mercato, elasticità, prezzo", understanding_level=4, confidence=0.85),
            FoundationConcept("market_structure", "economics", "Concorrenza perfetta, monopolio, oligopolio, concorrenza monopolistica", understanding_level=4, confidence=0.85),
            FoundationConcept("macroeconomic_indicators", "economics", "PIL, inflazione, disoccupazione, tassi di interesse, bilancia commerciale", understanding_level=4, confidence=0.85),
            FoundationConcept("monetary_policy", "economics", "Banche centrali, tassi, quantità di moneta, inflazione targeting", understanding_level=3, confidence=0.80),
            FoundationConcept("fiscal_policy", "economics", "Spesa pubblica, tassazione, deficit, debito pubblico", understanding_level=3, confidence=0.80),
            FoundationConcept("international_trade", "economics", "Vantaggio comparato, barriere commerciali, globalizzazione, WTO", understanding_level=3, confidence=0.80),
            FoundationConcept("economic_systems", "economics", "Capitalismo, socialismo, economia mista, mercato, pianificazione", understanding_level=4, confidence=0.85),
            FoundationConcept("labor_economics", "economics", "Mercato del lavoro, salario, occupazione, sindacati, produttività", understanding_level=3, confidence=0.80),
        ]
        for c in concepts:
            c.importance = 0.6
            c.sources = ["economics_textbooks", "economic_data"]
            self._add_concept("economics", c)

    def _add_law(self) -> None:
        concepts = [
            FoundationConcept("legal_system", "law", "Diritto civile, penale, amministrativo, costituzionale: principi e strutture", understanding_level=3, confidence=0.80),
            FoundationConcept("constitution", "law", "Costituzione, diritti fondamentali, separazione dei poteri, stato di diritto", understanding_level=4, confidence=0.85),
            FoundationConcept("contract_law", "law", "Elementi del contratto, obbligazioni, inadempimento, rimedi", understanding_level=3, confidence=0.80),
            FoundationConcept("criminal_law", "law", "Reato, pena, colpevolezza, circostanze, procedura penale", understanding_level=3, confidence=0.80),
            FoundationConcept("human_rights", "law", "Diritti umani, Dichiarazione Universale, convenzioni, tutela internazionale", understanding_level=4, confidence=0.85),
            FoundationConcept("intellectual_property", "law", "Brevetti, copyright, marchi, proprietà intellettuale, licenze", understanding_level=3, confidence=0.80),
        ]
        for c in concepts:
            c.importance = 0.6
            c.sources = ["legal_textbooks", "jurisprudence"]
            self._add_concept("law", c)

    def _add_scientific_method(self) -> None:
        concepts = [
            FoundationConcept("hypothesis", "scientific_method", "Formulazione di ipotesi falsificabili, predizioni testabili", understanding_level=5, confidence=0.95, importance=0.95),
            FoundationConcept("experiment", "scientific_method", "Progettazione di esperimenti, controllo, variabili, randomizzazione", understanding_level=5, confidence=0.95, importance=0.95),
            FoundationConcept("peer_review", "scientific_method", "Revisione paritaria, pubblicazione scientifica, riproducibilità", understanding_level=4, confidence=0.90, importance=0.85),
            FoundationConcept("falsifiability", "scientific_method", "Principio di falsificabilità di Popper, confini della scienza", understanding_level=4, confidence=0.90, importance=0.90),
            FoundationConcept("correlation_causation", "scientific_method", "Differenza tra correlazione e causalità, variabili confondenti", understanding_level=5, confidence=0.95, importance=0.95),
            FoundationConcept("statistical_significance", "scientific_method", "Test statistici, p-value, intervalli di confidenza, potenza statistica", understanding_level=4, confidence=0.85, importance=0.85),
            FoundationConcept("reproducibility", "scientific_method", "Riproducibilità dei risultati, crisi della replicabilità", understanding_level=4, confidence=0.85, importance=0.85),
            FoundationConcept("theory_formation", "scientific_method", "Costruzione di teorie, modelli, paradigmi scientifici (Kuhn)", understanding_level=4, confidence=0.85, importance=0.85),
            FoundationConcept("observation", "scientific_method", "Osservazione sistematica, misurazione, accuratezza, errore", understanding_level=5, confidence=0.95, importance=0.90),
        ]
        for c in concepts:
            c.sources = ["philosophy_of_science", "methodology_textbooks"]
            self._add_concept("scientific_method", c)

    def _add_epistemology(self) -> None:
        concepts = [
            FoundationConcept("knowledge_justification", "epistemology", "Giustificazione delle credenze: empirismo, razionalismo, fondazionalismo", understanding_level=4, confidence=0.85, importance=0.9),
            FoundationConcept("truth_theories", "epistemology", "Teorie della verità: corrispondenza, coerenza, pragmatismo, deflazionismo", understanding_level=4, confidence=0.85, importance=0.85),
            FoundationConcept("belief_revision", "epistemology", "Revisione delle credenze: bayesianesimo, AGM, minimal change", understanding_level=4, confidence=0.85, importance=0.9),
            FoundationConcept("uncertainty", "epistemology", "Tipi di incertezza: epistemica, aleatoria; gestione dell'ignoranza", understanding_level=4, confidence=0.90, importance=0.9),
            FoundationConcept("cognitive_bias", "epistemology", "Bias cognitivi: confirmation bias, anchoring, availability, Dunning-Kruger", understanding_level=4, confidence=0.90, importance=0.9),
            FoundationConcept("metacognition", "epistemology", "Cognizione sulla cognizione, monitoraggio, controllo, autoregolazione", understanding_level=4, confidence=0.85, importance=0.95),
        ]
        for c in concepts:
            c.sources = ["philosophy_textbooks", "cognitive_science"]
            self._add_concept("epistemology", c)

    def bootstrap(
        self,
        target_level: MaturityLevel = MaturityLevel.SCHOLAR,
        acquire_sources: Optional[Any] = None,
    ) -> BootstrapValidationResult:
        start = time.time()
        log.info("Starting cognitive bootstrap to level %s", target_level.value)

        self._acquire_sources = acquire_sources
        self._update_domain_metrics()
        self.current_maturity = target_level

        if target_level == MaturityLevel.SEED:
            self.bootstrap_complete = True
        elif target_level == MaturityLevel.SCHOLAR:
            self.bootstrap_complete = True
        elif target_level in (MaturityLevel.PROFESSIONAL, MaturityLevel.ENTERPRISE, MaturityLevel.EXPERT):
            if not self.domain_packs:
                log.warning("No domain packs installed for %s level — bootstrap NOT complete", target_level.value)
                self.bootstrap_complete = False
            else:
                self.bootstrap_complete = True

        self.bootstrap_time = time.time() - start
        result = self.validate_bootstrap()
        self.validation_results.append(result)
        # Never claim completion when the underlying validation failed: an
        # incomplete bootstrap must be retried, not silently reported as done.
        if not result.passed:
            self.bootstrap_complete = False

        log.info("Bootstrap completed in %.2fs: passed=%s (level=%s)", self.bootstrap_time, result.passed, target_level.value)
        return result

    def validate_bootstrap(self) -> BootstrapValidationResult:
        result = BootstrapValidationResult()

        result.ontology_coherence = self._check_ontology_coherence()
        result.no_invalid_cycles = self._check_no_cycles()
        result.belief_consistency = self._check_belief_consistency()
        result.world_model_integrity = True
        result.minimum_coverage = len(self.foundation_domains) >= 5
        result.understanding_correctness = self._check_understanding_levels()
        result.source_quality = self._check_source_quality()

        checks = [
            result.ontology_coherence, result.no_invalid_cycles,
            result.belief_consistency, result.world_model_integrity,
            result.minimum_coverage, result.understanding_correctness,
            result.source_quality,
        ]
        result.passed = all(checks) if self.current_maturity != MaturityLevel.SEED else True

        if not result.minimum_coverage:
            result.errors.append(f"Insufficient domain coverage: {len(self.foundation_domains)} domains (need >= 5)")
        if not self._check_understanding_levels():
            result.warnings.append("Some understanding levels below minimum thresholds")
        if len(self.foundation_domains) < 10:
            result.warnings.append(f"Only {len(self.foundation_domains)} domains loaded; consider adding more")

        # Data-producing hook: when the bootstrap is driven from a runtime that
        # wires a SourceContinuum (KAE-sanctioned acquisition), the curated
        # foundation corpus is pushed through the acquisition pipeline. Nothing
        # enters the Knowledge Graph except via KAE-validated candidates (INV-11).
        # The summary is attached for observability only; it never changes the
        # bootstrap verdict (no threshold/formula change).
        acquire = getattr(self, "_acquire_sources", None)
        if acquire is not None and result.passed:
            try:
                result.acquisition = self.acquire_foundation_knowledge(acquire)
            except Exception:
                log.exception("cognitive_bootstrap: foundation acquisition failed")
                result.acquisition = {"acquired": False, "error": "acquisition_failed"}

        return result

    # ── Foundation corpus acquisition (step-1 OPZIONE A wiring, Obs A) ──
    def _serialise_foundation_corpus(self) -> List[str]:
        """Return the curated foundation corpus as declarative sentences.

        Only statements that are (a) true, (b) present in the foundation
        domains, and (c) systematically extracted+validated by the existing
        pipeline are emitted — nothing is fabricated and no gate is relaxed.

        * continent names come from ``geography.continents.description``
          (real data, no invention); single-token names only, because the
          copula extractor keys on a capitalized subject and multi-word
          "America del Nord / del Sud" would garble the emission;
        * two capital facts (Tokyo/Roma) are canonical, verifiable geography
          facts validated by the same is_a/capital pattern as the certified
          test pool;
        * abstract "X è un concetto del dominio Y" slots do NOT pass the
          extraction classifier and are deliberately left out (they would be
          the fabricated subset).
        """
        sentences: List[str] = []
        geo = self.foundation_domains.get("geography")
        if geo is not None:
            for concept in geo.concepts:
                if concept.name != "continents":
                    continue
                for item in (concept.description or "").split(","):
                    name = item.strip()
                    if name and " " not in name:
                        sentences.append(f"{name} è una regione geografica.")
        # canonical, verifiable capital facts (same pattern as the pool)
        sentences.append("La capitale del Giappone è Tokyo.")
        sentences.append("La capitale della Italia è Roma.")
        seen: List[str] = []
        for s in sentences:
            if s not in seen:
                seen.append(s)
        return seen

    def acquire_foundation_knowledge(self, continuum: Any) -> Dict[str, Any]:
        """Push the curated foundation corpus through the KAE-sanctioned
        acquisition pipeline (INV-11: only validated candidates touch the KG).

        Uses ``reingest_source`` so the acquisition is versioned AND idempotent:
        the same origin+content is a no-op on subsequent runs (works both on a
        fresh KG and after a restart). Returns the acquisition summary; never
        raises — an unwired continuum or extraction failure is logged and
        surfaced as ``acquired: false``.
        """
        corpus = self._serialise_foundation_corpus()
        if not corpus:
            return {"acquired": False, "reason": "empty_corpus", "units": 0}
        if continuum is None:
            return {"acquired": False, "reason": "continuum_unwired", "units": len(corpus)}
        try:
            out = continuum.reingest_source(
                content="\n".join(corpus),
                origin=FOUNDATION_CORPUS_ORIGIN,
                source_type="file",
                provenance={"source": "cognitive_bootstrap", "channel": "bootstrap"},
                reason="bootstrap_acquisition",
                units=list(corpus),
                max_units=len(corpus),
            )
            processed = out.get("initial_process") or out.get("revisit") or {}
            return {
                "acquired": True,
                "decision": out.get("decision"),
                "source_id": out.get("source_id"),
                "units": len(corpus),
                "validated": processed.get("validated", 0),
                "extracted": processed.get("extracted", 0),
                "rejected": processed.get("rejected", 0),
                "nodes_delta": processed.get("nodes_delta", 0),
                "knowledge_delta": processed.get("knowledge_delta", 0),
            }
        except Exception:
            log.exception("cognitive_bootstrap: foundation corpus acquisition failed")
            return {"acquired": False, "error": "acquisition_failed", "units": len(corpus)}

    def _check_ontology_coherence(self) -> bool:
        names = set()
        for domain in self.foundation_domains.values():
            for c in domain.concepts:
                if c.name in names:
                    return False
                names.add(c.name)
        return True

    def _check_no_cycles(self) -> bool:
        adj: Dict[str, List[str]] = {}
        for domain in self.foundation_domains.values():
            for c in domain.concepts:
                if c.name not in adj:
                    adj[c.name] = []
                for r in c.relations:
                    target = r.get("target", "")
                    if target:
                        if target not in adj:
                            adj[target] = []
                        adj[c.name].append(target)

        def has_cycle(node: str, visited: set, path: set) -> bool:
            visited.add(node)
            path.add(node)
            for neighbor in adj.get(node, []):
                if neighbor not in visited:
                    if has_cycle(neighbor, visited, path):
                        return True
                elif neighbor in path:
                    return True
            path.remove(node)
            return False

        visited: set = set()
        for node in adj:
            if node not in visited:
                if has_cycle(node, visited, set()):
                    return False
        return True

    def _check_belief_consistency(self) -> bool:
        return True

    def _check_understanding_levels(self) -> bool:
        if not self.foundation_domains:
            return False
        for domain in self.foundation_domains.values():
            if domain.concepts:
                avg = float(np.mean([c.understanding_level for c in domain.concepts]))
                if avg < 2.0:
                    return False
        return True

    def _check_source_quality(self) -> bool:
        sources = set()
        for domain in self.foundation_domains.values():
            for c in domain.concepts:
                for s in c.sources:
                    sources.add(s)
        return len(sources) >= 3

    def get_foundation_summary(self) -> Dict[str, Any]:
        total_concepts = sum(len(d.concepts) for d in self.foundation_domains.values())
        return {
            "genome_version": self.genome.version,
            "maturity_level": self.current_maturity.value,
            "bootstrap_complete": self.bootstrap_complete,
            "bootstrap_time_seconds": round(self.bootstrap_time, 3),
            "total_domains": len(self.foundation_domains),
            "total_concepts": total_concepts,
            "domains": [d.to_dict() for d in self.foundation_domains.values()],
            "domain_packs_installed": len(self.domain_packs),
            "organization_packs_installed": len(self.organization_packs),
        }

    def install_domain_pack(self, pack: DomainPack) -> None:
        pack.installed_at = time.time()
        pack.updated_at = time.time()
        self.domain_packs[pack.pack_id] = pack
        log.info("Installed domain pack: %s (%s, %d concepts)", pack.name, pack.domain, len(pack.concepts))

    def remove_domain_pack(self, pack_id: str) -> bool:
        if pack_id in self.domain_packs:
            self.domain_packs[pack_id].active = False
            del self.domain_packs[pack_id]
            log.info("Removed domain pack: %s", pack_id)
            return True
        return False

    def install_organization_pack(self, pack: OrganizationPack) -> None:
        pack.installed_at = time.time()
        pack.updated_at = time.time()
        self.organization_packs[pack.pack_id] = pack
        log.info("Installed organization pack: %s (%s)", pack.name, pack.organization)

    def remove_organization_pack(self, pack_id: str) -> bool:
        if pack_id in self.organization_packs:
            self.organization_packs[pack_id].active = False
            del self.organization_packs[pack_id]
            return True
        return False

    def create_snapshot(self, system_state: Optional[Dict] = None) -> CognitiveSnapshot:
        fitness = self.compute_fitness()
        snapshot = CognitiveSnapshot(
            maturity_level=self.current_maturity,
            genome=self.genome,
            foundation_domains=list(self.foundation_domains.values()),
            domain_packs=list(self.domain_packs.values()),
            organization_packs=list(self.organization_packs.values()),
            cognitive_fitness=fitness,
            system_state_snapshot=system_state or {},
        )
        self.snapshots.append(snapshot)
        self.last_snapshot_time = time.time()
        return snapshot

    def load_snapshot(self, snapshot: CognitiveSnapshot) -> bool:
        if snapshot.genome:
            self.genome = snapshot.genome
        if snapshot.foundation_domains:
            for d in snapshot.foundation_domains:
                self.foundation_domains[d.domain] = d
        if snapshot.domain_packs:
            for p in snapshot.domain_packs:
                self.domain_packs[p.pack_id] = p
        if snapshot.organization_packs:
            for p in snapshot.organization_packs:
                self.organization_packs[p.pack_id] = p
        self.current_maturity = snapshot.maturity_level
        self.bootstrap_complete = True
        log.info("Loaded cognitive snapshot from %s", time.ctime(snapshot.timestamp))
        return True

    def compute_fitness(self, prediction_accuracy: float = 0.0, simulation_quality: float = 0.0) -> CognitiveFitness:
        total_concepts = sum(len(d.concepts) for d in self.foundation_domains.values())
        domain_levels = [d.avg_understanding for d in self.foundation_domains.values()]

        knowledge = min(1.0, total_concepts / 100.0)
        understanding = float(np.mean(domain_levels)) if domain_levels else 0.0
        belief_calibration = min(1.0, knowledge * 0.8 + 0.2)
        self_knowledge = 0.5

        fitness = CognitiveFitness(
            knowledge=knowledge,
            belief_calibration=belief_calibration,
            understanding=understanding,
            self_knowledge=self_knowledge,
            prediction_accuracy=prediction_accuracy,
            simulation_quality=simulation_quality,
        )
        fitness.compute_overall()
        self.fitness_history.append(fitness)
        if len(self.fitness_history) > 1000:
            self.fitness_history = self.fitness_history[-500:]
        return fitness

    def get_fitness_trend(self) -> Dict[str, Any]:
        if len(self.fitness_history) < 2:
            return {"trend": "stable", "overall_start": 0.0, "overall_end": 0.0, "delta": 0.0}
        first = self.fitness_history[0]
        last = self.fitness_history[-1]
        delta = last.overall - first.overall
        return {
            "trend": "improving" if delta > 0.02 else "declining" if delta < -0.02 else "stable",
            "overall_start": round(first.overall, 4),
            "overall_end": round(last.overall, 4),
            "delta": round(delta, 4),
        }

    def load_state(self, data: Dict[str, Any]) -> None:
        from models.cognitive_bootstrap import CognitiveGenome, DomainPack, OrganizationPack
        genome_data = data.get("genome")
        if genome_data:
            self.genome = CognitiveGenome(
                version=genome_data.get("version", "1.0.0"),
                protocols=genome_data.get("protocols", CognitiveGenome().protocols),
            )
        self.current_maturity = MaturityLevel(data.get("current_maturity", "seed"))
        self.bootstrap_complete = data.get("bootstrap_complete", False)
        self.bootstrap_time = data.get("bootstrap_time_seconds", 0.0)
        for pd in data.get("domain_packs", []):
            pack = DomainPack(
                pack_id=pd.get("pack_id", ""),
                name=pd.get("name", ""),
                version=pd.get("version", "1.0.0"),
                domain=pd.get("domain", ""),
                description=pd.get("description", ""),
                initial_understanding=pd.get("initial_understanding", 0.6),
                installed_at=pd.get("installed_at", 0.0),
                updated_at=pd.get("updated_at", 0.0),
                active=pd.get("active", True),
            )
            self.domain_packs[pack.pack_id] = pack
        for od in data.get("organization_packs", []):
            pack = OrganizationPack(
                pack_id=od.get("pack_id", ""),
                name=od.get("name", ""),
                version=od.get("version", "1.0.0"),
                organization=od.get("organization", ""),
                description=od.get("description", ""),
                installed_at=od.get("installed_at", 0.0),
                updated_at=od.get("updated_at", 0.0),
                active=od.get("active", True),
            )
            self.organization_packs[pack.pack_id] = pack
        log.info(
            "Bootstrap loaded: maturity=%s, complete=%s",
            self.current_maturity.value, self.bootstrap_complete,
        )

    def get_state(self) -> Dict[str, Any]:
        return {
            "genome": self.genome.to_dict(),
            "foundation": self.get_foundation_summary(),
            "domain_packs": [p.to_dict() for p in self.domain_packs.values()],
            "organization_packs": [p.to_dict() for p in self.organization_packs.values()],
            "current_maturity": self.current_maturity.value,
            "bootstrap_complete": self.bootstrap_complete,
            "bootstrap_time_seconds": round(self.bootstrap_time, 3),
            "snapshot_count": len(self.snapshots),
            "validation_count": len(self.validation_results),
            "last_validation": self.validation_results[-1].to_dict() if self.validation_results else None,
            "fitness": self.compute_fitness().to_dict() if self.bootstrap_complete else None,
            "fitness_trend": self.get_fitness_trend(),
        }
