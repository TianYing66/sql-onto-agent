/**
 * SQL-Onto-Agent Web UI
 */

const API_BASE = '/api';

// ============================================================
// Example SQLs
// ============================================================
const EXAMPLES = [
    {
        label: '缺失索引 - 慢查询',
        sql: `SELECT * FROM orders o
JOIN users u ON o.user_id = u.id
WHERE o.status = 'pending'
  AND o.create_time > '2024-01-01'
ORDER BY o.total_amount DESC
LIMIT 50;`,
        explain: `id | select_type | table | type | possible_keys | key  | rows   | Extra
1  | SIMPLE      | o     | ALL  | NULL          | NULL | 500000 | Using where; Using filesort
1  | SIMPLE      | u     | ref  | PRIMARY       | PRIMARY | 1  | NULL`,
    },
    {
        label: '大偏移量分页',
        sql: `SELECT id, username, email, create_time
FROM users
WHERE status = 'active'
ORDER BY create_time DESC
LIMIT 20 OFFSET 50000;`,
        explain: '',
    },
    {
        label: '关联子查询 - 需改写 JOIN',
        sql: `SELECT u.id, u.username,
  (SELECT COUNT(*) FROM orders o WHERE o.user_id = u.id AND o.status = 'completed') as order_count
FROM users u
WHERE u.create_time > '2024-01-01';`,
        explain: '',
    },
    {
        label: 'OR 条件索引失效',
        sql: `SELECT * FROM products
WHERE category_id = 5
   OR price < 100
ORDER BY sales_count DESC
LIMIT 30;`,
        explain: '',
    },
    {
        label: '多表 JOIN 笛卡尔积风险',
        sql: `SELECT o.*, u.username, p.title
FROM orders o, users u, products p
WHERE o.user_id = u.id
  AND o.create_time > '2024-06-01';`,
        explain: '',
    },
    {
        label: '隐式类型转换',
        sql: `SELECT * FROM user_logs
WHERE user_id = '12345'
  AND log_time > '2024-01-01'
  AND phone = 13800001111;`,
        explain: '',
    },
];

// ============================================================
// Init
// ============================================================
function init() {
    renderExamples();
    // 点击第一个示例作为默认
    if (EXAMPLES.length > 0) {
        loadExample(0);
    }
}

function renderExamples() {
    const grid = document.getElementById('examplesGrid');
    EXAMPLES.forEach((ex, i) => {
        const btn = document.createElement('button');
        btn.className = 'example-btn';
        btn.textContent = `📌 ${ex.label}`;
        btn.title = ex.sql.trim();
        btn.onclick = () => loadExample(i);
        grid.appendChild(btn);
    });
}

function loadExample(index) {
    const ex = EXAMPLES[index];
    document.getElementById('sqlInput').value = ex.sql.trim();
    document.getElementById('explainInput').value = ex.explain.trim();
    document.getElementById('userQuery').value = `请诊断这条 SQL: ${ex.label}`;
}

// ============================================================
// Actions
// ============================================================
async function runDiagnose() {
    const sql = document.getElementById('sqlInput').value.trim();
    if (!sql) {
        showToast('请输入 SQL 语句', 'error');
        return;
    }

    showLoading(true);
    hideResult();

    try {
        const res = await fetch(`${API_BASE}/diagnose`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                sql: sql,
                explain_output: document.getElementById('explainInput').value.trim() || null,
                user_query: document.getElementById('userQuery').value.trim() || null,
                db_system: document.getElementById('dbSystem').value,
                use_llm: document.getElementById('useLLM').checked,
            }),
        });

        const data = await res.json();
        showLoading(false);

        if (data.success) {
            renderReport(data.data);
        } else {
            showError(data.error || '诊断失败');
        }
    } catch (e) {
        showLoading(false);
        showError(`请求失败: ${e.message}`);
    }
}

async function runQuickDiagnose() {
    const sql = document.getElementById('sqlInput').value.trim();
    if (!sql) {
        showToast('请输入 SQL 语句', 'error');
        return;
    }

    showLoading(true);
    hideResult();

    try {
        const res = await fetch(`${API_BASE}/quick-diagnose`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                sql: sql,
                db_system: document.getElementById('dbSystem').value,
            }),
        });

        const data = await res.json();
        showLoading(false);

        if (data.success) {
            renderQuickReport(data.data);
        } else {
            showError(data.error || '快速诊断失败');
        }
    } catch (e) {
        showLoading(false);
        showError(`请求失败: ${e.message}`);
    }
}

