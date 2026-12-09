import { Badge } from "@mantine/core";
import type { components } from "../api/schema";

export type AvailabilityStatus = components["schemas"]["AvailabilityStatus"];
export type EffectiveLoanStatus = components["schemas"]["EffectiveLoanStatus"];

const AVAILABILITY_META: Record<AvailabilityStatus, { label: string; color: string }> = {
  available: { label: "Available", color: "green" },
  requested: { label: "Requested", color: "yellow" },
  out: { label: "Out", color: "blue" },
  overdue: { label: "Overdue", color: "red" },
  missing: { label: "Missing", color: "dark" },
};

const LOAN_STATUS_META: Record<EffectiveLoanStatus, { label: string; color: string }> = {
  requested: { label: "Requested", color: "yellow" },
  issued: { label: "Issued", color: "blue" },
  overdue: { label: "Overdue", color: "red" },
  returned: { label: "Returned", color: "green" },
  lost: { label: "Lost", color: "dark" },
  cancelled: { label: "Cancelled", color: "gray" },
};

export function AvailabilityBadge({ status }: { status: AvailabilityStatus }) {
  const meta = AVAILABILITY_META[status];
  return (
    <Badge color={meta.color} variant="light">
      {meta.label}
    </Badge>
  );
}

export function LoanStatusBadge({ status }: { status: EffectiveLoanStatus }) {
  const meta = LOAN_STATUS_META[status];
  return (
    <Badge color={meta.color} variant="light">
      {meta.label}
    </Badge>
  );
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  return new Date(value).toLocaleString();
}

export function defaultDueDateInput(daysFromNow = 7): string {
  const date = new Date();
  date.setDate(date.getDate() + daysFromNow);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
