/* author: duanwei */
const state = {
  view: 'overview',
  overview: null,
  skills: [],
  skillKeyword: '',
  skillFilter: 'all',
  selectedSkills: new Set(),
  visibleSkills: [],
  coverage: {},
  mcp: null,
  mcpKeyword: '',
  agents: [],
  currentAgent: null,
  currentSkill: null,
  exports: [],
  loadingCount: 0,
};

const PAGE_META = {
  overview: ['总览', '本机所有 AI 工具的技能与 MCP 配置'],
  skills: ['技能库', '维护一套技能，分发给所有 AI 工具'],
  mcp: ['MCP 服务', '集中查看与编辑各工具的 MCP 配置'],
  agents: ['规则与 Agents', 'AGENTS.md、CLAUDE.md 与共享规则'],
  export: ['打包导出', '把技能打包成 zip，随时迁移或备份'],
};

const TOOL_STATE_TEXT = {
  link: '软链',
  'link-other': '软链（指向别处）',
  copy: '独立副本',
  'copy-stale': '副本已过期',
  'copy-broken': '副本缺少 SKILL.md',
  broken: '断链',
  missing: '未安装',
};

function $(selector) { return document.querySelector(selector); }
function $all(selector) { return Array.from(document.querySelectorAll(selector)); }
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
}
function formatBytes(bytes) {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let index = 0;
  let value = bytes;
  while (value >= 1024 && index < units.length - 1) { value /= 1024; index += 1; }
  return `${value.toFixed(value >= 100 || index === 0 ? 0 : 1)} ${units[index]}`;
}
function debounce(fn, wait = 220) {
  let timer = null;
  return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), wait); };
}

function showLoading() {
  state.loadingCount += 1;
  $('#loading-mask').hidden = false;
}
function hideLoading() {
  state.loadingCount = Math.max(0, state.loadingCount - 1);
  if (!state.loadingCount) $('#loading-mask').hidden = true;
}

async function api(path, options = {}) {
  const init = { method: options.method || 'GET', headers: {} };
  if (options.body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, init);
  const data = await response.json().catch(() => ({ ok: false, error: `HTTP ${response.status}` }));
  if (!response.ok || data.ok === false) {
    throw new Error(data.error || `请求失败 (${response.status})`);
  }
  return data;
}

function toast(message, type = 'ok', timeout = 3200) {
  const node = document.createElement('div');
  node.className = `toast ${type}`;
  node.innerHTML = `<span>${type === 'ok' ? '✓' : '!'}</span><span>${escapeHtml(message)}</span>`;
  $('#toast-wrap').appendChild(node);
  setTimeout(() => node.remove(), timeout);
}

function confirmAction(message) {
  return window.confirm(message);
}

/* ---------------- 导航 ---------------- */
function switchView(view, silent = false) {
  state.view = view;
  $all('.nav-item').forEach((item) => item.classList.toggle('active', item.dataset.view === view));
  $all('.view').forEach((item) => item.classList.toggle('active', item.id === `view-${view}`));
  const [title, subtitle] = PAGE_META[view];
  $('#page-title').textContent = title;
  $('#page-subtitle').textContent = subtitle;
  $('#global-search-wrap').hidden = view !== 'skills';
  if (silent) return;
  if (view === 'overview') loadOverview();
  if (view === 'export') loadExports();
}

async function loadMeta() {
  try {
    const data = await api('/api/meta');
    const lastSync = data.state?.lastSync;
    $('#sync-time').textContent = lastSync ? `上次同步：${lastSync}` : '尚未同步';
  } catch (error) {
    /* 静默失败，不打断主流程 */
  }
}

/* ---------------- 总览 ---------------- */
async function loadOverview() {
  try {
    const data = await api('/api/overview');
    state.overview = data.overview;
    renderOverview();
    updateBadges();
  } catch (error) {
    toast(error.message, 'bad');
  }
}