function clearAll() {
    document.getElementById('sqlInput').value = '';
    document.getElementById('explainInput').value = '';
    document.getElementById('userQuery').value = '';
    hideResult();
    document.getElementById('resultContainer').innerHTML = `
        <div class="empty-state">
            <div class="empty-icon">🧠</div>
            <h3>SQL-Onto-Agent 就绪</h3>
            <p>在左侧输入 SQL 语句，点击「完整诊断」开始分析</p>
            <div class="feature-list">
                <div class="feature-item">🔍 SQL 结构解析与问题检测</div>
                <div class="feature-item">🧠 数据库运维本体语义推理</div>
                <div class="feature-item">🚨 故障模式智能匹配</div>
                <div class="feature-item">🔧 优化策略精准推荐</div>
                <div class="feature-item">🤖 大模型深度分析（可选）</div>
            </div>
        </div>`;
}

async function copyReport() {
    const container = document.getElementById('resultContainer');
    const text = container.innerText;
    try {
        await navigator.clipboard.writeText(text);
        showToast('✅ 已复制到剪贴板', 'success');
    } catch {
        showToast('复制失败', 'error');
    }
}

// ============================================================
// Render
// ============================================================
function renderReport(data) {
    const container = document.getElementById('resultContainer');
    let html = '<div class="markdown-report">';

    // Overall severity
    const severity = data.overall_severity || 'medium';
    const sevEmoji = { critical: '🔴', high: '🟠', medium: '🟡', low: '🟢' };
    html += `<h1>${sevEmoji[severity] || '⚪'} SQL 诊断报告</h1>`;
    html += `<p><strong>总体评估:</strong> <span class="severity-${severity}">${severity.toUpperCase()}</span></p>`;

    // Original SQL
    html += '<h2>📝 原始 SQL</h2>';
    html += `<pre><code>${escapeHtml(data.original_sql)}</code></pre>`;

    // Issues found
    if (data.issues_found && data.issues_found.length > 0) {
        html += `<h2>⚠️ 发现 ${data.issues_found.length} 个问题</h2>`;
        data.issues_found.forEach((issue, i) => {
            html += `
            <div class="issue-card">
                <div class="issue-header">
                    <span class="severity-${issue.severity}">[${issue.severity}]</span>
                    <span class="issue-type">${issue.type}</span>
                    <span style="color: var(--text-muted); font-size: 0.75rem">来源: ${issue.source}</span>
                </div>
                <div class="issue-desc">${escapeHtml(issue.description)}</div>
            </div>`;
        });
    } else {
        html += '<p>✅ 未发现明显问题</p>';
    }

    // Ontology reasoning
    if (data.ontology_reasoning) {
        const r = data.ontology_reasoning;
        html += '<h2>🧠 本体推理结果</h2>';

        if (r.matched_issues && r.matched_issues.length > 0) {
            html += '<h3>匹配的问题类型</h3><ul>';
            r.matched_issues.forEach(([name, sev, desc]) => {
                html += `<li><strong>${name}</strong> [${sev}]: ${escapeHtml(desc)}</li>`;
            });
            html += '</ul>';
        }

        if (r.recommended_strategies && r.recommended_strategies.length > 0) {
            html += '<h3>推荐的优化策略</h3>';
            r.recommended_strategies.forEach(([sName, effectiveness, desc, sqlTpl]) => {
                html += `
                <div class="strategy-card">
                    <strong>🔧 ${sName}</strong> <span style="color: var(--success)">[${effectiveness}]</span>
                    <p style="color: var(--text-secondary)">${escapeHtml(desc)}</p>
                    ${sqlTpl ? `<pre><code>${escapeHtml(sqlTpl)}</code></pre>` : ''}
                </div>`;
            });
        }

        if (r.reasoning_path && r.reasoning_path.length > 0) {
            html += '<details><summary style="cursor:pointer; color: var(--text-muted)">推理路径</summary><ul>';
            r.reasoning_path.forEach(p => {
                html += `<li style="font-family: var(--font-mono); font-size: 0.8rem">${escapeHtml(p)}</li>`;
            });
            html += '</ul></details>';
        }
    }

    // Fault patterns
    if (data.fault_patterns && data.fault_patterns.length > 0) {
        html += '<h2>🚨 匹配的故障模式</h2>';
        data.fault_patterns.forEach(fp => {
            html += `
            <div class="fault-card">
                <strong>⚠️ ${fp.name}</strong> <span class="severity-${fp.severity}">[${fp.severity}]</span>
                <p>${escapeHtml(fp.description || '')}</p>
                ${fp.root_causes && fp.root_causes.length > 0 ?
                    `<p><strong>根因:</strong> ${fp.root_causes.map(escapeHtml).join(', ')}</p>` : ''}
                ${fp.diagnosis_steps && fp.diagnosis_steps.length > 0 ?
                    `<p><strong>排查:</strong> ${fp.diagnosis_steps.map(s => escapeHtml(s)).join(' → ')}</p>` : ''}
            </div>`;
        });
    }

    // LLM Analysis
    if (data.llm_analysis) {
        html += '<h2>🤖 AI 深度分析</h2>';
        html += `<div style="white-space: pre-wrap">${simpleMarkdown(escapeHtml(data.llm_analysis))}</div>`;
    }

    // EXPLAIN analysis
    if (data.explain_analysis) {
        html += '<h2>📊 执行计划分析</h2>';
        const ea = data.explain_analysis;
        if (ea.warnings && ea.warnings.length > 0) {
            ea.warnings.forEach(w => {
                html += `<p class="severity-${w.severity}">⚠️ [${w.type}] ${escapeHtml(w.message)}</p>`;
            });
        }
        html += `<p><strong>评估:</strong> ${escapeHtml(ea.overall_assessment || '')}</p>`;
    }

    html += '</div>';
    container.innerHTML = html;
    container.scrollTop = 0;
}

