import dynamic from "next/dynamic";

const EvolutionDashboardPage = dynamic(() => import("../../pages/dcf/evolution"), { ssr: false });

export default function EvolutionDashboard() {
  return <EvolutionDashboardPage />;
}
