/**
 * Polyglot Node.js Assistant Tool
 * Provides AST inspection, package analysis, and multi-language syntax diagnostics.
 */

const fs = require('fs');
const path = require('path');

function analyzeFile(filePath) {
    if (!fs.existsSync(filePath)) {
        console.log(JSON.stringify({ error: `File not found: ${filePath}` }));
        process.exit(1);
    }

    const content = fs.readFileSync(filePath, 'utf-8');
    const ext = path.extname(filePath).toLowerCase();
    const lines = content.split('\n');

    let metrics = {
        path: filePath,
        extension: ext,
        totalLines: lines.length,
        blankLines: lines.filter(l => l.trim() === '').length,
        commentLines: 0,
        symbols: []
    };

    // Simple multi-language regex symbol extraction (functions, classes)
    lines.forEach((line, idx) => {
        const trimmed = line.trim();
        if (trimmed.startsWith('//') || trimmed.startsWith('#') || trimmed.startsWith('/*')) {
            metrics.commentLines++;
        }

        // Functions / methods
        const funcMatch = line.match(/(?:function|def|fn|public\s+void|public\s+int|func)\s+([a-zA-Z0-9_]+)/);
        if (funcMatch) {
            metrics.symbols.push({ name: funcMatch[1], type: 'function', line: idx + 1 });
        }

        // Classes / structs
        const classMatch = line.match(/(?:class|struct|interface|type)\s+([a-zA-Z0-9_]+)/);
        if (classMatch) {
            metrics.symbols.push({ name: classMatch[1], type: 'class', line: idx + 1 });
        }
    });

    console.log(JSON.stringify({ success: true, metrics: metrics }, null, 2));
}

function auditPackageJson(pkgPath) {
    if (!fs.existsSync(pkgPath)) {
        console.log(JSON.stringify({ error: `package.json not found: ${pkgPath}` }));
        process.exit(1);
    }
    try {
        const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf-8'));
        const deps = Object.keys(pkg.dependencies || {});
        const devDeps = Object.keys(pkg.devDependencies || {});
        console.log(JSON.stringify({
            name: pkg.name || "unnamed",
            version: pkg.version || "1.0.0",
            totalDependencies: deps.length + devDeps.length,
            dependencies: deps,
            devDependencies: devDeps,
            scripts: pkg.scripts || {}
        }, null, 2));
    } catch (e) {
        console.log(JSON.stringify({ error: `Invalid package.json: ${e.message}` }));
    }
}

function runDiagnostics(filePath) {
    if (!fs.existsSync(filePath)) {
        console.log(JSON.stringify([]));
        return;
    }
    const content = fs.readFileSync(filePath, 'utf-8');
    const results = [];
    try {
        // Use TypeScript compiler API if installed locally in workspace/global node_modules
        const ts = require('typescript');
        const out = ts.transpileModule(content, {
            fileName: filePath,
            reportDiagnostics: true,
            compilerOptions: {
                target: ts.ScriptTarget.ES2022,
                module: ts.ModuleKind.CommonJS,
                noEmit: true,
            }
        });
        for (const d of (out.diagnostics || [])) {
            const msg = ts.flattenDiagnosticMessageText(d.messageText, '\n');
            let line = 1;
            let col = 1;
            if (d.file && typeof d.start === 'number') {
                const lc = d.file.getLineAndCharacterOfPosition(d.start);
                line = lc.line + 1;
                col = lc.character + 1;
            }
            results.push({
                line,
                column: col,
                endLine: line,
                endColumn: col + 1,
                severity: d.category === ts.DiagnosticCategory.Warning ? 'warning' : 'error',
                message: msg,
                source: 'TypeScript',
                code: `TS${d.code || ''}`
            });
        }
    } catch (_missingTs) {
        // Fallback: check basic JS syntax after stripping TS type/module constructs
        try {
            const vm = require('vm');
            const stripped = content
                .replace(/^\s*(?:import\s+[\s\S]*?from\s+['"][^'"]+['"];?|import\s+['"][^'"]+['"];?)\s*$/gm, '')
                .replace(/^\s*export\s+(?:default\s+)?/gm, '');
            new vm.Script(stripped, { filename: filePath });
        } catch (synErr) {
            if (synErr && synErr.message && !/Unexpected identifier|Unexpected token ':'|Cannot use import statement|Unexpected token 'export'/.test(synErr.message)) {
                results.push({
                    line: 1,
                    column: 1,
                    endLine: 1,
                    endColumn: 2,
                    severity: 'error',
                    message: synErr.message,
                    source: 'Node Syntax',
                    code: 'TS_SYNTAX'
                });
            }
        }
    }
    console.log(JSON.stringify(results));
}