function renderQuickReport(data) {
    const container = document.getElementById('resultContainer');
    let html = '<div class="markdown-report">';

    html += `<h1>⚡ 快速诊断</h1>`;
    html += `<p><strong>严重程度:</strong> <span class="severity-${data.severity}">${data.severity.toUpperCase()}</span></p>`;

    if (data.issues && data.issues.length > 0) {
        html += `<h2>问题 (${data.issues.length})</h2>`;
        data.issues.forEach(i => {
            html += `<div class="issue-card"><strong>${i.type}</strong>: ${escapeHtml(i.description)}</div>`;
        });
    }

    if (data.recommendations && data.recommendations.length > 0) {
        html += '<h2>建议</h2>';
        data.recommendations.forEach(r => {
            html += `<div class="strategy-card"><strong>${r.name}</strong>: ${escapeHtml(r.description)}</div>`;
        });
    }

    html += '</div>';
    container.innerHTML = html;
}

// ============================================================
// Helpers
// ============================================================
function showLoading(show) {
    document.getElementById('loadingState').classList.toggle('hidden', !show);
    document.getElementById('btnDiagnose').disabled = show;
    document.getElementById('btnQuick').disabled = show;
}

function hideResult() {
    // keep container, let render replace content
}

function showError(msg) {
    document.getElementById('resultContainer').innerHTML = `
        <div class="empty-state">
            <div class="empty-icon">😞</div>
            <h3>出错了</h3>
            <p>${escapeHtml(msg)}</p>
        </div>`;
}

function showToast(msg, type) {
    // Simple toast implementation
    const toast = document.createElement('div');
    toast.style.cssText = `
        position: fixed;
        bottom: 2rem;
        right: 2rem;
        padding: 0.75rem 1.25rem;
        background: ${type === 'error' ? 'var(--danger)' : 'var(--success)'};
        color: white;
        border-radius: var(--radius);
        font-weight: 600;
        z-index: 999;
        animation: fadeIn 0.3s ease;
    `;
    toast.textContent = msg;
    document.body.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transition = 'opacity 0.3s';
        setTimeout(() => toast.remove(), 300);
    }, 2000);
}

function escapeHtml(text) {
    if (!text) return '';
    const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    return text.replace(/[&<>"']/g, c => map[c]);
}

function simpleMarkdown(text) {
    // Bold
    text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    // Code blocks
    text = text.replace(/```(\w*)\n([\s\S]*?)```/g, '<pre><code>$2</code></pre>');
    // Inline code
    text = text.replace(/`(.+?)`/g, '<code>$1</code>');
    // Line breaks
    text = text.replace(/\n/g, '<br>');
    return text;
}

// Init on load
document.addEventListener('DOMContentLoaded', init);
