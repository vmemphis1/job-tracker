import type { ScanFilters } from "./types";

export interface ScanSearchFields {
  roles: string;
  location: string;
  experience: ScanFilters["experience"];
  minPay: string;
  currency: NonNullable<ScanFilters["currency"]> | "";
  includeUnknownPay: boolean;
  relatedTitles: boolean;
  unknownExperience: boolean;
}

export const DEFAULT_SCAN_SEARCH: ScanSearchFields = {
  roles: "",
  location: "",
  experience: "any",
  minPay: "",
  currency: "",
  includeUnknownPay: true,
  relatedTitles: false,
  unknownExperience: false,
};

export const EXPERIENCE_LABELS: Record<ScanFilters["experience"], string> = {
  any: "Any experience",
  graduate: "Graduate",
  entry_level: "Graduate or entry-level",
  experienced: "Experienced",
};

export function scanSearchFields(filters: ScanFilters | undefined): ScanSearchFields {
  if (!filters) return DEFAULT_SCAN_SEARCH;
  return {
    roles: [...filters.roles, ""].join("\n"),
    location: [...filters.location.split(";").map((s) => s.trim()).filter(Boolean), ""].join("\n"),
    experience: filters.experience,
    minPay: filters.min_annual_pay?.toString() ?? "",
    currency: filters.currency ?? "",
    includeUnknownPay: filters.include_unknown_pay,
    relatedTitles: filters.include_related_titles ?? false,
    unknownExperience: filters.include_unknown_experience ?? false,
  };
}

export function makeScanFilters(fields: ScanSearchFields): ScanFilters {
  const roles = [...new Set(fields.roles.split("\n").map((role) => role.trim()).filter(Boolean))];
  const location = fields.location.split("\n").map((part) => part.trim()).filter(Boolean).join("; ");
  if (location.length > 160) throw new Error("Locations must total 160 characters or fewer.");
  const minPay = fields.minPay ? Number(fields.minPay) : null;
  if (roles.length > 20 || roles.some((role) => role.length > 100)) {
    throw new Error("Enter up to 20 roles with 100 characters or fewer per role.");
  }
  if (minPay !== null && (!Number.isInteger(minPay) || minPay < 1 || minPay > 100_000_000)) {
    throw new Error("Enter a whole annual pay amount between 1 and 100,000,000.");
  }
  if (minPay !== null && !fields.currency) throw new Error("Choose a currency for the minimum annual pay.");
  return {
    roles,
    location,
    include_related_titles: fields.relatedTitles,
    include_unknown_experience: fields.unknownExperience,
    experience: fields.experience,
    min_annual_pay: minPay,
    currency: minPay !== null && fields.currency ? fields.currency : null,
    include_unknown_pay: minPay === null || fields.includeUnknownPay,
  };
}
