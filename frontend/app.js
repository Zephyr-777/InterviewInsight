const state = {
  items: [],
  filtered: [],
  tags: [],
  sources: [],
  statistics: null,
  questionBank: null,
  frequentQuestions: null,
  frequentFiltered: [],
  guideFiltered: [],
  chatHistory: [],
  activeQuestion: "",
  activeInterviewId: "",
  llmPointsLoaded: false,
  initialViewApplied: false,
  keyword: "",
  searchTimer: null,
  view: "interviews",
};

const els = {
  cards: document.querySelector("#cards"),
  empty: document.querySelector("#emptyState"),
  resultCount: document.querySelector("#resultCount"),
  companyType: document.querySelector("#companyType"),
  position: document.querySelector("#position"),
  difficulty: document.querySelector("#difficulty"),
  sourcePlatform: document.querySelector("#sourcePlatform"),
  tag: document.querySelector("#tag"),
  sort: document.querySelector("#sort"),
  interviewToolbar: document.querySelector("#interviewToolbar"),
  guideToolbar: document.querySelector("#guideToolbar"),
  guideSource: document.querySelector("#guideSource"),
  guideCategory: document.querySelector("#guideCategory"),
  guideDifficulty: document.querySelector("#guideDifficulty"),
  guideTag: document.querySelector("#guideTag"),
  guideView: document.querySelector("#guideView"),
  interviewView: document.querySelector("#interviewView"),
  guideLayout: document.querySelector("#guideLayout"),
  guideCount: document.querySelector("#guideCount"),
  guideEmpty: document.querySelector("#guideEmpty"),
  frequentView: document.querySelector("#frequentView"),
  frequentLayout: document.querySelector("#frequentLayout"),
  frequentCount: document.querySelector("#frequentCount"),
  frequentEmpty: document.querySelector("#frequentEmpty"),
  viewButtons: document.querySelectorAll(".view-switch button"),
  keywordInput: document.querySelector("#keywordInput"),
  statsGrid: document.querySelector("#statsGrid"),
  skillRank: document.querySelector("#skillRank"),
  questionRank: document.querySelector("#questionRank"),
  drawer: document.querySelector("#drawer"),
  drawerMask: document.querySelector("#drawerMask"),
  drawerContent: document.querySelector("#drawerContent"),
  closeDrawer: document.querySelector("#closeDrawer"),
  mimoLauncher: document.querySelector("#mimoLauncher"),
  chatPanel: document.querySelector("#chatPanel"),
  closeChat: document.querySelector("#closeChat"),
  chatLog: document.querySelector("#chatLog"),
  chatForm: document.querySelector("#chatForm"),
  chatInput: document.querySelector("#chatInput"),
  refreshLlmPoints: document.querySelector("#refreshLlmPoints"),
  llmPointKeyword: document.querySelector("#llmPointKeyword"),
  llmChips: document.querySelectorAll("[data-point-keyword]"),
  llmPoints: document.querySelector("#llmPoints"),
};

function difficultyClass(value) {
  return {
    "简单": "easy",
    "中等": "medium",
    "困难": "hard",
  }[value] || "medium";
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function getJson(url) {
  const response = await fetch(url);
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.detail || `Request failed: ${url}`);
  return data;
}

function buildQuery() {
  const params = new URLSearchParams({
    company_type: els.companyType.value,
    position: els.position.value,
    difficulty: els.difficulty.value,
    source_platform: els.sourcePlatform.value,
    tag: els.tag.value,
    keyword: state.keyword,
    sort: els.sort.value,
    page_size: "500",
  });
  return params.toString();
}

async function loadData() {
  const [list, tags, sources, statistics, questionBank, frequentQuestions] = await Promise.all([
    getJson(`/api/interviews?${buildQuery()}`),
    getJson("/api/tags"),
    getJson("/api/sources"),
    getJson("/api/statistics"),
    getJson("/api/question-bank"),
    getJson("/api/frequent-questions?limit=80"),
  ]);

  state.items = list.items;
  state.filtered = list.items;
  state.tags = tags.items;
  state.sources = sources.items;
  state.statistics = statistics;
  state.questionBank = questionBank;
  state.frequentQuestions = frequentQuestions;
  renderTagOptions();
  renderSourceOptions();
  renderGuideOptions();
  renderCards(list.total);
  renderStatistics();
  renderRanks();
  applyGuideFilter();
  applyFrequentFilter();
  applyInitialViewFromUrl();
}

