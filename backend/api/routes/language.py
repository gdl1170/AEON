from __future__ import annotations

import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from api.routes._shared import (
    _sm,
    concept_formation,
    concept_space,
    curiosity_engine,
    engine,
    grammar_engine,
    internal_language,
    internal_representation,
    language_acquisition,
    language_cognition,
    language_evolution_state,
    language_generator,
    language_learning,
    language_state,
    multilingual_mapper,
    semantic_graph,
    semantic_language_engine,
    symbol_memory,
)
from core.auth import require_poweruser

log = logging.getLogger("aeon")
router = APIRouter()


class UnderstandRequest(BaseModel):
    text: str


class GenerateRequest(BaseModel):
    concept: str
    context: Optional[str] = None


class ConceptRelationRequest(BaseModel):
    source: str
    target: str
    relation_type: str = "related"


class AnalyzeRequest(BaseModel):
    text: str
    language: str = "it"


class GenerateRequest2(BaseModel):
    concept: str
    language: str = "it"
    intention: str = "statement"


class GrammarGenerateRequest(BaseModel):
    concepts: List[str]
    intention: str = "statement"
    language: str = "it"
    tense: str = "present"
    subject: Optional[str] = None
    max_words: int = 20


class TranslateRequest(BaseModel):
    text: str
    from_lang: str = "it"
    to_lang: str = "en"


class ConceptCreateRequest(BaseModel):
    label: str
    features: List[str] = []
    description: str = ""


class ConceptAnalyzeRequest(BaseModel):
    text: str


class SemanticUnderstandRequest(BaseModel):
    text: str
    language: str = "it"


class SemanticGenerateRequest(BaseModel):
    concept: str
    language: str = "it"
    intention: str = "statement"


class SemanticLearnRequest(BaseModel):
    word: str
    context: str
    language: str = "it"


@router.post("/language/understand")
async def language_understand(request: UnderstandRequest,
                              _user: dict = Depends(require_poweruser)):
    emb = engine.embed_text(request.text)
    result = language_cognition.understand(request.text, emb)
    return {
        "input": request.text,
        "phonemes": result.get("phonemes", []),
        "morphemes": result.get("morphemes", []),
        "syntax_tree": result.get("syntax_tree", {}),
        "resolved": result.get("resolved", {}),
        "meaning_update": result.get("meaning_update", {}),
    }


@router.post("/language/generate-v1")
async def language_generate_v1(request: GenerateRequest,
                               _user: dict = Depends(require_poweruser)):
    text = language_generator.generate(request.concept, request.context)
    return {"generated_text": text}


@router.get("/language/concepts")
async def language_concepts():
    concepts = []
    rel_map: Dict[str, List[Dict]] = {}
    for r in semantic_graph.relations:
        rel_map.setdefault(r.source_id, []).append({
            "target": r.target_id,
            "type": r.relation_type,
            "strength": r.weight,
        })
    for cid, c in semantic_graph.concepts.items():
        concepts.append({
            "id": cid,
            "label": c.label,
            "embedding": c.embedding.tolist() if hasattr(c.embedding, 'tolist') else list(c.embedding),
            "relations": rel_map.get(cid, []),
        })
    return {"concepts": concepts}


@router.get("/language/evolution")
async def get_language_evolution():
    return {
        "vocab_size": language_learning.vocab_size if hasattr(language_learning, 'vocab_size') else 0,
        "grammar_rules": len(language_learning.grammar_rules) if hasattr(language_learning, 'grammar_rules') else 0,
        "symbols_learned": len(language_learning.symbols) if hasattr(language_learning, 'symbols') else 0,
        "concepts": len(semantic_graph.concepts),
        "relations": len(semantic_graph.relations),
    }


@router.post("/language/learn")
async def language_learn(text: str = Query(...), _user: dict = Depends(require_poweruser)):
    language_learning.learn_symbols(text)
    language_learning.learn_words(text)
    emb = engine.embed_text(text)
    language_cognition.understand(text, emb)
    return {"learned": True, "text": text}


@router.post("/language/analyze")
async def language_analyze(request: AnalyzeRequest,
                           _user: dict = Depends(require_poweruser)):
    emb = engine.embed_text(request.text)
    result = language_acquisition.parse_sentence(request.text, request.language)
    context_result = language_acquisition.learn_from_context(request.text, emb, request.language)
    result["learning"] = context_result
    return result


@router.post("/language/generate")
async def language_generate_v2(request: GenerateRequest2,
                               _user: dict = Depends(require_poweruser)):
    result = language_acquisition.generate_language(
        request.concept, request.language, request.intention,
    )
    return result


