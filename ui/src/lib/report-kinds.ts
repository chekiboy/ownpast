import { useTranslation } from "@/i18n";

type KindInfo = {
  label: string;
  description: string;
  stripe: string;
};

const KINDS = {
  review: "bg-stripe-red",
  development: "bg-stripe-orange",
  investigation: "bg-stripe-yellow",
  "memory-curation": "bg-stripe-teal",
  "session-report": "bg-stripe-blue",
  journal: "bg-stripe-violet",
  decisions: "bg-stripe-orange",
} as const;
type Kind = keyof typeof KINDS;
const isKind = (kind: string): kind is Kind => Object.hasOwn(KINDS, kind);

/** A report kind's colour, and its name and description in the chosen language; a kind we do not know shows as it is. */
export function useKindInfo(): (kind: string) => KindInfo {
  const { t } = useTranslation();
  return (kind) =>
    isKind(kind)
      ? {
          label: t(`reports.kinds.${kind}.label`),
          description: t(`reports.kinds.${kind}.description`),
          stripe: KINDS[kind],
        }
      : { label: kind, description: "", stripe: "bg-muted-foreground" };
}

export const KIND_ORDER = Object.keys(KINDS);