function renderTagOptions() {
  const current = els.tag.value;
  els.tag.innerHTML = '<option>全部</option>';
  state.tags.forEach((tag) => {
    const option = document.createElement("option");
    option.value = tag.name;
    option.textContent = tag.name;
    els.tag.appendChild(option);
  });
  if ([...els.tag.options].some((option) => option.value === current)) {
    els.tag.value = current;
  }
}

function renderSourceOptions() {
  const current = els.sourcePlatform.value;
  els.sourcePlatform.innerHTML = '<option>全部</option>';
  state.sources.forEach((source) => {
    const option = document.createElement("option");
    option.value = source.name;
    option.textContent = `${source.name} (${source.count})`;
    els.sourcePlatform.appendChild(option);
  });
  if ([...els.sourcePlatform.options].some((option) => option.value === current)) {
    els.sourcePlatform.value = current;
  }
}

function allGuideQuestions() {
  if (!state.questionBank) return [];
  return state.questionBank.categories.flatMap((category) =>
    category.modules.flatMap((module) =>
      module.questions.map((question) => ({
        ...question,
        categoryName: category.name,
        sourceName: category.source,
        moduleName: module.name,
      }))
    )
  );
}

function renderGuideOptions() {
  const questions = allGuideQuestions();
  const sources = [...new Set(questions.map((question) => question.sourceName))].sort();
  const categories = [...new Set(questions.map((question) => question.categoryName))];
  const tags = [...new Set(questions.flatMap((question) => question.tags || []))].sort((a, b) => a.localeCompare(b, "zh-CN"));

  fillSelect(els.guideSource, sources);
  fillSelect(els.guideCategory, categories);
  fillSelect(els.guideTag, tags);
}

