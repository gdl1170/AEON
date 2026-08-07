import dynamic from "next/dynamic";

const NetworkGraphPage = dynamic(() => import("../../pages/dcf/network"), { ssr: false });

export default function NetworkGraph() {
  return <NetworkGraphPage />;
}
