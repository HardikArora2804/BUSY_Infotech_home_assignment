import createClient from "openapi-fetch";
import type { paths } from "./schema";

export const apiClient = createClient<paths>({
  baseUrl: "",
  credentials: "same-origin",
});

apiClient.use({
  onRequest({ request }) {
    request.headers.set("X-Requested-With", "fetch");
    return request;
  },
});
