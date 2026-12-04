# GA4 production audit — 2026-12-04

Site: <https://app.lookmaimanengineer.cc/>. Property: **FreemanVPN Prod**
(`566186013`), web stream `16440876971`, Measurement ID `G-3QGVJNESFB`.
Report period: 2026-11-29 through 2026-12-04, Europe/Moscow. Counts below are
the GA MCP and read-only production database snapshots taken during this audit;
processed reports can lag behind live activity.

## Verdict and scope

GA4 receives both browser interactions and authoritative server events. The
current reports nevertheless contain unwanted iframe activity, omit some
unbound server events, and lack session attribution for server events.

**VPN blocking of Google's browser tag is expected behavior and is not a
problem to fix.** This audit does not propose bypassing that policy or adding
an analytics proxy. Browser tracking is tested separately on the connected
phone with its VPN off, as reported by the owner.

No product code, production settings, or GA configuration was changed.

## Confirmed findings and possible solutions

### 1. Hidden iframe activity pollutes page and engagement reports

GA reported 70 `page_view` events: 42 on the intended synthetic application
paths (`/__/login`, `/__/home`, `/__/install`, etc.) and 28 on the hidden
`/api/plugins/ga4funnel/frame` document, titled `Analytics`. It also recorded
27 `scroll` events on `/__/analytics-frame`. These iframe events do not
represent screens or scrolling performed by the visitor in the application.
The latest reported iframe page views were on 2026-12-03, so this is not
limited to initial setup day.

The deployed frame sets `send_page_view: false` and supplies synthetic URLs.
The phone retest also reproduced an extra view titled `Analytics` alongside
the intended `home` and `install` views. The exact trigger for the additional
page views has not yet been isolated.
Automatic/Enhanced Measurement is a candidate, not a proven root cause.

