/**
 * GemCode IDE - Reactive Controller
 * Solid AMOLED Pure Black Theme (#000000)
 * Features:
 * 1. @ File & Symbol Mentions (Autocomplete with keyboard navigation)
 * 2. Multi-Session Chat History & Persistence (/api/sessions)
 * 4. Interactive Monaco Side-by-Side Diff Editor with Accept & Revert (/api/revert-diff)
 * 5. Full Interactive ConPTY Terminal (xterm.js + WebSocket ConPTY stream)
 * 6. Autonomous Test-and-Repair Engine (Self-healing iterative loop)
 */

let appState = {
  config: {},
  workspace: "",
  gitBranch: "main",
  isRunning: false,
  isRepairing: false,
  steeringQueueCount: 0,
  activeTab: "artifacts",
  activeSidePanel: "projects",
  projects: [],
  collapsedProjects: new Set(),
  artifacts: [],
  selectedArtifactIndex: -1,
  currentFile: null,
  currentMsgElement: null,
  currentThinkingElement: null,
  currentThinkingContent: "",
  currentTextContent: "",
  activeTools: {},
  terminalHistory: [],
  terminalHistoryIndex: -1,
  monacoEditorInstance: null,
  monacoDiffEditorInstance: null,
  renderSideBySide: true,
  workspaceFiles: [],
  sessions: [],
  activeSessionId: null,
  mentionActiveIndex: 0,
  mentionMatches: [],
  xtermInstance: null,
  xtermFitAddon: null,
  xtermWs: null,
  currentRepairCard: null,
  quotaAutoReloadEnabled: false,
  quotaCountdown: 60,
  quotaTimer: null,
  quotaData: null,
  openTabs: [],
  activeTabIndex: -1,
  terminals: [],
  activeTermId: null,
  nextTermId: 1,
  currentCheckpointId: null,
  canUndo: false,
  undoCount: 0,
  sessionTokens: { input: 0, output: 0, total: 0, exact: false, baseInput: 0, baseOutput: 0 },
  pendingImages: [],
  previewUrl: "/preview/index.html",
  previewMode: "desktop",
  language: "id",
  diagnostics: [],
  diagnosticsFile: null,
  inlineDiffDecorations: [],
  inlineDiffOriginalCode: "",
  inlineDiffRange: null,
  inlineEditInsertedRange: null,
  diagnosticsDebounceTimer: null,
  fileTree: null,
  emptyMonacoModel: null,
  markdownRafId: null,
  pendingMarkdownTarget: null
};

function getIdeSessionToken() {
  const meta = document.querySelector('meta[name="gemcode-ide-token"]');
  return meta ? (meta.getAttribute("content") || "").trim() : "";
}

function withIdeTokenUrl(rawUrl) {
  const tok = getIdeSessionToken();
  if (!tok || !rawUrl) return rawUrl;
  try {
    const sep = rawUrl.includes("?") ? "&" : "?";
    return rawUrl.includes("token=") ? rawUrl : `${rawUrl}${sep}token=${encodeURIComponent(tok)}`;
  } catch (_) {
    return rawUrl;
  }
}

(function patchSameOriginIdeFetch() {
  if (typeof window === "undefined" || typeof window.fetch !== "function" || window.__gemcodeFetchPatched) return;
  window.__gemcodeFetchPatched = true;
  const origFetch = window.fetch.bind(window);
  window.fetch = function (input, init = undefined) {
    try {
      const tok = getIdeSessionToken();
      if (tok) {
        const rawUrl = typeof input === "string" ? input : (input && input.url) || "";
        const isApiOrPreview =
          rawUrl.startsWith("/api/") ||
          rawUrl.startsWith("/preview") ||
          (rawUrl.startsWith(window.location.origin) &&
            (rawUrl.slice(window.location.origin.length).startsWith("/api/") ||
             rawUrl.slice(window.location.origin.length).startsWith("/preview")));
        if (isApiOrPreview) {
          const nextInit = Object.assign({}, init || {});
          const headers = new Headers(nextInit.headers || (typeof input !== "string" && input && input.headers) || undefined);
          if (!headers.has("X-Ide-Token")) {
            headers.set("X-Ide-Token", tok);
          }
          nextInit.headers = headers;
          return origFetch(input, nextInit);
        }
      }
    } catch (_) {}
    return origFetch(input, init);
  };
})();

// =========================================================================
// INTERNATIONALIZATION (i18n) DICTIONARY: ID, EN, ZH, JA
// =========================================================================
const i18nTranslations = {
  id: {
    menu_file: "Berkas",
    menu_edit: "Edit",
    menu_view: "Tampilan",
    menu_git: "Git",
    menu_terminal: "Terminal",
    menu_help: "Bantuan",
    item_new_file: "Berkas Baru",
    item_new_folder: "Folder Baru",
    item_new_project: "Buat Proyek Baru...",
    item_open_workspace: "Buka Ruang Kerja...",
    item_save_file: "Simpan Berkas",
    item_settings: "Pengaturan",
    item_undo: "Batalkan",
    item_redo: "Ulangi",
    item_inline_ai: "Edit AI Inline",
    item_format_doc: "Format Dokumen",
    item_find_files: "Cari di Berkas",
    item_command_palette: "Palet Perintah",
    item_explorer: "Penjelajah Berkas",
    item_search: "Cari di Berkas",
    item_source_control: "Kontrol Versi",
    item_rules: "Aturan Workspace (.gemini)",
    item_sessions: "Riwayat Chat",
    item_editor: "Editor Kode",
    item_terminal: "Terminal Terintegrasi",
    item_git_changes: "Lihat Perubahan",
    item_git_ai_commit: "Buat Pesan Commit AI",
    item_git_commit_all: "Commit Semua Perubahan",
    item_git_init: "Inisialisasi Repositori Git",
    item_term_open: "Buka Terminal",
    item_term_clear: "Bersihkan Terminal",
    item_term_repair: "Perbaikan Otonom",
    act_projects: "Proyek & Sesi",
    act_explorer: "Penjelajah Berkas",
    act_search: "Cari di Berkas (Ctrl+Shift+F)",
    act_git: "Kontrol Versi (Ctrl+Shift+G)",
    act_rules: "Aturan Workspace (.gemini)",
    act_specs: "Pengembangan Berbasis Spesifikasi (.specs)",
    act_skills: "Keahlian & Alur Kerja Agent",
    act_mcp: "Agent Hooks & Server MCP",
    act_new_project: "Buat Proyek Baru",
    act_open_workspace: "Buka Ruang Kerja (Ctrl+O)",
    act_sessions: "Riwayat Chat (Sesi)",
    act_artifacts: "Artefak & Diff",
    act_terminal: "Terminal Terintegrasi",
    act_settings: "Pengaturan",
    heading_projects: "Proyek",
    heading_explorer: "Penjelajah Berkas",
    heading_search: "Cari di Berkas",
    heading_git: "Kontrol Versi",
    heading_rules: "Aturan Workspace",
    heading_specs: "Spesifikasi Fitur",
    heading_skills: "Keahlian Agent",
    heading_mcp: "Hooks & MCP",
    heading_sessions: "Riwayat Chat",
    heading_settings: "Pengaturan",
    settings_language: "Bahasa / Language",
    settings_language_desc: "Bahasa antarmuka dan respon utama asisten AI.",
    chat_placeholder: "Ketik instruksi, tempel screenshot (Ctrl+V), atau gunakan '@' untuk melampirkan berkas...",
    btn_send: "Kirim",
    btn_stop: "Stop",
    btn_new_chat: "Baru",
    btn_save_settings: "Simpan Pengaturan",
    status_idle: "Siap",
    status_working: "Sedang Bekerja...",
    search_workspace_title: "Cari di Workspace",
    search_zero_results: "0 hasil",
    search_in_files_ph: "Cari di dalam berkas...",
    search_include_ph: "Filter berkas (misal *.py, *.js)",
    search_type_query: "Ketik kata kunci dan tekan Enter untuk mencari",
    agent_label: "AGENT",
    btn_export: "Ekspor",
    btn_compact: "Ringkas",
    status_ready: "Siap",
    welcome_workspace: "Ruang Kerja:",
    quick_open: "Buka Cepat",
    quick_attach: "Lampirkan Konteks Kode",
    quick_repair: "Perbaikan Mandiri",
    quick_terminal: "Terminal Terintegrasi",
    btn_explore_codebase: "Eksplorasi Basis Kode",
    btn_check_runtimes: "Periksa Runtime",
    btn_attach_img: "Gambar",
    lbl_type_file: "Ketik @berkas",
    btn_import_web: "Impor Web",
    tab_diff_artifacts: "Diff & Artefak",
    tab_code_editor: "Kode",
    tab_terminal: "Terminal",
    tab_preview: "Pratinjau",
    diff_empty_title: "Belum ada diff dihasilkan",
    btn_accept: "Terima",
    btn_revert: "Kembalikan",
    btn_split: "Split",
    artifacts_zero: "Artefak (0)",
    diff_empty_desc: "Perubahan kode dan diff yang dibuat oleh AI akan muncul di sini dengan perbandingan berdampingan interaktif serta tombol Terima/Kembalikan.",
    starter_template_lbl: "Template Awal",
    tmpl_blank_title: "Proyek Kosong",
    tmpl_blank_desc: "Direktori bersih dengan README",
    filter_projects_ph: "Saring proyek & sesi...",
    explorer_empty_title: "Ruang Kerja Belum Dibuka",
    explorer_empty_desc: "Pilih proyek atau sesi dari panel Proyek, atau buka folder untuk mulai coding.",
    lbl_reasoning_trace: "Jejak Penalaran",
    lbl_execution_milestones: "Tahapan Eksekusi",
    lbl_thinking_in_progress: "Sedang bernalar...",
    lbl_thinking_done: "Selesai bernalar",
    lbl_tools_executed: "Alat Dijalankan",
    agent_reasoning: "Sedang bernalar...",
    agent_executing: "Sedang mengeksekusi...",
    dont_ask_again: "Jangan tampilkan lagi konfirmasi ini",
    hint_enter_send: "Enter kirim • Shift+Enter baris baru"
  },
  en: {
    menu_file: "File",
    menu_edit: "Edit",
    menu_view: "View",
    menu_git: "Git",
    menu_terminal: "Terminal",
    menu_help: "Help",
    item_new_file: "New File",
    item_new_folder: "New Folder",
    item_new_project: "Create New Project...",
    item_open_workspace: "Open Workspace...",
    item_save_file: "Save File",
    item_settings: "Settings",
    item_undo: "Undo",
    item_redo: "Redo",
    item_inline_ai: "Inline AI Edit",
    item_format_doc: "Format Document",
    item_find_files: "Find in Files",
    item_command_palette: "Command Palette",
    item_explorer: "File Explorer",
    item_search: "Search in Files",
    item_source_control: "Source Control",
    item_rules: "Workspace Rules (.gemini)",
    item_sessions: "Chat History",
    item_editor: "Code Editor",
    item_terminal: "Terminal",
    item_git_changes: "View Changes",
    item_git_ai_commit: "Generate Commit Message",
    item_git_commit_all: "Commit All Changes",
    item_git_init: "Initialize Git Repository",
    item_term_open: "Open Terminal",
    item_term_clear: "Clear Terminal",
    item_term_repair: "Autonomous Repair",
    act_projects: "Projects & Sessions",
    act_explorer: "Files Explorer",
    act_search: "Search in Files (Ctrl+Shift+F)",
    act_git: "Source Control (Ctrl+Shift+G)",
    act_rules: "Workspace Rules (.gemini)",
    act_specs: "Spec-Driven Dev (.specs)",
    act_skills: "Agent Skills & Workflows",
    act_mcp: "Agent Hooks & MCP Servers",
    act_new_project: "Create New Project",
    act_open_workspace: "Open Workspace (Ctrl+O)",
    act_sessions: "Chat History (Sessions)",
    act_artifacts: "Artifacts & Diffs",
    act_terminal: "Integrated Terminal",
    act_settings: "Settings",
    heading_projects: "Projects",
    heading_explorer: "Workspace Files",
    heading_search: "Search in Files",
    heading_git: "Source Control",
    heading_rules: "Workspace Rules",
    heading_specs: "Spec-Driven Dev",
    heading_skills: "Agent Skills",
    heading_mcp: "Agent Hooks & MCP",
    heading_sessions: "Chat History",
    heading_settings: "Settings",
    settings_language: "Language / Bahasa",
    settings_language_desc: "Interface language and AI assistant response language.",
    chat_placeholder: "Send an instruction, paste screenshot (Ctrl+V), or type '@' to attach files...",
    btn_send: "Send",
    btn_stop: "Stop",
    btn_new_chat: "New",
    btn_save_settings: "Save Settings",
    status_idle: "Idle",
    status_working: "Working...",
    search_workspace_title: "Search Workspace",
    search_zero_results: "0 results",
    search_in_files_ph: "Search in files...",
    search_include_ph: "Include files (e.g. *.py, *.js)",
    search_type_query: "Type query and press Enter to search",
    agent_label: "AGENT",
    btn_export: "Export",
    btn_compact: "Compact",
    status_ready: "Ready",
    welcome_workspace: "Workspace:",
    quick_open: "Quick Open",
    quick_attach: "Attach Code Context",
    quick_repair: "Autonomous Repair",
    quick_terminal: "Integrated Terminal",
    btn_explore_codebase: "Explore codebase",
    btn_check_runtimes: "Check runtimes",
    btn_attach_img: "Image",
    lbl_type_file: "Type @file",
    btn_import_web: "Import Web",
    tab_diff_artifacts: "Diff & Artifacts",
    tab_code_editor: "Code",
    tab_terminal: "Terminal",
    tab_preview: "Preview",
    diff_empty_title: "No diffs generated yet",
    btn_accept: "Accept",
    btn_revert: "Revert",
    btn_split: "Split",
    artifacts_zero: "Artifacts (0)",
    diff_empty_desc: "Code changes and diffs generated by the agent will appear here with interactive side-by-side comparison and Accept/Revert buttons.",
    starter_template_lbl: "Starter Template",
    tmpl_blank_title: "Blank Project",
    tmpl_blank_desc: "Clean directory with README",
    filter_projects_ph: "Filter projects & sessions...",
    explorer_empty_title: "No Workspace Opened",
    explorer_empty_desc: "Select a project or session from the Projects panel, or open a folder to start coding.",
    lbl_reasoning_trace: "Reasoning Trace",
    lbl_execution_milestones: "Execution Milestones",
    lbl_thinking_in_progress: "Reasoning...",
    lbl_thinking_done: "Reasoning completed",
    lbl_tools_executed: "Tools Executed",
    agent_reasoning: "Reasoning...",
    agent_executing: "Executing...",
    dont_ask_again: "Don't show this confirmation again",
    hint_enter_send: "Enter to send • Shift+Enter newline"
  },
  zh: {
    menu_file: "文件",
    menu_edit: "编辑",
    menu_view: "视图",
    menu_git: "Git",
    menu_terminal: "终端",
    menu_help: "帮助",
    item_new_file: "新建文件",
    item_new_folder: "新建文件夹",
    item_new_project: "创建新项目...",
    item_open_workspace: "打开工作区...",
    item_save_file: "保存文件",
    item_settings: "设置",
    item_undo: "撤销",
    item_redo: "重做",
    item_inline_ai: "内联 AI 编辑",
    item_format_doc: "格式化文档",
    item_find_files: "在文件中查找",
    item_command_palette: "命令面板",
    item_explorer: "文件资源管理器",
    item_search: "在文件中搜索",
    item_source_control: "源代码管理",
    item_rules: "工作区规则 (.gemini)",
    item_sessions: "聊天历史",
    item_editor: "代码编辑器",
    item_terminal: "集成终端",
    item_git_changes: "查看更改",
    item_git_ai_commit: "生成提交说明",
    item_git_commit_all: "提交所有更改",
    item_git_init: "初始化 Git 仓库",
    item_term_open: "打开终端",
    item_term_clear: "清除终端",
    item_term_repair: "自动修复",
    act_projects: "项目与会话",
    act_explorer: "文件资源管理器",
    act_search: "在文件中搜索 (Ctrl+Shift+F)",
    act_git: "源代码管理 (Ctrl+Shift+G)",
    act_rules: "工作区规则 (.gemini)",
    act_specs: "规范驱动开发 (.specs)",
    act_skills: "Agent 技能与工作流",
    act_mcp: "Agent Hooks 与 MCP 服务器",
    act_new_project: "创建新项目",
    act_open_workspace: "打开工作区 (Ctrl+O)",
    act_sessions: "聊天历史 (会话)",
    act_artifacts: "工件与差异对比",
    act_terminal: "集成终端",
    act_settings: "设置",
    heading_projects: "项目",
    heading_explorer: "工作区文件",
    heading_search: "文件搜索",
    heading_git: "源代码管理",
    heading_rules: "工作区规则",
    heading_specs: "规范驱动开发",
    heading_skills: "Agent 技能",
    heading_mcp: "Agent Hooks 与 MCP",
    heading_sessions: "聊天历史",
    heading_settings: "设置",
    settings_language: "语言 / Language",
    settings_language_desc: "界面显示语言与 AI 助手回答的首选语言。",
    chat_placeholder: "输入指令，粘贴截图 (Ctrl+V)，或输入 '@' 引用文件...",
    btn_send: "发送",
    btn_stop: "停止",
    btn_new_chat: "新建",
    btn_save_settings: "保存设置",
    status_idle: "空闲",
    status_working: "正在运行...",
    search_workspace_title: "搜索工作区",
    search_zero_results: "0 个结果",
    search_in_files_ph: "在文件中搜索...",
    search_include_ph: "包含文件（例如 *.py, *.js）",
    search_type_query: "输入查询内容并按 Enter 搜索",
    agent_label: "AGENT",
    btn_export: "导出",
    btn_compact: "压缩上下文",
    status_ready: "就绪",
    welcome_workspace: "工作区：",
    quick_open: "快速打开",
    quick_attach: "附加代码上下文",
    quick_repair: "自主修复",
    quick_terminal: "集成终端",
    btn_explore_codebase: "浏览代码库",
    btn_check_runtimes: "检查运行环境",
    btn_attach_img: "图片",
    lbl_type_file: "输入 @文件",
    btn_import_web: "导入网页计划",
    tab_diff_artifacts: "差异与工件",
    tab_code_editor: "代码",
    tab_terminal: "终端",
    tab_preview: "实时预览",
    diff_empty_title: "尚未生成差异",
    btn_accept: "接受",
    btn_revert: "还原",
    btn_split: "分屏",
    artifacts_zero: "工件 (0)",
    diff_empty_desc: "AI 代理生成的代码更改和差异将显示在此处，提供交互式左右对比及接受/还原按钮。",
    starter_template_lbl: "初学者模板",
    tmpl_blank_title: "空白项目",
    tmpl_blank_desc: "包含 README 的干净目录",
    filter_projects_ph: "过滤项目与会话...",
    explorer_empty_title: "未打开工作区",
    explorer_empty_desc: "从“项目”面板选择项目或会话，或打开文件夹开始编码。",
    lbl_reasoning_trace: "推理轨迹",
    lbl_execution_milestones: "执行里程碑",
    lbl_thinking_in_progress: "正在推理...",
    lbl_thinking_done: "推理完成",
    lbl_tools_executed: "已执行工具",
    agent_reasoning: "正在推理...",
    agent_executing: "正在执行...",
    dont_ask_again: "不再显示此确认框",
    hint_enter_send: "Enter 发送 • Shift+Enter 换行"
  },
  ja: {
    menu_file: "ファイル",
    menu_edit: "編集",
    menu_view: "表示",
    menu_git: "Git",
    menu_terminal: "ターミナル",
    menu_help: "ヘルプ",
    item_new_file: "新規ファイル",
    item_new_folder: "新規フォルダー",
    item_new_project: "新規プロジェクト作成...",
    item_open_workspace: "ワークスペースを開く...",
    item_save_file: "ファイル保存",
    item_settings: "設定",
    item_undo: "元に戻す",
    item_redo: "やり直し",
    item_inline_ai: "インラインAI編集",
    item_format_doc: "ドキュメント整形",
    item_find_files: "ファイル内検索",
    item_command_palette: "コマンドパレット",
    item_explorer: "ファイルエクスプローラー",
    item_search: "ファイル内検索",
    item_source_control: "ソース管理",
    item_rules: "ワークスペースルール (.gemini)",
    item_sessions: "チャット履歴",
    item_editor: "コードエディター",
    item_terminal: "統合ターミナル",
    item_git_changes: "変更を表示",
    item_git_ai_commit: "コミットメッセージ生成",
    item_git_commit_all: "すべての変更をコミット",
    item_git_init: "Gitリポジトリ初期化",
    item_term_open: "ターミナルを開く",
    item_term_clear: "ターミナル消去",
    item_term_repair: "自律修復",
    act_projects: "プロジェクトとセッション",
    act_explorer: "ファイルエクスプローラー",
    act_search: "ファイル内検索 (Ctrl+Shift+F)",
    act_git: "ソース管理 (Ctrl+Shift+G)",
    act_rules: "ワークスペースルール (.gemini)",
    act_specs: "仕様駆動開発 (.specs)",
    act_skills: "エージェントスキルとワークフロー",
    act_mcp: "Agent Hooks & MCPサーバー",
    act_new_project: "新規プロジェクト作成",
    act_open_workspace: "ワークスペースを開く (Ctrl+O)",
    act_sessions: "チャット履歴 (セッション)",
    act_artifacts: "成果物と差分",
    act_terminal: "統合ターミナル",
    act_settings: "設定",
    heading_projects: "プロジェクト",
    heading_explorer: "ワークスペースファイル",
    heading_search: "ファイル内検索",
    heading_git: "ソース管理",
    heading_rules: "ワークスペースルール",
    heading_specs: "仕様駆動開発",
    heading_skills: "エージェントスキル",
    heading_mcp: "Agent Hooks & MCP",
    heading_sessions: "チャット履歴",
    heading_settings: "設定",
    settings_language: "言語 / Language",
    settings_language_desc: "インターフェース表示言語とAIアシスタントの応答言語。",
    chat_placeholder: "指示を入力、スクリーンショット貼り付け (Ctrl+V)、または '@' でファイルを参照...",
    btn_send: "送信",
    btn_stop: "停止",
    btn_new_chat: "新規",
    btn_save_settings: "設定を保存",
    status_idle: "待機中",
    status_working: "実行中...",
    search_workspace_title: "ワークスペース検索",
    search_zero_results: "0 件の結果",
    search_in_files_ph: "ファイル内を検索...",
    search_include_ph: "対象ファイル（例: *.py, *.js）",
    search_type_query: "クエリを入力して Enter で検索",
    agent_label: "エージェント",
    btn_export: "エクスポート",
    btn_compact: "コンテキスト圧縮",
    status_ready: "準備完了",
    welcome_workspace: "ワークスペース:",
    quick_open: "クイックオープン",
    quick_attach: "コード文脈を添付",
    quick_repair: "自律テスト修復",
    quick_terminal: "統合ターミナル",
    btn_explore_codebase: "コードベース探索",
    btn_check_runtimes: "ランタイム環境確認",
    btn_attach_img: "画像",
    lbl_type_file: "@ファイルを入力",
    btn_import_web: "Web連携",
    tab_diff_artifacts: "差分と成果物",
    tab_code_editor: "コード",
    tab_terminal: "ターミナル",
    tab_preview: "プレビュー",
    diff_empty_title: "生成された差分はまだありません",
    btn_accept: "適用",
    btn_revert: "元に戻す",
    btn_split: "分割表示",
    artifacts_zero: "成果物 (0)",
    diff_empty_desc: "エージェントによって生成されたコードの変更と差分がここに表示され、左右比較プレビューと適用/差し戻しボタンが利用できます。",
    starter_template_lbl: "スターターテンプレート",
    tmpl_blank_title: "空のプロジェクト",
    tmpl_blank_desc: "README付きのクリーンなディレクトリ",
    filter_projects_ph: "プロジェクトとセッションを検索...",
    explorer_empty_title: "ワークスペースが開かれていません",
    explorer_empty_desc: "プロジェクトパネルからプロジェクトまたはセッションを選択するか、フォルダを開いて作業を開始してください。",
    lbl_reasoning_trace: "推論トレース",
    lbl_execution_milestones: "実行マイルストーン",
    lbl_thinking_in_progress: "推論中...",
    lbl_thinking_done: "推論完了",
    lbl_tools_executed: "実行されたツール",
    agent_reasoning: "推論中...",
    agent_executing: "実行中...",
    dont_ask_again: "今後この確認を表示しない",
    hint_enter_send: "Enterで送信 • Shift+Enterで改行"
  }
};

function safeCreateIcons(options) {
  try {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      if (options) {
        window.lucide.createIcons(options);
      } else {
        window.lucide.createIcons();
      }
    }
  } catch (e) {}
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  let data = null;
  try {
    data = await res.json();
  } catch (_) {
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} ${res.statusText || "Request failed"}`);
    }
    throw new Error("Invalid JSON response from server");
  }
  if (!res.ok && data && typeof data === "object" && data.success === undefined) {
    data.success = false;
  }
  return data;
}

async function copyTextSafe(text, successMsg = "Copied to clipboard") {
  if (!text) return false;
  try {
    if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") {
      throw new Error("Clipboard API unavailable");
    }
    await navigator.clipboard.writeText(String(text));
    if (successMsg) showToast(successMsg, "success");
    return true;
  } catch (_) {
    showToast("Unable to copy to clipboard", "warning");
    return false;
  }
}

function renderBasicMarkdownFallback(rawText) {
  const esc = (s) => String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
  const fences = [];
  let text = String(rawText || "").replace(/\r\n?/g, "\n").replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_m, lang, code) => {
    const idx = fences.length;
    const cls = lang ? ` class="language-${esc(lang)}"` : "";
    fences.push(`<pre><code${cls}>${esc(code)}</code></pre>`);
    return `\u0000FENCE_${idx}\u0000`;
  });

  const blocks = text.split(/\n{2,}/).map(block => {
    const trimmed = block.trim();
    if (!trimmed) return "";
    if (/^\u0000FENCE_\d+\u0000$/.test(trimmed)) return trimmed;
    const lines = trimmed.split("\n").map(line => {
      const h = line.match(/^(#{1,3})\s+(.*)$/);
      if (h) return `<h${h[1].length}>${formatInlineFallback(esc(h[2]))}</h${h[1].length}>`;
      if (line.startsWith("> ")) return `<blockquote><p>${formatInlineFallback(esc(line.slice(2)))}</p></blockquote>`;
      if (/^[-*]\s+/.test(line)) return `<li>${formatInlineFallback(esc(line.replace(/^[-*]\s+/, "")))}</li>`;
      return formatInlineFallback(esc(line));
    });
    const joined = lines.join("<br>");
    if (lines.every(l => l.startsWith("<li>"))) return `<ul>${lines.join("")}</ul>`;
    if (lines.length === 1 && (lines[0].startsWith("<h") || lines[0].startsWith("<blockquote"))) return lines[0];
    return `<p>${joined}</p>`;
  }).join("\n");

  return blocks.replace(/\u0000FENCE_(\d+)\u0000/g, (_m, idx) => fences[Number(idx)] || "");
}

function formatInlineFallback(escapedLine) {
  const codeSpans = [];
  let out = String(escapedLine || "").replace(/`([^`]+)`/g, (_m, code) => {
    const idx = codeSpans.length;
    codeSpans.push(`<code>${code}</code>`);
    return `\u0000CODE_${idx}\u0000`;
  });
  out = out
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  return out.replace(/\u0000CODE_(\d+)\u0000/g, (_m, idx) => codeSpans[Number(idx)] || "");
}

function parseMarkdownSafe(rawText) {
  const input = String(rawText || "");
  try {
    const markedLib = window.marked && typeof window.marked.parse === "function"
      ? window.marked
      : (window.marked && window.marked.marked && typeof window.marked.marked.parse === "function" ? window.marked.marked : null);
    if (markedLib) {
      return markedLib.parse(input);
    }
  } catch (e) {}
  return renderBasicMarkdownFallback(input);
}

function setLucideIcon(targetOrWrap, iconName, className = "") {
  const el = typeof targetOrWrap === "string" ? document.getElementById(targetOrWrap) : targetOrWrap;
  if (!el) return;
  const iEl = document.createElement("i");
  iEl.setAttribute("data-lucide", iconName);
  if (className) iEl.className = className;
  el.innerHTML = "";
  el.appendChild(iEl);
  safeCreateIcons({ root: el });
}

function fitVisibleTerminal(target = null) {
  const fitAddon = target ? target.fitAddon : appState.xtermFitAddon;
  const term = target ? target.term : appState.xtermInstance;
  const pane = document.getElementById("inspector-terminal");
  const container = document.getElementById("xterm-container");
  if (!fitAddon || !pane || pane.classList.contains("hidden")) return;
  if (!container || container.clientWidth < 40 || container.clientHeight < 40) return;
  try {
    fitAddon.fit();
    if (term && target && target.ws && target.ws.readyState === WebSocket.OPEN) {
      target.ws.send(JSON.stringify({ type: "resize", cols: term.cols, rows: term.rows }));
    }
  } catch (e) {}
}

function layoutInspectorViews() {
  try { if (appState.monacoEditorInstance) appState.monacoEditorInstance.layout(); } catch (e) {}
  try { if (appState.monacoDiffEditorInstance) appState.monacoDiffEditorInstance.layout(); } catch (e) {}
  fitVisibleTerminal();
}

function setDiffEditorModels(origText, modText, lang) {
  if (!appState.monacoDiffEditorInstance || typeof monaco === "undefined") return;
  const prev = appState.monacoDiffEditorInstance.getModel();
  const origModel = monaco.editor.createModel(origText || "", lang || "plaintext");
  const modModel = monaco.editor.createModel(modText || "", lang || "plaintext");
  appState.monacoDiffEditorInstance.setModel({ original: origModel, modified: modModel });
  if (prev) {
    try { prev.original?.dispose(); } catch (e) {}
    try { prev.modified?.dispose(); } catch (e) {}
  }
}

function syncResizerVisibility() {
  const sidePanel = document.getElementById("side-panel");
  const resizerLeft = document.getElementById("resizer-left");
  if (resizerLeft && sidePanel) {
    resizerLeft.classList.toggle("hidden", sidePanel.classList.contains("hidden"));
  }
  const inspector = document.getElementById("inspector-pane");
  const resizerRight = document.getElementById("resizer-right");
  if (resizerRight && inspector) {
    resizerRight.classList.toggle("hidden", inspector.classList.contains("hidden"));
  }
}

function syncLayoutPresetButtons() {
  const isZen = document.documentElement.classList.contains("layout-zen");
  const sp = document.getElementById("side-panel");
  const ip = document.getElementById("inspector-pane");
  const spOpen = sp && !sp.classList.contains("hidden");
  const ipOpen = ip && !ip.classList.contains("hidden");
  let activePreset = "";
  if (isZen) activePreset = "zen";
  else if (spOpen && ipOpen) activePreset = "split";
  else if (!spOpen && !ipOpen) activePreset = "focus";
  else if (!spOpen && ipOpen) activePreset = "workbench";
  document.querySelectorAll(".layout-preset-btn[data-layout-preset]").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-layout-preset") === activePreset);
  });
}

function applyLayoutPreset(preset) {
  const sp = document.getElementById("side-panel");
  const ip = document.getElementById("inspector-pane");
  document.documentElement.classList.toggle("layout-zen", preset === "zen");
  if (preset === "split") {
    if (sp) sp.classList.remove("hidden");
    if (ip) ip.classList.remove("hidden");
    toggleSidePanel(appState.activeSidePanel || "projects", true);
  } else if (preset === "focus" || preset === "zen") {
    if (sp) sp.classList.add("hidden");
    if (ip) ip.classList.add("hidden");
    document.querySelectorAll(".act-btn").forEach(b => b.classList.remove("active", "text-white"));
  } else if (preset === "workbench") {
    if (sp) sp.classList.add("hidden");
    if (ip) ip.classList.remove("hidden");
    document.querySelectorAll(".act-btn").forEach(b => b.classList.remove("active", "text-white"));
  }
  try {
    if (preset) localStorage.setItem("gemcode_layout_preset", preset);
  } catch (_) {}
  syncResizerVisibility();
  syncLayoutPresetButtons();
  layoutInspectorViews();
}

function resetWindowLayout() {
  const sp = document.getElementById("side-panel");
  const ip = document.getElementById("inspector-pane");
  if (sp) sp.style.width = "256px";
  if (ip) ip.style.width = "460px";
  try {
    localStorage.removeItem("gemcode_side_width");
    localStorage.removeItem("gemcode_inspector_width");
    localStorage.setItem("gemcode_layout_preset", "split");
  } catch (_) {}
  applyLayoutPreset("split");
  showToast("Window layout reset to default", "info");
}

function resetWorkspaceTransientUI() {
  appState.diagnostics = [];
  appState.diagnosticsFile = null;
  appState.artifacts = [];
  appState.selectedArtifactIndex = -1;
  if (typeof updateArtifactSelect === "function") updateArtifactSelect();
  if (typeof renderSelectedArtifact === "function") renderSelectedArtifact();
  if (appState.monacoEditorInstance && typeof monaco !== "undefined") {
    const m = appState.monacoEditorInstance.getModel();
    if (m) monaco.editor.setModelMarkers(m, "gemini-diagnostics", []);
  }
  if (typeof updateDiagnosticsUI === "function") updateDiagnosticsUI();
  const gitBadge = document.getElementById("git-status-badge");
  if (gitBadge) gitBadge.classList.add("hidden");
  const corpBadge = document.getElementById("corp-role-badge");
  if (corpBadge) {
    corpBadge.textContent = "";
    corpBadge.classList.add("hidden");
  }
  const rulesInp = document.getElementById("rules-content-input");
  if (rulesInp) rulesInp.value = "";
  if (typeof closeInlineEditWidget === "function") closeInlineEditWidget();
}

function t(key, fallback = "") {
  const lang = appState.language || "id";
  const dict = i18nTranslations[lang] || i18nTranslations["en"] || {};
  return dict[key] !== undefined ? dict[key] : fallback;
}

function setLanguage(lang, syncServer = true) {
  const supported = ["id", "en", "zh", "ja"];
  if (!supported.includes(lang)) lang = "id";
  appState.language = lang;
  if (appState.config && typeof appState.config === "object") {
    appState.config.language = lang;
  }
  try {
    localStorage.setItem("preferred_language", lang);
  } catch (e) {}
  document.documentElement.lang = lang;

  const t = i18nTranslations[lang] || i18nTranslations["en"];

  // 1. Text elements with data-i18n (preserve child icons and listeners)
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const key = el.getAttribute("data-i18n");
    if (!t[key]) return;
    const textSpan = el.querySelector("span:not([class*='mono']):not([data-lucide])");
    if (textSpan && !textSpan.querySelector("*")) {
      textSpan.textContent = t[key];
      return;
    }
    if (!el.querySelector("i, svg")) {
      el.textContent = t[key];
      return;
    }
    const textNodes = Array.from(el.childNodes).filter(n => n.nodeType === Node.TEXT_NODE && n.nodeValue.trim().length > 0);
    if (textNodes.length > 0) {
      textNodes[textNodes.length - 1].nodeValue = " " + t[key];
    } else {
      el.appendChild(document.createTextNode(" " + t[key]));
    }
  });

  // 2. Placeholders
  document.querySelectorAll("[data-i18n-placeholder]").forEach(el => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (t[key]) el.setAttribute("placeholder", t[key]);
  });

  // 3. Tooltip titles
  document.querySelectorAll("[data-i18n-title]").forEach(el => {
    const key = el.getAttribute("data-i18n-title");
    if (t[key]) el.setAttribute("title", t[key]);
  });

  // 4. Update indicators and badge labels
  const upper = lang.toUpperCase();
  const qLabel = document.getElementById("quick-lang-label");
  if (qLabel) qLabel.textContent = upper;
  const sBadge = document.getElementById("setting-lang-badge");
  if (sBadge) sBadge.textContent = upper;
  const statText = document.getElementById("status-language-text");
  if (statText) statText.textContent = upper;
  const sSelect = document.getElementById("setting-language");
  if (sSelect && sSelect.value !== lang) sSelect.value = lang;

  // 5. Sync to server configuration
  if (syncServer) {
    apiJson("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ settings: { language: lang } })
    }).catch(err => console.warn("Failed to sync language to server:", err));
  }
}

// Initialize marked safely (handles offline / slow CDN without crashing startup)
try {
  const markedLib = window.marked && typeof window.marked.setOptions === "function"
    ? window.marked
    : (window.marked && window.marked.marked && typeof window.marked.marked.setOptions === "function" ? window.marked.marked : null);
  if (markedLib) {
    markedLib.setOptions({
      gfm: true,
      breaks: true,
      headerIds: false
    });
  }
} catch (e) {
  console.warn("Marked initialization skipped:", e);
}

// Lazy-loading cache so heavy CDN bundles (Monaco, xterm, Mermaid, KaTeX, Prism)
// NEVER block first paint or empty-workspace startup
const _lazyScripts = new Map();
const _lazyStyles = new Set();

function loadStyleOnce(href) {
  if (!href || _lazyStyles.has(href)) return;
  _lazyStyles.add(href);
  if (window.__GemCodeOfflineToolkit?.loadCssWithFallback) {
    window.__GemCodeOfflineToolkit.loadCssWithFallback([href], 2500);
    return;
  }
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = href;
  link.onerror = () => {
    _lazyStyles.delete(href);
    link.remove();
  };
  document.head.appendChild(link);
}

function loadScriptOnce(src, timeoutMs = 3500) {
  const list = Array.isArray(src) ? src : [src];
  const cacheKey = list.join("|");
  if (_lazyScripts.has(cacheKey)) return _lazyScripts.get(cacheKey);
  const p = (window.__GemCodeOfflineToolkit?.loadScriptWithFallback)
    ? window.__GemCodeOfflineToolkit.loadScriptWithFallback(list, timeoutMs)
    : new Promise((resolve, reject) => {
        const el = document.createElement("script");
        el.src = list[0];
        el.async = true;
        const timer = setTimeout(() => {
          _lazyScripts.delete(cacheKey);
          el.remove();
          reject(new Error(`Timeout loading ${list[0]}`));
        }, timeoutMs);
        el.onload = () => { clearTimeout(timer); resolve(true); };
        el.onerror = () => {
          clearTimeout(timer);
          _lazyScripts.delete(cacheKey);
          el.remove();
          reject(new Error(`Failed to load ${list[0]}`));
        };
        document.head.appendChild(el);
      });
  const tracked = p.catch((err) => {
    _lazyScripts.delete(cacheKey);
    throw err;
  });
  _lazyScripts.set(cacheKey, tracked);
  return tracked;
}

let _monacoPromise = null;
function ensureMonacoLoaded() {
  if (appState.monacoEditorInstance && appState.monacoDiffEditorInstance) {
    return Promise.resolve(true);
  }
  if (isStrictOfflineMode()) return Promise.resolve(false);
  if (_monacoPromise) return _monacoPromise;
  _monacoPromise = (async () => {
    try {
      if (typeof require === "undefined") {
        await loadScriptOnce([
          "vendor/monaco/vs/loader.min.js",
          "https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.45.0/min/vs/loader.min.js"
        ], 3500);
        if (typeof define === "function" && define.amd) {
          window.define.amd = false;
        }
      }
      await new Promise((resolve) => {
        initMonacoEditors(() => resolve(true));
      });
      return true;
    } catch (err) {
      console.warn("Monaco lazy-load fallback active:", err);
      _monacoPromise = null;
      return false;
    }
  })();
  return _monacoPromise;
}

let _xtermPromise = null;
function ensureXtermLoaded() {
  if (typeof Terminal !== "undefined") return Promise.resolve(true);
  if (isStrictOfflineMode()) {
    if (window.__GemCodeOfflineToolkit?.OfflineTerminal) {
      window.Terminal = window.__GemCodeOfflineToolkit.OfflineTerminal;
      return Promise.resolve(true);
    }
    return Promise.resolve(false);
  }
  if (_xtermPromise) return _xtermPromise;
  _xtermPromise = (async () => {
    try {
      loadStyleOnce("https://cdn.jsdelivr.net/npm/xterm@5.3.0/css/xterm.css");
      await loadScriptOnce([
        "vendor/xterm.min.js",
        "https://cdn.jsdelivr.net/npm/xterm@5.3.0/lib/xterm.min.js"
      ], 3000);
      await Promise.all([
        loadScriptOnce("https://cdn.jsdelivr.net/npm/xterm-addon-fit@0.8.0/lib/xterm-addon-fit.min.js", 2500).catch(() => false),
        loadScriptOnce("https://cdn.jsdelivr.net/npm/xterm-addon-web-links@0.9.0/lib/xterm-addon-web-links.min.js", 2500).catch(() => false),
      ]);
      if (typeof Terminal !== "undefined") return true;
    } catch (err) {
      console.warn("xterm lazy-load unavailable, checking offline fallback:", err);
    }
    if (window.__GemCodeOfflineToolkit?.OfflineTerminal) {
      window.Terminal = window.__GemCodeOfflineToolkit.OfflineTerminal;
      return true;
    }
    _xtermPromise = null;
    return false;
  })();
  return _xtermPromise;
}

let _mermaidPromise = null;
function ensureMermaidLoaded() {
  if (window.mermaid) return Promise.resolve(window.mermaid);
  if (isStrictOfflineMode()) return Promise.resolve(null);
  if (_mermaidPromise) return _mermaidPromise;
  _mermaidPromise = loadScriptOnce([
    "vendor/mermaid.min.js",
    "https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"
  ], 3000)
    .then(() => {
      if (window.mermaid) {
        window.mermaid.initialize({
          startOnLoad: false,
          theme: "dark",
          themeVariables: {
            darkMode: true,
            background: "#000000",
            primaryColor: "#3b82f6",
            primaryTextColor: "#f8fafc",
            lineColor: "#60a5fa",
          },
        });
      }
      return window.mermaid || null;
    })
    .catch(() => {
      _mermaidPromise = null;
      return null;
    });
  return _mermaidPromise;
}

let _katexPromise = null;
function ensureKatexLoaded() {
  if (window.katex) return Promise.resolve(window.katex);
  if (isStrictOfflineMode()) return Promise.resolve(null);
  if (_katexPromise) return _katexPromise;
  loadStyleOnce("https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css");
  _katexPromise = loadScriptOnce([
    "vendor/katex.min.js",
    "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"
  ], 3000)
    .then(() => window.katex || null)
    .catch(() => {
      _katexPromise = null;
      return null;
    });
  return _katexPromise;
}

let _prismPromise = null;
function ensurePrismLoaded() {
  if (window.Prism) return Promise.resolve(window.Prism);
  if (isStrictOfflineMode()) return Promise.resolve(null);
  if (_prismPromise) return _prismPromise;
  loadStyleOnce("https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/themes/prism-tomorrow.min.css");
  _prismPromise = loadScriptOnce([
    "vendor/prism.min.js",
    "https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/prism.min.js"
  ], 3000)
    .then(() => loadScriptOnce("https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/plugins/autoloader/prism-autoloader.min.js", 2500).catch(() => null))
    .then(() => window.Prism || null)
    .catch(() => {
      _prismPromise = null;
      return null;
    });
  return _prismPromise;
}

function initGlobalErrorHandlers() {
  let lastErrMsg = "";
  let lastErrAt = 0;
  const reportUiError = (label, rawErr) => {
    const msg = String(rawErr?.message || rawErr || "Unexpected error").trim();
    if (!msg || /ResizeObserver loop/i.test(msg)) return;
    const now = Date.now();
    if (msg === lastErrMsg && now - lastErrAt < 3000) return;
    lastErrMsg = msg;
    lastErrAt = now;
    console.error(`[GemCode ${label}]`, rawErr);
    if (typeof showToast === "function") {
      showToast(`${label}: ${msg.slice(0, 120)}`, "error");
    }
  };
  window.addEventListener("error", (ev) => {
    if (ev?.target && ev.target !== window && ev.target.tagName) return;
    reportUiError("UI Error", ev?.error || ev?.message);
  });
  window.addEventListener("unhandledrejection", (ev) => {
    reportUiError("Async Error", ev?.reason);
  });
  document.addEventListener("click", (ev) => {
    const img = ev.target && ev.target.closest ? ev.target.closest(".js-lightbox-img") : null;
    if (img && img.src) {
      openImageModal(img.src);
    }
  });
}

function isStrictOfflineMode() {
  try {
    return localStorage.getItem("gemcode_strict_offline") === "true";
  } catch (_) {
    return false;
  }
}

function initModalA11yFocusTrap() {
  const focusReturnMap = new WeakMap();
  const focusableSelector = 'button:not([disabled]), [href], input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

  const getActiveModal = () => {
    const open = Array.from(document.querySelectorAll('[role="dialog"]:not(.hidden)'));
    if (open.length === 0) return null;
    open.sort((a, b) => {
      const za = parseInt(window.getComputedStyle(a).zIndex || "0", 10) || 0;
      const zb = parseInt(window.getComputedStyle(b).zIndex || "0", 10) || 0;
      return za - zb;
    });
    return open[open.length - 1];
  };

  if (typeof MutationObserver !== "undefined") {
    const observer = new MutationObserver((mutations) => {
      mutations.forEach((m) => {
        const target = m.target;
        if (!target || target.getAttribute("role") !== "dialog") return;
        const isHidden = target.classList.contains("hidden");
        if (!isHidden) {
          if (!focusReturnMap.has(target) && document.activeElement instanceof HTMLElement) {
            focusReturnMap.set(target, document.activeElement);
          }
          requestAnimationFrame(() => {
            if (target.classList.contains("hidden")) return;
            if (target.contains(document.activeElement)) return;
            const autoEl = target.querySelector("[autofocus]") || target.querySelector(focusableSelector);
            if (autoEl && typeof autoEl.focus === "function") {
              autoEl.focus();
            }
          });
        } else if (focusReturnMap.has(target)) {
          const prev = focusReturnMap.get(target);
          focusReturnMap.delete(target);
          if (prev && prev.isConnected && typeof prev.focus === "function") {
            requestAnimationFrame(() => { try { prev.focus(); } catch (_) {} });
          }
        }
      });
    });

    document.querySelectorAll('[role="dialog"]').forEach((dlg) => {
      observer.observe(dlg, { attributes: true, attributeFilter: ["class"] });
    });
  }

  document.addEventListener("keydown", (e) => {
    // Accessible activation for role="button" pill elements & Arrow navigation in role="tablist"
    const active = document.activeElement;
    if (active && active.getAttribute("role") === "button" && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      active.click();
      return;
    }
    if (active && active.getAttribute("role") === "tab" && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
      const tablist = active.closest('[role="tablist"]');
      if (tablist) {
        const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
        const idx = tabs.indexOf(active);
        if (idx !== -1 && tabs.length > 1) {
          e.preventDefault();
          const nextIdx = e.key === "ArrowRight" ? (idx + 1) % tabs.length : (idx - 1 + tabs.length) % tabs.length;
          tabs[nextIdx].focus();
          tabs[nextIdx].click();
          return;
        }
      }
    }
    if (e.key !== "Tab") return;
    const modal = getActiveModal();
    if (!modal) return;
    const items = Array.from(modal.querySelectorAll(focusableSelector)).filter(el => el.offsetParent !== null);
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && (document.activeElement === first || !modal.contains(document.activeElement))) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && (document.activeElement === last || !modal.contains(document.activeElement))) {
      e.preventDefault();
      first.focus();
    }
  });
}

// --- DOM Ready (Fast First Paint: kick off initial API fetches immediately before icon/DOM bindings) ---
document.addEventListener("DOMContentLoaded", () => {
  fetchInitialState();
  initSSE();
  safeCreateIcons();
  initDraggableSplitters();
  bindUIEvents();
  initSlashCommands();
  initMentionMenu();
  initQuotaMonitor();
  initSkillsLibrary();
  setupTopMenus();
  setupFileContextMenuActions();
  setupProjectContextMenuActions();
  setupGlobalShortcuts();
  setupRulesPresets();
  initSpecsPanel();
  initHooksAndMcpPanel();
  initImageStudio();
  initUnifiedSettingsModal();
  initLocalPermissionsPopover();
  initPromptSnippetsUI();
  initContextInspectorModal();
  initNineRouterModal();
  initGlobalErrorHandlers();
  initModalA11yFocusTrap();
  const offlineCb = document.getElementById("setting-strict-offline");
  if (offlineCb) {
    offlineCb.checked = isStrictOfflineMode();
    offlineCb.onchange = () => {
      try { localStorage.setItem("gemcode_strict_offline", offlineCb.checked ? "true" : "false"); } catch (_) {}
      showToast(offlineCb.checked ? "Strict Offline Mode enabled (no CDN requests)." : "Strict Offline Mode disabled.", "info");
    };
  }
  setTimeout(fetchTasks, 2500);
  setInterval(() => {
    if (!document.hidden) fetchTasks();
  }, 15000);
});

// =========================================================================
// MONACO CODE & DIFF EDITORS (Lazy Loaded)
// =========================================================================
function initMonacoEditors(onReady) {
  if (typeof require !== "undefined") {
    require.config({ paths: { vs: 'https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.45.0/min/vs' } });
    require(['vs/editor/editor.main'], function () {
      // Define Modern Matte Slate & Alabaster Themes for Monaco
      monaco.editor.defineTheme('studio-matte', {
        base: 'vs-dark',
        inherit: true,
        rules: [],
        colors: {
          'editor.background': '#13151a',
          'editorGutter.background': '#13151a',
          'editorLineNumber.foreground': '#4f5766',
          'editorLineNumber.activeForeground': '#a8b0be',
          'editor.selectionBackground': '#7c8db530',
          'editor.lineHighlightBackground': '#1c1f27',
          'diffEditor.insertedTextBackground': '#64aa8725',
          'diffEditor.removedTextBackground': '#cb727825'
        }
      });
      monaco.editor.defineTheme('studio-matte-light', {
        base: 'vs',
        inherit: true,
        rules: [],
        colors: {
          'editor.background': '#f7f5f0',
          'editorGutter.background': '#f7f5f0',
          'editorLineNumber.foreground': '#949aa6',
          'editorLineNumber.activeForeground': '#3b4250',
          'editor.selectionBackground': '#7c8db528',
          'editor.lineHighlightBackground': '#efece5',
          'diffEditor.insertedTextBackground': '#64aa8728',
          'diffEditor.removedTextBackground': '#cb727828'
        }
      });
      const initialLight = document.documentElement.classList.contains("light-theme");
      monaco.editor.setTheme(initialLight ? 'studio-matte-light' : 'studio-matte');

      window.applyEditorSettings = function() {
        if (appState.monacoEditorInstance) {
          const fontSizeEl = document.getElementById("setting-editor-fontsize");
          const wordWrapEl = document.getElementById("setting-editor-wordwrap");
          const minimapEl = document.getElementById("setting-editor-minimap");
          const fontSize = fontSizeEl ? parseInt(fontSizeEl.value, 10) : (appState.config?.editor_fontsize || 12);
          const wordWrap = (wordWrapEl ? wordWrapEl.checked : (appState.config?.editor_wordwrap !== false)) ? "on" : "off";
          const minimap = minimapEl ? !!minimapEl.checked : !!appState.config?.editor_minimap;
          appState.monacoEditorInstance.updateOptions({
            fontSize: fontSize,
            wordWrap: wordWrap,
            minimap: { enabled: minimap }
          });
        }
      };

      // 1. Single File Editor
      const editorContainer = document.getElementById('monaco-editor-container');
      if (editorContainer) {
        appState.monacoEditorInstance = monaco.editor.create(editorContainer, {
          value: '// Select a file from the explorer to view or edit code\n',
          language: 'plaintext',
          theme: document.documentElement.classList.contains("light-theme") ? 'studio-matte-light' : 'studio-matte',
          automaticLayout: true,
          fontSize: appState.config?.editor_fontsize || 12,
          fontFamily: "'Cascadia Code', 'Cascadia Mono', Consolas, monospace",
          minimap: { enabled: !!appState.config?.editor_minimap },
          scrollBeyondLastLine: false,
          cursorSmoothCaretAnimation: "on"
        });
        applyEditorSettings();

        // Ctrl+S to save
        appState.monacoEditorInstance.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
          saveCurrentEditorFile();
        });

        // Ctrl+W to close active file tab
        appState.monacoEditorInstance.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyW, () => {
          if (appState.activeTabIndex >= 0) {
            closeFileTab(appState.activeTabIndex);
          }
        });

        // Ctrl+I and Ctrl+K for GemCode In-Editor Inline AI Edit
        appState.monacoEditorInstance.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyI, () => {
          openInlineEditWidget();
        });
        appState.monacoEditorInstance.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyK, () => {
          openInlineEditWidget();
        });

        // Shift+Alt+F to format document
        appState.monacoEditorInstance.addCommand(monaco.KeyMod.Shift | monaco.KeyMod.Alt | monaco.KeyCode.KeyF, () => {
          if (appState.monacoEditorInstance) {
            appState.monacoEditorInstance.getAction('editor.action.formatDocument')?.run();
          }
        });

        // Monaco Context Menu Actions (Code Lens & Inline Agent)
        appState.monacoEditorInstance.addAction({
          id: 'gemini-inline-edit-action',
          label: 'Edit with Gemini (Ctrl+K)',
          contextMenuGroupId: '1_gemini',
          contextMenuOrder: 1,
          run: () => openInlineEditWidget()
        });

        appState.monacoEditorInstance.addAction({
          id: 'gemini-explain-selection',
          label: 'Explain Code with Gemini',
          contextMenuGroupId: '1_gemini',
          contextMenuOrder: 2,
          run: () => explainSelectedCode()
        });

        appState.monacoEditorInstance.addAction({
          id: 'gemini-diagnostics-action',
          label: 'Check Syntax & Diagnostics (Problems)',
          contextMenuGroupId: '1_gemini',
          contextMenuOrder: 3,
          run: () => {
            requestDiagnosticsForCurrentFile(true);
            switchTab("problems");
          }
        });

        // Register Passive AI Tab Ghost Text Provider (AI Tab Autocomplete)
        const autocompleteCache = new Map();
        let autocompleteDebounceTimer = null;

        try {
          if (monaco.languages && monaco.languages.registerInlineCompletionsProvider) {
            monaco.languages.registerInlineCompletionsProvider('*', {
              provideInlineCompletions: async (model, position, context, token) => {
                if (token.isCancellationRequested) return { items: [] };

                const textBefore = model.getValueInRange({
                  startLineNumber: Math.max(1, position.lineNumber - 25),
                  startColumn: 1,
                  endLineNumber: position.lineNumber,
                  endColumn: position.column
                });

                const textAfter = model.getValueInRange({
                  startLineNumber: position.lineNumber,
                  startColumn: position.column,
                  endLineNumber: Math.min(model.getLineCount(), position.lineNumber + 15),
                  endColumn: model.getLineMaxColumn(Math.min(model.getLineCount(), position.lineNumber + 15))
                });

                if (!textBefore.trim() || textBefore.trim().length < 4) {
                  return { items: [] };
                }

                const cacheKey = `${model.uri.toString()}:${position.lineNumber}:${position.column}:${textBefore.slice(-30)}`;
                if (autocompleteCache.has(cacheKey)) {
                  const cached = autocompleteCache.get(cacheKey);
                  if (cached) {
                    return {
                      items: [{
                        insertText: cached,
                        range: new monaco.Range(position.lineNumber, position.column, position.lineNumber, position.column)
                      }]
                    };
                  }
                }

                return new Promise((resolve) => {
                  if (autocompleteDebounceTimer) {
                    clearTimeout(autocompleteDebounceTimer);
                    autocompleteDebounceTimer = null;
                  }
                  let settled = false;
                  const finish = (val) => {
                    if (settled) return;
                    settled = true;
                    resolve(val);
                  };
                  if (token && typeof token.onCancellationRequested === "function") {
                    token.onCancellationRequested(() => {
                      if (autocompleteDebounceTimer) {
                        clearTimeout(autocompleteDebounceTimer);
                        autocompleteDebounceTimer = null;
                      }
                      finish({ items: [] });
                    });
                  }
                  autocompleteDebounceTimer = setTimeout(async () => {
                    if (token && token.isCancellationRequested) {
                      finish({ items: [] });
                      return;
                    }
                    try {
                      const data = await apiJson("/api/agent/autocomplete", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                          prefix: textBefore,
                          suffix: textAfter,
                          file_path: appState.currentFile || "",
                          language: model.getLanguageId()
                        })
                      });
                      if (token && token.isCancellationRequested) {
                        finish({ items: [] });
                        return;
                      }
                      if (data.success && data.completion && data.completion.trim()) {
                        if (autocompleteCache.size >= 100) {
                          const firstKey = autocompleteCache.keys().next().value;
                          if (firstKey !== undefined) autocompleteCache.delete(firstKey);
                        }
                        autocompleteCache.set(cacheKey, data.completion);
                        finish({
                          items: [{
                            insertText: data.completion,
                            range: new monaco.Range(position.lineNumber, position.column, position.lineNumber, position.column)
                          }]
                        });
                      } else {
                        finish({ items: [] });
                      }
                    } catch (e) {
                      finish({ items: [] });
                    }
                  }, 400);
                });
              },
              freeInlineCompletions: () => {}
            });
          }
        } catch (e) {
          console.warn("[Autocomplete] Inline completions registration:", e);
        }

        // Register CodeLens Providers for all supported polyglot languages
        const codeLensLanguages = ['python', 'javascript', 'typescript', 'c', 'cpp', 'json', 'html', 'css'];
        codeLensLanguages.forEach(lang => {
          try {
            monaco.languages.registerCodeLensProvider(lang, {
              provideCodeLenses: function (model, token) {
                const lenses = [];
                if (model.getLineCount() > 0) {
                  lenses.push({
                    range: { startLineNumber: 1, startColumn: 1, endLineNumber: 1, endColumn: 1 },
                    id: 'lens-edit-' + lang,
                    command: {
                      id: 'gemini.inlineEdit',
                      title: 'Edit with Gemini (Ctrl+K)'
                    }
                  });
                  lenses.push({
                    range: { startLineNumber: 1, startColumn: 1, endLineNumber: 1, endColumn: 1 },
                    id: 'lens-diagnostics-' + lang,
                    command: {
                      id: 'gemini.checkDiagnostics',
                      title: 'Diagnostics'
                    }
                  });
                }
                return { lenses: lenses, dispose: () => {} };
              },
              resolveCodeLens: function (model, codeLens, token) {
                return codeLens;
              }
            });
          } catch (e) {}
        });

        try {
          monaco.editor.registerCommand('gemini.inlineEdit', () => openInlineEditWidget());
          monaco.editor.registerCommand('gemini.checkDiagnostics', () => {
            requestDiagnosticsForCurrentFile(true);
            switchTab("problems");
          });
        } catch (e) {}

        // Selection change listener for the floating action pill
        appState.monacoEditorInstance.onDidChangeCursorSelection((e) => {
          const pill = document.getElementById("monaco-selection-action-pill");
          if (!pill) return;
          const selection = e.selection;
          if (selection && !selection.isEmpty() && (selection.endLineNumber > selection.startLineNumber || selection.endColumn - selection.startColumn > 10)) {
            const startPos = selection.getStartPosition();
            const scrolledPos = appState.monacoEditorInstance.getScrolledVisiblePosition(startPos);
            if (scrolledPos) {
              const containerWidth = pill.parentElement ? pill.parentElement.clientWidth : 450;
              const pillWidth = pill.offsetWidth || 220;
              const maxLeft = Math.max(12, containerWidth - pillWidth - 12);
              pill.style.top = Math.max(8, scrolledPos.top - 36) + "px";
              pill.style.left = Math.max(12, Math.min(maxLeft, scrolledPos.left)) + "px";
              pill.classList.remove("hidden");
            }
          } else {
            pill.classList.add("hidden");
          }
        });

        appState.monacoEditorInstance.onDidScrollChange(() => {
          const pill = document.getElementById("monaco-selection-action-pill");
          if (pill && !pill.classList.contains("hidden")) pill.classList.add("hidden");
        });

        // Content change listener for automatic real-time LSP diagnostics
        appState.monacoEditorInstance.onDidChangeModelContent(() => {
          clearTimeout(appState.diagnosticsDebounceTimer);
          appState.diagnosticsDebounceTimer = setTimeout(() => {
            requestDiagnosticsForCurrentFile();
          }, 600);
        });
      }

      // 2. Interactive Monaco Diff Editor (Feature 4)
      const diffContainer = document.getElementById('monaco-diff-container');
      if (diffContainer) {
        appState.monacoDiffEditorInstance = monaco.editor.createDiffEditor(diffContainer, {
          enableSplitViewResizing: true,
          renderSideBySide: appState.renderSideBySide,
          readOnly: true,
          theme: document.documentElement.classList.contains("light-theme") ? 'studio-matte-light' : 'studio-matte',
          automaticLayout: true,
          fontSize: 12,
          fontFamily: "'Cascadia Code', 'Cascadia Mono', Consolas, monospace",
          scrollBeyondLastLine: false
        });
      }

      // Upgrade any tabs opened via fallback textarea before Monaco finished loading
      if (Array.isArray(appState.openTabs) && appState.openTabs.length > 0 && appState.monacoEditorInstance) {
        const fb = document.getElementById("monaco-fallback-editor");
        appState.openTabs.forEach((tab) => {
          if (!tab.model) {
            const lang = getMonacoLanguage(tab.path);
            const uri = monaco.Uri.file(tab.path);
            const contentVal = fb && appState.openTabs[appState.activeTabIndex] === tab ? fb.value : tab.savedContent;
            tab.model = monaco.editor.getModel(uri) || monaco.editor.createModel(contentVal || "", lang, uri);
            bindTabModelDirtyListener(tab.model);
          }
        });
        if (appState.activeTabIndex >= 0 && appState.openTabs[appState.activeTabIndex]?.model) {
          appState.monacoEditorInstance.setModel(appState.openTabs[appState.activeTabIndex].model);
          if (fb) fb.classList.add("hidden");
        }
      }
      if (typeof onReady === "function") onReady(true);
    }, (err) => {
      console.error("Monaco AMD load error:", err);
      if (typeof onReady === "function") onReady(false);
    });
  } else if (typeof onReady === "function") {
    onReady(false);
  }
}

function getMonacoLanguage(filename) {
  if (!filename) return 'plaintext';
  const ext = filename.split('.').pop().toLowerCase();
  const map = {
    py: 'python',
    js: 'javascript',
    ts: 'typescript',
    json: 'json',
    html: 'html',
    css: 'css',
    md: 'markdown',
    sh: 'shell',
    bat: 'bat',
    ps1: 'powershell',
    sql: 'sql',
    cpp: 'cpp',
    c: 'c',
    h: 'c',
    hpp: 'cpp',
    cs: 'csharp',
    java: 'java',
    rs: 'rust',
    go: 'go',
    php: 'php',
    rb: 'ruby',
    lua: 'lua',
    xml: 'xml',
    yaml: 'yaml',
    yml: 'yaml',
    toml: 'toml',
    kt: 'kotlin',
    swift: 'swift',
    dart: 'dart',
    r: 'r'
  };
  return map[ext] || 'plaintext';
}

// =========================================================================
// FEATURE 4: FULL MULTI-TAB INTERACTIVE TERMINAL (xterm.js + ConPTY WebSocket)
// =========================================================================
let _xtermInitPromise = null;
function updatePtyStatusDot(statusOrConnected, titleText = "") {
  const dot = document.getElementById("pty-status-dot");
  if (!dot) return;
  const state = statusOrConnected === true ? "open" : (statusOrConnected === false ? "closed" : String(statusOrConnected || "closed"));
  if (state === "open") {
    dot.className = "w-1.5 h-1.5 rounded-full bg-emerald-400";
    dot.title = titleText || "ConPTY Active";
  } else if (state === "connecting") {
    dot.className = "w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse";
    dot.title = titleText || "ConPTY Connecting...";
  } else {
    dot.className = "w-1.5 h-1.5 rounded-full bg-red-400";
    dot.title = titleText || "ConPTY Disconnected (Click Restart to reconnect)";
  }
}

async function initXtermTerminal() {
  if (_xtermInitPromise) return _xtermInitPromise;
  _xtermInitPromise = (async () => {
    try {
      if (typeof Terminal === "undefined") {
        const ok = await ensureXtermLoaded();
        if (!ok) {
          const container = document.getElementById("xterm-container");
          if (container) {
            container.innerHTML = `<div class="p-4 text-xs text-zinc-400 font-mono">Terminal UI (xterm.js) tidak dapat dimuat (offline/CDN terblokir). Periksa koneksi atau gunakan tombol Restart.</div>`;
          }
          return;
        }
      }
      if (appState.terminals.length === 0) {
        createNewTerminalTab("Terminal 1");
      }
    } finally {
      _xtermInitPromise = null;
    }
  })();
  return _xtermInitPromise;
}

function createNewTerminalTab(customTitle) {
  const container = document.getElementById("xterm-container");
  if (!container) return;

  const termId = appState.nextTermId++;
  const title = customTitle || `Terminal ${termId}`;

  const termWrapper = document.createElement("div");
  termWrapper.id = `term-view-${termId}`;
  termWrapper.className = "w-full h-full";
  termWrapper.style.display = "none";
  container.appendChild(termWrapper);

  const isLightTerm = document.documentElement.classList.contains("light-theme");
  const getXtermPalette = (light) => light ? {
    background: '#f1eee7',
    foreground: '#1d2129',
    cursor: '#5b6b8f',
    cursorAccent: '#f1eee7',
    selectionBackground: 'rgba(124, 141, 181, 0.28)',
    black: '#2c313c',
    red: '#b54950',
    green: '#2d7a58',
    yellow: '#9c6e22',
    blue: '#366a99',
    magenta: '#835680',
    cyan: '#2d7866',
    white: '#4a515e',
    brightBlack: '#707786',
    brightRed: '#cb5d64',
    brightGreen: '#3b926b',
    brightYellow: '#b4802a',
    brightBlue: '#4881b4',
    brightMagenta: '#9c6898',
    brightCyan: '#3b907b',
    brightWhite: '#1d2129'
  } : {
    background: '#101217',
    foreground: '#dfe3ec',
    cursor: '#7c8db5',
    cursorAccent: '#101217',
    selectionBackground: 'rgba(124, 141, 181, 0.30)',
    black: '#181b21',
    red: '#cb7278',
    green: '#64aa87',
    yellow: '#cfa25e',
    blue: '#6d9ac2',
    magenta: '#b48ead',
    cyan: '#6ea895',
    white: '#eceef2',
    brightBlack: '#5c6575',
    brightRed: '#db878c',
    brightGreen: '#7bc09d',
    brightYellow: '#ddb679',
    brightBlue: '#84afd4',
    brightMagenta: '#c7a4c0',
    brightCyan: '#84bda9',
    brightWhite: '#ffffff'
  };
  window.__getXtermPalette = getXtermPalette;

  const term = new Terminal({
    cursorBlink: true,
    fontSize: 12,
    fontFamily: "'Cascadia Code', 'Cascadia Mono', Consolas, 'Courier New', monospace",
    lineHeight: 1.25,
    theme: getXtermPalette(isLightTerm)
  });

  let fitAddon = null;
  if (typeof FitAddon !== "undefined") {
    fitAddon = new FitAddon.FitAddon();
    term.loadAddon(fitAddon);
  }

  if (typeof WebLinksAddon !== "undefined") {
    term.loadAddon(new WebLinksAddon.WebLinksAddon());
  }

  term.open(termWrapper);

  const ptyPort = appState.runtime?.pty_port || (parseInt(window.location.port || "8765", 10) + 1);
  const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsHost = window.location.hostname || "127.0.0.1";
  const wsUrl = withIdeTokenUrl(`${wsProtocol}//${wsHost}:${ptyPort}`);

  const termObj = {
    id: termId,
    title,
    term,
    fitAddon,
    ws: null,
    containerEl: termWrapper
  };

  term.onData(data => {
    if (termObj.ws && termObj.ws.readyState === WebSocket.OPEN) {
      termObj.ws.send(data);
    }
  });

  term.onResize(size => {
    if (termObj.ws && termObj.ws.readyState === WebSocket.OPEN) {
      termObj.ws.send(JSON.stringify({
        type: "resize",
        cols: size.cols,
        rows: size.rows
      }));
    }
  });

  _connectPtySocket(termObj, wsUrl, false);

  appState.terminals.push(termObj);
  renderTerminalTabs();
  switchTerminalTab(termId);
  return termObj;
}

function _connectPtySocket(termObj, wsUrl, isRestart = false) {
  updatePtyStatusDot("connecting", "ConPTY Connecting...");

  try {
    if (termObj.ws) {
      try { termObj.ws.close(); } catch (e) {}
    }
    const ws = new WebSocket(wsUrl);
    termObj.ws = ws;
    if (appState.activeTermId === termObj.id) {
      appState.xtermWs = ws;
    }

    const parsedUrl = new URL(wsUrl, window.location.href);
    ws.onopen = () => {
      if (appState.activeTermId === termObj.id) {
        updatePtyStatusDot("open", `ConPTY Active (${parsedUrl.protocol}//${parsedUrl.host})`);
      }
      if (termObj.fitAddon) {
        setTimeout(() => fitVisibleTerminal(termObj), 30);
      }
      if (isRestart) {
        termObj.term.writeln("\r\n\x1b[32m[ConPTY Session Restarted]\x1b[0m\r\n");
      }
    };

    ws.onmessage = (event) => {
      termObj.term.write(event.data);
    };

    ws.onclose = () => {
      if (termObj.ws === ws && appState.activeTermId === termObj.id) {
        updatePtyStatusDot("closed");
      }
    };

    ws.onerror = () => {
      if (termObj.ws === ws && appState.activeTermId === termObj.id) {
        updatePtyStatusDot("closed");
      }
    };
  } catch (err) {
    if (appState.activeTermId === termObj.id) {
      updatePtyStatusDot("closed");
    }
  }
}

function renderTerminalTabs() {
  const tabsBar = document.getElementById("terminal-tabs-bar");
  if (!tabsBar) return;
  tabsBar.innerHTML = "";

  appState.terminals.forEach(t => {
    const btn = document.createElement("button");
    btn.className = `terminal-tab-btn ${t.id === appState.activeTermId ? 'active-term' : ''}`;
    btn.setAttribute("data-id", String(t.id));
    btn.innerHTML = `
      <i data-lucide="terminal" class="w-3 h-3 text-zinc-400"></i>
      <span>${escapeHtml(t.title)}</span>
      ${appState.terminals.length > 1 ? `<span class="term-close-btn p-0.5 rounded hover:bg-zinc-800" data-id="${t.id}" title="Close Terminal"><i data-lucide="x" class="w-2.5 h-2.5"></i></span>` : ''}
    `;

    btn.onclick = (e) => {
      const closeBtn = e.target.closest(".term-close-btn");
      if (closeBtn) {
        e.stopPropagation();
        closeTerminalTab(t.id);
      } else {
        switchTerminalTab(t.id);
      }
    };

    tabsBar.appendChild(btn);
  });
  safeCreateIcons({ root: tabsBar });
}

function switchTerminalTab(termId) {
  const target = appState.terminals.find(t => t.id === termId);
  if (!target) return;

  appState.activeTermId = termId;
  appState.xtermInstance = target.term;
  appState.xtermFitAddon = target.fitAddon;
  appState.xtermWs = target.ws;

  const state = target.ws ? target.ws.readyState : WebSocket.CLOSED;
  if (state === WebSocket.OPEN) {
    updatePtyStatusDot("open", "ConPTY Active");
  } else if (state === WebSocket.CONNECTING) {
    updatePtyStatusDot("connecting", "ConPTY Connecting...");
  } else {
    updatePtyStatusDot("closed");
  }

  appState.terminals.forEach(t => {
    if (t.id === termId) {
      t.containerEl.style.display = "block";
    } else {
      t.containerEl.style.display = "none";
    }
  });

  if (target.fitAddon) {
    setTimeout(() => {
      fitVisibleTerminal(target);
      try { target.term.focus(); } catch (e) {}
    }, 30);
  }

  renderTerminalTabs();
}

function closeTerminalTab(termId) {
  if (appState.terminals.length <= 1) {
    showToast("Minimal satu terminal harus tetap terbuka.", "info");
    return;
  }

  const idx = appState.terminals.findIndex(t => t.id === termId);
  if (idx === -1) return;

  const target = appState.terminals[idx];
  try {
    if (target.ws) target.ws.close();
    target.term.dispose();
    target.containerEl.remove();
  } catch (e) {
    console.error("Error closing terminal:", e);
  }

  appState.terminals.splice(idx, 1);

  if (appState.activeTermId === termId) {
    const nextIdx = Math.max(0, idx - 1);
    switchTerminalTab(appState.terminals[nextIdx].id);
  } else {
    renderTerminalTabs();
  }
}

function restartActiveTerminal() {
  if (!appState.activeTermId) return;
  const target = appState.terminals.find(t => t.id === appState.activeTermId);
  if (!target) return;

  const ptyPort = appState.runtime?.pty_port || (parseInt(window.location.port || "8765", 10) + 1);
  const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsHost = window.location.hostname || "127.0.0.1";
  const wsUrl = withIdeTokenUrl(`${wsProtocol}//${wsHost}:${ptyPort}`);
  _connectPtySocket(target, wsUrl, true);
}

// --- Draggable Splitters & Responsive Resize Observer ---
function initDraggableSplitters() {
  const resizerLeft = document.getElementById("resizer-left");
  const resizerRight = document.getElementById("resizer-right");
  const sidePanel = document.getElementById("side-panel");
  const inspectorPane = document.getElementById("inspector-pane");

  try {
    const savedSideW = parseInt(localStorage.getItem("gemcode_side_width") || "", 10);
    if (sidePanel && Number.isFinite(savedSideW) && savedSideW >= 180 && savedSideW <= 480) {
      sidePanel.style.width = `${savedSideW}px`;
    }
    const savedInspectorW = parseInt(localStorage.getItem("gemcode_inspector_width") || "", 10);
    if (inspectorPane && Number.isFinite(savedInspectorW) && savedInspectorW >= 280 && savedInspectorW <= 850) {
      inspectorPane.style.width = `${savedInspectorW}px`;
    }
    const savedPreset = localStorage.getItem("gemcode_layout_preset");
    if (savedPreset && ["split", "focus", "workbench"].includes(savedPreset)) {
      applyLayoutPreset(savedPreset);
    }
  } catch (_) {}

  let isDraggingLeft = false;
  let isDraggingRight = false;
  let layoutRaf = null;

  const scheduleLayout = () => {
    if (layoutRaf) return;
    layoutRaf = requestAnimationFrame(() => {
      layoutRaf = null;
      layoutInspectorViews();
    });
  };

  if (resizerLeft) {
    resizerLeft.addEventListener("mousedown", (e) => {
      e.preventDefault();
      isDraggingLeft = true;
      resizerLeft.classList.add("is-dragging");
      document.body.classList.add("is-resizing");
    });
  }

  if (resizerRight) {
    resizerRight.addEventListener("mousedown", (e) => {
      e.preventDefault();
      isDraggingRight = true;
      resizerRight.classList.add("is-dragging");
      document.body.classList.add("is-resizing");
    });
  }

  window.addEventListener("mousemove", (e) => {
    if (isDraggingLeft && sidePanel) {
      const panelLeft = sidePanel.getBoundingClientRect().left || 44;
      const newWidth = Math.max(180, Math.min(480, e.clientX - panelLeft));
      sidePanel.style.width = `${newWidth}px`;
      scheduleLayout();
    }
    if (isDraggingRight && inspectorPane) {
      const newWidth = Math.max(280, Math.min(850, window.innerWidth - e.clientX));
      inspectorPane.style.width = `${newWidth}px`;
      scheduleLayout();
    }
  });

  const stopDragging = () => {
    if (isDraggingLeft || isDraggingRight) {
      try {
        if (isDraggingLeft && sidePanel && sidePanel.style.width) {
          localStorage.setItem("gemcode_side_width", String(parseInt(sidePanel.style.width, 10)));
        }
        if (isDraggingRight && inspectorPane && inspectorPane.style.width) {
          localStorage.setItem("gemcode_inspector_width", String(parseInt(inspectorPane.style.width, 10)));
        }
      } catch (_) {}
      isDraggingLeft = false;
      isDraggingRight = false;
      if (resizerLeft) resizerLeft.classList.remove("is-dragging");
      if (resizerRight) resizerRight.classList.remove("is-dragging");
      document.body.classList.remove("is-resizing");
      layoutInspectorViews();
    }
  };

  window.addEventListener("mouseup", stopDragging);
  window.addEventListener("blur", stopDragging);
  window.addEventListener("resize", scheduleLayout);

  if (typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(scheduleLayout);
    const monacoWrap = document.getElementById("monaco-wrapper");
    const xtermWrap = document.getElementById("xterm-container");
    if (monacoWrap) ro.observe(monacoWrap);
    if (xtermWrap) ro.observe(xtermWrap);
  }
}

// --- State & Initialization ---
async function fetchInitialState() {
  try {
    const data = await apiJson("/api/state");
    appState.config = data.config || {};
    appState.runtime = data.runtime || {};
    appState.workspace = data.workspace || "";
    appState.gitBranch = data.git_branch || "main";
    appState.isRunning = data.is_running || false;
    appState.activeSessionId = data.active_session_id || null;
    appState.canUndo = !!data.can_undo;
    appState.undoCount = Number(data.undo_count || 0);
    updateUndoButtonUI();

    const wsLabel = document.getElementById("header-workspace-label");
    const wsBaseName = appState.workspace ? (appState.workspace.split(/[\\/]/).filter(Boolean).pop() || appState.workspace) : "No Workspace";
    if (wsLabel) wsLabel.textContent = wsBaseName;
    
    const welcomeWs = document.getElementById("welcome-workspace-name");
    if (welcomeWs) welcomeWs.textContent = wsBaseName;

    const statusWs = document.getElementById("status-workspace-text");
    if (statusWs) statusWs.textContent = wsBaseName;

    const statusBranch = document.getElementById("status-branch-name");
    if (statusBranch) statusBranch.textContent = appState.gitBranch || "no-workspace";

    const rawModel = appState.config.model || "gemini-flash-lite-latest";
    const chatModelSelect = document.getElementById("chat-model-select");
    if (chatModelSelect && rawModel && !Array.from(chatModelSelect.options).some(o => o.value === rawModel)) {
      const opt = document.createElement("option");
      opt.value = rawModel;
      opt.textContent = rawModel;
      chatModelSelect.appendChild(opt);
    }
    const effectiveModel = rawModel || "gemini-flash-lite-latest";
    if (chatModelSelect) chatModelSelect.value = effectiveModel;
    const statusModel = document.getElementById("status-model-name");
    if (statusModel) statusModel.textContent = effectiveModel;

    if (data.router_summary) {
      updateRouterHeaderPill(data.router_summary, data.credit_saver);
    }

    const setProvider = document.getElementById("setting-provider");
    if (setProvider) {
      setProvider.value = appState.config.provider || "gemini_api";
      setProvider.onchange = () => updateProviderVisibility(setProvider.value);
      updateProviderVisibility(setProvider.value);
    }
    const keyCountBadge = document.getElementById("setting-key-count-badge");
    if (keyCountBadge && appState.config.key_count) {
      keyCountBadge.textContent = appState.config.key_count > 1 ? `${appState.config.key_count} Keys Active` : "1 Key Active";
    }

    const setOllamaEndpoint = document.getElementById("setting-ollama-endpoint");
    if (setOllamaEndpoint) setOllamaEndpoint.value = appState.config.ollama_endpoint || "http://127.0.0.1:11434";
    const setOllamaModel = document.getElementById("setting-ollama-model");
    if (setOllamaModel && appState.config.ollama_model) {
      if (!Array.from(setOllamaModel.options).some(o => o.value === appState.config.ollama_model)) {
        const opt = document.createElement("option");
        opt.value = appState.config.ollama_model;
        opt.textContent = appState.config.ollama_model;
        setOllamaModel.appendChild(opt);
      }
      setOllamaModel.value = appState.config.ollama_model;
    }

    const setModel = document.getElementById("setting-model");
    if (setModel) setModel.value = effectiveModel;
    const setThinking = document.getElementById("setting-thinking-budget");
    if (setThinking) {
      setThinking.value = String(appState.config.thinking_budget ?? 0);
      const valEl = document.getElementById("setting-thinking-val");
      if (valEl) valEl.textContent = setThinking.value;
    }
    updateSpeedButtonUI(appState.config.thinking_budget ?? 0);
    const setApiKey = document.getElementById("setting-apikey");
    if (setApiKey) setApiKey.value = appState.config.gemini_api_key || "";
    const setWs = document.getElementById("setting-workspace");
    if (setWs) setWs.value = appState.workspace || "";
    const setCmd = document.getElementById("setting-auto-cmd");
    if (setCmd) setCmd.checked = !!appState.config.auto_approve_commands;
    const setEdit = document.getElementById("setting-auto-edit");
    if (setEdit) setEdit.checked = !!appState.config.auto_approve_file_edits;

    const setTemp = document.getElementById("setting-temperature");
    if (setTemp) {
      const tempVal = appState.config.temperature ?? 0.2;
      setTemp.value = String(tempVal);
      const tempDisp = document.getElementById("setting-temp-val");
      if (tempDisp) tempDisp.textContent = String(tempVal);
      setTemp.oninput = () => {
        if (tempDisp) tempDisp.textContent = setTemp.value;
      };
    }

    const setExecPolicy = document.getElementById("setting-execution-policy");
    const normalizedPolicy = normalizeExecutionPolicy(appState.config.execution_policy || "default");
    if (setExecPolicy) {
      setExecPolicy.value = normalizedPolicy;
    }
    updateLocalPermissionsUI(normalizedPolicy);
    applyAppearancePreferences(appState.config);
    populateUnifiedSettingsUI();

    if (window.applyEditorSettings) window.applyEditorSettings();

    const savedLang = appState.config.language || localStorage.getItem("preferred_language") || "id";
    setLanguage(savedLang, false);

    updateRunningUI(appState.isRunning);
    const projectsPromise = loadProjects();
    if (appState.workspace) {
      await Promise.all([fetchFileTree(), fetchSessions(true), projectsPromise]);
      await restoreOpenTabsState();
    } else {
      await Promise.all([fetchFileTree(), fetchSessions(false), projectsPromise]);
      appState.openTabs = [];
      appState.activeTabIndex = -1;
      appState.currentFile = null;
      renderEditorTabs();
      renderWelcomeBox();
      const fnLabel = document.getElementById("editor-filename");
      if (fnLabel) {
        fnLabel.innerHTML = `
          <i data-lucide="file-code" class="w-3.5 h-3.5 text-zinc-400"></i> Select a file
        `;
        safeCreateIcons({ root: fnLabel });
      }
      if (appState.monacoEditorInstance && typeof monaco !== "undefined") {
        if (!appState.emptyMonacoModel || appState.emptyMonacoModel.isDisposed()) {
          appState.emptyMonacoModel = monaco.editor.createModel("// Select a file from the explorer to view or edit code\n", "plaintext");
        }
        appState.monacoEditorInstance.setModel(appState.emptyMonacoModel);
      }
    }
    const savedInspectorTab = localStorage.getItem("gemcode_active_inspector_tab");
    if (savedInspectorTab) switchTab(savedInspectorTab);

    // Initial startup view: Projects & Sessions Hub unless user saved focus/workbench layout
    const curPreset = localStorage.getItem("gemcode_layout_preset") || "split";
    if (curPreset === "split") {
      toggleSidePanel("projects", true);
    } else {
      applyLayoutPreset(curPreset);
    }
  } catch (err) {
    console.error("Failed to load initial state:", err);
  }
}

// --- File Explorer & Workspace File List for @ Mentions ---
let _fileTreeSeq = 0;
async function fetchFileTree() {
  const seq = ++_fileTreeSeq;
  const container = document.getElementById("file-tree-container");
  const emptyBox = document.getElementById("explorer-empty-box");
  try {
    if (!appState.workspace) {
      appState.fileTree = null;
      appState.workspaceFiles = [];
      if (emptyBox) emptyBox.classList.remove("hidden");
      if (container) {
        container.classList.add("hidden");
        container.innerHTML = "";
      }
      return;
    }
    const data = await apiJson("/api/files");
    if (seq !== _fileTreeSeq) return;
    if (!data.success || !data.tree || !data.tree.name) {
      appState.fileTree = null;
      appState.workspaceFiles = [];
      if (emptyBox) emptyBox.classList.remove("hidden");
      if (container) {
        container.classList.add("hidden");
        container.innerHTML = "";
      }
      return;
    }

    if (emptyBox) emptyBox.classList.add("hidden");
    if (container) container.classList.remove("hidden");

    // Store tree for Command Palette Quick Open (Ctrl+P) and flat list for @ mentions
    appState.fileTree = data.tree;
    appState.workspaceFiles = [];
    extractFilePaths(data.tree, appState.workspaceFiles);

    if (container) {
      container.innerHTML = "";
      renderTreeNode(data.tree, container, 0);
      const treeSearch = document.getElementById("tree-search-input");
      if (treeSearch && treeSearch.value && typeof treeSearch.oninput === "function") {
        treeSearch.oninput();
      }
    }
  } catch (err) {
    if (seq !== _fileTreeSeq) return;
    if (container) container.innerHTML = `<div class="text-red-400 p-2">${escapeHtml(err.message)}</div>`;
  }
}

function extractFilePaths(node, list) {
  if (node.type === "file" && node.path) {
    list.push(node.path);
  }
  if (node.children && node.children.length > 0) {
    node.children.forEach(child => extractFilePaths(child, list));
  }
}

// Set to track collapsed folders
if (!appState.collapsedFolders) {
  appState.collapsedFolders = new Set();
}

function renderTreeNode(node, container, depth) {
  if (depth === 0) {
    if (node.children && node.children.length > 0) {
      node.children.forEach(child => renderTreeNode(child, container, 1));
    }
    safeCreateIcons({ root: container });
    return;
  }

  const isDir = node.type === "directory";
  const nodeWrapper = document.createElement("div");
  nodeWrapper.className = "file-tree-item select-none";

  const row = document.createElement("div");
  row.className = "file-tree-node ide-list-row flex items-center space-x-1.5 py-1 px-1.5 cursor-pointer group";
  row.style.paddingLeft = `${depth * 10}px`;
  row.dataset.name = (node.name || "").toLowerCase();
  row.dataset.path = node.path || "";
  row.dataset.isDir = isDir ? "true" : "false";

  if (isDir) {
    const isCollapsed = appState.collapsedFolders.has(node.path);
    const chevronIcon = isCollapsed ? "chevron-right" : "chevron-down";
    const folderIcon = isCollapsed ? "folder" : "folder-open";

    row.innerHTML = `
      <i data-lucide="${chevronIcon}" class="tree-chevron w-3.5 h-3.5 text-zinc-400 flex-shrink-0 transition-transform"></i>
      <i data-lucide="${folderIcon}" class="tree-folder-icon w-3.5 h-3.5 text-amber-400 flex-shrink-0"></i>
      <span class="truncate text-xs font-mono font-medium">${escapeHtml(node.name)}</span>
    `;

    const childrenContainer = document.createElement("div");
    childrenContainer.className = "file-tree-children";
    childrenContainer.style.display = isCollapsed ? "none" : "block";

    row.onclick = (e) => {
      e.stopPropagation();
      const currentlyCollapsed = appState.collapsedFolders.has(node.path);
      if (currentlyCollapsed) {
        appState.collapsedFolders.delete(node.path);
        childrenContainer.style.display = "block";
      } else {
        appState.collapsedFolders.add(node.path);
        childrenContainer.style.display = "none";
      }
      const chevronEl = row.querySelector(".tree-chevron");
      const folderEl = row.querySelector(".tree-folder-icon");
      if (chevronEl) chevronEl.setAttribute("data-lucide", currentlyCollapsed ? "chevron-down" : "chevron-right");
      if (folderEl) folderEl.setAttribute("data-lucide", currentlyCollapsed ? "folder-open" : "folder");
      safeCreateIcons({ root: row });
    };

    nodeWrapper.appendChild(row);
    nodeWrapper.appendChild(childrenContainer);

    if (node.children && node.children.length > 0) {
      node.children.forEach(child => renderTreeNode(child, childrenContainer, depth + 1));
    }
  } else {
    const ext = (node.name || "").split('.').pop().toLowerCase();
    let fileIcon = "file-code";
    let iconColor = "text-blue-400";
    if (["json", "yaml", "yml", "toml"].includes(ext)) {
      fileIcon = "file-json";
      iconColor = "text-amber-300";
    } else if (["md", "txt", "log"].includes(ext)) {
      fileIcon = "file-text";
      iconColor = "text-zinc-400";
    }

    row.innerHTML = `
      <span class="w-3.5 flex-shrink-0"></span>
      <i data-lucide="${fileIcon}" class="w-3.5 h-3.5 ${iconColor} flex-shrink-0"></i>
      <span class="truncate text-xs font-mono">${escapeHtml(node.name)}</span>
    `;

    row.onclick = () => openFileInEditor(node.path);
    row.oncontextmenu = (e) => {
      e.preventDefault();
      e.stopPropagation();
      showFileContextMenu(e, node);
    };
    nodeWrapper.appendChild(row);
  }

  // Also attach contextmenu to directory rows
  if (isDir) {
    row.oncontextmenu = (e) => {
      e.preventDefault();
      e.stopPropagation();
      showFileContextMenu(e, node);
    };
  }

  container.appendChild(nodeWrapper);
}

function collapseAllFolders() {
  document.querySelectorAll(".file-tree-node[data-is-dir='true']").forEach(row => {
    const p = row.dataset.path;
    if (p) appState.collapsedFolders.add(p);
  });
  document.querySelectorAll(".file-tree-children").forEach(el => {
    el.style.display = "none";
  });
  document.querySelectorAll(".tree-chevron").forEach(el => {
    el.setAttribute("data-lucide", "chevron-right");
  });
  document.querySelectorAll(".tree-folder-icon").forEach(el => {
    el.setAttribute("data-lucide", "folder");
  });
  const c = document.getElementById("file-tree-container");
  if (c) safeCreateIcons({ root: c });
}

function expandAllFolders() {
  if (appState.collapsedFolders) appState.collapsedFolders.clear();
  document.querySelectorAll(".file-tree-children").forEach(el => {
    el.style.display = "block";
  });
  document.querySelectorAll(".tree-chevron").forEach(el => {
    el.setAttribute("data-lucide", "chevron-down");
  });
  document.querySelectorAll(".tree-folder-icon").forEach(el => {
    el.setAttribute("data-lucide", "folder-open");
  });
  const c = document.getElementById("file-tree-container");
  if (c) safeCreateIcons({ root: c });
}

// =========================================================================
// FEATURE 1: MULTI-TAB FILE SYSTEM IN MONACO EDITOR
// =========================================================================
function renderEditorTabs() {
  const tabsBar = document.getElementById("monaco-tabs-bar");
  if (!tabsBar) return;
  tabsBar.innerHTML = "";

  if (appState.openTabs.length === 0) {
    tabsBar.classList.add("hidden");
    return;
  }
  tabsBar.classList.remove("hidden");

  appState.openTabs.forEach((tab, index) => {
    const tabEl = document.createElement("div");
    const isActive = index === appState.activeTabIndex;
    tabEl.className = `monaco-file-tab ${isActive ? "active-tab" : ""}`;
    tabEl.setAttribute("data-path", tab.path);
    tabEl.title = tab.path;

    tabEl.innerHTML = `
      <i data-lucide="file-code" class="w-3.5 h-3.5 flex-shrink-0 ${isActive ? "text-indigo-400" : "text-zinc-500"}"></i>
      <span class="monaco-tab-title">${escapeHtml(tab.title)}</span>
      <span class="tab-dirty-dot" style="${tab.isDirty ? "" : "display:none;"}"></span>
      <span class="tab-close-btn" data-index="${index}" title="Close (Ctrl+W)">
        <i data-lucide="x" class="w-3 h-3"></i>
      </span>
    `;

    tabEl.onclick = (e) => {
      const closeBtn = e.target.closest(".tab-close-btn");
      if (closeBtn) {
        e.stopPropagation();
        closeFileTab(index);
      } else {
        switchToTab(index);
      }
    };

    tabsBar.appendChild(tabEl);
  });
  safeCreateIcons({ root: tabsBar });
}

function _getOpenTabsStorageKey() {
  const ws = String(appState.workspace || "global").replace(/\\/g, "/").toLowerCase();
  return {
    tabsKey: `gemcode_open_tabs:${ws}`,
    indexKey: `gemcode_active_tab_index:${ws}`
  };
}

function bindTabModelDirtyListener(model) {
  if (!model || model.__gemcodeBound) return;
  model.__gemcodeBound = true;
  model.onDidChangeContent(() => {
    const matchedTab = appState.openTabs.find(t => t.model === model);
    if (!matchedTab) return;
    const dirty = model.getValue() !== matchedTab.savedContent;
    if (dirty !== matchedTab.isDirty) {
      matchedTab.isDirty = dirty;
      renderEditorTabs();
    }
  });
}

function saveOpenTabsState() {
  try {
    const { tabsKey, indexKey } = _getOpenTabsStorageKey();
    const paths = appState.openTabs.map(t => t.path);
    localStorage.setItem(tabsKey, JSON.stringify(paths));
    localStorage.setItem(indexKey, String(appState.activeTabIndex));
  } catch (e) {}
}

async function restoreOpenTabsState() {
  try {
    const { tabsKey, indexKey } = _getOpenTabsStorageKey();
    const raw = localStorage.getItem(tabsKey);
    if (!raw) return;
    const paths = JSON.parse(raw);
    if (!Array.isArray(paths) || paths.length === 0) return;

    const savedIndex = parseInt(localStorage.getItem(indexKey) || "0", 10);
    for (const p of paths) {
      await openFileInEditor(p, false);
    }
    if (appState.openTabs.length > 0) {
      const targetIndex = (savedIndex >= 0 && savedIndex < appState.openTabs.length) ? savedIndex : 0;
      switchToTab(targetIndex);
    }
  } catch (e) {
    console.error("Failed to restore open tabs:", e);
  }
}

function switchToTab(index) {
  if (index < 0 || index >= appState.openTabs.length) return;
  appState.activeTabIndex = index;
  const tab = appState.openTabs[index];
  appState.currentFile = tab.path;

  const fnLabel = document.getElementById("editor-filename");
  if (fnLabel) {
    fnLabel.innerHTML = `
      <i data-lucide="file-code" class="w-3.5 h-3.5 text-blue-400"></i> ${escapeHtml(tab.path)}
    `;
    safeCreateIcons({ root: fnLabel });
  }

  const fb = document.getElementById("monaco-fallback-editor");
  if (appState.monacoEditorInstance && tab.model) {
    appState.monacoEditorInstance.setModel(tab.model);
    if (fb) fb.classList.add("hidden");
    requestDiagnosticsForCurrentFile();
  } else if (fb) {
    fb.classList.remove("hidden");
    fb.value = tab.draftContent !== undefined ? tab.draftContent : (tab.savedContent || "");
    fb.oninput = () => {
      tab.draftContent = fb.value;
      const dirty = fb.value !== tab.savedContent;
      if (dirty !== tab.isDirty) {
        tab.isDirty = dirty;
        renderEditorTabs();
      }
      clearTimeout(fb._diagTimer);
      fb._diagTimer = setTimeout(() => {
        if (typeof requestDiagnosticsForCurrentFile === "function") requestDiagnosticsForCurrentFile();
      }, 650);
    };
    requestDiagnosticsForCurrentFile();
  }
  renderEditorTabs();
  saveOpenTabsState();
}

async function closeFileTab(index, force = false) {
  if (index < 0 || index >= appState.openTabs.length) return;
  const tab = appState.openTabs[index];
  if (tab.isDirty && !force) {
    const discard = await showConfirmDialog({
      title: "Unsaved Changes",
      message: `'${tab.title}' has unsaved changes. Close without saving?`,
      confirmText: "Discard & Close",
      cancelText: "Cancel",
      isDanger: true
    });
    if (!discard) return;
    index = appState.openTabs.indexOf(tab);
    if (index === -1) return;
  }

  const modelToDispose = tab.model;
  appState.openTabs.splice(index, 1);

  if (appState.openTabs.length === 0) {
    appState.activeTabIndex = -1;
    appState.currentFile = null;
    const fnLabel = document.getElementById("editor-filename");
    if (fnLabel) {
      fnLabel.innerHTML = `
        <i data-lucide="file-code" class="w-3.5 h-3.5 text-zinc-400"></i> Select a file
      `;
      safeCreateIcons({ root: fnLabel });
    }
    const fb = document.getElementById("monaco-fallback-editor");
    if (appState.monacoEditorInstance && typeof monaco !== "undefined") {
      if (!appState.emptyMonacoModel || appState.emptyMonacoModel.isDisposed()) {
        appState.emptyMonacoModel = monaco.editor.createModel("// Select a file from the explorer to view or edit code\n", "plaintext");
      }
      appState.monacoEditorInstance.setModel(appState.emptyMonacoModel);
    } else if (fb) {
      fb.value = "";
      fb.oninput = null;
    }
    renderEditorTabs();
    saveOpenTabsState();
  } else {
    const nextIndex = Math.min(index, appState.openTabs.length - 1);
    switchToTab(nextIndex);
  }

  if (modelToDispose) {
    try { modelToDispose.dispose(); } catch (e) {}
  }
}

function closeAllEditorTabs() {
  appState.openTabs.forEach(t => {
    if (t.model) {
      try { t.model.dispose(); } catch (e) {}
    }
  });
  appState.openTabs = [];
  appState.activeTabIndex = -1;
  appState.currentFile = null;
  const fnLabel = document.getElementById("editor-filename");
  if (fnLabel) {
    fnLabel.innerHTML = `
      <i data-lucide="file-code" class="w-3.5 h-3.5 text-zinc-400"></i> Select a file
    `;
    safeCreateIcons({ root: fnLabel });
  }
  if (appState.monacoEditorInstance && typeof monaco !== "undefined") {
    if (!appState.emptyMonacoModel || appState.emptyMonacoModel.isDisposed()) {
      appState.emptyMonacoModel = monaco.editor.createModel("// Select a file from the explorer to view or edit code\n", "plaintext");
    }
    appState.monacoEditorInstance.setModel(appState.emptyMonacoModel);
  }
  renderEditorTabs();
  saveOpenTabsState();
}

async function reloadOpenFileIfChanged(filePath) {
  const norm = filePath.replace(/\\/g, "/");
  const tab = appState.openTabs.find(t => t.path.replace(/\\/g, "/") === norm);
  if (!tab) return;

  try {
    const data = await apiJson(`/api/file?path=${encodeURIComponent(tab.path)}`);
    if (data.success) {
      if (tab.isDirty && tab.savedContent !== data.raw_content) {
        showToast(`External changes in '${tab.title}' skipped because tab has unsaved edits.`, "warning", 4500);
        return;
      }
      tab.savedContent = data.raw_content;
      tab.draftContent = data.raw_content;
      tab.isDirty = false;
      if (tab.model && tab.model.getValue() !== data.raw_content) {
        tab.model.setValue(data.raw_content);
      }
      const fb = document.getElementById("monaco-fallback-editor");
      if (fb && !appState.monacoEditorInstance && appState.openTabs[appState.activeTabIndex] === tab) {
        fb.value = data.raw_content;
      }
      renderEditorTabs();
    }
  } catch (e) {
    console.error("Failed to reload tab content:", e);
  }
}

let _openFileSeq = 0;
async function openFileInEditor(relPath, doSwitchTab = true) {
  const mySeq = doSwitchTab ? ++_openFileSeq : 0;
  if (doSwitchTab) switchTab("editor");
  if (typeof monaco === "undefined") {
    await ensureMonacoLoaded();
  }

  const existingIndex = appState.openTabs.findIndex(t => t.path === relPath);
  if (existingIndex !== -1) {
    if (doSwitchTab && mySeq === _openFileSeq) switchToTab(existingIndex);
    return;
  }

  const fallbackEditor = document.getElementById("monaco-fallback-editor");

  try {
    const data = await apiJson(`/api/file?path=${encodeURIComponent(relPath)}`);
    if (data.success) {
      const recheckIndex = appState.openTabs.findIndex(t => t.path === relPath);
      if (recheckIndex !== -1) {
        if (doSwitchTab && mySeq === _openFileSeq) switchToTab(recheckIndex);
        return;
      }

      const lang = getMonacoLanguage(relPath);
      let model = null;

      if (typeof monaco !== "undefined") {
        const uri = monaco.Uri.file(relPath);
        model = monaco.editor.getModel(uri);
        if (model) {
          model.setValue(data.raw_content);
          monaco.editor.setModelLanguage(model, lang);
        } else {
          model = monaco.editor.createModel(data.raw_content, lang, uri);
        }
      } else if (fallbackEditor && doSwitchTab && mySeq === _openFileSeq) {
        fallbackEditor.classList.remove("hidden");
        fallbackEditor.value = data.raw_content;
      }

      const tabObj = {
        path: relPath,
        title: relPath.split(/[\\/]/).pop() || relPath,
        model: model,
        savedContent: data.raw_content,
        draftContent: data.raw_content,
        isDirty: false
      };

      bindTabModelDirtyListener(model);

      appState.openTabs.push(tabObj);
      if (doSwitchTab && mySeq === _openFileSeq) {
        switchToTab(appState.openTabs.length - 1);
      } else {
        renderEditorTabs();
        saveOpenTabsState();
      }
    } else {
      showToast(`Error reading file: ${data.error}`, "error");
    }
  } catch (err) {
    showToast(`Failed to load file: ${err.message}`, "error");
  }
}

async function saveCurrentEditorFile() {
  const targetPath = appState.currentFile;
  if (!targetPath) return;
  const targetTab = appState.openTabs.find(t => t.path === targetPath);
  const fallbackEditor = document.getElementById("monaco-fallback-editor");
  let content = "";
  if (appState.monacoEditorInstance && targetTab && targetTab.model) {
    content = targetTab.model.getValue();
  } else if (appState.monacoEditorInstance) {
    content = appState.monacoEditorInstance.getValue();
  } else if (fallbackEditor) {
    content = fallbackEditor.value;
  }
  try {
    const data = await apiJson("/api/save-file", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        path: targetPath,
        content: content
      })
    });
    if (data.success) {
      showToast(`Saved ${targetPath}`, "success");
      appendTerminalLine(`[EDITOR] Saved: ${targetPath}`);

      if (targetTab) {
        targetTab.savedContent = content;
        targetTab.draftContent = content;
        targetTab.isDirty = false;
        renderEditorTabs();
      }

      requestDiagnosticsForCurrentFile(true);
      reloadPreviewIfRelevant(targetPath);

      const btn = document.getElementById("btn-save-code");
      if (btn) {
        btn.innerHTML = `<i data-lucide="check" class="w-3 h-3 text-emerald-400"></i> Saved`;
        safeCreateIcons({ root: btn });
        setTimeout(() => {
          btn.innerHTML = `<i data-lucide="save" class="w-3 h-3"></i> Save`;
          safeCreateIcons({ root: btn });
        }, 2000);
      }
    } else {
      showToast(`Failed to save: ${data.error}`, "error");
    }
  } catch (err) {
    showToast(`Save error: ${err.message}`, "error");
  }
}

// =========================================================================
// FEATURE 1: @ Mention File Autocomplete in Chat Input
// =========================================================================
function initMentionMenu() {
  const input = document.getElementById("chat-input");
  const menu = document.getElementById("mention-menu");
  const list = document.getElementById("mention-list");
  if (!input || !menu || !list) return;

  input.addEventListener("input", () => {
    const cursor = input.selectionStart;
    const textBefore = input.value.substring(0, cursor);
    const match = textBefore.match(/(?:^|\s)@([a-zA-Z0-9_\-\./\\]*)$/);

    if (match) {
      const query = match[1].toLowerCase();
      appState.mentionMatches = appState.workspaceFiles.filter(f => {
        const norm = f.replace(/\\/g, "/").toLowerCase();
        return norm.includes(query);
      }).slice(0, 8);

      if (appState.mentionMatches.length > 0) {
        appState.mentionActiveIndex = 0;
        renderMentionList();
        menu.classList.remove("hidden");
        return;
      }
    }
    menu.classList.add("hidden");
  });

  input.addEventListener("keydown", (e) => {
    if (menu.classList.contains("hidden")) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      appState.mentionActiveIndex = (appState.mentionActiveIndex + 1) % appState.mentionMatches.length;
      updateActiveMentionItem();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      appState.mentionActiveIndex = (appState.mentionActiveIndex - 1 + appState.mentionMatches.length) % appState.mentionMatches.length;
      updateActiveMentionItem();
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      selectMention(appState.mentionMatches[appState.mentionActiveIndex]);
    } else if (e.key === "Escape") {
      menu.classList.add("hidden");
    }
  });

  document.addEventListener("click", (e) => {
    if (!menu.contains(e.target) && e.target !== input) {
      menu.classList.add("hidden");
    }
  });
}

function renderMentionList() {
  const list = document.getElementById("mention-list");
  if (!list) return;
  list.innerHTML = "";

  appState.mentionMatches.forEach((filePath, idx) => {
    const item = document.createElement("div");
    item.className = `mention-item ${idx === appState.mentionActiveIndex ? "active" : ""}`;
    const cleanPath = filePath.replace(/\\/g, "/");
    const basename = cleanPath.split("/").pop();

    item.innerHTML = `
      <div class="flex items-center space-x-2 truncate">
        <i data-lucide="file-code" class="w-3.5 h-3.5 text-blue-400 flex-shrink-0"></i>
        <span class="font-medium text-zinc-200 truncate">${escapeHtml(basename)}</span>
        <span class="text-[10px] text-zinc-500 font-mono truncate">${escapeHtml(cleanPath)}</span>
      </div>
    `;

    item.onmousedown = (e) => {
      e.preventDefault();
      selectMention(filePath);
    };

    list.appendChild(item);
  });
  safeCreateIcons({ root: list });
}

function updateActiveMentionItem() {
  const list = document.getElementById("mention-list");
  if (!list) return;
  const items = list.querySelectorAll(".mention-item");
  items.forEach((it, idx) => {
    if (idx === appState.mentionActiveIndex) {
      it.classList.add("active");
      it.scrollIntoView({ block: "nearest" });
    } else {
      it.classList.remove("active");
    }
  });
}

function selectMention(filePath) {
  const input = document.getElementById("chat-input");
  const menu = document.getElementById("mention-menu");
  if (!input || !filePath) return;

  const cursor = input.selectionStart ?? input.value.length;
  const textBefore = input.value.substring(0, cursor);
  const textAfter = input.value.substring(cursor);

  const cleanPath = filePath.replace(/\\/g, "/");
  const replacedBefore = textBefore.replace(/@([a-zA-Z0-9_\-\./\\]*)$/, () => `@${cleanPath} `);

  input.value = replacedBefore + textAfter;
  const newPos = replacedBefore.length;
  input.setSelectionRange(newPos, newPos);
  if (menu) menu.classList.add("hidden");
  input.focus();
}

// =========================================================================
// FEATURE 2: Multi-Session Chat History & Persistence
// =========================================================================

function extractMessageText(msg) {
  if (!msg) return "";
  if (typeof msg.content === "string") return msg.content;
  if (Array.isArray(msg.content)) {
    return msg.content.map(c => typeof c === "string" ? c : (c.text || "")).filter(Boolean).join("\n");
  }
  if (Array.isArray(msg.parts)) {
    return msg.parts
      .filter(p => p && typeof p.text === "string")
      .map(p => p.text)
      .join("\n");
  }
  return "";
}

function extractMessageThought(msg) {
  if (!msg) return "";
  if (typeof msg.thought === "string") return msg.thought;
  if (Array.isArray(msg.parts)) {
    return msg.parts
      .filter(p => p && (typeof p.thought === "string" || typeof p.thinking === "string"))
      .map(p => p.thought || p.thinking)
      .join("\n");
  }
  return "";
}

function extractMessageImages(msg) {
  const images = [];
  if (!msg) return images;
  if (Array.isArray(msg.images)) {
    msg.images.forEach(img => {
      if (!img) return;
      const mimeType = img.mime_type || img.mimeType || "image/png";
      const rawData = String(img.data || img.dataUrl || "").replace(/\s+/g, "");
      if (rawData) {
        images.push({
          dataUrl: rawData.startsWith("data:") ? rawData : `data:${mimeType};base64,${rawData}`,
          mimeType
        });
      }
    });
  }
  if (Array.isArray(msg.parts)) {
    msg.parts.forEach(p => {
      const inline = p.inline_data || p.inlineData;
      if (inline && inline.data) {
        const mimeType = inline.mime_type || inline.mimeType || "image/png";
        const cleanData = String(inline.data).replace(/\s+/g, "");
        images.push({
          dataUrl: cleanData.startsWith("data:") ? cleanData : `data:${mimeType};base64,${cleanData}`,
          mimeType
        });
      }
    });
  }
  return images;
}

function extractMessageToolCalls(msg) {
  const tools = [];
  if (!msg) return tools;
  if (Array.isArray(msg.tool_calls)) {
    msg.tool_calls.forEach(tc => {
      tools.push({
        name: tc.name || (tc.function && tc.function.name) || "tool",
        args: tc.args || (tc.function && tc.function.arguments) || {}
      });
    });
  }
  if (Array.isArray(msg.parts)) {
    msg.parts.forEach(p => {
      const fc = p.functionCall || p.function_call;
      if (fc && fc.name) {
        tools.push({
          name: fc.name,
          args: fc.args || {}
        });
      }
    });
  }
  return tools;
}

function bindWelcomeQuickCards() {
  document.getElementById("welcome-card-quick-open")?.addEventListener("click", () => openCommandPalette(false));
  document.getElementById("welcome-card-attach")?.addEventListener("click", () => {
    const inp = document.getElementById("chat-input");
    if (inp) {
      if (!inp.value.endsWith("@")) inp.value += "@";
      inp.focus();
      inp.dispatchEvent(new Event("input", { bubbles: true }));
    }
  });
  document.getElementById("welcome-card-repair")?.addEventListener("click", () => startAutonomousRepair());
  document.getElementById("welcome-card-terminal")?.addEventListener("click", () => switchTab("terminal"));
}

function renderWelcomeBox() {
  const chatMessages = document.getElementById("chat-messages");
  if (!chatMessages) return;
  const wsDisplay = appState.workspace ? (appState.workspace.split(/[\\/]/).filter(Boolean).pop() || appState.workspace) : "No Workspace";

  if (!appState.workspace) {
    chatMessages.innerHTML = `
      <div id="welcome-box" class="h-full flex flex-col items-center justify-center text-center p-6 select-none my-auto max-w-xl mx-auto">
        <div class="ide-hero-emblem">
          <img src="assets/gemcode-logo.png" alt="GemCode" class="w-12 h-12 rounded-[5px] object-cover" />
        </div>
        <h2 class="text-lg font-semibold tracking-tight mb-1.5 font-sans">GemCode</h2>
        <p class="text-xs text-zinc-400 max-w-md mb-5 font-sans leading-relaxed"><span data-i18n="welcome_workspace">${escapeHtml(t("welcome_workspace", "Workspace:"))}</span> <span id="welcome-workspace-name" class="ide-workspace-pill font-mono ml-1">${escapeHtml(wsDisplay)}</span></p>
        <div class="grid grid-cols-2 gap-2.5 max-w-md w-full mb-5 font-sans text-xs">
          <button type="button" id="welcome-card-quick-open" class="ide-welcome-card">
            <span class="text-zinc-400 block text-[10.5px] font-medium mb-1.5" data-i18n="quick_open">${escapeHtml(t("quick_open", "Quick Open"))}</span>
            <span class="ide-kbd">Ctrl+P</span>
          </button>
          <button type="button" id="welcome-card-attach" class="ide-welcome-card">
            <span class="text-zinc-400 block text-[10.5px] font-medium mb-1.5" data-i18n="quick_attach">${escapeHtml(t("quick_attach", "Attach Code Context"))}</span>
            <span class="ide-kbd">@filename</span>
          </button>
          <button type="button" id="welcome-card-repair" class="ide-welcome-card">
            <span class="text-zinc-400 block text-[10.5px] font-medium mb-1.5" data-i18n="quick_repair">${escapeHtml(t("quick_repair", "Autonomous Repair"))}</span>
            <span class="ide-kbd">/repair</span>
          </button>
          <button type="button" id="welcome-card-terminal" class="ide-welcome-card">
            <span class="text-zinc-400 block text-[10.5px] font-medium mb-1.5" data-i18n="quick_terminal">${escapeHtml(t("quick_terminal", "Integrated Terminal"))}</span>
            <span class="ide-kbd">Ctrl+\`</span>
          </button>
        </div>
        <div id="welcome-actions-container" class="flex flex-wrap justify-center gap-2.5 max-w-md">
          <button id="welcome-btn-open-ws" type="button" class="matte-btn-secondary px-4 py-2 text-xs flex items-center gap-2">
            <i data-lucide="folder-open" class="w-3.5 h-3.5 text-amber-400"></i> <span>Open Workspace...</span>
          </button>
          <button id="welcome-btn-new-proj" type="button" class="matte-btn-primary px-4 py-2 text-xs flex items-center gap-2">
            <i data-lucide="folder-plus" class="w-3.5 h-3.5"></i> <span>Create New Project...</span>
          </button>
        </div>
      </div>
    `;
    const openWsBtn = document.getElementById("welcome-btn-open-ws");
    if (openWsBtn) openWsBtn.onclick = () => openWorkspaceModal();
    const newPrjBtn = document.getElementById("welcome-btn-new-proj");
    if (newPrjBtn) newPrjBtn.onclick = () => openNewProjectModal();
    bindWelcomeQuickCards();
  } else {
    chatMessages.innerHTML = `
      <div id="welcome-box" class="h-full flex flex-col items-center justify-center text-center p-6 select-none my-auto max-w-2xl mx-auto">
        <div class="ide-hero-emblem">
          <img src="assets/gemcode-logo.png" alt="GemCode" class="w-12 h-12 rounded-[5px] object-cover" />
        </div>
        <h2 class="text-lg font-semibold tracking-tight mb-1.5 font-sans">GemCode</h2>
        <p class="text-xs text-zinc-400 max-w-md mb-5 font-sans"><span data-i18n="welcome_workspace">${escapeHtml(t("welcome_workspace", "Workspace:"))}</span> <span id="welcome-workspace-name" class="ide-workspace-pill font-mono ml-1">${escapeHtml(wsDisplay)}</span></p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-w-xl w-full text-xs mb-4">
          <button type="button" class="quick-prompt starter-prompt-card" data-prompt="Analyze this workspace architecture, entry points, and dependencies.">
            <i data-lucide="file-search" class="w-4 h-4 text-sky-400 flex-shrink-0 mt-0.5"></i>
            <div class="min-w-0">
              <div class="font-semibold text-[12px]">${escapeHtml(t("btn_explore_codebase", "Explore codebase"))}</div>
              <div class="text-[11px] text-zinc-400 mt-0.5">Map architecture, modules &amp; dependencies</div>
            </div>
          </button>
          <button type="button" class="quick-prompt starter-prompt-card" data-prompt="Run test suite and autonomously repair any bugs.">
            <i data-lucide="wrench" class="w-4 h-4 text-emerald-400 flex-shrink-0 mt-0.5"></i>
            <div class="min-w-0">
              <div class="font-semibold text-[12px]">Auto Test &amp; Fix</div>
              <div class="text-[11px] text-zinc-400 mt-0.5">Execute tests &amp; repair failures automatically</div>
            </div>
          </button>
          <button type="button" class="quick-prompt starter-prompt-card" data-prompt="/review Check the codebase for security issues, edge-case bugs, and performance bottlenecks.">
            <i data-lucide="shield-alert" class="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5"></i>
            <div class="min-w-0">
              <div class="font-semibold text-[12px]">Audit &amp; Security Review</div>
              <div class="text-[11px] text-zinc-400 mt-0.5">Inspect vulnerabilities &amp; code quality</div>
            </div>
          </button>
          <button type="button" class="quick-prompt starter-prompt-card" data-prompt="/ui Build or polish an interactive UI component and verify it in Live Preview.">
            <i data-lucide="layout" class="w-4 h-4 text-indigo-400 flex-shrink-0 mt-0.5"></i>
            <div class="min-w-0">
              <div class="font-semibold text-[12px]">Design &amp; Preview UI</div>
              <div class="text-[11px] text-zinc-400 mt-0.5">Craft interface &amp; test in Device Preview</div>
            </div>
          </button>
        </div>
        <div class="flex flex-wrap justify-center gap-2 text-[11px] text-zinc-400">
          <span class="ide-workspace-pill"><span class="ide-kbd mr-1">Ctrl+P</span> Quick Open</span>
          <span class="ide-workspace-pill"><span class="ide-kbd mr-1">@</span> Attach File</span>
          <span class="ide-workspace-pill"><span class="ide-kbd mr-1">/</span> Workflows</span>
        </div>
      </div>
    `;
    bindQuickPrompts();
  }
  safeCreateIcons({ root: chatMessages });
}

async function fetchSessions(autoLoad = false) {
  try {
    const data = await apiJson("/api/sessions");
    if (data.success) {
      appState.sessions = data.sessions || [];
      if (data.active_id) appState.activeSessionId = data.active_id;
      if (appState.projects && Array.isArray(appState.projects)) {
        loadProjects(document.getElementById("input-filter-projects")?.value || "");
      }

      if (autoLoad) {
        const savedId = localStorage.getItem("gemcode_active_session");
        let targetId = null;
        if (savedId && appState.sessions.some(s => s.id === savedId)) {
          targetId = savedId;
        } else if (appState.activeSessionId && appState.sessions.some(s => s.id === appState.activeSessionId)) {
          targetId = appState.activeSessionId;
        } else if (appState.sessions.length > 0) {
          const withMsgs = appState.sessions.find(s => s.message_count > 0);
          targetId = withMsgs ? withMsgs.id : appState.sessions[0].id;
        }

        if (targetId) {
          await loadSession(targetId);
        }
      }
    }
  } catch (err) {
    console.error("Failed to fetch sessions:", err);
  }
}

function exportSession(sessionId) {
  const id = sessionId || appState.activeSessionId;
  if (!id) {
    showToast("No active session to export", "warning");
    return;
  }
  window.open(withIdeTokenUrl(`/api/sessions/export?id=${encodeURIComponent(id)}&format=markdown`), "_blank", "noopener,noreferrer");
}

async function createNewSession() {
  if (appState.isRunning || appState.isRepairing) {
    showToast("Stop active agent operation before starting a new chat.", "warning");
    return;
  }
  try {
    const data = await apiJson("/api/sessions/new", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "New Chat" })
    });
    if (data.success && data.session) {
      appState.activeSessionId = data.session.id;
      localStorage.setItem("gemcode_active_session", data.session.id);
      renderWelcomeBox();
      fetchSessions();
      appState.canUndo = false;
      appState.undoCount = 0;
      updateUndoButtonUI();
      appState.sessionTokens = { input: 0, output: 0, total: 0, exact: false, baseInput: 0, baseOutput: 0 };
      updateTokenCounterUI();
    } else {
      showToast(data.error || "Failed to create session", "error");
    }
  } catch (err) {
    console.error("Failed to create session:", err);
    showToast(`Failed to create session: ${err.message}`, "error");
  }
}

async function loadSession(sessionId) {
  if (appState.isRunning) {
    showToast("Hentikan agent terlebih dahulu sebelum berpindah sesi.", "warning");
    return;
  }
  try {
    const data = await apiJson(`/api/session?id=${encodeURIComponent(sessionId)}`);
    if (data.success && data.session) {
      appState.activeSessionId = sessionId;
      localStorage.setItem("gemcode_active_session", sessionId);
      renderProjectsTree(appState.projects, document.getElementById("input-filter-projects")?.value || "");

      const chatContainer = document.getElementById("chat-messages");
      if (!chatContainer) return;
      chatContainer.innerHTML = "";

      const msgs = data.session.messages || [];
      if (msgs.length === 0) {
        renderWelcomeBox();
        appState.sessionTokens = { input: 0, output: 0, total: 0, exact: false, baseInput: 0, baseOutput: 0 };
        updateTokenCounterUI();
        return;
      }

      let totalInputTokens = 0;
      let totalOutputTokens = 0;

      msgs.forEach(msg => {
        const role = msg.role;
        const text = extractMessageText(msg);
        const thought = extractMessageThought(msg);
        const images = extractMessageImages(msg);
        const tools = extractMessageToolCalls(msg);

        if (role === "user") {
          totalInputTokens += Math.ceil(text.length / 3.8);
          totalInputTokens += images.length * 258;
          appendUserMessage(text, images);
        } else if (role === "assistant" || role === "model") {
          totalOutputTokens += Math.ceil(text.length / 3.8);
          if (thought) totalOutputTokens += Math.ceil(thought.length / 3.8);

          const assistantDiv = createAssistantTurnElement({
            modelName: appState.config?.model || "gemini",
            thoughtText: thought && thought.trim() ? thought.trim() : "",
            tools,
            includeLiveContainers: false,
          });
          chatContainer.appendChild(assistantDiv);
          safeCreateIcons({ root: assistantDiv });
          wireAssistantTurnDom(assistantDiv);

          if (text) {
            renderMarkdownToElement(text, assistantDiv.querySelector(".markdown-body"));
          }
        }
      });

      appState.sessionTokens = {
        input: totalInputTokens,
        output: totalOutputTokens,
        total: totalInputTokens + totalOutputTokens,
        exact: false,
        baseInput: totalInputTokens,
        baseOutput: totalOutputTokens,
      };
      updateTokenCounterUI();
      scrollToBottom();
    }
  } catch (err) {
    console.error("Failed to load session:", err);
  }
}

// =========================================================================
// Custom Toast Notification System (Non-intrusive floating feedback)
// =========================================================================
const TOAST_I18N_MAP = {
  "Unable to copy to clipboard": {
    id: "Gagal menyalin ke clipboard",
    en: "Unable to copy to clipboard",
    zh: "无法复制到剪贴板",
    ja: "クリップボードにコピーできませんでした"
  },
  "Window layout reset to default": {
    id: "Tata letak jendela dikembalikan ke default",
    en: "Window layout reset to default",
    zh: "窗口布局已重置为默认",
    ja: "ウィンドウレイアウトをデフォルトにリセットしました"
  },
  "Session deleted": {
    id: "Sesi berhasil dihapus",
    en: "Session deleted",
    zh: "会话已删除",
    ja: "セッションを削除しました"
  },
  "Session renamed successfully": {
    id: "Nama sesi berhasil diperbarui",
    en: "Session renamed successfully",
    zh: "会话已重命名",
    ja: "セッション名を変更しました"
  },
  "Session title cannot be empty": {
    id: "Judul sesi tidak boleh kosong",
    en: "Session title cannot be empty",
    zh: "会话标题不能为空",
    ja: "セッションタイトルを入力してください"
  },
  "Workspace rules saved into .gemini/rules.md": {
    id: "Aturan workspace disimpan ke .gemini/rules.md",
    en: "Workspace rules saved into .gemini/rules.md",
    zh: "工作区规则已保存至 .gemini/rules.md",
    ja: "ワークスペースルールを .gemini/rules.md に保存しました"
  },
  "Project memory saved into .gemini/project_memory.md": {
    id: "Memori proyek disimpan ke .gemini/project_memory.md",
    en: "Project memory saved into .gemini/project_memory.md",
    zh: "项目记忆已保存至 .gemini/project_memory.md",
    ja: "プロジェクトメモリを .gemini/project_memory.md に保存しました"
  },
  "Saved .gemini/hooks.json": {
    id: "Berhasil menyimpan .gemini/hooks.json",
    en: "Saved .gemini/hooks.json",
    zh: "已保存 .gemini/hooks.json",
    ja: ".gemini/hooks.json を保存しました"
  },
  "Workspace closed. Back to Projects view.": {
    id: "Workspace ditutup. Kembali ke daftar Proyek.",
    en: "Workspace closed. Back to Projects view.",
    zh: "工作区已关闭，返回项目视图。",
    ja: "ワークスペースを閉じました。プロジェクト一覧に戻ります。"
  },
  "Git repository initialized successfully!": {
    id: "Repositori Git berhasil diinisialisasi!",
    en: "Git repository initialized successfully!",
    zh: "Git 仓库初始化成功！",
    ja: "Git リポジトリを初期化しました！"
  },
  "Changes committed successfully!": {
    id: "Perubahan berhasil di-commit!",
    en: "Changes committed successfully!",
    zh: "更改提交成功！",
    ja: "変更をコミットしました！"
  },
  "Please enter a commit message.": {
    id: "Masukkan pesan commit terlebih dahulu.",
    en: "Please enter a commit message.",
    zh: "请输入提交信息。",
    ja: "コミットメッセージを入力してください。"
  },
  "AI Commit Message generated!": {
    id: "Pesan commit AI berhasil dibuat!",
    en: "AI Commit Message generated!",
    zh: "已生成 AI 提交信息！",
    ja: "AI コミットメッセージを生成しました！"
  },
  "Folder selection cancelled": {
    id: "Pemilihan folder dibatalkan",
    en: "Folder selection cancelled",
    zh: "已取消文件夹选择",
    ja: "フォルダ選択をキャンセルしました"
  },
  "No active session to export": {
    id: "Tidak ada sesi aktif untuk diekspor",
    en: "No active session to export",
    zh: "没有可导出的活动会话",
    ja: "エクスポートするアクティブなセッションがありません"
  },
  "Stop active agent operation before starting a new chat.": {
    id: "Hentikan proses agent sebelum membuat chat baru.",
    en: "Stop active agent operation before starting a new chat.",
    zh: "请先停止当前代理任务再新建对话。",
    ja: "新しいチャットを開始する前に実行中のエージェントを停止してください。"
  },
  "Steering follow-up queued for next step.": {
    id: "Arahan lanjutan masuk antrean untuk langkah berikutnya.",
    en: "Steering follow-up queued for next step.",
    zh: "后续引导指令已加入下一步队列。",
    ja: "追加指示を次のステップのキューに追加しました。"
  },
  "Response copied": {
    id: "Respons disalin",
    en: "Response copied",
    zh: "回复已复制",
    ja: "応答をコピーしました"
  },
  "Prompt copied": {
    id: "Prompt disalin",
    en: "Prompt copied",
    zh: "提示词已复制",
    ja: "プロンプトをコピーしました"
  },
  "Code copied to clipboard": {
    id: "Kode disalin ke clipboard",
    en: "Code copied to clipboard",
    zh: "代码已复制到剪贴板",
    ja: "コードをクリップボードにコピーしました"
  },
  "Nothing to copy yet": {
    id: "Belum ada teks untuk disalin",
    en: "Nothing to copy yet",
    zh: "暂无可复制的内容",
    ja: "コピーする内容がまだありません"
  },
  "Inline edits accepted and saved!": {
    id: "Edit inline diterima dan disimpan!",
    en: "Inline edits accepted and saved!",
    zh: "内联编辑已接受并保存！",
    ja: "インライン編集を適用して保存しました！"
  },
  "Inline edit reverted.": {
    id: "Edit inline dibatalkan.",
    en: "Inline edit reverted.",
    zh: "内联编辑已撤销。",
    ja: "インライン編集を取り消しました。"
  },
  "Strict Offline Mode enabled (no CDN requests).": {
    id: "Mode Offline Ketat aktif (tanpa request CDN).",
    en: "Strict Offline Mode enabled (no CDN requests).",
    zh: "已启用严格离线模式（禁用 CDN 请求）。",
    ja: "厳格オフラインモードを有効にしました（CDN 通信なし）。"
  },
  "Strict Offline Mode disabled.": {
    id: "Mode Offline Ketat dinonaktifkan.",
    en: "Strict Offline Mode disabled.",
    zh: "已禁用严格离线模式。",
    ja: "厳格オフラインモードを無効にしました。"
  },
  "Select or create a spec first.": {
    id: "Pilih atau buat spec terlebih dahulu.",
    en: "Select or create a spec first.",
    zh: "请先选择或创建规范。",
    ja: "先にスペックを選択または作成してください。"
  },
  "Enter a feature spec name first.": {
    id: "Masukkan nama feature spec terlebih dahulu.",
    en: "Enter a feature spec name first.",
    zh: "请先输入功能规范名称。",
    ja: "先に機能スペック名を入力してください。"
  },
  "Enter a shell command for the hook.": {
    id: "Masukkan perintah shell untuk hook.",
    en: "Enter a shell command for the hook.",
    zh: "请输入 Hook 的 shell 命令。",
    ja: "フック用のシェルコマンドを入力してください。"
  },
  "Skill ID and instructions are required.": {
    id: "Skill ID dan instruksi wajib diisi.",
    en: "Skill ID and instructions are required.",
    zh: "Skill ID 和指令为必填项。",
    ja: "スキル ID と手順は必須です。"
  },
  "Gateway Key copied!": {
    id: "Gateway Key disalin!",
    en: "Gateway Key copied!",
    zh: "网关密钥已复制！",
    ja: "ゲートウェイキーをコピーしました！"
  },
  "Gateway URL copied!": {
    id: "Gateway URL disalin!",
    en: "Gateway URL copied!",
    zh: "网关地址已复制！",
    ja: "ゲートウェイ URL をコピーしました！"
  },
  "Snippet copied!": {
    id: "Cuplikan kode disalin!",
    en: "Snippet copied!",
    zh: "代码片段已复制！",
    ja: "スニペットをコピーしました！"
  }
};

function localizeToastMessage(message) {
  const raw = String(message || "");
  const entry = TOAST_I18N_MAP[raw];
  if (!entry) return raw;
  const lang = appState.language || "id";
  return entry[lang] || entry.en || raw;
}

function showToast(message, type = "info", duration = 3200) {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const localizedMsg = localizeToastMessage(message);

  const toast = document.createElement("div");
  toast.className = "toast-item flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl border backdrop-blur-md text-xs font-sans cursor-pointer select-none transition";

  let iconName = "info";
  let borderBgClass = "toast-info";
  let iconColor = "text-sky-400";

  if (type === "success") {
    iconName = "check";
    borderBgClass = "toast-success";
    iconColor = "text-emerald-400";
  } else if (type === "error") {
    iconName = "alert-triangle";
    borderBgClass = "toast-error";
    iconColor = "text-rose-400";
  } else if (type === "warning") {
    iconName = "alert-triangle";
    borderBgClass = "toast-warning";
    iconColor = "text-amber-400";
  }

  toast.className += ` ${borderBgClass}`;

  toast.innerHTML = `
    <div class="flex items-center gap-2 min-w-0">
      <i data-lucide="${iconName}" class="w-4 h-4 ${iconColor} flex-shrink-0"></i>
      <span class="truncate font-sans font-medium">${escapeHtml(localizedMsg)}</span>
    </div>
    <button class="text-zinc-500 hover:text-zinc-300 p-0.5 rounded transition flex-shrink-0" title="Dismiss">
      <i data-lucide="x" class="w-3.5 h-3.5"></i>
    </button>
  `;

  let isDismissed = false;
  const dismiss = () => {
    if (isDismissed) return;
    isDismissed = true;
    toast.classList.add("toast-out");
    setTimeout(() => {
      if (toast.parentNode === container) {
        container.removeChild(toast);
      }
    }, 200);
  };

  toast.onclick = dismiss;
  container.appendChild(toast);
  safeCreateIcons({ root: toast });

  if (duration > 0) {
    setTimeout(dismiss, duration);
  }
}

// =========================================================================
// Custom Styled Confirmation Dialog Modal with "Don't show again" option
// =========================================================================
let _activeConfirmResolver = null;
function showConfirmDialog({
  title = "Confirm Action",
  message = "Are you sure you want to proceed?",
  confirmText = "Confirm",
  cancelText = "Cancel",
  isDanger = true,
  storageKey = null
}) {
  if (_activeConfirmResolver) {
    _activeConfirmResolver(false);
    _activeConfirmResolver = null;
  }

  return new Promise((resolve) => {
    if (storageKey && localStorage.getItem(storageKey) === "true") {
      resolve(true);
      return;
    }

    const overlay = document.getElementById("confirm-modal-overlay");
    if (!overlay) {
      resolve(false);
      return;
    }

    const prevFocus = document.activeElement;
    const titleEl = document.getElementById("confirm-modal-title");
    const msgEl = document.getElementById("confirm-modal-message");
    const dontAskWrapper = document.getElementById("confirm-modal-dont-ask-wrapper");
    const dontAskCheckbox = document.getElementById("confirm-modal-dont-ask");
    const btnCancel = document.getElementById("confirm-modal-btn-cancel");
    const btnConfirm = document.getElementById("confirm-modal-btn-confirm");
    const iconContainer = document.getElementById("confirm-modal-icon-container");

    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;
    if (btnConfirm) btnConfirm.textContent = confirmText;
    if (btnCancel) btnCancel.textContent = cancelText;

    if (isDanger) {
      if (btnConfirm) btnConfirm.className = "px-3 py-1.5 text-xs font-medium text-white bg-red-600 hover:bg-red-500 rounded-md transition shadow font-sans";
      if (iconContainer) {
        iconContainer.className = "w-8 h-8 rounded-full bg-red-950/60 border border-red-800/40 flex items-center justify-center flex-shrink-0 text-red-400";
        setLucideIcon(iconContainer, "alert-triangle", "w-4 h-4");
      }
    } else {
      if (btnConfirm) btnConfirm.className = "px-3 py-1.5 text-xs font-medium text-white bg-blue-600 hover:bg-blue-500 rounded-md transition shadow font-sans";
      if (iconContainer) {
        iconContainer.className = "w-8 h-8 rounded-full bg-blue-950/60 border border-blue-800/40 flex items-center justify-center flex-shrink-0 text-blue-400";
        setLucideIcon(iconContainer, "help-circle", "w-4 h-4");
      }
    }

    if (storageKey && dontAskWrapper) {
      dontAskWrapper.classList.remove("hidden");
      if (dontAskCheckbox) dontAskCheckbox.checked = false;
    } else if (dontAskWrapper) {
      dontAskWrapper.classList.add("hidden");
    }

    overlay.classList.remove("hidden");
    setTimeout(() => { (isDanger ? btnCancel : btnConfirm)?.focus(); }, 20);

    let isCleaned = false;
    const finish = (val) => {
      if (isCleaned) return;
      isCleaned = true;
      _activeConfirmResolver = null;
      overlay.classList.add("hidden");
      document.removeEventListener("keydown", handleKey, true);
      if (prevFocus && typeof prevFocus.focus === "function") {
        try { prevFocus.focus(); } catch (e) {}
      }
      resolve(val);
    };
    _activeConfirmResolver = finish;

    const onConfirm = () => {
      if (storageKey && dontAskCheckbox && dontAskCheckbox.checked) {
        localStorage.setItem(storageKey, "true");
      }
      finish(true);
    };

    const onCancel = () => {
      finish(false);
    };

    const handleKey = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        onCancel();
      } else if (e.key === "Enter") {
        if (document.activeElement === dontAskCheckbox) return;
        e.preventDefault();
        e.stopPropagation();
        if (document.activeElement === btnCancel) onCancel();
        else onConfirm();
      }
    };

    if (btnConfirm) btnConfirm.onclick = onConfirm;
    if (btnCancel) btnCancel.onclick = onCancel;
    overlay.onclick = (e) => {
      if (e.target === overlay) onCancel();
    };
    document.addEventListener("keydown", handleKey, true);
  });
}

// =========================================================================
// Custom Styled Prompt Dialog Modal
// =========================================================================
let _activePromptResolver = null;
function showPromptDialog({
  title = "Input Required",
  message = "Please enter a value:",
  defaultValue = "",
  placeholder = ""
}) {
  if (_activePromptResolver) {
    _activePromptResolver(null);
    _activePromptResolver = null;
  }

  return new Promise((resolve) => {
    const overlay = document.getElementById("prompt-modal-overlay");
    if (!overlay) {
      resolve(null);
      return;
    }
    const prevFocus = document.activeElement;
    const titleEl = document.getElementById("prompt-modal-title");
    const msgEl = document.getElementById("prompt-modal-message");
    const inputEl = document.getElementById("prompt-modal-input");
    const btnCancel = document.getElementById("prompt-modal-btn-cancel");
    const btnConfirm = document.getElementById("prompt-modal-btn-confirm");

    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;
    if (inputEl) {
      inputEl.value = defaultValue;
      inputEl.placeholder = placeholder;
    }

    overlay.classList.remove("hidden");
    setTimeout(() => {
      if (inputEl) {
        inputEl.focus();
        inputEl.select();
      }
    }, 30);

    let isCleaned = false;
    const finish = (val) => {
      if (isCleaned) return;
      isCleaned = true;
      _activePromptResolver = null;
      overlay.classList.add("hidden");
      document.removeEventListener("keydown", handleKey, true);
      if (prevFocus && typeof prevFocus.focus === "function") {
        try { prevFocus.focus(); } catch (e) {}
      }
      resolve(val);
    };
    _activePromptResolver = finish;

    const onConfirm = () => {
      const val = inputEl ? inputEl.value : "";
      finish(val);
    };

    const onCancel = () => {
      finish(null);
    };

    const handleKey = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        onCancel();
      } else if (e.key === "Enter") {
        e.preventDefault();
        e.stopPropagation();
        if (document.activeElement === btnCancel) onCancel();
        else onConfirm();
      }
    };

    if (btnConfirm) btnConfirm.onclick = onConfirm;
    if (btnCancel) btnCancel.onclick = onCancel;
    overlay.onclick = (e) => {
      if (e.target === overlay) onCancel();
    };
    document.addEventListener("keydown", handleKey, true);
  });
}

// =========================================================================
// FEATURE 4: Interactive Side-by-Side Diff with Accept / Reject
// =========================================================================
function handleArtifactEvent(artifact) {
  if (appState.artifacts.length >= 50) {
    appState.artifacts.shift();
  }
  appState.artifacts.push(artifact);
  appState.selectedArtifactIndex = appState.artifacts.length - 1;
  updateArtifactSelect();

  switchTab("artifacts");
  renderSelectedArtifact();
}

function updateArtifactSelect() {
  const select = document.getElementById("artifact-history-select");
  const badge = document.getElementById("artifact-count-badge");
  if (!select) return;

  select.innerHTML = "";
  if (!Array.isArray(appState.artifacts) || appState.artifacts.length === 0) {
    const emptyOpt = document.createElement("option");
    emptyOpt.value = "";
    emptyOpt.setAttribute("data-i18n", "artifacts_zero");
    emptyOpt.textContent = t("artifacts_zero", "Artifacts (0)");
    select.appendChild(emptyOpt);
  } else {
    appState.artifacts.forEach((art, idx) => {
      const opt = document.createElement("option");
      opt.value = idx;
      opt.textContent = `${idx + 1}. ${art.title || "Artifact"}`;
      select.appendChild(opt);
    });
    select.value = appState.selectedArtifactIndex;
  }

  if (badge) {
    if (appState.artifacts.length > 0) {
      badge.style.display = "flex";
      badge.textContent = appState.artifacts.length;
    } else {
      badge.style.display = "none";
    }
  }
}

function renderSelectedArtifact() {
  const titleEl = document.getElementById("artifact-title");
  const diffWrapper = document.getElementById("monaco-diff-wrapper");
  const contentView = document.getElementById("artifact-content-view");
  const btnAccept = document.getElementById("btn-accept-diff");
  const btnReject = document.getElementById("btn-reject-diff");
  const btnSplit = document.getElementById("btn-toggle-diff-split");

  const artifact = appState.artifacts[appState.selectedArtifactIndex];
  if (!artifact) {
    if (titleEl) titleEl.textContent = t("diff_empty_title", "No diffs generated yet");
    if (btnAccept) btnAccept.classList.add("hidden");
    if (btnReject) btnReject.classList.add("hidden");
    if (btnSplit) btnSplit.classList.add("hidden");
    if (diffWrapper) diffWrapper.classList.add("hidden");
    if (contentView) {
      contentView.classList.remove("hidden");
      contentView.innerHTML = `<div class="p-6 text-center text-zinc-500 font-mono text-[11px]">${escapeHtml(t("diff_empty_title", "No diffs generated yet"))}</div>`;
    }
    return;
  }

  if (titleEl) titleEl.textContent = artifact.title || "Artifact";

  if (artifact.type === "diff") {
    if (btnAccept) btnAccept.classList.remove("hidden");
    if (btnReject) btnReject.classList.remove("hidden");
    if (btnSplit) btnSplit.classList.remove("hidden");

    const showDiff = () => {
      if (diffWrapper && appState.monacoDiffEditorInstance) {
        diffWrapper.classList.remove("hidden");
        if (contentView) contentView.classList.add("hidden");

        const lang = getMonacoLanguage(artifact.path || "");
        const originalText = artifact.original_content || "";
        const newText = artifact.new_content || "";

        setDiffEditorModels(originalText, newText, lang);

        setTimeout(() => {
          if (appState.monacoDiffEditorInstance) appState.monacoDiffEditorInstance.layout();
        }, 50);
      } else if (contentView) {
        if (diffWrapper) diffWrapper.classList.add("hidden");
        contentView.classList.remove("hidden");
        renderDiff(artifact.diff || "", contentView);
      }
    };

    showDiff();
    if (!appState.monacoDiffEditorInstance) {
      ensureMonacoLoaded().then((loaded) => {
        if (loaded && appState.artifacts[appState.selectedArtifactIndex] === artifact && appState.activeTab === "artifacts") {
          showDiff();
        }
      });
    }
  } else {
    if (btnAccept) btnAccept.classList.add("hidden");
    if (btnReject) btnReject.classList.add("hidden");
    if (btnSplit) btnSplit.classList.add("hidden");
    if (diffWrapper) diffWrapper.classList.add("hidden");

    if (contentView) {
      contentView.classList.remove("hidden");
      if (artifact.type === "file") {
        contentView.innerHTML = `<pre class="p-2 text-zinc-300"><code>${escapeHtml(artifact.content)}</code></pre>`;
      } else if (artifact.type === "image") {
        const rawImgUrl = artifact.image_url || artifact.data_url || "";
        const tokenizedImgUrl = rawImgUrl.startsWith("/api/") ? withIdeTokenUrl(rawImgUrl) : rawImgUrl;
        const srcUrl = escapeHtml(tokenizedImgUrl);
        const relPath = escapeHtml(artifact.path || "generated.png");
        const meta = escapeHtml(`${artifact.model || "gemini-nano-banana-2.1"} • ${artifact.aspect_ratio || "1:1"} • ${artifact.image_size || "1K"}`);
        contentView.innerHTML = `
          <div class="p-4 space-y-3">
            <div class="flex items-center justify-between text-[11px] font-mono text-zinc-400">
              <span>${relPath}</span>
              <span class="text-fuchsia-300">${meta}</span>
            </div>
            <div class="matte-inset-well border border-white/[0.08] rounded-lg p-3 flex items-center justify-center">
              <img src="${srcUrl}" alt="${relPath}" class="js-lightbox-img max-h-[420px] max-w-full object-contain rounded cursor-pointer" />
            </div>
            <div class="text-[11px] text-zinc-400">${escapeHtml(artifact.content || "")}</div>
          </div>`;
      } else {
        contentView.innerHTML = `<div class="p-4 text-zinc-300">${escapeHtml(artifact.content || "")}</div>`;
      }
    }
  }
}

function renderDiff(diffText, container) {
  container.innerHTML = "";
  const lines = diffText.split("\n");
  lines.forEach(line => {
    const span = document.createElement("span");
    span.className = "diff-line";
    if (line.startsWith("+") && !line.startsWith("+++")) {
      span.className += " diff-add";
    } else if (line.startsWith("-") && !line.startsWith("---")) {
      span.className += " diff-del";
    } else if (line.startsWith("@@") || line.startsWith("---") || line.startsWith("+++")) {
      span.className += " diff-header";
    }
    span.textContent = line;
    container.appendChild(span);
  });
}

// =========================================================================
// FEATURE 6: AUTONOMOUS TEST-AND-REPAIR ENGINE
// =========================================================================
async function startAutonomousRepair(testCommand) {
  if (appState.isRepairing) {
    showToast("Autonomous repair is already in progress.", "warning");
    return;
  }

  const welcome = document.getElementById("welcome-box");
  if (welcome) welcome.remove();

  appState.isRepairing = true;
  updateRunningUI(true);

  renderAutonomousRepairStartCard(testCommand || "Auto-detected test suite");

  try {
    const data = await apiJson("/api/repair", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command: testCommand || "" })
    });
    if (!data.success) {
      showToast("Failed to start autonomous repair: " + (data.error || "Unknown error"), "error");
      appState.isRepairing = false;
      updateRunningUI(false);
    }
  } catch (err) {
    showToast("Network error: " + err.message, "error");
    appState.isRepairing = false;
    updateRunningUI(false);
  }
}

function renderAutonomousRepairStartCard(command) {
  const container = document.getElementById("chat-messages");
  if (!container) return;

  const card = document.createElement("div");
  card.className = "repair-card space-y-2 select-text";
  card.id = `repair-session-${Date.now()}`;
  appState.currentRepairCard = card;

  card.innerHTML = `
    <div class="flex items-center justify-between border-b border-white/[0.08] pb-2">
      <div class="flex items-center space-x-2">
        <i data-lucide="wrench" class="w-4 h-4 text-emerald-400"></i>
        <span class="text-xs font-bold text-zinc-200">Autonomous Test-and-Repair Active</span>
      </div>
      <span class="repair-stage-pill repair-stage-running" id="repair-status-pill">
        <div class="w-2 h-2 border border-blue-400 border-t-transparent rounded-full animate-spin"></div>
        <span>Initializing...</span>
      </span>
    </div>
    <div class="text-xs text-zinc-300 font-mono flex items-center justify-between">
      <span>Command: <code class="text-blue-400 matte-inset-well px-1.5 py-0.5 rounded border border-white/[0.08]">${escapeHtml(command)}</code></span>
      <span id="repair-iter-counter" class="text-zinc-500 text-[11px]">Attempt 1/5</span>
    </div>
    <div id="repair-status-detail" class="text-[11px] text-zinc-400 font-mono py-1">
      Running test command to detect failures...
    </div>
    <div id="repair-log-preview" class="p-2 matte-inset-well border border-white/[0.08] rounded text-[10px] font-mono text-zinc-400 whitespace-pre-wrap max-h-40 overflow-y-auto hidden"></div>
  `;

  container.appendChild(card);
  safeCreateIcons({ root: card });
  scrollToBottom();
}

function updateRepairStep(data) {
  if (!appState.currentRepairCard) return;

  const pill = appState.currentRepairCard.querySelector("#repair-status-pill");
  const counter = appState.currentRepairCard.querySelector("#repair-iter-counter");
  const detail = appState.currentRepairCard.querySelector("#repair-status-detail");
  const logPreview = appState.currentRepairCard.querySelector("#repair-log-preview");

  if (counter) counter.textContent = `Attempt ${data.iteration}/${data.max_iterations || 5}`;

  if (data.stage === "running_test") {
    if (pill) {
      pill.className = "repair-stage-pill repair-stage-running";
      pill.innerHTML = `
        <div class="w-2 h-2 border border-blue-400 border-t-transparent rounded-full animate-spin"></div>
        <span>Running Tests</span>
      `;
    }
    if (detail) detail.textContent = data.message || "Running test suite...";
    if (logPreview) logPreview.classList.add("hidden");
  } else if (data.stage === "fixing") {
    if (pill) {
      pill.className = "repair-stage-pill repair-stage-fixing";
      pill.innerHTML = `
        <i data-lucide="alert-triangle" class="w-3 h-3 text-amber-400"></i>
        <span>Fixing Code</span>
      `;
      safeCreateIcons({ root: pill });
    }
    if (detail) detail.textContent = data.message || "Traceback detected. Gemini applying surgical fix...";
    if (logPreview && data.error_snippet) {
      logPreview.classList.remove("hidden");
      logPreview.textContent = data.error_snippet;
    }
  }
  scrollToBottom();
}

function handleRepairComplete(data) {
  appState.isRepairing = false;
  updateRunningUI(false);

  if (!appState.currentRepairCard) return;

  const pill = appState.currentRepairCard.querySelector("#repair-status-pill");
  const detail = appState.currentRepairCard.querySelector("#repair-status-detail");
  const logPreview = appState.currentRepairCard.querySelector("#repair-log-preview");

  if (data.success) {
    if (pill) {
      pill.className = "repair-stage-pill repair-stage-success";
      pill.innerHTML = `<i data-lucide="check-circle" class="w-3 h-3 text-emerald-400"></i> <span>Repaired & Passed</span>`;
      safeCreateIcons({ root: pill });
    }
    if (detail) {
      detail.className = "text-[11px] text-emerald-400 font-mono py-1 font-semibold";
      detail.textContent = data.message || "All tests passed cleanly!";
    }
    if (logPreview && data.output) {
      logPreview.classList.remove("hidden");
      logPreview.textContent = data.output;
    }
  } else {
    if (pill) {
      pill.className = "repair-stage-pill repair-stage-failed";
      pill.innerHTML = `<i data-lucide="x-circle" class="w-3 h-3 text-red-400"></i> <span>Repair Incomplete</span>`;
      safeCreateIcons({ root: pill });
    }
    if (detail) {
      detail.className = "text-[11px] text-red-400 font-mono py-1";
      detail.textContent = data.message || "Autonomous repair could not resolve all errors.";
    }
  }

  fetchFileTree();
  scrollToBottom();
}

let _workspaceWatchDebounce = null;
function _scheduleWorkspaceRefresh() {
  if (_workspaceWatchDebounce) clearTimeout(_workspaceWatchDebounce);
  _workspaceWatchDebounce = setTimeout(() => {
    _workspaceWatchDebounce = null;
    if (appState.workspace) {
      fetchFileTree();
      fetchGitStatus();
      (appState.openTabs || []).forEach((t) => {
        if (t && !t.isDirty && t.path) {
          reloadOpenFileIfChanged(t.path);
        }
      });
    }
  }, 600);
}

function updateSteeringPillUI(count, text = "") {
  appState.steeringQueueCount = Math.max(0, Number(count || 0));
  const pill = document.getElementById("composer-steering-pill");
  const textEl = document.getElementById("composer-steering-text");
  const countEl = document.getElementById("composer-steering-count");
  if (!pill) return;
  if (appState.steeringQueueCount > 0) {
    pill.classList.remove("hidden");
    if (textEl && text) textEl.textContent = `Queued steering: ${text.slice(0, 64)}`;
    if (countEl) countEl.textContent = String(appState.steeringQueueCount);
  } else {
    pill.classList.add("hidden");
    if (countEl) countEl.textContent = "0";
  }
}

// --- SSE Realtime Streaming ---
function initSSE() {
  if (appState._eventSource) {
    try { appState._eventSource.close(); } catch (_) {}
    appState._eventSource = null;
  }
  const eventSource = new EventSource(withIdeTokenUrl("/api/events"));
  appState._eventSource = eventSource;
  let hadError = false;

  eventSource.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data);
      if (payload.type === "connected" && hadError) {
        hadError = false;
        apiJson("/api/state").then((st) => {
          if (st && typeof st.is_running === "boolean" && !st.is_running && appState.isRunning) {
            appState.isRepairing = false;
            updateRunningUI(false);
            finishAssistantTurn();
          }
        }).catch(() => {});
      }
      handleServerEvent(payload);
    } catch (err) {
      console.error("Failed to parse SSE event:", err);
    }
  };

  eventSource.onerror = (err) => {
    hadError = true;
    console.warn("SSE stream reconnecting...", err);
  };
}

function handleServerEvent(evt) {
  const type = evt.type;
  const data = evt.data || {};

  switch (type) {
    case "connected":
      appendTerminalLine("[SSE] Gemini Agent Engine Connected.");
      break;

    case "workspace_files_changed":
      _scheduleWorkspaceRefresh();
      break;

    case "steering_queued":
      updateSteeringPillUI(data.queue_length || 1, data.prompt || "");
      break;

    case "steering_applied":
      updateSteeringPillUI(0);
      showToast(`Applied steering update at step ${data.step || ""}`, "info");
      break;

    case "checkpoint_created":
      appState.currentCheckpointId = data.checkpoint_id;
      appendTerminalLine(`[TIME-MACHINE] Checkpoint saved: ${data.checkpoint_id}`);
      if (Array.isArray(data.files)) {
        data.files.forEach(f => {
          reloadOpenFileIfChanged(f);
          reloadPreviewIfRelevant(f);
        });
      }
      break;

    case "checkpoint_rolled_back":
      showToast(`Checkpoint ${data.checkpoint_id} dipulihkan.`, "info");
      fetchFileTree();
      appState.openTabs.forEach(t => {
        reloadOpenFileIfChanged(t.path);
        reloadPreviewIfRelevant(t.path);
      });
      break;

    case "user_message":
      if (!appState.currentMsgElement) {
        appendUserMessage(data.content, data.images);
        startAssistantTurn();
      }
      break;

    case "step_start":
      updateRunningUI(true);
      const isIndonesian = data.is_id || appState.language === "id";
      const stepLabel = isIndonesian ? "Langkah" : "Step";
      const reasoningLabel = isIndonesian ? "Sedang bernalar..." : "Reasoning...";
      const stText = document.getElementById("agent-status-text");
      if (stText) stText.textContent = `${stepLabel} ${data.step}/${data.max_steps}: ${reasoningLabel}`;
      const stepCtr = document.getElementById("agent-step-counter");
      if (stepCtr) stepCtr.textContent = `${stepLabel} ${data.step}/${data.max_steps}`;
      break;

    case "thought_chunk":
      handleThoughtChunk(data.chunk);
      break;

    case "text_chunk":
      handleTextChunk(data.chunk);
      break;

    case "step_done":
      if (data.model_used && appState.currentMsgElement) {
        const badge = appState.currentMsgElement.querySelector(".assistant-model-badge");
        if (badge) {
          const reqModel = badge.getAttribute("data-requested-model") || "";
          if (reqModel && reqModel !== data.model_used) {
            badge.textContent = `${reqModel} → ${data.model_used}`;
            badge.title = `Requested: ${reqModel} | Active Backend: ${data.model_used}`;
          } else if (!reqModel) {
            badge.textContent = data.model_used;
          }
        }
      }
      break;

    case "tool_start":
      handleToolStart(data.tool, data.args);
      break;

    case "tool_result":
      handleToolResult(data.tool, data.result);
      if (data.tool === "write_file" || data.tool === "edit_file") {
        if (data.args && data.args.path) {
          reloadOpenFileIfChanged(data.args.path);
          reloadPreviewIfRelevant(data.args.path);
        }
      }
      if ((data.tool === "make_directory" || data.tool === "write_file") && data.result && data.result.success !== false && appState.workspace) {
        fetchFileTree();
      }
      break;

    case "approval_required":
      renderApprovalCard(data);
      notifyAgentEvent("approval", "Persetujuan Diperlukan", `Tool '${data.tool || "command"}' menunggu konfirmasi Anda.`);
      break;

    case "terminal_output":
      appendTerminalLine(data.line);
      break;

    case "artifact":
      handleArtifactEvent(data);
      break;

    case "agent_finished":
      updateRunningUI(false);
      if (typeof data.can_undo === "boolean") {
        appState.canUndo = data.can_undo;
        appState.undoCount = Number(data.undo_count || 0);
      }
      updateUndoButtonUI();
      finishAssistantTurn(data.checkpoint_id || appState.currentCheckpointId);
      fetchFileTree();
      fetchSessions();
      if (Array.isArray(data.modified_files)) {
        data.modified_files.forEach(f => {
          reloadOpenFileIfChanged(f);
          reloadPreviewIfRelevant(f);
        });
      }
      notifyAgentEvent("completed", "GemCode Selesai", "Agent selesai memproses instruksi Anda.");
      break;

    case "turn_undone":
      if (typeof data.can_undo === "boolean") {
        appState.canUndo = data.can_undo;
        appState.undoCount = Number(data.undo_count || 0);
        updateUndoButtonUI();
      }
      if (appState.workspace) {
        fetchFileTree();
      }
      break;

    case "milestone_update":
      handleMilestoneUpdate(data.milestones);
      break;

    case "usage":
      if (data && typeof data.total_tokens === "number") {
        appState.sessionTokens = {
          input: Number(data.prompt_tokens || 0),
          output: Number(data.output_tokens || 0),
          total: Number(data.total_tokens || 0),
          exact: !!data.exact,
          baseInput: appState.sessionTokens.baseInput || 0,
          baseOutput: appState.sessionTokens.baseOutput || 0,
        };
        updateTokenCounterUI();
      }
      break;

    case "route_meta":
      if (data && typeof data === "object") {
        renderRouteMetaChip(data);
      }
      break;

    case "credit_saver_stats":
      if (data && typeof data === "object") {
        appState.creditSaver = data;
        updateRouterHeaderPill(_routerStateCache || appState.routerSummary, data);
      }
      break;

    case "context_compacted":
      showToast(data.message || "Context window compacted!", "success");
      fetchSessions();
      break;

    case "hook_executed":
      appendTerminalLine(`[HOOK:${data.name || "hook"}] (${data.event}) ${data.success ? "PASS" : "FAIL"} -> ${data.command}`);
      if (data.output) appendTerminalLine(data.output);
      showToast(`Hook '${data.name}' ${data.success ? "passed" : "failed"}`, data.success ? "success" : "warning");
      break;

    case "spec_task_completed":
      showToast(`Spec task marked complete in ${data.slug}`, "success");
      if (appState.activeSpecSlug === data.slug) {
        loadSpecDetail(data.slug);
      }
      break;

    case "spec_autopilot_progress":
      showToast(`Spec Autopilot (${data.index}/${data.total}): ${data.task || ""}`, "info");
      break;

    case "spec_autopilot_finished":
      showToast(`Spec Autopilot selesai (${data.completed || 0}/${data.total || 0} task).`, "success");
      if (appState.activeSpecSlug === data.slug) {
        loadSpecDetail(data.slug);
      }
      break;

    case "repair_start":
      break;

    case "repair_step":
      updateRepairStep(data);
      break;

    case "repair_complete":
      handleRepairComplete(data);
      break;

    case "corp_role_update": {
      const badge = document.getElementById("corp-role-badge");
      const dept = data.department || data.division || data.label || data.role_hint || data.role || "";
      const roleTag = data.role_hint || data.role || "desk";
      if (badge && dept) {
        badge.textContent = dept;
        badge.title = `${dept} (${data.complexity_hint || data.complexity || "medium"})`;
        badge.classList.remove("hidden");
      }
      if (dept) {
        appendTerminalLine(`[CORP:${roleTag}] ${dept}`);
      }
      break;
    }

    case "status":
      appendTerminalLine(`[STATUS] ${data.message}`);
      break;
  }
}

// --- Message Rendering & Approvals ---
function updateTokenCounterUI() {
  const isExact = !!appState.sessionTokens.exact;
  appState.sessionTokens.total = (appState.sessionTokens.input || 0) + (appState.sessionTokens.output || 0);
  const counterText = document.getElementById("status-tokens-text");
  const counterContainer = document.getElementById("status-token-counter");
  const total = appState.sessionTokens.total || 0;
  if (counterText) {
    counterText.textContent = isExact || total === 0
      ? `${total.toLocaleString()} tokens`
      : `~${total.toLocaleString()} est.`;
  }
  if (counterContainer) {
    const modeLabel = isExact ? "API UsageMetadata (Exact)" : "Estimated Tokens (~chars/3.8)";
    counterContainer.title = `${modeLabel} | Input: ${(appState.sessionTokens.input || 0).toLocaleString()} | Output: ${(appState.sessionTokens.output || 0).toLocaleString()} | Total: ${total.toLocaleString()}`;
  }
}

function openImageModal(src) {
  const strSrc = String(src || "").trim();
  const isSafeUrl = /^(data:image\/(?:png|jpeg|jpg|gif|webp);base64,[A-Za-z0-9+/=]+|\/api\/workspace\/raw-image\?|https?:\/\/)/i.test(strSrc);
  if (!isSafeUrl) {
    showToast("Blocked unsafe image URL", "warning");
    return;
  }
  const modal = document.getElementById("modal-image-lightbox");
  const img = document.getElementById("lightbox-image");
  const finalSrc = strSrc.startsWith("/api/") ? withIdeTokenUrl(strSrc) : strSrc;
  if (modal && img) {
    img.src = finalSrc;
    modal.classList.remove("hidden");
  } else {
    window.open(finalSrc, "_blank", "noopener,noreferrer");
  }
}

function closeImageModal() {
  const modal = document.getElementById("modal-image-lightbox");
  if (modal) {
    modal.classList.add("hidden");
    const img = document.getElementById("lightbox-image");
    if (img) img.src = "";
  }
}
window.openImageModal = openImageModal;
window.closeImageModal = closeImageModal;

function appendUserMessage(text, images) {
  const welcome = document.getElementById("welcome-box");
  if (welcome) welcome.remove();

  if (text) {
    appState.sessionTokens.input += Math.ceil(text.length / 3.8);
  }
  if (images && images.length > 0) {
    appState.sessionTokens.input += images.length * 258;
  }
  updateTokenCounterUI();

  const container = document.getElementById("chat-messages");
  if (!container) return;

  const msgDiv = document.createElement("div");
  msgDiv.className = "user-turn";
  const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  let imagesHtml = "";
  if (images && images.length > 0) {
    imagesHtml = `
      <div class="chat-images-grid">
        ${images.map(img => {
          const raw = String(img.data || img.dataUrl || "").replace(/\s+/g, "");
          const rawMime = img.mime_type || img.mimeType || "";
          const safeMime = /^(image\/(?:png|jpeg|jpg|gif|webp))$/i.test(rawMime) ? rawMime : "image/png";
          const fullSrc = /^data:image\/(?:png|jpeg|jpg|gif|webp);base64,[A-Za-z0-9+/=]+$/i.test(raw)
            ? raw
            : `data:${safeMime};base64,${raw.replace(/[^A-Za-z0-9+/=]/g, "")}`;
          return `<img src="${escapeHtml(fullSrc)}" class="js-lightbox-img chat-image-thumb" alt="Screenshot" title="Click to open full size">`;
        }).join("")}
      </div>
    `;
  }

  msgDiv.innerHTML = `
    <div class="user-turn-header">
      <span class="flex items-center gap-1.5 font-mono text-zinc-400">
        <span class="w-1.5 h-1.5 rounded-full bg-zinc-400"></span> You
      </span>
      <div class="flex items-center gap-1">
        ${text ? `
          <button type="button" class="turn-action-btn btn-copy-user-prompt" title="Copy prompt">
            <i data-lucide="copy" class="w-3 h-3"></i>
          </button>
          <button type="button" class="turn-action-btn btn-reuse-user-prompt" title="Reuse in composer">
            <i data-lucide="corner-up-left" class="w-3 h-3"></i>
          </button>
        ` : ''}
        <span class="text-[9px] text-zinc-500 font-mono ml-1">${timeStr}</span>
      </div>
    </div>
    ${imagesHtml}
    ${text ? `<div class="user-turn-content">${escapeHtml(text)}</div>` : ''}
  `;
  if (text) {
    const copyPromptBtn = msgDiv.querySelector(".btn-copy-user-prompt");
    if (copyPromptBtn) copyPromptBtn.onclick = () => copyTextSafe(text, "Prompt copied");
    const reusePromptBtn = msgDiv.querySelector(".btn-reuse-user-prompt");
    if (reusePromptBtn) {
      reusePromptBtn.onclick = () => {
        const inputEl = document.getElementById("chat-input");
        if (!inputEl) return;
        inputEl.value = text;
        inputEl.dispatchEvent(new Event("input"));
        inputEl.focus();
      };
    }
  }
  container.appendChild(msgDiv);
  safeCreateIcons({ root: msgDiv });
  scrollToBottom(true);
}

function toggleToolDetailDrawer(assistantTurnBody, chipEl) {
  if (!assistantTurnBody || !chipEl) return;
  const detailText = chipEl.dataset.toolDetail || "";
  if (!detailText) return;
  let drawer = assistantTurnBody.querySelector(".tool-detail-drawer");
  const chipKey = chipEl.id || chipEl.dataset.toolName || "";
  if (drawer && drawer.dataset.activeChip === chipKey && !drawer.classList.contains("hidden")) {
    drawer.classList.add("hidden");
    return;
  }
  if (!drawer) {
    drawer = document.createElement("pre");
    drawer.className = "tool-detail-drawer";
    const toolsContainer = assistantTurnBody.querySelector(".tools-container");
    if (toolsContainer && toolsContainer.nextSibling) {
      assistantTurnBody.insertBefore(drawer, toolsContainer.nextSibling);
    } else {
      assistantTurnBody.appendChild(drawer);
    }
  }
  drawer.dataset.activeChip = chipKey;
  drawer.textContent = detailText;
  drawer.classList.remove("hidden");
}

function wireThinkingAccordion(rootEl) {
  const thHeader = rootEl?.querySelector(".thinking-header");
  const thBody = rootEl?.querySelector(".thinking-body");
  if (!thHeader || !thBody) return;
  const thChevron = thHeader.querySelector("[data-lucide='chevron-down']");
  thHeader.onclick = () => {
    const isHidden = thBody.style.display === "none";
    thBody.style.display = isHidden ? "block" : "none";
    if (thChevron) thChevron.style.transform = isHidden ? "rotate(0deg)" : "rotate(-90deg)";
  };
}

function createAssistantTurnElement({ modelName = "gemini", thoughtText = "", tools = [], includeLiveContainers = true } = {}) {
  const assistantDiv = document.createElement("div");
  assistantDiv.className = "assistant-turn space-y-2";
  const modelBadgeHtml = `<span class="assistant-model-badge text-[10px] font-mono px-2 py-0.5 rounded-full bg-white/[0.06] border border-white/[0.09]" data-requested-model="${escapeHtml(modelName)}">${escapeHtml(modelName)}</span>`;

  const thinkingBoxHtml = `
    <div class="thinking-box" style="display: ${thoughtText ? "block" : "none"};">
      <div class="thinking-header cursor-pointer select-none">
        <span class="flex items-center gap-1.5 font-mono text-[11px] text-zinc-400">
          <i data-lucide="terminal" class="w-3 h-3 text-zinc-500"></i>
          <span>${escapeHtml(t("lbl_reasoning_trace", "Jejak Penalaran"))}</span>
        </span>
        <i data-lucide="chevron-down" class="w-3 h-3 text-zinc-500 transition-transform duration-200" style="transform: rotate(-90deg);"></i>
      </div>
      <div class="thinking-body" style="display: none;">${thoughtText ? escapeHtml(thoughtText) : ""}</div>
    </div>
  `;

  const liveExtrasHtml = includeLiveContainers ? `
      <div class="milestone-box space-y-1.5 p-2.5" style="display: none;">
        <div class="flex items-center justify-between text-[11px] font-sans pb-1 border-b border-white/[0.08]">
          <span class="flex items-center gap-1.5 font-medium text-zinc-300">
            <i data-lucide="list-todo" class="w-3.5 h-3.5 text-indigo-400"></i>
            <span>${escapeHtml(t("lbl_execution_milestones", "Tahapan Eksekusi"))}</span>
          </span>
          <span class="milestone-counter text-[10px] font-mono text-zinc-500">0/0</span>
        </div>
        <div class="milestone-items space-y-1 text-xs"></div>
      </div>
  ` : "";

  const toolsHtml = (Array.isArray(tools) && tools.length > 0) ? tools.map((toolItem, idx) => {
    const argsStr = JSON.stringify(toolItem.args || {});
    return `
      <div id="hist-tool-${Date.now()}-${idx}" class="tool-chip success inspectable" data-tool-name="${escapeHtml(toolItem.name)}" data-tool-detail="${escapeHtml(`Tool: ${toolItem.name}\nArgs: ${JSON.stringify(toolItem.args || {}, null, 2)}`)}" title="Click to inspect arguments">
        <i data-lucide="check-circle" class="w-3.5 h-3.5 text-emerald-400"></i>
        <span class="font-semibold font-mono">${escapeHtml(toolItem.name)}</span>
        <span class="text-zinc-400 truncate max-w-xs font-mono text-[11px]">${escapeHtml(argsStr)}</span>
      </div>
    `;
  }).join("") : "";

  assistantDiv.innerHTML = `
    <div class="assistant-turn-header">
      <span class="w-2 h-2 rounded-full bg-emerald-500"></span>
      <span class="font-semibold font-mono">Agent</span>
      <span class="opacity-40">•</span>
      ${modelBadgeHtml}
      <span class="turn-elapsed-badge hidden text-[9.5px] font-mono px-1.5 py-0.5 rounded bg-white/[0.04] border border-white/[0.08] text-zinc-400"></span>
      <span class="turn-tokens-badge hidden text-[9.5px] font-mono px-1.5 py-0.5 rounded bg-white/[0.04] border border-white/[0.08] text-zinc-400" title="Estimated output tokens for this turn"></span>
      <div class="ml-auto flex items-center gap-1">
        <button type="button" class="turn-action-btn btn-copy-reply" title="Copy response markdown">
          <i data-lucide="copy" class="w-3 h-3"></i><span>Copy</span>
        </button>
        <button type="button" class="turn-action-btn btn-regenerate-reply" title="Regenerate response from preceding prompt">
          <i data-lucide="refresh-cw" class="w-3 h-3"></i><span>Retry</span>
        </button>
      </div>
    </div>
    <div class="assistant-turn-body space-y-2">
      ${liveExtrasHtml}
      ${thinkingBoxHtml}
      <div class="tools-container flex flex-wrap gap-1">${toolsHtml}</div>
      ${includeLiveContainers ? '<div class="approval-container space-y-2"></div>' : ''}
      <div class="markdown-body text-zinc-200"></div>
    </div>
  `;
  return assistantDiv;
}

function wireAssistantTurnDom(assistantDiv) {
  if (!assistantDiv) return;
  wireThinkingAccordion(assistantDiv);
  const bodyEl = assistantDiv.querySelector(".assistant-turn-body");
  assistantDiv.querySelectorAll(".tool-chip.inspectable").forEach((chip) => {
    chip.onclick = () => toggleToolDetailDrawer(bodyEl, chip);
  });
  const copyBtn = assistantDiv.querySelector(".btn-copy-reply");
  if (copyBtn) {
    copyBtn.onclick = async () => {
      const mdEl = assistantDiv.querySelector(".markdown-body");
      const raw = mdEl?.dataset?.rawMd || mdEl?.innerText || "";
      if (!raw.trim()) {
        showToast("Nothing to copy yet", "info");
        return;
      }
      const ok = await copyTextSafe(raw, "Response copied");
      if (ok) {
        const lbl = copyBtn.querySelector("span");
        if (lbl) {
          lbl.textContent = "Copied!";
          setTimeout(() => { lbl.textContent = "Copy"; }, 1400);
        }
      }
    };
  }
  const regenBtn = assistantDiv.querySelector(".btn-regenerate-reply");
  if (regenBtn) {
    regenBtn.onclick = () => {
      if (appState.isRunning) {
        showToast("Stop the active run before regenerating.", "warning");
        return;
      }
      let prev = assistantDiv.previousElementSibling;
      let promptText = "";
      while (prev) {
        if (prev.classList.contains("user-turn")) {
          const contentEl = prev.querySelector(".user-turn-content");
          const candidate = (contentEl?.textContent || "").trim();
          if (candidate && !candidate.startsWith("[Steering]")) {
            promptText = candidate;
            break;
          }
        }
        prev = prev.previousElementSibling;
      }
      const chatInput = document.getElementById("chat-input");
      const sendBtn = document.getElementById("btn-send-chat");
      if (!promptText || !chatInput || !sendBtn) {
        showToast("No preceding prompt found to retry.", "warning");
        return;
      }
      chatInput.value = promptText;
      sendBtn.click();
    };
  }
}

function startAssistantTurn() {
  const container = document.getElementById("chat-messages");
  if (!container) return;

  const activeModelName = document.getElementById("chat-model-select")?.value || (appState.config && appState.config.model) || "gemini";
  const assistantDiv = createAssistantTurnElement({ modelName: activeModelName, includeLiveContainers: true });

  container.appendChild(assistantDiv);
  safeCreateIcons({ root: assistantDiv });

  appState.currentMsgElement = assistantDiv;
  appState.currentThinkingElement = assistantDiv.querySelector(".thinking-box");
  appState.currentMilestoneElement = assistantDiv.querySelector(".milestone-box");
  appState.currentThinkingContent = "";
  appState.currentTextContent = "";
  appState.turnStartedAt = performance.now();

  wireAssistantTurnDom(assistantDiv);
  scrollToBottom();
}

function handleThoughtChunk(chunk) {
  if (chunk) {
    appState.sessionTokens.output += Math.ceil(chunk.length / 3.8);
    updateTokenCounterUI();
  }
  if (!appState.currentThinkingElement) return;
  appState.currentThinkingElement.style.display = "block";
  appState.currentThinkingContent += chunk;
  const body = appState.currentThinkingElement.querySelector(".thinking-body");
  if (!body) return;
  body.textContent = appState.currentThinkingContent;
  body.scrollTop = body.scrollHeight;
  scrollToBottom();
}

function handleTextChunk(chunk) {
  if (chunk) {
    appState.sessionTokens.output += Math.ceil(chunk.length / 3.8);
    updateTokenCounterUI();
  }
  if (!appState.currentMsgElement) return;
  appState.currentTextContent += chunk;
  const targetBody = appState.currentMsgElement.querySelector(".markdown-body");
  if (!targetBody) return;
  appState.pendingMarkdownTarget = targetBody;
  if (!appState.markdownRafId) {
    appState.markdownRafId = requestAnimationFrame(() => {
      appState.markdownRafId = null;
      if (appState.pendingMarkdownTarget) {
        renderMarkdownToElement(appState.currentTextContent, appState.pendingMarkdownTarget, true);
        scrollToBottom();
      }
    });
  }
}

function flushPendingMarkdownRender() {
  if (appState.markdownRafId) {
    cancelAnimationFrame(appState.markdownRafId);
    appState.markdownRafId = null;
  }
  if (appState.pendingMarkdownTarget && appState.currentTextContent) {
    renderMarkdownToElement(appState.currentTextContent, appState.pendingMarkdownTarget, false);
    appState.pendingMarkdownTarget = null;
  }
}

function renderKatexSafe(html) {
  if (!html || !html.includes("$")) return html;
  const offlineRender = window.__GemCodeOfflineToolkit?.renderMathToHtml;
  if (!window.katex && !offlineRender) return html;
  try {
    const parts = html.split(/(<pre[\s\S]*?<\/pre>|<code[\s\S]*?<\/code>)/gi);
    return parts.map((part, idx) => {
      if (idx % 2 === 1) return part; // Never mutate code/pre contents
      return part
        .replace(/\$\$([\s\S]*?)\$\$/g, (match, expr) => {
          try {
            if (window.katex) return katex.renderToString(expr, { throwOnError: false, displayMode: true });
            return offlineRender ? offlineRender(expr, true) : match;
          } catch (e) { return match; }
        })
        .replace(/\$([^\$\n]+)\$/g, (match, expr) => {
          try {
            if (window.katex) return katex.renderToString(expr, { throwOnError: false, displayMode: false });
            return offlineRender ? offlineRender(expr, false) : match;
          } catch (e) { return match; }
        });
    }).join("");
  } catch (e) {
    return html;
  }
}

function sanitizeHtmlFallback(html) {
  if (!html || typeof DOMParser === "undefined") return escapeHtml(String(html || ""));
  try {
    const doc = new DOMParser().parseFromString(String(html), "text/html");
    const blockedTags = new Set(["script", "style", "iframe", "object", "embed", "form", "input", "button", "textarea", "select", "meta", "link", "base", "svg", "math"]);
    doc.body.querySelectorAll("*").forEach(el => {
      const tag = (el.tagName || "").toLowerCase();
      if (blockedTags.has(tag)) {
        el.remove();
        return;
      }
      Array.from(el.attributes).forEach(attr => {
        const name = attr.name.toLowerCase();
        const valCompact = (attr.value || "").replace(/[\u0000-\u0020]+/g, "").toLowerCase();
        if (name.startsWith("on") || name === "srcdoc" || name === "formaction") {
          el.removeAttribute(attr.name);
        } else if ((name === "href" || name === "src" || name === "xlink:href") && (valCompact.startsWith("javascript:") || valCompact.startsWith("data:text/html") || valCompact.startsWith("vbscript:"))) {
          el.removeAttribute(attr.name);
        } else if (name === "style" && /(expression\s*\(|javascript:|vbscript:|url\s*\()/i.test(attr.value || "")) {
          el.removeAttribute(attr.name);
        }
      });
      if (tag === "a" && el.getAttribute("href")) {
        el.setAttribute("target", "_blank");
        el.setAttribute("rel", "noopener noreferrer");
      }
    });
    return doc.body.innerHTML;
  } catch (e) {
    return escapeHtml(String(html));
  }
}

function renderMarkdownToElement(rawText, container, isStreaming = false) {
  if (!container) return;
  let processed = rawText || "";
  if (container.dataset.rawMd === processed && container.dataset.streaming === String(!!isStreaming)) {
    return;
  }
  let html = parseMarkdownSafe(processed);

  // GitHub Alerts transformation - Muted Technical Diagnostics Style
  html = html.replace(/<blockquote>\s*<p>\[!NOTE\]\s*([\s\S]*?)<\/p>\s*<\/blockquote>/gi, '<blockquote class="alert-note"><strong class="text-zinc-300 font-mono text-[10px] tracking-wider uppercase">NOTE:</strong> $1</blockquote>');
  html = html.replace(/<blockquote>\s*<p>\[!TIP\]\s*([\s\S]*?)<\/p>\s*<\/blockquote>/gi, '<blockquote class="alert-tip"><strong class="text-emerald-400 font-mono text-[10px] tracking-wider uppercase">TIP:</strong> $1</blockquote>');
  html = html.replace(/<blockquote>\s*<p>\[!IMPORTANT\]\s*([\s\S]*?)<\/p>\s*<\/blockquote>/gi, '<blockquote class="alert-important"><strong class="text-zinc-300 font-mono text-[10px] tracking-wider uppercase">IMPORTANT:</strong> $1</blockquote>');
  html = html.replace(/<blockquote>\s*<p>\[!WARNING\]\s*([\s\S]*?)<\/p>\s*<\/blockquote>/gi, '<blockquote class="alert-warning"><strong class="text-amber-400 font-mono text-[10px] tracking-wider uppercase">WARNING:</strong> $1</blockquote>');
  html = html.replace(/<blockquote>\s*<p>\[!CAUTION\]\s*([\s\S]*?)<\/p>\s*<\/blockquote>/gi, '<blockquote class="alert-caution"><strong class="text-red-400 font-mono text-[10px] tracking-wider uppercase">CAUTION:</strong> $1</blockquote>');

  // Security: DOMPurify XSS Sanitization with offline DOMParser fallback (disallow arbitrary inline style overlay injection)
  if (window.DOMPurify) {
    html = DOMPurify.sanitize(html, {
      ADD_TAGS: ["blockquote", "pre", "code", "span", "details", "summary"],
      ADD_ATTR: ["data-lucide", "class", "target", "rel"]
    });
  } else {
    html = sanitizeHtmlFallback(html);
  }

  // Render KaTeX Math safely outside <pre>/<code> blocks BEFORE inserting into DOM
  if (html && html.includes("$") && !window.katex && !isStreaming) {
    ensureKatexLoaded().then((katexLib) => {
      if (katexLib && container.isConnected && container.dataset.rawMd === processed) {
        container.dataset.streaming = "";
        renderMarkdownToElement(processed, container, false);
      }
    });
  }
  container.dataset.rawMd = processed;
  container.dataset.streaming = String(!!isStreaming);
  if (!isStreaming || (html && html.includes("$"))) {
    html = renderKatexSafe(html);
  }
  container.innerHTML = html;

  container.querySelectorAll("a[href]").forEach(a => {
    a.setAttribute("target", "_blank");
    a.setAttribute("rel", "noopener noreferrer");
  });

  // Add Copy Button to Pre Code blocks
  container.querySelectorAll("pre").forEach(pre => {
    if (!pre.parentElement.classList.contains("code-block-wrapper")) {
      const wrapper = document.createElement("div");
      wrapper.className = "code-block-wrapper";
      pre.parentNode.insertBefore(wrapper, pre);
      wrapper.appendChild(pre);

      const copyBtn = document.createElement("button");
      copyBtn.className = "code-copy-btn";
      copyBtn.textContent = "Copy";
      copyBtn.onclick = async () => {
        const ok = await copyTextSafe(pre.textContent || "", "");
        if (ok) {
          copyBtn.textContent = "Copied!";
          copyBtn.classList.add("copied");
          setTimeout(() => {
            copyBtn.textContent = "Copy";
            copyBtn.classList.remove("copied");
          }, 1500);
        }
      };
      wrapper.appendChild(copyBtn);
    }
  });

  // Render Mermaid diagrams after stream settles (lazy-loaded or offline SVG fallback)
  const mermaidBlocks = !isStreaming ? container.querySelectorAll("pre code.language-mermaid") : [];
  if (mermaidBlocks.length > 0) {
    ensureMermaidLoaded().then((mmd) => {
      const renderOfflineSvg = window.__GemCodeOfflineToolkit?.renderMermaidSvg;
      mermaidBlocks.forEach((mermaidBlock) => {
        const parent = mermaidBlock.parentElement;
        if (!parent || !parent.isConnected) return;
        const graphDef = mermaidBlock.textContent || "";
        const mermaidDiv = document.createElement("div");
        mermaidDiv.className = "mermaid p-3 bg-black rounded-lg text-center overflow-x-auto";
        if (mmd) {
          mermaidDiv.textContent = graphDef;
          parent.replaceWith(mermaidDiv);
          mmd.run({ nodes: [mermaidDiv] }).catch(err => console.warn("Mermaid error:", err));
        } else if (renderOfflineSvg) {
          mermaidDiv.innerHTML = renderOfflineSvg(graphDef);
          parent.replaceWith(mermaidDiv);
        }
      });
    });
  }

  // Lazy-highlight code blocks once stream settles (Prism or offline tokenizer)
  if (!isStreaming) {
    const codeBlocks = container.querySelectorAll("pre code:not(.language-mermaid)");
    if (codeBlocks.length > 0) {
      ensurePrismLoaded().then((prism) => {
        if (prism) {
          codeBlocks.forEach(b => { try { prism.highlightElement(b); } catch (_) {} });
        } else if (window.__GemCodeOfflineToolkit?.highlightElement) {
          codeBlocks.forEach(b => { try { window.__GemCodeOfflineToolkit.highlightElement(b); } catch (_) {} });
        }
      });
    }
  }
}

function handleToolStart(toolName, args) {
  if (!appState.currentMsgElement) return;
  const toolsContainer = appState.currentMsgElement.querySelector(".tools-container");
  if (!toolsContainer) return;
  const chipId = `tool-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

  const chip = document.createElement("div");
  chip.id = chipId;
  chip.className = "tool-chip running";
  chip.dataset.toolName = toolName;
  chip.dataset.toolArgs = JSON.stringify(args || {}, null, 2);
  chip.innerHTML = `
    <div class="w-2.5 h-2.5 border border-blue-400 border-t-transparent rounded-full animate-spin"></div>
    <span class="font-semibold text-blue-300 font-mono">${escapeHtml(toolName)}</span>
    <span class="text-zinc-400 truncate max-w-xs font-mono text-[11px]">${escapeHtml(JSON.stringify(args))}</span>
  `;
  toolsContainer.appendChild(chip);

  if (!Array.isArray(appState.activeTools[toolName])) {
    appState.activeTools[toolName] = [];
  }
  appState.activeTools[toolName].push(chipId);
  appendTerminalLine(`[TOOL START] ${toolName} -> ${JSON.stringify(args)}`);
  scrollToBottom();
}

function handleToolResult(toolName, result) {
  const safeRes = result && typeof result === "object" ? result : {};
  const queue = appState.activeTools[toolName];
  const chipId = Array.isArray(queue) && queue.length > 0 ? queue.shift() : null;
  if (chipId) {
    const chip = document.getElementById(chipId);
    if (chip) {
      const isSuccess = safeRes.success !== false;
      const errMsg = safeRes.error
        ? String(safeRes.error).split(/\r?\n/)[0].slice(0, 80)
        : (Array.isArray(safeRes.diagnostics_errors) && safeRes.diagnostics_errors.length > 0
          ? `${safeRes.diagnostics_errors.length} diag err`
          : "");
      const summaryLabel = isSuccess
        ? (safeRes.path ? String(safeRes.path) : (errMsg ? `Completed (${errMsg})` : "Completed"))
        : (errMsg || "Error");
      const diagSummary = Array.isArray(safeRes.diagnostics_errors) && safeRes.diagnostics_errors.length > 0
        ? `\nDiagnostics:\n${safeRes.diagnostics_errors.map(d => `- L${d.line || "?"}: ${d.message || ""}`).join("\n")}`
        : "";
      const outSnippet = safeRes.output || safeRes.message || safeRes.diff || "";
      chip.dataset.toolDetail = [
        `Tool: ${toolName} (${isSuccess ? "OK" : "ERROR"})`,
        chip.dataset.toolArgs ? `Args:\n${chip.dataset.toolArgs}` : "",
        safeRes.error ? `Error:\n${safeRes.error}` : "",
        diagSummary.trim(),
        outSnippet ? `Output:\n${String(outSnippet).slice(0, 1200)}` : "",
      ].filter(Boolean).join("\n\n");
      chip.className = `tool-chip ${isSuccess ? "success" : "error"} inspectable`;
      chip.title = "Click to inspect tool arguments & output";
      let extraBtnHtml = "";
      if (toolName === "make_directory" && isSuccess && safeRes.path) {
        const createdPath = String(safeRes.path);
        const normCreated = createdPath.replace(/[\\/]+$/, "").toLowerCase();
        const normCurrent = (appState.workspace || "").replace(/[\\/]+$/, "").toLowerCase();
        if (normCreated && normCreated !== normCurrent) {
          extraBtnHtml = `
            <button type="button" class="btn-open-created-ws ml-2 px-2 py-0.5 bg-indigo-600/80 hover:bg-indigo-500 text-white rounded text-[10px] font-sans font-medium flex items-center gap-1 transition cursor-pointer" title="Buka folder ini di File Explorer tanpa menutup chat">
              <i data-lucide="folder-open" class="w-3 h-3"></i> Buka di Workspace
            </button>
          `;
        }
      }
      chip.innerHTML = `
        <i data-lucide="${isSuccess ? "check-circle" : "alert-circle"}" class="w-3.5 h-3.5 ${isSuccess ? "text-emerald-400" : "text-red-400"}"></i>
        <span class="font-semibold font-mono">${escapeHtml(toolName)}</span>
        <span class="text-zinc-400 font-mono text-[11px] truncate max-w-xs">${escapeHtml(summaryLabel)}</span>
        ${extraBtnHtml}
      `;
      chip.onclick = (e) => {
        if (e.target.closest(".btn-open-created-ws")) return;
        toggleToolDetailDrawer(chip.closest(".assistant-turn-body"), chip);
      };
      const openWsBtn = chip.querySelector(".btn-open-created-ws");
      if (openWsBtn && safeRes.path) {
        openWsBtn.onclick = async () => {
          await switchWorkspace(safeRes.path, true);
          toggleSidePanel("explorer");
        };
      }
      safeCreateIcons({ root: chip });
    }
  }
  appendTerminalLine(`[TOOL RESULT] ${toolName}: ${JSON.stringify(safeRes).substring(0, 200)}...`);
}

function renderApprovalCard(data) {
  if (!appState.currentMsgElement) return;
  const appContainer = appState.currentMsgElement.querySelector(".approval-container");
  if (!appContainer) return;
  const card = document.createElement("div");
  card.className = "approval-card";
  card.id = `approval-${data.request_id}`;

  card.innerHTML = `
    <div class="flex items-start justify-between">
      <div class="space-y-1">
        <div class="flex items-center gap-2">
          <i data-lucide="shield-alert" class="w-4 h-4 text-amber-400"></i>
          <span class="text-xs font-bold text-amber-300 uppercase tracking-wider">Approval Required</span>
        </div>
        <p class="text-xs text-zinc-300 font-mono">${escapeHtml(data.description)}</p>
        <div class="p-2 matte-inset-well rounded border border-white/[0.08] text-[11px] font-mono text-zinc-300 whitespace-pre-wrap max-h-36 overflow-y-auto">
          ${escapeHtml(JSON.stringify(data.args, null, 2))}
        </div>
      </div>
      <div class="flex flex-col gap-1.5 ml-4 flex-shrink-0">
        <button class="btn-approve px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded text-xs font-semibold flex items-center gap-1.5 shadow transition cursor-pointer">
          <i data-lucide="check" class="w-3.5 h-3.5"></i> Allow
        </button>
        <button class="btn-approve-turn px-3 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded text-xs font-semibold flex items-center gap-1.5 shadow transition cursor-pointer" title="Izinkan semua aksi serupa pada giliran ini">
          <i data-lucide="check-check" class="w-3.5 h-3.5"></i> Allow All (Turn)
        </button>
        <button class="btn-reject px-3 py-1.5 bg-red-600 hover:bg-red-500 text-white rounded text-xs font-semibold flex items-center gap-1.5 shadow transition cursor-pointer">
          <i data-lucide="x" class="w-3.5 h-3.5"></i> Deny
        </button>
      </div>
    </div>
  `;

  appContainer.appendChild(card);
  safeCreateIcons({ root: card });
  scrollToBottom();

  const resolve = async (approved, allowAllTurn = false) => {
    card.classList.remove("approval-card");
    card.classList.add("p-3", "rounded-lg", "matte-card", "border", approved ? "border-emerald-600/50" : "border-red-600/50");
    const statusLabel = approved
      ? (allowAllTurn ? `User Approved all similar tools for this turn (triggered by '${escapeHtml(data.tool)}').` : `User Approved tool '${escapeHtml(data.tool)}' execution.`)
      : `User Rejected tool '${escapeHtml(data.tool)}' execution.`;
    card.innerHTML = `
      <div class="text-xs font-mono flex items-center gap-2 ${approved ? 'text-emerald-400' : 'text-red-400'}">
        <i data-lucide="${approved ? 'check-circle' : 'x-circle'}" class="w-4 h-4"></i>
        <span>${statusLabel}</span>
      </div>
    `;
    safeCreateIcons({ root: card });

    try {
      const respData = await apiJson("/api/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request_id: data.request_id, approved: approved, allow_all_turn: allowAllTurn })
      });
      if (!respData.success) {
        showToast(respData.error || "Approval request already resolved or expired.", "warning");
      }
    } catch (err) {
      showToast(`Approval error: ${err.message}`, "error");
    }
  };

  card.querySelector(".btn-approve").onclick = () => resolve(true, false);
  card.querySelector(".btn-approve-turn").onclick = () => resolve(true, true);
  card.querySelector(".btn-reject").onclick = () => resolve(false, false);
}

function finishAssistantTurn(checkpointId) {
  flushPendingMarkdownRender();
  if (appState.currentMsgElement) {
    if (appState.turnStartedAt) {
      const elapsedSec = ((performance.now() - appState.turnStartedAt) / 1000).toFixed(1);
      const elapsedBadge = appState.currentMsgElement.querySelector(".turn-elapsed-badge");
      if (elapsedBadge) {
        elapsedBadge.textContent = `${elapsedSec}s`;
        elapsedBadge.classList.remove("hidden");
      }
      appState.turnStartedAt = 0;
    }
    const estTurnTokens = Math.ceil(
      ((appState.currentTextContent || "").length + (appState.currentThinkingContent || "").length) / 3.8
    );
    if (estTurnTokens > 0) {
      const tokBadge = appState.currentMsgElement.querySelector(".turn-tokens-badge");
      if (tokBadge) {
        tokBadge.textContent = `~${estTurnTokens} tok`;
        tokBadge.classList.remove("hidden");
      }
    }
    const cpId = checkpointId || appState.currentCheckpointId;
    if (cpId) {
      const body = appState.currentMsgElement.querySelector(".assistant-turn-body");
      if (body) {
        const rollbackContainer = document.createElement("div");
        rollbackContainer.className = "flex items-center justify-between pt-1.5 border-t border-white/[0.08] mt-2 gap-2";
        rollbackContainer.innerHTML = `
          <span class="text-[10px] text-zinc-500 font-mono truncate">Turn: ${escapeHtml(cpId.substring(0, 16))}</span>
          <div class="flex items-center gap-1.5 flex-shrink-0">
            <button type="button" class="btn-rollback-turn btn-undo-this-turn" data-checkpoint-id="${escapeHtml(cpId)}" title="Undo perintah ini: pulihkan file/folder & hapus turn dari memori">
              <i data-lucide="undo-2" class="w-3 h-3 text-amber-400"></i>
              <span>Undo Perintah</span>
            </button>
            <button type="button" class="btn-rollback-turn" data-checkpoint-id="${escapeHtml(cpId)}" title="Rollback file edits only">
              <i data-lucide="rotate-ccw" class="w-3 h-3 text-rose-400"></i>
              <span>Rollback File</span>
            </button>
          </div>
        `;
        const undoBtn = rollbackContainer.querySelector(".btn-undo-this-turn");
        if (undoBtn) undoBtn.onclick = () => undoAgentCommand(cpId, undoBtn);
        const btns = rollbackContainer.querySelectorAll(".btn-rollback-turn:not(.btn-undo-this-turn)");
        if (btns[0]) btns[0].onclick = () => rollbackAgentTurn(cpId, btns[0]);
        body.appendChild(rollbackContainer);
        safeCreateIcons({ root: rollbackContainer });
      }
    }
  }
  appState.currentMsgElement = null;
  appState.currentThinkingElement = null;
  appState.currentMilestoneElement = null;
  appState.currentCheckpointId = null;
  appState.activeTools = {};
}

async function rollbackAgentTurn(checkpointId, btnEl) {
  const confirmed = await showConfirmDialog({
    title: "Rollback Changes",
    message: "Apakah Anda yakin ingin membatalkan/rollback seluruh perubahan file pada turn ini?",
    confirmText: "Rollback",
    cancelText: "Batal",
    isDanger: true
  });
  if (!confirmed) return;

  if (btnEl) {
    btnEl.disabled = true;
    btnEl.innerHTML = `<i data-lucide="loader-2" class="w-3 h-3 animate-spin"></i><span>Rolling back...</span>`;
    safeCreateIcons({ root: btnEl });
  }

  try {
    const data = await apiJson("/api/agent/rollback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ checkpoint_id: checkpointId })
    });
    if (data.success) {
      const restored = data.restored_files || [];
      const deleted = data.deleted_files || [];
      showToast(`Rollback sukses! ${restored.length} file dipulihkan, ${deleted.length} file baru dibersihkan.`, "success");
      appendTerminalLine(`[TIME-MACHINE] Checkpoint ${checkpointId} rolled back successfully.`);
      if (btnEl) {
        btnEl.classList.add("rolled-back");
        btnEl.innerHTML = `<i data-lucide="check" class="w-3 h-3 text-emerald-400"></i><span>Rolled Back</span>`;
        safeCreateIcons({ root: btnEl });
      }

      fetchFileTree();
      for (const f of restored) {
        await reloadOpenFileIfChanged(f);
      }
      for (const f of deleted) {
        const norm = f.replace(/\\/g, "/");
        const idx = appState.openTabs.findIndex(t => t.path.replace(/\\/g, "/") === norm);
        if (idx !== -1) await closeFileTab(idx, true);
      }
      if (deleted.length > 0 && Array.isArray(appState.artifacts) && appState.artifacts.length > 0) {
        const delSet = new Set(deleted.map(f => f.replace(/\\/g, "/").toLowerCase()));
        appState.artifacts = appState.artifacts.filter(a => !a?.path || !delSet.has(String(a.path).replace(/\\/g, "/").toLowerCase()));
        if (appState.selectedArtifactIndex >= appState.artifacts.length) {
          appState.selectedArtifactIndex = appState.artifacts.length - 1;
        }
        updateArtifactSelect();
        renderSelectedArtifact();
      }
    } else {
      showToast(`Gagal rollback: ${data.error}`, "error");
      if (btnEl) {
        btnEl.disabled = false;
        btnEl.innerHTML = `<i data-lucide="rotate-ccw" class="w-3 h-3 text-rose-400"></i><span>Coba Lagi</span>`;
        safeCreateIcons({ root: btnEl });
      }
    }
  } catch (err) {
    showToast(`Error saat rollback: ${err.message}`, "error");
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.innerHTML = `<i data-lucide="rotate-ccw" class="w-3 h-3 text-rose-400"></i><span>Coba Lagi</span>`;
      safeCreateIcons({ root: btnEl });
    }
  }
}

function updateUndoButtonUI() {
  const btn = document.getElementById("btn-undo-turn");
  if (!btn) return;
  const enabled = !!appState.canUndo && !appState.isRunning;
  btn.disabled = !enabled;
  btn.title = appState.undoCount > 0
    ? `Undo Perintah Terakhir (${appState.undoCount} turn tersedia • Ctrl+Shift+Z)`
    : "Belum ada perintah untuk di-undo (Ctrl+Shift+Z)";
}

async function undoAgentCommand(checkpointId = null, btnEl = null) {
  if (appState.isRunning) {
    showToast("Hentikan agent terlebih dahulu sebelum melakukan Undo.", "warning");
    return;
  }

  const confirmed = await showConfirmDialog({
    title: "Undo Perintah",
    message: "Batalkan perintah ini, pulihkan seluruh perubahan file/folder pada turn tersebut, dan kembalikan memori percakapan?",
    confirmText: "Undo Perintah",
    cancelText: "Batal",
    isDanger: true
  });
  if (!confirmed) return;

  if (btnEl) btnEl.disabled = true;

  try {
    const data = await apiJson("/api/agent/undo", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(checkpointId ? { checkpoint_id: checkpointId } : {})
    });
    if (data.success) {
      appState.canUndo = !!data.can_undo;
      appState.undoCount = Number(data.undo_count || 0);
      updateUndoButtonUI();

      const restored = data.restored_files || [];
      const deleted = data.deleted_files || [];
      const removedDirs = data.removed_dirs || [];

      if (appState.activeSessionId) {
        await loadSession(appState.activeSessionId);
      } else {
        renderWelcomeBox();
      }

      if (appState.workspace) {
        await fetchFileTree();
      }
      for (const f of restored) {
        await reloadOpenFileIfChanged(f);
      }
      for (const f of deleted) {
        const norm = f.replace(/\\/g, "/");
        const idx = appState.openTabs.findIndex(t => t.path.replace(/\\/g, "/") === norm);
        if (idx !== -1) await closeFileTab(idx, true);
      }
      if (deleted.length > 0 && Array.isArray(appState.artifacts) && appState.artifacts.length > 0) {
        const delSet = new Set(deleted.map(f => f.replace(/\\/g, "/").toLowerCase()));
        appState.artifacts = appState.artifacts.filter(a => !a?.path || !delSet.has(String(a.path).replace(/\\/g, "/").toLowerCase()));
        if (appState.selectedArtifactIndex >= appState.artifacts.length) {
          appState.selectedArtifactIndex = appState.artifacts.length - 1;
        }
        updateArtifactSelect();
        renderSelectedArtifact();
      }

      const chatInput = document.getElementById("chat-input");
      if (chatInput && !chatInput.value.trim() && data.undone_prompt) {
        chatInput.value = data.undone_prompt;
        chatInput.focus();
      }

      const parts = [];
      if (restored.length) parts.push(`${restored.length} file dipulihkan`);
      if (deleted.length) parts.push(`${deleted.length} file baru dihapus`);
      if (removedDirs.length) parts.push(`${removedDirs.length} folder dihapus`);
      const summary = parts.length ? parts.join(", ") : "memori percakapan dipulihkan";
      showToast(`Undo berhasil: ${summary}.`, "success");
    } else {
      showToast(data.error || "Tidak ada perintah yang dapat di-undo.", "warning");
    }
  } catch (err) {
    showToast(`Undo gagal: ${err.message}`, "error");
  } finally {
    if (btnEl && document.body.contains(btnEl)) {
      btnEl.disabled = false;
    }
    updateUndoButtonUI();
  }
}

function normalizeExecutionPolicy(policy) {
  const p = String(policy || "default").trim().toLowerCase();
  if (p === "strict" || p === "request-review") return "request-review";
  if (p === "always-proceed" || p === "turbo") return "turbo";
  if (p === "auto") return "auto";
  return "default";
}

function updateLocalPermissionsUI(policy) {
  const norm = normalizeExecutionPolicy(policy);
  const metaMap = {
    "request-review": { label: "Request Review", icon: "eye", color: "text-zinc-300" },
    "default": { label: "Default", icon: "lock", color: "text-zinc-300" },
    "auto": { label: "Auto", icon: "shield", color: "text-indigo-400" },
    "turbo": { label: "Turbo", icon: "shield-alert", color: "text-amber-400" }
  };
  const m = metaMap[norm] || metaMap.default;

  const lbl = document.getElementById("local-perm-label");
  if (lbl) lbl.textContent = m.label;
  const iconWrap = document.getElementById("local-perm-icon-wrap");
  if (iconWrap) setLucideIcon(iconWrap, m.icon, `w-3.5 h-3.5 ${m.color}`);

  const setExecPolicy = document.getElementById("setting-execution-policy");
  if (setExecPolicy) setExecPolicy.value = norm;

  const popover = document.getElementById("popover-local-permissions");
  if (popover) {
    popover.querySelectorAll(".local-perm-opt").forEach(opt => {
      const optPolicy = opt.getAttribute("data-policy");
      const checkEl = opt.querySelector(".local-perm-check");
      const isSelected = optPolicy === norm;
      opt.classList.toggle("bg-white/[0.06]", isSelected);
      if (checkEl) checkEl.classList.toggle("hidden", !isSelected);
    });
    safeCreateIcons({ root: popover });
  }
}

async function setExecutionPolicy(policy) {
  const prevPolicy = normalizeExecutionPolicy(appState.config?.execution_policy || "default");
  const norm = normalizeExecutionPolicy(policy);
  updateLocalPermissionsUI(norm);

  try {
    const data = await apiJson("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ settings: { execution_policy: norm } })
    });
    if (data.success) {
      appState.config = { ...appState.config, ...(data.config || {}), execution_policy: norm };
      const setCmd = document.getElementById("setting-auto-cmd");
      if (setCmd) setCmd.checked = !!appState.config.auto_approve_commands;
      const setEdit = document.getElementById("setting-auto-edit");
      if (setEdit) setEdit.checked = !!appState.config.auto_approve_file_edits;
      const setExec = document.getElementById("setting-execution-policy");
      if (setExec) setExec.value = norm;
      const labelMap = {
        "request-review": "Request Review (setiap perintah perlu persetujuan)",
        "default": "Default (tanya sebelum operasi sensitif)",
        "auto": "Auto (putuskan otomatis kecuali perintah destruktif)",
        "turbo": "Turbo (jalankan semua perintah tanpa batasan)"
      };
      showToast(`Local Permissions: ${labelMap[norm]}`, "info");
    } else {
      updateLocalPermissionsUI(prevPolicy);
      showToast(data.error || "Gagal memperbarui Local Permissions", "error");
    }
  } catch (err) {
    updateLocalPermissionsUI(prevPolicy);
    showToast(`Gagal memperbarui Local Permissions: ${err.message}`, "error");
  }
}

let _localPermPopoverBound = false;
function initLocalPermissionsPopover() {
  if (_localPermPopoverBound) return;
  _localPermPopoverBound = true;

  const btn = document.getElementById("btn-local-permissions");
  const popover = document.getElementById("popover-local-permissions");
  if (!btn || !popover) return;

  btn.onclick = (e) => {
    e.stopPropagation();
    const isHidden = popover.classList.contains("hidden");
    document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden"));
    if (isHidden) {
      popover.classList.remove("hidden");
      safeCreateIcons({ root: popover });
    } else {
      popover.classList.add("hidden");
    }
  };

  popover.querySelectorAll(".local-perm-opt").forEach(opt => {
    opt.onclick = (e) => {
      e.stopPropagation();
      const chosen = opt.getAttribute("data-policy");
      popover.classList.add("hidden");
      if (chosen) setExecutionPolicy(chosen);
    };
  });

  document.addEventListener("click", (e) => {
    const anchor = document.getElementById("local-permissions-anchor");
    if (anchor && !anchor.contains(e.target)) {
      popover.classList.add("hidden");
    }
  });
}

function handleMilestoneUpdate(milestones) {
  if (!appState.currentMilestoneElement || !Array.isArray(milestones) || milestones.length === 0) return;
  appState.currentMilestoneElement.style.display = "block";
  const itemsContainer = appState.currentMilestoneElement.querySelector(".milestone-items");
  const counterEl = appState.currentMilestoneElement.querySelector(".milestone-counter");

  let completedCount = 0;
  let itemsHtml = "";
  milestones.forEach(m => {
    let iconHtml = `<i data-lucide="circle" class="w-3.5 h-3.5 text-zinc-600 flex-shrink-0"></i>`;
    let textClass = "text-zinc-500";
    if (m.status === "completed") {
      completedCount++;
      iconHtml = `<i data-lucide="check-circle-2" class="w-3.5 h-3.5 text-emerald-400 flex-shrink-0"></i>`;
      textClass = "text-zinc-300";
    } else if (m.status === "failed") {
      iconHtml = `<i data-lucide="x-circle" class="w-3.5 h-3.5 text-rose-400 flex-shrink-0"></i>`;
      textClass = "text-rose-300";
    } else if (m.status === "in_progress") {
      iconHtml = `<i data-lucide="loader-2" class="w-3.5 h-3.5 text-indigo-400 animate-spin flex-shrink-0"></i>`;
      textClass = "text-zinc-100 font-medium";
    }
    itemsHtml += `
      <div class="flex items-center gap-2 py-0.5">
        ${iconHtml}
        <span class="${textClass} text-xs font-sans">${escapeHtml(m.title)}</span>
      </div>
    `;
  });
  if (itemsContainer) itemsContainer.innerHTML = itemsHtml;
  if (counterEl) counterEl.textContent = `${completedCount}/${milestones.length} completed`;
  safeCreateIcons({ root: appState.currentMilestoneElement });
}

function openCheckpointsModal() {
  const modal = document.getElementById("modal-checkpoints");
  if (!modal) return;
  modal.classList.remove("hidden");
  loadCheckpointsList();
}

function closeCheckpointsModal() {
  const modal = document.getElementById("modal-checkpoints");
  if (modal) modal.classList.add("hidden");
}

async function loadCheckpointsList() {
  const container = document.getElementById("checkpoints-list-container");
  if (!container) return;
  container.innerHTML = `<div class="p-6 text-center text-zinc-500 font-mono text-xs flex items-center justify-center gap-2"><i data-lucide="loader-2" class="w-4 h-4 animate-spin text-cyan-400"></i> Memuat daftar snapshot...</div>`;
  safeCreateIcons({ root: container });

  try {
    const data = await apiJson("/api/agent/checkpoints");
    if (!data.success || !Array.isArray(data.checkpoints) || data.checkpoints.length === 0) {
      container.innerHTML = `
        <div class="p-8 text-center text-zinc-500 font-sans space-y-2">
          <i data-lucide="history" class="w-8 h-8 text-zinc-600 mx-auto"></i>
          <p class="text-xs">Belum ada snapshot checkpoint di workspace ini.</p>
          <p class="text-[11px] text-zinc-600">Snapshot dibuat otomatis setiap kali Agent memodifikasi file, atau klik "Take Snapshot" di atas untuk membuat manual.</p>
        </div>
      `;
      safeCreateIcons({ root: container });
      return;
    }

    container.innerHTML = data.checkpoints.map(ckpt => `
      <div class="ide-card-item p-3 flex items-center justify-between gap-3">
        <div class="space-y-1 min-w-0 flex-1">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="font-mono text-xs font-semibold">${escapeHtml(ckpt.id)}</span>
            <span class="text-[10px] font-mono px-1.5 py-0.5 rounded-full bg-sky-500/15 text-sky-400 border border-sky-500/30">${ckpt.file_count || 0} file</span>
            ${ckpt.git_commit ? `<span class="text-[10px] font-mono text-zinc-400">git:${escapeHtml(ckpt.git_commit)}</span>` : ''}
          </div>
          <p class="text-xs text-zinc-400 truncate">${escapeHtml(ckpt.description || ckpt.prompt || 'Snapshot')}</p>
          <span class="text-[10px] text-zinc-400 font-mono">${escapeHtml(ckpt.timestamp || '')}</span>
        </div>
        <button class="btn-ckpt-rollback btn-rollback-turn flex-shrink-0" data-checkpoint-id="${escapeHtml(ckpt.id)}">
          <i data-lucide="rotate-ccw" class="w-3.5 h-3.5 text-rose-400"></i>
          <span>Rollback</span>
        </button>
      </div>
    `).join("");
    container.querySelectorAll(".btn-ckpt-rollback").forEach(btn => {
      btn.onclick = () => rollbackAgentTurn(btn.dataset.checkpointId, btn);
    });
    safeCreateIcons({ root: container });
  } catch (err) {
    container.innerHTML = `<div class="p-4 text-center text-rose-400 text-xs">Gagal memuat snapshot: ${escapeHtml(err.message)}</div>`;
  }
}

async function createManualCheckpoint() {
  const desc = await showPromptDialog({
    title: "Create Workspace Snapshot",
    message: "Masukkan deskripsi atau label untuk snapshot ini:",
    defaultValue: "Snapshot Manual " + new Date().toLocaleTimeString()
  });
  if (!desc || !desc.trim()) return;

  try {
    const data = await apiJson("/api/checkpoints/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ description: desc.trim() })
    });
    if (data.success) {
      showToast("Workspace Snapshot berhasil dibuat!", "success");
      loadCheckpointsList();
    } else {
      showToast(`Gagal membuat snapshot: ${data.error || 'Error'}`, "error");
    }
  } catch (err) {
    showToast(`Error: ${err.message}`, "error");
  }
}

// --- Terminal & Utilities ---
function appendTerminalLine(text) {
  if (!Array.isArray(appState.ideActivityLog)) {
    appState.ideActivityLog = [];
  }
  appState.ideActivityLog.push({ ts: Date.now(), text: String(text || "") });
  if (appState.ideActivityLog.length > 200) {
    appState.ideActivityLog.shift();
  }
  // Never corrupt an active interactive ConPTY shell prompt with noisy IDE status traces
  const hasLivePty = appState.xtermWs && appState.xtermWs.readyState === WebSocket.OPEN;
  if (appState.xtermInstance && !hasLivePty) {
    appState.xtermInstance.writeln(`\r\x1b[90m${text}\x1b[0m`);
  }
}

function updateRunningUI(isRunning) {
  appState.isRunning = isRunning;
  updateUndoButtonUI();
  const bar = document.getElementById("agent-status-bar");
  const stopBtn = document.getElementById("btn-stop-agent");
  const sendBtn = document.getElementById("btn-send-chat");
  const dot = document.getElementById("status-indicator-dot");
  const stateLabel = document.getElementById("status-agent-state");

  if (isRunning) {
    if (bar) bar.style.display = "flex";
    if (stopBtn) stopBtn.style.display = "flex";
    if (sendBtn) {
      sendBtn.disabled = false;
      sendBtn.classList.remove("opacity-50", "cursor-not-allowed");
      sendBtn.title = "Send steering follow-up while agent is running (Enter)";
    }
    if (dot) dot.className = "w-1.5 h-1.5 rounded-full bg-blue-400 animate-ping";
    if (stateLabel) stateLabel.textContent = appState.isRepairing ? "Auto Repairing..." : "Agent Active";
  } else {
    if (bar) bar.style.display = "none";
    if (stopBtn) stopBtn.style.display = "none";
    if (sendBtn) {
      sendBtn.disabled = false;
      sendBtn.classList.remove("opacity-50", "cursor-not-allowed");
      sendBtn.title = "Send prompt (Enter)";
    }
    updateSteeringPillUI(0);
    const corpBadge = document.getElementById("corp-role-badge");
    if (corpBadge) {
      corpBadge.textContent = "";
      corpBadge.classList.add("hidden");
    }
    if (dot) dot.className = "w-1.5 h-1.5 rounded-full bg-emerald-400";
    if (stateLabel) stateLabel.textContent = "Idle";
  }
}

function scrollToBottom(force = false) {
  const container = document.getElementById("chat-messages");
  const unreadDot = document.getElementById("btn-scroll-bottom-dot");
  if (!container) return;
  if (!force) {
    const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
    if (distanceFromBottom > 96) {
      if (unreadDot) unreadDot.classList.remove("hidden");
      return;
    }
  }
  container.scrollTop = container.scrollHeight;
  if (unreadDot) unreadDot.classList.add("hidden");
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

// --- Slash Commands Popup & Autocomplete ---
appState.slashActiveIndex = 0;
appState.matchingSlashItems = [];

function initSlashCommands() {
  const input = document.getElementById("chat-input");
  const menu = document.getElementById("slash-menu");
  if (!input || !menu) return;

  const allItems = Array.from(menu.querySelectorAll(".slash-item"));

  function updateActiveSlashItem() {
    allItems.forEach(it => it.classList.remove("active", "bg-zinc-800"));
    if (appState.matchingSlashItems.length > 0) {
      const activeEl = appState.matchingSlashItems[appState.slashActiveIndex];
      if (activeEl) {
        activeEl.classList.add("active", "bg-zinc-800");
        activeEl.scrollIntoView({ block: "nearest" });
      }
    }
  }

  function filterSlashItems(query) {
    const cleanQ = query.toLowerCase().trim();
    appState.matchingSlashItems = [];
    allItems.forEach(item => {
      const cmd = (item.dataset.cmd || "").toLowerCase();
      if (!cleanQ || cleanQ === "/" || cmd.startsWith(cleanQ) || cmd.includes(cleanQ)) {
        item.style.display = "";
        appState.matchingSlashItems.push(item);
      } else {
        item.style.display = "none";
      }
    });

    if (appState.matchingSlashItems.length > 0) {
      appState.slashActiveIndex = 0;
      updateActiveSlashItem();
      menu.classList.remove("hidden");
    } else {
      menu.classList.add("hidden");
    }
  }

  input.addEventListener("input", () => {
    const val = input.value;
    if (val.startsWith("/")) {
      filterSlashItems(val);
    } else {
      menu.classList.add("hidden");
    }
  });

  input.addEventListener("keydown", (e) => {
    if (menu.classList.contains("hidden")) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (appState.matchingSlashItems.length > 0) {
        appState.slashActiveIndex = (appState.slashActiveIndex + 1) % appState.matchingSlashItems.length;
        updateActiveSlashItem();
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (appState.matchingSlashItems.length > 0) {
        appState.slashActiveIndex = (appState.slashActiveIndex - 1 + appState.matchingSlashItems.length) % appState.matchingSlashItems.length;
        updateActiveSlashItem();
      }
    } else if (e.key === "Enter" || e.key === "Tab") {
      if (appState.matchingSlashItems.length > 0) {
        e.preventDefault();
        const selected = appState.matchingSlashItems[appState.slashActiveIndex];
        if (selected) executeSlashCommand(selected.dataset.cmd);
      }
    } else if (e.key === "Escape") {
      menu.classList.add("hidden");
    }
  });

  allItems.forEach(item => {
    item.onclick = () => {
      executeSlashCommand(item.dataset.cmd);
    };
  });
}

function executeSlashCommand(cmd) {
  const input = document.getElementById("chat-input");
  const menu = document.getElementById("slash-menu");
  if (menu) menu.classList.add("hidden");
  if (!input) return;

  if (cmd === "/goal") {
    input.value = "Accomplish the following objective with full autonomous planning, implementation, and verification: ";
    input.focus();
  } else if (cmd === "/plan") {
    input.value = "Create a structured step-by-step implementation plan for: ";
    input.focus();
  } else if (cmd === "/grill-me") {
    input.value = "Conduct an interactive architectural interview before implementing: ";
    input.focus();
  } else if (cmd === "/boost") {
    input.value = "Apply deep engineering, security audits, and boundary test verification to: ";
    input.focus();
  } else if (cmd === "/learn") {
    input.value = "Extract architectural rules and project conventions from recent interactions and persist them to .gemini/rules.md";
    document.getElementById("btn-send-chat")?.click();
  } else if (cmd === "/ui") {
    input.value = "Create a modern, responsive HTML/Tailwind UI component and save it to preview.html: ";
    input.focus();
  } else if (cmd === "/imagine") {
    input.value = "";
    openImageStudioModal("");
  } else if (cmd === "/refactor") {
    input.value = "Analyze the codebase for dead code, unused functions, and clean architecture opportunities: ";
    input.focus();
  } else if (cmd === "/benchmark") {
    input.value = "Construct and execute a polyglot performance benchmark harness to profile: ";
    input.focus();
  } else if (cmd === "/spec") {
    input.value = "";
    toggleSidePanel("specs");
    document.getElementById("new-spec-form")?.classList.remove("hidden");
    document.getElementById("input-spec-title")?.focus();
  } else if (cmd === "/map") {
    input.value = "";
    toggleSidePanel("specs");
    viewRepoMap();
  } else if (cmd === "/repair") {
    input.value = "";
    startAutonomousRepair();
  } else if (cmd === "/review") {
    input.value = "Perform an architectural, security, and clean-code review of this workspace.";
    document.getElementById("btn-send-chat")?.click();
  } else if (cmd === "/explain") {
    input.value = "Explain the overall architecture, data flow, and key components of this project: ";
    input.focus();
  } else if (cmd === "/compact") {
    input.value = "";
    triggerContextCompaction();
  } else if (cmd === "/test") {
    input.value = "Run the project test suite and verify all test cases pass without errors.";
    document.getElementById("btn-send-chat")?.click();
  } else if (cmd === "/rules") {
    input.value = "";
    toggleSidePanel("rules");
  } else if (cmd === "/terminal") {
    input.value = "";
    switchTab("terminal");
  } else if (cmd === "/clear") {
    input.value = "";
    createNewSession();
  }
}

async function triggerContextCompaction() {
  if (appState.isRunning) {
    showToast("Cannot compact context while agent is running an operation.", "warning");
    return;
  }
  showToast("Compacting context window with Gemini...", "info");
  try {
    const data = await apiJson("/api/sessions/compact", { method: "POST" });
    if (data.success) {
      showToast(data.message || "Context window successfully compacted!", "success");

      const chatContainer = document.getElementById("chat-messages");
      if (chatContainer) {
        const compactDiv = document.createElement("div");
        compactDiv.className = "flex gap-3 text-xs leading-relaxed py-2.5 px-3.5 rounded-lg matte-card border border-indigo-500/30 text-zinc-200 font-sans my-2 shadow-lg";
        compactDiv.innerHTML = `
          <div class="w-6 h-6 rounded-full bg-indigo-950/80 border border-indigo-700/50 flex items-center justify-center flex-shrink-0 text-indigo-400 mt-0.5">
            <i data-lucide="archive" class="w-3.5 h-3.5"></i>
          </div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center justify-between font-mono text-[10px] text-indigo-400 mb-1">
              <span class="font-bold uppercase tracking-wider">Context Compacted (${data.saved_turns || 0} turns compressed)</span>
              <span class="text-zinc-500">${new Date().toLocaleTimeString()}</span>
            </div>
            <div class="markdown-body text-zinc-300 text-xs"></div>
          </div>
        `;
        chatContainer.appendChild(compactDiv);
        safeCreateIcons({ root: compactDiv });
        renderMarkdownToElement(data.summary, compactDiv.querySelector(".markdown-body"));
        scrollToBottom();
      }
      fetchSessions();
    } else {
      showToast(`Compaction failed: ${data.error || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Compaction request error: ${err.message}`, "error");
  }
}

function bindQuickPrompts() {
  document.querySelectorAll(".quick-prompt").forEach(btn => {
    btn.onclick = () => {
      const promptText = btn.dataset.prompt || btn.textContent.trim();
      if (btn.dataset.action === "repair" || promptText.toLowerCase().includes("auto test & fix")) {
        startAutonomousRepair();
      } else {
        const chatInput = document.getElementById("chat-input");
        if (chatInput) {
          chatInput.value = promptText;
          document.getElementById("btn-send-chat")?.click();
        }
      }
    };
  });
}

// =========================================================================
// MULTIMODAL VISION: SCREENSHOT & IMAGE ATTACHMENTS (Ctrl+V)
// =========================================================================
function addPendingImage(dataUrl, mimeType) {
  if (!appState.pendingImages) appState.pendingImages = [];
  appState.pendingImages.push({
    dataUrl: dataUrl,
    mimeType: mimeType || "image/png"
  });
  renderPendingImages();
  showToast("Gambar/Screenshot terlampir!", "info");
}

function removePendingImage(index) {
  if (!appState.pendingImages) return;
  appState.pendingImages.splice(index, 1);
  renderPendingImages();
}

function renderPendingImages() {
  const container = document.getElementById("image-attachment-preview-container");
  if (!container) return;

  if (!appState.pendingImages || appState.pendingImages.length === 0) {
    container.classList.add("hidden");
    container.innerHTML = "";
    return;
  }

  container.classList.remove("hidden");
  container.innerHTML = appState.pendingImages.map((img, idx) => {
    const rawUrl = String(img && img.dataUrl ? img.dataUrl : "");
    const safeUrl = /^data:image\/(png|jpeg|jpg|gif|webp);base64,[A-Za-z0-9+/=]+$/i.test(rawUrl) ? rawUrl : "";
    if (!safeUrl) return "";
    return `
    <div class="image-attachment-chip">
      <img src="${safeUrl}" alt="Attachment ${idx + 1}">
      <span class="image-chip-remove" data-remove-idx="${idx}" title="Remove image">&times;</span>
    </div>
  `;
  }).join("");
  container.querySelectorAll(".image-chip-remove[data-remove-idx]").forEach(btn => {
    btn.onclick = () => removePendingImage(parseInt(btn.dataset.removeIdx, 10));
  });
}

// =========================================================================
// BUILT-IN LIVE WEB BROWSER PREVIEW
// =========================================================================
function setPreviewUrl(inputUrl) {
  let url = (inputUrl || "/preview/index.html").trim();
  const compact = url.replace(/[\u0000-\u0020]+/g, "").toLowerCase();
  if (compact.startsWith("javascript:") || compact.startsWith("data:text/html") || compact.startsWith("vbscript:")) {
    showToast("Blocked unsafe preview URL", "warning");
    return;
  }
  if (/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?(\/|$)/i.test(url)) {
    url = "http://" + url;
  } else if (!url.startsWith("http://") && !url.startsWith("https://")) {
    if (!url.startsWith("/")) {
      url = "/preview/" + url;
    } else if (!url.startsWith("/preview/")) {
      url = "/preview" + url;
    }
  }

  appState.previewUrl = url;
  const urlInp = document.getElementById("preview-url-input");
  if (urlInp) urlInp.value = url;

  const iframe = document.getElementById("preview-iframe");
  if (iframe) {
    iframe.src = url.startsWith("/preview") ? withIdeTokenUrl(url) : url;
  }
}

function reloadPreviewIfRelevant(filePath) {
  if (!filePath) return;
  const p = filePath.toLowerCase();
  if (p.endsWith(".html") || p.endsWith(".css") || p.endsWith(".js") || p.endsWith(".json") || p.endsWith(".svg") || p.endsWith(".png")) {
    const iframe = document.getElementById("preview-iframe");
    if (iframe && iframe.src && iframe.src !== "about:blank") {
      setTimeout(() => {
        try { iframe.contentWindow.location.reload(); } catch (e) { iframe.src = iframe.src; }
      }, 350);
    }
  }
}

function initBrowserPreview() {
  const tabBtnPrev = document.getElementById("tab-btn-preview");
  if (tabBtnPrev) {
    tabBtnPrev.onclick = () => switchTab("preview");
  }

  const btnRefresh = document.getElementById("btn-preview-refresh");
  if (btnRefresh) {
    btnRefresh.onclick = () => {
      const iframe = document.getElementById("preview-iframe");
      if (iframe) {
        try { iframe.contentWindow.location.reload(); } catch (e) { iframe.src = iframe.src; }
      }
    };
  }

  const btnBack = document.getElementById("btn-preview-back");
  if (btnBack) {
    btnBack.onclick = () => {
      try {
        const iframe = document.getElementById("preview-iframe");
        if (iframe && iframe.contentWindow) iframe.contentWindow.history.back();
      } catch (e) {}
    };
  }

  const btnForward = document.getElementById("btn-preview-forward");
  if (btnForward) {
    btnForward.onclick = () => {
      try {
        const iframe = document.getElementById("preview-iframe");
        if (iframe && iframe.contentWindow) iframe.contentWindow.history.forward();
      } catch (e) {}
    };
  }

  const urlInput = document.getElementById("preview-url-input");
  if (urlInput) {
    urlInput.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        setPreviewUrl(urlInput.value);
      }
    };
  }

  const btnExternal = document.getElementById("btn-preview-external");
  if (btnExternal) {
    btnExternal.onclick = () => {
      const url = document.getElementById("preview-url-input")?.value || appState.previewUrl;
      const safe = String(url || "").trim();
      if (safe && (safe.startsWith("http://") || safe.startsWith("https://") || safe.startsWith("/"))) {
        window.open(safe, "_blank", "noopener,noreferrer");
      }
    };
  }

  const btnDesktop = document.getElementById("btn-preview-desktop");
  const btnTablet = document.getElementById("btn-preview-tablet");
  const btnMobile = document.getElementById("btn-preview-mobile");
  const frameContainer = document.getElementById("preview-frame-container");

  const resetPresetClasses = () => {
    [btnDesktop, btnTablet, btnMobile].forEach((b) => {
      if (b) b.className = "preview-viewport-btn";
    });
  };

  if (btnDesktop && frameContainer) {
    btnDesktop.onclick = () => {
      frameContainer.classList.remove("mobile-mode", "tablet-mode");
      resetPresetClasses();
      btnDesktop.className = "preview-viewport-btn active";
      appState.previewMode = "desktop";
      try { localStorage.setItem("gemcode_preview_mode", "desktop"); } catch (e) {}
    };
  }

  if (btnTablet && frameContainer) {
    btnTablet.onclick = () => {
      frameContainer.classList.remove("mobile-mode");
      frameContainer.classList.add("tablet-mode");
      resetPresetClasses();
      btnTablet.className = "preview-viewport-btn active";
      appState.previewMode = "tablet";
      try { localStorage.setItem("gemcode_preview_mode", "tablet"); } catch (e) {}
    };
  }

  if (btnMobile && frameContainer) {
    btnMobile.onclick = () => {
      frameContainer.classList.remove("tablet-mode");
      frameContainer.classList.add("mobile-mode");
      resetPresetClasses();
      btnMobile.className = "preview-viewport-btn active";
      appState.previewMode = "mobile";
      try { localStorage.setItem("gemcode_preview_mode", "mobile"); } catch (e) {}
    };
  }

  // Restore saved preview mode
  try {
    const savedMode = localStorage.getItem("gemcode_preview_mode");
    if (savedMode === "tablet" && btnTablet) btnTablet.click();
    else if (savedMode === "mobile" && btnMobile) btnMobile.click();
  } catch (e) {}
}

// --- UI Bindings ---
function bindUIEvents() {
  const chatInput = document.getElementById("chat-input");
  const sendBtn = document.getElementById("btn-send-chat");
  const stopBtn = document.getElementById("btn-stop-agent");
  const clearBtn = document.getElementById("btn-clear-chat");
  const treeFilter = document.getElementById("tree-search-input");

  // Floating Scroll-To-Bottom Handler
  const btnScrollBottom = document.getElementById("btn-scroll-bottom");
  const chatMessages = document.getElementById("chat-messages");
  if (chatMessages && btnScrollBottom) {
    chatMessages.addEventListener("scroll", () => {
      const distFromBottom = chatMessages.scrollHeight - chatMessages.scrollTop - chatMessages.clientHeight;
      if (distFromBottom > 140) {
        btnScrollBottom.classList.remove("hidden");
      } else {
        btnScrollBottom.classList.add("hidden");
        document.getElementById("btn-scroll-bottom-dot")?.classList.add("hidden");
      }
    });
    btnScrollBottom.onclick = () => {
      document.getElementById("btn-scroll-bottom-dot")?.classList.add("hidden");
      chatMessages.scrollTo({ top: chatMessages.scrollHeight, behavior: "smooth" });
    };
  }

  // In-Chat Search & Prev/Next Match Navigation
  const btnToggleChatSearch = document.getElementById("btn-toggle-chat-search");
  const chatSearchBar = document.getElementById("chat-search-bar");
  const inputChatSearch = document.getElementById("input-chat-search");
  const chatSearchCount = document.getElementById("chat-search-count");
  const btnChatSearchPrev = document.getElementById("btn-chat-search-prev");
  const btnChatSearchNext = document.getElementById("btn-chat-search-next");
  const btnCloseChatSearch = document.getElementById("btn-close-chat-search");
  let _chatSearchMatches = [];
  let _chatSearchIndex = -1;
  const focusChatSearchMatch = (idx) => {
    if (!_chatSearchMatches.length) {
      if (chatSearchCount) chatSearchCount.textContent = (inputChatSearch?.value || "").trim() ? "0/0" : "";
      return;
    }
    _chatSearchMatches.forEach(el => el.classList.remove("chat-search-active"));
    _chatSearchIndex = (idx + _chatSearchMatches.length) % _chatSearchMatches.length;
    const targetEl = _chatSearchMatches[_chatSearchIndex];
    targetEl.classList.add("chat-search-active");
    targetEl.scrollIntoView({ behavior: "smooth", block: "center" });
    if (chatSearchCount) {
      chatSearchCount.textContent = `${_chatSearchIndex + 1}/${_chatSearchMatches.length}`;
    }
  };
  const applyChatSearchFilter = () => {
    const q = (inputChatSearch?.value || "").trim().toLowerCase();
    const turns = Array.from(document.querySelectorAll("#chat-messages .user-turn, #chat-messages .assistant-turn"));
    _chatSearchMatches = [];
    _chatSearchIndex = -1;
    turns.forEach(el => {
      el.classList.remove("chat-search-match", "chat-search-active", "hidden");
      if (q && (el.textContent || "").toLowerCase().includes(q)) {
        el.classList.add("chat-search-match");
        _chatSearchMatches.push(el);
      }
    });
    if (q) focusChatSearchMatch(0);
    else if (chatSearchCount) chatSearchCount.textContent = "";
  };
  if (btnToggleChatSearch && chatSearchBar) {
    btnToggleChatSearch.onclick = () => {
      const willOpen = chatSearchBar.classList.contains("hidden");
      chatSearchBar.classList.toggle("hidden", !willOpen);
      if (willOpen) inputChatSearch?.focus();
      else {
        if (inputChatSearch) inputChatSearch.value = "";
        applyChatSearchFilter();
      }
    };
  }
  if (inputChatSearch) {
    inputChatSearch.oninput = applyChatSearchFilter;
    inputChatSearch.onkeydown = (e) => {
      if (e.key === "Enter" && _chatSearchMatches.length > 0) {
        e.preventDefault();
        focusChatSearchMatch(_chatSearchIndex + (e.shiftKey ? -1 : 1));
      } else if (e.key === "Escape") {
        btnCloseChatSearch?.click();
      }
    };
  }
  if (btnChatSearchPrev) btnChatSearchPrev.onclick = () => focusChatSearchMatch(_chatSearchIndex - 1);
  if (btnChatSearchNext) btnChatSearchNext.onclick = () => focusChatSearchMatch(_chatSearchIndex + 1);
  if (btnCloseChatSearch && chatSearchBar) {
    btnCloseChatSearch.onclick = () => {
      chatSearchBar.classList.add("hidden");
      if (inputChatSearch) inputChatSearch.value = "";
      applyChatSearchFilter();
    };
  }

  // Prompt History (ArrowUp / ArrowDown)
  const PROMPT_HISTORY_KEY = "gemcode_prompt_history";
  const loadPromptHistory = () => {
    try {
      const parsed = JSON.parse(localStorage.getItem(PROMPT_HISTORY_KEY) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch (_) {
      return [];
    }
  };
  const recordPromptHistory = (promptText) => {
    if (!promptText) return;
    const history = loadPromptHistory();
    if (history[history.length - 1] !== promptText) {
      history.push(promptText);
      if (history.length > 50) history.splice(0, history.length - 50);
      try { localStorage.setItem(PROMPT_HISTORY_KEY, JSON.stringify(history)); } catch (_) {}
    }
  };
  let promptHistoryIndex = -1;
  let promptDraftBackup = "";
  const resizeChatInput = () => {
    if (!chatInput) return;
    chatInput.style.height = "auto";
    chatInput.style.height = `${Math.min(Math.max(chatInput.scrollHeight, 44), 200)}px`;
  };
  const composerDock = chatInput ? chatInput.closest(".ide-composer-dock") : null;

  // Send Chat (or queue mid-run steering prompt if already running)
  const send = async () => {
    const text = chatInput.value.trim();
    const hasImages = appState.pendingImages && appState.pendingImages.length > 0;
    if (!text && !hasImages) return;
    if (appState.isRunning) {
      const steerImages = (appState.pendingImages || []).map(img => ({ data: img.dataUrl, mime_type: img.mimeType }));
      chatInput.value = "";
      chatInput.style.height = "auto";
      appState.pendingImages = [];
      renderPendingImages();
      document.getElementById("slash-menu")?.classList.add("hidden");
      document.getElementById("mention-menu")?.classList.add("hidden");
      try {
        const res = await apiJson("/api/chat/steer", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt: text, images: steerImages })
        });
        if (res.success) {
          updateSteeringPillUI(res.queue_length || 1, text);
          appendUserMessage(`[Steering] ${text}`, steerImages);
          showToast("Steering follow-up queued for next step.", "info");
        } else {
          showToast(`Steering failed: ${res.error || "Agent finished"}`, "warning");
        }
      } catch (err) {
        showToast(`Steering error: ${err.message}`, "error");
      }
      return;
    }
    if (text) {
      recordPromptHistory(text);
    }
    promptHistoryIndex = -1;
    promptDraftBackup = "";
    chatInput.value = "";
    chatInput.style.height = "auto";
    document.getElementById("slash-menu")?.classList.add("hidden");
    document.getElementById("mention-menu")?.classList.add("hidden");

    // Copy pending images to send, then reset pending
    const imagesToSend = appState.pendingImages.map(img => ({
      data: img.dataUrl,
      mime_type: img.mimeType
    }));
    appState.pendingImages = [];
    renderPendingImages();

    // Check if user ran /repair in chat
    const repairCmdMatch = text.match(/^\/(?:repair|test-fix)(?:\s+([\s\S]*))?$/i);
    if (repairCmdMatch) {
      const targetCmd = (repairCmdMatch[1] || "").trim();
      startAutonomousRepair(targetCmd);
      return;
    }
    const imagineCmdMatch = text.match(/^\/imagine(?:\s+([\s\S]*))?$/i);
    if (imagineCmdMatch) {
      const imgPrompt = (imagineCmdMatch[1] || "").trim();
      openImageStudioModal(imgPrompt, Boolean(imgPrompt));
      return;
    }

    // Immediate UI feedback
    appendUserMessage(text, imagesToSend);
    startAssistantTurn();
    updateRunningUI(true);

    try {
      const selectedModel = document.getElementById("chat-model-select")?.value || "";
      const data = await apiJson("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: text, images: imagesToSend, model: selectedModel, language: appState.language || "id" })
      });
      if (data.success && data.session_id) {
        appState.activeSessionId = data.session_id;
        localStorage.setItem("gemcode_active_session", data.session_id);
      }
      if (!data.success) {
        handleTextChunk(`\n> [!CAUTION]\n> ${data.error || "Failed to start agent execution."}`);
        updateRunningUI(false);
        finishAssistantTurn();
      }
    } catch (err) {
      handleTextChunk(`\n> [!CAUTION]\n> Failed to connect to server: ${err.message}`);
      updateRunningUI(false);
      finishAssistantTurn();
      appendTerminalLine(`[Error] Prompt delivery failed: ${err.message}`);
    }
  };

  if (sendBtn) sendBtn.onclick = send;
  if (chatInput) {
    chatInput.onkeydown = (e) => {
      if (e.isComposing || e.keyCode === 229) return;
      const mentionMenu = document.getElementById("mention-menu");
      const slashMenu = document.getElementById("slash-menu");
      const menuOpen = (mentionMenu && !mentionMenu.classList.contains("hidden")) ||
                       (slashMenu && !slashMenu.classList.contains("hidden"));

      if (e.key === "Enter" && !e.shiftKey) {
        if (menuOpen) return;
        e.preventDefault();
        send();
        return;
      }

      if (!menuOpen && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
        const history = loadPromptHistory();
        if (!history.length) return;
        const val = chatInput.value;
        const posStart = chatInput.selectionStart ?? val.length;
        const posEnd = chatInput.selectionEnd ?? val.length;

        if (e.key === "ArrowUp" && !val.slice(0, posStart).includes("\n")) {
          e.preventDefault();
          if (promptHistoryIndex === -1) {
            promptDraftBackup = val;
            promptHistoryIndex = history.length - 1;
          } else if (promptHistoryIndex > 0) {
            promptHistoryIndex -= 1;
          }
          chatInput.value = history[promptHistoryIndex] || "";
          resizeChatInput();
        } else if (e.key === "ArrowDown" && promptHistoryIndex !== -1 && !val.slice(posEnd).includes("\n")) {
          e.preventDefault();
          if (promptHistoryIndex < history.length - 1) {
            promptHistoryIndex += 1;
            chatInput.value = history[promptHistoryIndex] || "";
          } else {
            promptHistoryIndex = -1;
            chatInput.value = promptDraftBackup;
          }
          resizeChatInput();
        }
      }
    };

    // Auto-grow textarea height dynamically for multiline prompts
    chatInput.addEventListener("input", resizeChatInput);

    // Multimodal Clipboard Image Paste (Ctrl+V)
    chatInput.addEventListener("paste", (e) => {
      const clipboardData = e.clipboardData || window.clipboardData;
      if (!clipboardData) return;
      const items = clipboardData.items;
      if (!items) return;

      for (let i = 0; i < items.length; i++) {
        if (items[i].type && items[i].type.indexOf("image") !== -1) {
          const blob = items[i].getAsFile();
          if (blob) {
            const reader = new FileReader();
            reader.onload = (event) => {
              addPendingImage(event.target.result, blob.type);
            };
            reader.readAsDataURL(blob);
          }
        }
      }
    });

    // Drag & drop images onto chat input
    const dragTarget = composerDock || chatInput;
    chatInput.addEventListener("dragover", (e) => {
      e.preventDefault();
      dragTarget.classList.add("ring-1", "ring-sky-400/70");
    });
    chatInput.addEventListener("dragleave", () => {
      dragTarget.classList.remove("ring-1", "ring-sky-400/70");
    });
    chatInput.addEventListener("drop", (e) => {
      e.preventDefault();
      dragTarget.classList.remove("ring-1", "ring-sky-400/70");
      if (e.dataTransfer && e.dataTransfer.files) {
        const textExts = /\.(py|js|mjs|cjs|jsx|ts|tsx|json|md|txt|html|css|yml|yaml|toml|ini|sql|sh|ps1|bat|go|rs|java|c|cpp|h|hpp|cs|xml|csv|log)$/i;
        Array.from(e.dataTransfer.files).forEach(file => {
          if (file.type.startsWith("image/")) {
            const reader = new FileReader();
            reader.onload = (event) => {
              addPendingImage(event.target.result, file.type);
            };
            reader.readAsDataURL(file);
          } else if (file.type.startsWith("text/") || textExts.test(file.name)) {
            if (file.size > 131072) {
              showToast(`Skipped '${file.name}' (>128 KB limit).`, "warning");
              return;
            }
            const reader = new FileReader();
            reader.onload = (event) => {
              const body = String(event.target?.result || "");
              const ext = (file.name.split(".").pop() || "txt").toLowerCase();
              const snippet = `\n[Attached file: ${file.name}]\n\`\`\`${ext}\n${body}\n\`\`\`\n`;
              chatInput.value = `${chatInput.value}${chatInput.value && !chatInput.value.endsWith("\n") ? "\n" : ""}${snippet}`;
              chatInput.dispatchEvent(new Event("input"));
              showToast(`Attached '${file.name}' to composer.`, "success");
            };
            reader.readAsText(file);
          }
        });
      }
    });
  }

  // File Image Attachment Input
  const fileImgInput = document.getElementById("file-image-input");
  if (fileImgInput) {
    fileImgInput.onchange = (e) => {
      const files = e.target.files;
      if (files) {
        Array.from(files).forEach(file => {
          if (file.type.startsWith("image/")) {
            const reader = new FileReader();
            reader.onload = (event) => {
              addPendingImage(event.target.result, file.type);
            };
            reader.readAsDataURL(file);
          }
        });
        fileImgInput.value = "";
      }
    };
  }

  // Initialize Live Web Browser Preview controls
  initBrowserPreview();

  // Lightbox Close Handlers
  const btnCloseLightbox = document.getElementById("btn-close-lightbox");
  const modalLightbox = document.getElementById("modal-image-lightbox");
  if (btnCloseLightbox) btnCloseLightbox.onclick = closeImageModal;
  if (modalLightbox) {
    modalLightbox.onclick = (e) => {
      if (e.target === modalLightbox) closeImageModal();
    };
  }

  // Monaco Horizontal Tabs Mouse Wheel Scroll
  const monacoTabs = document.getElementById("monaco-tabs-bar");
  if (monacoTabs) {
    monacoTabs.addEventListener("wheel", (e) => {
      if (e.deltaY !== 0) {
        e.preventDefault();
        monacoTabs.scrollLeft += e.deltaY;
      }
    }, { passive: false });
  }

  if (stopBtn) {
    stopBtn.onclick = async () => {
      stopBtn.disabled = true;
      try {
        const data = await apiJson("/api/stop", { method: "POST" });
        if (!data.success) showToast(data.error || "Unable to stop agent", "warning");
      } catch (err) {
        showToast(`Stop error: ${err.message}`, "error");
      } finally {
        stopBtn.disabled = false;
      }
    };
  }

  // Clear Chat / New Session
  if (clearBtn) {
    clearBtn.onclick = () => {
      createNewSession();
    };
  }

  // Export Chat Transcript button
  const exportChatBtn = document.getElementById("btn-export-chat");
  if (exportChatBtn) {
    exportChatBtn.onclick = () => exportSession();
  }
  bindWelcomeQuickCards();

  // Compact Context Window button
  const compactBtn = document.getElementById("btn-compact-context");
  if (compactBtn) {
    compactBtn.onclick = triggerContextCompaction;
  }

  // Undo Last Command button
  const undoBtn = document.getElementById("btn-undo-turn");
  if (undoBtn) {
    undoBtn.onclick = () => undoAgentCommand(null, undoBtn);
  }

  // Workspace Checkpoints & Snapshots button
  const ckptsBtn = document.getElementById("btn-checkpoints");
  if (ckptsBtn) {
    ckptsBtn.onclick = openCheckpointsModal;
  }
  const modalCheckpoints = document.getElementById("modal-checkpoints");
  if (modalCheckpoints) {
    modalCheckpoints.addEventListener("click", (e) => {
      if (e.target === modalCheckpoints) closeCheckpointsModal();
    });
  }
  document.getElementById("btn-close-checkpoints-modal")?.addEventListener("click", closeCheckpointsModal);
  document.getElementById("btn-close-checkpoints-bottom")?.addEventListener("click", closeCheckpointsModal);
  document.getElementById("btn-create-manual-checkpoint")?.addEventListener("click", createManualCheckpoint);

  // Background Tasks Pill & Modal
  const tasksPill = document.getElementById("status-tasks-pill");
  if (tasksPill) {
    tasksPill.onclick = openTasksDrawer;
  }
  const modalTasks = document.getElementById("modal-tasks-drawer");
  if (modalTasks) {
    modalTasks.addEventListener("click", (e) => {
      if (e.target === modalTasks) modalTasks.classList.add("hidden");
    });
  }
  const btnCloseTasks = document.getElementById("btn-close-tasks-drawer");
  if (btnCloseTasks) {
    btnCloseTasks.onclick = () => {
      document.getElementById("modal-tasks-drawer")?.classList.add("hidden");
    };
  }
  const btnRefreshTasks = document.getElementById("btn-refresh-tasks");
  if (btnRefreshTasks) {
    btnRefreshTasks.onclick = renderTasksList;
  }

  // Feature 4 & 5: Multi-Terminal Buttons
  const btnAddTerm = document.getElementById("btn-add-terminal");
  if (btnAddTerm) {
    btnAddTerm.onclick = () => {
      createNewTerminalTab();
      showToast("Terminal baru berhasil dibuka!", "info");
    };
  }

  const btnRestartPty = document.getElementById("btn-restart-pty");
  if (btnRestartPty) {
    btnRestartPty.onclick = () => {
      restartActiveTerminal();
    };
  }

  const btnClearTerm = document.getElementById("btn-clear-terminal");
  if (btnClearTerm) {
    btnClearTerm.onclick = () => {
      if (appState.xtermInstance) {
        appState.xtermInstance.clear();
      }
    };
  }

  // Feature 6: Terminal Auto Repair Button
  const btnAutoRepair = document.getElementById("btn-terminal-auto-repair");
  if (btnAutoRepair) {
    btnAutoRepair.onclick = () => {
      startAutonomousRepair();
    };
  }

  // Quick Prompt buttons
  bindQuickPrompts();

  // Tree Search Filter
  if (treeFilter) {
    treeFilter.oninput = () => {
      const q = treeFilter.value.toLowerCase().trim();
      if (!q) {
        document.querySelectorAll(".file-tree-node").forEach(node => {
          node.style.display = "flex";
        });
        document.querySelectorAll(".file-tree-children").forEach(childContainer => {
          const parentItem = childContainer.closest(".file-tree-item");
          const parentRow = parentItem ? parentItem.querySelector(":scope > .file-tree-node") : null;
          const p = parentRow ? parentRow.dataset.path : null;
          childContainer.style.display = (p && appState.collapsedFolders.has(p)) ? "none" : "block";
        });
        return;
      }

      document.querySelectorAll(".file-tree-children").forEach(el => el.style.display = "block");
      const filterItem = (itemEl) => {
        const row = itemEl.querySelector(":scope > .file-tree-node");
        if (!row) return false;
        const isDir = row.dataset.isDir === "true";
        if (!isDir) {
          const name = row.dataset.name || "";
          const p = (row.dataset.path || "").toLowerCase();
          const match = name.includes(q) || p.includes(q);
          row.style.display = match ? "flex" : "none";
          return match;
        }
        const childrenWrap = itemEl.querySelector(":scope > .file-tree-children");
        let hasMatch = false;
        if (childrenWrap) {
          Array.from(childrenWrap.children).forEach(ch => {
            if (ch.classList.contains("file-tree-item") && filterItem(ch)) {
              hasMatch = true;
            }
          });
        }
        const dirMatch = (row.dataset.name || "").includes(q);
        row.style.display = (hasMatch || dirMatch) ? "flex" : "none";
        return hasMatch || dirMatch;
      };
      const treeRoot = document.getElementById("file-tree-container");
      if (treeRoot) {
        Array.from(treeRoot.children).forEach(ch => {
          if (ch.classList.contains("file-tree-item")) filterItem(ch);
        });
      }
    };
  }

  // Inspector Tabs Navigation
  const tabArt = document.getElementById("tab-btn-artifacts");
  if (tabArt) tabArt.onclick = () => switchTab("artifacts");
  const tabEd = document.getElementById("tab-btn-editor");
  if (tabEd) tabEd.onclick = () => switchTab("editor");
  const tabTerm = document.getElementById("tab-btn-terminal");
  if (tabTerm) tabTerm.onclick = () => switchTab("terminal");
  const tabProb = document.getElementById("tab-btn-problems");
  if (tabProb) tabProb.onclick = () => switchTab("problems");

  const actArt = document.getElementById("act-btn-artifacts");
  if (actArt) actArt.onclick = () => switchTab("artifacts");
  const actTerm = document.getElementById("act-btn-terminal");
  if (actTerm) actTerm.onclick = () => switchTab("terminal");

  const statusProb = document.getElementById("status-problems-pill");
  if (statusProb) statusProb.onclick = () => switchTab("problems");

  const btnRefreshDiag = document.getElementById("btn-refresh-diagnostics");
  if (btnRefreshDiag) btnRefreshDiag.onclick = () => requestDiagnosticsForCurrentFile(true);

  // Floating selection action pill buttons
  const btnPillEdit = document.getElementById("btn-pill-edit");
  if (btnPillEdit) btnPillEdit.onclick = () => openInlineEditWidget();
  const btnPillExplain = document.getElementById("btn-pill-explain");
  if (btnPillExplain) btnPillExplain.onclick = () => explainSelectedCode();
  const btnPillTest = document.getElementById("btn-pill-test");
  if (btnPillTest) btnPillTest.onclick = () => testSelectedCode();

  // Save Code button in editor
  const saveCodeBtn = document.getElementById("btn-save-code");
  if (saveCodeBtn) saveCodeBtn.onclick = saveCurrentEditorFile;

  // Run Polyglot Code button
  const runEditorBtn = document.getElementById("btn-run-editor-code");
  if (runEditorBtn) {
    runEditorBtn.onclick = executeCurrentFile;
  }

  // Feature 4: Monaco Diff Action Buttons (Accept, Reject/Revert, Split Toggle)
  const btnAcceptDiff = document.getElementById("btn-accept-diff");
  if (btnAcceptDiff) {
    btnAcceptDiff.onclick = async () => {
      const art = appState.artifacts[appState.selectedArtifactIndex];
      const targetPath = art?.path || "file";
      if (art) art.status = "accepted";
      if (art?.path && appState.currentFile === art.path) {
        await reloadOpenFileIfChanged(art.path);
      }
      appendTerminalLine(`[DIFF ACCEPT] Changes to '${targetPath}' accepted.`);
      btnAcceptDiff.innerHTML = `<i data-lucide="check" class="w-3 h-3 text-emerald-300"></i> Accepted`;
      safeCreateIcons({ root: btnAcceptDiff });
      setTimeout(() => {
        btnAcceptDiff.innerHTML = `<i data-lucide="check" class="w-3 h-3"></i> Accept`;
        safeCreateIcons({ root: btnAcceptDiff });
      }, 2000);
    };
  }

  const btnRejectDiff = document.getElementById("btn-reject-diff");
  if (btnRejectDiff) {
    btnRejectDiff.onclick = async () => {
      const art = appState.artifacts[appState.selectedArtifactIndex];
      if (!art || !art.path) return;
      const confirmed = await showConfirmDialog({
        title: "Revert File Changes",
        message: `Revert changes to '${art.path}' back to original content?`,
        confirmText: "Revert",
        cancelText: "Cancel",
        isDanger: true,
        storageKey: "dont_show_revert_diff_confirm"
      });
      if (!confirmed) return;

      try {
        const data = await apiJson("/api/revert-diff", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            path: art.path,
            original_content: art.original_content || ""
          })
        });
        if (data.success) {
          art.status = "reverted";
          showToast(`Reverted '${art.path}'`, "info");
          appendTerminalLine(`[DIFF REVERT] Successfully reverted '${art.path}'.`);
          btnRejectDiff.innerHTML = `<i data-lucide="check" class="w-3 h-3 text-red-300"></i> Reverted`;
          safeCreateIcons({ root: btnRejectDiff });
          setTimeout(() => {
            btnRejectDiff.innerHTML = `<i data-lucide="rotate-ccw" class="w-3 h-3"></i> Revert`;
            safeCreateIcons({ root: btnRejectDiff });
          }, 2000);
          await reloadOpenFileIfChanged(art.path);
          fetchFileTree();
        } else {
          showToast(`Failed to revert: ${data.error}`, "error");
        }
      } catch (err) {
        showToast(`Revert network error: ${err.message}`, "error");
      }
    };
  }

  const btnToggleSplit = document.getElementById("btn-toggle-diff-split");
  if (btnToggleSplit) {
    btnToggleSplit.onclick = () => {
      appState.renderSideBySide = !appState.renderSideBySide;
      if (appState.monacoDiffEditorInstance) {
        appState.monacoDiffEditorInstance.updateOptions({
          renderSideBySide: appState.renderSideBySide
        });
      }
      btnToggleSplit.textContent = appState.renderSideBySide ? "Split" : "Inline";
    };
  }

  // Artifact History Select
  const artHistorySelect = document.getElementById("artifact-history-select");
  if (artHistorySelect) {
    artHistorySelect.onchange = (e) => {
      const idx = parseInt(e.target.value, 10);
      if (Number.isNaN(idx) || idx < 0 || idx >= appState.artifacts.length) return;
      appState.selectedArtifactIndex = idx;
      renderSelectedArtifact();
    };
  }

  // Copy Code in editor
  const copyCodeBtn = document.getElementById("btn-copy-code");
  if (copyCodeBtn) {
    copyCodeBtn.onclick = async () => {
      const fb = document.getElementById("monaco-fallback-editor");
      const val = appState.monacoEditorInstance
        ? appState.monacoEditorInstance.getValue()
        : (fb ? fb.value : "");
      if (val) {
        await copyTextSafe(val, "Code copied to clipboard");
      }
    };
  }

  // Chat model select change
  const chatModelSelect = document.getElementById("chat-model-select");
  if (chatModelSelect) {
    chatModelSelect.onchange = async () => {
      const selected = chatModelSelect.value;
      appState.config.model = selected;
      const setModel = document.getElementById("setting-model");
      if (setModel && Array.from(setModel.options).some(o => o.value === selected)) {
        setModel.value = selected;
      }
      const statusModel = document.getElementById("status-model-name");
      if (statusModel) statusModel.textContent = selected;
      const updates = { model: selected };
      if (selected.startsWith("combo/") || selected.includes("/")) {
        updates.provider = "router";
        updates.router_default_combo = selected.startsWith("combo/") ? selected : (appState.config.router_default_combo || "combo/smart-3tier");
        appState.config.provider = "router";
      } else if (appState.config.provider === "router" || !appState.config.provider) {
        updates.provider = "gemini_api";
        appState.config.provider = "gemini_api";
      }
      const setProviderEl = document.getElementById("setting-provider");
      if (setProviderEl && updates.provider) {
        setProviderEl.value = updates.provider;
      }
      try {
        await apiJson("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ settings: updates })
        });
      } catch (e) {}
    };
  }

  // Layout Preset & Quick Header Theme Switcher
  document.querySelectorAll(".layout-preset-btn[data-layout-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyLayoutPreset(btn.getAttribute("data-layout-preset") || "split");
    });
  });

  const btnHdrTheme = document.getElementById("btn-header-theme");
  const popThemePacks = document.getElementById("popover-theme-packs");
  if (btnHdrTheme && popThemePacks) {
    btnHdrTheme.addEventListener("click", (e) => {
      e.stopPropagation();
      renderThemePackControls();
      const willOpen = popThemePacks.classList.contains("hidden");
      document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden"));
      popThemePacks.classList.toggle("hidden", !willOpen);
      btnHdrTheme.setAttribute("aria-expanded", willOpen ? "true" : "false");
    });
    document.addEventListener("click", (e) => {
      if (!popThemePacks.classList.contains("hidden") && !popThemePacks.contains(e.target) && !btnHdrTheme.contains(e.target)) {
        closeThemePacksPopover();
      }
    });
  }
  const sbThemePill = document.getElementById("status-theme-pill");
  if (sbThemePill) {
    sbThemePill.addEventListener("click", () => {
      openSettingsModal("appearance");
    });
  }

  // Window Layout Toggles
  const toggleExpBtn = document.getElementById("toggle-explorer-btn");
  if (toggleExpBtn) {
    toggleExpBtn.onclick = () => {
      const sp = document.getElementById("side-panel");
      if (sp) {
        sp.classList.toggle("hidden");
        if (sp.classList.contains("hidden")) {
          document.querySelectorAll(".act-btn").forEach(b => b.classList.remove("active", "text-white"));
        } else {
          toggleSidePanel(appState.activeSidePanel || "projects", true);
        }
        syncResizerVisibility();
        syncLayoutPresetButtons();
        layoutInspectorViews();
      }
    };
  }

  const toggleInspBtn = document.getElementById("toggle-inspector-btn");
  if (toggleInspBtn) {
    toggleInspBtn.onclick = () => {
      const ip = document.getElementById("inspector-pane");
      if (ip) {
        ip.classList.toggle("hidden");
        syncResizerVisibility();
        syncLayoutPresetButtons();
        layoutInspectorViews();
      }
    };
  }

  // Activity Bar Navigation (Projects / Explorer / Search / Git / Rules / Sessions / Settings)
  const actProj = document.getElementById("act-btn-projects");
  if (actProj) actProj.onclick = () => toggleSidePanel("projects");
  const actExp = document.getElementById("act-btn-explorer");
  if (actExp) actExp.onclick = () => toggleSidePanel("explorer");
  const actSearch = document.getElementById("act-btn-search");
  if (actSearch) actSearch.onclick = () => toggleSidePanel("search");
  const actGit = document.getElementById("act-btn-git");
  if (actGit) actGit.onclick = () => toggleSidePanel("git");
  const actRules = document.getElementById("act-btn-rules");
  if (actRules) actRules.onclick = () => toggleSidePanel("rules");
  const actSpecs = document.getElementById("act-btn-specs");
  if (actSpecs) actSpecs.onclick = () => toggleSidePanel("specs");
  const actSkills = document.getElementById("act-btn-skills");
  if (actSkills) actSkills.onclick = () => toggleSidePanel("skills");
  const actMcp = document.getElementById("act-btn-mcp");
  if (actMcp) actMcp.onclick = () => toggleSidePanel("mcp");
  const actRouter = document.getElementById("act-btn-router");
  if (actRouter) actRouter.onclick = () => openNineRouterModal("overview");
  const hdrRouter = document.getElementById("btn-header-9router");
  if (hdrRouter) hdrRouter.onclick = () => openNineRouterModal("overview");
  const actSet = document.getElementById("act-btn-settings");
  if (actSet) actSet.onclick = () => openSettingsModal("general");

  const skillsSearch = document.getElementById("skills-search-input");
  if (skillsSearch) {
    skillsSearch.oninput = () => {
      const q = skillsSearch.value.toLowerCase().trim();
      document.querySelectorAll(".skill-card").forEach(c => {
        const text = c.textContent.toLowerCase();
        c.style.display = text.includes(q) ? "" : "none";
      });
    };
  }

  const createSkillForm = document.getElementById("create-skill-form");
  const btnToggleCreateSkill = document.getElementById("btn-toggle-create-skill");
  const btnCancelCreateSkill = document.getElementById("btn-cancel-create-skill");
  const btnSaveNewSkill = document.getElementById("btn-save-new-skill");
  const resetCreateSkillForm = () => {
    ["input-new-skill-id", "input-new-skill-title", "input-new-skill-desc", "input-new-skill-prompt"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = "";
    });
    createSkillForm?.classList.add("hidden");
  };
  if (btnToggleCreateSkill && createSkillForm) {
    btnToggleCreateSkill.onclick = () => {
      createSkillForm.classList.toggle("hidden");
      if (!createSkillForm.classList.contains("hidden")) {
        document.getElementById("input-new-skill-id")?.focus();
      }
    };
  }
  if (btnCancelCreateSkill) btnCancelCreateSkill.onclick = resetCreateSkillForm;
  if (btnSaveNewSkill) {
    btnSaveNewSkill.onclick = async () => {
      const slug = (document.getElementById("input-new-skill-id")?.value || "").trim();
      const name = (document.getElementById("input-new-skill-title")?.value || "").trim() || slug;
      const description = (document.getElementById("input-new-skill-desc")?.value || "").trim();
      const instructions = (document.getElementById("input-new-skill-prompt")?.value || "").trim();
      if (!slug || !instructions) {
        showToast("Skill ID and instructions are required.", "warning");
        return;
      }
      btnSaveNewSkill.disabled = true;
      try {
        const res = await apiJson("/api/skills/create", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ slug, name, description, instructions, category: "Custom" })
        });
        if (res && res.success) {
          showToast(`Custom skill '${slug}' saved.`, "success");
          resetCreateSkillForm();
          appState.allSkills = [];
          await loadSkillsList();
        } else {
          showToast(res?.error || "Failed to save custom skill.", "error");
        }
      } catch (err) {
        showToast(`Skill save error: ${err.message}`, "error");
      } finally {
        btnSaveNewSkill.disabled = false;
      }
    };
  }

  // Top Menu Handlers
  const itemEditInline = document.getElementById("item-edit-inline");
  if (itemEditInline) itemEditInline.onclick = () => { document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden")); openInlineEditWidget(); };
  const itemEditFormat = document.getElementById("item-edit-format");
  if (itemEditFormat) itemEditFormat.onclick = () => {
    document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden"));
    if (appState.monacoEditorInstance) {
      appState.monacoEditorInstance.getAction('editor.action.formatDocument')?.run();
    }
  };
  const itemViewSearch = document.getElementById("item-view-search");
  if (itemViewSearch) itemViewSearch.onclick = () => { document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden")); toggleSidePanel("search", true); };
  const itemViewGit = document.getElementById("item-view-git");
  if (itemViewGit) itemViewGit.onclick = () => { document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden")); toggleSidePanel("git", true); };
  const itemViewRules = document.getElementById("item-view-rules");
  if (itemViewRules) itemViewRules.onclick = () => { document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden")); toggleSidePanel("rules", true); };
  const itemViewCmdPalette = document.getElementById("item-view-command-palette");
  if (itemViewCmdPalette) itemViewCmdPalette.onclick = () => { document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden")); openCommandPalette(true); };

  const itemGitPanel = document.getElementById("item-git-panel");
  if (itemGitPanel) itemGitPanel.onclick = () => { document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden")); toggleSidePanel("git", true); };
  const itemGitAiCommit = document.getElementById("item-git-ai-commit");
  if (itemGitAiCommit) itemGitAiCommit.onclick = () => {
    document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden"));
    toggleSidePanel("git", true);
    generateAiCommitMessage();
  };
  const itemGitCommit = document.getElementById("item-git-commit");
  if (itemGitCommit) itemGitCommit.onclick = () => {
    document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden"));
    toggleSidePanel("git", true);
    const msgInp = document.getElementById("git-commit-msg-input");
    if (msgInp) setTimeout(() => msgInp.focus(), 60);
  };
  const itemGitInit = document.getElementById("item-git-init");
  if (itemGitInit) itemGitInit.onclick = () => { document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden")); initGitRepo(); };

  // Quick Open in Titlebar
  const btnQuickOpen = document.getElementById("btn-quick-open");
  if (btnQuickOpen) btnQuickOpen.onclick = () => openCommandPalette(false);

  // Search in Files Panel
  const btnSearchGo = document.getElementById("btn-search-go");
  const searchInp = document.getElementById("search-query-input");
  if (btnSearchGo) btnSearchGo.onclick = performWorkspaceSearch;
  if (searchInp) {
    searchInp.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        performWorkspaceSearch();
      }
    };
  }
  const btnClearSearch = document.getElementById("btn-clear-search");
  if (btnClearSearch) {
    btnClearSearch.onclick = () => {
      if (searchInp) searchInp.value = "";
      const replaceInp = document.getElementById("search-replace-input");
      if (replaceInp) replaceInp.value = "";
      const resultsEl = document.getElementById("search-results-container");
      if (resultsEl) resultsEl.innerHTML = '<div class="text-[11px] text-zinc-500 italic p-3 text-center font-sans">Type query and press Enter to search</div>';
      const countEl = document.getElementById("search-stats");
      if (countEl) countEl.textContent = "0 results";
    };
  }
  const btnReplacePreview = document.getElementById("btn-replace-preview");
  if (btnReplacePreview) btnReplacePreview.onclick = () => executeSearchReplace(true);
  const btnReplaceApply = document.getElementById("btn-replace-apply");
  if (btnReplaceApply) btnReplaceApply.onclick = () => executeSearchReplace(false);
  const replaceInp = document.getElementById("search-replace-input");
  if (replaceInp) {
    replaceInp.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        executeSearchReplace(true);
      }
    };
  }

  // Git / Source Control Panel
  const btnGitRefresh = document.getElementById("btn-git-refresh");
  if (btnGitRefresh) btnGitRefresh.onclick = fetchGitStatus;
  const btnGitFetch = document.getElementById("btn-git-fetch");
  if (btnGitFetch) btnGitFetch.onclick = () => syncGitRepo("fetch");
  const btnGitPull = document.getElementById("btn-git-pull");
  if (btnGitPull) btnGitPull.onclick = () => syncGitRepo("pull");
  const btnGitPush = document.getElementById("btn-git-push");
  if (btnGitPush) btnGitPush.onclick = () => syncGitRepo("push");
  const btnGitStageAll = document.getElementById("btn-git-stage-all");
  if (btnGitStageAll) btnGitStageAll.onclick = () => stageGitFile("", true);
  const btnGitUnstageAll = document.getElementById("btn-git-unstage-all");
  if (btnGitUnstageAll) btnGitUnstageAll.onclick = () => unstageGitFile("", true);
  const gitBranchSelect = document.getElementById("git-branch-select");
  if (gitBranchSelect) {
    gitBranchSelect.onchange = () => {
      const targetBranch = gitBranchSelect.value;
      if (targetBranch) checkoutGitBranch(targetBranch, false);
    };
  }
  const btnGitNewBranch = document.getElementById("btn-git-new-branch");
  if (btnGitNewBranch) {
    btnGitNewBranch.onclick = async () => {
      const branchName = await showPromptDialog({
        title: "Create New Git Branch",
        message: "Masukkan nama branch baru (tanpa spasi):",
        placeholder: "feature/my-change"
      });
      if (branchName && branchName.trim()) {
        await checkoutGitBranch(branchName.trim(), true);
      }
    };
  }
  const btnGitInit = document.getElementById("btn-git-init-repo");
  if (btnGitInit) btnGitInit.onclick = initGitRepo;
  const btnAiGenCommit = document.getElementById("btn-ai-gen-commit");
  if (btnAiGenCommit) btnAiGenCommit.onclick = generateAiCommitMessage;
  const btnGitCommitSubmit = document.getElementById("btn-git-commit-submit");
  if (btnGitCommitSubmit) btnGitCommitSubmit.onclick = submitGitCommit;
  const gitCommitMsgInput = document.getElementById("git-commit-msg-input");
  if (gitCommitMsgInput) {
    gitCommitMsgInput.onkeydown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        submitGitCommit();
      }
    };
  }

  // Custom Rules & Project Memory Panel
  const btnSaveRules = document.getElementById("btn-save-rules");
  if (btnSaveRules) btnSaveRules.onclick = saveRules;
  const btnSaveMemory = document.getElementById("btn-save-memory");
  if (btnSaveMemory) btnSaveMemory.onclick = saveProjectMemory;
  const btnRefreshMemory = document.getElementById("btn-refresh-memory");
  if (btnRefreshMemory) btnRefreshMemory.onclick = fetchProjectMemory;

  // Monaco Action Bar / Code Lens
  const btnInlineTrigger = document.getElementById("btn-inline-edit-trigger");
  if (btnInlineTrigger) btnInlineTrigger.onclick = openInlineEditWidget;
  const btnExplainCode = document.getElementById("btn-explain-code");
  if (btnExplainCode) btnExplainCode.onclick = explainSelectedCode;
  const btnTestCode = document.getElementById("btn-test-code");
  if (btnTestCode) btnTestCode.onclick = testSelectedCode;

  // Inline AI Edit Widget
  const btnCloseInline = document.getElementById("btn-close-inline-edit");
  if (btnCloseInline) btnCloseInline.onclick = closeInlineEditWidget;
  const btnSubmitInline = document.getElementById("btn-submit-inline-edit");
  if (btnSubmitInline) btnSubmitInline.onclick = submitInlineEdit;
  const inlineEditInput = document.getElementById("inline-edit-input");
  if (inlineEditInput) {
    inlineEditInput.onkeydown = (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        submitInlineEdit();
      } else if (e.key === "Escape") {
        e.preventDefault();
        closeInlineEditWidget();
      }
    };
  }
  const btnInlineAccept = document.getElementById("btn-inline-accept");
  if (btnInlineAccept) btnInlineAccept.onclick = acceptInlineEdit;
  const btnInlineReject = document.getElementById("btn-inline-reject");
  if (btnInlineReject) btnInlineReject.onclick = rejectInlineEdit;

  // Command Palette
  const cmdPaletteModal = document.getElementById("modal-command-palette");
  const cmdPaletteInput = document.getElementById("cmd-palette-input");
  if (cmdPaletteModal) {
    cmdPaletteModal.onclick = (e) => {
      if (e.target === cmdPaletteModal) closeCommandPalette();
    };
  }
  if (cmdPaletteInput) {
    cmdPaletteInput.oninput = () => renderCommandPaletteFiltered();
    cmdPaletteInput.onkeydown = handleCommandPaletteKeydown;
  }

  const collapseAllBtn = document.getElementById("btn-collapse-all");
  if (collapseAllBtn) collapseAllBtn.onclick = collapseAllFolders;

  const expandAllBtn = document.getElementById("btn-expand-all");
  if (expandAllBtn) expandAllBtn.onclick = expandAllFolders;

  const refreshTreeBtn = document.getElementById("btn-refresh-tree");
  if (refreshTreeBtn) refreshTreeBtn.onclick = fetchFileTree;

  // File Tree & Workspace Action Buttons
  const actBtnNewProj = document.getElementById("act-btn-new-project");
  if (actBtnNewProj) actBtnNewProj.onclick = openNewProjectModal;

  const actBtnOpenWs = document.getElementById("act-btn-open-workspace");
  if (actBtnOpenWs) actBtnOpenWs.onclick = openWorkspaceModal;

  const btnTreeNewFile = document.getElementById("btn-tree-new-file");
  if (btnTreeNewFile) btnTreeNewFile.onclick = () => startInlineCreate('file');

  const btnTreeNewFolder = document.getElementById("btn-tree-new-folder");
  if (btnTreeNewFolder) btnTreeNewFolder.onclick = () => startInlineCreate('directory');

  const btnTreeOpenWs = document.getElementById("btn-tree-open-ws");
  if (btnTreeOpenWs) btnTreeOpenWs.onclick = openWorkspaceModal;

  const btnTreeCloseWs = document.getElementById("btn-tree-close-ws");
  if (btnTreeCloseWs) btnTreeCloseWs.onclick = closeWorkspace;

  // Projects Hub Action Buttons (Screenshot 2)
  const btnProjNew = document.getElementById("btn-projects-new");
  if (btnProjNew) btnProjNew.onclick = openNewProjectModal;

  const btnProjOpen = document.getElementById("btn-projects-open");
  if (btnProjOpen) btnProjOpen.onclick = openWorkspaceModal;

  const btnProjRefresh = document.getElementById("btn-projects-refresh");
  if (btnProjRefresh) btnProjRefresh.onclick = () => loadProjects();

  const btnBulkMode = document.getElementById("btn-projects-bulk-mode");
  const bulkBar = document.getElementById("projects-bulk-bar");
  const btnBulkCancel = document.getElementById("btn-projects-bulk-cancel");
  const btnBulkDelete = document.getElementById("btn-projects-bulk-delete");
  const exitBulkMode = () => {
    appState.bulkSessionMode = false;
    appState.bulkSelectedSessions = new Map();
    bulkBar?.classList.add("hidden");
    updateBulkSessionBar();
    renderProjectsTree(appState.projects, document.getElementById("input-filter-projects")?.value || "");
  };
  if (btnBulkMode) {
    btnBulkMode.onclick = () => {
      appState.bulkSessionMode = !appState.bulkSessionMode;
      appState.bulkSelectedSessions = new Map();
      bulkBar?.classList.toggle("hidden", !appState.bulkSessionMode);
      updateBulkSessionBar();
      renderProjectsTree(appState.projects, document.getElementById("input-filter-projects")?.value || "");
    };
  }
  if (btnBulkCancel) btnBulkCancel.onclick = exitBulkMode;
  if (btnBulkDelete) {
    btnBulkDelete.onclick = async () => {
      const entries = Array.from((appState.bulkSelectedSessions || new Map()).values());
      if (!entries.length) return;
      const confirmed = await showConfirmDialog({
        title: "Delete Selected Sessions",
        message: `Delete ${entries.length} selected session(s)? This cannot be undone.`,
        confirmText: `Delete (${entries.length})`,
        isDanger: true,
      });
      if (!confirmed) return;
      btnBulkDelete.disabled = true;
      let deleted = 0;
      for (const entry of entries) {
        try {
          const data = await apiJson("/api/sessions/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: entry.id, project_path: entry.project_path || "" }),
          });
          if (data && data.success) {
            deleted += 1;
            if (entry.id === appState.activeSessionId) {
              appState.activeSessionId = null;
              localStorage.removeItem("gemcode_active_session");
            }
          }
        } catch (_) {}
      }
      showToast(`Deleted ${deleted}/${entries.length} session(s).`, deleted > 0 ? "success" : "error");
      exitBulkMode();
      await loadProjects();
      await fetchSessions(false);
    };
  }

  const inputFilterProj = document.getElementById("input-filter-projects");
  const projSearchHits = document.getElementById("projects-search-hits");
  let _projSearchTimer = null;
  if (inputFilterProj) {
    inputFilterProj.oninput = () => {
      const q = inputFilterProj.value;
      renderProjectsTree(appState.projects, q);
      if (!projSearchHits) return;
      clearTimeout(_projSearchTimer);
      const trimmed = q.trim();
      if (trimmed.length < 2) {
        projSearchHits.classList.add("hidden");
        projSearchHits.innerHTML = "";
        return;
      }
      _projSearchTimer = setTimeout(async () => {
        try {
          const res = await apiJson(`/api/sessions/search?q=${encodeURIComponent(trimmed)}`);
          const hits = res?.results || [];
          if (!hits.length) {
            projSearchHits.classList.add("hidden");
            projSearchHits.innerHTML = "";
            return;
          }
          projSearchHits.innerHTML = hits.slice(0, 6).map(h => `
            <button type="button" class="proj-search-hit w-full text-left px-2 py-1 rounded hover:bg-white/[0.06] border border-white/[0.06] transition block" data-hit-sid="${escapeHtml(h.id)}">
              <div class="font-medium text-zinc-200 truncate">${escapeHtml(h.title || h.id)}</div>
              <div class="text-[10px] text-zinc-400 truncate font-mono">${escapeHtml(h.snippet || "")}</div>
            </button>
          `).join("");
          projSearchHits.querySelectorAll(".proj-search-hit").forEach(btn => {
            btn.onclick = () => {
              const sid = btn.getAttribute("data-hit-sid");
              if (sid) loadSession(sid);
            };
          });
          projSearchHits.classList.remove("hidden");
        } catch (_) {}
      }, 250);
    };
  }

  // Explorer Empty State Buttons
  const btnEmptyOpenFolder = document.getElementById("btn-empty-open-folder");
  if (btnEmptyOpenFolder) btnEmptyOpenFolder.onclick = openWorkspaceModal;

  const btnEmptyNewProj = document.getElementById("btn-empty-new-proj");
  if (btnEmptyNewProj) btnEmptyNewProj.onclick = openNewProjectModal;

  // Welcome Screen Empty State Buttons
  const btnWelcomeOpenWs = document.getElementById("welcome-btn-open-ws");
  if (btnWelcomeOpenWs) btnWelcomeOpenWs.onclick = openWorkspaceModal;

  const btnWelcomeNewProj = document.getElementById("welcome-btn-new-proj");
  if (btnWelcomeNewProj) btnWelcomeNewProj.onclick = openNewProjectModal;

  // Rename & Delete Session Modal Handlers (Projects Hub)
  const btnCloseRename = document.getElementById("btn-close-rename-sess");
  if (btnCloseRename) btnCloseRename.onclick = closeRenameSessionModal;
  const btnCancelRename = document.getElementById("btn-cancel-rename-session");
  if (btnCancelRename) btnCancelRename.onclick = closeRenameSessionModal;
  const btnSubmitRename = document.getElementById("btn-submit-rename-session");
  if (btnSubmitRename) btnSubmitRename.onclick = submitRenameSession;
  const inputRename = document.getElementById("input-rename-session");
  if (inputRename) {
    inputRename.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submitRenameSession();
      } else if (e.key === "Escape") {
        closeRenameSessionModal();
      }
    };
  }

  const btnCloseDelete = document.getElementById("btn-close-delete-sess");
  if (btnCloseDelete) btnCloseDelete.onclick = closeDeleteSessionModal;
  const btnCancelDelete = document.getElementById("btn-cancel-delete-session");
  if (btnCancelDelete) btnCancelDelete.onclick = closeDeleteSessionModal;
  const btnConfirmDelete = document.getElementById("btn-confirm-delete-session");
  if (btnConfirmDelete) btnConfirmDelete.onclick = submitDeleteSession;

  const statusWsPath = document.getElementById("status-workspace-path");
  if (statusWsPath) statusWsPath.onclick = openWorkspaceModal;

  // Open Workspace Modal Buttons
  const btnCloseOpenWs = document.getElementById("btn-close-open-ws");
  if (btnCloseOpenWs) btnCloseOpenWs.onclick = closeWorkspaceModal;

  const btnCancelOpenWs = document.getElementById("btn-cancel-open-ws");
  if (btnCancelOpenWs) btnCancelOpenWs.onclick = closeWorkspaceModal;

  const btnNativePicker = document.getElementById("btn-native-folder-picker");
  if (btnNativePicker) btnNativePicker.onclick = () => browseNativeFolder(false);

  const btnSubmitOpenPath = document.getElementById("btn-submit-open-path");
  const inputOpenPath = document.getElementById("input-open-ws-path");
  if (btnSubmitOpenPath && inputOpenPath) {
    btnSubmitOpenPath.onclick = () => switchWorkspace(inputOpenPath.value.trim());
    inputOpenPath.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        switchWorkspace(inputOpenPath.value.trim());
      }
    };
  }

  // Inline File/Folder Creation Input
  const inlineInput = document.getElementById("inline-create-input");
  if (inlineInput) {
    inlineInput.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submitInlineCreate();
      } else if (e.key === "Escape") {
        e.preventDefault();
        cancelInlineCreate();
      }
    };
  }

  const btnCancelInline = document.getElementById("btn-inline-create-cancel");
  if (btnCancelInline) btnCancelInline.onclick = cancelInlineCreate;

  // Language selectors
  const settingLang = document.getElementById("setting-language");
  if (settingLang) {
    settingLang.onchange = () => {
      setLanguage(settingLang.value, true);
      const toastMsgs = {
        id: "Bahasa diubah ke Indonesia",
        en: "Language switched to English",
        zh: "语言已切换为简体中文",
        ja: "言語を日本語に切り替えました"
      };
      showToast(toastMsgs[settingLang.value] || "Language changed", "info");
    };
  }

  const statusLangPill = document.getElementById("status-language-pill");
  if (statusLangPill) {
    statusLangPill.onclick = (e) => {
      e.stopPropagation();
      const langs = ["id", "en", "zh", "ja"];
      const currentIdx = langs.indexOf(appState.language || "id");
      const nextLang = langs[(currentIdx + 1) % langs.length];
      setLanguage(nextLang, true);
      const toastMsgs = {
        id: "Bahasa diubah ke Indonesia (ID)",
        en: "Language switched to English (EN)",
        zh: "语言切换为简体中文 (ZH)",
        ja: "言語を日本語に切り替えました (JA)"
      };
      showToast(toastMsgs[nextLang], "info");
    };
  }

  // Feature 5: Ollama Model Fetcher
  const btnFetchOllama = document.getElementById("btn-fetch-ollama-models");
  if (btnFetchOllama) {
    btnFetchOllama.onclick = async () => {
      btnFetchOllama.disabled = true;
      btnFetchOllama.innerHTML = `<i data-lucide="loader-2" class="w-3.5 h-3.5 animate-spin"></i>`;
      try {
        const endpoint = document.getElementById("setting-ollama-endpoint")?.value || "http://127.0.0.1:11434";
        const data = await apiJson(`/api/ollama/models?endpoint=${encodeURIComponent(endpoint)}`);
        const modelSelect = document.getElementById("setting-ollama-model");
        if (data.success && data.models && data.models.length > 0) {
          if (modelSelect) {
            modelSelect.innerHTML = data.models.map(m => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("");
            if (appState.config && appState.config.ollama_model && data.models.includes(appState.config.ollama_model)) {
              modelSelect.value = appState.config.ollama_model;
            }
          }
          showToast(`Ditemukan ${data.models.length} model Ollama lokal!`, "success");
        } else {
          showToast(data.error || `Ollama offline atau tidak ada model di ${endpoint}`, "warning");
        }
      } catch (e) {
        showToast(`Gagal menghubungi Ollama: ${e.message}`, "error");
      } finally {
        btnFetchOllama.disabled = false;
        btnFetchOllama.innerHTML = `<i data-lucide="refresh-cw" class="w-3.5 h-3.5"></i>`;
        safeCreateIcons({ root: btnFetchOllama });
      }
    };
  }

  // Toggle API Key visibility
  const toggleKeyBtn = document.getElementById("toggle-key-visibility");
  if (toggleKeyBtn) {
    toggleKeyBtn.onclick = () => {
      const inp = document.getElementById("setting-apikey");
      if (inp) inp.type = inp.type === "password" ? "text" : "password";
    };
  }

}

function updateProviderVisibility(prov) {
  const apiSec = document.getElementById("setting-api-section");
  const ollamaSec = document.getElementById("setting-ollama-section");
  const routerBanner = document.getElementById("setting-router-banner-row");
  if (!apiSec) return;

  if (prov === "ollama") {
    if (ollamaSec) ollamaSec.classList.remove("hidden");
    if (routerBanner) routerBanner.classList.add("hidden");
    apiSec.classList.add("opacity-50");
  } else if (prov === "router") {
    if (ollamaSec) ollamaSec.classList.add("hidden");
    if (routerBanner) routerBanner.classList.remove("hidden");
    apiSec.classList.remove("opacity-50");
  } else {
    // gemini_api
    if (ollamaSec) ollamaSec.classList.add("hidden");
    if (routerBanner) routerBanner.classList.add("hidden");
    apiSec.classList.remove("opacity-50");
  }
}

// =========================================================================
// FEATURE 3: WORKSPACE RULES PRESETS (.gemini/rules.md)
// =========================================================================
const RULE_PRESETS = {
  python: `# Python Engineering Guidelines (.gemini/rules.md)
- Follow PEP 8 guidelines strictly (4 spaces indentation, snake_case names, PascalCase classes).
- Always include type hints (typing annotations) for all public functions and methods.
- Document modules, classes, and complex logic with clear docstrings.
- Write unit tests using pytest for all newly introduced algorithms or services.
- Never use wildcard imports (from module import *). Keep imports organized and clean.`,

  typescript: `# TypeScript & React Guidelines (.gemini/rules.md)
- Write strict TypeScript with explicit types; avoid 'any' wherever possible.
- Use functional React components with hooks (useState, useEffect, useMemo).
- Follow clean architecture: separate stateful logic into custom hooks and pure components.
- Style components with modern Tailwind CSS utility classes adhering to AMOLED dark mode (#000000).
- Ensure zero console warnings and complete prop validation.`,

  cpp: `# Modern C / C++ Guidelines (.gemini/rules.md)
- Adhere to Modern C++20 standards and RAII (Resource Acquisition Is Initialization).
- Strictly avoid raw pointers for resource ownership; use std::unique_ptr or std::shared_ptr.
- Prevent buffer overflows: prefer std::string_view, std::span, and bounds-checked containers.
- Write modular CMakeLists.txt configuration with zero compiler warnings (-Wall -Wextra).
- Keep header files self-contained and guarded with #pragma once.`,

  indonesian: `# Standar Panduan & Penjelasan (.gemini/rules.md)
- Gunakan Bahasa Indonesia teknis yang profesional, lugas, dan terstruktur dalam setiap penjelasan.
- Setiap kali melakukan perubahan kode, jelaskan akar masalah (root cause) dan alasan perbaikan.
- Tulis kode dengan standar clean-code internasional dan dokumentasi komentar yang jelas.
- Sebelum menyelesaikan tugas, selalu pastikan seluruh fungsi telah diuji dan bebas dari regresi.`,

  minimal: `# Minimalist & High-Performance Guidelines (.gemini/rules.md)
- Keep solutions minimal: write the simplest clean code that solves the problem robustly.
- Avoid unnecessary external dependencies or complex abstractions.
- Prioritize performance, memory safety, and algorithmic efficiency.
- Maintain high code density and readable variable names.`
};

function setupRulesPresets() {
  const select = document.getElementById("rules-preset-select");
  const applyBtn = document.getElementById("btn-apply-rules-preset");
  const textarea = document.getElementById("rules-content-input");
  if (!select || !applyBtn || !textarea) return;

  applyBtn.onclick = () => {
    const choice = select.value;
    if (!choice || !RULE_PRESETS[choice]) {
      showToast("Pilih salah satu template preset aturan terlebih dahulu.", "info");
      return;
    }
    textarea.value = RULE_PRESETS[choice];
    showToast(`Preset '${choice}' dimuat ke editor. Menyimpan...`, "info");
    const saveBtn = document.getElementById("btn-save-rules");
    if (saveBtn) saveBtn.click();
  };
}

// =========================================================================
// FEATURE 4: BACKGROUND TASKS & PROCESS MONITOR
// =========================================================================
let _tasksFetchInFlight = false;
async function fetchTasks() {
  if (_tasksFetchInFlight) return;
  _tasksFetchInFlight = true;
  try {
    const data = await apiJson("/api/tasks");
    if (data && data.success) {
      appState.tasks = data.tasks || [];
      const label = document.getElementById("status-tasks-label");
      if (label) {
        const active = data.active_count || 0;
        label.textContent = `${active} Task${active === 1 ? "" : "s"}`;
      }
    }
  } catch (err) {
  } finally {
    _tasksFetchInFlight = false;
  }
}

async function openTasksDrawer() {
  const modal = document.getElementById("modal-tasks-drawer");
  if (!modal) return;
  modal.classList.remove("hidden");
  await renderTasksList();
}

async function renderTasksList() {
  const container = document.getElementById("tasks-list-container");
  const summaryEl = document.getElementById("tasks-summary-text");
  if (!container) return;

  try {
    const data = await apiJson("/api/tasks");
    const tasks = data.tasks || [];
    const activeCount = data.active_count || 0;

    if (summaryEl) summaryEl.textContent = `${activeCount} active task${activeCount === 1 ? "" : "s"}`;

    if (tasks.length === 0) {
      container.innerHTML = `<div class="text-zinc-500 text-xs italic text-center py-6">No background tasks currently running.</div>`;
      return;
    }

    container.innerHTML = "";
    tasks.forEach(t => {
      const row = document.createElement("div");
      row.className = "ide-card-item flex items-center justify-between p-2.5";
      const isRunning = t.status === "running";
      const statusBadge = isRunning 
        ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-mono bg-emerald-500/15 text-emerald-400 border border-emerald-500/25 flex items-center gap-1"><span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span> Running</span>`
        : `<span class="px-1.5 py-0.5 rounded text-[9px] font-mono bg-white/[0.06] text-zinc-400">${escapeHtml(t.status)}</span>`;

      row.innerHTML = `
        <div class="flex items-center gap-2.5 min-w-0">
          <div class="w-6 h-6 rounded-md matte-inset-well border border-white/[0.08] flex items-center justify-center flex-shrink-0">
            <i data-lucide="${t.type === 'repair' ? 'wrench' : (t.type === 'agent' ? 'bot' : 'terminal')}" class="w-3.5 h-3.5"></i>
          </div>
          <div class="min-w-0">
            <div class="text-xs font-semibold truncate">${escapeHtml(t.name)}</div>
            <div class="text-[10px] text-zinc-400 font-mono">ID: ${escapeHtml(t.id)} • Runtime: ${t.elapsed_s || 0}s</div>
          </div>
        </div>
        <div class="flex items-center gap-2 flex-shrink-0">
          ${statusBadge}
          ${isRunning ? `<button class="btn-kill-task px-2 py-0.5 bg-red-950/40 hover:bg-red-900/60 text-red-300 border border-red-800/40 rounded text-[10px] transition font-mono" data-task-id="${escapeHtml(t.id)}">Kill</button>` : ''}
        </div>
      `;
      container.appendChild(row);
    });

    safeCreateIcons({ root: container });

    container.querySelectorAll(".btn-kill-task").forEach(btn => {
      btn.onclick = async () => {
        const taskId = btn.dataset.taskId;
        btn.disabled = true;
        btn.textContent = "...";
        try {
          const kData = await apiJson("/api/tasks/kill", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ task_id: taskId })
          });
          if (kData.success) {
            showToast(`Task '${taskId}' stopped.`, "info");
            renderTasksList();
            fetchTasks();
          } else {
            showToast(`Failed to kill task: ${kData.error}`, "error");
          }
        } catch (e) {
          showToast(`Error killing task: ${e.message}`, "error");
        }
      };
    });
  } catch (err) {
    container.innerHTML = `<div class="text-red-400 text-xs p-3">Failed to load tasks: ${escapeHtml(err.message)}</div>`;
  }
}

// =========================================================================
// FEATURE 5: SPEC-DRIVEN DEVELOPMENT (.specs) & AST REPO MAP
// =========================================================================
appState.activeSpecSlug = "";
appState.activeSpecStage = "requirements";
appState.activeSpecData = null;

function initSpecsPanel() {
  const btnNew = document.getElementById("btn-new-spec");
  const form = document.getElementById("new-spec-form");
  const btnCancel = document.getElementById("btn-cancel-spec");
  const btnGen = document.getElementById("btn-generate-spec");
  const selectSlug = document.getElementById("select-spec-slug");
  const btnSaveStage = document.getElementById("btn-save-spec-stage");
  const btnRepoMap = document.getElementById("btn-view-repomap");

  if (btnNew && form) {
    btnNew.onclick = () => {
      form.classList.toggle("hidden");
      document.getElementById("input-spec-title")?.focus();
    };
  }
  if (btnCancel && form) {
    btnCancel.onclick = () => form.classList.add("hidden");
  }
  if (btnGen) {
    btnGen.onclick = async () => {
      const title = document.getElementById("input-spec-title")?.value.trim();
      const desc = document.getElementById("input-spec-desc")?.value.trim();
      if (!title) {
        showToast("Enter a feature spec name first.", "warning");
        return;
      }
      btnGen.disabled = true;
      showToast(`Generating spec '${title}'...`, "info");
      try {
        const data = await apiJson("/api/specs/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title, description: desc || title, use_ai: true })
        });
        if (data.success) {
          form?.classList.add("hidden");
          const specTitleInp = document.getElementById("input-spec-title");
          const specDescInp = document.getElementById("input-spec-desc");
          if (specTitleInp) specTitleInp.value = "";
          if (specDescInp) specDescInp.value = "";
          appState.activeSpecSlug = data.slug;
          await loadSpecsList();
          await loadSpecDetail(data.slug);
          showToast(`Spec '.specs/${data.slug}/' created!`, "success");
        } else {
          showToast(`Spec error: ${data.error}`, "error");
        }
      } catch (err) {
        showToast(`Failed to generate spec: ${err.message}`, "error");
      } finally {
        btnGen.disabled = false;
      }
    };
  }

  if (selectSlug) {
    selectSlug.onchange = () => {
      if (selectSlug.value) loadSpecDetail(selectSlug.value);
    };
  }

  ["requirements", "design", "tasks"].forEach(stage => {
    const tabBtn = document.getElementById(`btn-spec-tab-${stage}`);
    if (tabBtn) {
      tabBtn.onclick = () => switchSpecStage(stage);
    }
  });

  if (btnSaveStage) {
    btnSaveStage.onclick = async () => {
      const slug = appState.activeSpecSlug;
      const stage = appState.activeSpecStage;
      const content = document.getElementById("spec-stage-editor")?.value || "";
      if (!slug) {
        showToast("Select or create a spec first.", "warning");
        return;
      }
      try {
        const data = await apiJson("/api/specs/save", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ slug, stage, content })
        });
        if (data.success) {
          showToast(`Saved ${stage}.md`, "success");
          await loadSpecDetail(slug);
        } else {
          showToast(data.error || `Failed to save ${stage}.md`, "error");
        }
      } catch (err) {
        showToast(`Save failed: ${err.message}`, "error");
      }
    };
  }

  if (btnRepoMap) {
    btnRepoMap.onclick = viewRepoMap;
  }

  const btnAutopilot = document.getElementById("btn-spec-autopilot");
  if (btnAutopilot) {
    btnAutopilot.onclick = async () => {
      const slug = appState.activeSpecSlug;
      if (!slug) {
        showToast("Select or create a spec first.", "warning");
        return;
      }
      try {
        const data = await apiJson("/api/specs/autopilot", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ slug, max_tasks: 5 })
        });
        if (data.success) {
          showToast(data.message || "Spec Autopilot started", "info");
          if (data.queued_tasks > 0) updateRunningUI(true);
        } else {
          showToast(data.error || "Spec Autopilot failed to start", "error");
        }
      } catch (err) {
        showToast(`Autopilot error: ${err.message}`, "error");
      }
    };
  }
}

async function viewRepoMap() {
  try {
    const data = await apiJson("/api/repomap");
    const editor = document.getElementById("spec-stage-editor");
    const checklist = document.getElementById("spec-tasks-checklist");
    if (checklist) checklist.classList.add("hidden");
    if (editor) {
      editor.value = `# AST Workspace Repo Map (${data.files_indexed || 0} files indexed)\n\n${data.map || "(empty)"}`;
    }
    showToast(`AST Repo Map indexed ${data.files_indexed || 0} files`, "success");
  } catch (err) {
    showToast(`Repo map failed: ${err.message}`, "error");
  }
}

async function loadSpecsList() {
  const select = document.getElementById("select-spec-slug");
  if (!select) return;
  try {
    const data = await apiJson("/api/specs");
    const specs = data.specs || [];
    select.innerHTML = "";
    if (specs.length === 0) {
      select.innerHTML = `<option value="">-- No specs yet (click + New) --</option>`;
      appState.activeSpecSlug = "";
      return;
    }
    specs.forEach(s => {
      const opt = document.createElement("option");
      opt.value = s.slug;
      opt.textContent = `${s.slug} (${s.tasks_done}/${s.tasks_total} tasks)`;
      select.appendChild(opt);
    });
    const targetSlug = appState.activeSpecSlug && specs.some(s => s.slug === appState.activeSpecSlug)
      ? appState.activeSpecSlug
      : specs[0].slug;
    select.value = targetSlug;
    appState.activeSpecSlug = targetSlug;
    await loadSpecDetail(targetSlug);
  } catch (err) {}
}

async function loadSpecDetail(slug) {
  if (!slug) return;
  try {
    const data = await apiJson(`/api/specs/detail?slug=${encodeURIComponent(slug)}`);
    if (data.success) {
      appState.activeSpecSlug = data.slug;
      appState.activeSpecData = data;
      switchSpecStage(appState.activeSpecStage || "requirements");
    }
  } catch (err) {}
}

function switchSpecStage(stage) {
  appState.activeSpecStage = stage;
  ["requirements", "design", "tasks"].forEach(st => {
    const btn = document.getElementById(`btn-spec-tab-${st}`);
    if (!btn) return;
    btn.className = st === stage ? "spec-stage-btn active" : "spec-stage-btn";
  });

  const editor = document.getElementById("spec-stage-editor");
  const checklist = document.getElementById("spec-tasks-checklist");
  const data = appState.activeSpecData;

  if (editor && data) {
    editor.value = data[stage] || "";
  }

  if (checklist) {
    if (stage === "tasks" && data && Array.isArray(data.parsed_tasks) && data.parsed_tasks.length > 0) {
      checklist.classList.remove("hidden");
      checklist.innerHTML = "";
      data.parsed_tasks.forEach(t => {
        const row = document.createElement("div");
        row.className = "flex items-center justify-between gap-1.5 p-1.5 rounded matte-inset-well border border-white/[0.08] text-[11px]";
        row.innerHTML = `
          <label class="flex items-center gap-1.5 min-w-0 flex-1 cursor-pointer">
            <input type="checkbox" ${t.completed ? "checked" : ""} class="spec-task-cb rounded matte-input accent-emerald-500">
            <span class="${t.completed ? "line-through text-zinc-500" : "text-zinc-200"} truncate font-sans">${escapeHtml(t.text)}</span>
          </label>
          <button class="btn-run-spec-task px-1.5 py-0.5 bg-emerald-600/20 hover:bg-emerald-600/40 text-emerald-300 border border-emerald-500/30 rounded text-[9px] font-mono flex-shrink-0">Run</button>
        `;
        row.querySelector(".spec-task-cb").onchange = async (e) => {
          try {
            const togData = await apiJson("/api/specs/toggle-task", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ slug: data.slug, line_index: t.line_index, completed: e.target.checked })
            });
            if (!togData.success) showToast(togData.error || "Failed to update task", "error");
            loadSpecDetail(data.slug);
          } catch (err) {
            showToast(`Task update failed: ${err.message}`, "error");
          }
        };
        row.querySelector(".btn-run-spec-task").onclick = async () => {
          try {
            const rData = await apiJson("/api/specs/run-task", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ slug: data.slug, line_index: t.line_index })
            });
            if (rData.success) {
              appendUserMessage(`[Spec Task] ${t.text}`);
              startAssistantTurn();
              updateRunningUI(true);
              showToast("Spec task dispatched to Agent!", "info");
            } else {
              showToast(rData.error || "Failed to run task", "error");
            }
          } catch (err) {
            showToast(`Failed to run spec task: ${err.message}`, "error");
          }
        };
        checklist.appendChild(row);
      });
    } else {
      checklist.classList.add("hidden");
    }
  }
}

// =========================================================================
// FEATURE 6: AGENT HOOKS (.gemini/hooks.json) & MCP CLIENT (.gemini/mcp_config.json)
// =========================================================================
appState.hooksList = [];

function initHooksAndMcpPanel() {
  const tabHooks = document.getElementById("btn-ext-tab-hooks");
  const tabMcp = document.getElementById("btn-ext-tab-mcp");
  const hooksView = document.getElementById("ext-hooks-view");
  const mcpView = document.getElementById("ext-mcp-view");

  if (tabHooks && tabMcp) {
    tabHooks.onclick = () => {
      hooksView?.classList.remove("hidden");
      mcpView?.classList.add("hidden");
      tabHooks.className = "spec-stage-btn active";
      tabMcp.className = "spec-stage-btn";
      loadHooksList();
    };
    tabMcp.onclick = () => {
      mcpView?.classList.remove("hidden");
      hooksView?.classList.add("hidden");
      tabMcp.className = "spec-stage-btn active";
      tabHooks.className = "spec-stage-btn";
      loadMcpStatus();
    };
  }

  const btnAddHook = document.getElementById("btn-add-hook");
  if (btnAddHook) {
    btnAddHook.onclick = async () => {
      const name = document.getElementById("input-hook-name")?.value.trim() || "Workspace Hook";
      const event = document.getElementById("select-hook-event")?.value || "on_file_save";
      const pattern = document.getElementById("input-hook-pattern")?.value.trim() || "*";
      const command = document.getElementById("input-hook-cmd")?.value.trim();
      if (!command) {
        showToast("Enter a shell command for the hook.", "warning");
        return;
      }
      appState.hooksList.push({ name, event, pattern, command, enabled: true });
      await saveHooksList(appState.hooksList);
      document.getElementById("input-hook-name").value = "";
      document.getElementById("input-hook-cmd").value = "";
    };
  }

  const btnTestHooks = document.getElementById("btn-test-hooks");
  if (btnTestHooks) {
    btnTestHooks.onclick = async () => {
      try {
        const data = await apiJson("/api/hooks/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ event: "on_file_save", file: appState.currentFile || "main.py" })
        });
        if (data && data.success === false) {
          showToast(data.error || "Hook test failed.", "error");
        } else {
          showToast(`Executed ${(data?.results || []).length} matching hook(s).`, "info");
        }
      } catch (err) {
        showToast(`Hook test error: ${err.message}`, "error");
      }
    };
  }

  const btnSaveMcp = document.getElementById("btn-save-mcp");
  if (btnSaveMcp) {
    btnSaveMcp.onclick = async () => {
      const raw = document.getElementById("mcp-config-textarea")?.value || "{}";
      try {
        const parsed = JSON.parse(raw);
        btnSaveMcp.disabled = true;
        const data = await apiJson("/api/mcp", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ config: parsed })
        });
        if (data.success) {
          showToast(`MCP connected (${data.total_tools || 0} tools ready)`, "success");
          renderMcpStatus(data);
        } else {
          showToast(`MCP config error: ${data.error}`, "error");
        }
      } catch (err) {
        showToast(`Invalid JSON: ${err.message}`, "error");
      } finally {
        btnSaveMcp.disabled = false;
      }
    };
  }

  const btnReloadMcp = document.getElementById("btn-reload-mcp");
  if (btnReloadMcp) {
    btnReloadMcp.onclick = async () => {
      try {
        const data = await apiJson("/api/mcp/reload", { method: "POST" });
        if (data.success !== false) {
          renderMcpStatus(data);
          showToast(`MCP reloaded (${data.total_tools || 0} tools)`, "info");
        } else {
          showToast(`MCP reload failed: ${data.error || "Unknown error"}`, "error");
        }
      } catch (err) {
        showToast(`MCP reload error: ${err.message}`, "error");
      }
    };
  }
}

async function loadHooksList() {
  const container = document.getElementById("hooks-list-container");
  if (!container) return;
  try {
    const data = await apiJson("/api/hooks");
    appState.hooksList = data.hooks || [];
    if (appState.hooksList.length === 0) {
      container.innerHTML = `<div class="text-zinc-500 text-[11px] italic p-2">No hooks configured yet.</div>`;
      return;
    }
    container.innerHTML = "";
    appState.hooksList.forEach((h, idx) => {
      const card = document.createElement("div");
      card.className = "p-2 rounded matte-inset-well border border-white/[0.08] space-y-1";
      card.innerHTML = `
        <div class="flex items-center justify-between gap-1">
          <label class="flex items-center gap-1.5 cursor-pointer min-w-0">
            <input type="checkbox" ${h.enabled ? "checked" : ""} class="hook-toggle accent-cyan-500">
            <span class="font-medium text-zinc-200 truncate text-[11px]">${escapeHtml(h.name)}</span>
          </label>
          <button class="hook-del text-zinc-500 hover:text-red-400 text-[10px] font-mono">Del</button>
        </div>
        <div class="text-[10px] text-cyan-400 font-mono">${escapeHtml(h.event)} (${escapeHtml(h.pattern)})</div>
        <div class="text-[10px] text-zinc-400 font-mono truncate">${escapeHtml(h.command)}</div>
      `;
      card.querySelector(".hook-toggle").onchange = (e) => {
        appState.hooksList[idx].enabled = e.target.checked;
        saveHooksList(appState.hooksList);
      };
      card.querySelector(".hook-del").onclick = () => {
        appState.hooksList.splice(idx, 1);
        saveHooksList(appState.hooksList);
      };
      container.appendChild(card);
    });
  } catch (err) {}
}

async function saveHooksList(hooks) {
  try {
    const data = await apiJson("/api/hooks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ hooks })
    });
    if (data.success) {
      showToast("Saved .gemini/hooks.json", "success");
      loadHooksList();
    } else {
      showToast(data.error || "Failed to save hooks", "error");
    }
  } catch (err) {
    showToast(`Hook save error: ${err.message}`, "error");
  }
}

async function loadMcpStatus() {
  try {
    const data = await apiJson("/api/mcp");
    renderMcpStatus(data);
    const ta = document.getElementById("mcp-config-textarea");
    if (ta) {
      const cfg = data.config && Object.keys(data.config.mcpServers || {}).length > 0
        ? data.config
        : { mcpServers: { filesystem: { command: "npx", args: ["-y", "@modelcontextprotocol/server-filesystem", "."], enabled: false } } };
      ta.value = JSON.stringify(cfg, null, 2);
    }
  } catch (err) {}
}

function renderMcpStatus(data) {
  const list = document.getElementById("mcp-servers-list");
  if (!list) return;
  const servers = data.servers || [];
  if (servers.length === 0) {
    list.innerHTML = `<div class="text-zinc-500 italic text-[10px]">No MCP servers configured. Edit JSON below and click Connect.</div>`;
    return;
  }
  list.innerHTML = "";
  servers.forEach(s => {
    const el = document.createElement("div");
    el.className = "p-1.5 rounded matte-inset-well border border-white/[0.08] flex items-center justify-between gap-2";
    const color = s.status === "connected" ? "text-emerald-400" : (s.status === "error" ? "text-red-400" : "text-zinc-500");
    el.innerHTML = `
      <div class="min-w-0">
        <div class="font-mono text-zinc-200 truncate">${escapeHtml(s.name)}</div>
        <div class="text-[9px] text-zinc-500 truncate">${(s.tools || []).length} tools ${s.error ? "• " + escapeHtml(s.error) : ""}</div>
      </div>
      <span class="text-[9px] font-mono ${color}">${escapeHtml(s.status)}</span>
    `;
    list.appendChild(el);
  });
}

function toggleSidePanel(panelName, forceOpen = false) {
  if (panelName === "settings") {
    openSettingsModal("general");
    return;
  }
  if (panelName === "sessions") {
    panelName = "projects";
  }

  const panel = document.getElementById("side-panel");
  const proj = document.getElementById("panel-projects");
  const exp = document.getElementById("panel-explorer");
  const search = document.getElementById("panel-search");
  const git = document.getElementById("panel-git");
  const rules = document.getElementById("panel-rules");
  const specs = document.getElementById("panel-specs");
  const skills = document.getElementById("panel-skills");
  const mcp = document.getElementById("panel-mcp");

  // Ergonomics: Clicking the currently active panel icon toggles (collapses) the sidebar unless forceOpen is requested
  if (!forceOpen && appState.activeSidePanel === panelName && panel && !panel.classList.contains("hidden")) {
    panel.classList.add("hidden");
    document.querySelectorAll(".act-btn").forEach(b => b.classList.remove("active", "text-white"));
    syncResizerVisibility();
    syncLayoutPresetButtons();
    layoutInspectorViews();
    return;
  }

  document.querySelectorAll(".act-btn").forEach(b => b.classList.remove("active", "text-white"));

  if (panel) panel.classList.remove("hidden");
  syncResizerVisibility();
  syncLayoutPresetButtons();
  appState.activeSidePanel = panelName;

  // Hide all panels first
  [proj, exp, search, git, rules, specs, skills, mcp].forEach(p => {
    if (p) p.classList.add("hidden");
  });

  if (panelName === "projects") {
    if (proj) proj.classList.remove("hidden");
    document.getElementById("act-btn-projects")?.classList.add("active");
    loadProjects();
  } else if (panelName === "explorer") {
    if (exp) exp.classList.remove("hidden");
    document.getElementById("act-btn-explorer")?.classList.add("active");
    fetchFileTree();
  } else if (panelName === "search") {
    if (search) search.classList.remove("hidden");
    document.getElementById("act-btn-search")?.classList.add("active");
    const searchInp = document.getElementById("search-query-input");
    if (searchInp) setTimeout(() => searchInp.focus(), 50);
  } else if (panelName === "git") {
    if (git) git.classList.remove("hidden");
    document.getElementById("act-btn-git")?.classList.add("active");
    fetchGitStatus();
  } else if (panelName === "rules") {
    if (rules) rules.classList.remove("hidden");
    document.getElementById("act-btn-rules")?.classList.add("active");
    fetchRules();
  } else if (panelName === "specs") {
    if (specs) specs.classList.remove("hidden");
    document.getElementById("act-btn-specs")?.classList.add("active");
    loadSpecsList();
  } else if (panelName === "skills") {
    if (skills) skills.classList.remove("hidden");
    document.getElementById("act-btn-skills")?.classList.add("active");
    loadSkillsList();
  } else if (panelName === "mcp") {
    if (mcp) mcp.classList.remove("hidden");
    document.getElementById("act-btn-mcp")?.classList.add("active");
    loadHooksList();
  }
  layoutInspectorViews();
}

let currentModalSkill = null;

const SECTOR_STYLE_MAP = {
  "development": { badge: "bg-blue-500/10 text-blue-400 border-blue-500/20", icon: "code" },
  "design": { badge: "bg-pink-500/10 text-pink-400 border-pink-500/20", icon: "palette" },
  "trade": { badge: "bg-emerald-500/10 text-emerald-400 border-emerald-500/20", icon: "trending-up" },
  "marketing": { badge: "bg-amber-500/10 text-amber-400 border-amber-500/20", icon: "rocket" },
  "healthcare": { badge: "bg-rose-500/10 text-rose-400 border-rose-500/20", icon: "heart-pulse" },
  "fintech": { badge: "bg-cyan-500/10 text-cyan-400 border-cyan-500/20", icon: "credit-card" },
  "ecommerce": { badge: "bg-orange-500/10 text-orange-400 border-orange-500/20", icon: "shopping-bag" },
  "logistics": { badge: "bg-sky-500/10 text-sky-400 border-sky-500/20", icon: "truck" },
  "legal": { badge: "bg-purple-500/10 text-purple-400 border-purple-500/20", icon: "scale" },
  "edtech": { badge: "bg-lime-500/10 text-lime-400 border-lime-500/20", icon: "graduation-cap" },
  "realestate": { badge: "bg-teal-500/10 text-teal-400 border-teal-500/20", icon: "building-2" },
  "cybersecurity": { badge: "bg-red-500/10 text-red-400 border-red-500/20", icon: "shield-alert" },
  "gaming": { badge: "bg-violet-500/10 text-violet-400 border-violet-500/20", icon: "gamepad-2" },
  "iot": { badge: "bg-yellow-500/10 text-yellow-400 border-yellow-500/20", icon: "cpu" }
};

function getSectorStyle(sectorKey) {
  const norm = (sectorKey || "").toLowerCase();
  for (const [k, v] of Object.entries(SECTOR_STYLE_MAP)) {
    if (norm.includes(k)) return v;
  }
  return { badge: "bg-zinc-800 text-zinc-300 border-zinc-700", icon: "sparkles" };
}

async function fetchSkillsAndSectors() {
  if (appState.allSkills && appState.allSkills.length > 0) {
    return { skills: appState.allSkills, sectors: appState.allSectors || [] };
  }
  try {
    const [skillsData, sectorsData] = await Promise.all([
      apiJson("/api/skills"),
      apiJson("/api/skills/sectors")
    ]);
    appState.allSkills = skillsData.skills || [];
    appState.allSectors = sectorsData.sectors || [];
    return { skills: appState.allSkills, sectors: appState.allSectors };
  } catch (err) {
    console.error("Failed to load skills:", err);
    return { skills: [], sectors: [] };
  }
}

async function loadSkillsList() {
  const container = document.getElementById("skills-list-container");
  const badge = document.getElementById("skills-count-badge");
  if (!container) return;

  const { skills } = await fetchSkillsAndSectors();
  if (badge) badge.textContent = `${skills.length} Skills`;

  if (skills.length === 0) {
    container.innerHTML = `<div class="text-zinc-500 text-[11px] italic p-2">No skills available.</div>`;
    return;
  }

  container.innerHTML = skills.map(s => {
    const style = getSectorStyle(s.sector || s.category);
    return `
      <div class="skill-card ide-card-item p-2.5 cursor-pointer group" data-cmd="${escapeHtml(s.command)}">
        <div class="flex items-center justify-between mb-1">
          <span class="font-mono font-medium text-[11px] flex items-center gap-1.5 group-hover:text-sky-400 transition">
            <i data-lucide="${escapeHtml(s.icon || 'sparkles')}" class="w-3.5 h-3.5 text-sky-400"></i>
            ${escapeHtml(s.command)}
          </span>
          <span class="text-[9px] px-1.5 py-0.2 rounded font-mono border ${style.badge}">${escapeHtml(s.category || s.sector || 'Skill')}</span>
        </div>
        <div class="text-[11px] font-sans font-medium">${escapeHtml(s.name)}</div>
        <div class="text-[10px] text-zinc-400 font-sans leading-relaxed mt-0.5 line-clamp-2">${escapeHtml(s.description)}</div>
      </div>
    `;
  }).join("");

  container.querySelectorAll(".skill-card").forEach(card => {
    card.onclick = () => {
      const cmd = card.getAttribute("data-cmd");
      executeOrInsertSkill(cmd);
    };
  });

  safeCreateIcons({ root: container });
}

function executeOrInsertSkill(command) {
  const modal = document.getElementById("modal-skills-library");
  if (modal) modal.classList.add("hidden");
  const detailModal = document.getElementById("modal-skill-detail");
  if (detailModal) detailModal.classList.add("hidden");

  const chatInput = document.getElementById("chat-input");
  if (chatInput) {
    const formattedCmd = command.startsWith("/") ? command : `/${command}`;
    chatInput.value = `${formattedCmd} `;
    chatInput.dispatchEvent(new Event("input", { bubbles: true }));
    chatInput.focus();
    showToast(`Skill ${formattedCmd} aktif. Masukkan prompt instruksi.`, "info");
  }
}

function openSkillDetailModal(skill) {
  currentModalSkill = skill;
  const modal = document.getElementById("modal-skill-detail");
  if (!modal) return;

  const style = getSectorStyle(skill.sector || skill.category);
  const titleEl = document.getElementById("modal-sop-title");
  const cmdEl = document.getElementById("modal-sop-cmd");
  const sectorEl = document.getElementById("modal-sop-sector");
  const catEl = document.getElementById("modal-sop-cat");
  const descEl = document.getElementById("modal-sop-desc");
  const promptEl = document.getElementById("modal-sop-prompt");
  const iconEl = document.getElementById("modal-sop-icon");

  if (titleEl) titleEl.textContent = skill.name;
  if (cmdEl) cmdEl.textContent = skill.command;
  if (sectorEl) {
    sectorEl.textContent = skill.sector || "General Sector";
    sectorEl.className = `text-[11px] px-2 py-0.5 rounded font-medium border ${style.badge}`;
  }
  if (catEl) catEl.textContent = skill.category || "Workflow";
  if (descEl) descEl.textContent = skill.description;
  const resolvedPrompt = skill.prompt_template || skill.prompt || "No custom prompt template defined.";
  if (promptEl) promptEl.textContent = resolvedPrompt;
  if (iconEl) iconEl.setAttribute("data-lucide", skill.icon || "sparkles");

  modal.classList.remove("hidden");
  safeCreateIcons({ root: modal });
}

function renderModalSkillsGrid(skillsToRender, maxVisible = 60) {
  const grid = document.getElementById("modal-skill-cards-grid");
  const empty = document.getElementById("modal-skill-empty");
  const visibleCount = document.getElementById("modal-skill-visible-count");

  if (visibleCount) visibleCount.textContent = skillsToRender.length;

  if (!grid) return;

  if (skillsToRender.length === 0) {
    grid.innerHTML = "";
    if (empty) empty.classList.remove("hidden");
    return;
  }

  if (empty) empty.classList.add("hidden");

  const sliceList = skillsToRender.slice(0, maxVisible);
  grid.innerHTML = sliceList.map(s => {
    const style = getSectorStyle(s.sector || s.category);
    return `
      <div class="modal-skill-card ide-card-item p-3.5 flex flex-col justify-between group shadow-sm" data-cmd="${escapeHtml(s.command)}">
        <div class="space-y-1.5">
          <div class="flex items-center justify-between">
            <span class="text-[9px] px-2 py-0.5 rounded-full font-mono border font-medium ${style.badge}">
              ${escapeHtml(s.sector || s.category || 'Skill')}
            </span>
            <span class="text-[10px] font-mono text-zinc-400">${escapeHtml(s.category || 'Actionable')}</span>
          </div>

          <div class="flex items-center gap-2 pt-0.5">
            <div class="w-6 h-6 rounded-md matte-inset-well border border-white/[0.08] flex items-center justify-center text-sky-400 shrink-0">
              <i data-lucide="${escapeHtml(s.icon || 'sparkles')}" class="w-3.5 h-3.5"></i>
            </div>
            <h4 class="text-xs font-semibold truncate">${escapeHtml(s.name)}</h4>
          </div>

          <p class="text-[11px] text-zinc-400 leading-relaxed line-clamp-2">${escapeHtml(s.description)}</p>
        </div>

        <div class="mt-3 pt-2.5 border-t border-white/[0.08] flex items-center justify-between">
          <code class="text-[10px] font-mono text-sky-400 font-semibold bg-white/[0.05] px-1.5 py-0.5 rounded border border-white/[0.08]">${escapeHtml(s.command)}</code>
          <div class="flex items-center gap-1.5">
            <button type="button" class="btn-card-sop matte-btn-ghost px-2 py-1 text-[10px]" data-id="${escapeHtml(s.id)}">
              Lihat SOP
            </button>
            <button type="button" class="btn-card-run matte-btn-primary px-2.5 py-1 text-[10px] flex items-center gap-1" data-cmd="${escapeHtml(s.command)}">
              <span>Gunakan</span>
              <i data-lucide="arrow-right" class="w-3 h-3"></i>
            </button>
          </div>
        </div>
      </div>
    `;
  }).join("");

  grid.querySelectorAll(".btn-card-run").forEach(btn => {
    btn.onclick = (e) => {
      e.stopPropagation();
      const cmd = btn.getAttribute("data-cmd");
      executeOrInsertSkill(cmd);
    };
  });

  grid.querySelectorAll(".btn-card-sop").forEach(btn => {
    btn.onclick = (e) => {
      e.stopPropagation();
      const id = btn.getAttribute("data-id");
      const targetSkill = (appState.allSkills || []).find(s => s.id === id);
      if (targetSkill) openSkillDetailModal(targetSkill);
    };
  });

  grid.querySelectorAll(".modal-skill-card").forEach(card => {
    card.onclick = () => {
      const cmd = card.getAttribute("data-cmd");
      const targetSkill = (appState.allSkills || []).find(s => s.command === cmd);
      if (targetSkill) openSkillDetailModal(targetSkill);
    };
  });

  if (skillsToRender.length > maxVisible) {
    const moreWrap = document.createElement("div");
    moreWrap.className = "col-span-full flex justify-center py-2";
    const moreBtn = document.createElement("button");
    moreBtn.type = "button";
    moreBtn.className = "matte-btn-secondary px-4 py-1.5 text-xs font-mono";
    moreBtn.textContent = `Show More (${skillsToRender.length - maxVisible} remaining)`;
    moreBtn.onclick = () => renderModalSkillsGrid(skillsToRender, maxVisible + 60);
    moreWrap.appendChild(moreBtn);
    grid.appendChild(moreWrap);
  }

  safeCreateIcons({ root: grid });
}

function filterAndRenderModalSkills() {
  const query = (appState.skillQuery || "").toLowerCase().trim();
  const sector = appState.selectedSector || "all";

  let filtered = appState.allSkills || [];

  if (sector !== "all") {
    filtered = filtered.filter(s => (s.sector || "").toLowerCase() === sector.toLowerCase());
  }

  if (query) {
    filtered = filtered.filter(s => {
      const name = (s.name || "").toLowerCase();
      const cmd = (s.command || "").toLowerCase();
      const desc = (s.description || "").toLowerCase();
      const cat = (s.category || "").toLowerCase();
      const sec = (s.sector || "").toLowerCase();
      return name.includes(query) || cmd.includes(query) || desc.includes(query) || cat.includes(query) || sec.includes(query);
    });
  }

  renderModalSkillsGrid(filtered);
}

async function openSkillsLibraryModal() {
  const modal = document.getElementById("modal-skills-library");
  if (!modal) return;

  const { skills, sectors } = await fetchSkillsAndSectors();
  const totalBadge = document.getElementById("modal-skill-total-badge");
  if (totalBadge) totalBadge.textContent = `${skills.length} Actionable Skills`;

  const sectorTabs = document.getElementById("modal-skill-sector-tabs");
  if (sectorTabs) {
    const allTab = `
      <button type="button" class="sector-tab-pill ${appState.selectedSector === 'all' ? 'active' : ''}" data-sector="all">
        Semua Sektor (${skills.length})
      </button>
    `;
    const otherTabs = (sectors || []).map(sec => `
      <button type="button" class="sector-tab-pill ${appState.selectedSector === sec.name ? 'active' : ''}" data-sector="${escapeHtml(sec.name)}">
        ${escapeHtml(sec.name)} (${sec.count})
      </button>
    `).join("");

    sectorTabs.innerHTML = allTab + otherTabs;

    sectorTabs.querySelectorAll(".sector-tab-pill").forEach(tab => {
      tab.onclick = () => {
        appState.selectedSector = tab.getAttribute("data-sector") || "all";
        sectorTabs.querySelectorAll(".sector-tab-pill").forEach(t => {
          t.classList.toggle("active", t === tab);
        });
        filterAndRenderModalSkills();
      };
    });
  }

  filterAndRenderModalSkills();

  modal.classList.remove("hidden");
  const searchInp = document.getElementById("modal-skill-search");
  if (searchInp) setTimeout(() => searchInp.focus(), 80);
  safeCreateIcons({ root: modal });
}

function initSkillsLibrary() {
  appState.selectedSector = "all";
  appState.skillQuery = "";

  const modal = document.getElementById("modal-skills-library");
  const btnClose = document.getElementById("btn-close-skills-library");
  if (btnClose && modal) {
    btnClose.onclick = () => modal.classList.add("hidden");
    modal.onclick = (e) => {
      if (e.target === modal) modal.classList.add("hidden");
    };
  }

  const searchInp = document.getElementById("modal-skill-search");
  const clearBtn = document.getElementById("btn-clear-skill-search");
  let skillSearchTimer = null;
  if (searchInp) {
    searchInp.oninput = () => {
      appState.skillQuery = searchInp.value;
      if (clearBtn) {
        if (appState.skillQuery) clearBtn.classList.remove("hidden");
        else clearBtn.classList.add("hidden");
      }
      clearTimeout(skillSearchTimer);
      skillSearchTimer = setTimeout(() => filterAndRenderModalSkills(), 140);
    };
  }
  if (clearBtn && searchInp) {
    clearBtn.onclick = () => {
      searchInp.value = "";
      appState.skillQuery = "";
      clearBtn.classList.add("hidden");
      filterAndRenderModalSkills();
      searchInp.focus();
    };
  }

  const detailModal = document.getElementById("modal-skill-detail");
  const btnCloseDetail = document.getElementById("btn-close-skill-detail");
  if (btnCloseDetail && detailModal) {
    btnCloseDetail.onclick = () => detailModal.classList.add("hidden");
    detailModal.onclick = (e) => {
      if (e.target === detailModal) detailModal.classList.add("hidden");
    };
  }

  const btnCopySop = document.getElementById("btn-copy-sop-prompt");
  if (btnCopySop) {
    btnCopySop.onclick = async () => {
      const sopText = currentModalSkill && (currentModalSkill.prompt_template || currentModalSkill.prompt);
      if (sopText) {
        await copyTextSafe(sopText, "Prompt SOP berhasil disalin ke clipboard!");
      }
    };
  }

  const btnUseSop = document.getElementById("btn-use-sop-skill");
  if (btnUseSop) {
    btnUseSop.onclick = () => {
      if (currentModalSkill && currentModalSkill.command) {
        executeOrInsertSkill(currentModalSkill.command);
      }
    };
  }
}

function switchTab(tabName) {
  appState.activeTab = tabName;
  try {
    localStorage.setItem("gemcode_active_inspector_tab", tabName);
  } catch (e) {}
  const artContent = document.getElementById("inspector-artifacts");
  const edContent = document.getElementById("inspector-editor");
  const termContent = document.getElementById("inspector-terminal");
  const prevContent = document.getElementById("inspector-preview");
  const probContent = document.getElementById("inspector-problems");

  const tabArt = document.getElementById("tab-btn-artifacts");
  const tabEd = document.getElementById("tab-btn-editor");
  const tabTerm = document.getElementById("tab-btn-terminal");
  const tabPrev = document.getElementById("tab-btn-preview");
  const tabProb = document.getElementById("tab-btn-problems");

  [tabArt, tabEd, tabTerm, tabPrev, tabProb].forEach(t => {
    if (t) {
      t.className = "inspector-tab";
      t.setAttribute("aria-selected", "false");
    }
  });

  if (artContent) artContent.classList.add("hidden");
  if (edContent) edContent.classList.add("hidden");
  if (termContent) termContent.classList.add("hidden");
  if (prevContent) prevContent.classList.add("hidden");
  if (probContent) probContent.classList.add("hidden");

  const inspectorPane = document.getElementById("inspector-pane");
  if (inspectorPane && inspectorPane.classList.contains("hidden")) {
    inspectorPane.classList.remove("hidden");
    syncResizerVisibility();
  }
  syncLayoutPresetButtons();
  if (tabName === "artifacts") {
    if (artContent) artContent.classList.remove("hidden");
    if (tabArt) {
      tabArt.className = "inspector-tab active";
      tabArt.setAttribute("aria-selected", "true");
    }
    ensureMonacoLoaded().then(() => {
      if (appState.monacoDiffEditorInstance) {
        setTimeout(() => appState.monacoDiffEditorInstance.layout(), 50);
      }
    });
  } else if (tabName === "editor") {
    if (edContent) edContent.classList.remove("hidden");
    if (tabEd) {
      tabEd.className = "inspector-tab active";
      tabEd.setAttribute("aria-selected", "true");
    }
    ensureMonacoLoaded().then(() => {
      if (appState.monacoEditorInstance) {
        setTimeout(() => appState.monacoEditorInstance.layout(), 50);
      }
    });
  } else if (tabName === "terminal") {
    if (termContent) termContent.classList.remove("hidden");
    if (tabTerm) {
      tabTerm.className = "inspector-tab active";
      tabTerm.setAttribute("aria-selected", "true");
    }
    if (appState.terminals.length === 0) {
      initXtermTerminal().then(() => setTimeout(() => fitVisibleTerminal(), 50));
    } else {
      setTimeout(() => fitVisibleTerminal(), 50);
    }
  } else if (tabName === "preview") {
    if (prevContent) prevContent.classList.remove("hidden");
    if (tabPrev) {
      tabPrev.className = "inspector-tab active";
      tabPrev.setAttribute("aria-selected", "true");
    }
    const iframe = document.getElementById("preview-iframe");
    if (iframe && (!iframe.src || iframe.src === "about:blank")) {
      setPreviewUrl(appState.previewUrl);
    }
  } else if (tabName === "problems") {
    if (probContent) probContent.classList.remove("hidden");
    if (tabProb) {
      tabProb.className = "inspector-tab active";
      tabProb.setAttribute("aria-selected", "true");
    }
    renderDiagnosticsList();
  }
}

// =========================================================================
// FEATURE 7: Live Model Quota Monitor & Auto-Reload
// =========================================================================
function openQuotaModal() {
  openSettingsModal("models", true);
}

function initQuotaMonitor() {
  const btnQuota = document.getElementById("btn-quota-status");
  const quickQuota = document.getElementById("status-quota-quick");
  const btnRefresh = document.getElementById("btn-refresh-quota");
  const toggleAuto = document.getElementById("toggle-auto-quota-reload");
  const toggleAutoBypass = document.getElementById("toggle-auto-bypass-429");

  if (btnQuota) btnQuota.onclick = openQuotaModal;
  if (quickQuota) quickQuota.onclick = openQuotaModal;

  if (btnRefresh) {
    btnRefresh.onclick = () => {
      checkQuotaStatus(true);
    };
  }

  if (toggleAuto) {
    toggleAuto.onchange = (e) => {
      appState.quotaAutoReloadEnabled = e.target.checked;
      const countdownEl = document.getElementById("quota-countdown");
      if (countdownEl) {
        countdownEl.textContent = appState.quotaAutoReloadEnabled ? `${appState.quotaCountdown}s` : "Paused";
      }
    };
  }

  if (toggleAutoBypass) {
    toggleAutoBypass.onchange = async (e) => {
      const enabled = e.target.checked;
      try {
        const data = await apiJson("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ settings: { auto_bypass_429: enabled } })
        });
        if (data.success) {
          appState.config = { ...appState.config, ...(data.config || {}), auto_bypass_429: enabled };
          const setAb = document.getElementById("setting-auto-bypass-429");
          if (setAb) setAb.checked = enabled;
          showToast(enabled ? "Auto-Failover 429 diaktifkan" : "Auto-Failover 429 dinonaktifkan", "info");
        } else {
          toggleAutoBypass.checked = !enabled;
          showToast(data.error || "Gagal memperbarui Auto-Failover 429", "error");
        }
      } catch (err) {
        toggleAutoBypass.checked = !enabled;
        console.error("Failed to update auto-failover setting:", err);
        showToast(`Gagal memperbarui setting: ${err.message}`, "error");
      }
    };
  }

  // Key Pool Accordion & Save Handler
  const btnToggleKeyPool = document.getElementById("btn-toggle-key-pool");
  const panelKeyPool = document.getElementById("panel-key-pool");
  const iconChevron = document.getElementById("icon-chevron-key-pool");
  if (btnToggleKeyPool && panelKeyPool) {
    btnToggleKeyPool.onclick = () => {
      const isHidden = panelKeyPool.classList.contains("hidden");
      panelKeyPool.classList.toggle("hidden");
      if (iconChevron) {
        iconChevron.style.transform = isHidden ? "rotate(180deg)" : "rotate(0deg)";
      }
    };
  }

  const btnSaveKeyPool = document.getElementById("btn-save-key-pool");
  const inputMultiKeys = document.getElementById("input-multi-api-keys");
  const statusKeyPool = document.getElementById("key-pool-status-msg");
  if (btnSaveKeyPool && inputMultiKeys) {
    btnSaveKeyPool.onclick = async () => {
      const rawVal = inputMultiKeys.value.trim();
      if (!rawVal) return;
      try {
        const d = await apiJson("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            settings: { gemini_api_key: rawVal }
          })
        });
        if (d.success) {
          const masked = d.config?.gemini_api_key || rawVal;
          const setApiEl = document.getElementById("setting-apikey");
          if (setApiEl) setApiEl.value = masked;
          const keyCountBadge = document.getElementById("setting-key-count-badge");
          if (keyCountBadge && d.config?.key_count) {
            keyCountBadge.textContent = d.config.key_count > 1 ? `${d.config.key_count} Keys Active` : "1 Key Active";
          }
          appState.config = { ...appState.config, ...(d.config || {}) };
          showToast("Key Pool berhasil diperbarui! Rotasi multi-kunci aktif.", "success");
          if (statusKeyPool) statusKeyPool.textContent = "Kunci tersimpan. Rotasi multi-key siap.";
          checkQuotaStatus(true);
        }
      } catch (err) {
        showToast(`Gagal menyimpan key pool: ${err.message}`, "error");
      }
    };
  }

  // 1-second interval ticker ONLY polls while Settings -> Models pane is visibly open and user opted into Auto-Reload
  if (appState.quotaTimer) clearInterval(appState.quotaTimer);
  appState.quotaTimer = setInterval(() => {
    if (!appState.quotaAutoReloadEnabled) return;
    const settingsModal = document.getElementById("modal-settings");
    const modelsPane = document.getElementById("settings-pane-models");
    if (!settingsModal || settingsModal.classList.contains("hidden") || !modelsPane || modelsPane.classList.contains("hidden")) {
      return;
    }

    appState.quotaCountdown--;
    const countdownEl = document.getElementById("quota-countdown");
    if (countdownEl) {
      countdownEl.textContent = `${appState.quotaCountdown}s`;
    }

    if (appState.quotaCountdown <= 0) {
      appState.quotaCountdown = 60;
      checkQuotaStatus(false);
    }
  }, 1000);
}

async function checkQuotaStatus(isManual = false) {
  const iconRefresh = document.getElementById("icon-refresh-quota");
  if (iconRefresh) iconRefresh.classList.add("spinning");

  try {
    const data = await apiJson("/api/quota");
    if (!data.success) throw new Error(data.error || "Failed to fetch quota");

    appState.quotaData = data;
    renderQuotaData(data);
  } catch (err) {
    console.error("Quota check failed:", err);
    updateQuotaBadgeUI("error", "Error Check");
  } finally {
    if (iconRefresh) {
      setTimeout(() => iconRefresh.classList.remove("spinning"), 600);
    }
  }
}

function renderQuotaData(data) {
  const models = data.models || [];
  const activeModel = data.active_model || (appState.config && appState.config.model) || "gemini-flash-lite-latest";
  const maskedKey = data.masked_key || "-";
  const timeStr = data.timestamp || new Date().toLocaleTimeString();
  const keyCount = data.key_count || 1;
  const healthyKeys = data.healthy_keys != null ? data.healthy_keys : keyCount;
  const cooldownKeys = data.cooldown_keys || 0;
  const keyPoolList = Array.isArray(data.key_pool) ? data.key_pool : [];

  // Update top summary
  const activeNameEl = document.getElementById("modal-active-model-name");
  if (activeNameEl) activeNameEl.textContent = activeModel;

  const maskedKeyEl = document.getElementById("modal-masked-key");
  if (maskedKeyEl) maskedKeyEl.textContent = maskedKey;

  const keyPoolCountEl = document.getElementById("modal-key-pool-count");
  if (keyPoolCountEl) {
    keyPoolCountEl.textContent = cooldownKeys > 0
      ? `${healthyKeys}/${keyCount} Healthy (${cooldownKeys} Cooldown)`
      : `${healthyKeys}/${keyCount} Key Sehat`;
    if (keyPoolList.length > 0) {
      keyPoolCountEl.title = keyPoolList
        .map(k => `${k.label} (${k.masked}): ${k.healthy ? "Healthy" : `Cooldown ${k.cooldown_remaining_s}s`} • ok:${k.successes || 0} err:${k.failures || 0}`)
        .join("\n");
    }
  }

  const lastCheckedEl = document.getElementById("quota-last-checked");
  if (lastCheckedEl) lastCheckedEl.textContent = `Terakhir dicek: ${timeStr}`;

  // Find status of active model
  const activeModelObj = models.find(m => m.id === activeModel) || models[0];
  const activeStatus = activeModelObj ? activeModelObj.status : "online";

  updateQuotaBadgeUI(activeStatus, activeModelObj ? activeModelObj.title : activeModel);

  // Dynamic 1-Click Model Failover Callout Banner
  const bypassBanner = document.getElementById("quota-bypass-banner");
  const bestOnline = models.find(m => m.status === "online");

  if (bypassBanner) {
    if ((activeStatus === "rate_limited" || activeStatus === "billing_required") && bestOnline) {
      const isBilling = activeStatus === "billing_required";
      const bannerTitle = isBilling 
        ? "Model Aktif Memerlukan Google Cloud Billing (Limit: 0 Free)" 
        : "Model Aktif Terkena Limit Kuota 429";
      const latencyNote = bestOnline.latency_ms ? ` • Latensi: ${bestOnline.latency_ms}ms` : "";
      const bannerDesc = isBilling
        ? `Model <strong>${escapeHtml(activeModel)}</strong> tidak memiliki kuota gratis di Free Tier. Alihkan ke model online siap pakai:`
        : `Model online siap pakai: <strong class="text-emerald-400 font-semibold">${escapeHtml(bestOnline.title)}</strong> (${bestOnline.id})${latencyNote}.`;

      bypassBanner.className = "quota-bypass-banner";
      bypassBanner.innerHTML = `
        <div class="flex items-center space-x-3.5 min-w-0">
          <div class="w-9 h-9 rounded-md ${isBilling ? "bg-indigo-500/15 text-indigo-400 border border-indigo-500/30" : "bg-amber-500/15 text-amber-400 border border-amber-500/30"} flex items-center justify-center flex-shrink-0">
            <i data-lucide="${isBilling ? "credit-card" : "alert-triangle"}" class="w-4 h-4"></i>
          </div>
          <div class="space-y-0.5 min-w-0">
            <div class="text-xs font-semibold text-zinc-100 flex items-center gap-2 flex-wrap">
              <span>${bannerTitle}</span>
              <span class="text-[10px] px-2 py-0.5 rounded ${isBilling ? "bg-indigo-500/20 text-indigo-300 border-indigo-500/30" : "bg-amber-500/20 text-amber-300 border-amber-500/30"} font-mono border">${escapeHtml(activeModel)}</span>
            </div>
            <div class="text-[11px] text-zinc-300 leading-normal">
              ${bannerDesc}
            </div>
          </div>
        </div>
        <button id="btn-quick-bypass" class="btn-bypass-action text-xs px-3.5 py-2 flex-shrink-0">
          <i data-lucide="arrow-right-circle" class="w-3.5 h-3.5"></i>
          <span>Switch (${escapeHtml(bestOnline.id)})</span>
        </button>
      `;
      bypassBanner.classList.remove("hidden");
      const quickBtn = document.getElementById("btn-quick-bypass");
      if (quickBtn) {
        quickBtn.onclick = () => failoverActiveModel(bestOnline.id);
      }
    } else {
      bypassBanner.classList.add("hidden");
    }
  }

  // Render models cards with Spacious 2-Row Layout (Zero Truncation)
  const container = document.getElementById("quota-models-list");
  if (!container) return;
  container.innerHTML = "";

  models.forEach(m => {
    const isActive = m.id === activeModel;
    const isLimited = m.status === "rate_limited";
    const isBilling = m.status === "billing_required";
    const isOnline = m.status === "online";
    const card = document.createElement("div");
    card.className = `quota-model-card ${isActive ? "active-model" : ""} ${isLimited ? "limited-model" : ""} ${isBilling ? "billing-model" : ""}`;

    let badgeClass = "quota-badge-slow";
    let dotColor = "bg-zinc-400";
    if (isOnline) {
      badgeClass = "quota-badge-online";
      dotColor = "bg-emerald-400";
    } else if (isLimited) {
      badgeClass = "quota-badge-limited";
      dotColor = "bg-amber-400";
    } else if (isBilling) {
      badgeClass = "quota-badge-billing";
      dotColor = "bg-indigo-400";
    } else if (m.status === "high_demand") {
      badgeClass = "quota-badge-demand";
      dotColor = "bg-red-400";
    }

    let latencyClass = "latency-medium";
    if (m.latency_ms && m.latency_ms < 1600) latencyClass = "latency-fast";

    let actionBtnHtml = "";
    if (isActive) {
      actionBtnHtml = `<span class="badge-active-model"><i data-lucide="check" class="w-3.5 h-3.5"></i> Model Aktif</span>`;
    } else if (isOnline) {
      actionBtnHtml = `<button class="btn-bypass-action btn-set-active-model" data-id="${m.id}"><i data-lucide="zap" class="w-3.5 h-3.5"></i> Gunakan</button>`;
    } else {
      actionBtnHtml = `<button class="btn-set-active-model" data-id="${m.id}">Pilih Model</button>`;
    }

    card.innerHTML = `
      <!-- Row 1: Model Title, ID, Category & Actions (NO TRUNCATION) -->
      <div class="flex items-center justify-between flex-wrap gap-2.5">
        <div class="flex items-center space-x-2.5 flex-wrap gap-y-1.5">
          <span class="w-2.5 h-2.5 rounded-full ${dotColor} flex-shrink-0"></span>
          <span class="font-bold text-xs tracking-tight">${escapeHtml(m.title)}</span>
          <span class="font-mono text-[11px] text-zinc-300 matte-inset-well px-2 py-0.5 rounded border border-white/[0.08]">${escapeHtml(m.id)}</span>
          <span class="text-[10px] text-zinc-400 bg-white/[0.05] px-2 py-0.5 rounded border border-white/[0.08] font-sans font-medium">${escapeHtml(m.type)}</span>
        </div>
        <div class="flex items-center space-x-2.5 flex-shrink-0">
          ${m.latency_ms ? `<span class="latency-chip ${latencyClass}"><i data-lucide="activity" class="w-3 h-3"></i> ${m.latency_ms}ms</span>` : ""}
          <span class="quota-badge ${badgeClass}">${escapeHtml(m.label)}</span>
          ${actionBtnHtml}
        </div>
      </div>

      <!-- Row 2: Status Details Explanation -->
      <div class="text-[11px] text-zinc-400 pl-5 leading-normal">
        ${escapeHtml(m.details || m.label)}
      </div>
    `;

    const btnChoose = card.querySelector(".btn-set-active-model");
    if (btnChoose) {
      btnChoose.onclick = () => {
        setActiveModel(m.id);
      };
    }

    container.appendChild(card);
  });

  safeCreateIcons({ root: container });
  if (bypassBanner) safeCreateIcons({ root: bypassBanner });
}

async function failoverActiveModel(targetModel) {
  try {
    const data = await apiJson("/api/quota/failover", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: targetModel })
    });
    if (data.success) {
      await setActiveModel(data.active_model);
      showToast(`Failover 429 aktif. Model dialihkan ke: ${data.active_model}`, "success");
      checkQuotaStatus(true);
    }
  } catch (err) {
    console.error("Failover failed:", err);
    showToast(`Failover gagal: ${err.message}`, "error");
  }
}

function updateQuotaBadgeUI(status, label) {
  const dot = document.getElementById("quota-status-dot");
  const text = document.getElementById("quota-status-text");
  const btn = document.getElementById("btn-quota-status");
  const quickDot = document.getElementById("status-quota-dot");
  const quickText = document.getElementById("status-quota-text");
  const modalDot = document.getElementById("modal-active-model-dot");
  const modalBadge = document.getElementById("modal-quota-badge");

  let colorClass = "bg-zinc-500";
  let shortText = "Ready";
  let badgeText = "Live Status";
  let tooltip = "Model & Quota Status";

  if (status === "online") {
    colorClass = "bg-emerald-500";
    shortText = "Online";
    badgeText = "Online";
    tooltip = "Model Online (HTTP 200 OK)";
    if (modalBadge) modalBadge.className = "quota-badge quota-badge-online text-[10px]";
  } else if (status === "rate_limited") {
    colorClass = "bg-amber-500";
    shortText = "Limit 429";
    badgeText = "Limit 429";
    tooltip = "Rate limit RPM tercapai. Multi-key pool auto-failover aktif";
    if (modalBadge) modalBadge.className = "quota-badge quota-badge-limited text-[10px]";
  } else if (status === "billing_required") {
    colorClass = "bg-indigo-500";
    shortText = "Tier 1";
    badgeText = "Tier 1 Req";
    tooltip = "Model ini memiliki kuota 0 di Free Tier (perlu GCP Billing Tier 1). Klik untuk ganti model";
    if (modalBadge) modalBadge.className = "quota-badge quota-badge-billing text-[10px]";
  } else if (status === "high_demand") {
    colorClass = "bg-red-500";
    shortText = "Busy 503";
    badgeText = "Busy 503";
    tooltip = "Server Google sibuk (HTTP 503). Fallback otomatis aktif";
    if (modalBadge) modalBadge.className = "quota-badge quota-badge-demand text-[10px]";
  } else if (status === "error") {
    colorClass = "bg-rose-500";
    shortText = "Error";
    badgeText = label || "Error Check";
    tooltip = "Gagal memeriksa kuota model (cek koneksi atau API key)";
    if (modalBadge) modalBadge.className = "quota-badge quota-badge-demand text-[10px]";
  } else {
    colorClass = "bg-zinc-500";
    shortText = "Checking";
    tooltip = "Checking quota...";
  }

  if (dot) dot.className = `w-1.5 h-1.5 rounded-full ${colorClass} flex-shrink-0`;
  if (text) {
    text.textContent = shortText;
    text.className = "whitespace-nowrap truncate max-w-[65px] font-mono text-[11px] inline-block";
    text.style.whiteSpace = "nowrap";
  }
  if (btn) btn.title = tooltip;
  if (quickDot) quickDot.className = `w-1.5 h-1.5 rounded-full ${colorClass}`;
  if (quickText) quickText.textContent = shortText;
  if (modalDot) modalDot.className = `w-2 h-2 rounded-full ${colorClass} inline-block`;
  if (modalBadge) modalBadge.textContent = badgeText;
}

async function setActiveModel(modelId) {
  const chatModelSelect = document.getElementById("chat-model-select");
  if (chatModelSelect) chatModelSelect.value = modelId;

  const setModel = document.getElementById("setting-model");
  if (setModel) setModel.value = modelId;

  const statusModel = document.getElementById("status-model-name");
  if (statusModel) statusModel.textContent = modelId;

  try {
    const data = await apiJson("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        settings: {
          model: modelId
        }
      })
    });
    if (data.success) {
      checkQuotaStatus(false);
    }
  } catch (err) {
    console.error("Failed to switch model:", err);
  }
}

function updateSpeedButtonUI(budget) {
  const b = parseInt(budget ?? 0, 10);
  const btn = document.getElementById("btn-speed-toggle");
  const iconWrap = document.getElementById("speed-icon-wrap");
  const label = document.getElementById("speed-label");
  if (!btn || !label) return;

  if (b === 0) {
    label.textContent = "0";
    setLucideIcon(iconWrap, "zap", "w-3.5 h-3.5 text-amber-400 flex-shrink-0");
    btn.title = "Thinking Budget: Off (0 token)";
  } else if (b <= 1024) {
    label.textContent = "1k";
    setLucideIcon(iconWrap, "brain", "w-3.5 h-3.5 text-blue-400 flex-shrink-0");
    btn.title = "Thinking Budget: Low (1024 token)";
  } else {
    label.textContent = `${Math.round(b / 1024)}k`;
    setLucideIcon(iconWrap, "microscope", "w-3.5 h-3.5 text-purple-400 flex-shrink-0");
    btn.title = `Thinking Budget: Deep (${b} token)`;
  }
}

async function setThinkingBudget(budget) {
  const b = parseInt(budget, 10);
  appState.config.thinking_budget = b;
  updateSpeedButtonUI(b);

  const setThinking = document.getElementById("setting-thinking-budget");
  if (setThinking) setThinking.value = String(b);
  const valEl = document.getElementById("setting-thinking-val");
  if (valEl) valEl.textContent = String(b);

  try {
    await apiJson("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ settings: { thinking_budget: b } })
    });
    const labelMap = {
      0: "Thinking Off (0 token)",
      1024: "Low Thinking (1024 token)",
      4096: "Deep Thinking (4096 token)"
    };
    showToast(`Thinking Budget: ${labelMap[b] || b + " token"}`, "info");
  } catch (e) {
    console.error("Failed to save thinking budget:", e);
  }
}

// =========================================================================
// TOP DROPDOWN MENUS (File, Edit, View, Terminal)
// =========================================================================
let activeTopMenu = null;

function setupTopMenus() {
  const menus = [
    { btn: "menu-file", dropdown: "dropdown-file" },
    { btn: "menu-edit", dropdown: "dropdown-edit" },
    { btn: "menu-view", dropdown: "dropdown-view" },
    { btn: "menu-git", dropdown: "dropdown-git" },
    { btn: "menu-terminal", dropdown: "dropdown-terminal" },
    { btn: "menu-help", dropdown: "dropdown-help" },
    { btn: "btn-quick-lang", dropdown: "dropdown-quick-lang" },
    { btn: "btn-speed-toggle", dropdown: "dropdown-speed" }
  ];

  const closeAllMenus = () => {
    menus.forEach(m => {
      const el = document.getElementById(m.dropdown);
      if (el) el.classList.add("hidden");
    });
    activeTopMenu = null;
  };

  menus.forEach(m => {
    const btn = document.getElementById(m.btn);
    const drop = document.getElementById(m.dropdown);
    if (!btn || !drop) return;

    btn.onclick = (e) => {
      e.stopPropagation();
      const isCurrentlyOpen = activeTopMenu === m.dropdown;
      closeAllMenus();
      if (!isCurrentlyOpen) {
        drop.classList.remove("hidden");
        activeTopMenu = m.dropdown;
        safeCreateIcons({ root: drop });
      }
    };

    btn.onmouseenter = () => {
      if (activeTopMenu && activeTopMenu !== m.dropdown) {
        closeAllMenus();
        drop.classList.remove("hidden");
        activeTopMenu = m.dropdown;
        safeCreateIcons({ root: drop });
      }
    };
  });

  document.addEventListener("click", (e) => {
    if (activeTopMenu) {
      const activeEl = document.getElementById(activeTopMenu);
      if (activeEl && !activeEl.contains(e.target)) {
        closeAllMenus();
      }
    }
  });

  // Speed / Thinking Budget options
  document.querySelectorAll(".speed-opt").forEach(opt => {
    opt.onclick = (e) => {
      e.stopPropagation();
      const budget = parseInt(opt.getAttribute("data-budget"), 10);
      setThinkingBudget(budget);
      closeAllMenus();
    };
  });

  // Show & bind frameless Windows/Linux window controls ONLY when native desktop IPC bridge is present
  const winControls = document.getElementById("ide-window-controls");
  const isDarwin = !!(window.studioDesktop && window.studioDesktop.platform === "darwin");
  if (isDarwin) {
    document.documentElement.classList.add("is-darwin");
  }
  if (window.studioDesktop && !isDarwin) {
    if (winControls) winControls.classList.remove("hidden");

    const btnMin = document.getElementById("win-btn-min");
    if (btnMin) {
      btnMin.onclick = () => {
        if (window.studioDesktop.minimize) window.studioDesktop.minimize();
      };
    }

    const btnMax = document.getElementById("win-btn-max");
    if (btnMax) {
      btnMax.onclick = () => {
        if (window.studioDesktop.maximize) window.studioDesktop.maximize();
      };
    }

    const btnClose = document.getElementById("win-btn-close");
    if (btnClose) {
      btnClose.onclick = () => {
        if (window.studioDesktop.close) window.studioDesktop.close();
      };
    }

    const ideHeader = document.querySelector(".ide-header");
    if (ideHeader) {
      ideHeader.addEventListener("dblclick", (e) => {
        if (e.target.closest("button, input, select, a, nav, .chat-toolbar-btn, #btn-quick-open")) return;
        if (window.studioDesktop.maximize) window.studioDesktop.maximize();
      });
    }
  } else if (winControls) {
    winControls.classList.add("hidden");
  }

  // Action bindings
  // File menu
  const itemNewFile = document.getElementById("item-new-file");
  if (itemNewFile) itemNewFile.onclick = () => { closeAllMenus(); startInlineCreate('file'); };

  const itemNewFolder = document.getElementById("item-new-folder");
  if (itemNewFolder) itemNewFolder.onclick = () => { closeAllMenus(); startInlineCreate('directory'); };

  const itemNewProject = document.getElementById("item-new-project");
  if (itemNewProject) itemNewProject.onclick = () => { closeAllMenus(); openNewProjectModal(); };

  const itemOpenWorkspace = document.getElementById("item-open-workspace");
  if (itemOpenWorkspace) itemOpenWorkspace.onclick = () => { closeAllMenus(); openWorkspaceModal(); };

  const itemSaveFile = document.getElementById("item-save-file");
  if (itemSaveFile) itemSaveFile.onclick = () => { closeAllMenus(); saveCurrentEditorFile(); };

  const itemSettings = document.getElementById("item-settings");
  if (itemSettings) itemSettings.onclick = () => { closeAllMenus(); openSettingsModal("general"); };

  // Edit menu
  const itemEditUndo = document.getElementById("item-edit-undo");
  if (itemEditUndo) itemEditUndo.onclick = () => { closeAllMenus(); appState.monacoEditorInstance?.trigger('keyboard', 'undo', null); };

  const itemEditRedo = document.getElementById("item-edit-redo");
  if (itemEditRedo) itemEditRedo.onclick = () => { closeAllMenus(); appState.monacoEditorInstance?.trigger('keyboard', 'redo', null); };

  const itemEditFind = document.getElementById("item-edit-find");
  if (itemEditFind) itemEditFind.onclick = () => {
    closeAllMenus();
    toggleSidePanel("search", true);
    const sq = document.getElementById("search-query-input");
    if (sq) setTimeout(() => { sq.focus(); sq.select(); }, 50);
  };

  // View menu
  const itemViewExplorer = document.getElementById("item-view-explorer");
  if (itemViewExplorer) itemViewExplorer.onclick = () => { closeAllMenus(); toggleSidePanel("explorer", true); };

  const itemViewSessions = document.getElementById("item-view-sessions");
  if (itemViewSessions) itemViewSessions.onclick = () => { closeAllMenus(); toggleSidePanel("projects", true); };

  const itemViewEditor = document.getElementById("item-view-editor");
  if (itemViewEditor) itemViewEditor.onclick = () => { closeAllMenus(); switchTab("editor"); };

  const itemViewTerminal = document.getElementById("item-view-terminal");
  if (itemViewTerminal) itemViewTerminal.onclick = () => { closeAllMenus(); switchTab("terminal"); };

  // Terminal menu
  const itemTermOpen = document.getElementById("item-term-open");
  if (itemTermOpen) itemTermOpen.onclick = () => { closeAllMenus(); switchTab("terminal"); };

  const itemTermClear = document.getElementById("item-term-clear");
  if (itemTermClear) itemTermClear.onclick = () => { closeAllMenus(); appState.xtermInstance?.clear(); };

  // Help menu
  const itemHelpShortcuts = document.getElementById("item-help-shortcuts");
  if (itemHelpShortcuts) itemHelpShortcuts.onclick = () => {
    closeAllMenus();
    openSettingsModal("shortcuts");
  };

  const itemHelpModels = document.getElementById("item-help-models");
  if (itemHelpModels) itemHelpModels.onclick = () => {
    closeAllMenus();
    openSettingsModal("models", true);
  };

  const itemHelpAbout = document.getElementById("item-help-about");
  if (itemHelpAbout) itemHelpAbout.onclick = () => {
    closeAllMenus();
    showToast("GemCode IDE v2.0 - Autonomous AI Development Environment", "info");
  };

  const itemTermRepair = document.getElementById("item-term-repair");
  if (itemTermRepair) itemTermRepair.onclick = () => { closeAllMenus(); startAutonomousRepair(); };

  // Language Quick Switcher dropdown options
  const langButtons = document.querySelectorAll("#dropdown-quick-lang button[data-lang]");
  langButtons.forEach(btn => {
    btn.onclick = (e) => {
      e.stopPropagation();
      const chosenLang = btn.getAttribute("data-lang");
      setLanguage(chosenLang, true);
      closeAllMenus();
      const toastMsgs = {
        id: "Bahasa diubah ke Indonesia",
        en: "Language switched to English",
        zh: "语言已切换为简体中文",
        ja: "言語を日本語に切り替えました"
      };
      showToast(toastMsgs[chosenLang] || "Language switched", "info");
    };
  });
}

// =========================================================================
// OPEN WORKSPACE & RECENT PROJECTS
// =========================================================================
async function openWorkspaceModal() {
  const modal = document.getElementById("modal-open-workspace");
  if (!modal) return;
  modal.onclick = (e) => { if (e.target === modal) closeWorkspaceModal(); };
  modal.classList.remove("hidden");
  safeCreateIcons({ root: modal });

  const inputPath = document.getElementById("input-open-ws-path");
  if (inputPath) inputPath.value = appState.workspace || "";

  await loadRecentWorkspaces();
}

function closeWorkspaceModal() {
  const modal = document.getElementById("modal-open-workspace");
  if (modal) modal.classList.add("hidden");
}

async function loadRecentWorkspaces() {
  const container = document.getElementById("recent-workspaces-list");
  if (!container) return;

  try {
    const data = await apiJson("/api/workspace/recents");
    if (!data.success || !data.recents || data.recents.length === 0) {
      container.innerHTML = `<div class="text-[11px] text-zinc-500 italic p-2 font-sans">No recent workspaces</div>`;
      return;
    }

    container.innerHTML = "";
    data.recents.forEach(p => {
      const isCurrent = p.toLowerCase() === (appState.workspace || "").toLowerCase();
      const item = document.createElement("div");
      item.className = `ide-list-row flex items-center justify-between p-2 cursor-pointer text-xs font-sans ${isCurrent ? 'ide-card-item' : ''}`;
      
      const folderName = p.split(/[\\/]/).filter(Boolean).pop() || p;
      item.innerHTML = `
        <div class="flex items-center gap-2 truncate min-w-0">
          <i data-lucide="folder" class="w-3.5 h-3.5 ${isCurrent ? 'text-amber-400' : 'text-zinc-400'} flex-shrink-0"></i>
          <span class="font-medium truncate font-sans">${escapeHtml(folderName)}</span>
          <span class="font-mono text-[10px] text-zinc-400 truncate hidden sm:inline">${escapeHtml(p)}</span>
        </div>
        ${isCurrent ? '<span class="text-[9.5px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-400 border border-amber-500/30 font-mono">Current</span>' : ''}
      `;
      item.onclick = () => switchWorkspace(p);
      container.appendChild(item);
    });
    safeCreateIcons({ root: container });
  } catch (err) {
    container.innerHTML = `<div class="text-[11px] text-red-400 p-2 font-sans">Failed to load recents</div>`;
  }
}

async function browseNativeFolder() {
  const btn = document.getElementById("btn-native-folder-picker");
  const origHtml = btn ? btn.innerHTML : "";

  try {
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = `<i data-lucide="loader-2" class="w-3.5 h-3.5 animate-spin"></i> Browsing...`;
    }

    const initial = appState.workspace || "";
    const data = await apiJson("/api/workspace/open-dialog", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ initial_dir: initial, select_only: false, title: "Open Project Folder" })
    });
    const chosenPath = data.path || data.workspace_dir;

    if (data.success && chosenPath) {
      closeWorkspaceModal();
      await switchWorkspace(chosenPath);
    } else if (data.cancelled) {
      showToast("Folder selection cancelled", "info");
    } else if (data.error) {
      showToast(`Folder dialog error: ${data.error}`, "error");
    }
  } catch (err) {
    console.error("Native folder browse error:", err);
    showToast(`Folder browse failed: ${err.message}`, "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origHtml;
      safeCreateIcons({ root: btn });
    }
  }
}

// =========================================================================
// PROJECTS & SESSIONS HUB (Screenshot 2)
// =========================================================================
let _loadProjectsInFlight = null;
async function loadProjects(filterQuery = "") {
  if (_loadProjectsInFlight) return _loadProjectsInFlight;
  const container = document.getElementById("projects-tree-container");
  _loadProjectsInFlight = (async () => {
    try {
      const data = await apiJson("/api/projects");
      if (data.success && Array.isArray(data.projects)) {
        appState.projects = data.projects;
        renderProjectsTree(appState.projects, filterQuery);
        renderSettingsProjectsRail();
      } else {
        if (container) container.innerHTML = `<div class="p-3 text-red-400 text-xs font-sans">Failed to load projects</div>`;
      }
    } catch (err) {
      if (container) container.innerHTML = `<div class="p-3 text-red-400 text-xs font-sans">${escapeHtml(err.message)}</div>`;
    } finally {
      _loadProjectsInFlight = null;
    }
  })();
  return _loadProjectsInFlight;
}

function updateBulkSessionBar() {
  const countEl = document.getElementById("projects-bulk-count");
  const delBtn = document.getElementById("btn-projects-bulk-delete");
  const n = appState.bulkSelectedSessions instanceof Map ? appState.bulkSelectedSessions.size : 0;
  if (countEl) countEl.textContent = `${n} selected`;
  if (delBtn) delBtn.disabled = n === 0;
}

function renderProjectsTree(projects, filterQuery = "") {
  const container = document.getElementById("projects-tree-container");
  if (!container) return;

  if (!projects || projects.length === 0) {
    container.innerHTML = `
      <div class="p-4 text-center text-zinc-500 text-xs">
        <i data-lucide="folder-x" class="w-8 h-8 mx-auto mb-2 text-zinc-600"></i>
        <p class="font-sans">No projects found</p>
        <button id="btn-tree-create-first" class="mt-2 text-[11px] text-indigo-400 hover:text-indigo-300 underline font-sans">Create a project</button>
      </div>`;
    safeCreateIcons({ root: container });
    const b = document.getElementById("btn-tree-create-first");
    if (b) b.onclick = () => openNewProjectModal();
    return;
  }

  const query = (filterQuery || "").trim().toLowerCase();
  let html = "";

  projects.forEach((proj) => {
    const pName = proj.name || "Untitled";
    const pPath = proj.path;
    const isGlobal = !!proj.is_global;
    const isCurrentWs = isGlobal
      ? !appState.workspace
      : !!(appState.workspace && (
          appState.workspace.toLowerCase() === pPath.toLowerCase() ||
          appState.workspace.replace(/\\/g, '/').toLowerCase() === pPath.replace(/\\/g, '/').toLowerCase()
        ));

    // Filter sessions
    const sessions = proj.sessions || [];
    const matchedSessions = sessions.filter(s => {
      if (!query) return true;
      return (s.title && s.title.toLowerCase().includes(query)) || pName.toLowerCase().includes(query);
    });

    if (query && matchedSessions.length === 0 && !pName.toLowerCase().includes(query)) {
      return;
    }

    const isCollapsed = appState.collapsedProjects ? appState.collapsedProjects.has(pPath) : false;
    const headerIcon = isGlobal ? "messages-square" : (isCollapsed ? "folder" : "folder-open");

    html += `
      <div class="project-group mb-0.5 select-none" data-project-path="${escapeHtml(pPath)}">
        <!-- Project Folder Row -->
        <div class="project-header ide-list-row flex items-center justify-between px-2 py-1.5 cursor-pointer group"
             data-path="${escapeHtml(pPath)}"
             data-name="${escapeHtml(pName)}"
             data-is-global="${isGlobal ? 'true' : 'false'}"
             title="${escapeHtml(pPath)}">
          <div class="flex items-center gap-1.5 min-w-0 flex-1">
            <i data-lucide="${headerIcon}" class="w-3.5 h-3.5 ${isGlobal ? 'text-indigo-400' : (isCurrentWs ? 'text-amber-400' : 'text-zinc-400 group-hover:text-zinc-200')} flex-shrink-0"></i>
            <span class="font-sans text-[12px] truncate ${isCurrentWs ? 'text-zinc-100 font-medium' : 'text-zinc-300 font-normal'}">${escapeHtml(pName)}</span>
          </div>
          <div class="flex items-center gap-1 flex-shrink-0">
            ${!isGlobal ? `
              <div class="project-actions hidden group-hover:flex items-center gap-0.5 mr-0.5">
                <button type="button" class="btn-proj-open p-0.5 text-zinc-400 hover:text-indigo-300 rounded hover:bg-white/[0.08] transition" title="Open Workspace">
                  <i data-lucide="folder-open" class="w-3 h-3"></i>
                </button>
                <button type="button" class="btn-proj-hide p-0.5 text-zinc-400 hover:text-zinc-200 rounded hover:bg-white/[0.08] transition" title="Remove from Projects List">
                  <i data-lucide="x" class="w-3 h-3"></i>
                </button>
                <button type="button" class="btn-proj-delete p-0.5 text-zinc-400 hover:text-red-400 rounded hover:bg-red-950/50 transition" title="Delete Folder from Disk">
                  <i data-lucide="trash-2" class="w-3 h-3"></i>
                </button>
              </div>
            ` : ""}
            <span class="text-[10px] text-zinc-500 font-mono min-w-[14px] text-right">${sessions.length}</span>
          </div>
        </div>

        <!-- Sessions List -->
        <div class="project-sessions pl-4 pr-0.5 space-y-0.5 ${isCollapsed ? 'hidden' : ''}">
    `;

    if (matchedSessions.length === 0) {
      html += `
        <div class="text-zinc-600 text-[11px] pl-3 py-0.5 font-sans">No sessions</div>
      `;
    } else {
      matchedSessions.forEach(s => {
        const isSessionActive = (s.id === appState.activeSessionId && isCurrentWs);
        const activeClass = isSessionActive ? "is-active-session" : "text-zinc-400";
        const bulkKey = `${pPath || "global"}::${s.id}`;
        const isBulkChecked = appState.bulkSelectedSessions instanceof Map && appState.bulkSelectedSessions.has(bulkKey);
        const bulkCheckboxHtml = appState.bulkSessionMode
          ? `<input type="checkbox" class="bulk-sess-cb mr-1.5 accent-rose-500 cursor-pointer flex-shrink-0" data-bulk-key="${escapeHtml(bulkKey)}" ${isBulkChecked ? "checked" : ""}>`
          : "";

        html += `
          <div class="session-item group flex items-center justify-between px-2.5 py-1 rounded-md cursor-pointer transition text-[12px] select-none ${activeClass}"
               data-session-id="${escapeHtml(s.id)}"
               data-project-path="${escapeHtml(pPath)}"
               data-is-global="${isGlobal ? 'true' : 'false'}"
               data-session-title="${escapeHtml(s.title)}"
               title="${escapeHtml(s.title)}">
            ${bulkCheckboxHtml}
            <span class="truncate flex-1 font-sans text-[12px]">${escapeHtml(s.title)}</span>
            <div class="session-actions ${appState.bulkSessionMode ? 'hidden' : 'hidden group-hover:flex'} items-center gap-1 ml-1.5 flex-shrink-0">
              <button type="button" class="btn-action-rename-sess p-0.5 text-zinc-400 hover:text-white rounded hover:bg-white/[0.08] transition" title="Rename session">
                <i data-lucide="pencil" class="w-3 h-3"></i>
              </button>
              <button type="button" class="btn-action-delete-sess p-0.5 text-zinc-400 hover:text-red-400 rounded hover:bg-white/[0.08] transition" title="Delete session">
                <i data-lucide="trash-2" class="w-3 h-3"></i>
              </button>
            </div>
          </div>
        `;
      });
    }

    html += `
        </div>
      </div>
    `;
  });

  if (!html.trim()) {
    container.innerHTML = `<div class="p-3 text-zinc-500 text-[11px] font-sans">No projects or sessions matching "${escapeHtml(query)}"</div>`;
    return;
  }

  container.innerHTML = html;
  safeCreateIcons({ root: container });

  // Project Fold / Unfold, Actions & Context Menu
  container.querySelectorAll(".project-header").forEach(hdr => {
    const pPath = hdr.dataset.path;
    const pName = hdr.dataset.name || "Project";
    const isGlobal = hdr.dataset.isGlobal === "true";

    const btnOpen = hdr.querySelector(".btn-proj-open");
    if (btnOpen) {
      btnOpen.onclick = (e) => {
        e.stopPropagation();
        if (pPath && !isGlobal) switchWorkspace(pPath);
      };
    }

    const btnHide = hdr.querySelector(".btn-proj-hide");
    if (btnHide) {
      btnHide.onclick = (e) => {
        e.stopPropagation();
        if (pPath && !isGlobal) removeProjectFolder(pPath, pName, false);
      };
    }

    const btnDelete = hdr.querySelector(".btn-proj-delete");
    if (btnDelete) {
      btnDelete.onclick = (e) => {
        e.stopPropagation();
        if (pPath && !isGlobal) removeProjectFolder(pPath, pName, true);
      };
    }

    hdr.onclick = (e) => {
      e.stopPropagation();
      if (!appState.collapsedProjects) appState.collapsedProjects = new Set();
      if (appState.collapsedProjects.has(pPath)) {
        appState.collapsedProjects.delete(pPath);
      } else {
        appState.collapsedProjects.add(pPath);
      }
      renderProjectsTree(appState.projects, document.getElementById("input-filter-projects")?.value || "");
    };
    hdr.ondblclick = (e) => {
      e.stopPropagation();
      if (pPath && !isGlobal) switchWorkspace(pPath);
    };
    if (!isGlobal) {
      hdr.oncontextmenu = (e) => {
        e.preventDefault();
        e.stopPropagation();
        showProjectContextMenu(e, { path: pPath, name: pName });
      };
    }
  });

  // Session Click & Action Handlers
  container.querySelectorAll(".session-item").forEach(item => {
    const pPath = item.dataset.projectPath;
    const isGlobal = item.dataset.isGlobal === "true";
    const sId = item.dataset.sessionId;
    const sTitle = item.dataset.sessionTitle;

    const btnRename = item.querySelector(".btn-action-rename-sess");
    if (btnRename) {
      btnRename.onclick = (e) => {
        e.stopPropagation();
        openRenameSessionModal(sId, pPath, sTitle);
      };
    }

    const btnDelete = item.querySelector(".btn-action-delete-sess");
    if (btnDelete) {
      btnDelete.onclick = (e) => {
        e.stopPropagation();
        openDeleteSessionModal(sId, pPath, sTitle);
      };
    }

    const bulkCb = item.querySelector(".bulk-sess-cb");
    if (bulkCb) {
      bulkCb.onclick = (e) => e.stopPropagation();
      bulkCb.onchange = () => {
        if (!(appState.bulkSelectedSessions instanceof Map)) {
          appState.bulkSelectedSessions = new Map();
        }
        const key = bulkCb.dataset.bulkKey || `${pPath || "global"}::${sId}`;
        if (bulkCb.checked) appState.bulkSelectedSessions.set(key, { id: sId, project_path: pPath });
        else appState.bulkSelectedSessions.delete(key);
        updateBulkSessionBar();
      };
    }

    item.onclick = async (e) => {
      e.stopPropagation();
      if (appState.bulkSessionMode && bulkCb) {
        bulkCb.checked = !bulkCb.checked;
        bulkCb.dispatchEvent(new Event("change"));
        return;
      }
      if (isGlobal) {
        if (appState.workspace) {
          await closeWorkspace(true);
        }
      } else {
        const isCurrentWs = !!(appState.workspace && (
          appState.workspace.toLowerCase() === pPath.toLowerCase() ||
          appState.workspace.replace(/\\/g, '/').toLowerCase() === pPath.replace(/\\/g, '/').toLowerCase()
        ));

        if (!isCurrentWs) {
          await switchWorkspace(pPath, true);
        }
      }

      await loadSession(sId);
      renderProjectsTree(appState.projects, document.getElementById("input-filter-projects")?.value || "");
    };
  });
}

let activeTargetSession = null;

function openRenameSessionModal(sessionId, projectPath, currentTitle) {
  activeTargetSession = { id: sessionId, project_path: projectPath, title: currentTitle };
  const modal = document.getElementById("modal-rename-session");
  const input = document.getElementById("input-rename-session");
  if (!modal || !input) return;
  modal.onclick = (e) => { if (e.target === modal) closeRenameSessionModal(); };
  input.value = currentTitle || "";
  modal.classList.remove("hidden");
  setTimeout(() => {
    input.focus();
    input.select();
  }, 50);
}

function closeRenameSessionModal() {
  const modal = document.getElementById("modal-rename-session");
  if (modal) modal.classList.add("hidden");
  activeTargetSession = null;
}

async function submitRenameSession() {
  if (!activeTargetSession) return;
  const input = document.getElementById("input-rename-session");
  const newTitle = input ? input.value.trim() : "";
  if (!newTitle) {
    showToast("Session title cannot be empty", "error");
    return;
  }
  try {
    const data = await apiJson("/api/sessions/rename", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: activeTargetSession.id,
        title: newTitle,
        project_path: activeTargetSession.project_path
      })
    });
    if (data.success) {
      showToast("Session renamed successfully", "success");
      closeRenameSessionModal();
      await loadProjects();
      await fetchSessions(false);
    } else {
      showToast(`Failed to rename: ${data.error || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Rename error: ${err.message}`, "error");
  }
}

function openDeleteSessionModal(sessionId, projectPath, sessionTitle) {
  activeTargetSession = { id: sessionId, project_path: projectPath, title: sessionTitle };
  if (localStorage.getItem("dont_show_delete_session_confirm") === "true") {
    submitDeleteSession();
    return;
  }
  const modal = document.getElementById("modal-delete-session");
  const label = document.getElementById("delete-session-target-name");
  const dontAsk = document.getElementById("delete-session-dont-ask");
  if (!modal) return;
  modal.onclick = (e) => { if (e.target === modal) closeDeleteSessionModal(); };
  if (dontAsk) dontAsk.checked = false;
  if (label) label.textContent = `"${sessionTitle || sessionId}"`;
  modal.classList.remove("hidden");
}

function closeDeleteSessionModal() {
  const modal = document.getElementById("modal-delete-session");
  if (modal) modal.classList.add("hidden");
  activeTargetSession = null;
}

async function submitDeleteSession() {
  if (!activeTargetSession) return;
  const targetSnap = { ...activeTargetSession };
  const btnConfirm = document.getElementById("btn-confirm-delete-session");
  const dontAsk = document.getElementById("delete-session-dont-ask");
  if (dontAsk && dontAsk.checked) {
    localStorage.setItem("dont_show_delete_session_confirm", "true");
    const setConfirmDel = document.getElementById("setting-confirm-delete-session");
    if (setConfirmDel) setConfirmDel.checked = false;
  }
  if (btnConfirm) btnConfirm.disabled = true;
  try {
    const data = await apiJson("/api/sessions/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: targetSnap.id,
        project_path: targetSnap.project_path || ""
      })
    });
    if (data && data.success) {
      showToast("Session deleted", "info");
      closeDeleteSessionModal();
      await loadProjects();
      await fetchSessions(false);
      if (appState.activeSessionId === targetSnap.id) {
        createNewSession();
      }
    } else {
      showToast(`Failed to delete: ${(data && data.error) || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Delete error: ${err.message}`, "error");
  } finally {
    if (btnConfirm) btnConfirm.disabled = false;
  }
}

async function closeWorkspace(silent = false) {
  if (!silent && Array.isArray(appState.openTabs) && appState.openTabs.some(t => t.isDirty)) {
    const ok = await showConfirmDialog({
      title: "Unsaved Changes",
      message: "One or more open files have unsaved changes. Close workspace anyway?",
      confirmText: "Discard & Close",
      cancelText: "Cancel",
      isDanger: true
    });
    if (!ok) return;
  }
  try {
    const data = await apiJson("/api/workspace/close", { method: "POST" });
    if (data.success) {
      appState.workspace = "";
      appState.fileTree = null;
      appState.workspaceFiles = [];
      const wsLabel = document.getElementById("header-workspace-label");
      if (wsLabel) wsLabel.textContent = "No Workspace";

      const welcomeWs = document.getElementById("welcome-workspace-name");
      if (welcomeWs) welcomeWs.textContent = "No Workspace";

      const statusWs = document.getElementById("status-workspace-text");
      if (statusWs) statusWs.textContent = "No Workspace";

      const statusBranch = document.getElementById("status-branch-name");
      if (statusBranch) statusBranch.textContent = "no-workspace";

      closeAllEditorTabs();
      resetWorkspaceTransientUI();
      if (!silent) renderWelcomeBox();

      // Show empty state in file explorer
      const emptyBox = document.getElementById("explorer-empty-box");
      const treeContainer = document.getElementById("file-tree-container");
      if (emptyBox) emptyBox.classList.remove("hidden");
      if (treeContainer) {
        treeContainer.classList.add("hidden");
        treeContainer.innerHTML = "";
      }

      await fetchSessions(false);
      toggleSidePanel("projects", true);
      if (!silent) showToast("Workspace closed. Back to Projects view.", "info");
    }
  } catch (err) {
    showToast(`Failed to close workspace: ${err.message}`, "error");
  }
}

async function switchWorkspace(newPath, skipNewSession = false) {
  if (!newPath || newPath.trim() === "") return;
  const target = newPath.trim();

  if (Array.isArray(appState.openTabs) && appState.openTabs.some(t => t.isDirty)) {
    const normTarget = target.replace(/\\/g, "/").toLowerCase();
    const normCur = String(appState.workspace || "").replace(/\\/g, "/").toLowerCase();
    if (normTarget !== normCur) {
      const ok = await showConfirmDialog({
        title: "Unsaved Changes",
        message: "You have unsaved editor changes. Switch workspace and discard unsaved changes?",
        confirmText: "Switch Workspace",
        cancelText: "Cancel",
        isDanger: true
      });
      if (!ok) return;
    }
  }

  try {
    const data = await apiJson("/api/workspace/switch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: target })
    });
    if (data.success) {
      appState.workspace = data.path;
      const baseName = data.name || target.split(/[\\/]/).filter(Boolean).pop() || "Workspace";
      
      const wsLabel = document.getElementById("header-workspace-label");
      if (wsLabel) wsLabel.textContent = baseName;

      const welcomeWs = document.getElementById("welcome-workspace-name");
      if (welcomeWs) welcomeWs.textContent = baseName;

      const statusWs = document.getElementById("status-workspace-text");
      if (statusWs) statusWs.textContent = baseName;

      const setWs = document.getElementById("setting-workspace");
      if (setWs) setWs.value = data.path;

      // Sync git branch status indicator
      try {
        const stData = await apiJson("/api/state");
        appState.gitBranch = stData.git_branch || "main";
        const statusBranch = document.getElementById("status-branch-name");
        if (statusBranch) statusBranch.textContent = appState.gitBranch;
      } catch (e) {}

      closeWorkspaceModal();
      closeAllEditorTabs();
      resetWorkspaceTransientUI();
      await fetchFileTree();
      await fetchSessions(false);
      await fetchGitStatus();
      if (!skipNewSession) {
        createNewSession();
      }
      showToast(`Switched workspace to ${baseName}`, "success");
      appendTerminalLine(`\n[WORKSPACE SWITCHED] Active workspace: ${data.path}`);
      loadProjects();
    } else {
      showToast(`Failed to switch workspace: ${data.error}`, "error");
    }
  } catch (err) {
    showToast(`Workspace switch error: ${err.message}`, "error");
  }
}

// =========================================================================
// CREATE NEW PROJECT (Antigravity Direct Folder Picker Flow)
// =========================================================================
function getDefaultProjectParentDir() {
  let candidate = appState.workspace || "";
  if (!candidate && Array.isArray(appState.projects)) {
    const rec = appState.projects.find(p => !p.is_global && p.path);
    if (rec) candidate = rec.path;
  }
  if (!candidate) return "D:\\";
  const parts = candidate.split(/[\\/]/).filter(Boolean);
  if (parts.length > 1) {
    parts.pop();
    let parentPath = candidate.includes("/") ? "/" + parts.join("/") : parts.join("\\");
    if (parts.length === 1 && /^[a-zA-Z]:$/.test(parts[0])) parentPath += "\\";
    return parentPath;
  }
  return candidate;
}

async function openNewProjectModal() {
  const initialDir = getDefaultProjectParentDir();
  try {
    const data = await apiJson("/api/workspace/open-dialog", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        initial_dir: initialDir,
        select_only: false,
        title: "Select or Create Project Folder"
      })
    });
    const chosenPath = data.path || data.workspace_dir;
    if (data.success && chosenPath) {
      await switchWorkspace(chosenPath);
      toggleSidePanel("explorer", true);
      return;
    }
    if (data.cancelled) {
      return;
    }
  } catch (_) {
    // Fallback below when desktop OS dialog is unavailable
  }
  openWorkspaceModal();
}

// =========================================================================
// INLINE FILE & FOLDER CREATION
// =========================================================================
appState.inlineCreateMode = null; // 'file' or 'directory'
appState.inlineCreateParent = "";

function startInlineCreate(type = 'file', targetFolder = '') {
  toggleSidePanel("explorer", true);
  const container = document.getElementById("inline-create-container");
  const iconWrap = document.getElementById("inline-create-icon-wrap");
  const input = document.getElementById("inline-create-input");
  if (!container || !input) return;

  appState.inlineCreateMode = type;
  appState.inlineCreateParent = targetFolder;

  if (iconWrap) {
    setLucideIcon(
      iconWrap,
      type === 'directory' ? "folder-plus" : "file-plus",
      `w-3.5 h-3.5 ${type === 'directory' ? 'text-amber-400' : 'text-blue-400'} flex-shrink-0`
    );
  }
  input.placeholder = type === 'directory' ? "folder-name" : "file.ext";
  input.value = "";

  container.classList.remove("hidden");
  input.focus();
}

function cancelInlineCreate() {
  const container = document.getElementById("inline-create-container");
  if (container) container.classList.add("hidden");
  appState.inlineCreateMode = null;
  appState.inlineCreateParent = "";
}

async function submitInlineCreate() {
  const input = document.getElementById("inline-create-input");
  if (!input) return;
  const name = input.value.trim();
  if (!name) {
    cancelInlineCreate();
    return;
  }

  const type = appState.inlineCreateMode || "file";
  const parent = appState.inlineCreateParent;
  const fullRelPath = parent ? `${parent}/${name}` : name;

  try {
    const data = await apiJson("/api/files/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: fullRelPath, type })
    });
    if (data.success) {
      cancelInlineCreate();
      await fetchFileTree();
      showToast(`Created ${type} '${fullRelPath}'`, "success");
      if (type === "file") {
        openFileInEditor(fullRelPath);
      }
    } else {
      showToast(`Error creating ${type}: ${data.error}`, "error");
    }
  } catch (err) {
    showToast(`Network error creating ${type}: ${err.message}`, "error");
  }
}

// =========================================================================
// RIGHT-CLICK CONTEXT MENU
// =========================================================================
appState.contextMenuNode = null;

function showFileContextMenu(e, node) {
  if (typeof hideProjectContextMenu === "function") hideProjectContextMenu();
  appState.contextMenuNode = node;
  const menu = document.getElementById("file-context-menu");
  if (!menu) return;

  const isDir = !!(node.is_dir || node.type === "directory");
  const btnOpen = document.getElementById("ctx-open");
  if (btnOpen) {
    btnOpen.style.display = isDir ? "none" : "flex";
  }

  const mouseX = Math.min(e.clientX, window.innerWidth - 210);
  const mouseY = Math.min(e.clientY, window.innerHeight - 250);

  menu.style.left = `${mouseX}px`;
  menu.style.top = `${mouseY}px`;
  menu.classList.remove("hidden");
  safeCreateIcons({ root: menu });
}

function hideFileContextMenu() {
  const menu = document.getElementById("file-context-menu");
  if (menu) menu.classList.add("hidden");
  appState.contextMenuNode = null;
}

function setupFileContextMenuActions() {
  const menu = document.getElementById("file-context-menu");
  if (!menu) return;

  document.addEventListener("click", (e) => {
    if (!menu.contains(e.target)) {
      hideFileContextMenu();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      hideFileContextMenu();
      cancelInlineCreate();
    }
  });

  const isNodeDir = (n) => !!(n && (n.is_dir || n.type === "directory"));

  const ctxOpen = document.getElementById("ctx-open");
  if (ctxOpen) {
    ctxOpen.onclick = () => {
      const node = appState.contextMenuNode;
      hideFileContextMenu();
      if (node && !isNodeDir(node)) {
        openFileInEditor(node.path);
      }
    };
  }

  const ctxNewFile = document.getElementById("ctx-new-file");
  if (ctxNewFile) {
    ctxNewFile.onclick = () => {
      const node = appState.contextMenuNode;
      hideFileContextMenu();
      const parent = node ? (isNodeDir(node) ? node.path : node.path.split(/[\\/]/).slice(0, -1).join("/")) : "";
      startInlineCreate('file', parent);
    };
  }

  const ctxNewFolder = document.getElementById("ctx-new-folder");
  if (ctxNewFolder) {
    ctxNewFolder.onclick = () => {
      const node = appState.contextMenuNode;
      hideFileContextMenu();
      const parent = node ? (isNodeDir(node) ? node.path : node.path.split(/[\\/]/).slice(0, -1).join("/")) : "";
      startInlineCreate('directory', parent);
    };
  }

  const ctxRename = document.getElementById("ctx-rename");
  if (ctxRename) {
    ctxRename.onclick = async () => {
      const node = appState.contextMenuNode;
      hideFileContextMenu();
      if (!node) return;
      const oldName = node.path.split(/[\\/]/).pop();
      const newName = await showPromptDialog({
        title: "Rename File / Folder",
        message: `Enter new name for '${oldName}':`,
        defaultValue: oldName,
        placeholder: "New name..."
      });
      if (!newName || newName.trim() === "" || newName.trim() === oldName) return;

      const parent = node.path.split(/[\\/]/).slice(0, -1).join("/");
      const newPath = parent ? `${parent}/${newName.trim()}` : newName.trim();

      try {
        const data = await apiJson("/api/files/rename", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ old_path: node.path, new_path: newPath })
        });
        if (data.success) {
          fetchFileTree();
          showToast(`Renamed to '${newName.trim()}'`, "success");
          const normOld = node.path.replace(/\\/g, "/");
          const tabIdx = appState.openTabs.findIndex(t => t.path.replace(/\\/g, "/") === normOld);
          if (tabIdx !== -1) {
            closeFileTab(tabIdx);
            openFileInEditor(newPath);
          } else if (appState.currentFile === node.path) {
            openFileInEditor(newPath);
          }
        } else {
          showToast(`Rename failed: ${data.error}`, "error");
        }
      } catch (err) {
        showToast(`Rename error: ${err.message}`, "error");
      }
    };
  }

  const ctxCopyRelPath = document.getElementById("ctx-copy-rel-path");
  if (ctxCopyRelPath) {
    ctxCopyRelPath.onclick = async () => {
      const node = appState.contextMenuNode;
      hideFileContextMenu();
      if (node) {
        const ok = await copyTextSafe(node.path, "");
        if (ok) {
          showToast(`Copied path: ${node.path}`, "info");
          appendTerminalLine(`[COPIED] ${node.path}`);
        }
      }
    };
  }

  const ctxReveal = document.getElementById("ctx-reveal");
  if (ctxReveal) {
    ctxReveal.onclick = async () => {
      const node = appState.contextMenuNode;
      hideFileContextMenu();
      if (node) {
        try {
          const data = await apiJson("/api/files/reveal", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: node.path })
          });
          if (data && data.success === false) {
            showToast(data.error || "Unable to reveal file.", "error");
          }
        } catch (err) {
          showToast(`Reveal error: ${err.message}`, "error");
        }
      }
    };
  }

  const ctxDelete = document.getElementById("ctx-delete");
  if (ctxDelete) {
    ctxDelete.onclick = async () => {
      const node = appState.contextMenuNode;
      hideFileContextMenu();
      if (!node) return;

      const isDir = isNodeDir(node);
      const confirmed = await showConfirmDialog({
        title: `Delete ${isDir ? "Folder" : "File"}`,
        message: `Are you sure you want to delete '${node.path}'? This cannot be undone.`,
        confirmText: "Delete",
        cancelText: "Cancel",
        isDanger: true,
        storageKey: "dont_show_delete_file_confirm"
      });
      if (!confirmed) return;

      try {
        const data = await apiJson("/api/files/delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ path: node.path })
        });
        if (data.success) {
          fetchFileTree();
          showToast(`Deleted '${node.path}'`, "info");
          const normDel = node.path.replace(/\\/g, "/");
          const tabIdx = appState.openTabs.findIndex(t => t.path.replace(/\\/g, "/") === normDel);
          if (tabIdx !== -1) {
            closeFileTab(tabIdx);
          }
        } else {
          showToast(`Delete failed: ${data.error}`, "error");
        }
      } catch (err) {
        showToast(`Delete error: ${err.message}`, "error");
      }
    };
  }
}

appState.contextMenuProject = null;

function showProjectContextMenu(e, proj) {
  hideFileContextMenu();
  appState.contextMenuProject = proj;
  const menu = document.getElementById("project-context-menu");
  if (!menu) return;

  const mouseX = Math.min(e.clientX, window.innerWidth - 220);
  const mouseY = Math.min(e.clientY, window.innerHeight - 170);
  menu.style.left = `${mouseX}px`;
  menu.style.top = `${mouseY}px`;
  menu.classList.remove("hidden");
  safeCreateIcons({ root: menu });
}

function hideProjectContextMenu() {
  const menu = document.getElementById("project-context-menu");
  if (menu) menu.classList.add("hidden");
  appState.contextMenuProject = null;
}

async function removeProjectFolder(projectPath, projectName, deleteFromDisk = false) {
  if (!projectPath) return;

  const confirmed = await showConfirmDialog(
    deleteFromDisk
      ? {
          title: "Delete Project Folder",
          message: `Permanently delete folder '${projectName}' and ALL its files from disk?\n\nPath: ${projectPath}\n\nThis action cannot be undone.`,
          confirmText: "Delete Permanently",
          cancelText: "Cancel",
          isDanger: true
        }
      : {
          title: "Remove Project from List",
          message: `Remove '${projectName}' from the Projects sidebar list? Your files on disk will stay untouched.`,
          confirmText: "Remove",
          cancelText: "Cancel",
          isDanger: false
        }
  );
  if (!confirmed) return;

  const isCurrent = !!(appState.workspace && (
    appState.workspace.toLowerCase() === projectPath.toLowerCase() ||
    appState.workspace.replace(/\\/g, "/").toLowerCase() === projectPath.replace(/\\/g, "/").toLowerCase()
  ));

  try {
    const data = await apiJson("/api/projects/remove", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: projectPath, delete_from_disk: !!deleteFromDisk })
    });
    if (data.success) {
      if (isCurrent || data.workspace_cleared) {
        await closeWorkspace(true);
      }
      await loadProjects(document.getElementById("input-filter-projects")?.value || "");
      showToast(
        deleteFromDisk ? `Deleted folder '${projectName}'` : `Removed '${projectName}' from Projects list`,
        "info"
      );
    } else {
      showToast(data.error || "Failed to update project", "error");
    }
  } catch (err) {
    showToast(`Project action error: ${err.message}`, "error");
  }
}

function setupProjectContextMenuActions() {
  const menu = document.getElementById("project-context-menu");
  if (!menu) return;

  document.addEventListener("click", (e) => {
    if (!menu.contains(e.target)) {
      hideProjectContextMenu();
    }
  });

  const btnOpen = document.getElementById("proj-ctx-open");
  if (btnOpen) {
    btnOpen.onclick = () => {
      const proj = appState.contextMenuProject;
      hideProjectContextMenu();
      if (proj?.path) switchWorkspace(proj.path);
    };
  }

  const btnReveal = document.getElementById("proj-ctx-reveal");
  if (btnReveal) {
    btnReveal.onclick = async () => {
      const proj = appState.contextMenuProject;
      hideProjectContextMenu();
      if (!proj?.path) return;
      try {
        const res = await apiJson("/api/projects/reveal", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ path: proj.path })
        });
        if (res && res.success === false) showToast(res.error || "Reveal failed", "error");
      } catch (err) {
        showToast(`Reveal failed: ${err.message}`, "error");
      }
    };
  }

  const btnHide = document.getElementById("proj-ctx-hide");
  if (btnHide) {
    btnHide.onclick = () => {
      const proj = appState.contextMenuProject;
      hideProjectContextMenu();
      if (proj?.path) removeProjectFolder(proj.path, proj.name || "Project", false);
    };
  }

  const btnDelete = document.getElementById("proj-ctx-delete");
  if (btnDelete) {
    btnDelete.onclick = () => {
      const proj = appState.contextMenuProject;
      hideProjectContextMenu();
      if (proj?.path) removeProjectFolder(proj.path, proj.name || "Project", true);
    };
  }
}

// =========================================================================
// GLOBAL SHORTCUTS
// =========================================================================
function setupGlobalShortcuts() {
  window.addEventListener("keydown", (e) => {
    // 1. Escape closes topmost active modal / widget / overlay cleanly
    if (e.key === "Escape") {
      const reviewBar = document.getElementById("inline-edit-review-bar");
      const modalOrder = [
        { id: "modal-image-lightbox", close: closeImageModal },
        { id: "modal-skill-detail", close: () => document.getElementById("modal-skill-detail")?.classList.add("hidden") },
        { id: "modal-skills-library", close: () => document.getElementById("modal-skills-library")?.classList.add("hidden") },
        { id: "modal-image-studio", close: closeImageStudioModal },
        { id: "modal-context-inspector", close: closeContextInspectorModal },
        { id: "modal-9router", close: closeNineRouterModal },
        { id: "modal-settings", close: closeSettingsModal },
        { id: "modal-command-palette", close: closeCommandPalette },
        { id: "modal-checkpoints", close: closeCheckpointsModal },
        { id: "modal-tasks-drawer", close: () => document.getElementById("modal-tasks-drawer")?.classList.add("hidden") },
        { id: "modal-delete-session", close: closeDeleteSessionModal },
        { id: "modal-rename-session", close: closeRenameSessionModal },
        { id: "modal-open-workspace", close: closeWorkspaceModal },
        { id: "monaco-inline-edit-widget", close: closeInlineEditWidget }
      ];
      for (const m of modalOrder) {
        const el = document.getElementById(m.id);
        if (el && !el.classList.contains("hidden")) {
          e.preventDefault();
          m.close();
          return;
        }
      }
      if (reviewBar && !reviewBar.classList.contains("hidden")) {
        e.preventDefault();
        rejectInlineEdit();
        return;
      }
      document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden"));
      closeThemePacksPopover();
      document.getElementById("popover-local-permissions")?.classList.add("hidden");
      document.getElementById("popover-prompt-snippets")?.classList.add("hidden");
      hideFileContextMenu();
      hideProjectContextMenu();
    }

    // Guard workspace/global shortcuts when a blocking modal overlay is open
    const hasOpenModal = document.querySelector('#modal-image-lightbox:not(.hidden), #confirm-modal-overlay:not(.hidden), #prompt-modal-overlay:not(.hidden), #modal-open-workspace:not(.hidden), #modal-checkpoints:not(.hidden), #modal-tasks-drawer:not(.hidden), #modal-rename-session:not(.hidden), #modal-delete-session:not(.hidden), #modal-skills-library:not(.hidden), #modal-skill-detail:not(.hidden), #modal-image-studio:not(.hidden), #modal-context-inspector:not(.hidden), #modal-settings:not(.hidden), #modal-9router:not(.hidden), #modal-command-palette:not(.hidden)');
    if (hasOpenModal) return;

    // Ctrl+,: Open Unified Studio Settings
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key === ",") {
      e.preventDefault();
      openSettingsModal("general");
      return;
    }

    // Ctrl+Shift+Z: Undo Last Agent Command (outside text inputs/Monaco)
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "z") {
      const activeEl = document.activeElement;
      const isEditable = activeEl && (activeEl.tagName === "INPUT" || activeEl.tagName === "TEXTAREA" || activeEl.closest("#monaco-wrapper"));
      if (!isEditable) {
        e.preventDefault();
        undoAgentCommand(null, document.getElementById("btn-undo-turn"));
        return;
      }
    }

    // Inline edit review bar keyboard accept (Ctrl+Enter)
    const reviewBar = document.getElementById("inline-edit-review-bar");
    if (reviewBar && !reviewBar.classList.contains("hidden") && (e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      acceptInlineEdit();
      return;
    }

    // Ctrl+Shift+P: Command Palette (Commands mode)
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "p") {
      e.preventDefault();
      openCommandPalette(true);
      return;
    }

    // Ctrl+P: Quick Open (Files mode)
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "p") {
      e.preventDefault();
      openCommandPalette(false);
      return;
    }

    // Ctrl+W: Close active Monaco editor tab when on editor tab
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "w") {
      if (appState.activeTab === "editor" && appState.activeTabIndex >= 0) {
        e.preventDefault();
        closeFileTab(appState.activeTabIndex);
        return;
      }
    }

    // Ctrl+Shift+F: Search in Files
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "f") {
      e.preventDefault();
      toggleSidePanel("search", true);
      return;
    }

    // Ctrl+Shift+G: Source Control / Git
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "g") {
      e.preventDefault();
      toggleSidePanel("git", true);
      return;
    }

    // Ctrl+K or Ctrl+I: GemCode In-Editor Inline AI Edit
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && (e.key.toLowerCase() === "k" || e.key.toLowerCase() === "i")) {
      const activeEl = document.activeElement;
      const isPlainInput = activeEl && (activeEl.tagName === "INPUT" || activeEl.tagName === "TEXTAREA" || activeEl.tagName === "SELECT" || activeEl.isContentEditable) && !activeEl.closest("#monaco-wrapper");
      if (!isPlainInput && (appState.activeTab === "editor" || activeEl?.closest("#monaco-wrapper"))) {
        e.preventDefault();
        openInlineEditWidget();
        return;
      }
    }

    // Shift+Alt+F: Format Document
    if (e.shiftKey && e.altKey && e.key.toLowerCase() === "f") {
      e.preventDefault();
      if (appState.monacoEditorInstance) {
        appState.monacoEditorInstance.getAction('editor.action.formatDocument')?.run();
      }
      return;
    }

    // Ctrl+O: Open Workspace
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "o") {
      e.preventDefault();
      openWorkspaceModal();
      return;
    }

    // Ctrl+Shift+N: Create New Project
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "n") {
      e.preventDefault();
      openNewProjectModal();
      return;
    }

    // Ctrl+N: New File (if workspace open) or New Chat Session
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "n") {
      const activeEl = document.activeElement;
      const isEditable = activeEl && (activeEl.tagName === "INPUT" || activeEl.tagName === "TEXTAREA" || activeEl.tagName === "SELECT" || activeEl.isContentEditable) && !activeEl.closest("#monaco-wrapper");
      if (!isEditable) {
        e.preventDefault();
        if (appState.workspace) {
          startInlineCreate('file');
        } else {
          document.getElementById("btn-clear-chat")?.click();
        }
        return;
      }
    }

    // Ctrl+S: Save File
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveCurrentEditorFile();
      return;
    }

    // Ctrl+B: Toggle Primary Sidebar with active indicator + resizer sync
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
      e.preventDefault();
      const panel = document.getElementById("side-panel");
      if (panel) {
        const willHide = !panel.classList.contains("hidden");
        if (willHide) {
          panel.classList.add("hidden");
          document.querySelectorAll(".act-btn").forEach(b => b.classList.remove("active", "text-white"));
          syncResizerVisibility();
          layoutInspectorViews();
        } else {
          toggleSidePanel(appState.activeSidePanel || "projects", true);
        }
      }
      return;
    }

    // Ctrl+`: Toggle Terminal Tab
    if ((e.ctrlKey || e.metaKey) && e.key === "`") {
      e.preventDefault();
      if (appState.activeTab === "terminal") {
        switchTab("editor");
      } else {
        switchTab("terminal");
      }
      return;
    }

    // F1 or Ctrl+?: Open Keyboard Shortcuts
    if (e.key === "F1" || ((e.ctrlKey || e.metaKey) && (e.key === "?" || e.key === "/"))) {
      if (document.activeElement?.tagName !== "TEXTAREA" && document.activeElement?.tagName !== "INPUT") {
        e.preventDefault();
        openSettingsModal("shortcuts");
        return;
      }
    }
  });
}

// =========================================================================
// SEARCH IN FILES (Ctrl+Shift+F)
// =========================================================================
async function performWorkspaceSearch() {
  const queryInp = document.getElementById("search-query-input");
  const patternInp = document.getElementById("search-pattern-input");
  const statsEl = document.getElementById("search-stats");
  const container = document.getElementById("search-results-container");

  if (!queryInp || !container) return;
  const query = queryInp.value.trim();
  if (!query) {
    container.innerHTML = '<div class="text-zinc-500 p-3 italic text-[11px] font-sans">Type query and press Enter to search</div>';
    if (statsEl) statsEl.textContent = "0 results";
    return;
  }

  container.innerHTML = '<div class="text-zinc-500 p-3 italic text-[11px] font-sans flex items-center gap-1.5"><i data-lucide="loader" class="w-3.5 h-3.5 animate-spin"></i> Searching files...</div>';
  safeCreateIcons({ root: container });

  try {
    const file_pattern = patternInp ? patternInp.value.trim() || "*" : "*";
    const caseEl = document.getElementById("search-case-sensitive");
    const regexEl = document.getElementById("search-use-regex");
    const case_sensitive = Boolean(caseEl && caseEl.checked);
    const use_regex = regexEl ? !!regexEl.checked : true;
    const data = await apiJson("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, file_pattern, case_sensitive, use_regex })
    });
    if (!data.success) {
      container.innerHTML = `<div class="text-red-400 p-3 text-[11px] font-sans">Search error: ${escapeHtml(data.error || "Failed to search")}</div>`;
      if (statsEl) statsEl.textContent = "Error";
      return;
    }

    const matches = data.matches || [];
    if (statsEl) {
      statsEl.textContent = `${matches.length} match${matches.length === 1 ? '' : 'es'}${data.engine ? ' (' + data.engine + ')' : ''}`;
    }

    if (matches.length === 0) {
      container.innerHTML = '<div class="text-zinc-500 p-3 italic text-[11px] font-sans">No matches found.</div>';
      return;
    }

    const byFile = {};
    matches.forEach(m => {
      const f = m.file;
      if (!byFile[f]) byFile[f] = [];
      byFile[f].push(m);
    });

    container.innerHTML = "";
    Object.keys(byFile).forEach(filePath => {
      const fileGroup = document.createElement("div");
      fileGroup.className = "mb-2 border-b border-white/[0.08] pb-1";

      const header = document.createElement("div");
      header.className = "px-2 py-1 text-[11px] font-medium text-zinc-300 flex items-center justify-between cursor-pointer hover:bg-white/[0.05] rounded font-sans";
      header.innerHTML = `
        <span class="truncate font-mono text-zinc-200 flex items-center gap-1.5">
          <i data-lucide="file-text" class="w-3 h-3 text-blue-400"></i> ${escapeHtml(filePath)}
        </span>
        <span class="text-[10px] text-zinc-500 font-mono">${byFile[filePath].length}</span>
      `;
      fileGroup.appendChild(header);

      const itemsList = document.createElement("div");
      itemsList.className = "space-y-0.5 mt-0.5";

      byFile[filePath].forEach(m => {
        const lineNum = Math.max(1, parseInt(m.line, 10) || 1);
        const row = document.createElement("div");
        row.className = "search-match-row px-2 py-0.5 text-[11px] font-mono hover:bg-white/[0.06] rounded cursor-pointer flex items-baseline gap-2 text-zinc-400 hover:text-zinc-200 transition";
        row.innerHTML = `
          <span class="text-[10px] text-zinc-500 w-8 flex-shrink-0 text-right">${lineNum}</span>
          <span class="truncate flex-1">${escapeHtml(m.match)}</span>
        `;
        row.onclick = async () => {
          await openFileInEditor(filePath);
          if (appState.monacoEditorInstance) {
            appState.monacoEditorInstance.revealLineInCenter(lineNum);
            appState.monacoEditorInstance.setPosition({ lineNumber: lineNum, column: 1 });
            appState.monacoEditorInstance.focus();
          }
        };
        itemsList.appendChild(row);
      });

      fileGroup.appendChild(itemsList);
      container.appendChild(fileGroup);
    });
    safeCreateIcons({ root: container });

  } catch (err) {
    container.innerHTML = `<div class="text-red-400 p-3 text-[11px] font-sans">Error: ${escapeHtml(err.message)}</div>`;
  }
}

async function executeSearchReplace(dryRun = true) {
  const queryInp = document.getElementById("search-query-input");
  const replaceInp = document.getElementById("search-replace-input");
  const patternInp = document.getElementById("search-pattern-input");
  const caseEl = document.getElementById("search-case-sensitive");
  const regexEl = document.getElementById("search-use-regex");
  const statsEl = document.getElementById("search-stats");
  const container = document.getElementById("search-results-container");
  if (!queryInp || !container) return;

  const query = queryInp.value;
  if (!query) {
    showToast("Masukkan teks yang ingin dicari terlebih dahulu.", "info");
    return;
  }
  const replacement = replaceInp ? replaceInp.value : "";
  const file_pattern = patternInp ? (patternInp.value.trim() || "*") : "*";
  const case_sensitive = Boolean(caseEl && caseEl.checked);
  const use_regex = Boolean(regexEl && regexEl.checked);

  if (!dryRun) {
    const confirmed = await showConfirmDialog({
      title: "Replace Across Workspace",
      message: `Ganti semua kemunculan "${query}" dengan "${replacement}" sesuai filter (${file_pattern})?`,
      confirmText: "Replace All",
      isDanger: true
    });
    if (!confirmed) return;
  }

  container.innerHTML = '<div class="text-zinc-500 p-3 italic text-[11px] font-sans flex items-center gap-1.5"><i data-lucide="loader" class="w-3.5 h-3.5 animate-spin"></i> Processing replace...</div>';
  safeCreateIcons({ root: container });

  try {
    const data = await apiJson("/api/search/replace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, replacement, file_pattern, case_sensitive, use_regex, dry_run: dryRun })
    });
    if (!data.success) {
      container.innerHTML = `<div class="text-red-400 p-3 text-[11px] font-sans">Replace error: ${escapeHtml(data.error || "Failed")}</div>`;
      if (statsEl) statsEl.textContent = "Error";
      return;
    }

    const totalMatches = data.total_matches || 0;
    const files = data.files || [];
    const modeLabel = dryRun ? "Preview" : "Replaced";
    if (statsEl) {
      statsEl.textContent = `${modeLabel}: ${totalMatches} in ${files.length} file${files.length === 1 ? "" : "s"}`;
    }

    if (files.length === 0) {
      container.innerHTML = `<div class="text-zinc-500 p-3 italic text-[11px] font-sans">No matches found for replacement.</div>`;
      return;
    }

    container.innerHTML = "";
    const banner = document.createElement("div");
    banner.className = "ide-card-item px-2.5 py-1.5 mb-2 text-[11px] font-sans flex items-center justify-between";
    banner.innerHTML = `<span>${dryRun ? "Dry-run preview" : "Applied"}: <strong>${totalMatches}</strong> occurrence(s) across <strong>${files.length}</strong> file(s)</span>`;
    container.appendChild(banner);

    files.forEach(item => {
      const row = document.createElement("div");
      row.className = "ide-list-row px-2 py-1 text-[11px] font-mono cursor-pointer flex items-center justify-between gap-2";
      row.innerHTML = `
        <span class="truncate flex items-center gap-1.5"><i data-lucide="file-text" class="w-3 h-3 text-amber-400"></i> ${escapeHtml(item.path)}</span>
        <span class="text-[10px] px-1.5 py-0.5 rounded bg-white/[0.06] flex-shrink-0">${item.count}</span>
      `;
      row.onclick = () => openFileInEditor(item.path);
      container.appendChild(row);
    });
    safeCreateIcons({ root: container });

    if (!dryRun) {
      showToast(`Replaced ${totalMatches} occurrence(s) across ${files.length} file(s).`, "success");
      fetchFileTree();
      const replacedPaths = new Set(files.map(f => String(f.path || "").replace(/\\/g, "/")));
      for (const tab of [...appState.openTabs]) {
        const normTab = String(tab.path || "").replace(/\\/g, "/");
        if (replacedPaths.has(normTab) && typeof reloadOpenFileIfChanged === "function") {
          await reloadOpenFileIfChanged(tab.path);
        }
      }
    }
  } catch (err) {
    container.innerHTML = `<div class="text-red-400 p-3 text-[11px] font-sans">Error: ${escapeHtml(err.message)}</div>`;
  }
}

// =========================================================================
// SOURCE CONTROL / GIT (Ctrl+Shift+G)
// =========================================================================
async function fetchGitBranches() {
  const selectEl = document.getElementById("git-branch-select");
  if (!selectEl) return;
  try {
    const data = await apiJson("/api/git/branches");
    if (!data.success || !data.is_git) {
      selectEl.innerHTML = '<option value="">no branches</option>';
      return;
    }
    const branches = Array.isArray(data.branches) ? data.branches : [];
    const current = data.current || "";
    selectEl.innerHTML = "";
    if (branches.length === 0 && current) {
      branches.push(current);
    }
    branches.forEach(b => {
      const opt = document.createElement("option");
      opt.value = b;
      opt.textContent = b;
      if (b === current) opt.selected = true;
      selectEl.appendChild(opt);
    });
  } catch (err) {
    console.error("Failed to fetch git branches:", err);
  }
}

async function checkoutGitBranch(branch, create = false) {
  try {
    const data = await apiJson("/api/git/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ branch, create })
    });
    if (data.success) {
      appState.gitBranch = data.branch || branch;
      const statusBranch = document.getElementById("status-branch-name");
      if (statusBranch) statusBranch.textContent = appState.gitBranch;
      showToast(`${create ? "Created & switched to" : "Switched to"} branch '${appState.gitBranch}'`, "success");
      await fetchGitStatus();
      fetchFileTree();
      for (const tab of [...appState.openTabs]) {
        if (!tab.isDirty) {
          await reloadOpenFileIfChanged(tab.path);
        }
      }
    } else {
      showToast(`Git checkout failed: ${data.error || "Unknown error"}`, "error");
      await fetchGitBranches();
    }
  } catch (err) {
    showToast(`Git checkout error: ${err.message}`, "error");
    await fetchGitBranches();
  }
}

async function discardGitFile(filePath) {
  const confirmed = await showConfirmDialog({
    title: "Discard Working Changes",
    message: `Buang semua perubahan yang belum di-commit pada '${filePath}'? Aksi ini tidak bisa dibatalkan.`,
    confirmText: "Discard File",
    isDanger: true
  });
  if (!confirmed) return;
  try {
    const data = await apiJson("/api/git/discard", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file: filePath })
    });
    if (data.success) {
      showToast(`Discarded changes in '${filePath}'`, "success");
      await fetchGitStatus();
      fetchFileTree();
      if (appState.currentFile && appState.currentFile.replace(/\\/g, "/") === filePath.replace(/\\/g, "/")) {
        openFileInEditor(appState.currentFile);
      }
    } else {
      showToast(`Discard failed: ${data.error || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Discard error: ${err.message}`, "error");
  }
}

async function stageGitFile(filePath, all = false) {
  try {
    const data = await apiJson("/api/git/stage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(all ? { all: true } : { file: filePath })
    });
    if (data.success) {
      await fetchGitStatus();
    } else {
      showToast(`Stage failed: ${data.error || data.output || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Stage error: ${err.message}`, "error");
  }
}

async function unstageGitFile(filePath, all = false) {
  try {
    const data = await apiJson("/api/git/unstage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(all ? { all: true } : { file: filePath })
    });
    if (data.success) {
      await fetchGitStatus();
    } else {
      showToast(`Unstage failed: ${data.error || data.output || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Unstage error: ${err.message}`, "error");
  }
}

async function syncGitRepo(action) {
  try {
    showToast(`Running git ${action}...`, "info");
    const data = await apiJson("/api/git/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action })
    });
    if (data.success) {
      showToast(`git ${action} completed`, "success");
      await fetchGitStatus();
      fetchFileTree();
    } else {
      showToast(`git ${action} failed: ${data.error || data.output || "Error"}`, "error");
    }
  } catch (err) {
    showToast(`git ${action} error: ${err.message}`, "error");
  }
}

async function fetchGitStatus() {
  const branchEl = document.getElementById("git-panel-branch");
  const notInitBox = document.getElementById("git-not-init-box");
  const activeBox = document.getElementById("git-active-box");
  const changesCountEl = document.getElementById("git-changes-count");
  const filesListEl = document.getElementById("git-files-list");
  const stagedSectionEl = document.getElementById("git-staged-section");
  const stagedCountEl = document.getElementById("git-staged-count");
  const stagedListEl = document.getElementById("git-staged-list");
  const aheadBehindPill = document.getElementById("git-ahead-behind-pill");

  try {
    const data = await apiJson("/api/git/status");

    if (!data.success || !data.is_git) {
      if (branchEl) branchEl.textContent = "no git repo";
      if (notInitBox) notInitBox.classList.remove("hidden");
      if (activeBox) activeBox.classList.add("hidden");
      const gitBadge = document.getElementById("git-status-badge");
      if (gitBadge) gitBadge.classList.add("hidden");
      return;
    }

    if (notInitBox) notInitBox.classList.add("hidden");
    if (activeBox) activeBox.classList.remove("hidden");
    if (branchEl) branchEl.textContent = data.branch || "main";
    fetchGitBranches();

    if (aheadBehindPill) {
      const ahead = Number(data.ahead || 0);
      const behind = Number(data.behind || 0);
      if (ahead > 0 || behind > 0) {
        aheadBehindPill.classList.remove("hidden");
        aheadBehindPill.textContent = `${ahead}↑ ${behind}↓`;
      } else {
        aheadBehindPill.classList.add("hidden");
      }
    }

    const files = data.files || [];
    const stagedFiles = Array.isArray(data.staged) ? data.staged : [];
    const unstagedFiles = Array.isArray(data.unstaged) ? data.unstaged : files;
    if (changesCountEl) changesCountEl.textContent = unstagedFiles.length;

    const gitBadge = document.getElementById("git-status-badge");
    if (gitBadge) {
      if (files.length > 0) {
        gitBadge.classList.remove("hidden");
        gitBadge.textContent = files.length;
      } else {
        gitBadge.classList.add("hidden");
      }
    }

    if (stagedSectionEl && stagedListEl) {
      if (stagedFiles.length > 0) {
        stagedSectionEl.classList.remove("hidden");
        if (stagedCountEl) stagedCountEl.textContent = stagedFiles.length;
        stagedListEl.innerHTML = "";
        stagedFiles.forEach(f => {
          const row = document.createElement("div");
          row.className = "git-file-row flex items-center justify-between gap-1.5 px-2 py-1 hover:bg-white/[0.05] rounded cursor-pointer text-xs group transition";
          const statusClass = f.status === 'M' ? 'git-badge-M' : (f.status === 'A' ? 'git-badge-A' : (f.status === 'D' ? 'git-badge-D' : 'git-badge-U'));
          row.innerHTML = `
            <span class="truncate font-mono text-zinc-300 group-hover:text-white flex-1">${escapeHtml(f.path)}</span>
            <button type="button" class="git-unstage-btn opacity-0 group-hover:opacity-100 px-1 text-zinc-400 hover:text-amber-300 rounded transition flex-shrink-0" title="Unstage file">-</button>
            <span class="git-badge ${statusClass} text-[10px] font-mono px-1 rounded flex-shrink-0">${f.status}</span>
          `;
          row.onclick = () => openGitDiff(f.path, true);
          const unstageBtn = row.querySelector(".git-unstage-btn");
          if (unstageBtn) {
            unstageBtn.onclick = (ev) => {
              ev.stopPropagation();
              unstageGitFile(f.path, false);
            };
          }
          stagedListEl.appendChild(row);
        });
      } else {
        stagedSectionEl.classList.add("hidden");
        if (stagedCountEl) stagedCountEl.textContent = "0";
        stagedListEl.innerHTML = "";
      }
    }

    if (!filesListEl) return;
    if (unstagedFiles.length === 0) {
      filesListEl.innerHTML = '<div class="text-zinc-500 p-3 italic text-[11px] text-center font-sans">No unstaged changes in working tree</div>';
      return;
    }

    filesListEl.innerHTML = "";
    unstagedFiles.forEach(f => {
      const row = document.createElement("div");
      row.className = "git-file-row flex items-center justify-between gap-1.5 px-2 py-1 hover:bg-white/[0.05] rounded cursor-pointer text-xs group transition";
      const statusClass = f.status === 'M' ? 'git-badge-M' : (f.status === 'A' ? 'git-badge-A' : (f.status === 'D' ? 'git-badge-D' : 'git-badge-U'));
      row.innerHTML = `
        <span class="truncate font-mono text-zinc-300 group-hover:text-white flex-1">${escapeHtml(f.path)}</span>
        <button type="button" class="git-stage-btn opacity-0 group-hover:opacity-100 px-1 text-zinc-400 hover:text-emerald-300 rounded transition flex-shrink-0" title="Stage file">+</button>
        <button type="button" class="git-discard-btn opacity-0 group-hover:opacity-100 p-0.5 text-zinc-500 hover:text-red-400 rounded transition flex-shrink-0" title="Discard changes">
          <i data-lucide="rotate-ccw" class="w-3 h-3"></i>
        </button>
        <span class="git-badge ${statusClass} text-[10px] font-mono px-1 rounded flex-shrink-0">${f.status}</span>
      `;
      row.onclick = () => openGitDiff(f.path, false);
      const stageBtn = row.querySelector(".git-stage-btn");
      if (stageBtn) {
        stageBtn.onclick = (ev) => {
          ev.stopPropagation();
          stageGitFile(f.path, false);
        };
      }
      const discardBtn = row.querySelector(".git-discard-btn");
      if (discardBtn) {
        discardBtn.onclick = (ev) => {
          ev.stopPropagation();
          discardGitFile(f.path);
        };
      }
      filesListEl.appendChild(row);
    });
    safeCreateIcons({ root: filesListEl });

  } catch (err) {
    console.error("Failed to fetch git status:", err);
  }
}

async function initGitRepo() {
  try {
    const data = await apiJson("/api/git/init", { method: "POST" });
    if (data.success) {
      showToast("Git repository initialized successfully!", "success");
      fetchGitStatus();
    } else {
      showToast(`Git init failed: ${data.error}`, "error");
    }
  } catch (err) {
    showToast(`Git init error: ${err.message}`, "error");
  }
}

async function openGitDiff(filePath, staged = false) {
  try {
    const data = await apiJson("/api/git/diff", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file: filePath, staged: !!staged })
    });
    if (!data.success) {
      showToast(`Diff error: ${data.error}`, "error");
      return;
    }

    switchTab("artifacts");
    const titleEl = document.getElementById("artifact-title");
    if (titleEl) titleEl.textContent = `Git ${staged ? "Staged " : ""}Diff: ${filePath || "Workspace"}`;

    await ensureMonacoLoaded();
    const diffWrapper = document.getElementById("monaco-diff-wrapper");
    const contentView = document.getElementById("artifact-content-view");
    if (appState.monacoDiffEditorInstance && diffWrapper) {
      diffWrapper.classList.remove("hidden");
      if (contentView) contentView.classList.add("hidden");
      setDiffEditorModels(data.original || "", data.modified || "", getMonacoLanguage(filePath));
      setTimeout(() => appState.monacoDiffEditorInstance?.layout(), 50);
    } else if (contentView) {
      if (diffWrapper) diffWrapper.classList.add("hidden");
      contentView.classList.remove("hidden");
      renderDiff(data.diff || "", contentView);
    }

    const btnAccept = document.getElementById("btn-accept-diff");
    const btnReject = document.getElementById("btn-reject-diff");
    if (btnAccept) btnAccept.classList.add("hidden");
    if (btnReject) btnReject.classList.add("hidden");

  } catch (err) {
    showToast(`Failed to open git diff: ${err.message}`, "error");
  }
}

async function generateAiCommitMessage() {
  const btn = document.getElementById("btn-ai-gen-commit");
  const inp = document.getElementById("git-commit-msg-input");
  if (!inp) return;

  const originalText = btn ? btn.innerHTML : "";
  if (btn) btn.innerHTML = '<i data-lucide="loader" class="w-3 h-3 animate-spin"></i> Generating...';
  if (btn) safeCreateIcons({ root: btn });

  try {
    const data = await apiJson("/api/git/ai-commit-msg", { method: "POST" });
    const commitMsg = data.commit_message || data.message || "";
    if (data.success && commitMsg) {
      inp.value = commitMsg;
      inp.focus();
      showToast("AI Commit Message generated!", "success");
    } else {
      showToast(data.error || "No changes to generate commit message for.", "info");
    }
  } catch (err) {
    showToast(`AI Commit error: ${err.message}`, "error");
  } finally {
    if (btn) {
      btn.innerHTML = originalText;
      safeCreateIcons({ root: btn });
    }
  }
}

async function submitGitCommit() {
  const inp = document.getElementById("git-commit-msg-input");
  if (!inp) return;
  const message = inp.value.trim();
  if (!message) {
    showToast("Please enter a commit message.", "warning");
    inp.focus();
    return;
  }

  try {
    const data = await apiJson("/api/git/commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message })
    });
    if (data.success) {
      inp.value = "";
      showToast("Changes committed successfully!", "success");
      fetchGitStatus();
    } else {
      showToast(`Commit failed: ${data.error}`, "error");
    }
  } catch (err) {
    showToast(`Commit error: ${err.message}`, "error");
  }
}

// =========================================================================
// CUSTOM WORKSPACE RULES (.gemini/rules.md)
// =========================================================================
async function fetchProjectMemory() {
  const memEl = document.getElementById("memory-content-input");
  if (!memEl) return;
  try {
    const data = await apiJson("/api/memory");
    if (data && data.success) {
      memEl.value = data.memory || "";
    }
  } catch (err) {
    console.error("Failed to fetch project memory:", err);
  }
}

async function saveProjectMemory() {
  const memEl = document.getElementById("memory-content-input");
  if (!memEl) return;
  try {
    const data = await apiJson("/api/memory", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content: memEl.value })
    });
    if (data && data.success) {
      showToast("Project memory saved into .gemini/project_memory.md", "success");
    } else {
      showToast(`Failed to save memory: ${data?.error || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Error saving memory: ${err.message}`, "error");
  }
}

async function fetchRules() {
  const textarea = document.getElementById("rules-content-input");
  if (!textarea) return;
  try {
    const data = await apiJson("/api/rules");
    if (data.success) {
      textarea.value = data.rules !== undefined ? (data.rules || "") : (data.content || "");
    }
  } catch (err) {
    console.error("Failed to fetch rules:", err);
  }
  fetchProjectMemory();
}

async function saveRules() {
  const textarea = document.getElementById("rules-content-input");
  if (!textarea) return;
  const rules = textarea.value;
  try {
    const data = await apiJson("/api/rules", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rules, content: rules })
    });
    if (data.success) {
      showToast("Workspace rules saved into .gemini/rules.md", "success");
    } else {
      showToast(`Failed to save rules: ${data.error}`, "error");
    }
  } catch (err) {
    showToast(`Error saving rules: ${err.message}`, "error");
  }
}

// =========================================================================
// FEATURE 1: GEMCODE IN-EDITOR INLINE AI ASSISTANT (Ctrl+K / Ctrl+I)
// =========================================================================
let inlineEditPreviousContent = "";
let inlineEditRange = null;
let inlineEditInsertedRange = null;

function openInlineEditWidget() {
  switchTab("editor");
  const widget = document.getElementById("monaco-inline-edit-widget");
  const input = document.getElementById("inline-edit-input");
  if (!widget) return;

  if (appState.monacoEditorInstance) {
    const model = appState.monacoEditorInstance.getModel();
    const selection = appState.monacoEditorInstance.getSelection();
    if (model && selection && !selection.isEmpty()) {
      inlineEditRange = selection;
      inlineEditPreviousContent = model.getValueInRange(selection);
    } else if (model) {
      inlineEditRange = null;
      inlineEditPreviousContent = model.getValue();
    } else {
      inlineEditRange = null;
      inlineEditPreviousContent = "";
    }
    inlineEditInsertedRange = null;
  }

  // Hide selection action pill if open
  const pill = document.getElementById("monaco-selection-action-pill");
  if (pill) pill.classList.add("hidden");

  widget.classList.remove("hidden");
  if (input) {
    input.value = "";
    setTimeout(() => input.focus(), 50);
  }
}

function closeInlineEditWidget() {
  const widget = document.getElementById("monaco-inline-edit-widget");
  if (widget) widget.classList.add("hidden");
  const reviewBar = document.getElementById("inline-edit-review-bar");
  if (reviewBar) reviewBar.classList.add("hidden");
  clearInlineDiffDecorations();
}

function clearInlineDiffDecorations() {
  if (appState.monacoEditorInstance && appState.inlineDiffDecorations && appState.inlineDiffDecorations.length) {
    try {
      appState.inlineDiffDecorations = appState.monacoEditorInstance.deltaDecorations(appState.inlineDiffDecorations, []);
    } catch (e) {}
    appState.inlineDiffDecorations = [];
  }
}

async function submitInlineEdit() {
  const input = document.getElementById("inline-edit-input");
  const widget = document.getElementById("monaco-inline-edit-widget");
  const reviewBar = document.getElementById("inline-edit-review-bar");
  if (!input) return;
  const instruction = input.value.trim();
  if (!instruction) return;

  const codeToEdit = inlineEditPreviousContent;
  const file_path = appState.currentFile || "snippet";

  input.disabled = true;
  const btnSubmit = document.getElementById("btn-submit-inline-edit");
  const origBtnText = btnSubmit ? btnSubmit.innerHTML : "";
  if (btnSubmit) btnSubmit.innerHTML = '<i data-lucide="loader" class="w-3.5 h-3.5 animate-spin"></i>';
  if (btnSubmit) safeCreateIcons({ root: btnSubmit });

  try {
    const data = await apiJson("/api/agent/inline-edit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction, code: codeToEdit, file_path })
    });
    if (data.success && data.edited_code) {
      if (appState.monacoEditorInstance) {
        clearInlineDiffDecorations();
        const startLine = inlineEditRange ? inlineEditRange.startLineNumber : 1;
        const startCol = inlineEditRange ? inlineEditRange.startColumn : 1;
        const editLines = data.edited_code.split('\n');
        const newLinesCount = editLines.length;
        const endLine = startLine + newLinesCount - 1;
        const endCol = newLinesCount === 1
          ? startCol + editLines[0].length
          : editLines[editLines.length - 1].length + 1;

        if (inlineEditRange && typeof monaco !== "undefined") {
          appState.monacoEditorInstance.executeEdits("inline-edit", [{
            range: inlineEditRange,
            text: data.edited_code,
            forceMoveMarkers: true
          }]);
          inlineEditInsertedRange = new monaco.Range(startLine, startCol, endLine, endCol);
        } else {
          inlineEditInsertedRange = null;
          appState.monacoEditorInstance.setValue(data.edited_code);
        }

        // Apply visual Monaco inline diff decorations (green background + gutter stripe)
        if (typeof monaco !== "undefined") {
          appState.inlineDiffDecorations = appState.monacoEditorInstance.deltaDecorations([], [{
            range: new monaco.Range(startLine, 1, endLine, 1),
            options: {
              isWholeLine: true,
              className: 'monaco-inline-diff-inserted',
              linesDecorationsClassName: 'monaco-inline-diff-gutter-add'
            }
          }]);
        }
      }

      if (widget) widget.classList.add("hidden");
      if (reviewBar) {
        const statusEl = document.getElementById("inline-edit-review-status");
        if (statusEl) {
          const lineCount = data.edited_code.split('\n').length;
          statusEl.textContent = `Reviewing Inline Changes (${lineCount} lines) • Ctrl+Enter to Accept`;
        }
        reviewBar.classList.remove("hidden");
      }
      showToast("Inline AI edit applied! Review and accept (Ctrl+Enter) or reject (Esc).", "info");
    } else {
      showToast(data.error || "Failed to generate inline edit.", "error");
    }
  } catch (err) {
    showToast(`Inline edit error: ${err.message}`, "error");
  } finally {
    input.disabled = false;
    if (btnSubmit) {
      btnSubmit.innerHTML = origBtnText;
      safeCreateIcons({ root: btnSubmit });
    }
  }
}

function acceptInlineEdit() {
  const reviewBar = document.getElementById("inline-edit-review-bar");
  if (reviewBar) reviewBar.classList.add("hidden");
  clearInlineDiffDecorations();
  saveCurrentEditorFile();
  requestDiagnosticsForCurrentFile(true);
  showToast("Inline edits accepted and saved!", "success");
}

function rejectInlineEdit() {
  const reviewBar = document.getElementById("inline-edit-review-bar");
  if (reviewBar) reviewBar.classList.add("hidden");
  clearInlineDiffDecorations();
  if (appState.monacoEditorInstance && typeof inlineEditPreviousContent === "string") {
    if (inlineEditInsertedRange) {
      appState.monacoEditorInstance.executeEdits("inline-edit-reject", [{
        range: inlineEditInsertedRange,
        text: inlineEditPreviousContent,
        forceMoveMarkers: true
      }]);
    } else if (!inlineEditRange) {
      appState.monacoEditorInstance.setValue(inlineEditPreviousContent);
    }
    inlineEditInsertedRange = null;
    inlineEditRange = null;
  }
  requestDiagnosticsForCurrentFile(true);
  showToast("Inline edit reverted.", "info");
}

function explainSelectedCode() {
  if (!appState.monacoEditorInstance) return;
  const selection = appState.monacoEditorInstance.getSelection();
  const code = selection && !selection.isEmpty()
    ? appState.monacoEditorInstance.getModel().getValueInRange(selection)
    : appState.monacoEditorInstance.getValue();
  if (!code || !code.trim()) {
    showToast("No code selected to explain.", "info");
    return;
  }
  const chatInput = document.getElementById("chat-input");
  if (chatInput) {
    chatInput.value = `/explain Please explain this code excerpt from ${appState.currentFile || 'editor'}:\n\n\`\`\`\n${code}\n\`\`\``;
    chatInput.focus();
    const btnSend = document.getElementById("btn-send-chat");
    if (btnSend) btnSend.click();
  }
}

function testSelectedCode() {
  if (!appState.monacoEditorInstance) return;
  const selection = appState.monacoEditorInstance.getSelection();
  const code = selection && !selection.isEmpty()
    ? appState.monacoEditorInstance.getModel().getValueInRange(selection)
    : appState.monacoEditorInstance.getValue();
  if (!code || !code.trim()) {
    showToast("No code selected to test.", "info");
    return;
  }
  const chatInput = document.getElementById("chat-input");
  if (chatInput) {
    chatInput.value = `/repair Write and execute comprehensive unit tests for this code from ${appState.currentFile || 'editor'}:\n\n\`\`\`\n${code}\n\`\`\``;
    chatInput.focus();
    const btnSend = document.getElementById("btn-send-chat");
    if (btnSend) btnSend.click();
  }
}

// =========================================================================
// FEATURE 2: LIVE LSP & BACKGROUND SYNTAX DIAGNOSTICS ("PROBLEMS" PANE)
// =========================================================================
async function requestDiagnosticsForCurrentFile(force = false) {
  const filePath = appState.currentFile;
  if (!filePath) return;
  const ext = filePath.split('.').pop().toLowerCase();
  const supported = ["py", "pyw", "json", "js", "jsx", "mjs", "cjs", "ts", "tsx", "c", "cpp", "cc", "h", "hpp"];
  if (!supported.includes(ext) && !force) return;

  let content = "";
  if (appState.monacoEditorInstance) {
    content = appState.monacoEditorInstance.getValue();
  }

  try {
    const data = await apiJson("/api/diagnostics/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file_path: filePath, content: content })
    });
    if (data.success) {
      appState.diagnostics = data.diagnostics || [];
      appState.diagnosticsFile = filePath;
      updateDiagnosticsUI();
    }
  } catch (err) {
    console.warn("Diagnostics check error:", err);
  }
}

function updateDiagnosticsUI() {
  const diags = appState.diagnostics || [];
  const count = diags.length;

  // 1. Monaco Editor Markers (squiggly underlines & hover tooltips)
  if (appState.monacoEditorInstance && typeof monaco !== "undefined") {
    const model = appState.monacoEditorInstance.getModel();
    if (model) {
      const markers = diags.map(d => ({
        severity: d.severity === "error" ? monaco.MarkerSeverity.Error : monaco.MarkerSeverity.Warning,
        startLineNumber: d.line,
        startColumn: d.column || 1,
        endLineNumber: d.endLine || d.line,
        endColumn: d.endColumn || ((d.column || 1) + 4),
        message: d.message,
        source: d.source || "Gemini Linter"
      }));
      monaco.editor.setModelMarkers(model, "gemini-diagnostics", markers);
    }
  }

  // 2. Tab Badge
  const tabBadge = document.getElementById("problems-count-badge");
  if (tabBadge) {
    tabBadge.textContent = count;
    if (count > 0) {
      tabBadge.classList.remove("hidden");
    } else {
      tabBadge.classList.add("hidden");
    }
  }

  // 3. Footer Status Pill
  const statusLabel = document.getElementById("status-problems-label");
  const statusIconWrap = document.getElementById("status-problems-icon-wrap");
  if (statusLabel) {
    statusLabel.textContent = `${count} Problem${count === 1 ? '' : 's'}`;
    statusLabel.className = count > 0 ? "text-rose-400 font-semibold" : "text-zinc-400";
  }
  if (statusIconWrap) {
    if (count > 0) {
      setLucideIcon(statusIconWrap, "alert-circle", "w-3 h-3 text-rose-500 animate-pulse");
    } else {
      setLucideIcon(statusIconWrap, "check-circle-2", "w-3 h-3 text-emerald-400");
    }
  }

  // 4. Summary Text
  const summaryText = document.getElementById("problems-summary-text");
  if (summaryText) {
    summaryText.textContent = `${count} problem${count === 1 ? '' : 's'} in ${appState.diagnosticsFile || 'file'}`;
  }

  // 5. Render problem cards in Problems pane
  renderDiagnosticsList();
}

function renderDiagnosticsList() {
  const container = document.getElementById("problems-list-container");
  if (!container) return;
  const diags = appState.diagnostics || [];
  const file = appState.diagnosticsFile || appState.currentFile || "Current File";

  if (diags.length === 0) {
    container.innerHTML = `
      <div class="h-full flex flex-col items-center justify-center text-center p-8 select-none my-auto">
        <div class="w-10 h-10 rounded-xl matte-card flex items-center justify-center text-emerald-400 mb-3">
          <i data-lucide="check-circle-2" class="w-5 h-5"></i>
        </div>
        <h3 class="text-xs font-semibold mb-1">No Syntax or Compiler Errors</h3>
        <p class="text-[11px] text-zinc-400 max-w-xs font-mono">${escapeHtml(file)} passed clean syntax verification.</p>
      </div>
    `;
    safeCreateIcons({ root: container });
    return;
  }

  container.innerHTML = diags.map((d, idx) => {
    const isError = d.severity === "error";
    const lineNum = Math.max(1, parseInt(d.line, 10) || 1);
    const colNum = Math.max(1, parseInt(d.column, 10) || 1);
    const safeIdx = Math.max(0, parseInt(idx, 10) || 0);
    return `
      <div class="problem-card ${isError ? 'error' : 'warning'} flex items-start justify-between gap-3 group" data-line="${lineNum}" data-col="${colNum}">
        <div class="flex items-start gap-2.5 min-w-0 flex-1">
          <i data-lucide="${isError ? 'alert-circle' : 'alert-triangle'}" class="w-4 h-4 ${isError ? 'text-rose-400' : 'text-amber-400'} flex-shrink-0 mt-0.5"></i>
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2 mb-1">
              <span class="text-xs font-mono font-semibold ${isError ? 'text-rose-400' : 'text-amber-400'}">${escapeHtml(d.source || 'Linter')}</span>
              <span class="text-[10px] font-mono text-zinc-400 matte-inset-well px-1.5 py-0.2 rounded border border-white/[0.08]">Line ${lineNum}, Col ${colNum}</span>
              ${d.code ? `<span class="text-[9px] font-mono text-zinc-400">${escapeHtml(d.code)}</span>` : ''}
            </div>
            <div class="text-xs font-sans leading-relaxed select-text">${escapeHtml(d.message)}</div>
          </div>
        </div>
        <button type="button" class="btn-autofix-diag matte-btn-secondary px-2 py-1 text-[10px] font-mono flex items-center gap-1 flex-shrink-0" data-diag-idx="${safeIdx}" title="Auto-Fix with Gemini">
          <i data-lucide="sparkles" class="w-3 h-3 text-sky-400"></i>
          <span>Fix</span>
        </button>
      </div>
    `;
  }).join("");

  container.querySelectorAll(".problem-card[data-line]").forEach(card => {
    card.onclick = () => jumpToProblem(parseInt(card.dataset.line, 10) || 1, parseInt(card.dataset.col, 10) || 1);
  });
  container.querySelectorAll(".btn-autofix-diag[data-diag-idx]").forEach(btn => {
    btn.onclick = (e) => {
      e.stopPropagation();
      autoFixDiagnostic(parseInt(btn.dataset.diagIdx, 10) || 0);
    };
  });

  safeCreateIcons({ root: container });
}

async function jumpToProblem(line, col) {
  const safeLine = Math.max(1, parseInt(line, 10) || 1);
  const safeCol = Math.max(1, parseInt(col, 10) || 1);
  if (appState.diagnosticsFile && appState.currentFile !== appState.diagnosticsFile) {
    await openFileInEditor(appState.diagnosticsFile, true);
  } else {
    switchTab("editor");
    await ensureMonacoLoaded();
  }
  if (appState.monacoEditorInstance) {
    appState.monacoEditorInstance.revealLineInCenter(safeLine);
    appState.monacoEditorInstance.setPosition({ lineNumber: safeLine, column: safeCol });
    appState.monacoEditorInstance.focus();
  }
}

async function autoFixDiagnostic(idx) {
  const diags = appState.diagnostics || [];
  const diag = diags[idx];
  if (!diag) return;

  const file = appState.diagnosticsFile || appState.currentFile;
  if (file && appState.currentFile !== file) {
    await openFileInEditor(file, true);
  }
  const fb = document.getElementById("monaco-fallback-editor");
  let content = "";
  if (appState.monacoEditorInstance) {
    content = appState.monacoEditorInstance.getValue();
  } else if (fb) {
    content = fb.value;
  }

  showToast(`Auto-fixing line ${diag.line} with Gemini...`, "info");

  try {
    const data = await apiJson("/api/diagnostics/autofix", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        file_path: file,
        line: diag.line,
        message: diag.message,
        content: content
      })
    });
    if (data.success && data.fixed_code) {
      if (appState.monacoEditorInstance) {
        appState.monacoEditorInstance.setValue(data.fixed_code);
        await saveCurrentEditorFile();
      } else if (fb) {
        fb.value = data.fixed_code;
        await saveCurrentEditorFile();
      }
      appState.diagnostics = data.diagnostics || [];
      updateDiagnosticsUI();
      showToast(`Diagnostic resolved! ${data.remaining_errors} errors remaining.`, "success");
    } else {
      showToast(data.error || "Auto-fix was unable to resolve the diagnostic.", "error");
    }
  } catch (err) {
    showToast(`Auto-fix error: ${err.message}`, "error");
  }
}

const SETTINGS_TAB_META = {
  general: { title: "General", subtitle: "Workspace, session safeguards, execution loop, and custom instructions." },
  application: { title: "Application", subtitle: "API transport endpoints, network proxy, CLI gateway, and reset controls." },
  appearance: { title: "Appearance", subtitle: "Configure theme, contrast, typography, step density, and editor preferences." },
  shortcuts: { title: "Shortcuts", subtitle: "Keyboard shortcuts across GemCode workspace, chat, and editor." },
  notifications: { title: "Notifications", subtitle: "Configure audio chime and background desktop completion alerts." },
  models: { title: "Models & Quota", subtitle: "Provider engine, thinking budget, multi-key pool, and live health probes." }
};

const THEME_PACKS = [
  { id: "obsidian", name: "Obsidian", desc: "Carbon charcoal & steel blue", isLight: false, colors: ["#0b0d10", "#151920", "#4b83f2", "#e6eaf0"] },
  { id: "daylight", name: "Daylight", desc: "Architectural light studio", isLight: true, colors: ["#f8f9fa", "#ffffff", "#2563eb", "#111318"] },
  { id: "aloevera", name: "Aloevera", desc: "Botanical dark slate-sage", isLight: false, colors: ["#0d1210", "#17201c", "#5fa882", "#e4ede8"] },
  { id: "soft-dream", name: "Soft Dream", desc: "Muted lavender-stone light", isLight: true, colors: ["#f4f2f7", "#faf9fc", "#5c5470", "#2a2536"] },
  { id: "vice-nocturne", name: "Vice Nocturne", desc: "Twilight slate & coral", isLight: false, colors: ["#110e14", "#1d1822", "#d97757", "#3e9b9b"] },
  { id: "kyoto-ink", name: "Kyoto Ink", desc: "Ink-night & vermilion", isLight: false, colors: ["#101218", "#1b1f29", "#c85a4b", "#ece6da"] },
  { id: "neo-cyan", name: "Neo Cyan", desc: "Ice white & cerulean", isLight: true, colors: ["#f5f8fb", "#ffffff", "#0077cc", "#0f1e2e"] },
  { id: "midnight-ink", name: "Midnight Ink", desc: "Indigo-black & cobalt", isLight: false, colors: ["#0a0d14", "#141b29", "#4c7cf3", "#e4eaf5"] },
  { id: "paper-warm", name: "Paper Warm", desc: "Editorial cream & terracotta", isLight: true, colors: ["#f6f3ec", "#fcfbf8", "#b4532a", "#23201c"] },
  { id: "nord-frost", name: "Nord Frost", desc: "Arctic slate & frost cyan", isLight: false, colors: ["#1e222a", "#2a303c", "#88c0d0", "#eceff4"] },
  { id: "espresso", name: "Espresso", desc: "Dark roast & brass-amber", isLight: false, colors: ["#14110f", "#211c19", "#c99a5b", "#efe9e4"] },
  { id: "high-contrast", name: "High Contrast", desc: "Pure black & crisp white", isLight: false, colors: ["#000000", "#0c0c0c", "#f59e0b", "#ffffff"] }
];

function getThemePackById(themeId) {
  return THEME_PACKS.find((p) => p.id === themeId) || null;
}

function closeThemePacksPopover() {
  const pop = document.getElementById("popover-theme-packs");
  const btn = document.getElementById("btn-header-theme");
  if (pop) pop.classList.add("hidden");
  if (btn) btn.setAttribute("aria-expanded", "false");
}

function renderThemePackControls() {
  const activeId = document.documentElement.getAttribute("data-theme") || localStorage.getItem("gemcode_theme_pack") || "obsidian";
  const pop = document.getElementById("popover-theme-packs");
  if (pop) {
    const itemsHtml = THEME_PACKS.map((p) => {
      const swatches = p.colors.map((c) => `<span style="background:${c}"></span>`).join("");
      const activeCls = p.id === activeId ? "active" : "";
      return `<button type="button" class="theme-popover-item ${activeCls}" data-theme-pack="${escapeHtml(p.id)}" role="menuitemradio" aria-checked="${p.id === activeId ? "true" : "false"}">
        <span class="truncate">${escapeHtml(p.name)}</span>
        <span class="theme-swatch-mini" aria-hidden="true">${swatches}</span>
      </button>`;
    }).join("");
    pop.innerHTML = `<div class="theme-popover-hdr"><span>Theme Packs (12)</span><span class="font-mono text-[9.5px] opacity-60">${escapeHtml(activeId)}</span></div>${itemsHtml}`;
    pop.querySelectorAll("[data-theme-pack]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        applyThemePack(btn.getAttribute("data-theme-pack") || "obsidian", true);
        closeThemePacksPopover();
      });
    });
  }

  const grid = document.getElementById("theme-pack-grid");
  if (grid) {
    grid.innerHTML = THEME_PACKS.map((p) => {
      const swatches = p.colors.map((c) => `<span style="background:${c}"></span>`).join("");
      const activeCls = p.id === activeId ? "active" : "";
      const modeTag = p.isLight ? "LIGHT" : "DARK";
      return `<button type="button" class="theme-pack-card ${activeCls}" data-theme-pack="${escapeHtml(p.id)}" aria-pressed="${p.id === activeId ? "true" : "false"}">
        <div class="theme-swatch-row" aria-hidden="true">${swatches}</div>
        <div class="flex items-center justify-between gap-1 w-full">
          <span class="text-[11.5px] font-medium truncate">${escapeHtml(p.name)}</span>
          <span class="font-mono text-[9px] text-zinc-400">${modeTag}</span>
        </div>
        <span class="text-[10px] text-zinc-400 truncate w-full">${escapeHtml(p.desc)}</span>
      </button>`;
    }).join("");
    grid.querySelectorAll("[data-theme-pack]").forEach((btn) => {
      btn.addEventListener("click", () => {
        applyThemePack(btn.getAttribute("data-theme-pack") || "obsidian", true);
      });
    });
  }
}

async function applyThemePack(themeId, persist = true) {
  const pack = getThemePackById(themeId) || THEME_PACKS[0];
  const modeVal = pack.isLight ? "light" : "dark";
  try {
    localStorage.setItem("gemcode_theme_pack", pack.id);
    localStorage.setItem("gemcode_theme", modeVal);
    localStorage.setItem(pack.isLight ? "gemcode_last_light_pack" : "gemcode_last_dark_pack", pack.id);
  } catch (_) {}
  applyAppearancePreferences({ ...(appState.config || {}), theme: modeVal, theme_pack: pack.id });
  if (persist) {
    try {
      const res = await apiJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ settings: { theme: modeVal } })
      });
      if (res && res.success && res.config) {
        appState.config = { ...appState.config, ...res.config };
      }
    } catch (_) {}
  }
}

function applyAppearancePreferences(cfg = null) {
  const c = cfg || appState.config || {};
  const theme = c.theme || localStorage.getItem("gemcode_theme") || "dark";
  const matteAccent = c.matte_accent || localStorage.getItem("gemcode_matte_accent") || "slate";
  const contrast = c.contrast || localStorage.getItem("gemcode_contrast") || "default";
  const uiFont = c.ui_font || localStorage.getItem("gemcode_ui_font") || "system";
  const uiFontSize = parseInt(c.ui_font_size || localStorage.getItem("gemcode_ui_fontsize") || "13", 10) || 13;
  const stepsMode = c.conversation_steps || localStorage.getItem("gemcode_conv_steps") || "default";
  const useGlass = localStorage.getItem("gemcode_surface_blur") !== "false";

  const prefersLightMode = theme === "system"
    ? (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches)
    : theme === "light";

  let pack = getThemePackById(c.theme_pack || localStorage.getItem("gemcode_theme_pack") || "");
  if (!pack || pack.isLight !== prefersLightMode) {
    const fallbackId = prefersLightMode
      ? (localStorage.getItem("gemcode_last_light_pack") || "daylight")
      : (localStorage.getItem("gemcode_last_dark_pack") || "obsidian");
    pack = getThemePackById(fallbackId) || (prefersLightMode ? getThemePackById("daylight") : THEME_PACKS[0]);
  }
  const prefersLight = !!pack.isLight;

  document.documentElement.setAttribute("data-theme", pack.id);
  document.documentElement.classList.toggle("light-theme", prefersLight);
  document.documentElement.classList.toggle("dark", !prefersLight);
  document.documentElement.setAttribute("data-matte-accent", matteAccent);
  document.documentElement.classList.toggle("contrast-strong", contrast === "strong");
  document.documentElement.classList.toggle("steps-verbose", stepsMode === "verbose");
  document.documentElement.classList.toggle("steps-compact", stepsMode !== "verbose");
  document.documentElement.classList.toggle("ide-reduced-blur", !useGlass);

  const sbThemePill = document.getElementById("status-theme-pill");
  if (sbThemePill) sbThemePill.textContent = pack.id;

  if (typeof monaco !== "undefined" && monaco.editor) {
    try {
      monaco.editor.setTheme(prefersLight ? "studio-matte-light" : "studio-matte");
    } catch (_) {}
  }

  if (typeof window.__getXtermPalette === "function" && Array.isArray(appState.terminals)) {
    const pal = window.__getXtermPalette(prefersLight);
    appState.terminals.forEach((tObj) => {
      try {
        if (tObj && tObj.term) tObj.term.options.theme = pal;
      } catch (_) {}
    });
  }

  const hdrThemeIcon = document.getElementById("header-theme-icon");
  if (hdrThemeIcon) {
    hdrThemeIcon.setAttribute("data-lucide", prefersLight ? "moon" : "sun");
    safeCreateIcons({ root: hdrThemeIcon.parentElement || hdrThemeIcon });
  }
  if (typeof syncLayoutPresetButtons === "function") {
    syncLayoutPresetButtons();
  }
  renderThemePackControls();

  const fontMap = {
    system: '"Inter", "Segoe UI", "Segoe UI Variable Text", system-ui, -apple-system, sans-serif',
    inter: '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif',
    jetbrains: '"JetBrains Mono", "Cascadia Mono", Consolas, monospace',
    cascadia: '"Cascadia Code", "Cascadia Mono", Consolas, monospace'
  };
  document.documentElement.style.setProperty("--font-sans", fontMap[uiFont] || fontMap.system);
  document.documentElement.style.setProperty("--ui-font-size", `${Math.max(12, Math.min(16, uiFontSize))}px`);

  document.querySelectorAll("#seg-theme-mode .studio-seg-btn").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-theme-val") === theme);
  });
  document.querySelectorAll("#seg-matte-accent .matte-accent-swatch").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-matte-val") === matteAccent);
  });
  document.querySelectorAll("#seg-contrast-mode .studio-seg-btn").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-contrast-val") === contrast);
  });
  document.querySelectorAll("#seg-conversation-steps .studio-seg-btn").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-steps-mode") === stepsMode);
  });
}

function notifyAgentEvent(kind, title, body) {
  const cfg = appState.config || {};
  const soundEnabled = cfg.notify_sound !== undefined ? !!cfg.notify_sound : (localStorage.getItem("gemcode_notify_sound") !== "false");
  const desktopEnabled = cfg.notify_desktop !== undefined ? !!cfg.notify_desktop : (localStorage.getItem("gemcode_notify_desktop") === "true");

  if (soundEnabled) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        const ctx = new AudioCtx();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = kind === "approval" ? 587.33 : 783.99;
        gain.gain.setValueAtTime(0.05, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.16);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.onended = () => {
          try { ctx.close(); } catch (_) {}
        };
        osc.start();
        osc.stop(ctx.currentTime + 0.17);
      }
    } catch (_) {}
  }

  if (desktopEnabled && document.hidden && "Notification" in window && Notification.permission === "granted") {
    try {
      new Notification(title || "GemCode IDE", { body: body || "" });
    } catch (_) {}
  }
}

function renderSettingsProjectsRail() {
  const rail = document.getElementById("settings-projects-rail");
  if (!rail) return;
  const list = (appState.projects || [])
    .filter(p => !p.is_global && p.path)
    .map(p => p.path);

  if (!list || list.length === 0) {
    rail.innerHTML = '<div class="px-2.5 py-1 text-[11px] text-zinc-500">No projects yet</div>';
    return;
  }
  rail.innerHTML = "";
  list.slice(0, 6).forEach(p => {
    const folderName = String(p).replace(/[\\/]+$/, "").split(/[\\/]/).pop() || p;
    const isActive = appState.workspace && appState.workspace.replace(/\\/g, "/").toLowerCase() === String(p).replace(/\\/g, "/").toLowerCase();
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `studio-nav-item ${isActive ? "active" : ""}`;
    btn.title = p;
    btn.innerHTML = `<span class="truncate">${escapeHtml(folderName)}</span>`;
    btn.onclick = async () => {
      closeSettingsModal();
      if (!isActive) await switchWorkspace(p, true);
    };
    rail.appendChild(btn);
  });
}

function switchSettingsTab(tabName = "general", probeHealth = false) {
  const validTab = SETTINGS_TAB_META[tabName] ? tabName : "general";
  document.querySelectorAll("#modal-settings .studio-nav-item[data-settings-tab]").forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-settings-tab") === validTab);
  });
  document.querySelectorAll("#modal-settings .settings-tab-pane").forEach(pane => {
    pane.classList.toggle("hidden", pane.id !== `settings-pane-${validTab}`);
  });
  const titleEl = document.getElementById("settings-pane-title");
  const subEl = document.getElementById("settings-pane-subtitle");
  if (titleEl) titleEl.textContent = SETTINGS_TAB_META[validTab].title;
  if (subEl) subEl.textContent = SETTINGS_TAB_META[validTab].subtitle;

  if (validTab === "models" && probeHealth) {
    checkQuotaStatus(false);
  }
}

function populateUnifiedSettingsUI() {
  const cfg = appState.config || {};
  const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.value = val; };
  const setChk = (id, val) => { const el = document.getElementById(id); if (el) el.checked = !!val; };

  setVal("setting-workspace", appState.workspace || "");
  setChk("setting-restore-last-ws", !!cfg.restore_last_workspace);
  setChk("setting-confirm-delete-session", localStorage.getItem("dont_show_delete_session_confirm") !== "true");
  setVal("setting-execution-policy", normalizeExecutionPolicy(cfg.execution_policy || "default"));
  setVal("setting-credit-saver-mode", cfg.credit_saver_mode || "balanced");
  setChk("setting-auto-cmd", !!cfg.auto_approve_commands);
  setChk("setting-auto-edit", !!cfg.auto_approve_file_edits);
  setChk("setting-strict-grounding", cfg.strict_grounding !== false);
  setVal("setting-max-steps", String(cfg.max_steps ?? 25));
  setVal("setting-cmd-timeout", String(cfg.command_timeout_seconds ?? 60));
  setVal("setting-custom-system-prompt", cfg.custom_system_prompt || "");

  setVal("setting-base-url", cfg.gemini_base_url || "https://generativelanguage.googleapis.com");
  setVal("setting-outbound-proxy", cfg.outbound_proxy || "");
  setVal("setting-api-timeout", String(cfg.api_timeout_seconds ?? 90));
  setVal("setting-max-output-tokens", String(cfg.max_output_tokens ?? 0));

  setVal("setting-ui-font", cfg.ui_font || localStorage.getItem("gemcode_ui_font") || "system");
  setVal("setting-ui-fontsize", String(cfg.ui_font_size || localStorage.getItem("gemcode_ui_fontsize") || "13"));
  setVal("setting-language", cfg.language || appState.language || "id");
  setVal("setting-editor-fontsize", String(cfg.editor_fontsize || 12));
  setChk("setting-editor-wordwrap", cfg.editor_wordwrap !== false);
  setChk("setting-editor-minimap", !!cfg.editor_minimap);
  setChk("setting-ide-glass", localStorage.getItem("gemcode_surface_blur") !== "false");

  setChk("setting-notify-sound", cfg.notify_sound !== undefined ? !!cfg.notify_sound : true);
  setChk("setting-notify-desktop", !!cfg.notify_desktop);

  setVal("setting-provider", cfg.provider || "gemini_api");
  updateProviderVisibility(cfg.provider || "gemini_api");
  const modelSel = document.getElementById("setting-model");
  const targetModel = cfg.model || "gemini-flash-lite-latest";
  if (modelSel) {
    modelSel.value = Array.from(modelSel.options).some(o => o.value === targetModel)
      ? targetModel
      : "gemini-flash-lite-latest";
  }
  setVal("setting-thinking-budget", String(cfg.thinking_budget ?? 0));
  const thinkLbl = document.getElementById("setting-thinking-val");
  if (thinkLbl) thinkLbl.textContent = String(cfg.thinking_budget ?? 0);
  setVal("setting-temperature", String(cfg.temperature ?? 0.2));
  const tempLbl = document.getElementById("setting-temp-val");
  if (tempLbl) tempLbl.textContent = String(cfg.temperature ?? 0.2);
  setVal("setting-apikey", cfg.gemini_api_key || "");
  setChk("setting-auto-bypass-429", cfg.auto_bypass_429 !== false);
  setVal("setting-fallback-models", cfg.fallback_models || "");
  setVal("setting-ollama-endpoint", cfg.ollama_endpoint || "http://127.0.0.1:11434");

  const ollamaSelect = document.getElementById("setting-ollama-model");
  if (ollamaSelect && cfg.ollama_model) {
    if (!Array.from(ollamaSelect.options).some(o => o.value === cfg.ollama_model)) {
      const opt = document.createElement("option");
      opt.value = cfg.ollama_model;
      opt.textContent = cfg.ollama_model;
      ollamaSelect.appendChild(opt);
    }
    ollamaSelect.value = cfg.ollama_model;
  }

  const epEl = document.getElementById("adv-runtime-endpoint");
  if (epEl && appState.runtime?.host && appState.runtime?.port) {
    epEl.textContent = `${appState.runtime.host}:${appState.runtime.port}`;
  }
  const cfgPathEl = document.getElementById("adv-runtime-config-file");
  if (cfgPathEl && appState.runtime?.config_file) {
    cfgPathEl.textContent = appState.runtime.config_file;
    cfgPathEl.title = appState.runtime.config_file;
  }

  const provLbl = document.getElementById("settings-rail-provider-label");
  if (provLbl) {
    provLbl.textContent = cfg.provider === "router"
      ? "9Router Gateway"
      : (cfg.provider === "ollama" ? "Ollama Local" : "Google AI Studio");
  }
  const wsLbl = document.getElementById("settings-rail-ws-label");
  if (wsLbl) {
    const wsName = appState.workspace ? appState.workspace.replace(/[\\/]+$/, "").split(/[\\/]/).pop() : "No Workspace";
    wsLbl.textContent = wsName;
  }
  const avatarEl = document.getElementById("settings-provider-avatar");
  if (avatarEl) {
    avatarEl.textContent = cfg.provider === "router" ? "9" : (cfg.provider === "ollama" ? "O" : "G");
  }

  renderSettingsProjectsRail();
  applyAppearancePreferences(cfg);
}

function openSettingsModal(tabName = "general", probeHealth = false) {
  populateUnifiedSettingsUI();
  switchSettingsTab(tabName, probeHealth);
  const modal = document.getElementById("modal-settings");
  if (!modal) return;
  modal.classList.remove("hidden");
  safeCreateIcons({ root: modal });
  loadProjects();
}

function closeSettingsModal() {
  const modal = document.getElementById("modal-settings");
  if (modal) modal.classList.add("hidden");
}

async function saveUnifiedSettings() {
  const activeThemeBtn = document.querySelector("#seg-theme-mode .studio-seg-btn.active");
  const activeMatteBtn = document.querySelector("#seg-matte-accent .matte-accent-swatch.active");
  const activeContrastBtn = document.querySelector("#seg-contrast-mode .studio-seg-btn.active");
  const activeStepsBtn = document.querySelector("#seg-conversation-steps .studio-seg-btn.active");

  const ws = document.getElementById("setting-workspace")?.value.trim() || "";
  const confirmDel = !!document.getElementById("setting-confirm-delete-session")?.checked;
  if (confirmDel) localStorage.removeItem("dont_show_delete_session_confirm");
  else localStorage.setItem("dont_show_delete_session_confirm", "true");

  const useGlass = document.getElementById("setting-ide-glass")?.checked !== false;
  localStorage.setItem("gemcode_surface_blur", useGlass ? "true" : "false");

  const providerSel = document.getElementById("setting-provider")?.value || "gemini_api";
  const ollamaModelSel = document.getElementById("setting-ollama-model")?.value || "";
  const geminiModelSel = document.getElementById("setting-model")?.value || "gemini-flash-lite-latest";
  let effectiveModel = geminiModelSel;
  if (providerSel === "ollama" && ollamaModelSel) {
    effectiveModel = ollamaModelSel;
  } else if (providerSel === "router") {
    const curRouterModel = appState.config?.model || document.getElementById("chat-model-select")?.value || "";
    effectiveModel = (curRouterModel.startsWith("combo/") || curRouterModel.includes("/"))
      ? curRouterModel
      : (appState.config?.router_default_combo || "combo/smart-3tier");
  }

  const safeNum = (raw, fallback, floatMode = false) => {
    const n = floatMode ? parseFloat(raw) : parseInt(raw, 10);
    return Number.isFinite(n) ? n : fallback;
  };

  const payload = {
    provider: providerSel,
    model: effectiveModel,
    thinking_budget: safeNum(document.getElementById("setting-thinking-budget")?.value, 0),
    temperature: safeNum(document.getElementById("setting-temperature")?.value, 0.2, true),
    gemini_api_key: document.getElementById("setting-apikey")?.value.trim() || "",
    auto_bypass_429: document.getElementById("setting-auto-bypass-429")?.checked !== false,
    fallback_models: document.getElementById("setting-fallback-models")?.value.trim() || "",
    ollama_endpoint: document.getElementById("setting-ollama-endpoint")?.value.trim() || "http://127.0.0.1:11434",
    ollama_model: ollamaModelSel,
    workspace_dir: ws,
    restore_last_workspace: !!document.getElementById("setting-restore-last-ws")?.checked,
    execution_policy: document.getElementById("setting-execution-policy")?.value || "default",
    credit_saver_mode: document.getElementById("setting-credit-saver-mode")?.value || "balanced",
    auto_approve_commands: !!document.getElementById("setting-auto-cmd")?.checked,
    auto_approve_file_edits: !!document.getElementById("setting-auto-edit")?.checked,
    strict_grounding: document.getElementById("setting-strict-grounding")?.checked !== false,
    max_steps: safeNum(document.getElementById("setting-max-steps")?.value, 25),
    command_timeout_seconds: safeNum(document.getElementById("setting-cmd-timeout")?.value, 60),
    api_timeout_seconds: safeNum(document.getElementById("setting-api-timeout")?.value, 90),
    max_output_tokens: safeNum(document.getElementById("setting-max-output-tokens")?.value, 0),
    gemini_base_url: document.getElementById("setting-base-url")?.value.trim() || "https://generativelanguage.googleapis.com",
    outbound_proxy: document.getElementById("setting-outbound-proxy")?.value.trim() || "",
    custom_system_prompt: document.getElementById("setting-custom-system-prompt")?.value || "",
    language: document.getElementById("setting-language")?.value || appState.language || "id",
    editor_fontsize: safeNum(document.getElementById("setting-editor-fontsize")?.value, 12),
    editor_wordwrap: document.getElementById("setting-editor-wordwrap")?.checked !== false,
    editor_minimap: !!document.getElementById("setting-editor-minimap")?.checked,
    theme: activeThemeBtn?.getAttribute("data-theme-val") || "dark",
    matte_accent: activeMatteBtn?.getAttribute("data-matte-val") || "slate",
    contrast: activeContrastBtn?.getAttribute("data-contrast-val") || "default",
    ui_font: document.getElementById("setting-ui-font")?.value || "system",
    ui_font_size: safeNum(document.getElementById("setting-ui-fontsize")?.value, 13),
    conversation_steps: activeStepsBtn?.getAttribute("data-steps-mode") || "default",
    notify_sound: document.getElementById("setting-notify-sound")?.checked !== false,
    notify_desktop: !!document.getElementById("setting-notify-desktop")?.checked
  };

  localStorage.setItem("gemcode_theme", payload.theme);
  localStorage.setItem("gemcode_matte_accent", payload.matte_accent);
  localStorage.setItem("gemcode_contrast", payload.contrast);
  localStorage.setItem("gemcode_ui_font", payload.ui_font);
  localStorage.setItem("gemcode_ui_fontsize", String(payload.ui_font_size));
  localStorage.setItem("gemcode_conv_steps", payload.conversation_steps);
  localStorage.setItem("gemcode_notify_sound", payload.notify_sound ? "true" : "false");
  localStorage.setItem("gemcode_notify_desktop", payload.notify_desktop ? "true" : "false");

  try {
    const data = await apiJson("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ settings: payload })
    });
    if (!data.success) {
      showToast(data.error || "Failed to save settings", "error");
      return;
    }

    appState.config = { ...appState.config, ...payload, ...(data.config || {}) };
    const setApiEl = document.getElementById("setting-apikey");
    if (setApiEl && appState.config.gemini_api_key !== undefined) {
      setApiEl.value = appState.config.gemini_api_key || "";
    }
    const keyCountBadge = document.getElementById("setting-key-count-badge");
    if (keyCountBadge && appState.config.key_count) {
      keyCountBadge.textContent = appState.config.key_count > 1 ? `${appState.config.key_count} Keys Active` : "1 Key Active";
    }
    updateLocalPermissionsUI(payload.execution_policy);
    const toggleBypass = document.getElementById("toggle-auto-bypass-429");
    if (toggleBypass) toggleBypass.checked = !!payload.auto_bypass_429;
    applyAppearancePreferences(appState.config);
    setLanguage(payload.language, false);
    const effectiveModelOut = appState.config.model || payload.model;
    const chatModelSelect = document.getElementById("chat-model-select");
    if (chatModelSelect) {
      if (effectiveModelOut && !Array.from(chatModelSelect.options).some(o => o.value === effectiveModelOut)) {
        const opt = document.createElement("option");
        opt.value = effectiveModelOut;
        opt.textContent = effectiveModelOut;
        chatModelSelect.appendChild(opt);
      }
      chatModelSelect.value = effectiveModelOut;
    }
    const statusModel = document.getElementById("status-model-name");
    if (statusModel) statusModel.textContent = effectiveModelOut;
    updateSpeedButtonUI(payload.thinking_budget);
    if (window.applyEditorSettings) window.applyEditorSettings();

    showToast("Settings saved", "success");
    closeSettingsModal();

    if (ws && ws !== appState.workspace) {
      await switchWorkspace(ws, true);
    } else if (!ws && appState.workspace) {
      await closeWorkspace();
    }
  } catch (err) {
    showToast(`Save settings error: ${err.message}`, "error");
  }
}

let _unifiedSettingsBound = false;
function initUnifiedSettingsModal() {
  if (_unifiedSettingsBound) return;
  _unifiedSettingsBound = true;

  const modal = document.getElementById("modal-settings");
  if (modal) {
    modal.onclick = (e) => {
      if (e.target === modal) closeSettingsModal();
    };
  }
  document.getElementById("btn-close-settings-modal")?.addEventListener("click", closeSettingsModal);
  document.getElementById("btn-cancel-settings-modal")?.addEventListener("click", closeSettingsModal);
  document.getElementById("btn-save-settings")?.addEventListener("click", saveUnifiedSettings);
  document.getElementById("setting-provider")?.addEventListener("change", (e) => {
    updateProviderVisibility(e.target.value);
  });
  document.getElementById("btn-settings-open-ws")?.addEventListener("click", () => {
    closeSettingsModal();
    openWorkspaceModal();
  });

  document.querySelectorAll("#modal-settings .studio-nav-item[data-settings-tab]").forEach(btn => {
    btn.addEventListener("click", () => {
      switchSettingsTab(btn.getAttribute("data-settings-tab") || "general", false);
    });
  });

  document.querySelectorAll("#seg-theme-mode .studio-seg-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const val = btn.getAttribute("data-theme-val") || "dark";
      localStorage.setItem("gemcode_theme", val);
      applyAppearancePreferences({ ...(appState.config || {}), theme: val });
    });
  });

  document.querySelectorAll("#seg-matte-accent .matte-accent-swatch").forEach(btn => {
    btn.addEventListener("click", () => {
      const val = btn.getAttribute("data-matte-val") || "slate";
      localStorage.setItem("gemcode_matte_accent", val);
      applyAppearancePreferences({ ...(appState.config || {}), matte_accent: val });
    });
  });

  document.getElementById("btn-open-9router-from-settings")?.addEventListener("click", () => {
    closeSettingsModal();
    openNineRouterModal("overview");
  });

  document.querySelectorAll("#seg-contrast-mode .studio-seg-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const val = btn.getAttribute("data-contrast-val") || "default";
      localStorage.setItem("gemcode_contrast", val);
      applyAppearancePreferences({ ...(appState.config || {}), contrast: val });
    });
  });

  document.querySelectorAll("#seg-conversation-steps .studio-seg-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const val = btn.getAttribute("data-steps-mode") || "default";
      localStorage.setItem("gemcode_conv_steps", val);
      applyAppearancePreferences({ ...(appState.config || {}), conversation_steps: val });
    });
  });

  document.getElementById("setting-ui-font")?.addEventListener("change", (e) => {
    const val = e.target.value;
    localStorage.setItem("gemcode_ui_font", val);
    applyAppearancePreferences({ ...(appState.config || {}), ui_font: val });
  });

  document.getElementById("setting-ui-fontsize")?.addEventListener("change", (e) => {
    const val = parseInt(e.target.value || "13", 10);
    localStorage.setItem("gemcode_ui_fontsize", String(val));
    applyAppearancePreferences({ ...(appState.config || {}), ui_font_size: val });
  });

  document.getElementById("setting-ide-glass")?.addEventListener("change", (e) => {
    const enabled = !!e.target.checked;
    localStorage.setItem("gemcode_surface_blur", enabled ? "true" : "false");
    applyAppearancePreferences(appState.config);
  });

  document.getElementById("setting-notify-desktop")?.addEventListener("change", async (e) => {
    if (e.target.checked && "Notification" in window && Notification.permission === "default") {
      try {
        const perm = await Notification.requestPermission();
        if (perm !== "granted") {
          e.target.checked = false;
          showToast("Izin notifikasi browser ditolak.", "warning");
        }
      } catch (_) {}
    }
  });

  document.getElementById("setting-thinking-budget")?.addEventListener("change", (e) => {
    const lbl = document.getElementById("setting-thinking-val");
    if (lbl) lbl.textContent = e.target.value;
  });

  document.getElementById("setting-temperature")?.addEventListener("input", (e) => {
    const lbl = document.getElementById("setting-temp-val");
    if (lbl) lbl.textContent = e.target.value;
  });

  document.getElementById("btn-reset-settings")?.addEventListener("click", async () => {
    const ok = await showConfirmDialog({
      title: "Reset Pengaturan ke Default",
      message: "Reset semua parameter engine, tampilan, dan gateway ke default? API Key dan Workspace tetap aman.",
      confirmText: "Reset Default",
      cancelText: "Batal",
      isDanger: true
    });
    if (!ok) return;
    try {
      const data = await apiJson("/api/settings/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({})
      });
      if (data.success) {
        appState.config = { ...appState.config, ...(data.config || {}) };
        populateUnifiedSettingsUI();
        await fetchInitialState();
        showToast("Pengaturan direset ke default", "info");
      }
    } catch (err) {
      showToast(`Reset error: ${err.message}`, "error");
    }
  });
}

async function executeCurrentFile() {
  const fallbackEditor = document.getElementById("monaco-fallback-editor");
  let code = "";
  if (appState.monacoEditorInstance) {
    code = appState.monacoEditorInstance.getValue();
  } else if (fallbackEditor) {
    code = fallbackEditor.value;
  }
  if (!code) {
    showToast("No code to run. Open or write code in the editor first.", "warning");
    return;
  }
  let lang = "python";
  if (appState.currentFile) {
    const ext = appState.currentFile.split('.').pop().toLowerCase();
    if (ext === "js" || ext === "ts") lang = "javascript";
    else if (ext === "c") lang = "c";
    else if (ext === "cpp" || ext === "cc" || ext === "cxx") lang = "cpp";
    else if (ext === "java") lang = "java";
    else if (ext === "ps1") lang = "powershell";
    else if (ext === "sh") lang = "bash";
    else if (ext === "py") lang = "python";
  }

  switchTab("terminal");
  appendTerminalLine(`\n[POLYGLOT RUN] Compiling & executing ${lang.toUpperCase()} snippet...`);

  try {
    const data = await apiJson("/api/polyglot/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language: lang, code: code })
    });
    if (!data.success && data.error) {
      appendTerminalLine(`[ERROR] ${data.error}`);
    }
  } catch (err) {
    appendTerminalLine(`[NETWORK ERROR] ${err.message}`);
  }
}

// =========================================================================
// COMMAND PALETTE & QUICK OPEN (Ctrl+P / Ctrl+Shift+P)
// =========================================================================
let commandPaletteActiveIndex = 0;
let commandPaletteItems = [];

const BUILTIN_COMMANDS = [
  { id: "open-9router", title: "9Router Gateway, 3-Tier Fallback & RTK Saver", icon: "network", action: () => openNineRouterModal("overview") },
  { id: "undo-command", title: "Undo Last Command (Ctrl+Shift+Z)", icon: "undo-2", action: () => undoAgentCommand(null, document.getElementById("btn-undo-turn")) },
  { id: "context-inspector", title: "Context Inspector & Session Export/Import", icon: "layers", action: () => openContextInspectorModal() },
  { id: "open-settings", title: "Open Settings (Ctrl+,)", icon: "sliders-horizontal", action: () => openSettingsModal("general") },
  { id: "appearance-settings", title: "Settings: Appearance & Theme", icon: "palette", action: () => openSettingsModal("appearance") },
  { id: "keyboard-shortcuts", title: "Settings: Keyboard Shortcuts", icon: "keyboard", action: () => openSettingsModal("shortcuts") },
  { id: "check-quota", title: "Settings: Models & Live Quota", icon: "activity", action: () => openSettingsModal("models", true) },
  { id: "run-file", title: "Run File (Polyglot Runner)", icon: "play", action: () => executeCurrentFile() },
  { id: "inline-edit", title: "Inline AI Assistant (Ctrl+K / Ctrl+I)", icon: "sparkles", action: () => openInlineEditWidget() },
  { id: "diagnostics", title: "Problems: Live LSP & Syntax Diagnostics", icon: "alert-circle", action: () => switchTab("problems") },
  { id: "format-doc", title: "Format Document (Shift+Alt+F)", icon: "align-left", action: () => { if (appState.monacoEditorInstance) appState.monacoEditorInstance.getAction('editor.action.formatDocument')?.run(); } },
  { id: "agent-skills", title: "Agent Skills & Workflows", icon: "sparkles", action: () => toggleSidePanel("skills", true) },
  { id: "skills-library", title: "Open Multi-Sector Skill Catalog", icon: "book-open", action: () => openSkillsLibraryModal() },
  { id: "skill-goal", title: "Skill: Goal-Seeker Mode (/goal)", icon: "target", action: () => executeSlashCommand("/goal") },
  { id: "skill-boost", title: "Skill: Deep Boost & Verification (/boost)", icon: "zap", action: () => executeSlashCommand("/boost") },
  { id: "skill-grill", title: "Skill: Grill-Me Architectural Interview (/grill-me)", icon: "help-circle", action: () => executeSlashCommand("/grill-me") },
  { id: "skill-ui", title: "Skill: Generative UI & Live Preview (/ui)", icon: "layout", action: () => executeSlashCommand("/ui") },
  { id: "skill-learn", title: "Skill: Continuous Learning (/learn)", icon: "book-open", action: () => executeSlashCommand("/learn") },
  { id: "search-files", title: "Search in Files (Ctrl+Shift+F)", icon: "search", action: () => toggleSidePanel("search", true) },
  { id: "source-control", title: "Source Control / Git (Ctrl+Shift+G)", icon: "git-branch", action: () => toggleSidePanel("git", true) },
  { id: "custom-rules", title: "Workspace Rules (.gemini/rules.md)", icon: "shield-check", action: () => toggleSidePanel("rules", true) },
  { id: "checkpoints", title: "Workspace Snapshots & 1-Click Rollback", icon: "history", action: () => openCheckpointsModal() },
  { id: "new-session", title: "New Chat Session", icon: "plus-circle", action: () => createNewSession() },
  { id: "auto-repair", title: "Autonomous Test & Repair (/repair)", icon: "wrench", action: () => startAutonomousRepair() },
  { id: "toggle-terminal", title: "Toggle Integrated Terminal (Ctrl+`)", icon: "terminal", action: () => switchTab("terminal") },
  { id: "new-project", title: "Create New Project (Ctrl+Shift+N)", icon: "folder-plus", action: () => openNewProjectModal() },
  { id: "open-workspace", title: "Open Workspace (Ctrl+O)", icon: "folder-open", action: () => openWorkspaceModal() },
  { id: "close-workspace", title: "Close Workspace", icon: "x", action: () => closeWorkspace() },
  { id: "projects-hub", title: "View: Projects & Sessions Hub", icon: "folder", action: () => toggleSidePanel("projects", true) },
  { id: "reset-window-layout", title: "View: Reset Window Layout", icon: "layout", action: () => resetWindowLayout() },
  { id: "clear-chat", title: "Clear Chat & Start Fresh Session", icon: "trash", action: () => createNewSession() }
];

function openCommandPalette(isCommands = false) {
  const modal = document.getElementById("modal-command-palette");
  const input = document.getElementById("cmd-palette-input");
  const badge = document.getElementById("cmd-palette-badge");
  if (!modal || !input) return;

  modal.classList.remove("hidden");
  input.value = isCommands ? "> " : "";
  if (badge) badge.textContent = isCommands ? "Commands" : "Files";

  renderCommandPaletteFiltered();
  setTimeout(() => {
    input.focus();
    if (isCommands) input.setSelectionRange(2, 2);
  }, 50);
}

function closeCommandPalette() {
  const modal = document.getElementById("modal-command-palette");
  if (modal) modal.classList.add("hidden");
}

function collectWorkspaceFiles(node, list = []) {
  if (!node) return list;
  if (node.type === "file") {
    list.push({ path: node.path, name: node.name || node.path.split(/[\\/]/).pop() });
  }
  if (node.children) {
    node.children.forEach(c => collectWorkspaceFiles(c, list));
  }
  return list;
}

function renderCommandPaletteFiltered() {
  const input = document.getElementById("cmd-palette-input");
  const listEl = document.getElementById("cmd-palette-list");
  const badge = document.getElementById("cmd-palette-badge");
  if (!input || !listEl) return;

  const rawVal = input.value;
  const isCommands = rawVal.startsWith(">");
  const filterQuery = (isCommands ? rawVal.slice(1) : rawVal).trim().toLowerCase();

  if (badge) badge.textContent = isCommands ? "Commands" : "Files";

  if (isCommands) {
    commandPaletteItems = BUILTIN_COMMANDS.filter(cmd => {
      return !filterQuery || cmd.title.toLowerCase().includes(filterQuery);
    }).map(cmd => ({
      title: cmd.title,
      icon: cmd.icon,
      type: "command",
      action: cmd.action
    }));
  } else {
    const allFiles = collectWorkspaceFiles(appState.fileTree);
    commandPaletteItems = allFiles.filter(f => {
      return !filterQuery || f.path.toLowerCase().includes(filterQuery) || f.name.toLowerCase().includes(filterQuery);
    }).slice(0, 30).map(f => ({
      title: f.path,
      icon: "file-text",
      type: "file",
      action: () => openFileInEditor(f.path)
    }));
  }

  commandPaletteActiveIndex = 0;
  listEl.innerHTML = "";

  if (commandPaletteItems.length === 0) {
    listEl.innerHTML = `<div class="p-4 text-center text-zinc-500 italic text-[11px] font-sans">No matching ${isCommands ? 'commands' : 'files'} found.</div>`;
    return;
  }

  commandPaletteItems.forEach((item, idx) => {
    const itemEl = document.createElement("div");
    itemEl.className = `cmd-palette-item flex items-center gap-2.5 text-xs font-sans ${idx === 0 ? 'active' : ''}`;
    itemEl.innerHTML = `
      <i data-lucide="${item.icon}" class="w-3.5 h-3.5 text-zinc-400 flex-shrink-0"></i>
      <span class="truncate flex-1 font-mono">${escapeHtml(item.title)}</span>
      <span class="text-[10px] text-zinc-600 font-sans">${item.type}</span>
    `;
    itemEl.onclick = () => {
      closeCommandPalette();
      item.action();
    };
    listEl.appendChild(itemEl);
  });
  safeCreateIcons({ root: listEl });
}

function handleCommandPaletteKeydown(e) {
  const listEl = document.getElementById("cmd-palette-list");
  if (!listEl) return;
  const items = listEl.querySelectorAll(".cmd-palette-item");

  if (e.key === "Escape") {
    e.preventDefault();
    closeCommandPalette();
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    if (items.length > 0) {
      commandPaletteActiveIndex = (commandPaletteActiveIndex + 1) % items.length;
      updatePaletteSelection(items);
    }
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    if (items.length > 0) {
      commandPaletteActiveIndex = (commandPaletteActiveIndex - 1 + items.length) % items.length;
      updatePaletteSelection(items);
    }
  } else if (e.key === "Enter") {
    e.preventDefault();
    if (commandPaletteItems[commandPaletteActiveIndex]) {
      closeCommandPalette();
      commandPaletteItems[commandPaletteActiveIndex].action();
    }
  }
}

function updatePaletteSelection(items) {
  items.forEach((it, idx) => {
    if (idx === commandPaletteActiveIndex) {
      it.className = "cmd-palette-item active flex items-center gap-2.5 text-xs font-sans";
      it.scrollIntoView({ block: "nearest" });
    } else {
      it.className = "cmd-palette-item flex items-center gap-2.5 text-xs font-sans";
    }
  });
}

// Global Window Exports for Inline HTML Handlers
window.jumpToProblem = jumpToProblem;
window.rollbackAgentTurn = rollbackAgentTurn;
window.openImageModal = openImageModal;
window.closeImageModal = closeImageModal;
window.removePendingImage = removePendingImage;

// =========================================================================
// GEMINI NANO BANANA IMAGE STUDIO (/imagine)
// =========================================================================
let imageStudioState = {
  lastInteractionId: null,
  lastRelativePath: "",
  isGenerating: false
};

function openImageStudioModal(prefillPrompt = "", autoRun = false) {
  const modal = document.getElementById("modal-image-studio");
  const promptEl = document.getElementById("img-studio-prompt");
  if (!modal) return;
  modal.classList.remove("hidden");
  safeCreateIcons({ root: modal });
  if (promptEl) {
    if (prefillPrompt) promptEl.value = prefillPrompt;
    promptEl.focus();
  }
  if (autoRun && prefillPrompt) {
    runImageStudioGeneration();
  }
}

function closeImageStudioModal() {
  document.getElementById("modal-image-studio")?.classList.add("hidden");
}

async function runImageStudioGeneration() {
  if (imageStudioState.isGenerating) return;
  const promptEl = document.getElementById("img-studio-prompt");
  const modelEl = document.getElementById("img-studio-model");
  const aspectEl = document.getElementById("img-studio-aspect");
  const sizeEl = document.getElementById("img-studio-size");
  const outPathEl = document.getElementById("img-studio-output-path");
  const refPathEl = document.getElementById("img-studio-ref-path");
  const refineToggle = document.getElementById("img-studio-refine-toggle");
  const btnRun = document.getElementById("btn-run-image-studio");
  const btnLabel = document.getElementById("btn-run-image-studio-label");

  const prompt = (promptEl?.value || "").trim();
  if (!prompt) {
    showToast("Please enter a visual prompt first.", "warning");
    return;
  }

  imageStudioState.isGenerating = true;
  if (btnRun) btnRun.disabled = true;
  if (btnLabel) btnLabel.textContent = "Generating...";

  try {
    const payload = {
      prompt,
      model: modelEl?.value || "gemini-nano-banana-2.1",
      aspect_ratio: aspectEl?.value || "1:1",
      image_size: sizeEl?.value || "1K",
      output_path: (outPathEl?.value || "").trim(),
      reference_image_path: (refPathEl?.value || "").trim(),
      previous_interaction_id: (refineToggle?.checked && imageStudioState.lastInteractionId) ? imageStudioState.lastInteractionId : null
    };

    const data = await apiJson("/api/gemini/generate-image", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (!data.success) {
      showToast(data.error || "Image generation failed.", "error");
      return;
    }

    imageStudioState.lastInteractionId = data.interaction_id || null;
    imageStudioState.lastRelativePath = data.relative_path || "";

    const resultBox = document.getElementById("img-studio-result-box");
    const previewImg = document.getElementById("img-studio-preview");
    const metaEl = document.getElementById("img-studio-result-meta");
    const textEl = document.getElementById("img-studio-result-text");
    const refineBadge = document.getElementById("img-studio-refine-badge");

    if (resultBox) resultBox.classList.remove("hidden");
    if (previewImg) previewImg.src = data.data_url || data.image_url || "";
    if (metaEl) {
      const savedLabel = data.relative_path ? `Saved: ${data.relative_path}` : "Preview only (no workspace)";
      metaEl.textContent = `${savedLabel} • ${data.model} • ${data.aspect_ratio} (${data.image_size})`;
    }
    if (textEl) {
      if (data.text) {
        textEl.textContent = data.text;
        textEl.classList.remove("hidden");
      } else {
        textEl.classList.add("hidden");
      }
    }
    if (refineToggle && imageStudioState.lastInteractionId) {
      refineToggle.disabled = false;
      refineToggle.checked = true;
      if (refineBadge) refineBadge.classList.remove("hidden");
    }

    if (data.relative_path) {
      fetchFileTree();
    }
    showToast(data.relative_path ? `Image saved to ${data.relative_path}` : "Image generated!", "success");
  } catch (err) {
    showToast(`Image generation error: ${err.message}`, "error");
  } finally {
    imageStudioState.isGenerating = false;
    if (btnRun) btnRun.disabled = false;
    if (btnLabel) btnLabel.textContent = "Generate Image";
  }
}

function initImageStudio() {
  const openBtn = document.getElementById("btn-open-image-studio");
  const closeBtn = document.getElementById("btn-close-image-studio");
  const modal = document.getElementById("modal-image-studio");
  const runBtn = document.getElementById("btn-run-image-studio");
  const copyBtn = document.getElementById("btn-img-studio-copy-path");
  const attachBtn = document.getElementById("btn-img-studio-insert-chat");
  const promptEl = document.getElementById("img-studio-prompt");

  if (openBtn) openBtn.onclick = () => openImageStudioModal("");
  if (closeBtn) closeBtn.onclick = closeImageStudioModal;
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeImageStudioModal();
    });
  }
  if (runBtn) runBtn.onclick = runImageStudioGeneration;
  if (promptEl) {
    promptEl.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        runImageStudioGeneration();
      }
    });
  }
  if (copyBtn) {
    copyBtn.onclick = async () => {
      if (!imageStudioState.lastRelativePath) return;
      await copyTextSafe(imageStudioState.lastRelativePath, `Copied: ${imageStudioState.lastRelativePath}`);
    };
  }
  if (attachBtn) {
    attachBtn.onclick = () => {
      const chatInput = document.getElementById("chat-input");
      if (chatInput && imageStudioState.lastRelativePath) {
        const mention = `@${imageStudioState.lastRelativePath} `;
        chatInput.value = `${mention}${chatInput.value}`;
        closeImageStudioModal();
        chatInput.focus();
      }
    };
  }
}

// =========================================================================
// PROMPT SNIPPETS POPOVER
// =========================================================================
async function loadPromptSnippets() {
  const listEl = document.getElementById("prompt-snippets-list");
  if (!listEl) return;
  try {
    const data = await apiJson("/api/prompts/snippets");
    const snippets = (data.success && Array.isArray(data.snippets)) ? data.snippets : [];
    if (snippets.length === 0) {
      listEl.innerHTML = '<div class="text-[11px] text-zinc-500 p-2 text-center italic">Belum ada snippet tersimpan</div>';
      return;
    }
    listEl.innerHTML = "";
    snippets.forEach(s => {
      const row = document.createElement("div");
      row.className = "ide-list-row flex items-center justify-between gap-2 px-2.5 py-1.5 cursor-pointer group";
      row.innerHTML = `
        <div class="min-w-0 flex-1">
          <div class="text-[11px] font-medium truncate">${escapeHtml(s.title || "Untitled")}</div>
          <div class="text-[10px] text-zinc-400 truncate font-mono">${escapeHtml(s.content || "")}</div>
        </div>
        <button type="button" class="snippet-delete-btn opacity-0 group-hover:opacity-100 p-1 text-zinc-400 hover:text-rose-400 rounded transition flex-shrink-0" title="Delete snippet">
          <i data-lucide="trash-2" class="w-3 h-3"></i>
        </button>
      `;
      row.onclick = () => {
        const chatInput = document.getElementById("chat-input");
        if (chatInput) {
          chatInput.value = chatInput.value ? `${chatInput.value.trimEnd()}\n${s.content}` : (s.content || "");
          chatInput.style.height = "auto";
          chatInput.style.height = `${Math.min(Math.max(chatInput.scrollHeight, 44), 200)}px`;
          chatInput.focus();
        }
        document.getElementById("popover-prompt-snippets")?.classList.add("hidden");
      };
      const delBtn = row.querySelector(".snippet-delete-btn");
      if (delBtn) {
        delBtn.onclick = async (ev) => {
          ev.stopPropagation();
          try {
            const dData = await apiJson("/api/prompts/snippets", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ action: "delete", id: s.id })
            });
            if (dData.success) {
              loadPromptSnippets();
            }
          } catch (_) {}
        };
      }
      listEl.appendChild(row);
    });
    safeCreateIcons({ root: listEl });
  } catch (err) {
    listEl.innerHTML = `<div class="text-[11px] text-red-400 p-2 text-center">Failed: ${escapeHtml(err.message)}</div>`;
  }
}

function initPromptSnippetsUI() {
  const anchor = document.getElementById("prompt-snippets-anchor");
  const btnToggle = document.getElementById("btn-prompt-snippets");
  const popover = document.getElementById("popover-prompt-snippets");
  const btnSaveCurrent = document.getElementById("btn-save-current-snippet");
  if (!btnToggle || !popover) return;

  btnToggle.onclick = (e) => {
    e.stopPropagation();
    const willOpen = popover.classList.contains("hidden");
    document.querySelectorAll(".top-menu-dropdown").forEach(d => d.classList.add("hidden"));
    document.getElementById("popover-local-permissions")?.classList.add("hidden");
    popover.classList.toggle("hidden", !willOpen);
    if (willOpen) {
      loadPromptSnippets();
    }
  };

  if (btnSaveCurrent) {
    btnSaveCurrent.onclick = async () => {
      const chatInput = document.getElementById("chat-input");
      const content = chatInput ? chatInput.value.trim() : "";
      if (!content) {
        showToast("Tulis prompt terlebih dahulu sebelum disimpan sebagai snippet.", "info");
        return;
      }
      const defaultTitle = content.split(/\r?\n/)[0].slice(0, 36);
      const title = await showPromptDialog({
        title: "Save Prompt Snippet",
        message: "Beri judul singkat untuk snippet ini:",
        defaultValue: defaultTitle,
        placeholder: "e.g. Deep Code Review"
      });
      if (!title || !title.trim()) return;
      try {
        const data = await apiJson("/api/prompts/snippets", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "save", title: title.trim(), content })
        });
        if (data.success) {
          showToast(`Snippet '${title.trim()}' saved.`, "success");
          loadPromptSnippets();
        } else {
          showToast(`Failed to save snippet: ${data.error || "Error"}`, "error");
        }
      } catch (err) {
        showToast(`Snippet error: ${err.message}`, "error");
      }
    };
  }

  document.addEventListener("click", (e) => {
    if (anchor && !anchor.contains(e.target)) {
      popover.classList.add("hidden");
    }
  });
}

// =========================================================================
// CONTEXT INSPECTOR & PORTABLE SESSION EXPORT / IMPORT
// =========================================================================
async function openContextInspectorModal() {
  const modal = document.getElementById("modal-context-inspector");
  if (!modal) return;
  modal.classList.remove("hidden");
  safeCreateIcons({ root: modal });

  const sysEl = document.getElementById("ctx-sys-chars");
  const rulesEl = document.getElementById("ctx-rules-chars");
  const histEl = document.getElementById("ctx-history-stats");
  const totalEl = document.getElementById("ctx-total-chars");
  try {
    const data = await apiJson("/api/context/inspect");
    if (!data.success) throw new Error(data.error || "Failed");
    if (sysEl) sysEl.textContent = `${(data.system_instruction_chars || 0).toLocaleString()} chars`;
    if (rulesEl) rulesEl.textContent = `${(data.rules_chars || 0).toLocaleString()} chars`;
    if (histEl) histEl.textContent = `${data.history_messages || 0} msgs (${(data.history_chars || 0).toLocaleString()} chars)`;
    if (totalEl) totalEl.textContent = `${(data.total_payload_chars || 0).toLocaleString()} chars`;
  } catch (err) {
    if (totalEl) totalEl.textContent = `Error: ${err.message}`;
  }
}

function closeContextInspectorModal() {
  const modal = document.getElementById("modal-context-inspector");
  if (modal) modal.classList.add("hidden");
}

function initContextInspectorModal() {
  const trigger = document.getElementById("status-token-counter");
  const modal = document.getElementById("modal-context-inspector");
  const closeBtn = document.getElementById("btn-close-context-inspector");
  const exportJsonBtn = document.getElementById("btn-ctx-export-json");
  const exportMdBtn = document.getElementById("btn-ctx-export-md");
  const importInput = document.getElementById("input-import-session-json");

  if (trigger) trigger.onclick = openContextInspectorModal;
  if (closeBtn) closeBtn.onclick = closeContextInspectorModal;
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeContextInspectorModal();
    });
  }

  const triggerExport = (format) => {
    const sid = appState.activeSessionId;
    if (!sid) {
      showToast("Belum ada session aktif untuk diekspor.", "info");
      return;
    }
    window.open(
      withIdeTokenUrl(`/api/sessions/export?id=${encodeURIComponent(sid)}&format=${encodeURIComponent(format)}`),
      "_blank",
      "noopener,noreferrer"
    );
  };
  if (exportJsonBtn) exportJsonBtn.onclick = () => triggerExport("json");
  if (exportMdBtn) exportMdBtn.onclick = () => triggerExport("markdown");

  if (importInput) {
    importInput.onchange = async () => {
      const file = importInput.files && importInput.files[0];
      if (!file) return;
      try {
        const raw = await file.text();
        const parsed = JSON.parse(raw);
        const data = await apiJson("/api/sessions/import", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session: parsed })
        });
        if (!data.success || !data.session) {
          showToast(`Import failed: ${data.error || "Invalid JSON"}`, "error");
          return;
        }
        await fetchSessions();
        await loadSession(data.session.id);
        closeContextInspectorModal();
        showToast(`Imported session '${data.session.title || data.session.id}'`, "success");
      } catch (err) {
        showToast(`Import JSON error: ${err.message}`, "error");
      } finally {
        importInput.value = "";
      }
    };
  }
}