function fillSelect(select, values) {
  const current = select.value;
  select.innerHTML = '<option>全部</option>';
  values.forEach((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
  if ([...select.options].some((option) => option.value === current)) {
    select.value = current;
  }
}

function applyGuideFilter() {
  const keyword = state.keyword.trim().toLowerCase();
  const source = els.guideSource.value;
  const category = els.guideCategory.value;
  const difficulty = els.guideDifficulty.value;
  const tag = els.guideTag.value;

  state.guideFiltered = allGuideQuestions().filter((question) => {
    const matchSource = source === "全部" || question.sourceName === source;
    const matchCategory = category === "全部" || question.categoryName === category;
    const matchDifficulty = difficulty === "全部" || question.difficulty === difficulty;
    const matchTag = tag === "全部" || (question.tags || []).includes(tag);
    const haystack = [
      question.question,
      question.categoryName,
      question.moduleName,
      question.source,
      ...(question.tags || []),
    ].join(" ").toLowerCase();
    return matchSource && matchCategory && matchDifficulty && matchTag && (!keyword || haystack.includes(keyword));
  });

  renderGuide();
}

function renderStatistics() {
  const stats = state.statistics || {};
  if (state.view === "frequent") {
    const items = state.frequentQuestions?.items || [];
    const totalOccurrences = items.reduce((sum, item) => sum + item.count, 0);
    const totalCompanies = new Set(items.flatMap((item) => item.companies.map((company) => company.name))).size;
    els.statsGrid.innerHTML = [
      ["问题主题", items.length, "相似问题已合并"],
      ["题目出现", totalOccurrences, "来自真实面经"],
      ["覆盖公司", totalCompanies, "按问题簇统计"],
      ["原始问题", state.frequentQuestions?.source_question_count || 0, "参与聚合"],
    ].map(([label, value, hint]) => `
      <article class="stat">
        <span>${label}</span>
        <strong>${value}</strong>
        <em>${hint}</em>
      </article>
    `).join("");
    return;
  }

  if (state.view === "guide") {
    const meta = state.questionBank?.meta || {};
    els.statsGrid.innerHTML = [
      ["宝典题目", meta.total_questions || 0, "来自题库文件"],
      ["题库分类", meta.category_count || 0, "Level + 大厂真题"],
      ["模块数量", totalGuideModules(), "按知识方向归档"],
      ["标签数量", totalGuideTags(), "可筛选技术点"],
    ].map(([label, value, hint]) => `
      <article class="stat">
        <span>${label}</span>
        <strong>${value}</strong>
        <em>${hint}</em>
      </article>
    `).join("");
    return;
  }

  const bigFactory = stats.company_type?.["大厂"] || 0;
  const midFactory = stats.company_type?.["中厂"] || 0;
  const llm = stats.position_type?.["大模型"] || 0;
  const hard = stats.difficulty?.["困难"] || 0;

  els.statsGrid.innerHTML = [
    ["总面经", stats.total || 0, "已结构化记录"],
    ["大厂面经", bigFactory, `中厂 ${midFactory} 条`],
    ["大模型方向", llm, "RAG / Agent / 推理"],
    ["困难难度", hard, "高强度技术面"],
  ].map(([label, value, hint]) => `
    <article class="stat">
      <span>${label}</span>
      <strong>${value}</strong>
      <em>${hint}</em>
    </article>
  `).join("");
}

function totalGuideModules() {
  return (state.questionBank?.categories || []).reduce((total, category) => total + category.modules.length, 0);
}

function totalGuideTags() {
  return new Set(allGuideQuestions().flatMap((question) => question.tags || [])).size;
}

function renderGuide() {
  els.guideCount.textContent = `${state.guideFiltered.length} 题`;
  els.guideEmpty.hidden = state.guideFiltered.length > 0;

  if (!state.questionBank) {
    els.guideLayout.innerHTML = "";
    return;
  }

  const visibleIds = new Set(state.guideFiltered.map((question) => `${question.id}-${question.question}`));
  const categories = state.questionBank.categories
    .map((category) => ({
      ...category,
      modules: category.modules
        .map((module) => ({
          ...module,
          questions: module.questions.filter((question) => visibleIds.has(`${question.id}-${question.question}`)),
        }))
        .filter((module) => module.questions.length > 0),
    }))
    .filter((category) => category.modules.length > 0);

  els.guideLayout.innerHTML = categories.map((category) => `
    <section class="guide-category">
      <div class="guide-category-head">
        <div>
          <p>${escapeHtml(category.source)}</p>
          <h3>${escapeHtml(category.name)}</h3>
        </div>
        <span>${category.modules.reduce((sum, module) => sum + module.questions.length, 0)} 题</span>
      </div>
      <div class="guide-modules">
        ${category.modules.map((module) => `
          <details class="guide-module" open>
            <summary>
              <strong>${escapeHtml(module.name)}</strong>
              <span>${module.questions.length} 题</span>
            </summary>
            <div class="guide-questions">
              ${module.questions.map((question) => `
                <article class="guide-question">
                  <div class="guide-question-main">
                    <span class="difficulty ${difficultyClass(question.difficulty)}">${escapeHtml(question.difficulty)}</span>
                    <p>${escapeHtml(question.question)}</p>
                  </div>
                  <button class="ask-mimo" data-ask-question="${escapeHtml(question.question)}">问 MiMo</button>
                  <div class="guide-question-meta">
                    <span>${escapeHtml(question.source)}</span>
                    ${question.frequency > 1 ? `<span>出现 ${question.frequency} 次</span>` : ""}
                  </div>
                  <div class="tags">
                    ${(question.tags || []).slice(0, 6).map((skill) => `<span>${escapeHtml(skill)}</span>`).join("")}
                  </div>
                </article>
              `).join("")}
            </div>
          </details>
        `).join("")}
      </div>
    </section>
  `).join("");
  bindAskButtons(els.guideLayout);
}

function applyFrequentFilter() {
  const keyword = state.keyword.trim().toLowerCase();
  const items = state.frequentQuestions?.items || [];
  state.frequentFiltered = items.filter((item) => {
    if (!keyword) return true;
    const haystack = [
      item.topic,
      item.question,
      ...item.top_tags.map((tag) => tag.name),
      ...item.companies.map((company) => company.name),
      ...item.variants.map((variant) => variant.question),
    ].join(" ").toLowerCase();
    return haystack.includes(keyword);
  });
  renderFrequentQuestions();
}

function renderFrequentQuestions(highlightId = "") {
  els.frequentCount.textContent = `${state.frequentFiltered.length} 组`;
  els.frequentEmpty.hidden = state.frequentFiltered.length > 0;
  els.frequentLayout.innerHTML = state.frequentFiltered.map((item, index) => `
    <article class="frequent-card${item.id === highlightId ? " highlighted" : ""}" id="frequent-${escapeHtml(item.id)}">
      <div class="frequent-head">
        <span>${index + 1}</span>
        <div>
          <p>${escapeHtml(item.topic)}</p>
          <h3>${escapeHtml(item.question)}</h3>
        </div>
        <strong>${item.count} 次</strong>
      </div>
      <button class="ask-mimo" data-ask-question="${escapeHtml(item.question)}">问 MiMo</button>
      <div class="frequency-metrics">
        <span>${item.variant_count} 个问法</span>
        <span>${item.company_count} 家公司</span>
        <span>${item.position_count} 类岗位</span>
        <span>${Math.round(item.heat)} 热度</span>
      </div>
      <div class="tags">
        ${item.top_tags.map((tag) => `<span>${escapeHtml(tag.name)} · ${tag.count}</span>`).join("")}
      </div>
      <div class="frequent-detail-grid">
        <section>
          <h4>常见问法</h4>
          <ol>
            ${item.variants.slice(0, 5).map((variant) => `<li>${escapeHtml(variant.question)} <em>${variant.count}</em></li>`).join("")}
          </ol>
        </section>
        <section>
          <h4>高频公司</h4>
          <div class="mini-rank">
            ${item.companies.map((company) => `<span>${escapeHtml(company.name)} ${company.count}</span>`).join("")}
          </div>
        </section>
      </div>
    </article>
  `).join("");
  bindAskButtons(els.frequentLayout);
}

function openFrequentQuestion(id) {
  switchView("frequent");
  renderFrequentQuestions(id);
  requestAnimationFrame(() => {
    document.getElementById(`frequent-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

function switchView(view) {
  state.view = view;
  els.viewButtons.forEach((button) => button.classList.toggle("active", button.dataset.view === view));
  els.interviewView.hidden = view !== "interviews";
  els.interviewToolbar.hidden = view !== "interviews";
  els.guideView.hidden = view !== "guide";
  els.guideToolbar.hidden = view !== "guide";
  els.frequentView.hidden = view !== "frequent";
  els.keywordInput.placeholder = {
    guide: "搜索题目、分类、标签",
    frequent: "搜索高频问题、主题、公司、标签",
    interviews: "模糊搜索公司、岗位、问题、技术点",
  }[view];
  renderStatistics();
  if (view === "interviews") {
    loadData().catch((error) => {
      els.cards.innerHTML = `<div class="empty">数据加载失败：${escapeHtml(error.message)}</div>`;
    });
  } else if (view === "guide") {
    applyGuideFilter();
  } else {
    applyFrequentFilter();
    if (!state.llmPointsLoaded) loadLlmFrequentPoints();
  }
}

function applyInitialViewFromUrl() {
  if (state.initialViewApplied) return;
  state.initialViewApplied = true;
  const params = new URLSearchParams(window.location.search);
  const view = params.get("view");
  const point = params.get("point");
  const demo = params.get("demo") === "1";

  if (point) els.llmPointKeyword.value = point;
  if (demo && point) {
    state.llmPointsLoaded = true;
    els.llmPoints.innerHTML = renderRichContent(
      `## ${point} 专项考点\n- 输入关键词后，MiMo 会基于数据库相关面经与高频问题生成专项复习卡片。\n- 这里展示关键词驱动的高频考点分析入口。`
    );
  }
  if (["interviews", "frequent", "guide"].includes(view)) {
    switchView(view);
  }
}

async function loadLlmFrequentPoints() {
  state.llmPointsLoaded = true;
  const keyword = els.llmPointKeyword.value.trim();
  const query = keyword ? `?keyword=${encodeURIComponent(keyword)}` : "";
  els.llmPoints.innerHTML = renderRichContent(`MiMo 正在基于数据库整理${keyword ? `「${keyword}」专项` : "全库"}高频考点...`);
  els.refreshLlmPoints.disabled = true;
  try {
    const data = await getJson(`/api/llm/frequent-points${query}`);
    const content = data.fallback && data.model_error
      ? `${data.answer}\n\n## 模型连接提示\n- ${data.model_error}`
      : data.answer;
    els.llmPoints.innerHTML = renderRichContent(content);
  } catch (error) {
    state.llmPointsLoaded = false;
    els.llmPoints.innerHTML = renderRichContent(`## 生成失败\n- ${error.message}`);
  } finally {
    els.refreshLlmPoints.disabled = false;
  }
}

function renderRanks() {
  const stats = state.statistics || {};
  els.skillRank.innerHTML = (stats.top_skills || []).map((item, index) => `
    <button class="rank-item" data-tag="${escapeHtml(item.name)}">
      <span>${index + 1}</span>
      <strong>${escapeHtml(item.name)}</strong>
      <em>${item.count}</em>
    </button>
  `).join("");

  els.questionRank.innerHTML = (stats.top_questions || []).slice(0, 12).map((item, index) => `
    <button class="question-item" data-question-id="${escapeHtml(item.id)}">
      <span>${index + 1}</span>
      <p>${escapeHtml(item.short_question || item.question)}</p>
      <em>${item.count}</em>
    </button>
  `).join("");

  els.skillRank.querySelectorAll(".rank-item").forEach((button) => {
    button.addEventListener("click", () => {
      els.tag.value = button.dataset.tag;
      loadData();
    });
  });
  els.questionRank.querySelectorAll(".question-item").forEach((button) => {
    button.addEventListener("click", () => openFrequentQuestion(button.dataset.questionId));
  });
}

function renderCards(total = state.filtered.length) {
  els.resultCount.textContent = `${total} 条`;
  els.empty.hidden = state.filtered.length > 0;
  els.cards.innerHTML = state.filtered.map((item) => `
    <article class="card" data-id="${escapeHtml(item.id)}">
      <div class="card-head">
        <div>
          <p class="company">${escapeHtml(item.company)} · ${escapeHtml(item.position_type)}</p>
          <h3>${escapeHtml(item.position)}</h3>
        </div>
        <span class="difficulty ${difficultyClass(item.difficulty)}">${escapeHtml(item.difficulty)}</span>
      </div>
      <div class="meta">
        <span>${escapeHtml(item.source_platform)}</span>
        <span>${escapeHtml(item.type)}</span>
        <span>${escapeHtml(item.interview_rounds)}</span>
        <span>${escapeHtml(item.publish_time || "时间未知")}</span>
        <span>${Number(item.likes || 0) + Number(item.collections || 0)} 热度</span>
      </div>
      <p class="summary">${escapeHtml(item.summary)}</p>
      <details class="question-preview">
        <summary>技术问题 ${item.questions.length} 个</summary>
        <ol>
          ${item.questions.slice(0, 5).map((question) => `
            <li>
              ${escapeHtml(question)}
              <button class="ask-inline" data-ask-question="${escapeHtml(question)}" data-interview-id="${escapeHtml(item.id)}">问 MiMo</button>
            </li>
          `).join("")}
        </ol>
      </details>
      <div class="tags">
        ${item.skills.map((skill) => `<span>${escapeHtml(skill)}</span>`).join("")}
      </div>
    </article>
  `).join("");

  els.cards.querySelectorAll(".card").forEach((card) => {
    card.addEventListener("click", (event) => {
      if (event.target.closest("details")) return;
      openDrawer(card.dataset.id);
    });
  });
  bindAskButtons(els.cards);
}

async function openDrawer(id) {
  const item = await getJson(`/api/interviews/${encodeURIComponent(id)}`);
  els.drawerContent.innerHTML = `
    <div class="drawer-title">
      <p>${escapeHtml(item.company)} · ${escapeHtml(item.type)}</p>
      <h2>${escapeHtml(item.position)}</h2>
      <div class="meta">
        <span>${escapeHtml(item.source_platform)}</span>
        <span>${escapeHtml(item.company_type)}</span>
        <span>${escapeHtml(item.interview_rounds)}</span>
        <span class="difficulty ${difficultyClass(item.difficulty)}">${escapeHtml(item.difficulty)}</span>
      </div>
    </div>
    <section class="drawer-section">
      <h3>AI总结</h3>
      <p>${escapeHtml(item.summary)}</p>
    </section>
    <section class="drawer-section">
      <h3>面试问题</h3>
      ${item.structured_questions.map((round) => `
        <details open class="round">
          <summary>${escapeHtml(round.round)}</summary>
          <ol>
            ${(round.questions || []).map((question) => `
              <li>
                ${escapeHtml(question)}
                <button class="ask-inline" data-ask-question="${escapeHtml(question)}" data-interview-id="${escapeHtml(item.id)}">问 MiMo</button>
              </li>
            `).join("")}
          </ol>
        </details>
      `).join("")}
    </section>
    <section class="drawer-section">
      <h3>技术标签</h3>
      <div class="tags">${item.skills.map((skill) => `<span>${escapeHtml(skill)}</span>`).join("")}</div>
    </section>
    <section class="drawer-section">
      <h3>原始摘要</h3>
      <p>${escapeHtml(item.raw_content)}</p>
    </section>
  `;
  els.drawerMask.hidden = false;
  els.drawer.setAttribute("aria-hidden", "false");
  document.body.classList.add("drawer-open");
  bindAskButtons(els.drawerContent);
}

function closeDrawer() {
  els.drawerMask.hidden = true;
  els.drawer.setAttribute("aria-hidden", "true");
  document.body.classList.remove("drawer-open");
}

function bindAskButtons(root) {
  root.querySelectorAll("[data-ask-question]").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      openChat(button.dataset.askQuestion, button.dataset.interviewId || "");
    });
  });
}

