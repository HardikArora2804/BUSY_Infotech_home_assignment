import { Card, Text, Title } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { RequireAuth, RequireRole } from "./auth/RequireAuth";
import { AppLayout } from "./components/AppLayout";
import { CataloguePage } from "./pages/CataloguePage";
import { HomePage } from "./pages/HomePage";
import { ImportPage } from "./pages/ImportPage";
import { ItemDetailPage } from "./pages/ItemDetailPage";
import { LoanDetailPage } from "./pages/LoanDetailPage";
import { LoansPage } from "./pages/LoansPage";
import { LoginPage } from "./pages/LoginPage";

const queryClient = new QueryClient();

function ComingSoon({ title }: { title: string }) {
  return (
    <Card withBorder radius="md" p="lg" maw={480}>
      <Title order={4} mb="xs">
        {title}
      </Title>
      <Text size="sm" c="dimmed">
        Scheduled for Day 3.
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
              <Route path="/items" element={<CataloguePage />} />
              <Route path="/items/:itemId" element={<ItemDetailPage />} />
              <Route path="/loans" element={<LoansPage />} />
              <Route path="/loans/:loanId" element={<LoanDetailPage />} />
              <Route element={<RequireRole role="librarian" />}>
                <Route path="/custodian-items" element={<CataloguePage myCustodianOnly />} />
                <Route path="/alerts" element={<ComingSoon title="Overdue alerts" />} />
                <Route path="/import" element={<ImportPage />} />
              </Route>
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
