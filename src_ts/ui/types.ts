/**
 * GemCode IDE - TypeScript Core Interface Definitions
 */

export type ModelId =
  | "gemini-4-argon"
  | "gemini-4-carbon"
  | "gemini-4-hydrogen"
  | "gemini-3.8-flash"
  | "gemini-3.6-flash"
  | "gemini-3.5-flash"
  | "gemini-3-flash-preview"
  | "gemini-3.5-flash-lite"
  | "gemini-3.1-flash-lite"
  | "gemini-2.5-flash"
  | "gemini-flash-lite-latest"
  | "gemini-flash-latest"
  | "gemini-3.1-pro-preview"
  | "gemini-pro-latest"
  | "combo/smart-3tier"
  | "combo/free-unlimited"
  | "combo/round-robin"
  | "combo/local-first"
  | (string & {});

export type ProviderType = "gemini_api" | "ollama" | "router";

export type QuotaStatus = "online" | "rate_limited" | "billing_required" | "high_demand" | "unavailable";

export type InspectorTabType = "artifacts" | "editor" | "terminal" | "preview" | "problems";

export type ActivityPanelType = "projects" | "explorer" | "search" | "git" | "rules" | "specs" | "skills" | "mcp" | "router" | "sessions" | "settings";

export interface QuotaModelInfo {
  id: string;
  title: string;
  type: string;
  status: QuotaStatus;
  code: number;
  latency_ms?: number;
  label: string;
  details: string;
}

export interface AppConfig {
  provider: ProviderType;
  model: ModelId;
  thinking_budget: number;
  max_output_tokens?: number;
  max_steps?: number;
  command_timeout_seconds?: number;
  api_timeout_seconds?: number;
  temperature: number;
  strict_grounding?: boolean;
  fallback_models?: string;
  gemini_base_url?: string;
  gemini_api_key?: string;
  workspace_dir?: string;
  restore_last_workspace?: boolean;
  auto_approve_commands: boolean;
  auto_approve_file_edits: boolean;
  execution_policy?: "request-review" | "default" | "auto" | "turbo";
  theme: "dark" | "light" | "system";
  matte_accent?: "slate" | "sage" | "indigo" | "terracotta" | "ocean";
  contrast?: "default" | "strong";
  ui_font?: string;
  ui_font_size?: number;
  conversation_steps?: number;
  notify_sound?: boolean;
  notify_desktop?: boolean;
  custom_system_prompt?: string;
  editor_fontsize?: number;
  editor_wordwrap?: boolean;
  editor_minimap?: boolean;
  hidden_projects?: string[];
  port: number;
  host: string;
  language: "id" | "en" | "zh" | "ja";
  auto_bypass_429?: boolean;
  rtk_enabled?: boolean;
  rtk_max_tool_chars?: number;
  credit_saver_mode?: "off" | "balanced" | "ultra";
  free_only_mode?: boolean;
  daily_budget_usd?: number;
  smart_tier_downgrade?: boolean;
  router_default_combo?: string;
  router_require_key?: boolean;
  outbound_proxy?: string;
  recent_workspaces?: string[];
  ollama_endpoint?: string;
  ollama_model?: string;
}

export interface ArtifactItem {
  id: string;
  filePath: string;
  action: "modify" | "create" | "delete";
  originalContent: string;
  newContent: string;
  timestamp: number;
  accepted?: boolean;
}

export interface DiagnosticItem {
  file: string;
  line: number;
  column: number;
  severity: "error" | "warning" | "info";
  message: string;
  source?: string;
}

export interface SessionItem {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messageCount: number;
}

export interface ToolCallDeclaration {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
}

export interface ToolExecutionEvent {
  id: string;
  name: string;
  args: Record<string, unknown>;
  output?: string;
  status: "running" | "completed" | "error";
  duration_ms?: number;
}
