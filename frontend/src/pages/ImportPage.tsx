import {
  Alert,
  Badge,
  Button,
  Card,
  FileInput,
  Group,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { components } from "../api/schema";
import { extractErrorMessage } from "../auth/useAuth";

type ItemImportReport = components["schemas"]["ItemImportReportOut"];

export function ImportPage() {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<ItemImportReport | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);

  const uploadMutation = useMutation({
    mutationFn: async (selectedFile: File) => {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await fetch("/api/items/import", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-Requested-With": "fetch",
        },
        body: formData,
      });

      const payload = (await response.json().catch(() => null)) as
        | ItemImportReport
        | { code?: string; message?: string }
        | null;

      if (!response.ok || !payload || !("results" in payload)) {
        throw new Error(extractErrorMessage(payload, "Failed to import CSV file"));
      }
      return payload;
    },
    onSuccess: (data) => {
      setFileError(null);
      setReport(data);
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["items-picker"] });
      notifications.show({
        color: data.error_count === 0 ? "green" : "yellow",
        title: "Import complete",
        message: `${data.imported_count} imported, ${data.error_count} failed out of ${data.total_rows} rows.`,
      });
    },
    onError: (err: Error) => {
      setReport(null);
      setFileError(err.message);
      notifications.show({
        color: "red",
        title: "Import failed",
        message: err.message,
      });
    },
  });

  return (
    <Stack gap="md" maw={900}>
      <div>
        <Title order={2}>Import catalogue CSV</Title>
        <Text size="sm" c="dimmed">
          Upload a UTF-8 CSV with columns <code>code</code>, <code>title</code>, and{" "}
          <code>category</code> (max 1 MB / 5,000 rows). Valid rows import even if other rows fail.
        </Text>
      </div>

      <Card withBorder radius="md" p="md">
        <Stack gap="sm">
          <Group align="flex-end" wrap="wrap">
            <FileInput
              label="CSV file"
              placeholder="Choose items .csv file"
              accept=".csv,text/csv"
              clearable
              value={file}
              onChange={(selected) => {
                setFile(selected);
                setFileError(null);
              }}
              w={340}
            />
            <Button
              disabled={!file}
              loading={uploadMutation.isPending}
              onClick={() => {
                if (file) {
                  uploadMutation.mutate(file);
                }
              }}
            >
              Upload and import
            </Button>
          </Group>

          {fileError && (
            <Alert color="red" title="Could not import file">
              {fileError}
            </Alert>
          )}
        </Stack>
      </Card>

      {report && (
        <Card withBorder radius="md" p="md">
          <Group justify="space-between" mb="sm">
            <Title order={4}>Per-row import report</Title>
            <Group gap="xs">
              <Badge color="green" variant="light">
                {report.imported_count} imported
              </Badge>
              <Badge color={report.error_count > 0 ? "red" : "gray"} variant="light">
                {report.error_count} failed
              </Badge>
            </Group>
          </Group>

          <Table.ScrollContainer minWidth={560}>
            <Table striped highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th w={80}>Line</Table.Th>
                  <Table.Th w={160}>Code</Table.Th>
                  <Table.Th w={120}>Result</Table.Th>
                  <Table.Th>Details</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {report.results.map((row) => (
                  <Table.Tr key={`${row.line}-${row.code}`}>
                    <Table.Td>{row.line}</Table.Td>
                    <Table.Td>{row.code || "—"}</Table.Td>
                    <Table.Td>
                      <Badge color={row.ok ? "green" : "red"} variant="light">
                        {row.ok ? "Imported" : "Failed"}
                      </Badge>
                    </Table.Td>
                    <Table.Td>
                      {row.ok ? (
                        <Text size="sm" c="dimmed">
                          Added to catalogue
                        </Text>
                      ) : (
                        <Text size="sm" c="red">
                          {row.errors.join("; ")}
                        </Text>
                      )}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}
    </Stack>
  );
}
