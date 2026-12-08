import { Card, Text, Title } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { RequireAuth, RequireRole } from "./auth/RequireAuth";
import { AppLayout } from "./components/AppLayout";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";

const queryClient = new QueryClient();

function ComingSoon({ title }: { title: string }) {
  return (
    <Card withBorder radius="md" p="lg" maw={480}>
      <Title order={4} mb="xs">
        {title}
      </Title>
      <Text size="sm" c="dimmed">
        Scheduled for Day 2 / Day 3.
      </Text>
    </Card>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<RequireAuth />}>
            <Route element={<AppLayout />}>
              <Route path="/" element={<HomePage />} />
              <Route path="/items" element={<ComingSoon title="Catalogue" />} />
              <Route path="/loans" element={<ComingSoon title="Loans" />} />
              <Route element={<RequireRole role="librarian" />}>
                <Route path="/custodian-items" element={<ComingSoon title="My custodian items" />} />
                <Route path="/alerts" element={<ComingSoon title="Overdue alerts" />} />
                <Route path="/import" element={<ComingSoon title="Import CSV" />} />
              </Route>
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
