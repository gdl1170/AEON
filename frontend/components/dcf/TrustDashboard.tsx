import dynamic from "next/dynamic";

const TrustDashboardPage = dynamic(() => import("../../pages/dcf/trust"), { ssr: false });

export default function TrustDashboard() {
  return <TrustDashboardPage />;
}
