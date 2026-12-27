import { Suspense } from "react";
import dynamic from "next/dynamic";
import type { Tab } from "../../config/navigation";
import { LoadingFallback } from "./LoadingFallback";
import PanelErrorBoundary from "../PanelErrorBoundary";
import { useLanguage } from "../../contexts/LanguageContext";

const AeonInterface = dynamic(() => import("../AeonInterface"), { ssr: false });
const CognitiveDashboard = dynamic(() => import("../CognitiveDashboard"), { ssr: false });
const CognitiveLifeDashboard = dynamic(() => import("../CognitiveLifeDashboard"), { ssr: false });
const CognitiveEvolutionDashboard = dynamic(() => import("../CognitiveEvolutionDashboard"), { ssr: false });
const LanguageEvolutionDashboard = dynamic(() => import("../LanguageEvolutionDashboard"), { ssr: false });
const ConceptEvolutionDashboard = dynamic(() => import("../ConceptEvolutionDashboard"), { ssr: false });
const RealityAlignmentDashboard = dynamic(() => import("../RealityAlignmentDashboard"), { ssr: false });
const NeuralSubstrateDashboard = dynamic(() => import("../NeuralSubstrateDashboard"), { ssr: false });
const CognitiveStateDashboard = dynamic(() => import("../CognitiveStateDashboard"), { ssr: false });
const MemoryView = dynamic(() => import("../MemoryView"), { ssr: false });
const ValidationDashboard = dynamic(() => import("../ValidationDashboard"), { ssr: false });
const EvolutionObservatoryDashboard = dynamic(() => import("../EvolutionObservatoryDashboard"), { ssr: false });
const CognitiveObservatory = dynamic(() => import("../observatory/CognitiveObservatory"), { ssr: false });
const NeuralDashboard = dynamic(() => import("../neural/NeuralDashboard"), { ssr: false });
const CognitiveAlgebraTab = dynamic(() => import("../algebra/CognitiveAlgebraTab"), { ssr: false });
const LineageDashboard = dynamic(() => import("../lineage/LineageDashboard"), { ssr: false });
const WebScanner = dynamic(() => import("../WebScanner"), { ssr: false });
const FileUploader = dynamic(() => import("../FileUploader"), { ssr: false });
const HowTo = dynamic(() => import("../HowTo"), { ssr: false });
const DemoGuide = dynamic(() => import("../DemoGuide"), { ssr: false });
const NeuralNetwork3D = dynamic(() => import("../NeuralNetwork3D"), { ssr: false });
const GraphicsDashboard = dynamic(() => import("../graphics/GraphicsDashboard"), { ssr: false });
const SystemMonitor = dynamic(() => import("../SystemMonitor"), { ssr: false });
const DCFPage = dynamic(() => import("../../pages/dcf/index"), { ssr: false });
const EvolutionCenter = dynamic(() => import("../aeml/EvolutionCenter"), { ssr: false });
const ThinkingDashboard = dynamic(() => import("../accf/ThinkingDashboard"), { ssr: false });
const TellingDashboard = dynamic(() => import("../accf/TellingDashboard"), { ssr: false });
const KnowledgeAcquisitionDashboard = dynamic(() => import("../KnowledgeAcquisitionDashboard"), { ssr: false });
const TransparencyDashboard = dynamic(() => import("../TransparencyDashboard"), { ssr: false });
const EvolutionLensDashboard = dynamic(() => import("../EvolutionLensDashboard"), { ssr: false });
const SelfMemoryExplorer = dynamic(() => import("../observatory/SelfMemoryExplorer"), { ssr: false });
const IdentityDashboard = dynamic(() => import("../identity/IdentityDashboard"), { ssr: false });
const BootstrapDashboard = dynamic(() => import("../bootstrap/BootstrapDashboard"), { ssr: false });
const SourceEvolutionDashboard = dynamic(() => import("../SourceEvolutionDashboard"), { ssr: false });
const QualityDashboard = dynamic(() => import("../QualityDashboard"), { ssr: false });
const LinguisticDashboard = dynamic(() => import("../LinguisticDashboard"), { ssr: false });
const IntegrityDashboard = dynamic(() => import("../IntegrityDashboard"), { ssr: false });
const KnowledgeOverviewPanel = dynamic(() => import("../graphics/KnowledgeOverviewPanel"), { ssr: false });
const ReflectionRegistryPanel = dynamic(() => import("../graphics/ReflectionRegistryPanel"), { ssr: false });
const SourceEvolutionPanel = dynamic(() => import("../graphics/SourceEvolutionPanel"), { ssr: false });
const EvolutionContinuumPanel = dynamic(() => import("../graphics/EvolutionContinuumPanel"), { ssr: false });
const LongitudinalEvolutionPanel = dynamic(() => import("../graphics/LongitudinalEvolutionPanel"), { ssr: false });
const ReuseAdaptationPanel = dynamic(() => import("../graphics/ReuseAdaptationPanel"), { ssr: false });
const BehaviorChangePanel = dynamic(() => import("../graphics/BehaviorChangePanel"), { ssr: false });
const CognitiveAdaptationPanel = dynamic(() => import("../graphics/CognitiveAdaptationPanel"), { ssr: false });

