import {
  Anchor,
  Badge,
  Button,
  Card,
  Center,
  Checkbox,
  Group,
  Loader,
  Modal,
  Pagination,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Textarea,
  Title,
  UnstyledButton,
} from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import type { components } from "../api/schema";
import { extractErrorMessage, useMe } from "../auth/useAuth";
import {
  formatDateTime,
  LoanStatusBadge,
  type EffectiveLoanStatus,
} from "../components/StatusBadges";

type LoanSortField = components["schemas"]["LoanSortField"];
type SortDir = components["schemas"]["SortDir"];
type BulkReturnReport = components["schemas"]["BulkReturnReportOut"];

const VALID_SORTS: readonly LoanSortField[] = ["requested_at", "due_date", "status"];
const VALID_STATUSES: readonly EffectiveLoanStatus[] = [
  "requested",
  "issued",
  "overdue",
  "returned",
  "lost",
  "cancelled",
];

function parsePositiveInt(raw: string | null): number | null {
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

export function LoansPage() {
  const { data: user } = useMe();
  const isLibrarian = user?.role === "librarian";
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const urlQ = searchParams.get("q") ?? "";
  const rawStatus = searchParams.get("status");
  const statusFilter: EffectiveLoanStatus | null = VALID_STATUSES.includes(
    rawStatus as EffectiveLoanStatus,
  )
    ? (rawStatus as EffectiveLoanStatus)
    : null;
  const itemIdFilter = parsePositiveInt(searchParams.get("item_id"));
  const borrowerIdFilter = isLibrarian ? parsePositiveInt(searchParams.get("borrower_id")) : null;

  const rawSort = searchParams.get("sort");
  const sortField: LoanSortField = VALID_SORTS.includes(rawSort as LoanSortField)
    ? (rawSort as LoanSortField)
    : "requested_at";
  const sortDir: SortDir = searchParams.get("dir") === "asc" ? "asc" : "desc";
  const page = parsePositiveInt(searchParams.get("page")) ?? 1;
  const pageSize = 25;

  const [searchInput, setSearchInput] = useState(urlQ);
  const [debouncedSearch] = useDebouncedValue(searchInput, 300);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [bulkModalOpen, setBulkModalOpen] = useState(false);
  const [bulkNote, setBulkNote] = useState("");
  const [bulkReport, setBulkReport] = useState<BulkReturnReport | null>(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    setSearchInput(urlQ);
  }, [urlQ]);

  const updateParams = (updates: Record<string, string | null>, resetPage = true) => {
    const next = new URLSearchParams(searchParams);
    for (const [key, val] of Object.entries(updates)) {
      if (val === null || val === "") {
        next.delete(key);
      } else {
        next.set(key, val);
      }
    }
    if (resetPage) {
      next.delete("page");
    }
    setSearchParams(next, { replace: true });
  };

  useEffect(() => {
    const trimmed = debouncedSearch.trim();
    if (trimmed !== urlQ) {
      updateParams({ q: trimmed || null }, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSearch]);

  const loansQuery = useQuery({
    queryKey: [
      "loans",
      urlQ,
      statusFilter,
      itemIdFilter,
      borrowerIdFilter,
      sortField,
      sortDir,
      page,
    ],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/loans", {
        params: {
          query: {
            q: urlQ || undefined,
            status: statusFilter ?? undefined,
            item_id: itemIdFilter ?? undefined,
            borrower_id: borrowerIdFilter ?? undefined,
            sort: sortField,
            dir: sortDir,
            page,
            page_size: pageSize,
          },
        },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to load loans"));
      }
      return data;
    },
  });

  const itemsPickerQuery = useQuery({
    queryKey: ["items-picker", isLibrarian],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/items", {
        params: {
          query: {
            include_archived: isLibrarian,
            page: 1,
            page_size: 100,
          },
        },
      });
      if (error || !data) {
        throw new Error("Failed to load items");
      }
      return data.rows;
    },
  });

  const usersPickerQuery = useQuery({
    queryKey: ["users", "all"],
    enabled: isLibrarian,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/users");
      if (error || !data) {
        throw new Error("Failed to load users");
      }
      return data;
    },
  });

  const rows = loansQuery.data?.rows ?? [];
  const total = loansQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const startRow = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const endRow = Math.min(total, page * pageSize);

  const selectableRowIds = rows.map((r) => r.id);
  const allVisibleSelected =
    selectableRowIds.length > 0 && selectableRowIds.every((id) => selectedIds.includes(id));

  const toggleAllVisible = () => {
    if (allVisibleSelected) {
      setSelectedIds((prev) => prev.filter((id) => !selectableRowIds.includes(id)));
    } else {
      setSelectedIds((prev) => Array.from(new Set([...prev, ...selectableRowIds])));
    }
  };

  const toggleRow = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleSort = (field: LoanSortField) => {
    if (sortField === field) {
      updateParams({ dir: sortDir === "asc" ? "desc" : "asc" }, true);
    } else {
      updateParams({ sort: field, dir: field === "due_date" ? "asc" : "desc" }, true);
    }
  };

  const sortIndicator = (field: LoanSortField) => {
    if (sortField !== field) return "";
    return sortDir === "asc" ? " ↑" : " ↓";
  };

  const hasFilters = Boolean(
    urlQ || statusFilter || itemIdFilter || borrowerIdFilter || sortField !== "requested_at",
  );

  const bulkReturnMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/loans/bulk-return", {
        body: {
          loan_ids: selectedIds,
          note: bulkNote.trim() || null,
        },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Bulk return failed"));
      }
      return data;
    },
    onSuccess: (report) => {
      setBulkReport(report);
      setBulkModalOpen(false);
      setBulkNote("");
      setSelectedIds([]);
      queryClient.invalidateQueries({ queryKey: ["loans"] });
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
      queryClient.invalidateQueries({ queryKey: ["alerts-count"] });
      notifications.show({
        color: report.failed_count === 0 ? "green" : "yellow",
        title: "Bulk return processed",
        message: `${report.succeeded_count} returned, ${report.failed_count} failed.`,
      });
    },
    onError: (err: Error) => {
      notifications.show({ color: "red", title: "Bulk return failed", message: err.message });
    },
  });

  const handleExportCsv = async () => {
    setExporting(true);
    try {
      const resp = await fetch("/api/loans/export.csv", { credentials: "same-origin" });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => null);
        throw new Error(extractErrorMessage(errBody, "Failed to export loans CSV"));
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "loans-out.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      notifications.show({
        color: "red",
        title: "Export failed",
        message: err instanceof Error ? err.message : "Failed to export loans CSV",
      });
    } finally {
      setExporting(false);
    }
  };

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end" wrap="wrap">
        <div>
          <Title order={2}>{isLibrarian ? "All loans" : "My loans"}</Title>
          <Text size="sm" c="dimmed">
            Server-side search, status filtering, sorting, and pagination.
          </Text>
        </div>
        <Group gap="xs">
          {hasFilters && (
            <Button
              variant="subtle"
              size="xs"
              onClick={() => {
                setSearchInput("");
                setSearchParams(new URLSearchParams(), { replace: true });
              }}
            >
              Clear filters
            </Button>
          )}
          {isLibrarian && (
            <Button
              variant="default"
              size="sm"
              loading={exporting}
              onClick={handleExportCsv}
            >
              Export currently out CSV
            </Button>
          )}
        </Group>
      </Group>

      <Card withBorder radius="md" p="md">
        <Group align="flex-end" wrap="wrap" gap="sm">
          <TextInput
            label="Search"
            placeholder={isLibrarian ? "Item, code, borrower or email" : "Item title or code"}
            value={searchInput}
            onChange={(e) => setSearchInput(e.currentTarget.value)}
            w={240}
          />
          <Select
            label="Status"
            placeholder="All statuses"
            clearable
            value={statusFilter}
            onChange={(val) => updateParams({ status: val })}
            data={[
              { value: "requested", label: "Requested" },
              { value: "issued", label: "Issued (inc. overdue)" },
              { value: "overdue", label: "Overdue only" },
              { value: "returned", label: "Returned" },
              { value: "lost", label: "Lost" },
              { value: "cancelled", label: "Cancelled" },
            ]}
            w={190}
          />
          <Select
            label="Item"
            placeholder="All items"
            clearable
            searchable
            value={itemIdFilter ? String(itemIdFilter) : null}
            onChange={(val) => updateParams({ item_id: val })}
            data={(itemsPickerQuery.data ?? []).map((it) => ({
              value: String(it.id),
              label: `${it.code} — ${it.title}`,
            }))}
            w={230}
          />
          {isLibrarian && (
            <Select
              label="Borrower"
              placeholder="All borrowers"
              clearable
              searchable
              value={borrowerIdFilter ? String(borrowerIdFilter) : null}
              onChange={(val) => updateParams({ borrower_id: val })}
              data={(usersPickerQuery.data ?? []).map((u) => ({
                value: String(u.id),
                label: `${u.name} (${u.role})`,
              }))}
              w={230}
            />
          )}
        </Group>
      </Card>

      <Card withBorder radius="md" p="md">
        <Group justify="space-between" mb="sm">
          <Text size="sm" c="dimmed">
            {total === 0
              ? "Showing 0 of 0"
              : `Showing ${startRow}–${endRow} of ${total}`}
          </Text>
          {isLibrarian && selectedIds.length > 0 && (
            <Group gap="xs">
              <Text size="sm" fw={500}>
                {selectedIds.length} selected
              </Text>
              <Button
                size="xs"
                onClick={() => {
                  setBulkReport(null);
                  setBulkModalOpen(true);
                }}
              >
                Bulk return selected
              </Button>
              <Button variant="subtle" size="xs" onClick={() => setSelectedIds([])}>
                Clear selection
              </Button>
            </Group>
          )}
        </Group>

        {loansQuery.isLoading ? (
          <Center py="xl">
            <Loader size="sm" />
          </Center>
        ) : loansQuery.isError ? (
          <Text c="red" size="sm">
            {(loansQuery.error as Error).message}
          </Text>
        ) : rows.length === 0 ? (
          <Text c="dimmed" size="sm" py="md">
            No loans match the current filters.
          </Text>
        ) : (
          <Table.ScrollContainer minWidth={720}>
            <Table striped highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  {isLibrarian && (
                    <Table.Th w={36}>
                      <Checkbox
                        aria-label="Select all visible loans"
                        checked={allVisibleSelected}
                        onChange={toggleAllVisible}
                      />
                    </Table.Th>
                  )}
                  <Table.Th>Loan</Table.Th>
                  <Table.Th>Item</Table.Th>
                  {isLibrarian && <Table.Th>Borrower</Table.Th>}
                  <Table.Th>
                    <UnstyledButton fw={700} fz="sm" onClick={() => handleSort("status")}>
                      Status{sortIndicator("status")}
                    </UnstyledButton>
                  </Table.Th>
                  <Table.Th>
                    <UnstyledButton fw={700} fz="sm" onClick={() => handleSort("requested_at")}>
                      Requested{sortIndicator("requested_at")}
                    </UnstyledButton>
                  </Table.Th>
                  <Table.Th>
                    <UnstyledButton fw={700} fz="sm" onClick={() => handleSort("due_date")}>
                      Due date{sortIndicator("due_date")}
                    </UnstyledButton>
                  </Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {rows.map((row) => (
                  <Table.Tr key={row.id}>
                    {isLibrarian && (
                      <Table.Td>
                        <Checkbox
                          aria-label={`Select loan ${row.id}`}
                          checked={selectedIds.includes(row.id)}
                          onChange={() => toggleRow(row.id)}
                        />
                      </Table.Td>
                    )}
                    <Table.Td>
                      <Anchor component={Link} to={`/loans/${row.id}`} fw={500}>
                        #{row.id}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>
                      <Anchor component={Link} to={`/items/${row.item.id}`}>
                        {row.item.code} — {row.item.title}
                      </Anchor>
                    </Table.Td>
                    {isLibrarian && (
                      <Table.Td>
                        {row.borrower.name}
                        <Text size="xs" c="dimmed">
                          {row.borrower.email}
                        </Text>
                      </Table.Td>
                    )}
                    <Table.Td>
                      <LoanStatusBadge status={row.effective_status} />
                    </Table.Td>
                    <Table.Td>{formatDateTime(row.requested_at)}</Table.Td>
                    <Table.Td>{row.due_date ?? "—"}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}

        {totalPages > 1 && (
          <Group justify="flex-end" mt="md">
            <Pagination
              total={totalPages}
              value={page}
              onChange={(nextPage) => updateParams({ page: String(nextPage) }, false)}
            />
          </Group>
        )}
      </Card>

      {bulkReport && (
        <Card withBorder radius="md" p="md">
          <Group justify="space-between" mb="sm">
            <Group gap="xs">
              <Title order={4}>Bulk return results</Title>
              <Badge color="green" variant="light">
                {bulkReport.succeeded_count} returned
              </Badge>
              <Badge color={bulkReport.failed_count > 0 ? "red" : "gray"} variant="light">
                {bulkReport.failed_count} failed
              </Badge>
            </Group>
            <Button variant="subtle" size="xs" onClick={() => setBulkReport(null)}>
              Dismiss report
            </Button>
          </Group>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th w={110}>Loan ID</Table.Th>
                <Table.Th w={110}>Result</Table.Th>
                <Table.Th>Message</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {bulkReport.results.map((res) => (
                <Table.Tr key={res.loan_id}>
                  <Table.Td>
                    <Anchor component={Link} to={`/loans/${res.loan_id}`}>
                      #{res.loan_id}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>
                    <Badge color={res.ok ? "green" : "red"} variant="light">
                      {res.ok ? "Returned" : "Rejected"}
                    </Badge>
                  </Table.Td>
                  <Table.Td>{res.message}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Card>
      )}

      <Modal
        opened={bulkModalOpen}
        onClose={() => setBulkModalOpen(false)}
        title={`Bulk return ${selectedIds.length} loan(s)`}
      >
        <Stack gap="sm">
          <Text size="sm" c="dimmed">
            Each loan is processed independently so any already-returned or non-issued loan will be
            reported without rolling back the valid returns.
          </Text>
          <Textarea
            label="Optional return note"
            placeholder="Recorded on each returned loan timeline"
            value={bulkNote}
            onChange={(e) => setBulkNote(e.currentTarget.value)}
          />
          <Group justify="flex-end">
            <Button variant="subtle" onClick={() => setBulkModalOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={bulkReturnMutation.isPending}
              onClick={() => bulkReturnMutation.mutate()}
            >
              Confirm bulk return
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}
