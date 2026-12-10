import { Button, Group, Modal, MultiSelect, Select, Stack, Textarea, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { components } from "../api/schema";
import { extractErrorMessage } from "../auth/useAuth";
import { defaultDueDateInput } from "./StatusBadges";

type ItemSummary = components["schemas"]["ItemSummaryOut"];

export function notifyApiError(error: unknown, fallback: string) {
  notifications.show({
    color: "red",
    title: "Action could not be completed",
    message: extractErrorMessage(error, fallback),
  });
}

export function ItemFormModal({
  opened,
  onClose,
  item,
}: {
  opened: boolean;
  onClose: () => void;
  item: ItemSummary | null;
}) {
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("");

  useEffect(() => {
    if (opened) {
      setCode(item?.code ?? "");
      setTitle(item?.title ?? "");
      setCategory(item?.category ?? "");
    }
  }, [opened, item]);

  const mutation = useMutation({
    mutationFn: async () => {
      if (item) {
        const { data, error } = await apiClient.PATCH("/api/items/{item_id}", {
          params: { path: { item_id: item.id } },
          body: { code, title, category },
        });
        if (error || !data) {
          throw new Error(extractErrorMessage(error, "Failed to update item"));
        }
        return data;
      }
      const { data, error } = await apiClient.POST("/api/items", {
        body: { code, title, category },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to create item"));
      }
      return data;
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["custodian-items"] });
      queryClient.invalidateQueries({ queryKey: ["item", saved.id] });
      notifications.show({
        color: "green",
        title: item ? "Item updated" : "Item created",
        message: `${saved.code} — ${saved.title}`,
      });
      onClose();
    },
    onError: (err) => notifyApiError(err, "Failed to save item"),
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  return (
    <Modal opened={opened} onClose={onClose} title={item ? `Edit ${item.code}` : "Add catalogue item"}>
      <form onSubmit={handleSubmit}>
        <Stack gap="sm">
          <TextInput
            label="Identifying code"
            placeholder="CAM-01"
            value={code}
            onChange={(e) => setCode(e.currentTarget.value)}
            required
          />
          <TextInput
            label="Title"
            placeholder="Sony Alpha A7 IV"
            value={title}
            onChange={(e) => setTitle(e.currentTarget.value)}
            required
          />
          <TextInput
            label="Category"
            placeholder="Cameras"
            value={category}
            onChange={(e) => setCategory(e.currentTarget.value)}
            required
          />
          <Group justify="flex-end" mt="sm">
            <Button variant="subtle" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={mutation.isPending}>
              {item ? "Save changes" : "Create item"}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function CustodiansModal({
  opened,
  onClose,
  item,
}: {
  opened: boolean;
  onClose: () => void;
  item: ItemSummary | null;
}) {
  const queryClient = useQueryClient();
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const librariansQuery = useQuery({
    queryKey: ["users", "librarian"],
    enabled: opened,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/users", {
        params: { query: { role: "librarian" } },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to load librarians"));
      }
      return data;
    },
  });

  useEffect(() => {
    if (opened && item) {
      setSelectedIds(item.custodians.map((c) => String(c.id)));
    }
  }, [opened, item]);

  const mutation = useMutation({
    mutationFn: async () => {
      if (!item) {
        throw new Error("No item selected");
      }
      const { data, error } = await apiClient.PUT("/api/items/{item_id}/custodians", {
        params: { path: { item_id: item.id } },
        body: { librarian_ids: selectedIds.map(Number) },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to assign custodians"));
      }
      return data;
    },
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["custodian-items"] });
      queryClient.invalidateQueries({ queryKey: ["item", updated.id] });
      notifications.show({
        color: "green",
        title: "Custodians updated",
        message: `${updated.code} now has ${updated.custodians.length} custodian(s).`,
      });
      onClose();
    },
    onError: (err) => notifyApiError(err, "Failed to assign custodians"),
  });

  const options = (librariansQuery.data ?? []).map((u) => ({
    value: String(u.id),
    label: `${u.name} (${u.email})`,
  }));

  return (
    <Modal opened={opened} onClose={onClose} title={item ? `Custodians for ${item.code}` : "Custodians"}>
      <Stack gap="md">
        <MultiSelect
          label="Assigned librarians"
          placeholder="Select custodians"
          data={options}
          value={selectedIds}
          onChange={setSelectedIds}
          searchable
          clearable
        />
        <Group justify="flex-end">
          <Button variant="subtle" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => mutation.mutate()} loading={mutation.isPending}>
            Save custodians
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

export function DirectLoanModal({
  opened,
  onClose,
  item,
  onCreated,
}: {
  opened: boolean;
  onClose: () => void;
  item: ItemSummary | null;
  onCreated?: (loanId: number) => void;
}) {
  const queryClient = useQueryClient();
  const [borrowerId, setBorrowerId] = useState<string | null>(null);
  const [dueDate, setDueDate] = useState(defaultDueDateInput());
  const [note, setNote] = useState("");

  const usersQuery = useQuery({
    queryKey: ["users", "all"],
    enabled: opened,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/users");
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to load users"));
      }
      return data;
    },
  });

  useEffect(() => {
    if (opened) {
      setBorrowerId(null);
      setDueDate(defaultDueDateInput());
      setNote("");
    }
  }, [opened, item]);

  const mutation = useMutation({
    mutationFn: async () => {
      if (!item || !borrowerId) {
        throw new Error("Select a borrower and due date");
      }
      const { data, error } = await apiClient.POST("/api/loans", {
        body: {
          item_id: item.id,
          borrower_id: Number(borrowerId),
          due_date: dueDate,
          note: note.trim() || null,
        },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to issue loan"));
      }
      return data;
    },
    onSuccess: (loan) => {
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["custodian-items"] });
      queryClient.invalidateQueries({ queryKey: ["loans"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
      queryClient.invalidateQueries({ queryKey: ["alerts-count"] });
      queryClient.invalidateQueries({ queryKey: ["item", loan.item.id] });
      notifications.show({
        color: "green",
        title: "Loan issued",
        message: `Loan #${loan.id} issued to ${loan.borrower.name}.`,
      });
      onClose();
      onCreated?.(loan.id);
    },
    onError: (err) => notifyApiError(err, "Failed to create loan"),
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  const userOptions = (usersQuery.data ?? []).map((u) => ({
    value: String(u.id),
    label: `${u.name} (${u.email}) — ${u.role}`,
  }));

  return (
    <Modal opened={opened} onClose={onClose} title={item ? `New loan: ${item.code}` : "New loan"}>
      <form onSubmit={handleSubmit}>
        <Stack gap="sm">
          <Select
            label="Borrower"
            placeholder="Pick borrower"
            data={userOptions}
            value={borrowerId}
            onChange={setBorrowerId}
            searchable
            required
          />
          <TextInput
            label="Due date"
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.currentTarget.value)}
            required
          />
          <Textarea
            label="Note (optional)"
            placeholder="Condition or accessories included"
            value={note}
            onChange={(e) => setNote(e.currentTarget.value)}
          />
          <Group justify="flex-end" mt="sm">
            <Button variant="subtle" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={mutation.isPending} disabled={!borrowerId}>
              Issue directly
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
