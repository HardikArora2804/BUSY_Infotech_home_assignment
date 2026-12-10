import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Center,
  Group,
  Loader,
  Pagination,
  Select,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import type { components } from "../api/schema";
import { extractErrorMessage, useMe } from "../auth/useAuth";
import {
  CustodiansModal,
  DirectLoanModal,
  ItemFormModal,
  notifyApiError,
} from "../components/ItemModals";
import { AvailabilityBadge, type AvailabilityStatus } from "../components/StatusBadges";

type ItemSummary = components["schemas"]["ItemSummaryOut"];

export function CataloguePage({ myCustodianOnly = false }: { myCustodianOnly?: boolean }) {
  const { data: user } = useMe();
  const isLibrarian = user?.role === "librarian";
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [q, setQ] = useState("");
  const [debouncedQ] = useDebouncedValue(q, 300);
  const [category, setCategory] = useState("");
  const [availability, setAvailability] = useState<string | null>(null);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  const [formOpen, setFormOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ItemSummary | null>(null);
  const [custodiansItem, setCustodiansItem] = useState<ItemSummary | null>(null);
  const [loanItem, setLoanItem] = useState<ItemSummary | null>(null);

  const itemsQuery = useQuery({
    queryKey: [
      myCustodianOnly ? "custodian-items" : "items",
      debouncedQ,
      category,
      availability,
      includeArchived,
      page,
    ],
    queryFn: async () => {
      if (myCustodianOnly) {
        const { data, error } = await apiClient.GET("/api/me/custodian-items", {
          params: {
            query: {
              include_archived: includeArchived,
              page,
              page_size: pageSize,
            },
          },
        });
        if (error || !data) {
          throw new Error(extractErrorMessage(error, "Failed to load custodian items"));
        }
        return data;
      }

      const { data, error } = await apiClient.GET("/api/items", {
        params: {
          query: {
            q: debouncedQ.trim() || undefined,
            category: category.trim() || undefined,
            availability: (availability as AvailabilityStatus | null) ?? undefined,
            include_archived: isLibrarian ? includeArchived : false,
            page,
            page_size: pageSize,
          },
        },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to load items"));
      }
      return data;
    },
  });

  const requestMutation = useMutation({
    mutationFn: async (itemId: number) => {
      const { data, error } = await apiClient.POST("/api/loans", {
        body: { item_id: itemId },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Could not request item"));
      }
      return data;
    },
    onSuccess: (loan) => {
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["item", loan.item.id] });
      notifications.show({
        color: "green",
        title: "Loan requested",
        message: `Requested ${loan.item.code} (Loan #${loan.id}).`,
      });
      navigate(`/loans/${loan.id}`);
    },
    onError: (err) => notifyApiError(err, "Could not request item"),
  });

  const itemActionMutation = useMutation({
    mutationFn: async ({
      itemId,
      action,
    }: {
      itemId: number;
      action: "archive" | "restore" | "found";
    }) => {
      const path =
        action === "archive"
          ? "/api/items/{item_id}/archive"
          : action === "restore"
            ? "/api/items/{item_id}/restore"
            : "/api/items/{item_id}/found";
      const { data, error } = await apiClient.POST(path, {
        params: { path: { item_id: itemId } },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, `Failed to ${action} item`));
      }
      return data;
    },
    onSuccess: (updated, vars) => {
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["custodian-items"] });
      queryClient.invalidateQueries({ queryKey: ["item", updated.id] });
      notifications.show({
        color: "green",
        title: "Item updated",
        message: `${updated.code}: ${vars.action} completed.`,
      });
    },
    onError: (err) => notifyApiError(err, "Item action failed"),
  });

  const data = itemsQuery.data;
  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <Stack gap="md">
      <Group justify="space-between">
        <div>
          <Title order={3}>{myCustodianOnly ? "My custodian items" : "Catalogue"}</Title>
          <Text size="sm" c="dimmed">
            {myCustodianOnly
              ? "Equipment items assigned to you for condition and location tracking."
              : "Browse equipment availability and manage loans."}
          </Text>
        </div>
        {isLibrarian && !myCustodianOnly && (
          <Button
            onClick={() => {
              setEditingItem(null);
              setFormOpen(true);
            }}
          >
            Add item
          </Button>
        )}
      </Group>

      {!myCustodianOnly && (
        <Card withBorder radius="md" p="sm">
          <Group align="end" wrap="wrap">
            <TextInput
              label="Search"
              placeholder="Title or code"
              value={q}
              onChange={(e) => {
                setQ(e.currentTarget.value);
                setPage(1);
              }}
              w={220}
            />
            <TextInput
              label="Category"
              placeholder="e.g. Cameras"
              value={category}
              onChange={(e) => {
                setCategory(e.currentTarget.value);
                setPage(1);
              }}
              w={180}
            />
            <Select
              label="Availability"
              placeholder="All"
              clearable
              value={availability}
              onChange={(val) => {
                setAvailability(val);
                setPage(1);
              }}
              data={[
                { value: "available", label: "Available" },
                { value: "requested", label: "Requested" },
                { value: "out", label: "Out" },
                { value: "overdue", label: "Overdue" },
                { value: "missing", label: "Missing" },
              ]}
              w={160}
            />
            {isLibrarian && (
              <Switch
                label="Show archived"
                checked={includeArchived}
                onChange={(e) => {
                  setIncludeArchived(e.currentTarget.checked);
                  setPage(1);
                }}
                mb={6}
              />
            )}
          </Group>
        </Card>
      )}

      {myCustodianOnly && isLibrarian && (
        <Switch
          label="Show archived"
          checked={includeArchived}
          onChange={(e) => {
            setIncludeArchived(e.currentTarget.checked);
            setPage(1);
          }}
        />
      )}

      <Card withBorder radius="md" p={0}>
        {itemsQuery.isPending ? (
          <Center py="xl">
            <Loader />
          </Center>
        ) : itemsQuery.isError ? (
          <Alert color="red" m="md" title="Could not load items">
            {(itemsQuery.error as Error).message}
          </Alert>
        ) : !data || data.rows.length === 0 ? (
          <Center py="xl">
            <Text size="sm" c="dimmed">
              No items match the current view.
            </Text>
          </Center>
        ) : (
          <Table.ScrollContainer minWidth={720}>
            <Table striped highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Code</Table.Th>
                  <Table.Th>Title</Table.Th>
                  <Table.Th>Category</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Custodians</Table.Th>
                  <Table.Th>Actions</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.rows.map((item) => {
                  const isArchived = item.archived_at !== null;
                  const isMissing = item.missing_since !== null;
                  const isAvailable = item.availability === "available" && !isArchived;

                  return (
                    <Table.Tr key={item.id}>
                      <Table.Td>
                        <Anchor component={Link} to={`/items/${item.id}`} fw={600}>
                          {item.code}
                        </Anchor>
                      </Table.Td>
                      <Table.Td>
                        <Group gap="xs">
                          <Anchor component={Link} to={`/items/${item.id}`}>
                            {item.title}
                          </Anchor>
                          {isArchived && (
                            <Badge size="xs" color="gray" variant="outline">
                              Archived
                            </Badge>
                          )}
                        </Group>
                      </Table.Td>
                      <Table.Td>{item.category}</Table.Td>
                      <Table.Td>
                        <AvailabilityBadge status={item.availability} />
                      </Table.Td>
                      <Table.Td>
                        {item.custodians.length > 0
                          ? item.custodians.map((c) => c.name).join(", ")
                          : "Unassigned"}
                      </Table.Td>
                      <Table.Td>
                        <Group gap="xs">
                          {!isLibrarian && isAvailable && (
                            <Button
                              size="xs"
                              onClick={() => requestMutation.mutate(item.id)}
                              loading={requestMutation.isPending}
                            >
                              Request
                            </Button>
                          )}

                          {isLibrarian && (
                            <>
                              {isAvailable && (
                                <Button size="xs" onClick={() => setLoanItem(item)}>
                                  New loan
                                </Button>
                              )}
                              {isMissing && (
                                <Button
                                  size="xs"
                                  color="teal"
                                  onClick={() =>
                                    itemActionMutation.mutate({ itemId: item.id, action: "found" })
                                  }
                                >
                                  Mark found
                                </Button>
                              )}
                              <Button
                                size="xs"
                                variant="default"
                                onClick={() => {
                                  setEditingItem(item);
                                  setFormOpen(true);
                                }}
                              >
                                Edit
                              </Button>
                              <Button
                                size="xs"
                                variant="light"
                                onClick={() => setCustodiansItem(item)}
                              >
                                Custodians
                              </Button>
                              {isArchived ? (
                                <Button
                                  size="xs"
                                  variant="subtle"
                                  onClick={() =>
                                    itemActionMutation.mutate({
                                      itemId: item.id,
                                      action: "restore",
                                    })
                                  }
                                >
                                  Restore
                                </Button>
                              ) : (
                                <Button
                                  size="xs"
                                  variant="subtle"
                                  color="gray"
                                  onClick={() =>
                                    itemActionMutation.mutate({
                                      itemId: item.id,
                                      action: "archive",
                                    })
                                  }
                                >
                                  Archive
                                </Button>
                              )}
                            </>
                          )}
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Card>

      {data && data.total > 0 && (
        <Group justify="space-between">
          <Text size="sm" c="dimmed">
            Showing {(data.page - 1) * data.page_size + 1}–
            {Math.min(data.page * data.page_size, data.total)} of {data.total}
          </Text>
          <Pagination value={page} onChange={setPage} total={totalPages} />
        </Group>
      )}

      <ItemFormModal
        opened={formOpen}
        onClose={() => setFormOpen(false)}
        item={editingItem}
      />
      <CustodiansModal
        opened={custodiansItem !== null}
        onClose={() => setCustodiansItem(null)}
        item={custodiansItem}
      />
      <DirectLoanModal
        opened={loanItem !== null}
        onClose={() => setLoanItem(null)}
        item={loanItem}
        onCreated={(loanId) => navigate(`/loans/${loanId}`)}
      />
    </Stack>
  );
}