function extractSymbolsFromSource(filePath, content, ts) {
    if (ts && typeof ts.createSourceFile === 'function' && ts.ScriptTarget) {
        const ext = path.extname(filePath).toLowerCase();
        let scriptKind = ts.ScriptKind.JS;
        if (ext === '.ts') scriptKind = ts.ScriptKind.TS;
        else if (ext === '.tsx') scriptKind = ts.ScriptKind.TSX;
        else if (ext === '.jsx') scriptKind = ts.ScriptKind.JSX;

        const sf = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true, scriptKind);
        const symbols = [];
        const seen = new Set();
        const addSym = (entry) => {
            if (entry && !seen.has(entry)) {
                seen.add(entry);
                symbols.push(entry);
            }
        };

        const visit = (node) => {
            if (ts.isFunctionDeclaration(node) && node.name) {
                const params = (node.parameters || []).map(p => p.name.getText(sf)).slice(0, 5).join(', ');
                const isAsync = (node.modifiers || []).some(m => m.kind === ts.SyntaxKind.AsyncKeyword);
                addSym(`${isAsync ? 'async ' : ''}function ${node.name.text}(${params})`);
            } else if (ts.isClassDeclaration(node) && node.name) {
                const methods = [];
                for (const member of node.members || []) {
                    if ((ts.isMethodDeclaration(member) || ts.isGetAccessorDeclaration(member) || ts.isSetAccessorDeclaration(member)) && member.name) {
                        methods.push(member.name.getText(sf));
                    }
                }
                const suffix = methods.length ? `(${methods.slice(0, 8).join(', ')}${methods.length > 8 ? ', ...' : ''})` : '';
                addSym(`class ${node.name.text}${suffix}`);
            } else if (ts.isInterfaceDeclaration(node) && node.name) {
                addSym(`interface ${node.name.text}`);
            } else if (ts.isTypeAliasDeclaration(node) && node.name) {
                addSym(`type ${node.name.text}`);
            } else if (ts.isEnumDeclaration(node) && node.name) {
                addSym(`enum ${node.name.text}`);
            } else if (ts.isVariableStatement(node)) {
                for (const decl of node.declarationList.declarations || []) {
                    if (ts.isIdentifier(decl.name) && decl.initializer && (ts.isArrowFunction(decl.initializer) || ts.isFunctionExpression(decl.initializer))) {
                        const params = (decl.initializer.parameters || []).map(p => p.name.getText(sf)).slice(0, 5).join(', ');
                        addSym(`fn ${decl.name.text}(${params})`);
                    }
                }
            }
            ts.forEachChild(node, visit);
        };

        visit(sf);
        return symbols.slice(0, 20);
    }

    // Comment/string-aware structural JS/TS symbol parser (compatible with TypeScript 7+)
    const masked = String(content || '')
        .replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' '))
        .replace(/\/\/[^\n]*/g, '')
        .replace(/'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`/g, '""');

    const symbols = [];
    const seen = new Set();
    const addSym = (entry) => {
        if (entry && !seen.has(entry)) {
            seen.add(entry);
            symbols.push(entry);
        }
    };

    const lines = masked.split(/\r?\n/);
    let depth = 0;
    let activeClass = null;

    for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        const trimmed = line.trim();

        if (activeClass && depth <= activeClass.bodyDepth - 1) {
            const suffix = activeClass.methods.length
                ? `(${activeClass.methods.slice(0, 8).join(', ')}${activeClass.methods.length > 8 ? ', ...' : ''})`
                : '';
            addSym(`class ${activeClass.name}${suffix}`);
            activeClass = null;
        }

        if (depth === 0 && trimmed) {
            let m;
            if ((m = trimmed.match(/^(?:export\s+(?:default\s+)?)?interface\s+([A-Za-z_$][\w$]*)/))) {
                addSym(`interface ${m[1]}`);
            } else if ((m = trimmed.match(/^(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*=/))) {
                addSym(`type ${m[1]}`);
            } else if ((m = trimmed.match(/^(?:export\s+)?(?:const\s+)?enum\s+([A-Za-z_$][\w$]*)/))) {
                addSym(`enum ${m[1]}`);
            } else if ((m = trimmed.match(/^(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)/))) {
                activeClass = { name: m[1], bodyDepth: depth + 1, methods: [] };
            } else if ((m = trimmed.match(/^(?:export\s+(?:default\s+)?)?(async\s+)?function\*?\s+([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\(([^)]*)\)/))) {
                const params = m[3].split(',').map(p => p.trim()).filter(Boolean).slice(0, 5).join(', ');
                addSym(`${m[1] ? 'async ' : ''}function ${m[2]}(${params})`);
            } else if ((m = trimmed.match(/^(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\(([^)]*)\)|([A-Za-z_$][\w$]*))\s*=>/))) {
                const rawParams = m[2] !== undefined ? m[2] : (m[3] || '');
                const params = rawParams.split(',').map(p => p.trim()).filter(Boolean).slice(0, 5).join(', ');
                addSym(`fn ${m[1]}(${params})`);
            }
        } else if (activeClass && depth === activeClass.bodyDepth && trimmed) {
            const mm = trimmed.match(/^(?:(?:public|private|protected|static|readonly|override|async|get|set)\s+)*([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\([^;]*\)\s*(?::[^{]*)?\{/);
            if (mm && !['if', 'for', 'while', 'switch', 'catch', 'constructor'].includes(mm[1])) {
                activeClass.methods.push(mm[1]);
            }
        }

        for (let k = 0; k < line.length; k++) {
            const ch = line[k];
            if (ch === '{') depth++;
            else if (ch === '}') depth = Math.max(0, depth - 1);
        }
    }

    if (activeClass) {
        const suffix = activeClass.methods.length
            ? `(${activeClass.methods.slice(0, 8).join(', ')}${activeClass.methods.length > 8 ? ', ...' : ''})`
            : '';
        addSym(`class ${activeClass.name}${suffix}`);
    }

    return symbols.slice(0, 20);
}

function extractBatch() {
    let ts = null;
    try {
        ts = require('typescript');
    } catch (_) {
        ts = null;
    }

    const processRawInput = (raw) => {
        let files = [];
        try {
            const parsed = JSON.parse(raw || '{}');
            if (Array.isArray(parsed.files)) files = parsed.files;
        } catch (_) {
            console.log('{}');
            return;
        }

        const out = {};
        for (const filePath of files) {
            try {
                if (!filePath || !fs.existsSync(filePath)) continue;
                const content = fs.readFileSync(filePath, 'utf-8');
                out[filePath] = extractSymbolsFromSource(filePath, content, ts);
            } catch (_) {
                // Skip unreadable file cleanly
            }
        }
        console.log(JSON.stringify(out));
    };

    const argFile = process.argv[3];
    if (argFile && fs.existsSync(argFile)) {
        try {
            processRawInput(fs.readFileSync(argFile, 'utf-8'));
        } catch (_) {
            console.log('{}');
        }
        return;
    }

    const chunks = [];
    process.stdin.setEncoding('utf-8');
    process.stdin.on('data', (chunk) => chunks.push(chunk));
    process.stdin.on('end', () => processRawInput(chunks.join('')));
    process.stdin.resume();
}

// CLI Dispatcher
const command = process.argv[2];
const target = process.argv[3];

if (command === 'analyze' && target) {
    analyzeFile(target);
} else if (command === 'audit-npm' && target) {
    auditPackageJson(target);
} else if (command === 'diagnostics' && target) {
    runDiagnostics(target);
} else if (command === 'extract-batch') {
    extractBatch();
} else {
    console.log(JSON.stringify({
        usage: "node node_helper.js [analyze <filepath> | audit-npm <package.json> | diagnostics <filepath> | extract-batch]"
    }));
}