function openChat(question = "", interviewId = "") {
  state.activeQuestion = question;
  state.activeInterviewId = interviewId;
  els.chatPanel.setAttribute("aria-hidden", "false");
  if (!els.chatLog.children.length) {
    appendChat("assistant", "你好，我是 MiMo 面试助手。可以点击任意面试题让我基于数据库作答，也可以直接问我。");
  }
  if (question) {
    const message = `请回答这道面试题：${question}`;
    appendChat("user", message);
    state.chatHistory.push({ role: "user", content: message });
    els.chatInput.value = "";
    askMimo(message);
  } else {
    els.chatInput.focus();
  }
}

function closeChat() {
  els.chatPanel.setAttribute("aria-hidden", "true");
}

function renderRichContent(content) {
  const escaped = escapeHtml(content).trim();
  const lines = escaped.split(/\n+/).map((line) => line.trim()).filter(Boolean);
  const html = [];
  let listOpen = false;

  const closeList = () => {
    if (listOpen) {
      html.push("</ul>");
      listOpen = false;
    }
  };

  lines.forEach((line) => {
    const withStrong = line.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    if (withStrong.startsWith("### ")) {
      closeList();
      html.push(`<h4>${withStrong.slice(4)}</h4>`);
    } else if (withStrong.startsWith("## ")) {
      closeList();
      html.push(`<h3>${withStrong.slice(3)}</h3>`);
    } else if (/^[-*]\s+/.test(withStrong)) {
      if (!listOpen) {
        html.push("<ul>");
        listOpen = true;
      }
      html.push(`<li>${withStrong.replace(/^[-*]\s+/, "")}</li>`);
    } else if (/^\d+[.)、]\s+/.test(withStrong)) {
      if (!listOpen) {
        html.push("<ul>");
        listOpen = true;
      }
      html.push(`<li>${withStrong.replace(/^\d+[.)、]\s+/, "")}</li>`);
    } else if (withStrong !== "---") {
      closeList();
      html.push(`<p>${withStrong}</p>`);
    }
  });
  closeList();
  return html.join("");
}