function renderOverview() {
  const overview = state.overview;
  if (!overview) return;
  $('#nav-skill-count').textContent = overview.skillCount;
  $('#nav-mcp-count').textContent = overview.mcpCount;
  $('#master-path').textContent = overview.masterPath.replace(/^\/Users\/[^/]+/, '~');

  const anomaly = overview.brokenCount + overview.staleCount;
  const stats = [
    { label: '技能总数', value: overview.skillCount, foot: `主库 ${formatBytes(overview.totalSize)}`, tone: '' },
    { label: '已接入工具', value: overview.toolCount, foot: `${overview.managedToolCount} 个工具启用技能目录`, tone: 'ok' },
    { label: 'MCP 服务', value: overview.mcpUniqueCount, foot: `共 ${overview.mcpCount} 条工具配置`, tone: 'warn' },
    { label: '异常项', value: anomaly + overview.missingCount, foot: `断链 ${overview.brokenCount} · 过期 ${overview.staleCount} · 缺失 ${overview.missingCount}`, tone: 'bad' },
  ];
  $('#stat-grid').innerHTML = stats.map((item) => `
    <div class="stat-card ${item.tone}">
      <div class="stat-label">${item.label}</div>
      <div class="stat-value">${item.value}</div>
      <div class="stat-foot">${escapeHtml(item.foot)}</div>
    </div>`).join('');

  const rows = overview.tools.filter((tool) => tool.installed).map((tool) => {
    const { counts } = tool;
    let status = '<span class="status ok"><i class="dot ok"></i>已同步</span>';
    if (!tool.sourceOnly && (counts.broken > 0 || counts.stale > 0 || counts.missing > 0)) {
      status = '<span class="status warn"><i class="dot warn"></i>有差异</span>';
    }
    if (tool.sourceOnly) status = '<span class="status idle">技能源</span>';
    const mcpCount = overview.mcpServers.filter((server) => server.toolId === tool.id).length;
    const detail = `链接 ${counts.link} · 副本 ${counts.copy}${counts.stale ? ` · 过期 ${counts.stale}` : ''}${counts.missing ? ` · 缺失 ${counts.missing}` : ''}${counts.broken ? ` · 断链 ${counts.broken}` : ''}`;
    const action = tool.sourceOnly
      ? '<button class="ghost-btn small" disabled>只读源</button>'
      : `<button class="ghost-btn small" data-sync-tool="${escapeHtml(tool.id)}">同步</button>`;
    return `<tr>
      <td><div class="tool-cell"><span class="badge">${escapeHtml(tool.badge || tool.name.slice(0, 2))}</span>
        <div><strong>${escapeHtml(tool.name)}</strong><span class="muted small">${escapeHtml(tool.skillsDir.replace(/^\/Users\/[^/]+/, '~'))}</span></div></div></td>
      <td class="muted">${escapeHtml(tool.vendor)}</td>
      <td><div class="skill-count"><strong>${counts.total}</strong><span class="muted small">${escapeHtml(detail)}</span></div></td>
      <td>${status}</td>
      <td class="muted">${mcpCount}</td>
      <td class="right">${action}</td>
    </tr>`;
  });
  $('#tool-table tbody').innerHTML = rows.join('');

  const differences = state.mcp ? state.mcp.differences : [];
  $('#mcp-diff-list').innerHTML = differences.length
    ? differences.slice(0, 8).map((item) => `
      <div class="compact-item">
        <div class="compact-main"><strong>${escapeHtml(item.name)}</strong><span class="muted small">${escapeHtml(item.tools.join('、'))}</span></div>
        <span class="chip warn">${item.variants} 种参数</span>
      </div>`).join('')
    : '<div class="compact-item"><div class="compact-main"><span class="muted small">没有发现同名 MCP 参数差异</span></div></div>';

  const health = [];
  overview.tools.filter((tool) => !tool.sourceOnly).forEach((tool) => {
    if (tool.counts.broken) health.push({ title: `${tool.name} 有 ${tool.counts.broken} 个断链技能`, tone: 'bad' });
    if (tool.counts.stale) health.push({ title: `${tool.name} 有 ${tool.counts.stale} 个技能副本已过期`, tone: 'warn' });
    if (tool.counts.missing > 0) health.push({ title: `${tool.name} 缺少 ${tool.counts.missing} 个主库技能`, tone: 'warn' });
  });
  $('#health-list').innerHTML = health.length
    ? health.slice(0, 9).map((item) => `
      <div class="compact-item"><div class="compact-main"><span class="small">${escapeHtml(item.title)}</span></div>
      <span class="chip ${item.tone}">${item.tone === 'bad' ? '需处理' : '建议同步'}</span></div>`).join('')
    : '<div class="compact-item"><span class="chip ok">全部正常</span></div>';
}