@router.post("/language/generate-structured")
async def language_generate_structured(request: GrammarGenerateRequest,
                                       _user: dict = Depends(require_poweruser)):
    result = grammar_engine.generate(
        concepts=request.concepts,
        intention=request.intention,
        language=request.language,
        tense=request.tense,
        subject=request.subject,
        max_words=request.max_words,
    )
    return result


@router.get("/language/state")
async def language_state_v2():
    acq_state = language_acquisition.get_state()
    ls = language_state.to_dict() if hasattr(language_state, 'to_dict') else {}
    return {
        "acquisition": acq_state,
        "language_state": ls,
        "cognition": language_cognition.get_state(),
        "learning": language_learning.get_state(),
        "internal": internal_language.get_state(),
    }


@router.post("/language/vocabulary/upload")
async def language_vocabulary_upload(file: UploadFile = File(...), language: str = "it",
                                     _user: dict = Depends(require_poweruser)):
    content = await file.read()
    filename = file.filename or ""
    words = []

    if filename.endswith(".json"):
        import json
        data = json.loads(content)
        words = data if isinstance(data, list) else data.get("words", data.get("vocabulary", []))
    elif filename.endswith(".csv"):
        import csv
        import io
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            words.append({k.strip(): v.strip() for k, v in row.items() if v and v.strip()})
    elif filename.endswith(".txt"):
        text = content.decode("utf-8").strip()
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                words.append({"symbol": line, "pos": "unknown"})
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Use .json, .csv, or .txt")

    if not words:
        raise HTTPException(status_code=400, detail="No words found in file")

    result = language_acquisition.bulk_import_words(words, language)
    return {"file": filename, "language": language, **result}


@router.get("/language/vocabulary")
async def language_vocabulary(
    language: str = "it",
    min_confidence: float = 0.0,
    sort_by: str = "confidence",
):
    vocab = language_acquisition.get_vocabulary(language, min_confidence, sort_by)
    return {
        "language": language,
        "total": len(vocab),
        "vocabulary": vocab,
    }


@router.get("/language/acquisition-state")
async def language_acquisition_state():
    return {
        "state": language_acquisition.state.to_dict(),
        "metrics": language_acquisition.analyze_language_state(),
        "new_terms": language_acquisition.get_new_terms()[-20:],
        "mappings_count": len(language_acquisition.get_multilingual_mappings()),
    }


@router.post("/language/translate")
async def language_translate(request: TranslateRequest,
                             _user: dict = Depends(require_poweruser)):
    return language_acquisition.translate_text(
        request.text, request.from_lang, request.to_lang,
    )


@router.post("/language/learn-word")
async def language_learn_word(text: str = Query(...), lang: str = "it",
                              _user: dict = Depends(require_poweruser)):
    emb = engine.embed_text(text)
    result = language_acquisition.learn_from_context(text, emb, lang)
    return result


@router.post("/language/neural-map")
async def language_neural_map(language: str = "it", _user: dict = Depends(require_poweruser)):
    return language_acquisition.language_to_neural_mapping(language)


@router.get("/language/meaning")
async def language_meaning(word: str = Query(...), language: str = "it"):
    return language_acquisition.get_word_meaning(word, language)


@router.get("/semantic/graph")
async def semantic_graph_route():
    links = []
    for r in semantic_graph.relations:
        links.append({
            "source": r.source_id,
            "target": r.target_id,
            "type": r.relation_type,
            "strength": r.weight,
        })
    return {
        "nodes": [{"id": cid, "label": c.label} for cid, c in semantic_graph.concepts.items()],
        "links": links,
    }


@router.get("/semantic/neuron-mapping")
async def semantic_neuron_mapping():
    links = engine.map_neurons_to_concepts(semantic_graph)
    return {"mappings": links, "total": len(links)}


@router.post("/concept/create")
async def concept_create(request: ConceptCreateRequest,
                         _user: dict = Depends(require_poweruser)):
    emb = engine.embed_text(request.label)
    cid = concept_formation.observe_experience(
        embedding=emb,
        features=request.features,
        source_id="api",
        context=request.description,
        metadata={"source": "api_creation"},
    )
    if cid:
        concept_formation.assign_language_label(
            cid, name=request.label,
            description=request.description,
        )
        return {"concept_id": cid, "label": request.label, "status": "created"}
    return {"status": "already_exists", "label": request.label}


@router.get("/concept/state")
async def concept_state():
    return concept_formation.get_state()


@router.get("/concept/graph")
async def concept_graph():
    return concept_formation.get_concept_graph()


