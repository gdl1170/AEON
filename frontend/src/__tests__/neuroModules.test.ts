import { mapEventToModule } from "../../lib/neuro/modules";

describe("mapEventToModule", () => {
  it("maps every backend cognitive region to a canonical module", () => {
    const regions = [
      "perception",
      "semantic_learning",
      "entity_recognition",
      "knowledge_acquisition",
      "validation",
      "memory_consolidation",
      "reasoning",
      "decision",
      "response_generation",
    ];
    for (const r of regions) {
      expect(mapEventToModule({ cognitive_region: r })).not.toBeNull();
    }
  });

  it("does not mis-map generation/goal modules to language", () => {
    expect(mapEventToModule({ module_name: "goal_generator" })).toBe("decision");
    expect(mapEventToModule({ module_name: "goal_manager" })).toBe("decision");
    expect(mapEventToModule({ module_name: "knowledge_generation_engine" })).toBe("learning");
    // genuine language generators stay on language
    expect(mapEventToModule({ module_name: "language_generator" })).toBe("language");
    expect(mapEventToModule({ module_name: "response_composer" })).toBe("language");
  });

  it("maps real engine modules that were previously dropped", () => {
    expect(mapEventToModule({ module_name: "experience_engine" })).toBe("learning");
    expect(mapEventToModule({ module_name: "autonomy_module" })).toBe("decision");
    expect(mapEventToModule({ module_name: "attention_mechanism" })).toBe("meta");
    expect(mapEventToModule({ module_name: "global_workspace" })).toBe("meta");
    expect(mapEventToModule({ event_type: "entity_recognition" })).toBe("learning");
  });

  it("keeps the core engine thought events visible (not dropped)", () => {
    expect(mapEventToModule({ module_name: "api", event_type: "cognitive.thought" })).toBe("reasoning");
    expect(mapEventToModule({ module_name: "internal_thought_engine" })).toBe("reasoning");
    expect(mapEventToModule({ module_name: "api", event_type: "cognitive.evaluated" })).toBe("decision");
    expect(mapEventToModule({ module_name: "api", event_type: "memory.stored" })).toBe("memory");
    expect(mapEventToModule({ module_name: "api", event_type: "cognitive.learned" })).toBe("learning");
  });

  it("still maps the canonical modules", () => {
    expect(mapEventToModule({ module_name: "reasoning_engine" })).toBe("reasoning");
    expect(mapEventToModule({ module_name: "memory" })).toBe("memory");
    expect(mapEventToModule({ module_name: "cognitive_router" })).toBe("decision");
    expect(mapEventToModule({ module_name: "simulation_engine" })).toBe("simulation");
    expect(mapEventToModule({ module_name: "narrative_identity" })).toBe("identity");
  });

  it("maps the runtime heartbeat tick to meta cognition", () => {
    expect(mapEventToModule({ module_name: "cognitive_runtime", event_type: "system.tick" })).toBe("meta");
    expect(mapEventToModule({ module_name: "cognitive_runtime", event_type: "system.heartbeat" })).toBe("meta");
  });
});