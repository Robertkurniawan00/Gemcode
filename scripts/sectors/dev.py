"""
Development & Engineering Skills (70 Skills)
"""

def get_dev_skills():
    skills = []
    
    def add(id, name, category, icon, description, steps, best_practices):
        prompt = (
            f"You are operating under the /{id} specialized directive ({name} - Development / {category}).\n\n"
            f"### Objective:\n{description}\n\n"
            f"### Standard Operating Procedure:\n" +
            "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps)) + "\n\n"
            f"### Best Practices & Quality Standards:\n" +
            "\n".join(f"- {bp}" for bp in best_practices) + "\n\n"
            "Execute this workflow with extreme technical precision, verifying all outputs and code changes."
        )
        skills.append({
            "id": id,
            "name": name,
            "command": f"/{id}",
            "sector": "Development",
            "category": category,
            "icon": icon,
            "description": description,
            "prompt_template": prompt
        })

    # Backend & Architecture (15)
    add("fastapi-async-api", "FastAPI Async Microservice", "Backend", "server",
        "Scaffolds high-performance asynchronous REST microservices using FastAPI, Pydantic v2 schemas, and dependency injection.",
        ["Define Pydantic v2 schemas with strict typing and field validations.", "Implement async route handlers with proper HTTP status codes and error responses.", "Configure FastAPI Lifespan event managers for startup/shutdown database connections.", "Add automated OpenAPI/Swagger documentation metadata and tags."],
        ["Use asyncpg or SQLAlchemy 2.0 async engine.", "Handle HTTPException with RFC 7807 problem details.", "Ensure zero blocking synchronous I/O operations."])
    add("express-ts-api", "Express TypeScript Architecture", "Backend", "code",
        "Designs scalable TypeScript Express.js REST APIs with layered controller-service-repository patterns and Zod validation.",
        ["Setup TypeScript paths, tsconfig, and ESM configuration.", "Implement route decorators or modular Express router trees.", "Add Zod schema middleware for request body, query, and param validation.", "Setup centralized error handling middleware and correlation ID tracking."],
        ["Use AsyncHandler wrappers to catch unhandled promise rejections.", "Separate business logic into domain services outside HTTP controllers."])
    add("django-rest-ninja", "Django REST Ninja Architecture", "Backend", "database",
        "Constructs modern type-hinted Django Ninja API endpoints with Django ORM query optimization.",
        ["Define Django Ninja API routers and Schema classes.", "Optimize database querysets with select_related and prefetch_related.", "Configure JWT/Session authentication handlers and granular permissions.", "Write unit tests using Django TestCase and APIClient."],
        ["Avoid N+1 queries using Django Silk or query logging.", "Keep fat models / domain services and thin controllers."])
    add("go-gin-microservice", "Go Gin Microservice", "Backend", "cpu",
        "Builds ultra-fast, concurrent microservices in Go using the Gin framework, GORM, and structured logging.",
        ["Define Go struct models with json and gorm struct tags.", "Implement handler functions using gin.Context and proper error aborts.", "Setup graceful shutdown using os.Signal and context timeouts.", "Configure zap or zerolog structured JSON logging."],
        ["Never ignore Go error returns; handle or wrap with context.", "Pool database connections and set max idle/open limits."])
    add("rust-actix-api", "Rust Actix-Web Service", "Backend", "shield",
        "Engineers zero-cost, memory-safe web services in Rust using Actix-Web, Tokio, and SQLx compile-time queries.",
        ["Define serde Serialize/Deserialize structs with rigorous type safety.", "Implement Actix-web route handlers returning impl Responder.", "Bind SQLx pool to App state with compile-time checked queries.", "Construct custom error enum implementing actix_web::ResponseError."],
        ["Leverage Rust ownership and avoid unnecessary .clone() calls.", "Use tokio::spawn for non-blocking background tasks."])
    add("spring-boot-starter", "Spring Boot Enterprise API", "Backend", "coffee",
        "Constructs enterprise-ready Spring Boot 3 Java applications with Spring Data JPA and layered hexagonal architecture.",
        ["Design entity models with JPA annotations and immutable DTO records.", "Build Spring Data repositories with custom JPQL/Specifications.", "Implement service interfaces with declarative @Transactional boundaries.", "Write Spring Boot test slices with @WebMvcTest and @DataJpaTest."],
        ["Use MapStruct for zero-overhead DTO-entity conversions.", "Enforce bean validation with Jakarta Validation annotations."])
    add("grpc-protobuf-engine", "gRPC & Protobuf Service", "Backend", "repeat",
        "Defines high-throughput RPC interfaces with Protocol Buffers v3 and generates multi-language gRPC client/server stubs.",
        ["Draft proto3 definition files with strict message types and streaming RPCs.", "Generate language stubs (Python, Go, TypeScript) using protoc.", "Implement gRPC server handlers with interceptors for auth and tracing.", "Configure gRPC health checking and reflection service."],
        ["Always reserve field numbers when deprecating proto fields.", "Use deadline propagation to prevent hanging RPC cascades."])
    add("graphql-apollo-federation", "GraphQL Apollo Federation", "Backend", "share-2",
        "Architects federated GraphQL schemas, resolving subgraphs, entities, and type extensions across distributed services.",
        ["Define federated type definitions with @key, @shareable, and @external directives.", "Implement reference resolvers for entity resolution.", "Configure Apollo Gateway or Apollo Router with supergraph composition.", "Optimize query resolution with DataLoader to batch and cache database reads."],
        ["Prevent deep recursion attacks with query depth limiting.", "Monitor field usage metrics before schema deprecation."])
    add("websocket-pubsub-cluster", "WebSocket Realtime Cluster", "Backend", "activity",
        "Deploys low-latency bidirectional WebSocket communication servers with Redis pub/sub cluster synchronization.",
        ["Implement WebSocket connection lifecycle (handshake, heartbeat ping/pong, disconnect).", "Connect WebSocket server nodes to Redis Pub/Sub channels.", "Implement room subscription and channel broadcasting logic.", "Add exponential backoff reconnection handling on client adapters."],
        ["Enforce frame size limits to prevent memory exhaustion.", "Authenticate clients during initial HTTP upgrade handshake."])
    add("event-driven-kafka", "Kafka Event Streaming Architecture", "Backend", "layers",
        "Builds event-driven microservice pipelines with Apache Kafka, schema registries, and consumer group rebalancing.",
        ["Design event envelope schemas with Avro or Protobuf specifications.", "Configure Kafka producer with idempotence (enable.idempotence=true) and acks=all.", "Implement consumer loop with explicit offset commits and error dead-letter queues (DLQ).", "Manage partition key assignment for ordered domain event processing."],
        ["Handle poison pill messages without halting consumer groups.", "Monitor consumer lag metrics continually."])
    add("rabbitmq-amqp-worker", "RabbitMQ Task Queue & Workers", "Backend", "inbox",
        "Builds resilient asynchronous task processing architectures using RabbitMQ exchanges, queues, and worker pools.",
        ["Declare topic and direct exchanges with durable queues and dead-letter exchanges.", "Implement consumer workers with prefetch_count (QoS) to distribute load.", "Handle message acknowledgments (ACK/NACK) and automatic retry backoff.", "Monitor queue depth and set TTL on temporary reply queues."],
        ["Never use auto-ack for critical transactional tasks.", "Ensure message producers and consumers are idempotent."])
    add("serverless-aws-lambda", "Serverless Lambda & Step Functions", "Backend", "cloud-lightning",
        "Builds event-driven serverless architectures on AWS Lambda, API Gateway, DynamoDB, and Step Functions.",
        ["Structure modular Lambda handlers with cold-start optimization.", "Integrate API Gateway HTTP API with IAM or JWT authorizers.", "Design Step Functions state machines for complex multi-step workflows.", "Write Infrastructure as Code using SAM or AWS CDK."],
        ["Keep deployment package size minimal to reduce cold start latency.", "Use AWS Secrets Manager or Parameter Store for runtime credentials."])
    add("sse-streaming-gateway", "Server-Sent Events (SSE) Gateway", "Backend", "radio",
        "Implements lightweight unidirectional Server-Sent Events (SSE) streaming for real-time LLM tokens and progress telemetry.",
        ["Configure HTTP streaming headers (text/event-stream, no-cache, keep-alive).", "Implement event payload framing (event:, data:, id:, retry:).", "Handle client disconnection and clean up generator/queue resources.", "Add client-side automatic reconnection and Last-Event-ID catchup."],
        ["Disable proxy response buffering (X-Accel-Buffering: no for Nginx).", "Keep payloads JSON-formatted for structured parsing."])
    add("cron-job-scheduler", "Distributed Job Scheduler", "Backend", "clock",
        "Implements distributed, fault-tolerant background scheduling using Celery Beat, BullMQ, or Quartz.",
        ["Define recurring task cron expressions and idempotency locks.", "Use distributed Redis or database locks to prevent duplicate task execution.", "Implement progress tracking, logging, and error alerting.", "Handle worker graceful termination during deployments."],
        ["Set timeouts on all scheduled jobs to prevent zombie hanging tasks.", "Store execution history for auditability."])
    add("zero-trust-api-gateway", "API Gateway & Reverse Proxy", "Backend", "shield-check",
        "Configures secure API gateway routing, rate-limiting, and request transformation using Kong, Envoy, or Traefik.",
        ["Configure route matching, path rewriting, and upstream load-balancing pools.", "Implement token bucket or sliding window rate-limiting policies.", "Enforce mTLS or JWT validation at the perimeter before forwarding.", "Add request/response header sanitization and CORS enforcement."],
        ["Strip internal sensitive headers from client requests.", "Use circuit breakers to isolate failing downstream upstreams."])

    # Frontend & Web Platforms (15)
    add("nextjs-app-router", "Next.js 15 App Router Architecture", "Frontend", "layout",
        "Architects production Next.js 15 applications with React Server Components, Server Actions, and Streaming SSR.",
        ["Structure app/ folder with nested layouts, loading.tsx, and error.tsx boundaries.", "Separate Server Components from Client Components ('use client').", "Implement type-safe Server Actions with Zod validation.", "Configure dynamic route segments, parallel routes, and intercepting routes."],
        ["Fetch data directly inside Server Components without client waterfalls.", "Use generateStaticParams for high-traffic static page generation."])
    add("react19-server-components", "React 19 Hooks & Server Actions", "Frontend", "atom",
        "Implements cutting-edge React 19 paradigms using useActionState, useOptimistic, and the React Compiler.",
        ["Utilize useActionState for managing asynchronous form submission cycles.", "Implement useOptimistic for immediate, snappy UI feedback before server confirmation.", "Structure clean suspense boundaries with fallbacks for incremental streaming.", "Refactor manual useMemo/useCallback code to leverage React Compiler optimization."],
        ["Never mutate state directly; embrace immutable functional updates.", "Keep UI states accessible during pending asynchronous transitions."])
    add("vue3-composition-pinia", "Vue 3 Composition & Pinia", "Frontend", "box",
        "Builds enterprise Vue 3 applications using script setup, composables, and Pinia centralized state management.",
        ["Extract reusable business logic into typed composables (useFeature).", "Design normalized Pinia stores with actions, getters, and state persistence.", "Implement Vue Router navigation guards for authentication and permissions.", "Optimize component rendering using shallowRef and defineAsyncComponent."],
        ["Avoid deep reactive nesting where shallow references suffice.", "Always cleanup event listeners inside onUnmounted lifecycle hook."])
    add("svelte5-runes-system", "Svelte 5 Runes & Signals", "Frontend", "flame",
        "Creates lightweight, highly reactive web applications using Svelte 5 Runes ($state, $derived, $effect, $props).",
        ["Replace legacy Svelte store syntax with modern Svelte 5 runes.", "Define reactive states with $state and computed values with $derived.", "Use $effect for side effects with proper cleanup functions.", "Declare strongly typed component props using the $props() rune."],
        ["Never trigger state mutations directly inside $derived expressions.", "Keep components modular with Svelte snippet blocks."])
    add("tailwind-design-system", "Tailwind CSS v4 Design System", "Frontend", "palette",
        "Engineers custom design token configurations and atomic utilities in Tailwind CSS with dark mode support.",
        ["Define custom color palettes, font families, and container queries in CSS theme.", "Build accessible, responsive UI primitives (Buttons, Modals, Cards, Badges).", "Configure dark mode AMOLED tokens with subtle border contrasts.", "Purge unused CSS and optimize final build bundle size."],
        ["Avoid arbitrary values by promoting reusable theme tokens.", "Ensure WCAG AAA contrast ratio across light and dark modes."])
    add("astro-content-collections", "Astro Content Collections & Islands", "Frontend", "rocket",
        "Builds ultra-fast content-driven websites with Astro 5, Type-safe Content Collections, and interactive UI Islands.",
        ["Define content schemas using Astro z (Zod) validation in content.config.ts.", "Render Markdown and MDX content with custom component overrides.", "Integrate client UI islands with client:idle / client:visible.", "Generate XML sitemaps, RSS feeds, and dynamic SEO OpenGraph tags."],
        ["Default to zero-JS static output unless client interaction is required.", "Optimize images using the Astro <Image /> component."])
    add("web-components-lit", "Lit & Native Web Components", "Frontend", "component",
        "Engineers framework-agnostic native Web Components and Custom Elements using Lit and Shadow DOM.",
        ["Define custom elements with @customElement decorator and Shadow DOM encapsulation.", "Implement reactive properties and declarative HTML templates.", "Style components with adoptable CSSStyleSheet objects.", "Dispatch custom events with bubbles: true and composed: true."],
        ["Ensure custom elements support keyboard navigation and ARIA attributes.", "Provide clean cleanup methods for disconnectedCallback."])
    add("micro-frontends-federation", "Micro-Frontends Module Federation", "Frontend", "grid",
        "Architects independent micro-frontends with Webpack 5 Module Federation or Vite Federation plugin.",
        ["Configure ModuleFederationPlugin host and remote application manifests.", "Share singleton dependencies across remotes.", "Implement cross-application event bus or state bridge.", "Add error boundaries and skeleton fallbacks for degraded remote loading."],
        ["Version shared contracts strictly to prevent breaking host integrations.", "Isolate CSS to avoid global style bleeding across micro-apps."])
    add("pwa-offline-first", "Progressive Web App (PWA) Offline-First", "Frontend", "wifi-off",
        "Engineers offline-capable Progressive Web Apps with Service Workers, CacheStorage, and Background Sync.",
        ["Configure web app manifest (manifest.json) with icons and theme colors.", "Implement Service Worker lifecycle (install, activate, fetch interception).", "Apply caching strategies (Cache-First for static assets, Network-First for API).", "Integrate IndexedDB with Dexie.js for offline data persistence."],
        ["Provide visual UI banner when user transitions offline or online.", "Handle service worker cache invalidation on new version releases."])
    add("crdt-realtime-collab", "CRDT Real-Time Collaboration", "Frontend", "users",
        "Builds multiplayer collaborative editors using Conflict-free Replicated Data Types (CRDTs) like Yjs or Automerge.",
        ["Initialize Yjs doc and binding providers (y-websocket, y-webrtc).", "Bind Yjs shared data structures (Y.Text, Y.Map) to editor components.", "Implement multiplayer awareness protocol for live cursor positions.", "Handle network partition reconciliation without data loss."],
        ["Debounce network broadcast updates to conserve bandwidth.", "Persist CRDT snapshots to IndexedDB for instant local loading."])
    add("wasm-rust-frontend", "WebAssembly (WASM) Rust Integration", "Frontend", "zap",
        "Compiles performance-critical Rust algorithms to WebAssembly and connects them to JavaScript via wasm-bindgen.",
        ["Write high-throughput Rust routines with #[wasm_bindgen] exported functions.", "Build optimized .wasm binaries using wasm-pack with size profiling.", "Load and instantiate WASM modules dynamically in browser workers.", "Transfer large typed arrays via shared memory without copying."],
        ["Avoid frequent boundary crossing between JS and WASM; batch operations.", "Use wasm-opt to minimize final binary download size."])
    add("canvas-data-viz", "HTML5 Canvas High-Frequency Visualizer", "Frontend", "bar-chart-2",
        "Creates smooth 60fps data visualizations, financial charts, and particle systems using raw HTML5 Canvas 2D context.",
        ["Implement requestAnimationFrame rendering loop with delta-time smoothing.", "Handle devicePixelRatio scaling for crisp HiDPI displays.", "Optimize canvas clearing and dirty-rectangle rendering.", "Add mouse/touch spatial collision detection for hover tooltips."],
        ["Offload intense calculations to Web Workers to prevent UI stutter.", "Use off-screen canvas buffers for static background layers."])
    add("monaco-editor-integration", "Monaco Code Editor Customization", "Frontend", "terminal",
        "Embeds and configures Microsoft Monaco Editor with custom syntax tokenizers, completion providers, and diff views.",
        ["Instantiate Monaco editor with custom AMOLED theme and typography.", "Register custom Monarch language grammar definitions and tokenizers.", "Implement monaco.languages.registerCompletionItemProvider for autocompletions.", "Configure Monaco DiffEditor for side-by-side git patch review."],
        ["Dispose editor models and listeners properly when unmounting.", "Load Monaco workers efficiently via blob URLs."])
    add("angular-standalone-signals", "Angular Standalone & Signals", "Frontend", "shield",
        "Architects modern Angular 17+ applications using Standalone Components, Signals, and provideRouter.",
        ["Create standalone components without NgModule boilerplate.", "Manage reactive state using signal(), computed(), and effect().", "Implement functional router guards (canActivate) and resolvers.", "Configure HTTP interceptors using provideHttpClient."],
        ["Use OnPush change detection strategy across all components.", "Avoid calling side effects directly inside computed signals."])
    add("accessible-aria-engine", "WCAG 2.2 AAA Accessibility Audit", "Frontend", "eye",
        "Audits and implements accessible UI components complying with WCAG 2.2 AAA guidelines and WAI-ARIA authoring practices.",
        ["Implement correct ARIA roles (role='dialog', role='tablist').", "Manage keyboard focus traps inside modal dialogs and flyout drawers.", "Ensure visible high-contrast focus rings and minimum 7:1 text contrast ratios.", "Provide screen reader live region announcements with aria-live='polite'."],
        ["Never use tabindex > 0; use 0 or -1 exclusively.", "Always provide aria-label or accessible names for icon buttons."])

    # Systems Programming (10)
    add("c-memory-safety", "C Memory Safety & Bounds Audit", "Systems", "shield-alert",
        "Audits C source code for buffer overflows, memory leaks, use-after-free, and pointer arithmetic defects.",
        ["Inspect all malloc, calloc, realloc, and free pairings.", "Replace unsafe functions with bounds-checked variants (strncpy, snprintf).", "Compile with AddressSanitizer (-fsanitize=address -g).", "Run Valgrind memcheck to verify zero memory leaks or uninitialized memory reads."],
        ["Always set freed pointers to NULL.", "Check array index bounds before dereferencing."])
    add("cpp20-modern-systems", "Modern C++20 Systems Engineering", "Systems", "cpu",
        "Engineers high-performance native systems in C++20 utilizing concepts, ranges, coroutines, and std::span.",
        ["Define compile-time type constraints with C++20 concepts.", "Use std::span and std::string_view for zero-allocation memory slicing.", "Implement asynchronous event loops using C++20 coroutines.", "Leverage std::ranges pipelines for expressive data transformations."],
        ["Follow Rule of Zero / Rule of Five for resource-managing classes.", "Prefer smart pointers (std::unique_ptr) over raw pointers."])
    add("rust-concurrency-tokio", "Rust Concurrency & Actor Systems", "Systems", "fast-forward",
        "Builds high-throughput multi-threaded systems in Rust with Tokio, channels, and lock-free data structures.",
        ["Design thread-safe shared state using Arc<Mutex<T>> or Arc<RwLock<T>>.", "Implement message-passing concurrency using tokio::sync::mpsc channels.", "Use atomic primitives (AtomicBool, AtomicUsize) with appropriate memory ordering.", "Structure worker actor loops with cancellation tokens."],
        ["Minimize mutex lock duration; never hold locks across await boundaries.", "Prefer channels over shared mutable state whenever possible."])
    add("go-concurrency-patterns", "Go Goroutine & Channel Patterns", "Systems", "git-pull-request",
        "Implements robust concurrency pipelines in Go using worker pools, fan-in/fan-out, and context cancellation.",
        ["Construct bounded worker pools to prevent unbounded goroutine proliferation.", "Implement select loops with time.After or ctx.Done() timeouts.", "Use sync.WaitGroup and errgroup.Group for coordinated parallel task completion.", "Manage synchronization with sync.Pool and sync.Once."],
        ["Always pass context.Context as the first argument in concurrent functions.", "Ensure channels are closed by the sender, never the receiver."])
    add("simd-vectorization", "SIMD Vectorization & Optimization", "Systems", "zap",
        "Optimizes numerical and string processing algorithms using CPU SIMD intrinsics (AVX2, AVX-512, ARM NEON).",
        ["Detect hardware CPU SIMD features at runtime using cpuid.", "Vectorize loops using AVX2 __m256i or ARM NEON v128 intrinsics.", "Handle memory alignment for 32-byte SIMD loads.", "Provide clean scalar fallback implementations for unsupported hardware."],
        ["Benchmark with high-resolution timers to verify speedup factor.", "Watch out for unaligned load penalties on older microarchitectures."])
    add("ebpf-kernel-tracing", "Linux eBPF Kernel Tracing & Observability", "Systems", "activity",
        "Develops lightweight Linux kernel probes and network packet filters using eBPF, BCC, or Aya.",
        ["Write eBPF C programs attaching to kprobes or XDP network hooks.", "Compile eBPF byte-code using clang -target bpf.", "Communicate between kernel space and user space using BPF maps.", "Extract syscall latency metrics and network throughput stats."],
        ["Keep eBPF programs strictly within verifier complexity limits.", "Never block or loop indefinitely inside kernel eBPF probes."])
    add("compiler-ast-parser", "Compiler AST & Bytecode Generator", "Systems", "file-code",
        "Designs lexers, recursive descent parsers, Abstract Syntax Trees (AST), and stack-based virtual machines.",
        ["Construct a tokenizing lexer with precise line/column location tracking.", "Implement recursive descent parser with Pratt precedence parsing.", "Generate structured AST nodes with pattern-matching evaluators.", "Compile AST into stack-based bytecode instructions with a virtual machine runner."],
        ["Produce clear compile-time syntax error messages.", "Prevent stack overflow on deeply nested expressions with recursion depth limits."])
    add("binary-reverse-engineering", "Binary Disassembly & Reverse Engineering", "Systems", "search",
        "Analyzes compiled PE, ELF, and Mach-O executables, extracting import tables, strings, and decompiled routines.",
        ["Inspect binary file headers, architecture, and section tables.", "Extract ASCII and UTF-16 strings to discover embedded configuration.", "Analyze exported symbols, dynamic dependencies, and import address tables (IAT).", "Disassemble entry points and key routines using Capstone or objdump."],
        ["Perform analysis in safe, isolated virtual sandbox environments.", "Check for packed sections with high Shannon entropy."])
    add("cross-platform-native-ffi", "Foreign Function Interface (FFI)", "Systems", "link",
        "Builds high-performance native C/Rust dynamic libraries (.so, .dll) callable from Python, Node.js, and Go.",
        ["Export C-compatible ABI symbols using extern \"C\".", "Define type-safe ctypes or cffi wrappers in Python.", "Implement Node.js native addons using Node-API (N-API).", "Manage cross-language memory ownership and deallocation cleanly."],
        ["Never let C++ or Rust exceptions cross FFI boundaries.", "Pin data buffers in garbage-collected languages before passing pointers."])
    add("linux-daemon-systemd", "Linux Systemd Daemon Engineering", "Systems", "terminal",
        "Packages and manages resilient Linux background daemons with systemd unit files, watchdog timers, and cgroups.",
        ["Write systemd service unit file with User and Restart=always.", "Implement sd_notify ready notification and watchdog pinging.", "Configure resource limits (MemoryMax, CPUQuota) and security sandboxing.", "Handle SIGTERM and SIGHUP for graceful shutdown."],
        ["Run services as non-root dedicated service users.", "Route daemon stdout/stderr cleanly to systemd journald."])

    # DevOps & Infrastructure (10)
    add("docker-multistage-builds", "Docker Multi-Stage Build Optimization", "DevOps", "package",
        "Constructs minimal, secure production Docker container images using multi-stage builds and non-root users.",
        ["Separate build environment from lean runtime image (Alpine, distroless).", "Leverage BuildKit cache mounts for package managers.", "Create dedicated non-root application user.", "Define strict HEALTHCHECK instructions and minimal entrypoints."],
        ["Never store secrets or private keys inside image layers.", "Scan final images for CVE vulnerabilities with Trivy."])
    add("kubernetes-helm-charts", "Kubernetes Helm Deployment", "DevOps", "box",
        "Designs parameterized Helm charts, Kubernetes Deployments, Services, Ingress, and Horizontal Pod Autoscalers.",
        ["Structure Helm chart directory with Chart.yaml and values.yaml.", "Configure Deployment with readiness and liveness HTTP probes.", "Define Service and Ingress with TLS certificate annotations.", "Setup Horizontal Pod Autoscaler based on CPU and memory metrics."],
        ["Set explicit memory and CPU requests/limits.", "Use PodDisruptionBudgets to maintain high availability."])
    add("github-actions-cicd", "GitHub Actions CI/CD Automation", "DevOps", "git-branch",
        "Builds enterprise GitHub Actions workflows for automated testing, linting, matrix builds, and deployment releases.",
        ["Define workflow triggers on push, pull_request, and release tags.", "Implement matrix testing across multiple OS and runtime versions.", "Cache package manager dependencies for sub-minute builds.", "Configure GitHub environments with deployment protection rules and OIDC auth."],
        ["Pin third-party GitHub actions to full commit SHAs.", "Enforce secret masking to avoid credential leaks in workflow logs."])
    add("terraform-iac-cloud", "Terraform Infrastructure as Code (IaC)", "DevOps", "cloud",
        "Provisions reproducible multi-cloud infrastructure with Terraform modules, remote state locking, and tfvars.",
        ["Structure modular Terraform directories.", "Configure remote backend in S3/GCS with DynamoDB state locking.", "Define input variables with type constraints and validation rules.", "Run terraform plan with automated diff review."],
        ["Never commit .tfstate files or sensitive variables to version control.", "Use terraform fmt and tflint in pre-commit hooks."])
    add("prometheus-grafana-telemetry", "Prometheus & Grafana Telemetry", "DevOps", "trending-up",
        "Instruments services with Prometheus metrics, OpenTelemetry traces, and creates real-time Grafana dashboards.",
        ["Expose /metrics endpoint with standard Prometheus metrics.", "Implement RED method (Rate, Errors, Duration) metrics.", "Configure Prometheus scraping jobs and Alertmanager alerting rules.", "Design interactive Grafana dashboard JSON models."],
        ["Keep label cardinality low to avoid Prometheus memory spikes.", "Establish clear SLOs and alert on burn rate."])
    add("nginx-tuning-loadbalancer", "Nginx High-Concurrency Tuning", "DevOps", "sliders",
        "Optimizes Nginx reverse proxy performance for 100k+ concurrent connections with HTTP/2 and caching.",
        ["Configure worker_processes auto and worker_connections 65535.", "Enable keepalive_timeout and sendfile for fast static delivery.", "Setup SSL/TLS session caching, modern cipher suites, and OCSP stapling.", "Configure upstream keepalive pools and proxy_cache."],
        ["Tune Linux sysctl network parameters (somaxconn).", "Rate limit aggressive traffic using limit_req_zone."])
    add("ansible-server-automation", "Ansible Automated Server Provisioning", "DevOps", "terminal",
        "Automates Linux server configuration, security hardening, and package deployments using Ansible playbooks.",
        ["Write idempotent Ansible tasks using standard modules.", "Structure configurations into reusable Ansible Roles.", "Encrypt sensitive credentials using Ansible Vault.", "Test playbooks in local ephemeral containers using Molecule."],
        ["Always test playbooks with --check flag before running in production.", "Ensure tasks are fully idempotent; re-running yields zero changes."])
    add("cloudflare-workers-edge", "Cloudflare Workers & Edge Compute", "DevOps", "globe",
        "Deploys serverless edge computing handlers with Cloudflare Workers, KV store, and Durable Objects.",
        ["Implement Worker fetch event handlers for low-latency geo-routing.", "Cache dynamic API responses at the edge using Cache API and KV.", "Use Durable Objects for strongly consistent edge state coordination.", "Configure Wrangler CLI deployments and secret bindings."],
        ["Respect CPU execution time limits per request on edge runtimes.", "Sanitize edge request headers before passing to origin servers."])
    add("argocd-gitops-pipeline", "ArgoCD GitOps Continuous Delivery", "DevOps", "repeat",
        "Implements declarative GitOps continuous delivery with ArgoCD, syncing Kubernetes clusters from Git repositories.",
        ["Define ArgoCD Application and ApplicationSet CRDs.", "Configure automated sync policies with self-healing and prune enabled.", "Implement sync waves and resource hooks for ordered database migrations.", "Monitor sync status and setup webhook notifications for drift."],
        ["Keep application source code and deployment manifests in separate git repositories.", "Use Kustomize overlays for multi-environment variations."])
    add("chaos-engineering-gremlin", "Chaos Engineering & Resilience", "DevOps", "alert-triangle",
        "Injects controlled network latency, packet loss, pod failures, and resource exhaustion using Chaos Mesh or Litmus.",
        ["Formulate steady-state hypothesis before introducing chaos experiments.", "Inject network latency and packet corruption between microservices.", "Simulate random pod termination and node drain scenarios.", "Verify automatic circuit breaker tripping and failover mechanisms."],
        ["Always have an automated emergency rollback switch for all chaos experiments.", "Run chaos experiments during working hours with monitoring on high alert."])

    # Database & Data Engineering (10)
    add("postgres-perf-tuning", "PostgreSQL Query & Index Tuning", "Database", "database",
        "Analyzes PostgreSQL query plans with EXPLAIN ANALYZE, creates optimal composite/BRIN indexes, and tunes autovacuum.",
        ["Execute EXPLAIN (ANALYZE, BUFFERS) to identify sequential scans and costly joins.", "Design B-Tree, GIN, and BRIN indexes.", "Tune postgresql.conf parameters (shared_buffers, work_mem).", "Configure autovacuum aggressiveness to prevent table bloat."],
        ["Never create redundant indexes; they penalize write throughput.", "Use pg_stat_statements to track top queries by total execution time."])
    add("redis-cache-strategies", "Redis Caching & Pub/Sub Patterns", "Database", "layers",
        "Implements high-speed caching architectures using Redis: Cache-Aside, Write-Through, Redis Streams, and Bitmaps.",
        ["Implement Cache-Aside pattern with deterministic TTL and stampede protection.", "Configure Redis memory eviction policies (volatile-lru).", "Use Redis pipelining and Lua scripts for atomic multi-key operations.", "Build reliable message queues with Redis Streams and consumer groups."],
        ["Set TTL on all cache keys to prevent memory saturation.", "Use Redis Sentinel or Redis Cluster for high availability."])
    add("mongodb-aggregation-sharding", "MongoDB Aggregation & Sharding", "Database", "archive",
        "Builds complex MongoDB aggregation pipelines, shard keys, and compound index strategies for high-volume document storage.",
        ["Design multi-stage aggregation pipelines ($match, $project, $lookup, $facet).", "Select optimal shard key cardinality for balanced data distribution.", "Implement time-series collections with automatic bucket compression.", "Run explain('executionStats') to verify index usage."],
        ["Place $match and $sort stages as early as possible in pipelines.", "Avoid unbound arrays inside single documents to prevent the 16MB document limit."])
    add("prisma-drizzle-orm", "Type-Safe ORM (Prisma & Drizzle)", "Database", "code",
        "Designs type-safe database schemas, relations, and automated migration scripts using Prisma and Drizzle ORM.",
        ["Define normalized relational schema models with foreign keys.", "Generate TypeScript types reflecting exact database schemas.", "Write zero-downtime database migration scripts.", "Perform transactional queries with connection pooling."],
        ["Avoid fetching unnecessary fields; use explicit select projections.", "Review generated SQL queries to ensure no unexpected full-table scans."])
    add("pgvector-vector-search", "pgvector Vector Database Search", "Database", "search",
        "Stores and queries high-dimensional embeddings using pgvector, HNSW, and IVFFlat cosine similarity indexes.",
        ["Enable pgvector extension on PostgreSQL.", "Create tables with vector(1536) embedding columns.", "Build HNSW index for sub-10ms nearest neighbor search.", "Write SQL queries computing cosine similarity (<=>) and L2 distance (<->)."],
        ["Benchmark recall vs latency trade-off with HNSW m and ef_construction parameters.", "Batch insert embeddings inside transactions for high ingestion speed."])
    add("timescaledb-timeseries", "TimescaleDB Time-Series Engine", "Database", "clock",
        "Optimizes financial and IoT time-series data using TimescaleDB hypertables, continuous aggregates, and compression.",
        ["Convert standard PostgreSQL tables to TimescaleDB hypertables.", "Create continuous aggregates with automatic materialized view refreshing.", "Enable native columnar compression policies for historic data.", "Implement data retention policies to automatically drop obsolete hypertable chunks."],
        ["Ensure primary keys include the time column for hypertable partitioning.", "Query using time_bucket() for fast temporal interval rollups."])
    add("elasticsearch-fulltext", "Elasticsearch Search & Indexing", "Database", "search",
        "Designs Elasticsearch cluster index mappings, custom tokenizers, fuzzy search queries, and synonym analyzers.",
        ["Define index mappings with appropriate text, keyword, and numeric datatypes.", "Configure custom analyzers with edge_ngram, lowercase, and stemmer filters.", "Build multi_match queries with cross-fields and fuzziness options.", "Implement index lifecycle management (ILM) for data tiering."],
        ["Use keyword types for exact matching, filtering, and aggregations.", "Avoid unbounded wildcards (*query*) that cause cluster performance degradation."])
    add("snowflake-data-warehouse", "Snowflake Data Warehousing", "Database", "cloud",
        "Architects analytical data pipelines on Snowflake with virtual warehouses, clustering keys, and zero-copy cloning.",
        ["Design star/snowflake schemas with fact and dimension tables.", "Configure automatic micro-partitioning with clustering keys.", "Use Snowflake zero-copy cloning for rapid dev/test environment creation.", "Implement Snowpipe for automated streaming data ingestion."],
        ["Suspend virtual warehouses automatically when idle to minimize credit consumption.", "Query metadata views to monitor expensive queries."])
    add("apache-spark-etl", "Apache Spark Big Data ETL", "Database", "cpu",
        "Builds distributed PySpark and Scala data pipelines for processing multi-terabyte datasets across clusters.",
        ["Initialize SparkSession with optimal executor memory and core configurations.", "Read and write data in columnar Parquet format with Snappy compression.", "Implement DataFrame transformations, window functions, and aggregations.", "Optimize distributed joins using broadcast joins for smaller lookup tables."],
        ["Avoid using collect() on large datasets to prevent driver OutOfMemory crashes.", "Tune spark.sql.shuffle.partitions according to dataset volume."])
    add("database-migration-rollback", "Zero-Downtime Database Migration", "Database", "refresh-cw",
        "Plans and executes zero-downtime database schema migrations using expand-contract patterns and backward-compatible steps.",
        ["Step 1: Expand - add new column or table without breaking existing application code.", "Step 2: Dual-write - write to both old and new schema fields simultaneously.", "Step 3: Backfill - migrate historical data in asynchronous batches.", "Step 4: Contract - point reads to new schema and safely drop legacy column."],
        ["Always test rollback scripts in staging before executing production migrations.", "Never perform long-running table locks during peak traffic hours."])

    # AI & Machine Learning (10)
    add("pytorch-deep-learning", "PyTorch Model Training & Inference", "AI/ML", "cpu",
        "Constructs custom neural network architectures in PyTorch with GPU CUDA acceleration, mixed precision, and checkpoints.",
        ["Define torch.nn.Module classes with forward pass and custom layer definitions.", "Implement training loop with torch.cuda.amp.autocast for FP16 mixed precision.", "Configure optimizers (AdamW), learning rate schedulers, and gradient clipping.", "Export trained models to TorchScript and ONNX for production serving."],
        ["Always call model.eval() and with torch.no_grad(): during inference.", "Pin memory and use num_workers > 0 on DataLoader for fast GPU data feeding."])
    add("huggingface-transformers", "HuggingFace Transformers Pipeline", "AI/ML", "share-2",
        "Integrates pretrained HuggingFace NLP and Vision models for tokenization, text classification, and embedding extraction.",
        ["Load tokenizers and models with AutoTokenizer and AutoModel.", "Tokenize input text batches with padding, truncation, and return_tensors='pt'.", "Execute model forward pass and extract logits or hidden state embeddings.", "Deploy models with HuggingFace text-generation-inference (TGI) or vLLM."],
        ["Match tokenizer vocabulary exactly to the pretrained model architecture.", "Use FlashAttention-2 to dramatically speed up transformer attention computation."])
    add("rag-architecture-langchain", "Retrieval-Augmented Generation (RAG)", "AI/ML", "database",
        "Builds production RAG systems with document chunking, hybrid search (BM25 + Dense vector), and reranking.",
        ["Implement recursive character text splitting with appropriate token overlap.", "Generate dense embeddings and index into a vector database.", "Implement hybrid retrieval combining BM25 keyword search with semantic vectors.", "Apply cross-encoder rerankers (Cohere, BGE) to prioritize top-k relevant context."],
        ["Inspect retrieved chunks for quality before stuffing into the LLM context.", "Add source document attribution and page citations to agent answers."])
    add("lora-qlora-finetuning", "LoRA / QLoRA Parameter-Efficient Fine-Tuning", "AI/ML", "sliders",
        "Fine-tunes Large Language Models using PEFT, LoRA, and 4-bit QLoRA on domain-specific datasets.",
        ["Format training data into standardized instruction-response JSONL pairs.", "Load base model in 4-bit precision using bitsandbytes.", "Attach LoRA adapters with target_modules=['q_proj', 'v_proj'] and lora_rank r=16.", "Train using HuggingFace SFTTrainer with gradient accumulation and checkpointing."],
        ["Monitor validation loss closely to avoid overfitting and catastrophic forgetting.", "Merge LoRA adapter weights back into base model for high-throughput serving."])
    add("onnx-runtime-optimization", "ONNX Model Conversion & TensorRT", "AI/ML", "fast-forward",
        "Converts PyTorch and TensorFlow models to ONNX and optimizes inference latency with ONNX Runtime and TensorRT.",
        ["Export PyTorch models using torch.onnx.export with dynamic axes.", "Verify exported ONNX graph with onnx.checker.check_model.", "Optimize operator fusion and constant folding using onnxoptimizer.", "Run inference with OnnxRuntime InferenceSession using CUDAExecutionProvider."],
        ["Profile layer latencies to identify unsupported or slow operations.", "Quantize FP32 models to INT8 using ONNX dynamic quantization for 2-4x speedup."])
    add("model-quantization-gguf", "GGUF Quantization & Llama.cpp", "AI/ML", "package",
        "Quantizes open-source LLMs to GGUF format (Q4_K_M, Q8_0) for fast CPU/Metal/CUDA inference via llama.cpp.",
        ["Convert HuggingFace safetensors weights to high-precision GGUF format.", "Apply quantization algorithms (k-quants: Q4_K_M) with llama-quantize.", "Benchmark tokens-per-second generation speed and VRAM consumption.", "Serve quantized models using llama.cpp HTTP server with OpenAI API compatibility."],
        ["Select Q4_K_M for the optimal balance between perplexity retention and speed.", "Offload maximum layers to GPU with -ngl flag."])
    add("vector-clustering-kmeans", "Vector Embedding Clustering & Topic Modeling", "AI/ML", "pie-chart",
        "Discovers semantic themes across large text corpuses using UMAP dimension reduction and HDBSCAN / K-Means clustering.",
        ["Generate dense embeddings for input documents using modern embedding models.", "Reduce high-dimensional vector space using UMAP.", "Apply HDBSCAN clustering to detect organic semantic topic density.", "Extract top representative TF-IDF keywords for each discovered cluster label."],
        ["Filter out cluster noise points before synthesizing topic names.", "Visualize clusters in 2D scatter plots for stakeholder inspection."])
    add("eval-guardrails-llm", "LLM Evaluation & Safety Guardrails", "AI/ML", "shield-check",
        "Builds automated LLM evaluation harnesses measuring factual accuracy, hallucination rate, and prompt injection defense.",
        ["Implement prompt injection and jailbreak detection filters with NeMo Guardrails or regex.", "Measure RAG faithfulness and answer relevance using Ragas metrics.", "Run benchmark evaluation suites comparing output against gold-standard test datasets.", "Log model decisions, inputs, and safety scores to an evaluation dashboard."],
        ["Never send raw unvalidated user input directly into internal system prompts.", "Track cost, token consumption, and response latency across model versions."])
    add("agentic-workflow-langgraph", "Multi-Agent Systems & LangGraph", "AI/ML", "git-merge",
        "Constructs cyclical multi-agent state machines with human-in-the-loop review, branching, and tool calling.",
        ["Define state schema typed dictionary holding conversation messages and artifacts.", "Implement agent worker nodes (Researcher, Coder, Reviewer, Tester).", "Configure conditional routing edges based on agent tool_calls or finish status.", "Add persistent checkpoint memory for pausing and resuming state transitions."],
        ["Set maximum iteration limits on agent cycles to prevent infinite execution loops.", "Keep individual agent worker prompts focused on single specific duties."])
    add("audio-whisper-pipeline", "Speech-to-Text & Audio Processing", "AI/ML", "mic",
        "Transcribes and timestamps multi-lingual audio recordings using OpenAI Whisper, Silero VAD, and FFmpeg.",
        ["Preprocess audio streams (resample to 16kHz mono) using FFmpeg.", "Apply Silero VAD to strip silence and split chunks.", "Execute transcription using faster-whisper with beam search and word-level timestamps.", "Generate subtitle files (.srt, .vtt) and formatted transcripts with speaker labels."],
        ["Use faster-whisper for 4x faster transcription than vanilla Whisper.", "Handle background noise and overlapping speech gracefully."])

    # Testing, Security & Polyglot (10)
    add("pytest-fixtures-mocking", "Pytest Fixtures & Parametrized Testing", "Testing", "check-circle",
        "Designs comprehensive automated test suites using Pytest fixtures, mock patches, and coverage analysis.",
        ["Define modular Pytest fixtures with appropriate scope (session, module, function).", "Implement @pytest.mark.parametrize for exhaustive input boundary testing.", "Mock external HTTP APIs and database calls using unittest.mock or pytest-mock.", "Enforce code coverage thresholds (>90%) with pytest-cov."],
        ["Keep tests isolated; each test must pass independently in any order.", "Never depend on live external network connections in unit tests."])
    add("playwright-e2e-automation", "Playwright End-to-End Testing", "Testing", "play",
        "Builds resilient cross-browser automated E2E tests using Playwright, Page Object Model, and visual regression.",
        ["Structure tests using Page Object Model (POM) classes.", "Locate elements by accessible user-facing locators (getByRole, getByText).", "Execute parallel test runs across Chromium, Firefox, and WebKit.", "Capture trace files, screenshots, and videos on test failure for diagnosis."],
        ["Avoid hardcoded sleep calls; rely on Playwright automatic waiting.", "Isolate test state with clean browser contexts per test."])
    add("k6-load-testing", "k6 Performance & Load Testing", "Testing", "activity",
        "Constructs distributed HTTP and WebSocket load tests in k6 with virtual users (VUs) and SLA thresholds.",
        ["Write k6 load test scripts with realistic user journey scenarios and think times.", "Define performance thresholds (p95 latency < 200ms, error rate < 1%).", "Ramp up virtual users across stages (smoke, load, stress, spike tests).", "Export execution metrics to Prometheus/Grafana or HTML summary reports."],
        ["Warm up server caches and connections before initiating peak stress tests.", "Distribute test agents across regions to simulate geographic traffic."])
    add("owasp-top10-audit", "OWASP Top 10 Security Audit", "Security", "shield-alert",
        "Performs exhaustive automated vulnerability audits against the OWASP Top 10 security risks.",
        ["Inspect endpoints for Broken Access Control (BOLA/IDOR) and missing permission checks.", "Audit database queries for SQL injection and parameterization vulnerabilities.", "Check authentication routines for credential stuffing and insecure password hashing.", "Verify encryption of sensitive data in transit (TLS) and at rest (AES-256)."],
        ["Adopt defense-in-depth principles across every application layer.", "Always validate and sanitize untrusted input on the server side."])
    add("jwt-oauth2-hardening", "OAuth2 & JWT Security Hardening", "Security", "key",
        "Hardens JWT token signing, asymmetric RS256/ES256 verification, token revocation lists, and OAuth2 scopes.",
        ["Sign tokens using asymmetric private keys (RS256 or EdDSA) instead of symmetric secrets.", "Validate claims (iss, aud, exp, nbf) strictly on every incoming request.", "Implement short-lived access tokens (15m) paired with rotating refresh tokens.", "Maintain a distributed Redis token revocation blacklist for immediate session termination."],
        ["Never store sensitive user details (passwords, PII) in JWT payload claims.", "Use httpOnly, Secure, SameSite=Strict cookies to store web tokens."])
    add("csrf-csp-hardening", "CORS & Content Security Policy (CSP)", "Security", "lock",
        "Configures strict HTTP security headers including Content-Security-Policy, CORS origins, and anti-CSRF tokens.",
        ["Define strict CSP headers eliminating unsafe-inline and unsafe-eval script execution.", "Configure CORS with explicit origin whitelists, allowed methods, and max_age.", "Add double-submit cookie or encrypted anti-CSRF token verification on state-changing POST requests.", "Enable Strict-Transport-Security (HSTS), X-Content-Type-Options: nosniff, and X-Frame-Options."],
        ["Never configure Access-Control-Allow-Origin: * alongside Allow-Credentials: true.", "Test CSP policy in report-only mode before strictly enforcing."])
    add("mutation-testing-cosmic", "Mutation Testing & Test Quality", "Testing", "target",
        "Measures true test suite efficacy by injecting code mutations (mutmut, Stryker) and verifying test killing.",
        ["Run mutation testing tools against core business logic files.", "Analyze surviving mutants to discover unexercised edge cases in tests.", "Write targeted unit test assertions to kill surviving code mutants.", "Achieve high mutation score (>85%) on critical financial and security logic."],
        ["Focus mutation testing on high-value domain packages rather than boilerplate.", "Exclude autogenerated files and schema definitions from mutation runs."])
    add("sast-codeql-scanner", "Static Application Security Testing (SAST)", "Security", "search",
        "Scans source code for security vulnerabilities, secrets, and dangerous APIs using Semgrep and CodeQL.",
        ["Define custom Semgrep YAML rules detecting insecure internal patterns.", "Run CodeQL queries across codebase to detect data-flow taint vulnerabilities.", "Scan git history for leaked credentials and API tokens using Gitleaks.", "Integrate SAST scanning into pre-commit hooks and CI pipelines."],
        ["Triage and suppress known false positives with documented justification.", "Block pull requests containing high or critical severity SAST findings."])
    add("polyglot-runner-engine", "Polyglot Runtime & Compiler Harness", "Systems", "terminal",
        "Compiles, runs, and monitors multi-language snippets in Python, TypeScript, C, C++, and Java with resource limits.",
        ["Detect target programming language and locate system compiler/interpreter.", "Compile native code with optimization and security flags (-O2 -Wall).", "Execute compiled binary in an isolated subprocess with strict memory and CPU timeouts.", "Capture and format stdout, stderr, and return codes into structured JSON outputs."],
        ["Enforce timeout limits to terminate infinite loops automatically.", "Sanitize file paths and shell arguments to prevent command injection."])
    add("ast-refactoring-codemod", "AST-Based Automated Code Refactoring", "Refactoring", "sparkles",
        "Performs automated, large-scale codebase migrations and refactorings using Abstract Syntax Tree (AST) codemods.",
        ["Parse source code into AST using jscodeshift (JS/TS) or LibCST (Python).", "Traverse AST nodes matching target deprecated API patterns.", "Transform matched nodes into modern idiomatic constructs surgically.", "Re-serialize AST back into source code preserving comments and indentation formatting."],
        ["Run comprehensive test suites before and after codemod execution.", "Commit codemods in distinct, reviewable single-purpose pull requests."])

    return skills