@router.get("/concept/history")
async def concept_history():
    return {"history": concept_formation._concept_history[-50:]}


@router.post("/concept/analyze")
async def concept_analyze(request: ConceptAnalyzeRequest,
                          _user: dict = Depends(require_poweruser)):
    emb = engine.embed_text(request.text)
    gaps = curiosity_engine.identify_knowledge_gaps(emb, request.text)
    cid = concept_formation.observe_experience(
        embedding=emb,
        source_id="analysis",
        context=request.text,
    )
    anomaly, score = concept_formation.pattern_detector.detect_anomaly(emb)
    return {
        "concept_id": cid,
        "anomaly": anomaly,
        "anomaly_score": round(score, 3),
        "knowledge_gaps": gaps[-3:] if gaps else [],
    }


@router.get("/concept/emergent")
async def concept_emergent():
    concepts = concept_formation.get_emergent_concepts()
    return {
        "emergent": [c.to_dict() for c in concepts],
        "count": len(concepts),
    }


@router.post("/concept/form-category")
async def concept_form_category(concept_ids: List[str] = Query(...),
                                label: str = "",
                                _user: dict = Depends(require_poweruser)):
    cat_id = concept_formation.form_category(concept_ids, label)
    if cat_id:
        return {"category_id": cat_id, "status": "created"}
    return {"status": "need_at_least_2_concepts"}


@router.post("/concept/assign-language")
async def concept_assign_language(concept_id: str = Query(...),
                                  name: str = Query(...),
                                  description: str = Query(""),
                                  grammatical_category: str = Query("noun"),
                                  _user: dict = Depends(require_poweruser)):
    ok = concept_formation.assign_language_label(
        concept_id, name, description, grammatical_category,
    )
    return {"success": ok}


@router.post("/concept/induce")
async def concept_induce(premise_ids: List[str] = Query(...),
                         label: str = "",
                         _user: dict = Depends(require_poweruser)):
    cid = concept_formation.generate_by_induction(premise_ids, engine.embed_text, label)
    if cid:
        return {"concept_id": cid, "status": "induced"}
    return {"status": "need_at_least_2_premises"}


@router.post("/concept/analogize")
async def concept_analogize(source_id: str = Query(...),
                            target_id: str = Query(...),
                            label: str = "",
                            _user: dict = Depends(require_poweruser)):
    cid = concept_formation.generate_by_analogy(source_id, target_id, engine.embed_text, label)
    if cid:
        return {"concept_id": cid, "status": "analogy_created"}
    return {"status": "concepts_not_found"}


@router.post("/concept/combine")
async def concept_combine(concept_a: str = Query(...),
                          concept_b: str = Query(...),
                          label: str = "",
                          _user: dict = Depends(require_poweruser)):
    cid = concept_formation.generate_by_combination(concept_a, concept_b, engine.embed_text, label)
    if cid:
        return {"concept_id": cid, "status": "combined"}
    return {"status": "concepts_not_found"}


@router.post("/semantic-language/understand")
async def semantic_language_understand(request: SemanticUnderstandRequest,
                                       _user: dict = Depends(require_poweruser)):
    emb = engine.embed_text(request.text)
    result = semantic_language_engine.understand_sentence(request.text, emb, request.language)
    return result


@router.post("/semantic-language/generate")
async def semantic_language_generate(request: SemanticGenerateRequest,
                                     _user: dict = Depends(require_poweruser)):
    result = semantic_language_engine.generate_sentence(
        request.concept, request.language, request.intention,
    )
    return result


@router.post("/semantic-language/learn")
async def semantic_language_learn(request: SemanticLearnRequest,
                                  _user: dict = Depends(require_poweruser)):
    emb = engine.embed_text(request.context)
    result = semantic_language_engine.learn_semantic_meaning(
        request.word, request.context, emb, request.language,
    )
    return result


@router.get("/semantic-language/state")
async def semantic_language_state():
    sle = semantic_language_engine.get_state()
    cs = concept_space.get_graph() if hasattr(concept_space, 'get_graph') else {}
    ir = internal_representation.get_compression_metrics() if hasattr(internal_representation, 'get_compression_metrics') else {}
    mm = multilingual_mapper.get_state() if hasattr(multilingual_mapper, 'get_state') else {}
    les = language_evolution_state.to_dict() if hasattr(language_evolution_state, 'to_dict') else {}
    return {
        "semantic_engine": sle,
        "concept_space": cs,
        "internal_symbols": ir,
        "multilingual": mm,
        "language_evolution": les,
    }