function renderChatContent(role, content) {
  if (role !== "assistant") return escapeHtml(content);
  return renderRichContent(content);
}

function appendChat(role, content, loading = false) {
  const bubble = document.createElement("div");
  bubble.className = `chat-message ${role}${loading ? " loading" : ""}`;
  bubble.innerHTML = renderChatContent(role, content);
  els.chatLog.appendChild(bubble);
  els.chatLog.scrollTop = els.chatLog.scrollHeight;
  return bubble;
}

async function askMimo(message) {
  const loading = appendChat("assistant", "MiMo 正在结合数据库思考...", true);
  try {
    const response = await fetch("/api/llm/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        question: state.activeQuestion,
        interview_id: state.activeInterviewId,
        history: state.chatHistory,
      }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "MiMo 请求失败");
    loading.remove();
    appendChat("assistant", data.answer);
    state.chatHistory.push({ role: "assistant", content: data.answer });
    state.chatHistory = state.chatHistory.slice(-8);
  } catch (error) {
    loading.remove();
    appendChat("assistant", `暂时没有拿到 MiMo 回复：${error.message}`);
  }
}

["change"].forEach((eventName) => {
  [els.companyType, els.position, els.difficulty, els.sourcePlatform, els.tag, els.sort].forEach((el) => {
    el.addEventListener(eventName, loadData);
  });
});

