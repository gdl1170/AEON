import dynamic from "next/dynamic";

const ConfigPanelPage = dynamic(() => import("../../pages/dcf/config"), { ssr: false });

export default function ConfigPanel() {
  return <ConfigPanelPage />;
}