/* ---------------- 技能库 ---------------- */
async function loadSkills() {
  try {
    const data = await api('/api/skills?coverage=1');
    state.skills = data.skills;
    state.coverage = data.coverage || {};
    renderSkills();
    updateBadges();
  } catch (error) {
    toast(error.message, 'bad');
  }
}

function renderSkills() {
  const keyword = state.skillKeyword.trim().toLowerCase();
  let list = state.skills;
  if (state.skillFilter === 'link') list = list.filter((skill) => skill.isLink);
  if (state.skillFilter === 'copy') list = list.filter((skill) => !skill.isLink);
  if (state.skillFilter === 'external') list = list.filter((skill) => skill.source !== '共享主库');
  if (keyword) {
    list = list.filter((skill) => skill.name.toLowerCase().includes(keyword) || (skill.description || '').toLowerCase().includes(keyword));
  }
  state.visibleSkills = list;
  $('#skill-empty').hidden = list.length > 0;
  $('#skill-grid').innerHTML = list.map((skill) => {
    const selected = state.selectedSkills.has(skill.name);
    return `<div class="skill-card ${selected ? 'selected' : ''}" data-skill="${escapeHtml(skill.name)}">
      <div class="skill-top">
        <input type="checkbox" class="skill-check" data-check="${escapeHtml(skill.name)}" ${selected ? 'checked' : ''}>
        <span class="chip">${escapeHtml(skill.source)}</span>
        <span class="skill-version">${escapeHtml(skill.version || '未标注版本')}</span>
      </div>
      <h3>${escapeHtml(skill.name)}</h3>
      <p>${escapeHtml(skill.description || '暂无描述')}</p>
      <div class="skill-meta"><span>${skill.fileCount} 个文件</span><span>${formatBytes(skill.sizeBytes)}</span><span>${escapeHtml(skill.updatedAt)}</span>${state.coverage[skill.name] ? `<span class="coverage">工具 ${state.coverage[skill.name].enabled}/${state.coverage[skill.name].total}</span>` : ''}</div>
    </div>`;
  }).join('');
  $('#skill-grid').querySelectorAll('.skill-card').forEach((card) => {
    card.addEventListener('click', (event) => {
      if (event.target.closest('.skill-check')) return;
      openSkillDrawer(card.dataset.skill);
    });
  });
  $('#skill-grid').querySelectorAll('.skill-check').forEach((checkbox) => {
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) state.selectedSkills.add(checkbox.dataset.check);
      else state.selectedSkills.delete(checkbox.dataset.check);
      checkbox.closest('.skill-card').classList.toggle('selected', checkbox.checked);
      $('#select-all-skills').checked = list.length > 0 && list.every((skill) => state.selectedSkills.has(skill.name));
    });
  });
}

async function openSkillDrawer(skillName) {
  showLoading();
  try {
    const data = await api(`/api/skills/${encodeURIComponent(skillName)}`);
    state.currentSkill = data;
    $('#drawer-title').textContent = skillName;
    $('#drawer-subtitle').textContent = `${data.skill.fileCount} 个文件 · ${formatBytes(data.skill.sizeBytes)} · ${data.skill.source}`;
    $('#skill-content').value = data.content;
    $('#skill-content').readOnly = !data.skill.writable;
    $('#btn-skill-save').disabled = !data.skill.writable;
    $('#skill-file-state').textContent = data.skill.writable ? '可编辑，保存前自动备份' : '外部软链技能，只读';
    renderSkillTree(data.tree);
    renderToolSwitches(data.toolStates);
    switchDrawerTab('content');
    $('#drawer').hidden = false;
    $('#drawer-mask').hidden = false;
  } catch (error) {
    toast(error.message, 'bad');
  } finally {
    hideLoading();
  }
}

