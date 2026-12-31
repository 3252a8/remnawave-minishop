import { adminLoadErrorMessage } from "../errors.js";
import {
  buildAdminLogsPath,
  unwrap,
  type ApiClient,
  type GetResponse,
} from "../../webapp/publicApi";
import type { components } from "../../api/openapi.generated";
import { createAdminPerfSpan } from "../adminPerfMarks";
import type { LogEventGroup } from "../logEvents";
import { fetchAdminQuery, type AdminQueryClient, type AdminQueryKey } from "./adminQueryCache";
import { defineRawStateProperty } from "./rawStateProperty";

const LOGS_QUERY_KEY = ["admin", "logs"] as const;
const LOGS_PAGE_SIZE = 50;

type AdminErrorResponse = { ok?: false; error?: string; message?: string; detail?: string };
type AdminApi = ApiClient["api"];
type ToastFn = (message: string) => void;
type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type LogEntry = components["schemas"]["LogOut"];
type LogsResponse = GetResponse<"/api/admin/logs">;
type LogsState = {
  logs: LogEntry[];
  logsTotal: number;
  logsPage: number;
  logsSearch: string;
  logsGroup: LogEventGroup | "";
  logsSort: string;
  logsLoading: boolean;
  logsError: string;
};
type LogsStoreOptions = {
  api: AdminApi;
  at?: TranslateFn;
  onToast?: ToastFn;
  queryClient?: AdminQueryClient | null;
};
export type LogsStore = LogsState & {
  loadLogs: (options?: { refresh?: boolean }) => Promise<void>;
  setPage: (page: number) => void;
  setSearch: (search: string) => void;
  setGroup: (group: LogEventGroup | "") => void;
  setSort: (sort: string) => void;
};

class AdminLogsError extends Error {
  payload: unknown;

  constructor(message: string, payload: unknown) {
    super(message);
    this.payload = payload;
  }
}

function isOkResponse<T extends { ok: true }>(response: T | AdminErrorResponse): response is T {
  return response.ok === true;
}

export function createLogsStore({
  api,
  at = (key, _params, fallback) => fallback || key,
  onToast = () => {},
  queryClient = null,
}: LogsStoreOptions): LogsStore {
  let logs = $state.raw<LogEntry[]>([]);
  const state = $state<Omit<LogsState, "logs">>({
    logsTotal: 0,
    logsPage: 0,
    logsSearch: "",
    logsGroup: "",
    logsSort: "date_desc",
    logsLoading: false,
    logsError: "",
  });
  const store = Object.create(state) as LogsStore;
  defineRawStateProperty(store, "logs", {
    get: () => logs,
    set: (value) => {
      logs = value;
    },
  });

  let requestSeq = 0;

  function listParams(): Record<string, string> {
    return {
      page: String(state.logsPage),
      page_size: String(LOGS_PAGE_SIZE),
      sort: state.logsSort,
      ...(state.logsSearch ? { search: state.logsSearch } : {}),
      ...(state.logsGroup ? { group: state.logsGroup } : {}),
    };
  }

  async function requestLogs(params: Record<string, string>): Promise<LogsResponse> {
    const data = await api(buildAdminLogsPath(new URLSearchParams(params)));
    if (!isOkResponse(data)) {
      throw new AdminLogsError(adminLoadErrorMessage(data, at), data);
    }
    return unwrap(data);
  }

  function loadErrorMessage(error: unknown): string {
    return adminLoadErrorMessage(error, at);
  }

  async function loadLogs({ refresh = false }: { refresh?: boolean } = {}): Promise<void> {
    const seq = ++requestSeq;
    const perf = createAdminPerfSpan("logs");
    state.logsLoading = true;
    const params = listParams();

    try {
      const data = await fetchAdminQuery({
        queryClient,
        queryKey: [...LOGS_QUERY_KEY, params] satisfies AdminQueryKey,
        queryFn: () => requestLogs(params),
        refresh,
      });
      perf.apiResponse();
      if (seq === requestSeq) {
        logs = data.logs || [];
        state.logsTotal = data.total || 0;
        state.logsError = "";
        perf.stateAssign();
        void perf.renderSettled();
      }
    } catch (error) {
      const message = loadErrorMessage(error);
      if (seq === requestSeq) {
        state.logsError = message;
      }
      if (message) onToast(message);
    } finally {
      if (seq === requestSeq) {
        state.logsLoading = false;
      }
    }
  }

  function setPage(page: number): void {
    state.logsPage = page;
    void loadLogs();
  }

  function setSearch(search: string): void {
    state.logsSearch = search.trim();
    setPage(0);
  }

  function setGroup(group: LogEventGroup | ""): void {
    state.logsGroup = group;
    setPage(0);
  }

  function setSort(sort: string): void {
    state.logsSort = sort;
    state.logsPage = 0;
    void loadLogs();
  }

  return Object.assign(store, {
    loadLogs,
    setPage,
    setSearch,
    setGroup,
    setSort,
  });
}