Possible solution: inspect the web stream's automatic measurement settings and
the live collection requests; remove redundant page-view and scroll collection
for this iframe integration while retaining the explicit application events.
Verify one intended view per screen per page load, with no view of the frame.
Google documents that Enhanced Measurement history-based page views can still
fire with `send_page_view: false`:
[manual page-view measurement](https://developers.google.com/analytics/devguides/collection/ga4/views?client_type=gtag&hl=en).

### 2. Missing browser bindings cause incomplete business-event reporting

The production queue marked three purchases as sent, totaling **RUB 897**.
GA independently reported three purchases and RUB 896.999948, which rounds to
RUB 897. A fourth purchase, **RUB 899**, was marked `skipped` with
`binding_missing` and was absent from the reported GA purchase total.
This is missing analytics, not evidence that the payment itself failed.

The same queue contained three skipped registrations and one skipped trial
with `binding_missing`. The implementation waits for a tag-generated browser
client ID, then skips events still unbound after 24 hours. An absent binding
does not identify its cause: a bot-only user, no authenticated browser visit,
blocked tagging, or a timing issue can all require different treatment.

Possible solution: trace the unbound journeys, improve reliable capture and
binding of the actual tag-generated client ID, and define recovery for delayed
bindings. Merely retaining events longer cannot recover a journey that never
has a browser binding. Any recovery must preserve deduplication and must not
invent identifiers from user or Telegram IDs. Keep accounting totals in the
application as the financial source of truth; document GA's coverage limits.

### 3. Server events lack session attribution

All nine reported server events had session source/medium `(not set)`:
three `purchase`, three `vpn_first_connected`, two `sign_up`, and one
`trial_started`. The deployed payload builder sends `client_id` and
`engagement_time_msec` but does not send `session_id`. The browser binding
currently stores a client ID only.

Possible solution: capture the actual browser session ID together with the
client ID and associate server events with the appropriate originating session.
Preserve occurrence time and account-switch isolation; do not attach delayed
events blindly to whichever session is most recent. Validate attribution and
Realtime against Google's requirements:
[Measurement Protocol attribution](https://support.google.com/analytics/answer/9900444?hl=en)
and [protocol reference](https://developers.google.com/analytics/devguides/collection/protocol/ga4/reference?client_type=gtag).

### 4. Reporting configuration needs an explicit business definition

The property has no custom dimensions or custom metrics. Of the emitted
business milestones, only `purchase` is configured as a key event. The other
configured key events, `close_convert_lead` and `qualify_lead`, were not present
in the audited event report.

Possible solution: register the custom parameters needed for analysis, such
as `surface`, `screen`, `ad_code`, and `sale_mode`. Mark `sign_up`,
`trial_started`, and `vpn_first_connected` as key events only if those are the
desired business conversion definitions. Their absence from key-event settings
does not prevent ordinary event collection.

### 5. Historical first connections need separation from current onboarding

Of three sent `vpn_first_connected` events, one occurred before the GA property
was created. Of 64 skipped first connections, 62 also predated the property.
The full skipped total must not be interpreted as current-period onboarding
loss. Events older than the supported backdating window are currently sent
without an occurrence timestamp, which can make a historical milestone appear
in the delivery period.

Possible solution: define a reporting cutoff or a separate historical/backfill
policy. Do not mix historical first connections with new onboarding conversions.

## Phone verification

The first attempts were blocked by `DEVICE_IN_USE`. On the owner's explicit
authorization, the holding automation session was closed and the connected
physical Pixel 8 Pro was tested through Chrome. The owner reported that the
phone's VPN was off; this test did not change its VPN settings.

Before opening the site, GA Realtime returned no events. During the test it
reported:

| Actual phone action or observation | GA MCP confirmation |
| --- | --- |
| Opened the already authenticated application | `home`: one screen/page view; `session_start`: one event. |
| Opened **Install VPN** | `install`: one screen/page view. |
| Pressed **Copy link** in the installation guide | `subscription_link_copy`: one event. |
| Pressed **Open in Google Play** | `app_download_click`: one event. |
| Extra collection alongside those actions | `Analytics`: one screen/page view; `scroll`: one event. |

The matching Realtime snapshot contained three `page_view` events: `home`,
`install`, and the unwanted `Analytics` view. This verifies live delivery of
the tested browser events to the intended production property and reproduces
the extra iframe view. It does not establish a fresh signup, purchase, trial,
VPN import, or first-connection journey; those were not performed on the phone.
The Google Play action confirms the click event only: the store sheet opened,
and the browser's store URL later showed `ERR_CONNECTION_ABORTED`. No app was
installed, uninstalled, or launched through its VPN import link. The historical
server-event checks above remain separate evidence. These test clicks add real
events to the production property; the historical totals above are the earlier
snapshot, not a post-test total.

## Suggested order

1. Use the completed phone test as the baseline for live browser collection.
2. Remove unwanted iframe collection and validate intended event counts.
3. Implement correct browser/server session attribution.
4. Investigate missing bindings and agree on recovery and coverage semantics.
5. Configure the required dimensions and key events; separate historical data.

## Evidence and implementation references

- GA MCP: account/property details, ordinary event/page/revenue reports, session
  source breakdown, Realtime, custom definitions, and key-event definitions.
- Read-only SQL on `home-server`, Compose directory `/opt/remnawave-minishop`,
  container `remnawave-minishop-postgres`, tables `ext_ga4funnel_events` and
  `ext_ga4funnel_bindings`. No user identifiers or secrets are included here.
- Deployed `config.py`, `frame.mjs`, and `signals.mjs` hashes matched this checkout.
- [GA4 integration documentation](../../docs/features/analytics.md).
- [Original acceptance criteria](05-ga4-funnel-plugin.md).
- [Frame adapter](../../backend/bot/plugins/builtin/ga4funnel/frame.mjs),
  [browser binding](../../backend/bot/plugins/builtin/ga4funnel/signals.mjs),
  [server payload builder](../../backend/bot/plugins/builtin/ga4funnel/config.py),
  and [queue/recovery implementation](../../backend/bot/plugins/builtin/ga4funnel/store.py).