function renderSkillTree(tree) {
  const renderNodes = (nodes, depth = 0) => nodes.map((node) => {
    const size = node.isDir ? '' : `<span class="size">${formatBytes(node.size)}</span>`;
    const children = node.children && node.children.length ? renderNodes(node.children, depth + 1) : '';
    return `<div class="tree-node ${depth === 0 ? 'root' : ''}">
      <div class="tree-name ${node.isDir ? 'is-dir' : ''}"><span>${node.isDir ? '▸' : '·'}</span><span>${escapeHtml(node.name)}</span>${size}</div>
      ${children}
    </div>`;
  }).join('');
  $('#skill-tree').innerHTML = renderNodes(tree);
}

function renderToolSwitches(toolStates) {
  $('#tool-switches').innerHTML = toolStates.filter((tool) => !tool.sourceOnly).map((tool) => {
    const enabled = tool.enabled;
    return `<div class="switch-item">
      <div><strong>${escapeHtml(tool.toolName)}</strong><span class="muted small">${escapeHtml(TOOL_STATE_TEXT[tool.state] || tool.state)}</span></div>
      <label class="switch"><input type="checkbox" data-tool-toggle="${escapeHtml(tool.toolId)}" ${enabled ? 'checked' : ''}><span></span></label>
    </div>`;
  }).join('');
  $('#tool-switches').querySelectorAll('[data-tool-toggle]').forEach((input) => {
    input.addEventListener('change', async () => {
      const toolId = input.dataset.toolToggle;
      const enabled = input.checked;
      input.disabled = true;
      try {
        const data = await api(`/api/skills/${encodeURIComponent(state.currentSkill.skill.name)}/toggle`, {
          method: 'POST', body: { toolId, enabled, mode: 'link' },
        });
        toast(`${enabled ? '已启用' : '已移除'}：${toolId}`, 'ok');
        renderToolSwitches(data.toolStates);
        loadOverview();
        loadSkills();
      } catch (error) {
        input.checked = !enabled;
        toast(error.message, 'bad');
      } finally {
        input.disabled = false;
      }
    });
  });
}

function switchDrawerTab(tab) {
  $all('.drawer-tabs button').forEach((button) => button.classList.toggle('active', button.dataset.drawerTab === tab));
  $all('.drawer-pane').forEach((pane) => pane.classList.toggle('active', pane.id === `pane-${tab}`));
}

async function saveSkillContent() {
  if (!state.currentSkill) return;
  const button = $('#btn-skill-save');
  button.disabled = true;
  try {
    await api(`/api/skills/${encodeURIComponent(state.currentSkill.skill.name)}/file`, {
      method: 'PUT', body: { path: 'SKILL.md', content: $('#skill-content').value },
    });
    toast('SKILL.md 已保存，原文件已备份');
    openSkillDrawer(state.currentSkill.skill.name);
    loadSkills();
  } catch (error) {
    toast(error.message, 'bad');
  } finally {
    button.disabled = false;
  }
}

/* ---------------- MCP ---------------- */
async function loadMcp() {
  try {
    state.mcp = await api('/api/mcp');
    renderMcp();
  } catch (error) {
    toast(error.message, 'bad');
  }
}

function renderMcp() {
  if (!state.mcp) return;
  const keyword = state.mcpKeyword.trim().toLowerCase();
  const groups = Object.entries(state.mcp.groups)
    .filter(([name]) => !keyword || name.toLowerCase().includes(keyword))
    .sort(([a], [b]) => a.localeCompare(b));
  $('#mcp-grid').innerHTML = groups.map(([name, servers]) => `
    <div class="mcp-card">
      <div class="mcp-head"><h3>${escapeHtml(name)}</h3><span class="chip">${servers.length} 个工具</span></div>
      <div class="mcp-tools">
        ${servers.map((server) => `<button class="mcp-tool" data-mcp-tool="${escapeHtml(server.toolId)}">
          <span>${escapeHtml(server.toolName)}</span>
          <span>${escapeHtml(server.command || server.url || server.transport)}</span>
        </button>`).join('')}
      </div>
    </div>`).join('') || '<div class="empty">没有匹配的 MCP 服务</div>';
  $('#mcp-grid').querySelectorAll('[data-mcp-tool]').forEach((button) => {
    button.addEventListener('click', () => openMcpDrawer(button.dataset.mcpTool));
  });
}