@router.get("/semantic-language/evolution")
async def semantic_language_evolution(limit: int = 20):
    evo = semantic_language_engine.get_evolution_history(limit=limit)
    return {"evolutions": evo, "total": len(evo)}


class SubstrateFeedbackRequest(BaseModel):
    word: str
    concept_id: Optional[str] = None
    positive: bool = True
    language: str = "it"


@router.get("/language/substrate")
async def language_substrate_state():
    """Observability surface of AEON's local Neural Language Substrate."""
    state = semantic_language_engine.get_substrate_state()
    state["metrics"] = semantic_language_engine.compute_metrics()
    state["comprehension"] = round(semantic_language_engine.state.comprehension_score, 3)
    state["semantic_confidence"] = round(semantic_language_engine.state.semantic_confidence, 3)
    if getattr(symbol_memory, "_get", lambda: symbol_memory)() is not None:
        state["symbols_count"] = len(symbol_memory.symbols)
        state["concepts_count"] = len(symbol_memory.concept_symbols)
        state["mappings"] = [
            {"concept_id": cid, "symbols": syms[:20]}
            for cid, syms in list(symbol_memory.concept_symbols.items())[:50]
        ]
        state["substrate_state"] = symbol_memory.get_state()
    return state


@router.post("/language/substrate/train")
async def language_substrate_train(language: str = Query("it"),
                                   _user: dict = Depends(require_poweruser)):
    """Self-training step: applies a real learning signal (I-LANG-10)."""
    if symbol_memory is None:
        return {"error": "substrate unavailable"}
    trace = semantic_language_engine.self_train_language(language)
    trace["plasticity"] = round(symbol_memory.plasticity, 3)
    trace["doubt"] = round(symbol_memory.doubt, 3)
    return trace


@router.post("/language/substrate/feedback")
async def language_substrate_feedback(request: SubstrateFeedbackRequest,
                                      _user: dict = Depends(require_poweruser)):
    result = semantic_language_engine.apply_language_feedback(
        request.word, request.language, request.concept_id, request.positive,
    )
    return result


@router.post("/language/substrate/generate")
async def language_substrate_generate(request: UnderstandRequest,
                                      _user: dict = Depends(require_poweruser)):
    """Generate from AEON's internal representation (no external generator)."""
    emb = engine.embed_text(request.text)
    result = semantic_language_engine.generate_from_internal(
        request.text, "it", emb,
    )
    return result


@router.get("/semantic-language/concept-space")
async def semantic_concept_space():
    return concept_space.get_graph()


@router.post("/semantic-language/create-internal-symbol")
async def semantic_create_internal_symbol(concept_id: str = Query(...),
                                          _user: dict = Depends(require_poweruser)):
    symbol = concept_space.create_internal_symbol(concept_id)
    if symbol:
        created = internal_representation.create_symbol(
            concept_label=concept_id,
            description=f"Internal symbol for {concept_id}",
        )
        return {"symbol": symbol, "internal": created.to_dict()}
    return {"error": "Concept not found"}


@router.get("/semantic-language/internal-symbols")
async def semantic_internal_symbols():
    return internal_representation.get_compression_metrics()


@router.post("/semantic-language/translate-concept")
async def semantic_translate_concept(concept_id: str = Query(...), language: str = Query(...),
                                     _user: dict = Depends(require_poweruser)):
    word = multilingual_mapper.get_word(concept_id, language)
    return {"concept_id": concept_id, "language": language, "word": word} if word else {"error": "No mapping found"}


@router.get("/semantic-language/reflection")
async def semantic_language_reflection():
    return semantic_language_engine.language_reflection()


@router.get("/semantic-language/metrics")
async def semantic_language_metrics():
    return semantic_language_engine.compute_metrics()


@router.post("/semantic-language/neural-activate")
async def semantic_neural_activate(word: str = Query(...), language: str = Query("it"),
                                   _user: dict = Depends(require_poweruser)):
    return semantic_language_engine.neural_activate(word, language)


@router.post("/semantic-language/reason")
async def semantic_language_reason(concept: str = Query(...), language: str = Query("it"),
                                   _user: dict = Depends(require_poweruser)):
    reasoner = _sm.reasoning if hasattr(_sm, 'reasoning') else None
    return semantic_language_engine.reason_about_concept(concept, language, reasoner=reasoner)


@router.post("/semantic-language/reflect")
async def semantic_language_reflect(_user: dict = Depends(require_poweruser)):
    refl = _sm.reflection if hasattr(_sm, 'reflection') else None
    return semantic_language_engine.reflect_on_language(reflection_module=refl)
