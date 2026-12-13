import { recordField, stringField, type WebappRecord } from "./domainTypes";

/**
 * The server envelope of a failed request. `unwrap` throws a rejected 4xx envelope as is, while
 * the API client throws 5xx and 429 replies as an Error that keeps the envelope in `payload`.
 * A network failure or a timeout has no envelope.
 */
export function failedRequestEnvelope(error: unknown): WebappRecord {
  return error instanceof Error
    ? recordField((error as Error & { payload?: unknown }).payload)
    : recordField(error);
}

export function failedRequestCode(error: unknown): string {
  return stringField(failedRequestEnvelope(error).error);
}

// What browsers say when fetch or a lazy chunk never reached the server: Chrome, Firefox, Safari.
const NETWORK_FAILURE_TEXT =
  /failed to fetch|networkerror|network request failed|load failed|dynamically imported module|importing a module script failed/i;

/** No reply reached the app: the request could not be sent, was cut off or timed out. */
export function isNetworkFailure(error: unknown): boolean {
  if (!(error instanceof Error)) return false;
  if (error.name === "TimeoutError" || error.message === "api_request_timeout") return true;
  return error instanceof TypeError && NETWORK_FAILURE_TEXT.test(error.message);
}

export type RequestErrorTexts = {
  /** The translated text for a failure the cabinet cannot explain better. */
  fallbackKey: string;
  /** Codes with their own translated text in the cabinet. */
  codeKeys?: Readonly<Record<string, string>>;
  /** Codes whose `message` the server already wrote in the reader's language. */
  translatedCodes?: readonly string[];
};

/**
 * A failed request in the reader's language. English server phrases, bare codes and browser
 * errors ("Failed to fetch", "service_unavailable") never reach the user.
 */
export function requestErrorMessage(
  error: unknown,
  t: (key: string) => string,
  { fallbackKey, codeKeys = {}, translatedCodes = [] }: RequestErrorTexts
): string {
  if (isNetworkFailure(error)) return t("wa_network_error");
  const envelope = failedRequestEnvelope(error);
  const code = stringField(envelope.error);
  if (code && codeKeys[code]) return t(codeKeys[code]);
  const message = stringField(envelope.message).trim();
  if (message && message !== code && translatedCodes.includes(code)) return message;
  return t(fallbackKey);
}