async function openMcpDrawer(toolId) {
  showLoading();
  try {
    const data = await api(`/api/mcp/${encodeURIComponent(toolId)}`);
    const files = data.config.files;
    const selected = files.find((file) => file.exists) || files[0];
    state.currentMcp = { toolId, file: selected.path, files };
    $('#mcp-drawer-title').textContent = `${data.config.toolName} · MCP 配置`;
    $('#mcp-content').value = selected.content || '';
    const select = $('#mcp-file-select');
    select.innerHTML = files.map((file) => `<option value="${escapeHtml(file.path)}" ${file.path === selected.path ? 'selected' : ''}>${escapeHtml(file.path.replace(/^\/Users\/[^/]+/, '~'))}${file.exists ? '' : '（不存在）'}</option>`).join('');
    select.hidden = files.length < 2;
    $('#mcp-drawer-subtitle').textContent = selected.exists ? '编辑原始配置文件' : '文件尚不存在，保存后将创建';
    $('#mcp-file-hint').textContent = files.filter((file) => file.exists).length + ' / ' + files.length + ' 个配置文件存在';
    $('#btn-mcp-save').disabled = false;
    $('#mcp-drawer').hidden = false;
    $('#mcp-drawer-mask').hidden = false;
  } catch (error) {
    toast(error.message, 'bad');
  } finally {
    hideLoading();
  }
}

async function saveMcpContent() {
  if (!state.currentMcp) return;
  try {
    await api(`/api/mcp/${encodeURIComponent(state.currentMcp.toolId)}`, {
      method: 'PUT', body: { path: state.currentMcp.file, content: $('#mcp-content').value },
    });
    toast('MCP 配置已保存，原文件已备份');
    loadMcp();
    loadOverview();
  } catch (error) {
    toast(error.message, 'bad');
  }
}

/* ---------------- 规则与 Agents ---------------- */
async function loadAgents() {
  try {
    const data = await api('/api/agents');
    state.agents = data.files;
    renderAgents();
  } catch (error) {
    toast(error.message, 'bad');
  }
}

function renderAgents() {
  $('#agent-list').innerHTML = state.agents.map((file) => `
    <button class="agent-item" data-agent="${escapeHtml(file.path)}">
      <div><strong>${escapeHtml(file.name)}</strong><span class="muted small">${escapeHtml(file.group)} · ${escapeHtml(file.path.replace(/^\/Users\/[^/]+/, '~'))}</span></div>
      <span class="chip">${formatBytes(file.size)}</span>
    </button>`).join('');
  $('#agent-list').querySelectorAll('[data-agent]').forEach((button) => {
    button.addEventListener('click', () => openAgent(button.dataset.agent));
  });
}

async function openAgent(path) {
  showLoading();
  try {
    const data = await api(`/api/agents/content?path=${encodeURIComponent(path)}`);
    state.currentAgent = path;
    $('#agent-editor').value = data.content;
    $('#agent-editor-title').textContent = path.split('/').pop();
    $('#agent-editor-path').textContent = path.replace(/^\/Users\/[^/]+/, '~');
    const meta = state.agents.find((item) => item.path === path);
    const editable = !meta || meta.editable !== false;
    $('#agent-editor').readOnly = !editable;
    $('#btn-agent-save').disabled = !editable;
    $('#btn-agent-reload').disabled = false;
    $all('.agent-item').forEach((item) => item.classList.toggle('active', item.dataset.agent === path));
  } catch (error) {
    toast(error.message, 'bad');
  } finally {
    hideLoading();
  }
}

async function saveAgent() {
  if (!state.currentAgent) return;
  try {
    await api('/api/agents/file', { method: 'PUT', body: { path: state.currentAgent, content: $('#agent-editor').value } });
    toast('规则文件已保存，原文件已备份');
    loadAgents();
  } catch (error) {
    toast(error.message, 'bad');
  }
}

/* ---------------- 导出 ---------------- */
async function loadExports() {
  try {
    const data = await api('/api/exports');
    state.exports = data.exports;
    $('#export-list').innerHTML = state.exports.length
      ? state.exports.map((item) => `<div class="compact-item">
          <div class="compact-main"><strong>${escapeHtml(item.fileName)}</strong><span class="muted small">${escapeHtml(item.createdAt)} · ${formatBytes(item.size)}</span></div>
          <a class="ghost-btn small" href="${item.downloadUrl}" download>下载</a>
        </div>`).join('')
      : '<div class="compact-item"><span class="muted small">还没有导出记录</span></div>';
  } catch (error) {
    toast(error.message, 'bad');
  }
}