interface TabContentProps {
  tab: Tab;
  aeonName?: string;
}

export default function TabContent({ tab, aeonName }: TabContentProps) {
  const { t } = useLanguage();
  return (
    <PanelErrorBoundary key={tab} title={t.persistence.panelFailed} retryLabel={t.persistence.retry}>
    <Suspense fallback={<LoadingFallback />}>
      {tab === "aeon" && <div className="h-full"><AeonInterface aeonName={aeonName} /></div>}
      {tab === "evolution" && <div><CognitiveEvolutionDashboard /></div>}
      {tab === "cognitive" && <div><CognitiveDashboard /></div>}
      {tab === "life" && <div className="h-full"><CognitiveLifeDashboard /></div>}
      {tab === "language" && <div className="h-full"><LanguageEvolutionDashboard /></div>}
      {tab === "concepts" && <div className="h-full"><ConceptEvolutionDashboard /></div>}
      {tab === "reality" && <div className="h-full"><RealityAlignmentDashboard /></div>}
      {tab === "substrate" && <div className="h-full"><NeuralSubstrateDashboard /></div>}
      {tab === "observatory" && <div className="h-full"><EvolutionObservatoryDashboard /></div>}
      {tab === "cognitive-obs" && <div><CognitiveObservatory /></div>}
      {tab === "neural" && <div className="h-full"><NeuralDashboard /></div>}
      {tab === "lineage" && <div className="h-full overflow-y-auto"><LineageDashboard /></div>}
      {tab === "algebra" && <div className="h-full overflow-y-auto"><CognitiveAlgebraTab /></div>}
      {tab === "memory" && <div className="h-full"><MemoryView /></div>}
      {tab === "learning" && <div><KnowledgeAcquisitionDashboard /></div>}
      {tab === "learning" && <div className="px-4 sm:px-6 pb-6"><KnowledgeOverviewPanel /></div>}
      {tab === "learning" && <div className="px-4 sm:px-6 pb-6"><ReflectionRegistryPanel /></div>}
      {tab === "evolution" && <div className="px-4 sm:px-6 pb-6"><SourceEvolutionPanel /></div>}
      {tab === "evolution" && <div className="px-4 sm:px-6 pb-6"><EvolutionContinuumPanel /></div>}
      {tab === "evolution" && <div className="px-4 sm:px-6 pb-6"><LongitudinalEvolutionPanel /></div>}
      {tab === "cognitive-obs" && <div className="px-4 sm:px-6 pb-6"><ReuseAdaptationPanel /></div>}
      {tab === "cognitive-obs" && <div className="px-4 sm:px-6 pb-6"><BehaviorChangePanel /></div>}
      {tab === "cognitive-obs" && <div className="px-4 sm:px-6 pb-6"><CognitiveAdaptationPanel /></div>}
      {tab === "transparency" && <div className="h-full"><TransparencyDashboard /></div>}
      {tab === "cogstate" && <div className="h-full"><CognitiveStateDashboard /></div>}
      {tab === "network3d" && <div className="h-full w-full"><NeuralNetwork3D /></div>}
      {tab === "graphics" && <div className="h-full w-full"><GraphicsDashboard /></div>}
      {tab === "validation" && <div className="h-full"><ValidationDashboard /></div>}
      {tab === "web" && <div className="h-full"><WebScanner /></div>}
      {tab === "files" && <div className="h-full"><FileUploader /></div>}
      {tab === "demo" && <div className="h-full"><DemoGuide /></div>}
      {tab === "sysmonitor" && <div className="h-full"><SystemMonitor /></div>}
      {tab === "howto" && <div className="h-full"><HowTo /></div>}
      {tab === "dcf" && <div className="h-full overflow-y-auto"><DCFPage /></div>}
      {tab === "aeml" && <div className="h-full overflow-y-auto"><EvolutionCenter aeonName={aeonName} /></div>}
      {tab === "thinking" && <div className="h-full overflow-y-auto"><ThinkingDashboard /></div>}
      {tab === "telling" && <div className="h-full overflow-y-auto"><TellingDashboard /></div>}
      {tab === "lab" && <div className="h-full overflow-y-auto"><EvolutionLensDashboard /></div>}
      {tab === "selfmemory" && <div className="h-full overflow-y-auto"><SelfMemoryExplorer /></div>}
      {tab === "identity" && <div className="h-full overflow-y-auto"><IdentityDashboard /></div>}
      {tab === "bootstrap" && <div className="h-full overflow-y-auto"><BootstrapDashboard /></div>}
      {tab === "sources" && <div className="h-full overflow-y-auto"><SourceEvolutionDashboard /></div>}
      {tab === "quality" && <div className="h-full overflow-y-auto"><QualityDashboard /></div>}
      {tab === "integrity" && <div className="h-full overflow-y-auto"><IntegrityDashboard /></div>}
      {tab === "linguistic" && <div className="h-full overflow-y-auto"><LinguisticDashboard /></div>}
    </Suspense>
    </PanelErrorBoundary>
  );
}
