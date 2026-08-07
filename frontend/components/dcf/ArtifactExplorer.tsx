import dynamic from "next/dynamic";

const ArtifactExplorerPage = dynamic(() => import("../../pages/dcf/artifacts"), { ssr: false });

export default function ArtifactExplorer() {
  return <ArtifactExplorerPage />;
}