async function createExport() {
  const scope = document.querySelector('input[name="export-scope"]:checked').value;
  if (scope === 'selected' && state.selectedSkills.size === 0) {
    toast('请先在技能库勾选技能', 'bad');
    return;
  }
  showLoading();
  try {
    const data = await api('/api/export', {
      method: 'POST',
      body: {
        skills: scope === 'all' ? null : Array.from(state.selectedSkills),
        includeMeta: $('#export-meta').checked,
      },
    });
    const pkg = data.package;
    toast(`已生成 ${pkg.skillCount} 个技能的压缩包`);
    const link = document.createElement('a');
    link.href = pkg.downloadUrl;
    link.download = pkg.fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    loadExports();
  } catch (error) {
    toast(error.message, 'bad');
  } finally {
    hideLoading();
  }
}

/* ---------------- 同步 ---------------- */
async function syncTools(toolIds, dryRun = false) {
  showLoading();
  try {
    const data = await api('/api/skills/sync', { method: 'POST', body: { toolIds: toolIds || null, mode: 'link', dryRun } });
    const report = data.report;
    toast(`同步完成：新增 ${report.added} · 修复 ${report.fixed} · 更新 ${report.updated}`, 'ok', 4200);
    hideLoading();
    loadOverview();
    loadSkills();
    loadMeta();
  } catch (error) {
    hideLoading();
    toast(error.message, 'bad');
  }
}

function updateBadges() {
  $('#nav-skill-count').textContent = state.skills.length;
  if (state.mcp) $('#nav-mcp-count').textContent = Object.keys(state.mcp.groups).length;
  $('#export-all-hint').textContent = `包含主库全部 ${state.skills.length} 个技能`;
  $('#export-selected-hint').textContent = `已选 ${state.selectedSkills.size} 个技能`;
  $('#select-all-skills').checked = state.visibleSkills.length > 0 && state.visibleSkills.every((skill) => state.selectedSkills.has(skill.name));
}

