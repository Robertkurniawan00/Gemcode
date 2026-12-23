/**
 * GemCode Offline Addons & Resilient Asset Toolkit
 * Provides zero-CDN fallbacks for syntax highlighting, LaTeX math,
 * Mermaid flowchart/sequence SVG rendering, and interactive ConPTY WebSocket terminals.
 */
(function (global) {
  'use strict';

  function escHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function loadScriptWithFallback(urls, timeoutMs) {
    var list = Array.isArray(urls) ? urls.filter(Boolean) : [urls].filter(Boolean);
    var ms = typeof timeoutMs === 'number' && timeoutMs > 0 ? timeoutMs : 3500;

    function tryIndex(i) {
      if (i >= list.length) {
        return Promise.reject(new Error('All script URLs failed'));
      }
      var src = list[i];
      var existing = document.querySelector('script[data-gc-src="' + src + '"]');
      if (existing && existing.dataset.loaded === '1') {
        return Promise.resolve(src);
      }
      return new Promise(function (resolve, reject) {
        var settled = false;
        var s = document.createElement('script');
        s.async = true;
        s.dataset.gcSrc = src;
        var timer = setTimeout(function () {
          if (settled) return;
          settled = true;
          try { s.remove(); } catch (_) {}
          reject(new Error('Timeout loading ' + src));
        }, ms);
        s.onload = function () {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          s.dataset.loaded = '1';
          resolve(src);
        };
        s.onerror = function () {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          try { s.remove(); } catch (_) {}
          reject(new Error('Failed loading ' + src));
        };
        s.src = src;
        document.head.appendChild(s);
      }).catch(function () {
        return tryIndex(i + 1);
      });
    }

    return tryIndex(0);
  }

  function loadCssWithFallback(urls, timeoutMs) {
    var list = Array.isArray(urls) ? urls.filter(Boolean) : [urls].filter(Boolean);
    var ms = typeof timeoutMs === 'number' && timeoutMs > 0 ? timeoutMs : 2500;

    function tryIndex(i) {
      if (i >= list.length) {
        return Promise.resolve(false);
      }
      var href = list[i];
      if (document.querySelector('link[href="' + href + '"]')) {
        return Promise.resolve(true);
      }
      return new Promise(function (resolve) {
        var settled = false;
        var link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = href;
        var timer = setTimeout(function () {
          if (settled) return;
          settled = true;
          resolve(false);
        }, ms);
        link.onload = function () {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          resolve(true);
        };
        link.onerror = function () {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          try { link.remove(); } catch (_) {}
          resolve(false);
        };
        document.head.appendChild(link);
      }).then(function (ok) {
        return ok ? true : tryIndex(i + 1);
      });
    }

    return tryIndex(0);
  }

  var TOKEN_RE = /\/\/[^\n]*|\/\*[\s\S]*?\*\/|#[^\n]*|`(?:\\.|[^`\\])*`|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:async|await|break|case|catch|class|const|continue|def|default|delete|do|elif|else|enum|export|extends|false|finally|for|from|fn|func|function|if|impl|import|in|interface|let|match|new|none|null|pub|raise|return|self|static|struct|super|switch|this|throw|trait|true|try|type|typeof|undefined|var|void|while|with|yield|None|True|False)\b|\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b/gi;
  var KW_SET = new Set([
    'async', 'await', 'break', 'case', 'catch', 'class', 'const', 'continue', 'def', 'default',
    'delete', 'do', 'elif', 'else', 'enum', 'export', 'extends', 'false', 'finally', 'for', 'from',
    'fn', 'func', 'function', 'if', 'impl', 'import', 'in', 'interface', 'let', 'match', 'new',
    'none', 'null', 'pub', 'raise', 'return', 'self', 'static', 'struct', 'super', 'switch',
    'this', 'throw', 'trait', 'true', 'try', 'type', 'typeof', 'undefined', 'var', 'void',
    'while', 'with', 'yield', 'None', 'True', 'False'
  ]);

  function highlightElement(el) {
    if (!el || el.dataset.gcHighlighted === '1') return;
    var text = el.textContent || '';
    if (!text) return;
    var out = [];
    var last = 0;
    TOKEN_RE.lastIndex = 0;
    var m;
    while ((m = TOKEN_RE.exec(text)) !== null) {
      if (m.index > last) {
        out.push(escHtml(text.slice(last, m.index)));
      }
      var tok = m[0];
      var cls = 'gc-tok-kw';
      if (tok.startsWith('//') || tok.startsWith('/*') || tok.startsWith('#')) {
        cls = 'gc-tok-com';
      } else if (tok.startsWith('"') || tok.startsWith("'") || tok.startsWith('`')) {
        cls = 'gc-tok-str';
      } else if (/^\d/.test(tok)) {
        cls = 'gc-tok-num';
      } else if (KW_SET.has(tok)) {
        cls = 'gc-tok-kw';
      }
      out.push('<span class="' + cls + '">' + escHtml(tok) + '</span>');
      last = TOKEN_RE.lastIndex;
    }
    if (last < text.length) {
      out.push(escHtml(text.slice(last)));
    }
    el.innerHTML = out.join('');
    el.dataset.gcHighlighted = '1';
  }

  var LATEX_SYMBOLS = {
    '\\alpha': 'α', '\\beta': 'β', '\\gamma': 'γ', '\\delta': 'δ', '\\epsilon': 'ε',
    '\\theta': 'θ', '\\lambda': 'λ', '\\mu': 'μ', '\\pi': 'π', '\\sigma': 'σ',
    '\\phi': 'φ', '\\omega': 'ω', '\\Sigma': 'Σ', '\\Pi': 'Π', '\\Omega': 'Ω',
    '\\Delta': 'Δ', '\\infty': '∞', '\\pm': '±', '\\times': '×', '\\div': '÷',
    '\\cdot': '·', '\\leq': '≤', '\\geq': '≥', '\\neq': '≠', '\\approx': '≈',
    '\\equiv': '≡', '\\in': '∈', '\\notin': '∉', '\\subset': '⊂', '\\subseteq': '⊆',
    '\\cup': '∪', '\\cap': '∩', '\\rightarrow': '→', '\\to': '→', '\\leftarrow': '←',
    '\\Rightarrow': '⇒', '\\leftrightarrow': '↔', '\\forall': '∀', '\\exists': '∃',
    '\\partial': '∂', '\\nabla': '∇', '\\sum': '∑', '\\prod': '∏', '\\int': '∫',
    '\\sqrt': '√', '\\ldots': '…', '\\dots': '…'
  };

  function renderMathToHtml(expr, displayMode) {
    var htmlStr = escHtml(expr || '');
    htmlStr = htmlStr.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, function (_, num, den) {
      return '<span class="gc-math-frac"><span class="gc-math-num">' + num + '</span><span class="gc-math-den">' + den + '</span></span>';
    });
    htmlStr = htmlStr.replace(/\\sqrt\{([^{}]+)\}/g, '√(<span class="gc-math-root">$1</span>)');
    htmlStr = htmlStr.replace(/\^\{([^{}]+)\}|\^([A-Za-z0-9])/g, function (_, g1, g2) {
      return '<sup>' + (g1 || g2) + '</sup>';
    });
    htmlStr = htmlStr.replace(/_\{([^{}]+)\}|_([A-Za-z0-9])/g, function (_, g1, g2) {
      return '<sub>' + (g1 || g2) + '</sub>';
    });
    Object.keys(LATEX_SYMBOLS).forEach(function (k) {
      htmlStr = htmlStr.split(k).join(LATEX_SYMBOLS[k]);
    });
    var tag = displayMode ? 'div' : 'span';
    var cls = displayMode ? 'gc-math-block' : 'gc-math-inline';
    return '<' + tag + ' class="' + cls + '">' + htmlStr + '</' + tag + '>';
  }

  function renderMermaidSvg(code) {
    var lines = String(code || '')
      .split(/\r?\n/)
      .map(function (l) { return l.trim(); })
      .filter(function (l) { return l && !l.startsWith('%%'); });
    var nodes = [];
    var nodeMap = {};
    var edges = [];

    function ensureNode(rawToken) {
      var tok = String(rawToken || '').trim();
      var m = tok.match(/^([A-Za-z0-9_.\-]+)\s*(?:\[\s*"?([^"\]]+)"?\s*\]|\(\s*"?([^"\)]+)"?\s*\)|\{\s*"?([^"\}]+)"?\s*\})?/);
      var id = m ? m[1] : tok.replace(/[^A-Za-z0-9_.\-]/g, '_');
      var label = (m && (m[2] || m[3] || m[4])) || id;
      if (!nodeMap[id]) {
        nodeMap[id] = { id: id, label: label };
        nodes.push(nodeMap[id]);
      } else if (label !== id && nodeMap[id].label === id) {
        nodeMap[id].label = label;
      }
      return id;
    }

    lines.forEach(function (line) {
      if (/^(flowchart|graph|sequenceDiagram|stateDiagram|classDiagram|erDiagram)\b/i.test(line)) return;
      var arrowMatch = line.match(/^(.*?)\s*(?:--+>?|\.\.+>?|==+>?|->>|-->>)\s*(?:\|([^|]+)\|\s*)?(.*)$/);
      if (arrowMatch) {
        var leftPart = arrowMatch[1].trim();
        var edgeLabel = (arrowMatch[2] || '').trim();
        var rightPart = arrowMatch[3].trim();
        var seqColon = rightPart.match(/^([^:]+):\s*(.+)$/);
        if (seqColon && !edgeLabel) {
          rightPart = seqColon[1].trim();
          edgeLabel = seqColon[2].trim();
        }
        var fromId = ensureNode(leftPart);
        var toId = ensureNode(rightPart);
        edges.push({ from: fromId, to: toId, label: edgeLabel });
      }
    });

    if (!nodes.length) {
      return '<pre class="gc-mermaid-fallback"><code>' + escHtml(code) + '</code></pre>';
    }

    var boxW = 160;
    var boxH = 42;
    var gapX = 56;
    var padX = 28;
    var padY = 34;
    var cols = Math.max(1, Math.min(4, nodes.length));
    var rows = Math.ceil(nodes.length / cols);
    var width = padX * 2 + cols * boxW + Math.max(0, cols - 1) * gapX;
    var height = padY * 2 + rows * (boxH + 54);

    nodes.forEach(function (n, idx) {
      var col = idx % cols;
      var row = Math.floor(idx / cols);
      n.x = padX + col * (boxW + gapX);
      n.y = padY + row * (boxH + 54);
    });

    var svg = [];
    svg.push('<svg class="gc-mermaid-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + width + ' ' + height + '" width="100%" style="max-width:' + width + 'px;height:auto;">');
    svg.push('<defs><marker id="gc-arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="var(--accent, #5e81ac)" /></marker></defs>');

    edges.forEach(function (e) {
      var a = nodeMap[e.from];
      var b = nodeMap[e.to];
      if (!a || !b) return;
      var x1 = a.x + boxW / 2;
      var y1 = a.y + boxH / 2;
      var x2 = b.x + boxW / 2;
      var y2 = b.y + boxH / 2;
      svg.push('<line x1="' + x1 + '" y1="' + y1 + '" x2="' + x2 + '" y2="' + y2 + '" stroke="var(--accent, #5e81ac)" stroke-width="1.6" marker-end="url(#gc-arrow)" />');
      if (e.label) {
        var mx = Math.round((x1 + x2) / 2);
        var my = Math.round((y1 + y2) / 2) - 4;
        svg.push('<text x="' + mx + '" y="' + my + '" text-anchor="middle" fill="var(--text-muted, #9ca3af)" font-size="11" font-family="sans-serif">' + escHtml(e.label.slice(0, 28)) + '</text>');
      }
    });

    nodes.forEach(function (n) {
      svg.push('<rect x="' + n.x + '" y="' + n.y + '" width="' + boxW + '" height="' + boxH + '" rx="8" fill="var(--surface-2, #181b22)" stroke="var(--border, #2e3440)" stroke-width="1.4" />');
      svg.push('<text x="' + (n.x + boxW / 2) + '" y="' + (n.y + 25) + '" text-anchor="middle" fill="var(--text, #e5e7eb)" font-size="12" font-family="sans-serif">' + escHtml(n.label.slice(0, 22)) + '</text>');
    });

    svg.push('</svg>');
    return svg.join('');
  }

  function stripAnsi(str) {
    return String(str || '').replace(/\x1B\[[0-9;?]*[ -/]*[@-~]|\x1B\][^\x07]*\x07/g, '');
  }

  function OfflineTerminal(opts) {
    this.options = opts || {};
    this._dataListeners = [];
    this._root = null;
    this._output = null;
    this._input = null;
    this._textBuffer = '';
  }

  OfflineTerminal.prototype.open = function (container) {
    var self = this;
    container.innerHTML = '';
    var wrap = document.createElement('div');
    wrap.className = 'gc-offline-term';
    var pre = document.createElement('pre');
    pre.className = 'gc-offline-term-out';
    pre.textContent = self._textBuffer;
    var promptRow = document.createElement('div');
    promptRow.className = 'gc-offline-term-input-row';
    var promptSig = document.createElement('span');
    promptSig.className = 'gc-offline-term-sig';
    promptSig.textContent = '>';
    var input = document.createElement('input');
    input.type = 'text';
    input.className = 'gc-offline-term-input';
    input.placeholder = 'Type command & press Enter (Offline Terminal Mode)...';
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        var cmd = input.value + '\r';
        input.value = '';
        self._emitData(cmd);
      } else if (e.ctrlKey && e.key.toLowerCase() === 'c') {
        e.preventDefault();
        self._emitData('\x03');
      }
    });
    promptRow.appendChild(promptSig);
    promptRow.appendChild(input);
    wrap.appendChild(pre);
    wrap.appendChild(promptRow);
    container.appendChild(wrap);
    self._root = wrap;
    self._output = pre;
    self._input = input;
  };

  OfflineTerminal.prototype.onData = function (fn) {
    if (typeof fn === 'function') this._dataListeners.push(fn);
  };

  OfflineTerminal.prototype._emitData = function (chunk) {
    this._dataListeners.forEach(function (fn) {
      try { fn(chunk); } catch (_) {}
    });
  };

  OfflineTerminal.prototype.write = function (chunk) {
    var clean = stripAnsi(chunk);
    this._textBuffer += clean;
    if (this._textBuffer.length > 120000) {
      this._textBuffer = this._textBuffer.slice(-80000);
    }
    if (this._output) {
      this._output.textContent = this._textBuffer;
      this._output.scrollTop = this._output.scrollHeight;
    }
  };

  OfflineTerminal.prototype.writeln = function (line) {
    this.write(String(line || '') + '\r\n');
  };

  OfflineTerminal.prototype.clear = function () {
    this._textBuffer = '';
    if (this._output) this._output.textContent = '';
  };

  OfflineTerminal.prototype.focus = function () {
    if (this._input) this._input.focus();
  };

  OfflineTerminal.prototype.dispose = function () {
    this._dataListeners = [];
    if (this._root && this._root.parentNode) {
      this._root.parentNode.removeChild(this._root);
    }
  };

  OfflineTerminal.prototype.loadAddon = function () {};
  OfflineTerminal.prototype.cols = 100;
  OfflineTerminal.prototype.rows = 24;

  global.__GemCodeOfflineToolkit = {
    loadScriptWithFallback: loadScriptWithFallback,
    loadCssWithFallback: loadCssWithFallback,
    highlightElement: highlightElement,
    renderMathToHtml: renderMathToHtml,
    renderMermaidSvg: renderMermaidSvg,
    OfflineTerminal: OfflineTerminal
  };
})(window);
