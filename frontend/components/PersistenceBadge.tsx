import { useLanguage } from "../contexts/LanguageContext";
import { usePersistenceStatus, type PersistenceStatus } from "../hooks/usePersistenceStatus";

const COLORS: Record<PersistenceStatus, string> = {
  durable: "text-green-400 border-green-400/30",
  temporary: "text-amber-300 border-amber-300/40",
  unknown: "text-gray-400 border-white/20",
};

export default function PersistenceBadge() {
  const { t } = useLanguage();
  const status = usePersistenceStatus();
  return (
    <span
      role="status"
      title={t.persistence[`${status}Hint`]}
      className={`px-2.5 py-1 rounded-full border text-2xs whitespace-nowrap ${COLORS[status]}`}
    >
      {t.persistence[status]}
    </span>
  );
}

/** Warning shown where knowledge is added, only when it will not be kept. */
export function TemporarySessionNotice() {
  const { t } = useLanguage();
  const status = usePersistenceStatus();
  if (status !== "temporary") return null;
  return (
    <p role="status" className="mb-2 rounded border border-amber-300/40 px-3 py-1.5 text-xs text-amber-300">
      {t.persistence.temporaryHint}
    </p>
  );
}