/* ---------------- 事件绑定 ---------------- */
function bindEvents() {
  $all('.nav-item').forEach((item) => item.addEventListener('click', () => switchView(item.dataset.view)));
  $('#global-search').addEventListener('input', debounce((event) => {
    state.skillKeyword = event.target.value;
    renderSkills();
  }, 160));
  $('#btn-refresh').addEventListener('click', async () => {
    showLoading();
    try {
      await api('/api/refresh', { method: 'POST' });
      await Promise.all([loadOverview(), loadSkills(), loadMcp(), loadAgents()]);
      toast('已重新扫描本机配置');
    } catch (error) {
      toast(error.message, 'bad');
    } finally {
      hideLoading();
    }
  });
  $('#btn-quick-sync').addEventListener('click', () => {
    if (!confirmAction('将把主库技能同步到所有已安装工具：缺失的新增、断链的修复、过期副本更新。继续？')) return;
    syncTools(null);
  });
  $('#tool-table').addEventListener('click', (event) => {
    const button = event.target.closest('[data-sync-tool]');
    if (button) syncTools([button.dataset.syncTool]);
  });
  $all('#skill-filter button').forEach((button) => {
    button.addEventListener('click', () => {
      $all('#skill-filter button').forEach((item) => item.classList.remove('active'));
      button.classList.add('active');
      state.skillFilter = button.dataset.filter;
      renderSkills();
    });
  });
  $('#select-all-skills').addEventListener('change', (event) => {
    const visible = state.visibleSkills.length ? state.visibleSkills : state.skills;
    if (event.target.checked) {
      visible.forEach((skill) => state.selectedSkills.add(skill.name));
    } else {
      visible.forEach((skill) => state.selectedSkills.delete(skill.name));
    }
    renderSkills();
    updateBadges();
  });
  $('#btn-export-selected').addEventListener('click', () => {
    if (state.selectedSkills.size === 0) { toast('请先勾选要打包的技能', 'bad'); return; }
    switchView('export');
    document.querySelector('input[name="export-scope"][value="selected"]').checked = true;
    updateBadges();
  });
  $('#btn-absorb').addEventListener('click', async () => {
    if (!confirmAction('把所有工具目录里主库没有的技能复制进主库？')) return;
    showLoading();
    try {
      const data = await api('/api/skills/absorb', { method: 'POST' });
      toast(`已吸收 ${data.report.absorbedCount} 个技能`);
      await loadSkills();
      loadOverview();
    } catch (error) {
      toast(error.message, 'bad');
    } finally {
      hideLoading();
    }
  });
  $('#btn-cleanup-orphans').addEventListener('click', async () => {
    if (!confirmAction('把各工具里主库已删除的技能移到备份？软链会移除，真实副本会移入 ~/.ai-control-center/backups。')) return;
    showLoading();
    try {
      const data = await api('/api/skills/cleanup-orphans', { method: 'POST' });
      const report = data.report;
      toast(`清理完成：移除软链 ${report.removedLinks} 个，移动副本 ${report.movedCopies} 个`, 'ok', 4200);
      await Promise.all([loadSkills(), loadOverview()]);
    } catch (error) {
      toast(error.message, 'bad');
    } finally {
      hideLoading();
    }
  });
  $('#btn-export').addEventListener('click', createExport);
  $('#drawer-close').addEventListener('click', closeDrawer);
  $('#drawer-mask').addEventListener('click', closeDrawer);
  $('#mcp-drawer-close').addEventListener('click', closeMcpDrawer);
  $('#mcp-file-select').addEventListener('change', (event) => {
    if (!state.currentMcp) return;
    const file = state.currentMcp.files.find((item) => item.path === event.target.value);
    if (!file) return;
    state.currentMcp.file = file.path;
    $('#mcp-content').value = file.content || '';
    $('#mcp-drawer-subtitle').textContent = file.exists ? '编辑原始配置文件' : '文件尚不存在，保存后将创建';
  });
  $('#mcp-drawer-mask').addEventListener('click', closeMcpDrawer);
  $all('.drawer-tabs button').forEach((button) => button.addEventListener('click', () => switchDrawerTab(button.dataset.drawerTab)));
  $('#btn-skill-save').addEventListener('click', saveSkillContent);
  $('#btn-mcp-save').addEventListener('click', saveMcpContent);
  $('#btn-mcp-sync').addEventListener('click', async () => {
    if (!state.currentMcp) return;
    if (!confirmAction('把当前工具的 MCP 服务补充到其他工具？同名服务会跳过，不会覆盖已有配置。')) return;
    showLoading();
    try {
      const data = await api('/api/mcp/sync', { method: 'POST', body: { sourceToolId: state.currentMcp.toolId } });
      const report = data.report;
      const failed = report.errors.length ? `，${report.errors.length} 个工具跳过` : '';
      toast(`MCP 同步完成：新增 ${report.added} 条，已存在 ${report.skipped} 条${failed}`, 'ok', 4500);
      await Promise.all([loadMcp(), loadOverview()]);
    } catch (error) {
      toast(error.message, 'bad');
    } finally {
      hideLoading();
    }
  });
  $('#btn-agent-save').addEventListener('click', saveAgent);
  $('#btn-agent-reload').addEventListener('click', () => state.currentAgent && openAgent(state.currentAgent));
  $('#mcp-search').addEventListener('input', debounce((event) => {
    state.mcpKeyword = event.target.value;
    renderMcp();
  }, 160));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') { closeDrawer(); closeMcpDrawer(); }
  });
}

function closeDrawer() {
  $('#drawer').hidden = true;
  $('#drawer-mask').hidden = true;
  state.currentSkill = null;
}
function closeMcpDrawer() {
  $('#mcp-drawer').hidden = true;
  $('#mcp-drawer-mask').hidden = true;
  state.currentMcp = null;
}

async function init() {
  bindEvents();
  switchView('overview', true);
  showLoading();
  try {
    await Promise.all([loadOverview(), loadSkills(), loadMcp(), loadAgents(), loadExports(), loadMeta()]);
  } finally {
    hideLoading();
    updateBadges();
  }
}

document.addEventListener('DOMContentLoaded', init);