els.keywordInput.addEventListener("input", (event) => {
  state.keyword = event.target.value;
  window.clearTimeout(state.searchTimer);
  if (state.view === "guide") {
    state.searchTimer = window.setTimeout(applyGuideFilter, 160);
    return;
  }
  if (state.view === "frequent") {
    state.searchTimer = window.setTimeout(applyFrequentFilter, 160);
    return;
  }
  state.searchTimer = window.setTimeout(() => {
    loadData().catch((error) => {
      els.cards.innerHTML = `<div class="empty">搜索失败：${escapeHtml(error.message)}</div>`;
    });
  }, 220);
});
els.viewButtons.forEach((button) => {
  button.addEventListener("click", () => switchView(button.dataset.view));
});
[els.guideSource, els.guideCategory, els.guideDifficulty, els.guideTag].forEach((el) => {
  el.addEventListener("change", applyGuideFilter);
});
els.closeDrawer.addEventListener("click", closeDrawer);
els.drawerMask.addEventListener("click", closeDrawer);
els.mimoLauncher.addEventListener("click", () => openChat());
els.closeChat.addEventListener("click", closeChat);
els.refreshLlmPoints.addEventListener("click", () => {
  state.llmPointsLoaded = false;
  loadLlmFrequentPoints();
});
els.llmPointKeyword.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    state.llmPointsLoaded = false;
    loadLlmFrequentPoints();
  }
});
els.llmChips.forEach((button) => {
  button.addEventListener("click", () => {
    els.llmPointKeyword.value = button.dataset.pointKeyword;
    state.llmPointsLoaded = false;
    loadLlmFrequentPoints();
  });
});
els.chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = els.chatInput.value.trim();
  if (!message) return;
  appendChat("user", message);
  state.chatHistory.push({ role: "user", content: message });
  els.chatInput.value = "";
  askMimo(message);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeDrawer();
});

loadData().catch((error) => {
  els.cards.innerHTML = `<div class="empty">数据加载失败：${escapeHtml(error.message)}</div>`;
});
