export interface QuizQuestion { id: string; prompt: string; options: string[]; answer: number; explanation: string }
export interface Topic { id: string; title: string; subtitle: string; facts: { heading: string; body: string }[]; quiz: QuizQuestion[] }
const q = (id: string, prompt: string, options: string[], answer: number, explanation: string): QuizQuestion => ({ id, prompt, options, answer, explanation })

export const topics: Topic[] = [
  { id: 'streamable-http', title: 'Streamable HTTP', subtitle: 'A modern remote MCP transport with request-scoped JSON or SSE responses.', facts: [
    { heading: 'POST carries MCP messages', body: 'The grid MCP server uses the official Streamable HTTP transport and a stateless 2026-07-28 request model.' },
    { heading: 'SSE is a response format', body: 'SSE streams are request-scoped responses, not the deprecated HTTP+SSE transport or a protocol session.' },
    { heading: 'No protocol session affinity', body: 'Application identity, event history and cursor state remain explicit even when the MCP transport is stateless.' },
  ], quiz: [
    q('sh1','What is Streamable HTTP in this lab?',['A WebSocket protocol','An MCP remote transport using HTTP requests and optional SSE responses','A database protocol','The deprecated HTTP+SSE transport'],1,'Streamable HTTP carries MCP over HTTP and can return JSON or request-scoped SSE.'),
    q('sh2','What does stateless MCP transport remove?',['Application authorization','The need for protocol-session affinity','The HTTP body','Event persistence'],1,'Stateless protocol handling does not remove application state or identity.'),
    q('sh3','Is SSE a separate MCP session protocol here?',['Yes','No, it is a response streaming format','Only for status writes','Only for old clients'],1,'SSE is used to stream a response; it is not the deprecated HTTP+SSE transport.'),
    q('sh4','Which protocol version is pinned in this implementation?',['2025-03-26','2026-07-28','2024-11-05','A wildcard'],1,'The live server and client are pinned to 2026-07-28.'),
    q('sh5','What should a client do with a partial SSE result?',['Treat it as complete','Wait for valid completion or report interruption','Retry without a cursor','Assume success'],1,'A partially received result must not be presented as complete.'),
    q('sh6','Should every POST response be expected to be SSE?',['Yes','No, inspect the negotiated response content type','Only for tools/list','Only for admin'],1,'The transport supports JSON and SSE response behavior.'),
    q('sh7','What can an ordinary HTTP load balancer handle in stateless mode?',['Requests without MCP session affinity','Unverified identity headers','Unbounded streams','Cross-tenant resource access'],0,'Stateless requests can use ordinary infrastructure without protocol session affinity.'),
  ]},
  { id: 'routing', title: 'Routing headers', subtitle: 'Mirror the request body to help gateways route and meter operations.', facts: [
    { heading: 'Mcp-Method mirrors JSON-RPC', body: 'The gateway requires Mcp-Method to equal the method in the JSON-RPC request body.' },
    { heading: 'Mcp-Name identifies the operation', body: 'For tools/call, prompts/get and resources/read it mirrors the tool/prompt name or resource URI.' },
    { heading: 'Validate before dispatch', body: 'Missing and mismatched headers fail at the gateway before the MCP server handles the operation.' },
  ], quiz: [
    q('rt1','What should Mcp-Method contain?',['The bearer token','The JSON-RPC method string','The workspace ID','An event cursor'],1,'Mcp-Method is a routing mirror of the request body method.'),
    q('rt2','For tools/call, what does Mcp-Name mirror?',['A tool name','A user identity','A trace ID','A timestamp'],0,'Mcp-Name mirrors the named operation in the request parameters.'),
    q('rt3','What happens when route headers do not match the body?',['Dispatch anyway','Reject before method dispatch','Grant admin','Retry with a different tool'],1,'Header/body mismatches are rejected at the gateway.'),
    q('rt4','Why provide routing metadata?',['To help gateways route and rate-limit','To replace authentication','To change tool results','To skip schemas'],0,'Gateways can route by method and operation name without trusting them as identity.'),
    q('rt5','Which method uses a resource URI as Mcp-Name?',['resources/read','tools/list','ping','server/discover'],0,'For resources/read, the route name mirrors the resource URI.'),
    q('rt6','What version must MCP-Protocol-Version mirror?',['The package lock version','The protocol version in request metadata','The database version','A user-selected version'],1,'The routing version header mirrors the request protocol metadata.'),
    q('rt7','When is a route mismatch checked?',['After tool dispatch','Before dispatch','Only in the browser','After SSE closes'],1,'The guard validates headers before the MCP server dispatches the method.'),
  ]},
  { id: 'auth', title: 'Identity and routing trust', subtitle: 'Routing headers are hints, not identity or permission.', facts: [
    { heading: 'Authenticate separately', body: 'The MCP gateway validates a synthetic bearer token and each tool rechecks its workspace scope.' },
    { heading: 'Never infer identity from route names', body: 'Mcp-Name and Mcp-Method are client-controlled values that the gateway validates only for routing consistency.' },
    { heading: 'Authorize at the domain boundary', body: 'Asset reads, events and history are checked against the verified actor and workspace.' },
  ], quiz: [
    q('au1','Are routing headers proof of identity?',['Yes','No, they are client-controlled routing hints','Only Mcp-Name','Only for GET'],1,'Routing metadata must never be treated as an authorization assertion.'),
    q('au2','How is a principal established in this lab?',['From Mcp-Name','By verifying a bearer token','From asset ID','From route region'],1,'The bearer is validated against the synthetic identity registry.'),
    q('au3','Where is workspace access enforced?',['Only in the UI','At API and domain capability boundaries','In the route header','In SSE event text'],1,'Server-side scope checks apply to every protected read.'),
    q('au4','Why validate a route header against the body?',['It can help routing while preserving message consistency','It grants privilege','It proves request origin','It encrypts the request'],0,'Consistency checks make routing hints trustworthy as hints, not as identity.'),
    q('au5','What should a spoofed bearer receive?',['An event stream','401 authentication error','Admin scope','A tool result'],1,'Invalid credentials are rejected before tool execution.'),
    q('au6','Does a valid bearer allow every workspace?',['Yes','No, actor workspace membership is checked','Only on subscriptions','Only for status reads'],1,'Authentication and authorization are separate controls.'),
    q('au7','What is a confused-deputy risk here?',['Trusting a caller route name as authority to access another tenant','Using a valid schema','Returning a cursor','Opening Swagger'],0,'The server must bind actions to verified identity and authorized scope.'),
  ]},
  { id: 'subscriptions', title: 'MCP subscriptions/listen', subtitle: 'Opt in to scoped resource-update notifications over the live MCP session.', facts: [
    { heading: 'Subscribe explicitly', body: 'The client listens for resource updates on the exact workspace event URI.' },
    { heading: 'Keep notification payloads small', body: 'The MCP event carries only the event resource URI; detailed telemetry stays behind the authorized API.' },
    { heading: 'Authorize delivery scope', body: 'The server publishes updates to a workspace-specific URI and the API verifies the subscriber scope.' },
  ], quiz: [
    q('su1','How does a client opt in to updates?',['By polling a random URL','Using subscriptions/listen with a scoped filter','By setting Mcp-Name to admin','By opening Swagger'],1,'Subscriptions/listen registers explicit event filters.'),
    q('su2','What data is in the generic MCP update notification?',['Full grid telemetry','Only the scoped resource URI','A bearer token','The operator password'],1,'The notification is intentionally metadata-only.'),
    q('su3','Where does the UI fetch event details?',['From an unauthenticated notification payload','From a workspace-authorized cursor API','From the route header','From a prompt'],1,'Durable details are retrieved through a separately authorized API.'),
    q('su4','Can a subscription URI cross workspaces?',['Yes','No, its URI and delivery filter are workspace-scoped','Only for admins','Only after reconnect'],1,'The exact URI and server authorization limit delivery scope.'),
    q('su5','Does a notification imply the event is durably replayable?',['Yes','No, durable replay is provided separately by the cursor API','Only once','Only on SSE'],1,'The MCP subscription is not itself the event log.'),
    q('su6','What happens when the user stops listening?',['Keep the stream open','Abort the request and release the stream','Change identity','Delete the event'],1,'The client aborts its stream and the server exits the listener context.'),
    q('su7','Why bound simultaneous subscriptions?',['To reserve grid capacity','To cap server resource use','To grant more scopes','To hide updates'],1,'A concurrency cap prevents unbounded stream resource use.'),
  ]},
  { id: 'cursor', title: 'Cursor and replay', subtitle: 'Use a durable event cursor to recover after disconnect without claiming exactly-once delivery.', facts: [
    { heading: 'Durable events live in PostgreSQL', body: 'Each synthetic grid event has a monotonically increasing cursor and workspace scope.' },
    { heading: 'Reconnect from the last cursor', body: 'On reconnect the UI queries events after its last cursor, then resumes the MCP notification stream.' },
    { heading: 'Tolerate duplicates', body: 'The client de-duplicates by event ID; notifications are hints that prompt a cursor query.' },
  ], quiz: [
    q('cu1','What is the durable event cursor for?',['Identifying the user','Resuming event reads after a known position','Routing tools','Negotiating protocol'],1,'The cursor advances through the PostgreSQL event ledger.'),
    q('cu2','What does subscriptions/listen guarantee about missed events?',['Exactly-once replay','Nothing by itself; replay uses the cursor API','All history forever','No duplicates'],1,'Subscription streams are notifications, while the cursor API provides replay.'),
    q('cu3','How should the client tolerate duplicate notifications?',['Apply them twice','De-duplicate events by ID/cursor','Drop workspace scope','Treat them as authorization'],1,'Duplicate-tolerant processing is a core event-stream property.'),
    q('cu4','What does reconnect send?',['The last durable cursor','An admin token','A route name as principal','A switching command'],0,'The client resumes from its last cursor.'),
    q('cu5','Is event replay exactly once?',['Yes','No, clients should tolerate duplicates and gaps','Only in memory','Only for admins'],1,'The lab offers cursor-based replay, not an exactly-once delivery claim.'),
    q('cu6','Why scope cursors to workspaces?',['To avoid cross-tenant replay','To randomize IDs','To speed up CSS','To authorize route headers'],0,'A cursor cannot be reused to read another workspace’s events.'),
    q('cu7','What data store persists the cursor events?',['Only browser memory','PostgreSQL event ledger','MCP headers','The UI route'],1,'The grid event table provides durable cursor replay.'),
  ]},
  { id: 'sse', title: 'SSE, cancellation and backpressure', subtitle: 'Bound streams, handle partial delivery and release resources on abort.', facts: [
    { heading: 'SSE is request-scoped', body: 'The UI consumes the backend’s authenticated event stream; it does not assume every MCP request returns SSE.' },
    { heading: 'Abort and clean up', body: 'Stopping the live feed aborts the HTTP request and exits the SDK subscription context.' },
    { heading: 'Bound work', body: 'The server caps active streams, limits event page sizes and emits heartbeats with a finite lifetime.' },
  ], quiz: [
    q('ss1','What does SSE represent here?',['A durable MCP session','A stream response for a request','A routing header','An event database'],1,'SSE is the response format for an active stream.'),
    q('ss2','How should an operator stop a live feed?',['Hide the panel only','Abort the request and close the subscription','Change the cursor','Refresh forever'],1,'Cancellation should reach the active stream and release resources.'),
    q('ss3','Why cap concurrent streams?',['To limit resource consumption','To change identity','To skip backpressure','To alter event severity'],0,'Bounded concurrency protects the service from overload.'),
    q('ss4','What does a heartbeat indicate?',['A grid asset is safe','The stream is still open','The cursor reset','The user is admin'],1,'A heartbeat helps detect an open stream without asserting domain state.'),
    q('ss5','What if an SSE result is interrupted?',['Mark complete','Treat as partial and reconnect from the last cursor','Ignore the cursor','Repeat all events unbounded'],1,'Partial delivery must not be treated as complete.'),
    q('ss6','How is backpressure limited in this lab?',['Bounded event pages and active stream count','Unbounded queues','No timeouts','No cursor'],0,'Page limits and concurrency caps bound event processing.'),
    q('ss7','What is the stream maximum lifetime?',['Forever','A finite 120-second window','One millisecond','Until the database restarts'],1,'A finite stream lifetime encourages explicit reconnect and cleanup.'),
  ]},
  { id: 'operations', title: 'Routing and operations', subtitle: 'Treat ingress, quotas, observability and failure recovery as protocol work.', facts: [
    { heading: 'Validate at the gateway', body: 'Host/origin, content type, request size, bearer and route/body consistency are checked before MCP dispatch.' },
    { heading: 'Preserve correlation', body: 'API trace IDs, workflow IDs and event cursors are distinct and retained for operators.' },
    { heading: 'No control actions', body: 'The lab returns synthetic status and diagnostics; it cannot switch, dispatch crews or control grid equipment.' },
  ], quiz: [
    q('op1','What must the gateway validate before dispatch?',['Only Mcp-Name','Host, origin, bearer, body size and routing mirrors','Only the event cursor','The UI theme'],1,'Gateway controls reduce malformed and abusive traffic before protocol dispatch.'),
    q('op2','Should a client route header decide authorization?',['Yes','No','Only for tools/list','Only on SSE'],1,'Routing metadata never substitutes for server authorization.'),
    q('op3','Which identifier supports event replay?',['Trace ID','Durable event cursor','Mcp-Method','Protocol version'],1,'The cursor tracks durable event position, distinct from traces.'),
    q('op4','What does a protocol mismatch become?',['A safety action','A stable error with correlation context','A hidden fallback','A successful empty event'],1,'Failures are explicit, bounded and traceable.'),
    q('op5','Which claim is in-scope for this lab?',['Certified grid safety system','Synthetic read-only operations learning console','Remote breaker control','Crew dispatch platform'],1,'The implementation uses only synthetic read-only grid data.'),
    q('op6','Why test through the actual proxy path?',['Proxies can buffer streams and rewrite headers','To change asset voltage','To skip authorization','To guarantee exactly-once delivery'],0,'Ingress can affect headers, stream behavior and connection handling.'),
    q('op7','What should telemetry avoid?',['Route/status dimensions','Bearer tokens and sensitive event payloads','Latency metrics','Correlation IDs'],1,'Credentials and sensitive content should not be logged.'),
  ]},
]
